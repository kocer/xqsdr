# Digital interface timing and signal integrity (plan item S6)

Status: first issue, 2026-12-10. Floor-plan estimate, no routed board yet.
Scripts and data: `hardware/sim/timing/` (section 10). Run them again after
placement and after routing; then replace the estimates with the routed
lengths.

Words used in this file:
- ASSUMED: no data sheet value was found; the value is an engineering
  estimate. Each ASSUMED value is an open item (section 9).
- Margin: slack on the worse side of the window, in ns. Positive = PASS.

## 1. Result summary

| Interface | Condition | Result | Margin |
|---|---|---|---|
| AD9251 -> ECP5 (bank 6), DDR 160 Mbit/s per pin | IDDRX1F + DELAYF, delay trained with the ADC test pattern | PASS | +1.53 ns |
| | IDDRX1F + DELAYG `SCLK_ALIGNED`, fixed | PASS | +0.64 ns |
| | IDDRX1F without an input delay | FAIL | -3.69 ns |
| ECP5 -> AD9744 #1 and #2, 160 MSPS | one fixed PLL phase, no calibration | FAIL | -1.67 ns |
| | PLL phase calibrated once, stored | PASS | +0.46 ns |
| | PLL phase calibrated after each PLL lock | PASS | +0.66 ns |
| | I/Q clock skew CLK_DAC / CLK_DACQ as floor-planned (44 mm, 307 ps) | FAIL (image rejection 34 dB at 20 MHz) | - |
| ECP5 -> FX3 GPIF II write, 100 MHz | PCLK from ODDRX1F, data change at the falling edge | PASS | setup +1.96 ns, hold +3.46 ns |
| | PCLK high / low time | PASS | +0.30 ns |
| FX3 -> ECP5 GPIF II read data | capture phase trained | PASS | +0.37 ns |
| | fixed capture phase | FAIL | -0.13 ns |
| FX3 -> ECP5 flags FLAGA-D | single-cycle synchronous capture | FAIL | -0.63 ns |
| SPI buses (ADC, LO, PE4312, configuration) | levels and clock rate | PASS | section 4.4 |
| Signal integrity, DAC data with 22 ohm | overshoot at AD9744 (abs. max DVDD + 0.3 V) | FAIL | up to 0.67 V |
| Signal integrity, GPIF with 22 ohm at the FX3 only | overshoot at FX3 (abs. max VCC + 0.3 V) | FAIL | up to 0.69 V |
| Signal integrity, CLK_DAC split at LMK Q2 | edge time through the threshold band | marginal | 0.5-1.5 ns shelf |

Consequences:
1. Two FAILs need a schematic change: DAC series resistors (S1) and the
   GPIF series resistors (S2). One more change is strongly recommended:
   CLK_DACQ on its own LMK00105 output (S3).
2. The DAC interface and the GPIF read path pass only with a calibration
   in the gateware (rules G2 and G4). The FX3 flags need a design that
   accepts one cycle of extra latency (G5).
3. Layout needs the length groups of section 6, and CLK_DAC / CLK_DACQ
   matched to +-2 mm.

## 2. Sources

| Part | Document | Numbers used |
|---|---|---|
| AD9251-80 | ADI data sheet Rev. B (JLC copy; analog.com refused the automatic download) | Table 3 (levels), Table 4 (tPD, tDCO, tSKEW: typical only), Table 5 (SPI), register map 0x14, 0x15, 0x16, 0x17 |
| AD9744 | ADI data sheet Rev. C | Table 3 (tS 2.0, tH 1.5, tLPW 1.5, VIH 2.1, VIL 0.9, Cin 5 pF), Table 4 (abs. max DVDD + 0.3 V), page 15-16 (data change at the falling edge) |
| LMK00105 | TI SNAS579 rev. G | outputs: tPD 0.85-2.2 ns (VDDO 3.3 V), 1.1-2.8 ns (VDDO 1.5 V), skew 25 ps max, RCLKout 50 ohm typ, tr 250-315 ps |
| LFE5U-25F-7 | Lattice FPGA-DS-02012 v2.2 (JLC copy; v3.4 not available offline, table values to be checked against v3.4) | Table 3.12 (levels), C1 5-8 pF, Table 3.22 (external switching, -7), Table 3.23 (PLL) |
| ECP5 cells | Project Trellis timing database `ECP5/timing/speed_7/cells.json` (Diamond SDF data) | IOLOGIC IDDRX1F, ODDRX1F, IREG, OREG; PIO PAD/PADDI/PADDO per I/O type |
| CYUSB3014 | Infineon 001-52136 Rev. *R | Table 8 (levels), Table 9 (GPIF II synchronous), Table 11 (synchronous slave FIFO) |
| MAX2871 | Maxim data sheet | SPI tCP 50 ns, VIH 1.5 V, VIL 0.4 V |
| PE4312 | pSemi data sheet | serial clock 10 MHz max, VIH 1.17 V, VIL 0.6 V |
| Stack-up | `calc/pcb_impedance.py` (JLC06161H-2116) | 0.15 mm on L3: 71.8 ohm, eps_eff 4.41, 7.00 ps/mm; 0.10 mm: 81.9 ohm; 0.36 mm: 49.8 ohm; 0.15 mm on L1: 77.5 ohm, 5.95 ps/mm |

