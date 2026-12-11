# Connection specification

This file defines the sheets, the net names, the power tree, the FPGA bank
plan and the cable between the two boards. The schematic generators follow
this file. If a generator needs a change, change this file first.

Status: draft. Items marked OPEN wait for datasheet data from the symbol work.

## 1. Main board sheets

| Sheet | Content |
|---|---|
| 01_power | USB-C VBUS, DC input, protection, TPS2121, TPS63070, bucks, LDOs, power-good chain |
| 02_clock | SiT9365, LMK00105, TCXO and squarer, MAX-M10S GPS |
| 03_hf_rx | Protection, 6-band BPF with relays, limiters, PE4312, PHA-13LN+ with relay bypass, 54 MHz anti-alias LPF |
| 04_adc | AD9251, input transformers (channel A ADT1-6T+, 0.03-125 MHz, for the LW/MW arm; channel B ADT1-1WT+) and RC networks, references, coupler-sample relay on channel B, relay driver channel of the LW/MW arm |
| 05_dac | AD9744, output transformer, reconstruction LPF, HF TX OUT, split to WB TX |
| 06_wb_rx | Bias-tee, LNA1 with bypass, LNA2 (330 MHz high-pass, 430 MHz and up) with bypass, TX loop-back select, 8 sub-band arms (incl. GNSS SAW), LTC5510 RX with 4:1 output, IF amplifier PHA-13LN+, IF BPF 45-75 MHz or 125-155 MHz (PE42420 pair, DECISIONS 14) as the last stage before the ADC, U.FL test port |
| 07_wb_tx | ADL5375-05 IQ modulator (I from the sheet 05 DAC via K502, Q from a second AD9744 here), 5V0_IQ LDO, LTC5510 TX (144-146 MHz, 4:1 output), PE42420 source select, sub-band filters, PHA-1+ driver, PE42420 pair with the 2 m harmonic LPF, loop-back tap, WB TX OUT, U.FL test port at IF_TX |
| 08_lo | 2x MAX2871 with loop filters and output networks (LO2 output B to the ADL5375) |
| 09_fpga | ECP5 banks, VCC/VCCAUX decoupling, configuration straps, JTAG, LEDs, expansion headers P1 (2x20) and P2 (2x8) with their power switches (section 3.3) |
| 10_usb | FX3, USB-C receptacle, 19.2 MHz crystal, boot SPI flash, PMODE straps |
| 11_pa_if | RJ45, RS-485 transceiver, PTT and interlock, coupler sample input |

## 2. Power tree (main board)

Generator: `main/gen_01_power.py` (its docstring has the current budget, the
dropout and thermal checks and the TPS2121 calculation).

```
VBUS (USB-C, 5 V) -------------------------------------------+
DC_IN (XT30, 9-16 V) - fuse 3 A - P-FET (AO3407A) - TVS1800 -+-> TPS2121 (IN1 = DC, priority; IN2 = VBUS)
                                                                 |
                                                               VSYS (4.3-16 V)
              +--------------------------------------------------+--------------------------------+
     TPS63070 buck-boost                   TPS62933F buck, 500 kHz                  TPS62933F buck, 500 kHz
     V5P6 (5.61 V)                         V5P6_TX (5.61 V), EN = EN_5V0_TX         V3P8 (3.79 V)
              |                            (DC input only)                                   |
  TPS7A2050 (EN from FPGA):                          |                 TPS62A02A: 3V3_D --> TPS7A2018: 1V8_D
    5V0_LNA, 5V0_HF; LT3045: 5V0_IF  TPS7A2050: 5V0_TX (EN_5V0_TX)     TLV75725P: 2V5_AUX (ECP5 VCCAUX)
  TPS7A2050 (always on):             TPS7A2050: 5V0_TXMIX (EN_5V0_TXMIX)
    5V0_USBC (HD3SS3220 VDD5)        TPS7A2050 x2 (sheet 07): 5V0_IQ,  TPS62A02A: 1V1_CORE (ECP5 VCC)
                                       5V0_IQ2 (EN_5V0_IQ)             TPS62A02A: 1V2_FX3 (FX3 VDD, AVDD, U3 PHY)
  V5P6 direct: TPS2553 bias-tee,                                       TPS7A2033: 3V3_LO1, 3V3_LO2 (MAX2871 #1, #2)
    relay coils (TPL7407LA)                                            LP5907-3.3: 3V3_CLK (sheet 02)
                                                                       LP5907-3.3: 3V3_A --> TPS7A2018: 1V8_A (AD9251 AVDD)
```

Rail loads:

| Rail | Loads (max mA, use of the regulator rating) |
|---|---|
| 5V0_LNA | PGA-103+ (LNA1) 120, TQL9092 (LNA2) 85: 205 mA, 68 % |
| 5V0_IF | LTC5510 RX (EN = rail through 10 kΩ) 113, PHA-13LN+ IF amplifier 162 (review round 3 M1; was PGA-103+ 120): 275 mA, 55 % of the LT3045 (500 mA; was 92 % of a TPS7A2050, sheet 01 CHANGE 9) |
| 5V0_HF | PHA-13LN+ HF preamp: 162 mA, 54 %. The preamp bypass relays K307/K308 are on V5P6 |
| 5V0_TX | PHA-1+ driver: 180 mA, 60 %. Input V5P6_TX |
| 5V0_TXMIX | LTC5510 TX (EN = rail through 10 kΩ): 113 mA, 38 %. TPS7A2050 on sheet 01 from V5P6_TX, EN_5V0_TXMIX from the FPGA |
| 5V0_IQ | ADL5375-05: 203 mA, 68 %. TPS7A2050 on sheet 07 from V5P6_TX, EN_5V0_IQ from the FPGA |
| 5V0_IQ2 | PGA-103+ TX pre-driver: 120 mA, 40 %. TPS7A2050 on sheet 07 from V5P6_TX, EN_5V0_IQ |
| V5P6 | 5V0_LNA, 5V0_IF, 5V0_HF, 5V0_USBC, 5V0_EXP (P1, 300 mA, +15 % of the TPS63070) LDOs; TPS2553 bias-tee 347; relay coils through TPL7407LA (6 on at most: 147), LT3045 GND current 10: 1147 mA, TPS63070 57 % (1447 mA, 72 % with 5V0_EXP at its 300 mA limit) |
| V5P6_TX | 5V0_TX, 5V0_TXMIX, 5V0_IQ, 5V0_IQ2 LDOs: 616 mA, TPS62933F 21 % |
| 3V3_LO1, 3V3_LO2 | MAX2871 #1, #2 |
| 3V3_CLK | SiT9365, LMK00105, TCXO, 1V8_CLK LDO (sheet 02) |
| 3V3_A | AD9744 analog, PE4312, PE42420, SKY13418 VDD (switch VDD rail), 1V8_A |
| 1V8_A | AD9251 AVDD |
| 3V3_D | FPGA VCCIO 0/1/2/3/8, FX3 VIO2-5 and CVDDQ, GPS, boot flash, RS-485, logic; 3V3_EXP (P1, TPS2553, 565 mA max) |
| 1V8_D | FPGA VCCIO 6/7, FX3 VIO1, AD9251 DRVDD |

