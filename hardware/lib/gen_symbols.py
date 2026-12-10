#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""
Generate the KiCad symbols that the standard libraries do not have.

Each symbol comes from the pin table of the datasheet. The pin numbers
and names are verified. The source page is at the start of each symbol.

Large parts have more than one unit (for example analog / channel A /
channel B / control). Then one part can go on more than one sheet.
"""
import os

# pin types: input output bidirectional tri_state passive power_in power_out
#            open_collector open_emitter unconnected no_connect free

# The box size is calculated from the pins. A box size set by hand can
# put a pin inside the box, and then no wire can connect to that pin.
LEN = 2.54
def pin(num, name, typ="passive", side="L", idx=0, unit=1, off=0.0):
    """side: L left, R right, T top, B bottom. idx starts at 0.
    off: body alignment of that side (build() sets it)."""
    return (unit, typ, side, idx, rot_of(side), name, str(num), typ)

def rot_of(side):
    return {"L":0, "R":180, "T":270, "B":90}[side]

def place(pins_u):
    """Place the pins of one unit, calculate the box, return
    (box, placed_pins). The box size also uses the length of the pin
    names. If not, the names inside the body overlap."""
    CH = 1.15   # approximate character width for 1.27 mm text
    by = {}
    for p in pins_u:
        by.setdefault(p[2], []).append(p)
    def cnt(sd): return len(by.get(sd, []))
    def mx(sd):  return max([len(q[5]) for q in by.get(sd, [])] or [0])

    w = max(cnt("T"), cnt("B"), 3) * 2.54 + (mx("L") + mx("R")) * CH + 5.08
    h = max(cnt("L"), cnt("R"), 2) * 2.54 + (mx("T") + mx("B")) * CH + 5.08
    # Must be a multiple of 2.54 mm. The pin position uses h/2; with an
    # odd multiple of 1.27 mm the pins are off the grid and a wire
    # does not touch them.
    w = round(w / 2.54) * 2.54
    h = round(h / 2.54) * 2.54
    x1, y1, x2, y2 = -w/2, h/2, w/2, -h/2

    out = []
    for side, lst in by.items():
        lst = sorted(lst, key=lambda q: q[3])
        n = len(lst)
        if side in ("L", "R"):
            span = (n - 1) * 2.54
            y0 = span / 2                      # centre vertically
            for i, p in enumerate(lst):
                unit, typ, sd, idx, rot, nm, num, _ = p
                y = round((y0 - i * 2.54) / 1.27) * 1.27
                x = x1 - LEN if side == "L" else x2 + LEN
                out.append((unit, typ, x, y, rot, nm, num, LEN))
        else:
            span = (n - 1) * 2.54
            x0 = -span / 2                     # centre horizontally
            for i, p in enumerate(lst):
                unit, typ, sd, idx, rot, nm, num, _ = p
                x = round((x0 + i * 2.54) / 1.27) * 1.27
                y = y1 + LEN if side == "T" else y2 - LEN
                out.append((unit, typ, x, y, rot, nm, num, LEN))
    return (x1, y1, x2, y2), out

def build(name, ref, footprint, desc, mpn, pins, unit_boxes=None):
    out = [f'  (symbol "{name}" (pin_names (offset 0.762)) (in_bom yes) (on_board yes)']
    out.append(f'    (property "Reference" "{ref}" (at 0 5.08 0) (effects (font (size 1.27 1.27))))')
    out.append(f'    (property "Value" "{name}" (at 0 2.54 0) (effects (font (size 1.27 1.27))))')
    out.append(f'    (property "Footprint" "{footprint}" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))')
    out.append(f'    (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))')
    out.append(f'    (property "Description" "{desc}" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))')
    out.append(f'    (property "MPN" "{mpn}" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))')
    units = sorted(set(p[0] for p in pins))
    for u in units:
        (x1, y1, x2, y2), placed = place([p for p in pins if p[0] == u])
        out.append(f'    (symbol "{name}_{u}_1"')
        out.append(f'      (rectangle (start {x1} {y1}) (end {x2} {y2})')
        out.append(f'        (stroke (width 0.254) (type default)) (fill (type background)))')
        for (pu, typ, x, y, rot, pname, pnum, ln) in placed:
            out.append(f'      (pin {typ} line (at {x} {y} {rot}) (length {ln})')
            out.append(f'        (name "{pname}" (effects (font (size 1.27 1.27))))')
            out.append(f'        (number "{pnum}" (effects (font (size 1.27 1.27))))')
            out.append(f'      )')
        out.append('    )')
    out.append('  )')
    return "\n".join(out)


# ====================================================================
# AD9251  - datasheet Rev. C, pages 11-12, Table 8
# ====================================================================
def ad9251():
    P = []
    # --- unit 1: ANALOG
    an = [("1","CLK+","input"),("2","CLK-","input"),
          ("51","VIN+A","input"),("52","VIN-A","input"),
          ("61","VIN-B","input"),("62","VIN+B","input")]
    for i,(n,nm,t) in enumerate(an):
        P.append(pin(n,nm,t,"L",i+1,1))
    ref = [("55","VREF","passive"),("56","SENSE","input"),
           ("57","VCM","output"),("58","RBIAS","passive")]
    for i,(n,nm,t) in enumerate(ref):
        P.append(pin(n,nm,t,"R",i+1,1))
    for i,n in enumerate(["49","50","53","54","59","60","63","64"]):
        P.append(pin(n,"AVDD","power_in","T",i,1))
    # The exposed pad is "65", not "0". The KiCad footprint
    # (QFN-64-1EP) calls it "65". With "0" the pad has no net and the
    # ADC ground reference is open.
    # Make each fix in this generator, not in the .kicad_sym file.
    # The next run writes the library again and removes a fix that
    # is only in the output file.
    P.append(pin("65","GND","power_in","B",0,1))     # exposed paddle
    # --- unit 2: CHANNEL A digital
    for i in range(14):
        num = ["27","29","30","31","32","33","34","35","36","38","39","40","41","42"][i]
        P.append(pin(num, f"D{i}A", "output", "R", i+1, 2))
    P.append(pin("24","DCOA","output","R",16,2))
    P.append(pin("43","ORA","output","R",17,2))
    # --- unit 3: CHANNEL B digital
    for i in range(14):
        num = ["6","7","8","9","11","12","13","14","15","16","17","18","20","21"][i]
        P.append(pin(num, f"D{i}B", "output", "R", i+1, 3))
    P.append(pin("23","DCOB","output","R",16,3))
    P.append(pin("22","ORB","output","R",17,3))
    # --- unit 4: CONTROL + digital supply
    ctl = [("3","SYNC","input"),("44","SDIO/DCS","bidirectional"),
           ("45","SCLK/DFS","input"),("46","~{CSB}","input"),
           ("47","~{OEB}","input"),("48","PDWN","input")]
    for i,(n,nm,t) in enumerate(ctl):
        P.append(pin(n,nm,t,"L",i+1,4))
    for i,n in enumerate(["10","19","28","37"]):
        P.append(pin(n,"DRVDD","power_in","T",i,4))
    for i,n in enumerate(["4","5","25","26"]):
        P.append(pin(n,"NC","no_connect","R",i+1,4))
    return build("AD9251","U",
        # The default footprint of the symbol must agree with the
        # footprint that the schematic uses. A user of the library
        # gets the default. AD9251 datasheet Rev. B Figure 59, CP-64-4:
        # 9 x 9 mm LFCSP, exposed pad 6.20 mm nominal (6.05 - 6.35).
        # The earlier value 4.7 mm was wrong (no stock 6.2 mm land).
        "xqsdr:QFN-64-1EP_9x9mm_P0.5mm_EP6.2x6.2mm_ThermalVias",
        "Dual 14-bit 80 MSPS ADC, 1.8V, LFCSP-64","AD9251BCPZ-80",P)


# ====================================================================
# ABLNO-V  - Abracon ultra-low noise VCXO
# ====================================================================
def ablno():
    P=[pin("1","VC","input","L",1,1),
       pin("2","GND","power_in","L",2,1),
       pin("3","OUT","output","R",1,1),
       pin("4","VDD","power_in","R",2,1)]
    return build("ABLNO-V","X","xqsdr:Oscillator_Abracon_ABLNO_4pad_14.3x8.7mm",
        "Ultra-low noise VCXO 80.00MHz, <100fs jitter, LVCMOS","ABLNO-V-80.000MHZ",
        P)


# ====================================================================
# AD9767 - datasheet Rev. G, pages 9-10, Figure 5 + Table 6
# Dual 14-bit 125 MSPS TxDAC, 48-lead LQFP
# ====================================================================
def ad9767():
    P = []
    # --- unit 1: PORT 1 data (DB13P1 pin 1 MSB ... DB0P1 pin 14 LSB)
    for i in range(14):                       # i=0 -> DB0 (LSB, pin 14)
        P.append(pin(str(14 - i), f"DB{i}P1", "input", "L", i, 1))
    for i, (n, nm) in enumerate([("17","WRT1/IQWRT"),("18","CLK1/IQCLK")]):
        P.append(pin(n, nm, "input", "R", i, 1))
    P.append(pin("16","DVDD1","power_in","T",0,1))
    P.append(pin("15","DCOM1","power_in","B",0,1))
    # --- unit 2: PORT 2 data (DB13P2 pin 23 MSB ... DB0P2 pin 36 LSB)
    for i in range(14):
        P.append(pin(str(36 - i), f"DB{i}P2", "input", "L", i, 2))
    for i, (n, nm) in enumerate([("20","WRT2/IQSEL"),("19","CLK2/IQRESET")]):
        P.append(pin(n, nm, "input", "R", i, 2))
    P.append(pin("22","DVDD2","power_in","T",0,2))
    P.append(pin("21","DCOM2","power_in","B",0,2))
    # --- unit 3: ANALOG output + reference
    for i,(n,nm) in enumerate([("46","IOUTA1"),("45","IOUTB1"),
                               ("39","IOUTA2"),("40","IOUTB2")]):
        P.append(pin(n, nm, "output", "R", i, 3))
    for i,(n,nm,t) in enumerate([("43","REFIO","passive"),("44","FSADJ1","passive"),
                                 ("41","FSADJ2","passive"),("42","GAINCTRL","input"),
                                 ("48","MODE","input"),("37","SLEEP","input")]):
        P.append(pin(n, nm, t, "L", i, 3))
    P.append(pin("47","AVDD","power_in","T",0,3))
    P.append(pin("38","ACOM","power_in","B",0,3))
    return build("AD9767","U","Package_QFP:LQFP-48_7x7mm_P0.5mm",
        "Dual 14-bit 125 MSPS TxDAC, LQFP-48","AD9767ASTZ",P)


# ====================================================================
# RTL8211F  - datasheet Rev. 1.1, Tables 1-9 (PDF pages 14-17)
# Gigabit Ethernet PHY, RGMII, 40-pin QFN 5x5 + exposed pad
# Note: pins 22-27 and 32-34 have two functions (strap at reset)
# ====================================================================
def rtl8211f():
    P = []
    # --- unit 1: RGMII + management (MAC side)
    rg = [("20","TXC","input"),("18","TXD0","input"),("17","TXD1","input"),
          ("16","TXD2","input"),("15","TXD3","input"),("19","TXCTL","input")]
    for i,(n,nm,t) in enumerate(rg): P.append(pin(n,nm,t,"L",i,1))
    rx = [("27","RXC/PHYAD1","output"),("25","RXD0/RXDLY","output"),
          ("24","RXD1/TXDLY","output"),("23","RXD2/PLLOFF","output"),
          ("22","RXD3/PHYAD0","output"),("26","RXCTL/PHYAD2","output")]
    for i,(n,nm,t) in enumerate(rx): P.append(pin(n,nm,t,"R",i,1))
    mg = [("13","MDC","input"),("14","MDIO","bidirectional"),
          ("12","~{PHYRSTB}","input"),("31","~{INTB}/~{PMEB}","open_collector")]
    for i,(n,nm,t) in enumerate(mg): P.append(pin(n,nm,t,"L",i+7,1))
    P.append(pin("28","DVDD_RG","power_in","T",0,1))
    # --- unit 2: analog + clock + power
    md = [("1","MDIP0"),("2","MDIN0"),("4","MDIP1"),("5","MDIN1"),
          ("6","MDIP2"),("7","MDIN2"),("9","MDIP3"),("10","MDIN3")]
    for i,(n,nm) in enumerate(md): P.append(pin(n,nm,"bidirectional","L",i,2))
    ck = [("36","XTAL_IN","input"),("37","XTAL_OUT/EXT_CLK","output"),
          ("35","CLKOUT","output"),("39","RSET","passive"),("30","REG_OUT","output"),
          ("32","LED0/CFG_EXT","output"),("33","LED1/CFG_LDO0","output"),
          ("34","LED2/CFG_LDO1","output")]
    for i,(n,nm,t) in enumerate(ck): P.append(pin(n,nm,t,"R",i,2))
    for i,(n,nm) in enumerate([("29","DVDD33"),("21","DVDD10"),
                               ("11","AVDD33"),("40","AVDD33"),
                               ("3","AVDD10"),("8","AVDD10"),("38","AVDD10")]):
        P.append(pin(n,nm,"power_in","T",i,2))
    P.append(pin("41","GND","power_in","B",0,2))       # exposed pad
    return build("RTL8211F","U",
        "Package_DFN_QFN:QFN-40-1EP_5x5mm_P0.4mm_EP3.6x3.6mm",
        "Gigabit Ethernet PHY, RGMII, QFN-40","RTL8211FI-CG",P)


# ====================================================================
# PE4312 - datasheet DOC-81482-4.01, page 15, Table 9
# 0-31.5 dB digital step attenuator, 20-lead QFN 4x4 + exposed pad
# ====================================================================
def pe4312():
    P = []
    for i,(n,nm,t) in enumerate([("2","RF1","passive"),("14","RF2","passive")]):
        P.append(pin(n,nm,t,"L",i,1))
    ctl = [("3","Data","input"),("4","Clock","input"),("5","LE","input"),
           ("13","P/S","input"),("7","PUP1","input"),("8","PUP2","input")]
    for i,(n,nm,t) in enumerate(ctl): P.append(pin(n,nm,t,"L",i+3,1))
    at = [("1","C16"),("15","C8"),("16","C4"),("17","C2"),("19","C1"),("20","C0.5")]
    for i,(n,nm) in enumerate(at): P.append(pin(n,nm,"input","R",i,1))
    P.append(pin("12","VSS_EXT/GND","input","R",7,1))
    for i,n in enumerate(["6","9"]): P.append(pin(n,"VDD","power_in","T",i,1))
    # The exposed pad is "21", not "Pad" (same trap as AD9251).
    # The KiCad footprint (QFN-20-1EP / TQFN-20-1EP) calls it "21".
    # With "Pad" pad 21 has no net and the ground reference is open.
    for i,n in enumerate(["10","11","18","21"]):
        P.append(pin(n,"GND","power_in","B",i,1))
    return build("PE4312","U",
        "Package_DFN_QFN:TQFN-20-1EP_4x4mm_P0.5mm_EP2.1x2.1mm",
        "0-31.5dB digital step attenuator, QFN-20","PE4312C-Z",P)


# ====================================================================
# ADT1-1WT+, XFMR_CT, HR911130A, W9825G6KH, ADCLK846, relays,
# INA240, PGA-103+, AD8318, SN74LVC1T45, R_SHUNT_4T, ADP150
# ====================================================================
def adt1_1wt():
    """ADT1-1WT+ - Mini-Circuits 1:1 RF transformer, CD542, datasheet Rev. G.

    PIN CONNECTIONS (page 2):
        3  PRIMARY DOT      1  PRIMARY
        6  SECONDARY DOT    4  SECONDARY
        2  SECONDARY CT     5  NOT USED

    The centre tap is pin 2, not pin 5. If the centre tap is wrong,
    VCM does not set the ADC input common mode.

    CAUTION: this part is 75 ohm. The impedance ratio is 1:1, so it
    operates in a 50 ohm system, but with a mismatch."""
    P = [pin("3", "PRI_DOT", "passive", "L", 0, 1),
         pin("1", "PRI", "passive", "L", 1, 1),
         pin("6", "SEC_DOT", "passive", "R", 0, 1),
         pin("4", "SEC", "passive", "R", 1, 1),
         pin("2", "SEC_CT", "passive", "B", 0, 1),
         pin("5", "NC", "no_connect", "R", 2, 1)]
    return build("ADT1-1WT", "T", "RF_Mini-Circuits:Mini-Circuits_CD542_H2.84mm",
        "1:1 RF transformer, 75 ohm, 0.4-800 MHz, single-ended/differential",
        "ADT1-1WT+", P)


def xfmr_ct():
    """Push-pull transformer with a centre-tapped primary, 5 pins.

    Device:Transformer_1P_1S has 4 pins and no centre tap. A push-pull
    stage gets its supply through the primary centre tap. Without a
    centre-tap pin the supply net does not reach the drains. DRC and
    ERC do not find this, because the net still has two or more pads.

    Pins:  1, 2 primary ends   5 primary centre tap   3, 4 secondary
    Footprint: 5 pads (xqsdr:XFMR_Toroid_5P_Vertical).
    Physical part: the wire tap at the middle of a two-turn bifilar
    primary (standard on a BN43-3312 core)."""
    P = [pin("1", "PRI_A", "passive", "L", 0, 1),
         pin("5", "PRI_CT", "passive", "L", 1, 1),
         pin("2", "PRI_B", "passive", "L", 2, 1),
         pin("3", "SEC_A", "passive", "R", 0, 1),
         pin("4", "SEC_B", "passive", "R", 1, 1)]
    return build("XFMR_CT", "T", "xqsdr:XFMR_Toroid_5P_Vertical",
        "Push-pull transformer with centre-tapped primary, toroid/binocular",
        "XFMR_CT", P)


def hr911130a():
    """HR911130A - Hanrun gigabit RJ45, integrated magnetics + two LEDs.
    Datasheet Rev. A, page 1 (from the schematic), 14 pins.

    Do not use HR911105A for gigabit: it is a 10/100Base-T part with
    only two winding pairs.

    The pair order is not sequential:
        MDI0  P2 / P3      MDI1  P4 / P7
        MDI2  P5 / P6      MDI3  P8 / P9
    P1  = common node of the chip-side centre taps
    P10 = chassis / Bob Smith termination (through the internal
          1000 pF 2 kV capacitor)"""
    P = [pin("2", "MDI0+", "passive", "L", 0, 1),
         pin("3", "MDI0-", "passive", "L", 1, 1),
         pin("4", "MDI1+", "passive", "L", 2, 1),
         pin("7", "MDI1-", "passive", "L", 3, 1),
         pin("5", "MDI2+", "passive", "L", 4, 1),
         pin("6", "MDI2-", "passive", "L", 5, 1),
         pin("8", "MDI3+", "passive", "L", 6, 1),
         pin("9", "MDI3-", "passive", "L", 7, 1),
         pin("1", "CT_COM", "passive", "B", 0, 1),
         pin("10", "CHS", "passive", "B", 1, 1),
         pin("11", "LEDG_A", "passive", "R", 0, 1),
         pin("12", "LEDG_K", "passive", "R", 1, 1),
         pin("14", "LEDY_A", "passive", "R", 2, 1),
         pin("13", "LEDY_K", "passive", "R", 3, 1),
         # Shield pads. The footprint has SH1-SH4 (two 3.25 mm mounting
         # lugs + two 1.63 mm tabs). Without symbol pins they get no
         # net, and the cable shield is not connected. Connect all four
         # to CHASSIS.
         pin("SH1", "SHIELD", "passive", "T", 0, 1),
         pin("SH2", "SHIELD", "passive", "T", 1, 1),
         pin("SH3", "SHIELD", "passive", "T", 2, 1),
         pin("SH4", "SHIELD", "passive", "T", 3, 1)]
    return build("HR911130A", "J", "xqsdr:RJ45_Hanrun_HR911130A",
        "RJ45 with integrated magnetics and LEDs, 1000Base-T, 14 pins",
        "HR911130A", P)


def w9825g6kh():
    """W9825G6KH-6I - Winbond 256 Mbit (16M x 16) SDR SDRAM, TSOP-54.

    The pinout is the JEDEC 54-pin x16 SDRAM standard. Winbond uses it.
    Before fabrication, compare it with the datasheet, especially
    pin 40 (NC on some vendors, a second CKE on others).

    Unit 1: data bus (DQ0-15 + DQM). Unit 2: address + command.
    Unit 3: power. Thus the data bus and the command bus can go to
    different places on the sheet (for example two FPGA banks)."""
    dq = {2:0, 4:1, 5:2, 7:3, 8:4, 10:5, 11:6, 13:7,
          42:8, 44:9, 45:10, 47:11, 48:12, 50:13, 51:14, 53:15}
    P = []
    for i, (num, bit) in enumerate(sorted(dq.items(), key=lambda z: z[1])):
        P.append(pin(num, f"DQ{bit}", "bidirectional", "L" if bit < 8 else "R",
                     bit % 8, 1))
    P.append(pin(15, "LDQM", "input", "B", 0, 1))
    P.append(pin(39, "UDQM", "input", "B", 1, 1))

    addr = {23:0, 24:1, 25:2, 26:3, 29:4, 30:5, 31:6, 32:7,
            33:8, 34:9, 22:10, 35:11, 36:12}
    for num, a in sorted(addr.items(), key=lambda z: z[1]):
        P.append(pin(num, f"A{a}", "input", "L", a, 2))
    for i, (num, nm) in enumerate([(20, "BA0"), (21, "BA1"), (19, "~{CS}"),
                                   (18, "~{RAS}"), (17, "~{CAS}"), (16, "~{WE}"),
                                   (37, "CKE"), (38, "CLK")]):
        P.append(pin(num, nm, "input", "R", i, 2))
    P.append(pin(40, "NC", "no_connect", "R", 8, 2))

    for i, num in enumerate([1, 14, 27]):
        P.append(pin(num, "VDD", "power_in", "T", i, 3))
    for i, num in enumerate([3, 9, 43, 49]):
        P.append(pin(num, "VDDQ", "power_in", "T", i + 3, 3))
    for i, num in enumerate([28, 41, 54]):
        P.append(pin(num, "VSS", "power_in", "B", i, 3))
    for i, num in enumerate([6, 12, 46, 52]):
        P.append(pin(num, "VSSQ", "power_in", "B", i + 3, 3))
    return build("W9825G6KH", "U", "Package_SO:TSOP-II-54_22.2x10.16mm_P0.8mm",
        "256Mbit (16Mx16) SDR SDRAM 166MHz, TSOP-54", "W9825G6KH-6I", P)


def adclk846():
    """ADCLK846 - ADI 1:6 LVDS / 12 CMOS clock fanout buffer, LFCSP-24.
    Datasheet Rev. C, Table 7 (page 7).

    VS = 1.8 V (datasheet title: "1.8 V, 6 LVDS/12 CMOS Output Clock
    Fanout Buffer"). It needs its own 1.8 V rail, not 3.3 V.

    Unit 1: input + control + six differential outputs.
    Unit 2: six VS pins + exposed pad (ground)."""
    P = [pin("1", "VREF", "output", "L", 0, 1),
         pin("3", "CLK+", "input", "L", 1, 1),
         pin("2", "CLK-", "input", "L", 2, 1),
         pin("5", "CTRL_A", "input", "L", 3, 1),
         pin("6", "CTRL_B", "input", "L", 4, 1),
         pin("7", "SLEEP", "input", "L", 5, 1)]
    outs = [(24, 23, 0), (21, 20, 1), (18, 17, 2),
            (15, 14, 3), (12, 11, 4), (9, 8, 5)]
    for i, (a, b, n) in enumerate(outs):
        P.append(pin(a, f"OUT{n}A", "output", "R", i * 2, 1))
        P.append(pin(b, f"OUT{n}B", "output", "R", i * 2 + 1, 1))
    for i, num in enumerate([4, 10, 13, 16, 19, 22]):
        P.append(pin(num, "VS", "power_in", "T", i, 2))
    P.append(pin("25", "EPAD", "power_in", "B", 0, 2))
    return build("ADCLK846", "U",
        "Package_DFN_QFN:HVQFN-24-1EP_4x4mm_P0.5mm_EP2.5x2.5mm",
        "1:6 LVDS clock fanout buffer, 1.8 V, LFCSP-24",
        "ADCLK846BCPZ-REEL7", P)


def g6ku():
    """G6KU-2F-Y - Omron 2 Form C single-coil latching relay, 5 VDC.
    Datasheet (en-g6k) page 7, terminal arrangement, TOP VIEW.

        8   7   6   5          6 and 3 are the common terminals (blade)
        [coil S/R]             7/5 and 2/4 are the fixed contacts
        1   2   3   4

    PIN NUMBERS: the KiCad footprint Relay_SMD:Relay_DPDT_Omron_G6K-2F-Y
    has IEC pad names, not 1..8. The symbol uses the pad names. If the
    symbol uses 1..8, no pad gets a net and ERC does not find it
    (fp_pin_check.py finds it). Datasheet terminal -> pad, verified
    against the en-g6k TOP VIEW drawing (pitch 3.2 / 2.2 / 2.2 mm) and
    the footprint pad coordinates (A1 y=-3.8, 12 y=-0.6, 11 y=1.6,
    14 y=3.8 on the left column; A2/22/21/24 on the right column):
        1 -> A1   2 -> 12   3 -> 11   4 -> 14
        5 -> 24   6 -> 21   7 -> 22   8 -> A2

    Single coil: the polarity of the coil voltage sets the position.
    One polarity = SET, the other = RESET. Thus an open-drain driver
    is not sufficient. Use an H-bridge.

    Latching: current flows only during the pulse.
    Coil: 5 VDC, 21.1 mA, 237 ohm, approximately 100 mW during the pulse.
    RF: VSWR < 1.25 up to 100 MHz (datasheet page 5 graph)."""
    P = [pin("A1", "COIL_S", "passive", "L", 0, 1),
         pin("A2", "COIL_R", "passive", "L", 1, 1),
         pin("11", "COM1", "passive", "L", 3, 1),
         pin("12", "N1A", "passive", "R", 0, 1),
         pin("14", "N1B", "passive", "R", 1, 1),
         pin("21", "COM2", "passive", "L", 4, 1),
         pin("22", "N2A", "passive", "R", 2, 1),
         pin("24", "N2B", "passive", "R", 3, 1)]
    return build("G6KU-2F-Y", "K", "Relay_SMD:Relay_DPDT_Omron_G6K-2F-Y",
        "2 Form C single-coil latching relay, 5 V, RF", "G6KU-2F-Y-TR DC5", P)


def g2rl():
    """G2RL-2 12V - Omron 2 Form C power relay, 8 A, THT.

    This part has its own symbol because its footprint uses IEC pin
    numbers (11/12/14/21/22/24/A1/A2), not 1..8 like G6K. If the symbol
    and footprint pin numbers do not agree, the pads get no net. ERC
    does not find this, because the schematic is connected.

    Use it for RF power, not G6K. G6K is a signal relay (1 A / 30 VDC).
    At 100 W into 50 ohm the current is 1.4 A and the peak voltage is
    100 V. G2RL-2 is rated 8 A / 250 VAC.

    Non-latching. Coil: 12 V / 33 mA = 400 mW while energized.
    """
    P = [pin("A1", "COIL+", "passive", "L", 0, 1),
         pin("A2", "COIL-", "passive", "L", 1, 1),
         pin("11", "COM1", "passive", "L", 3, 1),
         pin("12", "NC1", "passive", "R", 0, 1),
         pin("14", "NO1", "passive", "R", 1, 1),
         pin("21", "COM2", "passive", "L", 4, 1),
         pin("22", "NC2", "passive", "R", 2, 1),
         pin("24", "NO2", "passive", "R", 3, 1)]
    return build("G2RL-2-12V", "K", "Relay_THT:Relay_DPDT_Omron_G2RL-2",
        "2 Form C power relay, 12 V coil, 8 A", "G2RL-2 DC12", P)


def g6k():
    """G6K-2F-Y - Omron 2 Form C single-side stable (non-latching) relay.
    Same body and terminal arrangement as G6KU. Only the coil is
    different.

    Use a non-latching relay for T/R switching. A latching relay keeps
    its last position without power. If power or firmware fails, the
    antenna can stay on the PA and the receiver input can get the full
    TX power. A non-latching relay returns to RX when it is released.
    The safe state must come from the hardware, not from software.

    Cost: the coil is energized during TX, 5 V / 28 mA = 140 mW.

    Datasheet en-g6k (K106-E1-11), G6K-2F-Y terminal arrangement, TOP
    VIEW: coil + on terminal 1, coil - on terminal 8; 3 = COM1 with
    2 = NC1, 4 = NO1; 6 = COM2 with 7 = NC2, 5 = NO2 (released state).
    The pin numbers are the footprint pad names (see g6ku()):
    A1 = coil +, A2 = coil -, 11/12/14 = COM1/NC1/NO1,
    21/22/24 = COM2/NC2/NO2."""
    P = [pin("A1", "COIL+", "passive", "L", 0, 1),
         pin("A2", "COIL-", "passive", "L", 1, 1),
         pin("11", "COM1", "passive", "L", 3, 1),
         pin("12", "NC1", "passive", "R", 0, 1),
         pin("14", "NO1", "passive", "R", 1, 1),
         pin("21", "COM2", "passive", "L", 4, 1),
         pin("22", "NC2", "passive", "R", 2, 1),
         pin("24", "NO2", "passive", "R", 3, 1)]
    return build("G6K-2F-Y", "K", "Relay_SMD:Relay_DPDT_Omron_G6K-2F-Y",
        "2 Form C non-latching relay, 5 V, RF", "G6K-2F-Y DC5", P)


def ina240():
    """INA240A1DR - TI current sense amplifier, SOIC-8.
    Datasheet Table 6-1 (SOIC column).

    Common-mode range -4 V to +80 V: it can measure on the high side of
    a 50 V rail. Gain A1 = 20 V/V. It has enhanced PWM rejection; this
    has no effect on a DC measurement."""
    P = [pin("8", "IN+", "input", "L", 0, 1),
         pin("1", "IN-", "input", "L", 1, 1),
         pin("7", "REF1", "input", "L", 3, 1),
         pin("3", "REF2", "input", "L", 4, 1),
         pin("5", "OUT", "output", "R", 0, 1),
         pin("4", "NC", "no_connect", "R", 2, 1),
         pin("6", "V+", "power_in", "T", 0, 1),
         pin("2", "GND", "power_in", "B", 0, 1)]
    return build("INA240A1", "U", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
        "Current sense amplifier, 80 V common mode, gain 20 V/V", "INA240A1DR", P)


def pga103():
    """PGA-103+ - Mini-Circuits monolithic amplifier, SOT-89.
    Datasheet page 2: 1 RF-IN, 2 GROUND, 3 RF-OUT and DC-IN, 4 GND.

    The symbol has no pin 4. This is intentional. The datasheet calls
    the tab "pin 4", but on SOT-89 the centre lead and the tab are one
    metal part. The KiCad SOT-89-3 footprint has three pads (1, 2, 3),
    and pad 2 is the tab. A pin 4 has no pad: ERC gives
    "Pin not connected" and "Input Power pin not driven".

    The supply goes in through the RF output (bias tee): pin 3 is the
    RF output and the DC input. Use an RF choke and a DC blocking
    capacitor. Maximum DC on pin 3: 6 V."""
    P = [pin("1", "RF_IN", "passive", "L", 0, 1),
         pin("3", "RF_OUT_DC_IN", "passive", "R", 0, 1),
         pin("2", "GND", "power_in", "B", 0, 1)]
    return build("PGA-103", "U", "Package_TO_SOT_SMD:SOT-89-3",
        "Monolithic amplifier, 0.05-4 GHz, +22 dB", "PGA-103+", P)


def ad8318():
    """AD8318 - ADI logarithmic detector, LFCSP-16. Rev. E, Table 3.

    Do not enter a pinout from memory. Mark a pinout that is not
    verified against the datasheet as NOT VERIFIED.

    Pinout:
      1,2,11,12  CMIP   input-side ground
      3,4        VPSI   input-side supply, 4.5-5.5 V
      5          CLPF   loop filter
      6          VOUT   measurement/control output
      7          VSET   connect to VOUT in measurement mode
      8          CMOP   output-side ground
      9          VPSO   output-side supply (must be equal to VPSI)
      10         TADJ   temperature compensation
      13         TEMP   temperature sensor output
      14         INHI   RF input, -60 to 0 dBm, AC coupled
      15         INLO   RF common, AC coupled
      16         ENBL   the part operates when ENBL connects to VPSI
      EPAD              internally connected to CMIP; solder to ground"""
    P = [pin("14", "INHI", "input", "L", 0, 1),
         pin("15", "INLO", "input", "L", 1, 1),
         pin("5", "CLPF", "passive", "L", 3, 1),
         pin("7", "VSET", "input", "L", 4, 1),
         pin("16", "ENBL", "input", "L", 5, 1),
         pin("6", "VOUT", "output", "R", 0, 1),
         pin("13", "TEMP", "output", "R", 1, 1),
         pin("10", "TADJ", "input", "R", 3, 1),
         pin("3", "VPSI", "power_in", "T", 0, 1),
         pin("4", "VPSI2", "power_in", "T", 1, 1),
         pin("9", "VPSO", "power_in", "T", 2, 1),
         pin("1", "CMIP", "power_in", "B", 0, 1),
         pin("2", "CMIP2", "power_in", "B", 1, 1),
         pin("11", "CMIP3", "power_in", "B", 2, 1),
         pin("12", "CMIP4", "power_in", "B", 3, 1),
         pin("8", "CMOP", "power_in", "B", 4, 1),
         pin("17", "EPAD", "power_in", "B", 5, 1)]
    return build("AD8318", "U",
        "Package_DFN_QFN:NXP_VQFN-16-1EP_4x4mm_P0.65mm_EP2.1x2.1mm",
        "Logarithmic detector, 1 MHz-8 GHz, 70 dB range",
        "AD8318ACPZ-REEL7", P)


def lvc1t45():
    """SN74LVC1T45 - 1-bit dual-supply level translator with direction
    control, SOT-23-6. TI SCES515N (June 2024), Table 4-1.

    Pinout from the datasheet PDF, not from memory:

        1 VCCA   SYSTEM-1 supply (1.65-5.5 V)
        2 GND
        3 A      I/O referenced to VCCA
        4 B      I/O referenced to VCCB
        5 DIR    LOW = B to A (the VCCA side is driven)
        6 VCCB   SYSTEM-2 supply (1.65-5.5 V)

    DIR is referenced to VCCA. Thus the rail that drives DIR must be
    the A rail. With a pull-up on DIR, the power-up direction is
    A to B, so the A-side bus is never driven unless the controller
    sets DIR LOW.
    """
    P = [pin("1", "VCCA", "power_in", "T", 0, 1),
         pin("6", "VCCB", "power_in", "T", 1, 1),
         pin("3", "A", "bidirectional", "L", 0, 1),
         pin("5", "DIR", "input", "L", 1, 1),
         pin("4", "B", "bidirectional", "R", 0, 1),
         pin("2", "GND", "power_in", "B", 0, 1)]
    return build("SN74LVC1T45", "U", "Package_TO_SOT_SMD:SOT-23-6",
        "1-bit dual-supply level translator with direction control, 1.65-5.5 V",
        "SN74LVC1T45DBVR", P)


def shunt4t():
    """4-terminal (Kelvin) current sense resistor, 2512, Vishay WSK
    footprint.

    With a 2-terminal shunt, the sense amplifier reads the voltage
    gradient of the ground pour. Spreading resistance in 1 oz copper
    from the pad edge to radius r: (0.5 mOhm/square / pi) x ln(r/r0).
    This is 0.19 mOhm at 5 mm and 0.41 mOhm at 20 mm. At 1.67 A this
    gives 0.3-0.7 mV, which is 2-4 % of a 16.7 mV signal. The error is
    different for each channel. In a 4-terminal part the sense
    terminals connect to the resistor element internally, so the pour
    gradient has no effect.

    Pad arrangement (KiCad R_Shunt_Vishay_WSK2512_6332Metric_T1.19mm,
    from the footprint file):
        1  large, x=-2.985  CURRENT terminal A
        2  small, x=-3.43   SENSE terminal A
        3  small, x=+3.43   SENSE terminal B
        4  large, x=+2.985  CURRENT terminal B

    Netlist trap: pads 1 and 2 (and 3 and 4) connect inside the part,
    but they are different nets in the netlist. A connectivity check
    sees the sense net as open. Such a check needs an exception for
    this part.
    """
    P = [pin("1", "I_A", "passive", "L", 0, 1),
         pin("2", "S_A", "passive", "L", 1, 1),
         pin("4", "I_B", "passive", "R", 0, 1),
         pin("3", "S_B", "passive", "R", 1, 1)]
    return build("R_SHUNT_4T", "RS",
        "Resistor_SMD:R_Shunt_Vishay_WSK2512_6332Metric_T1.19mm",
        "4-terminal Kelvin current sense resistor, 2512", "WSK2512", P)


# ADP150 - datasheet Rev. E, page 6, Table 5. 5-lead TSOT
def adp150():
    P = [pin("1","VIN","power_in","L",0,1),
         pin("3","EN","input","L",1,1),
         pin("5","VOUT","power_out","R",0,1),
         pin("4","NC","no_connect","R",1,1),
         pin("2","GND","power_in","B",0,1)]
    return build("ADP150","U","Package_TO_SOT_SMD:TSOT-23-5",
        "150mA ultralow noise LDO, TSOT-5","ADP150AUJZ",P)


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    # The ECP5 symbol is the only block that is not generated here
    # (see ATTRIBUTION.md). Keep it and write all other symbols again
    # on each run. The generator must be idempotent: if it appends,
    # the second run duplicates all symbols and KiCad ignores the
    # second copy without an error.
    path = os.path.join(here, "xqsdr.kicad_sym")
    keep = ""
    if os.path.exists(path):
        s = open(path, encoding="utf-8").read()
        i = s.find('  (symbol "ECP5-BGA256"')
        if i >= 0:
            depth, j = 0, i
            while j < len(s):
                if s[j] == "(":
                    depth += 1
                elif s[j] == ")":
                    depth -= 1
                    if depth == 0:
                        j += 1
                        break
                j += 1
            keep = s[i:j] + "\n"
    gens = [ad9251, ad9767, rtl8211f, pe4312, adp150, ablno, adt1_1wt, xfmr_ct,
            hr911130a, w9825g6kh, adclk846, g6ku, g6k, g2rl, ina240, pga103, ad8318,
            lvc1t45, shunt4t]
    # Each sym_*.py module holds one part family and has
    # SYMBOLS = [callable, ...]. This script imports all of them, so one
    # entry point generates the full library.
    import glob, importlib.util, sys
    sys.path.insert(0, here)
    for mp in sorted(glob.glob(os.path.join(here, "sym_*.py"))):
        spec = importlib.util.spec_from_file_location(os.path.basename(mp)[:-3], mp)
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        gens += list(mod.SYMBOLS)
    body = "\n".join(g() for g in gens)
    open(path, "w", encoding="utf-8").write(
        "(kicad_symbol_lib (version 20220914) (generator kicad_symbol_editor)\n"
        + keep + body + "\n)\n")
    print(f"{len(gens) + (1 if keep else 0)} symbols generated")
