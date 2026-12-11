#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 06: wideband receive converter.

Signal path (CONNECTIONS.md section 5; review round 3 changes marked R3):
  RF_WB_RX_IN (SMA, bias-tee) - DC block - ESD (WBRX_PROT) - 0 ohm
  compensation position (R3 m3) - limiter (WBRX_LIM)
  - LNA1 PGA-103+ with PE42420 bypass pair - RF_WB_LNA1_OUT
  - LNA2 (330 MHz 5th-order high-pass + TQL9092, R3 M7) with PE42420
    bypass pair - RF_WB_LNA2_OUT
  - loop-back select PE42420 (R3 M5; RF2 = RF_WB_LOOP from the sheet 07 tap)
  - RF_WB_SB_IN - PE42420 (WBRX_WIDE_SEL) - SKY13418 - 8 arms - SKY13418
    - PE42420 - RF_WB_SB_OUT, or the wide path (2026-12-11): the two
    PE42420 RF2 ports - wide filter 50 MHz - 4 GHz (calc/wb_wide.json)
  - limiter (2 x BAT15-04W) - 3 dB pi pad (300 / 18 / 300 ohm)
  - RF_WB_MIX_RF - TCM1-83X+ balun - LTC5510 (LO from RF_LO1)
  - TC4-1W-7ALN+ 4:1 (R3 M2) - IF_RX - IF amplifier PHA-13LN+ (R3 M1)
    - pi-pad position - IF_RX_PRE - PE42420 - IF band-pass 45-75 MHz (IF 60)
    or 125-155 MHz (IF 140, DECISIONS.md 14) - PE42420 - IF_RX_BPF - 0 ohm
    (U.FL test port position) - IF_RX_AMP

Interface to sheet 04 (ADC): IF_RX_AMP is a 50 ohm single-ended source (the
output of the selected IF band-pass through the PE42420). Sheet 04
terminates it in 50 ohm (ADC channel B full scale +10.0 dBm at IF_RX_AMP)
and makes ADC_VINB_P/N. The IF band-pass filters are the last stage before
the ADC (R3 M1): no wideband amplifier noise folds into the 80 MSPS output.
Gain to IF_RX_AMP (calc/wb_filters.py --cascade-only, with the 3 dB mixer
pad and, since 2026-12-11, the bank / wide PE42420 pair): 37.8 dB at
141.5 MHz (ADC clips at -27.8 dBm input); 435 MHz 57.7 dB with LNA1 + LNA2
(clip -47.7 dBm), 33.8 dB with LNA1 only; 41-44 dB at 1.2-1.7 GHz,
38-40 dB at 2.3-2.48 GHz. Wide path (wb_filters.json rx_wide): 39-42 dB at
50-300 MHz, 62 / 53 / 46 / 43 dB at 0.435 / 1 / 2.44 / 4 GHz, NF 1.4-4.2 dB.