- The DC input range is 9-16 V. The TPS2121 OV1 turns the DC input off above
  16.6/17.4/18.0 V (min/typ/max).
- CHANGE 2026-12-10 (transmit converter): the transmit rails 5V0_TX,
  5V0_IQ and 5V0_IQ2 (616 mA max) moved from V5P6 to V5P6_TX, a second
  TPS62933F (same part, same circuit as V3P8, FB 300k/49.9k). Reason: with
  the TQL9092, the 5V0_IQ/5V0_IQ2 rails and six relay coils, V5P6 would
  carry 1.71 A max (86 % of the TPS63070 2 A). Now V5P6 carries 1.10 A max.
  The buck needs VSYS of about 5.8 V or more, so the transmit rails work
  only from the DC input. Its EN is EN_5V0_TX: each transmit mode needs the
  PHA-1+ driver on 5V0_TX, so the converter is on only when a transmit path
  can be on and does not switch during receive. FPGA rule: EN_5V0_TX,
  EN_5V0_TXMIX and EN_5V0_IQ stay low when PWR_ST_DC is low (USB only),
  and go low within 1 ms when PWR_ST_DC falls.
- CHANGE 2026-12-10 (5V0_TX load): 5V0_TX carried the PHA-1+ driver and
  the LTC5510 TX mixer, 293 mA max, 98 % of the TPS7A2050 rating. The TX
  mixer now has its own TPS7A2050 (same part) on 5V0_TXMIX, input
  V5P6_TX, enable EN_5V0_TXMIX from the FPGA (100 kΩ pull-down). The mixer
  EN connects to 5V0_TXMIX through 10 kΩ (section 3.2).
- CHANGE 2026-12-10: TPS62A02 (VIN max 5.5 V) and LP5907 (VIN max 5.5 V)
  cannot run from V5P6 (5.46-5.76 V). They run from the new V3P8 rail.
  5V0_RX is split into 5V0_LNA, 5V0_IF and 5V0_HF; 3V3_A is split into
  3V3_LO1, 3V3_LO2, 3V3_CLK and 3V3_A.
- USB-only mode (bench_power.py): digital base 3.35 W, with HF receive
  4.25 W (in the Type-C 1.5 A case, 7.5 W; also fits a USB 3 default port,
  4.5 W, with little margin), with WB receive 5.71 W (needs a Type-C 1.5 A
  source; review round 3: the PHA-13LN+ IF amplifier adds 42 mA at 5 V,
  about +0.24 W, so about 5.95 W; bench_power.py not run again). No
  transmit on USB only. The HD3SS3220 reports the advertised
  current over I2C (USBC_SCL/SDA).
- Relay coils (G6K-2F-Y, 5 V) operate from V5P6 through TPL7407LA drivers
  (sheets 03, 04, 05; COM = V5P6). Thirteen relays (2026-12-11: LW/MW
  input and output relays K311/K312, both on U402 channel 2); at most six
  are on at the same time (one HF band relay, K307 + K308 preamp, K401,
  K501, K502; the LW/MW pair replaces a band relay and the preamp pair,
  the firmware does not use the preamp with the LW/MW arm).
  5.6 V is 112 % of the nominal coil voltage; the Omron maximum voltage is
  150 % (K106-E1-11 p.3, defined as a short-time value). Each coil has 22 Ω in series: 5.00–5.27 V at the coil
  over the V5P6 range (100–105 %). TPL7407LA, not TPL7407L: full drive
  from VCOM 6.5 V instead of 8.5 V.
- Power-good and enables to the FPGA: `main/nets/01_power.json`
  (PWR_ST_DC, PG_V5P6, PG_3V3_A, EN_5V0_LNA/IF/HF/TX/TXMIX, PWR_SYNC_V5P6) and
  `main/nets/07_wb_tx.json` (EN_5V0_IQ). EN_5V0_TX is also the EN of the
  V5P6_TX converter.
