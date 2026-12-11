# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Common parts and helpers for the PA board sheets (hardware/pa/gen_0N_*.py).

Part codes: JLCPCB catalogue. Resistor order codes follow the UNI-ROYAL
naming (0402WGF, 0603WAF, 0805W8F, 1206W4F + value code + suffix); the
LCSC code of each one is in pa_jlc_codes.json, made by
`python3 pa_parts_query.py` from the JLCPCB catalogue (the script compares
the resistance in the catalogue name with the value). bom_check.py checks
every code again at each run. A value without a checked code stops the
build (no placeholder codes).

Value reuse: JLCPCB charges a fee for each extended part. The PA sheets
use one resistor family and a short list of capacitor values.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = "../sim/models/pa.lib"
CONV = "../sim/models/conv.lib"
CLOCK = "../sim/models/clock.lib"
POWER = "../sim/models/power.lib"
DIGITAL = "../sim/models/digital.lib"
PROT = "../sim/models/pa_prot.lib"
# Vertical through-hole SMA jack (BAT WIRELESS BWSMA-KE-Z001, LCSC C496549):
# centre pin and four legs on a 5.08 mm square, the KiCad 132134 land
# pattern with 1.5 mm leg holes (the BWSMA legs are 0.9 mm square; the
# KiCad 1.7 mm holes are too loose; hardware/lib/FOOTPRINTS.md). The
# edge-mount 132289 is for a 1.6 mm board; the PA board is 0.8 mm
# (DECISIONS.md 6.1), so it does not fit.
FP_SMA = "xqsdr:SMA_Amphenol_132134_Vertical_BWSMA-KE-Z001"
FP_TP = "TestPoint:TestPoint_Pad_D1.0mm"

FP = {"0402": "Resistor_SMD:R_0402_1005Metric", "0603": "Resistor_SMD:R_0603_1608Metric",
      "0805": "Resistor_SMD:R_0805_2012Metric", "1206": "Resistor_SMD:R_1206_3216Metric",
      "2512": "Resistor_SMD:R_2512_6332Metric"}
RFAM = {"0402": ("0402WGF", "TCE"), "0603": ("0603WAF", "T5E"), "0805": ("0805W8F", "T5E"),
        "1206": ("1206W4F", "T5E")}

_CODES_PATH = os.path.join(HERE, "pa_jlc_codes.json")
CODES = json.load(open(_CODES_PATH)) if os.path.exists(_CODES_PATH) else {}
MISSING = []          # MPNs without a checked code (the build stops on any)


def _rv(value):
    """'4.99k' -> 4990.0 ohm."""
    v = value.replace("R", "").strip()
    mult = 1.0
    if v.endswith("k"):
        mult, v = 1e3, v[:-1]
    elif v.endswith("M"):
        mult, v = 1e6, v[:-1]
    return float(v) * mult


def r_mpn(value, pkg="0402"):
    """UNI-ROYAL order code for a 1 % resistor."""
    pre, suf = RFAM[pkg]
    ohm = _rv(value)
    if ohm == 0:
        return f"{pre}0000{suf}"
    for letter, scale in (("L", 0.001), ("K", 0.01), ("J", 0.1)):
        if ohm < 1000 * scale:
            d = round(ohm / scale)
            if 100 <= d <= 999:
                return f"{pre}{d:03d}{letter}{suf}"
    for mexp in range(0, 7):
        d = ohm / 10 ** mexp
        if 100 <= round(d) <= 999 and abs(round(d) - d) < 1e-6:
            return f"{pre}{int(round(d)):03d}{mexp}{suf}"
    raise ValueError(f"no UNI-ROYAL code for {value}")


def code(mpn):
    c = CODES.get(mpn)
    if not c:
        MISSING.append(mpn)
        return None
    return c["lcsc"]


def fields(mpn, extra=None):
    f = {"MPN": mpn}
    c = code(mpn)
    if c:
        f["LCSC"] = c
    if extra:
        f.update(extra)
    return f


def r(b, value, n1, n2, pkg="0402", dnp=False):
    mpn = r_mpn(value, pkg)
    return b.two("R", value, n1, n2, fp=FP[pkg], fields=fields(mpn), dnp=dnp)


# 0.1 % thin-film resistors, 0603, +-25 ppm/K, 75 V (JLC catalogue text):
# value -> MPN. Only where a 1 % part does not meet the tolerance stack
# (drain over-voltage trip divider, sheet 03/04).
RPREC = {"200k": "RT0603BRD07200KL",      # Yageo RT, C728585
         "18.7k": "ARG03BTC1872"}         # Viking ARG, C2686443


