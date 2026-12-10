# SPDX-License-Identifier: CERN-OHL-S-2.0
"""
RF part symbols for the xqsdr library: LO synthesizer, mixer, RF switches
and MMIC amplifiers.

gen_symbols.py imports this module and adds SYMBOLS to xqsdr.kicad_sym.
Run "python3 sym_rf.py" to do the self-check. The self-check compares the
pin numbers of each symbol with the pad numbers of its footprint file.

Rules for this file:
- Each pin number and name comes from the data sheet pin table. The data
  sheet revision and page are in the comment above each symbol.
- The exposed pad is a GND pin. Its number is the pad number that the
  footprint uses (not "EP", not "0").
- RF and analog pins are "passive". This prevents false ERC errors on
  bias-tee and matching networks.
- The ELECTRICAL FACTS block above each symbol lists what the schematic
  must include. Do not remove these blocks.
"""
import os
import re

from gen_symbols import pin, build

HERE = os.path.dirname(os.path.abspath(__file__))
KICAD_FP = "/usr/share/kicad/footprints"


# ====================================================================
# MAX2871 - 23.5 MHz to 6000 MHz fractional/integer-N synthesizer/VCO
# Source: Maxim MAX2871 data sheet rev 4 (6/20), pages 11-12 "Pin
# Description", page 11 "Pin Configuration" (TQFN top view), page 26
# "Typical Application Circuit".
# Package: 32 TQFN-EP 5 mm x 5 mm, code T3255+5, outline 21-0140, land
# pattern 90-0013. Outline 21-0140 rev AM page 3: T3255+5 EP D2 = E2 =
# 3.00/3.10/3.20 mm (same as T3255-3). The KiCad footprint below is drawn
# from 21-0140 (T3255-3), EP 3.1 mm, EP pad number 33.
#
# ELECTRICAL FACTS (for the schematic):
# - Supply: all VCC_ pins 3.0 V to 3.6 V (3.3 V typ). Abs max VCC_ to
#   GND_ is -0.3 V to +3.9 V. Supply current 165 mA typ, 200 mA max with
#   both outputs on at maximum power.
# - The data sheet recommends three separate LDO rails: VCC_RF, VCC_DIG,
#   VCC_PLL. In the application circuit VCC_VCO (17) is on VCC_RF,
#   VCC_CP (6) is on VCC_PLL, VCC_SD (32) is on VCC_DIG.
# - Put one decoupling capacitor at each VCC_ pin, as near the pin as
#   possible. Use star routing from one large central capacitor. Use one
#   ground via per capacitor. Do not share capacitor ground vias.
# - GND_CP, GND_PLL, GND_RF, GND_VCO, GND_TUNE, GND_DIG, GND_SD: connect
#   each pin to the ground plane with its own via. Do NOT connect these
#   pins to the exposed pad on the top layer. EP (33) goes to board ground.
# - NOISE_FILT (19), BIAS_FILT (23), REG (24): 1 uF to ground each.
# - RSET (22): resistor to ground, 2.7 kOhm to 10 kOhm.
#   ICP = 1.63 / RSET x (1 + CP[3:0]). With 5.1 kOhm: 0.32 mA to 5.12 mA.
# - Loop filter (third order, application circuit page 26): CP_OUT (7) has
#   C1 to ground, and C2 in series with R2A then R2B to ground. SW (5)
#   connects to the R2A/R2B node for fast-lock (no connect if fast-lock
#   is not used; then R2A + R2B is one resistor). R3 from CP_OUT to
#   TUNE (20). C3 from TUNE to ground. EV kit values for fPFD 25 MHz,
#   40 kHz loop bandwidth, CP = 15: C2 0.1 uF, R2A + R2B 120 Ohm,
#   C1 0.012 uF, R3 250 Ohm, C3 820 pF. Calculate the values again for
#   the real fPFD and ICP (for example with ADIsimPLL). TUNE range is
#   0.5 V to VCC - 0.5 V.
# - REF_IN (29): high impedance, bias VCC_DIG/2. AC-couple. 10 MHz to
#   210 MHz, 0.7 Vpp to VCC. Max fPFD is 140 MHz (integer-N) and 125 MHz
#   (fractional-N). A 160 MHz reference needs R >= 2 (or RDIV2).
# - RF outputs RFOUTA+/-, RFOUTB+/- are open collector. Each pin needs a
#   pull-up to VCC_RF: 50 Ohm (differential use) or an RF choke (single
#   ended; the data sheet test uses 27 nH). Each used output pin needs a
#   DC blocking capacitor. If one pin of a pair is used single ended, load
#   the other pin in the same way (pull-up + 50 Ohm). If a whole pair is
#   not used, connect both pins directly to VCC_RF (pin 16).
# - Logic inputs CLK, DATA, LE, CE, RFOUT_EN: VIL 0.4 V, VIH 1.5 V. Abs max
#   -0.3 V to VCC_ + 0.3 V. Do not drive them before VCC is present.
# - Logic outputs LD, MUX: VOH = VCC - 0.4 V (about 3.3 V). A 1.8 V FPGA
#   bank must not receive them directly. In analog lock-detect mode LD is
#   open drain and needs a 10 kOhm pull-up.
# - Power-up: program all registers two times with 20 ms or more between
#   the two writes (data sheet page 13).
# ====================================================================
MAX2871_FP = "Package_DFN_QFN:TQFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm"