- Sequencing (benches `sim/bench_power.py` seq and `sim/bench_fpga_power.py`;
  CHANGE 2026-12-10, review A). Order:
  1. VSYS; V5P6 and 5V0_USBC; V3P8 (4.8 ms soft start) with the V3P8
     LDOs 3V3_LO1/2, 3V3_CLK, 3V3_A (-> 1V8_A).
  2. ECP5 core group: PWR_CORE_EN (100 kΩ / 100 nF from V3P8) enables
     1V1_CORE (VCC) and 2V5_AUX (VCCAUX, TLV75725P from V3P8).
  3. 3V3_D (VCCIO 0-3, 8): its EN (PWR_IO_EN, 100 kΩ / 100 nF from V3P8)
     is held low by the open-drain PG of the 1V1_CORE buck.
  4. 1V8_D (VCCIO 6, 7) and 1V2_FX3: TPS3808G33 (3V3_A > 3.07 V, 6 ms
     delay, VDD and pull-up on 3V3_D): 3V3_A (switch VDD) before 1V8_D.
  5. FX3 RESET# (PG_DIG = PG of the 3V3_D and 1V2_FX3 bucks + RC on
     sheet 10) about 10 ms after the last FX3 rail.
  Rule: VCC > 1.00 V and VCCAUX > 2.20 V (VPORUP max, FPGA-DS-02012 v3.4
  Table 3.4) before any VCCIO rail passes 0.5 V. Reason: DS-02012 3.6 and
  Table 3.5 note 5: with VCCIO present and VCC below POR the A/B and C/D
  ball pairs of banks 2, 3, 6, 7 are a low-impedance path (IDK +-33 mA,
  "device damage may occur"). DS-02012 2.14.2 and FPGA-TN-02038 section 4
  recommend VCCIO "before or together with" VCC/VCCAUX for predictable
  I/O states only; that is covered by external pull-ups/pull-downs on
  every control output and on CLK_BUF_OE, ADC_OEB and GPIF_SLCS_N.
  Power-down: the TPS3808 disables 1V8_D first, but VCC drops below
  VPORDN (0.77 V) while 3V3_D is 2.18 V and 1V8_D 1.56 V; 1.6 ms later
  they are still 0.63 V and 0.72 V (bench_power.py pdown). The pair rule
  of `fpga_pinmap.py` (no safety output paired with a line that another
  part can hold high) and the series/pull-up resistors limit the pair
  currents in that window to a few mA.
  ECP5 ramp 0.01-10 V/ms on every supply (Table 3.3). HD3SS3220 VDD5
  2 ms before VCC33 (3V3_D). V5P6_TX starts only with EN_5V0_TX (after
  FPGA configuration); the 5V0_TX, 5V0_TXMIX, 5V0_IQ and 5V0_IQ2 LDOs
  follow its soft start (33 nF: 4.8 ms).
- LDO reverse current (review B5): a 1N5819WS Schottky from OUT (anode) to
  IN (cathode) at the LT3045 of 5V0_IF (not needed by the LT3045, which
  has reverse-current protection; kept for the rule) and at the TPS7A20 of 5V0_TX, 5V0_TXMIX, 3V3_LO1,
  3V3_LO2, 5V0_USBC (sheet 01), 5V0_IQ and 5V0_IQ2 (sheet 07), and at the
  1V8_CLK LP5907 (sheet 02). TPS7A20 reverse current max 15 mA
  (SBVS338H 6.3.7). Bench: bench_power.py pdown and txoff.
- TPS2553 (bias-tee): RILIM = 86.6 kΩ (271 / 306 / 347 mA min / nom / max).
  Supply from V5P6 (absolute maximum 7 V). EN has a pull-down, so the bias-tee
  stays off at power-up. FAULT is open drain and needs a pull-up.
- LMK00105 sequencing: VDDO must never exceed VDD. Sheet 02 supplies bank A
  from 1V8_CLK, an LDO on 3V3_CLK.

## 3. FPGA bank plan (LFE5U-25F, caBGA256)

The ball assignment is generated: `hardware/main/fpga_pinmap.py` reads the
`main/nets/*.json` files and writes `main/ball_map.json`. The table below is
the bank plan of ball_map.json (2026-12-10). If they differ, ball_map.json
is correct.

| Bank | IO used | VCCIO | Connected to |
|---|---|---|---|
| 6 | 32 | 1.8 V | AD9251 data D0–D13 + DCO + OR (16), AD9251 SPI (3), FPGA sample clock CLK_FPGA from LMK bank A (1, clock pin), RF switch controls (12): SKY13418 RX pair (WBRX_SB_V1–V3) and TX pair (WBTX_SB_V1–V3), PE42420 pairs (WBRX_L1_SEL, WBRX_L2_SEL, WBRX_IF_SEL, WBTX_MOD_SEL, WBTX_PRE_SEL), loop-back PE42420 WBRX_LOOP_SEL (review round 3 M5, ball P5 = PL47D, the complement ball of the CLK_FPGA PLL input P6: a static control line, it changes only at a mode change). Bank 6 is full. |
| 7 | 31 | 1.8 V | FX3 GPIF II, 16 bit: DQ0–DQ15, PCLK, SLCS (1 kΩ pull-up), SLWR, SLRD, SLOE, PKTEND, A0, A1, FLAGA–FLAGD, FX3 GPIO to FPGA (reset, mode); AD9251 OEB (ADC_OEB, ball K1, 1 kΩ pull-up) |
| 0 | 24 | 3.3 V | LEDs (3), expansion P1 GPIO EXP_IO0–8, P1 I2C (2), EXP_PTT_OUT, EXP_PWR_EN, EXP_PWR_FAULT_N, debug UART (2), I2C temperature sensor (3, with ALERT), TPS2121 status PWR_ST_DC, LMK00105 output enable CLK_BUF_OE (ball A7, 10 kΩ pull-down) |
| 1 | 32 | 3.3 V | AD9744 #2 data TXQ_D0–TXQ_D13 (Q channel, sheet 07), regulator enables EN_5V0_LNA / IF / HF / TX / TXMIX / IQ, power-good PG_V5P6 and PG_3V3_A, PWR_SYNC_V5P6, HD3SS3220 interrupt and I2C (3), P2 inputs and outputs (EXP_REF_IN on C8 PCLKT1_0, EXP_TRIG_IN, EXP_PTT_IN_N, EXP_UART_TX/RX, EXP_PPS_N) |
| 2 | 32 | 3.3 V | AD9744 #1 data DAC_D0–DAC_D13 + DAC_SLEEP + DAC_IF_SEL (HF/IF split relay, sheet 05), MAX2871 x2 (LO_SPI_CLK, LO_SPI_DATA shared; LE, CE, RFOUT_EN, MUX, LD each), expansion P1 GPIO EXP_IO9–12 |
| 3 | 32 | 3.3 V | PE4312 serial (3), HF BPF relay drivers (6), HF preamp bypass, ADC-B relay (ADCB_SEL), DAC I/Q relay (DAC_IQ_SEL, sheet 05), bias-tee EN and FAULT (FAULT on M16, pair rule), RS-485 (TX, RX, DE), PA_PTT_N, PA_INTLK_DRV, PA_INTLK_IN, GPS UART (2), PPS, GPS reset, TCXO clock CLK_TCXO_SQ (squared, clock pin), expansion P1 GPIO EXP_IO13–16, LW/MW arm relay line HFRX_LF_ON (P12) and wideband wide-path switch WBRX_WIDE_SEL (R16), both former P1 GPIO (2026-12-11), EXP_VSYS_EN (N12, pair ball of WBRX_BT_EN) |
| 8 | config | 3.3 V | Master SPI configuration from the FPGA's own flash U902 (normal); slave SPI from the FX3 as fallback: MCLK/CCLK, MOSI, MISO, CSSPIN, IO2, IO3, PROGRAMN, INITN, DONE, CFG straps |