IBIS models: not available for this work. analog.com refused the
download of the AD9251 and AD9744 IBIS files; the Lattice ECP5 IBIS and
the Infineon FX3 IBIS have no public direct link (Lattice: Diamond
generates IBIS per design; FX3: a legacy Cypress link). The SI
simulation (section 5) thus uses parametric drivers over a bracket of
output resistance and edge time.

nextpnr check (probe design `sim/timing/io_timing_top.v` on the real
balls, nextpnr 0.11, speed grade 7):
- IDDRX1F, ODDRX1F, DELAYG and IFS1P3DX go into the IOLOGIC of the pin.
- A plain `always @(posedge clk)` input register is NOT put into the
  IOLOGIC: it stays in the fabric, 1.10 ns of routing from the pad.
  Instantiate the I/O primitives (rule G1).
- nextpnr does not time pad-to-IOLOGIC paths, and it ignores
  `INPUT_SETUP` and `CLOCK_TO_OUT` without a warning (tested). I/O timing
  thus comes from the IOLOGIC placement plus the calibrations of
  section 7, not from the place-and-route tool.

## 3. Trace lengths and flight times (floor plan estimate)

Method (`sim/timing/floorplan_lengths.py`): pin positions from
`floorplan.json` (part start positions), package geometry and the balls
of `gateware/constraints/xqsdr_main.lpf`. Length = Manhattan distance x
1.15 + 3 mm. Flight time on L3/L4: 7.00 ps/mm.

| Group | Nets | Length estimate | Flight time | Spread unmatched |
|---|---|---|---|---|
| ADC | ADC_D0-13, ADC_OR | 33.5-45.7 mm | 0.23-0.32 ns | 14.2 mm (99 ps) |
| ADC clock out | ADC_DCO | 31.5 mm | 0.22 ns | - |
| DAC #1 | DAC_D0-13 | 35.9-49.3 mm | 0.25-0.35 ns | 13.4 mm (94 ps) |
| DAC #2 | TXQ_D0-13 | 47.4-61.7 mm | 0.33-0.43 ns | 14.3 mm (100 ps) |
| GPIF | DQ0-15, controls, flags, PCLK | 91.8-100.1 mm | 0.64-0.70 ns | 8.3 mm (58 ps) |
| Clocks | CLK_FPGA / CLK_ADC / CLK_DAC / CLK_DACQ | 33.8 / 60.5 / 62.4 / 18.5 mm | 0.24 / 0.42 / 0.44 / 0.13 ns | - |

Notes:
- GPIF: about 95 mm. The gen_10 layout rule asks for less than 50 mm.
  The FX3 (top right) and FPGA bank 7 (FPGA top right) have the ADC
  region between them. The timing budget includes the 95 mm: the flight
  time is a fixed offset that the read training removes. Long lines
  increase crosstalk and ringing, so a shorter path is still better
  (open item Q6).
- CLK_DAC (62 mm) and CLK_DACQ (18.5 mm) differ by 44 mm = 307 ps. This
  is the I/Q sampling skew of the ADL5375 path (section 4.2).

## 4. Static timing budgets

The full tables with the source of each number: run
`python3 sim/timing/timing_budget.py` (writes `out/budget.md`). The main
items follow.

### 4.1 AD9251 -> ECP5 bank 6 (DCO capture)

Data rate: interleaved channel A/B on port A, DCO = 80 MHz, data on both
DCO edges: UI = 6.25 ns. The data changes at the DCO edge (Figure 3:
edge-aligned, tSKEW 0.1 ns typical, no min/max in Table 4).

| Item | Value | Source |
|---|---|---|
| UI | 6.25 ns | AD9251 Figure 3 |
| tSKEW DCO to data | 0.1 ns typ; budget +-0.5 ns | Table 4; limit ASSUMED |
| DCO duty error (both edges used) | +-0.31 ns | ASSUMED (50 +-2.5 %, /2 divider) |
| Board skew, matched +-5 mm | +-0.035 ns | rule section 6 |
| Edge / threshold variation | +-0.15 ns | SI section 5 |
| DCO jitter | +-0.05 ns | ASSUMED |
| ECP5 window, GDDRX1 aligned / centred | 1.10 / 1.04 ns | DS-02012 Table 3.22 (LVDS numbers) |
| ECP5 SDR input, no PLL, no delay: tSU / tH | 0 / 3.0 ns | DS-02012 Table 3.22 |
| PAD->PADDI LVCMOS18 / LVDS | 1.23-1.35 / 0.47 ns | Trellis speed_7 |

Result: eye 4.16 ns at the pins against a 1.10 ns requirement. The DCO
goes through the primary clock tree (ball L1, PCLKT6_1); this insertion
delay is the reason for the 3.0 ns hold time without a delay element.
Without DELAYG/DELAYF the hold side fails by 3.69 ns. With DELAYG
`SCLK_ALIGNED` the margin is +0.64 ns (the data sheet numbers are for
LVDS; the LVCMOS18 input buffer is up to 0.89 ns slower). With DELAYF
and a training sweep the margin is +1.53 ns.

Alternative (no FPGA delay training): AD9251 register 0x17 (output
delay, 0.56-4.48 ns in 0.56 ns steps, typical values only) moves DCO or
data. Use it only with the test-pattern check of rule G1.

