#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""PA low-pass filter bank: impedance-transforming elliptic low-pass filters
with air-core inductor strings.

PA design (decision of 2026-12-10): single-ended, 2x PD55015-E in parallel,
class A, no wound magnetics. Each LPF transforms the PA load R_PA (about
4.5 ohm, parameter) to the 50 ohm antenna port and removes the harmonics.
The receive path does not go through these filters (the T/R relay is on the
antenna side), so only the forward direction is designed.

Topology, from the PA side:
    DC block (4 x 100 nF C0G 100 V in parallel, fixed) -
    [series arm, shunt C] x k  (k = 3..5)
Each series arm is a parallel LC tank (transmission zero) or a plain
inductor. The DC drain current does not flow in the filter.

Method: start values from a cascade of k low-pass L sections (equal
resistance ratio per section), with the series inductors converted to notch
tanks -> bounded least-squares refinement (synth.refine) with the air-core
loss model and the unequal terminations -> string realisation (XR2929SQ
330-500 nH, Coilcraft 1812SMS 22-120 nH as trims; a part is allowed only
where its current rating covers the worst-case RMS current) -> E24 capacitors with
neighbour search -> Monte Carlo with each string part sampled on its own.

Targets per filter:
  - pass band: return loss at the PA port >= 20 dB (PA load within VSWR 1.22)
  - 2 x f_low to 3 x f_low: attenuation >= A2 (40 dB; 45 dB for 6 m)
  - 3 x f_low to 12 x f_high: attenuation >= A3 (45 dB)
The single-ended stage does not cancel even harmonics, so A2 is a hard target.
Attenuation is the transducer loss from an R_PA source into 50 ohm.

Stress: voltage and RMS current of each capacitor and RMS current of each
inductor at 15 W forward power, VSWR 3 at all load phases, for a source of
R_PA (see stress()).

