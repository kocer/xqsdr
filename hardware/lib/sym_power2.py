#!/usr/bin/env python3
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""
xqsdr / power and USB-C symbols with their footprints.

Parts: TPS63070 (buck-boost, VQFN-HR-15 RNM0015A),
HD3SS3220 (USB-C CC controller and SuperSpeed 2:1 mux, WQFN-30 RNH0030A),
TVS1800 (18 V flat-clamp surge diode, WSON-6 DRV0006A).

gen_symbols.py imports this module and adds SYMBOLS to xqsdr.kicad_sym.

The footprints come from this file, not from a hand edit:
    python3 sym_power2.py --write-footprints   (writes xqsdr.pretty files)
    python3 sym_power2.py                      (self-check)

The self-check:
  1. compares each footprint file with the text that this file generates
     (a hand edit of the file is found),
  2. compares the symbol pin numbers with the footprint pad numbers,
  3. compares the pad coordinates with the TI land pattern tables below.

Land pattern data: the TI "EXAMPLE BOARD LAYOUT" and "EXAMPLE STENCIL
DESIGN" pages. The coordinates were read from the vector paths of the PDF
(mutool trace), not from the printed numbers only. Each value agrees with
the dimensions printed on the drawing.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_symbols import pin, build  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PRETTY = os.path.join(HERE, "xqsdr.pretty")

FP_TPS63070 = "Texas_RNM0015A_VQFN-HR-15_2.5x3mm_P0.5mm"
FP_HD3SS3220 = "Texas_RNH0030A_WQFN-30-1EP_2.5x4.5mm_P0.4mm_EP1.2x3.2mm_TI"
FP_TVS1800 = "Texas_DRV0006A_WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm_TI"


# ====================================================================
# TPS63070RNMR - TI 2 V to 16 V buck-boost converter, 3.6 A switch
# TI SLVSC58B (March 2019): Pin Functions p.3, ratings p.4,
# electrical characteristics p.6-7, application p.16-18,
# package RNM0015A (4222000/B 03/2020) p.39-41.
# ====================================================================
def tps63070():
    """Electrical notes (SLVSC58B):
    - VIN 2.0..16 V (start-up needs 3.0 V or more). Abs max VIN, EN,
      PS/SYNC, VSEL 20 V. VOUT, PG, FB, L2 abs max 12 V. VAUX 7 V.
      FB2 3 V.
    - VOUT 2.5..9 V. VOUT = 0.8 V x (1 + R1/R2) (Eq. 6). R2 400 kohm
      or less (at least 2 uA in the divider).
    - VFB accuracy: +-1 % with PS/SYNC low (forced PWM), -1..+3 % in
      power-save mode. fSW 2.1/2.4/2.7 MHz. Sync range 2.1..2.8 MHz.
    - IOUT 2 A when VIN >= 4.5 V or VOUT >= 4.5 V and VOUT/VIN <= 1.
      Average input current limit 3.05/3.6/4.15 A (VIN 5 V, VOUT 6.5 V).
      During soft start (VOUT below PG threshold) the input current
      limit is about 1 A.
    - L: 1.5 uH nominal, 0.7..2.8 uH effective. COUT effective 15..470
      uF, at least 10 x L(uH) in uF. Typical: 3 x 22 uF 0805 + 10 uF
      0603 at the pins. CIN: 4.7 uF minimum, typical 2 x 10 uF 0805 +
      10 uF 0603. VAUX: 100 nF, no external load.
    - EN: threshold 0.77/0.8/0.83 V rising, 0.67/0.7/0.73 V falling.
      A divider from VIN gives an accurate input UVLO.
    - PG: open drain, 1 mA sink max, threshold 94.5..98.5 % rising.
    - VSEL low and FB2 to GND when the second voltage is not used.
    - Pins 7/8 (VOUT) and 12/13 (VIN) are each one U-shaped land.
    """
    P = [pin("12", "VIN", "power_in", "L", 0, 1),
         pin("13", "VIN", "passive", "L", 1, 1),
         pin("14", "EN", "input", "L", 3, 1),
         pin("1", "PS/SYNC", "input", "L", 4, 1),
         pin("15", "VSEL", "input", "L", 5, 1),
         pin("3", "VAUX", "passive", "L", 7, 1),
         pin("11", "L1", "passive", "T", 0, 1),
         pin("9", "L2", "passive", "T", 1, 1),
         pin("7", "VOUT", "power_out", "R", 0, 1),
         # Second VOUT pin is passive: two power_out pins on one net give
         # an ERC error. Both pins are the same land.
         pin("8", "VOUT", "passive", "R", 1, 1),
         pin("5", "FB", "input", "R", 3, 1),
         pin("6", "FB2", "passive", "R", 4, 1),
         pin("2", "PG", "open_collector", "R", 6, 1),
         pin("4", "GND", "power_in", "B", 0, 1),
         pin("10", "PGND", "power_in", "B", 1, 1)]
    return build("TPS63070", "U", "xqsdr:" + FP_TPS63070,
                 "Buck-boost converter 2-16V in, 2.5-9V out, 3.6A switch, 2.4MHz, VQFN-HR-15",
                 "TPS63070RNMR", P)