### 4.2 ECP5 -> AD9744 #1 (bank 2) and #2 (bank 1), 160 MSPS

Clocking (CONNECTIONS.md 4): the LMK00105 clocks the DACs directly (Q2,
bank B 3.3 V: CLK_DAC and CLK_DACQ). The FPGA gets CLK_FPGA from Q1
(bank A 1.8 V) on ball P6 (GPLL input) and launches the data with the
PLL. Thus the interface is system synchronous: the FPGA output delay is
not cancelled by a forwarded clock.

| Item | Value | Source |
|---|---|---|
| Period | 6.25 ns | 160 MHz |
| AD9744 tS / tH | 2.0 / 1.5 ns min | AD9744 Table 3 |
| Window for all uncertainties | 2.75 ns | T - tS - tH |
| LMK00105 tPD bank B (3.3 V) | 0.85 / 1.4 / 2.2 ns | SNAS579 |
| LMK00105 tPD bank A (1.8 V) | not specified (1.5 V row: 1.1 / 1.8 / 2.8 ns) | SNAS579 |
| tPD(A) - tPD(B) | -0.15 ... +0.6 ns | ASSUMED (different VDDO, no skew spec) |
| ECP5 tCOPLL max (-7) | 3.8 ns (LVCMOS25, 12 mA, fast, 0 pF) | DS-02012 Table 3.22 |
| LVCMOS33 adder | +0.06 ... +0.59 ns | Trellis PIO PADDO->PAD |
| SLEWRATE=SLOW adder | +0.6 ns | ASSUMED |
| ECP5 tCO minimum | 1.5 ns | ASSUMED (no data sheet minimum) |
| PLL static phase offset / phase accuracy / jitter | 0.4 / +-5 % (0.62) / 0.2 ns p-p | DS-02012 Table 3.23 |
| Bus skew in the FPGA | +-0.15 ns | ASSUMED (Table 3.22 tDIA/tDIB +-0.3 ns is data vs clock) |
| Board skew, matched +-2.5 mm | +-0.018 ns | rule section 6 |
| Edge / threshold at the DAC | +-0.15 ns | SI section 5 |
| Drift after calibration (temperature, voltage) | 0.6 ns range | ASSUMED |

Result:
- Fixed phase: the uncertainty is 6.10 ns against 2.75 ns: FAIL. The
  tCO range of the FPGA alone (1.5-5.0 ns) is larger than the window.
- Calibrated phase: PASS, +0.46 ns (stored once) or +0.66 ns (after each
  PLL lock). Calibration method: rule G2.
- Start values for the calibration (typical numbers, VCO 800 MHz, data
  change at the DAC clock falling edge): DAC #1 launch phase +5.2 ns
  (CPHASE 4, FPHASE 1); DAC #2 +4.8 ns (CPHASE 3, FPHASE 7). Calculate
  again with the routed lengths.

I/Q sampling skew (ADL5375 path, DECISIONS.md 14): the two DACs sample
on CLK_DAC and CLK_DACQ. The skew is a delay between I and Q, so the
phase error grows with the baseband frequency f: theta = 2 pi f dt,
image rejection limit = 10 log(4 / theta^2).

| CLK_DAC - CLK_DACQ | 5 MHz | 20 MHz |
|---|---|---|
| 44 mm, 307 ps (floor plan) | 46 dB | 34 dB |
| 2 mm, 14 ps (rule section 6) | 73 dB | 61 dB |

The target after calibration is 45 dBc (firmware/NOTES.md 2.5). A
single-frequency phase calibration does not remove a delay. Thus match
CLK_DAC and CLK_DACQ to +-2 mm, or add a fractional-delay filter in the
Q (or I) path of the DUC (gateware option).

### 4.3 FX3 GPIF II, 16-bit synchronous slave FIFO, 100 MHz

PCLK direction: the FPGA drives PCLK (gen_10, slave FIFO: PCLK is an FX3
input). 22 ohm series resistor on every line (AN70707), placed at the
FX3 (gen_10 layout rule C13).

