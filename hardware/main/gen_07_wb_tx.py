#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 07: wideband transmit converter.

Two sources (DECISIONS.md 14), selected by a PE42420 (WBTX_MOD_SEL):
  - 430-440, 1240-1300 and 2300-2450 MHz: ADL5375-05 IQ modulator. I from
    the sheet 05 AD9744 (relay K502 on sheet 05, nets TXI_P / TXI_N), Q from
    a second AD9744 on this sheet (TXQ_D0-13). LO from RF_LO2B (MAX2871 #2
    output B). Baseband: 50 ohm to GND per DAC output (500 mV bias),
    dac_lpf_54m per leg, 100 ohm across the modulator inputs.
  - 144-146 MHz: LTC5510 mixer from IF_TX.
Then RF_WB_TX_SB_IN - SKY13418 - sub-band arms - SKY13418 - PHA-1+ -
RF_WB_TX_OUT. Levels, sideband and LO suppression: calc/wb_filters.py
(tx_iq) and sim/bench_wb_tx.py.

Previous description (mixer path):
Sheet 07: wideband transmit converter.

Signal path (CONNECTIONS.md section 5):
  IF_TX (50-70 MHz from sheet 05) - pi-pad position - TCM1-83X+ - LTC5510
  (LO from RF_LO2) - TCM1-83X+ - RF_WB_TX_MIX - RF_WB_TX_SB_IN - SKY13418
  - 8 arms - SKY13418 - RF_WB_TX_SB_OUT - PHA-1+ - pi-pad position
  - RF_WB_TX_OUT (SMA, about +10 dBm)

Arms (calc/wb_filters.py ARMS_TX): RF1 B40 SAW RSFP2312E (2300-2400 MHz,
QO-100 uplink 2400.0-2400.5 MHz at its upper edge: use the high-side LO),
RF2 WLAN SAW KH-SAWF244A (2401-2483 MHz), RF5 lc_1270, RF7 lc_435,
RF8 lc_145 (same designs as the RX bank), RF3, RF4, RF6 spare (pads only).

Level plan (LTC5510 5510fa: conversion gain about 1.5 dB with a 4:1 output
transformer; the 1:1 balun here gives about 1.9 dB less into 50 ohm):
  IF_TX P_if -> mixer out about P_if - 0.5 dB -> switch + SAW + switch
  3.5 dB (2.4 GHz) -> PHA-1+ 12.8 dB (2.4 GHz) / 17 dB (145 MHz).
  +10 dBm at 2.4 GHz needs P_if = about +1 dBm; at 145 MHz about -4 dBm.
  Sheet 05 delivers +1.8 / +1.1 / +0.3 dBm at 50 / 60 / 70 MHz
  (CONNECTIONS.md): enough for +10 dBm at 2.4 GHz with IF <= 60 MHz; the
  VHF/UHF bands need about 5 dB of digital back-off.
  LTC5510 input P1dB +11 dBm, so 0 dBm IF gives about 50 dBc IM3.
  PHA-1+ P1dB +22 dBm (Mini-Circuits REV. F).

Sources and values:
  - LTC5510 (5510fa) up-mixer, DC1984A Figure 2 "70 MHz input" column:
    C3 0.5 pF across IN+/IN-, LGND through 220 nH (L3) for better IP2 at
    70 MHz input; IADJ open (5 V supply, fOUT < 1200 MHz: the mixer
    path carries only 144-146 MHz, Table 7 R1 = open, ICC 105 mA).
    Supply 5V0_TXMIX (own TPS7A2050 on sheet 01, EN_5V0_TXMIX; sheet 01
    CHANGE 6), then the Figure 17 soft-start network (1 ohm + 220 uF,
    wb_common.mix_soft_start; 5510fa p.23: ramp > 1 ms, <= 20 V/ms) to
    WBTX_MIX_VCC. EN to WBTX_MIX_VCC through 10 kohm (CONNECTIONS.md
    3.2): the LDO enable turns the mixer on and off, the FPGA never drives
    the mixer EN, and EN is never above the VCC pins. Outputs:
    220 nH LQW18AN chokes to WBTX_MIX_VCC (32 mA
    each; 200 ohm at 144 MHz, SRF 1.33 GHz, capacitive and high impedance
    up to 2.5 GHz), DC blocks to the TCM1-83X+ (30 mA DC limit).
  - PHA-1+ (REV. F): bias through 68 nH + 600 ohm bead from 5V0_TX, 1 nF
    DC blocks. No series bias resistor (CONNECTIONS.md 3.2).
  - SKY13418 controls: bank 6 (1.8 V), 1 kohm at each pin, 100 kohm
    pull-down on each line.
  - ESD at the output connector: PESD5V0C1BSF (0.2 pF; +22 dBm is 4 V peak).
