#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""PA board PCB set-up: empty board, stack-up, design rules, net classes,
floor plan, heat-sink and antenna-island areas, slug via farm. The source
of all values is this file; FLOORPLAN.md gives the reasons.

Usage (pcbnew must be closed):
  python3 mkpcb.py               write xqsdr_pa.kicad_pcb, the board part of
                                 xqsdr_pa.kicad_pro, xqsdr_pa.kicad_dru and
                                 floorplan.json
  python3 mkpcb.py --rules-only  write only .kicad_pro rules, net classes and
                                 .kicad_dru (keeps the board file)
  python3 mkpcb.py --place       after the footprint import (F8): move the
                                 parts of floorplan.json to their positions
                                 (connectors, holes, PD55015-E, NTC locked)
  python3 mkpcb.py --viafarm     after --place: write the slug via farms of
                                 Q3001/Q3002 (GND, replaces an earlier farm)
  --force                        replace a board file that has footprints

The script does not write a board file that contains footprints other than
the mounting holes, unless --force is given. It does not touch the
schematic part of xqsdr_pa.kicad_pro.

Do not call this file gen_*.py: build.sh runs every gen_*.py.
"""
import json, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "common"))
from copyright import SCH_COPYRIGHT, SCH_LICENSE  # noqa: E402

PROJECT = "xqsdr_pa"
PCB = os.path.join(HERE, PROJECT + ".kicad_pcb")
PRO = os.path.join(HERE, PROJECT + ".kicad_pro")
DRU = os.path.join(HERE, PROJECT + ".kicad_dru")
FLOORPLAN = os.path.join(HERE, "floorplan.json")
IMPEDANCE = os.path.join(HERE, "..", "..", "calc", "pa_pcb_impedance.json")
MAIN_FLOORPLAN = os.path.join(HERE, "..", "main", "floorplan.json")

# Board position on the drawing sheet (board-local 0,0 = top-left corner of
# the outline; pcbnew coordinate = local + ORIGIN).
ORIGIN = (50.0, 30.0)
SIZE = (190.0, 150.0)          # FLOORPLAN.md section 1
CORNER_R = 3.0
THICKNESS = 0.8

# ---------------------------------------------------------------------------
# Stack-up: JLCPCB JLC04082H-7628 (4 layers, 0.8 mm, outer 2 oz, inner
# 0.5 oz; the JLC default for this combination, no stack-up fee). Source:
# the JLC stack-up list of the order page (service behind
# https://jlcpcb.com/impedance), read 2026-12-10. Er: JLC prepreg table
# (7628: 4.4), core 4.6 (JLC general core value). Df: Nan Ya NP-155F family
# (as the main board).
STACKUP = [
    ("F.SilkS", "Top Silk Screen"), ("F.Paste", "Top Solder Paste"),
    ("F.Mask", "Top Solder Mask", 0.0152, "LPI", 3.8, 0.025),
    ("F.Cu", "copper", 0.07),
    ("dielectric 1", "prepreg", [(0.2104, "7628 (NP-155F)", 4.4, 0.018)]),
    ("In1.Cu", "copper", 0.0152),
    ("dielectric 2", "core", [(0.20, "Core (NP-155F)", 4.6, 0.016)]),
    ("In2.Cu", "copper", 0.0152),
    ("dielectric 3", "prepreg", [(0.2104, "7628 (NP-155F)", 4.4, 0.018)]),
    ("B.Cu", "copper", 0.07),
    ("B.Mask", "Bottom Solder Mask", 0.0152, "LPI", 3.8, 0.025),
    ("B.Paste", "Bottom Solder Paste"), ("B.SilkS", "Bottom Silk Screen"),
]
LAYERS = {
    "F.Cu": ("L1_TOP", "signal"), "In1.Cu": ("L2_GND", "power"),
    "In2.Cu": ("L3_SIG_PWR", "mixed"), "B.Cu": ("L4_GND_HS", "power"),
}

# ---------------------------------------------------------------------------
# JLCPCB multilayer capability (https://jlcpcb.com/capabilities/pcb-capabilities,
# read 2026-12-10) and the project policy on the safe side of it.
#   2 oz track/space 0.16 mm ("2 oz: 0.16 / 0.16 mm"); policy 0.20/0.20
#   via 0.15/0.25 min; "0.2 or 0.25 mm hole with via diameter < 0.45 mm costs
#   more" -> 0.3/0.5 min
#   via-in-pad: epoxy or copper-paste filled and capped, holes 0.15-0.55 mm;
#   default and free only from 6 layers ("POFV for 4-layer PCBs still
#   requires charges", jlcpcb.com/news/free-via-in-pad-6-20-layer-pcbs-pofv)
#   via hole to hole 0.20, PTH pad hole to hole 0.45, PTH to track 0.28
#   (0.35 preferred), PTH annular ring 2 oz: 0.254 mm or above
RULES = {
    "min_clearance": 0.16,
    "min_connection": 0.16,
    "min_track_width": 0.16,
    "min_via_diameter": 0.5,
    "min_through_hole_diameter": 0.3,
    "min_via_annular_width": 0.1,
    "min_hole_clearance": 0.25,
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
VIAS = [(0.5, 0.3), (0.6, 0.3), (0.8, 0.4), (1.0, 0.5)]     # (pad, hole)

# ---------------------------------------------------------------------------
# Currents and copper widths (FLOORPLAN.md section 3.2).
CU_OUT_MM = 0.07
R_PA = 4.5
P_OUT = 15.0
I_LOWZ_MATCHED = math.sqrt(P_OUT / R_PA)              # 1.83 A rms at 4.5 ohm
# Worst-case arm currents at VSWR 3 (calc/pa_lpf_real.json, Irms_A):
I_LOWZ_WC = [(2.88, 29.7e6, "12-10 m arm 3"), (2.84, 14.35e6, "30-20 m arm 5"),
             (2.70, 54.0e6, "6 m arm 1"), (2.74, 2.0e6, "160 m arm 1")]
I_DRAIN_DC = 1.723                                    # hardware limit, high corner
I_DRAIN_RF = 2.88 / 2                                 # half of the filter input
I_VIN_FUSE = 7.5
I_VIN_CONT = 4.0
I_VDRAIN = 2 * I_DRAIN_DC
I_ANT_WC = (0.82, 54.0e6)                             # 50 ohm side, VSWR 3


def skin_mm(f):
    """Skin depth of copper (mm)."""
    return math.sqrt(1.72e-8 / (math.pi * f * 4e-7 * math.pi)) * 1e3


def i_equiv(i_rms, f, t=CU_OUT_MM):
    """DC current with the same loss: RF current on one face, depth delta."""
    return i_rms * math.sqrt(max(1.0, t / skin_mm(f)))


def ipc2221_width(i, dt, t=CU_OUT_MM, external=True):
    """IPC-2221 conductor width (mm) for current i (A) and rise dt (K)."""
    k = 0.048 if external else 0.024
    area_mil2 = (i / (k * dt ** 0.44)) ** (1 / 0.725)
    return area_mil2 / (t / 0.0254) * 0.0254


def widths():
    out = {}
    lw = []
    for i, f, what in I_LOWZ_WC:
        ie = i_equiv(i, f)
        lw.append({"case": what, "i_rms": i, "f_MHz": f / 1e6,
                   "skin_um": round(skin_mm(f) * 1e3, 1), "i_equiv_dc": round(ie, 2),
                   "w_dT10": round(ipc2221_width(ie, 10), 2),
                   "w_dT20": round(ipc2221_width(ie, 20), 2)})
    out["lowz_arms"] = lw
    ie = math.hypot(I_DRAIN_DC, i_equiv(I_DRAIN_RF, 54e6))
    out["drain"] = {"i_dc": I_DRAIN_DC, "i_rf": I_DRAIN_RF, "i_equiv_dc": round(ie, 2),
                    "w_dT10": round(ipc2221_width(ie, 10), 2)}
    out["vin"] = {"i_cont": I_VIN_CONT, "w_cont_dT10": round(ipc2221_width(I_VIN_CONT, 10), 2),
                  "i_fuse": I_VIN_FUSE, "w_fuse_dT10": round(ipc2221_width(I_VIN_FUSE, 10), 2),
                  "w_fuse_dT20": round(ipc2221_width(I_VIN_FUSE, 20), 2)}
    out["vdrain"] = {"i": round(I_VDRAIN, 2), "w_dT10": round(ipc2221_width(I_VDRAIN, 10), 2)}
    ie = i_equiv(*I_ANT_WC)
    out["ant"] = {"i_rms": I_ANT_WC[0], "i_equiv_dc": round(ie, 2),
                  "w_dT10": round(ipc2221_width(ie, 10), 2)}
    out["lowz_matched_i_rms"] = round(I_LOWZ_MATCHED, 2)
    return out


def r5(x):
    return round(round(x / 0.005) * 0.005, 3)


def impedance():
    d = json.load(open(IMPEDANCE))
    return {"rf50_w": r5(d["RF50"]["L1"]["w"]), "rf50_gap": d["RF50"]["L1"]["gap"],
            "rf50_l3_w": r5(d["RF50"]["L3"]["w"]),
            "hv_w": r5(d["RF50_HV"]["L1"]["w"]), "hv_gap": d["RF50_HV"]["L1"]["gap"],
            "ms_w": r5(d["L1_microstrip_50"]),
            "bus45_w": round(d["lowz_width"]["4.5"], 1), "bus6_w": round(d["lowz_width"]["6.0"], 1),
            "lowz_table": d["lowz_table"]}


# Clearances (FLOORPLAN.md section 3.3): IPC-2221B Table 6-1, B2 (external
# conductor, uncoated): 0.1 mm up to 30 V, 0.6 mm for 31-100 V.
CLR_HV = 0.6
CLR_LOWZ = 0.3
W_LOWZ = 2.5        # LOWZ arms and links; the bus itself is wider (DRU)
W_VIN = 2.5         # 7.5 A fuse rating at dT 10 K
W_DRAIN = 1.8       # = drain lead pad width (> 1.3 mm for dT 10 K)


def netclasses():
    z = impedance()
    # name, track, clearance, via pad, via hole, colour
    cls = [
        ("Default", 0.2, 0.2, 0.5, 0.3, None),
        ("RF50", z["rf50_w"], z["rf50_gap"], 0.5, 0.3, "rgba(255, 80, 80, 0.800)"),
        ("RF50_HV", z["hv_w"], CLR_HV, 0.6, 0.3, "rgba(255, 0, 160, 0.800)"),
        ("LPF", 2.0, CLR_HV, 0.8, 0.4, "rgba(255, 140, 0, 0.800)"),
        ("LOWZ", W_LOWZ, CLR_LOWZ, 1.0, 0.5, "rgba(200, 0, 0, 0.800)"),
        ("DRAIN", W_DRAIN, CLR_HV, 1.0, 0.5, "rgba(160, 0, 255, 0.800)"),
        ("GATE", 1.0, 0.25, 0.6, 0.3, "rgba(80, 160, 255, 0.800)"),
        ("ISLAND", 1.0, CLR_HV, 0.6, 0.3, "rgba(255, 255, 0, 0.800)"),
        ("PWR_HI", W_VIN, 0.25, 1.0, 0.5, "rgba(0, 200, 0, 0.800)"),
        ("PWR", 0.5, 0.2, 0.6, 0.3, "rgba(120, 255, 120, 0.800)"),
    ]
    out = []
    for i, (n, tw, cl, vd, vh, col) in enumerate(cls):
        out.append({
            "bus_width": 12, "clearance": cl, "diff_pair_gap": 0.2,
            "diff_pair_via_gap": 0.25, "diff_pair_width": 0.2, "line_style": 0,
            "microvia_diameter": 0.3, "microvia_drill": 0.1, "name": n,
            "pcb_color": col or "rgba(0, 0, 0, 0.000)",
            "priority": 2147483647 if n == "Default" else i - 1,
            "schematic_color": "rgba(0, 0, 0, 0.000)", "track_width": tw,
            "tuning_profile": "", "via_diameter": vd, "via_drill": vh,
            "wire_width": 6})
    return out, z


# Net class patterns: anchored regular expressions on the schematic net
# names (netlist of 2026-12-10). The sets do not overlap; other nets are
# Default.
NETCLASS_PATTERNS = [
    ("RF50", r"RF_HF_TX_OUT|RF_HF_RX_IN|RF_CPL_IN|PA_PAD_OUT|PA_DRV_(IN|OUT)"
             r"|PA_XF_SEC|PA_RX_MID|PA_CPL_SO"),
    ("RF50_HV", r"PA_LPF_BUS|PA_ANT|PA_LPF[0-9]+_OUT"),
    ("LPF", r"PA_LPF[0-9]+_(N|T|A)[0-9_]+"),
    ("LOWZ", r"PA_RF_OUT|PA_LPF[0-9]+_IN"),
    ("DRAIN", r"PA_D_[12]|PA_FBL?_[12]|PA_CLAMP"),
    ("GATE", r"PA_G_[12]|PA_GN_[12]|PA_GDRV"),
    ("ISLAND", r"PA_ANT_SH"),
    ("PWR_HI", r"PA_VIN_RAW|PA_VIN_F|PA_VIN|PA_VDRAIN|PA_DF_[12]"),
    ("PWR", r"GND|PA_3V3|PA_5V|PA_V8|PA_V8_DRV|PA_FAN_N|PA_LPF_COIL_[0-9]+|PA_TR_COIL"),
]


def dru_text(z):
    edge = " || ".join(f"A.memberOfFootprint('{r}')" for r in ("J1001", "J7001"))
    hsx = " || ".join(f"A.intersectsArea('{n}')" for n, _ in EXPOSED_NAMES)
    return f"""(version 1)
