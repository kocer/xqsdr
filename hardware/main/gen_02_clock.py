#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 02: clock generation and distribution, TCXO, GPS.

Sources:
  SiT9365 datasheet Rev 1.11 (VDD 0.1 uF + 10 uF, OE pull-up <= 10 kohm).
  LMK00105 SNAS579G (100 ohm LVDS termination at CLKin, SEL = GND for CLKin,
    OE has an internal pull-down, VDDO <= VDD at all times, 100 pF + 0.1 uF
    at each supply pin).
  Epson TG2520SMN ver.2.0 (clipped sine, DC-cut capacitor >= 0.01 uF).
  u-blox MAX-M10S integration manual UBX-20053088 R05 (VIO_SEL open for
    3.3 V, do not hold TIMEPULSE low at power-up).
  CONNECTIONS.md section 4.
Part codes of R, C, L and FB: common/passives.py (board.py sets
auto_parts): JLC basic parts first, values already on the board next.

Rails used here:
  3V3_CLK  LDO rail for the oscillator, the buffer core and bank B, the TCXO.
  1V8_CLK  LDO from 3V3_CLK for LMK00105 bank A. Because it comes from
           3V3_CLK it cannot rise before the LMK00105 VDD (VDDO <= VDD).
  3V3_D    digital 3.3 V for the squarer and the GPS module.