- Pair rule (`fpga_pinmap.py`, FPGA-DS-02012 v3.4 3.6): on banks 2, 3, 6,
  7 a safety output (WBRX_BT_EN, EN_5V0_*) does not share an A/B or C/D
  ball pair with a net that another part can hold high before
  configuration. WBRX_BT_FAULT_N (10 kΩ pull-up) was the pair of
  WBRX_BT_EN (M12/N12); it is now on M16 (pair ball M15 free). The other
  pairs of an FPGA output with an externally driven net are printed as
  NOTE lines by the tool and are harmless (relay driver, SPI, UART, LO
  enable, switch control lines). Fixed balls: `"ball"` in the nets file.
- LPF output attributes from the nets files (`"drive"`, `"slew"`): DAC_D*
  and TXQ_D* DRIVE=8 SLEWRATE=SLOW, GPIF outputs SLEWRATE=SLOW (nextpnr
  sets DRIVE only on 3.3 V pins).

- No LTC5510 EN is on the FPGA. The mixer EN connects to the mixer supply
  (section 3.2); EN_5V0_IF and EN_5V0_TXMIX (bank 1) switch the LDO of that
  supply and thus the mixer.
- The amplifiers have no separate enable lines: EN_5V0_LNA, EN_5V0_IF,
  EN_5V0_HF, EN_5V0_TX and EN_5V0_IQ switch their supplies.

- GPIF II width is 16 bit at 100 MHz (200 MB/s). Reason: in the 32-bit mode
  the FX3 SPI pins (GPIO53–56) become UART pins (datasheet 001-52136 Rev *Z,
  Table 7). Then the FX3 cannot load the FPGA or update its flash at run time.
  Raw mode packs 14-bit samples: 80 MSPS x 14 bit = 140 MB/s, which fits.
  TX at the full DAC rate is not possible over USB. TX always uses the DUC.
- Configuration (user decision 2026-12-10, DECISIONS.md 15): NORMAL =
  master SPI (CFG = 010) from the FPGA's own W25Q128JVSIQ (U902, bank 8,
  quad read). The FX3 cannot load the FPGA in slave SPI: it would need the
  582 KB bitstream in its RAM (192 KB available), and the shared SPI bus
  of the FX3 boot flash forbids chunking. The FX3 keeps PROGRAMN, INITN
  and DONE (restart, status). FALLBACK = slave SPI from the FX3 (CFG =
  001): swap the fitted/DNP strap positions, fit the three FX3 links on
  sheet 09, remove the MOSI/MISO pull-ups. INITN is held low by Q901/Q902
  until PG_DIG (3V3_D and 1V2_FX3 good): the first flash read happens with
  VCCIO8 at 3.3 V (FPGA-DS-02012 3.5, bench_fpga_power.py).
- The SKY13418 control pins have a +3.0 V absolute maximum. They are on a 1.8 V
  bank for this reason.
- The ball assignment uses clock-capable balls for ADC_DCO, CLK_FPGA and
  CLK_TCXO_SQ (`fpga_pinmap.py`, `clock: true` in the nets files).

## 3.1 USB 3 and FX3

- USB-C needs a SuperSpeed multiplexer, because the FX3 has one SuperSpeed
  lane and the cable can be inserted in two orientations. Without it, one
  orientation falls back to USB 2. Part: HD3SS3220IRNHR (C701817), which also
  does the CC logic (UFP/sink) and reports the advertised source current
  over I2C (address 0x47; FX3 I2C and FPGA bank 1 on the same bus).
- FX3 boot: PMODE[2:0] = 0Z1 (SPI flash, fall back to USB boot). Straps are
  resistors only. Do not connect PMODE to FPGA pins (unknown state before
  configuration). Boot flash W25Q128JVSIQ (C97521, basic part), VIO4 = 3.3 V.
  1 kΩ in series with the flash CS# and a jumper header (J1002, CS# to
  3V3_D) force the USB boot for flash recovery.
- FX3 clock: own 19.2 MHz crystal, FSLC straps for 19.2 MHz. The FX3 does not
  use the 160 MHz chain.
- Ball D11 (O[60]) stays unconnected.
- Footprints: FX3 `xqsdr:BGA-121_10x10mm_Layout11x11_P0.8mm_Ball0.3mm_Pad0.28mm_NSMD`
  (AN70707 pad size). ECP5 `xqsdr:Lattice_caBGA-256_14.0x14.0mm_Layout16x16_P0.8mm_Ball0.45mm_Pad0.36mm_NSMD`
  (footprint audit, hardware/lib/FOOTPRINTS.md).

## 3.3 Expansion headers P1 and P2

HackRF-style female headers on top for add-on boards (`main/gen_09_fpga.py`
docstring "EXPANSION HEADERS"). Samtec ESQ-120-14-G-D (P1) and
ESQ-108-14-G-D (P2), through-hole elevated sockets, 11.05 mm insulator,
fitted by hand (no 10-12 mm 2x20/2x8 socket with JLC stock). Add-on
keep-out height below the add-on board: over the 6.0 mm shield cans of
regions 03, 04 and 05a: 11.05 - 6.0 - 1.0 mm margin (can tolerance, solder
fillet, board bow) = 4.0 mm for parts on the bottom side of the add-on;
over the digital side (regions 09, 10, 12, 01; tallest main-board parts the
IHLP-2525 / XAL4020 inductors, 3.0 mm max): 11.05 - 3.0 - 1.0 = 7.0 mm.

