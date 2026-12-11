# Complete-system simulation (PLAN.md S5)

Both boards and the cables between them in one ngspice netlist. The
circuit is the two KiCad schematics (kicad-cli export), not a copy.

RESULTS: section 5. FOUND PROBLEMS AND FIX PROPOSALS: section 6.
SNAPSHOTS AND RE-RUNS: section 7.

## 1. Files

| File | Content |
|---|---|
| `system.py` | Netlist builder (export, rename of the PA nets, cables), outside world (FPGA pins, PA MCU pins, DAC drive), runner, waveform helpers, TX operating-point cache (`settle`) |
| `scen_a_power.py` | a: power-up of both boards |
| `scen_b_tx.py` | b: transmit on 20 m and 6 m (`tx`); d3: antenna open / short (`ant`) |
| `scen_c_control.py` | c: T/R switching (`tr`); d1: cable unplugged (`unplug`); d2: PA supply loss (`vin_open`, `vin_short`); e: ground offset (`gnd`) |
| `scen_e_ground.py` | e: ground network between the boards, then the `gnd` system run |
| `out/` | decks, logs, waveform tables, JSON results (not in git) |

Run (each script runs one ngspice process at a time; run at most two
scripts in parallel; the long ones in the background):

    cd hardware/sim/system
    XQSDR_SYS_WORK=/tmp/s5 python3 scen_a_power.py          # 2 cases, about 4 min each
    python3 scen_c_control.py tr unplug vin_open vin_short  # about 1.5 min each
    python3 scen_e_ground.py                                # needs scen_c tr first
    python3 scen_b_tx.py tx 30-20m 6m                       # settle + 6 RF runs per band
    python3 scen_b_tx.py ant 30-20m 6m                      # needs scen_b tx first
    python3 scen_b_tx.py fs50 30-20m                        # 0 dBFS, waveforms (P7)

`XQSDR_SYS_REUSE=1` reuses the netlists already exported into
`XQSDR_SYS_WORK` (one snapshot for a set of runs).

`XQSDR_SYS_WORK` is the directory for the kicad-cli netlist exports
(default `out/`).

The scripts only add files under `hardware/sim/system/`. They import
`sim.py` (fix, stub_rails, body_off, check), `pa_bench.py` and
`bench_power.py` (loads) read-only.

## 2. Method

1. `kicad-cli sch export netlist --format spice` for `main/xqsdr_main` and
   `pa/xqsdr_pa`, then `sim.fix()` (0 ohm links, unmodelled parts). DNP
   parts are removed if the export contains them.
2. The PA netlist is renamed: every net gets the prefix `PB_`, every
   element name gets `pb` after the type letter (`R2001` -> `Rpb2001`),
   and the `.model` names that the PA netlist defines get `__pb`. `GND`
   stays the global ground. Thus the nets with the same name on the two
   boards (`RF_HF_TX_OUT`, `PA_PTT_A`, ...) connect only through the
   cable models. Main-board nets keep their names.
3. Cables (`system.cables`, CONNECTIONS.md 6):

   | Link | Main board | PA board | Model |
   |---|---|---|---|
   | HF TX drive coax | J501 `RF_HF_TX_OUT` | J2001 `PB_RF_HF_TX_OUT` | 1.0 m, 50 ohm, 10 LC sections/m, series R for the loss |
   | RX return coax | J301 `RF_HF_RX_IN` | J6001 `PB_RF_HF_RX_IN` | same |
   | Coupler sample coax | J1102 `RF_PAIF_CPL_J` | J6003 `PB_RF_CPL_IN` | same |
   | RJ45 pins 1, 2, 3, 6, 7, 8 | `PA_RS485_A/B`, `PA_PTT_A/B`, `PA_INTLK_SRC/RET` | `PB_` + same | 2.0 m, 50 ohm per conductor (100 ohm pair), 0.084 ohm/m, 4 sections |
   | RJ45 pins 4, 5 (GND) and coax shields | GND | GND | common node; offset source `int_gpa` (below) |
   | RJ45 shield | `PAIF_SHIELD` | `PB_PAIF_SHIELD` | 0.05 ohm + 1 uH |

   The PA end of each conductor has a VCVS in series with the value
   `V(int_gpa)`: the ground of the PA board relative to the main board
   ground. Inside, both boards use ngspice node 0 (the models use node 0
   internally, so a separate PA ground node is not possible). A ground
   offset acts on the receivers only through the cable conductors, and
   this is what the VCVS does. `int_gpa` = 0 V except in scenario e.
   The unplug case opens each RJ45 conductor and the shield at the PA end
   (conductance 1 kS -> 1 nS in 1 us).
