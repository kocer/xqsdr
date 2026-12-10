# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Digital part symbols for xqsdr.

gen_symbols.py imports this module and adds SYMBOLS to the library.
Run this file directly to do the ball self-check:

    python3 sym_digital.py

The self-check must pass before the library is used for a layout.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_symbols import pin, build  # noqa: E402


# ====================================================================
# CYUSB3014-BZXI (EZ-USB FX3), 121-ball BGA, 10 mm x 10 mm, 0.8 mm pitch
#
# Source: Infineon datasheet 001-52136 Rev. *Z (2022-09-29),
#   "CYUSB301X, CYUSB201X EZ-USB FX3 SuperSpeed USB Controller".
#   Figure 6 "FX3 121-ball BGA ball map (Top view)", page 27.
#   Table 7 "CYUSB3011, CYUSB3012, CYUSB3013, CYUSB3014 and CYUSB2014
#   pin list", pages 28-31.
#   PDF SHA-256 50e75613444d8f4207a8234cf5f379485d2f0fc57ed4c1a329f74ad41af5ab37
#   (file from infineon.com, served as the current English datasheet).
# Cross-check: datasheet Rev. *R (2015-03-27) Figure 6 and Table 7 give
#   the same ball numbers. Only one difference: see ball D11 below.
#
# FX3_FIG6 and FX3_TABLE7 were extracted by a script from the PDF text
# (pdftotext -layout). Three manual edits only: "R_usb3" -> "R_USB3",
# "R_usb2" -> "R_USB2" (case), and "GPIO[41]/A0", "GPIO[42]/A1" ->
# "GPIO[41]", "GPIO[42]" (the /A0 /A1 suffix is note 5, 24-bit mode).
# They are two independent views of the same package. The self-check
# compares the symbol with both.
# ====================================================================

# Figure 6, top view. Row letter -> names of columns 1..11.
FX3_FIG6 = {
    "A": ['U3VSSQ', 'U3RXVDDQ', 'SSRXM', 'SSRXP', 'SSTXP', 'SSTXM', 'AVDD', 'VSS', 'DP', 'DM', 'NC'],
    "B": ['VIO4', 'FSLC[0]', 'R_USB3', 'FSLC[1]', 'U3TXVDDQ', 'CVDDQ', 'AVSS', 'VSS', 'VSS', 'VDD', 'TRST#'],
    "C": ['GPIO[54]', 'GPIO[55]', 'VDD', 'GPIO[57]', 'RESET#', 'XTALIN', 'XTALOUT', 'R_USB2', 'OTG_ID', 'TDO', 'VIO5'],
    "D": ['GPIO[50]', 'GPIO[51]', 'GPIO[52]', 'GPIO[53]', 'GPIO[56]', 'CLKIN_32', 'CLKIN', 'VSS', 'I2C_GPIO[58]', 'I2C_GPIO[59]', 'NC'],
    "E": ['GPIO[47]', 'VSS', 'VIO3', 'GPIO[49]', 'GPIO[48]', 'FSLC[2]', 'TDI', 'TMS', 'VDD', 'VBATT', 'VBUS'],
    "F": ['VIO2', 'GPIO[45]', 'GPIO[44]', 'GPIO[41]', 'GPIO[46]', 'TCK', 'GPIO[2]', 'GPIO[5]', 'GPIO[1]', 'GPIO[0]', 'VDD'],
    "G": ['VSS', 'GPIO[42]', 'GPIO[43]', 'GPIO[30]', 'GPIO[25]', 'GPIO[22]', 'GPIO[21]', 'GPIO[15]', 'GPIO[4]', 'GPIO[3]', 'VSS'],
    "H": ['VDD', 'GPIO[39]', 'GPIO[40]', 'GPIO[31]', 'GPIO[29]', 'GPIO[26]', 'GPIO[20]', 'GPIO[24]', 'GPIO[7]', 'GPIO[6]', 'VIO1'],
    "J": ['GPIO[38]', 'GPIO[36]', 'GPIO[37]', 'GPIO[34]', 'GPIO[28]', 'GPIO[16]', 'GPIO[19]', 'GPIO[14]', 'GPIO[9]', 'GPIO[8]', 'VDD'],
    "K": ['GPIO[35]', 'GPIO[33]', 'VSS', 'VSS', 'GPIO[27]', 'GPIO[23]', 'GPIO[18]', 'GPIO[17]', 'GPIO[13]', 'GPIO[12]', 'GPIO[10]'],
    "L": ['VSS', 'VSS', 'VSS', 'GPIO[32]', 'VDD', 'VSS', 'VDD', 'INT#', 'VIO1', 'GPIO[11]', 'VSS'],
}

