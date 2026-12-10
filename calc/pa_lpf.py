#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""PA low-pass filter bank: elliptic (Cauer) synthesis by optimisation.

Topology (pi, odd order N):  C1, L2||C2, C3, L4||C4, C5 [, L6||C6, C7]
The series arms are parallel LC tanks. Each tank puts a transmission zero
(notch) in the stop band.

Targets per filter:
  - pass band (band edges of the amateur bands in the group): S11 <= -20 dB
  - 2nd harmonic of the lowest band frequency and up: attenuation >= A2
  - 3rd harmonic and up: attenuation >= A3
The push-pull final stage suppresses even harmonics. A3 is the hard target.

Secondary objective: minimum total inductance. In the lower bands each
inductor is a series string of 500 nH air-core parts, so total inductance
sets the part count and the board area.

Inductor model: constant Q = QL (air core). Capacitor Q = QC (C0G).
"""
import math, sys, json
import numpy as np
from scipy.optimize import minimize
sys.path.insert(0, __import__("os").path.dirname(__file__))
from ladder import s21_s11, rebuild, values, snap, monte_carlo, E24

QL, QC = 100.0, 1000.0
UNIT_L = 500e-9          # one XR2929SQ-501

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
A2 = 30.0   # dB at 2 x f_low and above
A3 = 45.0   # dB at 3 x f_low and above


def initial(order, fc):
    """Chebyshev 0.1 dB starting values, small notch capacitors."""
    g = {5: [1.1468, 1.3712, 1.9750, 1.3712, 1.1468],
         7: [1.1811, 1.4228, 2.0966, 1.5733, 2.0966, 1.4228, 1.1811]}[order]
    w = 2 * math.pi * fc
    lad = []
    for i, gi in enumerate(g):
        if i % 2 == 0:
            lad.append(("pC", gi / (w * 50)))
        else:
            L = gi * 50 / w
            # notch near 2.5 x fc to start
            C = 1 / ((2 * math.pi * 2.5 * fc) ** 2 * L)
            lad.append(("sLC", L, C))
    return lad


def cost(x, lad0, fpass, fstop2, fstop3, wl):
    lad = rebuild(lad0, np.exp(x))
    s21p, s11p = s21_s11(lad, fpass, ql=QL, qc=QC)
    s21a, _ = s21_s11(lad, fstop2, ql=QL, qc=QC)
    s21b, _ = s21_s11(lad, fstop3, ql=QL, qc=QC)
    pen = np.sum(np.maximum(s11p + 20.0, 0) ** 2)
    pen += np.sum(np.maximum(s21a + A2, 0) ** 2)
    pen += np.sum(np.maximum(s21b + A3, 0) ** 2)
    ltot = sum(a[1] for a in lad if a[0] == "sLC")
    return pen + wl * ltot / 1e-6


def design(name, flo, fhi, order):
    flo, fhi = flo * 1e6, fhi * 1e6
    fpass = np.linspace(flo, fhi, 41)
    fstop2 = np.linspace(2 * flo, 3 * flo, 41)
    fstop3 = np.geomspace(3 * flo, 12 * fhi, 120)
    lad0 = initial(order, fhi * 1.12)
    x0 = np.log(values(lad0))
    best = None
    for wl in (0.0, 0.002, 0.01):
        r = minimize(cost, x0 if best is None else best.x,
                     args=(lad0, fpass, fstop2, fstop3, wl),
                     method="Nelder-Mead",
                     options={"maxiter": 40000, "xatol": 1e-6, "fatol": 1e-9})
        lad = rebuild(lad0, np.exp(r.x))
        ok = check(lad, fpass, fstop2, fstop3)
        if ok:
            best = r
    if best is None:
        return None
    return rebuild(lad0, np.exp(best.x))


def check(lad, fpass, fstop2, fstop3, margin=0.0):
    s21p, s11p = s21_s11(lad, fpass, ql=QL, qc=QC)
    s21a, _ = s21_s11(lad, fstop2, ql=QL, qc=QC)
    s21b, _ = s21_s11(lad, fstop3, ql=QL, qc=QC)
    return (s11p.max() <= -20 + margin and s21a.max() <= -A2 + margin
            and s21b.max() <= -A3 + margin)


def summary(name, flo, fhi, lad):
    flo, fhi = flo * 1e6, fhi * 1e6
    fpass = np.linspace(flo, fhi, 41)
    s21p, s11p = s21_s11(lad, fpass, ql=QL, qc=QC)
    f2 = np.linspace(2 * flo, 3 * flo, 41)
    f3 = np.geomspace(3 * flo, 12 * fhi, 120)
    a2 = -s21_s11(lad, f2, ql=QL, qc=QC)[0].max()
    a3 = -s21_s11(lad, f3, ql=QL, qc=QC)[0].max()
    ls = [a[1] for a in lad if a[0] == "sLC"]
    nunits = [L / UNIT_L for L in ls]
    return {
        "name": name, "order": len(lad),
        "IL_max_dB": round(-s21p.min(), 3), "S11_max_dB": round(s11p.max(), 1),
        "A2_min_dB": round(a2, 1), "A3_min_dB": round(a3, 1),
        "L_uH": [round(L * 1e6, 4) for L in ls],
        "L_units_500nH": [round(n, 2) for n in nunits],
        "C_pF": [round(a[-1] * 1e12, 1) for a in lad],
        "ladder": [list(a) for a in lad],
    }


if __name__ == "__main__" and len(sys.argv) == 1:
    out = []
    for name, flo, fhi in BANDS:
        res = None
        for order in (5, 7):
            lad = design(name, flo, fhi, order)
            if lad is not None:
                res = summary(name, flo, fhi, lad)
                break
        if res is None:
            print(f"{name}: no design meets the targets")
            continue
        out.append(res)
        print(f"{name:7s} N={res['order']}  IL {res['IL_max_dB']:.2f} dB  "
              f"S11 {res['S11_max_dB']:.1f} dB  A2 {res['A2_min_dB']:.1f}  "
              f"A3 {res['A3_min_dB']:.1f}  L uH {res['L_uH']}  "
              f"units {res['L_units_500nH']}")
    json.dump(out, open(__file__.replace(".py", ".json"), "w"), indent=1)


# ---------------------------------------------------------------------------
# Realisation: inductor strings, capacitor values, tolerance.
# ---------------------------------------------------------------------------
# Available air-core parts in JLC stock (nH). XR2929SQ: 360/390/430/500.
# Coilcraft 1812SMS: 22..120 nH used as small trims and for the high bands.
AIR = [500, 430, 390, 360, 120, 100, 82, 68, 56, 47, 33, 22]


def string_for(L_nH, max_parts=12):
    """Greedy series string: as many 500 nH as fit, then the best trim pair."""
    best = None
    for n500 in range(0, max_parts + 1):
        rest = L_nH - 500 * n500
        if rest < -60:
            break
        for a in [0] + AIR[1:]:
            for b in [0] + AIR[1:]:
                tot = 500 * n500 + a + b
                parts = n500 + (a > 0) + (b > 0)
                err = abs(tot - L_nH)
                bad = err > 0.02 * L_nH
                key = (bad, err if bad else 0.0, parts, err)
                if best is None or key < best[0]:
                    best = (key, [500] * n500 + [v for v in (a, b) if v], tot)
    return best[1], best[2]


def realise(res, cap_series=E24):
    """Quantise the inductors, re-optimise the capacitors, snap them."""
    name = res["name"]
    flo, fhi = [b for b in BANDS if b[0] == name][0][1:]
    flo, fhi = flo * 1e6, fhi * 1e6
    lad = [tuple(a) for a in res["ladder"]]
    strings = []
    for i, a in enumerate(lad):
        if a[0] == "sLC":
            parts, tot = string_for(a[1] * 1e9)
            strings.append(parts)
            lad[i] = ("sLC", tot * 1e-9, a[2])
    fpass = np.linspace(flo, fhi, 41)
    f2 = np.linspace(2 * flo, 3 * flo, 41)
    f3 = np.geomspace(3 * flo, 12 * fhi, 120)

    # optimise capacitors only, inductors fixed
    cidx = [(i, len(a) - 1) for i, a in enumerate(lad)]

    def pack(lad_):
        return np.log([lad_[i][j] for i, j in cidx])

    def unpack(x):
        l2 = [list(a) for a in lad]
        for (i, j), v in zip(cidx, np.exp(x)):
            l2[i][j] = v
        return [tuple(a) for a in l2]

    def c(x):
        l2 = unpack(x)
        s21p, s11p = s21_s11(l2, fpass, ql=QL, qc=QC)
        s21a, _ = s21_s11(l2, f2, ql=QL, qc=QC)
        s21b, _ = s21_s11(l2, f3, ql=QL, qc=QC)
        # 2 dB margin on each target
        return (np.sum(np.maximum(s11p + 22.0, 0) ** 2)
                + np.sum(np.maximum(s21a + A2 + 2, 0) ** 2)
                + np.sum(np.maximum(s21b + A3 + 2, 0) ** 2))

    r = minimize(c, pack(lad), method="Nelder-Mead",
                 options={"maxiter": 20000, "xatol": 1e-7, "fatol": 1e-10})
    lad = unpack(r.x)
    # snap each capacitor to the nearest E24 value (C0G, +-2 %)
    lad = [tuple([a[0]] + [a[1]] + ([snap(a[2], cap_series)] if len(a) > 2 else []))
           if a[0] == "sLC" else (a[0], snap(a[1], cap_series)) for a in lad]
    ok = check(lad, fpass, f2, f3)
    s21p, s11p = s21_s11(lad, fpass, ql=QL, qc=QC)
    a2 = -s21_s11(lad, f2, ql=QL, qc=QC)[0].max()
    a3 = -s21_s11(lad, f3, ql=QL, qc=QC)[0].max()
    # Monte Carlo: string of N parts at +-5 % each averages to about 5 %/sqrt(N);
    # use the worst string (smallest N) for all inductors, conservative.
    nmin = min(len(s) for s in strings)
    tol_l = 0.05 / math.sqrt(nmin)
    lo21, _, _ = monte_carlo(lad, fpass, tol_l=tol_l, tol_c=0.02, n=400, ql=QL, qc=QC)
    lo2, _, hi2 = monte_carlo(lad, f2, tol_l=tol_l, tol_c=0.02, n=400, ql=QL, qc=QC)
    lo3, _, hi3 = monte_carlo(lad, f3, tol_l=tol_l, tol_c=0.02, n=400, ql=QL, qc=QC)
    return {
        "name": name, "ok_nominal": bool(ok),
        "IL_max_dB": round(-s21p.min(), 2), "S11_max_dB": round(s11p.max(), 1),
        "A2_dB": round(a2, 1), "A3_dB": round(a3, 1),
        "MC_IL_worst_dB": round(-lo21.min(), 2),
        "MC_A2_worst_dB": round(-hi2.max(), 1), "MC_A3_worst_dB": round(-hi3.max(), 1),
        "strings_nH": strings, "parts": sum(len(s) for s in strings),
        "C_pF": [round((a[2] if a[0] == "sLC" else a[1]) * 1e12, 1) for a in lad],
        "ladder": [list(a) for a in lad],
    }


def realise_all():
    res = json.load(open(__file__.replace(".py", ".json")))
    out = []
    for r in res:
        q = realise(r)
        out.append(q)
        print(f"{q['name']:7s} ok={q['ok_nominal']}  IL {q['IL_max_dB']} dB  "
              f"S11 {q['S11_max_dB']}  A2 {q['A2_dB']}  A3 {q['A3_dB']}  | MC worst: "
              f"IL {q['MC_IL_worst_dB']} A2 {q['MC_A2_worst_dB']} A3 {q['MC_A3_worst_dB']}"
              f"  | {q['parts']} inductors {q['strings_nH']}  C pF {q['C_pF']}")
    print("total inductor parts:", sum(q["parts"] for q in out))
    json.dump(out, open(__file__.replace(".py", "_real.json"), "w"), indent=1)
if __name__ == "__main__" and "--real" in sys.argv:
    realise_all()


# ---------------------------------------------------------------------------
# Discrete realisation: realisable inductor strings and E24 capacitors.
# ---------------------------------------------------------------------------
def string_options(L_nH, spread=0.15, max_parts=12):
    """All distinct string totals within +-spread of L_nH, fewest parts first."""
    opts = {}
    for n500 in range(0, max_parts + 1):
        for a in [0] + AIR[1:]:
            for b in [0] + AIR[1:]:
                if a and b and b > a:
                    continue
                tot = 500 * n500 + a + b
                if abs(tot - L_nH) <= spread * L_nH and tot > 0:
                    parts = n500 + (a > 0) + (b > 0)
                    s = [500] * n500 + [v for v in (a, b) if v]
                    if tot not in opts or parts < len(opts[tot]):
                        opts[tot] = s
    return opts


def e24_neighbours(c, k=2):
    d = math.floor(math.log10(c))
    allv = sorted(m * 10 ** dd for dd in (d - 1, d, d + 1) for m in E24)
    i = min(range(len(allv)), key=lambda j: abs(math.log(allv[j] / c)))
    return allv[max(0, i - k): i + k + 1]


def penalty(lad, fpass, f2, f3, m=1.5):
    s21p, s11p = s21_s11(lad, fpass, ql=QL, qc=QC)
    s21a, _ = s21_s11(lad, f2, ql=QL, qc=QC)
    s21b, _ = s21_s11(lad, f3, ql=QL, qc=QC)
    return (np.sum(np.maximum(s11p + 20 + m, 0) ** 2)
            + np.sum(np.maximum(s21a + A2 + m, 0) ** 2)
            + np.sum(np.maximum(s21b + A3 + m, 0) ** 2))


def realise_discrete(res):
    import itertools
    name = res["name"]
    flo, fhi = [b for b in BANDS if b[0] == name][0][1:]
    flo, fhi = flo * 1e6, fhi * 1e6
    fpass = np.linspace(flo, fhi, 41)
    f2 = np.linspace(2 * flo, 3 * flo, 41)
    f3 = np.geomspace(3 * flo, 12 * fhi, 120)
    lad0 = [tuple(a) for a in res["ladder"]]
    li = [i for i, a in enumerate(lad0) if a[0] == "sLC"]
    lopts = [sorted(string_options(lad0[i][1] * 1e9).items(),
                    key=lambda kv: abs(kv[0] - lad0[i][1] * 1e9))[:6] for i in li]
    best = None
    for combo in itertools.product(*lopts):
        lad = list(lad0)
        for i, (tot, s) in zip(li, combo):
            lad[i] = ("sLC", tot * 1e-9, lad0[i][2])
        cidx = [(i, len(a) - 1) for i, a in enumerate(lad)]

        def unpack(x, lad=lad, cidx=cidx):
            l2 = [list(a) for a in lad]
            for (i, j), v in zip(cidx, np.exp(x)):
                l2[i][j] = v
            return [tuple(a) for a in l2]

        r = minimize(lambda x: penalty(unpack(x), fpass, f2, f3),
                     np.log([lad[i][j] for i, j in cidx]), method="Nelder-Mead",
                     options={"maxiter": 6000, "xatol": 1e-6, "fatol": 1e-10})
        lad = unpack(r.x)
        # coordinate descent over E24 neighbours
        cur = [tuple([a[0], a[1], snap(a[2])]) if a[0] == "sLC" else (a[0], snap(a[1]))
               for a in lad]
        p = penalty(cur, fpass, f2, f3)
        for _ in range(4):
            improved = False
            for i, j in cidx:
                for v in e24_neighbours(cur[i][j]):
                    t = [list(a) for a in cur]; t[i][j] = v; t = [tuple(a) for a in t]
                    pt = penalty(t, fpass, f2, f3)
                    if pt < p - 1e-12:
                        cur, p, improved = t, pt, True
            if not improved:
                break
        parts = sum(len(s) for _, s in combo)
        key = (p > 1e-9, p, parts)
        if best is None or key < best[0]:
            best = (key, cur, [s for _, s in combo])
    (_, p, parts), lad, strings = best
    nmin = min(len(s) for s in strings)
    tol_l = 0.05 / math.sqrt(nmin)
    s21p, s11p = s21_s11(lad, fpass, ql=QL, qc=QC)
    a2 = -s21_s11(lad, f2, ql=QL, qc=QC)[0].max()
    a3 = -s21_s11(lad, f3, ql=QL, qc=QC)[0].max()
    lo21, _, _ = monte_carlo(lad, fpass, tol_l=tol_l, tol_c=0.02, n=400, ql=QL, qc=QC)
    _, _, hi2 = monte_carlo(lad, f2, tol_l=tol_l, tol_c=0.02, n=400, ql=QL, qc=QC)
    _, _, hi3 = monte_carlo(lad, f3, tol_l=tol_l, tol_c=0.02, n=400, ql=QL, qc=QC)
    # S11 Monte Carlo
    rng = np.random.default_rng(2); s11w = -99
    for _ in range(300):
        l2 = []
        for a in lad:
            if a[0] == "sLC":
                l2.append(("sLC", a[1] * (1 + rng.uniform(-tol_l, tol_l)),
                           a[2] * (1 + rng.uniform(-0.02, 0.02))))
            else:
                l2.append((a[0], a[1] * (1 + rng.uniform(-0.02, 0.02))))
        s11w = max(s11w, s21_s11(l2, fpass, ql=QL, qc=QC)[1].max())
    return {
        "name": name, "meets_targets_with_margin": bool(p <= 1e-9),
        "IL_max_dB": round(-s21p.min(), 2), "S11_max_dB": round(s11p.max(), 1),
        "A2_dB": round(a2, 1), "A3_dB": round(a3, 1),
        "MC_IL_worst_dB": round(-lo21.min(), 2), "MC_S11_worst_dB": round(s11w, 1),
        "MC_A2_worst_dB": round(-hi2.max(), 1), "MC_A3_worst_dB": round(-hi3.max(), 1),
        "strings_nH": strings, "parts": sum(len(s) for s in strings),
        "C_pF": [round((a[2] if a[0] == "sLC" else a[1]) * 1e12, 2) for a in lad],
        "ladder": [list(a) for a in lad],
    }


if __name__ == "__main__" and "--discrete" in sys.argv:
    res = json.load(open(__file__.replace(".py", ".json")))
    out = []
    for r in res:
        q = realise_discrete(r)
        out.append(q)
        print(f"{q['name']:7s} margin_ok={q['meets_targets_with_margin']}  IL {q['IL_max_dB']}  "
              f"S11 {q['S11_max_dB']}  A2 {q['A2_dB']}  A3 {q['A3_dB']} | MC worst: IL "
              f"{q['MC_IL_worst_dB']} S11 {q['MC_S11_worst_dB']} A2 {q['MC_A2_worst_dB']} "
              f"A3 {q['MC_A3_worst_dB']} | {q['parts']} L {q['strings_nH']} C pF {q['C_pF']}")
    print("total inductor parts:", sum(q["parts"] for q in out))
    json.dump(out, open(__file__.replace(".py", "_real.json"), "w"), indent=1)
