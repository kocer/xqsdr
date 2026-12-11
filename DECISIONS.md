# xqsdr design decisions

xqsdr is a software-defined radio transceiver with one receive input and one
transmit output. The HF path uses direct sampling. A built-in converter covers
the bands from VHF to 2.5 GHz. The transceiver connects to a computer through
USB 3 and works with SoapySDR and SDRangel.

A previous four-channel, three-board design cost about 674 USD in parts. It was
too expensive and too complex, so this design replaces it.

All decisions in this file were made on 2026-12-10.

---

## 0. Constraint: one fabrication run

There is no second board revision. The first order must contain all features.

- There is no hardware pre-test with modules or development boards before the
  order. Simulation, calculation and independent review do the verification.
- Each block with risk has a fallback option on the board (see section 9).
- The order contains more than one design: the main board, the PA board and an
  aluminium MCPCB power module as a thermal fallback. If the cost is acceptable,
  the order contains two assembled copies of each design. The JLCPCB quotation
  sets the final quantity.
- Parts must be in stock at JLCPCB where possible, because JLCPCB does the
  assembly.

## 1. Scope

| Path | Receive | Transmit |
|---|---|---|
| HF, direct sampling | 1.8–54 MHz | 1.8–54 MHz (DAC at 160 MSPS) |
| Wideband, converter | 7 sub-bands (section 13) | 4 sub-bands (section 13), about +10 dBm |
| HF PA (separate board) | none | 15 W, class A, 1.8–54 MHz |

- The HF path and the wideband path operate one at a time. A switch selects
  the path.
- The wideband receive and transmit paths have separate local oscillators.
  Thus satellite full duplex is possible, for example 145 MHz up and 435 MHz down.
- The 2.4 GHz band also supports WiFi analysis. The instantaneous bandwidth is
  about 20–30 MHz, so the receiver sees one 20 MHz channel at a time.

## 2. Block diagram

```
                       160 MHz XO --+-- DAC clock (160 MSPS)
                                    +-- ADC clock (AD9251 internal /2 = 80 MSPS)
                                    +-- 2x MAX2871 reference
                       40 MHz TCXO -- FPGA counter (frequency reference, holdover)
                       MAX-M10S 1PPS -- TCXO calibration (when GPS is available)

HF RX IN (SMA) - protection - 6-band BPF + bypass - step attenuator - preamp (bypass)
              - 54 MHz anti-alias LPF - transformer - AD9251 channel A
WB RX IN (SMA, bias-tee) - LNA1 PGA-103+ (bypass) - LNA2 TQL9092 (430 MHz and up, bypass)
              - loop-back select - sub-band filter (8 arms) - LTC5510 (LO1) - 4:1
              - IF amplifier PHA-13LN+ - IF BPF 45-75 or 125-155 MHz - AD9251 channel B
PA coupler sample (SMA) - (during HF TX) - AD9251 channel B   [DPD and SWR]

AD9744 (14 bit, 160 MSPS) - reconstruction LPF -+- HF TX OUT (SMA) -> PA board
                                                +- IF BPF - LTC5510 (LO2) - 4:1 (144-146 MHz)
AD9744 I (K502) + AD9744 Q - LPF - ADL5375 (LO2 B) (430-2450 MHz)
     - sub-band filter - PHA-1+ driver - through / 2 m LPF - WB TX OUT (SMA, about +10 dBm)
                                                             - 2.2 kohm tap -> RX loop-back

AD9251 + AD9744 + 2x MAX2871 + control -- ECP5 LFE5U-25F -- GPIF II -- FX3 -- USB-C (USB 3)
PA control (RJ45: RS-485 + PTT + interlock) -- ECP5
```

## 3. Part selection (JLCPCB data, 2026-12-10)

| Function | Part | JLC price / stock | Note |
|---|---|---|---|
| ADC | AD9251BCPZ-80 | 34.8 USD / 303 | Dual 14 bit, 80 MSPS. Channel A = HF. Channel B = wideband IF or coupler sample. |
| DAC | AD9744 (TSSOP-28) | 13.6 USD / 136 | 14 bit, rated to 210 MSPS. Operates at 160 MSPS. |
| FPGA | LFE5U-25F-7BG256I | 22.0 USD / 784 | Open toolchain (yosys, nextpnr). |
| USB 3 | CYUSB3014-BZXI (FX3) | 13.3 USD / 4117 | BGA-121, 0.8 mm pitch. |
| LO, 2 pcs | MAX2871ETJ+T | 6.7 USD / 985 | 23.5–6000 MHz. Integer-N steps, fine tuning in the FPGA NCO. |
| Mixer, 2 pcs | LTC5510 | 10–19 USD / 36 total | Covers 1 MHz–6 GHz. The stock is sufficient for two parts per board. |
| WB LNA | PGA-103+ | 1.6 USD / 595 | Software bypass. |
| Bias-tee protection | TPS2553 | 0.3 USD / 19k | Current limit and fault flag. |
| GPS | MAX-M10S-00B | 10.6 USD / 1345 | 1PPS output. |
| Reference | 40 MHz TCXO X1G0054210307 (Epson TG2520SMN) | 0.23 USD / about 4800 | ±0.5 ppm (−40 to 85 °C), clipped sine. |
| Sample clock | SiT9365AI-2E2-33E160.000000 (C17365744) | 3.45 USD / 992 | LVDS, 0.215 ps typ / 0.265 ps max (12 kHz–20 MHz). |
| Clock buffer | LMK00105SQX/NOPB (C962537) | 3.91 USD / 571 | LVDS input, 5 LVCMOS outputs, two VDDO banks. |
| Power selector | TPS2121 | 0.5 USD / 17k | DC input has priority, USB is the fallback. |
| PA final stage | 2x PD55015-E, push-pull | 16.8 USD / 92 | ST LDMOS, 13.6 V, class A. |
| PA LPF inductors (upper 4 filters) | XR2929SQ / 1812SMS air core | 0.3–0.6 USD / high | |

Rejected parts: AD9364 (230–345 USD, lifecycle not clear), AD9363 (137/145 MHz
outside the specified range), R828D (not at distributors), AT86RF215 (no 2 m band),
MRF101AN (JLC stock 0), 80 MHz VCXO/VCTCXO (JLC stock 0), AD9649-80 (stock 0).

### 3.1 RF parts (research of 2026-12-10)

