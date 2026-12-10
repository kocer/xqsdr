#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 01: power input, source selection, converters, LDOs, sequencing.

POWER TREE (changes from CONNECTIONS.md section 2 are marked CHANGE)

  DC_IN 9-16 V (XT30) - fuse 3 A - P-FET reverse protection - TVS1800
                                                    |
  VBUS (USB-C, sheet 10) -------------------- TPS2121 (IN1 = DC priority, IN2 = VBUS)
                                                    |
                                                  VSYS (4.3-16 V)
        +-------------------------------------------+--------------------------+
   TPS63070 buck-boost        TPS62933F buck (EN = EN_5V0_TX)       TPS62933F buck
   V5P6 = 5.61 V              V5P6_TX = 5.61 V, 500 kHz             V3P8 = 3.79 V, 500 kHz
        |                     (CHANGE: transmit rails only;               |
        |                      off in USB-only mode and in receive)      |
   TPS7A2050 x2, LT3045 (EN from the FPGA):  TPS7A2050: 5V0_TX,    TPS62A02A buck: 3V3_D -> TPS7A2018: 1V8_D
     5V0_LNA 5V0_HF, 5V0_IF (CHANGE 9)         5V0_TXMIX (CHANGE 6)  TLV75725P: 2V5_AUX (CHANGE 7)
   TPS7A2050: 5V0_USBC (HD3SS3220 VDD5)      TPS7A2050 x2 (sheet 07):
                                               5V0_IQ, 5V0_IQ2     TPS62A02A buck: 1V1_CORE
   V5P6 direct: TPS2553 bias-tee,                                  TPS62A02A buck: 1V2_FX3
     relay coils (TPL7407LA)                                       TPS7A2033: 3V3_LO1, 3V3_LO2
                                                                   LP5907-3.3: 3V3_CLK, 3V3_A -> TPS7A2018: 1V8_A

CHANGES FROM THE BRIEF AND THE REASONS (data sheet limits, not preferences)
  1. TPS62A02 VIN is 2.5-5.5 V (SLUSEG9E 6.3) and LP5907 VIN is 2.2-5.5 V
     (SNVS798Q 7.3). V5P6 = 5.6 V (5.46-5.76 V with tolerances) is outside
     both ranges. Thus these parts get their input from a new rail V3P8
     (TPS62933F, 3.8-30 V input, SLUSEA4D).
  2. V3P8 also feeds the 3.3 V analog LDOs. From V5P6 they would drop 2.3 V:
     at 0.7 A that is 1.6 W of heat and it makes the USB-only budget worse.
     From V3P8 the drop is 0.5 V.
  3. HD3SS3220 VDD5 is 4.5-5.5 V (SLLSES1E 5.3) and must be present when the
     3.3 V I2C pull-ups are present (note p.7). It gets an always-on 5.0 V
     LDO (5V0_USBC) from V5P6.
  4. The TPS7A2050 in SOT-23 (DBV) has JLC stock 31. The X2SON (DQN, 1x1 mm)
     version has stock 1497 and the same data sheet; it is used.
  5. CHANGE 2026-12-10 (power-tree regression after the sheet 06/07 work):
     the transmit rails 5V0_TX, 5V0_IQ and 5V0_IQ2 (616 mA max) get their
     own converter V5P6_TX, a second TPS62933F (part already on the
     board). V5P6 then carries 1.09 A max (55 % of the TPS63070 2 A) instead
     of 1.71 A. The buck needs VSYS >= 5.61 V / 0.98 + drops = about 6 V:
     only the DC input (9-16 V) gives that. The transmit rails are off in
     USB-only mode (the FPGA must not set EN_5V0_TX when PWR_ST_DC is low;
     if it does, the buck runs in dropout at about VSYS - 0.1 V: no damage,
     the TX rails are low). The converter EN is EN_5V0_TX: every transmit
     mode needs the PHA-1+ driver on 5V0_TX, so V5P6_TX is on exactly when
     a transmit path can be on, and off (no switching spurs) in receive.
  6. CHANGE 2026-12-10 (5V0_TX load): 5V0_TX carried the PHA-1+ driver
     (180 mA max) and the LTC5510 TX mixer (113 mA max): 293 mA, 98 % of
     the TPS7A2050 300 mA rating. The TX mixer now has its own TPS7A2050
     (part already on the board) on the rail 5V0_TXMIX, input V5P6_TX,
     EN = EN_5V0_TXMIX from the FPGA (100 kohm pull-down). 5V0_TX now
     carries only the PHA-1+ driver: 180 mA, 60 %. The LTC5510 EN connects
     to 5V0_TXMIX through 10 kohm on sheet 07 (CONNECTIONS.md 3.2): the
     LDO enable turns the mixer on and off. The FPGA never drives the
     LTC5510 EN. V5P6_TX stays the converter of all transmit rails; its EN
     stays EN_5V0_TX.
  7. CHANGE 2026-12-10 (ECP5 power sequence, review A): the FPGA core
     rails come up first, the VCCIO rails after them. Before, VCCIO (3V3_D,
     1V8_D) came up 7-10 ms before VCC. Lattice FPGA-DS-02012 v3.4 section
     3.6 and Table 3.5: with VCCIO present and VCC below its POR trip point,
     the A/B and C/D pin pairs of the left and right banks (2, 3, 6, 7) are
     a low-impedance path (IDK up to +-33 mA, "device damage may occur",
     note 5). The same data sheet (2.14.2) and FPGA-TN-02038 v2.1 section 4
     recommend "VCCIO before or together with VCC and VCCAUX" for
     predictable I/O states, not for damage. Damage has priority: VCC and
     VCCAUX are now above their POR trip points before any VCCIO rail
     passes 0.5 V (bench_power.py seq). The I/O state rule of 2.14.2 is
     met in a different way: every FPGA output that controls something has
     an external pull-down or pull-up (EN_*, CLK_BUF_OE, ADC_OEB,
     GPIF_SLCS_N, relay and switch lines), and the I/Os stay tri-state
     before configuration.
     2V5_AUX: LP5907-2.5 (turn-on 80 us: about 30 V/ms) replaced by a
     TLV75725PDBVR from V3P8 (tSTR 550 us typ: about 4 V/ms; ECP5 Table
     3.3 tRAMP 0.01-10 V/ms). TPS7A2025 (same family as the other LDOs) has
     no JLC stock (C2869949: 0); the TLV757P is a TI part in stock.
  8. CHANGE 2026-12-10 (LDO reverse current, review B5): a 1N5819WS
     Schottky (JLC basic, 1 A, IFSM 25 A) from OUT (anode) to IN (cathode)
     at each TPS7A2050 with a large output capacitance (5V0_IF, 5V0_TX,
     5V0_TXMIX here; 5V0_IQ, 5V0_IQ2 on sheet 07), and at 3V3_LO1,
     3V3_LO2, 5V0_USBC and the 1V8_CLK LP5907 (sheet 02) (bench_power.py
     pdown). TPS7A20 SBVS338H 6.3.7:
     reverse current through the body diode, max 5 % of 300 mA = 15 mA;
     5.1: VOUT <= VIN + 0.3 V. At the end of a transmission EN_5V0_TX stops
     V5P6_TX (66 uF, 0.6 A of LDO loads) while 5V0_TXMIX holds 94 uF + the
     220 uF mixer network: without the diode the TXMIX LDO feeds the other
     transmit loads backwards. bench_power.py power-down cases.
  9. CHANGE 2026-12-11 (5V0_IF load, user decision): the IF amplifier is
     now a PHA-13LN+ (sheet 06, review round 3 M1): 5V0_IF carries 275 mA
     max (LTC5510 113 + PHA-13LN+ 162), 92 % of the TPS7A2050 300 mA
     rating. The 5V0_IF LDO is now an LT3045EMSE (ADI LT3045 Rev. B, JLC
     C666577): 500 mA rating (55 %), 0.8 uVrms noise (10 Hz-100 kHz,
     CSET 4.7 uF; about 2 nV/rtHz above 10 kHz), PSRR 76 dB at 1 MHz
     (V5P6 ripple of the TPS63070), VIN 2-20 V, 4.99 V output from RSET
     49.9 kohm. Rules of CHANGE 7 and 8 checked:
       - EN/UV threshold 1.18-1.32 V rising (130 mV hysteresis): the FPGA
         3.3 V output and the 100 kohm pull-down (EN pin current +-1 uA)
         work as before. EN may be above VIN (VIN = 0: 8-15 uA into EN).
       - No body diode: reverse-current protection, 25 uA max into OUT
         with VIN = 0 and VOUT = 5 V; IN-to-OUT differential +-22 V
         absolute maximum. The 1N5819WS OUT -> IN Schottky (CHANGE 8)
         stays: the LT3045 does not need it, but it keeps the rail rule
         VOUT <= VIN + 0.3 V and the 314 uF of the rail discharge into
         V5P6 as before (bench_power.py pdown).
       - Start-up: VOUT follows SET (100 uA into RSET || CSET 100 nF):
         tau 5 ms, no fast start-up (PGFB to IN). The ramp at the LTC5510
         (1 ohm + 220 uF, sheet 06) is <= 1 V/ms (limit 20 V/ms, > 1 ms).
         Firmware: 5V0_IF is within 1 % about 25 ms after EN_5V0_IF (was
         about 5 ms).
       - Dropout 280 / 350 mV max at 300 mA (25 C / full range; 220 mV
         typ). Worst case V5P6 5.46 V - VOUT 5.14 V = 0.32 V: in the
         corner of all tolerances the LT3045 is 1 % out of regulation
         (about 5.09 V, inside 4.75-5.25 V) with less PSRR. Typical
         headroom 0.62 V.
     Noise for the IF chain: the PHA-13LN+ and the LTC5510 take their
     supply through chokes and beads; the TPS7A2050 (7 uVrms) was not a
     limit either. The gain is the PSRR at the V5P6 switching frequency
     and the current margin.

