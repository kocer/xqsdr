#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 03: final stage. 2x PD55015-E in parallel, single-ended class A.

Per device n (1, 2):
  PA_GDRV - 100 nF - PA_GN_n - 2.2 ohm - PA_G_n (gate)
  PA_GN_n - 22 ohm (swamping) - PA_BIAS_n (servo, sheet 04; 100 nF + 1 nF to GND)
  PA_D_n - 10 nF - 2 x 560 ohm (280 ohm) - 560 nH - PA_GN_n (feedback)
  PA_DF_n (from the current shunt, sheet 04) - SRP1265A-150M - PA_D_n
  PA_D_n - 2 x 100 nF C0G 100 V - PA_RF_OUT (DC block, to the LPF relays)
  PA_D_n - ES1D - PA_CLAMP; PA_CLAMP - SMBJ28A - GND (drain clamp)

R_PA (drain load) = 4.5 ohm, kept. Board netlist, 15 W at the antenna
(bench_pa_chain): VDS 0.9-24.8 V (160 m), 1.4-24.6 V (60-40 m),
2.9-27.1 V (6 m) with 13.64 V at the drains; dissipation 13.5-14.0 W per
device; drain efficiency 32-33 %; H2 at the antenna -75 to -83 dBc. The
drive for 15 W is -0.8 to -1.1 dBm (margin 2.6-4.1 dB to the main-board
maximum). At the main-board maximum the stage saturates near 22 W. The
drain-gate feedback makes the output impedance of the stage about 4.5 ohm
(bench_pa_lpf), so the filters see close to the R_PA source of their
design. A lower R_PA needs a new LPF synthesis (FILTERS.md 5.1).

Bias point: Idq 1.50 A per device (DECISIONS 6.2; 1.65 A before
2026-12-10), set by the servo. VGS for 1.65 A at 13.4 V: 4.06 V on the
fitted model (typical part), about 0.03 V less at 1.50 A;
VGS(Q) spread 2-5 V (Table 4) is covered by the servo range 0-7.5 V
(OPA2171 on PA_V8, sheet 04).

Gate network (design study, hardware/sim/bench_pa_chain.py):
  - 22 ohm swamping per device (11 ohm for both, JLC basic part): close to
    the 12.5 ohm primary of the ADT4-6T+ (sheet 02) at low frequency.
  - 2.2 ohm series per gate: damps the gate lead inductance (1.3 nH in the
    model) with the gate capacitance above 100 MHz; isolates the two gates
    (odd-mode stability, bench_pa_stability).
  - Drain-gate feedback 280 ohm + 560 nH per device: without it the gain
    falls 5 dB from 1.8 to 54 MHz (input capacitance with Miller effect,
    about 220 pF per device). With it the final stage is flat to
    24.0-24.5 dB from 1.8 to 54 MHz (transducer gain from the 12.5 ohm
    source). The inductor lowers the feedback above 30 MHz and compensates
    the gate capacitance. The small rise to 54 MHz partly compensates the
    main-board output, which falls 1.7 dB from 1.8 to 54 MHz.
  - Feedback power: 12 V peak across 280 ohm = 0.26 W per device, two
    1206 resistors (0.25 W each) in parallel: 0.13 W each.
  - 10 nF feedback DC block: 9.6 V DC (drain 13.6 V, gate 4 V); X7R 50 V.

Drain feed: one SRP1265A-150M per device (15 uH +-20 %, Irms 9 A, Isat
12.5 A, DCR 23 mohm, SRF 7 MHz; Bourns data sheet). Two chokes in
parallel for RF: 7.5 uH, 85 ohm at 1.8 MHz (19 x R_PA). Above the SRF
each choke is about 35 pF (part of the drain capacitance with 2 x Coss).
Rated 2.7 x the 3.3 A total DC per choke. One choke per device so that
each device has its own DC path and current shunt (separate servo).
Footprint: SRP1265A recommended layout (14.2 x 5.0 mm, 8.0 mm gap) is the
same as the KiCad L_Bourns_SRP1245A land pattern (pads 3.1 x 5 mm at
+-5.55 mm).

DC block: the 4 x 100 nF C0G 100 V of the LPF model (calc/pa_lpf_real.json
dc_block: C1206N104J101T, C2940749), two per drain. The drain DC does not
flow into the filters.