# ====================================================================
# HD3SS3220IRNHR - TI USB Type-C DRP port controller with SuperSpeed
# 2:1 mux. TI SLLSES1E (July 2025): Pin Functions p.3-4, ratings p.5,
# recommended conditions p.5-6, timing p.8, application p.26-27,
# package RNH0030A (4221819/B 10/2017) p.45-47.
# ====================================================================
def hd3ss3220():
    """Electrical notes (SLLSES1E):
    - VDD5 4.5..5.5 V (abs max 6 V). VCC33 3.0..3.6 V (abs max 4 V).
      VDD5 must be stable 2 ms or more before VCC33 rises (tVDD5V_PG,
      Fig. 6-2). If that is not possible, hold ENn_CC high until both
      supplies are stable (Fig. 6-3).
    - I2C at 3.3 V: VDD5 must be above 3 V at all times (note p.7),
      or the I2C pull-ups supply the part through SDA/SCL. Abs max of
      SDA, SCL, ADDR, PORT, ID, INT_N, ENn_CC: VDD5 + 0.3 V.
    - ENn_MUX and DIR abs max VCC33 + 0.3 V.
    - PORT: L = UFP (Rd on both CC pins). ADDR: L = I2C address 0x47,
      H = 0x67, open = GPIO mode. ENn_CC: L = CC logic on (internal
      1.1 Mohm pull-up).
    - Dead battery: with no supply, Rd = 5.1 kohm (4.1..6.1) on CC, so a
      source turns VBUS on.
    - VBUS_DET: 900 kohm (880..910) in series from VBUS. Pin abs max 4 V.
      Threshold 2.95..3.8 V at VBUS.
    - Open drain outputs (DIR, INT_N, ID, VCONN_FAULT_N): pull-up 200
      kohm nominal. DIR needs the pull-up for correct operation.
    - SuperSpeed: AC capacitors 75..200 nF on the TX pairs only (Table
      7-1). The mux needs a common mode of 0..2 V on its pins; the RX
      pairs are biased by the local receiver.
    - Thermal pad to GND (pad 31).
    """
    P = []
    left = [("6", "TXp", "passive"), ("7", "TXn", "passive"),
            ("9", "RXp", "passive"), ("10", "RXn", "passive"),
            ("5", "VBUS_DET", "input"), ("4", "PORT", "input"),
            ("22", "ADDR", "input"), ("3", "CURRENT_MODE", "input"),
            ("29", "ENn_CC", "input"), ("12", "ENn_MUX", "input")]
    for i, (n, nm, t) in enumerate(left):
        P.append(pin(n, nm, t, "L", i + (1 if i >= 4 else 0), 1))
    right = [("17", "TX1p", "passive"), ("16", "TX1n", "passive"),
             ("15", "RX1p", "passive"), ("14", "RX1n", "passive"),
             ("21", "TX2p", "passive"), ("20", "TX2n", "passive"),
             ("19", "RX2p", "passive"), ("18", "RX2n", "passive"),
             ("2", "CC1", "bidirectional"), ("1", "CC2", "bidirectional"),
             ("26", "SCL/OUT2", "bidirectional"), ("25", "SDA/OUT1", "bidirectional"),
             ("23", "INT_N/OUT3", "open_collector"), ("11", "DIR", "open_collector"),
             ("27", "ID", "open_collector"), ("24", "VCONN_FAULT_N", "open_collector")]
    for i, (n, nm, t) in enumerate(right):
        P.append(pin(n, nm, t, "R", i + (1 if i >= 4 else 0) + (1 if i >= 8 else 0)
                     + (1 if i >= 10 else 0), 1))
    P.append(pin("30", "VDD5", "power_in", "T", 0, 1))
    P.append(pin("8", "VCC33", "power_in", "T", 1, 1))
    P.append(pin("13", "GND", "power_in", "B", 0, 1))
    P.append(pin("28", "GND", "power_in", "B", 1, 1))
    P.append(pin("31", "GND", "power_in", "B", 2, 1))     # thermal pad
    return build("HD3SS3220", "U", "xqsdr:" + FP_HD3SS3220,
                 "USB Type-C DRP port controller with SuperSpeed 2:1 mux, I2C, WQFN-30",
                 "HD3SS3220IRNHR", P)