# Ball D11. Rev. *Z Figure 6 shows "NC". Rev. *Z Table 7 shows "O[60]",
# output, VIO5 domain. Rev. *R shows "O[60]" in Figure 6 and Table 7
# ("Charger detect output"). The symbol uses O[60] as an output.
# Do not connect a net to D11. Then both readings are safe.
FX3_KNOWN_FIG6_DIFF = {"D11": ("NC", "O[60]")}

# Table 7: (ball, name, I/O, power domain). "-" = no domain given.
FX3_TABLE7 = [
    ('F10', 'GPIO[0]', 'I/O', 'VIO1'), ('F9', 'GPIO[1]', 'I/O', 'VIO1'),
    ('F7', 'GPIO[2]', 'I/O', 'VIO1'), ('G10', 'GPIO[3]', 'I/O', 'VIO1'),
    ('G9', 'GPIO[4]', 'I/O', 'VIO1'), ('F8', 'GPIO[5]', 'I/O', 'VIO1'),
    ('H10', 'GPIO[6]', 'I/O', 'VIO1'), ('H9', 'GPIO[7]', 'I/O', 'VIO1'),
    ('J10', 'GPIO[8]', 'I/O', 'VIO1'), ('J9', 'GPIO[9]', 'I/O', 'VIO1'),
    ('K11', 'GPIO[10]', 'I/O', 'VIO1'), ('L10', 'GPIO[11]', 'I/O', 'VIO1'),
    ('K10', 'GPIO[12]', 'I/O', 'VIO1'), ('K9', 'GPIO[13]', 'I/O', 'VIO1'),
    ('J8', 'GPIO[14]', 'I/O', 'VIO1'), ('G8', 'GPIO[15]', 'I/O', 'VIO1'),
    ('J6', 'GPIO[16]', 'I/O', 'VIO1'), ('K8', 'GPIO[17]', 'I/O', 'VIO1'),
    ('K7', 'GPIO[18]', 'I/O', 'VIO1'), ('J7', 'GPIO[19]', 'I/O', 'VIO1'),
    ('H7', 'GPIO[20]', 'I/O', 'VIO1'), ('G7', 'GPIO[21]', 'I/O', 'VIO1'),
    ('G6', 'GPIO[22]', 'I/O', 'VIO1'), ('K6', 'GPIO[23]', 'I/O', 'VIO1'),
    ('H8', 'GPIO[24]', 'I/O', 'VIO1'), ('G5', 'GPIO[25]', 'I/O', 'VIO1'),
    ('H6', 'GPIO[26]', 'I/O', 'VIO1'), ('K5', 'GPIO[27]', 'I/O', 'VIO1'),
    ('J5', 'GPIO[28]', 'I/O', 'VIO1'), ('H5', 'GPIO[29]', 'I/O', 'VIO1'),
    ('G4', 'GPIO[30]', 'I/O', 'VIO1'), ('H4', 'GPIO[31]', 'I/O', 'VIO1'),
    ('L4', 'GPIO[32]', 'I/O', 'VIO1'), ('L8', 'INT#', 'I/O', 'VIO1'),
    ('K2', 'GPIO[33]', 'I/O', 'VIO2'), ('J4', 'GPIO[34]', 'I/O', 'VIO2'),
    ('K1', 'GPIO[35]', 'I/O', 'VIO2'), ('J2', 'GPIO[36]', 'I/O', 'VIO2'),
    ('J3', 'GPIO[37]', 'I/O', 'VIO2'), ('J1', 'GPIO[38]', 'I/O', 'VIO2'),
    ('H2', 'GPIO[39]', 'I/O', 'VIO2'), ('H3', 'GPIO[40]', 'I/O', 'VIO2'),
    ('F4', 'GPIO[41]', 'I/O', 'VIO2'), ('G2', 'GPIO[42]', 'I/O', 'VIO2'),
    ('G3', 'GPIO[43]', 'I/O', 'VIO2'), ('F3', 'GPIO[44]', 'I/O', 'VIO2'),
    ('F2', 'GPIO[45]', 'I/O', 'VIO2'), ('F5', 'GPIO[46]', 'I/O', 'VIO3'),
    ('E1', 'GPIO[47]', 'I/O', 'VIO3'), ('E5', 'GPIO[48]', 'I/O', 'VIO3'),
    ('E4', 'GPIO[49]', 'I/O', 'VIO3'), ('D1', 'GPIO[50]', 'I/O', 'VIO3'),
    ('D2', 'GPIO[51]', 'I/O', 'VIO3'), ('D3', 'GPIO[52]', 'I/O', 'VIO3'),
    ('D4', 'GPIO[53]', 'I/O', 'VIO4'), ('C1', 'GPIO[54]', 'I/O', 'VIO4'),
    ('C2', 'GPIO[55]', 'I/O', 'VIO4'), ('D5', 'GPIO[56]', 'I/O', 'VIO4'),
    ('C4', 'GPIO[57]', 'I/O', 'VIO4'),
    ('A3', 'SSRXM', 'I', 'U3RXVDDQ'), ('A4', 'SSRXP', 'I', 'U3RXVDDQ'),
    ('A6', 'SSTXM', 'O', 'U3TXVDDQ'), ('A5', 'SSTXP', 'O', 'U3TXVDDQ'),
    ('B3', 'R_USB3', 'I/O', 'U3TXVDDQ'), ('C9', 'OTG_ID', 'I', 'VBUS/VBATT'),
    ('A9', 'DP', 'I/O', 'VBUS/VBATT'), ('A10', 'DM', 'I/O', 'VBUS/VBATT'),
    ('C8', 'R_USB2', 'I/O', 'VBUS/VBATT'),
    ('B2', 'FSLC[0]', 'I', 'CVDDQ'), ('C6', 'XTALIN', 'I/O', 'AVDD'),
    ('C7', 'XTALOUT', 'I/O', 'AVDD'), ('B4', 'FSLC[1]', 'I', 'CVDDQ'),
    ('E6', 'FSLC[2]', 'I', 'CVDDQ'), ('D7', 'CLKIN', 'I', 'CVDDQ'),
    ('D6', 'CLKIN_32', 'I', 'CVDDQ'), ('C5', 'RESET#', 'I', 'CVDDQ'),
    ('D9', 'I2C_GPIO[58]', 'I/O', 'VIO5'), ('D10', 'I2C_GPIO[59]', 'I/O', 'VIO5'),
    ('E7', 'TDI', 'I', 'VIO5'), ('C10', 'TDO', 'O', 'VIO5'),
    ('B11', 'TRST#', 'I', 'VIO5'), ('E8', 'TMS', 'I', 'VIO5'),
    ('F6', 'TCK', 'I', 'VIO5'), ('D11', 'O[60]', 'O', 'VIO5'),
    ('E10', 'VBATT', 'PWR', '-'), ('B10', 'VDD', 'PWR', '-'),
    ('A1', 'U3VSSQ', 'PWR', '-'), ('E11', 'VBUS', 'PWR', '-'),
    ('D8', 'VSS', 'PWR', '-'), ('H11', 'VIO1', 'PWR', '-'),
    ('E2', 'VSS', 'PWR', '-'), ('L9', 'VIO1', 'PWR', '-'),
    ('G1', 'VSS', 'PWR', '-'), ('F1', 'VIO2', 'PWR', '-'),
    ('G11', 'VSS', 'PWR', '-'), ('E3', 'VIO3', 'PWR', '-'),
    ('L1', 'VSS', 'PWR', '-'), ('B1', 'VIO4', 'PWR', '-'),
    ('L6', 'VSS', 'PWR', '-'), ('B6', 'CVDDQ', 'PWR', '-'),
    ('B5', 'U3TXVDDQ', 'PWR', '-'), ('A2', 'U3RXVDDQ', 'PWR', '-'),
    ('C11', 'VIO5', 'PWR', '-'), ('L11', 'VSS', 'PWR', '-'),
    ('A7', 'AVDD', 'PWR', '-'), ('B7', 'AVSS', 'PWR', '-'),
    ('C3', 'VDD', 'PWR', '-'), ('B8', 'VSS', 'PWR', '-'),
    ('E9', 'VDD', 'PWR', '-'), ('B9', 'VSS', 'PWR', '-'),
    ('F11', 'VDD', 'PWR', '-'), ('H1', 'VDD', 'PWR', '-'),
    ('L7', 'VDD', 'PWR', '-'), ('J11', 'VDD', 'PWR', '-'),
    ('L5', 'VDD', 'PWR', '-'), ('K4', 'VSS', 'PWR', '-'),
    ('L3', 'VSS', 'PWR', '-'), ('K3', 'VSS', 'PWR', '-'),
    ('L2', 'VSS', 'PWR', '-'), ('A8', 'VSS', 'PWR', '-'),
    ('A11', 'NC', '-', '-'),
]