def _max2871_pins():
    P = []
    left = [("29", "REF_IN", "input"),
            ("1", "CLK", "input"), ("2", "DATA", "input"),
            ("3", "LE", "input"), ("4", "CE", "input"),
            ("26", "RFOUT_EN", "input"),
            ("30", "MUX", "bidirectional"), ("25", "LD", "output")]
    for i, (n, nm, t) in enumerate(left):
        P.append(pin(n, nm, t, "L", i, 1))
    right = [("12", "RFOUTA_P"), ("13", "RFOUTA_N"),
             ("14", "RFOUTB_P"), ("15", "RFOUTB_N"),
             ("7", "CP_OUT"), ("5", "SW"), ("20", "TUNE"),
             ("22", "RSET"), ("24", "REG"), ("23", "BIAS_FILT"),
             ("19", "NOISE_FILT")]
    for i, (n, nm) in enumerate(right):
        P.append(pin(n, nm, "passive", "R", i, 1))
    top = [("6", "VCC_CP"), ("10", "VCC_PLL"), ("16", "VCC_RF"),
           ("17", "VCC_VCO"), ("28", "VCC_DIG"), ("32", "VCC_SD")]
    for i, (n, nm) in enumerate(top):
        P.append(pin(n, nm, "power_in", "T", i, 1))
    bot = [("8", "GND_CP"), ("9", "GND_PLL"), ("11", "GND_RF"),
           ("18", "GND_VCO"), ("21", "GND_TUNE"), ("27", "GND_DIG"),
           ("31", "GND_SD"), ("33", "GND")]          # 33 = exposed pad
    for i, (n, nm) in enumerate(bot):
        P.append(pin(n, nm, "power_in", "B", i, 1))
    return P


def max2871():
    return build("MAX2871", "U", MAX2871_FP,
                 "PLL synthesizer with VCO 23.5-6000 MHz, TQFN-32 5x5",
                 "MAX2871ETJ+T", _max2871_pins())


