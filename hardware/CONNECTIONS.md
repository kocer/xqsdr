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
| 04_adc | AD9251, input transformers (ADT1-1WT+) and RC networks, references, coupler-sample relay on channel B |
| 05_dac | AD9744, output transformer, reconstruction LPF, HF TX OUT, split to WB TX |
| 06_wb_rx | Bias-tee, LNA1 with bypass, 8 sub-band arms (incl. GNSS SAW), LNA2 with bypass, LTC5510 RX, IF BPF 45-75 MHz or 125-155 MHz (PE42420 pair, DECISIONS 14), IF amplifier |
| 07_wb_tx | ADL5375-05 IQ modulator (I from the sheet 05 DAC via K502, Q from a second AD9744 here), 5V0_IQ LDO, LTC5510 TX (144-146 MHz), PE42420 source select, sub-band filters, PHA-1+ driver, WB TX OUT |
| 08_lo | 2x MAX2871 with loop filters and output networks (LO2 output B to the ADL5375) |
| 09_fpga | ECP5 banks, VCC/VCCAUX decoupling, configuration straps, JTAG, spare IO header, LEDs |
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
  TPS7A2050 (EN from FPGA):                          |                 TPS62A02A: 3V3_D --> LP5907-2.5: 2V5_AUX (ECP5 VCCAUX)
    5V0_LNA, 5V0_IF, 5V0_HF          TPS7A2050: 5V0_TX (EN_5V0_TX)                     --> TPS7A2018: 1V8_D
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
| 5V0_IF | LTC5510 RX (EN = rail through 10 kΩ) 113, PGA-103+ IF amplifier 120: 233 mA, 78 % |
| 5V0_HF | PHA-13LN+ HF preamp: 162 mA, 54 %. The preamp bypass relays K307/K308 are on V5P6 |
| 5V0_TX | PHA-1+ driver: 180 mA, 60 %. Input V5P6_TX |
| 5V0_TXMIX | LTC5510 TX (EN = rail through 10 kΩ): 113 mA, 38 %. TPS7A2050 on sheet 01 from V5P6_TX, EN_5V0_TXMIX from the FPGA |
| 5V0_IQ | ADL5375-05: 203 mA, 68 %. TPS7A2050 on sheet 07 from V5P6_TX, EN_5V0_IQ from the FPGA |
| 5V0_IQ2 | PGA-103+ TX pre-driver: 120 mA, 40 %. TPS7A2050 on sheet 07 from V5P6_TX, EN_5V0_IQ |
| V5P6 | 5V0_LNA, 5V0_IF, 5V0_HF, 5V0_USBC LDOs; TPS2553 bias-tee 347; relay coils through TPL7407LA (6 on at most: 147): 1095 mA, TPS63070 55 % |
| V5P6_TX | 5V0_TX, 5V0_TXMIX, 5V0_IQ, 5V0_IQ2 LDOs: 616 mA, TPS62933F 21 % |
| 3V3_LO1, 3V3_LO2 | MAX2871 #1, #2 |
| 3V3_CLK | SiT9365, LMK00105, TCXO, 1V8_CLK LDO (sheet 02) |
| 3V3_A | AD9744 analog, PE4312, PE42420, SKY13418 VDD (switch VDD rail), 1V8_A |
| 1V8_A | AD9251 AVDD |
| 3V3_D | FPGA VCCIO 0/1/2/3/8, FX3 VIO2-5 and CVDDQ, GPS, boot flash, RS-485, logic |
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
  source). No transmit on USB only. The HD3SS3220 reports the advertised
  current over I2C (USBC_SCL/SDA).
- Relay coils (G6K-2F-Y, 5 V) operate from V5P6 through TPL7407LA drivers
  (sheets 03, 04, 05; COM = V5P6). Eleven relays; at most six are on at the
  same time (one HF band relay, K307 + K308 preamp, K401, K501, K502).
  5.6 V is 112 % of the nominal coil voltage; the Omron maximum voltage is
  150 % (K106-E1-11 p.3, defined as a short-time value). Each coil has 22 Ω in series: 5.00–5.27 V at the coil
  over the V5P6 range (100–105 %). TPL7407LA, not TPL7407L: full drive
  from VCOM 6.5 V instead of 8.5 V.
- Power-good and enables to the FPGA: `main/nets/01_power.json`
  (PWR_ST_DC, PG_V5P6, PG_3V3_A, EN_5V0_LNA/IF/HF/TX/TXMIX, PWR_SYNC_V5P6) and
  `main/nets/07_wb_tx.json` (EN_5V0_IQ). EN_5V0_TX is also the EN of the
  V5P6_TX converter.
