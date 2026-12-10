# Main board: stack-up, rules and floor plan

Status: draft, 2026-12-10. Source of all numbers: `mkpcb.py` (board,
rules, net classes, floor plan) and `calc/pcb_impedance.py` (trace
widths). Do not edit `xqsdr_main.kicad_dru`, `floorplan.json` or the
board part of `xqsdr_main.kicad_pro` by hand: change `mkpcb.py` and run it
again.

| File | Content |
|---|---|
| `xqsdr_main.kicad_pcb` | Empty board: outline, 4 x M3 holes on GND, stack-up, floor plan on layer User.1 ("floorplan") |
| `xqsdr_main.kicad_pro` | Board section: design rules, net classes, net class patterns. The schematic section is not changed |
| `xqsdr_main.kicad_dru` | Custom rules: widths per layer, BGA fan-out, JLC drill rules, edge connectors |
| `floorplan.json` | Regions, fills, zones, connector and IC positions (board-local mm) |
| `mkpcb.py` | Writes all of the above. `--place` moves the parts after the footprint import |
| `../../calc/pcb_impedance.py` | 2D field solver: widths of RF50, CLK50, USB3_SS, USB2, LVDS |

Procedure after the schematic is complete:

1. Open `xqsdr_main.kicad_pro`, pcbnew, Update PCB from Schematic (F8).
   Do not tick "Delete footprints with no symbols": the mounting holes
   H1-H4 are board-only footprints.
2. Save, close pcbnew, run `python3 mkpcb.py --place`. The connectors
   and the holes go to their positions and are locked; the main ICs go to
   their start positions.
3. Board coordinates: board-local (0, 0) is the top-left corner of the
   outline. The grid origin and the drill/place origin are at that corner
   (pcbnew absolute = local + (50, 30)).

## 1. Board size

Courtyard sum of the parts on the board: 9 340 mm2 (the edge-launch SMAs
count only the 5.6 x 11.2 mm on the board; with the full courtyard the sum
is 10 150 mm2). With 60 % fill per region the regions need about
15 600 mm2. Free space is also necessary for the 4 holes, the shield
frame walls and the gaps between regions.

- 150 x 100 mm: the receive band, ADC, FPGA, Q DAC and PA interface
  regions get 67-71 % fill (`python3 mkpcb.py --size 150x100` shows the
  table). The left edge holds 5 SMAs, the RJ45 and 2 holes: SMA pitch
  12.7-14 mm and 0.4 mm between the courtyards of J1102, J1101 and J7001.
- 155 x 110 mm (written now): all regions <= 62.5 % (table in section 4).
  Growth: +10 mm in y (the receive band needs the height, and the left
  edge gets 14-16 mm SMA pitch) and +5 mm in x.

## 2. Stack-up: JLCPCB JLC06161H-2116

Source: https://jlcpcb.com/impedance (stack-up table JLC06161H-2116) and
https://jlcpcb.com/help/article/User-Guide-to-the-JLCPCB-Impedance-Calculator
(read 2026-12-10). Er: JLC values. Df: Nan Ya NP-155F family data sheet
(split cylinder, 1 GHz): JLC uses NP-155F for 4 to 8 layers but gives no
Df. Total 1.594 mm. ENIG (no HASL at 6 layers). POFV on all vias (JLC
default at 6 layers and up, no cost).

| Layer | Use | Material | Thickness mm | Er | Df |
|---|---|---|---|---|---|
| F.Mask | | LPI | 0.0152 on Cu, 0.030 on laminate | 3.8 | |
| L1 F.Cu | components, RF (CPWG), USB 3 to the connector, clocks | Cu 1 oz | 0.035 | | |
| | prepreg | 2116 + 3313 | 0.127 + 0.0964 | 4.16 / 4.1 | 0.018 |
| L2 In1.Cu | solid GND, no tracks | Cu 0.5 oz | 0.0152 | | |
| | core | NP-155F | 0.30 | 4.41 | 0.016 |
| L3 In2.Cu | signals: BGA fan-out, ADC/DAC/GPIF buses, RF and clock striplines | Cu 0.5 oz | 0.0152 | | |
| | prepreg | 7628 x 2 | 0.2084 + 0.2084 | 4.4 | 0.018 |
| L4 In3.Cu | signals, at 90 degrees to L3 | Cu 0.5 oz | 0.0152 | | |
| | core | NP-155F | 0.30 | 4.41 | 0.016 |
| L5 In4.Cu | power plane: 1V1_CORE, 3V3_D, 1V8_D, 1V2_FX3, V5P6, V3P8 islands; GND fill under the RF regions | Cu 0.5 oz | 0.0152 | | |
| | prepreg | 3313 + 2116 | 0.0964 + 0.127 | 4.1 / 4.16 | 0.018 |
| L6 B.Cu | slow signals, GND pour, BGA decoupling if necessary | Cu 1 oz | 0.035 | | |