def r_prec(b, value, n1, n2):
    return b.two("R", value, n1, n2, fp=FP["0603"], fields=fields(RPREC[value]))


# Capacitors: name -> (value text, footprint, MPN). Rating >= 2 x working
# voltage (GENERATORS.md); C0G in RF paths and filters.
FPC = {"0402": "Capacitor_SMD:C_0402_1005Metric", "0603": "Capacitor_SMD:C_0603_1608Metric",
       "0805": "Capacitor_SMD:C_0805_2012Metric", "1206": "Capacitor_SMD:C_1206_3216Metric"}
CAP = {
    # Coupler voltage sample on PA_ANT: 58 V peak at VSWR 3 (FILTERS.md
    # 5.6), so 2 x 58 V needs more than 100 V: Murata GQM C0G 250 V, 0603.
    "8.2pF/250V": ("8.2pF", FPC["0603"], "GQM1875C2E8R2CB12D"),
    "100pF": ("100pF", FPC["0402"], "0402CG101J500NT"),        # C0G 50 V
    # Drain clamp hold capacitor: up to 37.9 V (TVS at 3 A), 2 x -> 100 V.
    "2.2nF/100V": ("2.2nF", FPC["0805"], "CC0805JKNPO0BN222"),   # C0G 100 V, Yageo
    "1nF/C0G": ("1nF", FPC["0402"], "0402CG102J500NT"),        # C0G 50 V
    "1nF": ("1nF", FPC["0402"], "0402CG102J500NT"),            # C0G 50 V (one 1 nF part)
    "10nF": ("10nF", FPC["0402"], "CL05B103KB5NNNC"),          # X7R 50 V
    "47nF": ("47nF", FPC["0402"], "CL05B473KB5VPNC"),          # X7R 50 V
    "100nF": ("100nF", FPC["0402"], "CL05B104KB54PNC"),        # X7R 50 V
    "470nF": ("470nF", FPC["0603"], "CL10B474KA8NNNC"),        # X7R 25 V (2.8 V max)
    "1uF": ("1uF", FPC["0805"], "CL21B105KBFNNNE"),            # X7R 50 V
    "10uF/25V": ("10uF", FPC["0805"], "CL21A106KAYNNNE"),      # X5R 25 V (5-8 V rails)
    "10uF/50V": ("10uF", FPC["1206"], "CL31A106KBHNNNE"),      # X5R 50 V (13.6 V rails)
    "100nF/100V": ("100nF", FPC["1206"], "C1206N104J101T"),    # C0G 100 V, drain DC block
    "220uF/35V": ("220uF", "Capacitor_SMD:CP_Elec_8x10", "RVT220UF35V67RV0024"),
}


def c(b, name, n1, n2="GND", dnp=False, sim=None):
    val, fp, mpn = CAP[name]
    extra = None
    if sim:
        extra = sim
    if name == "220uF/35V":
        return b.two("C", val, n1, n2, fp=fp, fields=fields(mpn, extra), dnp=dnp,
                     lib_id="Device:C_Polarized")
    return b.two("C", val, n1, n2, fp=fp, fields=fields(mpn, extra), dnp=dnp)


def dec(b, rail, names):
    for n in names:
        c(b, n, rail, "GND")


def sim(name, pins, params=None, lib=LIB):
    f = {"Sim.Device": "SUBCKT", "Sim.Library": lib, "Sim.Name": name, "Sim.Pins": pins}
    if params:
        f["Sim.Params"] = params
    return f


def jumper_2512(b, n1, n2, dnp=True):
    """0 ohm link for a toroid fallback (DNP). Vishay CRCW2512 jumper:
    Imax 7.0 A (D/CRCW e3 data sheet, jumper table), against about 2.7 A
    RMS in the 4.5 ohm side arms (calc/pa_lpf_real.json Irms_A). A 1206
    jumper (UNI-ROYAL, 2 A class) is not sufficient."""
    return b.two("R", "0", n1, n2, fp=FP["2512"],
                 fields=fields("CRCW25120000Z0EG", {"Sim.Device": "R", "Sim.Params": "r=1m"}),
                 dnp=dnp)


def hand(mpn, extra=None):
    """Fields of a part that JLCPCB does not assemble (fitted by hand):
    MPN and Assembly=hand, no LCSC code (bom_check accepts it)."""
    f = {"MPN": mpn, "Assembly": "hand"}
    if extra:
        f.update(extra)
    return f