# ====================================================================
# LTC5510 - 1 MHz to 6 GHz wideband active mixer
# Source: Linear Technology LTC5510 data sheet rev A (5510fa, 06/15),
# page 2 "Pin Configuration", page 14 "Pin Functions", pages 15-16 test
# circuits (Figure 1 DC1983A, Figure 2 DC1984A), pages 17-23
# "Applications Information", page 28 package UF16 (LTC DWG 05-08-1692).
# Package: 16-lead 4 mm x 4 mm QFN, pitch 0.65 mm, EP 2.15 mm = pin 17.
# Recommended land: pads 0.30 x 0.72 mm, outer 4.35 mm, EP 2.15 mm.
# KiCad QFN-16-1EP_4x4mm_P0.65mm_EP2.15x2.15mm is drawn from the same
# LTC UF16 drawing (LTC4001 source); pads 0.30 x 1.075 mm, EP 2.15 mm.
#
# ELECTRICAL FACTS (for the schematic):
# - Supply: VCC1 (6) and VCC2 (7) together. 5 V mode 4.5 V to 5.3 V,
#   3.3 V mode 3.1 V to 3.5 V (auto detect). Abs max 6.0 V on VCC1, VCC2,
#   OUT+, OUT-. Total current about 105 mA: 41 mA in VCC1/VCC2, 32 mA in
#   each OUT pin. Decouple VCC1/VCC2 with 10 nF near the pins, plus 1 uF.
# - Supply ramp time must be more than 1 ms and less than 20 V/ms.
# - EN (5): high > 1.8 V, low < 0.5 V. Abs max -0.3 V to VCC + 0.3 V.
#   NEVER apply a voltage to EN before VCC is present: this can damage the
#   IC. If the 5 V rail can be off while the FPGA bank is on, EN needs a
#   circuit that cannot be high without VCC (for example EN from VCC
#   through 10 kOhm with an FPGA-driven pull-down transistor, or the
#   data sheet Figure 17 network). If EN control is not necessary, connect
#   EN to VCC through 1 kOhm.
# - IN+ (2), IN- (3): internal bias 1.6 V. DC blocking capacitors are
#   necessary (0.1 uF in the test circuit). Abs max -0.3 V to 2.4 V,
#   +15 dBm. Single-ended drive: connect the unused pin to RF ground
#   through a capacitor (lower performance). Test circuit uses a 1:1
#   transformer (TC1-1-13M+) and C3 0.5 pF to 0.9 pF across IN+/IN-.
# - LGND (4): DC return of the input amplifier, about 64 mA. Connect to
#   ground directly (0 Ohm in the test circuit). An inductor can be used
#   at low input frequency for better IP2; it must carry 64 mA.
# - LO+ (15), LO- (14): internal bias 1.7 V, 50 Ohm per pin. DC blocking
#   capacitors are necessary (0.1 uF). Single-ended LO: connect the unused
#   pin to RF ground through a capacitor. LO power -6 dBm to +6 dBm,
#   0 dBm typ. Abs max +10 dBm, 0 V to 3 V DC, 1.5 V differential DC.
# - OUT+ (11), OUT- (10): open collector, 245 Ohm differential. Each pin
#   gets VCC through a matching inductor or a transformer centre tap.
#   Low-frequency output (DC1984A, 44 MHz IF): T2 TC4-1W-7ALN+ 4:1 with
#   VCC on the centre tap, L4/L5 0 Ohm, C9/C10 DC blocks, C8 10 nF on the
#   centre tap. 456 MHz output: T2 TC4-19LN+, L4/L5 15 nH. 1575 MHz
#   output (DC1983A): L1/L2 6.8 nH to VCC, C9 6.8 pF, balun
#   BD1222J50200AHF.
# - IADJ (8): leave open, or resistor to ground to lower the mixer core
#   current. Table 7: 5 V, fOUT < 1200 MHz: open; 5 V, fOUT > 1200 MHz:
#   4.75 kOhm; 3.3 V: 1 kOhm (< 1200 MHz) or 1.8 kOhm (> 1200 MHz).
#   Abs max -0.3 V to 2.7 V.
# - TEMP (1): diode anode through 30 Ohm. Leave open or use as a test
#   point. Abs max 10 mA.
# - TP (16): production test pin. Connect to GND.
# - GND 9, 12, 13 and EP 17: ground. Eval board uses 4 x 4 vias in EP.
# ====================================================================
LTC5510_FP = "Package_DFN_QFN:QFN-16-1EP_4x4mm_P0.65mm_EP2.15x2.15mm"


