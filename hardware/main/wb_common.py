# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Common parts and helpers for sheets 06_wb_rx, 07_wb_tx and 08_lo.

Part codes come from the jlcparts catalogue (2026-12-10). The filter part
codes come from calc/wb_filters.py (GJM capacitors, LQW inductors) and from
calc/parts.py (LQW2UAS). bom_check.py verifies every code against JLCPCB.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CALC = os.path.normpath(os.path.join(HERE, "..", "..", "calc"))
if CALC not in sys.path:
    sys.path.insert(0, CALC)

from blocks import FP_C, FP_R, FP_C0603, FP_C0805, FP_L0603  # noqa: E402

FP_L0402 = "Inductor_SMD:L_0402_1005Metric"
FP_L1008 = "xqsdr:L_1008_2520Metric_Murata_LQW2UA"
FP_C0805_ = FP_C0805
FP_SOT89 = "xqsdr:SOT-89-3_MiniCircuits_DF782_ThermalVias"
FP_SOT23 = "Package_TO_SOT_SMD:SOT-23"
FP_SMA = "Connector_Coaxial:SMA_Amphenol_132289_EdgeMount"
LIB = "../sim/models/rf.lib"

# Passive part codes ---------------------------------------------------
R = {  # value -> (MPN, LCSC)
    "0": ("0402WGF0000TCE", "C17168"),
    "2.2": ("FRC0402F2R20TS", "C2909330"),
    "10": ("0402WGF100JTCE", "C25077"),
    "18": ("FRC0402F18R0TS", "C2929991"),
    "33": ("0402WGF330JTCE", "C25105"),
    "36": ("FRC0402F36R0TS", "C2998152"),
    "49.9": ("0402WGF499JTCE", "C25120"),
    "100": ("0402WGF1000TCE", "C25076"),
    "120": ("0402WGF1200TCE", "C25079"),
    "150": ("FRC0402F1500TS", "C2909321"),
    "220": ("0402WGF2200TCE", "C25091"),
    "270": ("FRC0402F2700TS", "C2909342"),
    "300": ("0402WGF3000TCE", "C25102"),
    "1k": ("0402WGF1001TCE", "C11702"),
    "5.1k": ("0402WGF5101TCE", "C25905"),
    "10k": ("0402WGF1002TCE", "C25744"),
    "86.6k": ("ERJ-2RKF8662X", "C2076776"),
    "100k": ("0402WGF1003TCE", "C25741"),
}
C = {  # value -> (MPN, LCSC, footprint)
    "100pF": ("0402CG101J500NT", "C1546", FP_C),
    "22pF": ("0402CG220J500NT", "C1555", FP_C),
    "330pF": ("CC0402FRNPO9BN331", "C541473", FP_C),
    # 470 pF (loop filter C3): the 1 % part of the HF filters (one code).
    "470pF": ("CC0402FRNPO9BN471", "C513551", FP_C),
    # 1 nF C0G 1 % 50 V: the same code as the HF filters (one code).
    "1nF": ("CC0402FRNPO9BN102", "C5182455", FP_C),        # C0G, RF DC blocks
    "1.2nF": ("GRM1555C1H122JA01D", "C3010430", FP_C),     # C0G
    "10nF": ("CL05B103KB5NNNC", "C15195", FP_C),           # X7R, supply only
    "27nF": ("C0805C273F3GAC7800", "C2168268", FP_C0805),  # C0G 1 %, loop filter
    "100nF": ("CL05B104KB54PNC", "C307331", FP_C),
    "1uF": ("CL10A105KB8NNNC", "C15849", FP_C0603),
    "10uF": ("CL21A106KAYNNNE", "C15850", FP_C0805),
}
L_PARTS = {  # (value, family) -> (MPN, LCSC, footprint)
    "68nH_0603": ("LQW18AN68NG80D", "C3224367", FP_L0603),
    "220nH_0603": ("LQW18ANR22G00D", "C86139", FP_L0603),
    "1uH_1008": ("LQW2UAS1R0J00L", "C703715", FP_L1008),
    "560nH_1008": ("LQW2UASR56G00L", "C1333056", FP_L1008),
    "220nH_1008": ("LQW2UASR22F0CL", "C3223998", FP_L1008),
    # Second section of the two-section bias chokes (review round 3 m2):
    # 330 nH LQW2UAS (1.05 ohm, 450 mA, SRF 570 MHz min; the code of the
    # filters, already on the board).
    "330nH_1008": ("LQW2UASR33G0CL", "C6584871", FP_L1008),
    "18nH_0603": ("LQW18AN18NG80D", "C1330613", FP_L0603),
}
FB = ("BLM15PX601SN1D", "C160977")      # 600 ohm @ 100 MHz, 900 mA, 0402
FB_FIELDS = {"LCSC": FB[1], "MPN": FB[0], "Sim.Device": "SUBCKT",
             "Sim.Library": LIB, "Sim.Name": "FB600", "Sim.Pins": "1=1 2=2"}