4. Outside world:
   - FPGA (`system.fpga`): each output has the weak pull-down only (150 uA
     max, FPGA-DS-02012 v3.4 Table 3.7) before configuration, then a
     30 ohm driver to its level x VCCIO.
   - PA MCU (`system.mcu`, STM32G031 not modelled): 50 ohm sources to
     level x PA_3V3, high impedance before the MCU runs. Bias PWM as its
     DC average (pa_bench.pwm_for, 1.50 A per device).
   - DAC (`system.dac_drive`): mid code on D0-D12 and a sine on D13
     (conv.lib AD9744: 3.3 V on D13 = full-scale sine). dBFS = digital
     amplitude. The ZOH (sinc) loss at f is put on the amplitude.
5. Operating points. Control scenarios (a, c, d1, d2, e) start from the
   unpowered system (sources ramp from 0 V). The direct `.op` of the
   complete system in the transmit state does not converge (gmin and
   source stepping fail, the transient-op fallback did not finish in
   10 min). Thus the RF scenarios (b, d3) use `system.settle()`: one run
   from power-up through PTT to the settled bias servo (60 ms, no RF)
   writes every node voltage; the RF run starts from it with `.nodeset`
   and `.op`, then the RF transient. This converged on snapshot 1 (both
   bands) and on 20 m of snapshot 2, not on 6 m of snapshot 2 (M5).

## 3. Assumptions

| Item | Value | Reason |
|---|---|---|
| Coax | RG316-class, 1.0 m, VF 0.695, loss 0.5 dB/m at 100 MHz x sqrt(f/100 MHz) | No cable in CONNECTIONS.md 6; about 2 x the usual RG316 data (conservative) |
| RJ45 cable | CAT5e U/UTP, 2.0 m, 24 AWG | "CAT5e or better", upper end of 1-2 m |
| Main board input (a) | DC 12 V, 2 ms ramp, no USB | bench_power seq |
| PA input | 13.8 V, 1 ms ramp | pa_bench default |
| FPGA configuration done | 60 ms after FX3 RESET# | FX3 boot + slave SPI bitstream; no measured value |
| PA MCU running | 10 ms after PA_3V3 > 2.9 V | STM32G0 reset + firmware start |
| Main board in c, d, e, b | rail stubs (sim.stub_rails, as conv_bench.RAILS + 1V1_CORE, 2V5_AUX) | The sequence is scenario a; stubs keep these runs short |
| HF RX front end during TX | bypass (no BPF relay), preamp bypass, PE4312 at power-up 31.5 dB | power-up defaults |
| Leakage limit at J301 | <= +15 dBm | 10 dB below the front-end survival level +25 dBm (gen_03_hf_rx) |
| DPD headroom | 15 W at <= -1 dBFS | sheet 05 plans about 3 dB back-off |
| ADC B headroom | <= -3 dBFS at 15 W | coupler sample for DPD must not clip |
| Fault reaction limit (d1, d2) | bias off and drain current < 10 % within 1 ms | no number in DECISIONS |
| RX recovery limit | T/R NC contact closed <= 10 ms after PTT off | no number in DECISIONS |
| Ground network (e) | see `scen_e_ground.py` docstring | no wiring rule for the negative leads |

## 4. Run times (asus, ngspice 44.2, one process each)

| Run | Simulated time | Run time |
|---|---|---|
| a early_ptt / pa_first (full main power tree, 10 us max step) | 135 / 125 ms | 325 / 231 s |
| c tr, d1 unplug (stub rails, 10 us max step) | 70 / 60 ms | 75 / 98 s |
| d2 vin_open / vin_short | 70 ms | 285 / 363 s |
| settle (TX operating point) 20 m / 6 m | 60 ms | 55 / 167 s |
| b RF run, 25 periods, T/120 step: small signal / 15 W | 1.8 us (20 m), 0.5 us (6 m) | 20-30 s / 70-125 s |
| b AC image run | - | < 30 s |
| d3 RF run, 150 / 300 periods, T/100 step | 10.6 / 5.8 us | 290-1070 s (2796 s with other benches running) |
| fs50 waveform re-run, 20 m | 10.6 us | 1110 s |

The netlist export of both boards takes about 6-9 s per script.

## 5. Results

Status: PASS / FAIL against the limit; "info" has no limit. The
complete tables are printed by the scripts (`out/*.txt`, `out/*.json`).

### 5.1 Scenario a: power-up of both boards