# xqsdr PA board custom rules. Written by mkpcb.py: change mkpcb.py, not
# this file. Sources: JLCPCB capabilities (multilayer, 2 oz, read
# 2026-12-10), widths from calc/pa_pcb_impedance.py (JLC04082H-7628),
# DECISIONS.md 6.2 (island rule), FLOORPLAN.md (reasons).

# --- 50 ohm lines ------------------------------------------------------------
(rule "RF50 L1 CPWG {z['rf50_w']} mm, gap {z['rf50_gap']} mm"
  (layer "F.Cu") (condition "A.NetClass == 'RF50'")
  (constraint track_width (min {r5(z['rf50_w'] - 0.03)}mm) (opt {z['rf50_w']}mm)))
(rule "RF50 L3 stripline {z['rf50_l3_w']} mm"
  (layer "In2.Cu") (condition "A.NetClass == 'RF50'")
  (constraint track_width (min {r5(z['rf50_l3_w'] - 0.02)}mm) (opt {z['rf50_l3_w']}mm)))
(rule "RF50_HV L1 {z['hv_w']} mm, {CLR_HV} mm to GND"
  (layer "F.Cu") (condition "A.NetClass == 'RF50_HV'")
  (constraint track_width (min {r5(z['hv_w'] - 0.03)}mm) (opt {z['hv_w']}mm)))
