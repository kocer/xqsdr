# PA board: stack-up, rules, floor plan and heat path

Status: draft, 2026-12-10. Source of all numbers: `mkpcb.py` (board,
rules, net classes, floor plan, via farm) and `calc/pa_pcb_impedance.py`
(trace widths). Do not edit `xqsdr_pa.kicad_dru`, `floorplan.json` or the
board part of `xqsdr_pa.kicad_pro` by hand: change `mkpcb.py` and run it
again. The net names and the footprint areas come from the schematic
netlist of 2026-12-10 (513 parts); check them again after schematic
changes.

| File | Content |
|---|---|
| `xqsdr_pa.kicad_pcb` | Empty board: outline, 4 corner holes and 6 heat-sink clamp holes (M3, GND), stack-up, antenna island zone, heat-sink areas, floor plan on layer User.1 ("floorplan") |
| `xqsdr_pa.kicad_pro` | Board section: design rules, net classes, net class patterns |
| `xqsdr_pa.kicad_dru` | Custom rules: 50 ohm widths, 4.5 ohm bus, power widths, island, heat sink, JLC drill rules |
| `floorplan.json` | Regions, LPF strips, zones, part positions, widths, thermal estimate, via farm |
| `mkpcb.py` | Writes all of the above. `--place` moves the parts after the footprint import; `--viafarm` writes the slug via farms |
| `../../calc/pa_pcb_impedance.py` | 2D field solver (method of `calc/pcb_impedance.py`) with the PA stack-up |

Procedure after the schematic is complete:

1. Open `xqsdr_pa.kicad_pro`, pcbnew, Update PCB from Schematic (F8).
   Do not tick "Delete footprints with no symbols": H1-H4 and HS1-HS6
   are board-only footprints.
2. Save, close pcbnew, run `python3 mkpcb.py --place`, then
   `python3 mkpcb.py --viafarm`. Connectors, holes, Q3001/Q3002 and the
   NTC R7010 are locked; the other parts are start positions.
3. Board coordinates: board-local (0, 0) is the top-left corner of the
   outline (pcbnew absolute = local + (50, 30)).

## 1. Board size: 190 x 150 mm, 0.8 mm, 4 layers

Courtyard sum of the parts (netlist 2026-12-10): 14 470 mm2, of which
the LPF bank is 9 880 mm2 (14 G6S-2F relays 2 330, 13 DNP toroid
footprints 2 470, 46 air-core inductors 3 460). With a fill of 55-60 %
in the LPF bank (air-core strings need space against coupling) and
40-60 % elsewhere, the board needs about 27 000 mm2 plus the edge, hole
and can-wall allowances: 190 x 150 mm = 28 500 mm2 (average fill 51 %).

- The heat sink does not set the board size: the final stage is on the
  bottom edge, and the heat sink may overhang that edge.
- Smaller option (not drawn): put each toroid fallback footprint over its
  own string (the toroid is fitted only after the string is removed;
  the T50 pads are 10.16 mm apart, inside a 2929SQ string). This saves
  about 2 500 mm2 (about 175 x 145 mm), but the THT pads must clear the
  string pads and the courtyard rule needs an exception. Decide before
  placement.

## 2. Stack-up: JLCPCB JLC04082H-7628

