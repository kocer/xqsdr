# Schematic generator and simulation rules

All sheets follow these rules. `main/gen_02_clock.py` is the reference sheet.

## Sheet generators

- One file per sheet: `<board>/gen_NN_name.py`. It starts with
  `from board import sheet, write` and `s, b = sheet("NN_name")`.
- `b.ic(lib_id, value, {pin: net}, fp=..., fields=...)` places one unit of a
  symbol. Every pin of the unit must be in the map: a net name, `"GND"` or
  `"NC"`. A missing or unknown pin stops the build.
- `b.two(kind, value, net1, net2, fp=..., fields=...)` places R, C, L, FB or D.
  For D, net1 is the cathode (pin 1 = K).
- `b.decouple(rail, ["100n", "10u"])` adds one capacitor per value.
- Net names: upper case and underscores, as in `CONNECTIONS.md` section 5.
  Nets that leave the sheet must use the names in `CONNECTIONS.md`. Local nets
  start with the block name (for example `HFRX_`).
- References are numbered per sheet automatically (sheet 03: R301 ...).
- Each part has `fields={"LCSC": "...", "MPN": "..."}`. A part without an
  LCSC code is a part that JLCPCB cannot assemble.
  - R, C, L and FB: on the main board `board.py` sets `b.auto_parts`, and
    `b.two()` gets a missing code from `common/passives.py` (value, package,
    C0G for 1 nF and less, voltage rating 2 x the voltage in the net names,
    1 % resistors; JLC basic parts first, then codes already on a board).
    The selection is stored in `common/passives.json`. Filter parts keep
    the codes of the calc JSON files.
  - Connectors that are fitted by hand get `Assembly=hand` and an MPN, no
    LCSC code (`blocks.HAND_FIT`: SMA edge-mount, pin headers).
  - Test points (`Connector:TestPoint`, pad only) are not in the BOM.
  - `common/bom_check.py` fails on a fitted part without a code and without
    `Assembly=hand`.
- Each value comes from a calculation or a datasheet. Write the source in the
  module docstring or in a comment above the block. Filter values come from
  `calc/filters_final.json` (read the file, do not copy numbers by hand).
- Package rules: 0402 for decoupling and signal passives, 0603 or larger for
  1 µF and up, C0G for all capacitors in signal filters and RF paths,
  voltage rating at least 2 x the working voltage.
- RF connectors: `Connector:Conn_Coaxial`, footprint
  `Connector_Coaxial:SMA_Amphenol_132289_EdgeMount` (main board, 1.6 mm).
  The PA board (0.8 mm) uses vertical through-hole jacks, footprint
  `xqsdr:SMA_Amphenol_132134_Vertical_BWSMA-KE-Z001` (132134 land pattern with 1.5 mm leg holes, `pa/pa_common.py`).
- Build: `main/build.sh` (all sheets, KiCad canonical form, ERC report in
  `main/erc.rpt`, then `common/fp_pin_check.py`). A sheet is complete when
  ERC shows no error that belongs to that sheet and fp_pin_check shows no
  failure.
- Symbol pin numbers must be the footprint pad numbers. ERC does not check
  this: a symbol with pins 1-8 on a footprint with pads A1, A2, 11 ... 24
  (G6K-2F-Y) has no copper connection and ERC is clean.
  `common/fp_pin_check.py` compares each placed part with its footprint.

## Simulation models

- Every IC symbol gets the KiCad simulator fields, so that the netlist export
  gives an `X` instance:

      fields={"Sim.Device": "SUBCKT",
              "Sim.Library": "../sim/models/<family>.lib",
              "Sim.Name": "<SUBCKT_NAME>",
              "Sim.Pins": "1=IN 2=GND 3=EN 5=OUT"}

  Pins that the model does not need can be left out of `Sim.Pins`.
- Models are behavioural ngspice subcircuits in `sim/models/<family>.lib`.
  Each model has a header comment: the datasheet document number and
  revision, and the table or figure that gives each parameter. Model what the
  board-level simulation needs: input and output impedance, gain or transfer,
  output current limit, quiescent current from each supply pin, start-up
  delay, enable logic. Use vendor SPICE models where they exist and ngspice
  accepts them.
