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

## Other symbols

From the KiCad 10 standard library:
`W25Q128JVS` (Memory_Flash) · `TPS62130` (Regulator_Switching) ·
`TPS7A20` (Regulator_Linear)

Generated in this repository by `gen_symbols.py` (and its `sym_*.py`
modules): `AD9251` · `AD9767` · `RTL8211F` · `PE4312` · `ABLNO-V` ·
`ADP150` · `ADT1-1WT` · `XFMR_CT` · `HR911130A` · `W9825G6KH` ·
`ADCLK846` · `G6KU-2F-Y` · `G6K-2F-Y` · `G2RL-2-12V` · `INA240A1` ·
`PGA-103` · `AD8318` · `SN74LVC1T45` · `R_SHUNT_4T`
