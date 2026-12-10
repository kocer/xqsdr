#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 06: wideband receive converter.

Signal path (CONNECTIONS.md section 5):
  RF_WB_RX_IN (SMA, bias-tee) - DC block - ESD + limiter (WBRX_PROT)
  - LNA1 PGA-103+ with PE42420 bypass pair - RF_WB_LNA1_OUT
  - LNA2 (0.9 GHz high-pass + TQL9092) with PE42420 bypass pair - RF_WB_LNA2_OUT
  - RF_WB_SB_IN - SKY13418 - 8 arms - SKY13418 - RF_WB_SB_OUT
  - limiter (2 x BAT15-04W) - 3 dB pi pad (300 / 18 / 300 ohm)
  - RF_WB_MIX_RF - TCM1-83X+ balun - LTC5510 (LO from RF_LO1)
  - TCM1-83X+ - IF_RX - PE42420 - IF band-pass 45-75 MHz (IF 60) or
    125-155 MHz (IF 140, DECISIONS.md 14) - PE42420 - IF_RX_BPF
  - IF amplifier PGA-103+ - pi-pad position - IF_RX_AMP

Interface to sheet 04 (ADC): IF_RX_AMP is a 50 ohm single-ended source
(PGA-103+ output, output return loss 14 dB at 50 MHz). Sheet 04 terminates it
in 50 ohm (ADC channel B full scale +10.0 dBm at IF_RX_AMP) and makes
ADC_VINB_P/N. PGA-103+ P1dB is +20 dBm at 50 MHz: 10 dB above full scale.
Gain to IF_RX_AMP (calc/wb_filters.py --cascade-only, with the 3 dB mixer
pad): 39.2 dB at 141.5 MHz (ADC clips at -29 dBm input), 35.3 dB at 435 MHz,
41-44 dB at 1.2-1.7 GHz, 40-42 dB at 2.3-2.48 GHz.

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
    no change of the damping). Bias through 68 nH LQW18AN_80 (SRF 2.38 GHz)
    plus a 600 ohm ferrite bead (BLM15PX601SN1D, 900 mA) from 5V0_LNA.
  - PE42420 (DOC-89737-6.02): one FPGA line per pair (1.8 V bank 6) gives
    CTRL1; a 74LVC1G04 on 1V8_D gives CTRL2 = NOT CTRL1, so the unsupported
    state "both high" cannot occur. 1 kohm in series at each control pin
    (CONNECTIONS.md 3.2). 100 kohm pull-up: LNA in the path when the FPGA
    does not drive the line. VDD 3V3_A, 100 nF + 22 pF (evaluation board).
  - SKY13418 (201712F): V1-V3 from bank 6 (1.8 V; abs max 3.0 V), 1 kohm at
    each pin, 100 kohm pull-down on each line, VDD 3V3_A + 100 pF.
  - Sub-band arms: calc/wb_filters.json (calc/wb_filters.py). SAW arms have
    the data sheet shunt matching inductor at each port (RSFP2312E 4.3 nH,
    KH-SAWF244A 18 nH). Port map: see ARMS_RX in calc/wb_filters.py.
  - LTC5510 (5510fa): DC1984A circuit (Figure 2, 44 MHz IF column) with a
    1:1 balun at the output: TCM1-83X+ in and out (30 mA DC limit: the
    output pins get VCC through 1 uH chokes, DC blocks to the balun),
    C3 0.9 pF across IN+/IN-, LGND to GND through a 0 ohm position (L3),
    IADJ open (fOUT < 1200 MHz, Table 7), TEMP open, TP to GND.
    EN to the mixer supply WBRX_MIX_VCC through 10 kohm: the 5V0_IF LDO
    enable switches the mixer (CONNECTIONS.md 3.2; the FPGA never drives
    EN), and EN can never be above the VCC pins (5510fa p.22). LO:
    single-ended, RF_LO1 through 1 nF to LO+, LO- to GND through 1 nF.
  - Supply ramp (5510fa p.23 "Supply Voltage Ramping": ramp time > 1 ms
    recommended, <= 20 V/ms): Figure 17 network. WBRX_MIX_VCC (VCC pins,
    output chokes, EN pull-up) comes from 5V0_IF through 1 ohm with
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
    sheet p.7); at the IF they are 26 dB of IF gain below the ADC full
    scale minus 110 dB, i.e. about -94 dBFS.
  - IF amplifier: PGA-103+ (26.5 dB, NF 0.5 dB, OIP3 +36.7 dBm at 50 MHz)
    with the TB-761 network; bias 1 uH LQW2UAS + bead from 5V0_IF.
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