Sources and values:
  - Bias-tee: TPS2553 (TI SLVS841) from V5P6, RILIM 86.6 kohm (271 / 306 /
    347 mA, CONNECTIONS.md section 2), EN 100 kohm pull-down (off at
    power-up), FAULT open drain with 10 kohm pull-up to 3V3_D. Choke Coilcraft
    4310LC-132KEC (Doc 878-1: 1.3 uH, 2.7 A, SRF 235 MHz; flat high impedance
    to 6 GHz). SMF6.0A TVS on the supply side of the choke (VRWM 6.0 V >
    5.6 V). The bias-tee must be off during WB transmit (FPGA rule).
  - DC block 1 nF C0G (1.2 ohm at 135 MHz, ESL 0.35 nH: 5 ohm at 2.4 GHz).
  - ESD: PESD5V0C1BSF (0.2 pF, 5 V, bidirectional) after the DC block (no DC
    there; the 5.6 V bias would exceed its 5 V stand-off on the connector
    side). Limiter: Infineon BAT15-04W series pair (data sheet v1.0
    2018-06-30: pin 1 anode D1, pin 3 cathode D1 = anode D2, pin 2 cathode
    D2; 0.3 pF per diode, low barrier): pin 3 on the line, pins 1 and 2 to
    GND gives two diodes in anti-parallel; it clamps near +3 dBm. PGA-103+
    input abs max +21 dBm. (SMS7621-005LF was the first choice: JLC stock 0.)
  - PGA-103+ (Mini-Circuits REV. A): TB-761-103+ low-frequency stabilisation
    network at pin 1 (data sheet Fig. 2b): 620 nH + 150 ohm + 330 pF in
    series to GND. 620 nH is not stocked at JLC (LQW2UASR62: 4 pcs): 560 nH
    LQW2UAS is used (network resonance 11.7 MHz instead of 11.1 MHz, Q 0.29:
    no change of the damping). Bias (LNA1) through 68 nH LQW18AN_80 (SRF
    2.38 GHz) and 330 nH LQW2UAS (R3 m2: 68 nH alone is 61 ohm at 143 MHz;
    330 nH: 450 mA, 1.05 ohm) plus a 600 ohm ferrite bead
    (BLM15PX601SN1D, 900 mA) from 5V0_LNA.
  - PE42420 (DOC-89737-6.02): one FPGA line per pair (1.8 V bank 6) gives
    CTRL1; a 74LVC1G04 on 1V8_D gives CTRL2 = NOT CTRL1, so the unsupported
    state "both high" cannot occur. 1 kohm in series at each control pin
    (CONNECTIONS.md 3.2). 100 kohm pull-up: LNA in the path when the FPGA
    does not drive the line. VDD 3V3_A, 100 nF + 22 pF (evaluation board).
  - SKY13418 (201712F): V1-V3 from bank 6 (1.8 V; abs max 3.0 V), 1 kohm at
    each pin, 100 kohm pull-down on each line, VDD 3V3_A + 100 pF.
  - Wide path (user decision 2026-12-11; no 6 GHz, no wideband TX arm):
    a PE42420 pair around the SKY13418 bank. RF1 = bank (SKY13418 ANT
    ports, nets WBRX_BANK_I / WBRX_BANK_O), RF2 = wide filter
    (WBRX_WIDE_I / WBRX_WIDE_O). Filter: calc/wb_wide.py (high-pass with
    traps below 30 MHz, low-pass above 4 GHz; values and parts from
    calc/wb_wide.json). The converter then receives 50 MHz - 4 GHz
    without gaps; the image (f -+ 2 IF) is in the pass band of the wide
    filter, so the image rejection is only the LNA gain slope (0-6 dB) and,
    for 100-170 MHz with low-side LO, the high-pass (image below 50 MHz).
    Signals at the IF (45-75 or 125-155 MHz) at the antenna feed through
    the LTC5510 (23-40 dB RF-to-IF isolation). The software removes images
    and feed-through with two LO settings (dual-LO scan,
    firmware/NOTES.md 3.12).
    Control: WBRX_WIDE_SEL from a 3.3 V bank (bank 3, ball R16, the ball
    freed from P1 EXP_IO18). PE42420 DOC-89737-6 Table 3: VIH 1.17-3.6 V,
    VIL -0.3-0.6 V; Table 4: VCTRL abs max -0.3 / +3.6 V, not referred to
    VDD. LVCMOS33 high is 3.135-3.465 V (VCCIO 3.3 V +-5 %): inside VIH
    max and abs max, so no divider. CTRL2 = WBRX_WIDE_SEL (3.3 V logic),
    CTRL1 = NOT WBRX_WIDE_SEL from a 74LVC1G04 on 1V8_D (inputs 5.5 V
    tolerant at any VCC, SCES214: VI -0.5..6.5 V; 1.8 V output > VIH 1.17 V).
    1 kohm in series at each control pin (3V3_D can be up while 3V3_A, the
    PE42420 VDD, is off: CONNECTIONS.md 3.2; ICTRL <= 12 uA gives 12 mV).
    100 kohm pull-down: before the FPGA is configured CTRL1 high, CTRL2
    low = RF1 = bank path (Table 5). Only in the state "both high" (not
    supported) could the inverter fail: it cannot occur (CTRL1 = NOT
    CTRL2). Cost on the bank path: two PE42420 after the LNAs (0.35-0.8 dB
    each, Table 1), about 0.1 dB of noise figure with LNA1 on
    (calc/wb_filters.py rx_cascade).
  - Sub-band arms: calc/wb_filters.json (calc/wb_filters.py). SAW arms have
    the data sheet shunt matching inductor at each port (RSFP2312E 4.3 nH,
    KH-SAWF244A 18 nH). Port map: see ARMS_RX in calc/wb_filters.py.
  - LTC5510 (5510fa): DC1984A circuit (Figure 2, 44 MHz IF column):
    TCM1-83X+ 1:1 at the input, TC4-1W-7ALN+ 4:1 at the output (DC1984A T2;
    VCC through the secondary centre tap, 64 mA of 150 mA; R3 M2: the
    1:1 balun gave the IF filters about 200 ohm),
    C3 0.9 pF across IN+/IN-, LGND to GND through a 0 ohm position (L3),
    IADJ open (fOUT < 1200 MHz, Table 7), TEMP open, TP to GND.
    EN to the mixer supply WBRX_MIX_VCC through 10 kohm: the 5V0_IF LDO
    enable switches the mixer (CONNECTIONS.md 3.2; the FPGA never drives
    EN), and EN can never be above the VCC pins (5510fa p.22). LO:
    single-ended, RF_LO1 through 1 nF to LO+, LO- to GND through 1 nF.
  - Supply ramp (5510fa p.23 "Supply Voltage Ramping": ramp time > 1 ms
    recommended, <= 20 V/ms): Figure 17 network. WBRX_MIX_VCC (VCC pins,
    output transformer centre tap, EN pull-up) comes from 5V0_IF through
    1 ohm with
    220 uF to GND (wb_common.mix_soft_start). The TPS7A2050 current limit
    (0.36-0.73 A, foldback to 0.16 A) charges 220 uF (-20 %: 176 uF)
    and the 2 x 47 uF at the LDO (about 47 uF at 5 V): 10-90 % in
    >= 223 uF x 4 V / 0.73 A = 1.2 ms at the maximum current limit;
    bench_power.py (typical models): 5.2 ms, 0.76 V/ms. 1 ohm x 113 mA =
    0.11 V drop: VCC >= 4.82 V (5 V mode 4.5-5.3 V).
  - IF band-pass: calc/filters_final.json key "if_rx_bpf" (calc/final.py)
    for IF 60 MHz; calc/wb_filters.json "if_rx_bpf140" for IF 140 MHz (the
    bands 1240-1300, 1525-1635, 1670-1710 MHz). PE42420 (20 MHz-6 GHz) pair,
    one FPGA line WBRX_IF_SEL (bank 6) + 74LVC1G04. Note: the PE42420
    negative-voltage generator spurs are <= -110 dBm in 20-100 MHz (data
    sheet p.7); the switches are now after the IF amplifier: the spurs
    are about 4 dB of loss below -110 dBm at the ADC input, about
    -124 dBFS.
  - IF amplifier (R3 M1): PHA-13LN+ (REV. A: 24.0 / 22.8 dB at 20 / 250
    MHz, NF 0.9-1.2 dB, P1dB +23 / +24.4 dBm, OIP3 +40.2 dBm) in front of
    the IF filters, TB-969 circuit (1500 ohm + 1 nF feedback), bias 1 uH
    LQW2UAS (370 mA, 1.75 ohm) + bead from 5V0_IF. Full scale needs
    +12.4 dBm (IF 60) / +14.5 dBm (IF 140) at its output (filter and switch
    loss), 8.5-11.6 dB below P1dB; two tones at -6 dBFS: IM3 about -63 to
    -68 dBc (PGA-103+ at IF 140: P1dB +20 dBm, about -56 dBc). 5V0_IF
    load: LTC5510 113 + PHA-13LN+ 162 = 275 mA max, 92 % of the TPS7A2050
    rating (CONNECTIONS.md section 2).