(rule "RF50_HV, LPF and LOWZ only on L1"
  (layer inner) (condition "A.NetClass == 'RF50_HV' || A.NetClass == 'LPF' || A.NetClass == 'LOWZ'")
  (constraint disallow track))

# --- 4.5 ohm side --------------------------------------------------------------
# Input bus PA_RF_OUT: microstrip with Z0 near R_PA (4.5-6 ohm) along the
# input relay row (FLOORPLAN.md 3.2).
(rule "LOWZ bus PA_RF_OUT {z['bus6_w']}-{z['bus45_w']} mm"
  (condition "A.NetName == 'PA_RF_OUT'")
  (constraint track_width (min {z['bus6_w']}mm) (opt {z['bus45_w']}mm)))
(rule "LOWZ arms {W_LOWZ} mm min"
  (condition "A.NetClass == 'LOWZ' && A.NetName != 'PA_RF_OUT'")
  (constraint track_width (min {W_LOWZ}mm)))

# --- Power ---------------------------------------------------------------------
(rule "DC input and drain supply {W_VIN} mm min"
  (condition "A.NetName == 'PA_VIN_RAW' || A.NetName == 'PA_VIN_F' || A.NetName == 'PA_VIN' || A.NetName == 'PA_VDRAIN'")
  (constraint track_width (min {W_VIN}mm)))

# --- Antenna island (DECISIONS.md 6.2, sheet 06 note) ----------------------------
# The J6002 shell copper (PA_ANT_SH) touches GND only through the four
# 1.6 ohm shunts. Under the island: no copper on L2-L4 (rule area
# ISLAND_J6002_KO). Inside the island: no GND track, no via of any net.
(rule "island: no GND track or via"
  (condition "A.NetName == 'GND' && A.intersectsArea('ISLAND_J6002')")
  (constraint disallow track via))
(rule "island: no via (no stitching)"
  (condition "A.Type == 'Via' && A.intersectsArea('ISLAND_J6002')")
  (constraint disallow via))
(rule "island: {CLR_HV} mm to other nets"
  (condition "A.NetClass == 'ISLAND' && B.NetName != 'PA_ANT_SH' && B.NetName != 'PA_ANT'")
  (constraint clearance (min {CLR_HV}mm)))

# --- Heat sink (bottom side, GND) --------------------------------------------------
# HEATSINK = outline of the heat sink under the board: no through-hole pad
# other than GND (component leads would touch the heat sink). HS_EXPOSED_*
# = bare copper (mask opening) on B.Cu: GND only, no other via or track.
(rule "heat sink: no THT lead except GND"
  (condition "A.Type == 'Pad' && A.Pad_Type == 'Through-hole' && A.NetName != 'GND' && A.intersectsArea('HEATSINK')")
  (constraint disallow pad))