def _ltc5510_pins():
    P = []
    left = [("2", "IN+"), ("3", "IN-"), ("15", "LO+"), ("14", "LO-")]
    for i, (n, nm) in enumerate(left):
        P.append(pin(n, nm, "passive", "L", i, 1))
    P.append(pin("5", "EN", "input", "L", 5, 1))
    P.append(pin("1", "TEMP", "passive", "L", 6, 1))
    right = [("11", "OUT+"), ("10", "OUT-"), ("8", "IADJ")]
    for i, (n, nm) in enumerate(right):
        P.append(pin(n, nm, "passive", "R", i, 1))
    for i, n in enumerate(["6", "7"]):
        P.append(pin(n, f"VCC{i + 1}", "power_in", "T", i, 1))
    P.append(pin("4", "LGND", "passive", "B", 0, 1))
    P.append(pin("16", "TP", "passive", "B", 1, 1))
    for i, n in enumerate(["9", "12", "13", "17"]):     # 17 = exposed pad
        P.append(pin(n, "GND", "power_in", "B", i + 2, 1))
    return P


def ltc5510():
    return build("LTC5510", "U", LTC5510_FP,
                 "active mixer 1-6000 MHz, QFN-16 4x4 P0.65",
                 "LTC5510IUF#TRPBF", _ltc5510_pins())


# ====================================================================
# SKY13418-485LF - 0.1 GHz to 6.0 GHz SP8T switch
# Source: Skyworks data sheet 201712F (August 9, 2019), page 1 Table 1
# (signal descriptions), Figure 2 (pinout, top view), page 6 Table 4
# (control logic), page 9 Figure 3 (evaluation board), page 11 Figure 5
# (PCB layout footprint), page 12 Figure 7 (package dimensions).
# Package: 14-pin 2 x 2 x 0.55 mm QFN. Side pitch 0.45 mm (4 pins),
# top/bottom pitch 0.40 mm (3 pins), EP 1.0 mm. KiCad has no such
# footprint: xqsdr:Skyworks_QFN-14-1EP_2x2mm_P0.45mm_EP1x1mm, EP = pad 15.
#
# ELECTRICAL FACTS (for the schematic):
# - VDD (4): 2.5 V to 4.8 V (3.0 V typ), 40 uA. Abs max 2.5 V to 5.0 V.
# - V1 (7), V2 (6), V3 (5): VCTL_H 1.35 V to 2.70 V, VCTL_L 0 V to 0.3 V.
#   ABS MAX +3.0 V. A 3.3 V logic output destroys the part. Drive from a
#   1.8 V bank.
# - Start-up order: VDD first, then V1-V3, then RF. Turn off in reverse
#   order. A 1.8 V bank that is on before VDD breaks this rule.
# - Truth table (V1 V2 V3): 000 RF1, 001 RF2, 010 RF3, 011 RF4, 100 RF5,
#   101 RF6, 110 RF7, 111 RF8. Logic "1" = 1.8 V.
# - Internal negative voltage generator. No DC blocking capacitors on RF
#   pins if no DC is applied externally; the RF pins must have 0 V DC.
# - No external parts are necessary. Decoupling capacitors on VDD and the
#   control lines are optional (recommendation: 100 pF at VDD).
# - N/C (8): no connection. EP (15): ground.
# ====================================================================
SKY13418_FP = "xqsdr:Skyworks_QFN-14-1EP_2x2mm_P0.45mm_EP1x1mm"


def _sky13418_pins():
    P = [pin("13", "ANT", "passive", "L", 0, 1),
         pin("7", "V1", "input", "L", 2, 1),
         pin("6", "V2", "input", "L", 3, 1),
         pin("5", "V3", "input", "L", 4, 1)]
    rf = [("3", "RF1"), ("9", "RF2"), ("2", "RF3"), ("10", "RF4"),
          ("1", "RF5"), ("11", "RF6"), ("14", "RF7"), ("12", "RF8")]
    for i, (n, nm) in enumerate(rf):
        P.append(pin(n, nm, "passive", "R", i, 1))
    P.append(pin("8", "NC", "no_connect", "L", 5, 1))
    P.append(pin("4", "VDD", "power_in", "T", 0, 1))
    P.append(pin("15", "GND", "power_in", "B", 0, 1))   # exposed pad
    return P


def sky13418():
    return build("SKY13418", "U", SKY13418_FP,
                 "SP8T RF switch 0.1-6 GHz, control 1.8 V (abs max 3.0 V)",
                 "SKY13418-485LF", _sky13418_pins())