CURRENT BUDGET (max or design value; typ in brackets). Sources: data sheets
in DECISIONS.md section 3, collected 2026-12-10. Rating: TPS7A20 300 mA,
LP5907 250 mA, TPS62A02A 2 A, TPS62933F 3 A, TPS63070 2 A (VIN >= 4.5 V).
  rail      load                                   current mA          source / use of rating
  5V0_LNA   PGA-103+ (LNA1)                        120 (97)            Mini-Circuits REV A p.2
            TQL9092 (LNA2, 5.1k Vbias)              85 (65)            Qorvo Rev E: 65 typ; 85 = design
                                                                       value +30 % (ESTIMATE)
            total                                  205 (162)           68 %
  5V0_IF    LTC5510 RX                             113 (105)           ADI 5510fa p.5 (IADJ open, Table 7)
            PHA-13LN+ IF amplifier (R3 M1)         162 (139)           REV A p.2
            total                                  275 (244)           LT3045 55 % (CHANGE 9)
  5V0_HF    PHA-13LN+ (only load; the bypass relays
            K307/K308 are on V5P6)                 162 (139)           REV A p.2; 54 %
  5V0_TX    PHA-1+ driver (only load)              180 (146)           REV F p.2; 60 %
  5V0_TXMIX LTC5510 TX (only load, CHANGE 6)       113 (105)           5510fa p.5; 38 %
  5V0_IQ    ADL5375-05 (sheet 07 LDO)              203 (194)           Rev D Table 1; 68 %
  5V0_IQ2   PGA-103+ TX pre-driver (sheet 07 LDO)  120 (97)            40 %
  5V0_USBC  HD3SS3220 VDD5                           1                 SLLSES1E 5.5: 0.9 max
  V5P6      5V0_LNA 205 + 5V0_IF 275 (+ LT3045 GND 10) + 5V0_HF 162 + 5V0_USBC 1
            relay coils G6K-2F-Y + 22 ohm, 6 on    147                 K30x (one band), K307, K308, K401,
                                                                       K501, K502; Omron K106 cold coil
                                                                       213 ohm: 5.77 V / 235 ohm = 24.5 mA
            TPS2553 bias-tee (when on)             347                 SLVS841G, RILIM 86.6k max limit
            total                                 1147 (about 650)     TPS63070 57 %
  V5P6_TX   5V0_TX 180 + 5V0_TXMIX 113 + 5V0_IQ 203 + 5V0_IQ2 120
                                                   616 (542)           TPS62933F 21 %
  3V3_LO1   MAX2871                                200 (165)           19-7106 Rev 4 p.2; 67 %
  3V3_LO2   MAX2871                                200 (165)           67 %
  3V3_CLK   SiT9365 79+4, LMK00105 core 30, bank B 32, bank A (via 1V8_CLK) 15, TCXO 2
                                                   162 (140)           SiT Rev 1.11 T5, SNAS579G 6.5 + Fig.5; 65 %
  3V3_A     AD9744 AVDD 36 + CLKVDD 10 + DVDD 14 (if on this rail), PE4312, PE42420,
            SKY13418 x4 (1 mA total), 1V8_A 86     147 (130)           AD9744 Rev C T1/Fig.32-33, AD9251 Rev B T1; 59 %
  1V8_A     AD9251 AVDD                             86 (81)            AD9251 Rev B Table 1; 29 %
  3V3_D     FPGA VCCIO 3.3 V banks 60, FX3 VIO2-5 + CVDDQ 10, MAX-M10S 15 + antenna 50,
            W25Q128 15, THVD1450 driver on 85, squarers 5, misc 5
            direct                                 245
            + 1V8_D 120 (LDO)                      365 (215)           18 %
  1V8_D     FPGA banks 6, 7 40, FX3 VIO1 25, AD9251 DRVDD 15, margin
                                                   120 (80)            digital.lib estimates, AD9251 T1; 40 %
  2V5_AUX   ECP5 VCCAUX (TLV75725P from V3P8)       60 (26)            FPGA-DS-02012 T3.8 16 mA static + PLL; 6 % of 1 A
  1V1_CORE  ECP5 VCC                              1000 (600)           design value; Lattice gives no max; 50 %
  1V2_FX3   FX3 VDD + AVDD 200, U3TX + U3RX 80 (ESTIMATE)
                                                   280 (200)           001-52136 *Z Table 8 p.34; 14 %
  V3P8      LDOs 709 + 2V5_AUX 60 + 3V3_D buck 360 + 1V1 buck 340 + 1V2 buck 100
                                                  1570 -> TPS62933F 52 %
  VSYS      worst case (all chains on, bias-tee on): V5P6 6.1 W + V5P6_TX 3.5 W
            + V3P8 5.9 W at about 88 % = 17.6 W: 1.96 A at 9 V, 1.47 A at 12 V
            -> TPS2121 ILIM 3.0 A min, fuse 3 A (65 % at 9 V).
            bench_power.py dc_min (9 V, all budget maxima): 16.4 W, 1.82 A.

USB-ONLY BUDGET (bench_power.py: consumer models of the other sheets plus
the typical budget on rails without a model; VBUS 5.0 V; 2026-12-10 run)
  digital base (FPGA, FX3, clocks, ADC/DAC, GPS), RF chains off   3.35 W
  + HF receive chain on (PHA-13LN+)                               4.25 W
  + WB receive chain on (LNA1, TQL9092, mixer, IF amp; LO1 model, CE low)
                                                                  5.71 W
  Transmit: not possible (V5P6_TX needs the DC input, CHANGE 5).
  RESULT: HF receive is in the Type-C 1.5 A case (7.5 W) with 3.2 W margin
  and in the USB 3 default 4.5 W (900 mA) with only 0.25 W margin. WB
  receive needs a Type-C source that advertises 1.5 A (7.5 W).
  The HD3SS3220 reports the advertisement over I2C; the firmware must not
  turn on a chain that the source cannot supply. The ECP5 core current is
  an estimate (digital.lib) and the largest single uncertainty.
  (The run before 2026-12-10 gave 6.2 W for HF receive: the PHA-13LN+ model
  drew 278 mA instead of 139 mA, see sim/models/conv.lib.)

