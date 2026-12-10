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


SYMBOLS = [saw5, tcm1_83x]
