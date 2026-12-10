# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Common parts and helpers for sheets 03_hf_rx, 04_adc and 05_dac.

Part codes: JLCPCB catalogue, checked on 2026-12-10 (bom_check.py checks
each code against JLCPCB at every run). Values are reused from the rest of
the board where possible (JLCPCB charges a fee for each extended part).
Filter values and part codes come from calc/filters_final.json (read here,
never copied by hand).
"""
import json
import os

import wb_common as W
from blocks import FP_C, FP_R, FP_C0603, FP_C0805, FP_L1008

HERE = os.path.dirname(os.path.abspath(__file__))
CALC = os.path.normpath(os.path.join(HERE, "..", "..", "calc"))
LIB = "../sim/models/conv.lib"
FP_SMA = "Connector_Coaxial:SMA_Amphenol_132289_EdgeMount"

# ------------------------------------------------------------------ passives
R = {  # value -> (MPN, LCSC); all JLC basic parts, 1 %
    "0": ("0402WGF0000TCE", "C17168"),
    "22": ("0402WGF220JTCE", "C25092"),
    "33": ("0402WGF330JTCE", "C25105"),
    "49.9": ("0402WGF499JTCE", "C25120"),
    "200": ("0402WGF2000TCE", "C25087"),
    "1k": ("0402WGF1001TCE", "C11702"),
    "1.5k": ("0402WGF1501TCE", "C25867"),
    "2k": ("0402WGF2001TCE", "C4109"),
    "10k": ("0402WGF1002TCE", "C25744"),
    "33k": ("0402WGF3302TCE", "C25779"),
    "100k": ("0402WGF1003TCE", "C25741"),
}
C = {  # value -> (MPN, LCSC, footprint)
    "12pF": ("0402CG120J500NT", "C1547", FP_C),          # C0G 50 V, basic
    "22pF": ("0402CG220J500NT", "C1555", FP_C),          # C0G 50 V, basic
    "100pF": ("0402CG101J500NT", "C1546", FP_C),         # C0G 50 V, basic
    "1nF": ("0402B102K500NT", "C1523", FP_C),            # X7R 50 V, supply only
    "100nF": ("CL05B104KB54PNC", "C307331", FP_C),       # X7R 50 V, basic
    "1uF": ("CL10A105KB8NNNC", "C15849", FP_C0603),      # X5R 50 V
    "10uF": ("CL21A106KAYNNNE", "C15850", FP_C0805),     # X5R 25 V
}

RELAY = dict(lib="xqsdr:G6K-2F-Y", fp="Relay_SMD:Relay_DPDT_Omron_G6K-2F-Y",
             fields={"LCSC": "C2982926", "MPN": "G6K-2F-Y DC5",
                     "Sim.Device": "SUBCKT", "Sim.Library": LIB, "Sim.Name": "G6K",
                     "Sim.Pins": "A1=COILP A2=COILN 11=COM1 12=NC1 14=NO1 21=COM2 22=NC2 24=NO2"})
DRIVER = dict(lib="Transistor_Array:TPL7407LAPW", fp="Package_SO:TSSOP-16_4.4x5mm_P0.65mm",
              fields={"LCSC": "C2149827", "MPN": "TPL7407LAPWR",
                      "Sim.Device": "SUBCKT", "Sim.Library": LIB, "Sim.Name": "TPL7407LA",
                      "Sim.Pins": "1=IN1 2=IN2 3=IN3 4=IN4 5=IN5 6=IN6 7=IN7 8=GND 9=COM "
                                  "10=OUT7 11=OUT6 12=OUT5 13=OUT4 14=OUT3 15=OUT2 16=OUT1"})
PAIR_FIELDS = {
    "BAV99": {"LCSC": "C2500", "MPN": "BAV99,215", "Sim.Device": "SUBCKT",
              "Sim.Library": LIB, "Sim.Name": "BAV99_PAIR", "Sim.Pins": "1=A 2=K 3=C"},
    "BAT54S": {"LCSC": "C47546", "MPN": "BAT54S,215", "Sim.Device": "SUBCKT",
               "Sim.Library": LIB, "Sim.Name": "BAT54S_PAIR", "Sim.Pins": "1=A 2=K 3=C"},
    "BAT15": {"LCSC": "C5380972", "MPN": "BAT1504WH6327XTSA1", "Sim.Device": "SUBCKT",
              "Sim.Library": LIB, "Sim.Name": "BAT15_PAIR", "Sim.Pins": "1=A 2=K 3=C"},
}
PAIR_FP = {"BAV99": "Package_TO_SOT_SMD:SOT-23", "BAT54S": "Package_TO_SOT_SMD:SOT-23",
           "BAT15": "Package_TO_SOT_SMD:SOT-323_SC-70"}


def r(b, value, n1, n2, dnp=False):
    mpn, code = R[value]
    return b.two("R", value, n1, n2, fp=FP_R, fields={"LCSC": code, "MPN": mpn}, dnp=dnp)


def c(b, value, n1, n2, dnp=False):
    mpn, code, fp = C[value]
    return b.two("C", value, n1, n2, fp=fp, fields={"LCSC": code, "MPN": mpn}, dnp=dnp)


def dec(b, rail, values):
    for v in values:
        c(b, v, rail, "GND")


def fb(b, n1, n2):
    """Ferrite bead BLM15PX601SN1D (model FB600 in rf.lib)."""
    return W.fb(b, n1, n2)


def pwr_flag(b, net):
    """A rail behind a ferrite bead (a passive part) is driven: PWR_FLAG
    (same method as sheet 09)."""
    x, y = b._next(10.16, 10.16)
    b.s.power("PWR_FLAG", x, y)
    b.s.glabel(net, x, y)


def sma(b, net):
    return b.ic("Connector:Conn_Coaxial", "SMA", {"1": net, "2": "GND"},
                prefix="J", fp=FP_SMA, sim=False)


def esd(b, net):
    """PESD5V0C1BSF: 0.2 pF, 5 V stand-off, bidirectional (same part as
    sheets 06/07). No simulation model (0.2 pF has no effect below 1 GHz)."""
    return b.ic("Device:D_TVS", "PESD5V0C1BSF", {"1": net, "2": "GND"}, prefix="D",
                fp="Diode_SMD:Nexperia_DSN0603-2_0.6x0.3mm_P0.4mm",
                fields={"LCSC": "C477955", "MPN": "PESD5V0C1BSFYL"}, sim=False)


def limiter(b, kind, net):
    """Series diode pair as an anti-parallel limiter: common pin on the
    line, both outer pins to GND (one diode conducts on each half cycle)."""
    return b.ic("Device:D_Dual_Series_AKC", PAIR_FIELDS[kind]["MPN"],
                {"1": "GND", "2": "GND", "3": net}, prefix="D",
                fp=PAIR_FP[kind], fields=dict(PAIR_FIELDS[kind]))


def rail_clamp(b, kind, net, rail):
    """Series diode pair as a clamp to the rails: pin 1 (anode D1) to GND,
    pin 2 (cathode D2) to the rail, pin 3 (common) on the signal. In
    normal operation both diodes are reverse biased. CHECK of the pin
    order (a reversed pair would conduct from the rail to GND): pin 1 =
    anode D1, pin 2 = cathode D2 in the BAT15-04W data sheet figure and in
    Device:D_Dual_Series_AKC."""
    return b.ic("Device:D_Dual_Series_AKC", PAIR_FIELDS[kind]["MPN"],
                {"1": "GND", "2": rail, "3": net}, prefix="D",
                fp=PAIR_FP[kind], fields=dict(PAIR_FIELDS[kind]))


def relay(b, tag, low, com1, nc1, no1, com2, nc2, no2):
    """G6K-2F-Y with 22 ohm in series with the coil from V5P6.

    Coil: 237 ohm, 21.1 mA at 5 V (Omron G6K data sheet). From V5P6
    (5.46-5.76 V) through 22 ohm: 5.00-5.27 V at the coil (100-105 %).
    Without the resistor the coil gets 109-115 %; the 150 % maximum is a
    short-time value, not a continuous one (data sheet note 3). Must
    operate is 80 % max (4.0 V), so the margin stays large."""
    hi = f"{tag}_H"
    r(b, "22", "V5P6", hi)
    b.ic(RELAY["lib"], "G6K-2F-Y DC5",
         {"A1": hi, "A2": low, "11": com1, "12": nc1, "14": no1,
          "21": com2, "22": nc2, "24": no2},
         prefix="K", fp=RELAY["fp"], fields=dict(RELAY["fields"]))


def driver(b, ins, outs):
    """TPL7407LA: ins/outs are lists of 7 nets (IN1..IN7, OUT1..OUT7).
    Unused inputs to GND, unused outputs "NC". COM = V5P6 (coil supply,
    clamp diodes). TPL7407LA, not TPL7407L: VCOM for full drive is 6.5 V
    (SLRS073A 6.3) instead of 8.5 V (SLRS066D 6.3), and the internal LDO
    gives 5.3 V gate drive; at 5.6 V the drive is slightly reduced, which
    is far from the 21-42 mA relay current (VOL 210 mV at 100 mA). The
    TPL7407L OUT7 negative-transient note (SLRS066D 8.2.1) is not in the
    TPL7407LA data sheet."""
    m = {"8": "GND", "9": "V5P6"}
    for k in range(7):
        m[str(k + 1)] = ins[k]
        m[str(16 - k)] = outs[k]
    b.ic(DRIVER["lib"], "TPL7407LAPWR", m, fp=DRIVER["fp"], fields=dict(DRIVER["fields"]))
    dec(b, "V5P6", ["100nF"])


# ------------------------------------------------------------------ filters
def load_filter(key):
    d = json.load(open(os.path.join(CALC, "filters_final.json")))
    e = d["main_board"][key]
    if not (e.get("pass_nominal") and e.get("pass_mc")):
        raise SystemExit(f"{key}: calc/filters_final.json marks the design as not passing")
    return e


def pickers(entry):
    """Part pickers for a filters_final.json entry. The component list is
    in ladder order (one entry per value; count > 1 = parallel parts).
    LQW2UAS inductors are 1008 (2520 metric) parts (FILTERS.md part
    models); capacitors use the package of the entry."""
    comps = list(entry["components"])
    it = iter(comps)

    def nxt(kind):
        c0 = next(it)
        if c0["type"] != kind:
            raise SystemExit(f"filter component order: {c0} is not {kind}")
        if not c0.get("jlc") or not c0.get("mpn"):
            raise SystemExit(f"filter component without part code: {c0}")
        return c0

    def lpick(v):
        c0 = nxt("L")
        if abs(c0["value_nH"] * 1e-9 - v) > 0.01 * v:
            raise SystemExit(f"filter L {v} does not agree with {c0}")
        if not c0["mpn"].startswith("LQW2UAS"):
            raise SystemExit(f"unexpected inductor family {c0['mpn']}")
        return W._fmt_l(v), {"LCSC": c0["jlc"], "MPN": c0["mpn"]}, FP_L1008

    def cpick(v):
        c0 = nxt("C")
        if abs(c0["value_pF"] * 1e-12 - v) > 0.01 * v:
            raise SystemExit(f"filter C {v} does not agree with {c0}")
        fp = {"0402": FP_C, "0603": FP_C0603, "0805": FP_C0805}[c0["pkg"]]
        f = {"LCSC": c0["jlc"], "MPN": c0["mpn"]}
        n = c0.get("count", 1)
        if n > 1:
            return W._fmt_c(v), f, fp, n, W._fmt_c(c0["part_value_pF"] * 1e-12)
        return W._fmt_c(v), f, fp

    def done():
        rest = list(it)
        if rest:
            raise SystemExit(f"filter components not placed: {rest}")
    return lpick, cpick, done


def place_filter(b, key, n_in, n_out, prefix):
    e = load_filter(key)
    lp, cp, done = pickers(e)
    W.place_ladder(b, [tuple(x) for x in e["ladder"]], n_in, n_out, prefix, lp, cp)
    done()
    return e


def write_nets(name, nets):
    path = os.path.join(HERE, "nets", f"{name}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = json.dumps({"nets": nets}, indent=1) + "\n"
    if not os.path.exists(path) or open(path).read() != text:
        open(path, "w").write(text)
        print(f"{name}: nets file changed; build gen_09_fpga.py again for the ball map")