| Item | early_ptt (main first, PTT asserted at configuration, PA at 95 ms) | pa_first (PA at 0.5 ms, main at 20 ms, no PTT) | Limit | Status |
|---|---|---|---|---|
| main 3V3_D in regulation | 14.9 ms | 34.4 ms | - | info |
| FX3 RESET# / FPGA configured (assumed +60 ms) | 31.3 / 91.3 ms | 50.7 / 110.8 ms | - | info |
| PA_3V3 > 3.0 V / MCU running (assumed +10 ms) | 95.9 / 105.8 ms | 1.4 / 11.3 ms | - | info |
| PA interlock contact closed | 108.3 ms | 13.8 ms | - | info |
| main PA_INTLK_IN high | 108.6 ms | 110.6 ms (at configuration) | - | info |
| PTT active at the PA | 108.5 ms, 0.17 ms after the loop contact | never | after the contact | PASS |
| bias enable after PTT at the PA | 9.99 ms | never | >= 5.8 ms | PASS |
| gate > 2 V after PTT at the PA | 17.2 ms | never | >= 5.8 ms | PASS |
| PA_TX_EN / PA_BIAS_EN max before PTT at the PA | 0.04 mV / 9.9 mV | 1.2 mV / 9.9 mV | < 0.8 V | PASS |
| gate max / drain current max before PTT | 5.3 mV / 1.3 uA | 22 mV / 1.3 uA | < 1 V / < 20 mA | PASS |
| gate peak, PTT to bias enable (driver switch step) | 1.06 V | - | < 2 V (VGS(th) min) | PASS |
| PA_PTT_RX_N min while PA_3V3 > 3 V and no PTT | 2.65 V | 3.00 V | > 2.0 V | PASS |
| main PA_INTLK_IN max, FPGA not configured | 0.01 mV | 37 mV | < 0.8 V | PASS |
| PTT A-B at the PA, FPGA not configured | 0 V (driver disabled, idle bus, fail-safe high) | 0 V | - | info |
| PA_PTT_ACT while PA_3V3 is 1.0-3.0 V | 2.55 V for 0.2 ms | 2.55 V | - | finding P2 |
| PA_FAULT after power-up | 0 V (latch cleared by PA_MCU_EN low) | 0 V | < 0.8 V | PASS |

### 5.2 Scenario b: transmit, DAC -> J501 -> coax -> PA -> LPF -> 50 ohm

| Item | 20 m (14.2 MHz) | 6 m (52 MHz) | Limit | Status |
|---|---|---|---|---|
| J501 level at -20 dBFS (incl. sinc) | -16.8 dBm (+3.2 dBm FS) | -18.1 dBm (+1.9 dBm FS) | - | info |
| gain PA input to antenna, small signal | 43.8 dB | 43.9 dB | - | info |
| DAC level for 15 W | -3.83 dBFS | -2.08 dBFS | <= -1 dBFS | PASS |
| J501 / PA input (after 1 m coax) at 15 W | -0.57 / -0.84 dBm | -0.24 / -0.78 dBm | - | info |
| antenna power | 14.95 W | 14.89 W | >= 14.85 W | PASS |
| H2 / H3 / H4 / H5 at the antenna | -61.5 / -68.8 / -68.4 / -72.1 dBc | -77.8 / -88.0 / -93.1 / -94.9 dBc | <= -43 / -60 dBc | PASS |
| image 160 MHz - f at J501 (AC) | -74.4 dBc | -69.6 dBc | - | info |
| image at the antenna (AC, ideal parts) | below -100 dBc (-159) | below -100 dBc (-146) | <= -43 / -60 dBc | PASS |
| VDS max (last 10 periods) | 24.9 V | 26.5 V | < 36 V | PASS |
| drain current at 15 W | 3.14 A | 3.05 A | - | info |
| fault latch | not set | not set | not set | PASS |
| coupler sample at J1102 | -6.4 dBm | -7.4 dBm | -10..0 dBm | PASS |
| ADC channel B | -16.4 dBFS | -17.4 dBFS | <= -3 dBFS | PASS |
| leakage at J301 (main HF RX IN) during TX | -47.3 dBm | -24.9 dBm | <= +15 dBm | PASS |
| 0 dBFS (no back-off): antenna power | 21.5 W | 19.6 W | - | info |
| 0 dBFS: VDS max incl. RF start | 35.8 V | 31.8 V | < 40 V | PASS |
| 0 dBFS: clamp node (last 10 periods) | 34.8 V (trip 29.24 V, TVS VBR min 31.1 V) | 26.8 V | - | finding P4 |
| 0 dBFS: ADC channel B | -14.8 dBFS | -16.3 dBFS | <= 0 dBFS | PASS |

