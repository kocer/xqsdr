# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""
Symbols for the converter sheets (03_hf_rx, 04_adc, 05_dac) that the
standard libraries and gen_symbols.py do not have.

gen_symbols.py imports this module and adds SYMBOLS to xqsdr.kicad_sym.
"""
from gen_symbols import pin, build


# ====================================================================
# ADT4-6T+ - Mini-Circuits 1:4 (impedance) RF transformer, 50 ohm,
# 0.06-300 MHz, case CD637.
# Source: Mini-Circuits ADT4-6T+ data sheet REV. F (M175723), "Pin
# Connections": PRIMARY DOT 3, PRIMARY 1, SECONDARY DOT 4, SECONDARY 6,
# SECONDARY CT 5, NOT USED 2. Ratio secondary/primary = 4.
# The pin numbers are NOT the same as ADT1-1WT+ (there: secondary dot 6,
# secondary 4, centre tap 2). Do not copy the ADT1 symbol.
# Footprint: KiCad RF_Mini-Circuits:Mini-Circuits_CD637_H5.23mm (pads
# 1-6, same case code as in the data sheet).
# ELECTRICAL FACTS: DC current 30 mA max, RF power 0.25 W max.
# ====================================================================
def adt4_6t():
    P = [pin("3", "PRI_DOT", "passive", "L", 0, 1),
         pin("1", "PRI", "passive", "L", 1, 1),
         pin("4", "SEC_DOT", "passive", "R", 0, 1),
         pin("6", "SEC", "passive", "R", 1, 1),
         pin("5", "SEC_CT", "passive", "B", 0, 1),
         pin("2", "NC", "no_connect", "R", 2, 1)]
    return build("ADT4-6T", "T", "RF_Mini-Circuits:Mini-Circuits_CD637_H5.23mm",
                 "1:4 RF transformer, 50 ohm, 0.06-300 MHz, secondary centre tap",
                 "ADT4-6T+", P)


# ====================================================================
# ADT1-6T+ - Mini-Circuits 1:1 RF transformer, 50 ohm, 0.03-125 MHz,
# secondary centre tap, case CD637 (ADC channel A, sheet 04; replaces the
# ADT1-1WT+, which starts at 0.4 MHz, for the 40 kHz LW/MW arm).
# Source: Mini-Circuits ADT1-6T+ data sheet REV. F (M175723, ED-7823/1),
# "Pin Connections": PRIMARY DOT 3, PRIMARY 1, SECONDARY DOT 4,
# SECONDARY 6, SECONARY CT 5, NOT USED 2. Same pin numbers and case as
# ADT4-6T+ (not the ADT1-1WT+ numbers).
# Footprint: KiCad RF_Mini-Circuits:Mini-Circuits_CD637_H5.23mm.
# ELECTRICAL FACTS: DC current 30 mA max, RF power 0.5 W max.
# ====================================================================
def adt1_6t():
    P = [pin("3", "PRI_DOT", "passive", "L", 0, 1),
         pin("1", "PRI", "passive", "L", 1, 1),
         pin("4", "SEC_DOT", "passive", "R", 0, 1),
         pin("6", "SEC", "passive", "R", 1, 1),
         pin("5", "SEC_CT", "passive", "B", 0, 1),
         pin("2", "NC", "no_connect", "R", 2, 1)]
    return build("ADT1-6T", "T", "RF_Mini-Circuits:Mini-Circuits_CD637_H5.23mm",
                 "1:1 RF transformer, 50 ohm, 0.03-125 MHz, secondary centre tap",
                 "ADT1-6T+", P)


SYMBOLS = [adt4_6t, adt1_6t]