Add-on power rules (user decision 2026-12-11, DECISIONS.md 5.1): an add-on
may draw at most 0.45 A from 3V3_EXP, 0.25 A from 5V0_EXP and 0.4 A from
VSYS_EXP. VSYS_EXP is on only with the DC input at 11 V or more (off on
USB-only power, firmware/NOTES.md section 7); an add-on must work, or stay
safe, without it. An add-on that needs more power takes it directly from
the DC source (Y cable) and connects only signals and GND to P1/P2 (no
connection to the EXP power pins, no back-feed into them). Hardware
limits: 3V3_EXP TPS2553 current limit 475 mA min (RILIM 49.9 kohm), above
the 0.45 A rule; 5V0_EXP TPS7A2050 300 mA
rating; VSYS_EXP PTC 0.5 A hold at 23 C, 1.0 A trip.

All signals 3.3 V. The 3.3 V FPGA banks are full: P1 has 17 GPIO (target 24;
19 until 2026-12-11: the former EXP_IO17 and EXP_IO18 balls P12 and R16 are
now HFRX_LF_ON and WBRX_WIDE_SEL, DECISIONS.md 16). P1 pins 36 and 37 are not
connected (reserved).
Each GPIO and I2C line has 33 Ω at the FPGA side; TPD4E05U06 ESD arrays at
the header pins. Every FPGA output that switches something (EXP_PWR_EN,
EXP_VSYS_EN, EXP_PTT_OUT) has a 100 kΩ pull-down: off before configuration.

P1 (2x20, pin 1 = odd row):

| Pin | Signal | Pin | Signal |
|---|---|---|---|
| 1 | VSYS_EXP | 2 | VSYS_EXP |
| 3 | GND | 4 | GND |
| 5 | 5V0_EXP | 6 | 5V0_EXP |
| 7 | 3V3_EXP | 8 | 3V3_EXP |
| 9 | GND | 10 | GND |
| 11 | EXP_SCL (4.7 kΩ pull-up) | 12 | EXP_SDA (4.7 kΩ pull-up) |
| 13 | EXP_IO0 (SPI SCK) | 14 | GND |
| 15 | EXP_IO1 (SPI MOSI) | 16 | EXP_IO2 (SPI MISO) |
| 17 | EXP_IO3 (SPI CS) | 18 | GND |
| 19 | EXP_IO4 | 20 | EXP_IO5 |
| 21 | EXP_IO6 | 22 | GND |
| 23 | EXP_IO7 | 24 | EXP_IO8 |
| 25 | EXP_IO9 | 26 | GND |
| 27 | EXP_IO10 | 28 | EXP_IO11 |
| 29 | EXP_IO12 | 30 | GND |
| 31 | EXP_IO13 | 32 | EXP_IO14 |
| 33 | EXP_IO15 | 34 | GND |
| 35 | EXP_IO16 | 36 | not connected (reserved) |
| 37 | not connected (reserved) | 38 | GND |
| 39 | GND | 40 | GND |

- EXP_IO0–8: bank 0 (A2, B3, A3, A4, E4, D4, C4, B4, A8; top bank,
  hot-socket safe). EXP_IO9–12: bank 2 (J15, J16, K15, K16). EXP_IO13–16:
  bank 3 (L15, M15, N11, P11). Banks 2 and 3 have no hot-socket
  support: an add-on must not drive EXP_IO9–16 while the main board is
  unpowered.
- Power: 3V3_EXP = TPS2553 from 3V3_D, 475/520/565 mA limit, FAULT to
  EXP_PWR_FAULT_N; 5V0_EXP = TPS7A2050 from V5P6 (300 mA, current limit
  0.36-0.73 A); both on EXP_PWR_EN. VSYS_EXP = board input after the
  TPS2121 (5 V on USB, 9-16 V on DC) through an AO3407A switch
  (EXP_VSYS_EN) and a 0.5 A / 30 V PTC. Budget: see firmware/NOTES.md 7.

P2 (2x8):

| Pin | Signal | Pin | Signal |
|---|---|---|---|
| 1 | EXP_PPS_OUT (74LVC1G04 output, 33 Ω; low before configuration) | 2 | GND |
| 3 | EXP_TRIG_IN (1 kΩ series, 100 kΩ pull-down) | 4 | GND |
| 5 | EXP_PTT_IN (active low, 10 kΩ pull-up, 1 kΩ series) | 6 | EXP_PTT_OUT (open drain 2N7002, active low, max 30 V / 100 mA, SMF24A) |
| 7 | EXP_UART_TX (FPGA, 33 Ω) | 8 | EXP_UART_RX (FPGA, 1 kΩ, 100 kΩ pull-up) |
| 9 | FX3_UART_TX (FX3 GPIO48, 33 Ω) | 10 | FX3_UART_RX (FX3 GPIO49, 1 kΩ) |
| 11 | GND | 12 | GND |
| 13 | EXP_REF_IN (10 MHz, 0-3.3 V CMOS or sine up to +10 dBm) | 14 | GND |
| 15 | GND | 16 | GND |

- EXP_REF_IN circuit: 100 Ω series, 100 nF DC block, 74LVC1GU04 with
  1 MΩ feedback (self-biased linear stage; input range -0.5 to 6.5 V),
  74LVC1G04, 33 Ω, FPGA ball C8 (PCLKT1_0). High-impedance input; 49.9 Ω
  termination position at the pin (not fitted).
- FX3 UART: GPIO48/49 are the UART of the 16-bit GPIF configuration
  (001-52136 Table 7, "16-bit + UART + SPI + I2S"); free in this design.

## 3.2 Rules from the RF part datasheets

- LTC5510 (5510fa p.22): a voltage on EN before VCC can damage the part.
  Thus EN connects to the mixer's own supply (WBRX_MIX_VCC, WBTX_MIX_VCC)
  through 10 kΩ, and the LDO enable of that rail turns the mixer on and off
  (5V0_TXMIX LDO EN for the TX mixer, 5V0_IF LDO EN for the RX mixer). The
  FPGA never drives an LTC5510 EN.
