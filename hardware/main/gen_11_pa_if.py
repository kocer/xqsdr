#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 11: PA interface. RJ45 control cable to the PA board (RS-485, PTT,
interlock loop) and the coupler sample input.

RJ45 pinout (straight T568A or T568B cable, CAT5e or better; the pairs are
1-2, 3-6, 4-5, 7-8 in both standards):
  1 PA_RS485_A    2 PA_RS485_B     pair: RS-485 half duplex, both directions
  3 PA_PTT_A      6 PA_PTT_B       pair: PTT, main -> PA, differential
  4 GND           5 GND            pair: ground
  7 PA_INTLK_SRC  8 PA_INTLK_RET   pair: interlock loop, the PA closes 7-8
  SH cable shield -> GND (0 ohm)
The PA board uses the same net names on its RJ45 (interface_check.py).

PTT (U1102, THVD1450 as a driver only):
  - Active level: PA_PTT_N low (FPGA). Then A < B on the cable. The PA
    receiver output R is LOW for PTT active.
  - The THVD1450 receiver output is HIGH for an open, shorted or idle
    (not driven) bus (SLLSEY3E Table 2, fail-safe). Thus a cable fault or a
    disabled driver gives "PTT not active" at the PA.
  - DE of the PTT driver is PA_INTLK_IN: the driver is enabled only while
    the interlock loop is closed. Open loop = idle bus = no PTT, in hardware.
  - During FPGA configuration the user IO have a weak pull-down (max 150 uA,
    FPGA-DS-02012 v3.4 Table 3.7). The 2.2 kohm pull-up on PA_PTT_N holds D
    at 3.3 - 0.15 mA x 2.2 kohm = 2.97 V > VIH 2 V (SLLSEY3E 7.4): no PTT.
    PA_INTLK_DRV is low in the same time, so DE is low too.
  - 120 ohm termination at the PA end (PA board). The position here is not
    populated (one driver, one receiver).

Interlock loop:
  PA_INTLK_DRV (FPGA, 3.3 V) - 470 ohm - pin 7 ... PA closes 7-8 ... pin 8 -
  470 ohm - PA_INTLK_IN (10 kohm to GND, 1 nF).
  Closed: PA_INTLK_IN = 3.3 x 10k / 10.94k = 3.0 V (> VIH 2.0 V of the FPGA
  LVCMOS33 input and of the THVD1450 DE input). Open, cable unplugged, a
  wire to GND, or a gigabit crossover cable (7-8 to the GND pair): low.
  The FPGA can toggle PA_INTLK_DRV and check that PA_INTLK_IN follows
  (dynamic test of the loop).

RS-485 (U1101, THVD1450): half duplex, DE and RE tied (PA_RS485_DE high =
transmit). 10 kohm pull-down on DE: receive mode at power-up. 120 ohm
termination at this end (point to point, the PA end has 120 ohm too).

ESD on every cable pin: PSM712 (-7 V / +12 V, the RS-485 common-mode range)
on both RS-485 pairs, PESD5V0S2BT on the interlock pair. The THVD1450 bus
pins have +-18 kV IEC 61000-4-2 contact rating (SLLSEY3E 7.3) in addition.

Coupler sample: SMA J1102 -> RF_CPL_IN (to sheet 04, channel B relay).
A pi-pad position (series 0 ohm fitted, two shunts not populated) allows an
attenuator if the sample level is too high.