Reasons:

- L1 over a 0.22 mm dielectric to a solid L2: the 50 ohm CPWG is
  0.335 mm wide, close to the 0402/0603 pad width (small pad
  discontinuity up to 2.5 GHz). With the 0.076-0.10 mm prepregs of the
  -1080/-3313 stack-ups the line is 0.13-0.18 mm, and each pad is a large
  capacitive step.
- L2 is GND only: the return path of all L1 and L3 lines, and the shield
  frame base. No splits.
- L3 has its reference L2 at 0.30 mm and is 0.42 mm from L4: crosstalk
  L3-L4 is small when L3 and L4 run at 90 degrees. Lattice FPGA-TN-02024
  (section 4.1.4) shows the same use for the 256 caBGA on 6 layers:
  L1 signal, L2 GND, L3/L4 signal, L5 VCC plane, L6 signal.
- The -2116A/-1080B/-3313E stack-ups (0.7 mm copper-free core in the
  middle) isolate L3 and L4 better, but their 0.08-0.12 mm L1 prepreg
  gives 0.13-0.20 mm RF lines and 0.10 mm inner 50 ohm lines (at the JLC
  limit). Not used.
- Two BGAs at 0.8 mm pitch: two outer rows on L1, rows 3-4 on L3, rows
  5-6 on L4, the rest on L6; core and I/O supplies go to L5 and GND to L2.

## 3. Net classes and widths

Method: `calc/pcb_impedance.py`, a 2D quasi-static field solver (finite
integration on a non-uniform grid, C and C0 with and without
dielectrics, Z0 = 1/(c sqrt(C C0)); odd mode for pairs, Zdiff = 2 Zodd).
Solder mask, trapezoid etch (top width = bottom - 0.7 mil, JLC) and the
two-ply prepregs are in the model. Check against Hammerstad-Jensen
(bare microstrip): +0.6...+1.0 ohm. With core Er 4.6 (the general JLC
table) the impedances fall by about 1 ohm. Fab tolerance: JLC +-10 %.

| Class | Target | L1 (outer) | L3/L4 (inner) | Clearance | Via | Nets (patterns in .kicad_pro) |
|---|---|---|---|---|---|---|
| RF50 | 50 ohm | CPWG w 0.335, gap 0.20 to L1 GND (microstrip 0.405) | stripline 0.36 | 0.20 (0.30 to Default nets) | 0.5/0.3 | RF_*, IF_*, filter, amplifier, mixer, LO output nodes (283 nets) |
| CLK50 | 50 ohm | 0.335 | 0.36 | 0.20 (0.30 to Default) | 0.5/0.3 | CLK_ADC/DAC/DACQ/FPGA/REF_LO*/TCXO*, LO*_REF*, TXQ_CLK |
| USB3_SS | 90 ohm diff | w 0.275, s 0.15 | w 0.215, s 0.15 | 0.20 | 0.45/0.25 | USB_SSRX/SSTX, USB_C_RX/TX1/2, USB_MUX_TX1/2; skew <= 0.15 mm |
| USB2 | 90 ohm diff | w 0.275, s 0.15 | w 0.215, s 0.15 | 0.20 | 0.45/0.25 | USB_DP, USB_DM |
| LVDS | 100 ohm diff | w 0.205, s 0.15 | w 0.155, s 0.15 | 0.20 | 0.45/0.25 | CLK_160_LVDS_P/N |
| PWR | - | 0.5 (0.8 min on DC input, VBUS, VSYS) | | 0.20 | 0.6/0.3 | GND, rails, switch nodes, local supplies (65 nets) |
| Default | - | 0.15 (0.10 in the BGA courtyards) | | 0.15 | 0.5/0.3 | all other nets |

- The LMK00105 outputs are LVCMOS (single-ended, 33 ohm source series
  resistor), not LVDS: they are in CLK50. Only the SiT9365 output to the
  LMK00105 is LVDS.
- The mixer balun lines (WBRX/WBTX_MIX_*P/N, TCM1-83X+) are in RF50 with
  single-ended width. Keep them short (< 3 mm) and symmetric.
