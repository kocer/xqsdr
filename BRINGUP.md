# Bring-up and test plan

This plan is for the first power-on and test of the two boards of xqsdr: the
main SDR board and the 15 W PA board. It is written for a school amateur
radio club with modest equipment. Do the steps in the given order. Do not
skip a step. Record each result (section 11).

Status: written on 2026-12-10 from the schematic generators, the benches and
the design documents of that date. The boards are not built yet. All values
are design values or simulation results, not measurements.

## 0. Rules for all steps

1. Do one step at a time. If a result is outside its limits, stop. Find the
   cause (section 8) before you continue.
2. Use a current-limited bench supply for every first power-on. Set the
   current limit before you connect the board.
3. Two copies of each board are in the order (DECISIONS.md 0). Do each step
   on board A first. Then do it on board B. Compare the two results. A large
   difference between two boards is a warning, also when both are inside
   the limits.
4. NEVER connect the PA board to a main board that runs the placeholder
   gateware `gateware/top/xqsdr_top.v`. That gateware toggles every output
   at random, PA_PTT_N included. Also do not connect an antenna or a load
   to a transmit output while it runs (firmware/NOTES.md 4).
5. No transmit output connects to an antenna before section 7.7 is
   complete. Use a 50 ohm dummy load.
6. Reference designators come from the schematic of 2026-12-10. The
   generators number the parts per sheet. Make sure that the references
   agree with the schematic of the fabricated revision before you use them.

### 0.1 Sources of the numbers

Each number in this file has its source in square brackets. "ESTIMATE"
means that no file of the project gives the value; the text gives the
reason for the value.

| Tag | File |
|---|---|
| [DEC n] | `DECISIONS.md`, section n |
| [CON n] | `hardware/CONNECTIONS.md`, section n |
| [FW n] | `firmware/NOTES.md`, section n |
| [M0n] | `hardware/main/gen_0n_*.py` docstring (main board sheet n) |
| [P0n] | `hardware/pa/gen_0n_*.py` docstring (PA board sheet n) |
| [BP] | `hardware/sim/bench_power.py`, run of 2026-12-10 20:00 (cases dc_nom, dc_min, usb_*, seq, txoff) |
| [BFP] | `hardware/sim/bench_fpga_power.py`, run of 2026-12-10 |
| [BPP] | `hardware/sim/bench_pa_power.py`, run of 2026-12-10 |
| [BPB] | `hardware/sim/bench_pa_bias.py` (`sim/out/r_bias.txt`) |
| [BPL] | `hardware/sim/bench_pa_logic.py` (`sim/out/r_logic.txt`) |
| [BPC] | `hardware/sim/bench_pa_chain.py` (limits in its docstring) |
| [BHR] | `hardware/sim/bench_hf_rx.py` (`sim/out/bench_hf_rx.txt`) |
| [BWT] | `hardware/sim/bench_wb_tx.py` docstring |
| [WBC] | `calc/wb_filters.py --cascade-only`, run of 2026-12-10 |
| [WBJ] | `calc/wb_filters.json`, key `tx_bank` |
| [FIL] | `calc/FILTERS.md` |

## 1. Equipment

"Must" items are necessary for the step in the last column. Without a
"nice" item the step is slower or less accurate, but possible.

| Item | Class | Minimum specification | Used in |
|---|---|---|---|
| Bench power supply | Must | 0-16 V, 0-5 A, adjustable current limit with a readout of 10 mA or better. The PA takes about 3.4 A at 13.8 V [BPP]. A second output (or a second supply) for the PA is helpful. | 4, 7 |
| Digital multimeter | Must | 3.5 digits, DC volts, ohms, diode test, 10 A range. Two meters are better (one for current). | all |
| Thermocouple probe on the multimeter | Must | 0-100 C | 7.9 |
| Oscilloscope | Must | 2 channels, 100 MHz or more. Single-shot trigger, 1 ms/div to 10 ms/div for the power sequence. 4 channels are better for the sequence checks (4.4). A 100 MHz scope shows the 160 MHz clocks only with a reduced amplitude: use it to see that a clock is present, and the tinySA for the frequency. | 4.4, 5, 7.4 |
| Short ground springs for the scope probes | Must | For the clock and RF probe points | 5.4 |
| tinySA Ultra (or equivalent spectrum analyser) | Must | 100 kHz-800 MHz with a calibrated level; above 800 MHz the "ultra" mode is necessary for the 1.2 GHz and 2.4 GHz bands. CHECK the maximum input level in the manual of your unit; this plan keeps the analyser input at 0 dBm or less. The original tinySA (to 960 MHz) is sufficient for HF and the 2 m and 70 cm bands only. | 6, 7 |
| NanoVNA | Nice | NanoVNA-H or H4 (to 1.5 GHz) for HF and VHF; a LiteVNA class unit for 2.4 GHz | 6.2, 7.7 |
| 50 ohm dummy load | Must | 20 W or more continuous at 1.8-54 MHz, VSWR 1.2 or better. A class A PA dissipates the same power at idle and at full output, and the test keys down for minutes: a 50 W or 100 W load is a better choice. | 7 |
| Power attenuator | Must | 40 dB or more, 20 W or more, at the input of the analyser. A dummy load with a calibrated -40 dB sample port is equivalent. 15 W is +41.8 dBm. | 7.7 |
| SMA attenuators, 2 W | Must | 10 dB, 20 dB, 30 dB (two of 30 dB for loopback tests). 3 dB and 6 dB are useful. | 6, 7 |
| Second 50 ohm load and an SMA or BNC T | Must | Two 50 ohm loads in parallel make 25 ohm (VSWR 2.0). Three in parallel make 16.7 ohm (VSWR 3.0). | 7.8 |
| SMA cables, SMA-BNC and SMA-N adapters | Must | | all |
| Known HF receiver | Must | A commercial HF receiver or transceiver, or a calibrated SDR, for comparison | 6.2 |
| Antenna for HF and for 2 m / 70 cm | Must | Receive tests only before 7.7 | 6.2, 6.3 |
| Active GPS antenna | Must | 3 V or 3.3 V supply | 5.4, 6.3 |
| USB 3 host computer | Must | Linux, a USB 3 port (5 Gbit/s). For WB receive on USB power alone the port must give 1.5 A (Type-C) [CON 2]. A laptop on its battery prevents a ground loop with the bench supply. | 5, 6 |
| USB-C cable | Must | USB 3 data cable (not a charge-only cable) | 5 |
| USB to serial adapter | Must | 3.3 V logic | 5.1, 5.4 |
| JTAG adapter for the ECP5 | Must | An adapter that openFPGALoader supports (for example an FT232H or FT2232H board), 3.3 V | 5.3 |
| SWD adapter for the STM32G031 | Must | ST-LINK or a CMSIS-DAP probe, 3.3 V | 7.3 |
| Soldering station, hot-air station, flux, braid, fine tweezers | Must | For 0402 parts and the hand-fit parts | 3, 8 |
| Magnifier or stereo microscope | Must | 10x or more | 3 |
| ESD mat and wrist strap | Must | | all |
| Resistors for fault simulation | Must | 100 ohm, 1 kohm, 39 kohm, 47 kohm (1/4 W, through-hole) | 7.5 |
| USB-C power meter | Nice | Shows VBUS voltage and current | 4.3 |
| Broadband noise source | Nice | 10 MHz-3 GHz. Shows the shape of each filter in the receive spectrum | 6.2, 6.3 |
| Signal generator | Nice | The tinySA Ultra has a generator output. CHECK its level range in the manual. | 6.2, 6.3 |
| Near-field probe | Nice | Small loop on the tinySA input, to find spurs and clocks | 5.4, 8 |
| Thermal camera | Nice | Finds a short circuit (hot part) at once | 4.2, 7.9 |
| HF SWR / power meter | Nice | Cross-check of the PA power and the reflected power | 7.7, 7.8 |
| CO2 fire extinguisher | Nice | For the battery and PA tests | 7 |

## 2. Software and firmware that the tests need

The tests use firmware and gateware that do not exist at the date of this
plan. Write them before the boards arrive.

1. FX3 firmware, bring-up version: USB 3 enumeration, read and write of
   the SPI flash, slave SPI configuration of the FPGA (PROGRAMN, INITN,
   DONE on FX3 GPIOs [M10]), I2C to the HD3SS3220 (address 0x47 [M10]),
   a register access path to the FPGA, sample streaming over GPIF II.
2. Bring-up gateware. It must obey every rule of `firmware/NOTES.md`:
   - CLK_BUF_OE high as the first action after DONE, with logic that
     runs without the 160 MHz clock [FW 5.1].
   - ADC_OEB low only after the ADC clock runs [FW 5.2].
   - EN_5V0_TX, EN_5V0_TXMIX and EN_5V0_IQ low while PWR_ST_DC is low,
     and low within 1 ms when PWR_ST_DC falls [FW 2.1, 2.2].
   - Bias-tee off during WB transmit [FW 2.3].
   - RF drive not earlier than 10 ms after PA_PTT_N goes low, and removed
     before PA_PTT_N goes high [FW 2.4].
   - Every output in its safe state until the host writes it: relays
     released, enables low, PA_PTT_N high.
   The gateware must give: register read and write for each control
   output; SPI masters for the AD9251, the two MAX2871 and the PE4312;
   frequency counters (CLK_FPGA, ADC_DCO, CLK_TCXO_SQ, GPS_PPS interval);
   ADC capture to the host; a DAC NCO with amplitude control; a DAC
   "bit test" mode (one data bit toggles, the other bits are constant).
3. PA MCU firmware: band code, bias PWM, telemetry over RS-485, the rules
   of [FW 6] and the drive limit of [DEC 6.2].
4. Tools: openFPGALoader (ECP5 JTAG), the Infineon FX3 SDK download tool
   or an equivalent, openocd or STM32CubeProgrammer (SWD), a host program
   that shows the ADC spectrum (for example SDRangel through the SoapySDR
   module [DEC 7]).

## 3. Inspection on arrival (both boards, no power)

### 3.1 Documents from JLCPCB

- [ ] Ask JLCPCB for the X-ray images of the two BGAs: U901 (ECP5,
      BGA-256, 0.8 mm) and U1001 (FX3, BGA-121, 0.8 mm). CHECK at order
      time what the JLCPCB assembly service gives; request the images with
      the order.