# Land pattern: AN70707 section 11 (Infineon, FX3/FX3S/SX3 hardware
# design guidelines; checked in the Chinese edition 001-88725 Rev. *D)
# gives pad 11 mil (0.28 mm), solder mask 11 mil, paste 11 mil.
# The footprint uses the 0.28 mm copper pad and paste. The mask opening
# is 0.38 mm (NSMD, 0.05 mm margin), because the fab mask registration
# tolerance is about 0.05 mm. Ball diameter is 0.25-0.35 mm (Figure 30,
# package 001-54471 *F).
FX3_FOOTPRINT = "xqsdr:BGA-121_10x10mm_Layout11x11_P0.8mm_Ball0.3mm_Pad0.28mm_NSMD"

# Symbol pin list: (ball, datasheet name, symbol name, type, unit, side, idx)
# Unit 1: GPIF II, VIO1 domain (DQ0-15, PCLK, CTL0-12, INT#/CTL15).
# Unit 2: GPIF II upper data, VIO2 and VIO3 (DQ16-31 in 32-bit mode).
# Unit 3: USB PHY, crystal and clock inputs.
# Unit 4: serial ports, boot mode, reset, JTAG.
# Unit 5: power and ground.
def _fx3_pins():
    P = []
    # --- unit 1: GPIF II, VIO1
    dq_lo = ["F10", "F9", "F7", "G10", "G9", "F8", "H10", "H9",
             "J10", "J9", "K11", "L10", "K10", "K9", "J8", "G8"]
    for i, b in enumerate(dq_lo):
        P.append((b, f"GPIO[{i}]", f"DQ{i}/GPIO{i}", "bidirectional", 1, "L", i))
    P.append(("J6", "GPIO[16]", "PCLK/GPIO16", "bidirectional", 1, "R", 0))
    ctl = ["K8", "K7", "J7", "H7", "G7", "G6", "K6", "H8",
           "G5", "H6", "K5", "J5", "H5"]
    for i, b in enumerate(ctl):
        P.append((b, f"GPIO[{17 + i}]", f"CTL{i}/GPIO{17 + i}", "bidirectional",
                  1, "R", 2 + i))
    P.append(("L8", "INT#", "~{INT}/CTL15", "bidirectional", 1, "R", 16))
    # --- unit 2: GPIF II upper data. GPIO45 has no DQ function.
    dq_hi = ["K2", "J4", "K1", "J2", "J3", "J1", "H2", "H3",
             "F4", "G2", "G3", "F3"]                       # GPIO33..44 = DQ16..27
    for i, b in enumerate(dq_hi):
        P.append((b, f"GPIO[{33 + i}]", f"DQ{16 + i}/GPIO{33 + i}", "bidirectional",
                  2, "L", i))
    P.append(("F2", "GPIO[45]", "GPIO45", "bidirectional", 2, "R", 0))
    for i, (b, alt) in enumerate([("F5", "UART_RTS"), ("E1", "UART_CTS"),
                                  ("E5", "UART_TX"), ("E4", "UART_RX")]):
        P.append((b, f"GPIO[{46 + i}]", f"DQ{28 + i}/{alt}/GPIO{46 + i}",
                  "bidirectional", 2, "R", 2 + i))
    # --- unit 3: USB and clock
    usb = [("A4", "SSRXP", "SSRX+", "input"), ("A3", "SSRXM", "SSRX-", "input"),
           ("A5", "SSTXP", "SSTX+", "output"), ("A6", "SSTXM", "SSTX-", "output"),
           ("A9", "DP", "D+", "bidirectional"), ("A10", "DM", "D-", "bidirectional"),
           ("C9", "OTG_ID", "OTG_ID", "input")]
    for i, (b, ds, nm, t) in enumerate(usb):
        P.append((b, ds, nm, t, 3, "L", i if i < 4 else i + 1))
    P.append(("B3", "R_USB3", "R_USB3", "passive", 3, "L", 9))
    P.append(("C8", "R_USB2", "R_USB2", "passive", 3, "L", 10))
    clk = [("C6", "XTALIN", "XTALIN", "input"), ("C7", "XTALOUT", "XTALOUT", "output"),
           ("D7", "CLKIN", "CLKIN", "input"), ("D6", "CLKIN_32", "CLKIN_32", "input"),
           ("B2", "FSLC[0]", "FSLC0", "input"), ("B4", "FSLC[1]", "FSLC1", "input"),
           ("E6", "FSLC[2]", "FSLC2", "input")]
    for i, (b, ds, nm, t) in enumerate(clk):
        P.append((b, ds, nm, t, 3, "R", i if i < 4 else i + 1))
    # --- unit 4: serial, boot, reset, JTAG
    ser = [("D4", "GPIO[53]", "SPI_SCK/UART_RTS/GPIO53"),
           ("C1", "GPIO[54]", "SPI_SSN/UART_CTS/GPIO54"),
           ("C2", "GPIO[55]", "SPI_MISO/UART_TX/GPIO55"),
           ("D5", "GPIO[56]", "SPI_MOSI/UART_RX/GPIO56"),
           ("D1", "GPIO[50]", "I2S_CLK/GPIO50"),
           ("D2", "GPIO[51]", "I2S_SD/GPIO51"),
           ("D3", "GPIO[52]", "I2S_WS/GPIO52"),
           ("C4", "GPIO[57]", "I2S_MCLK/GPIO57"),
           ("D9", "I2C_GPIO[58]", "I2C_SCL/GPIO58"),
           ("D10", "I2C_GPIO[59]", "I2C_SDA/GPIO59")]
    for i, (b, ds, nm) in enumerate(ser):
        idx = i + (1 if i >= 4 else 0) + (1 if i >= 8 else 0)
        P.append((b, ds, nm, "bidirectional", 4, "L", idx))
    boot = [("G4", "GPIO[30]", "PMODE0/GPIO30", "bidirectional"),
            ("H4", "GPIO[31]", "PMODE1/GPIO31", "bidirectional"),
            ("L4", "GPIO[32]", "PMODE2/GPIO32", "bidirectional"),
            ("C5", "RESET#", "~{RESET}", "input"),
            ("F6", "TCK", "TCK", "input"), ("E8", "TMS", "TMS", "input"),
            ("E7", "TDI", "TDI", "input"), ("C10", "TDO", "TDO", "output"),
            ("B11", "TRST#", "~{TRST}", "input"),
            ("D11", "O[60]", "O60", "output")]
    for i, (b, ds, nm, t) in enumerate(boot):
        idx = i + (1 if i >= 3 else 0) + (1 if i >= 4 else 0) + (1 if i >= 9 else 0)
        P.append((b, ds, nm, t, 4, "R", idx))
    # --- unit 5: power (left) and ground (right)
    sup = [("B10", "VDD"), ("C3", "VDD"), ("E9", "VDD"), ("F11", "VDD"),
           ("H1", "VDD"), ("J11", "VDD"), ("L5", "VDD"), ("L7", "VDD"),
           ("A7", "AVDD"), ("B5", "U3TXVDDQ"), ("A2", "U3RXVDDQ"),
           ("B6", "CVDDQ"), ("H11", "VIO1"), ("L9", "VIO1"), ("F1", "VIO2"),
           ("E3", "VIO3"), ("B1", "VIO4"), ("C11", "VIO5"),
           ("E11", "VBUS"), ("E10", "VBATT")]
    for i, (b, nm) in enumerate(sup):
        P.append((b, nm, nm, "power_in", 5, "L", i))
    gnd = [("A8", "VSS"), ("B8", "VSS"), ("B9", "VSS"), ("D8", "VSS"),
           ("E2", "VSS"), ("G1", "VSS"), ("G11", "VSS"), ("K3", "VSS"),
           ("K4", "VSS"), ("L1", "VSS"), ("L2", "VSS"), ("L3", "VSS"),
           ("L6", "VSS"), ("L11", "VSS"), ("B7", "AVSS"), ("A1", "U3VSSQ")]
    for i, (b, nm) in enumerate(gnd):
        P.append((b, nm, nm, "power_in", 5, "R", i))
    P.append(("A11", "NC", "NC", "no_connect", 5, "R", 17))
    return P