Notes: the RF starts as a step at t = 0, so the first periods overshoot
(VDS max 30.8 V at 15 W on 20 m in the first period, 24.9 V in steady
state). The image numbers at the antenna come from the ideal LPF
parts: the board coupling around the filter limits them in practice
(DECISIONS 6.2: 42 dB at 320 MHz on 12-10 m); the J501 number is the
input to that filter.

### 5.3 Scenario c: T/R switching (PTT on 10 ms, off 55 ms, 20 m band, no RF)

| Item | Value | Limit | Status |
|---|---|---|---|
| RS-485 frame (10 bits, 1 Mbit/s) at the PA receiver | 0 errors, low 10 mV, high 3.30 V | 0 errors | PASS |
| PTT on -> PA receiver output low | 0.60 us | <= 10 us | PASS |
| PTT on -> PA_TX_EN | 0.61 us | <= 20 us | PASS |
| PTT on -> T/R contact closed | 4.00 ms (model = data sheet max 4 ms) | <= 4.05 ms | PASS |
| PTT on -> bias enable | 9.97 ms | >= 5.8 ms | PASS |
| T/R closed -> bias enable margin | 5.97 ms | >= 0 | PASS |
| PTT on -> gate > 2 V / drain current 90 % | 16.0 / 26.5 ms | - / <= 50 ms | PASS |
| gate peak / drain current, PTT to bias enable | 1.06 V / 78 uA | < 2 V / < 20 mA | PASS |
| PA_V8 at PTT on (driver supply switch) | dips to 4.25 V from 8.2 V | - | finding P1 |
| PA supply current peak at PTT on | 2.9 A | - | info |
| drain current, steady | 2.95 A | 2.7-3.3 A | PASS |
| main PA_INTLK_IN during TX | >= 3.00 V | >= 2.0 V | PASS |
| PTT off -> bias enable low | 0.52 us | <= 100 us | PASS |
| PTT off -> gate < 1 V / drain current < 10 % | 14.6 us / 4.4 us | <= 100 us | PASS |
| PTT off -> T/R contact released | 3.77 ms | <= 10 ms | PASS |
| drain current < 10 % before the T/R contact moves | 3.77 ms margin | >= 0 | PASS |
| RX path recovery (T/R NC contact closed) | 3.77 ms after PTT off | <= 10 ms | PASS |
| PA_VDRAIN after PTT off | stays at 13.4 V (switch open, no discharge path; DECISIONS 6.2 states 0.3-0.6 s) | - | info |
| K401 (ADC B relay) | coil on with ADCB_SEL; G6K model has no operate time (data sheet 3 ms max < 5.8 ms bias delay) | - | proposal M2 |

TX leakage into the main HF RX input: section 5.2 (-47 dBm on 20 m,
-25 dBm on 6 m at 15 W; 40-72 dB below the +15 dBm limit). The main
front end sees it at the BPF bank output without loss (bank in bypass).
No limiter conducts, so the RX recovery is the T/R relay release time.

### 5.4 Scenario d: faults

d1, cable unplugged at the PA end during TX (all 8 conductors and the
shield open at 50 ms; coax links stay):

| Item | Value | Limit | Status |
|---|---|---|---|
| fault -> PA PTT receiver high (fail-safe, open bus) | 0.98 us | - | info |
| fault -> PA_TX_EN low / bias enable low | 1.05 / 1.09 us | <= 1 ms | PASS |
| fault -> gate < 1 V / drain current < 10 % | 15.2 / 4.9 us | <= 1 ms | PASS |
| fault -> T/R contact released | 3.77 ms, 3.77 ms after the current is gone | margin >= 0 | PASS |
| fault -> main PA_INTLK_IN low (main disables its PTT driver) | 17 us | <= 100 us | PASS |
| gate max later than 2 ms after the fault | 22 mV | < 2 V | PASS |

d2, PA supply loss during TX at 50 ms (no RF; PTT stays asserted):

| Item | vin_open (lead off) | vin_short (0.1 ohm on the input) | Limit | Status |
|---|---|---|---|---|
| PA_VIN at 50 % | 0.66 ms | 0.03 ms | - | info |
| fault -> drain current < 10 % | 1.00 ms (supply collapse) | 28 us | <= 1 ms | FAIL (marginal) / PASS |
| fault -> bias enable low | 1.13 ms (fault latch at PA_3V3 droop) | 0.35 ms | <= 1 ms | FAIL / PASS |
| fault -> T/R released, after current < 10 % | 4.75 ms, margin 3.75 ms | 3.81 ms, margin 3.78 ms | margin >= 0 | PASS |
| gate max later than 2 ms after the fault | 1.31 V (kill FET loses its PA_V8 gate drive) | -0.63 V | < 2 V | PASS |
| main PA_INTLK_IN low (PA MCU stops) | 6.6 ms | 5.6 ms | - | info |
| PA_VIN min (reverse) | +1.9 V | -0.66 V | >= -0.5 V | FAIL: model artifact M1 |

