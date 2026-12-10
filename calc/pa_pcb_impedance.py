#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Trace widths of the PA board (JLCPCB stack-up JLC04082H-7628, 4 layers,
0.8 mm, 2 oz outer copper).

Usage: python3 pa_pcb_impedance.py      prints the table, writes
                                         pa_pcb_impedance.json

Method: the 2D quasi-static field solver of pcb_impedance.py (Section,
z_single, solve_width), with the PA stack-up below. See that file for
the method and its check against Hammerstad-Jensen.

Stack-up data (source: JLCPCB stack-up list, 4 layers, 0.8 mm, outer
2 oz, inner 0.5 oz, template "JLC04082H-7628", read 2026-12-10 from the
order-page service that feeds https://jlcpcb.com/impedance):
  L1 Cu 0.07 | 7628 0.2104 | L2 Cu 0.0152 | core 0.2 | L3 Cu 0.0152 |
  7628 0.2104 | L4 Cu 0.07
  Er: 7628 4.4 (JLC prepreg table). Core 0.2 mm: 4.6 (general JLC core
  value; the calculator guide gives Er per core thickness only as an
  image). The core is only in the L3 stripline.
  Solder mask: Er 3.8, 1.2 mil on the laminate, 0.6 mil on the copper.
  Etch: trapezoid; top width = bottom width - 1.4 mil for 2 oz
  (ESTIMATE: twice the 0.7 mil that JLC uses for 1 oz).

JLC does not offer impedance control with 2 oz outer copper (calculator
guide: "the calculator only supports 1 oz", wider trace tolerance). The
PA board is HF (1.8-54 MHz): its longest 50 ohm line is below lambda/20
(about 150 mm), so a +-15 % impedance error is a small mismatch only.

Lines:
  RF50      L1 CPWG, gap 0.25 mm (2 oz minimum space is 0.16 mm)
  RF50_HV   L1, gap 0.6 mm to L1 GND (IPC-2221B B2 clearance for 58 V peak)
  L3 strip  L3 between L2 (core 0.2) and L4 (7628 0.2104), both GND
  LOWZ      L1 microstrip, Z0 table for the 4.5 ohm drain/filter side
"""
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np                        # noqa: E402
import pcb_impedance as pi                # noqa: E402

MIL = 0.0254
CU_OUT, CU_IN = 0.07, 0.0152
H_PP, ER_PP = 0.2104, 4.4
H_CORE, ER_CORE = 0.20, 4.6
MASK_ER, MASK_LAM, MASK_CU = 3.8, 1.2 * MIL, 0.6 * MIL
ETCH = 1.4 * MIL
GAP_RF50 = 0.25
GAP_HV = 0.60
LOWZ_TARGETS = (4.5, 6.0, 8.0)
LOWZ_WIDTHS = (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0)


def trap_up(xl, xr, y0, t):
    """Outer trace on the prepreg (bottom at y0), narrower at the top."""
    def fn(X, Y):
        f = np.clip((Y - y0) / t, 0, 1)
        sh = ETCH / 2 * f
        return (Y >= y0 - 1e-9) & (Y <= y0 + t + 1e-9) & \
               (X >= xl + sh - 1e-9) & (X <= xr - sh + 1e-9)
    return fn


def outer(w, gap=None, side=None):
    """Trace on L1 over L2 (7628 0.2104), solder mask, optional L1 GND."""
    h, t = H_PP, CU_OUT
    side = side if side is not None else max(1.5, 1.2 * w)
    x_max = w / 2 + (gap or 0) + side
    xk = [-x_max, x_max, -w / 2, w / 2, 0]
    if gap:
        xk += [-(w / 2 + gap), w / 2 + gap]
    yk = [0, h, h + t, h + t + MASK_CU, h + MASK_LAM, h + 3.0 + w / 2]
    S = pi.Section(xk, yk)
    S.layers = [(0, h, ER_PP)]
    S.extra = []
    S.cond = [("gnd", lambda X, Y: Y <= 1e-9), ("p", trap_up(-w / 2, w / 2, h, t))]
    traces = [(-w / 2, w / 2)]
    if gap:
        g0 = w / 2 + gap
        S.cond.append(("gnd", trap_up(g0, x_max + 1, h, t)))
        S.cond.append(("gnd", trap_up(-x_max - 1, -g0, h, t)))
        traces += [(g0, x_max + 1), (-x_max - 1, -g0)]

    def mfn(X, Y):
        m = (Y >= h) & (Y < h + MASK_LAM)
        for a, b in traces:
            m |= (Y >= h + t) & (Y < h + t + MASK_CU) & (X >= a - MASK_CU) & (X <= b + MASK_CU)
            m |= (Y >= h) & (Y < h + t) & (((X >= a - MASK_CU) & (X < a)) | ((X > b) & (X <= b + MASK_CU)))
        return m
    S.extra.append(("mask", mfn, MASK_ER))
    return S


def stripline(w):
    """Trace on L3: L4 plane below (7628 0.2104), L2 plane above (core 0.2).
    The L3 copper is etched on the core (wide side at the core)."""
    t = CU_IN
    y3 = H_PP                     # bottom of the L3 copper (L4 plane at y = 0)
    y2 = y3 + t + H_CORE
    x_max = w / 2 + 2.0
    S = pi.Section([-x_max, x_max, -w / 2, w / 2, 0], [0, y3, y3 + t, y2])
    S.layers = [(0, y3 + t, ER_PP), (y3 + t, y2, ER_CORE)]
    S.extra = []
    S.cond = [("gnd", lambda X, Y: (Y <= 1e-9) | (Y >= y2 - 1e-9))]

    def fn(X, Y):
        f = np.clip((y3 + t - Y) / t, 0, 1)
        sh = 0.7 * MIL / 2 * f
        return (Y >= y3 - 1e-9) & (Y <= y3 + t + 1e-9) & \
               (X >= -w / 2 + sh - 1e-9) & (X <= w / 2 - sh + 1e-9)
    S.cond.append(("p", fn))
    return S


def main():
    res = {"stackup": "JLC04082H-7628", "prepreg": [H_PP, ER_PP], "core": [H_CORE, ER_CORE],
           "copper_outer_mm": CU_OUT, "copper_inner_mm": CU_IN, "etch_mil": ETCH / MIL}
    w_ms = pi.solve_width(50, lambda w: outer(w), pi.z_single)
    w_cp = pi.solve_width(50, lambda w: outer(w, gap=GAP_RF50), pi.z_single)
    w_hv = pi.solve_width(50, lambda w: outer(w, gap=GAP_HV), pi.z_single)
    w_st = pi.solve_width(50, stripline, pi.z_single, lo=0.04, hi=0.6)
    z_cp, ee = pi.z_single(outer(w_cp, gap=GAP_RF50))
    print("Stack-up JLC04082H-7628 (0.8 mm, 2 oz outer)")
    print(f"L1 microstrip 50 ohm:            w = {w_ms:.3f} mm")
    print(f"L1 CPWG 50 ohm, gap {GAP_RF50}:        w = {w_cp:.3f} mm (eps_eff {ee:.2f})")
    print(f"L1 50 ohm, gap {GAP_HV} (HV):          w = {w_hv:.3f} mm")
    print(f"L3 stripline 50 ohm (L2/L4 GND): w = {w_st:.3f} mm")
    res["RF50"] = {"L1": {"w": w_cp, "gap": GAP_RF50}, "L3": {"w": w_st}}
    res["RF50_HV"] = {"L1": {"w": w_hv, "gap": GAP_HV}}
    res["L1_microstrip_50"] = w_ms
    table = []
    for w in LOWZ_WIDTHS:
        z, e = pi.z_single(outer(w))
        lpm = z * math.sqrt(e) / pi.C0 * 1e6         # nH/mm
        cpm = math.sqrt(e) / (z * pi.C0) * 1e9       # pF/mm
        table.append({"w": w, "z0": round(z, 2), "eps_eff": round(e, 2),
                      "L_nH_per_mm": round(lpm, 4), "C_pF_per_mm": round(cpm, 3)})
        print(f"L1 microstrip w {w:5.1f} mm: Z0 {z:6.2f} ohm, eps_eff {e:.2f}, "
              f"{lpm:.3f} nH/mm, {cpm:.3f} pF/mm")
    res["lowz_table"] = table
    res["lowz_width"] = {}
    for zt in LOWZ_TARGETS:
        w = pi.solve_width(zt, lambda w: outer(w), pi.z_single, lo=0.5, hi=20.0)
        res["lowz_width"][str(zt)] = w
        print(f"L1 microstrip {zt} ohm: w = {w:.2f} mm")
    out = os.path.join(HERE, "pa_pcb_impedance.json")
    json.dump(res, open(out, "w"), indent=1)
    print("written", out)


if __name__ == "__main__":
    main()