| Function | Part | JLC code / stock / USD | Note |
|---|---|---|---|
| WB sub-band switch, 4 pcs | SKY13418-485LF SP8T | C150871 / 4179 / 0.49 | IL about 0.7 dB, isolation about 27–31 dB at 2.5 GHz. Control pin absolute maximum is +3.0 V, so the FPGA drives it from a 1.8 V bank. |
| (fallback, 3.3 V logic) | PE42482A-X SP8T absorptive | C5121458 / 434 / 4.55 | IL 0.5 dB higher, isolation 36–48 dB. Internal negative-voltage generator makes a spur near 5 MHz. |
| LNA bypass SPDT | PE42420F-Z | C3303823 / 86 / 1.44 | Isolation 62–68 dB. Low isolation makes a feedback loop with the LNA. |
| ADC channel B routing | Relay G6K-2F-Y DC5 | C2982926 / 19824 / 0.69 | Switches only at PTT. No linearity problem. |
| HF attenuator | PE4312C-Z | C500480 / 1503 / 1.36 | 0.5 dB steps, 31.5 dB range. PE43711 is rejected because of an 8.5 MHz spur. |
| HF preamp | PHA-13LN+ | C3008204 / 179 / 8.38 | NF 1.2 dB at 20 MHz, OIP3 +40 dBm. Fallback: GALI-74+. |
| WB TX driver | PHA-1+ | C2833465 / 393 / 1.75 | P1dB +22 dBm. If flat gain is more important, use GVA-62+. |
| Bias-tee choke | Coilcraft 4310LC-132KEC | C19191634 / 740 / 3.58 | 1.3 µH, 2.7 A, loss below 0.5 dB from 15 MHz to 6 GHz. |
| HF RX BPF inductors | Murata LQW2UAS (≤5.6 µH), Coilcraft 1812CS (≤10 µH) | high | Ceramic core. Q at HF is 20–35, so design with Q = 25. Use a top-C structure for 160 m. Do not use 22–30 µH values. Sunlord "FW" and Murata LQW18CN/LQW15CN have ferrite cores. Do not use them. |
| PA LPF, upper 4 filters | XR2929SQ (copy of Coilcraft 2929SQ) | high | The datasheet is a copy of the Coilcraft datasheet. Do not trust Q or tolerance before a measurement. Genuine 2929SQ-501: 121 in stock, 9.7 USD. |
| PA LPF, lower 3 filters | Series string of XR2929SQ-501, toroid as fallback (section 6) | C42418227 / high / 0.29 | 500 nH ±5 %, 16.5 mΩ, 4.3 A. The Coilcraft equivalent has Q = 180 at 50 MHz. No published measurement of the XR part exists. |

- PGA-103+ (WB LNA) needs a stability network below 50 MHz: TB-761, 620 nH +
  150 Ω + 330 pF. Its gain slope is about 15 dB across its range.
- Budget trap: JLCPCB charges about 3 USD for each different "extended" part.
  Keep the number of different values low. Use shared E-series values in the
  filter banks.
- Control voltage traps: SKY1341x and SKY13453 control pins exceed their absolute
  maximum at 3.3 V. pSemi control pins must stay at or below 3.6 V and at or below
  VDD. The FPGA must not drive a switch before the switch VDD is present.

## 4. Clock and frequency

- One 160 MHz XO supplies all sample clocks and both LOs. Thus TX, RX and the
  two LOs are locked to each other. DPD and the VNA mode need this.
- GPS lock is digital. The FPGA counts the XO against the TCXO all the time.
  When GPS is available, the 1PPS pulse calibrates the TCXO. The FPGA applies the
  ppm error to the NCOs and to the MAX2871 settings. The host receives the actual
  sample rate.
- Jitter budget: ADC SNR is about 74 dB. With 0.5 ps the jitter limit at 54 MHz
  is about 75 dB. A low-cost XO with more jitter decreases the HF SNR.

### 4.1 Clock distribution (research of 2026-12-10)

- SiT9365 (LVDS) feeds an LMK00105:
  - Bank A, 1.8 V: AD9251 CLK+ single-ended, divider /2. Do not connect
    3.3 V CMOS to the AD9251. As built (sheet 04): CLK− to ground through
    0.1 µF ∥ 33 kΩ. The data sheet (Rev. B Figure 54, single-ended 1.8 V
    CMOS) shows only 0.1 µF from CLK− to ground. The 33 kΩ pulls CLK−
    below the 0.9 V internal bias (10 kΩ, Table 3) to 0.69 V. 33 kΩ is a
    JLC basic part and is already on the board (39 kΩ, the first value, is
    an extended part: 0.72 V).
  - Bank B, 3.3 V: AD9744 CLOCK (the TSSOP version needs single-ended CMOS and
    does not accept LVDS), MAX2871 REF_IN x2 (AC coupled; it needs at least
    0.7 Vpp, one LVDS leg is not sufficient).
- MAX2871: 160 MHz reference, R = 2, 80 MHz PFD (integer-N limit is 140 MHz).
- Jitter budget (oscillator ⊕ buffer ⊕ ADC aperture 0.1 ps): worst case 0.35 ps
  gives a combined SNR of 72.9 dBFS at 54 MHz. The ADC alone gives 74.3 dBFS.
  The result at the 60 MHz IF is similar.
- Trap: the LMK00105 needs an input slew rate of at least 2 V/ns for its best
  jitter. The SiT9365 LVDS output gives about 1 V/ns. The budget uses a buffer
  contribution of up to 0.2 ps. A 160 MHz LVPECL oscillator has JLC stock 0.
- The TCXO output is clipped sine. It cannot go directly into the FPGA. Use a
  DC block and bias into an LVDS input, or a single-gate squarer.
- The TCXO aging group at 40 MHz is not clear: ±0.5 or ±1.5 ppm per year. For
  holdover the temperature slope (ppb/°C) is more important. The datasheet shows
  it only as a graph.
- Not verified: the SiT9365 jitter value is given at 156.25 MHz. The JLC
  description is empty, so the specifications come from the part code. The
  AD9251 clock input data comes from a secondary source.

## 5. Main board

- 6 layers with the JLCPCB impedance-controlled stack-up. The stack-up must be
  defined before routing.
- Connectors, all SMA: HF RX IN, HF TX OUT, WB RX IN (bias-tee), WB TX OUT,
  coupler sample input, GPS antenna. RJ45 for PA control. USB-C.
- Power: USB-C alone (receive only) or USB-C + DC 9–16 V. The TPS2121 selects
  the source. Estimated consumption is 3–3.5 W.
- Bias-tee: off at power-up. Software turns it on and the state is not stored.
  The TPS2553 limits the current and sends a fault flag to the FPGA. The bias-tee
  turns off automatically during WB transmit.
- HF RX BPF: 6 bands (160 / 80 / 60-40 / 30-20 / 17-15-12-10 / 6 m) + bypass.
  SMD inductors with ceramic or air core where possible, because ferrite causes IMD.
- There is no enclosure at this time. A 3D-printed enclosure with a conductive
  coating follows. Thus the board has shield-frame footprints on the RF areas.

### 5.1 Expansion headers P1/P2: power budget (user decision, 2026-12-11)

- Accepted limits for add-on boards on P901 (P1) and P902 (P2):
  3V3_EXP 0.45 A max, 5V0_EXP 0.25 A max, VSYS_EXP 0.4 A max. (First
  stated as 0.5 / 0.3 / 0.5 A; set to what the hardware guarantees in all
  conditions: TPS2553 limit 475 mA min, TPS7A2050 rating 300 mA with
  margin, PTC hold current derated for a warm enclosure.)
- The firmware switches VSYS_EXP off (EXP_VSYS_EN low) when the DC input
  is below 11 V, and on USB-only power (PWR_ST_DC low).
- An add-on that needs more than these limits takes its supply directly
  from the DC source (Y cable) and connects only signals and GND to the
  headers.
- Sum at the limits: 3V3_EXP 1.5 W + 5V0_EXP 1.25 W + VSYS_EXP 0.4 A x
  11-16 V = 4.4-6.4 W, total 7.1-9.1 W. The "about 5 W" estimate of the
  decision is true only for VSYS_EXP well below its limit; the board budget
  (sheet 09 docstring, firmware/NOTES.md section 7) uses the limits.