d3, antenna open / short and 0 dBFS overdrive: section 5.6.

### 5.5 Scenario e: ground loop and common mode

Ground network (assumptions in `scen_e_ground.py`; R_ic = 7.4 mohm,
3 coax shields || RJ45 ground pair; PA supply current 3.35 A max):

| Item | star (both leads to one supply terminal) | lead_open (PA negative lead off) | Limit | Status |
|---|---|---|---|---|
| share of the PA current in the cables (DC) | 22 % | 100 % | - | info |
| current through the cables and the main board ground | 0.75 A | 3.35 A | - | finding P5 |
| ground offset, DC | 5.6 mV | 24.9 mV | RS-485 CM -7..+12 V | PASS |
| ground offset spike at PTT off (dI/dt 0.31 A/us, L_ic 0.5 uH) | 62 mV | 155 mV | same | PASS |
| current per RJ45 GND conductor | 27 mA | 0.12 A | <= 0.5 A (assumed) | PASS |
| current per coax shield | 0.23 A | 1.04 A | - | info |

System run with the PA ground offset in series with every cable
conductor (`scen_c_control.py gnd`): offset = the lead_open DC value
(25 mV) plus a 1.0 V, 3 us pulse after each PTT edge (6 x the computed
inductive spike). The offset source is independent: a source that
follows the PA current with its derivative made a loop through the
cable receivers and stopped the solver at the PTT edge. Result: all
items of case tr PASS with the same values (RS-485 0 errors, PTT delay
0.59 us, interlock 3.00 V, bias kill 0.53 us, T/R release 3.77 ms); the
gate peak at the PTT edge is 1.21 V instead of 1.06 V, drain current
0.3 mA. Run time 471 s.

### 5.6 Scenario d3: antenna open / short, and 0 dBFS into 50 ohm

Drive: the 15 W level of section 5.2 (first snapshot: -3.83 dBFS on 20 m,
-2.08 dBFS on 6 m), antenna port open (1 Mohm) or short (10 mohm) from
t = 0; 150 periods on 20 m (10.6 us), 300 periods on 6 m (5.8 us).
"fs50": 0 dBFS into 50 ohm, same length. The main board keeps the DAC
running (no firmware reaction in these microseconds).

| Item | 20 m open | 20 m short | 6 m open | 6 m short | Limit | Status |
|---|---|---|---|---|---|---|
| VDS max | 35.6 V | 34.7 V | 37.4 V | 33.3 V | < 40 V (BVDSS) | PASS |
| reflected detector max (trip threshold 0.307 V) | 1.12 V | 1.12 V | 0.67 V | 1.16 V | - | info |
| fault latch set | 0.23 us | 0.19 us | 0.41 us | 0.11 us | - | info |
| bias enable low | 0.35 us | 0.31 us | 0.53 us | 0.23 us | - | info |
| gate < 1 V | 7.6 us | 7.9 us | not within 5.8 us | not within 5.8 us | - | finding P6 |
| drain current, last 10 periods | 1.2 mA | 0.6 mA | 0.52 A | 0.72 A | - | finding P6 |
| clamp node, last 10 periods | 25.0 V | 25.5 V | 32.1 V | 32.5 V | < 31.1 V (TVS VBR min) | finding P6 |
| leakage at J301 | -97 dBm | -136 dBm | -31 dBm | -74 dBm | <= +15 dBm | PASS |
| run time | 441 s | 593 s | 1068 s | 586 s | - | - |

| Item (fs50) | 20 m | 6 m |
|---|---|---|
| power into 50 ohm | 23.3 W | 21.5 W |
| VDS max, last 10 periods | 35.7 V | 31.8 V |
| clamp node, last 10 periods | 34.9 V (the TVS model is at VBR max 34.4 V: it conducts) | 29.2 V |
| clamp sense max (trip at 2.5 V) | 2.20 V: no trip in 10.6 us | 2.28 V: no trip |
| drain current | 3.39 A | 3.28 A |
| run time | 2796 s (machine loaded) | 288 s |

The reflected-power trip acts in 0.1-0.4 us and the bias kill follows
in 0.12 us. VDS stays below BVDSS with 2.6 V margin (6 m open). But the
RF drive continues after the trip (P6), and at 0 dBFS the drain clamp
conducts on every period without an over-voltage trip (P7).

