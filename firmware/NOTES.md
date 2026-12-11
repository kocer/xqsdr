# Firmware and gateware rules from the hardware

These rules come from the main board design and its review (2026-12-10).
The hardware does not enforce them. The FPGA gateware and the FX3 / host
software must obey them. Each rule gives its source.

## 1. AD9251 ADC (sheet 04, AD9251 data sheet Rev. B)

The ADC clock input gets 160 MHz (LMK00105 bank A). The board uses port A
only, with channel A and channel B interleaved, 1.8 V CMOS (DRVDD = 1V8_D).

Register traps (Table 16, "Transfer Register Map", page 30):

1. Registers 0x08 to 0x18 are shadow registers. A write to them has no
   effect until you write 0x01 to register 0xFF (transfer). Write 0xFF =
   0x01 after each group of writes to 0x08-0x18.
2. Register 0x05 (channel index) selects the channel that gets the next
   write to a local register: 0x01 = channel A, 0x02 = channel B, 0x03 =
   both (default). Set 0x05 before each local write. Set it back to 0x03
   for global writes.
3. Clock divider: write 0x0B = 0x01 (divide by 2) first, then 0xFF = 0x01.
   Until this write the ADC runs at 160 MSPS, which is above the 80 MSPS
   rating of the AD9251-80 (the input clock limit is 625 MHz, so the part
   is not damaged, but the data is not valid).
4. Register 0x14 (output mode), with 0x05 = 0x03:
   - bits 7:6 = 10: 1.8 V CMOS. The default 00 is 3.3 V CMOS, which is
     not correct for DRVDD = 1.8 V.
   - bit 5 = 1: output mux enable (interleaved). Channel A and channel B
     data are on the port A pins, clocked by DCOA (Figure 3).
   - bits 1:0: data format (00 offset binary, 01 twos complement). Use the
     format that the gateware expects.
   Then write 0xFF = 0x01.
5. Port B (D0B-D13B, ORB, DCOB) is not connected on the board. Turn its
   outputs off: 0x05 = 0x02, 0x14 bit 4 = 1 (output disable, local), 0xFF
   = 0x01. This removes switching current. Then make sure with a test
   pattern (register 0x0D) that the channel B data is still on port A in
   interleaved mode. If it is not, keep the port B outputs on.
6. After the SPI writes, align the DCO and data capture in the FPGA (DDR
   on DCOA, 80 MHz). Registers 0x16 and 0x17 (output phase and delay) can
   move DCO if the fixed FPGA input delay is not sufficient.

CSB has a 10 kohm pull-up to 1V8_D. The SPI is 3-wire (SDIO), SCLK period
40 ns or more.

## 2. Transmit power rules (sheet 01, sheet 07, sheet 11)

1. Transmit only with the DC input. PWR_ST_DC (bank 0) high = DC input
   present. Keep EN_5V0_TX, EN_5V0_IQ and EN_5V0_TXMIX low when PWR_ST_DC
   is low. USB power alone cannot supply the transmit rails.
2. When PWR_ST_DC goes low (DC input removed), set EN_5V0_TX, EN_5V0_IQ
   and EN_5V0_TXMIX low within 1 ms.
3. Set the bias-tee off (WBRX_BT_EN low) during each wideband transmit
   (DECISIONS.md section 5). Set it on again only after the transmit ends.
4. Apply RF drive (DAC output, mixer or modulator) not earlier than 10 ms
   after PA_PTT_N goes active. The relays on the main board (G6K, sheets
   03-05) and on the PA board (band relays 4 ms, bias delay 5.8 ms, PA
   sheets 04 and 05) need this time to settle. Remove the RF drive before
   PA_PTT_N goes inactive.
5. Do the IQ calibration (sideband and LO leakage, ADL5375 path) before
   each transmission, with the TX -> RX loop-back (3.9). The uncalibrated
   suppression is about 35-40 dBc; the target after calibration is 45 dBc
   (sideband) and 50 dBc (LO), calc/wb_filters.py tx_iq. The I path has
   relay K502 and the sheet 05 route, the Q path does not: equalise the
   I/Q frequency response in the gateware (TIMING.md G10).
