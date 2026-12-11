#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Main board PCB set-up: empty board, stack-up, design rules, net classes
and floor plan. The source of all values is this file; FLOORPLAN.md gives
the reasons.

Usage (pcbnew must be closed):
  python3 mkpcb.py                 write xqsdr_main.kicad_pcb, the board
                                   part of xqsdr_main.kicad_pro,
                                   xqsdr_main.kicad_dru and floorplan.json
  python3 mkpcb.py --size 150x100  other board size: the regions scale, the
                                   edge connectors stay on their edges
  python3 mkpcb.py --rules-only    write only .kicad_pro rules, net classes
                                   and .kicad_dru (keeps the board file)
  python3 mkpcb.py --place         after the footprint import (F8): move the
                                   parts of floorplan.json to their positions
                                   (connectors and mounting holes locked)
  --force                          replace a board file that has footprints

The script does not write a board file that contains footprints other than
the mounting holes, unless --force is given. It does not touch the
schematic part of xqsdr_main.kicad_pro.

Do not call this file gen_*.py: build.sh runs every gen_*.py.
"""
import json, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "common"))
from copyright import SCH_COPYRIGHT, SCH_LICENSE  # noqa: E402

PROJECT = "xqsdr_main"
PCB = os.path.join(HERE, PROJECT + ".kicad_pcb")
PRO = os.path.join(HERE, PROJECT + ".kicad_pro")
DRU = os.path.join(HERE, PROJECT + ".kicad_dru")
FLOORPLAN = os.path.join(HERE, "floorplan.json")
IMPEDANCE = os.path.join(HERE, "..", "..", "calc", "pcb_impedance.json")

# Board position on the drawing sheet (board-local 0,0 = top-left corner of
# the outline; pcbnew coordinate = local + ORIGIN).
ORIGIN = (50.0, 30.0)
# Nominal frame of the floor plan below. 150 x 100 mm does not give the
# 60 % fill target (FLOORPLAN.md section 2): +5 mm in x, +10 mm in y.
NOMINAL = (155.0, 110.0)
DEFAULT_SIZE = NOMINAL
CORNER_R = 3.0
HOLE_INSET = 4.0

# ---------------------------------------------------------------------------
# Stack-up: JLCPCB JLC06161H-2116 (https://jlcpcb.com/impedance, read
# 2026-12-10). Er: JLC values (impedance page and calculator guide). Df:
# Nan Ya NP-155F family data sheet at 1 GHz (JLC uses NP-155F for 4-8
# layers; it names no Df). Copper: outer 1 oz finished, inner 0.5 oz.
# (name, type, thickness mm, material, Er, Df); a dielectric with
# sub-layers has a list of (thickness, material, Er, Df).
STACKUP = [
    ("F.SilkS", "Top Silk Screen"), ("F.Paste", "Top Solder Paste"),
    ("F.Mask", "Top Solder Mask", 0.0152, "LPI", 3.8, 0.025),
    ("F.Cu", "copper", 0.035),
    ("dielectric 1", "prepreg", [(0.127, "2116 (NP-155F)", 4.16, 0.018),
                                 (0.0964, "3313 (NP-155F)", 4.1, 0.018)]),
    ("In1.Cu", "copper", 0.0152),
    ("dielectric 2", "core", [(0.30, "Core (NP-155F)", 4.41, 0.016)]),
    ("In2.Cu", "copper", 0.0152),
    ("dielectric 3", "prepreg", [(0.2084, "7628 (NP-155F)", 4.4, 0.018),
                                 (0.2084, "7628 (NP-155F)", 4.4, 0.018)]),
    ("In3.Cu", "copper", 0.0152),
    ("dielectric 4", "core", [(0.30, "Core (NP-155F)", 4.41, 0.016)]),
    ("In4.Cu", "copper", 0.0152),
    ("dielectric 5", "prepreg", [(0.0964, "3313 (NP-155F)", 4.1, 0.018),
                                 (0.127, "2116 (NP-155F)", 4.16, 0.018)]),
    ("B.Cu", "copper", 0.035),
    ("B.Mask", "Bottom Solder Mask", 0.0152, "LPI", 3.8, 0.025),
    ("B.Paste", "Bottom Solder Paste"), ("B.SilkS", "Bottom Silk Screen"),
]
# Copper layer user names and types (Board Setup > Board Editor Layers).
LAYERS = {
    "F.Cu": ("L1_TOP_RF", "signal"), "In1.Cu": ("L2_GND", "power"),
    "In2.Cu": ("L3_SIG", "signal"), "In3.Cu": ("L4_SIG", "signal"),
    "In4.Cu": ("L5_PWR", "mixed"), "B.Cu": ("L6_BOT", "signal"),
}

# ---------------------------------------------------------------------------
# JLCPCB 6-layer capability (https://jlcpcb.com/capabilities/pcb-capabilities,
# read 2026-12-10) and the project policy that is on the safe side of it.
#   track/space 0.09 mm (multilayer 1 oz; "3 mil acceptable in BGA fan-outs")
#   via: hole 0.15 mm min, pad = hole + 0.10 (0.15 preferred);
#        "0.2/0.25 mm hole with via pad < 0.45 mm costs more" -> 0.25/0.45 min
#   POFV (epoxy filled, capped) is the default for 6 layers and up, free;
#        via-in-pad allowed, hole 0.15-0.55 mm
#   via hole to hole 0.2, PTH pad hole to hole 0.45, via hole to track 0.2,
#   PTH to track 0.28 (0.35 preferred), inner PTH to copper 0.3
#   PTH annular ring 0.15 min (0.20 preferred), copper to routed edge 0.2
#   silkscreen line 0.15, text height 1.0; mask dam 0.10 (green)
RULES = {
    "min_clearance": 0.09,
    "min_connection": 0.09,
    "min_track_width": 0.09,
    "min_via_diameter": 0.45,
    "min_through_hole_diameter": 0.2,     # footprint thermal vias use 0.2
    "min_via_annular_width": 0.1,
    "min_hole_clearance": 0.2,
    "min_hole_to_hole": 0.2,
    "min_copper_edge_clearance": 0.3,
    "min_microvia_diameter": 0.2,
    "min_microvia_drill": 0.1,
    "min_silk_clearance": 0.0,
    "min_text_height": 1.0,
    "min_text_thickness": 0.15,
    "min_groove_width": 0.0,
    "min_resolved_spokes": 2,
    "solder_mask_to_copper_clearance": 0.0,
}
VIAS = [(0.45, 0.25), (0.5, 0.3), (0.6, 0.3), (0.8, 0.4)]     # (pad, hole)


def r5(x):
    """Round to 0.005 mm."""
    return round(round(x / 0.005) * 0.005, 3)


def impedance():
    d = json.load(open(IMPEDANCE))
    c = d["classes"]
    return {k: {"L1": {kk: r5(v) for kk, v in c[k]["L1"].items()},
                "inner": {kk: r5(v) for kk, v in c[k]["inner"].items()},
                "ohm": c[k]["target_ohm"]} for k in c}


def netclasses():
    z = impedance()
    # name, track, clearance, via pad, via hole, dp width, dp gap, colour
    cls = [
        ("Default", 0.15, 0.15, 0.5, 0.3, 0.15, 0.15, None),
        ("RF50", z["RF50"]["L1"]["w"], z["RF50"]["L1"]["gap"], 0.5, 0.3,
         z["RF50"]["L1"]["w"], 0.2, "rgba(255, 80, 80, 0.800)"),
        ("CLK50", z["CLK50"]["L1"]["w"], 0.2, 0.5, 0.3,
         z["CLK50"]["L1"]["w"], 0.2, "rgba(255, 170, 0, 0.800)"),
        ("USB3_SS", z["USB3_SS"]["L1"]["w"], 0.2, 0.45, 0.25,
         z["USB3_SS"]["L1"]["w"], z["USB3_SS"]["L1"]["s"], "rgba(80, 160, 255, 0.800)"),
        ("USB2", z["USB2"]["L1"]["w"], 0.2, 0.45, 0.25,
         z["USB2"]["L1"]["w"], z["USB2"]["L1"]["s"], "rgba(80, 220, 255, 0.800)"),
        ("LVDS", z["LVDS"]["L1"]["w"], 0.2, 0.45, 0.25,
         z["LVDS"]["L1"]["w"], z["LVDS"]["L1"]["s"], "rgba(200, 120, 255, 0.800)"),
        ("PWR", 0.5, 0.2, 0.6, 0.3, 0.5, 0.2, "rgba(120, 255, 120, 0.800)"),
    ]
    out = []
    for i, (n, tw, cl, vd, vh, dw, dg, col) in enumerate(cls):
        out.append({
            "bus_width": 12, "clearance": cl, "diff_pair_gap": dg,
            "diff_pair_via_gap": 0.25, "diff_pair_width": dw, "line_style": 0,
            "microvia_diameter": 0.3, "microvia_drill": 0.1, "name": n,
            "pcb_color": col or "rgba(0, 0, 0, 0.000)",
            "priority": 2147483647 if n == "Default" else i - 1,
            "schematic_color": "rgba(0, 0, 0, 0.000)", "track_width": tw,
            "tuning_profile": "", "via_diameter": vd, "via_drill": vh,
            "wire_width": 6})
    return out, z


# Net class patterns: anchored regular expressions on the schematic net
# names (exported netlist 2026-12-10). The sets do not overlap; a net that
# matches no pattern is Default.
NETCLASS_PATTERNS = [
    ("LVDS", r"CLK_160_LVDS_[PN]"),
    ("USB3_SS", r"USB_(SSRX|SSTX)_[PN]|USB_C_(RX|TX)[12]_[PN]|USB_MUX_TX[12]_[PN]"),
    ("USB2", r"USB_D[PM]"),
    ("CLK50", r"CLK_(ADC|DAC|DACQ|FPGA|REF_LO[12]|TCXO)(_[A-Z0-9]+)*|LO[12]_REF(_A)?|TXQ_CLK"),
    ("RF50", r"RF_[A-Z0-9_]+|IF_(RX|RX_BPF|RX_AMP|TX)"
             r"|(WBRX|WBTX)_SB[0-9]_[A-Z0-9]+"
             r"|WBRX_IF(60|140)_[IO]|WBRX_IF[BC]_[MN][0-9]|WBRX_IFA_[DGO]|WBRX_IF_S[PN]"
             r"|WBRX_L[12]_(IN|O|BYP|D|G|HP)|WBRX_PROT"
             r"|(WBRX|WBTX)_MIX_(IN|LO|O|T)[PN]|WBTX_OB_[PN]|WBTX_IF"
             r"|WBTX_(DRV|PRE)_(IN|O|D|G|PAD|BYP)|WBTX_MOD_(O|RF|AC|LO[PN])"
             r"|LO[12]_O[AB]_[PN]|LO[12]_PADB?|LO[12]_DUMMYB?"
             r"|HFRX_B[1-6]_[A-Z0-9]+|HFRX_C[IO][0-9]|HFRX_PRE_(I|O|G|D|TI|TO|BYP)"
             r"|HFRX_AAF_N[0-9]|HFRX_BPF_BYP|DACS_IF[A-Z0-9_]*|DAC_IOUT[AB]"
             r"|DAC_T[AB]|DAC_LPF_N[0-9]|ADC[AB]_SRC|ADCB_CPL_T"),
    ("PWR", r"GND|VBUS|VSYS|V5P6(_TX)?|V3P8|[0-9]V[0-9]_[A-Z0-9]+"
            r"|PWR_(DCIN_[A-Z]+|[A-Z0-9]+_SW|BB_L[12]|BB_VAUX|[A-Z0-9]+_BST|CP2)"
            r"|LO[12]_V(RF|PLL|DIG)|(WBRX|WBTX)_MIX_VCC|(WBRX|WBTX)_[A-Z0-9]+_V|WBRX_BT_FEED"
            r"|(DAC|TXQ)_(A|D)VDD|USB_(AVDD|CVDDQ|U3RX|U3TX|VBUS_FX3)|FPGA_VCCAUX|GPS_VCC_RF"),
]


def dru_text(z):
    rf, us, u2, lv = z["RF50"], z["USB3_SS"], z["USB2"], z["LVDS"]
    edge_refs = ["J201", "J301", "J501", "J1102", "J6001", "J7001", "J1001"]
    cond_edge = " || ".join(f"A.memberOfFootprint('{r}')" for r in edge_refs)
    return f"""(version 1)