## 6. Found problems and fix proposals

Design (owners: the generators named; this work does not change them):

- P1 PA_V8 dip at each PTT (pa/gen_01_power.py). The driver supply
  switch Q1004 (AO3401A, gate 10 k / 10 k) has no soft start. At PTT it
  connects C2004 (10 uF, PA_V8_DRV) to C1013 (10 uF, PA_V8): charge
  sharing pulls PA_V8 from 8.2 V to 4.25 V for about 0.1 ms; the PA
  input current peaks at 2.9 A. PA_V8 supplies the OPA2171 servos and
  the PA_KILL pull-up: the kill gates fall to 4.4 V (still on) and the
  gates step to 1.06 V for about 5 us (below VGS(th) 2 V; drain supply
  still off, drain current 78 uA). No damage now, but the margin is used
  by a rail transient. Fix: soft start like the drain switch, for
  example 100 nF from PA_V8SW_G to PA_V8 (gate-source): turn-on tau
  5 kohm x 100 nF = 0.5 ms, inrush about 10 uF x 8 V / 0.5 ms = 0.16 A;
  the driver supply is ready long before the 5.8 ms bias delay. Re-run
  scen_c tr: PA_V8 min should stay above 7.5 V.
- P2 PA_PTT_RX_N has no defined level during PA power-up
  (pa/gen_07_mcu.py). Below about 2.8 V VCC the THVD1450 receiver output
  is not driven (model), and the net has no pull-up: PA_PTT_ACT is high
  (2.55 V) for about 0.2 ms while PA_3V3 rises through 1-3 V. The 74HC21
  gate holds PA_TX_EN low (interlock and MCU enable are low), so there is
  no bias; but the TCA9534 input (pin P3) may see a false PTT edge. Fix: 100 kohm
  from PA_PTT_RX_N to PA_3V3 (the inactive level). Confirm the receiver
  output state below UVLO in SLLSEY3E.
- P3 No undervoltage lockout of the bias on PA_VIN (pa/gen_04_bias.py).
  Drain power-good compares PA_VDRAIN with PA_VIN, so it cannot see a
  falling supply. Supply lead off during TX (vin_open): the bias stays on
  for 1.13 ms while PA_VIN falls from 13.6 V to 4.5 V and the PA keeps
  transmitting from its bulk capacitors (drain current < 10 % only at
  1.0 ms, by collapse); the bias goes off only when PA_3V3 droops and a
  comparator trips with its reference. The main board sees the open
  interlock only after 6.6 ms (PA MCU stops) and keeps PTT and the DAC
  on. No overvoltage results (VDS falls), and the T/R relay moves 3.75 ms
  after the current is gone. Risk: a bouncing XT60 contact re-applies
  PA_VIN with the gates at Idq. Fix: one of the three unused LM339
  comparators of U3: PA_VIN divider against PA_OVP_REF (REF3325), trip
  below about 10.5 V (DC input minimum 11 V), output into the
  PA_FAULT_TRIP_N wired-OR: latch, PA_TX_EN low, interlock open, main
  board PTT driver off in 17 us (d1). Expected bias off about 0.25 ms
  after a lead loss.
- P4 DAC full scale overdrives the PA (firmware/gateware, DECISIONS 6.2
  firmware limit). 15 W needs -3.83 dBFS on 20 m and -2.08 dBFS on 6 m
  (13.8 V). At 0 dBFS: 21.5 W / 19.6 W, VDS 35.8 / 31.8 V, and on 20 m
  the clamp node reaches 34.8 V: above the OVP trip (29.24 V) and above
  the SMBJ28A minimum VBR (31.1 V). The OVP latch should be the
  backstop, but it does not trip in 10.6 us (P7): a DUC gain error or a
  full-scale test tone makes the TVS clamp on every RF period. The DPD headroom on 6 m is 2.1 dB, not the 3 dB of sheet
  05. Fix: a hard amplitude clamp in the gateware DUC output per band
  (register written by the host, clamped to a per-band maximum stored
  with the calibration), and the firmware band table of DECISIONS 6.2
  (drive vs PA_VIN and reflected power). No hardware change.