- LTC5510 supply ramp (5510fa p.23): > 1 ms recommended, ≤ 20 V/ms. Each
  mixer supply has the Figure 17 network: 1 Ω from the rail, 220 µF to GND
  (sheets 06 and 07). IADJ is open on both mixers (5 V, fOUT < 1200 MHz,
  Table 7).
- LTC5510 output: 201 Ω differential (5510fa p.2). Both mixers use the
  DC1984A 4:1 transformer TC4-1W-7ALN+ (VCC through the secondary centre
  tap, 64 mA of 150 mA; config. A, primary DC isolated). A 1:1 balun
  presents about 200 Ω to the 50 Ω filters (review round 3 M2).
- LTC5510 RX input: absolute maximum +15 dBm. A limiter (two BAT15-04W,
  two diodes in series per polarity) and a 3 dB pad between RF_WB_SB_OUT
  and RF_WB_MIX_RF keep a saturated LNA below +11 dBm at the mixer
  (calc/wb_filters.py mixer_in_max).
- SKY13418 and the pSemi switches: sequence VDD, then control, then RF. The
  switch VDD comes from a rail that rises before 1V8_D. Each control line has
  a 1 kΩ series resistor at the switch. It limits the current into the control
  pin if the FPGA bank is powered and the switch is not.
- PE4312C-Z (DOC-81482-5): 10 kΩ in series at pin 1 (C16) and pin 3 (Data),
  at the pin. In serial mode the parallel pins set the power-up attenuation,
  so they connect to defined levels (all high = 31.5 dB at power-up).
- PHA-13LN+: absolute maximum input +6 dBm at 1–10 MHz, +8 dBm at
  10–1000 MHz. The HF preamp sits after the step attenuator and after a
  diode limiter. Application circuit: 15 µH choke, 1 nF + 10 µF on the supply,
  2.2 µF DC blocks, 1500 Ω + 0.1 µF feedback from pin 3 to pin 1.
- PHA-1+ and PHA-13LN+ have no internal bias resistor: pin 3 takes about 5 V
  through the choke.
- MAX2871: MUX and LD outputs swing to about 3.3 V (VOH = VCC − 0.4 V). They
  stay on a 3.3 V bank. The loop filter must be recalculated for an 80 MHz PFD
  (the EV kit values are for 25 MHz).
- PE42420 (LGA, MSL3): internal negative-voltage generator near 11 MHz, spurs
  at or below −110 dBm in 20–100 MHz.

## 4. Clock distribution

| LMK00105 output | Bank (VDDO) | Load |
|---|---|---|
| Q0 | A (1.8 V) | AD9251 CLK+ (CLK− to GND through 0.1 µF ∥ 33 kΩ; 33 kΩ is a basic part, 39 kΩ is not: CLK− 0.69 V instead of 0.72 V, sheet 04). ADC divider /2. |
| Q1 | A (1.8 V) | FPGA bank 6 clock pin, 33 Ω series (R205). ADC domain and DAC domain both use this 160 MHz clock. |
| Q2 | B (3.3 V) | 33 Ω -> CLK_DAC, AD9744 #1 CLOCK (U501, sheet 05). |
| Q3 | B (3.3 V) | MAX2871 #1 and #2 REF_IN (LO1, LO2), 22 Ω in each branch at the LMK, then AC coupled (TIMING.md S3). |
| Q4 | B (3.3 V) | 33 Ω -> CLK_DACQ, AD9744 #2 CLOCK (U7006, sheet 07, 0 Ω link at the load). CLK_DAC and CLK_DACQ matched +-2 mm (TIMING.md section 6). |

- OE (CLK_BUF_OE) comes from the FPGA (bank 0, ball A7) with a 10 kΩ
  pull-down: all five outputs are Hi-Z (SNAS579G 7.3.3.1) before the FPGA
  is configured, so no clock drives an unpowered or unconfigured input.
  The gateware sets it high after DONE (firmware/NOTES.md).
- All five outputs are in use. The DAC data leaves the FPGA in the Q1 domain.
  The FPGA PLL phase setting aligns the data to the DAC CLOCK (setup and hold
  from the AD9744 datasheet).
- TCXO 40 MHz clipped sine (net CLK_TCXO_RAW): 10 nF DC block
  (CLK_TCXO_AC), then a 74LVC1GU04 (unbuffered inverter) with 1 MΩ from
  output to input: it biases itself at its switching threshold and amplifies
  the 0.8 V p-p clipped sine. A 74LVC1G04 makes full-swing edges. Both on
  3V3_D. 33 Ω source termination, then CLK_TCXO_SQ to the FPGA bank 3 clock
  pin. A Schmitt-trigger input (74LVC1G14) is not used: its hysteresis is
  close to the signal amplitude.
- SiT9365: 0.1 µF and 10 µF on VDD. OE pull-up (10 kΩ) when no signal drives it.
  LVDS output: VOD 300–450 mV, VOS 1.125–1.375 V. DC coupling into the LMK00105
  is allowed (input VCM 0.5–2.2 V). 100 Ω differential termination at the
  LMK00105 input. LMK00105 SEL = GND (CLKin). LMK00105 OE from the FPGA
  with a 10 kΩ pull-down (above). Each used output has a series position
  (0 Ω, 33 Ω on CLK_ADC, CLK_FPGA, CLK_DAC, CLK_DACQ). Unused outputs: none.
- MAX-M10S: pin 15 VIO_SEL stays open for V_IO = 3.3 V. Do not hold TIMEPULSE
  low at power-up (SAFEBOOT_N connects to it inside the module through 1 kΩ):
  4.7 kΩ pull-up from GPS_PPS_S to 3V3_GPS, PULLMODE=UP on GPS_PPS; if the
  module does not answer, the firmware pulses GPS_RESET_N.
- GPS: MAX-M10S VCC, V_IO and V_BCKP on 3V3_GPS (ferrite bead from 3V3_D;
  V_IO <= VCC + 0.3 V). UART and TIMEPULSE to bank 3. Active antenna supply
  from VCC_RF (UBX-20053088 4.3.4): 22 Ω 2512 (short-circuit current
  152 mA < ICC_RF 250 mA absolute maximum), 10 nF bias-T filter capacitor,
  27 nH (LQW18AN, 440 mA) to the antenna line, 47 pF DC block to RF_IN.