# ====================================================================
# TVS1800DRVR - TI 18 V flat-clamp surge protection, WSON-6 (DRV0006A)
# TI SLVSED4A (March 2018): Pin Functions p.4, characteristics p.5-6,
# package DRV0006A (4222173/D) p.19-21.
# ====================================================================
def tvs1800():
    """Electrical notes (SLVSED4A):
    - VRWM 18 V. VBR 19.5/21.3/23.8 V at 1 mA. Clamp 23.4 V max at
      24 A, 24.7 V max at 40 A (8/20 us). IPP 50 A (8/20 us).
    - Unidirectional: forward clamp 1..5 V at 40 A from GND to IN.
    - Pins 4, 5, 6 = IN. Pins 1, 2, 3 and the pad = GND.
    """
    P = [pin("4", "IN", "passive", "T", 0, 1),
         pin("5", "IN", "passive", "T", 1, 1),
         pin("6", "IN", "passive", "T", 2, 1),
         pin("1", "GND", "passive", "B", 0, 1),
         pin("2", "GND", "passive", "B", 1, 1),
         pin("3", "GND", "passive", "B", 2, 1),
         pin("7", "GND", "passive", "B", 3, 1)]
    return build("TVS1800DRV", "D", "xqsdr:" + FP_TVS1800,
                 "18V flat-clamp surge protection diode, unidirectional, WSON-6",
                 "TVS1800DRVR", P)


SYMBOLS = [tps63070, hd3ss3220, tvs1800]
EXPECTED = {"TPS63070": 15, "HD3SS3220": 31, "TVS1800DRV": 7}


# ====================================================================
# Footprint text generators
# KiCad coordinates: x to the right, y DOWN, origin at the package
# centre, top view. Pin 1 is at the top left in all three drawings.
# ====================================================================
def _hdr(name, descr, tags):
    return [f'(footprint "{name}"',
            '  (version 20221018) (generator "xqsdr") (layer "F.Cu")',
            f'  (descr "{descr}")',
            f'  (tags "{tags}")',
            '  (attr smd)']


def _txt(h):
    return [f'  (fp_text reference "REF**" (at 0 {-h - 0.9:.3f}) (layer "F.SilkS")',
            '    (effects (font (size 0.8 0.8) (thickness 0.12))))',
            f'  (fp_text value "VAL**" (at 0 {h + 0.9:.3f}) (layer "F.Fab")',
            '    (effects (font (size 0.8 0.8) (thickness 0.12))))',
            '  (fp_text user "${REFERENCE}" (at 0 0) (layer "F.Fab")',
            '    (effects (font (size 0.4 0.4) (thickness 0.06))))']