- Hardware against these limits (sheet 09, 2026-12-11): see
  hardware/CONNECTIONS.md 3.3. 3V3_EXP: TPS2553 RILIM 49.9 kohm, current
  limit 475 / 520 / 565 mA (min / typ / max): above the 0.45 A rule.
  5V0_EXP: TPS7A2050, 300 mA rating = the limit (no margin), current limit
  360-730 mA. VSYS_EXP: PTC SMD1812P050TF/30, 0.5 A hold at 23 C (hold
  current falls at higher temperature), 1.0 A trip. OPEN: no circuit
  measures the DC input voltage on the main board (firmware/NOTES.md
  section 7).

## 6. PA board (separate)

Decision of 2026-12-10, replaces the push-pull plan below where they differ:
the PA is single-ended, 2x PD55015-E in parallel, class A, with no wound
magnetic parts. Reason: JLCPCB stocks SMD RF transformers only up to about
1 W, so a push-pull output transformer, a bifilar drain choke and a toroid
coupler would be hand-wound parts.
- Load at the drains: about 4.5 Ω (11.6 V peak at 15 W from 13.6 V).
- The 7 LPFs are impedance-transforming elliptic filters, 4.5 Ω to 50 Ω.
  They also do the output matching. Even harmonics are not cancelled, so the
  2nd-harmonic target is at least 40 dB (45 dB on 6 m).
- Drain feed: SMD power inductor (shielded, rated well above 3.3 A DC),
  DC block capacitor between the drain node and the LPF bank.
- Coupler without toroids: current sample from a low-value series shunt,
  voltage sample from a capacitive divider, forward and reflected values from
  a wideband amplifier sum and difference, detectors to the MCU and to the
  hardware foldback comparator. The forward sample also goes to the main
  board for DPD.
- The T/R relay sits on the antenna side of the LPF bank. The receive path
  does not pass through the PA filters.
- Driver: PHA-13HLN+ (C2839091), 1 MHz–1 GHz MMIC, about +17 dBm output with
  back-off.

The text below is the earlier push-pull analysis. The PD55015-E data in 6.1
stays valid. The topology items (push-pull, 1:4 transformer, bifilar choke)
are replaced by the decision above.


- 15 W, class A, 2x PD55015-E push-pull, 13.6 V. During transmit about 30–45 W
  becomes heat. The bias is on only during transmit. A stepped bias servo sets
  the bias.
- Heat path: 0.8 mm board, 2 oz copper, filled and capped via field under the
  slug, bare copper on the bottom, heatsink and fan. The slug is the source and
  connects to ground, so no insulation pad is necessary. Fallback: an aluminium
  MCPCB power module in the same order.
- The PA has its own DC input (XT60 or Anderson, about 4 A). The PA current
  does not go through the main board.
- TX LPF: 7 filters (160 / 80 / 60-40 / 30-20 / 17-15 / 12-10 / 6 m). The upper
  4 filters use air-core SMD inductors. The lower 3 filters use series strings of
  air-core inductors (XR2929SQ-501, 500 nH). JLCPCB assembles them, so no hand
  work is necessary.
  - A 7-pole Chebyshev design needs about 57 inductors (160 m about 31, 80 m
    about 17, 60-40 m about 9). The design must keep the board cost low. An
    elliptic (Cauer) topology needs fewer inductors. The inductors sit end to end
    on a common axis. The mutual inductance increases the total value and is
    repeatable. FastHenry calculates it.
  - Tolerance averaging: with N inductors the error is about 5 %/√N. A trim
    inductor (360/390/430 nH) at the end of each string corrects a systematic
    batch error. The capacitor values follow the actual inductance. The final
    adjustment uses a measurement on the assembled board.
  - Each inductor position has a fallback toroid (T50-2) footprint. 0 Ω links
    select the string or the toroid.
  - The air-core field extends outside the inductors. The filter bank is far
    from the driver and sits under a shield frame.
- T/R: in "single antenna" mode the PA board sends the receive signal through
  its own LPF to the main board. A "split" mode is also available.
- A local MCU controls the bias servo, the relays, the protection and the
  telemetry.
- Main board to PA connections: coax for TX drive, coax for RX return, coax for
  the coupler sample, RJ45 cable (RS-485 + PTT + hardware interlock).

### 6.1 PD55015-E data (2026-12-10, datasheet Doc ID 12596 and AN1294)

- Limits: BVdss 40 V, Id 5 A, Pdiss 73 W at Tc 70 °C, Tj max 165 °C,
  Rth(j-c) 1.3 °C/W (use the AN1294 maximum). Slug area about 58 mm² (6.1 x 9.5 mm).
- Operating point: load per drain 12.5 Ω (2:1 turns), Idq 1.6–1.7 A per device
  (first study; the design value is now 1.50 A, see 6.2 "Idq"),
  Vgs about 4.1–4.2 V. VGS(Q) spread is 2–5 V, so the bias servo must cover
  about 2.5–6 V. This Idq is near the zero temperature coefficient point of Vgs,
  so the risk of thermal runaway is low.
- Heat: 22.4 W per device at idle, about 45 W in total. The design value for
  junction to heatsink is 3.5–3.8 K/W. The via calculation gives 0.65–1.15 K/W,
  but on the ST test board the interfaces dominate and the measured value is
  2.5 K/W. The heatsink must stay at or below 55 °C. At 35 °C ambient this needs
  Rsa ≤ 0.4 K/W with a fan. (Superseded 2026-12-10: with Idq 1.50 A the
  heat sink must be Rsa ≤ 0.39 K/W at 13.8 V, see section 6.2.)
- AN1294 recommends the formed-lead package (-E) for Pdiss below 15 W. This
  design operates at 22 W. The calculation is within limits, but the design is
  outside the ST guideline.
- JLCPCB probably does not offer filled and capped vias on a 2-layer board, and
  it does not offer 0.2 mm holes there. Thus the PA board is 0.8 mm, 4 layers,
  with POFV (via-in-pad). The alternative on 2 layers is 0.3 mm holes at 0.6 mm
  pitch, 160 vias. That alternative has the same thermal resistance, but open
  vias pull solder away from the slug.
- BVdss is 40 V. With a mismatched load the drain peak can exceed 33 V. A fast
  reflected-power foldback is mandatory, and the drain needs a TVS.
- ST gives no data below 50 MHz, and no published HF design exists. No SPICE
  model exists (an ADS model is listed but not verified). An ngspice VDMOS model
  will be fitted to the datasheet curves and checked against the 50 MHz
  S-parameters (Table 10, 1.2 A).
- Topology: about 10 Ω gate swamping per device, drain-gate RC feedback,
  separate bifilar drain choke, 1:4 transmission-line output transformer. At
  1.8 MHz the output transformer needs a magnetising inductance of at least
  5.5 µH (one turn on BN43-202 is not sufficient).
- The DAC cannot drive the PA directly (about 38 mW drive plus losses). A driver
  stage is mandatory.
- There is no second source. The PD55025-E uses the same footprint (JLC stock 5,
  29 USD).

### 6.2 PA board design (2026-12-10, hardware/pa)

The generator docstrings (`hardware/pa/gen_0N_*.py`) have the values and
sources; the benches are `hardware/sim/bench_pa_*.py`.

