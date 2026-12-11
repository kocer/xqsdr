#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 07: MCU and cable interface. STM32G031F8P6, RS-485, PTT receiver,
RJ45 (CONNECTIONS.md 6), interlock relay, I2C expander and temperature
sensor, heat-sink NTC, fan drive, SWD.

RJ45 (same pinout and net names as main/gen_11_pa_if.py; interface_check):
  1 PA_RS485_A  2 PA_RS485_B   RS-485 half duplex, 120 ohm here and at the
                               main board end
  3 PA_PTT_A    6 PA_PTT_B     PTT, main -> PA; 120 ohm at this end only.
                               PTT active when A < B; receiver output LOW =
                               PTT active; open, shorted or idle bus gives
                               HIGH (THVD1450 fail-safe, SLLSEY3E Table 2).
  4, 5 GND
  7 PA_INTLK_SRC  8 PA_INTLK_RET  interlock loop: closed by the contact of
                               relay K (G6S pole 1) only. Pins 7 and 8 have
                               no other connection on this board (no ESD
                               part to GND, no pull resistor): the loop is
                               never tied to the PA ground. The main board
                               has the ESD parts and the 0.3 mA loop source.
                               G6S minimum load 10 uA at 10 mV (Au clad).
  shield PAIF_SHIELD: 1 nF to GND, 0 ohm position not fitted (the main
                               board grounds the shield).

Interlock relay: coil from PA_INTLK_DRV = PA_MCU_EN AND PA_FAULT_N
  (sheet 04) through the TPL7407LA on sheet 06. Pole 2 gives
  PA_INTLK_OK (PA_3V3 through the NO contact, 10 kohm pull-down) to the
  hardware gate: the gate sees the real contact state.

MCU STM32G031F8P6 (TSSOP-20; DS12992 Rev 4, Table 12-14, Figure 5):
  pin 1  PB7/PB8   PB8 TIM16_CH1 (AF2): PA_FAN_PWM
  pin 2  PB9/PC14  PB9 output: PA_MCU_EN (100 kohm pull-down on sheet 04).
                   PC14 is bonded to the same pin: keep PC14 an input.
  pin 3  PC15      input: PA_IO_INT_N (TCA9534 interrupt, open drain, 10 k
                   pull-up). PC13-15 sink 3 mA max (note 1): input only.
  pin 4  VDD/VDDA, pin 5 VSS/VSSA
  pin 6  PF2-NRST  reset (default function), 100 nF to GND, SWD header
  pin 7  PA0  ADC_IN0  PA_ISNS_1      pin 11 PA4 ADC_IN4  PA_ISNS_2
  pin 8  PA1  USART2_RTS_DE (AF1): PA_RS485_DE
  pin 9  PA2  USART2_TX (AF1): PA_RS485_TX   pin 10 PA3 USART2_RX (AF1)
  pin 12 PA5  ADC_IN5  PA_FWD_DET     pin 13 PA6 ADC_IN6  PA_REFL_DET
  pin 14 PA7  ADC_IN7  PA_VIN_MON
  pin 15 PB0/PB1/PB2/PA8: PB0 ADC_IN8 PA_NTC_HS (the other three bonded
                   pads stay analog inputs)
  pin 16 PA11 [PA9]  I2C2_SCL (AF6), default mapping (note 4)
  pin 17 PA12 [PA10] I2C2_SDA (AF6)
  pin 18 PA13 SWDIO, pin 19 PA14-BOOT0 SWCLK (pull-down at reset, note 5;
                   with the factory option bytes the boot pin is not used)
  pin 20 PB3/PB4/PB5/PB6: PB4 TIM3_CH1 (AF1): PA_BIAS_PWM (sheet 04)
  Board temperature: TMP102 on I2C (0x48); the MCU internal sensor is a
  second reading.
  The ROM boot loader uses USART2 on PA2/PA3 but does not drive the DE
  pin: an update over RS-485 needs the firmware (not the ROM). SWD is the
  programming path.

I2C (PA_SCL, PA_SDA, 4.7 kohm to PA_3V3):
  TCA9534 (0x20): P0-P2 PA_BAND_A/B/C (outputs, band code 1-7, sheet 05;
  power-up: inputs, 100 kohm pull-downs = code 0, no filter), inputs
  P3 PA_PTT_ACT, P4 PA_INTLK_OK, P5 PA_FAULT, P6 PA_BIAS_EN, P7 PA_TX_EN.
  INT -> PC15: the MCU sees a fault or a PTT change at once.
  TMP102 (0x48, ADD0 = GND).