# ====================================================================
# PE42420 - UltraCMOS SPDT RF switch, 20 MHz to 6000 MHz, absorptive
# Source: pSemi PE42420 data sheet DOC-89737-6.02 (07/2026), page 2
# Table 1, page 3 Table 2, page 7 Table 6 (truth table), page 12
# Figure 18 (evaluation board), page 13 Table 7 and Figure 19 (pin
# configuration, top view), page 14 Figure 20 (package and recommended
# land pattern). Order code PE42420F-Z (the only code in this revision).
# Package: 20-lead 4 x 4 x 0.94 mm LGA (not QFN). KiCad has no 4x4 LGA-20
# with EP: xqsdr:pSemi_LGA-20-1EP_4x4mm_P0.5mm_EP2.05x2.05mm, EP = pad 21.
#
# ELECTRICAL FACTS (for the schematic):
# - VDD (20): 2.7 V to 5.5 V, 120 uA typ. Abs max -0.3 V to 5.5 V.
#   Eval board: 0.1 uF and 22 pF at VDD.
# - CTRL1 (17), CTRL2 (16): VIH 1.17 V to 3.6 V, VIL -0.3 V to 0.6 V.
#   ABS MAX 3.6 V. 1.8 V or 3.3 V logic is correct.
# - Truth table: CTRL1=H CTRL2=L -> RFC-RF1 on. CTRL1=L CTRL2=H -> RFC-RF2
#   on. Both low -> both paths off. Both high -> not supported (firmware
#   must never set it).
# - Eval board control lines: 0 Ohm series, 22 pF to ground, 1 MOhm
#   pull-up to VDD. Do NOT copy the pull-up to VDD if VDD > 3.6 V.
# - RF pins 3, 8, 13 must be at 0 V DC. Then no DC blocking capacitors
#   are necessary. Put DC blocks where a neighbour has DC (LNA bias).
# - Internal negative voltage generator at about 11 MHz. Spurs in the
#   20 MHz to 100 MHz band at -110 dBm or lower (data sheet page 7).
# - Max operating power RFC-RFx +25 dBm, into terminated port +20 dBm
#   (at +125 C, 10 dB PAR).
# - All GND pins and EP to ground. MSL3: bake before reflow if the bag is
#   open for too long.
# ====================================================================
PE42420_FP = "xqsdr:pSemi_LGA-20-1EP_4x4mm_P0.5mm_EP2.05x2.05mm"


def _pe42420_pins():
    P = [pin("8", "RFC", "passive", "L", 0, 1),
         pin("17", "CTRL1", "input", "L", 2, 1),
         pin("16", "CTRL2", "input", "L", 3, 1),
         pin("3", "RF1", "passive", "R", 0, 1),
         pin("13", "RF2", "passive", "R", 1, 1),
         pin("20", "VDD", "power_in", "T", 0, 1)]
    # 15 GND pins: split over three sides to keep the body small.
    for i, n in enumerate(["18", "19"]):
        P.append(pin(n, "GND", "power_in", "L", 5 + i, 1))
    for i, n in enumerate(["11", "12", "14", "15"]):
        P.append(pin(n, "GND", "power_in", "R", 3 + i, 1))
    for i, n in enumerate(["1", "2", "4", "5", "6", "7", "9", "10", "21"]):
        P.append(pin(n, "GND", "power_in", "B", i, 1))   # 21 = exposed pad
    return P


def pe42420():
    return build("PE42420", "U", PE42420_FP,
                 "SPDT absorptive RF switch 20-6000 MHz, LGA-20 4x4",
                 "PE42420F-Z", _pe42420_pins())