6. End of transmit: set EN_5V0_TXMIX and EN_5V0_IQ low first and
   EN_5V0_TX (the V5P6_TX converter) at least 1 ms later; at the start,
   EN_5V0_TX first. If V5P6_TX stops while the other transmit LDOs are
   on, the 314 uF of the TX mixer supply feed the IQ loads backwards
   through the TXMIX LDO bypass diode (VOUT - VIN about 0.4 V, above the
   0.3 V absolute maximum; bench_power.py txoff, sheet 01 CHANGE 8).

## 3. Frequency plan (calc/lo_loop.py, calc/wb_filters.py, DECISIONS.md 14)

The host planner `software/tuning/xqsdr_tuning.py` (and its C++ port
`software/soapy-xqsdr/src/TuningPlan.cpp`) implements these rules;
`software/tuning/test_tuning.py` checks them.

1. MAX2871 reference 160 MHz. Select the R divider for each frequency in
   the range 2 to 5 (fPFD 80 to 32 MHz) so that the IF is in its window.
   With R = 2 only, some GNSS frequencies have no valid IF. Keep N <= 150
   (review round 3 m8): N = 187.5 (R = 5, VCO 6 GHz) gives only 37 deg of
   phase margin with the loop filter of sheet 08; N <= 150 keeps >= 40
   deg (calc/lo_loop.py N_LOOP_MAX). R = 5 stays for VCO <= 4.8 GHz: the
   TX IQ plan needs its 16 MHz LO grid for large baseband offsets. Coverage
   of every band stays 100 %. Prefer the lowest R that gives a valid plan.
2. IF window (centre frequency of the channel): 50-70 MHz (IF 60 path)
   for 135-148 MHz, 430-440 MHz, 1559-1606 MHz (SAW arm) and
   2300-2483.5 MHz. IF 140 path (WBRX_IF_SEL low): 130-150 MHz for
   1240-1300 and 1670-1710 MHz, 140-150 MHz for 1525-1635 MHz (image
   rejection 48.9 dB at IF 125 MHz). The windows are 5 MHz inside the
   45-75 / 125-155 MHz band-pass edges for a 10 MHz channel. (Before review
   round 3 this list gave 140-155 MHz: it left gaps in 1670-1710 MHz, and
   the planner used 130-155 MHz.)
3. Use the high-side LO for 135-148 MHz receive (sub-band RF8). The 3LO-2RF
   response then moves out of the marine VHF and pager bands, and the
   image falls on the 262 MHz trap.
4. Use the high-side LO at the top of the 2300-2400 MHz TX arm for the
   QO-100 uplink (2400.0-2400.5 MHz).
5. 144-146 MHz transmit (LTC5510): low-side LO with the IF at 59-61 MHz
   (the planner centre 60 MHz on a 1.25 MHz LO grid gives 59.4-60.6 MHz).
   Do not use IF 57.0-59.0 MHz with the low-side LO: the 3LO-2IF product
   (order 5) falls into 144-146 MHz (review round 3 m1). The high-side LO
   has no product up to order 10 in the band; its image (244-286 MHz) and
   LO (194-216 MHz) are attenuated by lc_145 and the 2 m low-pass.
6. 1525-1635 MHz: low-side LO (review round 3 m4 proposed the high side;
   the bank model gives 3.6-8.9 dB image rejection with the high side
   against 48.9-57.7 dB with the low side).
7. LNA settings (review round 3 M7): WBRX_L2_SEL high (TQL9092 on) for
   430-440 MHz and the GHz arms, low for 135-148 MHz. At 430-440 MHz:
   LNA1 + LNA2: NF 1.5 dB, ADC full scale at -48.6 dBm (weak signals,
   satellite downlink); LNA1 only (L2 low): NF 5.5 dB, -24.6 dBm (strong
   signals); select by the signal level (AGC).
8. LO output power: APWR = 3 (+2 dBm single ended, MAX2871 rev 4 p.18) on
   both outputs of both MAX2871. The LO pads are 0 ohm now (review round 3
   M6): the mixers and the ADL5375 see -7 to +2 dBm over APWR 0-3; they
   need -6 dBm minimum.
