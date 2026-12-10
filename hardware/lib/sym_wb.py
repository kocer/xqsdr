# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""
Symbols for the wideband converter sheets (06_wb_rx, 07_wb_tx): SAW filter
(5 pad) and the Mini-Circuits TCM1-83X+ balun.

gen_symbols.py imports this module and adds SYMBOLS to xqsdr.kicad_sym.
"""
from gen_symbols import pin, build


# ====================================================================
# SAW5 - 5-pad unbalanced SAW filter, 1109 or 1411 case.
# Sources:
#   ROFS RSFP2312E data sheet p.6 "Package Outline": pad 1 input, pad 4
#   output, pads 2, 3, 5 ground; top view (5)(4) upper row, (2)(3) lower
#   row, (1) left. Test circuit: shunt 4.3 nH at input and at output.
#   Kinghelm KH-SAWF244A data sheet SP02 p.3: pin 1 input, pin 4 output,
#   2, 3, 5 ground; same pad positions (1.4 x 1.1 mm). Test circuit:
#   shunt 18 nH at input and at output.
#   Murata SAFEA/SAFFB (same pad standard): (1) and (4) unbalanced
#   ports, others GND.
# The KiCad footprints Filter_1109-5_1.1x0.9mm and Filter_1411-5_1.4x1.1mm
# have the same pad order (1 left, 2 and 3 lower row, 4 and 5 upper row).
# ELECTRICAL FACTS: no DC on the RF pads (max 3-5 V). Each port needs the
# shunt matching inductor of its data sheet.
# ====================================================================
def saw5():
    P = [pin("1", "IN", "passive", "L", 0, 1),
         pin("4", "OUT", "passive", "R", 0, 1),
         pin("2", "GND", "power_in", "B", 0, 1),
         pin("3", "GND", "power_in", "B", 1, 1),
         pin("5", "GND", "power_in", "B", 2, 1)]
    return build("SAW5", "FL", "Filter:Filter_1411-5_1.4x1.1mm",
                 "SAW filter, 5 pads, pad 1 in, pad 4 out, 2/3/5 GND", "", P)


# ====================================================================
# TCM1-83X+ - Mini-Circuits 1:1 balun, 10-8000 MHz, case DB1627.
# Source: TCM1-83X+ data sheet (Mini-Circuits), "Pin Connections":
#   PRIMARY DOT 3, PRIMARY 2, SECONDARY DOT 5, SECONDARY 4, NOT USED 1, 6.
#   Maximum DC current 30 mA, RF power 0.2 W.
# ELECTRICAL FACTS: do not pass DC through the windings above 30 mA (the
# LTC5510 outputs take 32 mA per pin: feed them through chokes, with DC
# blocks to this balun).
# ====================================================================
def tcm1_83x():
    P = [pin("3", "PRI_DOT", "passive", "L", 0, 1),
         pin("2", "PRI", "passive", "L", 1, 1),
         pin("5", "SEC_DOT", "passive", "R", 0, 1),
         pin("4", "SEC", "passive", "R", 1, 1),
         pin("1", "NC", "no_connect", "L", 3, 1),
         pin("6", "NC", "no_connect", "R", 3, 1)]
    return build("TCM1-83X", "T", "RF_Mini-Circuits:Mini-Circuits_DB1627",
                 "1:1 balun 10-8000 MHz, DC 30 mA max, case DB1627", "TCM1-83X+", P)


# ====================================================================
# ADL5375-05 - 400 MHz to 6 GHz IQ modulator (Analog Devices data sheet
# Rev. D, 6/14): page 8 Table 3 and Figure 2 (pin configuration), page 35
# Figure 81 (CP-24-7, 4 x 4 mm LFCSP_WQ, exposed pad 2.50 mm nominal).
# KiCad footprint Package_CSP:LFCSP-24-1EP_4x4mm_P0.5mm_EP2.5x2.5mm,
# EP = pad 25.
# ELECTRICAL FACTS:
# - VPS1 (18), VPS2 (24): 4.75-5.25 V, 194 mA (DSOP low), 126 mA (DSOP
#   high). 0.1 uF and 100 pF at each pin.
# - IBBP (21), IBBN (22), QBBP (10), QBBN (9): high impedance, not self
#   biased: ADL5375-05 needs 500 mV DC bias; 1 V p-p differential nominal;
#   abs max 0 V to 2 V; bias current 41 uA out of each pin. TxDAC
#   interface (p.24): 50 ohm from each DAC output to GND gives the bias at
#   10 mA mid-scale; a shunt resistor across the pair sets the swing.
# - LOIP (3), LOIN (4): single-ended drive into LOIP through a coupling
#   capacitor, LOIN to GND through a capacitor. LO -6 to +6 dBm.
# - RFOUT (16): 50 ohm, internally biased: AC-couple it.
# - DSOP (1): high = output off; GND or open = on.
# - COMM 2, 5, 8, 11, 12, 14, 17, 19, 20, 23 and EP: ground.
#   NC 6, 7, 13, 15: open or GND.
# ====================================================================
def adl5375():
    P = [pin("21", "IBBP", "input", "L", 0, 1), pin("22", "IBBN", "input", "L", 1, 1),
         pin("10", "QBBP", "input", "L", 3, 1), pin("9", "QBBN", "input", "L", 4, 1),
         pin("3", "LOIP", "passive", "L", 6, 1), pin("4", "LOIN", "passive", "L", 7, 1),
         pin("1", "DSOP", "input", "L", 9, 1),
         pin("16", "RFOUT", "passive", "R", 0, 1),
         pin("6", "NC", "no_connect", "R", 2, 1), pin("7", "NC", "no_connect", "R", 3, 1),
         pin("13", "NC", "no_connect", "R", 4, 1), pin("15", "NC", "no_connect", "R", 5, 1),
         pin("18", "VPS1", "power_in", "T", 0, 1), pin("24", "VPS2", "power_in", "T", 1, 1)]
    for i, n in enumerate(["2", "5", "8", "11", "12", "14", "17", "19", "20", "23", "25"]):
        P.append(pin(n, "COMM", "power_in", "B", i, 1))
    return build("ADL5375", "U", "Package_CSP:LFCSP-24-1EP_4x4mm_P0.5mm_EP2.5x2.5mm",
                 "IQ modulator 400-6000 MHz, 500 mV baseband bias (-05), LFCSP-24",
                 "ADL5375-05ACPZ-R7", P)


# ====================================================================
# TQL9092 - Qorvo ultra low noise flat gain LNA, 0.6-4.2 GHz (data sheet
# Rev E 12-23-15): p.7 pin configuration (1 Vbias, 2 RF In, 6 Shut Down,
# 7 RF Out / DC bias, 3 4 5 8 NC, backside paddle RF/DC GND); p.8 package
# 2 x 2 mm DFN-8, 0.5 mm pitch, exposed pad 0.80 x 1.60 mm, PCB pattern
# 0.30 x 0.67 mm pads. KiCad DFN-8-1EP_2x2mm_P0.5mm_EP0.8x1.6mm, EP = pad 9.
# ELECTRICAL FACTS: VDD 3.3-5.25 V into pin 7 through an RF choke (18 nH on
# the evaluation board) ; R4 from VDD to Vbias sets IDD (5.1 kohm: 65 mA
# at 5 V); Shut Down < 0.63 V = on (tie to GND), > 1.17 V = off; RF In
# needs a DC block; RF input abs max +33 dBm.
# ====================================================================
def tql9092():
    P = [pin("2", "RFIN", "passive", "L", 0, 1), pin("1", "VBIAS", "passive", "L", 2, 1),
         pin("6", "SD", "input", "L", 3, 1),
         pin("7", "RFOUT", "passive", "R", 0, 1),
         pin("3", "NC", "no_connect", "R", 2, 1), pin("4", "NC", "no_connect", "R", 3, 1),
         pin("5", "NC", "no_connect", "R", 4, 1), pin("8", "NC", "no_connect", "R", 5, 1),
         pin("9", "GND", "power_in", "B", 0, 1)]
    return build("TQL9092", "U", "Package_DFN_QFN:DFN-8-1EP_2x2mm_P0.5mm_EP0.8x1.6mm",
                 "Ultra low noise flat gain LNA 0.6-4.2 GHz, DFN-8 2x2", "TQL9092", P)


# ====================================================================
# TC4-1W-7ALN+ - Mini-Circuits 4:1 RF transformer, 5-500 MHz, case AT224-1A.
# Source: TC4-1W-7ALN+ data sheet REV. D (ECO-025349), "Pin Connections":
#   PRIMARY DOT 6, PRIMARY 4, SECONDARY DOT 1, SECONDARY 3, SECONDARY CT 2,
#   NOT USED 5 (no pad in the land pattern). Config. A: primary and
#   secondary are separate windings (DC isolated); impedance ratio
#   secondary / primary = 4.
# ELECTRICAL FACTS: DC current 150 mA max through the centre tap, equal
# into secondary dot and secondary (DC imbalance up to 7.5 mA: < 1 dB more
# loss). RF power 0.25 W. Insertion loss 0.33 / 0.43 / 0.49 dB at 40 / 140
# / 200 MHz. LTC5510 DC1984A uses it at the mixer output (T2, Figure 2):
# OUT+ and OUT- to the secondary, VCC to the centre tap.
# ====================================================================
def tc4_1w_7aln():
    P = [pin("6", "PRI_DOT", "passive", "L", 0, 1),
         pin("4", "PRI", "passive", "L", 2, 1),
         pin("1", "SEC_DOT", "passive", "R", 0, 1),
         pin("2", "SEC_CT", "passive", "R", 1, 1),
         pin("3", "SEC", "passive", "R", 2, 1)]
    return build("TC4-1W-7ALN", "T", "xqsdr:Transformer_MiniCircuits_AT224-1A",
                 "4:1 RF transformer 5-500 MHz, secondary centre tap, DC 150 mA, case AT224-1A",
                 "TC4-1W-7ALN+", P)


SYMBOLS = [saw5, tcm1_83x, adl5375, tql9092, tc4_1w_7aln]