- [ ] If JLCPCB offers it, ask for an X-ray of the slugs of Q3001 and
      Q3002 (PD55015-E, PA board). Voids under the slug increase the
      thermal resistance; the design has small thermal margin [DEC 6.1].
- [ ] Keep the AOI report and the JLC part placement photos.

### 3.2 Visual check, main board

Use the magnifier. Compare with the JLC 3D preview and the schematic.

- [ ] No solder bridges on the fine-pitch parts: U102 (VQFN-HR), U101,
      U1007 (WQFN-30, 0.4 mm), U202, U401 (LFCSP-64), U801, U802,
      U6013, U7002, U7007, the SOT-563 parts (U104-U106, U916).
- [ ] Polarity and pin 1:
  - [ ] J101 XT30: the "+" mark agrees with pad 2 (PWR_DCIN_RAW). The
        generator asks for this check [M01]. A swapped connector is safe
        (Q101 blocks), but the DC input does not work.
  - [ ] C6097 and C7008 (220 uF electrolytic, mixer supplies): the stripe
        is on the GND side.
  - [ ] D101 (BZT52C12), the 1N5819WS diodes (cathode to the LDO input),
        SMF6.0A, SMF24A, D905-D907 (LEDs).
  - [ ] Transformer dots: T401, T402 (ADT1-1WT+), T501 (ADT4-6T+), the
        baluns U6012, U6014, U7001, U7003 (TCM1-83X+).
  - [ ] SAW filters FL6001-FL6006, FL7001, FL7002: input and output marks.
  - [ ] Relays K301-K304, K306-K312, K401, K501, K502 (G6K): pin 1 mark.
- [ ] The DNP positions are empty (section 3.5).
- [ ] No part is missing from the RF areas (compare with the 3D preview).

### 3.3 Visual check, PA board

- [ ] J1001 XT60: "+" mark agrees with pad 2 (PA_VIN_RAW) [P01].
- [ ] C1001 (220 uF / 35 V): stripe on the GND side.
- [ ] Q3001, Q3002 (PD55015-E): orientation (gate and drain leads), all
      leads soldered, slug soldered (X-ray, or a solder fillet at the
      slug edge).
- [ ] SMBJ16A, SMBJ28A, ES1D, BAT54S: cathode marks.
- [ ] T2001 (ADT4-6T+) dot.
- [ ] Relays K5001-K5014, K6001, K7001 (G6S): pin 1.
- [ ] The antenna SMA J6002 sits on its copper island. Nothing connects
      the island to GND other than the four 1.6 ohm shunt resistors
      (ISLAND RULE, [DEC 6.2], [P06]). Measure: J6002 shell to GND
      0.3-0.5 ohm (four 1.6 ohm in parallel = 0.4 ohm [P06]; short the
      meter leads first and subtract their resistance). A reading
      near 0 ohm means a second path: the coupler and the reflected-power
      trip then fail without a visible fault.

### 3.4 Hand-fit parts

JLCPCB does not fit these parts. Fit them before the tests.

| Board | Reference | Part | Note |
|---|---|---|---|
| Main | J201, J301, J501, J1102, J6001, J7001 | SMA edge-mount Amphenol 132289 | GPS, HF RX IN, HF TX OUT, coupler in, WB RX IN, WB TX OUT [M02-M11] |
| Main | J901 | 1x6 pin header (Wuerth 61300611121) | ECP5 JTAG: 1 = 3V3_D reference, 2 TCK, 3 TDO, 4 TDI, 5 TMS, 6 GND [M09] |
| Main | J902 | 1x3 pin header | FPGA debug UART: 1 GND, 2 FPGA TX, 3 FPGA RX [M09] |
| PA | F1001 + XF1001 | Littelfuse 029707.5WXNV in Keystone 3568 | 7.5 A mini blade fuse [P01] |
| PA | J7002 | 1x5 pin header | SWD. It is DNP in the schematic, but the MCU has no other programming path [P07]. Fit it. Pinout: 1 PA_3V3, 2 SWDIO, 3 SWCLK, 4 NRST, 5 GND. |
| PA | (mechanical) | Heat sink, thermal compound, fan (rated to 15 V [P07]) | The slug is the source and connects to GND: no insulation pad [DEC 6]. Rsa 0.4 K/W or less with the fan, 0.35 K/W for 35 C ambient [DEC 6.2]. |
| PA | (mechanical) | Pigtail to an isolated bulkhead for the antenna | ISLAND RULE [DEC 6.2] |

### 3.5 DNP positions (must be empty)

| Board | References | Function | Effect if fitted by mistake |
|---|---|---|---|
| Main | U902, C930, R907, R908, R918, R919, R910, R911, R913 | Master-SPI fallback flash of the FPGA and its straps [M09] | R907/R908 (pull-ups on MOSI/MISO) stop the FX3 SPI boot (AN70707 8.4, [M09]) |
| Main | R1036-R1039 | Alternative PMODE straps of the FX3 [M10] | Wrong boot mode |
| Main | C118 | CFF option of the V3P8 buck [M01] | None (option) |
| Main | C422 | 12 pF across ADC channel B [M04] | IF response less flat |
| Main | R6042, R6043, R7002, R7003, R7057, R7058, R1109, R1111 | Pi-pad shunt positions | Level drops |
| Main | R7052-R7054 | Spare TX sub-band ports [M07] | None |
| Main | R962, R1105, C1101 | EXP_REF termination, PTT 120 ohm (main end), RJ45 shield capacitor | R1105: double termination of the PTT pair |
| PA | R5001-R5013, the T50-2 positions | Toroid fallback of the 160 m, 80 m, 60-40 m filters [P05] | Wrong filter |
| PA | the "trim" capacitors on sheet 05, C6004 | Filter and coupler trim positions [P05], [P06] | Wrong filter or coupler |
| PA | J7003, R7001 | External NTC header, RJ45 shield 0 ohm | None. J7003 is useful in 7.5. |

### 3.6 0 ohm links and series parts for isolation and rework

| Board | Reference | Between | Use |
|---|---|---|---|
| Main | R1045 | USB_SPI_SSN - USB_FLASH_CS_N | Remove to force the FX3 USB boot (flash recovery) [M10] |
| Main | R915 (33 ohm), R916, R917 | FX3 SPI to FPGA CCLK, MOSI, MISO | Remove for the master-SPI fallback [M09] |
| Main | R912, R914 (fitted), R910 (DNP) | CFG1, CFG2, CFG0 straps | Slave SPI = 001 [M09] |
| Main | R204, R205, R206, R214 | 33 ohm: CLK_ADC, CLK_FPGA, CLK_DAC, CLK_DACQ | Probe points for the 160 MHz clocks; lift one to isolate a load [M02] |
| Main | R207, R208 | 0 ohm: LO1, LO2 reference | Probe point; isolate a MAX2871 reference |
| Main | R210, R211 | 33 ohm: CLK_TCXO_SQ, GPS_PPS | Probe points (40 MHz, 1 PPS) |
| Main | R7023 | CLK_DACQ - TXQ_CLK | Isolate DAC #2 clock [M07] |
| Main | R6010, R6017, R6040 | 5V0_LNA - LNA1, 5V0_LNA - LNA2, 5V0_IF - IF amplifier | Remove to isolate an amplifier supply |
| Main | R7038, R7055 | 5V0_IQ2 - TX pre-driver, 5V0_TX - PHA-1+ | Same |
| Main | R803, R824 | 3V3_LOx - VCC_RF of the MAX2871 | Same |
| Main | R6018 | LNA2 output - sub-band switch | Inject or measure (rework) |
| Main | R6041, R7001, R7056, R1110 | IF_RX_AMP, IF_TX, WB TX output, coupler input | Series parts of pi-pad positions; a coax pigtail can be soldered here for a measurement (rework) |
| Main | R1101 | RJ45 shield to GND | |
| PA | R7001 (DNP) | RJ45 shield to GND | The main board grounds the shield [P07] |

## 4. Main board: power

The main board has test points on every regulator output (TP101-TP120,
names in section 4.2). It has no GND test point: use the GND pad of an
SMA connector, the XT30 "-" pin or a via near the test point.

### 4.1 Resistance to GND, no power

- [ ] Measure each rail test point of section 4.2 to GND (ohm range, then
      diode range with the red lead on GND).
- [ ] Record all values for board A and board B.
- [ ] Limit: ESTIMATE, no file gives values. Investigate a rail below
      10 ohm, or a rail where the two boards differ by more than a factor
      of 2. Large digital rails (1V1_CORE, 1V2_FX3) can read low; the
      board-to-board comparison is the better test there.
- [ ] VSYS to GND: not 0 ohm. PWR_DCIN_P (Q101 source side, D101 cathode)
      to GND: not 0 ohm (TVS1800).

### 4.2 First power-on (DC input)

Use the DC input (J101), not USB: the bench supply limits the current.

1. Set the supply to 12.0 V, current limit 0.40 A. Switch it off.
2. Connect J101. No USB cable. No RF cables.
3. Switch the supply on. Read the current at once.
   - Expected: 0.20-0.35 A. ESTIMATE: the USB-only digital base load is
     3.36 W with the FPGA configured [BP usb_base]; before configuration
     the ECP5 core takes 77 mA instead of 327 mA [BFP], and the RF rails
     are off.
   - If the supply is in current limit: switch off at once. Go to 8.1.
4. Touch each regulator and the BGAs carefully (or use the thermal
   camera). No part is hot after 30 s.
5. Measure all rails. Use `bringup/check_rails.py template main` for the
   record sheet and `check_rails.py check main <file>` for the limits.

Rails that are on without FPGA configuration:

| Rail | TP | Regulator | Nominal [BP dc_nom] | Limits [BP TOL] | Load typ / max [BP dc_nom / dc_min] |
|---|---|---|---|---|---|
| VSYS | TP101 | U101 TPS2121 | DC in - 0.15 V (11.86 V at 12 V) | 4.0-16.5 V | input 0.82 A at 12 V / 1.82 A at 9 V (all chains on) |
| V5P6 | TP102 | U102 TPS63070 | 5.61 V | 5.45-5.77 V | 503 / 1070 mA |
| V3P8 | TP103 | U103 TPS62933F | 3.79 V | 3.68-3.90 V | 695 / 1149 mA |
| 5V0_USBC | TP111 | U111 TPS7A2050 | 5.00 V | 4.5-5.5 V | 1 mA |
| 3V3_LO1, 3V3_LO2 | TP112, TP113 | U112, U113 | 3.30 V | 3.0-3.6 V | 2 mA (CE low) / 165-200 mA with the LO on [M01 budget] |
| 3V3_CLK | TP114 | U114 LP5907 | 3.29 V | 3.135-3.465 V | 142 / 164 mA |
| 3V3_A | TP115 | U115 LP5907 | 3.29 V | 3.20-3.40 V | 164 / 186 mA |
| 1V8_A | TP116 | U116 | 1.80 V | 1.70-1.90 V | 81 / 86 mA |
| 1V1_CORE | TP106 | U106 TPS62A02A | 1.107 V | 1.045-1.155 V | 328 / 727 mA (configured) |
| 2V5_AUX | TP118 (TP901 after the bead) | U119 TLV75725P | 2.50 V | 2.375-2.625 V | 26 / 60 mA |
| 3V3_D | TP104 | U104 TPS62A02A | 3.32 V | 3.20-3.40 V | 138 / 274 mA |
| 1V8_D | TP117 | U118 | 1.80 V | 1.71-1.89 V | 50 / 90 mA |
| 1V2_FX3 | TP105 | U105 TPS62A02A | 1.20 V | 1.15-1.25 V | 280 / 360 mA |
| 1V8_CLK | none (U203 output) | U203 LP5907 | 1.8 V | ESTIMATE 1.71-1.89 V | 20 mA |

Rails that stay OFF until the FPGA enables them (100 kohm pull-downs
[M01]). Expected now: below 0.1 V (ESTIMATE: leakage only).

| Rail | TP | Enable | Nominal when on [BP] | Load typ / max [BP] |
|---|---|---|---|---|
| 5V0_LNA | TP107 | EN_5V0_LNA | 4.99 V (4.75-5.25) | 162 / 205 mA |
| 5V0_IF | TP111 | EN_5V0_IF (also the RX mixer); U122 LT3045, about 25 ms to 1 % after EN | 4.99 V (4.84-5.14) | 244 / 275 mA |
| 5V0_HF | TP109 | EN_5V0_HF | 4.99 V | 139 / 162 mA |
| V5P6_TX | TP119 | EN_5V0_TX (DC input only) | 5.61 V (5.45-5.77) | 542 / 616 mA |
| 5V0_TX | TP110 | EN_5V0_TX | 4.99 V | 146 / 180 mA |
| 5V0_TXMIX | TP120 | EN_5V0_TXMIX | 4.99 V | 105 / 113 mA |
| 5V0_IQ, 5V0_IQ2 | none (U7012, U7013 outputs) | EN_5V0_IQ | 4.99 V | 194 / 203 mA, 97 / 120 mA |
| 3V3_EXP, 5V0_EXP, VSYS_EXP | TP905, TP906, TP907 | EXP_PWR_EN, EXP_VSYS_EN | | |

6. Status signals (DMM): PWR_ST_DC high (DC input, 10 kohm to 3V3_D
   [M01]); FX3_RESET_N (TP1003) high; FPGA_DONE (TP904) low (not
   configured); FPGA_PROGRAMN (TP902) high.
7. Raise the current limit to 1.0 A for section 5 and 6.2. Use 1.5 A for
   the transmit tests (DC input current with all chains on: 0.82 A at
   12 V [BP dc_nom]). Use 2.5 A for a test at 9 V (1.82 A at 9 V with all
   budget maxima [BP dc_min]; fuse F101 3 A).

### 4.3 USB power only

1. Disconnect the DC input. Connect the USB-C cable to the host (through
   the USB-C power meter, if available).
2. Expected VBUS current: 672 mA at 5.0 V with the digital base load and
   the FPGA configured [BP usb_base]; less before configuration
   (ESTIMATE). With HF receive on: 852 mA. With WB receive on: 1145 mA
   (needs a Type-C 1.5 A source) [BP usb_hf, usb_wb].
3. PWR_ST_DC is low on USB only. The transmit rails must stay off
   [FW 2.1].
4. With the DC input connected again, the TPS2121 selects DC. Remove the
   DC input while USB is connected: the board must not reset. [BP dc_drop]
   does not converge in the run of 2026-12-10 (see section 10.3): this
   test is the first real check.

### 4.4 Power sequence with the scope

Trigger on VSYS (TP101) rising, single shot, 5 ms/div. Power on from 0 V
(switch the supply output on; do not turn the voltage knob). Compare the
order and the margins, not the exact times. Times from [BP seq] (DC 0 to
12 V, 2 ms ramp, starting at 0.5 ms):

| Event | Time [BP seq] |
|---|---|
| VSYS above 4 V | 5.97 ms |
| 5V0_USBC at 95 % | 6.85 ms |
| V5P6 at 90 % | 6.97 ms |
| 3V3_A at the supervisor threshold | 9.86 ms |
| V3P8 at 90 % | 10.03 ms |
| 2V5_AUX above VCCAUX POR (2.20 V) | 10.47 ms |
| 1V1_CORE above VCC POR (1.00 V) | 11.37 ms |
| 3V3_D passes 0.5 V / 95 % | 14.04 / 14.93 ms |
| 1V8_D passes 0.5 V / 95 % | 21.53 / 22.17 ms |
| 1V2_FX3 at 95 % | 22.41 ms |
| FX3_RESET_N released | 31.72 ms |

Pass criteria (each is a design rule):

| Check | Probes | Limit | Simulated margin [BP seq] |
|---|---|---|---|
| VCC and VCCAUX above POR before any VCCIO passes 0.5 V (ECP5 damage rule, [CON 2]) | TP106, TP118 or TP901, TP104, TP117 | 1V1_CORE > 1.00 V and 2V5_AUX > 2.20 V before 3V3_D > 0.5 V | 2.7 ms (3V3_D after VCC), 3.6 ms (after VCCAUX) |
| 1V8_D after 3V3_D and after 3V3_A (switch VDD before control) [CON 3.2] | TP117, TP104, TP115 | order | 6.6 ms after 3V3_D at 95 %, 11.6 ms after 3V3_A |
| HD3SS3220 VDD5 2 ms before VCC33 [CON 2] | TP111, TP104 | >= 2 ms | 7.2 ms |
| FX3 RESET# >= 1 ms after the last FX3 rail [M10] | TP1003, TP105, TP117 | >= 1 ms | 9.3 ms |
| ECP5 supply ramp 0.01-10 V/ms (10-90 %) [CON 2] | TP106, TP118, TP104, TP117 | 0.01-10 V/ms | 1.2 / 4.6 / 3.7 / 2.7 V/ms |
| LTC5510 supply ramp > 1 ms, <= 20 V/ms [CON 3.2] | + side of C6097 (WBRX_MIX_VCC), C7008 (WBTX_MIX_VCC), after the FPGA enables them | > 1 ms, <= 20 V/ms | 5.2 ms / 0.76 V/ms (RX), 4.2 ms / 0.92 V/ms (TX) |

With a 2-channel scope: measure the pairs (TP106, TP104), (TP118, TP104),
(TP104, TP117), (TP111, TP104), (TP105, TP1003) with the same trigger.

Power-down: observe only. The design has a window of more than 1.4 ms
with VCC below POR and VCCIO between 2.4 V and 0.6 V [M01]. Record the
waveform of TP106, TP104, TP117 after you switch the supply off.

### 4.5 If a rail is wrong

The power tree has no series links between the regulators and their loads
(section 10.1, item M1). Use the enables to separate the groups. The
enable nets have no test points; use the pad of the named capacitor or
resistor.

| Net (pad) | Normal level | Pull it to GND (through 100 ohm) to stop | What stays on |
|---|---|---|---|
| PWR_BB_EN (R113) | VSYS x 100/490: 2.4 V at 12 V [M01] | V5P6 and its LDOs (5V0_*, bias-tee, relay coils) | V3P8 group |
| PWR_V3P8_EN (R119) | VSYS x 51.1/169.1: 3.6 V at 12 V [M01] | V3P8 and everything after it (all digital rails, 3V3_*, 1V8_*) | V5P6 group |
| PWR_CORE_EN (C132) | RC from V3P8 | 1V1_CORE, 2V5_AUX, then 3V3_D (PG of the core buck holds PWR_IO_EN), then 1V8_D and 1V2_FX3 (PG_3V3_A pull-up is on 3V3_D) | V5P6, V3P8, 3V3_LO1/2, 3V3_CLK, 3V3_A, 1V8_A |
| PWR_IO_EN (C125) | held by the 1V1_CORE PG, then RC | 3V3_D, 1V8_D, 1V2_FX3 | core rails |
| PG_3V3_A (TPS3808 U117 output) | high when 3V3_A > 3.07 V [M01] | 1V8_D, 1V2_FX3 | all others |

Use this order to find a fault: hold PWR_CORE_EN low and check the
analog group; then release it and check the digital group. For a short on
one load, lift the series part of that load (section 3.6) or the output
inductor of the regulator.

## 5. Main board: digital bring-up

Supply: DC 12 V, limit 1.0 A, or USB. Connect the USB-C cable to the
host. Connect the USB-serial adapter to TP1001 (FX3 UART TX) and TP1002
(FX3 UART RX), 3.3 V logic [M10].

### 5.1 FX3 boot and enumeration

1. The flash U1002 is blank. PMODE = 0Z1: SPI boot, USB fallback [M10].
   The FX3 finds no image and starts its USB boot loader.
2. On the host: `lsusb`. Expected: the FX3 boot loader. The Infineon
   documents (AN76405) give VID 0x04B4, PID 0x00F3 (external source,
   CHECK). The boot loader enumerates at USB 2.0 speed (CHECK).
3. If no device appears: go to 8.2.
4. Load the bring-up firmware into RAM with the FX3 download tool. Read
   its messages on the UART.
5. USB 3 check with the firmware running: `lsusb -t` shows 5000M.
   - Turn the USB-C plug over. The link must come up at 5000M in both
     orientations. USB_C_DIR (TP1010) changes its level with the
     orientation (HD3SS3220 DIR [M10]).
   - Read the HD3SS3220 over I2C (0x47): the advertised source current.
     Record it for the host port that you use [CON 3.1].
6. Write the firmware and the FPGA bitstream to the SPI flash (through
   the firmware). Power-cycle the board. The FX3 now boots from the flash.
7. Recovery (bad flash image): remove R1045 (0 ohm, 0402). The FX3 then
   boots from USB. Write the flash. Fit R1045 again [M10]. See also
   section 10.1, item M2.