DROPOUT (worst case: low input tolerance, high output tolerance)
  V5P6 and V5P6_TX min 5.46 V (VFB 0.792 V, 1 % resistors). TPS7A2050 out
  max 5.08 V + dropout 0.145 V at 300 mA = 5.22 V: margin 0.24 V.
  LT3045 (5V0_IF): out max 5.14 V + 0.35 V (300 mA, full temperature)
  = 5.49 V: -0.03 V in the corner of all tolerances (CHANGE 9: then 1 %
  low, 5.09 V); typ 4.99 + 0.22 = 5.21 V: margin 0.25 V.
  V5P6_TX (buck, maximum duty 98 %, 76 mohm high side + inductor DCR):
  VSYS >= 5.61 / 0.98 + 0.1 = 5.8 V. DC 9 V gives VSYS 8.7 V: margin 2.9 V.
  V3P8 min 3.68 V (VFB 0.788 V). LP5907-3.3 out max 3.37 V + 0.16 V at
  160 mA = 3.53 V: margin 0.15 V. TPS7A2033 3.35 + 0.10 V = 3.45 V: 0.23 V.
  V3P8 needs VSYS >= 3.8 V / 0.93 (500 kHz, tOFF_MIN 140 ns) = 4.1 V: USB
  VBUS min 4.45 V at the connector minus the TPS2121 drop is enough.

THERMAL (junction rise at max current, RthJA from the data sheets)
  LT3045 MSE (33 C/W): 5V0_IF (5.76 - 4.84) V x 0.285 A = 0.26 W, +9 C.
  TPS7A2050 DQN (166 C/W): 5V0_LNA +24 C, 5V0_TX 0.11 W
  +18 C, 5V0_TXMIX 0.07 W +11 C.
  TPS7A2033 DBV (187 C/W): 0.10 W +18 C.   LP5907 (193 C/W): +15 C.
  TPS7A2018 1V8_D 0.18 W +34 C, 1V8_A 0.13 W +24 C.
  TPS63070 (63 C/W, about 0.6 W in the IC at 6.1 W out): +38 C.
  TPS62933F V5P6_TX: about 0.25 W in the IC at 3.5 W out: about +25 C.
  TPS62933F: about 0.45 W in the IC at 5.9 W out: about +45 C (EVM-class
  copper needed). TPS62A02A 1V1 at 1 A: 0.2 W x 157 C/W = +31 C.
  AO3407A: 1.65 A^2 x 87 mohm = 0.24 W: about +30 C.

SEQUENCING (bench_power.py checks the order and the times)
  1. VSYS rises (TPS2121 soft start 780-880 V/s with 100 nF on SS).
  2. TPS63070 starts at VSYS 3.92 V (EN divider 390k/100k), TPS62933F at
     3.95 V (EN divider 118k/51.1k, SLUSEA4D Eq. 3/4). V5P6 is up in about
     1 ms, 5V0_USBC about 1 ms later. V3P8 ramps in 4.8 ms (33 nF on SS).
  3. LDOs on V3P8 (3V3_LO1/2, 3V3_CLK, 3V3_A -> 1V8_A) follow V3P8.
  4. FPGA core group (CHANGE 7): PWR_CORE_EN = 100 kohm / 100 nF from
     V3P8 enables the 1V1_CORE buck (ECP5 VCC) and the TLV75725P 2V5_AUX
     LDO (ECP5 VCCAUX, input V3P8). VCC and VCCAUX reach their POR trip
     points (Table 3.4: 1.00 V and 2.20 V max) while every VCCIO rail is
     still off.
  5. 3V3_D (ECP5 VCCIO 0-3 and 8): EN = PWR_IO_EN, 100 kohm to V3P8 and
     100 nF. The open-drain PG of the 1V1_CORE buck (96 % of 1.107 V =
     1.063 V, above VPORUP max 1.00 V) holds it low. After PG the RC
     delays the EN threshold (0.4-1.2 V) by 1.1-3.8 ms: VCCAUX (about
     0.6 ms tSTR after the same EN as the core) is also up. 3V3_D starts
     many ms after V5P6 and 5V0_USBC: HD3SS3220 VDD5 is stable 2 ms or
     more before VCC33 (= 3V3_D) rises (SLLSES1E tVDD5V_PG).
  6. 1V8_D (ECP5 VCCIO 6, 7) and 1V2_FX3: EN = TPS3808G33 output (3V3_A
     above 3.07 V, delay CT 1 nF = about 6 ms) pulled up to 3V3_D. Thus
     1V8_D comes after 3V3_D (and after the core), and the switch VDD rail
     (3V3_A) is up before 1V8_D (CONNECTIONS.md 3.2). The FX3 has no
     sequence rule between its domains (001-52136: independent power
     domains, core power-down mode with the I/O domains on); 1V2_FX3
     starts with 1V8_D so that PG_DIG releases RESET# after the last FX3
     rail.
  7. FX3 RESET# (PG_DIG, sheet 10): the open-drain PG outputs of the
     3V3_D and 1V2_FX3 bucks hold it low; then 100 kohm / 100 nF releases
     it about 10 ms later (FX3 001-52136 Table 23: RESET# >= 1 ms after
     the supplies are stable; PMODE straps on VIO1 = 1V8_D are valid).
  Power-down (bench_power.py pdown, DC removed at 40.1 ms, no USB, all
     chains on): when V3P8 falls below about 3.4 V, 3V3_A leaves
     regulation and the TPS3808 disables 1V8_D (VCCIO 6, 7) and 1V2_FX3
     (1V8_D then decays through its loads and the 150 ohm discharge).
     3V3_D follows V3P8 down in dropout; the TPS62A02A bucks (3V3_D,
     1V1_CORE) stop together at the V3P8 UVLO (2.3 V). VCC falls below
     VPORDN (0.77 V) at 40.85 ms; then 3V3_D = 2.18 V and 1V8_D = 1.56 V,
     at 42.5 ms still 0.63 V and 0.72 V. So at power-down there is a window
     of more than 1.6 ms with VCC below POR and VCCIO between about 2.2 V
     and 0.6 V. During it every external source on a left/right bank pin
     is at or below these rail levels: pull-ups (>= 1 kohm), the MAX2871
     MUX/LD outputs (1 kohm series, sheet 08), the GPS and RS-485 outputs
     (3V3_D, falling). The pair rule of fpga_pinmap.py keeps the safety
     outputs (bias-tee, regulator enables) off pairs with such lines. A
     sequence with VCCIO off before VCC at power-down needs a supervisor on
     V3P8 that turns 3V3_D off at about 3.4 V; not done (one fabrication
     run; the currents in the window are a few mA).
  8. V5P6_TX starts only when the FPGA sets EN_5V0_TX (after configuration,
     DC input only). The 5V0_TX and 5V0_TXMIX LDOs (and the 5V0_IQ LDOs,
     EN_5V0_IQ) follow the V5P6_TX soft start (33 nF: 4.8 ms, about
     1.2 V/ms). FPGA rule: EN_5V0_TX, EN_5V0_TXMIX and EN_5V0_IQ stay low
     when PWR_ST_DC is low, and go low within 1 ms when PWR_ST_DC falls.
  The 5V0 RF rails stay off until the FPGA drives EN_5V0_*; 100 kohm
  pull-downs keep them off before configuration (ECP5 I/Os have weak
  pull-downs during configuration, FPGA-TN-02039 p.23). The LTC5510 EN rule
  (CONNECTIONS.md 3.2) is met on the RF sheets: mixer EN = its own rail.
  LTC5510 supply ramp (5510fa p.23): <= 20 V/ms required, > 1 ms
  recommended. The ramp of the LDO alone (internal soft start, about
  0.55 ms 10-90 %) and of 2 x 47 uF X5R (about half the value at 5 V)
  is not sufficient. Each mixer has the Figure 17 network on its sheet
  (06: WBRX_MIX_VCC, 07: WBTX_MIX_VCC): 1 ohm from the rail and 220 uF
  aluminium electrolytic. The TPS7A20 current limit (0.36-0.73 A, foldback
  to 0.16 A) charges it and the LDO output capacitors: 10-90 % >= 1.2 ms
  at the maximum current limit and -20 % capacitance; 5.2 / 4.2 ms (RX / TX) typ. bench_power.py measures the
  ramp at WBRX_MIX_VCC and WBTX_MIX_VCC.
  5V0_TX (PHA-1+ only since CHANGE 6) keeps its 2 x 47 uF.