# ====================================================================
# PE42482 - UltraCMOS SP8T RF switch, 10 MHz to 8 GHz, absorptive
# Source: pSemi PE42482 data sheet DOC-75785-5 (09/2026), page 3 Table 1,
# Table 2, Table 5 (truth table), page 18 Figure 22 and Table 8
# (evaluation board), page 19 Table 9 and Figure 23 (pin configuration,
# top view), page 20 Figure 24 (package, recommended land pattern).
# Checked against DOC-75785-3 (03/2017): same pin table and package.
# Order code: DOC-75785-3 lists PE42482A-X (500/reel); DOC-75785-5 lists
# only PE42482 (3000/reel). JLC C5121458 is PE42482A-X.
# Package: 24-lead 4 x 4 x 0.85 mm QFN, pitch 0.5 mm, EP 2.70 mm.
# Recommended land: pads 0.30 x 0.60 mm, outer 4.40 mm, EP 2.75 mm.
# KiCad QFN-24-1EP_4x4mm_P0.5mm_EP2.75x2.75mm: EP 2.75 mm = pad 25.
#
# ELECTRICAL FACTS (for the schematic):
# - VDD (8): 2.3 V to 5.5 V (3.3 V typ), 120 uA. Abs max 5.5 V.
#   Eval board: 0.1 uF and 100 pF at VDD.
# - V1-V4 (9-12), LS (1): VIH 1.17 V to 3.6 V, VIL -0.3 V to 0.6 V.
#   ABS MAX 3.6 V. 3.3 V logic is correct if VDD is present.
# - LS has an internal 1 MOhm pull-up (open = 1). Connect LS to GND for
#   the direct table (LS = 0). A good RF ground on LS improves insertion
#   loss and isolation (data sheet note under Table 3).
# - Truth table, LS = 0, V4 = 0, bits written as (V1 V2 V3), V1 = MSB:
#   000 RF1, 001 RF2, 010 RF3, 011 RF4, 100 RF5, 101 RF6, 110 RF7,
#   111 RF8. Example: only V3 high -> RF2; only V1 high -> RF5. This is
#   the same order as SKY13418 (V1 V2 V3). LS = 1 inverts V1-V3.
#   V4 = 1 with V1 = V2 = V3 = 0: all ports off and terminated
#   (data sheet Table 5).
# - RF pins 2, 4, 6, 13, 15, 17, 19, 22, 24 must be at 0 V DC. Then no DC
#   blocking capacitors are necessary.
# - Internal negative voltage generator: spur fundamental at about 5 MHz,
#   -162 dBm/Hz typ.
# - NC (20): connect to GND or leave open.
# ====================================================================
PE42482_FP = "Package_DFN_QFN:QFN-24-1EP_4x4mm_P0.5mm_EP2.75x2.75mm"


def _pe42482_pins():
    P = [pin("22", "RFC", "passive", "L", 0, 1),
         pin("1", "LS", "input", "L", 2, 1)]
    for i, n in enumerate(["9", "10", "11", "12"]):
        P.append(pin(n, f"V{i + 1}", "input", "L", 3 + i, 1))
    P.append(pin("20", "NC", "no_connect", "L", 8, 1))
    rf = [("24", "RF1"), ("2", "RF2"), ("4", "RF3"), ("6", "RF4"),
          ("13", "RF5"), ("15", "RF6"), ("17", "RF7"), ("19", "RF8")]
    for i, (n, nm) in enumerate(rf):
        P.append(pin(n, nm, "passive", "R", i, 1))
    P.append(pin("8", "VDD", "power_in", "T", 0, 1))
    for i, n in enumerate(["3", "5", "7", "14", "16", "18", "21", "23", "25"]):
        P.append(pin(n, "GND", "power_in", "B", i, 1))   # 25 = exposed pad
    return P


def pe42482():
    return build("PE42482", "U", PE42482_FP,
                 "SP8T absorptive RF switch 10 MHz-8 GHz, QFN-24 4x4",
                 "PE42482A-X", _pe42482_pins())