## 5. Signal paths and net names

Net names use upper case and underscores. RF nets start with `RF_`, clock nets
with `CLK_`, control nets with the block name.

| Path | Nets |
|---|---|
| HF receive | `RF_HF_RX_IN` (GDT, ESD, 1 µF DC block) → `RF_HF_BPF_IN` / `RF_HF_BPF_OUT` (limiter 1) → `RF_HF_ATT_OUT` → `RF_HF_PRE_OUT` (limiter 2 at the preamp input) → LW/MW output relay K312 (released) → `RF_HF_AAF_IN` → `RF_HF_AAF_OUT` (50 Ω, sheet 03 → 04) → ADT1-6T+ → `ADC_VINA_P`, `ADC_VINA_N` |
| LW/MW receive (0.04-1.71 MHz) | `RF_HF_BPF_IN` → K309 (17-10 m input relay, released) → `HFRX_CIL` → K311 → `HFRX_BL_I` → lpf_lw_mw → `HFRX_BL_O` (limiter 3) → K312 → `RF_HF_AAF_IN` (PE4312 and preamp bypassed; coils `HFRX_KL_L` from U402 channel 2, sheet 04, control `HFRX_LF_ON`) |
| WB receive | `RF_WB_RX_IN` → `WBRX_PROT` → `WBRX_LIM` → `RF_WB_LNA1_OUT` → `RF_WB_LNA2_OUT` (TQL9092, 430 MHz and up) → loop-back PE42420 → `RF_WB_SB_IN` / `RF_WB_SB_OUT` → `RF_WB_MIX_RF` → LTC5510 → TC4-1W-7ALN+ → `IF_RX` → PHA-13LN+ → `IF_RX_PRE` → (`WBRX_IF60_*` or `WBRX_IF140_*`) → `IF_RX_BPF` → `IF_RX_AMP` → `ADC_VINB_P`, `ADC_VINB_N` (review round 3: the IF amplifier is before the band-pass) |
| TX → RX loop-back | `RF_WB_TX_OUT` → 2.2 kΩ (sheet 07) → `RF_WB_LOOP` (49.9 Ω to GND) → PE42420 RF2 at `RF_WB_SB_IN` (sheet 06), `WBRX_LOOP_SEL` high |
| Coupler sample | `RF_CPL_IN` → relay K401 → `ADC_VINB_*` (during HF TX; released = `IF_RX_AMP`, `RF_CPL_IN` terminated in 49.9 Ω) |
| DAC | `DAC_IOUTA`, `DAC_IOUTB` → ADT4-6T+ 1:4 → `RF_DAC_OUT` → relay K501 split before the filters: released `RF_DAC_HF` → dac_lpf_54m → `RF_HF_TX_OUT`; energised `DACS_IF_IN` → if_tx_bpf → `IF_TX` (a direct LPF → BPF cascade loses 10 dB of 90 MHz image rejection, sheet 05) |
| WB transmit | 144-146 MHz: `IF_TX` → LTC5510 → TC4-1W-7ALN+ → `RF_WB_TX_MIX`; 430 MHz and up: `TXI_P/N` (sheet 05 K502), `TXQ_IOUTA/B` → `TXI_BB*`, `TXQ_BB*` → ADL5375 → `WBTX_MOD_O`; PE42420 → `RF_WB_TX_SB_IN` / `RF_WB_TX_SB_OUT` → PHA-1+ → `WBTX_DRV_O` → PE42420 pair (through `WBTX_OSW_THR`, or 2 m LPF `WBTX_LPF_*` when `WBTX_MOD_SEL` is low) → `WBTX_OSW_O` → `RF_WB_TX_OUT` |
| Test ports (U.FL, 0 Ω link not fitted) | `LO1_TP` (at `LO1_PAD` → `RF_LO1`), `LO2B_TP` (at `LO2_PADB` → `RF_LO2B`), `WBRX_IF_TP` (at `IF_RX_BPF` → `IF_RX_AMP`), `WBTX_IF_TP` (at `IF_TX`) |
| LO | `RF_LO1` (to RX mixer), `RF_LO2` (to TX mixer), `RF_LO2B` (LO2 output B, to the ADL5375) |
| Clocks | `CLK_160_LVDS_P/N`, `CLK_ADC`, `CLK_FPGA`, `CLK_DAC`, `CLK_DACQ`, `CLK_REF_LO1`, `CLK_REF_LO2`, `CLK_TCXO`, `CLK_TCXO_SQ`, `GPS_PPS` |

## 6. Cable between the main board and the PA board

| Connection | Type | Direction | Signal |
|---|---|---|---|
| HF TX drive | SMA coax | main → PA | `RF_HF_TX_OUT`, about 0 dBm |
| HF RX return | SMA coax | PA → main | Receive signal through the PA LPF in single-antenna mode |
| Coupler sample | SMA coax | PA → main | `RF_CPL_IN`, forward sample for DPD |
| Control | RJ45, CAT5e or better | both | Pair 1: RS-485 A/B. Pair 2: PTT (differential, main → PA). Pair 3: interlock loop (PA closes it when ready; open = no transmit). Pair 4: GND |

- PTT is a hardware signal. The PA bias turns on only if PTT is active AND the
  interlock is closed AND the PA MCU enables it. A logic gate on the PA board
  combines the three signals. Software cannot override it. The bias also
  waits at least 5.8 ms after each PTT edge (T/R and filter relays closed),
  needs a valid band code (not 0) and a drain supply that is on
  (`pa/gen_04_bias.py`).

PA DC supply (not part of the cable; `pa/gen_01_power.py`):
- The PA board takes 11-15 V at about 4 A on its XT60 input. The board fuse
  is a 7.5 A mini blade fuse, Littelfuse 029707.5WXNV (breaking capacity
  1 kA at 32 VDC), in a Keystone 3568 holder (both fitted by hand).
