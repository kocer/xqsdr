#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 07: wideband transmit converter.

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
    70 MHz input; IADJ 4.75 kohm (5 V, fOUT > 1200 MHz, Table 7; a small
    loss of IIP3 below 1200 MHz is accepted); EN to 5V0_TX through 10 kohm
    (CONNECTIONS.md 3.2). Outputs: 220 nH LQW18AN chokes to 5V0_TX (32 mA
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
                    "10": "WBTX_MIX_ON", "8": "WBTX_MIX_IADJ", "6": "5V0_TX", "7": "5V0_TX",
                    "4": "WBTX_MIX_LGND", "16": "GND", "9": "GND", "12": "GND", "13": "GND",
                    "17": "GND"})
W.lpart(b, "220nH_1008", "WBTX_MIX_LGND", "GND", value="220nH")     # L3
W.r(b, "4.75k", "WBTX_MIX_IADJ", "GND")
W.r(b, "10k", "WBTX_MIX_EN", "5V0_TX")
W.dec(b, "5V0_TX", ["10nF", "10nF", "1uF", "10uF"])
W.c(b, "1nF", "RF_LO2", "WBTX_MIX_LOP")
W.c(b, "1nF", "WBTX_MIX_LON", "GND")
for x in ("P", "N"):
    W.lpart(b, "220nH_0603", f"WBTX_MIX_O{x}", "5V0_TX", value="220nH")
    W.c(b, "1nF", f"WBTX_MIX_O{x}", f"WBTX_OB_{x}")
W.ic(b, "TCM1", {"5": "WBTX_OB_P", "4": "WBTX_OB_N", "3": "RF_WB_TX_MIX", "2": "GND",
                 "1": "NC", "6": "NC"})
W.r(b, "0", "RF_WB_TX_MIX", "RF_WB_TX_SB_IN")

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

write(s)

NETS = [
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