TPS2121 CONFIGURATION (SLVSEA3F, recalculated for 9-16 V DC and 5 V USB)
  CP2 = VBUS x 4.99k/(10.2k + 4.99k) = 0.3285 x VBUS: 1.46-1.81 V for
        VBUS 4.45-5.5 V, above VREF 1.10 V max: XCOMP mode, fast switchover.
  PR1 = DC x 4.99k/(15k + 4.99k) = 0.2496 x DC. Switch to USB when
        PR1 < CP2: DC below 5.86-7.24 V (VBUS 4.45-5.5 V). DC 16 V: PR1 =
        4.0 V (pin max 5.5 V operating). Without USB: PR1 > VREF (1.10 V
        max) above DC 4.4 V: IN1.
        CHANGE 2026-12-10 (review C2, 18.2k -> 15k): margin at DC 9 V and
        1.96 A (VSYS budget maximum). PWR_DCIN_P = 9 - 1.96 A x (30 mohm
        fuse + 87 mohm AO3407A) = 8.77 V (XT30 and cable drop not counted).
        CP2 at VBUS 5.5 V = 1.807 V; +1.6 % for the two 1 % resistors:
        1.836 V. Comparator offset VOFST 5/20/40 mV (SLVSEA3F 7.5).
          18.2k: PR1 = 1.887 V, -1.6 % = 1.857 V: margin 21 mV < 40 mV
                 VOFST max: the mux can select USB at DC 9 V and chatter
                 (the DC current stops, PWR_DCIN_P rises, it selects DC).
          15k:   PR1 = 2.189 V, -1.6 % = 2.154 V: margin 318 mV = 8 x VOFST.
          16.2k: PR1 = 2.065 V: margin 196 mV (15k is a JLC basic part).
        The lower switch-over level (5.86 V at VBUS 4.45 V) is above the
        V5P6_TX buck minimum (VSYS 5.8 V, DROPOUT).
  OV1 = DC x 4.99k/(76.8k + 4.99k) = 0.0610: IN1 off above 16.6/17.4/18.0 V
        (VREF 1.01/1.06/1.10 V). 16 V DC is always accepted. Between 16 and
        18 V the TPS63070 (recommended VIN max 16 V, abs max 20 V) runs
        outside its recommended range: the DC input spec stays 9-16 V.
  OV2 = VBUS x 4.99k/(24k + 4.99k) = 0.1721: IN2 off above 5.87/6.16/6.39 V.
        (23.7k of the TI example has JLC stock 2.)
  RILM 30.1k: ILM = 65.2/30.1^0.861 = 3.5 A typ (3.0-4.0 A, Table 7.5 for
        29.8k).
  SS 100 nF: 780-880 V/s (Table 9-1): inrush into about 60 uF = 50 mA.
  ST: 10 kohm to 3V3_D. High = DC (IN1) or no input, low = USB (IN2).

OTHER VALUES
  TPS63070 FB: 0.8 x (1 + 300k/49.9k) = 5.61 V (Eq. 6). L 1.5 uH IHLP-2525
    (Isat 9 A > 4.15 A input current limit). COUT 4 x 22 uF 25 V. CIN 2 x
    10 uF 50 V. VAUX 100 nF. PS/SYNC from the FPGA (sync 2.1-2.8 MHz), 100k
    to GND = forced PWM before configuration.
  TPS62933F V5P6_TX: FB 0.8 x (1 + 300k/49.9k) = 5.61 V. L 6.8 uH IHLP-2525
    (ripple (16 - 5.61) x 0.35 / (6.8 uH x 500 kHz) = 1.07 A p-p at 16 V in;
    peak 1.15 A at 616 mA, Isat far above). COUT 3 x 22 uF 25 V, CIN 2 x
    10 uF 50 V, SS 33 nF, BST 100 nF: the V3P8 circuit with the V5P6 divider.
    EN = EN_5V0_TX (100 kohm pull-down; EN pull-up 0.7 uA x 100 kohm =
    0.07 V: off).
  TPS62933F FB: 0.8 x (1 + 37.4k/10k) = 3.79 V. L 6.8 uH IHLP-2525
    (Table 10-2: 4.7-6.8 uH at 500 kHz; ripple 0.85 A at 16 V in).
    COUT 3 x 22 uF. RT open: 500 kHz. BST 100 nF.
  TPS62A02A FB (Eq. 2, R2 100k): 3V3_D 0.6 x (1 + 453/100) = 3.32 V;
    1V2_FX3 0.6 x 2 = 1.20 V; 1V1_CORE 0.6 x 1.845 = 1.107 V (ECP5 VCC
    1.045-1.155 V). L 1 uH XAL4020-102. COUT 22 uF at each buck; with
    the load decoupling the total is 10-47 uF (SLUSEG9E 8.2.2.3, Table
    8-3; see the buck code).
  TPS62933F switching frequency (review C7): 500 kHz (RT open, 450-550
    kHz). Its harmonics fall in the HF amateur bands (7.0, 14.0, 21.0,
    28.0 MHz ...). The F version has no SYNC input and no spread spectrum
    (SLUSEA4D: spread spectrum only in TPS62932/33/33P/33O). RT moves the
    frequency (200 kHz - 2.2 MHz), but with +-10 % tolerance the 14th to
    60th harmonic of any frequency below 2 MHz cannot be kept out of the
    bands, and a higher frequency raises the switching loss of the V3P8
    buck (already +45 C). Decision: keep 500 kHz. V5P6_TX switches only
    during transmit. V3P8 runs in receive: LAYOUT RULE: V3P8 buck in the
    power corner far from the HF receive input (sheet 03) and the ADC,
    hot loop (VSYS capacitor - IC - GND) under 5 mm, shielded inductor
    (IHLP), solid GND under it, no HF receive trace on the layers next to
    it; keep room around the buck for a soldered shield can (added by hand
    if a spur shows up in the receive noise floor).
  Reverse protection: AO3407A (-30 V, VGS +-20 V), gate 47k to GND,
    BZT52C12 from source to gate keeps VGS at -12 V or less (DC up to the
    24 V TVS clamp).