- P5 Ground loop through the cables (CONNECTIONS.md 6 wiring rule). With
  a common negative (one supply, or two supplies with joined negatives,
  or a mains-earthed supply plus a USB host), 22 % of the PA current
  (0.75 A) returns through the three coax shields, the RJ45 ground pair
  and the main board ground to the main DC input. With the PA negative
  lead open, all 3.35 A takes this path (1.0 A per coax shield, 0.12 A
  per RJ45 ground conductor, 3.35 A through the main board ground and its
  XT30 negative, or through the USB cable ground to the host if the main
  board runs from USB). The offsets (6-25 mV DC, 62-155 mV spikes) are
  harmless for the signals (gnd run PASS with 1 V pulses), but the PA
  current in the main board ground plane is a noise path into the ADC
  and clock area. Fix (wiring rule, no board change): both boards from
  one supply, each with its own positive and negative lead to the supply
  terminals (star at the supply), the PA negative lead at least
  1.5 mm2 and with a locking connector; never power the PA from a
  supply that shares the negative with the USB host unless the PA
  negative lead is short and heavy. Add the rule to CONNECTIONS.md 6.
- P6 The RF drive continues after a trip (pa/gen_02_driver.py,
  gen_01_power.py, gateware). The fault latch kills the gate bias in
  0.1-0.5 us, but the PHA-13HLN+ keeps driving the gates: its supply
  PA_V8_DRV is switched off by PA_TX_EN, and C2004 (10 uF) holds it for
  about 0.3 ms (8 V x 10 uF / 0.23 A); the main board DAC runs until the
  firmware sees the open interlock (relay release about 4 ms). On 6 m
  with an open or shorted antenna the devices still conduct on the RF
  peaks with the gate DC at 0 V: 0.5-0.7 A at 5.8 us after the trip,
  VDS 37.4 V, clamp node 32 V (the SMBJ28A conducts at its minimum VBR).
  BVDSS is not exceeded in the simulated 5.8 us, but the margin is
  2.6 V and the TVS takes the energy. Fix: (a) mute the drive with the
  kill: a 2N7002 from PA_KILL that shunts the driver input (PA_DRV_IN,
  after the 3 dB pad) to GND through 10-22 ohm, or a discharge FET on
  PA_V8_DRV driven by PA_KILL; (b) gateware: force the DUC output to
  zero in logic when PA_INTLK_IN falls (no software in the path).
  Re-run `scen_b_tx.py ant 6m`: the drain current at the end should be
  below 10 mA.
- P7 The drain over-voltage trip does not see the drain peak (pa sheet
  03, PA_CLAMP; HIGH). Waveform of the 0 dBFS run on 20 m (scen_b_tx.py
  fs50, `out/scen_b_3020m_fs50.dat`): PA_CLAMP is not a held peak. It
  swings from 23.8 V to 34.9 V in every RF period (70 ns), and
  PA_CLAMP_SNS settles at 2.19 V (= 25.6 V at the clamp node, the mean),
  below the 2.5 V trip, while the drains reach 35.7 V and the SMBJ28A
  conducts on every peak for the full 10.6 us. Probable cause (from the
  models; not separated in a dedicated run): the only hold
  capacitance on PA_CLAMP is the TVS junction (500 pF at 0 V, about
  120 pF at 30 V) and the ES1D diodes (trr about 15 ns, CJ 15 pF) give
  their recovery and junction charge back to the drain on each falling
  edge. The design (sheet 03 docstring, bench_pa_clamp "detect", which
  drives the node without RF) assumes a peak detector. Consequence: the
  29.24 V trip is in practice a trip on the MEAN clamp voltage; on 20 m
  the peak can be about 9 V higher before it acts, so the window
  "trip below the TVS" does not exist with RF. Fix: a hold capacitor at
  PA_CLAMP, for example 2.2 nF C0G 50 V (ripple then about 1/20; bleed
  tau 218.7 kohm x 2.2 nF = 0.48 ms), and re-run bench_pa_clamp with RF
  (not only "detect") and `scen_b_tx.py fs50`; check that the trip then
  fires at 0 dBFS on 20 m, and repeat on 6 m (fs50 6 m: clamp node
  29.2 V peak, sense 2.28 V = 26.7 V mean, no trip). A Schottky (40 V, low charge) in place of ES1D is
  the second option.

Simulation models (proposals; this work does not change the models):

- M1 LM317 (models/pa.lib): with no input the output source still sinks
  and pulls the rails to IN - 2 V: before the PA is powered PA_V8 and
  PA_5V sit at about -2.7 V and PA_3V3 at -8.9 V (scenario a), and after
  a supply loss PA_3V3 goes to -3.4 V and PA_VIN to -0.66 V (d2,
  vin_short: the only FAIL caused by the model). Proposal: make the
  output one-quadrant: multiply the sink part of the output current by
  int_p (as Bin already does for the input current), or add a smooth
  max(target, 0) on Bset and a 10 kohm bleed from OUT to ground inside
  the subcircuit. Then re-run bench_pa_power and bench_pa_logic F.
