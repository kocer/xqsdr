# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""
Symbols for the PA board (hardware/pa) that the standard libraries do not
have in a usable form. One unit per part, all pins visible: the PA sheet
generators place a part with one call and label every pin (a hidden power
pin of a KiCad 74xx symbol would connect to a global "VCC" net, not to the
PA rail).

gen_symbols.py imports this module and adds SYMBOLS to xqsdr.kicad_sym.
"""
from gen_symbols import pin, build


# ====================================================================
# LM358 dual op-amp, SOIC-8. TI LM358 data sheet SLOS068 (pin
# configuration, D package): 1 OUT1, 2 IN1-, 3 IN1+, 4 GND, 5 IN2+,
# 6 IN2-, 7 OUT2, 8 VCC. The KiCad LM358 symbol extends LM2904 with
# units; the generator needs one unit with all pins.
# ====================================================================
def lm358():
    P = [pin("3", "+IN1", "input", "L", 0, 1),
         pin("2", "-IN1", "input", "L", 1, 1),
         pin("5", "+IN2", "input", "L", 3, 1),
         pin("6", "-IN2", "input", "L", 4, 1),
         pin("1", "OUT1", "output", "R", 0, 1),
         pin("7", "OUT2", "output", "R", 3, 1),
         pin("8", "V+", "power_in", "T", 0, 1),
         pin("4", "GND", "power_in", "B", 0, 1)]
    return build("LM358_1U", "U", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                 "Dual op-amp, 3-32 V, SOIC-8, one unit", "LM358DR2G", P)


# ====================================================================
# OPA2171 dual op-amp, SOIC-8 (D). TI OPA171/OPA2171/OPA4171 data sheet
# SBOS516H, pin configuration D package: 1 OUT A, 2 -IN A, 3 +IN A,
# 4 V-, 5 +IN B, 6 -IN B, 7 OUT B, 8 V+. Same pin order as the LM358.
# ====================================================================
def opa2171():
    P = [pin("3", "+INA", "input", "L", 0, 1),
         pin("2", "-INA", "input", "L", 1, 1),
         pin("5", "+INB", "input", "L", 3, 1),
         pin("6", "-INB", "input", "L", 4, 1),
         pin("1", "OUTA", "output", "R", 0, 1),
         pin("7", "OUTB", "output", "R", 3, 1),
         pin("8", "V+", "power_in", "T", 0, 1),
         pin("4", "V-", "power_in", "B", 0, 1)]
    return build("OPA2171_1U", "U", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                 "Dual op-amp, 4.5-36 V, rail-to-rail output, SOIC-8, one unit",
                 "OPA2171AIDR", P)


# ====================================================================
# 74HC21 dual 4-input AND, SOIC-14. Nexperia 74HC21 data sheet, pin
# description: 1 1A, 2 1B, 3 n.c., 4 1C, 5 1D, 6 1Y, 7 GND, 8 2Y, 9 2A,
# 10 2B, 11 n.c., 12 2C, 13 2D, 14 VCC (same pin numbers as the KiCad
# 74LS21 units).
# ====================================================================
def hc21():
    P = [pin("1", "1A", "input", "L", 0, 1),
         pin("2", "1B", "input", "L", 1, 1),
         pin("4", "1C", "input", "L", 2, 1),
         pin("5", "1D", "input", "L", 3, 1),
         pin("9", "2A", "input", "L", 5, 1),
         pin("10", "2B", "input", "L", 6, 1),
         pin("12", "2C", "input", "L", 7, 1),
         pin("13", "2D", "input", "L", 8, 1),
         pin("6", "1Y", "output", "R", 0, 1),
         pin("8", "2Y", "output", "R", 5, 1),
         pin("3", "NC", "no_connect", "R", 2, 1),
         pin("11", "NC", "no_connect", "R", 7, 1),
         pin("14", "VCC", "power_in", "T", 0, 1),
         pin("7", "GND", "power_in", "B", 0, 1)]
    return build("74HC21_1U", "U", "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm",
                 "Dual 4-input AND gate, SOIC-14, one unit", "74HC21D,653", P)


# ====================================================================
# SN74LVC1G74 D flip-flop with preset and clear, DCU (VSSOP-8).
# TI SCES203 (data sheet), Figure 5-1 and Pin Functions: 1 CLK, 2 D,
# 3 Q (inverted), 4 GND, 5 Q, 6 CLR (low active), 7 PRE (low active),
# 8 VCC. Table 8-1: PRE low -> Q high; CLR low -> Q low; both low ->
# Q and /Q high (not stable).
# ====================================================================
def lvc1g74():
    P = [pin("1", "CLK", "input", "L", 0, 1),
         pin("2", "D", "input", "L", 1, 1),
         pin("7", "~{PRE}", "input", "L", 3, 1),
         pin("6", "~{CLR}", "input", "L", 4, 1),
         pin("5", "Q", "output", "R", 0, 1),
         pin("3", "~{Q}", "output", "R", 1, 1),
         pin("8", "VCC", "power_in", "T", 0, 1),
         pin("4", "GND", "power_in", "B", 0, 1)]
    return build("74LVC1G74_DCU", "U", "Package_SO:VSSOP-8_2.3x2mm_P0.5mm",
                 "D flip-flop with preset and clear, VSSOP-8 (DCU)", "SN74LVC1G74DCUR", P)


# ====================================================================
# ADA4891-2 dual high-speed CMOS op-amp, MSOP-8. ADI data sheet
# ADA4891-1/-2/-3/-4 Rev. E, pin configuration of the dual (MSOP and
# SOIC): 1 OUT A, 2 -IN A, 3 +IN A, 4 -VS, 5 +IN B, 6 -IN B, 7 OUT B,
# 8 +VS (standard dual op-amp pinout).
# Electrical: 2.7-5.5 V, 220 MHz (-3 dB, G = +1), rail-to-rail output.
# ====================================================================
def ada4891_2():
    P = [pin("3", "+INA", "input", "L", 0, 1),
         pin("2", "-INA", "input", "L", 1, 1),
         pin("5", "+INB", "input", "L", 3, 1),
         pin("6", "-INB", "input", "L", 4, 1),
         pin("1", "OUTA", "output", "R", 0, 1),
         pin("7", "OUTB", "output", "R", 3, 1),
         pin("8", "+VS", "power_in", "T", 0, 1),
         pin("4", "-VS", "power_in", "B", 0, 1)]
    return build("ADA4891-2", "U", "Package_SO:MSOP-8_3x3mm_P0.65mm",
                 "Dual 220 MHz CMOS op-amp, rail-to-rail output, MSOP-8", "ADA4891-2ARMZ-R7", P)


# ====================================================================
# AO4407A P-channel MOSFET, SOIC-8. Alpha & Omega AO4407A data sheet,
# page 1 (SOIC-8 top view): pins 1, 2, 3 source, 4 gate, 5-8 drain.
# VDS -30 V, VGS +-25 V, RDS(on) 13 mohm max at VGS -10 V, 17 mohm max
# at -6 V.
# ====================================================================
def ao4407a():
    P = [pin("4", "G", "input", "L", 0, 1),
         pin("1", "S", "passive", "B", 0, 1),
         pin("2", "S", "passive", "B", 1, 1),
         pin("3", "S", "passive", "B", 2, 1),
         pin("5", "D", "passive", "T", 0, 1),
         pin("6", "D", "passive", "T", 1, 1),
         pin("7", "D", "passive", "T", 2, 1),
         pin("8", "D", "passive", "T", 3, 1)]
    return build("AO4407A", "Q", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                 "P-channel MOSFET -30 V -12 A, SOIC-8", "AO4407A", P)


# ====================================================================
# LM339 quad comparator, SOIC-14. TI LM339 data sheet SLCS006 (pin
# configuration, D package): 1 OUT2, 2 OUT1, 3 VCC, 4 IN1-, 5 IN1+,
# 6 IN2-, 7 IN2+, 8 IN3-, 9 IN3+, 10 IN4-, 11 IN4+, 12 GND, 13 OUT4,
# 14 OUT3 (same numbers as the units of the KiCad LM339 symbol).
# Open-collector outputs.
# ====================================================================
def lm339():
    P = [pin("5", "+IN1", "input", "L", 0, 1),
         pin("4", "-IN1", "input", "L", 1, 1),
         pin("7", "+IN2", "input", "L", 3, 1),
         pin("6", "-IN2", "input", "L", 4, 1),
         pin("9", "+IN3", "input", "L", 6, 1),
         pin("8", "-IN3", "input", "L", 7, 1),
         pin("11", "+IN4", "input", "L", 9, 1),
         pin("10", "-IN4", "input", "L", 10, 1),
         pin("2", "OUT1", "open_collector", "R", 0, 1),
         pin("1", "OUT2", "open_collector", "R", 3, 1),
         pin("14", "OUT3", "open_collector", "R", 6, 1),
         pin("13", "OUT4", "open_collector", "R", 9, 1),
         pin("3", "VCC", "power_in", "T", 0, 1),
         pin("12", "GND", "power_in", "B", 0, 1)]
    return build("LM339_1U", "U", "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm",
                 "Quad comparator, open collector, SOIC-14, one unit", "LM339DR2G", P)


SYMBOLS = [lm358, opa2171, hc21, lvc1g74, ada4891_2, ao4407a, lm339]