IC = {
    "PGA103": dict(lib="xqsdr:PGA-103", fp=FP_SOT89,
                   fields={"LCSC": "C3008207", "MPN": "PGA-103+", "Sim.Device": "SUBCKT",
                           "Sim.Library": LIB, "Sim.Name": "PGA103",
                           "Sim.Pins": "1=RFIN 3=RFOUT 2=GND"}),
    "PHA1": dict(lib="xqsdr:PHA-1", fp=FP_SOT89,
                 fields={"LCSC": "C2833465", "MPN": "PHA-1+", "Sim.Device": "SUBCKT",
                         "Sim.Library": LIB, "Sim.Name": "PHA1",
                         "Sim.Pins": "1=RFIN 3=RFOUT 2=GND"}),
    "PE42420": dict(lib="xqsdr:PE42420", fp="xqsdr:pSemi_LGA-20-1EP_4x4mm_P0.5mm_EP2.05x2.05mm",
                    fields={"LCSC": "C3303823", "MPN": "PE42420F-Z", "Sim.Device": "SUBCKT",
                            "Sim.Library": LIB, "Sim.Name": "PE42420",
                            "Sim.Pins": "8=RFC 3=RF1 13=RF2 17=CTRL1 16=CTRL2 20=VDD 21=GND"}),
    "SKY13418": dict(lib="xqsdr:SKY13418", fp="xqsdr:Skyworks_QFN-14-1EP_2x2mm_P0.45mm_EP1x1mm",
                     fields={"LCSC": "C150871", "MPN": "SKY13418-485LF", "Sim.Device": "SUBCKT",
                             "Sim.Library": LIB, "Sim.Name": "SKY13418",
                             "Sim.Pins": "13=ANT 7=V1 6=V2 5=V3 3=RF1 9=RF2 2=RF3 10=RF4 "
                                         "1=RF5 11=RF6 14=RF7 12=RF8 4=VDD 15=GND"}),
    "LTC5510": dict(lib="xqsdr:LTC5510", fp="Package_DFN_QFN:QFN-16-1EP_4x4mm_P0.65mm_EP2.15x2.15mm",
                    fields={"LCSC": "C688646", "MPN": "LTC5510IUF#TRPBF", "Sim.Device": "SUBCKT",
                            "Sim.Library": LIB, "Sim.Name": "LTC5510",
                            "Sim.Pins": "2=INP 3=INN 15=LOP 14=LON 5=EN 6=VCC1 7=VCC2 11=OUTP "
                                        "10=OUTN 8=IADJ 1=TEMP 4=LGND 16=TP 17=GND"}),
    "TCM1": dict(lib="xqsdr:TCM1-83X", fp="RF_Mini-Circuits:Mini-Circuits_DB1627",
                 fields={"LCSC": "C879838", "MPN": "TCM1-83X+", "Sim.Device": "SUBCKT",
                         "Sim.Library": LIB, "Sim.Name": "TCM1_83X",
                         "Sim.Pins": "3=PD 2=P 5=SD 4=S"}),
    "ADL5375": dict(lib="xqsdr:ADL5375", fp="Package_CSP:LFCSP-24-1EP_4x4mm_P0.5mm_EP2.5x2.5mm",
                    fields={"LCSC": "C579150", "MPN": "ADL5375-05ACPZ-R7", "Sim.Device": "SUBCKT",
                            "Sim.Library": LIB, "Sim.Name": "ADL5375",
                            "Sim.Pins": "21=IBBP 22=IBBN 10=QBBP 9=QBBN 3=LOIP 4=LOIN 1=DSOP "
                                        "16=RFOUT 18=VPS1 24=VPS2 2=COMM"}),
    # TC4-1W-7ALN+ 4:1 transformer (LTC5510 DC1984A T2, review round 3 M2).
    "TC4": dict(lib="xqsdr:TC4-1W-7ALN", fp="xqsdr:Transformer_MiniCircuits_AT224-1A",
                fields={"LCSC": "C7498649", "MPN": "TC4-1W-7ALN+", "Sim.Device": "SUBCKT",
                        "Sim.Library": LIB, "Sim.Name": "TC4_1W",
                        "Sim.Pins": "6=PD 4=P 1=SD 3=S 2=CT"}),
    # PHA-13LN+ IF amplifier (review round 3 M1; the part of the HF preamp).
    "PHA13": dict(lib="xqsdr:PHA-13LN", fp=FP_SOT89,
                  fields={"LCSC": "C3008204", "MPN": "PHA-13LN+", "Sim.Device": "SUBCKT",
                          "Sim.Library": "../sim/models/conv.lib", "Sim.Name": "PHA13LN",
                          "Sim.Pins": "1=RFIN 3=RFOUT 2=GND"}),
    "INV": dict(lib="74xGxx:74LVC1G04", fp="Package_TO_SOT_SMD:SOT-23-5",
                fields={"LCSC": "C7827", "MPN": "SN74LVC1G04DBVR", "Sim.Device": "SUBCKT",
                        "Sim.Library": "../sim/models/clock.lib", "Sim.Name": "LVC1G04",
                        "Sim.Pins": "2=A 4=Y 5=VCC 3=GND"}),
}