- RF lines on L1: CPWG with GND on L1 at 0.20 mm and a via fence (0.6/0.3
  vias, pitch <= 2.5 mm, below lambda/20 at 2.5 GHz on L1). Long HF
  lines (coupler sample to K401, RF_HF_TX_OUT to J501) go on L3 as
  stripline.

## 4. JLCPCB rules (6 layers, 1 oz outer)

Source: https://jlcpcb.com/capabilities/pcb-capabilities and
https://jlcpcb.com/news/free-via-in-pad-6-20-layer-pcbs-pofv (read
2026-12-10).

| Item | JLC | Board setting |
|---|---|---|
| Track / space | 0.09 / 0.09 mm (3 mil in BGA fan-outs) | min 0.09; Default 0.15/0.15; BGA courtyards 0.10/0.09 |
| Via hole / pad | 0.15 / 0.25 min; 0.2-0.25 hole with pad < 0.45 costs more | min via 0.45/0.25 (BGA dog-bone); standard 0.5/0.3 |
| Via in pad | POFV, default and free at 6-20 layers, hole 0.15-0.55 | all vias filled and capped (board setup) |
| Via hole to hole | 0.20 | 0.20 |
| PTH pad hole to hole | 0.45 | 0.45 (.kicad_dru) |
| Hole to copper | via 0.20; PTH 0.28 outer, 0.30 inner | 0.20; PTH 0.28 / 0.30 (.kicad_dru) |
| PTH annular ring | 0.15 min, 0.20 preferred | 0.15 (.kicad_dru); vias 0.10 |
| Copper to routed edge | 0.20 | 0.30; 0 for the edge-launch SMAs and USB-C |
| Silkscreen | line 0.15, text height 1.0 | 0.15 / 1.0 |
| Solder mask | 1:1 (LDI), dam 0.10 | pad expansion 0 |
| BGA pad | 0.25 min (6-layer page), 0.20 (capability page) | ECP5 0.36 recommended (section 6), FX3 0.28 |

BGA fan-out at 0.8 mm pitch: dog-bone via 0.25/0.45 at the centre of four
balls (0.16 mm from a 0.36 mm pad), one 0.10 mm track between two vias
(0.35 mm gap = 0.10 + 2 x 0.125).

## 5. Floor plan

Board-local mm (x right, y down). Left edge (x = 0): RF and PA
connectors. Right edge: USB-C and DC input. Bottom edge: GPS antenna.

```
x: 0    12      36        62        86       106 110  120 128      155
   +------------------------------------------------+---------------+  y 0
   |J301  03 HF RX [can]                            | 10 USB / FX3  |
   |  BPF bank > att > preamp > AAF  ------------>  |  U1001  J1001 |
   +----+----------------------------------+--------+--+------------+  y 24
   |J6001 06 WB RX [can]                   | 04 ADC [can] |          |  y 28
   +----+ LNA > SB > MIX > IF  ----------->|   U401       | 01 Power |
   |J1102 11a                              |              |          |
   +--------------+---------+--------------+--------------+ zone SW  |  y 50-52
   |J1101         | 08 LO   | 02a Clock    | 09 FPGA      | (bucks)  |
   | 11b PA IF    | U801    | U201  U202   |  U901 rot 270| x 126-155|
   | THVD1450 x2  | U802    +--------------+              | y 40-72  |  y 68
   +----+---------+---------+ 07a Q DAC    |              |          |  y 74
   |J7001 07b WB TX [can]   |   U7006      |              |          |
   +----+ U7002 U7007       +--------------+------+-------+          |  y 84
   |J501|  <-----------     | 05a DAC [can]       | 02b GPS +--------+  y 88
   | 05b|                   | U501 LPF K501 <---  |  U207   |  J101  |
   +----+-------------------+---------------------+--J201---+--------+  y 110
```