Usage: python3 pa_lpf.py [band ...] [--rpa 4.5]   -> pa_lpf_real.json
"""
import itertools, json, math, os, sys
from multiprocessing import Pool
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ladder import s21_s11, rebuild, values, kinds
from parts import FAMILIES, Cap, cap_table
from synth import refine, list_neighbours, cost, grids, fmt

R_PA = 4.5
for _i, _a in enumerate(sys.argv):
    if _a == "--rpa":
        R_PA = float(sys.argv[_i + 1])
LM = FAMILIES["AIR"]
CM = Cap(qc=1000.0, esl=1.0e-9)          # C0G 1206, ESL 1 nH
ENV = {"lm": LM, "cm": CM, "zs": R_PA, "zl": 50.0}
P_W, VSWR = 15.0, 3.0
C_DCBLOCK = 4 * 100e-9                   # 4 x C1206N104J101T (C0G, 100 V)
DCBLOCK_PART = {"mpn": "C1206N104J101T", "jlc": "C2940749", "count": 4,
                "value_nF": 100, "rating_V": 100}

# (name, pass-band low, pass-band high) in MHz
BANDS = [
    ("160m",   1.80,  2.00),
    ("80m",    3.50,  4.00),
    ("60-40m", 5.25,  7.30),
    ("30-20m", 10.10, 14.35),
    ("17-15m", 18.068, 21.45),
    ("12-10m", 24.89, 29.70),
    ("6m",     50.00, 54.00),
]
A2 = {"6m": 45.0}
A2_DEFAULT = 40.0
A3 = 45.0
RL = 20.0
MARGIN = (0.3, 2.0, 6.0)    # IL, RL, attenuation design margins (dB)
# Per-band margin overrides. Tried for 30-20 m and 6 m (attenuation 7-9 dB,
# return loss 2.5-4 dB): no better worst case. See FILTERS.md.
MARGINS = {}


def margin_for(name):
    return MARGINS.get(name, MARGIN)

# Air-core parts in JLC stock (nH): tolerance and RMS current rating (A).
# XR2929SQ: J grade; 4.5 A (361, JLC data), 4.3 A (501, DECISIONS.md 3.1);
# 330/390/430 interpolated. 1812SMS: 56N 3 A, 68N 2.5 A, R12 1.5 A from JLC
# data; 22N 3.0 A, 47N 3.0 A, R10 1.7 A read from a copy of the Coilcraft
# datasheet (column alignment not verified). Irms = 15 degC temperature rise.
# Rule: the Irms rating of each part >= the worst-case RMS current.
AIR = {500: 0.05, 430: 0.05, 390: 0.05, 360: 0.05, 330: 0.05,
       120: 0.02, 100: 0.02, 68: 0.02, 56: 0.02, 47: 0.05, 22: 0.05}
IRMS = {500: 4.3, 430: 4.4, 390: 4.4, 360: 4.5, 330: 4.5,
        120: 1.5, 100: 1.7, 68: 2.5, 56: 3.0, 47: 3.0, 22: 3.0}
IRMS_DERATE = 1.0     # final check: rating >= worst-case Irms
IRMS_SELECT = 1.0     # part choice on the continuous design current
AIR_CODE = {500: "C42418227", 430: "C42418226", 390: "C42418225", 360: "C42418224",
            330: "C42418223", 120: "C20417022", 100: "C19191687", 68: "C20417023",
            56: "C20417004", 47: "C19191656", 22: "C19191646"}
AIR_MPN = {500: "XR2929SQ-501JLC", 430: "XR2929SQ-431JLC", 390: "XR2929SQ-391JLC",
           360: "XR2929SQ-361JLC", 330: "XR2929SQ-331JLC", 120: "1812SMS-R12GLC",
           100: "1812SMS-R10GLC", 68: "1812SMS-68NGLC", 56: "1812SMS-56NGLC",
           47: "1812SMS-47NJLC", 22: "1812SMS-22NJLC"}
# Capacitors: values in JLC stock (Yageo C0G 0805/1206) for each voltage
# rating. A position may use n = 1..4 equal parts in parallel (current
# sharing); the allowed values are n x the stocked values.
CTAB = {r: cap_table(r, ("0805", "1206")) for r in (50, 100, 200, 500, 1000)}


def c_options(r):
    """dict value F -> list of (n, part entry) for rating r, n ascending."""
    out = {}
    for n in (1, 2, 3, 4):
        for pf, e in CTAB[r].items():
            out.setdefault(round(n * pf, 3) * 1e-12, []).append((n, e))
    return out


BIG = [500, 430, 390, 360, 330]
TRIM = [120, 100, 68, 56, 47, 22]


def a2_for(name):
    return A2.get(name, A2_DEFAULT)


def mask_for(name, flo, fhi):
    return {"pass": [(flo, fhi, 0.8, RL)],
            "stop": [(2 * flo, 3 * flo, a2_for(name)), (3 * flo, 12 * fhi, A3)]}


def start_ladder(flo, fhi, k, notch, plain_first, plain_last=False):
    """Cascade of k low-pass L sections from R_PA up to 50 ohm, series
    inductors converted to tanks with notches at the given frequencies."""
    w = 2 * math.pi * math.sqrt(flo * fhi) * 1.05
    q = (50.0 / R_PA) ** (1.0 / k)
    Q = math.sqrt(q - 1)
    lad = [("sC", C_DCBLOCK)]
    r = R_PA
    for i in range(k):
        xl = Q * r
        r2 = r * q
        cs = Q / (r2 * w)
        if (i == 0 and plain_first) or (i == k - 1 and plain_last):
            lad.append(("sL", xl / w))
        else:
            wn = 2 * math.pi * notch[i % len(notch)]
            Lt = xl * (1 - (w / wn) ** 2) / w
            lad.append(("sLC", Lt, 1 / (wn ** 2 * Lt)))
        lad.append(("pC", cs))
        r = r2
    return lad


def string_options(L_nH, spread=0.12, max_parts=20, trims=TRIM, bigs=BIG):
    """String totals within +-spread of L_nH: dict total -> parts (fewest)."""
    opts = {}
    for nbig in range(0, max_parts + 1):
        if nbig > 0 and nbig * 330 > L_nH * (1 + spread) + 330:
            break
        for big in itertools.combinations_with_replacement(bigs, nbig):
            sb = sum(big)
            if sb > L_nH * (1 + spread):
                continue
            for nt in range(0, 3 if L_nH > 400 else 5):
                for tr in itertools.combinations_with_replacement(trims, nt):
                    tot = sb + sum(tr)
                    if tot <= 0 or abs(tot - L_nH) > spread * L_nH:
                        continue
                    s = list(big) + list(tr)
                    if tot not in opts or len(s) < len(opts[tot]):
                        opts[tot] = s
    return opts


def design(name, flo, fhi, ks=(3, 4, 5)):
    """Continuous designs for several orders. Returns list of (k, cost, ladder)."""
    mask = mask_for(name, flo, fhi)
    out = []
    notches = ([2.1, 3.1, 2.5], [2.3, 2.05, 3.5], [3.2, 2.1, 2.6], [2.05, 2.6, 2.2, 3.4],
               [2.6, 2.1, 3.0, 2.3])
    for k in ks:
        best = None
        for pf, pl in ((False, False), (True, False), (False, True), (True, True)):
            if pf and pl and k < 3:
                continue
            for nt in notches:
                lad0 = start_ladder(flo, fhi, k, [x * flo for x in nt], pf, pl)
                try:
                    lad1, c1 = refine(lad0, mask, ENV, margin_for(name), 20e-9, 8e-6, fixed={0},
                                      nfev=700, cmax=1e-6)
                except Exception:
                    continue
                if best is None or c1 < best[0]:
                    best = (c1, lad1)
        if best is not None:
            out.append((k, best[0], best[1]))
    return out


def stress(lad, flo, fhi, vswr=VSWR):
    """Worst case (band, load phase, source impedance) for each arm of:
    capacitor peak voltage, capacitor RMS current, inductor RMS current."""
    gam = (vswr - 1) / (vswr + 1)
    worst = None
    # Source impedance R_PA. A stiff (voltage) source is not used: a class A
    # stage cannot swing more RF drain current than its bias current
    # (about 3.3 A peak, 2.3 A rms), so it is closer to a current source.
    for zs in (R_PA,):
        vs = math.sqrt(2 * P_W * R_PA) * (zs + R_PA) / R_PA     # 15 W into R_PA
        for f in np.linspace(flo, fhi, 9):
            w = 2 * math.pi * f
            for ph in np.linspace(0, 2 * math.pi, 37):
                g = gam * np.exp(1j * ph)
                zl = 50 * (1 + g) / (1 - g)
                V, I = 1.0 + 0j, 1.0 / zl
                rec = []
                for arm in reversed(lad):
                    k = arm[0]
                    if k == "pC":
                        zc = CM.z(arm[1], w)
                        rec.append((abs(V), abs(V / zc), 0.0))
                        I = I + V / zc
                    elif k == "sC":
                        zc = CM.z(arm[1], w)
                        rec.append((abs(I * zc), abs(I), 0.0))
                        V = V + I * zc
                    elif k == "sL":
                        rec.append((0.0, 0.0, abs(I)))
                        V = V + I * LM.z(arm[1], w)
                    elif k == "sLC":
                        zl_, zc = LM.z(arm[1], w), CM.z(arm[2], w)
                        vt = I * zl_ * zc / (zl_ + zc)
                        rec.append((abs(vt), abs(vt / zc), abs(vt / zl_)))
                        V = V + vt
                    else:
                        raise ValueError(k)
                s = abs(vs / (V + I * zs))
                rec = [(a * s, b * s / math.sqrt(2), c * s / math.sqrt(2))
                       for a, b, c in reversed(rec)]
                if worst is None:
                    worst = [list(r) for r in rec]
                else:
                    for wv, r in zip(worst, rec):
                        for j in range(3):
                            wv[j] = max(wv[j], r[j])
    return worst


def realise(name, flo, fhi, lad1):
    mask = mask_for(name, flo, fhi)
    G = grids(mask)
    ks = kinds(lad1)
    v = values(lad1)
    li = [i for i, k in enumerate(ks) if k == "L"]
    ci = [i for i, k in enumerate(ks) if k == "C" and i != 0]
    # RMS current of each inductor in the continuous design
    st = stress(lad1, flo, fhi)
    sm = stress(lad1, flo, fhi, vswr=1.0)
    varm = [j for j, a in enumerate(lad1) for _ in a[1:]]
    allowed = {i: sorted(c_options(rating(sm[varm[i]][0], st[varm[i]][0]) or 1000))
               for i in ci}
    irms = [st[j][2] for j, a in enumerate(lad1) if a[0] in ("sL", "sLC")]
    opts = []
    for i, ii in zip(li, irms):
        trims = [t for t in TRIM if IRMS[t] >= IRMS_SELECT * ii]
        bigs = [b for b in BIG if IRMS[b] >= IRMS_SELECT * ii] or BIG
        o = {}
        for spread in (0.12, 0.25, 0.5):
            o = string_options(v[i] * 1e9, spread, trims=trims, bigs=bigs)
            if o:
                break
        if not o:       # no part with the current rating: keep all, flag later
            o = string_options(v[i] * 1e9, 0.5)
        near = sorted(o.items(), key=lambda kv: abs(kv[0] - v[i] * 1e9))[:4]
        cheap = sorted(o.items(), key=lambda kv: (len(kv[1]), abs(kv[0] - v[i] * 1e9)))[:3]
        opts.append(list(dict(near + cheap).items()))
    def evaluate(combo):
        vv = list(v)
        for i, (tot, s) in zip(li, combo):
            vv[i] = tot * 1e-9
        lad2, c2 = refine(rebuild(lad1, vv), mask, ENV, margin_for(name), 20e-9, 8e-6,
                          fixed=set(li) | {0}, reg=0.002, nfev=150, cmax=1e-6)
        nparts = sum(len(s) for _, s in combo)
        return (c2 > 1e-3, nparts, c2, lad2, [s for _, s in combo])

    trials = []
    if math.prod(len(o) for o in opts) <= 300:
        trials = [evaluate(c) for c in itertools.product(*opts)]
    else:
        # coordinate search: one inductor at a time, two passes
        cur = [o[0] for o in opts]
        best_t = evaluate(cur)
        trials.append(best_t)
        for _ in range(2):
            for j, o in enumerate(opts):
                for cand in o:
                    if cand is cur[j]:
                        continue
                    t = list(cur); t[j] = cand
                    r = evaluate(t)
                    trials.append(r)
                    if r[:3] < best_t[:3]:
                        best_t, cur = r, t
    trials.sort(key=lambda t: (t[0], t[1], t[2]))
    # Tolerance-aware cost: mean mask violation over the nominal design and
    # NROB fixed random samples with the tolerance of each candidate part.
    # This makes the search prefer 1 % parts where the response is sensitive.
    rng = np.random.default_rng(3)
    U = rng.uniform(-1, 1, (NROB, len(v)))
    ctab = {i: c_options(rating(sm[varm[i]][0], st[varm[i]][0]) or 1000) for i in ci}

    def rcost(vv, strings):
        lt = {}
        for i, s_ in zip(li, strings):
            tot = sum(s_)
            lt[i] = math.sqrt(sum((p * AIR[p]) ** 2 for p in s_)) / tot
        c = cost(rebuild(lad1, vv), mask, ENV, margin_for(name), G)
        for u in U:
            w = list(vv)
            for i in ci:
                w[i] = vv[i] * (1 + u[i] * ctab[i][vv[i]][0][1]["tol_rel"])
            for i in li:
                w[i] = vv[i] * (1 + u[i] * lt[i])
            c += cost(rebuild(lad1, w), mask, ENV, margin_for(name), G)
        return c / (1 + len(U))

    best = None
    for _, nparts, c2, lad2, strings in trials[:3]:
        vv = values(lad2)
        for i in ci:
            vv[i] = list_neighbours(vv[i], allowed[i], 0)[0]
        cur = rcost(vv, strings)
        for _ in range(6):
            imp = False
            for i in ci:
                for nv in list_neighbours(vv[i], allowed[i]):
                    t = list(vv); t[i] = nv
                    ct = rcost(t, strings)
                    if ct < cur - 1e-12:
                        vv, cur, imp = t, ct, True
            if not imp:
                break
        key = (cur > 1e-3, nparts, cur)
        if best is None or key < best[0]:
            best = (key, rebuild(lad1, vv), strings)
    return best[1], best[2]


def rating(vpk_matched, vpk_vswr3=0.0):
    """C0G voltage rating: at least 2 x the working peak voltage (15 W into a
    matched load, GENERATORS.md rule) and at least 1.25 x the peak voltage
    at VSWR 3 (fault case, limited in time by the reflected-power foldback)."""
    for r in (50, 100, 200, 500, 1000):
        if r >= 2 * vpk_matched and r >= 1.25 * vpk_vswr3:
            return r
    return None


def cap_tol(vm, vw=0.0):
    """Grade in JLC stock: 50 V and 100 V C0G exist in 1 % (Yageo
    CC0805FRNPO0BN); 200 V and more only in 5 %."""
    r = rating(vm, vw)
    return 0.01 if r is not None and r <= 100 else 0.05


def mc(name, lad, strings, flo, fhi, ctols, n=600, seed=5):
    """Monte Carlo: each string part on its own, capacitors with their grade,
    loss spread 0.8..1.25. Sample 0 is nominal."""
    rng = np.random.default_rng(seed)
    mask = mask_for(name, flo, fhi)
    gp, gs = grids(mask, 61, 121)
    worst = {"IL": 0.0, "RL": 99.0, "A2": 99.0, "A3": 99.0}
    nom = None
    for r in range(n + 1):
        vv, si, cj = [], 0, 0
        for k, x in zip(kinds(lad), values(lad)):
            if k == "L":
                s = strings[si]; si += 1
                vv.append(x if r == 0 else
                          sum(p * (1 + rng.uniform(-AIR[p], AIR[p])) for p in s) * 1e-9
                          + (x - sum(s) * 1e-9))
            else:
                t = ctols[cj]; cj += 1
                vv.append(x if r == 0 else x * (1 + rng.uniform(-t, t)))
        rs = None if r == 0 else list(rng.uniform(0.8, 1.25, len(strings)))
        l2 = rebuild(lad, vv)
        s21, s11 = s21_s11(l2, gp[0][0], rs=rs, **ENV)
        a2 = -s21_s11(l2, gs[0][0], rs=rs, **ENV)[0].max()
        a3 = -s21_s11(l2, gs[1][0], rs=rs, **ENV)[0].max()
        res = {"IL": float(-s21.min()), "RL": float(-s11.max()), "A2": float(a2), "A3": float(a3)}
        if r == 0:
            nom = res
        worst = {"IL": max(worst["IL"], res["IL"]), "RL": min(worst["RL"], res["RL"]),
                 "A2": min(worst["A2"], res["A2"]), "A3": min(worst["A3"], res["A3"])}
    return nom, worst


def esr_cap(C, f):
    """Estimate of the C0G ESR for the dissipation check: X/Q + 30 mohm."""
    return 1 / (2 * math.pi * f * C * CM.qc) + 0.03


P_PART_MAX = 0.1      # W per 0805/1206 C0G part (estimate)
NROB = 8              # samples of the tolerance-aware realisation cost


def cap_part(C, vm, vw, pd=0.0):
    """(n, part entry) for the value C at a position with peak voltages vm
    (matched) and vw (VSWR 3): the smallest n with pd/n <= P_PART_MAX, else
    the largest n. None when the value is not realisable."""
    opts = c_options(rating(vm, vw) or 1000)
    k = min(opts, key=lambda x: abs(math.log(x / C)))
    if abs(math.log(k / C)) > 1e-6:
        return None
    for n, e in opts[k]:
        if pd / n <= P_PART_MAX:
            return n, e
    return opts[k][-1]


def cap_tols(lad, st, sm):
    out = []
    for j, a in enumerate(lad):
        for kk in kinds([a]):
            if kk == "C":
                if j == 0:
                    out.append(0.05)
                    continue
                p = cap_part(a[-1], sm[j][0], st[j][0])
                out.append(p[1]["tol_rel"] if p else 0.05)
    return out


def run_k(args):
    """One band, one number of sections: design, realise, Monte Carlo."""
    name, flo, fhi, k = args
    flo, fhi = flo * 1e6, fhi * 1e6
    out = []
    for k_, c1, lad1 in design(name, flo, fhi, (k,)):
        lad, strings = realise(name, flo, fhi, lad1)
        st = stress(lad, flo, fhi)
        sm = stress(lad, flo, fhi, vswr=1.0)
        nom, worst = mc(name, lad, strings, flo, fhi, cap_tols(lad, st, sm))
        ok = worst["RL"] >= RL - 3.0 and worst["A2"] >= a2_for(name) and worst["A3"] >= A3
        out.append({"k": k_, "lad": lad, "strings": strings, "nom": nom, "worst": worst,
                    "ok": ok, "nparts": sum(len(s) for s in strings), "stress": st,
                    "stress_matched": sm})
    return out


def run(args, results=None):
    name, flo, fhi = args
    if results is None:
        results = [r for k in (3, 4, 5) for r in run_k((name, flo, fhi, k))]
    flo, fhi = flo * 1e6, fhi * 1e6
    good = [r for r in results if r["ok"]]
    sel = (min(good, key=lambda r: (r["nparts"], -r["worst"]["A2"])) if good
           else max(results, key=lambda r: r["worst"]["A2"]))
    lad, st, sm = sel["lad"], sel["stress"], sel["stress_matched"]
    caps, inds, si = [], [], 0
    fmid = math.sqrt(flo * fhi)
    for j, (arm, s, s0) in enumerate(zip(lad, st, sm)):
        if arm[0] in ("sL", "sLC"):
            parts = sel["strings"][si]; si += 1
            inds.append({"arm": j, "L_nH": round(arm[1] * 1e9, 1), "string_nH": parts,
                         "mpn": [AIR_MPN[p] for p in parts], "jlc": [AIR_CODE[p] for p in parts],
                         "Irms_A": round(s[2], 2),
                         "min_part_rating_A": min(IRMS[p] for p in parts),
                         "current_ok": bool(min(IRMS[p] for p in parts) >= IRMS_DERATE * s[2])})
        if arm[0] in ("pC", "sC", "sLC"):
            C = arm[-1]
            pd = s[1] ** 2 * esr_cap(C, fmid)
            cp = cap_part(C, s0[0], s[0], pd) if j else None
            c = {"arm": j, "pos": arm[0], "C_pF": round(C * 1e12, 2),
                 "Vpk_matched": round(s0[0], 1), "Vpk": round(s[0], 1),
                 "Irms_A": round(s[1], 2), "P_est_W": round(pd, 3),
                 "parallel_parts": (cp[0] if cp else None) if j else DCBLOCK_PART["count"],
                 "P_per_part_W": round(pd / ((cp[0] if cp else 1) if j else DCBLOCK_PART["count"]), 3),
                 "part": ({"mpn": cp[1]["mpn"], "jlc": cp[1]["jlc"], "C_pF_each": cp[1]["pf"],
                           "volt": cp[1]["volt"], "pkg": cp[1]["pkg"], "stock": cp[1]["stock"]}
                          if cp else None) if j else None,
                 "rating_V": rating(s0[0], s[0]) if j else DCBLOCK_PART["rating_V"],
                 "tol": (cp[1]["tol_rel"] if cp else None) if j else 0.05}
            if j == 0:
                c.update({"dc_block": DCBLOCK_PART,
                          "note": "DC block. It also has the drain DC voltage (13.6 V) and "
                                  "the drain swing across it. Rating 100 V."})
            caps.append(c)
    return {
        "name": name, "band_MHz": [flo / 1e6, fhi / 1e6], "R_PA_ohm": R_PA,
        "k_sections": sel["k"],
        "targets": {"RL_dB": RL, "A2_dB": a2_for(name), "A3_dB": A3},
        "meets_targets_mc": bool(sel["ok"]),
        "nominal": {k: round(v, 2) for k, v in sel["nom"].items()},
        "mc_worst": {k: round(v, 2) for k, v in sel["worst"].items()},
        "strings_nH": sel["strings"], "parts": sel["nparts"], "inductors": inds,
        "capacitors": caps, "ladder": [list(a) for a in lad], "fmt": fmt(lad),
        "alternatives": [{"k": r["k"], "parts": r["nparts"], "ok": bool(r["ok"]),
                          "mc_worst": {k: round(v, 2) for k, v in r["worst"].items()}}
                         for r in results],
    }


def safe_run_k(args):
    import traceback
    try:
        return args, run_k(args)
    except Exception:
        return args, traceback.format_exc()


if __name__ == "__main__":
    argv = sys.argv[1:]
    if "--rpa" in argv:
        i = argv.index("--rpa")
        argv = argv[:i] + argv[i + 2:]
    jobs = [b for b in BANDS if not argv or b[0] in argv]
    kjobs = [b + (k,) for b in jobs for k in (3, 4, 5)]
    with Pool(min(len(kjobs), 30)) as pool:
        kres = pool.map(safe_run_k, kjobs, chunksize=1)
    out = []
    for b in jobs:
        rr = []
        for a, r in kres:
            if a[:3] != b:
                continue
            if isinstance(r, str):
                print(b[0], a[3], r, flush=True)
            else:
                rr += r
        if rr:
            out.append(run(b, rr))
    for q in out:
        if "error" in q:
            print(q["name"], q["error"], flush=True)
    out = [q for q in out if "error" not in q]
    total = 0
    for q in out:
        total += q["parts"]
        print(f"{q['name']:7s} k={q['k_sections']} ok={q['meets_targets_mc']} parts={q['parts']}  "
              f"nom {q['nominal']}  MC worst {q['mc_worst']}\n    {q['fmt']}\n"
              f"    strings {q['strings_nH']}  L Irms {[i['Irms_A'] for i in q['inductors']]}\n"
              f"    caps (pF, Vpk, Irms, P W, rating) "
              f"{[(c['C_pF'], c['Vpk'], c['Irms_A'], c['P_est_W'], c['rating_V']) for c in q['capacitors']]}\n"
              f"    alternatives {q['alternatives']}", flush=True)
    print("total inductor parts:", total)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pa_lpf_real.json")
    old = {}
    if argv and os.path.exists(path):
        old = {q["name"]: q for q in json.load(open(path)) if q.get("R_PA_ohm") == R_PA}
    # part merges of merge.py (PLAN.md S8, part_merges.json)
    import merge
    for q in out:
        try:
            q = merge.pa_apply(q)
        except SystemExit as e:
            print(f"WARNING {q['name']}: part merges not applied ({e}); "
                  "run merge.py --search-pa again", flush=True)
        old[q["name"]] = q
    json.dump([old[b[0]] for b in BANDS if b[0] in old], open(path, "w"), indent=1, default=float)