### 5.2 FPGA through JTAG

1. Connect the JTAG adapter to J901 (pinout in 3.4). Pin 1 is the 3.3 V
   reference (VCCIO8 = 3V3_D) [M09].
2. `openFPGALoader --detect` (with the cable option of your adapter).
   Expected IDCODE of the LFE5U-25F: 0x41111043 (Lattice data, external
   source, CHECK).
3. Load a small test bitstream into SRAM: an LED pattern on D905-D907
   (FPGA_LED0-2, active high [M09]). The bitstream must also set
   CLK_BUF_OE high (5.4).
4. Make sure that the FX3 firmware does not hold FPGA_PROGRAMN (TP902)
   low. A low PROGRAMN clears the FPGA.

### 5.3 FPGA through the FX3 (normal path)

1. The FX3 pulses FPGA_PROGRAMN low, waits for FPGA_INITN high, sends the
   bitstream through slave SPI (CFG = 001 [M09]).
2. Scope: TP902 (PROGRAMN), TP903 (INITN), TP904 (DONE). Expected order:
   PROGRAMN low pulse, INITN high, then DONE high after the bitstream.
   Probe CCLK at R915 (33 ohm, FX3 side).
3. The FX3 starts the GPIF II state machine only after DONE is high
   [FW 5.3]. GPIF_SLCS_N stays high (1 kohm pull-up) until then [M10].
4. Repeat 10 times with a power cycle. DONE must come up each time.

### 5.4 Clocks, TCXO, GPS

1. After DONE, the gateware sets CLK_BUF_OE (ball A7) high [FW 5.1].
   Before that, the LMK00105 outputs are Hi-Z [M02].
2. 160 MHz: probe at R204 (CLK_ADC, 1.8 V bank), R205 (CLK_FPGA, 1.8 V),
   R206 (CLK_DAC, 3.3 V), R214 (CLK_DACQ, 3.3 V) with a ground spring
   [M02]. A 100 MHz scope shows a reduced sine; the tinySA with a short
   wire or the near-field probe shows 160.000 MHz.
3. The ECP5 PLL lock bit (gateware register) is 1.
4. TCXO: probe CLK_TCXO_SQ at R210. Expected 40 MHz, 0-3.3 V square
   (74LVC1G04 output [CON 4]).
5. Frequency counter in the gateware: count CLK_FPGA in a gate of
   CLK_TCXO_SQ. Expected ratio 4.000000 within the sum of the XO and TCXO
   tolerances. TCXO: +-0.5 ppm [DEC 3]. The SiT9365 tolerance is not in
   the project files (CHECK its data sheet).
6. LO references: R207, R208 (0 ohm): 160 MHz, 3.3 V CMOS. At the MAX2871
   REF_IN after the divider: about 1.18 Vpp [M08].
7. GPS:
   - Connect the active antenna to J201. Antenna supply current:
     voltage across R213 (22 ohm) / 22 ohm. A short at the antenna gives
     152 mA [CON 4]; a normal active antenna takes 5-20 mA (ESTIMATE,
     typical antenna data).
   - The MAX-M10S sends NMEA on its UART (FPGA bank 3, or EXP_UART on P2
     if the gateware routes it). CHECK the default baud rate in the u-blox
     documents.
   - If the module does not answer: pulse GPS_RESET_N low for 1 ms or
     more [FW 5.4].
   - After a fix: 1 PPS at R211 (GPS_PPS). The gateware counts the PPS
     interval in CLK_TCXO_SQ cycles: 40 000 000 +- 20 counts for +-0.5 ppm
     [DEC 3, 4].

### 5.5 ADC (AD9251)

Follow [FW 1] for every register write.

1. SPI: CSB has a 10 kohm pull-up to 1V8_D; 3-wire SPI, SCLK period
   40 ns or more [FW 1].
2. Read the chip ID (register 0x01) and the speed grade (0x02). Compare
   with Table 16 of the AD9251 data sheet.
3. Write 0x0B = 0x01 (clock divider /2), then 0xFF = 0x01. Before this
   write the ADC runs at 160 MSPS, above its rating [FW 1.3].
4. Write 0x14 (1.8 V CMOS, output mux on, data format), then 0xFF = 0x01
   [FW 1.4].
5. ADC_OEB low (ball K1) [FW 5.2].
6. DCO: the gateware counter shows 80 MHz on ADC_DCO.
7. Test patterns (register 0x0D, then 0xFF = 0x01): use the checkerboard
   and the PN sequence patterns of the data sheet. Capture over USB.
   Check every bit of channel A and channel B in the interleaved stream.
   No bit errors in 10^9 samples (ESTIMATE: a practical limit for a
   capture of about 15 s).
8. Adjust the capture delay in the gateware until the pattern is error
   free; if the range is not sufficient, use registers 0x16 and 0x17
   [FW 1.6].
9. Port B off (0x05 = 0x02, 0x14 bit 4 = 1). Then repeat the pattern test
   on channel B. If channel B fails, keep port B on [FW 1.5].
10. Normal mode. Terminate J301 in 50 ohm. Capture 1 M samples of channel
    A. Record the noise floor in dBFS/Hz and the spurs. Repeat with
    channel B (IF path off).

### 5.6 DACs (AD9744 x 2)

The AD9744 has no SPI. Its mode is set by pins (MODE = twos complement,
SLEEP from the FPGA [M05]).

1. DAC #1 (U501), HF path: K501 and K502 released (DAC_IF_SEL and
   DAC_IQ_SEL low). DAC_SLEEP low.
2. Connect J501 (HF TX OUT) through 10 dB to the tinySA.
3. NCO tone, full scale, at 1.8, 14, 30 and 54 MHz. Expected at J501
   (add 10 dB for the pad): +3.3 / +3.2 / +2.8 / +1.6 dBm [M05].
   Limit: +-1.5 dB (ESTIMATE: part tolerances of the filter and the
   transformer).
4. Images: 160 - f. For a 54 MHz tone the 106 MHz image is 66 dB below
   the tone [M05].
5. Bit test: toggle one data bit at 5 MHz, the other bits constant at mid
   code. Measure the 5 MHz level for each bit, D0 to D13. Each step must
   be 6.0 +- 1 dB above the step before it (binary weighting; ESTIMATE
   for the limit). A missing step is an open or shorted data line.
6. DAC #2 (U7006) and the I path to the ADL5375: K502 energised
   (DAC_IQ_SEL high), EN_5V0_IQ high, both DACs at mid code. Measure the
   DC voltage on the four ADL5375 baseband inputs: 0.45-0.55 V each,
   differential offset below 10 mV [BWT].

### 5.7 Local oscillators (MAX2871 x 2)

1. 3V3_LO1 and 3V3_LO2 are on from power-up; CE is low (10 kohm
   pull-down) [M08].
2. Write all registers two times, 20 ms apart [M08]. Reference 160 MHz,
   R = 2 to 5 for each frequency [FW 3.1].
3. CE high. LD (FPGA input) is high. Set MUX to the lock-detect output
   and read it back.
4. 3V3_LOx current rises to 165 mA typ, 200 mA max [M01 budget].
5. LO frequency check (no LO test port, section 10.1 item M6):
   - LO2: select the IQ path and the sub-band of the LO, DACs at mid code.
     The LO leakage appears at J7001 (WB TX OUT) at about 36-39 dB below
     the full-drive output level (uncalibrated LO leakage [WBJ]).
   - LO1: in 6.3 the IF frequency of a known signal shows the LO1
     frequency.

### 5.8 Control outputs

Do these checks with the gateware registers.

- [ ] Each relay (K301-K308, K401, K501, K502) clicks when its line is
      high. Coils: 21 mA each from V5P6 through 22 ohm [M03].
- [ ] PE4312: write 0 dB, then 31.5 dB. The power-up value is 31.5 dB
      [M03]. Serial clock 1 MHz or less [M03].
- [ ] PE42420 and SKY13418 control lines toggle (scope at the 1 kohm
      series resistors at the switch). SKY13418 lines are 1.8 V only
      [CON 3].
- [ ] Bias-tee (U6001 TPS2553, WBRX_BT_EN): fit a 47 ohm, 1 W resistor
      across an SMA plug on J6001. Expected 5.3-5.6 V and about 0.12 A
      (ESTIMATE from V5P6). Short the plug: current limit 271-347 mA,
      WBRX_BT_FAULT_N low [CON 2]. Release: the voltage comes back.
- [ ] Transmit rule: with USB only (PWR_ST_DC low), the gateware keeps
      EN_5V0_TX low: V5P6_TX (TP119) stays at 0 V [FW 2.1]. With DC: set
      EN_5V0_TX: V5P6_TX rises in about 4.8 ms [M01]. Remove the DC input:
      V5P6_TX falls; the enables go low within 1 ms [FW 2.2] (scope on
      TP119 and the PWR_ST_DC pull-up R).
- [ ] PA interface (no PA board): PA_INTLK_IN (TP1101) is low with the
      RJ45 open. Plug a RJ45 with pins 7 and 8 joined: PA_INTLK_IN about
      3.0 V when PA_INTLK_DRV is high [M11]. PA_PTT_N (TP1102) high in
      receive.

## 6. Main board: RF bring-up

Supply: DC 12 V, limit 1.5 A. Keep the analyser input at 0 dBm or less.

### 6.1 HF transmit output (no PA)

Section 5.6 measured the levels. Also measure the harmonics of the DAC
output at 7.1 MHz and 28.5 MHz, full scale, into the tinySA through 10 dB.
Record the levels. The PA low-pass filters remove them in normal use.

### 6.2 HF receive

Loopback: J501 (HF TX OUT) through 60 dB (two 30 dB pads) to J301 (HF RX
IN). The DAC level is known (6.1). This loopback also is the base of the
"VNA mode" [DEC 4].

1. PE4312 at 0 dB, preamp on (K307, K308 and EN_5V0_HF), band filter K304
   (30-20 m). Tone at 14.1 MHz, DAC at -20 dBFS.
2. Gain from J301 to the ADC pins at the band centre, preamp on, 0 dB
   [BHR] (limit 19-25 dB in the bench):