def pwr_flag(b, net):
    """PWR_FLAG on a net that only passive parts (FET, inductor) drive."""
    x, y = b._next(10.16, 10.16)
    b.s.power("PWR_FLAG", x, y)
    b.s.glabel(net, x, y)


def tp(b, net):
    b.ic("Connector:TestPoint", "TP", {"1": net}, prefix="TP", fp=FP_TP, sim=False)


def sma(b, net, value="SMA", shell="GND"):
    """Vertical through-hole SMA jack, BAT WIRELESS BWSMA-KE-Z001 (LCSC
    C496549, JLC THT assembly). Symbol pin 1 = centre (pad 1), pin 2 =
    shell (the four leg pads 2 of the 132134 land pattern).
    Panel access: a short pigtail to an isolated bulkhead jack
    (DECISIONS.md 6.2)."""
    return b.ic("Connector:Conn_Coaxial", value, {"1": net, "2": shell},
                prefix="J", fp=FP_SMA, sim=False, fields=fields("BWSMA-KE-Z001"))


def bom_only(b, value, mpn, fp, prefix="XF", extra=None):
    """A BOM line without board pads (on_board no), fitted by hand: for
    example a fuse holder whose pads are on the fuse symbol. Without its
    own line a hand-fit order list from the BOM misses the part."""
    x, y = b._next(10.16, 10.16)
    r = b.ref(prefix)
    f = hand(mpn, extra)
    b.s.sym("Mechanical:Housing", r, value, x, y, fp=fp, fields=f, sim=False,
            on_board=False)
    b.parts.append((r, "Mechanical:Housing", value, f))
    return r


def n7002(b, g, s, d):
    return b.ic("Transistor_FET:2N7002", "2N7002", {"1": g, "2": s, "3": d}, prefix="Q",
                fp="Package_TO_SOT_SMD:SOT-23",
                fields=fields("2N7002", sim("N2N7002", "1=G 2=S 3=D")))


# G6S-2F DC5 relay: pins 1 coil+, 12 coil-, pole 1 COM 4 NC 3 NO 5,
# pole 2 COM 9 NC 10 NO 8 (Omron G6S data sheet, page 5, top view).
G6S_SIM = sim("G6S", "1=COILP 12=COILN 4=COM1 3=NC1 5=NO1 9=COM2 10=NC2 8=NO2")


def relay(b, coil_low, com1, nc1, no1, com2, nc2, no2, coil_high="PA_5V"):
    return b.ic("Relay:G6S-2", "G6S-2F DC5",
                {"1": coil_high, "12": coil_low, "4": com1, "3": nc1, "5": no1,
                 "9": com2, "10": nc2, "8": no2},
                prefix="K", fp="Relay_SMD:Relay_DPDT_Omron_G6S-2F",
                fields=fields("G6S-2F DC5", G6S_SIM))


def tpl7407(b, ins, outs):
    """TPL7407LA, COM = PA_5V (coil supply and clamp diodes)."""
    m = {"8": "GND", "9": "PA_5V"}
    for i, n in enumerate(ins):
        m[str(i + 1)] = n
    for i, n in enumerate(outs):
        m[str(16 - i)] = n
    return b.ic("Transistor_Array:TPL7407LAPW", "TPL7407LAPWR", m,
                fp="Package_SO:TSSOP-16_4.4x5mm_P0.65mm",
                fields=fields("TPL7407LAPWR", sim(
                    "TPL7407LA", "1=IN1 2=IN2 3=IN3 4=IN4 5=IN5 6=IN6 7=IN7 8=GND 9=COM "
                    "10=OUT7 11=OUT6 12=OUT5 13=OUT4 14=OUT3 15=OUT2 16=OUT1", lib=CONV)))


def check_missing():
    """Stop the build on a part without a checked code. With PA_COLLECT=1
    the MPNs go to .pa_missing.txt for pa_parts_query.py instead."""
    if not MISSING:
        return
    if os.environ.get("PA_COLLECT"):
        with open(os.path.join(HERE, ".pa_missing.txt"), "a") as f:
            f.write("\n".join(sorted(set(MISSING))) + "\n")
        return
    raise SystemExit("PA parts without a checked LCSC code (run pa_parts_query.py): "
                     + " ".join(sorted(set(MISSING))))


def gnd_flag(b):
    """PWR_FLAG on GND (the board input connector is a passive symbol)."""
    x, y = b._next(10.16, 10.16)
    b.s.power("PWR_FLAG", x, y)
    b.s.power("GND", x, y)