Drain clamp: BVDSS 40 V (Table 2). A TVS directly at the drain adds
several 100 pF of voltage-dependent capacitance (X = 6 ohm at 54 MHz
against 4.5 ohm R_PA). Here each drain has a fast diode (ES1D, about
10 pF reverse biased) to one clamp node with the TVS. In operation the
clamp node charges to the drain peak (about 25 V) and the diodes stay
reverse biased (218.7 kohm bleed: 0.13 mA). When the drain peak exceeds the
TVS breakdown (SMBJ28A: 31.1-34.4 V) plus the diode drop, the clamp
conducts: 34.4 + 0.83 ohm x 3 A + 1 V = 37.9 V worst case at 3 A, below
40 V. The reflected-power trip (sheet 04/06) limits the duration.

DRAIN OVER-VOLTAGE TRIP (review finding B3, bench_pa_clamp): at VSWR 2
the PA must run without a reflected-power trip (1.67 W reflected at
15 W; the trip is at 2.1-3.1 W), but the drain peak at the high-impedance
load phases is 36.4 V at 15 V input on 6 m (VSWR 2, 45 deg; the TVS at
its maximum VBR does not limit it). With the TVS at its minimum VBR
(31.1 V, and 30.0 V at -10 C) the clamp then conducts on every RF cycle
(7 mA mean, 0.26 W at 0 deg): continuous conduction, distortion and TVS
heating. No single TVS fits: the window between the normal VSWR 2 peak
(36 V) and BVDSS (40 V, 38 V with margin) is smaller than the VBR spread
plus temperature drift of any standard part (SMBJ30A: 33.3-36.8 V, 38.5 V
at 70 C, then more than 40 V at a fault current).
Arrangement now: the clamp node is a peak detector of both drains (ES1D
charge, bleed resistor). The bleed is a divider, 200 kohm + 18.7 kohm,
0.1 %: PA_CLAMP_SNS = PA_CLAMP x 0.08551. A comparator (LM339 U3, sheet
04) trips the fault latch when PA_CLAMP_SNS > PA_OVP_REF (REF3325,
2.500 V, sheet 04): PA_CLAMP > 29.24 V nominal. The TVS stays as the fast
clamp for a load step (it acts in nanoseconds, the trip in microseconds:
bench_pa_clamp "detect"). Thus the clamp cannot conduct continuously:
the PA trips first.
HOLD CAPACITOR (system simulation finding P7, 2026-12-11): without it
the only capacitance on PA_CLAMP was the TVS junction (500 pF at 0 V,
about 120 pF at 30 V) and the ES1D junctions. The node did not hold
the peak: at 0 dBFS on 20 m it swung 23.8-34.9 V in every RF period and
PA_CLAMP_SNS settled at the MEAN (2.19 V = 25.6 V), so the trip never
fired while the SMBJ28A clamped every period. Now 2.2 nF C0G 100 V
(CC0805JKNPO0BN222) holds the peak: ripple from the bleed
(0.13 mA x 70 ns / 2.2 nF) below 5 mV, coupling of the drain swing
through the ES1D junction (15 pF) about 15 / 2215 = 0.7 %; the hold
time constant 218.7 kohm x 2.2 nF = 0.48 ms. The ES1D recovery charge
is TT x IF with only the bleed current flowing in steady state, so it
does not discharge the node. The TVS still clamps a load step in
nanoseconds (the capacitor adds charge, not delay).
bench_pa_clamp "rf" checks the trip with real RF (6 m, VSWR 2, eight
load phases, and a matched load).

TRIP WINDOW (review finding of 2026-12-10, second review): the trip must
be above the normal clamp node (27.9 V: matched load, 15 V, 6 m,
bench_pa_chain) and below the TVS conduction (SMBJ28A VBR minimum 30.0 V
at -10 C), target 28.3-29.8 V over all tolerances. The first divider
(1 Mohm / 36 kohm, 1 %) against PA_OC_TH (22 k / 10 k from PA_3V3) gave
28.0-31.4 V: nuisance trips at the low corner, TVS conduction before the
trip at the high corner. Tolerance stack now (board -10 to +70 C, so
45 K from 25 C):
  REF3325 initial +-0.15 %, drift 30 ppm/K x 45 K    +-0.285 %
  LM339 input offset +-9 mV (full range) / 2.5 V     +-0.36 %
  divider ratio, 0.1 % parts: (1 - 0.0855) x 0.2 %   +-0.183 %
  divider ratio drift, +-25 ppm/K each, 45 K         +-0.206 %
  sum                                               +-1.034 %
  LM339 input bias current, 0-250 nA out of the pin into 17.1 kohm
  (200 k || 18.7 k): 0 to +4.3 mV at PA_CLAMP_SNS, trip lower by
  0 to 0.17 %
  nominal 2.5 x 218.7 / 18.7 = 29.24 V; high 29.24 x 1.01034 = 29.54 V;
  low 29.24 x (1 - 0.01034 - 0.0017) = 28.89 V. Window 28.89-29.54 V:
  1.0 V above the normal 27.9 V, 0.46 V below the TVS at -10 C.