| Relay | Band | Gain [BHR] |
|---|---|---|
| K301 | 160 m | 22.2 dB |
| K302 | 80 m | 22.6 dB |
| K303 | 60-40 m | 22.6 dB |
| K304 | 30-20 m | 22.4 dB |
| K309 + K310 | 17-10 m | 22.2 dB |
| K306 | 6 m | 20.1 dB |
| none (bypass) | 1.8-54 MHz | 22.3 dB |

   The ADC full scale at channel A is +10.1 / +10.8 / +12.1 dBm at 1.8 /
   30 / 54 MHz at the filter output [M04]. Thus the full scale at J301 is
   about -12 dBm with the preamp on and 0 dB attenuation (ESTIMATE: full
   scale minus the gain).
3. Filter shape: sweep the DAC tone across 1-60 MHz for each band. The
   ADC level against frequency gives the response. Compare with the
   stop-band targets of [FIL] (30 dB or more at the given frequencies).
   17-10 m (K309 + K310): the 50-62 MHz alias band must be >= 55 dB below
   the band centre (bench 63.8 dB with 0.16 pF G6K pole-to-pole coupling;
   66 dB before the LW/MW relay K311 was added, 2026-12-11).
   A smaller value on the other bands' upper stop band than in the bench
   (32.6-34 dB at up to 60 MHz) points to a larger G6K pole-to-pole
   coupling than the 0.16 pF estimate (DECISIONS.md 14.1).
   With a noise source on J301 the spectrum shows the shape at once.
4. Attenuator: step 0 to 31.5 dB in 0.5 dB steps. Each step 0.5 dB
   +- 0.25 dB (ESTIMATE; CHECK the PE4312 data sheet accuracy).
5. Preamp: on minus off (bypass) is about 22 dB minus the bypass loss
   (ESTIMATE).
6. Overload: the front end survives +25 dBm CW at J301 [M03]. Do not
   test this limit. Check only that the overload clamps do not act at
   full scale: a tone at -1 dBFS shows no rise of the harmonics when you
   add 3 dB of attenuation in front (ESTIMATE as a method).
7. Noise floor: J301 terminated in 50 ohm, preamp on, 0 dB, 30-20 m
   filter. Record dBm/Hz referred to J301 (ADC noise floor minus the gain
   of step 2). ESTIMATE of the result: noise figure 12-13 dB, MDS about
   -134 dBm in 500 Hz (ADC noise density about -140 dBm/Hz for SNR
   74 dBFS [DEC 4] at +10 dBm full scale in 40 MHz, minus 22 dB of gain).
8. Antenna test: connect the HF antenna. On 80 m and 40 m the noise
   floor must rise by 10 dB or more when the antenna is connected (the
   band noise is above the receiver noise). Compare signals with the known
   receiver on the same antenna (switch the antenna, same time).
9. Spurs: with J301 terminated, look for spurs at multiples of 500 kHz
   (V3P8 buck, 450-550 kHz [M01]) and at the other switching
   frequencies. Record the level of each. If a spur is above the antenna
   noise floor on a band, fit a shield can over U103 [M01 layout rule].
10. LW/MW arm (HF_BPF 7: K311 + K312 on, preamp off, DECISIONS.md 16):
   loopback tones at 77.5 kHz, 136 kHz, 500 kHz and 1.5 MHz (the HF TX
   path passes them: ADT4-6T+ from 60 kHz). Gain J301 to the ADC pins:
   bench 0 dB with ideal L and C [BHR], minus the filter loss of
   calc/FILTERS.md (0.7-1.9 dB nominal). The level must not change with
   the PE4312 setting or with the preamp relay (hardware bypass). Sweep
   2-60 MHz: >= 40 dB below the 500 kHz level from 3.5 MHz (mask; bench
   44 dB). Antenna test with an active loop or ferrite antenna: DCF77
   (77.5 kHz) and MW stations.

### 6.3 Wideband receive

1. Enables: EN_5V0_LNA, EN_5V0_IF (also the mixer). LO1 locked (5.7).
   Bias-tee off.
2. Expected per sub-band [WBC] (gain to IF_RX_AMP, ADC clip level at
   J6001, noise figure):

| Arm | Band | Gain | ADC clip at J6001 | NF | MDS in 500 Hz (-174 + NF + 27 dB) |
|---|---|---|---|---|---|
| RF8 | 135-148 MHz | 39.2 dB | -29.2 dBm | 3.2 dB | -143.8 dBm |
| RF7 | 430-440 MHz | 35.3 dB | -25.3 dBm | 5.1 dB | -141.9 dBm |
| RF5 | 1240-1300 MHz | 44.3 dB | -34.3 dBm | 2.7 dB | -144.3 dBm |
| RF3 | 1525-1635 MHz | 42.8 dB | -32.8 dBm | 3.2 dB | -143.8 dBm |
| RF6 | 1559-1606 MHz (GNSS SAW) | 43.8 dB | -33.8 dBm | 2.6 dB | -144.4 dBm |
| RF4 | 1670-1710 MHz | 41.2 dB | -31.2 dBm | 3.8 dB | -143.2 dBm |
| RF1 | 2300-2400 MHz | 39.7 dB | -29.7 dBm | 3.9 dB | -143.1 dBm |
| RF2 | 2400-2484 MHz | 41.5 dB | -31.5 dBm | 3.4 dB | -143.6 dBm |

   Limit for the gain: +-3 dB (ESTIMATE: the same window as [BHR]).
3. Signal sources, in this order:
   - Loopback from the WB transmitter (full-duplex hardware [DEC 14]):
     J7001 through 60 dB or more to J6001. Covers 145, 435, 1270 and
     2300-2450 MHz.
   - The tinySA Ultra generator, if its range covers the band (CHECK its
     manual), at -60 dBm or less.
   - Real signals: the 2 m and 70 cm bands, NOAA APT at 137 MHz, the GPS
     L1 band with the active antenna and the bias-tee on (the spectrum
     rises in 1559-1606 MHz), WiFi at 2.4 GHz.
   - A noise source shows the shape of each sub-band filter and IF filter.
4. Frequency plan: use the IF windows and LO sides of [FW 3]. Check the
   IF frequency of a known signal: it gives the LO1 frequency.
5. Image rejection: move the test signal to the image frequency (2 x IF
   away, on the other side of the LO). Target 50 dB or more in the LC
   bands with IF 140 MHz [DEC 14]. For 145 MHz with the high-side LO the
   image falls on the 262 MHz trap [FW 3.3].
6. LNA bypass (PE42420 pairs): gain falls by the LNA gain. Make sure the
   GHz bands use LNA2 and the VHF/UHF bands bypass it [DEC 13].
7. Input level: keep the test signal at -20 dBm or less at J6001. The
   mixer input is +11 dBm worst case behind the limiter (limit +13 dBm,
   absolute maximum +15 dBm) [WBC].

### 6.4 Wideband transmit, low power

The DC input must be connected (PWR_ST_DC high) [FW 2.1].

1. J7001 through 20 dB to the tinySA (Ultra mode above 800 MHz). The
   output is a driver output; it has no harmonic filter after the PHA-1+
   driver (section 10.2).
2. Start each band at 20 dB digital back-off. Then go to full drive.
   Expected output at full drive [WBJ]:

| Band | Path | Output at full drive [WBJ] | Note |
|---|---|---|---|
| 144-146 MHz | LTC5510 mixer, IF 60 MHz | about +10 dBm (target) with about 5 dB of digital back-off [M07] | LO rejection 86 dB at IF 60 MHz [WBJ] |
| 430-440 MHz | ADL5375 | +10.6 to +10.7 dBm | |
| 1240-1300 MHz | ADL5375 | +16.9 to +17.5 dBm | Above the +10 dBm target: use about 7 dB back-off (ESTIMATE) |
| 2300-2400 MHz | ADL5375, B40 SAW | +9.5 to +10.4 dBm | QO-100 uplink at the upper edge: high-side LO [FW 3.4] |
| 2401-2450 MHz | ADL5375, WLAN SAW | +10.5 to +10.7 dBm | |

3. Sideband and LO leakage, uncalibrated: about 33-35 dBc and 36-39 dBc
   [WBJ]. After calibration (6.5): 45 dBc and 50 dBc; with the sub-band
   filter 60 dBc or more in total [DEC 14], [FW 2.5].
4. Harmonics: measure H2 and H3 at full drive in each band, where the
   analyser range allows it. The limit for spurious emissions above
   30 MHz in this project is -60 dBc [BPC], [FIL]. No calculation of the
   driver harmonics exists. H3 of 145 MHz falls in the 70 cm band. If a
   harmonic is above -60 dBc, use WB TX OUT only into an external
   amplifier or transverter that has its own output filter. Do not
   connect an antenna to J7001 before this check passes.
5. Bias-tee: it must be off during WB transmit [FW 2.3]. Check its state
   in the gateware register during each transmit test.

### 6.5 Calibration

1. Frequency: the GPS PPS calibrates the TCXO; the TCXO measures the
   160 MHz XO all the time; the gateware applies the ppm error to the NCOs
   and the MAX2871 settings [DEC 4]. Check: the measured frequency of a
   known carrier (a beacon or a broadcast station with a known
   frequency) changes by the expected ppm when you switch the correction
   on.
2. IQ calibration (ADL5375 bands): the WB receiver listens to the WB
   transmitter (loopback, 60 dB or more). Adjust the I/Q gain and phase
   for the minimum sideband; adjust the I and Q DC offsets (DAC codes) for
   the minimum LO leakage. Targets: sideband 45 dBc, LO leakage 50 dBc
   [FW 2.5]. Repeat for each band and each LO frequency. The firmware
   repeats it before each transmission [FW 2.5].
3. DC offset of the receive path: the HF path is direct sampling and the
   WB path uses a real IF in the second or fourth Nyquist zone. The DDC
   removes the ADC offset. Record the ADC offset with the input terminated
   (5.5 step 10).
4. HF receive gain per band: measure the gain of each band at its centre
   with the loopback (6.2) and store the correction (S-meter and dBm
   readout).
5. Coupler path (ADC channel B through K401): connect J501 through 20 dB
   to J1102. K401 energised. Record the ADC level against the tinySA
   level. The PA forward sample is -6.2 dBm at 15 W [P06]; the ADC full
   scale is +10 dBm [M04].

## 7. PA board bring-up

Do this section only after section 5 passes and the main-board gateware
is the bring-up version (rule 0.4). Keep the main board disconnected until
7.6.

Supply: bench supply on J1001 (XT60). The PA takes 11-15 V, 13.6 V
nominal [CON 6]. For the battery wiring later, see section 9.

### 7.1 No power