def pga103_stage(tag, rf_in, rf_out, rail, choke):
    """PGA-103+ with input/output DC blocks, TB-761 network, bias choke."""
    g, d = f"{tag}_G", f"{tag}_D"
    W.c(b, "1nF", rf_in, g)
    W.ic(b, "PGA103", {"1": g, "3": d, "2": "GND"})
    # TB-761 low-frequency stabilisation network (data sheet Fig. 2b)
    W.lpart(b, "560nH_1008", g, f"{tag}_S1", value="560nH")
    W.r(b, "150", f"{tag}_S1", f"{tag}_S2")
    W.c(b, "330pF", f"{tag}_S2", "GND")
    # bias feed: RF choke, then bead, then the decoupled rail
    W.lpart(b, choke, d, f"{tag}_B")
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
b.ic("Device:D_Dual_Series_AKC", "BAT15-04W", {"1": "GND", "2": "GND", "3": "WBRX_PROT"},
     prefix="D", fp="Package_TO_SOT_SMD:SOT-323_SC-70",
     fields={"LCSC": "C5380972", "MPN": "BAT1504WH6327XTSA1"}, sim=False)

# ---------------------------------------------------------------- LNA1 + bypass
bypass_pair("WBRX_L1", "WBRX_PROT", "RF_WB_LNA1_OUT", "WBRX_L1_SEL", "WBRX_L1_IN", "WBRX_L1_O")
pga103_stage("WBRX_L1", "WBRX_L1_IN", "WBRX_L1_O", "5V0_LNA", "68nH_0603")
W.c(b, "10uF", "5V0_LNA", "GND")

# ---------------------------------------------------------------- LNA2 + bypass
# Follow-up to DECISIONS.md 14: LNA2 is a Qorvo TQL9092 (20.4-21.2 dB from
# 1.0 to 2.6 GHz, NF 0.65 dB typ, OIP3 +37 dBm, P1dB +19 dBm, 5 V 65 mA)
# IN FRONT of the sub-band switch, so the sub-band loss (up to 8.6 dB for
# the SAW pairs) no longer adds to the noise figure. Bypassed below 1 GHz
# (WBRX_L2_SEL low). A 3rd-order 0.9 GHz Butterworth high-pass (3.5 pF /
# 4.3 nH / 3.5 pF, 0.6 dB at 1.24 GHz, about 60 dB at 100 MHz) in front of
# it keeps FM broadcast and VHF/UHF out of the TQL9092 (linearity: LNA1 has
# 25 dB gain at 100 MHz). Its last capacitor is the TQL9092 input DC block.
# Evaluation board circuit: 18 nH choke (0603) to VDD at RF Out, 100 pF
# output DC block, 5.1 kohm VDD to Vbias (65 mA), Shut Down to GND.
bypass_pair("WBRX_L2", "RF_WB_LNA1_OUT", "RF_WB_LNA2_OUT", "WBRX_L2_SEL", "WBRX_L2_IN",
            "WBRX_L2_O")
b.two("C", "3.5pF", "WBRX_L2_IN", "WBRX_L2_HP", fp=FP_C,
      fields={"LCSC": "C2220904", "MPN": "GJM1555C1H3R5WB01D"})
b.two("L", "4.3nH", "WBRX_L2_HP", "GND", fp=W.FP_L0402,
      fields={"LCSC": "C412333", "MPN": "LQW15AN4N3G80D"})
b.two("C", "3.5pF", "WBRX_L2_HP", "WBRX_L2_G", fp=FP_C,
      fields={"LCSC": "C2220904", "MPN": "GJM1555C1H3R5WB01D"})