SAW_FIELDS = {   # part fields + SAW_PASS parameters (max pass-band loss, port C)
    "RSFP2312E": {"LCSC": "C336170", "MPN": "RSFP2312E", "Sim.Params": "il=3.2 cp=1.07p"},
    "KH-SAWF244A": {"LCSC": "C7542075", "MPN": "KH-SAWF244A", "Sim.Params": "il=2.3 cp=0.24p"},
    "TA1661A": {"LCSC": "C2961690", "MPN": "TA1661A", "Sim.Params": "il=2.1 cp=0"},
}
SAW_SIM = {"Sim.Device": "SUBCKT", "Sim.Library": LIB, "Sim.Name": "SAW_PASS",
           "Sim.Pins": "1=IN 4=OUT 2=GND"}


def r(b, value, n1, n2, dnp=False):
    mpn, code = R[value]
    return b.two("R", value if value != "0" else "0", n1, n2,
                 fields={"LCSC": code, "MPN": mpn}, dnp=dnp)


def c(b, value, n1, n2, dnp=False):
    mpn, code, fp = C[value]
    return b.two("C", value, n1, n2, fp=fp, fields={"LCSC": code, "MPN": mpn}, dnp=dnp)


def lpart(b, key, n1, n2, value=None, dnp=False):
    mpn, code, fp = L_PARTS[key]
    return b.two("L", value or key.split("_")[0], n1, n2, fp=fp,
                 fields={"LCSC": code, "MPN": mpn}, dnp=dnp)


def fb(b, n1, n2):
    return b.two("FB", "600R@100MHz", n1, n2, fp="Inductor_SMD:L_0402_1005Metric",
                 fields=dict(FB_FIELDS))


# LTC5510 supply soft start (5510fa p.23, Figure 17: 0.5 ohm + 220 uF).
# 1 ohm is a JLC basic part (0.5 ohm is not); the drop is 0.11 V at 113 mA.
# 220 uF 16 V aluminium electrolytic: no DC-bias loss (a 47 uF 10 V X5R
# ceramic keeps about half of its value at 5 V), 3.2 x the working voltage.
SOFT_R = ("1", "0603WAF100KT5E", "C22936", "Resistor_SMD:R_0603_1608Metric")
SOFT_C = ("220uF", "RVT1C221M0607", "C970695", "Capacitor_SMD:CP_Elec_6.3x7.7")


def mix_soft_start(b, rail, vcc):
    """rail -> 1 ohm -> vcc, 220 uF from vcc to GND. The LDO current limit
    charges the 220 uF: the VCC ramp is >= 1 ms (see sheet 06 docstring)."""
    v, mpn, code, fp = SOFT_R
    b.two("R", v, rail, vcc, fp=fp, fields={"LCSC": code, "MPN": mpn})
    v, mpn, code, fp = SOFT_C
    b.two("C", v, vcc, "GND", fp=fp, lib_id="Device:C_Polarized",
          fields={"LCSC": code, "MPN": mpn})
    # vcc is driven only through the resistor (a passive part): PWR_FLAG.
    x, y = b._next(10.16, 10.16)
    b.s.power("PWR_FLAG", x, y)
    b.s.glabel(vcc, x, y)


