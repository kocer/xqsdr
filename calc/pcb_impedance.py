#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Trace widths of the main board net classes (JLCPCB stack-up JLC06161H-2116).

Usage: python3 pcb_impedance.py          prints the table, writes pcb_impedance.json
       python3 pcb_impedance.py --check  also compares the solver with the
                                         closed-form microstrip formula

Method
------
A 2D quasi-static field solver (finite integration on a non-uniform grid):
  - Laplace equation div(eps grad V) = 0 on the cross section.
  - C   = per-unit-length capacitance with the dielectrics,
    C_0 = the same with all dielectrics replaced by air.
  - Z0 = 1 / (c * sqrt(C * C_0)), eps_eff = C / C_0.
  - Differential pairs: odd mode (+1 V / -1 V), Zdiff = 2 * Zodd.
This is the method of field solvers such as Saturn PCB, Polar Si9000 and
the JLCPCB calculator (all are 2D quasi-static). Losses and the
frequency dependence of Er are ignored (Er is the JLC 1 GHz class value).
The closed-form check is Hammerstad-Jensen microstrip with the thickness
correction (also used by the KiCad calculator); the solver agrees within
about 1 ohm for a bare microstrip (--check).

Stack-up data (source: https://jlcpcb.com/impedance, stack-up table
"JLC06161H-2116", and the JLC calculator guide,
https://jlcpcb.com/help/article/User-Guide-to-the-JLCPCB-Impedance-Calculator):
  L1 Cu 0.035 | 2116 0.127 Er 4.16 | 3313 0.0964 Er 4.1 | L2 Cu 0.0152 |
  core 0.30 Er 4.41 | L3 Cu 0.0152 | 7628 0.2084 x2 Er 4.4 | L4 Cu 0.0152 |
  core 0.30 Er 4.41 | L5 Cu 0.0152 | 3313 0.0964 | 2116 0.127 | L6 Cu 0.035
  Solder mask Er 3.8: 1.2 mil on the laminate, 0.6 mil on the copper.
  Etch: trapezoid, top width = bottom width - 0.7 mil (JLC calculator).
  Core Er: the calculator guide gives Er per core thickness (0.30 mm:
  4.41); the general table on the impedance page gives 4.6. The 4.41
  value is used; --core-er 4.6 shows the effect (about -1 ohm).

Layer use (see hardware/main/FLOORPLAN.md):
  L1 RF + components, reference L2 (GND). L3 and L4 inner signals with
  reference L2 and L5. L5 power plane (with GND fill), L6 signals.
"""
import json, math, os, sys
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

EPS0 = 8.8541878128e-12
C0 = 299792458.0
MIL = 0.0254

# Stack-up, mm. Index 0 = top.
CU_OUT, CU_IN = 0.035, 0.0152
ER_2116, ER_3313, ER_7628 = 4.16, 4.1, 4.4
H_2116, H_3313, H_7628 = 0.127, 0.0964, 0.2084
CORE_H = 0.30
CORE_ER = 4.41
MASK_ER, MASK_LAM, MASK_CU = 3.8, 1.2 * MIL, 0.6 * MIL
ETCH = 0.7 * MIL            # top width = bottom width - ETCH


def grid_1d(keys, dmin=0.002, dmax=0.04, grow=1.3):
    """Grid lines through all key points, fine near the keys."""
    keys = sorted(set(round(k, 6) for k in keys))
    pts = [keys[0]]
    for a, b in zip(keys, keys[1:]):
        left, right = [], []
        d, xa, xb = dmin, a, b
        while xb - xa > 2.5 * d:
            xa += d; xb -= d
            left.append(xa); right.append(xb)
            d = min(d * grow, dmax)
        pts += left + right[::-1] + [b]
    return np.array(sorted(set(round(p, 7) for p in pts)))


class Section:
    """Cross section: eps(x, y) per cell, conductors as node masks."""

    def __init__(self, xkeys, ykeys):
        self.x = grid_1d(xkeys)
        self.y = grid_1d(ykeys)
        self.layers = []      # (y0, y1, er)
        self.cond = []        # (name, fn(x, y) -> bool)

    def er(self, xc, yc):
        e = np.ones_like(xc)
        for y0, y1, er in self.layers:
            e = np.where((yc >= y0) & (yc < y1), er, e)
        for name, fn, er in self.extra:
            e = np.where(fn(xc, yc), er, e)
        return e

    def solve(self, volts, air=False):
        """volts: {conductor name: V}. Returns the field energy (J/m)."""
        x, y = self.x, self.y
        nx, ny = len(x), len(y)
        dx, dy = np.diff(x), np.diff(y)
        xc = (x[:-1] + x[1:]) / 2
        yc = (y[:-1] + y[1:]) / 2
        XC, YC = np.meshgrid(xc, yc, indexing="ij")
        eps = np.ones_like(XC) if air else self.er(XC, YC)   # cells (nx-1, ny-1)
        X, Y = np.meshgrid(x, y, indexing="ij")
        fixed = np.zeros((nx, ny), bool)
        val = np.zeros((nx, ny))
        for name, fn in self.cond:
            m = fn(X, Y)
            fixed |= m
            val[m] = volts.get(name, 0.0)
        idx = -np.ones((nx, ny), int)
        free = ~fixed
        idx[free] = np.arange(free.sum())
        rows, cols, data = [], [], []
        b = np.zeros(free.sum())
        edges = []
        # x-directed edges (i,j)-(i+1,j): face height from cells j-1 and j
        for j in range(ny):
            g = np.zeros(nx - 1)
            if j > 0:
                g += eps[:, j - 1] * dy[j - 1] / 2
            if j < ny - 1:
                g += eps[:, j] * dy[j] / 2
            g = g / dx
            edges.append((np.arange(nx - 1), np.full(nx - 1, j),
                          np.arange(1, nx), np.full(nx - 1, j), g))
        for i in range(nx):
            g = np.zeros(ny - 1)
            if i > 0:
                g += eps[i - 1, :] * dx[i - 1] / 2
            if i < nx - 1:
                g += eps[i, :] * dx[i] / 2
            g = g / dy
            edges.append((np.full(ny - 1, i), np.arange(ny - 1),
                          np.full(ny - 1, i), np.arange(1, ny), g))
        diag = np.zeros(free.sum())
        for i1, j1, i2, j2, g in edges:
            p, q = idx[i1, j1], idx[i2, j2]
            for a, bq, va in ((p, q, val[i2, j2]), (q, p, val[i1, j1])):
                m = a >= 0
                np.add.at(diag, a[m], g[m])
                mq = m & (bq >= 0)
                rows.append(a[mq]); cols.append(bq[mq]); data.append(-g[mq])
                mf = m & (bq < 0)
                np.add.at(b, a[mf], g[mf] * va[mf])
        A = sp.csr_matrix((np.concatenate(data + [diag]),
                           (np.concatenate(rows + [np.arange(len(diag))]),
                            np.concatenate(cols + [np.arange(len(diag))]))),
                          shape=(len(diag), len(diag)))
        sol = spla.spsolve(A.tocsc(), b)
        V = val.copy()
        V[free] = sol
        W = 0.0
        for i1, j1, i2, j2, g in edges:
            W += 0.5 * np.sum(g * (V[i2, j2] - V[i1, j1]) ** 2)
        return W * EPS0


def trapezoid(xl, xr, y0, t):
    """Conductor with bottom edge xl..xr at y0 (on the dielectric below,
    etched from above: top narrower) or top edge (etched from below)."""
    def fn(X, Y, xl=xl, xr=xr, y0=y0, t=t):
        f = np.clip((Y - y0) / t, 0, 1)
        sh = ETCH / 2 * f
        return (Y >= y0 - 1e-9) & (Y <= y0 + t + 1e-9) & \
               (X >= xl + sh - 1e-9) & (X <= xr - sh + 1e-9)
    return fn


def outer_section(w, s=None, gap=None, mask=True, core_er=CORE_ER):
    """Trace(s) on L1 over the L2 plane. s: diff pair spacing (None =
    single). gap: coplanar ground gap (None = no top ground)."""
    h = H_2116 + H_3313
    t = CU_OUT
    side = 1.5
    span = (w if s is None else 2 * w + s)
    xr_sig = span / 2
    x_max = xr_sig + (gap if gap else 0) + side
    xk = [-x_max, x_max, -xr_sig, xr_sig, 0]
    if s is not None:
        xk += [-s / 2, s / 2]
    if gap:
        xk += [-(xr_sig + gap), xr_sig + gap]
    yk = [0, H_3313, h, h + t, h + t + MASK_CU, h + MASK_LAM, h + 3.0]
    S = Section(xk, yk)
    S.layers = [(0, H_3313, ER_3313), (H_3313, h, ER_2116)]
    S.extra = []
    S.cond = [("gnd", lambda X, Y: Y <= 1e-9)]
    if s is None:
        S.cond.append(("p", trapezoid(-w / 2, w / 2, h, t)))
        traces = [(-w / 2, w / 2)]
    else:
        S.cond.append(("p", trapezoid(s / 2, s / 2 + w, h, t)))
        S.cond.append(("n", trapezoid(-s / 2 - w, -s / 2, h, t)))
        traces = [(s / 2, s / 2 + w), (-s / 2 - w, -s / 2)]
    if gap:
        g0 = xr_sig + gap
        S.cond.append(("gnd", trapezoid(g0, x_max + 1, h, t)))
        S.cond.append(("gnd", trapezoid(-x_max - 1, -g0, h, t)))
        traces += [(g0, x_max + 1), (-x_max - 1, -g0)]
    if mask:
        def mfn(X, Y, traces=traces):
            m = (Y >= h) & (Y < h + MASK_LAM)
            for a, b in traces:
                m |= (Y >= h + t) & (Y < h + t + MASK_CU) & \
                     (X >= a - MASK_CU) & (X <= b + MASK_CU)
                m |= (Y >= h) & (Y < h + t) & \
                     (((X >= a - MASK_CU) & (X < a)) | ((X > b) & (X <= b + MASK_CU)))
            return m
        S.extra.append(("mask", mfn, MASK_ER))
    return S


def inner_section(w, s=None, core_er=CORE_ER):
    """Trace(s) on L3: L2 plane above (core 0.30), L5 plane below
    (7628 x2 + L4 + core). L4 is a signal layer, here dielectric."""
    t = CU_IN
    y_l5 = 0.0
    y_core_top = CORE_H                       # L4/L5 core
    y_l4_top = y_core_top + CU_IN
    y_l3 = y_l4_top + 2 * H_7628              # bottom of the L3 copper
    y_l2 = y_l3 + t + CORE_H
    span = (w if s is None else 2 * w + s)
    x_max = span / 2 + 2.0
    xk = [-x_max, x_max, -span / 2, span / 2, 0]
    if s is not None:
        xk += [-s / 2, s / 2]
    yk = [y_l5, y_core_top, y_l4_top, y_l3, y_l3 + t, y_l2]
    S = Section(xk, yk)
    S.layers = [(y_l5, y_core_top, core_er), (y_core_top, y_l3 + t, ER_7628),
                (y_l3 + t, y_l2, core_er)]
    S.extra = []
    S.cond = [("gnd", lambda X, Y: (Y <= 1e-9) | (Y >= y_l2 - 1e-9))]
    # inner traces are etched on the core above (L2/L3 core): the wide
    # side is at the core, the narrow side faces the prepreg
    def tr(xl, xr):
        def fn(X, Y):
            f = np.clip((y_l3 + t - Y) / t, 0, 1)
            sh = ETCH / 2 * f
            return (Y >= y_l3 - 1e-9) & (Y <= y_l3 + t + 1e-9) & \
                   (X >= xl + sh - 1e-9) & (X <= xr - sh + 1e-9)
        return fn
    if s is None:
        S.cond.append(("p", tr(-w / 2, w / 2)))
    else:
        S.cond.append(("p", tr(s / 2, s / 2 + w)))
        S.cond.append(("n", tr(-s / 2 - w, -s / 2)))
    return S


def z_single(S):
    W = S.solve({"p": 1.0}); W0 = S.solve({"p": 1.0}, air=True)
    C, Ca = 2 * W, 2 * W0
    return 1 / (C0 * math.sqrt(C * Ca)), C / Ca


def z_diff(S):
    W = S.solve({"p": 1.0, "n": -1.0}); W0 = S.solve({"p": 1.0, "n": -1.0}, air=True)
    return 2 / (C0 * math.sqrt(W * W0)), W / W0


def solve_width(target, make, zf, lo=0.06, hi=1.2):
    """Width (mm) that gives the target impedance (Z falls with width)."""
    for _ in range(30):
        mid = math.sqrt(lo * hi)
        z, _ = zf(make(mid))
        if z > target:
            lo = mid
        else:
            hi = mid
        if hi / lo < 1.002:
            break
    w = round((lo + hi) / 2, 3)
    return w


def hammerstad(w, h, t, er):
    """Closed-form microstrip (Hammerstad-Jensen, with thickness)."""
    def z_air(u):
        f = 6 + (2 * math.pi - 6) * math.exp(-(30.666 / u) ** 0.7528)
        return 60 * math.log(f / u + math.sqrt(1 + (2 / u) ** 2))
    u = w / h
    du1 = t / math.pi * math.log(1 + 4 * math.e / (t / h * (1 / math.tanh(math.sqrt(6.517 * u))) ** 2)) / h
    dur = 0.5 * (1 + 1 / math.cosh(math.sqrt(er - 1))) * du1
    u1, ur = u + du1, u + dur
    a = 1 + math.log((ur ** 4 + (ur / 52) ** 2) / (ur ** 4 + 0.432)) / 49 + \
        math.log(1 + (ur / 18.1) ** 3) / 18.7
    b = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053
    ee = (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / ur) ** (-a * b)
    return z_air(ur) / math.sqrt(ee) * math.sqrt(z_air(u1) / z_air(ur))


# Net classes: target, geometry. Gaps and spacings are choices (see
# FLOORPLAN.md): CPWG gap 0.20 mm keeps the line wide (pad match) and is
# 2x the JLC minimum space; diff pair spacings are >= 1.2x the minimum.
CPWG_GAP = 0.20
CLASSES = [
    # name,      target, kind,   spacing
    ("RF50",      50.0, "cpwg",  None),
    ("CLK50",     50.0, "cpwg",  None),
    ("USB3_SS",   90.0, "diff",  0.15),
    ("USB2",      90.0, "diff",  0.15),
    ("LVDS",     100.0, "diff",  0.15),
]


def main():
    core_er = CORE_ER
    if "--core-er" in sys.argv:
        core_er = float(sys.argv[sys.argv.index("--core-er") + 1])
    res = {"stackup": "JLC06161H-2116", "core_er": core_er, "cpwg_gap": CPWG_GAP,
           "classes": {}}
    print(f"Stack-up JLC06161H-2116, core Er {core_er}, solder mask on L1")
    # single-ended references
    w_ms = solve_width(50, lambda w: outer_section(w, core_er=core_er), z_single)
    w_cp = solve_width(50, lambda w: outer_section(w, gap=CPWG_GAP, core_er=core_er), z_single)
    w_in = solve_width(50, lambda w: inner_section(w, core_er=core_er), z_single, lo=0.04, hi=0.6)
    z, ee = z_single(outer_section(w_cp, gap=CPWG_GAP, core_er=core_er))
    print(f"L1 microstrip 50 ohm:        w = {w_ms:.3f} mm")
    print(f"L1 CPWG 50 ohm, gap {CPWG_GAP}:   w = {w_cp:.3f} mm (eps_eff {ee:.2f})")
    print(f"L3 stripline 50 ohm:         w = {w_in:.3f} mm")
    res["single"] = {"L1_microstrip_50": w_ms, "L1_cpwg_50": w_cp, "L3_stripline_50": w_in}
    for name, target, kind, s in CLASSES:
        if kind == "cpwg":
            res["classes"][name] = {"target_ohm": target, "L1": {"w": w_cp, "gap": CPWG_GAP},
                                    "inner": {"w": w_in}}
            continue
        w1 = solve_width(target, lambda w: outer_section(w, s=s, core_er=core_er), z_diff)
        w3 = solve_width(target, lambda w: inner_section(w, s=s, core_er=core_er), z_diff,
                         lo=0.04, hi=0.6)
        z1, _ = z_diff(outer_section(w1, s=s, core_er=core_er))
        z3, _ = z_diff(inner_section(w3, s=s, core_er=core_er))
        print(f"{name:8s} {target:5.0f} ohm diff: L1 w {w1:.3f} s {s:.3f} ({z1:.1f}); "
              f"L3 w {w3:.3f} s {s:.3f} ({z3:.1f})")
        res["classes"][name] = {"target_ohm": target, "L1": {"w": w1, "s": s},
                                "inner": {"w": w3, "s": s}}
    if "--check" in sys.argv:
        h = H_2116 + H_3313
        er = (H_2116 * ER_2116 + H_3313 * ER_3313) / h
        for w in (0.2, 0.4, 0.6):
            zs, _ = z_single(outer_section(w, mask=False, core_er=core_er))
            print(f"check w {w}: solver {zs:.2f} ohm, Hammerstad-Jensen "
                  f"{hammerstad(w - ETCH / 2, h, CU_OUT, er):.2f} ohm (no mask)")
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pcb_impedance.json")
    json.dump(res, open(out, "w"), indent=1)
    print("written", out)


if __name__ == "__main__":
    main()
