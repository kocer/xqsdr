#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Trace-length and flight-time estimate of the timing-critical buses from
the floor plan (hardware/main/floorplan.json, board 165 x 120 mm) and the
real ball / pin positions. Used by hardware/TIMING.md section 3.

Method
------
- Part origins and rotations: floorplan.json "parts" (start positions of
  mkpcb.py; the layout can move them, run this script again then).
- Pin positions: package geometry (pitch, rows) and the pin numbers of the
  generators (gen_04_adc, gen_05_dac, gen_07_wb_tx, gen_10_usb) and the
  balls of gateware/constraints/xqsdr_main.lpf.
- Length: Manhattan distance between the two pins (routing on L3/L4 at
  90 degrees). Estimate = 1.15 x Manhattan + 3 mm (BGA escape, vias,
  detours around other parts). This is a floor-plan estimate, not a
  routed length.
- Flight time: inner layer (L3/L4) stripline. calc/pcb_impedance.py gives
  eps_eff 4.41 for a 0.15 mm trace on L3: 7.00 ps/mm (task value 6.9).
  L1 microstrip 0.15 mm: eps_eff 3.18, 5.95 ps/mm.

Output: a table on stdout and out/lengths.json.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.abspath(os.path.join(HERE, "..", "..", "main"))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
PS_MM_IN = 7.00       # L3/L4 stripline, eps_eff 4.41 (calc/pcb_impedance.py)
PS_MM_OUT = 5.95      # L1 microstrip, eps_eff 3.18

FP = json.load(open(os.path.join(MAIN, "floorplan.json")))
PARTS = {p["ref"]: p for p in FP["parts"]}
LPF = open(os.path.join(REPO, "gateware", "constraints", "xqsdr_main.lpf")).read()
BALL = dict(re.findall(r'LOCATE COMP "(\S+)" SITE "(\S+)";', LPF))


def rot(x, y, deg):
    """KiCad rotation (counter-clockwise on screen, y down)."""
    d = deg % 360
    if d == 0:
        return x, y
    if d == 90:
        return y, -x
    if d == 180:
        return -x, -y
    if d == 270:
        return -y, x
    raise ValueError(deg)


def at(ref, dx, dy):
    p = PARTS[ref]
    rx, ry = rot(dx, dy, p["rot"])
    return p["x"] + rx, p["y"] + ry


def bga(ref, ball, rows, pitch):
    r = rows.index(re.match(r"[A-Z]+", ball).group(0))
    c = int(re.search(r"\d+", ball).group(0))
    n = len(rows)
    return at(ref, (c - (n + 1) / 2) * pitch, (r - (n - 1) / 2) * pitch)


ECP5_ROWS = list("ABCDEFGHJKLMNPRT")          # caBGA256, no I, O, Q
FX3_ROWS = list("ABCDEFGHJKL")                # BGA-121, no I


def fpga(net):
    return bga("U901", BALL[net], ECP5_ROWS, 0.8)


def fx3(ball):
    return bga("U1001", ball, FX3_ROWS, 0.8)


def qfn64(ref, pin, e=4.45, pitch=0.5):
    """QFN-64 9 x 9: pins 1-16 left (down), 17-32 bottom (right),
    33-48 right (up), 49-64 top (left)."""
    k = (pin - 1) % 16
    o = -3.75 + k * pitch
    side = (pin - 1) // 16
    return at(ref, *[(-e, o), (o, e), (e, -o), (-o, -e)][side])


def tssop28(ref, pin, e=2.9, pitch=0.65):
    """TSSOP-28: pins 1-14 left (down), 15-28 right (up)."""
    if pin <= 14:
        return at(ref, -e, -4.225 + (pin - 1) * pitch)
    return at(ref, e, 4.225 - (pin - 15) * pitch)