- R_PA stays 4.5 ohm. At 15 W the drain swings 11.6 V peak (VDS min
  1.4 V); 1 dB compression is near 17 W at the drain. The antenna power is
  15 W minus the filter loss (0.2-0.9 dB). A lower R_PA needs a new filter
  synthesis.
- Gate drive: PHA-13HLN+ (8 V) through a stocked SMD transformer
  ADT4-6T+ (50 to 12.5 ohm, 0.03 W). This is not a hand-wound part.
  Gate network per device: 2.2 ohm series, 22 ohm swamping, drain-gate
  feedback 280 ohm + 560 nH. Small-signal gain from the input SMA to the
  antenna: about 44 dB, flat within 1 dB from 1.8 to 54 MHz.
- One drain choke (SRP1265A-150M) and one shunt per device: separate
  current sense and servo per device. The DC block is split, two
  100 nF per drain.
- Drain clamp: a fast diode from each drain to one SMBJ28A. A TVS
  directly at the drain adds too much voltage-dependent capacitance.
  bench_pa_clamp (6 m, 15 V, VSWR 2, 8 phases): the drain peak reaches
  36.4 V (below 38 V), but with the TVS at its minimum VBR (31.1 V) the
  clamp conducts on every RF cycle. No single TVS fits between the normal
  VSWR 2 peak (36 V) and BVDSS 40 V over its VBR spread and temperature
  drift. Change: the clamp node (a peak detector of both drains) has a
  divider and a comparator: clamp node above 29.24 V sets the fault
  latch (below the TVS conduction at -10 C). The TVS stays as the fast
  clamp for load steps; it cannot conduct continuously.
  TRIP WINDOW (second review): the trip must sit above the normal clamp
  node (27.9 V: matched load, 15 V, 6 m) and below the SMBJ28A minimum
  VBR at -10 C (30.0 V), target 28.3-29.8 V worst case. The first
  divider (1 M / 36 k, 1 %, against PA_OC_TH from PA_3V3) gave
  28.0-31.4 V. Now: 200 k / 18.7 k, 0.1 %, 25 ppm/K (JLC stock) against
  a REF3325 2.5 V reference. Stack (-10 to +70 C): reference +-0.285 %
  (0.15 % + 30 ppm/K x 45 K), LM339 offset 9 mV / 2.5 V +-0.36 %,
  divider tolerance +-0.18 %, divider drift +-0.21 %: +-1.03 %; LM339
  input bias current 250 nA into 17.1 kohm: trip 0-0.17 % lower.
  Trip 29.24 V nominal, 28.89-29.54 V worst case (sheet 03).
  FIRMWARE VIN AND VSWR LIMIT: the drain peak is PA_VIN + RF swing.
  The firmware reduces the drive with the measured reflected power
  (PA_REFL_DET) and with PA_VIN (PA_VIN_MON) so that the drain peak stays
  below the 29.2 V trip: matched load at 13.8 V gives 27.2 V on 6 m
  (bench_pa_chain), so the margin for mismatch is small. Full 15 W only
  near a matched load; at VSWR 2 the 15 V, 6 m drain peak is 22-36 V
  depending on the load phase. Above PA_VIN 14.0 V the firmware lowers
  the power limit (about 1 dB per volt as a start value; a measurement
  on the board with the clamp-node voltage sets the final table).
- Bias: integrator servo per device (OPA2171, rail-to-rail output;
  the LM358 had less than 0.5 V margin for the worst-case gate voltage
  6.07 V; crossover about 100 Hz), PWM setpoint with a hardware limit of
  1.647 A per device nominal (10 k / 30.1 k / 10 k), 1.57-1.72 A over the
  tolerance stack (PA_3V3 1.5 %, divider 1.6 %, shunt 1 %, INA240
  0.28 %, OPA2171 offset 0.27 %: +-4.65 %). With 28.7 k (1.694 A) the high
  corner was 1.77 A and Tj 152.5 C at the trip point. Consequence: Idq
  1.65 A is 100 % PWM; the Idq spread between boards is the stack
  (1.57-1.72 A, the low corner 2 % below the 1.6-1.7 A of 6.1; still
  above the 1.29 A peak RF current per device). The firmware can only
  lower it.
  IDQ 1.50 A PER DEVICE (decision of 2026-12-10, was 1.65 A). Reason:
  the setpoint must be below the hardware limit on every board (low
  corner 1.57 A); 1.65 A was above the 1.647 A nominal limit. Effects
  (bench_pa_thermal, bench_pa_imd, 13.8 V):
  - heat: idle 20.5 W per device instead of 22.5 W (4.0 W less for
    both); Tj with Rsa 0.4 K/W in steady state 130.5 C instead of
    139.8 C (-9.3 K); at 15 V 137.2 C (heat sink at the 52.5 C trip).
  - continuous class A transmit at 35 C ambient without the
    over-temperature trip needs Rsa <= 0.40 K/W at 13.8 V (0.398) and
    <= 0.37 K/W at 15 V (1.65 A: 0.36 / 0.34 K/W).
  - class A range: current cutoff when the RF peak current per device
    reaches Idq: (2 x 1.50 A)^2 x 4.5 ohm / 2 = 20 W (1.65 A: 24.5 W).
    Still above the voltage limit (1 dB compression near 17 W), so
    15 W stays class A.
  - gain: -0.16 dB at 15 W PEP two-tone (tone 3.84 W instead of
    3.98 W at the same drive); IMD3 -29.6 dBc instead of -30.3 dBc,
    IMD5 -51.6 instead of -53.0 dBc (20 m, 14.15 + 14.25 MHz, 13.8 V,
    bench_pa_imd). The main-board DPD covers the 0.7 dB. Single tone
    (bench_pa_chain, 13.8 V): 15 W needs 0.22-0.29 dB more drive (still
    -0.55 dBm or less); dissipation per device at 15 W 11.5-12.3 W
    instead of 13.6-14.0 W; H2/H3 at the antenna -64 dBc or better;
    small-signal gain 43.4-44.0 dB (flatness 0.69 dB).
  Firmware setpoint table and trim rule: firmware/NOTES.md section 6.
  Idq floor for full power (firmware/pa/README.md assumes 1.35 A for
  the derating): the RF peak current per device at 15 W is 1.29 A
  (11.6 V peak / 4.5 ohm / 2), so 1.35 A keeps 15 W in class A with
  4.6 % margin (current cutoff at (2 x 1.35)^2 x 4.5 / 2 = 16.4 W).
  Correct as a floor; the PEP limit for a measured Idq is
  (2 x Idq)^2 x 2.25 ohm (W), so below 1.29 A the firmware must reduce
  the power.