# ====================================================================
# PHA-13LN+ - Mini-Circuits low-noise E-PHEMT MMIC, 1 MHz to 1 GHz
# Source: PHA-13LN+ data sheet REV. A, ECO-010399 (240722), page 3 "pin
# description", page 4 "Characterization test / recommended application
# circuit" (TB-969-13LN+), page 5 (case DF782, layout PL-523).
# Case DF782 (Mini-Circuits case style sheet 98-DF rev G): SOT-89. Pins:
# 1 RF-IN, 2 GND, 3 RF-OUT and DC-IN, 4 GND (tab). Pin 4 is the tab and
# is the same metal as pin 2. KiCad SOT-89-3 has pads 1, 2, 3; pad 2 is
# the centre lead plus the tab. So the symbol has no pin 4 (same rule as
# PGA-103 in gen_symbols.py). Some catalogues call this case "SOT-89-4".
# Pin 1 is the left lead when the tab points up (top view, PL-313 and
# PL-523); KiCad SOT-89-3 pad 1 is at the same place.
#
# ELECTRICAL FACTS (for the schematic):
# - Bias: Vd = +5.0 V at pin 3 (also +3 V characterized). Id = 139 mA typ,
#   162 mA max at 5 V. There is NO series bias resistor in the
#   recommended circuit: Vdd feeds pin 3 through L1 only.
# - Abs max: DC on pin 3 +10 V. Input power +8 dBm continuous
#   (10 MHz to 1000 MHz), +6 dBm continuous (1 MHz to 10 MHz).
#   Dissipation 3.3 W. Thermal resistance 23.3 C/W.
# - Recommended application circuit (5 V, TB-969-13LN+):
#   L1 15 uH 1210 (Murata LQH32DN150K53L) from Vdd to pin 3 (RF choke).
#     Its DCR lowers Vd; its rated current must be more than 162 mA.
#   C5 1000 pF 0402 + C6 10 uF 0805: Vdd decoupling at L1.
#   C4 2.2 uF 0603: output DC block. C2 2.2 uF 0603: input DC block.
#   R1 1500 Ohm 0402 in series with C3 0.1 uF 0402: feedback from pin 3
#     to pin 1. This network is part of the characterized circuit.
#   L2 5.1 nH 0603 (Coilcraft 0603CS-5N1XJL) series and C1 1.5 pF 0402
#     shunt at the input: input match.
# - Both RF pins need DC blocking capacitors.
# - Ground vias under the tab per PL-523 (ground pad full of 0.25 mm
#   vias). KiCad pad 2 has no vias: add them in the layout.
# ====================================================================
PHA_FP = "Package_TO_SOT_SMD:SOT-89-3"


def _pha_pins():
    return [pin("1", "RF_IN", "passive", "L", 0, 1),
            pin("3", "RF_OUT_DC_IN", "passive", "R", 0, 1),
            pin("2", "GND", "power_in", "B", 0, 1)]


def pha13ln():
    return build("PHA-13LN", "U", PHA_FP,
                 "low noise MMIC amplifier 1-1000 MHz, +22 dB, 5 V 139 mA",
                 "PHA-13LN+", _pha_pins())


# ====================================================================
# PHA-1+ - Mini-Circuits E-PHEMT MMIC, 50 MHz to 6 GHz
# Source: PHA-1+ data sheet REV. F, ECO-010314, page 3 "pin description"
# and "absolute maximum ratings", page 4 "Recommended application
# circuit" (Fig. 2), page 5 (case DF782, layout PL-313, eval TB-545-1+).
# Case DF782: same pins and same footprint rule as PHA-13LN+ above.
#
# ELECTRICAL FACTS (for the schematic):
# - Bias: Vd = 4.8 V to 5.2 V at pin 3 (5.0 V typ). Id = 110 mA min,
#   146 mA typ, 180 mA max at 5 V. No series bias resistor in the
#   recommended circuit: Vcc feeds pin 3 through an RF choke (RFC), with
#   a bypass capacitor at Vcc. The data sheet gives no RFC value; the
#   characterization uses an external bias-tee (ZX85-12G-S+). Choose an
#   RFC that has high impedance from the lowest TX frequency to 6 GHz and
#   is rated for 200 mA or more.
# - Abs max: DC on pin 3 +6 V. Operating current at 5 V 210 mA.
#   Dissipation 1 W. Input power +24 dBm. Thermal resistance 60 C/W.
#   5 V x 146 mA = 0.73 W: the tab needs many ground vias (PL-313: 7 vias
#   of 0.5 mm in the ground pad).
# - Pin 1: external DC blocking capacitor is necessary. Pin 3: DC is
#   present, a DC blocking capacitor is necessary.
# ====================================================================
def pha1():
    return build("PHA-1", "U", PHA_FP,
                 "MMIC amplifier 50-6000 MHz, +13.5 dB, P1dB +22 dBm, 5 V 146 mA",
                 "PHA-1+", _pha_pins())