def man(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


# AD9251 port A data pins (gen_04_adc.DA), DCOA 24, ORA 43, CLK+ 1
ADC_DA = [27, 29, 30, 31, 32, 33, 34, 35, 36, 38, 39, 40, 41, 42]
FX3_DQ = ["F10", "F9", "F7", "G10", "G9", "F8", "H10", "H9",
          "J10", "J9", "K11", "L10", "K10", "K9", "J8", "G8"]
FX3_CTL = {"GPIF_PCLK": "J6", "GPIF_SLCS_N": "K8", "GPIF_SLWR_N": "K7",
           "GPIF_SLOE_N": "J7", "GPIF_SLRD_N": "H7", "GPIF_FLAGA": "G7",
           "GPIF_FLAGB": "G6", "GPIF_FLAGC": "K6", "GPIF_PKTEND_N": "H8",
           "GPIF_FLAGD": "G5", "GPIF_A1": "J5", "GPIF_A0": "H5"}


def nets():
    out = []   # (group, net, a, b, layer)
    for i, pin in enumerate(ADC_DA):
        out.append(("adc", f"ADC_D{i}", qfn64("U401", pin), fpga(f"ADC_D{i}"), "in"))
    out.append(("adc", "ADC_DCO", qfn64("U401", 24), fpga("ADC_DCO"), "in"))
    out.append(("adc", "ADC_OR", qfn64("U401", 43), fpga("ADC_OR"), "in"))
    for i in range(14):    # AD9744 pin 1 = D13 ... pin 14 = D0
        out.append(("dac1", f"DAC_D{i}", fpga(f"DAC_D{i}"), tssop28("U501", 14 - i), "in"))
        out.append(("dac2", f"TXQ_D{i}", fpga(f"TXQ_D{i}"), tssop28("U7006", 14 - i), "in"))
    for i, b in enumerate(FX3_DQ):
        out.append(("gpif", f"GPIF_DQ{i}", fpga(f"GPIF_DQ{i}"), fx3(b), "in"))
    for n, b in FX3_CTL.items():
        out.append(("gpif", n, fpga(n), fx3(b), "in"))
    lmk = (PARTS["U202"]["x"], PARTS["U202"]["y"])     # WQFN-24 4 x 4: centre
    out.append(("clk", "CLK_FPGA", lmk, fpga("CLK_FPGA"), "in"))
    out.append(("clk", "CLK_ADC", lmk, qfn64("U401", 1), "in"))
    out.append(("clk", "CLK_DAC", lmk, tssop28("U501", 28), "in"))
    out.append(("clk", "CLK_DACQ", lmk, tssop28("U7006", 28), "in"))
    return out


def main():
    rows = []
    for g, n, a, b, layer in nets():
        m = man(a, b)
        est = 1.15 * m + 3.0
        ps = PS_MM_IN if layer == "in" else PS_MM_OUT
        rows.append({"group": g, "net": n, "from": [round(a[0], 2), round(a[1], 2)],
                     "to": [round(b[0], 2), round(b[1], 2)], "manhattan_mm": round(m, 1),
                     "estimate_mm": round(est, 1), "flight_ns": round(est * ps / 1000, 3)})
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    json.dump(rows, open(os.path.join(HERE, "out", "lengths.json"), "w"), indent=1)
    print(f"{'group':6} {'net':16} {'manh mm':>8} {'est mm':>7} {'ns':>6}")
    for r in rows:
        print(f"{r['group']:6} {r['net']:16} {r['manhattan_mm']:8.1f} {r['estimate_mm']:7.1f} "
              f"{r['flight_ns']:6.3f}")
    print()
    groups = {}
    for r in rows:
        groups.setdefault(r["group"], []).append(r)
    for g, rs in groups.items():
        ls = [r["estimate_mm"] for r in rs]
        print(f"{g:6} n={len(rs):2}  est {min(ls):5.1f}-{max(ls):5.1f} mm  spread "
              f"{max(ls) - min(ls):5.1f} mm = {(max(ls) - min(ls)) * PS_MM_IN:4.0f} ps")


if __name__ == "__main__":
    main()