| Region | Sheet | Rectangles (x0, y0, x1, y1) | Area mm2 | Courtyard mm2 | Fill | Can |
|---|---|---|---|---|---|---|
| 03 HF RX | 03 | (0,0,110,24) | 2576 | 1535 | 59.6 % | yes |
| 06 WB RX | 06 | (0,24,12,36) (12,24,86,52) | 2216 | 1353 | 61.1 % | yes |
| 11a Coupler input | 11 | (0,36,12,52) | 192 | 68 | 35.4 % | no |
| 04 ADC | 04 | (86,24,120,50) | 884 | 535 | 60.5 % | yes (analog half) |
| 10 USB 3 / FX3 | 10 | (110,0,155,24) (120,24,155,28) | 1156 | 679 | 58.7 % | no |
| 09 FPGA | 09 | (86,50,120,84) | 1156 | 711 | 61.5 % | no |
| 11b PA interface | 11 | (0,52,36,74) | 792 | 495 | 62.5 % | no |
| 08 LO | 08 | (36,52,62,74) | 572 | 334 | 58.4 % | yes, 2 cans |
| 02a Clock | 02 | (62,52,86,68) | 384 | 214 | 55.7 % | yes |
| 07a Q DAC | 07 | (62,68,86,84) | 384 | 240 | 62.5 % | no |
| 05a DAC | 05 | (62,84,106,110) (106,84,120,88) | 1200 | 586 | 48.8 % | yes (analog part) |
| 05b HF TX out | 05 | (0,88,14,102) | 196 | 62 | 31.6 % | no |
| 07b WB TX | 07 | (0,74,14,88) (14,74,62,110) | 1924 | 948 | 49.3 % | yes |
| 02b GPS | 02 | (106,88,128,110) | 484 | 250 | 51.7 % | no (module has a shield) |
| 01 Power | 01 | (130,28,155,82) (128,88,155,110) | | 1390 | | no |
| 12 Expansion P1/P2 | 09 | (120,26,130,88) (130,82,152,88) | | 520 | | no |
| zone SW | 01 | (132,40,155,72) | | | | bucks and inductors only here |

2026-12-10: expansion headers added (region 12, sheet 09): P1 2x20 at (125, 57)
rot 90 and P2 2x8 at (141, 85) in the nominal frame; the power region and
zone SW move 2-10 mm to the right. Board written at 165 x 120 mm
(`python3 mkpcb.py --size 165x120`): fill 42-63 %, expansion 59.5 %, power
63.4 % (floorplan.json). The table areas above are for the nominal frame.

Connectors (fixed) and main ICs (start positions); rotation in degrees,
KiCad convention:

| Ref | x | y | Rot | Note |
|---|---|---|---|---|
| J301 | 2.54 | 14.0 | 180 | HF RX in (from the PA T/R relay, so on the PA side) |
| J6001 | 2.54 | 30.0 | 180 | WB RX antenna, bias-tee |
| J1102 | 2.54 | 44.0 | 180 | coupler sample in (ADC channel B, receive side) |
| J1101 | 12.6 | 58.55 | 270 | RJ45 to the PA, opening at x = 0 (body 12.6 mm deep) |
| J7001 | 2.54 | 81.0 | 180 | WB TX out |
| J501 | 2.54 | 95.0 | 180 | HF TX out to the PA |
| J201 | 118.0 | 107.46 | 270 | GPS antenna, bottom edge |
| J1001 | 150.675 | 14.0 | 90 | USB-C, footprint "PCB Edge" line on the edge |
| J101 | 141.9 | 94.5 | 270 | XT30 DC input, mating face on the edge |
| H1-H4 | 4 / 151 | 4 / 106 | | M3 plated, GND |
| U901 | 103 | 67 | 270 | ECP5 |
| U1001 | 130 | 13 | 0 | FX3 |
| U401 | 100 | 36 | 0 | AD9251 |
| U501 / U7006 | 96, 92 / 74, 76 | | 0 | AD9744 #1 / #2 |
| U202 / U201 | 78, 61 / 67, 62 | | 0 | LMK00105 / SiT9365 |
| U801 / U802 | 49, 60 / 49, 69 | | 0 | MAX2871 LO1 / LO2 |
| U6013 / U7002 | 66, 46 / 52, 80 | | 0 | LTC5510 RX / TX |
| U7007 | 56 | 90 | 0 | ADL5375 |
| U207 | 114 | 98 | 0 | MAX-M10S |

The SMA footprint origin is 2.54 mm inside the edge (the pads end at the
edge). The RJ45 and XT30 positions put the front of the Fab outline on the
edge; check the overhang against the data sheets before the order.

### Rules and how the plan meets them

- Signal flow, one way: receive from the left (RX corner, top) to the ADC
  above the FPGA; transmit from the DACs below the FPGA to the left (TX
  corner, bottom). The middle band (PA interface, LO, clock) separates
  receive from transmit by 22 mm.
- HF RX: J301 > BPF bank > PE4312 > PHA-13LN+ > AAF along the top band;
  its output is at the ADC. WB RX: J6001 > LNAs > sub-band bank > mixer
  (lower right, next to LO1) > IF filters > IF amplifier at the ADC.