def fx3():
    """CYUSB3014-BZXI EZ-USB FX3. Five units, 121 balls."""
    P = [pin(b, nm, t, side, idx, unit)
         for (b, ds, nm, t, unit, side, idx) in _fx3_pins()]
    return build("CYUSB3014-BZXI", "U", FX3_FOOTPRINT,
                 "EZ-USB FX3 USB 3.0 peripheral controller, GPIF II 32-bit, BGA-121 10x10 mm 0.8 mm",
                 "CYUSB3014-BZXI", P)


SYMBOLS = [fx3]


# ====================================================================
# Self-check
# ====================================================================
def _norm(name):
    """Make datasheet spellings comparable (R_usb3 / R_USB3)."""
    return name.upper().replace(" ", "")


def _fp_pads(fp_ref):
    """Read pad names of an xqsdr footprint. Returns None if not found."""
    import re
    lib, name = fp_ref.split(":", 1)
    if lib != "xqsdr":
        return None
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(here, "xqsdr.pretty", name + ".kicad_mod")
    if not os.path.exists(path):
        return None
    return re.findall(r'\(pad "([^"]*)"', open(path, encoding="utf-8").read())


def selfcheck():
    errors = []
    pins = _fx3_pins()
    balls = [p[0] for p in pins]

    # 1. 121 unique balls in the symbol.
    if len(balls) != 121:
        errors.append(f"symbol has {len(balls)} pins, expected 121")
    dup = sorted({b for b in balls if balls.count(b) > 1})
    if dup:
        errors.append(f"duplicate balls in symbol: {dup}")

    # 2. Every ball of an 11 x 11 grid (rows A-L without I).
    grid = {f"{r}{c}" for r in "ABCDEFGHJKL" for c in range(1, 12)}
    if set(balls) != grid:
        errors.append(f"missing {sorted(grid - set(balls))}, extra {sorted(set(balls) - grid)}")

    # 3. Table 7: same ball set, same name on each ball.
    t7 = {b: nm for (b, nm, io, dom) in FX3_TABLE7}
    if len(t7) != len(FX3_TABLE7) or len(t7) != 121:
        errors.append(f"Table 7 copy has {len(FX3_TABLE7)} rows, {len(t7)} unique")
    for (b, ds, nm, t, u, s, i) in pins:
        if b not in t7:
            errors.append(f"{b}: not in Table 7")
        elif _norm(t7[b]) != _norm(ds):
            errors.append(f"{b}: Table 7 says {t7[b]}, symbol says {ds}")
    for b in t7:
        if b not in balls:
            errors.append(f"{b}: in Table 7, not in symbol")

    # 4. Figure 6: same name on each ball (one known difference).
    for r, names in FX3_FIG6.items():
        for c, fig in enumerate(names, start=1):
            b = f"{r}{c}"
            ds = next((p[1] for p in pins if p[0] == b), None)
            if ds is None:
                continue
            if _norm(fig) == _norm(ds):
                continue
            if FX3_KNOWN_FIG6_DIFF.get(b) == (fig, ds):
                continue
            errors.append(f"{b}: Figure 6 says {fig}, symbol says {ds}")

    # 5. Pin type agrees with Table 7 direction and power class.
    io = {b: d for (b, nm, d, dom) in FX3_TABLE7}
    for (b, ds, nm, t, u, s, i) in pins:
        d = io.get(b)
        if d == "PWR" and t != "power_in":
            errors.append(f"{b}: power ball has type {t}")
        if d != "PWR" and t == "power_in":
            errors.append(f"{b}: signal ball has type power_in")
        if d == "I" and t not in ("input",):
            errors.append(f"{b}: Table 7 input, symbol type {t}")
        if d == "O" and t not in ("output", "tri_state"):
            errors.append(f"{b}: Table 7 output, symbol type {t}")

    # 5b. The visible symbol name agrees with the datasheet name.
    #     GPIO[n]: last name part is GPIOn, first part is the first listed
    #     function (32-bit GPIF column of Table 7, SPI for GPIO53-56).
    #     Other pins: fixed spelling table.
    def first_func(n):
        if n <= 15:
            return f"DQ{n}"
        if n == 16:
            return "PCLK"
        if 17 <= n <= 29:
            return f"CTL{n - 17}"
        if 30 <= n <= 32:
            return f"PMODE{n - 30}"
        if 33 <= n <= 44:
            return f"DQ{n - 17}"
        if 46 <= n <= 49:
            return f"DQ{n - 18}"
        return {50: "I2S_CLK", 51: "I2S_SD", 52: "I2S_WS", 53: "SPI_SCK",
                54: "SPI_SSN", 55: "SPI_MISO", 56: "SPI_MOSI",
                57: "I2S_MCLK", 58: "I2C_SCL", 59: "I2C_SDA"}.get(n, f"GPIO{n}")
    spell = {"SSRXP": "SSRX+", "SSRXM": "SSRX-", "SSTXP": "SSTX+",
             "SSTXM": "SSTX-", "DP": "D+", "DM": "D-", "RESET#": "~{RESET}",
             "TRST#": "~{TRST}", "INT#": "~{INT}/CTL15", "O[60]": "O60",
             "FSLC[0]": "FSLC0", "FSLC[1]": "FSLC1", "FSLC[2]": "FSLC2"}
    import re
    for (b, ds, nm, t, u, s, i) in pins:
        m = re.fullmatch(r"(?:I2C_)?GPIO\[(\d+)\]", ds)
        if m:
            n = int(m.group(1))
            if not (nm.split("/")[-1] == f"GPIO{n}" and nm.split("/")[0] == first_func(n)):
                errors.append(f"{b}: {ds} has symbol name {nm}")
        elif nm != spell.get(ds, ds):
            errors.append(f"{b}: {ds} has symbol name {nm}")

    # 6. No two pins share a slot in the same unit side.
    slots = [(u, s, i) for (b, ds, nm, t, u, s, i) in pins]
    if len(slots) != len(set(slots)):
        errors.append("two pins share one symbol slot")

    # 7. Footprint pads equal the symbol balls.
    pads = _fp_pads(FX3_FOOTPRINT)
    if pads is None:
        errors.append(f"footprint {FX3_FOOTPRINT} not found")
    else:
        if len(pads) != 121 or set(pads) != set(balls):
            errors.append(f"footprint pads {len(pads)}, mismatch "
                          f"{sorted(set(pads) ^ set(balls))}")

    counts = {}
    for p in pins:
        counts[p[4]] = counts.get(p[4], 0) + 1
    print(f"FX3 symbol: {len(set(balls))} unique balls, units {counts}")
    print(f"Table 7 rows: {len(FX3_TABLE7)}, Figure 6 cells: "
          f"{sum(len(v) for v in FX3_FIG6.values())}")
    print(f"known Figure 6 / Table 7 difference: {FX3_KNOWN_FIG6_DIFF}")
    if errors:
        print("SELF-CHECK FAILED:")
        for e in errors:
            print("  " + e)
        return 1
    print("SELF-CHECK OK")
    return 0


if __name__ == "__main__":
    sys.exit(selfcheck())