Heat-sink NTC (NCP18WF104F12RB, 100 k, B25/50 4250 K, 1 %): from PA_3V3
  to PA_NTC_HS, 15 kohm to GND: 0.43 V at 25 C, 1.10 V at 52.5 C (trip,
  sheet 04), 2.14 V at 90 C. An open NTC gives 0 V (reads as the
  coldest value): a second comparator (sheet 04) trips below 32.7 mV
  (open NTC or below -22 C), so a broken sensor stops the PA.
  NTC READS THE HEAT SINK AT HS5 (LAYOUT NOTE, decision of 2026-12-10,
  hardware/pa/FLOORPLAN.md open question 1): place it next to mounting
  hole HS5 on a copper pad that a via field ties to the bottom-copper
  heat-sink contact area that the HS5 screw clamps; no copper path to
  the device slugs. Reason: between the slugs the NTC reads 22-31 K
  above the heat sink, so the 52.5 C trip (a heat-sink temperature,
  bench_pa_thermal) would open normal class A transmit at about 10 C
  ambient. A DNP 2-pin header in parallel allows an NTC on the heat
  sink itself (remove the SMD part then).
Fan: 12 V fan from PA_VIN (13.6 V = 113 %, 15 V = 125 %), AO3400A low
  side, PWM from PB8 (25 kHz), ES1D free-wheel diode, 100 kohm gate
  pull-down (off at reset).
  FAN RULE (no regulator on this board): the PWM duty sets the mean fan
  voltage, but the fan electronics see the full PA_VIN at each pulse.
  Use a fan with a rated operating range up to at least 15 V (many 12 V
  fans state 13.8 V maximum: not acceptable with a 15 V supply), and the
  firmware keeps duty x PA_VIN <= 12 V (PA_VIN_MON). A fan that is not
  rated for 15 V needs an external regulator.