# xqsdr main board custom rules. Written by mkpcb.py: change mkpcb.py, not
# this file. Sources: JLCPCB capabilities (6 layers, read 2026-12-10),
# widths from calc/pcb_impedance.py (stack-up JLC06161H-2116).

# --- Controlled impedance: widths per layer group -------------------------
# L1 (outer): CPWG/microstrip over L2. L3/L4 (inner): stripline. L6 is not
# used for impedance-controlled nets (no rule: the net class value applies).
(rule "RF50 L1 CPWG {rf['L1']['w']} mm, gap {rf['L1']['gap']} mm"
  (layer "F.Cu") (condition "A.NetClass == 'RF50' || A.NetClass == 'CLK50'")
  (constraint track_width (min {r5(rf['L1']['w'] - 0.02)}mm) (opt {rf['L1']['w']}mm)))
(rule "RF50 inner stripline {rf['inner']['w']} mm"
  (layer inner) (condition "A.NetClass == 'RF50' || A.NetClass == 'CLK50'")
  (constraint track_width (min {r5(rf['inner']['w'] - 0.02)}mm) (opt {rf['inner']['w']}mm)))
(rule "USB3 SS inner 90 ohm"
  (layer inner) (condition "A.NetClass == 'USB3_SS'")
  (constraint track_width (opt {us['inner']['w']}mm)) (constraint diff_pair_gap (opt {us['inner']['s']}mm)))