(rule "heat sink exposed copper: GND only"
  (layer "B.Cu") (condition "A.NetName != 'GND' && A.NetName != '' && ({hsx})")
  (constraint disallow track via zone))

# --- JLCPCB drill and copper rules (multilayer, 2 oz outer) ------------------------
(rule "PTH pad annular ring (JLC 2 oz 0.254)"
  (condition "A.Type == 'Pad' && A.Pad_Type == 'Through-hole'")
  (constraint annular_width (min 0.25mm)))
(rule "PTH pad hole to hole (JLC 0.45)"
  (condition "A.Type == 'Pad' && B.Type == 'Pad' && A.Pad_Type == 'Through-hole' && B.Pad_Type == 'Through-hole' && !A.isPlated() == !B.isPlated()")
  (constraint hole_to_hole (min 0.45mm)))
(rule "PTH hole to copper, outer (JLC 0.28)"
  (layer outer) (condition "A.Type == 'Pad' && A.Pad_Type == 'Through-hole'")
  (constraint hole_clearance (min 0.28mm)))
(rule "PTH hole to copper, inner (JLC 0.30)"
  (layer inner) (condition "A.Type == 'Pad' && A.Pad_Type == 'Through-hole'")
  (constraint hole_clearance (min 0.3mm)))

# --- Edge: RJ45 and XT60 faces on the board edge -------------------------------------
(rule "edge connectors"
  (condition "{edge}")
  (constraint edge_clearance (min 0mm)))
