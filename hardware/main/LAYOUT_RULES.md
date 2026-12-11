# Main board layout rules

Rules found during placement. They add to the net classes and the
custom rules in `xqsdr_main.kicad_dru` and to the length groups in
`hardware/TIMING.md`.

## HF RX band modules (sheet 03)

Each band module is a relay with its ladder filter below it
(`tools/kicad_live/place_hfrx.py`). The relay pins are: 14 = filter input
(bottom left), 24 = filter output (bottom right), A1/A2 = coil (top).

1. The filter starts at pin 14 and ends in the bottom row of the module.
   The connection from the last filter part back up to pin 24 (16-22 mm)
   is a stripline on L3, with the solid GND of L2 between it and the
   filter parts on L1. Do not route it on L1 or L6. Via down at the last
   filter part, via up at pin 24.
2. The parts on the input port net and the parts on the output port net
   of a module stay at least 2 mm apart on L1 (about 0.05-0.08 pF, about
   60 dB at 50 MHz)
   (`tools/kicad_live/check_modules.py` checks it).
3. Neighbouring inductors of a module are at 90 degrees to each other
   (signal order alternates 0 / 90 degrees). No two inductors of one
   module lie parallel closer than 3 mm.
4. Each shunt part has its GND end away from the signal line, with room
   for one GND via (0.6 mm) at that end. One via per shunt, placed at the
   pad, into the L2 GND.
5. Control above, RF below: the coil resistors sit in a strip above the
   relays at the A1 pin (top left) of their relay; the driver U303 sits
   at the right end of the band relays (between K306 and K307): its
   control inputs come from the FPGA side, the coil lines run left along
   the top strip. The relay cascade nets (HFRX_CI*, HFRX_CO*) run between the
   relays on L3/L4.
6. The LW/MW output (HFRX_BL_O) runs from the K311 module to K312 at the
   right end on L3 (low frequency; length is not critical).

## Region changes during placement (2026-12-11)

- Board 200 x 180 mm (user, 2026-12-11): after 200 x 158, WB RX +12 mm
  (left column under WB RX and right column under the FPGA region moved
  down) and +10 mm at the bottom edge (bottom regions taller; H3, H4,
  J201 moved with the edge).
- Before that, widened live to 200 x 158 mm: twice +10 mm on the right side
  (all parts right of the HF RX region moved together), +10 mm and then
  +8 mm at the bottom. The last +8 mm: left of x 99.87 (local) all parts
  under the WB RX region moved down (WB RX 45.7 mm high), right of it
  all parts under the FPGA region moved down (FPGA region 8 mm taller).
- HF RX region 38.5 mm high (was 30.5 mm), plus 4.5 mm over the ADC for
  the anti-alias filter. WB RX and ADC tops moved down.
- `floorplan.json` is the source of truth for the regions from now on;
  `mkpcb.py` only builds a fresh board.

## Ladder style (2026-12-11)

- Series parts on the line, all shunt stacks on one side (below the line,
  GND end down with room for a via). Part gap 0.4 mm, row gap 0.4 mm.
- The HF anti-alias filter starts at K312 pin 11 and runs left to right;
  its output ends at the right end of the HF RX region, next to the ADC
  input transformer T403.

## ADC block (tools/kicad_live/place_adc.py)

- T403 right of the AAF output (primary at the left), U401 under it with
  the VINA pins under the T403 secondary; series resistors, differential
  capacitor and clamps in a 2.4 mm band between T403 and U401.
- Channel B: K401 (rot 180, pole 1 common towards T402) -> T402 -> VINB.
  The K401 inputs (IF_RX_AMP, RF_CPL_IN) come from the left on L3.
- Data series resistors at their pins (right side: two columns, bottom:
  two rows); the data lines run down to the FPGA.
- Both transformer secondaries are swapped in the schematic (dot to the
  N side, gen_04_adc.py swap_sec): both channels are inverted the same
  way (no effect on reception) and P/N do not cross on the board.
- R420 (AAF output termination) at the T403 primary, inside the fence
  tab; the AAF column ends 1.6 mm earlier for it and the wall.
- K312 rot 180: pin 11 (AAF input) faces the AAF.
- Known compromise (one-side assembly): the 1V8_A capacitors sit 3.5-8 mm
  from the supply pins (all on the U401 top edge with the inputs); each
  gets its own via to the plane. VREF and VCM capacitors are in the
  middle of the input band, at the pins.
- The ADC block starts 1.0 mm under the region top: room for the shield
  wall between the HF anti-alias filter and the ADC.
- Shield fence 04 is fitted to the placed parts (wall centre 1.1 mm out
  of the courtyards, tab over T403): tools/fences/regions.py, footprint
  ShieldFence_Region04_ADC, outline on User.1 (draw_regions.py).