- Shield frames on the RF regions (enclosure is 3D printed with a
  conductive coat). One frame per region, inner walls between the
  sub-blocks given in `floorplan.json` notes. Frame footprints and their
  GND via rows are not on the board yet.
- Switching regulators: zone SW. Distances: about 26 mm to the ADC centre (U401),
  > 120 mm to J301, >= 21 mm to the GPS module and > 30 mm to its antenna
  line. The LDOs and the DC input parts sit in the rest of region 01.
- ADC above the FPGA (bank 6 is the FPGA top-left with rotation 270),
  data lines about 15-25 mm. DAC #1 (bank 2, FPGA bottom-right) and DAC
  #2 (bank 1, FPGA right-lower) are below and left-below the FPGA: their
  buses go under the BGA on L3/L4 (about 20-35 mm). Match the lengths of
  each bus to +-5 mm.
- LMK00105 in the clock region: CLK_FPGA about 20 mm, CLK_ADC about
  30 mm, LO references about 30 mm, CLK_DACQ about 20 mm, CLK_DAC about
  35 mm. All CLK50, on L1 or L3, no crossing of other clock lines.
- FX3 next to USB-C (SS lines about 20 mm through the HD3SS3220, on L1), GPIF to bank 7 (FPGA
  top-right) along the right side of the ADC region on L3/L4.
- LO1 next to the RX mixer, LO2 next to the TX mixer and the ADL5375.
- GPS module near J201; nothing of the switching group within 20 mm.
- Thermal: FPGA and FX3 get GND/power via fields to L2/L5 and a copper
  area on L6. The bucks are at the right edge, away from the RF regions.

FPGA bank sides with rotation 270 (ball A1 at the top-right corner):
top-left bank 6 (ADC, RF switch controls, CLK_FPGA), top-right bank 7
(GPIF), right-upper bank 0 (LEDs, headers, I2C), right-lower bank 1
(TXQ, enables), bottom-right bank 2 (DAC, LO SPI), bottom-left bank 3
(HF RX controls, PA interface, GPS, TCXO), left bank 8 (configuration).

### Length groups (hardware/TIMING.md section 6)

2026-12-10: U501 (I DAC) and U7006 (Q DAC) moved side by side at x = 70
(nominal frame), next to the ADL5375 U7007: CLK_DAC and CLK_DACQ (each from
its own LMK00105 output, 33 ohm at the LMK) are routed to +-2 mm of each
other, and the I and Q baseband paths are symmetric. Layout groups, as in
TIMING.md section 6: ADC_D0-13/ADC_OR to ADC_DCO +-5 mm (22 ohm within 3 mm
of the ADC); DAC_D0-13 and TXQ_D0-13 each among themselves +-2.5 mm (33 ohm
within 5 mm of the FPGA ball); CLK_DAC / CLK_DACQ +-2 mm; GPIF (DQ0-15,
controls, flags, FX3 GPIOs) to GPIF_PCLK +-5 mm on one layer pair (22 ohm at
the driver end; DQ with one at each end); CLK_FPGA <= 40 mm; CLK_ADC with GND
on both sides, no parallel bus.

## 6. Open items

1. ECP5 land pad: the footprint
   `Package_BGA:BGA-256_14.0x14.0mm_Layout16x16_P0.8mm_Ball0.45mm_Pad0.32mm_NSMD`
   (KiCad library, Xilinx ft256 data) has 0.32 mm pads. Lattice
   FPGA-TN-02024 rev 5.7, Table 3.2 (0.80 mm pitch, 100-484 caBGA):
   NSMD land 0.360 mm, or SMD mask opening 0.400 mm (the package pad is
   SMD, Table 3.1). Ball 0.40/0.45/0.50 mm (FPGA-DS-02053 rev 8.8,
   256-ball caBGA). Use 0.36 mm NSMD (a project copy of the footprint).
2. Shield frame footprints (size, wall width, JLC part or hand-fitted) and
   via fences: decide before placement.
3. Confirm the stack-up with JLC at the order (JLC tables had errors,
   help article 590). Order with impedance control and JLC06161H-2116.
4. RJ45 (RCH RC01937) and XT30PW-M overhang on the edge: check the
   drawings; move the origin if the latch or the face must overhang.
5. Mounting holes H1-H4 are board-only footprints with GND pads. If F8
   clears their net, set GND again or add MountingHole_Pad symbols to the
   schematic.
6. Bank plan option (fpga_pinmap.py): with DAC data on bank 3 and the
   HF RX/PA/GPS lines on bank 2, the DAC buses would not cross under the
   BGA. Not necessary; only an option.