- FAULT CAUSE NOT READABLE (firmware study, open item): the six trip
  comparators (reflected power, over-current 1 and 2, over-temperature,
  open NTC, drain over-voltage) are a wired OR on PA_FAULT_TRIP_N; the
  MCU reads only the latched PA_FAULT (TCA9534 P5). Not added now: the
  comparator outputs release within microseconds after the bias kill
  (the RF stops), so a plain expander input (TCA9534, all 8 bits in use)
  reads the idle state; the cause needs a latch per input. DECISION
  (user, 2026-12-10): no expander; the firmware ring buffer below is the
  method. A
  PCAL9554B / PCAL6408A (input-latch feature, interrupt) with one 10 k
  pull-up per comparator output and a BAT54A diode OR into
  PA_FAULT_TRIP_N would do it (about 11 parts), but JLC stock is 2 / 32
  pieces (2026-12-10). Firmware meanwhile: sample PA_ISNS_1/2,
  PA_REFL_DET, PA_NTC_HS and PA_VIN_MON continuously in a ring buffer
  and log the values before the PA_FAULT edge; a fault with all of them
  normal points to the drain over-voltage trip (PA_CLAMP_SNS is not on
  an ADC pin; test point TP4006).
  Bias-enable comparators (PG, TX delay): 1 nF C0G in
  parallel with each 1 Mohm hysteresis resistor (snap action; the
  resistor alone acts with tau 5-9 ms, so a slow crossing could chatter
  and pulse PA_KILL). Hardware gate: PTT AND interlock contact AND MCU
  enable AND no fault gives PA_TX_EN; the bias needs in addition
  (a) PA_TX_EN delayed by 5.8 ms minimum, reset at each PTT off (relay
  operate time 4 ms; the first design took the delay from the drain
  supply RC, which stays charged for 0.3-0.6 s, so a quick re-PTT had no
  delay), (b) drain power-good with hysteresis, (c) a valid band code
  (code 0 = no filter holds the bias off). bench_pa_bias "reptt" (gaps
  1-300 ms), bench_pa_logic cases H and J.
- Band interlock: the band decoder (74HC237) latches the band code while
  PA_TX_EN is high. A band change from the MCU during transmit does not
  move a filter relay.
- Coupler: the current shunt is in the return conductor (the antenna SMA
  shell is a copper island, 0.4 ohm to GND). A shunt in the centre
  conductor would need about 70 dB CMRR at 54 MHz.
  ISLAND RULE: the antenna SMA body, its legs and the island copper touch
  GND only through the four 1.6 ohm shunt resistors. No contact to the
  front panel, the heat sink, the enclosure or the bottom GND copper
  (keep-out under the island on all layers, no stitching vias; vertical
  SMA, panel access by a short pigtail to an isolated bulkhead: isolated
  panel hole or insulating washer). A second path in parallel with the
  shunt makes the coupler wrong without a visible fault (directivity and
  reflected-power trip). A text note on sheet 06 repeats this rule.
  The voltage-sample capacitor on PA_ANT is C0G 250 V (58 V peak at
  VSWR 3).
- SMA connectors (second review): the Amphenol 132289 edge-mount jack is
  for 1.6 mm boards; the PA board is 0.8 mm. All four PA SMAs (J2001
  RF_HF_TX_OUT, J6001 RF_HF_RX_IN, J6002 PA_ANT, J6003 RF_CPL_IN) are
  vertical through-hole jacks, BAT WIRELESS BWSMA-KE-Z001 (LCSC C496549,
  JLC THT assembly), footprint xqsdr:SMA_Amphenol_132134_Vertical_BWSMA-KE-Z001 (centre pad
  1, four leg pads 2 on a 5.08 mm square). J6002 legs are on the
  PA_ANT_SH island (island rule above). Panel access: a short pigtail to
  an isolated bulkhead jack. J6002 carries 15 W, 58 V peak at VSWR 3
  (no problem for an SMA). The main board keeps 132289 (1.6 mm).
- Reflected-power trip threshold: made with a matched BAT54S (the same
  part as the detectors), so the trip power follows the detector diode
  drop over temperature (bench_pa_cpl "temp": 1.95-1.96 W from -10 to
  60 C; with the fixed threshold of the first design +26 % / -23 %).
- Filter relays: G6S-2F (2 A carry per pole), two per band, poles in
  parallel at the 4.5 ohm side. G6K (1 A) is not sufficient.
- Filter inductors: each string part is rated at or above the worst-case
  RMS current of its arm (the generator stops otherwise). 12-10 m arm 7
  is 56 + 22 + 22 nH (3 A parts) instead of one 1.7 A part at 1.77 A.
  12-10 m arms 1 and 3 (one 1812SMS-22N, 3.0 A) run 2.79 / 2.88 A at
  VSWR 3 (margin 7 % / 4 %): accepted (22 nH is the smallest part, no
  split without a new filter response; the reflected-power trip opens
  at VSWR 2.2-2.7). Air-core strings: the mutual inductance adds about
  5-10 % (ESTIMATE); the trim positions correct it.
  The DNP toroid fallback links are 2512 jumpers (7 A) for 2.7 A RMS.
- Filter Monte Carlo misses (80 m, 30-20 m and 12-10 m A2, 6 m RL):
  accepted with trim positions for a measurement-based adjustment (reason
  in `pa/gen_05_lpf.py`). 12-10 m A3 on the board netlist 42 dB at about
  320 MHz (target 45 dB, board parasitics): accepted deviation.
- Over-temperature trip at 52.5 C heat-sink temperature: the NTC reads
  the heat sink at HS5 (next to the mounting hole, via field to the
  bottom-copper heat-sink contact area; sheet 07 layout note). Between
  the device slugs it would read 22-31 K higher and trip normal class A
  transmit at about 10 C ambient (pa/FLOORPLAN.md). Open-NTC trip,
  hardware bias limit 1.647 A nominal, 1.723 A at the high tolerance
  corner: worst case (15 V, 35 C ambient, Rsa 0.4 K/W, 3.8 K/W junction
  to heat sink, MCU fault at 100 % PWM) Tj 149.7 C (first design:
  1.96 A, 60.4 C trip, Tj 170 C; second: 28.7 k, 1.77 A, Tj 152.5 C).
  With Idq 1.50 A and Rsa 0.4 K/W, continuous class A transmit at 13.8 V
  and 35 C ambient gives a steady 52.6 C, 0.1 K above the trip: use
  Rsa <= 0.39 K/W; 15 V needs Rsa <= 0.37 K/W (bench_pa_thermal).
  DECISION (user, 2026-12-10): heat sink + fan specification
  Rsa <= 0.39 K/W (13.8 V nominal supply). At 15 V the firmware derates
  Idq to stay below the trip.
- SYSTEM SIMULATION FIXES (hardware/sim/system/README.md section 6,
  2026-12-11):
  P7 drain over-voltage trip with RF: the clamp node had no hold
  capacitance (TVS and ES1D junctions only), so it did not hold the
  peak and the trip saw the MEAN (0 dBFS on 20 m: node 23.8-34.9 V per
  period, sense 2.19 V, no trip while the TVS clamped every period).
  Now 2.2 nF C0G 100 V on PA_CLAMP (hold tau 0.48 ms); bench_pa_clamp
  "rf" checks it with RF (RESULT below in this item).
  P6 drive after a trip: a 2N7002 on PA_PAD_OUT (driver input), gate
  PA_KILL, mutes the drive whenever the bias is off (fault, PTT off,
  bias delay); before, C2004 kept the driver running for about 0.3 ms.
  The gateware mutes the DUC on PA_INTLK_IN low (gateware engineer).
  P1 PA_V8 dip at PTT (8.2 -> 4.25 V): 47 nF Miller soft start on the
  driver supply switch Q1004 (PA_V8_DRV rises in about 0.6 ms).
  P2 PA_PTT_RX_N 100 kohm pull-up to PA_3V3 (inactive level).
  P3 input window: UVLO about 10.4 V and over-voltage cutoff about
  16.5 V (LM339 U3 units 2 and 3 against the REF3325, hysteresis,
  latched); TVS SMBJ24A (was SMBJ16A) and 40 V P-FETs AO4485 (were
  AO4407A, 30 V), so a 24 V supply by mistake does not make the TVS
  conduct and the drain stage has no bias and no supply (bench_pa_vin).
  P5 ground wiring rule: CONNECTIONS.md 6.
  Models: LM317 output target limited to 0 V or more plus 10 kohm bleed
  (M1: rails no longer go to IN - 2 V without input); LEDs exported
  anode first (M4, LED_RED subcircuit); OPCORE / OPCORE_P upper clamp
  never below the lower one with a collapsed supply (logic G); 74HC237
  held address limited (logic G). M2 (G6K timing, models/conv.lib) not
  changed: conv.lib is shared with the main board.
