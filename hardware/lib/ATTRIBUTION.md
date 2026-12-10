# Library sources

## ECP5-BGA256

Source: [Cynthion Hardware](https://github.com/greatscottgadgets/cynthion-hardware),
Great Scott Gadgets, Copyright (c) 2019-2024.
Licence: **CERN-OHL-P v2** (permissive).

CERN-OHL-P is compatible with this CERN-OHL-S v2 project. It requires
attribution. This file is the attribution.

The only change to the symbol: the part number is `LFE5U-25F-7BG256I`
(was `LFE5U-12F-6BG256C`).

Verified against the Lattice pinout file "ECP5U-25 Pinout"
(FPGA-SC-02033 v2.0, 2021-09-17, CABGA256 column): all 256 balls are
present. All 197 I/O balls have the correct PIO name and bank. All
power, ground and configuration balls have the correct function.
The I/O balls also agree with the Project Trellis database
(LFE5U-25F, CABGA256).

Open item: the symbol Footprint field is
`BGA256C80P16X16_1400X1400X170` without a library name. KiCad cannot
find it. Set the footprint in the schematic.

## ecp5u25_cabga256.json

Ball table of the LFE5U-25F in the caBGA256 package: ball, PIO name, bank,
dual function, differential pair, high-speed flag, DQS group. It is derived
from the Lattice pinout file "ECP5U-25 Pinout" (FPGA-SC-02033 v2.0,
2021-09-17) by `hardware/main/fpga_pinmap.py --import-csv`. The file
contains only these facts, not the Lattice file. The 197 IO balls agree
with the Project Trellis database (LFE5U-25F, CABGA256: name and bank).
`fpga_pinmap.py` compares the table with the KiCad symbol on each run.

## Other symbols

From the KiCad 10 standard library:
`W25Q128JVS` (Memory_Flash) · `TPS62130` (Regulator_Switching) ·
`TPS7A20` (Regulator_Linear)

Generated in this repository by `gen_symbols.py` (and its `sym_*.py`
modules): `AD9251` · `AD9767` · `RTL8211F` · `PE4312` · `ABLNO-V` ·
`ADP150` · `ADT1-1WT` · `XFMR_CT` · `HR911130A` · `W9825G6KH` ·
`ADCLK846` · `G6KU-2F-Y` · `G6K-2F-Y` · `G2RL-2-12V` · `INA240A1` ·
`PGA-103` · `AD8318` · `SN74LVC1T45` · `R_SHUNT_4T` · `CYUSB3014-BZXI`

## Footprints

`xqsdr.pretty/BGA-121_10x10mm_Layout11x11_P0.8mm_Ball0.3mm_Pad0.28mm_NSMD`
is a copy of the KiCad 10 library footprint
`Package_BGA:TFBGA-121_10x10mm_Layout11x11_P0.8mm` (CC-BY-SA 4.0 with
the KiCad library exception). Changes: pad diameter 0.40 mm to 0.28 mm
(Infineon AN70707), mask margin 0.035 mm to 0.05 mm, name and
description.

`xqsdr.pretty/QFN-64-1EP_9x9mm_P0.5mm_EP6.2x6.2mm_ThermalVias` is a copy
of the KiCad 10 library footprint
`Package_DFN_QFN:QFN-64-1EP_9x9mm_P0.5mm_EP6x6mm_ThermalVias` (CC-BY-SA
4.0 with the KiCad library exception). Changes: exposed pad land (F.Cu
and B.Cu) 6.0 mm to 6.2 mm for the Analog Devices CP-64-4 package
(AD9251 data sheet Rev. B, Figure 59: exposed pad 6.20 mm nominal), name
and description. Lead pads, thermal vias and paste are not changed.