- Two-terminal parts with a non-numeric value (ferrite beads, crystals) need
  `Sim.Device`/`Sim.Params` fields or a subcircuit.
- Connectors and test points: `sim=False` in `b.ic(...)`.

## Benches

- `sim/sim.py` exports the netlist of the complete board and runs a bench.
  A bench is a Python file `sim/bench_<block>.py` that adds sources, loads and
  analysis lines, and calls `sim.check()` with limits from the datasheet or
  from `DECISIONS.md`.
- A block bench drives and probes only the nets of its block, but the netlist
  is always the complete board. Thus the loading of other blocks is included.
- Each bench prints PASS/FAIL lines and exits with status 1 on a failure.
  `sim/run_all.sh` runs all benches.

## Nets to the FPGA

Each sheet that connects to the FPGA writes `main/nets/NN_name.json`:

    {"nets": [
      {"net": "ADC_D0", "dir": "in", "bank_v": 1.8, "clock": false,
       "group": "adc_data", "note": "AD9251 D0, DDR on DCO"},
      ...]}

`dir` is seen from the FPGA (in, out, inout, od = open drain). `bank_v` is the
required VCCIO. `clock: true` asks for a clock-capable ball. `group` keeps
related nets in one bank. The FPGA sheet generator reads all files and assigns
the balls. A net that is in no file stays unconnected at the FPGA and the
check reports it.

Optional fields: `pull` (up, down, none: .lpf PULLMODE), `drive` (mA) and
`slew` (SLOW, FAST) for outputs (.lpf DRIVE, SLEWRATE; nextpnr sets DRIVE
only on 3.3 V pins), `ball` (fixed ball), `pwrup_high` (true/false: the net
can be high before the FPGA is configured; else inferred from `pull`, the
note and `dir`). `fpga_pinmap.py` fails when a safety output (bias-tee or
regulator enable) shares an A/B or C/D ball pair of banks 2, 3, 6, 7 with
a net that can be high before configuration (FPGA-DS-02012 v3.4 3.6).
`gen_09_fpga.py` runs last in `build.sh`, after all nets files.

## Part census

JLCPCB charges a setup fee for each different extended part in an order.
`common/part_census.py` exports the BOM of each board, queries JLCPCB for
each LCSC code and prints the number of extended codes, the fee and the
codes grouped by part kind, and the values that use more than one code.
Before a new part number goes into a generator, look for the same value on
the board or in the JLC basic library. Filter part merges are made in
`calc/merge.py` (see `calc/FILTERS.md` section 7).

## Parallel work

- `main/build.sh gen_NN_name.py` builds only the given generators. A lock
  serialises builds.
- The root sheet and the sheet UUIDs are deterministic (`mkproject.py`).
- Do not commit. Leave the files in the work tree.

## Model writing traps

- ngspice node names are not case sensitive. An internal node `en` is the
  same node as a pin `EN`. Start every internal node name with `int_`.
- The output pin of a regulator subcircuit is called `OUT`. The harness
  uses this name to find rails that a regulator drives.
- `GND` is a ground alias in ngspice. A subcircuit pin called `GND` is
  connected to global ground.
- Reverse paths (2026-12-10): the LDO models (TPS7A20, TLV757P, LP5907)
  have the pass-device body diode (parameter `BODY`; the main board sets
  `BODY=1` in Sim.Params, the default 0 keeps the PA models unchanged),
  and the buck models (TPS62A02, TPS62933) conduct backwards in dropout
  and have the FET body diodes. When a bench replaces a regulator output
  with an ideal stub source, `sim.py` sets `BODY=0` on that regulator and
  opens its OUT-to-IN bypass Schottky (D1N5819WS): else the stub would
  feed the unpowered input. A `.model` used with an `area=` instance
  parameter must be global (outside the `.subckt`), and the area must be
  given as `area={...}` (a positional area fails in ngspice here).