- DC input: 7.5 A mini blade fuse (Littelfuse 029707.5WXNV, 32 VDC,
  1 kA interrupting rating) in a hand-fitted Keystone 3568 holder (own
  BOM line, symbol without pads); the 1206 fuse of the first design
  broke only 45 A. The battery lead needs its own fuse at the battery
  (CONNECTIONS.md 6).
- Fan: 12 V fan directly on PA_VIN (up to 15 V). Use a fan rated for
  15 V; the firmware keeps the PWM duty x PA_VIN at 12 V or less.

## 7. Digital and software

- FPGA: raw mode (full 40 MHz band, 160 MB/s) or DDC/DUC mode. In full duplex
  the DDC/DUC mode is used because of the USB bandwidth.
- FX3: GPIF II to the FPGA, open firmware with libusb and GCC. The hardware
  connections follow the Infineon reference design.
- Host: a SoapySDR module and a native SDRangel plugin.

## 8. Design method

- Repeated blocks (filter banks) and the schematic come from Python generators.
  The layout is done by hand in KiCad 10.
- Routing: a manual route and an automatic route (fastroute) run in parallel
  copies. Checker scripts compare the two.
- Live placement support: a small MCP server on the KiCad IPC API (kipy).

## 9. Repair margin

- 0 Ω bypass links on blocks. They have no effect at HF and IF. At 2.5 GHz an
  empty parallel pad is a stub. There the layout uses two series 0 Ω positions
  with one populated, with pads at line width. openEMS verifies this.
- Test points on supply rails and on nets that have no SMD part to probe.
  Do not add too many.
- A small number of U.FL connectors, only at critical RF nodes.
- Spare FPGA IO header, JTAG, UART.

## 10. Verification plan (no hardware pre-test)

- ngspice: all filters (tolerance Monte Carlo), LNAs, PA (vendor model where
  available), bias servo, power supply.
- openEMS: 2.5 GHz lines, sub-band filters, 0 Ω selector pads, bias-tee choke.
- Thermal: PA via-field calculation, FEM if possible.
- Gateware: simulation and gate-level simulation after yosys.
- Schematic: ERC, pin-by-pin interface check, line-by-line comparison with the
  reference designs (FX3, ECP5, AD9251, MAX2871, LTC5510).
- Independent review rounds before the order.

## 11. Budget

- Target: about 300 USD of parts per set, if possible with PCB and assembly
  included. Quality must not decrease much. More funding would relax the limit.
- Estimate: FX3 13 + ECP5 22 + ADC 35 + DAC 14 + converter about 55
  (2x LTC5510) + clock, power, USB and connectors about 40 + filters about 20 +
  PA board about 60 = about 260–300 USD.

## 12. Open items

1. IF frequency plan and image: decided, option A+ (section 13). Open: sub-band
   filter design (SAW, printed or 7-pole LC) and the IF amplifier.
2. 160 MHz XO jitter: decided, SiT9365 + LMK00105 (section 4.1). Open: confirm
   the AD9251 clock input from the official datasheet.
3. PD55015-E limits: done (section 6.1). Open: which layer count gives filled
   vias on a 0.8 mm board at JLCPCB (check in the quotation).
4. RF switches for the WB bands: done (section 3.1).
5. Lower-band PA LPF: decided, series air-core string (section 6). Open:
   elliptic synthesis and FastHenry optimisation of count and area.
6. TCXO data: done, TG2520SMN (section 4.1). Open: square-wave conversion for
   the FPGA.
7. FX3 reference circuit (crystal, boot straps, power sequencing).
8. USB bandwidth budget for each mode.
9. JLCPCB quotation: 6 layers, 2 BGAs, via-in-pad, MCPCB, 0.8 mm PA board.

## 13. Image rejection: decision A+

In a single-mixer converter the image is 2 x IF away from the signal. With the
ADC at 80 MSPS the first Nyquist zone allows an IF of about 35 MHz or less. Then
the image is about 70 MHz away.

- 135–148 MHz and 430–440 MHz: the filters are narrow (13 and 10 MHz). The image
  is outside the filter. No problem.
- 1200–1700 MHz (500 MHz wide) and 2300–2500 MHz (200 MHz wide): the image is
  inside the filter.

Calculation: `calc/wideband_chain.py`. Options:
- (a) Move the IF to the second Nyquist zone (about 60 MHz, with an IF BPF).
  The image is then about 120 MHz away. Split the wide bands into sub-bands of
  about 100 MHz or less (23 cm, Inmarsat/GNSS, GOES/HRPT, 13 cm + QO-100, WiFi).
  Jitter costs about 1–2 dB of SNR at 75 MHz.
- (b) IQ demodulator in the GHz bands, with both AD9251 channels as I and Q
  (the HF channel is off in WB mode). Digital calibration gives 50–60 dB of
  image rejection.
- (c) Keep the wide filters. Select the LO side (high or low) for each signal.
  Software marks the image near the band edges.

Selected: A+.
- IF about 60 MHz in the second Nyquist zone of the ADC (40–80 MHz), IF BPF
  45–75 MHz. Transmit: the DAC at 160 MSPS makes the 60 MHz IF directly. The same
  sub-band filter removes the transmit image.
- Receive sub-bands (7): 135–148 (2 m and weather satellites at 137 MHz),
  430–440, 1240–1300, 1525–1635 (Inmarsat and GNSS), 1670–1710 (GOES/HRPT),
  2300–2410 (13 cm and QO-100 uplink), 2400–2483 (WiFi).
- Transmit sub-bands (4): 144–146, 430–440, 1240–1300, 2300–2450.
- The second LNA (PGA-103+ or an LNA optimised for 2.4 GHz) operates only in the
  GHz bands. At VHF and UHF it is bypassed. Without the bypass the gain is
  61–68 dB, the ADC clips at −51 to −58 dBm and the SFDR is 77–82 dB.
  Review round 3 (section 14.1): the second LNA is the TQL9092 and also
  runs at 430–440 MHz (gain 58.6 dB, ADC clip −48.6 dBm, for weak
  signals); the firmware bypasses it (or LNA1) for strong signals.
