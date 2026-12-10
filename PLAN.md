# Schematic and simulation plan

Goal: complete schematics for both boards (main and PA). Each block and the
complete system are simulated. The PCB layout starts only after the schematic
passes all checks. The decisions are in `DECISIONS.md`. This file gives the
work order and the method.

## Method

- Python generators write the KiCad 10 schematic (`hardware/<board>/gen_*.py`,
  with `hardware/common/schlib.py`). Each value is traceable to the calculation
  that produced it.
- Each symbol has `Sim.*` fields. The KiCad netlist export
  (`kicad-cli sch export netlist --format spice`) goes directly to ngspice. Thus
  the simulated circuit is the schematic itself, not a separate copy.
- Integrated circuits without a vendor model get a behavioural model in
  `hardware/sim/models/`: input and output impedance, gain, noise, IP3 and
  supply current from the datasheet. Each model states its datasheet source.

## Simulation levels

| Level | Tool | Verified items |
|---|---|---|
| Block | ngspice (from the schematic) | Filter response with tolerance Monte Carlo, LNA and preamp stability, bias, power supply, PA |
| RF above 100 MHz | scikit-rf (vendor S-parameters) and openEMS | Sub-band filters, switches, 50 Ω lines, 0 Ω selector pads |
| Magnetic | FastHenry | Air-core strings in the PA LPF (mutual inductance) |
| Complete system | ngspice, one netlist (both boards and the cables) | Power-up sequence, current budget, HF RX and TX chain end to end, PA control and protection |
| Digital | Verilator, iverilog, yosys gate level | FPGA pin map against the schematic, ADC, DAC, FX3 GPIF and SPI interface timing |
| System | Python (cascade, spur and image) | WB chain NF, IP3 and image rejection, frequency plan, LO spur map |

## Checks on each build

ERC with 0 errors, reference collisions, pin-by-pin interface check (main board
to PA cable), FPGA bank voltage against the connected part, decoupling on each
supply pin of each IC, DC block on each RF line, BOM against JLC stock
(`jlc.py`), number of different extended parts (setup fee).

## Work items

- [x] S0 infrastructure: generator, symbol generator and checkers in English, Sim fields
- [x] S0 tools: scikit-rf, openEMS, FastHenry, cocotb
- [x] S1 connection specification (`hardware/CONNECTIONS.md`): sheets, net names, FPGA pin map, cable between the boards
- [x] S2 symbols: missing ICs from the datasheet pin tables, with a cross-check
- [x] S3 main board sheets and block simulations
  - [x] 01 power (USB-C, DC, TPS2121, bucks, LDOs, sequence)
  - [x] 02 clock (SiT9365, LMK00105, TCXO, GPS)
  - [x] 03 HF RX front end (protection, 6 BPF, PE4312, PHA-13LN+, anti-alias LPF, balun)
  - [x] 04 ADC (AD9251)
  - [x] 05 DAC and HF TX output (AD9744, reconstruction filter)
  - [x] 06 WB RX (bias-tee, LNA, 7 sub-bands, 2nd LNA, LTC5510, IF BPF, IF amplifier)
  - [x] 07 WB TX (LTC5510, 4 sub-bands, PHA-1+)
  - [x] 08 LO (2x MAX2871)
  - [x] 09 FPGA (ECP5 banks, configuration, JTAG)
  - [x] 10 USB 3 (FX3, USB-C, crystal, flash)
  - [x] 11 PA interface (RJ45, RS-485, PTT interlock, coupler input, relay)
- [x] S4 PA board sheets and block simulations
  - [x] Power and protection, bias servo, driver, final stage and transformer, LPF bank (7), T/R, coupler, MCU and RS-485
- [ ] S5 complete system simulation (both boards in one netlist)
- [x] S6 digital: pin map check and interface simulations (hardware/TIMING.md)
- [ ] S7 independent review rounds, close all findings (rounds 1-3 done; round 3 RF fixes in work; datasheet batch review with the Claude API before the order)
- [ ] S8 part census and value merge: count the different extended parts on
  both boards (JLCPCB setup fee about 3 USD each), replace values with JLC
  basic parts or with values already on the board where the filter and bias
  margins allow it, re-run the affected filter Monte Carlo and benches

## Layout phase (started 2026-12-10)

- [x] L0 board skeletons: main 165 x 120 mm 6 layers (hardware/main/mkpcb.py),
  PA 4 layers 0.8 mm (hardware/pa/mkpcb.py), stackups, rules, floor plans
- [x] L1 reference and UUID lock (hardware/common/reflock.py)
- [x] L2 live placement tool (tools/kicad_live, KiCad IPC API)
- [ ] L3 footprint import (F8) and placement, main board then PA board
- [ ] L4 routing; length groups from hardware/TIMING.md
- [ ] L5 shield fences and clips at the final region positions (tools/fences)
- [ ] L6 EM extraction after placement, then final filter values
  (calc/EM.md): GHz LC filters lc_1580 / lc_1690 (pad capacitance moves
  the pass band about 220 MHz down with default pads; use small pads and
  the EM-derived values); PA 12-10 m and 6 m LPF capacitors with the
  coupled inductance matrix of the real string positions
  (calc/em/pa_strings.py); tolerance Monte Carlo on both
- [ ] L7 DRC, JLC DFM check, stock reservation, quote