(rule "USB2 inner 90 ohm"
  (layer inner) (condition "A.NetClass == 'USB2'")
  (constraint track_width (opt {u2['inner']['w']}mm)) (constraint diff_pair_gap (opt {u2['inner']['s']}mm)))
(rule "LVDS inner 100 ohm"
  (layer inner) (condition "A.NetClass == 'LVDS'")
  (constraint track_width (opt {lv['inner']['w']}mm)) (constraint diff_pair_gap (opt {lv['inner']['s']}mm)))

# Intra-pair skew and uncoupled length.
(rule "USB3 SS skew"
  (condition "A.NetClass == 'USB3_SS' && A.inDiffPair('*')")
  (constraint skew (max 0.15mm)) (constraint diff_pair_uncoupled (max 3mm)))
(rule "USB2 and LVDS skew"
  (condition "(A.NetClass == 'USB2' || A.NetClass == 'LVDS') && A.inDiffPair('*')")
  (constraint skew (max 0.5mm)) (constraint diff_pair_uncoupled (max 5mm)))

# RF and clock lines keep away from logic and control nets (the GND gap of
# the CPWG is the net class clearance, 0.2 mm).
(rule "RF50 and CLK50 to Default nets"
  (condition "(A.NetClass == 'RF50' || A.NetClass == 'CLK50') && B.NetClass == 'Default'")
  (constraint clearance (min 0.3mm)))