# ====================================================================
# Not created here, verified only:
# PE4312 (gen_symbols.py pe4312()) against pSemi PE4312 data sheet
# DOC-81482-5 (10/2026) page 15 Table 10 and Figure 25, page 16 Figure 26.
# The only order code in this revision is PE4312C-Z (JLC C500480).
# Pin numbers and names agree with the symbol. The KiCad footprint
# TQFN-20-1EP_4x4mm_P0.5mm_EP2.1x2.1mm is usable: data sheet EP 2.15 mm
# (land 2.20 mm), pads 0.28 x 0.75 mm. Schematic facts from DOC-81482-5:
# - Put a 10 kOhm resistor in series, near the pin, on pin 1 (C16) and on
#   pin 3 (Data), to prevent resonance (Table 10 note 1).
# - Pins 1, 7, 20 have an internal 200 kOhm pull-down. Pin 5 (LE) has an
#   internal 2 MOhm pull-up.
# - Pin 12 (VSS_EXT) to GND: the internal negative generator is on.
# - RF pins 2 and 14 must be at 0 V DC; then no DC blocks are necessary.
# - Serial mode (P/S = 1): the power-up attenuation is the state of the
#   six parallel pins C0.5-C16. Tie them to a defined level.
# - VDD 2.3 V to 5.5 V. Control abs max 3.6 V, VIH 1.17 V, VIL 0.6 V.
# ====================================================================

SYMBOLS = [max2871, ltc5510, sky13418, pe42420, pe42482, pha13ln, pha1]


# --------------------------------------------------------------------
# Self-check
# --------------------------------------------------------------------
_CHECK = [
    # (name, footprint, pin list function, expected pin count)
    ("MAX2871", MAX2871_FP, _max2871_pins, 33),
    ("LTC5510", LTC5510_FP, _ltc5510_pins, 17),
    ("SKY13418", SKY13418_FP, _sky13418_pins, 15),
    ("PE42420", PE42420_FP, _pe42420_pins, 21),
    ("PE42482", PE42482_FP, _pe42482_pins, 25),
    ("PHA-13LN", PHA_FP, _pha_pins, 3),
    ("PHA-1", PHA_FP, _pha_pins, 3),
]


def _fp_path(fp):
    lib, name = fp.split(":")
    if lib == "xqsdr":
        return os.path.join(HERE, "xqsdr.pretty", name + ".kicad_mod")
    return os.path.join(KICAD_FP, lib + ".pretty", name + ".kicad_mod")


def _fp_pads(fp):
    text = open(_fp_path(fp), encoding="utf-8").read()
    return {p for p in re.findall(r'\(pad "([^"]*)"', text) if p != ""}


def self_check():
    errors = 0
    for name, fp, fn, count in _CHECK:
        pins = fn()
        nums = [p[6] for p in pins]
        msg = []
        if len(nums) != count:
            msg.append(f"pin count {len(nums)} != {count}")
        if len(set(nums)) != len(nums):
            dup = sorted({n for n in nums if nums.count(n) > 1}, key=int)
            msg.append(f"duplicate pin numbers {dup}")
        if set(nums) != {str(i) for i in range(1, count + 1)}:
            msg.append("pin numbers are not exactly 1..%d" % count)
        pads = _fp_pads(fp)
        if pads != set(nums):
            msg.append(f"footprint pads {sorted(pads - set(nums), key=int)} "
                       f"not in symbol, symbol pins "
                       f"{sorted(set(nums) - pads, key=int)} not in footprint")
        # build() must accept the pin list
        build(name, "U", fp, "check", name, pins)
        status = "OK" if not msg else "FAIL: " + "; ".join(msg)
        errors += bool(msg)
        print(f"{name:10s} pins {len(nums):2d}  footprint pads {len(pads):2d}"
              f"  {fp}  {status}")
    assert errors == 0, f"{errors} symbol(s) failed the self-check"
    print("self-check OK")


if __name__ == "__main__":
    self_check()