- [ ] Resistance PA_VIN (TP1001) to GND, PA_VDRAIN (TP1002), PA_V8
      (TP1003), PA_5V (TP1004), PA_3V3 (TP1005): record; compare the two
      boards (as in 4.1).
- [ ] F1001 fitted. Fuse resistance about 0.01 ohm (simulation value of
      the part [P01]); a meter reads its own lead resistance.
- [ ] J6002 shell to GND 0.3-0.5 ohm (3.3).
- [ ] Reverse polarity test: supply at 13.8 V, current limit 0.10 A,
      connected with reversed polarity. Expected input current below 1 mA
      [BPP] (1.4 uA in the simulation). Then connect it correctly.

### 7.2 Logic power, no PTT

1. 13.8 V, current limit 0.30 A. No RJ45, no RF cables.
2. Expected input current: 0.13 A (receive: drain and driver off [BPP]).
3. Rails (`check_rails.py template pa`):

| Rail | TP | Expected [BPP] | Limits [BPP] |
|---|---|---|---|
| PA_VIN | TP1001 | supply voltage | |
| PA_V8 | TP1003 | 8.20 V | 8.0-8.5 V |
| PA_5V | TP1004 | 5.07 V | 4.9-5.3 V |
| PA_3V3 | TP1005 | 3.30 V | 3.2-3.4 V |
| PA_VDRAIN | TP1002 | below 1 V (switch off) | below 1.0 V |
| PA_V8_DRV | none (Q1004 drain) | below 0.5 V | below 0.5 V |

4. Logic states: PA_TX_EN (TP4004) low, PA_BIAS_EN (TP4002) low,
   PA_KILL (TP4001) about 8.2 V (bias killed [BPL]), PA_PTT_RX_N (TP7001)
   high (no PTT, fail-safe [P07]).
5. Repeat at 11.0 V and 15.0 V. The rails stay in their limits [BPP].

### 7.3 MCU

1. Connect the SWD adapter to J7002 (fitted in 3.4). Program the MCU.
2. The MCU reads PA_VIN_MON (100k/12k divider: 1.46 V at 13.6 V [P01]),
   the TMP102 (0x48) and the TCA9534 (0x20) [P07].
3. NTC: PA_NTC_HS about 0.43 V at 25 C [P07].
4. Fan: PWM on J7004. Duty x PA_VIN must stay at 12 V or less [P07].
5. Band code: write codes 1 to 7. One pair of filter relays clicks for
   each code. Code 1 = 160 m, 2 = 80 m, 3 = 60-40 m, 4 = 30-20 m,
   5 = 17-15 m, 6 = 12-10 m, 7 = 6 m (order of calc/pa_lpf_real.json,
   [P05]). Code 0 = no filter.

### 7.4 PTT and interlock, no bias

The bias stays off in this section: band code 0 holds PA_BIAS_EN low
[P05], and the PWM duty is 0 %.

1. Current limit 0.70 A. Expected input current with PTT: about 0.45 A
   (ESTIMATE: 0.13 A logic [BPP] + 0.25 A driver [P01] + relays
   28 mA each [P01]).
2. Connect the main board with a straight CAT5e cable (RJ45). No RF
   cables yet.
3. MCU enable high: the interlock relay K7001 closes. On the main board,
   PA_INTLK_IN (TP1101) about 3.0 V [M11].
4. Main board PTT (PA_PTT_N low, TP1102). On the PA:
   - PA_PTT_RX_N (TP7001) low.
   - PA_TX_EN (TP4004) high. T/R relay K6001 clicks. PA_VDRAIN (TP1002)
     rises to PA_VIN with the soft start (about 75 V/ms [P01]).
   - PA_TX_DLY (TP4003) rises; PA_BIAS_EN stays low (band code 0).
5. Scope: PA_PTT_N (main TP1102), PA_TX_EN (TP4004), PA_VDRAIN (TP1002).
   Record the delays.
6. Fail-safe tests, each with PTT active:
   - [ ] Pull the RJ45 out: PA_TX_EN goes low (PTT fail-safe, interlock
         open) [CON 6].
   - [ ] MCU enable low: K7001 opens, main PA_INTLK_IN low, main PTT
         driver disabled, PA_TX_EN low [P04], [M11].
   - [ ] A gigabit crossover cable: the loop is open, no PTT [M11].
   - [ ] Band code 0 with PTT: PA_BIAS_EN stays low.
   - [ ] Band change during PTT: the filter relays do not move; the new
         code takes effect at PTT off [P05].

### 7.5 Protection tests by signal injection (no bias, no RF)

Conditions: PTT off or band code 0, PWM 0 %. Inject from a second
bench supply (0-3 V, limit 10 mA) or from PA_3V3 through a
potentiometer. Each fault sets the latch: PA_FAULT_N (TP4005) low,
PA_TX_EN low, interlock open, the MCU reads the fault (TCA9534 P5). Reset:
MCU enable low, then high [P04]. If the fault is still there, the latch
sets again at once [P04].

| Trip | Inject at | Through | Threshold | Expected | Source |
|---|---|---|---|---|---|
| Reflected power | TP6001 (PA_REFL_DET) | 1 kohm | PA_REFL_TH about 0.30-0.32 V at 25 C | Trip above the threshold, no trip below | [P06] |
| Over-current device 1 / 2 | PA_ISNS_1 at the C4002 pad / PA_ISNS_2 at C4004 (no test point) | 100 ohm | 1.031 V (= 2.58 A) | Trip above 1.031 V | [P04] |
| Over-temperature | Fit J7003 (hand); plug a resistor in parallel to the NTC | 47 kohm: no trip; 39 kohm: trip (at 25 C) | PA_OT_TH 1.100 V = 52.5 C | ESTIMATE: 100k NTC at 25 C in parallel with 39 k gives 1.15 V, with 47 k 1.05 V, in the 15 k divider | [P04], [P07] |
| Open NTC | PA_NTC_HS at the C7009 pad, to GND | 100 ohm | 32.7 mV | Trip | [P04] |
| Drain over-voltage | PA_CLAMP_SNS at the C3019 pad (no test point) | 1 kohm | 2.500 V (REF3325) = clamp node 29.24 V | Trip above 2.50 V | [P04], [DEC 6.2] |

Drain over-voltage trip time in the simulation: 3.4-5.5 us to the fault,
5.1-7.2 us to the bias kill [`hardware/sim/out/r_clamp_detect.txt`]. A
scope on TP4005 and TP4001 shows the trip time of each test.

### 7.6 Bias, step by step (no RF)

Conditions: main board connected (RJ45) and in receive. The PA RF input
J2001 terminated in 50 ohm. The antenna port J6002 into the dummy load.
Band code 3 (60-40 m).

Setpoint: PWM duty sets Idq per device, one count is about 0.4 mA
[FW 6]:

| Step | PWM duty [FW 6] | Idq per device [FW 6] | Current limit | Expected input current |
|---|---|---|---|---|
| 1 | 0 % | 0 | 0.70 A | about 0.45 A (ESTIMATE, 7.4) |
| 2 | 30.4 % | 0.50 A | 1.80 A | about 1.5 A (ESTIMATE: 0.45 A + 2 x 0.50 A) |
| 3 | 60.7 % | 1.00 A | 2.80 A | about 2.5 A (ESTIMATE) |
| 4 | 91.1 % | 1.50 A | 4.00 A | 3.39 A at 13.8 V [BPP] |

For each step, with PTT on for 5 s, then off:

1. Idq: the MCU reads PA_ISNS_1 and PA_ISNS_2 (0.4 V/A [P04]).
   Cross-check with the DMM across the 20 mohm shunts R4001 and R4003:
   10 mV at 0.5 A, 30 mV at 1.5 A [P04]. The two devices agree within
   10 % [BPC].
2. Gate voltage at the PA_BIAS_n node (pad of C3002 / C3011, or R3002 /
   R3006): about 4.05 V for a typical part [BPB]; 2.7-6.0 V over the
   VGS(Q) spread of the part [BPB]. Above 6.5 V: stop (servo at its limit
   [BPB]).
3. Settling: Idq within 3 % of the setpoint 40 ms after PTT (24 ms in
   the simulation [BPB]). The bias starts 5.8 ms or more after PA_TX_EN
   (11.1 ms nominal [BPB]). Scope on TP4004 and TP4002.
4. Quick re-PTT (gap 1 ms): the bias waits again 5 ms or more [BPB].
5. Oscillation check at each step: tinySA through the 40 dB power
   attenuator at the dummy load, 100 kHz-800 MHz. No line above the
   analyser noise. Repeat with the RF input J2001 open and with J2001
   shorted (input stability). Any line here means oscillation: PTT off at
   once, go to 8.4.
6. Firmware trim: the MCU corrects the duty so that the mean of the two
   currents is 1.50 A. The duty must stay below 97 % [FW 6].
7. Hardware limit: set 100 % duty once. Idq 1.57-1.72 A per device
   (1.644 A nominal [BPB], [P04]). Then go back to the trimmed duty.

### 7.7 RF into the dummy load, band by band

Set-up: main board J501 (HF TX OUT) to PA J2001 (coax). PA J6003
(RF_CPL_IN sample) to main J1102. PA J6001 (RX return) to main J301.
J6002 (antenna) to the dummy load through the 40 dB power attenuator
sample (or through an in-line power meter). tinySA after 40 dB + 10 dB:
15 W (+41.8 dBm) gives -8 dBm at the analyser.

Drive: the gain from J2001 to the antenna is 44-45 dB small signal [P02];
15 W needs -0.8 to -1.1 dBm at J2001 [P03]. Never apply more than +3.3 dBm
(the main-board maximum [P02]). PA input absolute maximum: +10 dBm at the
driver [P02].

For each band (code 1 to 7), at the band centre:

1. Small signal: drive -30 dBm. Expected output +14 to +15 dBm (gain
   44-45 dB, flat within 1 dB from 1.8 to 54 MHz [DEC 6.2], [P02]).
2. Power steps. The output values are ESTIMATES from a gain of about
   42.8 dB near 15 W [P03]:

| Drive at J2001 | Output (ESTIMATE) |
|---|---|
| -20 dBm | about 0.2 W |
| -10 dBm | about 2 W |
| -4 dBm | about 7.5 W |
| -1 dBm | about 15 W |