# --- BGA fan-out (ECP5 caBGA256 and FX3 BGA-121, 0.8 mm pitch) --------------
# Dog-bone via 0.25/0.45 mm at the centre of four balls; one 0.10 mm track
# between two vias (0.8 - 0.45 = 0.35 mm = 0.10 + 2 x 0.125).
(rule "BGA fan-out track and space"
  (condition "A.intersectsCourtyard('U901') || A.intersectsCourtyard('U1001')")
  (constraint track_width (min 0.09mm) (opt 0.1mm))
  (constraint clearance (min 0.09mm)))

# --- JLCPCB drill and copper rules -----------------------------------------
(rule "PTH pad annular ring (JLC 0.15 min)"
  (condition "A.Type == 'Pad' && A.Pad_Type == 'Through-hole'")
  (constraint annular_width (min 0.15mm)))
(rule "PTH pad hole to hole (JLC 0.45)"
  (condition "A.Type == 'Pad' && B.Type == 'Pad' && A.Pad_Type == 'Through-hole' && B.Pad_Type == 'Through-hole' && !A.isPlated() == !B.isPlated()")
  (constraint hole_to_hole (min 0.45mm)))
(rule "PTH hole to copper, outer (JLC 0.28)"
  (layer outer) (condition "A.Type == 'Pad' && A.Pad_Type == 'Through-hole'")
  (constraint hole_clearance (min 0.28mm)))
(rule "PTH hole to copper, inner (JLC 0.30)"
  (layer inner) (condition "A.Type == 'Pad' && A.Pad_Type == 'Through-hole'")
  (constraint hole_clearance (min 0.3mm)))

# --- Edge: edge-launch SMA and the USB-C receptacle sit on the board edge ---
(rule "edge connectors"
  (condition "{cond_edge}")
  (constraint edge_clearance (min 0mm)))

# --- Power -------------------------------------------------------------------
(rule "switch nodes and input: 0.8 mm min"
  (condition "A.NetClass == 'PWR' && (A.NetName == 'PWR_DCIN_RAW' || A.NetName == 'PWR_DCIN_F' || A.NetName == 'PWR_DCIN_P' || A.NetName == 'VSYS' || A.NetName == 'VBUS')")
  (constraint track_width (min 0.8mm) (opt 1.5mm)))