- Calculated with conservative 5-pole assumptions: NF 0.5 / 0.5 / 2.1 / 5.5 dB
  (145 / 435 / 1575 / 2440 MHz), image rejection in the GHz bands 52–61 dB
  (7 poles). Superseded: these numbers left out the losses after LNA1, the
  mixer noise and the ADC. Real values (calc/wb_filters.py --cascade-only,
  review round 3, part models, ADC noise and noise folding at 80 MSPS
  included), band centre, total NF / gain to IF_RX_AMP:
  - 135–148 MHz (LNA2 bypassed): 3.5 dB / 38.6 dB (front end alone 2.1 dB).
    Before review round 3: 3.9 dB (3.2 dB without the noise folding).
  - 430–440 MHz, LNA1 + LNA2: 1.5 dB / 58.6 dB (ADC clips at −48.6 dBm);
    LNA1 only: 5.5 dB / 34.6 dB (−24.6 dBm). Before: 6.2 dB (5.1 dB without
    folding) with LNA2 bypassed below 0.9 GHz.
  - 1240–1710 MHz (IF 140): 2.6–3.5 dB; 1559–1606 MHz (GNSS SAW): 2.8 dB;
    2300–2483 MHz: 3.6–4.1 dB.
  - 0.5 dB is not reachable at 145 MHz with this chain: LNA1 has 0.5 dB NF
    behind 0.6 dB of input loss, and after it come about 19 dB of losses
    and mixer noise. For weak-signal VHF work use a mast LNA on the bias-tee.
- Jitter cost: ADC SNR decreases from 73.4 to 70.3 dB (0.5 ps, 75 MHz IF). The
  front-end noise is dominant, so the effect on sensitivity is small.
- Rejected: option (c), because 0 % of the wide bands is usable. Option (b),
  because the transmit side then needs an IQ modulator and a second DAC, and
  145 MHz needs a separate mixer. Parts and risk increase too much.

## 14. Wideband image rejection, second decision (2026-12-10)

Result of the sheet 06/07 design: lumped LC filters at 1.2–1.7 GHz give only
13–34 dB image rejection with IF = 60 MHz, and they are too sensitive to part
tolerance (0.1–0.5 pF coupling capacitors) for a one-shot board. No SAW parts
for these bands are in JLCPCB stock. On transmit, one SAW gives only 25–37 dB
at 2.3–2.45 GHz against a −60 dBc spurious limit.

Receive, decided: dual IF.
- 135–148 MHz, 430–440 MHz, GNSS SAW and 2.3–2.48 GHz SAW bands stay at
  IF ≈ 60 MHz (second Nyquist zone). No change for them.
- The three LC bands 1240–1300, 1525–1635 and 1670–1710 MHz move to
  IF ≈ 140 MHz (fourth Nyquist zone, 120–160 MHz). The image is then 280 MHz
  away, and wide LC filters that are not sensitive to tolerance give 50 dB or
  more. These filters attenuate 140 MHz by more than 60 dB, so VHF signals
  near the IF do not reach the mixer from the antenna.
- Cost: a switch pair and one more IF band-pass in the IF path. Noise figure
  in the three bands about 2–3 dB worse (ADC SNR and jitter at 140 MHz).
- IF ≈ 140 MHz is not used for all bands: it would put the IF next to the 2 m
  band and the aviation band, and RF to IF leakage would make the 2 m band
  unusable.

Transmit, decided: IQ modulator for the bands at and above 400 MHz.
- 430–440 MHz, 1240–1300 MHz and 2300–2450 MHz transmit through an ADL5375
  IQ modulator (400 MHz–6 GHz, JLC C579150). A second AD9744 gives the Q
  channel (AD9767 is rejected: 125 MSPS maximum, 160 MSPS is needed).
- Sideband (image) and LO leakage are calibrated in software with the
  wideband receiver listening to the transmitter (full-duplex hardware).
  Calibrated suppression about 45–55 dB, plus the sub-band filter, gives at
  least 60 dB in total.
- 144–146 MHz transmit stays on the LTC5510 mixer path: there the image is
  120 MHz away and the LC filter removes it.

### 14.1 Review round 3 changes (2026-12-10)

- IF order (M1): mixer - 4:1 - PHA-13LN+ - PE42420 - IF BPF - PE42420 -
  ADC. The IF band-pass is the last stage before the ADC, so the wideband
  noise and the harmonics of the IF amplifier no longer fold into the
  80 MSPS output (this cost 0.3–1.1 dB of NF). PHA-13LN+ (part of the HF
  preamp, OIP3 +40 dBm, P1dB +23–24 dBm) gives the +12.4 dBm (IF 60) /
  +14.5 dBm (IF 140) at full scale with 8.5–11.6 dB to P1dB; PGA-103+
  would have 5.5 dB at IF 140.
- Mixer output (M2): 4:1 TC4-1W-7ALN+ (JLC C7498649, the DC1984A part) on
  both LTC5510, VCC through the centre tap. The 1:1 balun loaded the IF and
  2 m filters with about 200 ohm.
- LNA2 at 430–440 MHz (M7): 5th-order 330 MHz high-pass in front of the
  TQL9092 (0.5 dB at 435 MHz, 0.1 dB at 1.2–2.5 GHz). 435 MHz is below the
  TQL9092 data sheet range (0.6–4.2 GHz): bring-up check of gain and
  stability. The firmware selects LNA1 + LNA2 (sensitivity) or LNA1 only
  (strong signals) at 435 MHz.
- TX harmonics (M4): PE42420 pair after the PHA-1+ with a 2 m low-pass
  (calc/tx_lpf.py) in the mixer mode, controlled by WBTX_MOD_SEL. 145 MHz
  H2/H3 at the output: about −83 / below −140 dBc (estimate from OIP3;
  −35 / −72 dBc without the filter). The IQ bands keep the through path:
  435 MHz H2 (870 MHz) about −35 dBc is not filtered on the main board
  (an external filter or the PA board filter is needed for 70 cm). The
  pair costs 2 x 0.4–0.8 dB in the IQ bands: 430–440 MHz gives +9.7 dBm
  at full scale (target +10 dBm, pre-driver bypassed); the 3 dB
  pre-driver pad (was 6 dB) gives 2.3–2.45 GHz +10.9 dBm (was 9.5).
- TX to RX loop-back (M5): 2.2 kohm / 49.9 ohm tap at RF_WB_TX_OUT (−39 dB
  at 145 MHz, about −33 dB at 2.4 GHz) into a PE42420 at RF_WB_SB_IN
  (WBRX_LOOP_SEL, the last free ball of bank 6). The IQ calibration of this
  section and the DAC phase calibration (TIMING.md G2) use it. I and Q
  baseband paths are not made symmetric (a dummy relay in Q would not remove
  the LPF part tolerance mismatch); the gateware equalises (TIMING.md G10).
- LO level (M6): the 3 dB LO pads are now 0 ohm series, shunts not fitted.
- Other: two-section bias chokes (68 nH + 330 nH) on LNA1 and the PHA-1+;
  TX pre-driver pad 3 dB; LO planner rule N ≤ 150; U.FL test ports at
  RF_LO1, RF_LO2B, IF_RX_AMP, IF_TX; HF 17-10 m filter ≥ 55 dB at 50-62 MHz
  (alias onto 18-29.7 MHz at 80 MSPS), HF bypass valid for 0-40 MHz only.