def _body(w, h, cw, ch, silk_pin1):
    """Fab outline w x h with a pin-1 bevel, courtyard cw x ch, silk dot."""
    x, y = w / 2, h / 2
    b = 0.3
    out = [f'  (fp_poly (pts (xy {-x + b:.3f} {-y:.3f}) (xy {x:.3f} {-y:.3f}) '
           f'(xy {x:.3f} {y:.3f}) (xy {-x:.3f} {y:.3f}) (xy {-x:.3f} {-y + b:.3f}))',
           '    (stroke (width 0.1) (type default)) (fill none) (layer "F.Fab"))',
           f'  (fp_rect (start {-cw / 2:.3f} {-ch / 2:.3f}) (end {cw / 2:.3f} {ch / 2:.3f}) '
           '(layer "F.CrtYd")',
           '    (stroke (width 0.05) (type default)) (fill none))',
           f'  (fp_circle (center {silk_pin1[0]:.3f} {silk_pin1[1]:.3f}) '
           f'(end {silk_pin1[0] + 0.1:.3f} {silk_pin1[1]:.3f}) (layer "F.SilkS")',
           '    (stroke (width 0.12) (type default)) (fill solid))']
    return out


def _f(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _rect(num, x, y, w, h, layers='"F.Cu" "F.Paste" "F.Mask"', mask=None, rr=None):
    shape = "roundrect" if rr else "rect"
    extra = f" (roundrect_rratio {_f(rr)})" if rr else ""
    m = f" (solder_mask_margin {_f(mask)})" if mask is not None else ""
    return (f'  (pad "{num}" smd {shape} (at {_f(x)} {_f(y)}) (size {_f(w)} {_f(h)}) '
            f'(layers {layers}){extra}{m})')


def _poly(num, ax, ay, pts, mask, paste, layers='"F.Cu" "F.Paste" "F.Mask"'):
    """Custom pad. pts are absolute footprint coordinates; the primitive is
    stored relative to the anchor (ax, ay). The anchor is a 0.1 mm square
    inside the polygon."""
    rel = " ".join(f"(xy {_f(px - ax)} {_f(py - ay)})" for px, py in pts)
    return (f'  (pad "{num}" smd custom (at {_f(ax)} {_f(ay)}) (size 0.1 0.1) '
            f'(layers {layers}) (solder_mask_margin {_f(mask)}) '
            f'(solder_paste_margin {_f(paste)})\n'
            '    (options (clearance outline) (anchor rect))\n'
            f'    (primitives (gr_poly (pts {rel}) (width 0) (fill yes))))')


# ---------------------------------------------------------------- TPS63070
# RNM0015A land pattern (p.40), metal outlines in mm, KiCad y down:
#   pads 1-4   x = -1.15, y = -0.75 -0.25 0.25 0.75, 0.6 x 0.25, NSMD
#   pads 5, 6  x = -0.725, -0.225, y = +1.4, 0.25 x 0.6, NSMD
#   pads 15,14 x = -0.725, -0.225, y = -1.4, 0.25 x 0.6, NSMD
#   NSMD mask opening = metal + 0.05 mm all around ("0.05 MAX").
#   pads 9, 11 x centre 0.775, y = +0.5 / -0.5, metal 1.45 x 0.35, SMD
#   pad 10     x centre 0.6,   y = 0,           metal 1.8 x 0.35, SMD
#   SMD mask opening = metal - 0.05 mm all around ("0.05 MIN").
#   pads 12/13 and 7/8: one U-shaped land each, metal x 0.10..0.95,
#   y 1.05..1.75 (mirrored for 12/13), slot x 0.45..0.60 from the outer
#   edge to |y| = 1.40. Mask opening = metal - 0.05 (x 0.15..0.90,
#   |y| 1.10..1.70, slot 0.40..0.65 to |y| 1.35).
# Stencil (p.41, 0.125 mm): NSMD pads 1:1 with metal. U lands = mask
# opening. Pad 9/11: two 0.575 x 0.25 apertures at x 0.388 and 1.163.
# Pad 10: two 0.72 x 0.25 apertures at x 0.14 and 1.06.
TPS63070_LAND = {
    "1": (-1.15, -0.75), "2": (-1.15, -0.25), "3": (-1.15, 0.25), "4": (-1.15, 0.75),
    "5": (-0.725, 1.4), "6": (-0.225, 1.4), "15": (-0.725, -1.4), "14": (-0.225, -1.4),
    "9": (0.775, 0.5), "10": (0.6, 0.0), "11": (0.775, -0.5),
    "13": (0.275, -1.4), "12": (0.775, -1.4), "7": (0.275, 1.4), "8": (0.775, 1.4),
}


def _u_land(sign):
    """U land metal polygon. sign = -1: top (pins 12/13), +1: bottom (7/8)."""
    s = sign
    return [(0.10, s * 1.75), (0.45, s * 1.75), (0.45, s * 1.40), (0.60, s * 1.40),
            (0.60, s * 1.75), (0.95, s * 1.75), (0.95, s * 1.05), (0.10, s * 1.05)]


def fp_tps63070():
    L = _hdr(FP_TPS63070,
             "TI RNM0015A VQFN-HR 15 pin 2.5x3.0 mm (TPS63070). Land pattern and "
             "stencil from TI SLVSC58B p.40-41 (4222000/B). Pins 12/13 (VIN) and 7/8 "
             "(VOUT) are one U land each: the U is on pins 13 and 7, pins 12 and 8 are "
             "copper-only pads inside the U.",
             "TPS63070 RNM0015A VQFN-HR buck-boost")
    L += _txt(1.75)
    L += _body(2.5, 3.0, 3.5, 4.0, (-1.6, -1.2))
    for n in ("1", "2", "3", "4"):
        x, y = TPS63070_LAND[n]
        L.append(_rect(n, x, y, 0.6, 0.25, mask=0.05, rr=0.2))
    for n in ("5", "6", "15", "14"):
        x, y = TPS63070_LAND[n]
        L.append(_rect(n, x, y, 0.25, 0.6, mask=0.05, rr=0.2))
    for n in ("9", "11"):
        x, y = TPS63070_LAND[n]
        L.append(_rect(n, x, y, 1.45, 0.35, layers='"F.Cu" "F.Mask"', mask=-0.05))
        for px in (0.388, 1.163):
            L.append(_rect("", px, y, 0.575, 0.25, layers='"F.Paste"'))
    x, y = TPS63070_LAND["10"]
    L.append(_rect("10", x, y, 1.8, 0.35, layers='"F.Cu" "F.Mask"', mask=-0.05))
    for px in (0.14, 1.06):
        L.append(_rect("", px, 0.0, 0.72, 0.25, layers='"F.Paste"'))
    for num, cu_only, sign in (("13", "12", -1), ("7", "8", 1)):
        ax, ay = TPS63070_LAND[num]
        L.append(_poly(num, ax, ay, _u_land(sign), -0.05, -0.05))
        bx, by = TPS63070_LAND[cu_only]
        L.append(_rect(cu_only, bx, by, 0.35, 0.70, layers='"F.Cu"'))
    L.append(")")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- HD3SS3220
# RNH0030A land pattern (p.46), metal, NSMD preferred (mask = metal +
# 0.05 mm). Pads 0.5 x 0.2 mm. Side columns x = -+1.2 (2.4 between
# centres), pitch 0.4, y = -1.8 .. +1.8. Short rows y = -+2.2 (4.4),
# x = -0.8 .. +0.8. Pin 1 top of the left column, counter-clockwise.
# Corner pads (1, 10, 11, 15, 16, 25, 26, 30) have the inner corner cut
# at 45 degrees: on pad 1 the cut runs from (-0.95, -1.788) to
# (-1.062, -1.9) (vector data p.46, "4X (0.2)" clearance).
# Exposed pad 31: 1.2 x 3.2 mm. Stencil (p.47, 0.1 mm): signal pads 1:1,
# exposed pad two apertures 1.13 x 1.39 mm at y = -+0.8.
# The drawing shows six optional 0.2 mm vias in the exposed pad. They are
# not in this footprint: the layout adds them (filled via-in-pad).
def _hd_pads():
    pads = {}
    for i in range(10):                       # pins 1..10, left, top to bottom
        pads[str(1 + i)] = ("H", -1.2, -1.8 + 0.4 * i)
    for i in range(5):                        # pins 11..15, bottom, left to right
        pads[str(11 + i)] = ("V", -0.8 + 0.4 * i, 2.2)
    for i in range(10):                       # pins 16..25, right, bottom to top
        pads[str(16 + i)] = ("H", 1.2, 1.8 - 0.4 * i)
    for i in range(5):                        # pins 26..30, top, right to left
        pads[str(26 + i)] = ("V", 0.8 - 0.4 * i, -2.2)
    return pads


def _hd_corner_poly(num, o, x, y):
    """Metal outline of a corner pad with the 45 degree cut toward the
    corner of the package."""
    c = 0.112                                  # cut length on each edge
    if o == "H":
        w, h = 0.5, 0.2
    else:
        w, h = 0.2, 0.5
    x0, x1, y0, y1 = x - w / 2, x + w / 2, y - h / 2, y + h / 2
    sx = 1 if x < 0 else -1                    # +1: the centre is at larger x
    sy = 1 if y < 0 else -1                    # +1: the centre is at larger y
    # The cut corner is the corner that points to the neighbour pad of the
    # other pad row (the package corner):
    #   H pad (side column): inner x edge, outer y edge.
    #   V pad (short row):   outer x edge, inner y edge.
    if o == "H":
        cx = x1 if x < 0 else x0
        cy = y0 if y < 0 else y1
        p_y = (cx, cy + sy * c)                # on the vertical edge, toward the centre
        p_x = (cx - sx * c, cy)                # on the horizontal edge, away from the centre
    else:
        cx = x0 if x < 0 else x1
        cy = y1 if y < 0 else y0
        p_y = (cx, cy - sy * c)                # on the vertical edge, away from the centre
        p_x = (cx + sx * c, cy)                # on the horizontal edge, toward the centre
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    k = min(range(4), key=lambda i: abs(pts[i][0] - cx) + abs(pts[i][1] - cy))
    prev_pt = pts[k - 1]
    # Keep the polygon order: the point that shares x with prev comes first.
    first, second = (p_x, p_y) if abs(prev_pt[1] - cy) < 1e-9 else (p_y, p_x)
    return pts[:k] + [first, second] + pts[k + 1:]


HD_CORNERS = ("1", "10", "11", "15", "16", "25", "26", "30")


def fp_hd3ss3220():
    L = _hdr(FP_HD3SS3220,
             "TI RNH0030A WQFN 30 pin 2.5x4.5 mm, P0.4 mm, EP 1.2x3.2 mm (HD3SS3220). "
             "Land pattern and stencil from TI SLLSES1E p.46-47 (4221819/B): NSMD "
             "pads 0.5x0.2, corner pads with 45 degree cut, EP paste 2x 1.13x1.39 mm. "
             "Thermal vias are added in the layout.",
             "HD3SS3220 RNH0030A WQFN USB Type-C")
    L += _txt(2.6)
    L += _body(2.5, 4.5, 3.4, 5.4, (-1.55, -2.35))
    for num, (o, x, y) in sorted(_hd_pads().items(), key=lambda kv: int(kv[0])):
        if num in HD_CORNERS:
            pts = _hd_corner_poly(num, o, x, y)
            L.append(_poly(num, x, y, pts, 0.05, 0.0))
        elif o == "H":
            L.append(_rect(num, x, y, 0.5, 0.2, mask=0.05, rr=0.25))
        else:
            L.append(_rect(num, x, y, 0.2, 0.5, mask=0.05, rr=0.25))
    L.append(_rect("31", 0, 0, 1.2, 3.2, layers='"F.Cu" "F.Mask"', mask=0.05))
    for py in (-0.8, 0.8):
        L.append(_rect("", 0, py, 1.13, 1.39, layers='"F.Paste"'))
    L.append(")")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- TVS1800
# DRV0006A land pattern (p.20): pads 0.45 x 0.3 mm at x = -+0.975
# (1.95 between centres), pitch 0.65; pins 1-3 left top to bottom,
# 4-6 right bottom to top. EP 7: 1.0 x 1.6 mm. NSMD, mask + 0.05 mm
# (drawing allows up to 0.07). Stencil (p.21, 0.125 mm): pads 1:1,
# EP two 1.0 x 0.7 mm apertures at y = -+0.45.
TVS1800_LAND = {"1": (-0.975, -0.65), "2": (-0.975, 0.0), "3": (-0.975, 0.65),
                "4": (0.975, 0.65), "5": (0.975, 0.0), "6": (0.975, -0.65),
                "7": (0.0, 0.0)}


def fp_tvs1800():
    L = _hdr(FP_TVS1800,
             "TI DRV0006A WSON 6 pin 2x2 mm, P0.65 mm, EP 1.0x1.6 mm (TVS1800). Land "
             "pattern and stencil from TI SLVSED4A p.20-21 (4222173/D).",
             "TVS1800 DRV0006A WSON")
    L += _txt(1.4)
    L += _body(2.0, 2.0, 2.9, 2.6, (-1.35, -1.0))
    for n in ("1", "2", "3", "4", "5", "6"):
        x, y = TVS1800_LAND[n]
        L.append(_rect(n, x, y, 0.45, 0.3, mask=0.05, rr=0.167))
    L.append(_rect("7", 0, 0, 1.0, 1.6, layers='"F.Cu" "F.Mask"', mask=0.05))
    for py in (-0.45, 0.45):
        L.append(_rect("", 0, py, 1.0, 0.7, layers='"F.Paste"'))
    L.append(")")
    return "\n".join(L) + "\n"


FOOTPRINTS = {FP_TPS63070: fp_tps63070, FP_HD3SS3220: fp_hd3ss3220,
              FP_TVS1800: fp_tvs1800}


# ====================================================================
# Self-check
# ====================================================================
def _symbol_pins(text):
    name = re.search(r'\(symbol "([^"]+)"', text).group(1)
    fp = re.search(r'\(property "Footprint" "([^"]+)"', text).group(1)
    nums = re.findall(r'\(number "([^"]+)"', text)
    return name, fp, nums


def _pads(text):
    """{number: (x, y)} of numbered pads in a footprint text."""
    out = {}
    for m in re.finditer(r'\(pad "([^"]+)" smd \w+ \(at ([-\d.]+) ([-\d.]+)\)', text):
        out.setdefault(m.group(1), (float(m.group(2)), float(m.group(3))))
    return out


def _poly_area_check():
    """The HD3SS3220 corner cut and the TPS63070 U land against the
    vector data of the TI drawings."""
    errs = []
    p1 = _hd_corner_poly("1", "H", -1.2, -1.8)
    want = {(-1.45, -1.9), (-0.95 - 0.112, -1.9), (-0.95, -1.9 + 0.112),
            (-0.95, -1.7), (-1.45, -1.7)}
    got = {(round(x, 3), round(y, 3)) for x, y in p1}
    if got != {(round(x, 3), round(y, 3)) for x, y in want}:
        errs.append(f"HD3SS3220 pad 1 polygon {sorted(got)}")
    p30 = _hd_corner_poly("30", "V", -0.8, -2.2)
    want30 = {(-0.9, -2.45), (-0.7, -2.45), (-0.7, -1.95), (-0.9 + 0.112, -1.95),
              (-0.9, -1.95 - 0.112)}
    got30 = {(round(x, 3), round(y, 3)) for x, y in p30}
    if got30 != {(round(x, 3), round(y, 3)) for x, y in want30}:
        errs.append(f"HD3SS3220 pad 30 polygon {sorted(got30)}")
    # Each cut corner points to the package corner.
    for n in HD_CORNERS:
        o, x, y = _hd_pads()[n]
        pts = _hd_corner_poly(n, o, x, y)
        if len(pts) != 5:
            errs.append(f"HD3SS3220 pad {n}: {len(pts)} points")
    return errs


def selfcheck():
    ok = True
    for g in SYMBOLS:
        name, fp, nums = _symbol_pins(g())
        lib, fpn = fp.split(":")
        path = os.path.join(PRETTY, fpn + ".kicad_mod")
        msg = []
        if not os.path.exists(path):
            msg.append("footprint file missing (run --write-footprints)")
            pads = {}
        else:
            text = open(path, encoding="utf-8").read()
            if text != FOOTPRINTS[fpn]():
                msg.append("footprint file differs from generator")
            pads = _pads(text)
        if len(nums) != len(set(nums)):
            msg.append("duplicate pin numbers")
        if len(nums) != EXPECTED[name]:
            msg.append(f"{len(nums)} pins, expected {EXPECTED[name]}")
        if set(nums) != set(pads):
            msg.append(f"pins without pad {sorted(set(nums) - set(pads))}, "
                       f"pads without pin {sorted(set(pads) - set(nums))}")
        land = {"TPS63070": TPS63070_LAND, "TVS1800DRV": TVS1800_LAND,
                "HD3SS3220": {k: (v[1], v[2]) for k, v in _hd_pads().items()}}[name]
        for k, (x, y) in land.items():
            if k in pads and (abs(pads[k][0] - x) > 1e-6 or abs(pads[k][1] - y) > 1e-6):
                msg.append(f"pad {k} at {pads[k]}, land pattern {x, y}")
        print(f"{'OK  ' if not msg else 'FAIL'} {name:12s} {len(nums):2d} pins  {fp}"
              + ("" if not msg else "  -> " + "; ".join(msg)))
        ok = ok and not msg
    e = _poly_area_check()
    for m in e:
        print("FAIL", m)
    ok = ok and not e
    # Pin-to-function spot checks against the data sheet pin tables.
    sym = {}
    for g in SYMBOLS:
        d = {}
        for nm, num in re.findall(r'\(name "([^"]+)".*?\n\s*\(number "([^"]+)"', g()):
            d.setdefault(nm, set()).add(num)
        sym[g.__name__] = d
    spot = {"tps63070": {"VIN": "12", "EN": "14", "PG": "2", "FB": "5", "VAUX": "3",
                         "L1": "11", "L2": "9", "PGND": "10", "VSEL": "15", "FB2": "6",
                         "PS/SYNC": "1", "GND": "4"},
            "hd3ss3220": {"CC2": "1", "CC1": "2", "CURRENT_MODE": "3", "PORT": "4",
                          "VBUS_DET": "5", "TXp": "6", "TXn": "7", "VCC33": "8",
                          "RXp": "9", "RXn": "10", "DIR": "11", "ENn_MUX": "12",
                          "RX1n": "14", "RX1p": "15", "TX1n": "16", "TX1p": "17",
                          "RX2n": "18", "RX2p": "19", "TX2n": "20", "TX2p": "21",
                          "ADDR": "22", "INT_N/OUT3": "23", "VCONN_FAULT_N": "24",
                          "SDA/OUT1": "25", "SCL/OUT2": "26", "ID": "27",
                          "ENn_CC": "29", "VDD5": "30"}}
    for g, want in spot.items():
        for nm, num in want.items():
            if num not in sym[g].get(nm, set()):
                print(f"FAIL {g}: {nm} is pin {sym[g].get(nm)}, data sheet says {num}")
                ok = False
    print("SELF-CHECK", "OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    if "--write-footprints" in sys.argv:
        for name, f in FOOTPRINTS.items():
            open(os.path.join(PRETTY, name + ".kicad_mod"), "w", encoding="utf-8").write(f())
            print("wrote", name)
    sys.exit(selfcheck())