"""


# ---------------------------------------------------------------------------
# Floor plan (nominal frame NOMINAL; board-local mm, x right, y down;
# left edge x = 0 = RF connectors, right edge = USB-C and DC).
# Courtyard: sum of footprint courtyard boxes of the block, from the
# netlist of 2026-12-10 (edge SMA: only the 5.6 x 11.2 mm on the board).
REGIONS = [
    # id, sheet, title, rects, shield, courtyard mm2, note
    # 2026-12-11: HF RX 6.25 mm (nominal) taller for the relay bank and its
    # filters (live placement); WB RX and ADC tops moved down by the same.
    ("03", "03_hf_rx", "HF RX", [(0, 0, 110, 30.25), (86, 30.25, 110, 33.79)], True, 1535,
     "J301 -> protection -> BPF bank (6 relays, left to right) -> PE4312 -> "
     "PHA-13LN+ -> AAF; output at the right end into the ADC region. "
     "Sub-cans: BPF bank / attenuator + preamp + AAF."),
    ("06", "06_wb_rx", "WB RX", [(0, 30.25, 12, 36), (12, 30.25, 86, 52)], True, 1353,
     "J6001 + bias-tee -> LNA1 -> LNA2 -> sub-band bank -> LTC5510 (lower "
     "right, next to LO1) -> IF filters -> IF amp at the right end, next "
     "to the ADC. Sub-cans: LNAs / filter bank / mixer + IF."),
    ("11a", "11_pa_if", "Coupler input", [(0, 36, 12, 52)], False, 68,
     "J1102 + 51 ohm; the line to K401 (ADC) on L3 stripline under the "
     "WB RX can (L2 GND above)."),
    ("04", "04_adc", "ADC", [(86, 33.79, 120, 50), (110, 30.25, 120, 33.79)], True, 535,
     "AD9251 above the FPGA (bank 6 = FPGA top-left). Analog inputs "
     "(transformers, K401) on the left half under the can, data outputs "
     "down into the FPGA. GPIF passes the right edge on inner layers."),
    ("10", "10_usb", "USB 3 / FX3", [(110, 0, 155, 24), (120, 24, 155, 28)], False, 679,
     "USB-C J1001 on the right edge, HD3SS3220 and ESD at the connector, "
     "FX3 next to them, GPIF to FPGA bank 7 (FPGA top-right)."),
    ("09", "09_fpga", "FPGA", [(86, 50, 120, 84)], False, 711,
     "ECP5 rot 270: bank 6 top-left (ADC), 7 top-right (FX3), 0 right-upper "
     "(headers, LEDs), 1 right-lower (TXQ, enables), 2 bottom-right (DAC, LO "
     "SPI), 3 bottom-left (HF RX/PA/GPS/TCXO), 8 left (config)."),
    ("11b", "11_pa_if", "PA interface (RJ45)", [(0, 52, 36, 74)], False, 495,
     "J1101 on the left edge between the RX and TX SMAs; THVD1450 x2, "
     "PSM712/PESD at the connector, interlock parts."),
    ("08", "08_lo", "LO", [(36, 52, 62, 74)], True, 334,
     "MAX2871 #1 (LO1) upper half next to the RX mixer, #2 (LO2) lower "
     "half next to the TX mixer and the ADL5375. Two sub-cans."),
    ("02a", "02_clock", "Clock", [(62, 52, 86, 68)], True, 214,
     "SiT9365 -> LMK00105 at the centre: CLK_ADC up (~30 mm), CLK_FPGA "
     "right (~20 mm), LO refs left, DACs down. TCXO + squarer next to "
     "bank 3 (FPGA bottom-left)."),
    ("07a", "07_wb_tx", "Q DAC", [(62, 68, 86, 84)], False, 240,
     "AD9744 #2 (U7006) at the left end, above U501 (same x), + Q "
     "baseband LPF towards the ADL5375. TXQ data from bank 1 under the "
     "FPGA (inner layers), matched +-2.5 mm."),
    ("05a", "05_dac", "DAC", [(62, 84, 106, 110), (106, 84, 120, 88)], True, 586,
     "AD9744 #1 (U501) at the left end, 13 mm below U7006 and next to the "
     "ADL5375 (I/Q symmetry, TIMING.md 4.2 and section 6); T501, K501/K502, "
     "54 MHz LPF, IF TX BPF to the right; RF_HF_TX_OUT to J501 on L3 "
     "stripline. DAC_D0-13 from bank 2 matched +-2.5 mm."),
    ("05b", "05_dac", "HF TX out", [(0, 88, 14, 102)], False, 62,
     "J501 (to the PA) and the end of the RF_HF_TX_OUT line."),
    ("07b", "07_wb_tx", "WB TX", [(0, 74, 14, 88), (14, 74, 62, 110)], True, 948,
     "ADL5375 + LTC5510 TX at the right side (LO2, IF_TX, TXI/TXQ), PE42420, "
     "sub-band filters, PHA-1+ driver; output to J7001 on the left edge."),
    ("02b", "02_clock", "GPS", [(106, 88, 128, 110)], False, 250,
     "MAX-M10S + J201 on the bottom edge; antenna bias parts. No buck "
     "inductor within 20 mm (see zone SW)."),
    ("01", "01_power", "Power", [(130, 28, 155, 82), (128, 88, 155, 110)], False, 1390,
     "J101 + protection + TPS2121 at the bottom right; bucks only in zone "
     "SW; LDOs on the left side of the region, RF LDO outputs go to the "
     "blocks on L5. Also the expansion power switches (sheet 09: TPS2553 "
     "3V3_EXP, TPS7A2050 5V0_EXP, AO3407A + PTC VSYS_EXP) next to P1."),
    ("12", "09_fpga", "Expansion P1/P2", [(120, 26, 130, 88), (130, 82, 152, 88)], False, 520,
     "Female headers on top, digital side, no shield can: P1 (2x20) "
     "vertical along x = 125 next to FPGA bank 0 (right-upper); P2 (2x8) "
     "horizontal below the power region. 33 ohm series resistors near "
     "the FPGA, TPD4E05U06 at the header pins, 10 MHz squarer next to P2. "
     "11.05 mm sockets (Samtec ESQ, hand-fitted): add-on bottom parts "
     "<= 4.0 mm over the 6.0 mm cans of 03/04/05a, <= 7.0 mm over the "
     "digital side (CONNECTIONS.md 3.3)."),
]
# Additional zones (drawn on the floor plan layer).
ZONES = [
    ("SW", "switching regulators and their inductors only here",
     [(132, 40, 155, 72)]),
]
# Connectors (fixed) and main ICs (start positions). Edge connectors: "edge"
# gives the edge; the script keeps them on it for every board size.
# (ref, x, y, rot, edge, note). Coordinates are for the NOMINAL frame.
PARTS = [
    ("J301", 2.54, 14.0, 180, "L", "HF RX in (from the PA T/R relay)"),
    ("J6001", 2.54, 30.0, 180, "L", "WB RX antenna (bias-tee)"),
    ("J1102", 2.54, 44.0, 180, "L", "coupler sample in (from the PA)"),
    ("J1101", 12.6, 58.55, 270, "L", "RJ45 to the PA (opening at x = 0)"),
    ("J7001", 2.54, 81.0, 180, "L", "WB TX out"),
    ("J501", 2.54, 95.0, 180, "L", "HF TX out (to the PA)"),
    ("J201", 118.0, NOMINAL[1] - 2.54, 270, "B", "GPS antenna"),
    ("J1001", NOMINAL[0] - 4.325, 14.0, 90, "R", "USB-C (PCB edge line of the footprint on the edge)"),
    ("J101", NOMINAL[0] - 13.1, 94.5, 270, "R", "XT30 DC input (mating face on the edge)"),
    ("H1", 4.0, 4.0, 0, "C", "M3, GND"), ("H2", NOMINAL[0] - 4.0, 4.0, 0, "C", "M3, GND"),
    ("H3", 4.0, NOMINAL[1] - 4.0, 0, "C", "M3, GND"),
    ("H4", NOMINAL[0] - 4.0, NOMINAL[1] - 4.0, 0, "C", "M3, GND"),
    ("U901", 103.0, 67.0, 270, "", "ECP5 (bank plan in region 09)"),
    ("U1001", 130.0, 13.0, 0, "", "FX3"),
    ("U401", 100.0, 39.29, 0, "", "AD9251"),
    ("U501", 70.0, 92.0, 0, "", "AD9744 #1 (I), side by side with U7006 (TIMING.md 4.2)"),
    ("U7006", 70.0, 79.0, 0, "", "AD9744 #2 (Q), CLK_DAC / CLK_DACQ matched +-2 mm"),
    ("U202", 78.0, 61.0, 0, "", "LMK00105"),
    ("U201", 67.0, 62.0, 0, "", "SiT9365"),
    ("U801", 49.0, 60.0, 0, "", "MAX2871 LO1"),
    ("U802", 49.0, 69.0, 0, "", "MAX2871 LO2"),
    ("U6013", 66.0, 46.0, 0, "", "LTC5510 RX mixer"),
    ("U7002", 52.0, 80.0, 0, "", "LTC5510 TX mixer"),
    ("U7007", 56.0, 90.0, 0, "", "ADL5375"),
    ("U207", 114.0, 98.0, 0, "", "MAX-M10S"),
    # Placed live 2026-12-11: both vertical and parallel, top ends level, so
    # one add-on board rests on both. P901 along the right edge between USB-C
    # and the DC input; P902 in the expansion strip between ADC and power.
    ("P901", 151.71, 29.70, 0, "R", "expansion header 2x20 female 11.05 mm"),
    ("P902", 126.25, 29.70, 0, "", "expansion header 2x8 female 11.05 mm"),
]


def scale_rect(r, sx, sy):
    return tuple(round(v * s, 2) for v, s in zip(r, (sx, sy, sx, sy)))


def part_pos(p, W, H, sx, sy):
    ref, x, y, rot, edge, note = p
    nx, ny = NOMINAL
    if edge == "L":
        return x, round(y * sy, 2)
    if edge == "R":
        return round(W - (nx - x), 3), round(y * sy, 2)
    if edge == "B":
        return round(x * sx, 2), round(H - (ny - y), 3)
    if edge == "C":
        return (x if x < nx / 2 else W - (nx - x)), (y if y < ny / 2 else H - (ny - y))
    return round(x * sx, 2), round(y * sy, 2)


def rect_area(rs, W, H):
    holes = [(0, 0, 8, 8), (W - 8, 0, W, 8), (0, H - 8, 8, H), (W - 8, H - 8, W, H)]
    def ov(a, b):
        return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return sum((r[2] - r[0]) * (r[3] - r[1]) for r in rs) - sum(ov(r, h) for r in rs for h in holes)


def floorplan(W, H):
    sx, sy = W / NOMINAL[0], H / NOMINAL[1]
    regs = []
    for rid, sheet, title, rects, shield, cy, note in REGIONS:
        rr = [scale_rect(r, sx, sy) for r in rects]
        a = rect_area(rr, W, H)
        regs.append({"id": rid, "sheet": sheet, "title": title, "rects": rr,
                     "shield_frame": shield, "area_mm2": round(a),
                     "courtyard_mm2": cy, "fill_pct": round(100 * cy / a, 1),
                     "note": note})
    parts = []
    for p in PARTS:
        x, y = part_pos(p, W, H, sx, sy)
        parts.append({"ref": p[0], "x": x, "y": y, "rot": p[3],
                      "fixed": bool(p[4]), "edge": {"L": "left", "R": "right",
                      "B": "bottom", "C": "corner", "": ""}[p[4]], "note": p[5]})
    zones = [{"id": z[0], "note": z[1], "rects": [scale_rect(r, sx, sy) for r in z[2]]}
             for z in ZONES]
    return {
        "_info": "Written by mkpcb.py. Board-local mm: origin = top-left "
                 "corner of the outline, x right, y down. pcbnew coordinate "
                 f"= local + ({ORIGIN[0]}, {ORIGIN[1]}). Rotation in degrees, "
                 "KiCad convention (counter-clockwise).",
        "board": {"width": W, "height": H, "corner_radius": CORNER_R,
                  "origin_in_pcbnew": list(ORIGIN), "nominal_frame": list(NOMINAL)},
        "edges": {"left": "RF: RX SMAs (top), RJ45 to PA (middle), TX SMAs (bottom)",
                  "right": "USB-C (top), DC input XT30 (bottom)",
                  "bottom": "GPS SMA J201", "top": "none"},
        "regions": regs, "zones": zones, "parts": parts,
    }


# ---------------------------------------------------------------------------
def stackup_sexpr():
    L = ["\t\t(stackup"]
    for item in STACKUP:
        name, typ = item[0], item[1]
        if len(item) == 2:
            L.append(f'\t\t\t(layer "{name}" (type "{typ}"))')
        elif typ == "copper":
            L.append(f'\t\t\t(layer "{name}" (type "copper") (thickness {item[2]}))')
        elif isinstance(item[2], list):
            subs = item[2]
            t, m, er, df = subs[0]
            s = (f'\t\t\t(layer "{name}" (type "{typ}") (thickness {t}) '
                 f'(material "{m}") (epsilon_r {er}) (loss_tangent {df})')
            for t, m, er, df in subs[1:]:
                s += (f' addsublayer (thickness {t}) (material "{m}") '
                      f'(epsilon_r {er}) (loss_tangent {df})')
            L.append(s + ")")
        else:
            L.append(f'\t\t\t(layer "{name}" (type "{typ}") (thickness {item[2]}) '
                     f'(material "{item[3]}") (epsilon_r {item[4]}) (loss_tangent {item[5]}))')
    L += ['\t\t\t(copper_finish "ENIG")', "\t\t\t(dielectric_constraints yes)",
          "\t\t)"]
    return "\n".join(L)


def board_has_parts(path):
    if not os.path.exists(path):
        return False
    refs = re.findall(r'\(property "Reference" "([^"]+)"', open(path).read())
    return any(not re.fullmatch(r"H[1-4]", r) for r in refs)


def write_board(W, H, fp):
    import pcbnew
    mm = pcbnew.FromMM
    def P(x, y):
        return pcbnew.VECTOR2I(mm(ORIGIN[0] + x), mm(ORIGIN[1] + y))

    b = pcbnew.NewBoard(PCB)
    b.SetCopperLayerCount(6)
    ds = b.GetDesignSettings()
    ds.SetBoardThickness(mm(1.594))
    ds.m_FillVias = True        # POFV: JLC default on 6 layers and up
    ds.m_CapVias = True
    ds.m_TentViasFront = True
    ds.m_TentViasBack = True
    ds.SetAuxOrigin(P(0, 0))
    ds.SetGridOrigin(P(0, 0))
    for std, (uname, ltype) in LAYERS.items():
        lid = b.GetLayerID(std)
        b.SetLayerName(lid, uname)
        b.SetLayerType(lid, {"signal": pcbnew.LT_SIGNAL, "power": pcbnew.LT_POWER,
                             "mixed": pcbnew.LT_MIXED}[ltype])
    b.SetLayerName(pcbnew.User_1, "floorplan")

    tb = b.GetTitleBlock()
    tb.SetTitle("xqsdr main board")
    tb.SetRevision("A")
    tb.SetCompany(PROJECT)
    tb.SetComment(0, "Stack-up JLC06161H-2116, 6 layers 1.6 mm, ENIG, POFV")
    tb.SetComment(1, "Floor plan on layer User.1 (floorplan.json, FLOORPLAN.md)")
    tb.SetComment(2, SCH_COPYRIGHT)
    tb.SetComment(3, SCH_LICENSE)

    # Outline: rounded rectangle on Edge.Cuts.
    r = CORNER_R
    segs = [((r, 0), (W - r, 0)), ((W, r), (W, H - r)), ((W - r, H), (r, H)), ((0, H - r), (0, r))]
    for a, c in segs:
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.05))
        s.SetStart(P(*a)); s.SetEnd(P(*c)); b.Add(s)
    for (cx, cy), (kx, ky), (sx0, sy0), (ex, ey) in [
            ((r, r), (0, 0), (0, r), (r, 0)), ((W - r, r), (W, 0), (W - r, 0), (W, r)),
            ((W - r, H - r), (W, H), (W, H - r), (W - r, H)), ((r, H - r), (0, H), (r, H), (0, H - r))]:
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_ARC)
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.05))
        k = r / math.hypot(kx - cx, ky - cy)          # mid point towards the corner
        s.SetArcGeometry(P(sx0, sy0), P(cx + (kx - cx) * k, cy + (ky - cy) * k), P(ex, ey))
        b.Add(s)

    # Mounting holes: plated M3 with via ring, on GND, board-only.
    gnd = pcbnew.NETINFO_ITEM(b, "GND")
    b.Add(gnd)
    lib = "/usr/share/kicad/footprints/MountingHole.pretty"
    for p in fp["parts"]:
        if not re.fullmatch(r"H[1-4]", p["ref"]):
            continue
        f = pcbnew.FootprintLoad(lib, "MountingHole_3.2mm_M3_Pad_Via")
        f.SetReference(p["ref"])
        f.Reference().SetVisible(False)
        f.SetPosition(P(p["x"], p["y"]))
        f.SetBoardOnly(True)
        f.SetExcludedFromBOM(True)
        f.SetExcludedFromPosFiles(True)
        for pad in f.Pads():
            pad.SetNet(gnd)
        f.SetLocked(True)
        b.Add(f)

    # Floor plan graphics on User.1.
    def rect(x0, y0, x1, y1, w=0.15):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECTANGLE)
        s.SetLayer(pcbnew.User_1); s.SetWidth(mm(w))
        s.SetStart(P(x0, y0)); s.SetEnd(P(x1, y1)); b.Add(s)

    def text(x, y, t, size=1.2):
        s = pcbnew.PCB_TEXT(b)
        s.SetLayer(pcbnew.User_1); s.SetText(t)
        s.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        s.SetTextThickness(mm(size * 0.13))
        s.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
        s.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_TOP)
        s.SetPosition(P(x, y)); b.Add(s)

    for g in fp["regions"]:
        for rr in g["rects"]:
            rect(*rr, w=0.3 if g["shield_frame"] else 0.15)
        x0, y0, x1, y1 = max(g["rects"], key=lambda q: (q[2] - q[0]) * (q[3] - q[1]))
        lbl = f'{g["id"]} {g["title"]}' + (" [can]" if g["shield_frame"] else "")
        dx = 9.0 if (x0 < 8 or x1 > W - 8) and (y0 < 8 or y1 > H - 8) and x0 < 8 else 1.0
        text(x0 + dx, y0 + 1.0, lbl, 1.5)
        text(x0 + dx, y0 + 3.2, f'{g["courtyard_mm2"]}/{g["area_mm2"]} mm2 = {g["fill_pct"]} %', 1.0)
    for z in fp["zones"]:
        for rr in z["rects"]:
            rect(*rr, w=0.1)
            text(rr[0] + 1.0, rr[3] - 2.5, "zone " + z["id"] + ": bucks", 1.0)
    for p in fp["parts"]:
        if p["edge"] in ("", "corner"):
            if p["edge"] == "":
                text(p["x"] - 1.5, p["y"] - 0.6, "+" + p["ref"], 1.0)
            continue
        # connector marker: small cross + reference
        x, y = p["x"], p["y"]
        for a, c in (((x - 1.5, y), (x + 1.5, y)), ((x, y - 1.5), (x, y + 1.5))):
            s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
            s.SetLayer(pcbnew.User_1); s.SetWidth(mm(0.15))
            s.SetStart(P(*a)); s.SetEnd(P(*c)); b.Add(s)
        text(x + 2.0, y - 0.6 if p["edge"] != "bottom" else y - 4.0, p["ref"], 1.2)

    pcbnew.SaveBoard(PCB, b)

    # Stack-up: insert the s-expression (the SWIG wrapper of BOARD_STACKUP
    # is not usable in 10.0.8), then let pcbnew read and write it once.
    t = open(PCB).read()
    t = re.sub(r"\n\t\t\(stackup\n.*?\n\t\t\)\n", "\n", t, flags=re.S)
    t = t.replace("\t(setup\n", "\t(setup\n" + stackup_sexpr() + "\n", 1)
    open(PCB, "w").write(t)
    b = pcbnew.LoadBoard(PCB)
    pcbnew.SaveBoard(PCB, b)


def write_rules():
    classes, z = netclasses()
    pro = json.load(open(PRO))
    board = pro.setdefault("board", {})
    ds = board.setdefault("design_settings", {})
    ds.setdefault("rules", {}).update(RULES)
    ds["track_widths"] = [0.0] + sorted({0.1, 0.15, 0.2, 0.3, 0.5, 0.8, 1.0, 1.5,
                                         z["RF50"]["L1"]["w"], z["RF50"]["inner"]["w"]})
    ds["via_dimensions"] = [{"diameter": 0.0, "drill": 0.0}] + \
        [{"diameter": d, "drill": h} for d, h in VIAS]
    dps = {(z[k][g]["w"], z[k][g]["s"]) for k in ("USB3_SS", "LVDS") for g in ("L1", "inner")}
    ds["diff_pair_dimensions"] = [{"gap": 0.0, "via_gap": 0.0, "width": 0.0}] + \
        [{"gap": s, "via_gap": 0.25, "width": w} for w, s in sorted(dps)]
    ns = pro.setdefault("net_settings", {})
    ns["classes"] = classes
    ns["meta"] = ns.get("meta", {"version": 5})
    ns["netclass_patterns"] = [{"netclass": c, "pattern": p} for c, p in NETCLASS_PATTERNS]
    ns.setdefault("netclass_assignments", {})
    ns.setdefault("net_colors", {})
    open(PRO, "w").write(json.dumps(pro, indent=2) + "\n")
    open(DRU, "w").write(dru_text(z))


def place():
    import pcbnew
    fp = json.load(open(FLOORPLAN))
    b = pcbnew.LoadBoard(PCB)
    ox, oy = fp["board"]["origin_in_pcbnew"]
    n = 0
    for p in fp["parts"]:
        f = b.FindFootprintByReference(p["ref"])
        if f is None:
            print("not on the board:", p["ref"])
            continue
        f.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(ox + p["x"]), pcbnew.FromMM(oy + p["y"])))
        f.SetOrientationDegrees(p["rot"])
        if p["fixed"]:
            f.SetLocked(True)
        n += 1
    pcbnew.SaveBoard(PCB, b)
    print(f"{n} parts placed")


def main():
    args = sys.argv[1:]
    if "--place" in args:
        return place()
    W, H = DEFAULT_SIZE
    if "--size" in args:
        W, H = map(float, args[args.index("--size") + 1].lower().split("x"))
    fp = floorplan(W, H)
    if "--rules-only" not in args:
        if board_has_parts(PCB) and "--force" not in args:
            sys.exit(f"{PCB} has footprints: not replaced (use --force)")
        json.dump(fp, open(FLOORPLAN, "w"), indent=1)
        write_board(W, H, fp)
    write_rules()
    if "--rules-only" in args:
        print("rules, net classes and .kicad_dru written")
        return
    print(f"board {W} x {H} mm written; fill per region:")
    for g in fp["regions"]:
        print(f'  {g["id"]:4s} {g["title"]:22s} {g["area_mm2"]:5d} mm2  {g["fill_pct"]:5.1f} %')


if __name__ == "__main__":
    main()