- Sequencing (bench `sim/bench_power.py`): V5P6 and 5V0_USBC before 3V3_D
  (HD3SS3220 VDD5 2 ms before VCC33); 3V3_A (switch VDD) before 1V8_D
  (TPS3808G33 on 3V3_A enables 1V8_D); 3V3_D and 1V8_D before 1V1_CORE,
  2V5_AUX and 1V2_FX3 (Lattice: VCCIO before or with VCC/VCCAUX); FX3
  RESET# (PG_DIG + RC on sheet 10) after all FX3 rails. V5P6_TX starts
  only with EN_5V0_TX (after FPGA configuration); the 5V0_TX, 5V0_TXMIX,
  5V0_IQ and 5V0_IQ2 LDOs follow its soft start (33 nF: 4.8 ms).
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
| 6 | 31 | 1.8 V | AD9251 data D0–D13 + DCO + OR (16), AD9251 SPI (3), FPGA sample clock CLK_FPGA from LMK bank A (1, clock pin), RF switch controls (11): SKY13418 RX pair (WBRX_SB_V1–V3) and TX pair (WBTX_SB_V1–V3), PE42420 pairs (WBRX_L1_SEL, WBRX_L2_SEL, WBRX_IF_SEL, WBTX_MOD_SEL, WBTX_PRE_SEL) |
| 7 | 30 | 1.8 V | FX3 GPIF II, 16 bit: DQ0–DQ15, PCLK, SLCS, SLWR, SLRD, SLOE, PKTEND, A0, A1, FLAGA–FLAGD, FX3 GPIO to FPGA (reset, mode) |
| 0 | 17 | 3.3 V | LEDs (3), spare IO header (8), debug UART (2), I2C temperature sensor (3, with ALERT), TPS2121 status PWR_ST_DC |
| 1 | 26 | 3.3 V | AD9744 #2 data TXQ_D0–TXQ_D13 (Q channel, sheet 07), regulator enables EN_5V0_LNA / IF / HF / TX / TXMIX / IQ, power-good PG_V5P6 and PG_3V3_A, PWR_SYNC_V5P6, HD3SS3220 interrupt and I2C (3) |
| 2 | 28 | 3.3 V | AD9744 #1 data DAC_D0–DAC_D13 + DAC_SLEEP + DAC_IF_SEL (HF/IF split relay, sheet 05), MAX2871 x2 (LO_SPI_CLK, LO_SPI_DATA shared; LE, CE, RFOUT_EN, MUX, LD each) |
| 3 | 25 | 3.3 V | PE4312 serial (3), HF BPF relay drivers (6), HF preamp bypass, ADC-B relay (ADCB_SEL), DAC I/Q relay (DAC_IQ_SEL, sheet 05), bias-tee EN and FAULT, RS-485 (TX, RX, DE), PA_PTT_N, PA_INTLK_DRV, PA_INTLK_IN, GPS UART (2), PPS, GPS reset, TCXO clock CLK_TCXO_SQ (squared, clock pin) |
| 8 | config | 3.3 V | Slave SPI configuration from FX3: CCLK, MOSI, MISO, CSSPIN, PROGRAMN, INITN, DONE, CFG straps |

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
- Configuration: the FX3 loads the FPGA bitstream through slave SPI at each
  start. The FX3 boot flash holds both the FX3 firmware and the bitstream. A
  W25Q128 footprint on bank 8 (not populated) and 0 Ω CFG strap options allow
  master SPI configuration as a fallback.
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
  A 0 Ω link in series with the flash CS# allows a forced USB boot for flash
  recovery.
- FX3 clock: own 19.2 MHz crystal, FSLC straps for 19.2 MHz. The FX3 does not
  use the 160 MHz chain.
- Ball D11 (O[60]) stays unconnected.
- Footprints: FX3 `xqsdr:BGA-121_10x10mm_Layout11x11_P0.8mm_Ball0.3mm_Pad0.28mm_NSMD`
  (AN70707 pad size). ECP5 `Package_BGA:BGA-256_14.0x14.0mm_Layout16x16_P0.8mm_Ball0.45mm_Pad0.32mm_NSMD`.
  OPEN: check the ECP5 pad size against the Lattice package drawing.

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
| Q1 | A (1.8 V) | FPGA bank 6 clock pin. ADC domain and DAC domain both use this 160 MHz clock. |
| Q2 | B (3.3 V) | AD9744 CLOCK. |
| Q3 | B (3.3 V) | MAX2871 #1 REF_IN (LO1, receive), AC coupled. |
| Q4 | B (3.3 V) | MAX2871 #2 REF_IN (LO2, transmit), AC coupled. |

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
  LMK00105 input. LMK00105 SEL = GND (CLKin). OE pull-up (internal pull-down).
  Each used output has a 0 Ω series position. Unused outputs stay open.
- MAX-M10S: pin 15 VIO_SEL stays open for V_IO = 3.3 V. Do not hold TIMEPULSE
  low at power-up (SAFEBOOT_N connects to it inside the module through 1 kΩ).
- GPS: MAX-M10S on 3V3_D, UART and TIMEPULSE to bank 3, active antenna supply
  through the module VCC_RF output. OPEN: confirm from the integration manual.

## 5. Signal paths and net names