- M2 G6K (models/conv.lib) has no operate / release time; the G6S model
  has a 4 ms first-order delay. Proposal: the same delay network with
  the G6K data sheet operate / release time (3 ms max), so that K401,
  K501 and the HF BPF relays show their timing in the system runs.
- M3 THVD1450 (models/digital.lib): check the receiver output state
  below the supply UVLO against SLLSEY3E (P2 depends on it).
- M4 PA LEDs D4003-D4005 (pa sheet 04, added 2026-12-10): the exported
  SPICE lines have the cathode net first (`D4005 PA_LED_FLT_K
  PA_LED_FLT_A`, `D4003 GND PA_LED_PWR_A`), so the LEDs are reversed in
  the simulation. Set Sim.Pins so that symbol pin 2 (A) is the model
  anode. `system.led_polarity()` swaps them (XQSDR_SYS_LEDFIX=1), but
  with the LEDs forward the transmit `.op` did not converge (M5), so the
  reported runs use the netlist as exported.
- M5 Operating point of the transmit state. The direct `.op` of the
  complete system does not converge; `system.settle()` (power-up
  transient, then `.nodeset` of every node) solved it on the first
  snapshot (20 m and 6 m) and on 20 m of the second. On the second
  snapshot the 6 m RF run (and the 20 m run with the LEDs forward) did
  not converge: gmin and source stepping fail ("singular matrix" at
  PB_PA_CLAMP / PB_PA_FAULT, then at floating USB mux nodes of the main
  board in the transient-op fallback); `.ic` in place of `.nodeset` did
  not help. Proposal: give the high-impedance nodes a DC path in the
  models (the LVC1G74 latch state node, the peak-detector node PA_CLAMP
  has only the 218.7 kohm bleed and diode junctions) or add a
  `.option rshunt` of 1e9 for the system decks, and give the
  capacitor-only USB mux nodes (USB_C_TX*/USB_MUX_TX*) a bleed in the
  HD3SS3220 or TPD4E05U06 model.
- M6 RF benches start the carrier as a step: the first period
  overshoots (VDS 30.8 V instead of 24.9 V at 15 W on 20 m). Use a
  steady-state window for VDS limits, or ramp the drive over 3-5 periods.

## 7. Snapshots and re-runs

The schematics changed while this work ran (other engineers edit
`main/`, `pa/` and the RF sheets 06-08). Two netlist snapshots:

| Snapshot | Export | Scenarios |
|---|---|---|
| 1 | 2026-12-10, 20:05-20:40 (each script exported its own netlist) | a, b (20 m, 6 m), c tr, d1, d2, d3, e |
| 2 | 2026-12-11 01:23, one export of both boards (HEAD 2186320 + work tree; `XQSDR_SYS_REUSE=1` for all re-runs) | a, b 20 m, c tr, fs50 waveform |

Changes in snapshot 2 that a scenario can see: main power sequence,
master SPI configuration option, headers, LDO Schottky diodes, power LED
D109 (no model); PA Idq 1.50 A, over-voltage trip, LEDs D4003-D4005 and
test points.

Re-run results on snapshot 2:

- a early_ptt / pa_first: all items as in 5.1 (same times to 0.01 ms;
  bias enable 9.99 ms after PTT at the PA, gate peak 1.06 V, PTT_RX_N
  min 3.00 V). The PA rails before PA power now rest at -3.38 V (M1).
  Run time 192 / 149 s.
- c tr: all items as in 5.3 (bias kill 0.54 us, T/R release 3.77 ms,
  PA_V8 dip to 4.25 V). Run time 61 s.
- b 20 m: identical to 5.2 to 0.01 dB (15 W at -3.83 dBFS, H2 -61.5 dBc,
  coupler -6.37 dBm, ADC B -16.4 dBFS, J301 -47.3 dBm), drain current
  3.14 A. Run time 91 s for the 15 W run.
- b 6 m: re-run attempted twice (as exported, and with the LED
  polarity fix): the transmit operating point did not converge on
  snapshot 2 (M5). The 6 m numbers in 5.2 are from snapshot 1; the 20 m
  re-run shows no change from the snapshot-2 PA edits in the transmit
  path.
- fs50 20 m (0 dBFS, 150 periods, waveforms): basis of P7.
- d1, d2, d3, e: not re-run (the changes do not touch the cable, the
  PA input protection or the T/R path; in d3 the reflected-power trip,
  not the over-voltage trip, acted first; the reflected-power trip and
  the drain path are the same). d3 used the snapshot-1 drive levels.