Sources: TI THVD1450 SLLSEY3E (May 2019): pinout section 6, function
tables 1 and 2, recommended operating conditions 7.4. CONNECTIONS.md
section 6, DECISIONS.md section 6.
"""
import json
import os

from board import sheet, write, HERE

FP_TP = "TestPoint:TestPoint_Pad_D1.0mm"
THVD = "Interface_UART:THVD1450D"      # SOIC-8 symbol (not THVD1450DR: DRB footprint)
THVD_FIELDS = {"LCSC": "C2671361", "MPN": "THVD1450DR",
               "Sim.Device": "SUBCKT", "Sim.Library": "../sim/models/digital.lib",
               "Sim.Name": "THVD1450",
               "Sim.Pins": "1=R 2=RE_N 3=DE 4=D 6=A 7=B 8=VCC 5=GND"}

NETS = [
    {"net": "PA_RS485_TX", "dir": "out", "bank_v": 3.3, "clock": False, "group": "pa_if",
     "note": "THVD1450 D (U1101), RS-485 to the PA MCU"},
    {"net": "PA_RS485_RX", "dir": "in", "bank_v": 3.3, "clock": False, "group": "pa_if",
     "pull": "up", "note": "THVD1450 R (U1101), idle high"},
    {"net": "PA_RS485_DE", "dir": "out", "bank_v": 3.3, "clock": False, "group": "pa_if",
     "note": "THVD1450 DE and RE (U1101): high = transmit, 10 kohm pull-down"},
    {"net": "PA_PTT_N", "dir": "out", "bank_v": 3.3, "clock": False, "group": "pa_if",
     "note": "PTT driver D (U1102), active low, 2.2 kohm pull-up"},
    {"net": "PA_INTLK_DRV", "dir": "out", "bank_v": 3.3, "clock": False, "group": "pa_if",
     "note": "interlock loop source, 470 ohm to RJ45 pin 7"},
    {"net": "PA_INTLK_IN", "dir": "in", "bank_v": 3.3, "clock": False, "group": "pa_if",
     "note": "interlock loop return (RJ45 pin 8), high = closed; also PTT driver DE"},
]


def write_nets():
    path = os.path.join(HERE, "nets", "11_pa_if.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = json.dumps({"nets": NETS}, indent=1) + "\n"
    if not os.path.exists(path) or open(path).read() != text:
        open(path, "w").write(text)
        print("11_pa_if: nets file changed; build gen_09_fpga.py again for the ball map")


write_nets()
s, b = sheet("11_pa_if")

# ------------------------------------------------------------------ RJ45
b.ic("Connector:RJ45_Shielded", "RC01937",
     {"1": "PA_RS485_A", "2": "PA_RS485_B", "3": "PA_PTT_A", "6": "PA_PTT_B",
      "4": "GND", "5": "GND", "7": "PA_INTLK_SRC", "8": "PA_INTLK_RET",
      "SH": "PAIF_SHIELD"},
     prefix="J", fp="Connector_RJ:RJ45_RCH_RC01937", sim=False,
     fields={"LCSC": "C708652", "MPN": "RC01937"})
# Shield to GND. The C position allows an RC bond later (no enclosure now).
b.two("R", "0", "PAIF_SHIELD", "GND")
b.two("C", "1nF", "PAIF_SHIELD", "GND", dnp=True)

# ------------------------------------------------------------------ RS-485 data
b.ic(THVD, "THVD1450DR",
     {"1": "PA_RS485_RX", "2": "PA_RS485_DE", "3": "PA_RS485_DE", "4": "PA_RS485_TX",
      "5": "GND", "6": "PA_RS485_A", "7": "PA_RS485_B", "8": "3V3_D"},
     fp="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", fields=THVD_FIELDS)
b.decouple("3V3_D", ["100n"])
b.two("R", "10k", "PA_RS485_DE", "GND")
b.two("R", "120", "PA_RS485_A", "PA_RS485_B")
b.ic("Diode:SM712_SOT23", "PSM712-LF-T7",
     {"1": "PA_RS485_A", "2": "PA_RS485_B", "3": "GND"},
     prefix="D", fp="Package_TO_SOT_SMD:SOT-23", sim=False,
     fields={"LCSC": "C32677", "MPN": "PSM712-LF-T7"})

# ------------------------------------------------------------------ PTT driver
b.ic(THVD, "THVD1450DR",
     {"1": "NC", "2": "3V3_D", "3": "PA_INTLK_IN", "4": "PA_PTT_N",
      "5": "GND", "6": "PA_PTT_A", "7": "PA_PTT_B", "8": "3V3_D"},
     fp="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", fields=THVD_FIELDS)
b.decouple("3V3_D", ["100n"])
b.two("R", "2.2k", "PA_PTT_N", "3V3_D")
b.two("R", "120", "PA_PTT_A", "PA_PTT_B", dnp=True)
b.ic("Diode:SM712_SOT23", "PSM712-LF-T7",
     {"1": "PA_PTT_A", "2": "PA_PTT_B", "3": "GND"},
     prefix="D", fp="Package_TO_SOT_SMD:SOT-23", sim=False,
     fields={"LCSC": "C32677", "MPN": "PSM712-LF-T7"})

# ------------------------------------------------------------------ interlock loop
b.two("R", "470", "PA_INTLK_DRV", "PA_INTLK_SRC")
b.two("R", "470", "PA_INTLK_RET", "PA_INTLK_IN")
b.two("R", "10k", "PA_INTLK_IN", "GND")
b.two("C", "1nF", "PA_INTLK_IN", "GND")        # 10k x 1n = 10 us: open loop -> DE low in < 15 us
b.ic("Device:D_TVS_Dual_AAC", "PESD5V0S2BT",
     {"1": "PA_INTLK_SRC", "2": "PA_INTLK_RET", "3": "GND"},
     prefix="D", fp="Package_TO_SOT_SMD:SOT-23", sim=False,
     fields={"LCSC": "C49338", "MPN": "PESD5V0S2BT,215"})
b.ic("Connector:TestPoint", "TP", {"1": "PA_INTLK_IN"}, prefix="TP", fp=FP_TP, sim=False)
b.ic("Connector:TestPoint", "TP", {"1": "PA_PTT_N"}, prefix="TP", fp=FP_TP, sim=False)

# ------------------------------------------------------------------ coupler sample
b.ic("Connector:Conn_Coaxial", "SMA", {"1": "RF_PAIF_CPL_J", "2": "GND"},
     prefix="J", fp="Connector_Coaxial:SMA_Amphenol_132289_EdgeMount", sim=False)
# Pi pad: series 0 ohm fitted, shunts not populated (values after the coupler
# level on the PA board is known; 0402 pads at the 50 ohm line width).
b.two("R", "51", "RF_PAIF_CPL_J", "GND", dnp=True)
b.two("R", "0", "RF_PAIF_CPL_J", "RF_CPL_IN")
b.two("R", "51", "RF_CPL_IN", "GND", dnp=True)

write(s)
print("11_pa_if:", len(b.parts), "parts")