- HF 17-10 m alias rejection (found in review round 3; fixed 2026-12-11,
  user decision): with one relay for the band (filter input on pole 1,
  output on pole 2) and four relays before it in the cascade, the G6K
  pole-to-pole coupling (model 0.16 pF per relay, an estimate, no data
  sheet value) bypassed the filter: 39.2-40.1 dB at 50-62 MHz at board
  level (bench_hf_rx.py), not the 55 dB of the filter. Fix (sheet 03,
  gen_03_hf_rx.py): the 17-10 m filter is now first in the cascade and
  has its own input relay and output relay (K309, K310; K305 retired), so
  its input and output are never on one relay body and no single relay is
  before it. Pole 2 of each of the two relays is a shunt to GND: when the
  band is selected it connects the rest of the cascade to GND at both
  ends, so the open NC contacts cannot couple the input to the output
  through the bypass joint. Both coils are on TPL7407LA output 5 (2 x 21
  mA, as K307/K308); the FPGA line HFRX_BPF_K5 is unchanged. Board level
  after the fix: 66.0 / 67.5 / 71.1 / 66.0 dB at 50-62 / 50.3 / 55 /
  62 MHz (limit 55 dB); 62-120 MHz 62.1 dB (was 42.0). The other bands
  keep their relay and their number of single relays before them; their
  stop bands change by 0.03 dB or less (160-30 m) and +0.5 dB (6 m, 0.1-30
  MHz: 42.8 dB); all pass with the coupling model. Still: measure the G6K pole-to-pole coupling at bring-up
  (BRINGUP.md); the other bands have margin to their masks with 0.16 pF.
- WB TX 430-440 MHz output (accepted by the user, 2026-12-11): +9.7 dBm
  at full scale against the +10 dBm target. Cause: the two PE42420 of the
  2 m low-pass selection (M4) after the driver, 2 x 0.4-0.8 dB in the IQ
  bands. No change.
- Not changed: lc_1580 low-side LO (high side gives 3.6–8.9 dB image
  rejection in the bank model against 48.9–57.7 dB low side).

## 15. FPGA configuration from its own flash (2026-12-10)

- Decision (user): the ECP5 configures itself in master SPI mode
  (CFG = 010) from its own W25Q128JVSIQ (U902, sheet 09) at every
  power-up. Slave SPI from the FX3 stays as a hardware fallback (DNP
  links, swapped straps).
- Reason: in slave SPI the FX3 must hold the bitstream in its RAM (192 KB
  free), but the LFE5U-25F bitstream is about 582 KB uncompressed, and
  the FX3 boot flash shares the SPI bus, so the FX3 cannot stream it in
  chunks (PROTOCOL.md 11.2).
- Images: a primary and a golden image in the FPGA flash, dual boot per
  Lattice FPGA-TN-02039 (golden image at a fixed address). Update path:
  host -> FX3 -> GPIF -> gateware -> MSPI pins. Recovery: JTAG J901.
- Hardware: INITN hold (Q901/Q902 from PG_DIG) so that the first flash
  read happens with VCCIO8 = 3V3_D good (FPGA-DS-02012 3.5; the core
  rails come up first, sheet 01 CHANGE 7).

## 16. LW/MW arm, wideband wide arm, no 6 GHz (user decision 2026-12-11)

- LW/MW receive arm on the HF relay bank (sheet 03). Pass band 40 kHz to
  1.71 MHz (spec change of 2026-12-11 for DCF77: JJY 40 kHz, MSF 60 kHz,
  DCF77 77.5 kHz, 2200 m, LW broadcast, NDB, 630 m, MW to 1705 kHz).
  Filter lpf_lw_mw (calc/FILTERS.md note 5): elliptic low-pass order 5,
  two LQW2UAS inductors (4.7 / 5.6 uH, codes already on the board), stop
  band >= 40 dB at 3.5-60 MHz and >= 30 dB at 60-200 MHz; Monte Carlo
  (1000 samples) worst case IL 2.39 dB, RL 14.6 dB, 41.3 dB and 57.5 dB.
  No high-pass section: the 1 uF X7R DC block at the SMA (was 100 nF,
  0.64 dB at 40 kHz) is the corner (about 1.6 kHz). A ferrite-core
  design (TDK NLV32T, 1 dB less loss) was not used: intermodulation of
  the core before the limiter, end-of-production banner, new part.
- Relays: own input relay K311 (in the input cascade after the 17-10 m
  input relay K309; pole 2 shunts the rest of the input cascade to GND)
  and own output relay K312 at the anti-alias filter input (released:
  HF chain; energised: LW/MW filter, pole 2 shunts RF_HF_PRE_OUT to
  GND). So the arm bypasses the PE4312 and the PHA-13LN+ in hardware.
  Reason: the PE4312 is specified from 1 MHz (DOC-81482-5 Table 1; the
  derating curve, Figure 4, starts at 1 MHz with +11.5 dBm, nothing below)
  and the PHA-13LN+ from 1 MHz. No attenuator and no preamp on this arm:
  at LW/MW the external noise is far above the noise of a passive path
  (ITU-R P.372). Limiter 3 (two BAV99 pairs) at the filter output. Both
  coils on the spare channel 2 of U402 (sheet 04, TPL7407LA), FPGA line
  HFRX_LF_ON. Released (power-up, fault) = HF chain.
- ADC channel A transformer: ADT1-6T+ (0.03-125 MHz, 1:1, centre tap;
  C3304884) instead of ADT1-1WT+ (0.4-800 MHz). Channel B (WB IF) keeps
  the ADT1-1WT+.
- Antenna for the time-signal stations: a 50 ohm whip or a short wire is
  a poor antenna at 77.5 kHz (electrically very short, high reactance,
  little signal into 50 ohm). Use an active loop or a ferrite-rod
  antenna with its own supply (external, or the bias-tee of an external
  adapter; the HF input has no bias-tee) for DCF77, MSF and JJY.
- FPGA lines: two P1 GPIO balls are used (bank 3: P12 = HFRX_LF_ON, R16
  = WBRX_WIDE_SEL). P1 now has 17 GPIO (EXP_IO0-16); P1 pins 36 and 37
  are not connected. Both lines are low before configuration (TPL7407LA
  input pull-down; WBRX_WIDE_SEL 100 kohm pull-down): relays released,
  RX sub-band bank selected.
- Wideband wide arm (sheet 06): a PE42420 pair around the RX sub-band
  bank selects the bank or a wide path (WBRX_WIDE_SEL, register 0x004A
  WBRX_WIDE). The wide path has one LC filter (calc/wb_wide.py: elliptic
  high-pass, >= 40 dB at 1-20 MHz and >= 25 dB at 20-30 MHz; Chebyshev
  low-pass at 4.8 GHz; IL 0.1-0.4 dB at 100 MHz-4 GHz, 1.6 dB at 50 MHz,
  Monte Carlo worst case 1.9 dB), so the converter receives 50 MHz-4 GHz
  without gaps. The wide path has no image filter: the image and the
  antenna signals at the IF get almost no rejection; the host software
  removes them with a dual-LO scan (firmware/NOTES.md 3.12). Inside a
  sub-band arm the planner always uses the bank. Power-up state: bank
  path (100 kohm pull-down). Control levels: CTRL2 direct from the 3.3 V
  ball, CTRL1 through a 74LVC1G04 on 1V8_D; PE42420 VIH max and VCTRL
  absolute maximum are 3.6 V (DOC-89737-6 Tables 3, 4), so no divider.
  No wideband TX arm (unfiltered TX is not allowed).
- No 6 GHz receive: frequencies above the converter range use a
  transverter later (on P1/P2 or the SMA ports).