Source: JLCPCB stack-up list for 4 layers, 0.8 mm, outer 2 oz (read
2026-12-10 from the order-page service behind https://jlcpcb.com/impedance).
JLC offers three 0.8 mm 4-layer stack-ups with 2 oz outer copper, all
without a stack-up fee:

| Template | Inner Cu | L1-L2 prepreg | Core |
|---|---|---|---|
| JLC04082H-7628 (default) | 0.5 oz | 7628, 0.2104 mm | 0.20 mm |
| JLC040821-7628 | 1 oz | 7628, 0.203 mm | 0.20 mm |
| JLC040822-3313 | 2 oz | 3313 0.107 + 0.0765 mm | 0.15 mm |

Chosen: JLC04082H-7628. The vertical heat path is the via barrels, not
the inner planes, and the high currents run on L1 (2 oz). Total
0.791 mm + mask. ENIG (flat slug land, flat via caps).

| Layer | Use | Material | Thickness mm | Er |
|---|---|---|---|---|
| L1 F.Cu | parts, RF (50 ohm, 4.5 ohm bus), power | Cu 2 oz | 0.070 | |
| | prepreg | 7628 | 0.2104 | 4.4 |
| L2 In1.Cu | solid GND, no tracks (return of all L1 lines) | Cu 0.5 oz | 0.0152 | |
| | core | NP-155F | 0.20 | 4.6 |
| L3 In2.Cu | slow signals, relay coils, low-current rails, 50 ohm stripline (RX return, sample) | Cu 0.5 oz | 0.0152 | |
| | prepreg | 7628 | 0.2104 | 4.4 |
| L4 B.Cu | GND, heat-sink contact (bare copper under the slugs) | Cu 2 oz | 0.070 | |

JLC items for this stack-up (https://jlcpcb.com/capabilities/pcb-capabilities,
read 2026-12-10):
- 2 oz outer on multilayer: offered ("Multi-layer: 1 oz / 2 oz"). Track
  and space 0.16 mm for 2 oz. PTH annular ring for 2 oz: 0.254 mm.
- JLC impedance control is not available with 2 oz outer copper (calculator
  guide: "the calculator only supports 1 oz", wider trace tolerance). The
  board is HF: no line is longer than lambda/20 at 54 MHz (150 mm), so a
  +-15 % impedance error is a small mismatch. Order without impedance
  control; the widths come from our solver.
- Via-in-pad (epoxy filled and capped, POFV): holes 0.15-0.55 mm; on 4
  layers it is a paid option ("POFV for 4-layer PCBs still requires
  charges", https://jlcpcb.com/news/free-via-in-pad-6-20-layer-pcbs-pofv).
  Copper-paste filling is also offered (higher fill conductivity; not
  needed, section 6).

## 3. Net classes, widths and clearances

### 3.1 Impedance (calc/pa_pcb_impedance.py)

| Line | Width | Note |
|---|---|---|
| L1 CPWG 50 ohm, gap 0.25 to L1 GND | 0.295 mm | RF50 (eps_eff 3.14) |
| L1 50 ohm, gap 0.6 (high voltage) | 0.335 mm | RF50_HV (almost microstrip: 0.347) |
| L3 stripline 50 ohm (L2 and L4 GND) | 0.168 mm | long low-level lines |
| L1 microstrip 4.5 ohm | 7.80 mm | PA_RF_OUT bus (Z0 = R_PA) |
| L1 microstrip 6 ohm | 5.72 mm | minimum bus width |

L1 microstrip, low-impedance range: 2 mm 15.1 ohm (0.100 nH/mm,
0.44 pF/mm); 4 mm 8.3 ohm; 6 mm 5.75 ohm (0.039 nH/mm, 1.18 pF/mm);
8 mm 4.4 ohm (0.030 nH/mm, 1.55 pF/mm).

### 3.2 Currents and widths (IPC-2221 external, 2 oz)

RF current flows in the skin depth on the side of the trace that faces
L2. The heating is that of a DC current I x sqrt(t / delta) (t = 70 um;
conservative: the edges and the top also conduct).

| Net | Current (source) | Equivalent DC | Width for dT 10 K | Width set |
|---|---|---|---|---|
| 4.5 ohm side, matched 15 W | 1.83 A rms (sqrt(15 W / 4.5 ohm)) | | | |
| LPF arm, 12-10 m arm 3 | 2.88 A rms, 29.7 MHz, VSWR 3 (`calc/pa_lpf_real.json`) | 6.9 A | 2.17 mm | LPF 2.0 mm (dT about 11 K) |
| LPF arm, 30-20 m arm 5 | 2.84 A, 14.35 MHz | 5.7 A | 1.65 mm | 2.0 mm |
| LPF arm 1, 6 m (4.5 ohm side) | 2.70 A, 54 MHz | 7.5 A | 2.44 mm | LOWZ 2.5 mm |
| LPF arm 1, 160 m | 2.74 A, 2 MHz | 3.4 A | 0.80 mm | 2.5 mm |
| PA_RF_OUT bus | as arm 1 | | 2.44 mm | 5.7-7.8 mm (impedance) |
| Drain PA_D_1/2 | 1.72 A DC (bias limit, high corner) + 1.44 A rms RF | 4.4 A | 1.15 mm | DRAIN 1.8 mm (= lead pad width) |
| PA_VIN_RAW/F, PA_VIN, PA_VDRAIN | 4 A continuous, 7.5 A fuse | | 1.02 mm (4 A), 2.42 mm (7.5 A) | PWR_HI 2.5 mm |
| PA_ANT, PA_LPF_BUS | 0.82 A rms at VSWR 3, 54 MHz | 2.3 A | 0.47 mm | 0.335 mm (dT about 15 K, short) |

The 1812SMS land is 1.48 mm wide: inside a string the part pads limit
the copper, not the track. Keep the LPF connections short.

### 3.3 Clearances

IPC-2221B Table 6-1, B2 (external conductor, no coating): 0.1 mm up to
30 V, 0.6 mm for 31-100 V. Pads have no solder mask, so B2 applies.

| Voltage | Nets | Clearance |
|---|---|---|
| 58 V peak at VSWR 3 (59 V max node in the filters, `pa_lpf_real.json` Vpk) | PA_ANT, PA_LPF_BUS, PA_LPF*_OUT, LPF nodes, island | 0.6 mm |
| Drain: 36 V peak at VSWR 2, TVS clamp above | PA_D_*, PA_FB*_*, PA_CLAMP | 0.6 mm |
| 4.5 ohm side: about 17-20 V peak at VSWR 3 | PA_RF_OUT, PA_LPF*_IN | 0.3 mm |
| Low-level RF, logic, rails | | 0.2-0.25 mm |

### 3.4 Net classes (patterns in `.kicad_pro`)

| Class | Track | Clearance | Via | Nets |
|---|---|---|---|---|
| RF50 | 0.295 (L3 0.168) | 0.25 | 0.5/0.3 | RF_HF_TX_OUT, RF_HF_RX_IN, RF_CPL_IN, PA_PAD_OUT, PA_DRV_IN/OUT, PA_XF_SEC, PA_RX_MID, PA_CPL_SO |
| RF50_HV | 0.335, L1 only | 0.6 | 0.6/0.3 | PA_LPF_BUS, PA_ANT, PA_LPF*_OUT |
| LPF | 2.0, L1 only | 0.6 | 0.8/0.4 | PA_LPF*_N*, _T*, _A* |
| LOWZ | 2.5 (bus 5.7-7.8), L1 only | 0.3 | 1.0/0.5 | PA_RF_OUT, PA_LPF*_IN |
| DRAIN | 1.8 | 0.6 | 1.0/0.5 | PA_D_1/2, PA_FB_1/2, PA_FBL_1/2, PA_CLAMP |
| GATE | 1.0 | 0.25 | 0.6/0.3 | PA_G_1/2, PA_GN_1/2, PA_GDRV |
| ISLAND | 1.0 | 0.6 | (no via) | PA_ANT_SH |
| PWR_HI | 2.5 | 0.25 | 1.0/0.5 | PA_VIN_RAW, PA_VIN_F, PA_VIN, PA_VDRAIN, PA_DF_1/2 |
| PWR | 0.5 | 0.2 | 0.6/0.3 | GND, PA_3V3, PA_5V, PA_V8, PA_V8_DRV, PA_FAN_N, relay coils |
| Default | 0.2 | 0.2 | 0.5/0.3 | all other nets |

`.kicad_dru` adds: the width rules per layer (RF50 on L1 / L3,
RF50_HV, the PA_RF_OUT bus 5.7-7.8 mm), "RF50_HV, LPF and LOWZ only on
L1", the island rules, the heat-sink rules and the JLC drill rules
(section 4). The PA_DF_1/2 nets also go to the INA240 pins: the 2.5 mm
class width is the router default there, not a DRC minimum.

## 4. JLCPCB rules (multilayer, 2 oz outer)

| Item | JLC | Board setting |
|---|---|---|
| Track / space, 2 oz | 0.16 / 0.16 mm | min 0.16; Default 0.20 / 0.20 |
| Via hole / pad | 0.15 / 0.25 min; 0.2-0.25 hole with pad < 0.45 costs more | min 0.3 / 0.5 |
| Via-in-pad | POFV, hole 0.15-0.55, paid on 4 layers | all vias filled and capped (board setup) |
| Via hole to hole | 0.20 | 0.20 |
| PTH pad hole to hole | 0.45 | 0.45 |
| PTH hole to copper | 0.28 min, 0.35 preferred; inner 0.30 | 0.28 / 0.30 |
| PTH annular ring, 2 oz | 0.254 | 0.25 |
| Copper to edge | 0.20 | 0.30; 0 for the RJ45 and XT60 faces |

## 5. Floor plan

Board-local mm (x right, y down). Right edge: the four ports to the main
board, in the order of the main board left edge, at the y of their
partners (read from `../main/floorplan.json`, boards aligned at the
top). Left edge: XT60. Bottom edge: final stage and heat sink. Top
edge: antenna island.

```
x: 0    15  31  46   65         94          123.5        152         190
   +H1--+---+---+----+----------+-----------+------------+-H2--------+ y 0
   | PA_LPF_BUS (50 ohm, top) ----------------------------> K6001    |
   | K5014 ...                                  K5002 (out)| [J6002]  J6001 y 15
   |6 m |12-|17-|30-20| 60-40 m  |   80 m    |   160 m    |  island  |
   |    |10 |15 |     |          |           |            | 06 T/R + |
   |  05 LPF bank [can], strips with GND walls             | coupler  |
   |  (HF far from the feed and from the driver)           |    J6003 y 48
   |    |   |   |     |          |           |            +----------+ y 56
   |    |   |   |     |          |           |            | 07 MCU   |
   |    |   |   |     |          |           |            | RS-485   J7001 RJ45
   |    |   |   |     |          |           |            | decoder  | (y 72.8)
   | K5013 ...                                  K5001 (in) +----------+ y 99
   | <---------- PA_RF_OUT bus (4.5-6 ohm) -------- feed   | 02 drv   J2001 y 103.6
   +--------------------------+----------------------^-----+----------+ y 114
   | 01 Power                 |HS1  L3002 [Q3001]NTC[Q3002] L3004 HS2| 04 bias |
   |J1001 XT60  F1001  FETs   |       03 Final (heat sink) |          |
   |  LM317 x2   J7003 J7004  |HS3 HS5    T2001     HS6  HS4|         |
   +H3------------------------+----------------------------+------H4--+ y 150
                             x 78  heat-sink outline x 80-164
```

Signal flow: J2001 -> driver (02) -> PA_DRV_OUT (L1 CPWG) -> T2001 at
the gates -> Q3001/Q3002 -> DC blocks -> PA_RF_OUT bus (feed at the
160 m end) -> input relay -> filter strip (upward) -> output relay ->
PA_LPF_BUS (top, 160 m end at K6001) -> K6001 -> PA_ANT -> J6002.

| Region | Sheet | Rectangle (x0, y0, x1, y1) | Area mm2 | Courtyard mm2 | Fill | Can |
|---|---|---|---|---|---|---|
| 05 LPF bank | 05 | (0, 0, 152, 114) | 17 328 | 9 745 | 56.2 % | yes, inner wall per strip |
| 06 T/R + coupler | 06 | (152, 0, 190, 56) | 2 128 | 641 | 30.1 % | yes; the frame stays off the island |
| 07 MCU, RS-485, band decoder | 07 (+ U5001/U5002 of 05) | (152, 56, 190, 99) | 1 634 | 963 | 58.9 % | no |
| 02 Driver | 02 | (152, 99, 190, 118) | 722 | 223 | 30.9 % | yes |
| 04 Bias | 04 (shunts and INA240 in 03) | (152, 118, 190, 150) | 1 216 | 532 | 43.8 % | no |
| 03 Final | 03 (+ 204 mm2 of 04) | (78, 114, 152, 150) | 2 664 | 1 177 | 44.2 % | no |
| 01 Power | 01 (+ fan, NTC connectors) | (0, 114, 78, 150) | 2 808 | 1 151 | 41.0 % | no |

LPF strips (x ranges; input relay at y 104 rot 0, output relay at y 16
rot 180):

| Strip | x | Courtyard mm2 | Fill | Relays in / out |
|---|---|---|---|---|
| 6 m | 0-15 | 804 | 47.0 % | K5013 / K5014 |
| 12-10 m | 15-31 | 1 021 | 56.0 % | K5011 / K5012 |
| 17-15 m | 31-46 | 706 | 41.3 % | K5009 / K5010 |
| 30-20 m | 46-65 | 1 245 | 57.5 % | K5007 / K5008 |
| 60-40 m | 65-94 | 1 977 | 59.8 % | K5005 / K5006 |
| 80 m | 94-123.5 | 2 034 | 60.5 % | K5003 / K5004 |
| 160 m | 123.5-152 | 1 958 | 60.3 % | K5001 / K5002 |

Connectors and fixed parts:

| Ref | x | y | Rot | Note |
|---|---|---|---|---|
| J6001 | 184.5 | 15.27 | 0 | RX return, to main J301 (same y) |
| J6003 | 184.5 | 48.0 | 0 | coupler sample, to main J1102 |
| J7001 | 177.4 | 72.76 | 90 | RJ45 to main J1101 (rot 90 against 270: the same jack centre as y 63.87 on the main board) |
| J2001 | 184.5 | 103.64 | 0 | drive in, from main J501 |
| J6002 | 164.0 | 10.0 | 0 | antenna, on the island (top edge) |
| J1001 | 16.6 | 136.0 | 90 | XT60, mating face on the left edge |
| Q3001 / Q3002 | 114 / 130 | 131.0 | 90 | gate down, drain up, 16 mm apart |
| R7010 | 122.0 | 131.0 | 90 | NTC between the slugs (section 6.4) |
| H1-H4 | 4 / 186 | 4 / 146 | | M3 corners, GND |
| HS1-HS6 | (85, 118) (159, 118) (85, 145.5) (159, 145.5) (100, 145.5) (144, 145.5) | | | M3 heat-sink clamps, GND |

Vertical SMAs are not edge parts: the coax pigtails start 5.5 mm inside
the edge. The main board connectors keep their positions; if the main
board moves them, run `mkpcb.py` again (it reads `../main/floorplan.json`).

### 5.1 LPF bank: order, buses, coupling

- Bus rule: the selected filter sees the bus as a matched line from the
  feed to its tap, plus an open stub from its tap to the far end. Put the
  feed (and on the output, K6001) at the LOW-band end and 6 m at the far
  end: the stub of each band then holds only the strips of higher bands,
  which are short at its own frequency.
- Input bus PA_RF_OUT: L1 microstrip with Z0 near R_PA (5.7-7.8 mm,
  4.5-6 ohm) under the input-relay row, fed by the drain DC blocks at
  x about 122. Stub estimate (C = 1.55 pF/mm, feed at x 122): 6 m 25 pF
  (16 mm toward 160 m), 12-10 m 49 pF, 17-15 m 73 pF, 30-20 m 99 pF:
  3.8-4.4 % susceptance against 1/4.5 ohm; 160 m and 80 m 1-2 %. The
  6 m path is about 115 mm of the 4.5-6 ohm line (15 degrees at 54 MHz).
  A narrow bus would be worse: with the 6 m filter next to the feed, a
  2 mm bus gives a 50 pF stub toward the low bands. The alternative
  (feed at x 138 at K5001) removes the 16 mm stub and adds 16 mm to every
  path. Add the bus to the board netlist of `bench_pa_lpf` (open item).
- Output bus PA_LPF_BUS: 50 ohm, 0.335 mm, 0.6 mm gap, along the top
  above the output relays to K6001. 6 m: 158 mm matched, no stub.
- In a strip: the parts of one string end to end on one axis (DECISIONS
  6, repeatable mutual inductance). Consecutive arms of one filter at
  90 degrees to each other, or one string length apart with the shunt
  capacitors between them. Toroid fallback (THT, DNP) beside its string
  with the 2512 link.
- Between strips: a can inner wall with a GND via fence (pitch <= 5 mm)
  on each strip border; string axes of neighbouring strips at least
  10 mm apart. The highest bands (6 m, 12-10 m) are at the far left, more
  than 150 mm from the driver input.
- Input bus (bottom) and output bus (top) are about 95 mm apart.

### 5.2 Antenna island (DECISIONS.md 6.2)

- Island copper (PA_ANT_SH, F.Cu zone, priority 10): (157, 3)-(171, 17)
  around the J6002 legs. Rule area `ISLAND_J6002_KO` (156, 2)-(172, 18)
  on L2, L3 and L4: no track, no via, no pour. DRC rules: no GND track or
  via and no via of any net in the island area; 0.6 mm from the island
  to other nets.
- The four 1.6 ohm shunts R6001-R6004 bridge the island edge on the
  K6001 side, symmetric to the PA_ANT track (the return current then
  enters the island along the line). C6002 (8.2 pF, PA_ANT sample) at
  the PA_ANT track outside the island.
- The island and J6002 are outside the heat-sink outline. Corner hole H2
  is about 11 mm from the island edge. Enclosure: no contact to the island, the J6002 legs on
  the bottom or the J6002 body (short pigtail to an isolated bulkhead).

### 5.3 Other placement rules

- Driver (02): J2001 and the PHA-13HLN+ at the right edge, 24 mm and a
  can wall from the 160 m strip (lowest field frequency). T2001 sits in
  region 03 between the gates; the 50 ohm PA_DRV_OUT line runs on L1
  CPWG from U2001 to T2001 (about 50 mm). Gain input to antenna is 44 dB:
  keep the drive line away from PA_RF_OUT and the drains.
- MCU and RS-485 (07): about 40 mm and the region 06 can wall from the
  island edge; about 50 mm from the drains. RJ45 shield (PAIF_SHIELD) to GND only
  through its 0 ohm / 1 nF on sheet 07.
- Power (01): the XT60 -> fuse -> FETs -> shunts -> chokes path is on L1
  (PWR_HI, 2.5 mm or pour), along the bottom band, not under the LPF.
- Final (03): chokes beside the devices, DC blocks and the clamp diodes
  above the drains, gate networks and T2001 below the gates. Keep both
  device halves mirror-symmetric about x = 122.

## 6. Heat path

### 6.1 Via farm (`mkpcb.py --viafarm`)

Per device (pad 3, slug land 6.3 x 9.5 mm, net GND):

| Item | Value |
|---|---|
| Via | 0.30 mm drill, 0.50 mm pad, through, epoxy filled and copper capped (POFV), via-in-pad |
| Grid in the slug land | 10 x 15 at 0.60 mm pitch (hole edge to edge 0.30 mm, JLC min 0.20): 150 vias |
| Side columns | 2 x 2 x 15 at 3.85 and 4.45 mm from the slug centre (GND copper under the body, 0.9 mm from the gate and drain lands): 60 vias |
| Total | 210 vias per device, 420 on the board (in a locked group VIAFARM_Qxxxx) |
| Bottom | bare B.Cu (mask opening) 12.5 x 11 mm per device, GND only (rule areas HS_EXPOSED_Q3001/2) |

### 6.2 Thermal resistance estimate (per device, junction to heat sink)

One via barrel: R = t / (k A), t = 0.79 mm, k = 398 W/(m K), A = pi x
plating x (0.30 - plating). Epoxy fill and the FR-4 between the vias
are ignored (FR-4 in parallel: 48 K/W).

| Item | Worst | Best | Source |
|---|---|---|---|
| RthJC | 1.30 | 1.30 | AN1294 maximum (DECISIONS 6.1) |
| Solder slug to land | 0.035 | 0.035 | SAC305, 70 um, 35 mm2 effective (68 % paste, voids) |
| Vias | 0.83 (150 in pad, 18 um plating: 124.5 K/W each) | 0.51 (25 um plating: 91.9 K/W each, side vias 50 % effective) | calculation |
| Bottom copper spreading + grease 50 um, 3 W/(m K) | 0.17 | 0.17 | ESTIMATE |
| Heat-sink base spreading | 0.20 | 0.20 | ESTIMATE |
| Junction to heat sink | 2.54 | 2.22 | |

Budget of `bench_pa_thermal`: 3.5-3.8 K/W. Margin 1.0-1.6 K/W
(20-40 K at 20-26 W per device). Agrees with the ST test-board value
of 2.5 K/W (DECISIONS 6.1). The JLC hole plating thickness is not
stated on the capability page: 18 um is the assumption for the worst
case.

### 6.3 Heat sink, clamp holes, fan

- Heat sink under the board, at GND (the slug is the source): no
  insulating pad, thermal grease. Outline on the board: (80, 114.5)-(164,
  150) (rule area HEATSINK): no THT lead other than GND inside (DRC), so
  the fan connector J7004, the external-NTC header J7003, the fuse
  holder, XT60, toroids and SMAs stay outside. The heat sink may
  overhang the bottom edge.
- Six M3 plated holes (GND) clamp the 0.8 mm board to the heat sink:
  HS5/HS6 below the chokes, about 20 mm from the slug centres, HS1-HS4
  at the outline corners. Use washers under the screw heads; tighten from the
  middle (HS5, HS6) outward.
- Heat sink with fan: Rsa <= 0.35 K/W (0.4 K/W limit, bench_pa_thermal)
  for about 48 W. Fan on the heat sink, cable to J7004 (rated for 15 V,
  DECISIONS 6.2).
- LM317 U1001/U1002 (tab = output, not GND): copper pour on L1 and L4 at
  the right end of region 01; the bottom pour stays under solder mask
  (no contact to the heat sink).

### 6.4 NTC R7010 on the device copper

- Position: between the two slugs (x 122), in the 3.5 mm strip between
  the two exposed areas; F.Cu GND pour around it (pads in a cut-out,
  0.2 mm), L2 GND solid below. Leads 0.2 mm wide on L1 for the first
  5 mm (small heat loss along the leads), vias at y <= 124 (outside the
  exposed areas), then L3 to the MCU and the LM339.
- WARNING (open item 1): on the device copper the NTC reads about the
  slug-land temperature, not the heat-sink temperature. ESTIMATE (the
  strip between the slugs has no via of its own, so it follows the land): T_NTC - T_heat
  sink = P x (vias + bottom + base spreading) = 20.5-25.6 W x 1.06-1.20
  K/W = 22-31 K. The 52.5 C trip (sheet 04) assumes NTC = heat sink: it
  would open at a heat-sink temperature of about 22-31 C, that is at an
  ambient of about 10 C in continuous class A transmit at 13.8 V.

## 7. Open items

1. NTC position against the trip value (section 6.4): either (a) keep
   R7010 on the device copper and raise the trip by the board drop
   (about +25 K; then Tj at the trip must be computed again with the
   measured drop), or (b) put R7010 next to a clamp hole (HS5) on GND
   copper with its own via field to an exposed bottom area under the
   screw: then it reads the heat sink (+2-4 K) as `bench_pa_thermal`
   assumes. The schematic note (sheet 07) and DECISIONS 6.2 say "device
   copper"; the bench says heat sink. Decide before placement.
2. Model the PA_RF_OUT bus (4.5-6 ohm line, 115 mm, stubs of section 5.1)
   and the relay pads in the `bench_pa_lpf` board netlist; check RL and
   A2 on 6 m and 12-10 m.
3. Toroid footprints over their strings (section 1): about 2 500 mm2 less.
4. Heat-sink part (size, fan, M3 tapped holes on the HS1-HS6 pattern)
   and its Rsa from a data sheet.
5. JLC: confirm POFV on JLC04082H-7628 with 2 oz outer and 420 vias of
   0.3 mm in pads (quote); confirm the hole plating thickness.
6. Shield cans (LPF bank with 6 inner walls, T/R + coupler, driver):
   frame footprints and via fences are not on the board yet.
7. RJ45 (RC01937) and XT60PW-M faces on the edges: check the overhang
   against the drawings.
8. `hardware/lib/xqsdr.pretty/L_Toroid_T50_Vertical.kicad_mod` has a
   Turkish description: the repository language is English.