Sources: STM32G031x4/x6/x8 DS12992 Rev 4; TI THVD1450 SLLSEY3E; TI
TCA9534 SCPS201; TI TMP102 SBOS397; Murata NCP18WF104F12RB; CONNECTIONS.md
6; main/gen_11_pa_if.py.
"""
from board import sheet, write
import pa_common as P

s, b = sheet("07_mcu")
THVD = P.fields("THVD1450DR", P.sim("THVD1450", "1=R 2=RE_N 3=DE 4=D 6=A 7=B 8=VCC 5=GND",
                                    lib=P.DIGITAL))

# ---------------------------------------------------------------- RJ45
b.ic("Connector:RJ45_Shielded", "RC01937",
     {"1": "PA_RS485_A", "2": "PA_RS485_B", "3": "PA_PTT_A", "6": "PA_PTT_B",
      "4": "GND", "5": "GND", "7": "PA_INTLK_SRC", "8": "PA_INTLK_RET",
      "SH": "PAIF_SHIELD"},
     prefix="J", fp="Connector_RJ:RJ45_RCH_RC01937", sim=False,
     fields=P.fields("RC01937"))
P.r(b, "0", "PAIF_SHIELD", "GND", dnp=True)
P.c(b, "1nF", "PAIF_SHIELD", "GND")

# ---------------------------------------------------------------- RS-485
b.ic("Interface_UART:THVD1450D", "THVD1450DR",
     {"1": "PA_RS485_RX", "2": "PA_RS485_DE", "3": "PA_RS485_DE", "4": "PA_RS485_TX",
      "5": "GND", "6": "PA_RS485_A", "7": "PA_RS485_B", "8": "PA_3V3"},
     fp="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", fields=THVD)
P.dec(b, "PA_3V3", ["100nF"])
P.r(b, "10k", "PA_RS485_DE", "GND")
P.r(b, "10k", "PA_RS485_RX", "PA_3V3")
P.r(b, "120", "PA_RS485_A", "PA_RS485_B")
b.ic("Diode:SM712_SOT23", "PSM712-LF-T7", {"1": "PA_RS485_A", "2": "PA_RS485_B", "3": "GND"},
     prefix="D", fp="Package_TO_SOT_SMD:SOT-23", sim=False, fields=P.fields("PSM712-LF-T7"))

# ---------------------------------------------------------------- PTT receiver
b.ic("Interface_UART:THVD1450D", "THVD1450DR",
     {"1": "PA_PTT_RX_N", "2": "GND", "3": "GND", "4": "PA_3V3",
      "5": "GND", "6": "PA_PTT_A", "7": "PA_PTT_B", "8": "PA_3V3"},
     fp="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", fields=THVD)
P.dec(b, "PA_3V3", ["100nF"])
P.r(b, "120", "PA_PTT_A", "PA_PTT_B")
b.ic("Diode:SM712_SOT23", "PSM712-LF-T7", {"1": "PA_PTT_A", "2": "PA_PTT_B", "3": "GND"},
     prefix="D", fp="Package_TO_SOT_SMD:SOT-23", sim=False, fields=P.fields("PSM712-LF-T7"))
P.tp(b, "PA_PTT_RX_N")
# System review P2: below about 2.8 V VCC the THVD1450 receiver output is
# not driven, and PA_PTT_RX_N floated (PA_PTT_ACT 2.55 V for 0.2 ms at
# power-up). 100 kohm to PA_3V3 holds the inactive level (high = no PTT).
P.r(b, "100k", "PA_PTT_RX_N", "PA_3V3")

# ---------------------------------------------------------------- interlock relay
P.relay(b, "PA_INTLK_COIL", "PA_INTLK_SRC", "NC", "PA_INTLK_RET",
        "PA_3V3", "NC", "PA_INTLK_OK")
P.r(b, "10k", "PA_INTLK_OK", "GND")

# ---------------------------------------------------------------- MCU
b.ic("MCU_ST_STM32G0:STM32G031F8Px", "STM32G031F8P6",
     {"1": "PA_FAN_PWM", "2": "PA_MCU_EN", "3": "PA_IO_INT_N", "4": "PA_3V3", "5": "GND",
      "6": "PA_NRST", "7": "PA_ISNS_1", "8": "PA_RS485_DE", "9": "PA_RS485_TX",
      "10": "PA_RS485_RX", "11": "PA_ISNS_2", "12": "PA_FWD_DET", "13": "PA_REFL_DET",
      "14": "PA_VIN_MON", "15": "PA_NTC_HS", "16": "PA_SCL", "17": "PA_SDA",
      "18": "PA_SWDIO", "19": "PA_SWCLK", "20": "PA_BIAS_PWM"},
     fp="Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm",
     fields=P.fields("STM32G031F8P6", P.sim("MCU_SUPPLY", "4=VDD 5=GND")))
P.dec(b, "PA_3V3", ["100nF", "1uF"])
P.c(b, "100nF", "PA_NRST")
b.ic("Connector_Generic:Conn_01x05", "SWD", {"1": "PA_3V3", "2": "PA_SWDIO", "3": "PA_SWCLK",
                                            "4": "PA_NRST", "5": "GND"},
     prefix="J", fp="Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical",
     sim=False, fields=P.fields("PZ254V-11-05P"))      # fitted: the only programming path
P.tp(b, "PA_NTC_HS")                                  # bring-up: heat-sink NTC voltage
P.tp(b, "GND")                                        # bring-up: GND near the MCU / logic

# ---------------------------------------------------------------- I2C
P.r(b, "4.7k", "PA_SCL", "PA_3V3")
P.r(b, "4.7k", "PA_SDA", "PA_3V3")
P.r(b, "10k", "PA_IO_INT_N", "PA_3V3")
b.ic("Interface_Expansion:TCA9534", "TCA9534PWR",
     {"1": "GND", "2": "GND", "3": "GND", "4": "PA_BAND_A", "5": "PA_BAND_B",
      "6": "PA_BAND_C", "7": "PA_PTT_ACT", "8": "GND", "9": "PA_INTLK_OK",
      "10": "PA_FAULT", "11": "PA_BIAS_EN", "12": "PA_TX_EN", "13": "PA_IO_INT_N",
      "14": "PA_SCL", "15": "PA_SDA", "16": "PA_3V3"},
     fp="Package_SO:TSSOP-16_4.4x5mm_P0.65mm",
     fields=P.fields("TCA9534PWR", P.sim("IC_10U", "16=VDD 8=GND")))
P.dec(b, "PA_3V3", ["100nF"])
b.ic("Sensor_Temperature:TMP102xxDRL", "TMP102AIDRLR",
     {"1": "PA_SCL", "2": "GND", "3": "NC", "4": "GND", "5": "PA_3V3", "6": "PA_SDA"},
     fp="Package_TO_SOT_SMD:SOT-563",
     fields=P.fields("TMP102AIDRLR", P.sim("IC_10U", "5=VDD 2=GND")))
P.dec(b, "PA_3V3", ["100nF"])

# ---------------------------------------------------------------- NTC (heat sink)
b.two("R", "100k NTC", "PA_3V3", "PA_NTC_HS", lib_id="Device:Thermistor_NTC",
      fp="Resistor_SMD:R_0603_1608Metric",
      fields=P.fields("NCP18WF104F12RB", {"Sim.Device": "R", "Sim.Params": "r=100k"}))
P.r(b, "15k", "PA_NTC_HS", "GND")
P.c(b, "100nF", "PA_NTC_HS")
b.ic("Connector_Generic:Conn_01x02", "NTC ext", {"1": "PA_3V3", "2": "PA_NTC_HS"},
     prefix="J", fp="Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical", sim=False,
     dnp=True)

# ---------------------------------------------------------------- fan
b.ic("Connector_Generic:Conn_01x02", "FAN 12V", {"1": "PA_FAN_N", "2": "PA_VIN"},
     prefix="J", fp="Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical",
     fields=P.fields("B2B-XH-A(LF)(SN)", {"Sim.Device": "R", "Sim.Params": "r=60"}))
b.two("D", "ES1D", "PA_VIN", "PA_FAN_N", fp="Diode_SMD:D_SMA",
      fields=P.fields("ES1D", P.sim("ES1D", "1=K 2=A")))
b.ic("Transistor_FET:AO3400A", "AO3400A", {"1": "PA_FAN_G", "2": "GND", "3": "PA_FAN_N"},
     prefix="Q", fp="Package_TO_SOT_SMD:SOT-23",
     fields=P.fields("AO3400A", P.sim("AO3400A", "1=G 2=S 3=D")))
P.r(b, "100", "PA_FAN_PWM", "PA_FAN_G")
P.r(b, "100k", "PA_FAN_G", "GND")

P.check_missing()
write(s)
print("07_mcu:", len(b.parts), "parts")