"""
import json
import os

from board import sheet, write, HERE
from blocks import FP_C
import wb_common as W
import conv_common as V

s, b = sheet("07_wb_tx")
W.wide_refs(b)
WB = W.load_wb()


def pi_pad(n1, n2):
    W.r(b, "0", n1, n2)
    W.r(b, "300", n1, "GND", dnp=True)
    W.r(b, "300", n2, "GND", dnp=True)


# ---------------------------------------------------------------- mixer
pi_pad("IF_TX", "WBTX_IF")
W.ic(b, "TCM1", {"3": "WBTX_IF", "2": "GND", "5": "WBTX_MIX_TP", "4": "WBTX_MIX_TN",
                 "1": "NC", "6": "NC"})
W.c(b, "1nF", "WBTX_MIX_TP", "WBTX_MIX_INP")
W.c(b, "1nF", "WBTX_MIX_TN", "WBTX_MIX_INN")
b.two("C", "0.5pF", "WBTX_MIX_INP", "WBTX_MIX_INN", fp=FP_C,
      fields={"LCSC": "C76912", "MPN": "GJM1555C1HR50WB01D"})
W.ic(b, "LTC5510", {"2": "WBTX_MIX_INP", "3": "WBTX_MIX_INN", "15": "WBTX_MIX_LOP",
                    "14": "WBTX_MIX_LON", "5": "WBTX_MIX_EN", "1": "NC", "11": "WBTX_MIX_OP",
                    "10": "WBTX_MIX_ON", "8": "NC",
                    "6": "WBTX_MIX_VCC", "7": "WBTX_MIX_VCC",
                    "4": "WBTX_MIX_LGND", "16": "GND", "9": "GND", "12": "GND", "13": "GND",
                    "17": "GND"})
W.lpart(b, "220nH_1008", "WBTX_MIX_LGND", "GND", value="220nH")     # L3
# IADJ open: 5 V supply and fOUT < 1200 MHz (144-146 MHz only), 5510fa Table 7.
W.r(b, "10k", "WBTX_MIX_EN", "WBTX_MIX_VCC")
W.dec(b, "WBTX_MIX_VCC", ["10nF", "10nF", "1uF", "10uF"])
W.mix_soft_start(b, "5V0_TXMIX", "WBTX_MIX_VCC")
W.c(b, "1nF", "RF_LO2", "WBTX_MIX_LOP")
W.c(b, "1nF", "WBTX_MIX_LON", "GND")
for x in ("P", "N"):
    W.lpart(b, "220nH_0603", f"WBTX_MIX_O{x}", "WBTX_MIX_VCC", value="220nH")
    W.c(b, "1nF", f"WBTX_MIX_O{x}", f"WBTX_OB_{x}")
W.ic(b, "TCM1", {"5": "WBTX_OB_P", "4": "WBTX_OB_N", "3": "RF_WB_TX_MIX", "2": "GND",
                 "1": "NC", "6": "NC"})

# ---------------------------------------------------------------- modulator / mixer select
def pe42420(rfc, rf1, rf2, c1, c2):
    W.ic(b, "PE42420", {"8": rfc, "3": rf1, "13": rf2, "17": c1, "16": c2, "20": "3V3_A",
                        **{p: "GND" for p in ("18", "19", "11", "12", "14", "15", "1", "2",
                                              "4", "5", "6", "7", "9", "10", "21")}})
    W.c(b, "100nF", "3V3_A", "GND")
    W.c(b, "22pF", "3V3_A", "GND")


# WBTX_MOD_SEL high = ADL5375 (RF1), low (100 kohm pull-down) = LTC5510 (RF2).
pe42420("RF_WB_TX_SB_IN", "WBTX_MOD_O", "RF_WB_TX_MIX", "WBTX_MS_C1", "WBTX_MS_C2")
W.ic(b, "INV", {"1": "NC", "2": "WBTX_MOD_SEL", "3": "GND", "4": "WBTX_MOD_SELN", "5": "1V8_D"})
W.c(b, "100nF", "1V8_D", "GND")
W.r(b, "100k", "WBTX_MOD_SEL", "GND")
W.r(b, "1k", "WBTX_MOD_SEL", "WBTX_MS_C1")
W.r(b, "1k", "WBTX_MOD_SELN", "WBTX_MS_C2")

# ---------------------------------------------------------------- Q DAC (second AD9744)
m = {str(1 + k): f"TXQ_D{13 - k}_P" for k in range(14)}     # pin 1 = D13 ... pin 14 = D0
m.update({"15": "DAC_SLEEP", "16": "GND", "17": "TXQ_REFIO", "18": "TXQ_FSADJ",
          "20": "GND", "21": "TXQ_IOUTB", "22": "TXQ_IOUTA", "24": "TXQ_AVDD",
          "25": "TXQ_DVDD", "26": "GND", "27": "TXQ_DVDD", "28": "TXQ_CLK"})
pins = " ".join(f"{1 + k}=D{13 - k}" for k in range(14))
b.ic("Analog_DAC:AD9744", "AD9744ARUZRL7", m, fp="Package_SO:TSSOP-28_4.4x9.7mm_P0.65mm",
     fields={"LCSC": "C461519", "MPN": "AD9744ARUZRL7", "Sim.Device": "SUBCKT",
             "Sim.Library": V.LIB, "Sim.Name": "AD9744",
             "Sim.Pins": pins + " 15=SLEEP 16=REFLO 17=REFIO 18=FSADJ 20=ACOM 21=IOUTB "
                                "22=IOUTA 24=AVDD 25=MODE 26=DCOM 27=DVDD 28=CLOCK"})
for i in range(14):
    V.r(b, "33", f"TXQ_D{i}", f"TXQ_D{i}_P")     # TIMING.md S1, at the FPGA end
# CLK_DACQ: own 33 ohm branch at the LMK00105 (sheet 02, review B4: no T
# at the load); 0 ohm link here for bring-up isolation.
W.r(b, "0", "CLK_DACQ", "TXQ_CLK")
V.c(b, "100nF", "TXQ_REFIO", "GND")
V.r(b, "2k", "TXQ_FSADJ", "GND")
V.fb(b, "3V3_A", "TXQ_AVDD")
V.dec(b, "TXQ_AVDD", ["100nF", "10uF"])
V.fb(b, "3V3_A", "TXQ_DVDD")
V.dec(b, "TXQ_DVDD", ["100nF", "10uF"])
V.pwr_flag(b, "TXQ_AVDD")
V.pwr_flag(b, "TXQ_DVDD")

# ---------------------------------------------------------------- baseband I and Q
# ADL5375 data sheet Rev. D p.24 (TxDAC interface): 50 ohm from each DAC
# output to GND gives the 500 mV bias at mid-scale (9.6 mA x 50 ohm = 0.48 V
# with IOUTFS 19.2 mA). The filter is the DAC reconstruction LPF of sheet 05
# (filters_final.json "dac_lpf_54m": 50 ohm doubly terminated, pass to 54
# MHz, >= 50 dB from 106 MHz), one per leg; 100 ohm across the modulator
# inputs is the differential load (50 ohm per leg to the virtual ground)
# and halves the swing to 0.96 V p-p differential (data sheet nominal 1 V).
for ch, src in (("I", ("TXI_P", "TXI_N")), ("Q", ("TXQ_IOUTA", "TXQ_IOUTB"))):
    outs = (f"TX{ch}_BBP", f"TX{ch}_BBN")
    for leg, n_in, n_out in zip("PN", src, outs):
        W.r(b, "49.9", n_in, "GND")
        V.place_filter(b, "dac_lpf_54m", n_in, n_out, f"TX{ch}_LPF{leg}")
    W.r(b, "100", outs[0], outs[1])

# ---------------------------------------------------------------- ADL5375-05
W.ic(b, "ADL5375", {"21": "TXI_BBP", "22": "TXI_BBN", "10": "TXQ_BBP", "9": "TXQ_BBN",
                    "3": "WBTX_MOD_LOP", "4": "WBTX_MOD_LON", "1": "WBTX_MOD_DSOP",
                    "16": "WBTX_MOD_RF", "6": "NC", "7": "NC", "13": "NC", "15": "NC",
                    "18": "5V0_IQ", "24": "5V0_IQ",
                    **{p: "GND" for p in ("2", "5", "8", "11", "12", "14", "17", "19", "20",
                                          "23", "25")}})
W.r(b, "0", "WBTX_MOD_DSOP", "GND")
for _ in range(2):
    W.c(b, "100nF", "5V0_IQ", "GND")
    W.c(b, "100pF", "5V0_IQ", "GND")
W.c(b, "1nF", "RF_LO2B", "WBTX_MOD_LOP")
W.c(b, "1nF", "WBTX_MOD_LON", "GND")
# Pre-driver (IQ path only): ADL5375 Pout is about +0.5 dBm at 0.96 V p-p
# baseband (Rev. D Table 1); after the bank (3.5-8.6 dB at 2.3-2.45 GHz
# worst case) the PHA-1+ (12.8 dB at 2.4 GHz) gives only +7 to +8.5 dBm.
# PGA-103+ (10.5-22 dB) + 6 dB pi pad (150 / 36 / 150 ohm) gives about
# 4.5 dB net at 2.4 GHz and more at UHF (the DAC level is backed off there).
# Supply 5V0_IQ2 (own LDO, see below). TB-761 low-frequency stabilisation
# network at pin 1.
# Pre-driver bypass (PE42420 pair, WBTX_PRE_SEL high = amplifier, low =
# bypass, 100 kohm pull-down): the PGA-103+ gain is 22 dB at 435 MHz and
# 10.5 dB at 2.4 GHz; at 430-440 MHz the chain without it gives +11.4 dBm.
W.c(b, "1nF", "WBTX_MOD_RF", "WBTX_MOD_AC")
pe42420("WBTX_MOD_AC", "WBTX_PRE_IN", "WBTX_PRE_BYP", "WBTX_PS_C1A", "WBTX_PS_C2A")
pe42420("WBTX_MOD_O", "WBTX_PRE_PAD", "WBTX_PRE_BYP", "WBTX_PS_C1B", "WBTX_PS_C2B")
W.ic(b, "INV", {"1": "NC", "2": "WBTX_PRE_SEL", "3": "GND", "4": "WBTX_PRE_SELN", "5": "1V8_D"})
W.c(b, "100nF", "1V8_D", "GND")
W.r(b, "100k", "WBTX_PRE_SEL", "GND")
for x in ("A", "B"):
    W.r(b, "1k", "WBTX_PRE_SEL", f"WBTX_PS_C1{x}")
    W.r(b, "1k", "WBTX_PRE_SELN", f"WBTX_PS_C2{x}")
W.c(b, "1nF", "WBTX_PRE_IN", "WBTX_PRE_G")
W.ic(b, "PGA103", {"1": "WBTX_PRE_G", "3": "WBTX_PRE_D", "2": "GND"})
W.lpart(b, "560nH_1008", "WBTX_PRE_G", "WBTX_PRE_S1", value="560nH")
W.r(b, "150", "WBTX_PRE_S1", "WBTX_PRE_S2")
W.c(b, "330pF", "WBTX_PRE_S2", "GND")
W.lpart(b, "68nH_0603", "WBTX_PRE_D", "WBTX_PRE_B")
W.fb(b, "WBTX_PRE_B", "WBTX_PRE_V")
W.c(b, "100pF", "WBTX_PRE_B", "GND")
W.dec(b, "WBTX_PRE_V", ["100nF", "1uF"])
W.r(b, "0", "WBTX_PRE_V", "5V0_IQ2")
W.c(b, "1nF", "WBTX_PRE_D", "WBTX_PRE_O")
W.r(b, "150", "WBTX_PRE_O", "GND")
W.r(b, "36", "WBTX_PRE_O", "WBTX_PRE_PAD")
W.r(b, "150", "WBTX_PRE_PAD", "GND")

# 5V0_IQ and 5V0_IQ2: two TPS7A2050 (the part of the 5 V RF rails on sheet
# 01, rated 300 mA). 5V0_TX carries the PHA-1+ (180 mA max), 5V0_TXMIX
# the LTC5510 TX mixer (113 mA max), both on sheet 01.
# 5V0_IQ: ADL5375 203 mA max (Rev. D Table 1). 5V0_IQ2: pre-driver
# PGA-103+ 120 mA max. One enable (EN_5V0_IQ from the FPGA, 10 kohm
# pull-down: off at power-up). Input V5P6_TX (sheet 01, TPS62933F, on only
# with EN_5V0_TX: the PHA-1+ driver is needed in every transmit mode).
# V5P6_TX min 5.46 V: dropout margin 0.24 V.
b.ic("Regulator_Linear:TPS7A20xxxDQN", "TPS7A2050PDQNR",
     {"4": "V5P6_TX", "3": "EN_5V0_IQ", "1": "5V0_IQ", "2": "GND", "5": "GND"},
     fp="Package_SON:Texas_X2SON-4_1x1mm_P0.65mm",
     fields={"LCSC": "C2866499", "MPN": "TPS7A2050PDQNR", "Sim.Device": "SUBCKT",
             "Sim.Library": "../sim/models/power.lib", "Sim.Name": "TPS7A20",
             "Sim.Pins": "4=IN 3=EN 1=OUT 2=GND", "Sim.Params": "VOUT=5.0 BODY=1"})
b.ic("Regulator_Linear:TPS7A20xxxDQN", "TPS7A2050PDQNR",
     {"4": "V5P6_TX", "3": "EN_5V0_IQ", "1": "5V0_IQ2", "2": "GND", "5": "GND"},
     fp="Package_SON:Texas_X2SON-4_1x1mm_P0.65mm",
     fields={"LCSC": "C2866499", "MPN": "TPS7A2050PDQNR", "Sim.Device": "SUBCKT",
             "Sim.Library": "../sim/models/power.lib", "Sim.Name": "TPS7A20",
             "Sim.Pins": "4=IN 3=EN 1=OUT 2=GND", "Sim.Params": "VOUT=5.0 BODY=1"})
W.r(b, "10k", "EN_5V0_IQ", "GND")
W.dec(b, "V5P6_TX", ["1uF", "1uF"])
W.dec(b, "5V0_IQ", ["10uF", "10uF"])
W.dec(b, "5V0_IQ2", ["10uF"])

# ---------------------------------------------------------------- sub-band bank
ports = ["RF1", "RF2", "RF3", "RF4", "RF5", "RF6", "RF7", "RF8"]
PIN = {"RF1": "3", "RF2": "9", "RF3": "2", "RF4": "10", "RF5": "1", "RF6": "11",
       "RF7": "14", "RF8": "12"}
VN = ["WBTX_SB_V1", "WBTX_SB_V2", "WBTX_SB_V3"]


def sky(ant, arm_net, tag):
    nm = {"13": ant, "8": "NC", "4": "3V3_A", "15": "GND",
          "7": f"{tag}_V1", "6": f"{tag}_V2", "5": f"{tag}_V3"}
    for p in ports:
        nm[PIN[p]] = arm_net(p)
    W.ic(b, "SKY13418", nm)
    W.c(b, "100pF", "3V3_A", "GND")
    for k, v in enumerate(VN, 1):
        W.r(b, "1k", v, f"{tag}_V{k}")


sky("RF_WB_TX_SB_IN", lambda p: f"WBTX_SB{p[2]}_I", "WBTX_SWI")
sky("RF_WB_TX_SB_OUT", lambda p: f"WBTX_SB{p[2]}_O", "WBTX_SWO")
for v in VN:
    W.r(b, "100k", v, "GND")

MATCH = {4.3: ("4.3nH", "LQW15AN4N3G80D", "C412333"), 18: ("18nH", "LQW15AN18NG80D", "C908004")}
arms = WB["tx_bank"]
for p in ports:
    a = arms[p]
    i, o = f"WBTX_SB{p[2]}_I", f"WBTX_SB{p[2]}_O"
    if a["kind"] == "saw1":
        part = a["part"]
        b.ic("xqsdr:SAW5", part, {"1": i, "4": o, "2": "GND", "3": "GND", "5": "GND"},
             prefix="FL", fp=WB["saw"][part]["fp"], fields={**W.SAW_FIELDS[part], **W.SAW_SIM})
        t, mpn, code = MATCH[WB["saw"][part]["match_nH"]]
        for n in (i, o):
            b.two("L", t, n, "GND", fp=W.FP_L0402, fields={"LCSC": code, "MPN": mpn})
    elif a["kind"] == "lc":
        d = WB["lc"][a["design"]]
        lp, cp = W.wb_pickers(d)
        W.place_ladder(b, [tuple(x) for x in d["ladder"]], i, o, f"WBTX_SB{p[2]}", lp, cp)
    else:
        W.r(b, "0", i, o, dnp=True)

# ---------------------------------------------------------------- driver
W.c(b, "1nF", "RF_WB_TX_SB_OUT", "WBTX_DRV_G")
W.ic(b, "PHA1", {"1": "WBTX_DRV_G", "3": "WBTX_DRV_D", "2": "GND"})
W.lpart(b, "68nH_0603", "WBTX_DRV_D", "WBTX_DRV_B")
W.fb(b, "WBTX_DRV_B", "WBTX_DRV_V")
W.c(b, "100pF", "WBTX_DRV_B", "GND")
W.dec(b, "WBTX_DRV_V", ["100nF", "1uF"])
W.r(b, "0", "WBTX_DRV_V", "5V0_TX")
W.c(b, "1nF", "WBTX_DRV_D", "WBTX_DRV_O")
pi_pad("WBTX_DRV_O", "RF_WB_TX_OUT")
b.ic("Device:D_TVS", "PESD5V0C1BSF", {"1": "RF_WB_TX_OUT", "2": "GND"}, prefix="D",
     fp="Diode_SMD:Nexperia_DSN0603-2_0.6x0.3mm_P0.4mm",
     fields={"LCSC": "C477955", "MPN": "PESD5V0C1BSFYL"}, sim=False)
b.ic("Connector:Conn_Coaxial", "SMA", {"1": "RF_WB_TX_OUT", "2": "GND"},
     prefix="J", fp=W.FP_SMA, sim=False)

# Review B5 (sheet 01 CHANGE 8): reverse-current bypass at the 5V0_IQ and
# 5V0_IQ2 LDOs. When EN_5V0_TX stops V5P6_TX, the LDO output capacitors
# (5V0_IQ 20 uF, 5V0_IQ2 10 uF + the pre-driver network) must not feed
# V5P6_TX through the TPS7A20 body diode (SBVS338H 6.3.7: 15 mA max).
# 1N5819WS (JLC basic C191023), cathode at IN. Placed last: the other
# references keep their numbers.
for rail in ("5V0_IQ", "5V0_IQ2"):
    b.two("D", "1N5819WS", "V5P6_TX", rail, fp="Diode_SMD:D_SOD-323",
          fields={"LCSC": "C191023", "MPN": "1N5819WS", "Sim.Device": "SUBCKT",
                  "Sim.Library": "../sim/models/power.lib", "Sim.Name": "D1N5819WS",
                  "Sim.Pins": "1=K 2=A"})
# Bring-up test points (BRINGUP.md M3, M5)
for n in ('5V0_IQ', '5V0_IQ2', 'GND'):
    b.ic("Connector:TestPoint", "TP", {"1": n}, prefix="TP", fp="TestPoint:TestPoint_Pad_D1.0mm", sim=False)

write(s)

NETS = [
    {"net": f"TXQ_D{i}", "dir": "out", "bank_v": 3.3, "clock": False, "group": "dacq",
     "drive": 8, "slew": "SLOW",
     "note": f"AD9744 #2 (Q channel, sheet 07) DB{i}, 33 ohm at the FPGA end (TIMING.md S1)"}
    for i in range(14)] + [
    {"net": "WBTX_MOD_SEL", "dir": "out", "bank_v": 1.8, "clock": False, "group": "wb_sw",
     "note": "PE42420 TX source select: high = ADL5375, low = LTC5510 (100 kohm pull-down)"},
    {"net": "WBTX_PRE_SEL", "dir": "out", "bank_v": 1.8, "clock": False, "group": "wb_sw",
     "note": "TX pre-driver: high = PGA-103+ in the path, low = bypass (100 kohm pull-down)"},
    {"net": "EN_5V0_IQ", "dir": "out", "bank_v": 3.3, "clock": False, "group": "power",
     "note": "TPS7A2050 enable of 5V0_IQ (ADL5375) and 5V0_IQ2 (pre-driver), 10 kohm "
             "pull-down; the input V5P6_TX is on only with EN_5V0_TX"},
    {"net": "WBTX_SB_V1", "dir": "out", "bank_v": 1.8, "clock": False, "group": "wb_sw",
     "note": "SKY13418 V1 (TX pair), MSB; 1 kohm at each switch, 100 kohm pull-down"},
    {"net": "WBTX_SB_V2", "dir": "out", "bank_v": 1.8, "clock": False, "group": "wb_sw",
     "note": "SKY13418 V2 (TX pair)"},
    {"net": "WBTX_SB_V3", "dir": "out", "bank_v": 1.8, "clock": False, "group": "wb_sw",
     "note": "SKY13418 V3 (TX pair), LSB. 000 = RF1 (2300-2400.5 MHz)"},
]
os.makedirs(os.path.join(HERE, "nets"), exist_ok=True)
json.dump({"nets": NETS}, open(os.path.join(HERE, "nets", "07_wb_tx.json"), "w"), indent=1)
print("07_wb_tx:", len(b.parts), "parts")