"""


# ---------------------------------------------------------------------------
# Floor plan (board-local mm, x right, y down). Right edge: coax ports and
# RJ45 to the main board (its left edge carries the same order); left edge:
# DC input; bottom: final stage on the heat sink.
W, H = SIZE
# LPF strips, left to right: highest band far from the feed (FLOORPLAN.md 5).
STRIPS = [("6", "6 m", 15.0), ("1210", "12-10 m", 16.0), ("1715", "17-15 m", 15.0),
          ("3020", "30-20 m", 19.0), ("6040", "60-40 m", 29.0), ("80", "80 m", 29.5),
          ("160", "160 m", 28.5)]
LPF_X1, LPF_Y1 = 152.0, 114.0
RELAYS = {"160": ("K5001", "K5002"), "80": ("K5003", "K5004"), "6040": ("K5005", "K5006"),
          "3020": ("K5007", "K5008"), "1715": ("K5009", "K5010"),
          "1210": ("K5011", "K5012"), "6": ("K5013", "K5014")}
COURTYARD_BAND = {"6": 804, "1210": 1021, "1715": 706, "3020": 1245, "6040": 1977,
                  "80": 2034, "160": 1958}
REGIONS = [
    # id, sheet, title, rects, shield, courtyard mm2, note
    ("05", "05_lpf", "LPF bank", [(0, 0, LPF_X1, LPF_Y1)], True, 9745,
     "7 vertical strips (6 m left ... 160 m right). Input relay (rot 0) at "
     "the bottom of each strip on the PA_RF_OUT bus (y 106-114), output "
     "relay (rot 180) at the top on PA_LPF_BUS (y 4-8). Strings: parts of "
     "one string end to end on one axis; consecutive arms of one filter at "
     "90 degrees or one string length apart with the shunt capacitors "
     "between; a GND wall (can inner wall + via fence) between strips. "
     "Toroid fallbacks (THT, DNP) next to their strings."),
    ("06", "06_tr_cpl", "T/R + coupler", [(LPF_X1, 0, W, 56)], True, 641,
     "K6001 below the island; PA_LPF_BUS enters from the left at the top. "
     "J6002 on the PA_ANT_SH island (top edge), 4 x 1.6 ohm shunts across "
     "the island edge on the K6001 side, 8.2 pF sample at PA_ANT, "
     "ADA4891-2 + BAT54S detectors, J6001 (RX return) and J6003 (sample) "
     "on the right edge."),
    ("07", "07_mcu", "MCU + RS-485 + band decoder", [(LPF_X1, 56, W, 99)], False, 963,
     "RJ45 J7001 on the right edge, PSM712 + THVD1450 x2 at the "
     "connector, STM32G031, TCA9534, TMP102, interlock relay K7001, SWD. "
     "Band decoder U5001/U5002 (sheet 05) at the left side, coil lines to "
     "the relays on L3. 45 mm and a can wall from the antenna island."),
    ("02", "02_driver", "Driver", [(LPF_X1, 99, W, 118)], True, 223,
     "J2001 (drive in) on the right edge, pad, PHA-13HLN+; its 50 ohm "
     "output (PA_DRV_OUT) runs on L1 CPWG to T2001 at the gates (region "
     "03). Far side from the 6 m/10 m strips; can wall to the 160 m strip."),
    ("04", "04_bias", "Bias servo + trips", [(LPF_X1, 118, W, H)], False, 532,
     "OPA2171, LM339 x3, REF3325, 74HC21, 74LVC1G74. Shunts R4001/R4003 "
     "and INA240 U4001/U4002 sit at the drain chokes in region 03 (Kelvin "
     "sense, 204 mm2 there). Inside the heat-sink outline: SMD only."),
    ("03", "03_final", "Final (heat sink)", [(78, LPF_Y1, LPF_X1, H)], False, 1177,
     "Q3001/Q3002 rot 90 (gate down, drain up), 16 mm apart; NTC R7010 "
     "between the slugs; chokes L3002/L3004 beside the devices; DC blocks "
     "and the ES1D/SMBJ28A clamp above the drains; T2001 + gate networks "
     "below the gates; 6 clamp holes HS1-HS6 to the heat sink."),
    ("01", "01_power", "Power", [(0, LPF_Y1, 78, H)], False, 1151,
     "XT60 J1001 on the left edge, F1001 blade holder, AO4407A reverse and "
     "drain switch, SMBJ16A, 220 uF, LM317 x2 + TPS7A20; drain feed to the "
     "shunts at x 78-90 on L1 (PWR_HI). Fan J7004 and external NTC J7003 "
     "(THT) on the bottom edge left of the heat-sink outline."),
]
ISLAND = (157.0, 3.0, 171.0, 17.0)             # PA_ANT_SH copper on F.Cu
ISLAND_KO = (156.0, 2.0, 172.0, 18.0)          # nothing else on any layer
HEATSINK = (80.0, 114.5, 164.0, H)             # heat-sink outline, bottom side
Q_POS = {"Q3001": (114.0, 131.0), "Q3002": (130.0, 131.0)}
Q_ROT = 90
SLUG = (6.3, 9.5)                              # pad 3 of the footprint (x, y)
EXPOSED_MARGIN = (2.35, 1.5)                   # around the rotated slug (y, x)
EXPOSED_NAMES = [("HS_EXPOSED_Q3001", "Q3001"), ("HS_EXPOSED_Q3002", "Q3002")]


def exposed_rect(ref):
    x, y = Q_POS[ref]
    sw, sh = (SLUG[1], SLUG[0]) if Q_ROT in (90, 270) else SLUG
    my, mx = EXPOSED_MARGIN
    return (x - sw / 2 - mx, y - sh / 2 - my, x + sw / 2 + mx, y + sh / 2 + my)


ZONES = [
    ("HEATSINK", "heat-sink outline (bottom): SMD only, THT only GND", [HEATSINK]),
    ("HS_EXPOSED", "bare B.Cu (mask opening), GND only", [exposed_rect(r) for r in Q_POS]),
    ("ISLAND", "PA_ANT_SH island (F.Cu) + keep-out on all layers",
     [ISLAND, ISLAND_KO]),
]


def main_y(ref, default):
    """y of a main board left-edge connector (boards aligned at the top)."""
    try:
        for p in json.load(open(MAIN_FLOORPLAN))["parts"]:
            if p["ref"] == ref:
                return p["y"]
    except (OSError, ValueError, KeyError):
        pass
    return default


# Connectors (fixed) and main parts (start positions): (ref, x, y, rot,
# fixed, note). The right-edge coax ports take the y of their main board
# partners, so the coax between the boards is short and straight.
SMA_IN = 5.5          # vertical SMA centre from the edge (courtyard 8.43 mm)


def parts():
    y_rx = main_y("J301", 15.27)
    y_cpl = main_y("J1102", 48.0)
    y_rj = main_y("J1101", 63.87) + 8.89      # rot 90 vs 270: same jack centre
    y_tx = main_y("J501", 103.64)
    p = [
        ("J6001", W - SMA_IN, y_rx, 0, True, "RX return to main J301 (RF_HF_RX_IN)"),
        ("J6003", W - SMA_IN, y_cpl, 0, True, "coupler sample to main J1102 (RF_CPL_IN)"),
        ("J7001", W - 12.6, y_rj, 90, True, "RJ45 to main J1101 (opening at x = W)"),
        ("J2001", W - SMA_IN, y_tx, 0, True, "drive in from main J501 (RF_HF_TX_OUT)"),
        ("J6002", 164.0, 10.0, 0, True, "antenna, legs on the PA_ANT_SH island"),
        ("J1001", 16.6, 136.0, 90, True, "XT60 DC input (mating face on the left edge)"),
        ("Q3001", *Q_POS["Q3001"], Q_ROT, True, "PD55015-E #1, slug via farm (--viafarm)"),
        ("Q3002", *Q_POS["Q3002"], Q_ROT, True, "PD55015-E #2, slug via farm (--viafarm)"),
        ("R7010", 122.0, 131.0, 90, True, "NTC between the slugs (device copper)"),
        ("L3002", 100.0, 131.0, 90, False, "drain choke #1"),
        ("L3004", 144.0, 131.0, 90, False, "drain choke #2"),
        ("T2001", 122.0, 145.0, 0, False, "ADT4-6T+ between the gates"),
        ("U2001", 176.0, 109.0, 0, False, "PHA-13HLN+"),
        ("K6001", 166.0, 32.0, 0, False, "T/R relay"),
        ("U6002", 178.0, 30.0, 0, False, "ADA4891-2 (V/I sample)"),
        ("U6003", 178.0, 40.0, 0, False, "ADA4891-2 (sum/difference)"),
        ("U7001", 164.0, 63.0, 0, False, "THVD1450 RS-485"),
        ("U7002", 164.0, 71.0, 0, False, "THVD1450 PTT"),
        ("U7003", 166.0, 88.0, 0, False, "STM32G031"),
        ("U5001", 158.0, 80.0, 90, False, "74HC237 band decoder"),
        ("U5002", 158.0, 92.0, 90, False, "TPL7407LA relay driver"),
        ("U4003", 162.0, 125.0, 0, False, "OPA2171 servo"),
        ("U4001", 88.0, 124.0, 90, False, "INA240 #1 at R4001"),
        ("U4002", 156.0, 131.0, 90, False, "INA240 #2 at R4003"),
        ("U1001", 66.0, 121.0, 0, False, "LM317 8.25 V"),
        ("U1002", 66.0, 131.0, 0, False, "LM317 5.1 V"),
        ("F1001", 26.0, 118.5, 0, False, "blade fuse holder (hand-fitted)"),
        ("J7004", 68.0, 145.5, 0, False, "fan (THT, outside the heat-sink outline)"),
        ("J7003", 58.0, 145.5, 0, False, "external NTC (THT, DNP)"),
        ("H1", 4.0, 4.0, 0, True, "M3, GND"), ("H2", W - 4.0, 4.0, 0, True, "M3, GND"),
        ("H3", 4.0, H - 4.0, 0, True, "M3, GND"), ("H4", W - 4.0, H - 4.0, 0, True, "M3, GND"),
        ("HS1", 85.0, 118.0, 0, True, "M3 heat-sink clamp, GND"),
        ("HS2", 159.0, 118.0, 0, True, "M3 heat-sink clamp, GND"),
        ("HS3", 85.0, 145.5, 0, True, "M3 heat-sink clamp, GND"),
        ("HS4", 159.0, 145.5, 0, True, "M3 heat-sink clamp, GND"),
        ("HS5", 100.0, 145.5, 0, True, "M3 heat-sink clamp next to Q3001, GND"),
        ("HS6", 144.0, 145.5, 0, True, "M3 heat-sink clamp next to Q3002, GND"),
    ]
    x = 0.0
    for tag, name, w in STRIPS:
        k_in, k_out = RELAYS[tag]
        p.append((k_in, x + w / 2, 104.0, 0, False, f"{name} input relay (PA_RF_OUT bus)"))
        p.append((k_out, x + w / 2, 16.0, 180, False, f"{name} output relay (PA_LPF_BUS)"))
        x += w
    return p


HOLE_RE = r"H[1-4]|HS[1-6]"

# Slug via farm (FLOORPLAN.md 6): in pad-local coordinates of pad 3.
VF_PITCH = 0.6
VF_PAD, VF_DRILL = 0.5, 0.3
VF_COLS, VF_ROWS = 10, 15                   # inside the 6.3 x 9.5 pad
VF_SIDE_X = (3.85, 4.45)                    # extra columns under the body


def viafarm_points():
    pts = []
    for j in range(VF_ROWS):
        y = (j - (VF_ROWS - 1) / 2) * VF_PITCH
        for i in range(VF_COLS):
            pts.append((round((i - (VF_COLS - 1) / 2) * VF_PITCH, 3), round(y, 3)))
        for sx in VF_SIDE_X:
            pts += [(-sx, round(y, 3)), (sx, round(y, 3))]
    return pts


def via_thermal(plating_um, n_vias, t=0.79, d=VF_DRILL, k=398.0):
    a = math.pi * plating_um * 1e-3 * (d - plating_um * 1e-3)        # mm2
    r1 = t * 1e-3 / (k * a * 1e-6)
    return r1, r1 / n_vias


def thermal_estimate():
    n_pad = VF_COLS * VF_ROWS
    n_side = len(viafarm_points()) - n_pad
    out = {"vias_in_pad": n_pad, "vias_side": n_side}
    for pl in (18, 25):
        r1, rpad = via_thermal(pl, n_pad)
        _, rall = via_thermal(pl, n_pad + 0.5 * n_side)     # side vias 50 % effective
        out[f"plating_{pl}um"] = {"r_one_via": round(r1, 1), "r_pad_vias": round(rpad, 3),
                                   "r_with_side": round(rall, 3)}
    # Stack (K/W, per device): RthJC max (AN1294) + solder + vias + bottom
    # copper and grease + heat-sink base spreading (ESTIMATES in FLOORPLAN.md).
    parts_ = {"rth_jc": 1.3, "solder": 0.035, "bottom_cu_grease": 0.17, "hs_spreading": 0.2}
    base = sum(parts_.values())
    out["stack"] = parts_
    out["rth_j_hs_worst"] = round(base + out["plating_18um"]["r_pad_vias"], 2)
    out["rth_j_hs_best"] = round(base + out["plating_25um"]["r_with_side"], 2)
    out["budget"] = 3.8
    return out


def floorplan():
    regs = []
    for rid, sheet, title, rects, shield, cy, note in REGIONS:
        a = sum((r[2] - r[0]) * (r[3] - r[1]) for r in rects)
        regs.append({"id": rid, "sheet": sheet, "title": title, "rects": rects,
                     "shield_frame": shield, "area_mm2": round(a),
                     "courtyard_mm2": cy, "fill_pct": round(100 * cy / a, 1), "note": note})
    strips, x = [], 0.0
    for tag, name, w in STRIPS:
        strips.append({"band": name, "rect": [round(x, 2), 0, round(x + w, 2), LPF_Y1],
                       "courtyard_mm2": COURTYARD_BAND[tag],
                       "fill_pct": round(100 * COURTYARD_BAND[tag] / (w * LPF_Y1), 1),
                       "relays": RELAYS[tag]})
        x += w
    pp = [{"ref": r, "x": round(x_, 3), "y": round(y_, 3), "rot": rot, "fixed": fx, "note": n}
          for r, x_, y_, rot, fx, n in parts()]
    return {
        "_info": "Written by mkpcb.py. Board-local mm: origin = top-left "
                 "corner of the outline, x right, y down. pcbnew coordinate "
                 f"= local + ({ORIGIN[0]}, {ORIGIN[1]}). Rotation in degrees, "
                 "KiCad convention (counter-clockwise).",
        "board": {"width": W, "height": H, "corner_radius": CORNER_R,
                  "thickness": THICKNESS, "origin_in_pcbnew": list(ORIGIN),
                  "stackup": "JLC04082H-7628"},
        "edges": {"right": "to the main board: J6001 RX return, J6003 coupler "
                           "sample, RJ45 J7001, J2001 drive in (y of the main "
                           "board partners)",
                  "left": "XT60 DC input", "top": "antenna J6002 on the island "
                  "(vertical SMA, pigtail to an isolated bulkhead)",
                  "bottom": "final stage; the heat sink may overhang this edge"},
        "signal_flow": "J2001 -> driver (02) -> T2001 -> Q3001/Q3002 (03) -> "
                       "DC blocks -> PA_RF_OUT bus (bottom of 05, 160 m end "
                       "first) -> filter strip -> PA_LPF_BUS (top of 05, 160 m "
                       "end at K6001) -> K6001 (06) -> PA_ANT -> J6002",
        "regions": regs, "lpf_strips": strips,
        "zones": [{"id": z[0], "note": z[1], "rects": z[2]} for z in ZONES],
        "parts": pp, "widths": widths(), "thermal": thermal_estimate(),
        "viafarm": {"pad": VF_PAD, "drill": VF_DRILL, "pitch": VF_PITCH,
                    "cols": VF_COLS, "rows": VF_ROWS, "side_columns_x": VF_SIDE_X,
                    "count_per_device": len(viafarm_points()), "net": "GND",
                    "fill": "POFV (epoxy filled, copper capped)"},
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
            t, m, er, df = item[2][0]
            s = (f'\t\t\t(layer "{name}" (type "{typ}") (thickness {t}) '
                 f'(material "{m}") (epsilon_r {er}) (loss_tangent {df})')
            for t, m, er, df in item[2][1:]:
                s += (f' addsublayer (thickness {t}) (material "{m}") '
                      f'(epsilon_r {er}) (loss_tangent {df})')
            L.append(s + ")")
        else:
            L.append(f'\t\t\t(layer "{name}" (type "{typ}") (thickness {item[2]}) '
                     f'(material "{item[3]}") (epsilon_r {item[4]}) (loss_tangent {item[5]}))')
    L += ['\t\t\t(copper_finish "ENIG")', "\t\t\t(dielectric_constraints yes)", "\t\t)"]
    return "\n".join(L)


def board_has_parts(path):
    if not os.path.exists(path):
        return False
    refs = re.findall(r'\(property "Reference" "([^"]+)"', open(path).read())
    return any(not re.fullmatch(HOLE_RE, r) for r in refs)


def write_board(fp):
    import pcbnew
    mm = pcbnew.FromMM

    def P(x, y):
        return pcbnew.VECTOR2I(mm(ORIGIN[0] + x), mm(ORIGIN[1] + y))

    b = pcbnew.NewBoard(PCB)
    b.SetCopperLayerCount(4)
    ds = b.GetDesignSettings()
    ds.SetBoardThickness(mm(THICKNESS))
    ds.m_FillVias = True          # POFV (paid option on 4 layers)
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
    tb.SetTitle("xqsdr PA board")
    tb.SetRevision("A")
    tb.SetCompany(PROJECT)
    tb.SetComment(0, "Stack-up JLC04082H-7628, 4 layers 0.8 mm, 2 oz outer, ENIG, POFV")
    tb.SetComment(1, "Floor plan on layer User.1 (floorplan.json, FLOORPLAN.md)")
    tb.SetComment(2, SCH_COPYRIGHT)
    tb.SetComment(3, SCH_LICENSE)

    r = CORNER_R
    for a, c in [((r, 0), (W - r, 0)), ((W, r), (W, H - r)), ((W - r, H), (r, H)), ((0, H - r), (0, r))]:
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.05))
        s.SetStart(P(*a)); s.SetEnd(P(*c)); b.Add(s)
    for (cx, cy), (kx, ky), (sx0, sy0), (ex, ey) in [
            ((r, r), (0, 0), (0, r), (r, 0)), ((W - r, r), (W, 0), (W - r, 0), (W, r)),
            ((W - r, H - r), (W, H), (W, H - r), (W - r, H)), ((r, H - r), (0, H), (r, H), (0, H - r))]:
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_ARC)
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.05))
        k = r / math.hypot(kx - cx, ky - cy)
        s.SetArcGeometry(P(sx0, sy0), P(cx + (kx - cx) * k, cy + (ky - cy) * k), P(ex, ey))
        b.Add(s)

    gnd = pcbnew.NETINFO_ITEM(b, "GND")
    b.Add(gnd)
    ant_sh = pcbnew.NETINFO_ITEM(b, "PA_ANT_SH")
    b.Add(ant_sh)

    # Mounting holes (corners) and heat-sink clamp holes: plated M3, GND.
    lib = "/usr/share/kicad/footprints/MountingHole.pretty"
    for p in fp["parts"]:
        if not re.fullmatch(HOLE_RE, p["ref"]):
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

    def poly(z, rect):
        x0, y0, x1, y1 = rect
        o = z.Outline()
        o.NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            pt = P(x, y)
            o.Append(pt.x, pt.y)

    def lset(*layers):
        s = pcbnew.LSET()
        for l in layers:
            s.AddLayer(l)
        return s

    def rule_area(name, rect, layers, tracks=False, vias=False, pour=False):
        z = pcbnew.ZONE(b)
        z.SetIsRuleArea(True)
        z.SetZoneName(name)
        z.SetLayerSet(lset(*layers))
        z.SetDoNotAllowTracks(tracks)
        z.SetDoNotAllowVias(vias)
        z.SetDoNotAllowZoneFills(pour)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        poly(z, rect)
        b.Add(z)

    def copper_zone(name, rect, layer, net, prio):
        z = pcbnew.ZONE(b)
        z.SetZoneName(name)
        z.SetLayer(layer)
        z.SetNet(net)
        z.SetAssignedPriority(prio)
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetLocalClearance(mm(CLR_HV))
        z.SetMinThickness(mm(0.25))
        poly(z, rect)
        b.Add(z)

    cu = (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)
    # Antenna island: copper on F.Cu, nothing on L2-L4 below it.
    copper_zone("ISLAND_PA_ANT_SH", ISLAND, pcbnew.F_Cu, ant_sh, 10)
    rule_area("ISLAND_J6002", ISLAND_KO, cu)
    rule_area("ISLAND_J6002_KO", ISLAND_KO, (pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu),
              tracks=True, vias=True, pour=True)
    # Heat sink: outline (named area for the THT rule), exposed GND copper.
    rule_area("HEATSINK", HEATSINK, (pcbnew.B_Cu,))
    for name, ref in EXPOSED_NAMES:
        rect = exposed_rect(ref)
        rule_area(name, rect, (pcbnew.B_Cu,))
        copper_zone(name + "_CU", rect, pcbnew.B_Cu, gnd, 10)
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECTANGLE)
        s.SetLayer(pcbnew.B_Mask); s.SetWidth(0); s.SetFilled(True)
        s.SetStart(P(rect[0], rect[1])); s.SetEnd(P(rect[2], rect[3])); b.Add(s)

    # Floor plan graphics on User.1.
    def rect(x0, y0, x1, y1, w=0.15):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECTANGLE)
        s.SetLayer(pcbnew.User_1); s.SetWidth(mm(w))
        s.SetStart(P(x0, y0)); s.SetEnd(P(x1, y1)); b.Add(s)

    def line(a, c, w=0.15):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(pcbnew.User_1); s.SetWidth(mm(w))
        s.SetStart(P(*a)); s.SetEnd(P(*c)); b.Add(s)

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
        x0, y0 = g["rects"][0][:2]
        dx = 8.5 if (x0 < 8 and y0 < 8) else 1.0
        dx = {"05": 66.5, "03": 11.0, "04": 11.0}.get(g["id"], dx)
        if g["id"] == "05":
            y0 = 48.0
        lbl = f'{g["id"]} {g["title"]}' + (" [can]" if g["shield_frame"] else "")
        text(x0 + dx, y0 + 1.0, lbl, 1.5)
        text(x0 + dx, y0 + 3.2, f'{g["courtyard_mm2"]}/{g["area_mm2"]} mm2 = {g["fill_pct"]} %', 1.0)
    for s_ in fp["lpf_strips"]:
        x0, y0, x1, y1 = s_["rect"]
        if x1 < LPF_X1:
            line((x1, 2.0), (x1, LPF_Y1 - 2.0), 0.3)          # can inner wall
        text(x0 + 1.0, 26.0, s_["band"], 1.2)
        text(x0 + 1.0, 28.0, f'{s_["fill_pct"]} %', 0.9)
    text(9.0, 1.0, "PA_LPF_BUS (50 ohm, 0.6 mm gap) -> K6001", 1.0)
    text(2.0, 109.5, "<- PA_RF_OUT bus (4.5-6 ohm, 5.7-7.8 mm), fed at the 160 m end", 1.0)
    for z in fp["zones"]:
        for rr in z["rects"]:
            rect(*rr, w=0.1)
    text(104.0, HEATSINK[3] - 1.8, "heat-sink outline (bottom): THT only GND", 0.9)
    text(ISLAND_KO[0], ISLAND_KO[3] + 0.5, "ISLAND: PA_ANT_SH only", 0.9)
    for p in fp["parts"]:
        if re.fullmatch(HOLE_RE, p["ref"]):
            continue
        x, y = p["x"], p["y"]
        if p["fixed"]:
            line((x - 1.5, y), (x + 1.5, y)); line((x, y - 1.5), (x, y + 1.5))
            tx = x - 2.0 - 1.0 * len(p["ref"]) if x > W - 15 else x + 2.0
            text(tx, y - 0.6, p["ref"], 1.0)
        else:
            text(x - 1.5, y - 0.6, "+" + p["ref"], 0.9)

    pcbnew.SaveBoard(PCB, b)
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
    ds["track_widths"] = [0.0] + sorted({0.2, 0.3, 0.5, 1.0, 1.5, 1.8, 2.5, 4.0,
                                         z["rf50_w"], z["rf50_l3_w"], z["hv_w"],
                                         z["bus6_w"], z["bus45_w"]})
    ds["via_dimensions"] = [{"diameter": 0.0, "drill": 0.0}] + \
        [{"diameter": d, "drill": h} for d, h in VIAS]
    ds["diff_pair_dimensions"] = [{"gap": 0.0, "via_gap": 0.0, "width": 0.0}]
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


def viafarm(path=PCB):
    """Slug via farms of Q3001/Q3002 (GND, POFV), in a group per device. An
    earlier group of the same name is removed first."""
    import pcbnew
    mm = pcbnew.FromMM
    b = pcbnew.LoadBoard(path)
    gnd = b.FindNet("GND")
    if gnd is None:
        sys.exit("net GND not on the board: run F8 first")
    for ref in Q_POS:
        f = b.FindFootprintByReference(ref)
        if f is None:
            print("not on the board:", ref)
            continue
        name = "VIAFARM_" + ref
        for g in list(b.Groups()):
            if g.GetName() == name:
                for it in list(g.GetItems()):
                    b.Remove(it)
                b.Remove(g)
        pad = [p for p in f.Pads() if p.GetNumber() == "3"][0]
        c = pad.GetPosition()
        a = math.radians(f.GetOrientationDegrees())
        grp = pcbnew.PCB_GROUP(b)
        grp.SetName(name)
        b.Add(grp)
        for lx, ly in viafarm_points():
            x = lx * math.cos(a) + ly * math.sin(a)          # KiCad: CCW, y down
            y = -lx * math.sin(a) + ly * math.cos(a)
            v = pcbnew.PCB_VIA(b)
            v.SetViaType(pcbnew.VIATYPE_THROUGH)
            v.SetPosition(pcbnew.VECTOR2I(c.x + mm(x), c.y + mm(y)))
            v.SetWidth(mm(VF_PAD))
            v.SetDrill(mm(VF_DRILL))
            v.SetNet(gnd)
            b.Add(v)
            grp.AddItem(v)
        grp.SetLocked(True)
        print(f"{ref}: {len(viafarm_points())} vias")
    pcbnew.SaveBoard(path, b)


def main():
    args = sys.argv[1:]
    if "--place" in args:
        return place()
    if "--viafarm" in args:
        return viafarm()
    fp = floorplan()
    if "--rules-only" not in args:
        if board_has_parts(PCB) and "--force" not in args:
            sys.exit(f"{PCB} has footprints: not replaced (use --force)")
        json.dump(fp, open(FLOORPLAN, "w"), indent=1)
        write_board(fp)
    write_rules()
    if "--rules-only" in args:
        print("rules, net classes and .kicad_dru written")
        return
    print(f"board {W} x {H} mm written; fill per region:")
    for g in fp["regions"]:
        print(f'  {g["id"]:4s} {g["title"]:30s} {g["area_mm2"]:6d} mm2  {g["fill_pct"]:5.1f} %')
    for s_ in fp["lpf_strips"]:
        print(f'  strip {s_["band"]:8s} {s_["rect"]}  {s_["fill_pct"]:5.1f} %')
    print("widths:", json.dumps(fp["widths"]))
    print("thermal:", json.dumps(fp["thermal"]))


if __name__ == "__main__":
    main()