9. TX -> RX loop-back (review round 3 M5): WBRX_LOOP_SEL high connects
   the 2.2 kohm tap of RF_WB_TX_OUT (about -39 dB at 145 MHz, -33 dB at
   2.4 GHz) to the RX sub-band bank. Use it for the IQ calibration (2.5)
   and the DAC phase calibration (TIMING.md G2): RX arm of the TX
   frequency, LO1 at the TX frequency -+ IF, RX LNAs do not matter (the
   switch is after them). The TX output still drives J7001: calibrate
   into a load or at low level. Set it low for normal receive.
10. HF receive (sheet 03, review round 3 M3): use the filter bypass (no
   band relay) only for 0-40 MHz. Above 40 MHz only the 6 m filter (50-54
   MHz) is a valid path; 40-50 MHz is not a receive range (40-54 MHz would
   alias onto 26-40 MHz at 80 MSPS). The 17-10 m filter now gives >= 55 dB
   at 50-62 MHz (alias onto 18-29.7 MHz).
11. LW/MW arm (sheet 03, 2026-12-11, DECISIONS.md 16): HF_BPF code 7,
   HFRX_LF_ON high (U402 channel 2, relays K311 + K312), for 40 kHz-1.71
   MHz (JJY 40, MSF 60, DCF77 77.5 kHz, 2200 m, LW, NDB, 630 m, MW). Rules:
   - Only one of HFRX_LF_ON and HFRX_BPF_K1-K6 high at a time.
   - HFRX_PRE_ON low and EN_5V0_HF low while the arm is selected: the
     PHA-13LN+ is specified from 1 MHz only. The output relay K312 takes
     the preamp out of the path in hardware (RF_HF_PRE_OUT is shunted to
     GND); the rule saves the 162 mA and two relay coils (V5P6 budget:
     at most six coils on).
   - The PE4312 is not in this path (it is specified from 1 MHz): HF_ATT
     has no effect. Gain control is digital only. SMA full scale is about
     +12 dBm (ADC +10 dBm plus the filter loss); limiter 3 (BAV99) starts
     to compress some dB below that.
   - Below 40 kHz and at 1.71-1.8 MHz: use the filter bypass (HF_BPF 0)
     if needed; 160 m (1.8-2.0 MHz) uses K301.
   - The 1 uF DC block and the ADT1-6T+ (channel A) pass 40 kHz with
     less than 0.3 dB (typical); the guaranteed transformer loss at 40
     kHz is 2 dB (data sheet), so calibrate the level there if needed.
12. Wide RX path (sheet 06, 2026-12-11, calc/wb_wide.py): WBRX_WIDE = 1
   (register 0x004A bit 0, WBRX_WIDE_SEL high) replaces the SKY13418
   sub-band bank with one filter, 50 MHz - 4 GHz (high-pass with traps:
   >= 40 dB at 1-20 MHz, >= 25 dB at 20-30 MHz; low-pass above 4 GHz).
   Rules:
   - Default and fault state: bank path (WBRX_WIDE = 0; 100 kohm
     pull-down before configuration). Use the wide path only for
     frequencies outside the sub-band arms (software/tuning planner); in
     an arm the bank gives 40-90 dB more image rejection.
   - No image filter: the image (f - 2 IF low-side LO, f + 2 IF high-side
     LO) arrives with about the same gain (only the LNA gain slope,
     0-6 dB). Antenna signals at the IF (45-75 MHz or 125-155 MHz) feed
     through the LTC5510 (23-40 dB isolation). The software removes both
     with a dual-LO scan: two captures with LO = f - IF and LO = f + IF
     (or two IFs); a real signal stays at the same RF in both, an image
     moves by 2 IF, a feed-through moves with the LO.
   - IF and side (planner): below 100 MHz IF 140 with the high-side LO;
     from 100 MHz IF 60 with the low-side LO (100-170 MHz: the image is
     below 50 MHz, in the high-pass stop band). Fallback in integer-N grid
     gaps: other side, then the other IF.
   - LNAs: LNA1 on; LNA2 (WBRX_L2_SEL) on from 430 MHz, off below (its
     330 MHz high-pass). Above 430 MHz do not run LNA1 alone (LNA2
     bypassed) with strong signals: the wide filter has no loss, and a
     saturated PGA-103+ gives +12.9 dBm at the LTC5510 input (design limit
     +13 dBm, calc/wb_filters.py rx_wide); with LNA2 on +12.5 dBm.
   - Gain to IF_RX_AMP (calc/wb_filters.json rx_wide): 39-42 dB at
     50-300 MHz, 62 / 53 / 46 / 43 dB at 0.435 / 1 / 2.44 / 4 GHz (ADC
     clip -29 to -52 dBm at RF_WB_RX_IN), NF 1.4-4.2 dB.