def dec(b, rail, values):
    """Decoupling capacitors with part codes."""
    for v in values:
        c(b, v, rail, "GND")


def ic(b, key, netmap, **kw):
    d = IC[key]
    return b.ic(d["lib"], d["fields"]["MPN"], netmap, fp=d["fp"], fields=dict(d["fields"]), **kw)


# ----------------------------------------------------------------------
# Ladder placement (calc ladder format)
# ----------------------------------------------------------------------
def _fmt_l(v):
    nh = v * 1e9
    return f"{nh:.3g}nH" if nh < 1000 else f"{nh / 1000:.3g}uH"


def _fmt_c(v):
    pf = v * 1e12
    return f"{pf:.3g}pF" if pf < 1000 else f"{pf / 1000:.3g}nF"


def place_ladder(b, lad, n_in, n_out, prefix, lpick, cpick):
    """Place a ladder from n_in to n_out. lpick(L) and cpick(C) return
    (value_text, fields, footprint). Arm kinds: sL sC pL pC pLpC
    (parallel resonator to GND), pLsC / pLC (series resonator to GND),
    sLpC / sLC (parallel tank in the series branch), sLsC (series L-C)."""
    nser = sum(1 for a in lad if a[0] in ("sL", "sC", "sLpC", "sLC", "sLsC"))
    k = 0
    node = n_in

    def nxt():
        nonlocal k
        k += 1
        return n_out if k == nser else f"{prefix}_N{k}"

    def L(v, a, bb):
        t, f, fp = lpick(v)
        b.two("L", t, a, bb, fp=fp, fields=f)

    def Cc(v, a, bb):
        t, f, fp, *rest = cpick(v)
        if rest and rest[0] > 1:          # n parts in parallel
            for _ in range(rest[0]):
                b.two("C", rest[1], a, bb, fp=fp, fields=f)
        else:
            b.two("C", t, a, bb, fp=fp, fields=f)

    m = 0
    for arm in lad:
        kind, v = arm[0], arm[1:]
        if kind == "sL":
            n2 = nxt(); L(v[0], node, n2); node = n2
        elif kind == "sC":
            n2 = nxt(); Cc(v[0], node, n2); node = n2
        elif kind in ("sLpC", "sLC"):
            n2 = nxt(); L(v[0], node, n2); Cc(v[1], node, n2); node = n2
        elif kind == "sLsC":
            m += 1
            n2 = nxt(); mid = f"{prefix}_M{m}"
            L(v[0], node, mid); Cc(v[1], mid, n2); node = n2
        elif kind == "pL":
            L(v[0], node, "GND")
        elif kind == "pC":
            Cc(v[0], node, "GND")
        elif kind == "pLpC":
            L(v[0], node, "GND"); Cc(v[1], node, "GND")
        elif kind in ("pLsC", "pLC"):
            m += 1
            mid = f"{prefix}_M{m}"
            L(v[0], node, mid); Cc(v[1], mid, "GND")
        else:
            raise SystemExit(f"unknown ladder arm {kind}")
    if nser == 0 or node != n_out:
        raise SystemExit(f"{prefix}: ladder does not end at {n_out}")


def wb_pickers(design):
    """Part pickers for a calc/wb_filters.py LC design."""
    import wb_filters as W
    ind = W.IND[design["inductor_family"]]
    fps = {"0402": FP_L0402, "0603": FP_L0603, "1008": FP_L1008}

    def lpick(v):
        # size per value: one stocked part of another size can replace a
        # value of the family (calc/wb_filters.py LQW18AN80 4.3 nH)
        size = ind.size(v) if ind.size.__code__.co_argcount > 1 else ind.size()
        return _fmt_l(v), {"LCSC": ind.lcsc(v), "MPN": ind.mpn(v)}, fps[size]

    def cpick(v):
        pf = round(v * 1e12, 1)
        if pf in W.GJM:
            mpn, code, _ = W.GJM[pf]
        else:
            mpn, code = W.CEXTRA[round(v * 1e12)]
        return _fmt_c(v), {"LCSC": code, "MPN": mpn}, FP_C
    return lpick, cpick