"""
import json
import os

from board import sheet, write, HERE
from blocks import FP_C, FP_L0603
import wb_common as W
import conv_common as V

s, b = sheet("06_wb_rx")
W.wide_refs(b)
WB = W.load_wb()


# ---------------------------------------------------------------- helpers
def pe42420(rfc, rf1, rf2, c1, c2):
    W.ic(b, "PE42420", {"8": rfc, "3": rf1, "13": rf2, "17": c1, "16": c2, "20": "3V3_A",
                        **{p: "GND" for p in ("18", "19", "11", "12", "14", "15", "1", "2",
                                              "4", "5", "6", "7", "9", "10", "21")}})
    W.c(b, "100nF", "3V3_A", "GND")
    W.c(b, "22pF", "3V3_A", "GND")


def bypass_pair(tag, rf_in, rf_out, sel, amp_in, amp_out, rf2_in=None, rf2_out=None):
    """Two PE42420: RF1 = amplifier path, RF2 = bypass line (or a second
    path rf2_in -> rf2_out)."""
    byp = f"{tag}_BYP"
    pe42420(rf_in, amp_in, rf2_in or byp, f"{tag}_C1A", f"{tag}_C2A")
    pe42420(rf_out, amp_out, rf2_out or byp, f"{tag}_C1B", f"{tag}_C2B")
    W.ic(b, "INV", {"1": "NC", "2": sel, "3": "GND", "4": f"{tag}_SELN", "5": "1V8_D"})
    W.c(b, "100nF", "1V8_D", "GND")
    W.r(b, "100k", sel, "1V8_D")
    for x in ("A", "B"):
        W.r(b, "1k", sel, f"{tag}_C1{x}")
        W.r(b, "1k", f"{tag}_SELN", f"{tag}_C2{x}")


def pga103_stage(tag, rf_in, rf_out, rail, choke, choke2=None):
    """PGA-103+ with input/output DC blocks, TB-761 network, bias choke.
    choke2: second choke section between the first choke and the bead
    (review round 3 m2: 68 nH is only 61 ohm at 143 MHz)."""
    g, d = f"{tag}_G", f"{tag}_D"
    W.c(b, "1nF", rf_in, g)
    W.ic(b, "PGA103", {"1": g, "3": d, "2": "GND"})
    # TB-761 low-frequency stabilisation network (data sheet Fig. 2b)
    W.lpart(b, "560nH_1008", g, f"{tag}_S1", value="560nH")
    W.r(b, "150", f"{tag}_S1", f"{tag}_S2")
    W.c(b, "330pF", f"{tag}_S2", "GND")
    # bias feed: RF choke, then bead, then the decoupled rail
    if choke2:
        W.lpart(b, choke, d, f"{tag}_D2")
        W.lpart(b, choke2, f"{tag}_D2", f"{tag}_B")
    else:
        W.lpart(b, choke, d, f"{tag}_B")
    W.fb(b, f"{tag}_B", f"{tag}_V")
    W.c(b, "100pF", f"{tag}_B", "GND")
    W.c(b, "100nF", f"{tag}_V", "GND")
    W.c(b, "1uF", f"{tag}_V", "GND")
    W.r(b, "0", f"{tag}_V", rail)
    W.c(b, "1nF", d, rf_out)


def pha13_stage(tag, rf_in, rf_out, rail):
    """PHA-13LN+ (REV. A, TB-969-13LN+ circuit, page 4) as the IF amplifier:
    1500 ohm + DC block feedback from pin 3 to pin 1, bias choke 1 uH, bead,
    1 nF DC blocks (3.5 ohm at 45 MHz; the TB-969 2.2 uF are for 1 MHz)."""
    g, d = f"{tag}_G", f"{tag}_D"
    W.c(b, "1nF", rf_in, g)
    W.ic(b, "PHA13", {"1": g, "3": d, "2": "GND"})
    b.two("R", "1.5k", d, f"{tag}_FB")
    W.c(b, "1nF", f"{tag}_FB", g)
    W.lpart(b, "1uH_1008", d, f"{tag}_B", value="1uH")
    W.fb(b, f"{tag}_B", f"{tag}_V")
    W.c(b, "100pF", f"{tag}_B", "GND")
    W.c(b, "100nF", f"{tag}_V", "GND")
    W.c(b, "1uF", f"{tag}_V", "GND")
    W.r(b, "0", f"{tag}_V", rail)
    W.c(b, "1nF", d, rf_out)


def pi_pad(n1, n2, shunt=None, series="0"):
    """Pi attenuator position. Default: series 0 ohm fitted, shunts (300 ohm)
    not fitted. shunt/series: fitted pad values."""
    W.r(b, series, n1, n2)
    W.r(b, shunt or "300", n1, "GND", dnp=shunt is None)
    W.r(b, shunt or "300", n2, "GND", dnp=shunt is None)


# ---------------------------------------------------------------- input, bias-tee
b.ic("Connector:Conn_Coaxial", "SMA", {"1": "RF_WB_RX_IN", "2": "GND"},
     prefix="J", fp=W.FP_SMA, sim=False)
b.ic("xqsdr:TPS2553DBV", "TPS2553DBVR",
     {"1": "V5P6", "3": "WBRX_BT_EN", "6": "WBRX_BT_FEED", "4": "WBRX_BT_FAULT_N",
      "5": "WBRX_BT_ILIM", "2": "GND"},
     fp="Package_TO_SOT_SMD:SOT-23-6",
     fields={"LCSC": "C55266", "MPN": "TPS2553DBVR", "Sim.Device": "SUBCKT",
             "Sim.Library": W.LIB, "Sim.Name": "TPS2553",
             "Sim.Pins": "1=IN 3=EN 2=GND 4=FAULT 5=ILIM 6=OUT"})
W.r(b, "86.6k", "WBRX_BT_ILIM", "GND")
W.r(b, "100k", "WBRX_BT_EN", "GND")
W.r(b, "10k", "WBRX_BT_FAULT_N", "3V3_D")
W.dec(b, "V5P6", ["100nF", "1uF"])
W.dec(b, "WBRX_BT_FEED", ["100pF", "1nF", "1uF"])
b.two("D", "SMF6.0A", "WBRX_BT_FEED", "GND", fp="Diode_SMD:D_SOD-123F",
      fields={"LCSC": "C123790", "MPN": "SMF6.0A"})
b.two("L", "1.3uH", "WBRX_BT_FEED", "RF_WB_RX_IN", fp="xqsdr:L_Coilcraft_4310LC",
      fields={"LCSC": "C19191634", "MPN": "4310LC-132KEC"})
W.c(b, "1nF", "RF_WB_RX_IN", "WBRX_PROT")
b.ic("Device:D_TVS", "PESD5V0C1BSF", {"1": "WBRX_PROT", "2": "GND"}, prefix="D",
     fp="Diode_SMD:Nexperia_DSN0603-2_0.6x0.3mm_P0.4mm",
     fields={"LCSC": "C477955", "MPN": "PESD5V0C1BSFYL"}, sim=False)
# Input shunt capacitance (review round 3 m3): ESD 0.2 pF, limiter about
# 0.3-0.6 pF, PE42420 RFC, pads: about 0.8 pF at the input, RL 10.8 dB and
# 0.37 dB mismatch loss at 2.4 GHz. Compensation: a series inductance
# L = Z0^2 x C = 2 nH between the ESD diode and the limiter makes a 50 ohm
# C-L-C section (cut-off near 8 GHz). The 0402 position below is 0 ohm
# (fitted); the openEMS model of the input layout (calc/em) sets the value:
# a 2.0-2.4 nH LQW15AN (2.4 nH C412266 is on the board) or a narrow trace.
W.r(b, "0", "WBRX_PROT", "WBRX_LIM")
b.ic("Device:D_Dual_Series_AKC", "BAT15-04W", {"1": "GND", "2": "GND", "3": "WBRX_LIM"},
     prefix="D", fp="Package_TO_SOT_SMD:SOT-323_SC-70",
     fields={"LCSC": "C5380972", "MPN": "BAT1504WH6327XTSA1"}, sim=False)

# ---------------------------------------------------------------- LNA1 + bypass
bypass_pair("WBRX_L1", "WBRX_LIM", "RF_WB_LNA1_OUT", "WBRX_L1_SEL", "WBRX_L1_IN", "WBRX_L1_O")
pga103_stage("WBRX_L1", "WBRX_L1_IN", "WBRX_L1_O", "5V0_LNA", "68nH_0603", "330nH_1008")
W.c(b, "10uF", "5V0_LNA", "GND")

# ---------------------------------------------------------------- LNA2 + bypass
# Follow-up to DECISIONS.md 14: LNA2 is a Qorvo TQL9092 (20.4-21.2 dB from
# 1.0 to 2.6 GHz, NF 0.65 dB typ, OIP3 +37 dBm, P1dB +19 dBm, 5 V 65 mA)
# IN FRONT of the sub-band switch, so the sub-band loss (up to 8.6 dB for
# the SAW pairs) no longer adds to the noise figure.
# Review round 3 M7: LNA2 also runs at 430-440 MHz (WBRX_L2_SEL high for
# RF7 and the GHz arms, low = bypass for 135-148 MHz). The high-pass in
# front of it is now a 5th-order 330 MHz Butterworth (C-L-C-L-C: 15 pF /
# 15 nH / 5.1 pF / 15 nH / 15 pF; calc/wb_filters.py HP_IL with the part
# models and parasitics: 0.50 dB at 435 MHz, 0.10 dB at 1.24-2.48 GHz,
# 35 dB at 145 MHz, 52 dB at 100 MHz). The 0.9 GHz 3rd-order filter gave
# 19 dB loss at 435 MHz. Its last capacitor is the TQL9092 input DC block.
# 435 MHz is below the 0.6-4.2 GHz range of the TQL9092 data sheet (Rev E:
# "can operate down to 600 MHz", "unconditionally stable"; S21 23.2 dB at
# 0.6 GHz and rising, estimate 24.5 dB at 435 MHz): bring-up check.
# Evaluation board circuit: 18 nH choke (0603) to VDD at RF Out, 100 pF
# output DC block, 5.1 kohm VDD to Vbias (65 mA), Shut Down to GND. 18 nH
# alone is 49 ohm at 435 MHz (1 dB loss): a second section 220 nH
# LQW18AN (SRF 1.2 GHz min; 692 ohm at 435 MHz; above its SRF it is
# capacitive, -j1100 ohm at 2.4 GHz, in series with the 18 nH: no series
# resonance below 4 GHz).
bypass_pair("WBRX_L2", "RF_WB_LNA1_OUT", "RF_WB_LNA2_OUT", "WBRX_L2_SEL", "WBRX_L2_IN",
            "WBRX_L2_O")
HP5 = [("C", "15pF", "GJM1555C1H150FB01D", "C441742"), ("L", "15nH", "LQW15AN15NG80D", "C668460"),
       ("C", "5.1pF", "GJM1555C1H5R1WB01D", "C437506"), ("L", "15nH", "LQW15AN15NG80D", "C668460"),
       ("C", "15pF", "GJM1555C1H150FB01D", "C441742")]
node, k = "WBRX_L2_IN", 0
for kind, val, mpn, code in HP5:
    if kind == "C":
        k += 1
        nxt = "WBRX_L2_G" if k == 3 else f"WBRX_L2_HP{k}"
        b.two("C", val, node, nxt, fp=FP_C, fields={"LCSC": code, "MPN": mpn})
        node = nxt
    else:
        b.two("L", val, node, "GND", fp=W.FP_L0402, fields={"LCSC": code, "MPN": mpn})
b.ic("xqsdr:TQL9092", "TQL9092", {"2": "WBRX_L2_G", "7": "WBRX_L2_D", "1": "WBRX_L2_VB",
                                  "6": "GND", "3": "NC", "4": "NC", "5": "NC", "8": "NC",
                                  "9": "GND"},
     fp="Package_DFN_QFN:DFN-8-1EP_2x2mm_P0.5mm_EP0.8x1.6mm",
     fields={"LCSC": "C415716", "MPN": "TQL9092", "Sim.Device": "SUBCKT",
             "Sim.Library": W.LIB, "Sim.Name": "TQL9092",
             "Sim.Pins": "2=RFIN 7=RFOUT 1=VBIAS 6=SD 9=GND"})
W.r(b, "5.1k", "WBRX_L2_V", "WBRX_L2_VB")
W.lpart(b, "18nH_0603", "WBRX_L2_D", "WBRX_L2_D2", value="18nH")
W.lpart(b, "220nH_0603", "WBRX_L2_D2", "WBRX_L2_B", value="220nH")
W.fb(b, "WBRX_L2_B", "WBRX_L2_V")
W.c(b, "100pF", "WBRX_L2_B", "GND")
W.dec(b, "WBRX_L2_V", ["100nF", "1uF"])
W.r(b, "0", "WBRX_L2_V", "5V0_LNA")
W.c(b, "100pF", "WBRX_L2_D", "WBRX_L2_O")

# ---------------------------------------------------------------- sub-band bank
# Loop-back select (review round 3 M5): PE42420, RFC = RF_WB_SB_IN, RF1 =
# RF_WB_LNA2_OUT (receive), RF2 = RF_WB_LOOP (resistive tap at the WB TX
# output, sheet 07, about 30-39 dB below RF_WB_TX_OUT). WBRX_LOOP_SEL high =
# loop-back (TX -> sub-band bank -> mixer -> ADC: IQ and DAC calibration,
# DECISIONS.md 14, TIMING.md G2); low (100 kohm pull-down) = receive.
# CTRL1 = NOT sel (74LVC1G04), CTRL2 = sel. The switch is after both LNAs
# (gain >= 22 dB), so its 0.35-0.8 dB adds about 0.05 dB of noise figure;
# off-state isolation plus the tap gives more than 80 dB from the TX output
# to the bank (the antenna-to-antenna isolation of the full-duplex mode is
# far lower).
pe42420("RF_WB_SB_IN", "RF_WB_LNA2_OUT", "RF_WB_LOOP", "WBRX_LP_C1", "WBRX_LP_C2")
W.ic(b, "INV", {"1": "NC", "2": "WBRX_LOOP_SEL", "3": "GND", "4": "WBRX_LOOP_SELN",
                "5": "1V8_D"})
W.c(b, "100nF", "1V8_D", "GND")
W.r(b, "100k", "WBRX_LOOP_SEL", "GND")
W.r(b, "1k", "WBRX_LOOP_SELN", "WBRX_LP_C1")
W.r(b, "1k", "WBRX_LOOP_SEL", "WBRX_LP_C2")
ports = ["RF1", "RF2", "RF3", "RF4", "RF5", "RF6", "RF7", "RF8"]
PIN = {"RF1": "3", "RF2": "9", "RF3": "2", "RF4": "10", "RF5": "1", "RF6": "11",
       "RF7": "14", "RF8": "12"}


def sky(ant, arm_net, vnets, tag):
    nm = {"13": ant, "8": "NC", "4": "3V3_A", "15": "GND",
          "7": f"{tag}_V1", "6": f"{tag}_V2", "5": f"{tag}_V3"}
    for p in ports:
        nm[PIN[p]] = arm_net(p)
    W.ic(b, "SKY13418", nm)
    W.c(b, "100pF", "3V3_A", "GND")
    for k, v in enumerate(vnets, 1):
        W.r(b, "1k", v, f"{tag}_V{k}")


VN = ["WBRX_SB_V1", "WBRX_SB_V2", "WBRX_SB_V3"]
sky("WBRX_BANK_I", lambda p: f"WBRX_SB{p[2]}_I", VN, "WBRX_SWI")
sky("WBRX_BANK_O", lambda p: f"WBRX_SB{p[2]}_O", VN, "WBRX_SWO")
for v in VN:
    W.r(b, "100k", v, "GND")


def saw_pair(part, n_in, n_mid, n_out, match_nh):
    """Two SAW parts in series. Each outer port gets the data sheet shunt
    inductor; the junction gets one inductor of about half the value (the two
    port inductors in parallel: RSFP2312E 4.3 || 4.3 = 2.15 -> 2.4 nH,
    KH-SAWF244A 18 || 18 = 9 -> 9.1 nH, stocked values)."""
    outer = {4.3: ("4.3nH", "LQW15AN4N3G80D", "C412333"),
             18: ("18nH", "LQW15AN18NG80D", "C908004")}.get(match_nh)
    mid = {4.3: ("2.4nH", "LQW15AN2N4G80D", "C412266"),
           18: ("9.1nH", "LQW15AN9N1G80D", "C7216818")}.get(match_nh)
    fpl = "Inductor_SMD:L_0402_1005Metric"
    for a, z in ((n_in, n_mid), (n_mid, n_out)):
        b.ic("xqsdr:SAW5", part, {"1": a, "4": z, "2": "GND", "3": "GND", "5": "GND"},
             prefix="FL", fp=WB["saw"][part]["fp"],
             fields={**W.SAW_FIELDS[part], **W.SAW_SIM})
    if outer is None:            # TA1661A: 50 ohm ports, no matching parts
        return
    for n, (t, mpn, code) in ((n_in, outer), (n_mid, mid), (n_out, outer)):
        b.two("L", t, n, "GND", fp=fpl, fields={"LCSC": code, "MPN": mpn})


arms = WB["rx_bank"]
for p in ports:
    a = arms[p]
    i, o = f"WBRX_SB{p[2]}_I", f"WBRX_SB{p[2]}_O"
    if a["kind"] == "saw2":
        saw_pair(a["part"], i, f"WBRX_SB{p[2]}_M", o, WB["saw"][a["part"]]["match_nH"])
    elif a["kind"] == "lc":
        d = WB["lc"][a["design"]]
        lp, cp = W.wb_pickers(d)
        W.place_ladder(b, [tuple(x) for x in d["ladder"]], i, o, f"WBRX_SB{p[2]}", lp, cp)
    else:                                    # spare port: pads only
        W.r(b, "0", i, o, dnp=True)

# ---------------------------------------------------------------- wide path (2026-12-11)
# PE42420 pair: RF1 = sub-band bank, RF2 = wide filter (docstring "Wide
# path"). WBRX_WIDE_SEL low (100 kohm pull-down, also before configuration)
# = bank: CTRL1 = NOT sel (74LVC1G04 on 1V8_D) high, CTRL2 = sel low.
pe42420("RF_WB_SB_IN", "WBRX_BANK_I", "WBRX_WIDE_I", "WBRX_WD_C1A", "WBRX_WD_C2A")
pe42420("RF_WB_SB_OUT", "WBRX_BANK_O", "WBRX_WIDE_O", "WBRX_WD_C1B", "WBRX_WD_C2B")
W.ic(b, "INV", {"1": "NC", "2": "WBRX_WIDE_SEL", "3": "GND", "4": "WBRX_WIDE_SELN",
                "5": "1V8_D"})
W.c(b, "100nF", "1V8_D", "GND")
W.r(b, "100k", "WBRX_WIDE_SEL", "GND")
for x in ("A", "B"):
    W.r(b, "1k", "WBRX_WIDE_SELN", f"WBRX_WD_C1{x}")
    W.r(b, "1k", "WBRX_WIDE_SEL", f"WBRX_WD_C2{x}")


def wide_pickers(entry):
    """Part pickers for calc/wb_wide.json (components in ladder order)."""
    it = iter(entry["components"])
    fps = {"0402": W.FP_L0402, "0603": FP_L0603}

    def nxt(kind, v, key, scale):
        c0 = next(it)
        if c0["type"] != kind or abs(c0[key] * scale - v) > 0.01 * v:
            raise SystemExit(f"wb_wide.json component order: {c0} is not {kind} {v}")
        return c0

    def lpick(v):
        c0 = nxt("L", v, "value_nH", 1e-9)
        return W._fmt_l(v), {"LCSC": c0["jlc"], "MPN": c0["mpn"]}, fps[c0["size"]]

    def cpick(v):
        c0 = nxt("C", v, "value_pF", 1e-12)
        return W._fmt_c(v), {"LCSC": c0["jlc"], "MPN": c0["mpn"]}, FP_C
    return lpick, cpick, it


WIDE = json.load(open(os.path.join(W.CALC, "wb_wide.json")))
if not WIDE["report"]["pass_mc"]:
    raise SystemExit("calc/wb_wide.json: the wide filter does not meet its Monte Carlo mask")
lp, cp, rest = wide_pickers(WIDE)
W.place_ladder(b, [tuple(x) for x in WIDE["ladder"]], "WBRX_WIDE_I", "WBRX_WIDE_O",
               "WBRX_WF", lp, cp)
if list(rest):
    raise SystemExit("calc/wb_wide.json: components not placed")

# ---------------------------------------------------------------- mixer input protection
# LTC5510 IN+/IN- absolute maximum +15 dBm (5510fa). A strong in-band signal
# saturates the last LNA (PGA-103+ P1dB 20-22.5 dBm, TQL9092 +19 dBm, Psat
# estimated 2 dB higher): up to +18.1 dBm reaches RF_WB_SB_OUT (RF8, 138
# MHz; calc/wb_filters.py mixer_in_max). Limiter (two BAT15-04W, two diodes
# in series for each polarity, pin 3 open) + 3 dB pi pad: +11.0 dBm worst
# case at the mixer (design limit +13 dBm). Compression 0.07 dB at +5 dBm,
# so the limiter is clean below the mixer P1dB (+11 dBm) region that the
# receiver uses. Noise figure cost: calc/wb_filters.py --cascade-only.
for a, k in (("RF_WB_SB_OUT", "GND"), ("GND", "RF_WB_SB_OUT")):
    b.ic("Device:D_Dual_Series_AKC", "BAT15-04W", {"1": a, "2": k, "3": "NC"},
         prefix="D", fp=V.PAIR_FP["BAT15"], fields=dict(V.PAIR_FIELDS["BAT15"]))

# ---------------------------------------------------------------- mixer
pi_pad("RF_WB_SB_OUT", "RF_WB_MIX_RF", "300", "18")
W.ic(b, "TCM1", {"3": "RF_WB_MIX_RF", "2": "GND", "5": "WBRX_MIX_TP", "4": "WBRX_MIX_TN",
                 "1": "NC", "6": "NC"})
W.c(b, "1nF", "WBRX_MIX_TP", "WBRX_MIX_INP")
W.c(b, "1nF", "WBRX_MIX_TN", "WBRX_MIX_INN")
b.two("C", "0.9pF", "WBRX_MIX_INP", "WBRX_MIX_INN", fp=FP_C,
      fields={"LCSC": "C161350", "MPN": "GJM1555C1HR90WB01D"})
W.ic(b, "LTC5510", {"2": "WBRX_MIX_INP", "3": "WBRX_MIX_INN", "15": "WBRX_MIX_LOP",
                    "14": "WBRX_MIX_LON", "5": "WBRX_MIX_EN", "1": "NC", "11": "WBRX_MIX_OP",
                    "10": "WBRX_MIX_ON", "8": "NC", "6": "WBRX_MIX_VCC", "7": "WBRX_MIX_VCC",
                    "4": "WBRX_MIX_LGND", "16": "GND", "9": "GND", "12": "GND", "13": "GND",
                    "17": "GND"})
W.r(b, "0", "WBRX_MIX_LGND", "GND")                 # L3 position (DC1984A)
W.r(b, "10k", "WBRX_MIX_EN", "WBRX_MIX_VCC")
W.dec(b, "WBRX_MIX_VCC", ["10nF", "10nF", "1uF", "10uF"])
W.mix_soft_start(b, "5V0_IF", "WBRX_MIX_VCC")
W.c(b, "1nF", "RF_LO1", "WBRX_MIX_LOP")
W.c(b, "1nF", "WBRX_MIX_LON", "GND")
# Output (review round 3 M2): DC1984A T2 = TC4-1W-7ALN+ 4:1 (C7498649).
# The LTC5510 output is 201 ohm differential (5510fa p.2); the 1:1 balun
# gave the IF filters about 200 ohm in place of 50 ohm. OUT+ / OUT- to the
# secondary, VCC through the centre tap (64 mA, rating 150 mA; the windings
# replace the 1 uH chokes and the DC blocks), primary pin 6 to GND, pin 4 =
# IF_RX (50 ohm). 10 nF at the centre tap (DC1984A C8).
W.ic(b, "TC4", {"3": "WBRX_MIX_OP", "1": "WBRX_MIX_ON", "2": "WBRX_MIX_VCC", "4": "IF_RX",
                "6": "GND"})
W.c(b, "10nF", "WBRX_MIX_VCC", "GND")

# ---------------------------------------------------------------- IF amplifier
# Review round 3 M1: the IF amplifier is now in front of the IF band-pass
# filters, so the filters are the last stage before the ADC: the wideband
# noise of the amplifier (and its harmonics) no longer folds into the ADC
# output band. PHA-13LN+ (P1dB +23 to +24.4 dBm, OIP3 +40 dBm): full scale
# needs +12.4 dBm (IF 60) / +14.5 dBm (IF 140) at its output
# (calc/wb_filters.py ifamp_out_at_fs_dBm). Its input
# sees the mixer through the TC4-1W-7ALN+ (about 50 ohm resistive over
# 5-500 MHz). With a matched source its output reflection is about S22
# (-17 to -19 dB, reverse isolation 26 dB), so the reflective stop band of
# the filters (|Gamma_L| = 1) gives |Gamma_L x Gamma_out| < 0.2: no
# oscillation. (Before, the amplifier input saw the filter stop band.)
pha13_stage("WBRX_IFA", "IF_RX", "WBRX_IFA_O", "5V0_IF")
pi_pad("WBRX_IFA_O", "IF_RX_PRE")

# ---------------------------------------------------------------- IF band-pass x 2
# DECISIONS.md 14: IF 60 MHz (45-75 MHz band-pass, filters_final.json
# "if_rx_bpf") or IF 140 MHz (125-155 MHz band-pass, wb_filters.json
# "if_rx_bpf140"). A PE42420 pair selects the path: WBRX_IF_SEL high =
# IF 60 (RF1), low = IF 140 (RF2). Default (pull-up) = IF 60.
bypass_pair("WBRX_IFS", "IF_RX_PRE", "IF_RX_BPF", "WBRX_IF_SEL", "WBRX_IF60_I", "WBRX_IF60_O",
            "WBRX_IF140_I", "WBRX_IF140_O")
ent, draft = W.load_if_bpf("if_rx_bpf")
lp, cp = W.if_pickers(ent, draft)
W.place_ladder(b, [tuple(x) for x in ent["ladder"]], "WBRX_IF60_I", "WBRX_IF60_O",
               "WBRX_IFB", lp, cp)
d140 = WB["lc"]["if_rx_bpf140"]
lp, cp = W.wb_pickers(d140)
W.place_ladder(b, [tuple(x) for x in d140["ladder"]], "WBRX_IF140_I", "WBRX_IF140_O",
               "WBRX_IFC", lp, cp)

# Output to sheet 04: 0 ohm select (series) and the U.FL test port
# (BRINGUP.md M6, wb_common.ufl_port).
W.r(b, "0", "IF_RX_BPF", "IF_RX_AMP")
W.ufl_port(b, "IF_RX_BPF", "WBRX_IF_TP")

write(s)

# ---------------------------------------------------------------- FPGA nets
NETS = [
    {"net": "WBRX_SB_V1", "dir": "out", "bank_v": 1.8, "clock": False, "group": "wb_sw",
     "note": "SKY13418 V1 (RX pair), MSB; 1 kohm at each switch, 100 kohm pull-down"},
    {"net": "WBRX_SB_V2", "dir": "out", "bank_v": 1.8, "clock": False, "group": "wb_sw",
     "note": "SKY13418 V2 (RX pair)"},
    {"net": "WBRX_SB_V3", "dir": "out", "bank_v": 1.8, "clock": False, "group": "wb_sw",
     "note": "SKY13418 V3 (RX pair), LSB. 000 = RF1 (2300-2400), port map in calc/wb_filters.py ARMS_RX"},
    {"net": "WBRX_L1_SEL", "dir": "out", "bank_v": 1.8, "clock": False, "group": "wb_sw",
     "note": "LNA1 path select: high = PGA-103+, low = bypass; 100 kohm pull-up"},
    {"net": "WBRX_L2_SEL", "dir": "out", "bank_v": 1.8, "clock": False, "group": "wb_sw",
     "note": "LNA2 path select: high = TQL9092 (430 MHz and up), low = bypass "
             "(135-148 MHz); 100 kohm pull-up"},
    {"net": "WBRX_IF_SEL", "dir": "out", "bank_v": 1.8, "clock": False, "group": "wb_sw",
     "note": "IF path select: high = IF 60 MHz band-pass, low = IF 140 MHz; 100 kohm pull-up"},
    {"net": "WBRX_LOOP_SEL", "dir": "out", "bank_v": 1.8, "clock": False, "group": "wb_sw",
     "note": "TX -> RX loop-back select (PE42420 at RF_WB_SB_IN): high = loop-back from "
             "the WB TX output tap, low = receive; 100 kohm pull-down"},
    {"net": "WBRX_WIDE_SEL", "dir": "out", "bank_v": 3.3, "clock": False, "group": "wb_wide",
     "ball": "R16", "pull": "down",
     "note": "Wide path select (PE42420 pair around the RX sub-band bank): high = wide filter "
             "50 MHz - 4 GHz, low = sub-band bank; 100 kohm pull-down (bank before "
             "configuration). CTRL2 direct (3.3 V <= 3.6 V VIH max), CTRL1 via 74LVC1G04 "
             "on 1V8_D; 1 kohm at each pin. Ball R16 = former P1 EXP_IO18"},
    {"net": "WBRX_BT_EN", "dir": "out", "bank_v": 3.3, "clock": False, "group": "biastee",
     "note": "TPS2553 EN, active high, 100 kohm pull-down; must be low during WB TX"},
    {"net": "WBRX_BT_FAULT_N", "dir": "in", "bank_v": 3.3, "clock": False, "group": "biastee",
     "pull": "up", "ball": "M16",
     "note": "TPS2553 FAULT, open drain, 10 kohm pull-up to 3V3_D. Ball M16: its pair "
             "ball M15 is free (pair rule, fpga_pinmap.py; it was on the pair of WBRX_BT_EN)"},
]
os.makedirs(os.path.join(HERE, "nets"), exist_ok=True)
json.dump({"nets": NETS}, open(os.path.join(HERE, "nets", "06_wb_rx.json"), "w"), indent=1)
print("06_wb_rx:", len(b.parts), "parts", "(IF BPF DRAFT)" if draft else "")