3. At each step, record: output power, input current (class A: it stays
   near 3.4 A [BPP]), PA_FWD_DET and PA_REFL_DET (MCU), the coupler
   sample level at the main board ADC channel B (-6.2 dBm at 15 W
   [P06]; agreed range -10 to 0 dBm [BPC]).
4. Harmonics at 15 W: H2 and H3 (and up to H5 if the analyser range
   allows it).
   - Limits of this project [BPC], [FIL]: H2 and H3 at or below -43 dBc
     on the bands below 30 MHz; at or below -60 dBc on 6 m.
   - Simulation result: H2 at the antenna -75 to -83 dBc [P03].
   - Check of the analyser: add 10 dB of attenuation in front of the
     tinySA. A real harmonic keeps its dBc value. A harmonic that the
     analyser makes changes its dBc value.
   - National rules can be stricter. CHECK the conditions of your
     licence before you connect an antenna.
5. If a harmonic is above the limit: the filter of that band is not
   correct. The string inductance of the air-core parts is 5-10 % above
   the sum of the part values (ESTIMATE [P05]). Fit the trim capacitors
   (DNP 0805 positions in parallel with each tank capacitor [P05]) step
   by step and measure again. The toroid fallback (T50-2, DNP) exists for
   160 m, 80 m and 60-40 m [P05].
6. 160 m: the filter loss is 0.9 dB; the bench limit is 14 W there
   [BPC].
7. 6 m: the drain peak is close to the over-voltage trip at 13.8 V
   (27.2 V matched [DEC 6.2], trip 28.9-29.5 V). Above PA_VIN 14.0 V the
   firmware lowers the power [DEC 6.2], [CON 6]. Test 6 m at 13.8 V first.
8. Coupler directivity: compare PA_REFL_DET at 15 W into the matched load
   with its zero-power value. A high reflected reading into a good load
   means a low directivity: check the island rule (3.3), then trim R2
   (0.47 ohm, in series with the 1 nF of the voltage divider [P06]).

### 7.8 Mismatch tests

1. VSWR 2 (25 ohm: two dummy loads in parallel). Repeat 7.7 step 2 on
   60-40 m. Reflected power at 15 W forward is 11 % (1.7 W): below the
   trip (1.96 W reflected = VSWR 2.1 at 15 W, 7.1 MHz [P06]). Expected:
   no trip, but the margin is small. A trip at VSWR 2.0 means that the
   trip level is about 12 % or more below its design value (ESTIMATE from
   the reflection coefficients of VSWR 2.0 and 2.1), or that the load is
   not 25 ohm: measure the load with the NanoVNA.
2. Change the phase of the mismatch: add a 1 m and a 2 m coax between the
   PA and the 25 ohm load. Repeat. On 6 m the drain peak at VSWR 2 and
   15 V is 22-36 V, depending on the phase [DEC 6.2]: a drain over-voltage
   trip on 6 m with VSWR 2 is the expected behaviour, not a fault.
3. VSWR 3 (16.7 ohm) at low power only (2 W forward or less): read the
   reflected detector. The trip opens at VSWR 2.2 (40 m) to 2.7 (6 m) at
   15 W [P05]. Do not go to 15 W at VSWR 3.
4. Open and short load: only at 1 W forward or less. ESTIMATE: the drain
   peak then stays near PA_VIN + 2 x sqrt(2 x 1 W x 4.5 ohm) = PA_VIN +
   6 V (output impedance of the stage about 4.5 ohm [P03]), below the
   29.2 V trip.

### 7.9 Thermal soak

A class A stage dissipates the most with PTT on and no RF: about 2 x
1.5 A x 13.65 V = 41 W in the devices (ESTIMATE from [BPP]). With 15 W
of RF output the devices dissipate 13.5-14 W each [P03].

1. Heat sink and fan fitted (3.4). Thermocouple on the heat sink next to
   the devices. Ambient temperature recorded.
2. PTT on, no drive, 13.8 V, 15 minutes. Log every 30 s: heat sink
   (thermocouple), NTC (MCU), TMP102, Idq of both devices, input current.
3. Expected heat-sink rise: about 19 K above ambient with Rsa 0.4 K/W
   (54.2 C at 35 C ambient [P04]). The over-temperature trip is at
   52.5 C on the NTC [P04]. Junction ESTIMATE: heat sink + 20.5 W x
   3.8 K/W = heat sink + 78 K [DEC 6.1].
4. Stop if the heat sink passes 50 C, or if it still rises by more than
   0.5 C per minute after 15 minutes (ESTIMATE: no steady state).
5. Repeat with 15 W of RF on 60-40 m for 10 minutes.
6. Idq must stay at the setpoint during the soak (the servo tracks the
   thermal drift [P04]).

### 7.10 System test with the main board

1. PTT timing on the scope: PA_PTT_N (main TP1102), PA_TX_EN (TP4004),
   PA_BIAS_EN (TP4002), and the RF envelope at the attenuator output.
   Rules: the T/R relay closes before the bias (9.9 ms in the simulation
   [BPB]); RF drive starts 10 ms or more after PA_PTT_N [FW 2.4]; RF
   drive stops before PA_PTT_N goes high.
2. Receive through the PA: in single-antenna mode the receive signal goes
   from J6002 through the T/R relay to J6001 and the main HF RX IN
   [P06]. Repeat the antenna test of 6.2 step 8 through the PA.
3. During transmit the T/R relay shorts the receive return to GND [P06].
   Check that the main board HF receiver shows no overload at PTT.
4. DPD: the forward sample at ADC channel B (6.5 step 5) is the input of
   the predistortion. Record the sample at each power step of 7.7.

## 8. Failure modes

| Symptom | Likely cause | Where to measure | Rework |
|---|---|---|---|
| 8.1 Main: supply in current limit at first power | Short on VSYS, V5P6 or V3P8; reversed electrolytic; bridged fine-pitch IC | 4.1 resistances; thermal camera; 4.5 enables | Remove the hot part or the bridge |
| Main: VSYS 0 V with DC | F101 open; J101 reversed (Q101 blocks); DC above OV1 (16.6-18.0 V [CON 2]) | PWR_DCIN_RAW, PWR_DCIN_P (D101 cathode), VSYS (TP101) | Replace F101 (1206, 3 A); correct the cable |
| Main: V5P6 0 V, VSYS good | U102 enable (PWR_BB_EN, R112/R113); short on V5P6 (relay drivers, U6001) | R113 pad: 2.4 V at 12 V | Check R112/R113; isolate loads |
| Main: V3P8 0 V | U103 enable (R118/R119: 3.6 V at 12 V); SS capacitor | R119 pad | |
| Main: 1V1_CORE 0 V | PWR_CORE_EN (C132) low; short on the ECP5 core | C132 pad; resistance of TP106 | X-ray of U901 |
| Main: 1V1 good, 3V3_D 0 V | 1V1_CORE below its PG level (1.063 V) holds PWR_IO_EN [M01] | TP106, C125 pad | |
| Main: 3V3_D good, 1V8_D and 1V2_FX3 0 V | 3V3_A below 3.07 V or U117 fault (PG_3V3_A) [M01] | TP115, U117 output | |
| 8.2 FX3 does not enumerate | FX3_RESET_N low (PG_DIG); Y1001 does not oscillate; PMODE straps (R1036-R1039 fitted by mistake); bad flash image; NCP360 (U1003) false OVLO trip at VBUS 5.43-5.5 V [M10]; MOSI/MISO pull-ups fitted (R907/R908) | TP1003; crystal with the tinySA near-field probe; TP1009 (VBUS); FX3 UART | Remove R1045 (USB boot); remove R907/R908 |
| Main: USB 2 only, or USB 3 in one plug orientation only | HD3SS3220 (U1007) mux or CC; SS AC capacitors (100 nF); ESD parts | TP1010 (DIR) in both orientations; HD3SS3220 I2C | Reflow U1007 |
| Main: no JTAG IDCODE | 3V3_D missing (VCCIO8); J901 pinout; TCK pull-down; ECP5 BGA joints | TP104; J901 pins | X-ray U901 |
| Main: DONE stays low after the FX3 load | SN pull-up, CFG straps (R910-R914), R915-R917 missing, PROGRAMN held low | TP902-TP904; R915 (CCLK) | Correct the straps |
| Main: no 160 MHz at the FPGA | CLK_BUF_OE not driven high (gateware); SiT9365 OE (pull-up); 1V8_CLK | R204-R206 with the tinySA; U201 pin 1 | Gateware |
| Main: ADC data wrong | Clock divider not set (160 MSPS); output mode (3.3 V CMOS default); OEB high; capture delay | Test patterns (5.5) | Registers [FW 1] |
| Main: DAC tone missing or wrong level | DAC_SLEEP high; R206 (clock); K501/K502 state; T501 orientation | J501 with the tinySA | |
| Main: DAC spurs, one bit step missing | Open or shorted data line (22 ohm series parts, FPGA bank 2 balls) | 5.6 bit test | Reflow; X-ray |
| Main: HF RX gain about 31 dB low | PE4312 still at its power-up value 31.5 dB: serial write fails (LE, 10 kohm in DATA, clock too fast) [M03] | U301 pins with the scope | Clock 1 MHz or less |
| Main: HF RX gain about 22 dB low | Preamp off: EN_5V0_HF, K307/K308 | TP109; relay click | |
| Main: one HF band low | Band relay K30x, filter part | Loopback sweep (6.2) | Replace the part |
| Main: spurs at 500 kHz multiples in HF receive | V3P8 buck U103 [M01] | 6.2 step 9 | Shield can over U103 |
| Main: WB RX no signal | Enables (5V0_LNA, 5V0_IF); LO1 not locked; PE42420 or SKY13418 control; C6097 polarity; IF select | TP107, TP108; LD; C6097 | |
| Main: LO does not lock | Reference level (R207/R208 and the 220/150 ohm divider); CE low; registers written once only; loop filter parts | MAX2871 MUX readback | Write the registers two times [M08] |
| Main: WB TX output low | PWR_ST_DC low (USB only); V5P6_TX (TP119); K502; WBTX_MOD_SEL; sub-band select | TP119, TP110, TP120 | |
| Main: board resets when a transmit chain turns on | DC input sags; supply current limit too low; TPS2121 switches to USB | TP101 with the scope | Raise the limit (4.2 step 7) |
| PA: PA_VIN 0 V | F1001 or its holder; J1001 reversed (Q1001 blocks) | TP1001; fuse | |
| PA: PA_V8 or PA_5V wrong | LM317 resistors; part fault | TP1003, TP1004 | |
| PA: PA_TX_EN stays low with PTT | PTT pair swapped; interlock open (PA_INTLK_OK); MCU enable low; fault latched | TP7001 (low = PTT), TP4005, TCA9534 inputs | Cable; reset the latch |
| PA: PA_BIAS_EN stays low | Band code 0; PA_TX_DLY does not rise; drain PG (PA_VDRAIN below 0.86 x PA_VIN: Q1002) | TP4003, TP1002 | |
| 8.4 PA: Idq erratic, lines without drive, PA hot | Oscillation | Gate node (C3002/C3011), tinySA at the load | PTT off. Check the 2.2 ohm gate resistors and the feedback parts; then report to the designers |
| PA: Idq does not reach the setpoint | Part VGS(Q) outside the servo range; PWM missing (PB4); INA240 or shunt | Gate node; PA_ISNS_n at C4002/C4004 | |
| PA: H2 or H3 above the limit on one band | Filter not tuned (string inductance) | 7.7 step 5 | Trim capacitors; toroid fallback |
| PA: false reflected-power trip into a good load | Island rule broken; R2 trim; detector zero | J6002 shell to GND (3.3) | Isolate the bulkhead; trim R2 |
| PA: drain over-voltage trip at 15 W, matched | PA_VIN above 14 V; mismatch | TP1001 | Lower the supply to 13.8 V |
| PA: over-temperature trip early | Rsa too high; fan off or not rated for the voltage; thermal compound | Thermocouple; fan | Bigger heat sink (Rsa 0.35 K/W [DEC 6.2]) |