def load_wb():
    p = os.path.join(CALC, "wb_filters.json")
    if not os.path.exists(p):
        raise SystemExit("calc/wb_filters.json is missing: run calc/wb_filters.py first")
    return json.load(open(p))


def load_if_bpf(key):
    """IF band-pass values from calc/filters_final.json (another author).
    Missing: stop with a clear error, unless XQSDR_ALLOW_DRAFT_IF=1, which
    takes the draft from calc/hf_filters.json and marks the parts DRAFT."""
    p = os.path.join(CALC, "filters_final.json")
    if os.path.exists(p):
        d = json.load(open(p))
        e = d.get("main_board", {}).get(key) or d.get(key)
        if e:
            return e, False
    if os.environ.get("XQSDR_ALLOW_DRAFT_IF") != "1":
        raise SystemExit(f"ERROR: calc/filters_final.json has no '{key}'. The IF band-pass "
                         "values come from that file (calc/final.py). Run it, or set "
                         "XQSDR_ALLOW_DRAFT_IF=1 to draw the draft from hf_filters.json.")
    d = json.load(open(os.path.join(CALC, "hf_filters.json")))[key]
    e = d.get("selected", d)
    print(f"WARNING: {key} drawn from the DRAFT in hf_filters.json (not final)")
    return e, True


def if_pickers(entry, draft):
    """Part pickers for a filters_final.json entry: the component list is in
    ladder order (one entry per value)."""
    comps = list(entry.get("components", []))
    it = iter(comps)

    def nxt(kind, v):
        if draft or not comps:
            return {"Status": "DRAFT, not final"}, {}
        c0 = next(it)
        assert c0["type"] == kind, (c0, kind)
        f = {"LCSC": c0.get("jlc") or "", "MPN": c0.get("mpn") or ""}
        return {k: x for k, x in f.items() if x}, c0

    def lpick(v):
        f, c0 = nxt("L", v)
        mpn = f.get("MPN", "")
        if mpn.startswith("LQW2UAS") or mpn.startswith("1008"):
            fp = FP_L1008
        elif mpn.startswith("LQW15AN") or mpn.startswith("0402"):
            fp = FP_L0402
        elif mpn.startswith("1812"):
            fp = "Inductor_SMD:L_1812_4532Metric"
        else:
            fp = FP_L1008 if v > 470e-9 else FP_L0603
        return _fmt_l(v), f, fp

    def cpick(v):
        f, c0 = nxt("C", v)
        n = c0.get("count", 1) if c0 else 1
        fp = {"0603": FP_C0603, "0805": FP_C0805}.get((c0 or {}).get("pkg"), FP_C)
        if n > 1:
            return _fmt_c(v), f, fp, n, _fmt_c(c0["part_value_pF"] * 1e-12)
        return _fmt_c(v), f, fp
    return lpick, cpick


# U.FL test port (review round 3, BRINGUP.md M6): Hirose U.FL-R-SMT-1(80),
# JLC C88374. The connector is fitted; the 0 ohm link from the line to it is
# not fitted, so the line sees only one 0402 pad. Test: fit the link (the
# line is then loaded by the 50 ohm instrument: -3.5 dB at both ends), or
# move the series 0 ohm of the line to the link position (through
# measurement into the instrument).
FP_UFL = "Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical"


def ufl_port(b, node, tag):
    """DNP 0 ohm link from node to a U.FL connector (net tag)."""
    r(b, "0", node, tag, dnp=True)
    b.ic("Connector:Conn_Coaxial", "U.FL", {"1": tag, "2": "GND"}, prefix="J", fp=FP_UFL,
         fields={"LCSC": "C88374", "MPN": "U.FL-R-SMT-1(80)"}, sim=False)


def flag(s, b, net):
    """PWR_FLAG on a local rail that only passive parts (0 ohm, bead) feed."""
    x, y = b._next(10.16, 10.16)
    s.power("PWR_FLAG", x, y)
    s.glabel(net, x, y)


def wide_refs(b):
    """Reference numbers with three digits after the sheet number (C6001 ...).
    The default n*100+k scheme overflows into the next sheet when a sheet
    has more than 99 parts of one prefix (C699 -> C700 = sheet 07)."""
    def ref(prefix):
        k = b.count.get(prefix, 0) + 1
        b.count[prefix] = k
        return f"{prefix}{b.n}{k:03d}"
    b.ref = ref
