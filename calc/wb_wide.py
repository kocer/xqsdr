#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Wide RX path filter (sheet 06, user decision 2026-12-11): 50 MHz - 4 GHz.

A PE42420 pair around the RX SKY13418 sub-band bank selects the bank or the
wide path (WBRX_WIDE_SEL). The wide path has one LC filter: a high-pass that
keeps the HF band (<= 30 MHz) away from the mixer and a low-pass above 4 GHz.
The wide path has no image filter: the image (f -+ 2 IF) is in the pass band
and gets no rejection (only the LNA gain slope, a few dB). The software
removes images with two LO settings (dual-LO scan, firmware/NOTES.md 3.12).

Mask (WIDE_MASK):
  pass 50-4000 MHz: IL <= 2.0 dB, RL >= 12 dB (Monte Carlo: IL <= 2.5 dB,
       RL >= 10 dB at the 5 % point). The loss is at the 50 MHz edge only
       (0.1-0.5 dB from 100 MHz to 4 GHz); the filter is behind both LNAs,
       so the loss adds little noise figure.
  stop 1-20 MHz >= 40 dB, 20-30 MHz >= 25 dB (HF and 27 MHz CB at the mixer;
       LNA1 is in front of the switch and passes HF), 6.0-7.5 GHz >= 12 dB
       (the 0402 part models are not reliable above 6 GHz: only a modest
       goal).
  A first run with IL 1.5 dB / 45 dB / 30 dB / 15 dB had no candidate that
  met the Monte Carlo mask (best: HP7e + LP5c, 5 inductors, margin -0.8 dB); a 30 MHz stop band next to a 50 MHz pass-band edge with
  Q 25-40 inductors costs loss at the edge.

Method (as calc/wb_filters.py, with log-spaced grids because the pass band
covers 6 octaves):
  1. Start ladders: elliptic or Chebyshev high-pass (calc/synth.py
     prototypes, dual T form) + Chebyshev low-pass (pi form).
  2. Least-squares refinement of all values with the wb_filters.py part
     models (Env: inductor Q and SRF, capacitor ESR and ESL 0.35 nH, pad
     0.06 pF per node, via 0.2 nH per shunt branch).
  3. Inductors snapped to stocked values (LQW15AN_80 0402 up to 47 nH,
     LQW18AN_80 0603 above), refinement of the capacitors, snap to stocked
     0402 C0G values (GJM1555 to 47 pF, CC0402 F grade above), coordinate
     search over the neighbour values.
  4. Monte Carlo (wb_filters.mc_envs): L tolerance, C tolerance, Q x0.8-1.2;
     a second run with the layout parasitics (pad 0.03-0.12 pF, via
     0.1-0.35 nH, ESL x0.8-1.2).