b.ic("xqsdr:TQL9092", "TQL9092", {"2": "WBRX_L2_G", "7": "WBRX_L2_D", "1": "WBRX_L2_VB",
                                  "6": "GND", "3": "NC", "4": "NC", "5": "NC", "8": "NC",
                                  "9": "GND"},
     fp="Package_DFN_QFN:DFN-8-1EP_2x2mm_P0.5mm_EP0.8x1.6mm",
     fields={"LCSC": "C415716", "MPN": "TQL9092", "Sim.Device": "SUBCKT",
             "Sim.Library": W.LIB, "Sim.Name": "TQL9092",
             "Sim.Pins": "2=RFIN 7=RFOUT 1=VBIAS 6=SD 9=GND"})
W.r(b, "5.1k", "WBRX_L2_V", "WBRX_L2_VB")
b.two("L", "18nH", "WBRX_L2_D", "WBRX_L2_B", fp=FP_L0603,
      fields={"LCSC": "C1330613", "MPN": "LQW18AN18NG80D"})
W.fb(b, "WBRX_L2_B", "WBRX_L2_V")
W.c(b, "100pF", "WBRX_L2_B", "GND")
W.dec(b, "WBRX_L2_V", ["100nF", "1uF"])
W.r(b, "0", "WBRX_L2_V", "5V0_LNA")
W.c(b, "100pF", "WBRX_L2_D", "WBRX_L2_O")

# ---------------------------------------------------------------- sub-band bank
W.r(b, "0", "RF_WB_LNA2_OUT", "RF_WB_SB_IN")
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
sky("RF_WB_SB_IN", lambda p: f"WBRX_SB{p[2]}_I", VN, "WBRX_SWI")
sky("RF_WB_SB_OUT", lambda p: f"WBRX_SB{p[2]}_O", VN, "WBRX_SWO")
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
for x in ("P", "N"):
    W.lpart(b, "1uH_1008", f"WBRX_MIX_O{x}", "WBRX_MIX_VCC", value="1uH")
    W.c(b, "1nF", f"WBRX_MIX_O{x}", f"WBRX_IF_S{x}")
W.ic(b, "TCM1", {"5": "WBRX_IF_SP", "4": "WBRX_IF_SN", "3": "IF_RX", "2": "GND",
                 "1": "NC", "6": "NC"})

# ---------------------------------------------------------------- IF band-pass x 2
# DECISIONS.md 14: IF 60 MHz (45-75 MHz band-pass, filters_final.json
# "if_rx_bpf") or IF 140 MHz (125-155 MHz band-pass, wb_filters.json
# "if_rx_bpf140"). A PE42420 pair selects the path: WBRX_IF_SEL high =
# IF 60 (RF1), low = IF 140 (RF2). Default (pull-up) = IF 60.
bypass_pair("WBRX_IFS", "IF_RX", "IF_RX_BPF", "WBRX_IF_SEL", "WBRX_IF60_I", "WBRX_IF60_O",
            "WBRX_IF140_I", "WBRX_IF140_O")
ent, draft = W.load_if_bpf("if_rx_bpf")
lp, cp = W.if_pickers(ent, draft)
W.place_ladder(b, [tuple(x) for x in ent["ladder"]], "WBRX_IF60_I", "WBRX_IF60_O",
               "WBRX_IFB", lp, cp)
d140 = WB["lc"]["if_rx_bpf140"]
lp, cp = W.wb_pickers(d140)
W.place_ladder(b, [tuple(x) for x in d140["ladder"]], "WBRX_IF140_I", "WBRX_IF140_O",
               "WBRX_IFC", lp, cp)

# ---------------------------------------------------------------- IF amplifier
pga103_stage("WBRX_IFA", "IF_RX_BPF", "WBRX_IFA_O", "5V0_IF", "1uH_1008")
pi_pad("WBRX_IFA_O", "IF_RX_AMP")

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
     "note": "LNA2 path select: high = PGA-103+, low = bypass (VHF/UHF); 100 kohm pull-up"},
    {"net": "WBRX_IF_SEL", "dir": "out", "bank_v": 1.8, "clock": False, "group": "wb_sw",
     "note": "IF path select: high = IF 60 MHz band-pass, low = IF 140 MHz; 100 kohm pull-up"},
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