## 4. Placeholder gateware

The current gateware (`gateware/top/xqsdr_top.v`) is a placeholder for
resource and timing checks. It drives every output from a pseudo-random
generator, PA_PTT_N included (`r_PA_PTT_N <= lfsr[...]`). PA_PTT_N low is
"transmit" for the PA board.

Never connect the PA board to a main board that runs the placeholder
gateware. Never connect an antenna or a load to the transmit outputs
while it runs: the relay and enable outputs also toggle at random.

## 5. Start-up order after configuration (review 2026-12-10)

The hardware keeps these outputs in a safe state with pull-ups or
pull-downs until the FPGA drives them. The gateware and the FX3 firmware
must release them in this order:

1. `CLK_BUF_OE` (bank 0, ball A7, 10 kohm pull-down) high: the first
   action after DONE. It enables all five LMK00105 outputs: CLK_ADC,
   CLK_FPGA, CLK_DAC / CLK_DACQ and the two MAX2871 references. Before
   this the FPGA has no 160 MHz clock: the logic that sets the pin must
   run without it (no PLL, no CLK_FPGA domain). Then wait for the PLL
   lock (EHXPLLL LOCK) before the ADC and DAC domains start.
   Source: sheet 02 docstring (review B1), LMK00105 SNAS579G 7.3.3.1
   (OE low = outputs Hi-Z; the OE input is synchronised to the clock,
   the outputs start at the second falling input edge).
2. `ADC_OEB` (bank 7, ball K1, 1 kohm pull-up) low after the ADC clock
   runs: the AD9251 outputs are Hi-Z until then (sheet 04, review B3).
   The SPI (section 1) works with OEB high.
3. The FX3 firmware starts the GPIF II state machine only after
   FPGA_DONE is high. `GPIF_SLCS_N` has a 1 kohm pull-up (slave FIFO not
   selected) until the FPGA drives it (sheet 10, review C9).
4. GPS: if the MAX-M10S does not answer on the UART after configuration
   (safe boot because TIMEPULSE was low at its start), pulse
   `GPS_RESET_N` low for at least 1 ms (open drain). TIMEPULSE has a
   4.7 kohm pull-up (sheet 02, review C4).
5. The I/O banks 6 and 7 (1V8_D) come up last (sheet 01 CHANGE 7): the
   FX3 RESET# is released about 10 ms after 1V8_D and 1V2_FX3.
6. FPGA configuration (CHANGE 2026-12-10, DECISIONS.md 15): the FPGA
   loads itself from its own flash U902 (master SPI) at every power-up.
   The FX3 no longer loads the FPGA: it waits for FPGA_DONE (time-out
   about 300 ms), keeps GPIO51 (FPGA_INITN) as an input (a hardware hold,
   Q902, pulls INITN low until PG_DIG), and may pulse FPGA_PROGRAMN to
   restart the configuration. FPGA flash update: host -> FX3 vendor
   requests -> GPIF command thread -> gateware -> MSPI pins (USRMCLK
   primitive for MCLK). Recovery: JTAG J901. Slave SPI from the FX3 is
   the hardware fallback only (PROTOCOL.md 11.2).

## 6. PA board bias setpoint (PA MCU, sheet 04, DECISIONS.md 6.2)

The bias setpoint is the average of the PB4 PWM (TIM3_CH1, 15.6 kHz;
64 MHz / 4096 counts, so one count is about 0.4 mA of Idq). The divider
10 k / 30.1 k / 10 k gives PA_BIAS_SET = duty x 3.3 V x 0.1996, and the
servo holds the drain current at PA_BIAS_SET / 0.4 V/A per device.

| Idq per device | PWM duty (nominal) |
|---|---|
| 0.50 A | 30.4 % |
| 1.00 A | 60.7 % |
| 1.35 A | 82.0 % |
| 1.50 A (design value) | 91.1 % |
| hardware limit | 100 % = 1.647 A nominal (1.57-1.72 A over tolerances) |