Usage: python3 wb_wide.py [--quick]    writes wb_wide.json (read by
hardware/main/gen_06_wb_rx.py; do not copy values by hand).
"""
import json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wb_filters as WB                                  # noqa: E402
from synth import ellip_proto, cheby_proto, hp_ladder, lp_ladder   # noqa: E402

M, G = 1e6, 1e9
QUICK = "--quick" in sys.argv
NMC = 200 if QUICK else 1000

WIDE_MASK = {"pass": (50 * M, 4000 * M), "il": 2.0, "rl": 12.0,
             "il_mc": 2.5, "rl_mc": 10.0,
             "stop": [(1 * M, 20 * M, 40.0), (20 * M, 30 * M, 25.0), (6.0 * G, 7.5 * G, 12.0)]}

# Inductors: one table, LQW15AN_80 (0402) up to 47 nH, LQW18AN_80 (0603)
# from 56 nH (wb_filters.py data). Fields: L nH, Q min, DCR, SRF GHz, LCSC,
# tolerance, MPN, size.
ROWS = []
for r in WB.LQW15AN80:
    ROWS.append(tuple(r[:5]) + (0.02, WB.IND["LQW15AN80"].mpn(r[0] * 1e-9), "0402"))
for r in WB.LQW18AN80:
    if r[0] > 47:
        ROWS.append(tuple(r[:5]) + (0.02, WB.IND["LQW18AN80"].mpn(r[0] * 1e-9), "0603"))
IND = WB.Ind(ROWS, "LQW_MIX")

# Capacitors: GJM1555 (wb_filters.GJM) up to 47 pF, then CC0402 C0G F grade
# (JLC stock >= 2000 on 2026-12-10, jlc_cache.json; most codes are already
# on the board in the HF filters). value pF -> (MPN, LCSC, tolerance).
CBIG = {
    56: ("CC0402FRNPO9BN560", "C526981", 0.01), 82: ("CC0402FRNPO9BN820", "C526982", 0.01),
    100: ("CC0402FRNPO9BN101", "C327198", 0.01), 120: ("CC0402FRNPO9BN121", "C541468", 0.01),
    150: ("CC0402FRNPO9BN151", "C541469", 0.01), 180: ("CC0402FRNPO9BN181", "C541470", 0.01),
    220: ("CC0402FRNPO9BN221", "C326765", 0.01), 270: ("CC0402FRNPO9BN271", "C541471", 0.01),
    330: ("CC0402FRNPO9BN331", "C541473", 0.01), 390: ("CC0402FRNPO9BN391", "C541474", 0.01),
    470: ("CC0402FRNPO9BN471", "C513551", 0.01), 560: ("CC0402FRNPO9BN561", "C5182456", 0.01),
    680: ("CC0402FRNPO9BN681", "C5182457", 0.01),
}
CALL = sorted(WB.CVALS + [v * 1e-12 for v in CBIG])


def cpart(C):
    pf = round(C * 1e12, 1)
    if pf in WB.GJM:
        mpn, code, t = WB.GJM[pf]
        return mpn, code, t if t < 1e-9 else t * C
    mpn, code, t = CBIG[int(round(C * 1e12))]
    return mpn, code, t * C


# mc_envs uses wb_filters.c_abs_tol: patch it for the CBIG values (same
# tolerance rule: F grade 1 %)
_c_abs = WB.c_abs_tol
WB.c_abs_tol = lambda C: cpart(C)[2] if round(C * 1e12) in CBIG else _c_abs(C)

FP = np.geomspace(WIDE_MASK["pass"][0], WIDE_MASK["pass"][1], 61)
FS = [(np.geomspace(a, b, 15), att) for a, b, att in WIDE_MASK["stop"]]


def conv(lad):
    """synth.py arm names -> wb_filters.py arm names."""
    m = {"pLC": "pLsC", "sLC": "sLpC"}
    return [(m.get(a[0], a[0]),) + tuple(a[1:]) for a in lad]


def resid(lad, env, margin=(0.3, 2.0, 3.0)):
    s21, s11 = WB.sparams(lad, FP, env)
    a, r = WB.db(s21), WB.db(s11)
    out = [np.maximum(-a - (WIDE_MASK["il"] - margin[0]), 0) * 3,
           np.maximum(r + WIDE_MASK["rl"] + margin[1], 0),
           0.1 * (-a)]
    for f, att in FS:
        s, _ = WB.sparams(lad, f, env)
        out.append(0.5 * np.maximum(WB.db(s) + att + margin[2], 0))
    return np.concatenate(out)


def refine(lad0, only_c=False, nfev=4000):
    from scipy.optimize import least_squares
    env = WB.Env(IND)
    ks = WB.kinds(lad0)
    v0 = WB.values(lad0)
    free = [i for i, k in enumerate(ks) if k == "C" or not only_c]
    lo = [math.log(2.4e-9) if ks[i] == "L" else math.log(0.3e-12) for i in free]
    hi = [math.log(390e-9) if ks[i] == "L" else math.log(680e-12) for i in free]
    x0 = np.clip(np.log([v0[i] for i in free]), np.array(lo) + 1e-6, np.array(hi) - 1e-6)

    def build(x):
        v = list(v0)
        for i, xx in zip(free, x):
            v[i] = math.exp(xx)
        return WB.rebuild(lad0, v)
    r = least_squares(lambda x: resid(build(x), env), x0, bounds=(lo, hi), max_nfev=nfev,
                      x_scale=0.3)
    return build(r.x)


def score(lad, env=None):
    r = resid(lad, env or WB.Env(IND), margin=(0.0, 0.0, 0.0))
    return float(r @ r)


def snap(lad):
    out = []
    for v, k in zip(WB.values(lad), WB.kinds(lad)):
        pool = IND.values if k == "L" else CALL
        out.append(min(pool, key=lambda x: abs(math.log(x / v))))
    return WB.rebuild(lad, out)


def neighbours(v, k, n=2):
    pool = IND.values if k == "L" else CALL
    i = min(range(len(pool)), key=lambda j: abs(math.log(pool[j] / v)))
    return pool[max(0, i - n): i + n + 1]


def realise(lad):
    lad = snap(refine(snap(lad), only_c=True))
    ks = WB.kinds(lad)
    vals = WB.values(lad)
    c0 = score(lad)
    for _ in range(6):
        better = False
        for i, k in enumerate(ks):
            for v in neighbours(vals[i], k):
                t = list(vals); t[i] = v
                ct = score(WB.rebuild(lad, t))
                if ct < c0 - 1e-9:
                    vals, c0, better = t, ct, True
        if not better:
            break
    return WB.rebuild(lad, vals)


def mc_report(lad, n=NMC):
    rep = {"mc_runs": n}
    for tag, par in (("mc", False), ("sens", True)):
        envs = WB.mc_envs(lad, IND, n if tag == "mc" else max(n // 3, 20), seed=23,
                          parasitics=par)
        il, rl, st = [], [], [[] for _ in FS]
        for e in envs:
            s21, s11 = WB.sparams(lad, FP, e)
            il.append(float(-WB.db(s21).min()))
            rl.append(float(-WB.db(s11).max()))
            for j, (f, _) in enumerate(FS):
                st[j].append(float(-WB.db(WB.sparams(lad, f, e)[0]).max()))
        if tag == "mc":
            rep.update(il_nom=il[0], rl_nom=rl[0], stop=[])
            for (a, b, att), s in zip(WIDE_MASK["stop"], st):
                rep["stop"].append({"band_MHz": (a / M, b / M), "goal": att,
                                    "att_nom": s[0], "att_mc": min(s)})
        else:
            for j, s in enumerate(st):
                rep["stop"][j]["att_sens"] = min(s)
        rep[f"il_{tag}"] = max(il)
        rep[f"rl_{tag}"] = float(np.percentile(rl, 5))
    rep["pass_mc"] = bool(rep["il_mc"] <= WIDE_MASK["il_mc"] and rep["rl_mc"] >= WIDE_MASK["rl_mc"]
                          and all(s["att_mc"] >= s["goal"] for s in rep["stop"]))
    rep["pass_nom"] = bool(rep["il_nom"] <= WIDE_MASK["il"] and rep["rl_nom"] >= WIDE_MASK["rl"]
                           and all(s["att_nom"] >= s["goal"] for s in rep["stop"]))
    return rep


def candidates():
    out = []
    for nh, kind, rs in ((5, "e", 40), (5, "e", 50), (7, "c", 0), (5, "c", 0), (7, "e", 50)):
        for fh in (40 * M, 44 * M):
            proto = ellip_proto(nh, 0.1, rs) if kind == "e" else cheby_proto(nh, 0.1)
            if proto is None:
                continue
            hp = hp_ladder(proto, fh)
            for nl, fl in ((3, 4.8 * G), (5, 4.8 * G), (3, 5.5 * G)):
                lp = lp_ladder(cheby_proto(nl, 0.1), fl)
                out.append((f"HP{nh}{kind}{rs or ''}@{fh/M:.0f}M+LP{nl}c@{fl/G:.1f}G",
                            conv(hp + lp)))
    return out


def one(args):
    label, lad0 = args
    try:
        lad = realise(refine(lad0))
        rep = mc_report(lad, 120 if not QUICK else 60)
    except Exception as e:          # one bad start must not stop the run
        return {"label": label, "error": repr(e)}
    return {"label": label, "ladder": [list(a) for a in lad], "report": rep,
            "nL": WB.counts(lad)[0], "nC": WB.counts(lad)[1]}


def margin(rep):
    m = [WIDE_MASK["il_mc"] - rep["il_mc"], rep["rl_mc"] - WIDE_MASK["rl_mc"]]
    m += [s["att_mc"] - s["goal"] for s in rep["stop"]]
    return min(m)


def components(lad):
    out = []
    for i, arm in enumerate(lad):
        for v, k in zip(arm[1:], WB.KINDS[arm[0]]):
            if k == "L":
                r = IND.row(v)
                out.append({"arm": i, "pos": arm[0], "type": "L", "value_nH": r[0],
                            "mpn": r[6], "jlc": r[4], "size": r[7], "tol": r[5]})
            else:
                mpn, code, t = cpart(v)
                out.append({"arm": i, "pos": arm[0], "type": "C",
                            "value_pF": round(v * 1e12, 2), "mpn": mpn, "jlc": code,
                            "size": "0402", "tol_abs_pF": round(t * 1e12, 3)})
    return out


def response(lad):
    env = WB.Env(IND)
    rows = []
    for f in (1, 10, 20, 27, 30, 40, 45, 50, 60, 100, 145, 300, 435, 1000, 1575, 2440,
              3000, 4000, 5000, 6000, 7500):
        s21, s11 = WB.sparams(lad, np.array([f * M]), env)
        rows.append((f, round(float(-WB.db(s21)[0]), 2), round(float(-WB.db(s11)[0]), 1)))
    return rows


def main():
    from concurrent.futures import ProcessPoolExecutor
    cands = candidates()
    print(f"{len(cands)} candidates", flush=True)
    with ProcessPoolExecutor(max_workers=4) as ex:
        res = list(ex.map(one, cands))
    ok = [r for r in res if "error" not in r]
    for r in sorted(ok, key=lambda r: -margin(r["report"])):
        rp = r["report"]
        print(f"  {r['label']:28s} nL {r['nL']} nC {r['nC']} IL {rp['il_nom']:.2f}/{rp['il_mc']:.2f}"
              f" RL {rp['rl_nom']:.1f}/{rp['rl_mc']:.1f} stops "
              + " ".join(f"{s['att_nom']:.1f}/{s['att_mc']:.1f}" for s in rp["stop"])
              + f"  margin {margin(rp):+.2f}", flush=True)
    for r in res:
        if "error" in r:
            print("  error", r["label"], r["error"])
    passing = [r for r in ok if r["report"]["pass_mc"]]
    pool = passing or ok
    sel = min(pool, key=lambda r: (r["nL"] + 0.3 * r["nC"] if passing else 0,
                                   -margin(r["report"])))
    lad = [tuple(a) for a in sel["ladder"]]
    rep = mc_report(lad, NMC)
    out = {"generated_by": "calc/wb_wide.py", "mask": WIDE_MASK, "selected": sel["label"],
           "inductor_family": "LQW15AN80 (<= 47 nH, 0402) / LQW18AN80 (0603)",
           "ladder": [list(a) for a in lad], "report": rep, "components": components(lad),
           "response_nominal": response(lad),
           "candidates": [{k: v for k, v in r.items() if k != "ladder"} for r in res]}
    json.dump(out, open(os.path.join(HERE, "wb_wide.json"), "w"), indent=1, default=float)
    print(f"selected {sel['label']}: IL nom {rep['il_nom']:.2f} / MC {rep['il_mc']:.2f} / "
          f"sens {rep['il_sens']:.2f} dB, RL {rep['rl_nom']:.1f} / {rep['rl_mc']:.1f} / "
          f"{rep['rl_sens']:.1f} dB, pass MC {rep['pass_mc']}")
    for s in rep["stop"]:
        print(f"   stop {s['band_MHz']}: {s['att_nom']:.1f} / {s['att_mc']:.1f} / "
              f"{s['att_sens']:.1f} dB (goal {s['goal']})")
    for f, il, rl in out["response_nominal"]:
        print(f"   {f:6.0f} MHz  S21 -{il:6.2f} dB  RL {rl:5.1f} dB")
    for c in out["components"]:
        print("   ", c)


if __name__ == "__main__":
    main()