"""
from board import sheet, write
from blocks import FP_C, FP_C0603, FP_C0805, FP_C1206, FP_R
FP_R0805 = "Resistor_SMD:R_0805_2012Metric"

s, b = sheet("01_power")
s.paper = "A1"          # 143 parts do not fit on A2

SIMLIB = "../sim/models/power.lib"
CLKLIB = "../sim/models/clock.lib"
FP_TP = "TestPoint:TestPoint_Pad_D1.0mm"
FP_IHLP = "Inductor_SMD:L_Vishay_IHLP-2525"
FP_XAL = "Inductor_SMD:L_Coilcraft_XAL4020-XXX"
FP_SOT23_5 = "Package_TO_SOT_SMD:SOT-23-5"
FP_X2SON = "Package_SON:Texas_X2SON-4_1x1mm_P0.65mm"

# Capacitors: value -> (footprint, LCSC, MPN). Rating >= 2 x working voltage.
CAP = {
    "100nF/50V": (FP_C, "C307331", "CL05B104KB54PNC"),
    "10nF/50V": (FP_C, "C15195", "CL05B103KB5NNNC"),
    # 33 nF: JLC basic part in 0603 (the 0402 part is an extended part).
    "33nF/50V": (FP_C0603, "C21117", "CL10B333KB8NNNC"),
    "1nF/50V": (FP_C, "C1523", "0402B102K500NT"),         # X7R 50 V, JLC basic
    "1uF/50V": (FP_C0603, "C15849", "CL10A105KB8NNNC"),
    "4.7uF/16V": (FP_C0603, "C19666", "CL10A475KO8NNNC"),
    "10uF/25V": (FP_C0805, "C15850", "CL21A106KAYNNNE"),
    "10uF/50V": (FP_C1206, "C13585", "CL31A106KBHNNNE"),
    "22uF/25V": (FP_C0805, "C45783", "CL21A226MAQNNNE"),     # X5R 25 V, JLC basic
    "47uF/10V": (FP_C1206, "C96123", "CL31A476MPHNNNE"),
}
# Resistors 0402 1 % (UNI-ROYAL 0402WGF), codes checked on JLC 2026-12-10.
RES = {
    "47k": "C25792", "15k": "C25756", "4.99k": "C25903", "76.8k": "C26987",
    "10.2k": "C11660", "24k": "C25769", "30.1k": "C29402", "10k": "C25744",
    "390k": "C25782", "100k": "C25741", "300k": "C25774", "49.9k": "C25897",
    "118k": "C25748", "51.1k": "C25904", "37.4k": "C25888", "453k": "C27009",
    "84.5k": "C26988", "33k": "C25779", "1k": "C11702",
}
RMPN = {"47k": "4702", "15k": "1502", "4.99k": "4991", "76.8k": "7682", "10.2k": "1022",
        "24k": "2402", "30.1k": "3012", "10k": "1002", "390k": "3903", "100k": "1003",
        "300k": "3003", "49.9k": "4992", "118k": "1183", "51.1k": "5112", "37.4k": "3742",
        "453k": "4533", "84.5k": "8452", "33k": "3302", "1k": "1001"}


def C(value, n1, n2="GND", dnp=False):
    fp, lcsc, mpn = CAP[value]
    return b.two("C", value.split("/")[0], n1, n2, fp=fp,
                 fields={"LCSC": lcsc, "MPN": mpn}, dnp=dnp)


def R(value, n1, n2):
    return b.two("R", value, n1, n2, fp=FP_R,
                 fields={"LCSC": RES[value], "MPN": f"0402WGF{RMPN[value]}TCE"})


def L(value, n1, n2, fp, lcsc, mpn):
    return b.two("L", value, n1, n2, fp=fp, fields={"LCSC": lcsc, "MPN": mpn})


def flag(net):
    """PWR_FLAG on a net that only passive parts drive (inductor, FET)."""
    x, y = b._next(10.16, 10.16)
    s.power("PWR_FLAG", x, y)
    s.glabel(net, x, y)


def tp(net):
    b.ic("Connector:TestPoint", "TP", {"1": net}, prefix="TP", fp=FP_TP, sim=False)


def sim(name, pins, params=None):
    f = {"Sim.Device": "SUBCKT", "Sim.Library": SIMLIB, "Sim.Name": name, "Sim.Pins": pins}
    if params:
        f["Sim.Params"] = params
    return f


# ====================================================================== DC input
# XT30PW-M: pad 2 is "+" and pad 1 is "-" in the KiCad footprint silkscreen.
# CHECK the polarity marks on the JLC 3D preview before the order. A swapped
# connector is safe (reverse protection), but the input does not work.
b.ic("Connector_Generic:Conn_01x02", "XT30PW-M", {"1": "GND", "2": "PWR_DCIN_RAW"},
     prefix="J", fp="Connector_AMASS:AMASS_XT30PW-M_1x02_P2.50mm_Horizontal",
     # Simulation: 10 Mohm across the pins gives the unconnected input a DC
     # path (benches without a supply on PWR_DCIN_RAW).
     fields={"LCSC": "C431092", "MPN": "XT30PW-M30.G.Y",
             "Sim.Device": "R", "Sim.Params": "r=10meg"})
b.two("F", "3A", "PWR_DCIN_RAW", "PWR_DCIN_F", lib_id="Device:Fuse",
      fp="Fuse:Fuse_1206_3216Metric",
      fields={"LCSC": "C14165", "MPN": "0466003.NRHF",
              "Sim.Device": "R", "Sim.Params": "r=0.03"})
# Reverse-polarity P-FET: drain at the input, source at the protected side.
b.ic("Transistor_FET:AO3401A", "AO3407A",
     {"1": "PWR_FET_G", "2": "PWR_DCIN_P", "3": "PWR_DCIN_F"},
     prefix="Q", fp="Package_TO_SOT_SMD:SOT-23",
     fields={"LCSC": "C15155", "MPN": "AO3407A", **sim("AO3407A", "1=G 2=S 3=D")})
R("47k", "PWR_FET_G", "GND")
b.two("D", "BZT52C12", "PWR_DCIN_P", "PWR_FET_G", lib_id="Device:D_Zener",
      fp="Diode_SMD:D_SOD-123",
      fields={"LCSC": "C173429", "MPN": "BZT52C12", **sim("BZT52C12", "1=K 2=A")})
# TVS1800: TPS2121 abs max 24 V; the TVS clamp is 23.4 V max at 24 A
# (SLVSED4A), TI hot-plug test with TVS1800: 19.3 V (SLVSEA3F 10.7).
# Review C13: the margin is 0.6 V at the full 24 A rating; the clamp
# voltage counts at the TVS pins, so the trace inductance between the TVS
# and TPS2121 IN1 adds to it. LAYOUT RULE: TVS1800 and the 10 uF next to
# the TPS2121 IN1 pins (< 5 mm), GND via at the TVS pad, the fuse and the
# P-FET before it. The hot-plug ring of a 9-16 V supply (TI test: 19.3 V
# peak) stays well below the clamp current of 24 A.
b.ic("xqsdr:TVS1800DRV", "TVS1800DRVR",
     {"4": "PWR_DCIN_P", "5": "PWR_DCIN_P", "6": "PWR_DCIN_P",
      "1": "GND", "2": "GND", "3": "GND", "7": "GND"},
     prefix="D", fp="xqsdr:Texas_DRV0006A_WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm_TI",
     fields={"LCSC": "C2649846", "MPN": "TVS1800DRVR"}, sim=False)
C("10uF/50V", "PWR_DCIN_P")
C("100nF/50V", "PWR_DCIN_P")
flag("PWR_DCIN_P")
flag("GND")

# ====================================================================== TPS2121
b.ic("xqsdr:TPS2121", "TPS2121RUXR",
     {"7": "PWR_DCIN_P", "2": "VBUS", "1": "VSYS", "8": "VSYS",
      "6": "PWR_PR1", "3": "PWR_CP2", "5": "PWR_OV1", "4": "PWR_OV2",
      "9": "PWR_ST_DC", "10": "PWR_ILIM", "11": "PWR_SS", "12": "GND"},
     fp="Package_DFN_QFN:Texas_VQFN-HR-12_2x2.5mm_P0.5mm",
     fields={"LCSC": "C485916", "MPN": "TPS2121RUXR",
             **sim("TPS2121", "7=IN1 2=IN2 1=OUT 6=PR1 3=CP2 5=OV1 4=OV2 9=ST 12=GND")})
R("15k", "PWR_DCIN_P", "PWR_PR1")
R("4.99k", "PWR_PR1", "GND")
R("76.8k", "PWR_DCIN_P", "PWR_OV1")
R("4.99k", "PWR_OV1", "GND")
R("10.2k", "VBUS", "PWR_CP2")
R("4.99k", "PWR_CP2", "GND")
R("24k", "VBUS", "PWR_OV2")
R("4.99k", "PWR_OV2", "GND")
R("30.1k", "PWR_ILIM", "GND")
C("100nF/50V", "PWR_SS")
R("10k", "PWR_ST_DC", "3V3_D")
C("1uF/50V", "VBUS")                      # IN2 (USB-C total on VBUS <= 10 uF)
C("10uF/50V", "VSYS")
C("100nF/50V", "VSYS")
tp("VSYS")

# ====================================================================== TPS63070 -> V5P6
b.ic("xqsdr:TPS63070", "TPS63070RNMR",
     {"12": "VSYS", "13": "VSYS", "14": "PWR_BB_EN", "1": "PWR_SYNC_V5P6",
      "15": "GND", "3": "PWR_BB_VAUX", "11": "PWR_BB_L1", "9": "PWR_BB_L2",
      "7": "V5P6", "8": "V5P6", "5": "PWR_BB_FB", "6": "GND", "2": "PG_V5P6",
      "4": "GND", "10": "GND"},
     fp="xqsdr:Texas_RNM0015A_VQFN-HR-15_2.5x3mm_P0.5mm",
     fields={"LCSC": "C109322", "MPN": "TPS63070RNMR",
             **sim("TPS63070", "12=VIN 14=EN 5=FB 7=OUT 2=PG 4=GND")})
R("390k", "VSYS", "PWR_BB_EN")
R("100k", "PWR_BB_EN", "GND")
R("100k", "PWR_SYNC_V5P6", "GND")
C("100nF/50V", "PWR_BB_VAUX")
L("1.5uH", "PWR_BB_L1", "PWR_BB_L2", FP_IHLP, "C845020", "IHLP2525CZER1R5M01")
R("300k", "V5P6", "PWR_BB_FB")
R("49.9k", "PWR_BB_FB", "GND")
R("100k", "PG_V5P6", "3V3_D")
for _ in range(2):
    C("10uF/50V", "VSYS")
C("100nF/50V", "VSYS")
for _ in range(4):
    C("22uF/25V", "V5P6")
C("100nF/50V", "V5P6")
tp("V5P6")

# ====================================================================== TPS62933F -> V3P8
b.ic("Regulator_Switching:TPS62933F", "TPS62933FDRLR",
     {"1": "NC", "2": "PWR_V3P8_EN", "3": "VSYS", "4": "GND", "5": "PWR_V3P8_SW",
      "6": "PWR_V3P8_BST", "7": "PWR_V3P8_SS", "8": "PWR_V3P8_FB"},
     fp="Package_TO_SOT_SMD:SOT-583-8",
     fields={"LCSC": "C5219272", "MPN": "TPS62933FDRLR",
             **sim("TPS62933", "3=VIN 2=EN 7=SS 5=SW 8=FB 4=GND 6=BST")})
R("118k", "VSYS", "PWR_V3P8_EN")
R("51.1k", "PWR_V3P8_EN", "GND")
C("100nF/50V", "PWR_V3P8_BST", "PWR_V3P8_SW")
C("33nF/50V", "PWR_V3P8_SS")
L("6.8uH", "PWR_V3P8_SW", "V3P8", FP_IHLP, "C506575", "IHLP2525CZER6R8M01")
R("37.4k", "V3P8", "PWR_V3P8_FB")
R("10k", "PWR_V3P8_FB", "GND")
b.two("C", "22pF", "V3P8", "PWR_V3P8_FB", fp=FP_C, dnp=True)   # CFF option (10.2.2.10)
for _ in range(2):
    C("10uF/50V", "VSYS")
C("100nF/50V", "VSYS")
for _ in range(3):
    C("22uF/25V", "V3P8")
flag("V3P8")
tp("V3P8")

# ====================================================================== TPS62A02A bucks
def buck(rail, en, r1, l_sw, pg, ncout):
    """BRINGUP.md M8: the buck output node (inductor, output capacitor,
    feedback divider, test point) is PWR_<name>_BK; a 0 ohm link in 0805
    connects it to the load rail. Remove the link to isolate a shorted BGA
    rail (ECP5, FX3) and to power the buck alone. The feedback is taken
    on the regulator side: the drop of the link (about 10 mohm x 1 A) is
    not corrected, 1 % of 1.1 V at most. 0805 0 ohm jumper: 2 A rated
    (UNI-ROYAL 0805W8J0000T5E class; the largest rail current is 1V1_CORE
    1 A max, 3V3_D 0.93 A with 3V3_EXP)."""
    fb = l_sw[:-3] + "_FB"                    # PWR_3V3D_SW -> PWR_3V3D_FB
    node = l_sw[:-3] + "_BK"                  # PWR_3V3D_SW -> PWR_3V3D_BK
    b.ic("Regulator_Switching:TPS62A02ADRL", "TPS62A02ADRLR",
         {"3": "V3P8", "2": l_sw, "1": "GND", "4": en, "5": fb, "6": pg},
         fp="Package_TO_SOT_SMD:SOT-563",
         fields={"LCSC": "C5820994", "MPN": "TPS62A02ADRLR",
                 **sim("TPS62A02", "3=VIN 2=SW 1=GND 4=EN 5=FB 6=PG")})
    L("1uH", l_sw, node, FP_XAL, "C4555951", "XAL4020-102MEC")
    R(r1, node, fb)
    R("100k", fb, "GND")
    C("10uF/25V", "V3P8")
    for _ in range(ncout):
        C("22uF/25V", node)
    flag(node)
    tp(node)
    b.two("R", "0", node, rail, fp=FP_R0805)
    flag(rail)
    tp(rail)


# Sequencing steps 4-6 (CHANGE 7): core first, VCCIO after the core PG.
# 3V3_D: EN = PWR_IO_EN (100k to V3P8 / 100 nF), held low by the 1V1_CORE PG.
R("100k", "V3P8", "PWR_IO_EN")
C("100nF/50V", "PWR_IO_EN")
# Bulk capacitance (review B7): TPS62A02A COUT 10-47 uF (SLUSEG9E 8.2.2.3,
# Table 8-3: 22 uF or 2 x 22 uF below 1.2 V, 10/22/2 x 22 uF from 1.8 V).
# The loads add their own decoupling on the same rail, so each buck has
# one 22 uF here:
#   3V3_D:    22 + FPGA bulk 10 + 4.7 + 3 x 1 (sheet 09) + LDO inputs and
#             HD3SS3220 2 x 1 + about 2.5 uF of 100 nF: 43.8 uF nominal, about
#             32 uF effective at 3.3 V (X5R DC bias, about -30 %).
#   1V1_CORE: 22 + 2 x 10 + 6 x 100 nF (sheet 09) = 42.6 uF nominal.
#   1V2_FX3:  22 + 22 + 0.7 (sheet 10) = 44.7 uF nominal; the U3TX/U3RX
#             22 uF sit behind ferrite beads (FX3 requirement).
buck("3V3_D", "PWR_IO_EN", "453k", "PWR_3V3D_SW", "PG_DIG", 1)
buck("1V2_FX3", "PG_3V3_A", "100k", "PWR_1V2_SW", "PG_DIG", 1)
buck("1V1_CORE", "PWR_CORE_EN", "84.5k", "PWR_1V1_SW", "PWR_IO_EN", 1)
# Core enable: 100k / 100 nF from V3P8 (V3P8 x (1 - exp(-t/10 ms)):
# TPS62A02A VEN(R) 1.2 V max after 3.8 ms, TLV757P VHI 1.0 V max after
# 3.1 ms). The FX3 sheet has the PG_DIG pull-up and RC.
R("100k", "V3P8", "PWR_CORE_EN")
C("100nF/50V", "PWR_CORE_EN")

# ====================================================================== LDOs
def ldo_tps7a20(rail, vin, en, vout, pkg, cin, couts):
    if pkg == "DQN":
        pins = {"4": vin, "3": en, "1": rail, "2": "GND", "5": "GND"}
        lib, fp = "Regulator_Linear:TPS7A20xxxDQN", FP_X2SON
        sp = "4=IN 3=EN 1=OUT 2=GND"
    else:
        pins = {"1": vin, "3": en, "5": rail, "2": "GND", "4": "NC"}
        lib, fp = "Regulator_Linear:TPS7A20xxxDBV", FP_SOT23_5
        sp = "1=IN 3=EN 5=OUT 2=GND"
    code, mpn = {("DQN", "5.0"): ("C2866499", "TPS7A2050PDQNR"),
                 ("DBV", "3.3"): ("C2862740", "TPS7A2033PDBVR"),
                 ("DBV", "1.8"): ("C963430", "TPS7A2018PDBVR")}[(pkg, vout)]
    b.ic(lib, mpn, pins, fp=fp,
         fields={"LCSC": code, "MPN": mpn, **sim("TPS7A20", sp, f"VOUT={vout} BODY=1")})
    C(cin, vin)
    for c in couts:
        C(c, rail)
    tp(rail)


def ldo_lt3045(rail, vin, en, couts):
    """LT3045EMSE 500 mA ultralow-noise LDO, VOUT = 100 uA x RSET (CHANGE 9).
    Pins (MSE12, data sheet Rev. B p.12): 1-3 IN, 4 EN/UV, 5 PG, 6 ILIM,
    7 PGFB, 8 SET, 9 GND, 10 OUTS, 11-12 OUT, 13 EP = GND.
      RSET 49.9 kohm: VOUT = 4.99 V (4.84-5.14 V with ISET +-2 %, RSET
        1 %, VOS +-2 mV).
      CSET 100 nF: tau = 5 ms, 10-90 % in 11 ms, start slope 1 V/ms (the
        LTC5510 needs <= 20 V/ms and > 1 ms); the cap filters the SET
        resistor and reference noise above 32 Hz.
      RILIM 300 ohm: current limit 150 mA.kohm / 300 ohm = 450-550 mA (the
        load is 275 mA max; it also limits the inrush into 94 uF + the
        220 uF mixer network).
      PGFB to IN: no power good, no fast start-up (Pin Functions). PG open.
      OUTS to OUT at the pin (Kelvin at layout: to the output capacitors).
      CIN 4.7 uF (data sheet: 4.7 uF generally sufficient); COUT >= 10 uF
        ceramic, ESR < 20 mohm, ESL < 2 nH: 2 x 47 uF X5R."""
    set_ = f"PWR_{rail}_SET"
    ilim = f"PWR_{rail}_ILIM"
    b.ic("Regulator_Linear:LT3045xMSE", "LT3045EMSE#TRPBF",
         {"1": vin, "2": vin, "3": vin, "4": en, "5": "NC", "6": ilim, "7": vin,
          "8": set_, "9": "GND", "10": rail, "11": rail, "12": rail, "13": "GND"},
         fp="Package_SO:MSOP-12-1EP_3x4.039mm_P0.65mm_EP1.651x2.845mm_ThermalVias",
         fields={"LCSC": "C666577", "MPN": "LT3045EMSE#TRPBF",
                 **sim("LT3045", "1=IN 4=EN 12=OUT 9=GND 8=SET", "ICL=0.5")})
    R("49.9k", set_, "GND")
    C("100nF/50V", set_)
    b.two("R", "300", ilim, "GND", fp=FP_R)
    C("4.7uF/16V", vin)
    for c in couts:
        C(c, rail)
    tp(rail)


def ldo_lp5907(rail, vin, en, vout):
    code = {"3.3": "C80670", "2.5": "C165132"}[vout]
    b.ic(f"Regulator_Linear:LP5907MFX-{vout}", f"LP5907MFX-{vout}/NOPB",
         {"1": vin, "2": "GND", "3": en, "4": "NC", "5": rail}, fp=FP_SOT23_5,
         fields={"LCSC": code, "MPN": f"LP5907MFX-{vout}/NOPB",
                 "Sim.Device": "SUBCKT", "Sim.Library": CLKLIB, "Sim.Name": "LP5907",
                 "Sim.Params": f"VOUT={vout} BODY=1", "Sim.Pins": "1=IN 2=GND 3=EN 5=OUT"})
    C("1uF/50V", vin)
    C("1uF/50V", rail)
    tp(rail)


# RF 5.0 V rails, EN from the FPGA (main/nets/01_power.json).
# 5V0_TX gets its input from V5P6_TX (CHANGE 5), the receive rails from V5P6.
# 5V0_IF: LT3045 (CHANGE 9), the others TPS7A2050.
for rail, couts in (("5V0_LNA", ["4.7uF/16V"]), ("5V0_IF", ["47uF/10V", "47uF/10V"]),
                    ("5V0_HF", ["4.7uF/16V"]), ("5V0_TX", ["47uF/10V", "47uF/10V"])):
    en = "EN_" + rail
    vin = "V5P6_TX" if rail == "5V0_TX" else "V5P6"
    if rail == "5V0_IF":
        ldo_lt3045(rail, vin, en, couts)
    else:
        ldo_tps7a20(rail, vin, en, "5.0", "DQN", "1uF/50V", couts)
    R("100k", en, "GND")
# HD3SS3220 VDD5: always on.
ldo_tps7a20("5V0_USBC", "V5P6", "V5P6", "5.0", "DQN", "1uF/50V", ["4.7uF/16V"])

# 3.3 V analog rails from V3P8, always on (MAX2871 CE turns a LO off).
ldo_tps7a20("3V3_LO1", "V3P8", "V3P8", "3.3", "DBV", "1uF/50V", ["4.7uF/16V"])
ldo_tps7a20("3V3_LO2", "V3P8", "V3P8", "3.3", "DBV", "1uF/50V", ["4.7uF/16V"])
ldo_lp5907("3V3_CLK", "V3P8", "V3P8", "3.3")
ldo_lp5907("3V3_A", "V3P8", "V3P8", "3.3")
ldo_tps7a20("1V8_A", "3V3_A", "3V3_A", "1.8", "DBV", "1uF/50V", ["4.7uF/16V"])

# 3V3_A supervisor: 1V8_D starts only after the switch VDD rail is up.
b.ic("Power_Supervisor:TPS3808DBV", "TPS3808G33DBVR",
     {"6": "3V3_D", "5": "3V3_A", "1": "PG_3V3_A", "4": "PWR_SV_CT", "3": "NC", "2": "GND"},
     fp="Package_TO_SOT_SMD:SOT-23-6",
     fields={"LCSC": "C43698", "MPN": "TPS3808G33DBVR",
             **sim("TPS3808", "6=VDD 5=SENSE 1=RESET 4=CT 2=GND")})
C("1nF/50V", "PWR_SV_CT")                 # tD about 1 nF / 175 nA x 1.23 V = 7 ms
C("100nF/50V", "3V3_D")
R("100k", "PG_3V3_A", "3V3_D")

# Digital LDO from 3V3_D.
ldo_tps7a20("1V8_D", "3V3_D", "PG_3V3_A", "1.8", "DBV", "1uF/50V", ["4.7uF/16V"])
# 2V5_AUX (ECP5 VCCAUX, CHANGE 7): TLV75725PDBVR from V3P8, EN = core
# enable. SBVS322: VIN 1.45-5.5 V, dropout 650 mV max at 1 A (60 mA here:
# about 40 mV; V3P8 min 3.68 V), COUT 1-200 uF, tSTR 550 us typ. DBV
# pinout as TPS7A20 DBV (1 IN, 2 GND, 3 EN, 4 NC, 5 OUT). Load 60 mA max:
# (3.79 - 2.5) x 0.06 = 77 mW.
b.ic("Regulator_Linear:TLV75725PDBV", "TLV75725PDBVR",
     {"1": "V3P8", "2": "GND", "3": "PWR_CORE_EN", "4": "NC", "5": "2V5_AUX"},
     fp=FP_SOT23_5,
     fields={"LCSC": "C2872563", "MPN": "TLV75725PDBVR",
             **sim("TLV757P", "1=IN 3=EN 5=OUT 2=GND", "VOUT=2.5")})
C("1uF/50V", "V3P8")
C("1uF/50V", "2V5_AUX")
tp("2V5_AUX")

# ====================================================================== TPS62933F -> V5P6_TX
# CHANGE 5: transmit rails (5V0_TX and 5V0_TXMIX here, 5V0_IQ and 5V0_IQ2
# on sheet 07).
# Placed last so that the references of the other parts do not change.
b.ic("Regulator_Switching:TPS62933F", "TPS62933FDRLR",
     {"1": "NC", "2": "EN_5V0_TX", "3": "VSYS", "4": "GND", "5": "PWR_V5P6TX_SW",
      "6": "PWR_V5P6TX_BST", "7": "PWR_V5P6TX_SS", "8": "PWR_V5P6TX_FB"},
     fp="Package_TO_SOT_SMD:SOT-583-8",
     fields={"LCSC": "C5219272", "MPN": "TPS62933FDRLR",
             **sim("TPS62933", "3=VIN 2=EN 7=SS 5=SW 8=FB 4=GND 6=BST")})
C("100nF/50V", "PWR_V5P6TX_BST", "PWR_V5P6TX_SW")
C("33nF/50V", "PWR_V5P6TX_SS")
L("6.8uH", "PWR_V5P6TX_SW", "V5P6_TX", FP_IHLP, "C506575", "IHLP2525CZER6R8M01")
R("300k", "V5P6_TX", "PWR_V5P6TX_FB")
R("49.9k", "PWR_V5P6TX_FB", "GND")
for _ in range(2):
    C("10uF/50V", "VSYS")
C("100nF/50V", "VSYS")
for _ in range(3):
    C("22uF/25V", "V5P6_TX")
flag("V5P6_TX")
tp("V5P6_TX")

# CHANGE 6: LTC5510 TX mixer LDO (5V0_TXMIX), input V5P6_TX. 113 mA max
# (5510fa p.5): 38 % of 300 mA. 2 x 47 uF: LTC5510 supply ramp <= 20 V/ms
# (5510fa p.22, see SEQUENCING). Placed last so that the references of the
# other parts do not change.
ldo_tps7a20("5V0_TXMIX", "V5P6_TX", "EN_5V0_TXMIX", "5.0", "DQN", "1uF/50V",
            ["47uF/10V", "47uF/10V"])
R("100k", "EN_5V0_TXMIX", "GND")

# CHANGE 8 (review B5): reverse-current bypass at the LDOs with a large
# output capacitance. 1N5819WS (JLC basic C191023, Guangdong Hottech):
# 1 A, IFSM 25 A, VF 0.27 V at 10 mA / 0.45 V at 1 A typ. Cathode at IN,
# anode at OUT. In normal operation it is reverse biased by the LDO drop
# (0.6 V): leakage microamperes. TPS7A20 SBVS338H 6.3.7 (15 mA max reverse).
# 5V0_IF is an LT3045 since CHANGE 9 (no body diode); its diode stays.
# 3V3_LO1/2 and 5V0_USBC: found by bench_power.py pdown (not in the review
# list): V3P8 (1.5 A of loads on 100 uF) falls faster than the LO rails
# (14.7 uF each): 77 mA reverse in each TPS7A2033 without the diode;
# 5V0_USBC 6 mA, VOUT - VIN 0.70 V. 1V8_CLK (LP5907 from 3V3_CLK): 1 mA,
# 0.66 V: diode on sheet 02. 3V3_CLK, 3V3_A and the TPS7A2018 rails show
# no reverse current.
for rail, vin in (("5V0_IF", "V5P6"), ("5V0_TX", "V5P6_TX"), ("5V0_TXMIX", "V5P6_TX"),
                  ("3V3_LO1", "V3P8"), ("3V3_LO2", "V3P8"), ("5V0_USBC", "V5P6")):
    b.two("D", "1N5819WS", vin, rail, fp="Diode_SMD:D_SOD-323",
          fields={"LCSC": "C191023", "MPN": "1N5819WS",
                  **sim("D1N5819WS", "1=K 2=A")})

# ---------------------------------------------------------------------- bring-up aids
# BRINGUP.md M1: digital-off jumper. A jumper cap on J (2-pin header,
# fitted by hand) shorts PWR_CORE_EN to GND: 1V1_CORE and 2V5_AUX stay
# off, so the 1V1_CORE PG holds 3V3_D off, and the TPS3808 (VDD 3V3_D)
# holds 1V8_D and 1V2_FX3 off: the analog rails (V5P6, V3P8, 3V3_A,
# 3V3_CLK, 3V3_LO, 1V8_A) can be brought up alone. 100 kohm from V3P8:
# 38 uA in the jumper.
b.ic("Connector_Generic:Conn_01x02", "DIG_OFF", {"1": "PWR_CORE_EN", "2": "GND"},
     prefix="J", fp="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", sim=False)
# BRINGUP.md M4, M5: test points.
for n in ("PWR_CORE_EN", "PG_DIG", "PG_3V3_A", "PG_V5P6", "PWR_ST_DC", "EN_5V0_TX",
          "PWR_IO_EN", "GND", "GND"):
    tp(n)
# BRINGUP.md M7: power LED driven by the hardware (V3P8 present = the
# board has input power and the V3P8 buck runs), red KT-0603R (the LED of
# sheet 09), (3.79 - 2.0) V / 1 kohm = 1.8 mA.
R("1k", "V3P8", "PWR_LED_A")
b.two("D", "red", "GND", "PWR_LED_A", lib_id="Device:LED", fp="LED_SMD:LED_0603_1608Metric",
      fields={"LCSC": "C2286", "MPN": "KT-0603R"})

write(s)

# FPGA nets (GENERATORS.md "Nets to the FPGA"). Bank plan: CONNECTIONS.md
# section 3 (bank 0: TPS2121 status; bank 1: power-good and enables).
NETS = [
    {"net": "PWR_ST_DC", "dir": "in", "bank_v": 3.3, "clock": False, "group": "pwr_src",
     "note": "TPS2121 ST, open drain, 10 kohm to 3V3_D: high = DC input, low = USB"},
    {"net": "PG_V5P6", "dir": "in", "bank_v": 3.3, "clock": False, "group": "power",
     "note": "TPS63070 PG, open drain, 100 kohm to 3V3_D: high = V5P6 good"},
    {"net": "PG_3V3_A", "dir": "in", "bank_v": 3.3, "clock": False, "group": "power",
     "note": "TPS3808G33 RESET, open drain, 100 kohm to 3V3_D: high = 3V3_A above 3.07 V"},
    {"net": "PWR_SYNC_V5P6", "dir": "out", "bank_v": 3.3, "clock": False, "group": "power",
     "note": "TPS63070 PS/SYNC: low = forced PWM (100 kohm pull-down); "
             "clock 2.1-2.8 MHz = synchronised switching"},
] + [{"net": f"EN_{r}", "dir": "out", "bank_v": 3.3, "clock": False, "group": "power",
      "note": (f"LT3045 EN/UV for {r}, 100 kohm pull-down, high = on (1.32 V max rising)"
               if r == "5V0_IF" else
               f"TPS7A2050 EN for {r}, 100 kohm pull-down, high = on (VEN(HI) 0.9 V)")
              + (" ; also turns the LTC5510 on (mixer EN = rail)" if r in ("5V0_IF", "5V0_TXMIX") else "")
              + (" ; also EN of the TPS62933F V5P6_TX buck (all transmit rails). "
                 "DC input only: keep low when PWR_ST_DC is low" if r == "5V0_TX" else "")
              + (" ; input V5P6_TX (on only with EN_5V0_TX). "
                 "DC input only: keep low when PWR_ST_DC is low" if r == "5V0_TXMIX" else "")}
     for r in ("5V0_LNA", "5V0_IF", "5V0_HF", "5V0_TX", "5V0_TXMIX")]
import json, os  # noqa: E402
from board import HERE  # noqa: E402
open(os.path.join(HERE, "nets", "01_power.json"), "w").write(
    json.dumps({"nets": NETS}, indent=1) + "\n")
print("01_power:", len(b.parts), "parts,", len(NETS), "FPGA nets")