Rules:
1. Design Idq is 1.50 A per device (changed from 1.65 A on 2026-12-10).
   It is below the hardware limit on every board (low corner 1.57 A).
2. The nominal duty can be wrong by up to about +-4.7 % of the current
   (PA_3V3, divider, shunt, INA240, OPA2171). Trim it at each PTT: read
   PA_ISNS_1/2 (ADC, VREFINT-corrected) after the servo has settled
   (40 ms) and correct the duty so that the mean of the two currents is
   1.50 A. Do not set a duty above 97 %: no board needs it for 1.50 A,
   and a duty near 100 % means a sense or servo fault.
3. No duty ramp is necessary at PTT on or off: the hardware kills the
   bias at PTT off, and the integrator restarts from zero at each PTT
   (sheet 04).

## 7. Expansion headers P1 and P2 (sheet 09, CONNECTIONS.md 3.3)

1. EXP_PWR_EN (3V3_EXP + 5V0_EXP) and EXP_VSYS_EN (VSYS_EXP) stay low
   until the gateware and the FX3 firmware know the add-on and the power
   budget. Budget (sheet 09 docstring): the three expansion rails at
   their limits add about 8.3 W at VSYS. At DC below 12 V do not run the
   expansion rails and the transmit chain at the same time (else the DC
   input reaches about 3 A at 9 V: fuse 3 A, TPS2121 limit 3.0 A min).
   On USB only, only 3V3_EXP is allowed, and only with a Type-C 1.5 A
   (or better) source and at most the HF receive chain on.
2. EXP_PWR_FAULT_N low = 3V3_EXP in current limit: set EXP_PWR_EN low.
2a. VSYS_EXP switch rule (user decision 2026-12-11, DECISIONS.md 5.1).
   Control: EXP_VSYS_EN (ball N12, bank 3; 100 kohm pull-down; high =
   2N7002 on = AO3407A on = VSYS_EXP on). Set EXP_VSYS_EN high only when
   (a) PWR_ST_DC is high (TPS2121 has selected the DC input) and (b) the
   DC input is 11 V or more; set it low within 1 ms when PWR_ST_DC falls.
   Add-on limits: 3V3_EXP 0.45 A, 5V0_EXP 0.25 A, VSYS_EXP 0.4 A.
   OPEN (hardware): the main board does not measure the DC input voltage.
   PWR_ST_DC only tells DC (high) or USB (low); the TPS2121 changes to
   USB only below about 5.9-7.2 V DC (sheet 01, TPS2121 configuration),
   so a 9-11 V input also gives PWR_ST_DC high. Until a monitor exists,
   the firmware uses a fixed rule: VSYS_EXP stays off unless the host
   sets the DC supply voltage class to ">= 11 V" (a stored user setting,
   cleared when PWR_ST_DC goes low). Possible source of a measurement:
   PA_VIN_MON on the PA board (ADC, 100k/12k divider), reported over
   RS-485, valid only if the PA board takes its supply from the same DC
   source. A hardware monitor (divider from PWR_DCIN_P to an ADC) needs
   an ADC input: the ECP5 has none and the FX3 has none.
3. EXP_PTT_OUT high = P2 pin 6 pulled to GND (PTT active). Drive it only
   while the board transmits, with the same timing as PA_PTT_N (section 2
   rule 4). It is low (PTT inactive) before configuration.
4. EXP_IO9-16 are on the left/right banks (no hot socketing): keep them
   inputs (tri-state) until the add-on is known; an add-on must not drive
   them while the main board is unpowered.
5. EXP_IO0-3 are the default SPI of an add-on (SCK, MOSI, MISO, CS). The
   add-on I2C (EXP_SCL, EXP_SDA) is open drain with 4.7 kohm pull-ups; it
   is not the HD3SS3220/FX3 bus.
6. EXP_PPS_N is inverted by the 74LVC1G04: drive EXP_PPS_N low for a high
   PPS pulse on P2 pin 1.
7. EXP_REF_IN (ball C8, PCLKT) carries an external 10 MHz reference after
   the squarer; with no signal the squarer output is undefined (noise):
   the gateware must check the frequency before it uses it.