Write (FPGA -> FX3: DQ, SLCS#, SLWR#, SLOE#, SLRD#, PKTEND#, A0, A1):
source synchronous. PCLK = ODDRX1F (D0 = 1, D1 = 0): its rising edge is
at the clk100 rising edge. Data and controls = ODDRX1F (D0 = previous,
D1 = new): they change only at the clk100 falling edge (rule G3).

| Item | Value | Source |
|---|---|---|
| FX3 setup tDS, tWRS, tAS, tRDS, tPES | 2.0 ns | FX3 Table 11 |
| FX3 hold tDH, tWRH, tAH, tRDH, tPEH | 0.5 ns | FX3 Table 11 |
| PCLK tCH / tCL | 4.0 ns min | FX3 Table 11 |
| clk100 duty | 45-55 % (+-0.5 ns) | DS-02012 Table 3.23 tDT |
| ECP5 output skew data vs clock | +-0.3 ns | DS-02012 Table 3.22 GDDRX1 aligned |
| Board skew, matched +-5 mm | +-0.035 ns | rule section 6 |
| Edge / threshold at the FX3 | +-0.2 ns | SI section 5 |

Result: setup +1.96 ns, hold +3.46 ns, PCLK high/low +0.30 ns: PASS.

Read (FX3 -> FPGA: DQ, FLAGA-D): the data comes back one round trip
after the PCLK edge: ECP5 output delay + flight + FX3 tCO + flight +
ECP5 input delay.

| Item | Value | Source |
|---|---|---|
| ECP5 IOLOGIC clock -> PCLK pad | 1.43 ... 2.96 ns | Trellis (ODDRX1F 0.86 + PIO 1.52-1.79); fast corner x0.6 and SLOW +0.3 ns ASSUMED |
| Round-trip flight PCLK + DQ | 1.29 ... 1.34 ns | section 3 |
| FX3 tCO data / tCFLG flags | 8.0 / 8.0 ns max | FX3 Tables 9, 11 |
| FX3 data hold tCDH / CTL hold tCOH | 2.0 / 0 ns min | FX3 Tables 9, 11 |
| ECP5 pad -> IOLOGIC | 0.74 ... 1.35 ns | Trellis; x0.6 ASSUMED |
| IREG setup / hold | 0.378 / 0.285 ns | Trellis IOLOGIC IREG |
| Capture clock jitter + skew | 0.40 ns | DS-02012 Table 3.23; skew ASSUMED |

Data valid at the IOLOGIC from 13.65 to 15.45 ns after the clk100 edge
that makes PCLK. The raw FX3 window is 10 + 2 - 8 = 4 ns; the FPGA
output and input delay spread (2.1 ns) uses half of it.
- Read data, capture phase trained: PASS, +0.37 ns. Capture edge about
  4.55 ns after the clk100 edge (about 164 degrees).
- Read data, fixed phase: FAIL, -0.13 ns (PLL phase accuracy +-5 %).
- Flags: tCOH = 0 leaves no window (-0.63 ns). Rule G5.
- Shorter GPIF traces do not improve the window: the flight time is a
  fixed offset; only its variation counts.

### 4.4 SPI buses and other low-speed lines

| Bus | Bank / VCCIO | Receiver levels | Driver levels | Max clock | Use | Result |
|---|---|---|---|---|---|---|
| ADC SPI (SCLK, CSB, SDIO 3-wire) | 6 / 1.8 V | AD9251 VIH 1.2 V, VIL 0.8 V (Table 3); ECP5 VIH 0.65 VCCIO | ECP5 LVCMOS18; AD9251 SDIO 1.8 V CMOS | tCLK >= 40 ns: 25 MHz; tDS/tDH 2 ns; SDIO turn-around 10 ns | <= 10 MHz | PASS |
| LO SPI (LO_SPI_CLK, LO_SPI_DATA, LE x2) | 2 / 3.3 V | MAX2871 VIH 1.5 V, VIL 0.4 V | ECP5 LVCMOS33 | tCP >= 50 ns: 20 MHz; tLES 20 ns | <= 10 MHz | PASS |
| MAX2871 MUX / LD | 2 / 3.3 V | ECP5 VIH 2.0 V | MAX2871 VOH VCC - 0.4 V | static / readback | - | PASS |
| PE4312 serial (C16, data, LE) | 3 / 3.3 V | VIH 1.17 V, VIL 0.6 V | ECP5 LVCMOS33 through 10 kohm (CONNECTIONS.md 3.2) | 10 MHz, but 10 kohm x (pin + trace, about 3 pF) = 30 ns | <= 1 MHz | PASS at 1 MHz |
| FPGA configuration (FX3 SPI master -> slave SPI) | 8 / 3.3 V; FX3 VIO4 3.3 V | LVCMOS33 | LVCMOS33 | FX3 SPI max 33 MHz | <= 20 MHz until checked | PASS (open item Q5) |
| FX3 boot flash W25Q128 | VIO4 3.3 V | 3.3 V | 3.3 V | flash 133 MHz | FX3 boot rate | PASS |
| RF switch controls, enables | 6 / 1.8 V, 1, 3 / 3.3 V | static | static | - | - | PASS (levels in CONNECTIONS.md 3) |

DC levels of the fast buses:
- AD9251 (DRVDD 1.8 V) -> ECP5 LVCMOS18: VOH >= 1.75 V at 0.5 mA, VOL <=
  0.2 V; ECP5 VIH 0.65 x 1.71 = 1.11 V, VIL 0.60 V: PASS. Register 0x14
  bits 7:6 = 10 (1.8 V CMOS mode, firmware/NOTES.md 1).
- ECP5 LVCMOS33 8 mA -> AD9744: VOH >= 2.9 V, VOL <= 0.4 V; AD9744 VIH
  2.1 V, VIL 0.9 V: PASS. AD9744 DVDD is 3V3_A and VCCIO2 / VCCIO1 is
  3V3_D: a static high level must stay below DVDD + 0.3 V; the tolerance
  difference of the two 3.3 V rails must stay below 0.3 V (open item Q4).
- ECP5 LVCMOS18 -> FX3 VIO1 1.8 V: FX3 VIH = VCC - 0.4 V, VIL = 0.25 VCC
  (0.43 V at 1.71 V). ECP5 VOH >= VCCIO - 0.4 V and VOL <= 0.4 V at the
  rated current (Table 3.12): 0 V / 0.03 V margin at the rated current.
  The FX3 input takes about 1 uA, so the real levels are near the rails.
  Same rail (1V8_D) on both sides. PASS with small paper margin.
- FX3 -> ECP5: VOH >= 0.9 VCC, VOL <= 0.1 VCC: PASS.
- LMK00105 bank A -> ECP5 (P6) and AD9251 CLK+; bank B -> AD9744 CLOCK
  (rail-to-rail CMOS required, page 15): VOH VDDO - 0.1 V: PASS.

## 5. Signal integrity

Method (`sim/timing/si_sim.py`, ngspice, lossless T line): driver =
ramp + R_drv + package (1.5 nH, 1 pF); line = Z0 and delay from section
2 and 3; receiver = 1.5 nH + C_in + ESD diodes. The driver brackets are
ASSUMED (no IBIS): ECP5 LVCMOS33 8 mA 20/30/45 ohm, LVCMOS18 25/40/60
ohm, tr 0.5-0.6 ns (FAST) and 1.2-1.5 ns (SLOW); AD9251 30/50/80 ohm;
FX3 25/45/70 ohm; LMK00105 35/50/70 ohm (50 ohm typ in SNAS579). Lines:
the buses are Default class 0.15 mm on L3/L4 = 71.8 ohm; clocks are
CLK50 = 49.8 ohm.

| Net (as drawn / proposal) | Series R | Overshoot (V) | Monotonic | Edge in VIL-VIH band (ns) |
|---|---|---|---|---|
| DAC_D, 49 mm | 22 ohm at the FPGA | 0.00-0.67 | yes | 0.24-0.57 |
| DAC_D | 22 ohm at the DAC (wrong end) | 0.19-0.75 | yes | 0.23-0.52 |
| DAC_D, proposal S1 | 33 ohm at the FPGA | 0.00-0.35 (SLOW: <= 0.21) | yes | 0.26-0.61 |
| TXQ_D, 62 mm | 22 ohm at the FPGA | 0.01-0.69 | yes | 0.24-0.56 |
| ADC_D, 46 mm | 22 ohm at the ADC | <= 0.11 | yes | 0.27-0.66 |
| GPIF_PCLK, 92 mm | 22 ohm at the FX3 (as drawn) | 0.04-0.68 | yes | 0.39-0.99 |
| GPIF_PCLK, proposal S2 | 22 ohm at the FPGA | 0.00-0.37 (SLOW: <= 0.26) | yes | 0.42-1.11 |
| GPIF_DQ write, 100 mm | 22 ohm at the FX3 | 0.05-0.68 | yes | 0.39-0.98 |
| GPIF_DQ write, proposal S2 | 22 ohm at each end | 0.00-0.30 (SLOW: <= 0.21) | yes | 0.48-1.17 |
| GPIF_DQ read | 22 ohm at the FX3 | 0.00-0.35 | yes | 0.26-0.55 |
| GPIF_DQ read, proposal S2 | 22 ohm at each end | 0.00-0.22 | yes | 0.33-0.68 |
| CLK_FPGA, 34 mm | 33 ohm | none | yes | 0.33-0.81 |
| CLK_ADC, 60 mm (threshold CLK- 0.69 V) | 33 ohm | none | yes | - |
| CLK_DAC + CLK_DACQ split at Q2 (as drawn) | 2 x 33 ohm | none | yes, with a shelf near 0.55 VDDO | 0.54-1.51 |
| same, 2 x 0 ohm | 0 ohm | 0.15-0.72 | NO (3 crossings) | 0.23-1.49 |
| same, lengths matched, 2 x 10 ohm | 10 ohm | none | yes | 0.33-1.40 |
| CLK_DACQ on its own output, proposal S3 | 10 ohm | <= 0.14 | yes | 0.18-0.33 |
| CLK_DACQ on its own output | 33 ohm | none | yes | 0.25-1.07 |

Conclusions:
- 160 MHz CMOS DAC bus: no ringing through the threshold band in any
  case. With 22 ohm and a strong driver the overshoot (0.67 V) exceeds
  the AD9744 absolute maximum (DVDD + 0.3 V); the ESD diodes conduct at
  each edge. 33 ohm (S1) gives 71.8 ohm lines a source match of 53-78
  ohm. Keep SLEWRATE=SLOW (it halves the overshoot and lowers the
  digital feed-through into the DAC output).
- 100 MHz GPIF: a series resistor at the receiver end does not damp the
  first reflection at the receiver. For the FPGA-driven lines the
  overshoot at the FX3 reaches 0.69 V (FX3 absolute maximum VCC +
  0.3 V). Proposal S2.
- Clocks CLK_FPGA and CLK_ADC: clean, monotonic.
- CLK_DAC split: monotonic, but the far ends see a first step at about
  0.55 x 3.3 V, between VIL and VIH of the AD9744 CLOCK input. The edge
  stays 0.5-1.5 ns in the threshold band (with a fast LMK edge of
  0.3 ns). A slow edge converts noise into clock jitter, and the
  crossing time of the two branches depends on the threshold of each
  part (I/Q skew uncertainty about +-0.3 ns). Proposal S3.
- These are bracket results. Repeat with IBIS models (open item Q1).

## 6. Layout rules (length groups)

| Group | Nets | Reference | Tolerance | Class / layer | Other rules |
|---|---|---|---|---|---|
| ADC | ADC_D0-13, ADC_OR | ADC_DCO | +-5 mm (+-35 ps) | Default 0.15 mm, L3 (GND L2 reference) | 22 ohm within 3 mm of the ADC pin; total <= 50 mm |
| DAC #1 | DAC_D0-13 | among themselves | +-2.5 mm (+-18 ps) | Default 0.15 mm, L3 or L4 | series R within 5 mm of the FPGA ball (driver end) |
| DAC #2 | TXQ_D0-13 | among themselves | +-2.5 mm (+-18 ps) | Default 0.15 mm, L3 or L4 | series R within 5 mm of the FPGA ball (driver end; gen_07 docstring says "at the DAC sheet": the position is a layout matter) |
| DAC clocks | CLK_DAC, CLK_DACQ | each other | +-2 mm (+-14 ps) | CLK50, same layer | I/Q skew, section 4.2; now 44 mm apart: add length to CLK_DACQ or move U7006 / U501 |
| DAC #1 vs DAC #2 data | DAC_D*, TXQ_D* | each other | +-10 mm | - | only when one PLL phase serves both DACs (G2 uses two phases: then no rule) |
| GPIF | DQ0-15, SLCS#, SLWR#, SLOE#, SLRD#, PKTEND#, A0, A1, FLAGA-D, FX3_FPGA_RESET_N, FX3_FPGA_MODE | GPIF_PCLK | +-5 mm (+-35 ps) | Default 0.15 mm, one layer pair, L3 preferred | series R position per S2; total as short as possible (now about 95 mm, Q6) |
| CLK_FPGA | CLK_FPGA | - | none (calibrated) | CLK50 | <= 40 mm; 33 ohm at the LMK |
| CLK_ADC | CLK_ADC | - | none | CLK50, L1 or L3 | jitter-critical: GND both sides, no parallel run with any bus, no via change in the ADC can |

General rules:
1. Route each bus over a solid reference. L3 has L2 (solid GND). L4 has
   L5 (power plane with islands): an L4 trace must not cross an L5 split
   or island edge.
2. Spacing between bus traces: >= 0.30 mm gap (3W center to center) on
   parallel runs longer than 10 mm. Clocks: >= 0.45 mm gap to any other
   net.
3. Length matching with serpentines: segment gap >= 0.45 mm, put them
   at the source end, not inside the BGA fan-out.
4. Neck-down to 0.10 mm in the BGA fan-out (81.9 ohm) for at most 5 mm.
5. After routing, run `floorplan_lengths.py` with the routed lengths
   (or a KiCad length report), then `timing_budget.py`, and update the
   start phases of G2.

## 7. Required changes

### 7.1 Schematic (for the sheet owners; not done here)

| No. | Sheet | Change | Reason | Priority |
|---|---|---|---|---|
| S1 | 05, 07 | DAC_D0-13 and TXQ_D0-13 series resistors 22 ohm -> 33 ohm, at the FPGA end | overshoot 0.67 V > AD9744 abs. max DVDD + 0.3 V (section 5) | required |
| S2a | 10 | FPGA-only outputs (PCLK, SLCS#, SLWR#, SLOE#, SLRD#, PKTEND#, A0, A1): move the 22 ohm to the FPGA end (layout rule C13 changes for these lines) | overshoot 0.68 V at the FX3 > VCC + 0.3 V | required |
| S2b | 10 | GPIF_DQ0-15: add a second series position at the FPGA end (22 ohm; 0 ohm is the fallback); the 22 ohm at the FX3 stays | bidirectional: overshoot 0.68 V (write) -> 0.30 V; read 0.35 -> 0.22 V | required |
| S3 | 02 | CLK_DACQ on its own LMK00105 bank B output: the two MAX2871 references share one output (split at the source, each AC coupled as now); CLK_DAC and CLK_DACQ series 10-22 ohm | split clock: 0.5-1.5 ns shelf in the threshold band (section 5) | strongly recommended |
| S4 | 09, 10, pin map | Option: route a copy of PCLK back from the FX3 end to a clock-capable bank 7 ball (PCLKT7_0 / PCLKT7_1 now carry ADC_OEB and GPIF_A1: swap them to other balls) and capture the read data on it | removes the ECP5 output delay (1.5 ns spread) from the read round trip; the returned clock adds its own input delay spread: about +0.5 ns margin (estimate), less training risk | option |

### 7.2 Gateware rules (for the RTL owner)

- G1, I/O registers: instantiate the I/O primitives. ADC: DELAYF (or
  DELAYG `SCLK_ALIGNED`) + IDDRX1F on ADC_D0-13 and ADC_OR, SCLK =
  ADC_DCO (ball L1, primary clock, no PLL). DAC: ODDRX1F (D0 = D1) or
  OFS1P3DX. GPIF inputs: IFS1P3DX. A plain register is not packed into
  the IOLOGIC (section 2). Train the ADC delay with the AD9251 test
  patterns (register 0x0D: PN9 or alternating checkerboard), sweep
  DELAYF, use the centre of the error-free range. The test pattern also
  shows which DCO edge carries channel A.
- G2, DAC launch: one EHXPLLL on CLK_FPGA, VCO 800 MHz. Use two PLL
  outputs at 160 MHz with dynamic phase (PHASESEL / PHASESTEP), one per
  DAC bank. Start phases in section 4.2. Calibrate each DAC after each
  PLL lock (or once at the first start and store it): send a test tone,
  measure the spurs and the noise floor with the wideband receiver that
  listens to the transmitter (the TX -> RX loop-back, WBRX_LOOP_SEL,
  firmware/NOTES.md 2.5 and 3.9), sweep the phase over one period, use the
  centre of the good range. A phase step is 1/8 VCO period = 156 ps
  (FPGA-TN-02200, not verified).
- G3, GPIF write: PCLK = ODDRX1F (D0 = 1, D1 = 0) on clk100. Data and
  controls = ODDRX1F with D0 = previous value, D1 = new value: they
  change at the falling edge of clk100, in the middle of the PCLK low
  time. clk100 = VCO 800 MHz / 8. Keep the output enable of DQ in the
  IOLOGIC.
- G4, GPIF read: capture DQ with IFS1P3DX on a second 100 MHz clock with
  dynamic phase (second EHXPLLL if the first has no free output). Start
  phase: capture edge 4.55 ns after the clk100 edge. Train it at start:
  the FX3 firmware sends a known buffer (for example an incrementing
  pattern) in the read direction; sweep the phase; use the centre. Move
  the data to clk100 through a small FIFO.
- G5, flags: FLAGA-D have no valid single-cycle window. Put each flag
  through two flip-flops and treat it as one cycle late. Use the partial
  (watermark) flag with a threshold that includes the extra cycles (FX3
  tFAD 3 cycles + 2 sync cycles + pipeline).
- G6, bus turn-around: switch the FPGA DQ drivers off at least one PCLK
  cycle before SLOE# goes low (FX3 tOELZ = 0 ns). After SLOE# goes high,
  wait one cycle (tOEZ 8 ns) before the FPGA drives DQ.
- G7, I/O attributes: keep SLEWRATE=SLOW on DAC_D*, TXQ_D* and the GPIF
  outputs. Do not use DRIVE above 8 mA on the DAC buses.
- G8, SPI rates: ADC SPI <= 10 MHz, LO SPI <= 10 MHz, PE4312 <= 1 MHz.
- G9, start order: CLK_BUF_OE high, then PLL reset release, wait for
  LOCK, then the ADC delay training (G1), the GPIF read training (G4) and
  the DAC calibration (G2).
- G10, I/Q baseband equaliser (review round 3 M5): the I baseband path
  (AD9744 #1, relay K502 on sheet 05, route to sheet 07) and the Q path
  (AD9744 #2 on sheet 07) are not symmetric, and the dac_lpf_54m filters
  of the two legs differ by their part tolerances (L 2 %, C 1 %). Before
  calibration this gives an I/Q gain and phase error that changes with the
  baseband frequency (bench_wb_tx.py: 0.0005 dB / 0.08 deg at 20 MHz with
  nominal parts; ESTIMATE, not simulated: the tolerances give up to about
  0.1 dB / 1-2 deg near 50 MHz). A single gain/phase correction calibrates one frequency only.
  Put a short real FIR (8-16 taps, at 160 MSPS) on the Q channel (or I)
  before the DAC, plus the gain/phase/DC correction. Measure with the TX
  -> RX loop-back (WBRX_LOOP_SEL high, firmware/NOTES.md 3.9): sweep a
  tone over the baseband offset range (5-50 MHz), measure the image at
  each offset, fit the FIR. A dummy relay in the Q path would not remove
  the filter mismatch, so the hardware stays as it is.
- FX3 firmware: set the GPIF drive strength to half
  (CyU3PSetPportDriveStrength); the SI bracket with the strong FX3 driver
  (25 ohm) gives 0.35 V overshoot at the FPGA.

## 8. Constraints proposal (for the pin-map owner)

nextpnr-ecp5 uses FREQUENCY and BLOCK. It ignores INPUT_SETUP and
CLOCK_TO_OUT without a warning (section 2). These lines are thus for
documentation and for a Diamond cross-check; the real timing closure of
the pins is the IOLOGIC placement and the trainings of section 7.2.
`fpga_pinmap.py` already writes the FREQUENCY PORT lines of ADC_DCO,
CLK_FPGA, CLK_TCXO_SQ and EXP_REF_IN.

```
# ---- clocks (nextpnr uses these) ----------------------------------------
FREQUENCY PORT "CLK_FPGA" 160.000000 MHZ;     # already in xqsdr_main.lpf
FREQUENCY PORT "ADC_DCO"   80.000000 MHZ;     # already in xqsdr_main.lpf
# PLL outputs: nextpnr derives them from the EHXPLLL parameters. Give
# them a name in the RTL and constrain them if the RTL uses a fabric
# divider or a clock mux:
# FREQUENCY NET "clk_dac_i" 160.000000 MHZ;
# FREQUENCY NET "clk_dac_q" 160.000000 MHZ;
# FREQUENCY NET "clk100"    100.000000 MHZ;
# FREQUENCY NET "clk100_rx" 100.000000 MHZ;
BLOCK RESETPATHS;
BLOCK ASYNCPATHS;
# Clock domain crossings are through FIFOs or synchronisers only:
# BLOCK PATH FROM CLKNET "ADC_DCO_c" TO CLKNET "clk160";

# ---- I/O timing (documentation; Diamond syntax, nextpnr ignores) ----------
DEFINE PORT GROUP "ADC_BUS" "ADC_D*" "ADC_OR";
DEFINE PORT GROUP "DAC_BUS" "DAC_D*";
DEFINE PORT GROUP "TXQ_BUS" "TXQ_D*";
DEFINE PORT GROUP "GPIF_OUT" "GPIF_DQ*" "GPIF_SLCS_N" "GPIF_SLWR_N" "GPIF_SLOE_N"
                             "GPIF_SLRD_N" "GPIF_PKTEND_N" "GPIF_A0" "GPIF_A1";
DEFINE PORT GROUP "GPIF_IN"  "GPIF_DQ*" "GPIF_FLAGA" "GPIF_FLAGB" "GPIF_FLAGC" "GPIF_FLAGD";

# ADC: edge-aligned source, both DCO edges (DDR). Data valid from
# UI - 1.05 ns before each DCO edge to 1.05 ns before it (section 4.1).
INPUT_SETUP GROUP "ADC_BUS" 5.200000 ns HOLD -1.050000 ns CLKPORT "ADC_DCO";

# DAC #1: relative to CLK_FPGA at the pin, launch phase 0, typical LMK
# delays and the floor-plan lengths: the 2.59 ns window that an
# uncalibrated tCO (1.5-5.0 ns) cannot meet (section 4.2, rule G2).
CLOCK_TO_OUT GROUP "DAC_BUS" MAX 3.460000 ns MIN 0.870000 ns CLKPORT "CLK_FPGA";
# DAC #2 (CLK_DACQ 44 mm shorter than CLK_DAC):
CLOCK_TO_OUT GROUP "TXQ_BUS" MAX 3.130000 ns MIN 0.530000 ns CLKPORT "CLK_FPGA";

# GPIF write: forwarded PCLK. Data must change 0.5 ns or more after the
# PCLK rising edge and 2.0 ns or more before the next one (design value
# 5.0 ns, rule G3).
CLOCK_TO_OUT GROUP "GPIF_OUT" MAX 8.000000 ns MIN 0.500000 ns CLKNET "clk100" CLKOUT PORT "GPIF_PCLK";

# GPIF read: data at the FPGA pad 12.30 ns (latest valid) to 14.72 ns
# (earliest change) after the clk100 edge that launches PCLK; flags to
# 12.72 ns. Capture with the trained clock (rule G4); flags are
# synchronised (rule G5):
# INPUT_SETUP GROUP "GPIF_IN" ... relative to clk100_rx after training.
```

## 9. Open questions

| No. | Question | Effect |
|---|---|---|
| Q1 | IBIS models of AD9251, AD9744, ECP5 (Diamond IBIS export), FX3 and LMK00105: get them manually (browser download) and repeat section 5 with the real I-V / V-t data. | SI results are brackets |
| Q2 | AD9251 tSKEW and tPD have typical values only (Table 4). Ask ADI for the limits, or rely on the training of G1. | ADC budget uses +-0.5 ns ASSUMED |
| Q3 | ECP5 minimum tCO, slow-slew adder and I/O delay at the fast corner are not in DS-02012 v2.2 (Diamond has them). Check v3.4 and a Diamond timing report of the DAC and GPIF ports. | DAC and GPIF numbers ASSUMED |
| Q4 | Tolerance of 3V3_A (DAC DVDD) against 3V3_D (VCCIO 1, 2): a static high level above DVDD + 0.3 V is outside the AD9744 absolute maximum. Check the regulator tolerances (sheet 01). | AD9744 input stress |
| Q5 | ECP5 slave SPI maximum clock (DS-02012 sysCONFIG table) against the FX3 SPI rate during configuration. | configuration speed only |
| Q6 | GPIF length about 95 mm (gen_10 rule: < 50 mm). Option: move the FX3 down beside the ADC can, or rotate the FPGA. Timing passes either way; SI and crosstalk improve. | layout |
| Q7 | The LMK00105 tPD at VDDO 1.8 V and the skew between bank A and bank B are not specified. Calibration (G2) removes them; check on the first board (scope on CLK_FPGA and CLK_DAC). | uncalibrated DAC timing |
| Q8 | The I/Q skew: match CLK_DAC / CLK_DACQ (+-2 mm) in the layout, or add a fractional-delay filter in the DUC. Decide with the layout owner. | WB TX image rejection |
| Q9 | ECP5 dynamic phase step size (1/8 VCO period) and DELAYF tap size: confirm in FPGA-TN-02200 and FPGA-TN-02035. | training resolution |

## 10. Files

| File | Content |
|---|---|
| `sim/timing/floorplan_lengths.py` | trace length and flight time estimate from the floor plan (out/lengths.json) |
| `sim/timing/timing_budget.py` | static timing budgets with sources (out/budget.md) |
| `sim/timing/si_sim.py` | ngspice SI sweeps (out/si_results.json) |
| `sim/timing/io_timing_top.v`, `run_nextpnr.py` | nextpnr probe of the I/O primitives on the real balls (out/nextpnr.log) |

Order: `floorplan_lengths.py`, `si_sim.py`, `timing_budget.py`. The
nextpnr probe needs yosys and nextpnr-ecp5 (`OSS_CAD=/path/to/oss-cad-suite`).