Net names use upper case and underscores. RF nets start with `RF_`, clock nets
with `CLK_`, control nets with the block name.

| Path | Nets |
|---|---|
| HF receive | `RF_HF_RX_IN` (GDT, ESD, DC block) → `RF_HF_BPF_IN` / `RF_HF_BPF_OUT` (limiter 1) → `RF_HF_ATT_OUT` → `RF_HF_PRE_OUT` (limiter 2 at the preamp input) → `RF_HF_AAF_OUT` (50 Ω, sheet 03 → 04) → `ADC_VINA_P`, `ADC_VINA_N` |
| WB receive | `RF_WB_RX_IN` → `RF_WB_LNA1_OUT` → `RF_WB_LNA2_OUT` (TQL9092, GHz bands) → `RF_WB_SB_IN` / `RF_WB_SB_OUT` → `RF_WB_MIX_RF` → `IF_RX` → (`WBRX_IF60_*` or `WBRX_IF140_*`) → `IF_RX_BPF` → `IF_RX_AMP` → `ADC_VINB_P`, `ADC_VINB_N` |
| Coupler sample | `RF_CPL_IN` → relay K401 → `ADC_VINB_*` (during HF TX; released = `IF_RX_AMP`, `RF_CPL_IN` terminated in 49.9 Ω) |
| DAC | `DAC_IOUTA`, `DAC_IOUTB` → ADT4-6T+ 1:4 → `RF_DAC_OUT` → relay K501 split before the filters: released `RF_DAC_HF` → dac_lpf_54m → `RF_HF_TX_OUT`; energised `DACS_IF_IN` → if_tx_bpf → `IF_TX` (a direct LPF → BPF cascade loses 10 dB of 90 MHz image rejection, sheet 05) |
| WB transmit | 144-146 MHz: `IF_TX` → `RF_WB_TX_MIX`; 430 MHz and up: `TXI_P/N` (sheet 05 K502), `TXQ_IOUTA/B` → `TXI_BB*`, `TXQ_BB*` → ADL5375 → `WBTX_MOD_O`; PE42420 → `RF_WB_TX_SB_IN` / `RF_WB_TX_SB_OUT` → `RF_WB_TX_OUT` |
| LO | `RF_LO1` (to RX mixer), `RF_LO2` (to TX mixer), `RF_LO2B` (LO2 output B, to the ADL5375) |
| Clocks | `CLK_160_LVDS_P/N`, `CLK_ADC`, `CLK_FPGA`, `CLK_DAC`, `CLK_REF_LO1`, `CLK_REF_LO2`, `CLK_TCXO`, `CLK_TCXO_SQ`, `GPS_PPS` |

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
  is a 7.5 A mini blade fuse (breaking capacity 1 kA at 32 VDC).
- WIRING RULE: a battery lead has its own fuse at the battery terminal
  (less than 20 cm from it), 10 A, with a breaking capacity above the
  short-circuit current of the battery. A blade fuse breaks 1 kA; a large
  LiFePO4 pack needs a MIDI, ANL or class T fuse. Wire 1.5 mm2 or more.
- Firmware limit (DECISIONS.md 6.2, drain clamp): the PA trips when a
  drain peak exceeds about 30 V. The drain peak is PA_VIN + RF swing, so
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
| 04_bias | Per-device 20 mohm shunt + INA240A1, OPA2171 integrator servo, PWM setpoint (hardware limit 1.694 A), bias kill; LM339 trips (reflected power, over-current, over-temperature 52.5 C, open NTC), fault latch, hardware enable gate (74HC21); bias enable = TX delay (5.8 ms min, reset at each PTT off) AND drain power-good (with hysteresis) AND valid band |
| 05_lpf | 7 transforming LPFs (calc/pa_lpf_real.json), G6S-2F relays (two per band), 74HC237 (band code latched while PA_TX_EN is high; Y0 = no filter to the bias gate) + TPL7407LA band select, toroid fallback (2512 7 A links) and trim positions |
| 06_tr_cpl | T/R relay (G6S-2F), return-conductor shunt coupler (antenna SMA shell island: no other contact to GND, DECISIONS.md 6.2), 8.2 pF 250 V voltage sample, ADA4891-2 sum/difference amplifiers, BAT54S detectors, reflected-power threshold with a matched BAT54S (temperature compensation), sample output |
| 07_mcu | STM32G031F8P6, RS-485 and PTT receiver (THVD1450), RJ45, interlock relay, TCA9534, TMP102, heat-sink NTC, fan drive, SWD |

PA coax ports (same net names as the main board): `RF_HF_TX_OUT` (drive
input, 54.6 ohm with the 3 dB pad), `RF_HF_RX_IN` (receive return; shorted
to GND by the T/R relay during transmit), `RF_CPL_IN` (forward sample,
50 ohm source, about -6 dBm at 15 W forward; ADC channel B full scale
+10 dBm). The antenna SMA is the fourth coax port (`PA_ANT`).