"""
from board import sheet, write
from blocks import FP_C0805, FP_C0603

s, b = sheet("02_clock")

# ---------------------------------------------------------------- oscillator
b.ic("xqsdr:SiT9365AI-2E2-33E160", "SiT9365AI-2E2-33E160.000000",
     {"1": "CLK_OSC_OE", "2": "NC", "3": "GND", "4": "CLK_160_LVDS_P",
      "5": "CLK_160_LVDS_N", "6": "3V3_CLK", "7": "GND"},
     fp="xqsdr:Oscillator_SiTime_PQFV-6-1EP_7.0x5.0mm_P2.54mm",
     fields={"LCSC": "C17365744", "MPN": "SiT9365AI-2E2-33E160.000000",
             "Sim.Device": "SUBCKT", "Sim.Library": "../sim/models/clock.lib", "Sim.Name": "SIT9365_160", "Sim.Pins": "1=OE 4=OUTP 5=OUTN 6=VDD 3=GND"})
b.two("R", "10k", "CLK_OSC_OE", "3V3_CLK")
b.decouple("3V3_CLK", ["100n", "10u"])

# ---------------------------------------------------------------- fan-out buffer
b.ic("xqsdr:LMK00105", "LMK00105SQX/NOPB",
     {"21": "CLK_160_LVDS_P", "20": "CLK_160_LVDS_N", "22": "GND",
      "24": "CLK_BUF_OE", "9": "NC", "10": "NC",
      "8": "3V3_CLK", "23": "3V3_CLK",
      "2": "1V8_CLK", "6": "1V8_CLK", "14": "3V3_CLK", "18": "3V3_CLK",
      "3": "CLK_ADC_SRC", "5": "CLK_FPGA_SRC", "13": "CLK_DAC_SRC",
      "15": "CLK_REF_LO1_SRC", "17": "CLK_REF_LO2_SRC",
      "1": "GND", "4": "GND", "7": "GND", "11": "GND", "12": "GND",
      "16": "GND", "19": "GND", "25": "GND"},
     fp="Package_DFN_QFN:WQFN-24-1EP_4x4mm_P0.5mm_EP2.6x2.6mm_ThermalVias",
     fields={"LCSC": "C962537", "MPN": "LMK00105SQX/NOPB",
             "Sim.Device": "SUBCKT", "Sim.Library": "../sim/models/clock.lib", "Sim.Name": "LMK00105", "Sim.Pins": "21=CLKIN 20=CLKINB 22=SEL 24=OE 8=VDD 2=VDDOA 14=VDDOB 3=Q0 5=Q1 13=Q2 15=Q3 17=Q4 1=GND"})
b.two("R", "100", "CLK_160_LVDS_P", "CLK_160_LVDS_N")       # LVDS termination
b.two("R", "10k", "CLK_BUF_OE", "3V3_CLK")
for rail in ("3V3_CLK", "3V3_CLK", "1V8_CLK", "1V8_CLK", "3V3_CLK", "3V3_CLK"):
    b.decouple(rail, ["100p", "100n"])
b.decouple("1V8_CLK", ["10u"])

# Series positions (0 ohm) at each used output: they allow a later change to
# a damping resistor, and they isolate a load during bring-up.
# CLK_ADC: 33 ohm instead of 0 ohm. It limits the current into the AD9251
# clock input if CLK_ADC is driven before 1V8_A is present.
b.two("R", "33", "CLK_ADC_SRC", "CLK_ADC")
for src, dst in (("CLK_FPGA_SRC", "CLK_FPGA"), ("CLK_DAC_SRC", "CLK_DAC")):
    b.two("R", "0", src, dst)
# MAX2871 REF_IN: AC coupled (DECISIONS 4.1).
for src, mid, dst in (("CLK_REF_LO1_SRC", "CLK_REF_LO1_S", "CLK_REF_LO1"),
                      ("CLK_REF_LO2_SRC", "CLK_REF_LO2_S", "CLK_REF_LO2")):
    b.two("R", "0", src, mid)
    b.two("C", "100nF", mid, dst)

# 1V8_CLK: LDO from 3V3_CLK (sequencing VDDO <= VDD by construction).
b.ic("Regulator_Linear:LP5907MFX-1.8", "LP5907MFX-1.8/NOPB",
     {"1": "3V3_CLK", "2": "GND", "3": "3V3_CLK", "4": "NC", "5": "1V8_CLK"},
     fp="Package_TO_SOT_SMD:SOT-23-5",
     fields={"LCSC": "C92498", "MPN": "LP5907MFX-1.8/NOPB",
             "Sim.Device": "SUBCKT", "Sim.Library": "../sim/models/clock.lib", "Sim.Name": "LP5907", "Sim.Params": "VOUT=1.8", "Sim.Pins": "1=IN 2=GND 3=EN 5=OUT"})
b.decouple("3V3_CLK", ["1u"])
b.decouple("1V8_CLK", ["1u"])

# ---------------------------------------------------------------- TCXO + squarer
b.ic("xqsdr:TG2520SMN-40M", "TG2520SMN 40.000000MHz",
     {"1": "GND", "2": "GND", "3": "CLK_TCXO_RAW", "4": "3V3_CLK"},
     fp="Oscillator:Oscillator_SMD_SeikoEpson_TG2520SMN-xxx-xxxxxx-4Pin_2.5x2.0mm",
     fields={"LCSC": "C3007519", "MPN": "X1G0054210307",
             "Sim.Device": "SUBCKT", "Sim.Library": "../sim/models/clock.lib", "Sim.Name": "TG2520_40M", "Sim.Pins": "4=VCC 3=OUT 2=GND"})
b.decouple("3V3_CLK", ["10n", "100n"])
b.two("C", "10nF", "CLK_TCXO_RAW", "CLK_TCXO_AC")            # DC cut
# Unbuffered inverter with a 1 Mohm feedback resistor: it biases itself at its
# switching threshold and amplifies the 0.8 Vpp clipped sine to full swing.
# A Schmitt input is not used here: its hysteresis (about 0.4-1.0 V at 3.3 V)
# is close to the signal amplitude.
b.ic("74xGxx:74LVC1GU04", "74LVC1GU04",
     {"1": "NC", "2": "CLK_TCXO_AC", "3": "GND", "4": "CLK_TCXO_LIN", "5": "3V3_D"},
     fp="Package_TO_SOT_SMD:SOT-23-5",
     fields={"LCSC": "C81934", "MPN": "SN74LVC1GU04DBVR",
             "Sim.Device": "SUBCKT", "Sim.Library": "../sim/models/clock.lib", "Sim.Name": "LVC1GU04", "Sim.Pins": "2=A 4=Y 5=VCC 3=GND"})
b.two("R", "1M", "CLK_TCXO_AC", "CLK_TCXO_LIN")
b.ic("74xGxx:74LVC1G04", "74LVC1G04",
     {"1": "NC", "2": "CLK_TCXO_LIN", "3": "GND", "4": "CLK_TCXO_SQ_S", "5": "3V3_D"},
     fp="Package_TO_SOT_SMD:SOT-23-5",
     fields={"LCSC": "C7827", "MPN": "SN74LVC1G04DBVR",
             "Sim.Device": "SUBCKT", "Sim.Library": "../sim/models/clock.lib", "Sim.Name": "LVC1G04", "Sim.Pins": "2=A 4=Y 5=VCC 3=GND"})
b.two("R", "33", "CLK_TCXO_SQ_S", "CLK_TCXO_SQ")              # source termination
b.decouple("3V3_D", ["100n", "100n"])

# ---------------------------------------------------------------- GPS
b.ic("RF_GPS:MAX-M10S", "MAX-M10S-00B",
     {"1": "GND", "10": "GND", "12": "GND",
      "8": "3V3_GPS", "7": "3V3_D", "6": "3V3_GPS",
      "2": "GPS_TX", "3": "GPS_RX", "4": "GPS_PPS_S", "5": "NC",
      "9": "GPS_RESET_N", "11": "RF_GPS_IN", "13": "NC", "14": "GPS_VCC_RF",
      "15": "NC", "16": "NC", "17": "NC", "18": "GPS_SAFEBOOT_N"},
     fp="RF_GPS:ublox_MAX",
     fields={"LCSC": "C4153167", "MPN": "MAX-M10S-00B",
             "Sim.Device": "SUBCKT", "Sim.Library": "../sim/models/clock.lib", "Sim.Name": "MAXM10S", "Sim.Pins": "8=VCC 7=VCC_IO 6=V_BCKP 14=VCC_RF 2=TXD 3=RXD 4=TIMEPULSE 9=RESET_N 11=RF_IN 1=GND"})
b.two("FB", "600R@100MHz", "3V3_D", "3V3_GPS",
      fields={"Sim.Device": "R", "Sim.Params": "r=0.15"})
b.decouple("3V3_GPS", ["100n", "10u"])
# 3V3_GPS is driven only through the ferrite bead (a passive part). The flag
# tells ERC that the net is a supply.
import conv_common
conv_common.pwr_flag(b, "3V3_GPS")
b.two("R", "33", "GPS_PPS_S", "GPS_PPS")
b.two("R", "10k", "GPS_RESET_N", "3V3_D")
# Active antenna supply: VCC_RF through 10 ohm + 27 nH to the antenna line.
b.two("R", "10", "GPS_VCC_RF", "GPS_ANT_BIAS")
# 27 nH choke (UBX-20053088 antenna supply circuit): wire-wound LQW18AN
# (SRF above the GPS L1 band, 440 mA); passives.py selects the code.
import passives
b.two("L", "27nH", "GPS_ANT_BIAS", "RF_GPS_ANT",
      fields=passives.pick("L", "27nH", "Inductor_SMD:L_0603_1608Metric", prefer=("LQW18AN",)))
b.two("C", "47pF", "RF_GPS_ANT", "RF_GPS_IN")
b.ic("Connector:Conn_Coaxial", "SMA", {"1": "RF_GPS_ANT", "2": "GND"},
     prefix="J", fp="Connector_Coaxial:SMA_Amphenol_132289_EdgeMount", sim=False)
# Test point for SAFEBOOT_N (firmware recovery), not connected otherwise.
b.ic("Connector:TestPoint", "TP", {"1": "GPS_SAFEBOOT_N"}, prefix="TP",
     fp="TestPoint:TestPoint_Pad_D1.0mm", sim=False)

write(s)
print("02_clock:", len(b.parts), "parts")