- GROUND WIRING RULE (system simulation P5, 2026-12-11): power both boards
  from one supply, each board with its own positive AND negative lead to
  the supply terminals (star point at the supply). The PA negative lead
  is 1.5 mm2 or more, short, with a locking connector (XT60 latched or a
  strain relief). The main board must not carry PA return current: with
  a common negative about 22 % of the PA current (0.75 A) returns through
  the three coax shields, the RJ45 ground pair and the main board ground;
  with the PA negative lead lost, all of it (3.35 A: about 1 A per coax
  shield, 0.12 A per RJ45 ground conductor, 3.35 A through the main board
  ground and its XT30 negative, or through the USB cable to the host).
  Do not power the PA from a supply whose negative is also the USB host
  ground unless the PA negative lead is short and heavy.
- INPUT WINDOW: the PA works from 10.6 to 16.3 V at its XT60 (UVLO
  about 10.4 V, over-voltage cutoff about 16.5 V, latched fault; the MCU
  re-arms). A 24 V supply by mistake does no damage (SMBJ24A, 40 V
  FETs); above 24 V the TVS conducts and the fuse opens
  (`pa/gen_01_power.py`, `pa/gen_04_bias.py`).
- WIRING RULE: a battery lead has its own fuse at the battery terminal
  (less than 20 cm from it), 10 A, with a breaking capacity above the
  short-circuit current of the battery. A blade fuse breaks 1 kA; a large
  LiFePO4 pack needs a MIDI, ANL or class T fuse. Wire 1.5 mm2 or more.
- Firmware limit (DECISIONS.md 6.2, drain clamp): the PA trips when a
  drain peak exceeds about 29.2 V (clamp node trip 28.9-29.5 V worst
  case). The drain peak is PA_VIN + RF swing, so
  the firmware lowers the drive above PA_VIN 14.0 V and with the measured
  reflected power. A 15 V supply with a mismatched antenna gives trips,
  not damage.
RJ45 pinout (straight cable, T568A or T568B, CAT5e or better):

| RJ45 pin | Net | Pair | Signal |
|---|---|---|---|
| 1 | PA_RS485_A | 1-2 | RS-485 half duplex, A |
| 2 | PA_RS485_B | 1-2 | RS-485 half duplex, B |
| 3 | PA_PTT_A | 3-6 | PTT, main to PA, differential |
| 6 | PA_PTT_B | 3-6 | PTT, B |
| 4, 5 | GND | 4-5 | Ground |
| 7 | PA_INTLK_SRC | 7-8 | Interlock loop source (main board, 470 Ω from the FPGA) |
| 8 | PA_INTLK_RET | 7-8 | Interlock loop return (main board, 10 kΩ to GND) |
| shield | GND | - | Through 0 Ω on the main board |

- PTT is active when A < B. The PA receiver output is low for PTT active.
  An open, shorted or idle bus gives high (THVD1450 fail-safe), which is no PTT.
- The main board PTT driver is enabled only while loop 7-8 is closed.
- The PA closes 7-8 with a contact. It does not connect 7 or 8 to its ground.
- Termination: 120 Ω on 1-2 at both ends, 120 Ω on 3-6 at the PA end only.

## 7. PA board sheets

Generators: `pa/gen_0N_*.py` (each docstring has the values and sources).

| Sheet | Content |
|---|---|
| 01_power | DC input (XT60), 7.5 A mini blade fuse (hand-fitted holder), reverse P-FET, SMBJ16A, drain supply switch (PA_TX_EN, soft start), LM317M 8.25 V and 5.1 V, TPS7A2033 3.3 V, driver supply switch |
| 02_driver | 3 dB pad, PHA-13HLN+ (8 V), ADT4-6T+ (50 ohm to 12.5 ohm) to the gates |
| 03_final | 2x PD55015-E in parallel, single-ended class A, R_PA 4.5 ohm; 2.2 ohm gate stoppers, 22 ohm swamping, 280 ohm + 560 nH drain-gate feedback per device; one SRP1265A-150M drain choke and one 2 x 100 nF DC block per device; ES1D + SMBJ28A drain clamp |
| 04_bias | Per-device 20 mohm shunt + INA240A1, OPA2171 integrator servo, PWM setpoint (Idq 1.50 A per device at 91 % PWM; hardware limit 1.647 A nominal, 1.57-1.72 A worst case), bias kill; LM339 trips (reflected power, over-current, over-temperature 52.5 C, open NTC, drain over-voltage against a REF3325 2.5 V reference), fault latch, hardware enable gate (74HC21); bias enable = TX delay (5.8 ms min, reset at each PTT off) AND drain power-good (with hysteresis) AND valid band |
| 05_lpf | 7 transforming LPFs (calc/pa_lpf_real.json), G6S-2F relays (two per band), 74HC237 (band code latched while PA_TX_EN is high; Y0 = no filter to the bias gate) + TPL7407LA band select, toroid fallback (2512 7 A links) and trim positions |
| 06_tr_cpl | T/R relay (G6S-2F), return-conductor shunt coupler (antenna SMA shell island: no other contact to GND, DECISIONS.md 6.2), 8.2 pF 250 V voltage sample, ADA4891-2 sum/difference amplifiers, BAT54S detectors, reflected-power threshold with a matched BAT54S (temperature compensation), sample output |
| 07_mcu | STM32G031F8P6, RS-485 and PTT receiver (THVD1450), RJ45, interlock relay, TCA9534, TMP102, heat-sink NTC, fan drive, SWD |

PA coax ports (same net names as the main board): `RF_HF_TX_OUT` (drive
input, 54.6 ohm with the 3 dB pad), `RF_HF_RX_IN` (receive return; shorted
to GND by the T/R relay during transmit), `RF_CPL_IN` (forward sample,
50 ohm source, about -6 dBm at 15 W forward; ADC channel B full scale
+10 dBm). The antenna SMA is the fourth coax port (`PA_ANT`).
All four PA SMAs are VERTICAL through-hole jacks (BWSMA-KE-Z001, LCSC
C496549; the 1.6 mm edge-mount 132289 of the main board does not fit
the 0.8 mm PA board). Panel access: a short pigtail to a bulkhead jack;
for `PA_ANT` the bulkhead must be isolated from the panel (island rule,
DECISIONS.md 6.2). `PA_ANT` carries 15 W, 58 V peak at VSWR 3.