The divider (218.7 kohm) also is the bleed: 0.13 mA at 29 V, 3.9 mW.
The top resistor sees up to 37 V (TVS clamp at 3 A): 0603 thin film,
75 V rating.
Normal margin: matched load, 13.8 V: clamp node 23.6-26.5 V
(bench_pa_chain); at 15 V about 1.4 V more (27.9 V on 6 m).
FIRMWARE RULE (CONNECTIONS.md 6, DECISIONS.md 6.2): the firmware folds
back the drive with the measured reflected power and PA_VIN so that the
drain peak stays below the trip; at VSWR 2 full power is not available
on all load phases (36 V drain peak at 15 V, 6 m). Recommended: full
15 W up to VSWR 1.5; above, reduce power; at PA_VIN above 14.0 V reduce
the 15 W limit by the same ratio (drain peak = PA_VIN + swing).

Sources: PD55015-E Doc ID 12596 Rev 3 (Tables 2, 4, Fig. 3, 4, Table 10),
AN1294 (land pattern, footprint xqsdr:ST_PowerSO-10RF_Formed_Lead),
Bourns SRP1265A, Littelfuse SMBJ, DECISIONS.md 6 and 6.1.
"""
from board import sheet, write
import pa_common as P

s, b = sheet("03_final")

L_FB = P.fields("LQW2UASR56G00L", P.sim("LQ", "1=1 2=2", "L=560n RS=0.5 CP=0.3p"))
CHOKE = P.fields("SRP1265A-150M", P.sim("SRP1265A_150", "1=1 2=2"))

for n in (1, 2):
    gn, g, d, df, bias = f"PA_GN_{n}", f"PA_G_{n}", f"PA_D_{n}", f"PA_DF_{n}", f"PA_BIAS_{n}"
    P.c(b, "100nF", "PA_GDRV", gn)
    P.r(b, "2.2", gn, g)
    P.r(b, "22", gn, bias)
    P.dec(b, bias, ["100nF", "1nF"])
    # feedback
    P.c(b, "10nF", d, f"PA_FB_{n}")
    P.r(b, "560", f"PA_FB_{n}", f"PA_FBL_{n}", pkg="1206")
    P.r(b, "560", f"PA_FB_{n}", f"PA_FBL_{n}", pkg="1206")
    b.two("L", "560nH", f"PA_FBL_{n}", gn, fp="xqsdr:L_1008_2520Metric_Murata_LQW2UA", fields=L_FB)
    # device
    b.ic("xqsdr:PD55015-E", "PD55015-E", {"1": g, "2": d, "3": "GND"}, prefix="Q",
         fp="xqsdr:ST_PowerSO-10RF_Formed_Lead",
         fields=P.fields("PD55015-E", P.sim("PD55015", "2=D 1=G 3=S")))
    # drain feed and decoupling of the feed node
    b.two("L", "15uH", df, d, fp="Inductor_SMD:L_Bourns_SRP1245A", fields=CHOKE)
    P.dec(b, df, ["1uF", "100nF", "10nF"])
    # DC block to the filter bank
    P.c(b, "100nF/100V", d, "PA_RF_OUT")
    P.c(b, "100nF/100V", d, "PA_RF_OUT")
    # clamp diode
    b.two("D", "ES1D", "PA_CLAMP", d, fp="Diode_SMD:D_SMA",
          fields=P.fields("ES1D", P.sim("ES1D", "1=K 2=A")))

b.two("D", "SMBJ28A", "PA_CLAMP", "GND", lib_id="Device:D_Zener", fp="Diode_SMD:D_SMB",
      fields=P.fields("SMBJ28A", P.sim("SMBJ28A", "1=K 2=A")))
# Peak-detector hold capacitor (system review P7, docstring "HOLD CAPACITOR")
P.c(b, "2.2nF/100V", "PA_CLAMP")
# bleed and drain over-voltage sense divider (trip comparator on sheet 04):
# 0.1 % parts, trip 29.24 V nominal, 28.89-29.54 V worst case (docstring)
P.r_prec(b, "200k", "PA_CLAMP", "PA_CLAMP_SNS")
P.r_prec(b, "18.7k", "PA_CLAMP_SNS", "GND")
P.c(b, "100pF", "PA_CLAMP_SNS")             # 1.7 us with 17.1 kohm

P.check_missing()
write(s)
print("03_final:", len(b.parts), "parts")