## 9. Safety

1. RF exposure at 15 W. ESTIMATE: in the far field of a dipole (gain
   1.64) 15 W gives 2 W/m^2 at about 1 m (S = P x G / (4 pi r^2)). 2 W/m^2
   is the ICNIRP general-public reference level for 30-400 MHz (external
   source; CHECK the national rules, which can differ). At HF a person
   near the antenna is in the near field, where this formula is not
   valid. Keep people 3 m or more from the antenna during transmit and
   do the station evaluation that your licence asks for.
2. Never transmit into an open antenna port. The T/R relay connects the
   PA to J6002 at each PTT [P06]. Connect the dummy load or the antenna
   before you switch the PA on. The reflected-power trip and the drain
   clamp protect the devices. The antenna port carries 58 V peak at
   VSWR 3 [CON 6]; at an open port the voltage is higher until the trip
   acts. A person can touch it.
3. Hot parts. The heat sink reaches about 50 C in normal operation
   (trip 52.5 C [P04]). The LM317M regulators dissipate up to 1.3 W and
   1.6 W [P01]. The 2512 shunts and the drain chokes are warm. Do not
   touch the PA during transmit. Let it cool before you change a part.
4. Battery. Fit a 10 A fuse at the battery terminal, less than 20 cm from
   it, with a breaking capacity above the short-circuit current of the
   battery. A large LiFePO4 pack needs a MIDI, ANL or class T fuse. Use
   wire of 1.5 mm^2 or more [CON 6], [P01]. The board fuse F1001 protects
   the board, not the wire. Do not test a fuse by a short circuit on a
   battery.
5. Supply voltage. Do not apply more than 15 V to the PA (SMBJ16A,
   [P01]) or more than 16 V to the main board (DC input range 9-16 V
   [CON 2]).
6. Ground loops. The PA current (3.4 A) must not flow through the coax
   shields or the USB cable. Use separate supply leads for the PA and the
   main board, joined only at the supply terminals (ESTIMATE as a
   method).
7. ESD. Use the wrist strap. The RF inputs have ESD parts, but the FPGA
   headers (J901, J902, P1, P2) are direct logic lines.
8. Placeholder gateware. Rule 0.4.

## 10. Recommended additions to the schematic before fabrication

These items come from the work on this plan. They are small changes.
Each one makes a test possible or removes a rework step. Items marked
HIGH make a safety-related test possible or remove a risk of damage.

### 10.1 Main board

| No. | Item | Reason | Priority |
|---|---|---|---|
| M1 | A 2-pin header (or test point + GND pad) on PWR_CORE_EN: a jumper to GND holds all digital rails off (1V1_CORE, 2V5_AUX, 3V3_D, 1V8_D, 1V2_FX3) | Bring up the power section and the analog rails first, without the two BGAs. Today the only way is a wire on the pad of C132. | HIGH |
| M2 | Force-USB-boot jumper for the FX3: a 2-pin header or a solder jumper (closed by default) in place of R1045 | Flash recovery without the removal of a 0402 part next to a BGA | Medium |
| M3 | Test points on 5V0_IQ and 5V0_IQ2 (sheet 07), 1V8_CLK (sheet 02) | These three rails have no test point | Medium |
| M4 | Test points on PG_DIG, PG_3V3_A, PG_V5P6, PWR_ST_DC, EN_5V0_TX, CLK_BUF_OE, ADC_OEB | Sequencing and start-up rules ([FW 2], [FW 5]) can then be checked with the scope | Medium |
| M5 | GND test points or wire loops: 3 or 4 (power corner, clock/ADC, FPGA, RF) | No GND test point exists on the board | Medium |
| M6 | U.FL (or a DNP U.FL with a series 0 ohm select, as DECISIONS.md 9 plans) at RF_LO1, RF_LO2B, IF_RX_AMP and IF_TX | No LO or IF test access exists. LO frequency and power and the IF level can only be checked indirectly (5.7, 6.3). DECISIONS.md 9 asks for "a small number of U.FL connectors at critical RF nodes"; there are none. **Done (review round 3):** U.FL-R-SMT-1(80) (C88374) fitted at LO1_PAD (J801), LO2_PADB (J802), IF_RX_BPF (J6002, before the 0 ohm to IF_RX_AMP) and IF_TX (J7002); the 0 ohm link to each connector is not fitted. To measure: fit the link (the 50 ohm instrument then loads the line), or move the series 0 ohm of the line to the link position. | Medium |
| M7 | A power LED (for example on 3V3_D) | The three LEDs are FPGA outputs. A dead board and an unconfigured board look the same. | Low |
| M8 | Series links (0805 0 ohm) at the outputs of the 1V1_CORE, 1V2_FX3 and 3V3_D bucks, after the feedback tap | Isolate a shorted BGA rail and measure its current. Today a short on these rails can only be found by its heat. | Low |
| M9 | Harmonic filtering of the WB transmit output: the sub-band filters are before the PHA-1+ driver; nothing filters the driver harmonics. No calculation of H2/H3 at J7001 exists. H3 of 145 MHz falls at 435 MHz. The project limit above 30 MHz is -60 dBc [BPC]. Options: a DNP low-pass position (with 0 ohm bypass) after the PHA-1+, or a calculation that shows the margin. | Possible spurious emissions on the WB transmit output **Done (review round 3 M4):** PE42420 pair after the PHA-1+ with a 2 m low-pass in the mixer mode (calc/tx_lpf.py: H2 about -83 dBc, H3 below -140 dBc at +10 dBm; estimate from OIP3). | HIGH (design review) |
| M10 | Bring-up check of LNA2 at 430-440 MHz (review round 3 M7): the TQL9092 data sheet starts at 600 MHz. With WBRX_L2_SEL high and no signal: spectrum at IF_RX_AMP (U.FL J6002) free of oscillation from 1 MHz to 3 GHz (also with the input open and shorted); gain at 435 MHz 22-27 dB more than with L2 low. If it oscillates: run 430-440 MHz with L2 low (NF 5.5 dB). | Out-of-range use of the TQL9092 | Medium |

### 10.2 PA board

| No. | Item | Reason | Priority |
|---|---|---|---|
| P1 | J7002 (SWD) fitted: make it a hand-fit part (Assembly=hand) or a JLC part, not DNP | The MCU has no other programming path; a DNP part is not on the hand-fit list | HIGH |
| P2 | Test points on PA_CLAMP_SNS and PA_OVP_REF | The drain over-voltage trip can be tested only by injection; today the only access is the pad of C3019 | HIGH |
| P3 | Test points on PA_ISNS_1, PA_ISNS_2 | Idq measurement and the over-current trip test (7.5, 7.6) | HIGH |
| P4 | Test point on PA_NTC_HS | Open-NTC and over-temperature trip tests | HIGH |
| P5 | Test points on PA_BIAS_1, PA_BIAS_2 (gate bias) | Gate voltage and oscillation check (7.6) | Medium |
| P6 | Test points on PA_FWD_DET, PA_REFL_TH, PA_OC_TH, PA_OT_TH, PA_BIAS_SET, PA_V8_DRV, PA_INTLK_OK | Thresholds and detector calibration without the MCU | Low |
| P7 | LEDs: power (PA_3V3), TX (PA_TX_EN), FAULT (PA_FAULT), driven by hardware | The club sees the PA state without a computer; a latched fault is visible at once | Medium |
| P8 | GND test points (2 or 3) | Scope ground for the tests of section 7 | Medium |

### 10.3 Bench results of 2026-12-10 that need attention

These are not schematic changes, but the run for this plan showed them:

1. `bench_power.py` cases pdown and dc_drop do not converge ("Timestep
   too small", node pwr_v5p6tx_bst). The power-down window and the
   DC-to-USB switch-over are not verified by simulation now.
2. `bench_power.py` case txoff: U121 (5V0_TXMIX LDO) VOUT - VIN = 0.372 V
   when EN_5V0_TX goes low first, above the 0.3 V absolute maximum
   (the 1N5819WS is fitted). The bench reports it but does not fail.
3. Some result files in `hardware/sim/out/` (for example
   `bench_fpga_after.txt`, `bench_power.txt`) are older than the
   schematic. Use the bench scripts, not these files.

## 11. Records

For each step write: date, board (A or B), step number, the measured
value, PASS or FAIL, the name of the person. Keep the scope screenshots
and the analyser traces with the step number in the file name.

`bringup/check_rails.py` makes the rail record sheet and checks it:

    python3 bringup/check_rails.py template main > rails_main_A.csv
    python3 bringup/check_rails.py check main rails_main_A.csv
    python3 bringup/check_rails.py template pa > rails_pa_A.csv
    python3 bringup/check_rails.py check pa rails_pa_A.csv

The main-board limits come from `hardware/sim/bench_power.py` (TOL). The
PA limits come from `hardware/sim/bench_pa_power.py`.
