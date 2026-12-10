#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 04: bias servo, current sense, protection comparators, hardware
enable gate.

HARDWARE GATE (software cannot override it):
  PA_TX_EN     = PTT active AND PA_INTLK_OK AND PA_MCU_EN AND PA_FAULT_N
                 (74HC21 gate 1). PTT active = NOT PA_PTT_RX_N (the THVD1450
                 receiver output is LOW for PTT active and HIGH for an open,
                 shorted or idle cable: CONNECTIONS.md 6).
  PA_INTLK_DRV = PA_MCU_EN AND PA_FAULT_N (74HC21 gate 2): drives the
                 interlock relay (sheet 07). Its second contact gives
                 PA_INTLK_OK. A fault opens the loop 7-8: the main board
                 then disables its PTT driver.
  PA_BIAS_EN   = PA_TX_EN AND drain power-good (wired AND of two LM339
                 outputs). PG: PA_VDRAIN > 0.9 x PA_VIN, delayed 5 ms
                 (sheet 01): the T/R relay is closed before bias starts.
  PA_TX_EN controls the drain switch, the driver supply (sheet 01) and the
  T/R relay (sheet 07). The MCU only reads it (TCA9534, sheet 07).

FAULT LATCH (74LVC1G74, asynchronous use, CLK and D low): any comparator
pulls PA_FAULT_TRIP_N low -> /PRE -> Q = PA_FAULT high, /Q = PA_FAULT_N
low -> PA_TX_EN low, interlock loop open. Reset: PA_MCU_EN low (/CLR).
The MCU re-arms by PA_MCU_EN low then high; a fault that is still present
sets the latch again at once (/PRE low, /CLR high -> Q high).
Trip sources (LM339, open collector, wired OR):
  1 reflected power > PA_REFL_TH (coupler detector, sheet 06)
  2 device 1 current > 2.5 A,  3 device 2 current > 2.5 A
  4 heat-sink NTC > 60 C (PA_NTC_HS, sheet 07)

BIAS KILL: PA_BIAS_EN low -> 2N7002 off -> PA_KILL pulled to PA_V8
(10 kohm) -> per device: 47 ohm + 2N7002 pull PA_BIAS_n to GND
(tau = 33 ohm x 101 nF = 3.3 us) and a 2N7002 shorts the integrator
capacitor (the servo restarts from zero). The pull-up is on PA_V8, not on
the logic rail: without PA_3V3 or PA_5V the kill is active.

SERVO (one per device, LM358 on PA_V8 = 8.25 V: output 0 to 6.85 V; the
worst-case part needs 5.9 V for 1.65 A, VGS(Q) max 5.0 V at 150 mA +
1.75 V from Fig. 4 / fit):
  sense: 20 mohm shunt (PA_VDRAIN to PA_DF_n) + INA240A1 (20 V/V):
         0.4 V/A; 1 kohm + 100 nF (1.6 kHz) -> PA_ISNS_n (MCU ADC,
         over-current comparator, servo).
  integrator: Vout = Vset + 1/(Ri Ci) x integral(Vset - Visns),
         Ri 15 kohm, Ci 100 nF (1.5 ms).
  plant: gm 2.5 A/V at 1.65 A (Fig. 4, slope 4.0-4.2 V) x 0.4 V/A = 1.0.
  crossover: 1.0 / (2 pi 1.5 ms) = 106 Hz. Other poles: 1.6 kHz (sense
         RC), 1/(2 pi 1 kohm x 101 nF) = 1.6 kHz (output R into the bias
         node): phase margin about 80 deg (bench_pa_bias).
  The first version had 47 kohm (34 Hz): the part with the highest
  threshold (VGS(Q) 5 V) needed 70 ms to reach Idq, because the
  integrator ramps from zero at (Vset - 0) / (Ri Ci). With 15 kohm the
  worst-case part is at Idq about 30 ms after PTT (bench_pa_bias).
  The servo stays slow against the SSB envelope; a class A stage keeps
  its average drain current, so the servo mainly tracks thermal drift.
  setpoint PA_BIAS_SET: PWM 3.3 V (MCU PB4, TIM3_CH1, 15.6 kHz) - 10 k /
  1 uF - 22 k / (10 k || 1 uF): 0-0.786 V = 0-1.96 A (DC divider
  10/(10+22+10)). 1.65 A needs 84 % duty. The MCU cannot set more than
  1.96 A per device (hardware limit). Ripple below 10 uV.
  One setpoint for both servos (equal Idq); separate sense and servo per
  device (current sharing).

Thresholds (from PA_3V3, ratiometric with the NTC divider):
  PA_OC_TH   22 k / 10 k = 1.031 V = 2.58 A per device (above the
             1.96 A setpoint limit)
  PA_OT_TH   22 k / 15 k = 1.338 V: NTC 100 k (B 4250) = 22 k at 60.4 C
             in the 15 k divider (sheet 07). The NTC sits on the device
             copper; the trip assumes NTC = heat-sink temperature (worst
             case): Tj = 60.4 C + 24.6 W x 3.8 K/W = 154 C at 15 V idle,
             146 C at 13.8 V (Tj max 165 C; bench_pa_thermal). A trip at
             70 C would allow 164 C.
  PA_LOGIC_TH 10 k / 10 k = 1.65 V
  PA_REFL_TH 2.5 W reflected power, see sheet 06 (divider values there).

Sources: TI INA240 SBOS662 (pinout D package, 20 V/V, 400 kHz, IB 90 uA),
TI LM358 SLOS068, TI LM339 SLCS006, Nexperia 74HC21, TI SN74LVC1G74
SCES203 Table 8-1, PD55015-E Fig. 4, DECISIONS.md 6 and 6.1.
"""
from board import sheet, write
import pa_common as P

s, b = sheet("04_bias")

SHUNT = P.fields("PA2512FKE7W0R02E")
INA = P.fields("INA240A1DR", P.sim("INA240A1", "1=INN 2=GND 3=REF2 5=OUT 6=VS 7=REF1 8=INP"))

# ---------------------------------------------------------------- current sense
for n in (1, 2):
    b.two("R", "20m", "PA_VDRAIN", f"PA_DF_{n}", fp=P.FP["2512"], fields=SHUNT)
    b.ic("xqsdr:INA240A1", "INA240A1DR",
         {"8": "PA_VDRAIN", "1": f"PA_DF_{n}", "7": "GND", "3": "GND",
          "5": f"PA_ISNS_RAW_{n}", "6": "PA_5V", "2": "GND", "4": "NC"},
         fp="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", fields=INA)
    P.dec(b, "PA_5V", ["100nF"])
    P.r(b, "1k", f"PA_ISNS_RAW_{n}", f"PA_ISNS_{n}")
    P.c(b, "100nF", f"PA_ISNS_{n}")

# ---------------------------------------------------------------- setpoint
P.r(b, "100k", "PA_BIAS_PWM", "GND")
P.r(b, "10k", "PA_BIAS_PWM", "PA_BSET_F")
P.c(b, "1uF", "PA_BSET_F")
P.r(b, "22k", "PA_BSET_F", "PA_BIAS_SET")
P.r(b, "10k", "PA_BIAS_SET", "GND")
P.c(b, "1uF", "PA_BIAS_SET")

# ---------------------------------------------------------------- servo
b.ic("xqsdr:LM358_1U", "LM358DR2G",
     {"3": "PA_BIAS_SET", "2": "PA_SRV_N_1", "1": "PA_SRV_O_1",
      "5": "PA_BIAS_SET", "6": "PA_SRV_N_2", "7": "PA_SRV_O_2", "8": "PA_V8", "4": "GND"},
     fp="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
     fields=P.fields("LM358DR2G", P.sim("LM358D", "1=OUT1 2=IN1N 3=IN1P 4=GND 5=IN2P 6=IN2N "
                                                  "7=OUT2 8=VCC")))
P.dec(b, "PA_V8", ["100nF"])
for n in (1, 2):
    P.r(b, "15k", f"PA_ISNS_{n}", f"PA_SRV_N_{n}")
    P.c(b, "100nF", f"PA_SRV_N_{n}", f"PA_SRV_O_{n}")
    P.r(b, "1k", f"PA_SRV_O_{n}", f"PA_BIAS_{n}")
    P.n7002(b, "PA_KILL", f"PA_SRV_N_{n}", f"PA_SRV_O_{n}")      # integrator reset
    P.r(b, "33", f"PA_BIAS_{n}", f"PA_KILL_D_{n}")
    P.n7002(b, "PA_KILL", "GND", f"PA_KILL_D_{n}")               # bias kill
P.r(b, "10k", "PA_V8", "PA_KILL")
P.n7002(b, "PA_BIAS_EN", "GND", "PA_KILL")
P.tp(b, "PA_KILL")

# ---------------------------------------------------------------- thresholds
P.r(b, "22k", "PA_3V3", "PA_OC_TH")
P.r(b, "10k", "PA_OC_TH", "GND")
P.r(b, "22k", "PA_3V3", "PA_OT_TH")
P.r(b, "15k", "PA_OT_TH", "GND")
P.r(b, "10k", "PA_3V3", "PA_LOGIC_TH")
P.r(b, "10k", "PA_LOGIC_TH", "GND")
P.dec(b, "PA_OC_TH", ["100nF"])
P.dec(b, "PA_OT_TH", ["100nF"])
P.dec(b, "PA_LOGIC_TH", ["100nF"])

# ---------------------------------------------------------------- comparators
CMP = P.fields("LM339DR2G", P.sim("LM339", "1=OUT2 2=OUT1 3=VCC 4=IN1N 5=IN1P 6=IN2N 7=IN2P "
                                           "8=IN3N 9=IN3P 10=IN4N 11=IN4P 12=GND 13=OUT4 14=OUT3"))
b.ic("xqsdr:LM339_1U", "LM339DR2G",
     {"5": "PA_REFL_TH", "4": "PA_REFL_DET", "2": "PA_FAULT_TRIP_N",
      "7": "PA_OC_TH", "6": "PA_ISNS_1", "1": "PA_FAULT_TRIP_N",
      "9": "PA_OC_TH", "8": "PA_ISNS_2", "14": "PA_FAULT_TRIP_N",
      "11": "PA_OT_TH", "10": "PA_NTC_HS", "13": "PA_FAULT_TRIP_N",
      "3": "PA_5V", "12": "GND"},
     fp="Package_SO:SOIC-14_3.9x8.7mm_P1.27mm", fields=CMP)
P.dec(b, "PA_5V", ["100nF"])
P.r(b, "10k", "PA_FAULT_TRIP_N", "PA_3V3")
b.ic("xqsdr:LM339_1U", "LM339DR2G",
     {"5": "PA_VD_SNS", "4": "PA_VIN_REF", "2": "PA_BIAS_EN",
      "7": "PA_TX_EN", "6": "PA_LOGIC_TH", "1": "PA_BIAS_EN",
      "9": "GND", "8": "PA_LOGIC_TH", "14": "NC",
      "11": "GND", "10": "PA_LOGIC_TH", "13": "NC",
      "3": "PA_5V", "12": "GND"},
     fp="Package_SO:SOIC-14_3.9x8.7mm_P1.27mm", fields=CMP)
P.dec(b, "PA_5V", ["100nF"])
P.r(b, "10k", "PA_BIAS_EN", "PA_3V3")
P.tp(b, "PA_BIAS_EN")

# ---------------------------------------------------------------- logic
b.ic("74xGxx:74LVC1G04", "74LVC1G04",
     {"1": "NC", "2": "PA_PTT_RX_N", "3": "GND", "4": "PA_PTT_ACT", "5": "PA_3V3"},
     fp="Package_TO_SOT_SMD:SOT-23-5",
     fields=P.fields("SN74LVC1G04DBVR", P.sim("LVC1G04", "2=A 4=Y 5=VCC 3=GND", lib=P.CLOCK)))
P.dec(b, "PA_3V3", ["100nF"])
b.ic("xqsdr:74HC21_1U", "74HC21D",
     {"1": "PA_PTT_ACT", "2": "PA_INTLK_OK", "4": "PA_MCU_EN", "5": "PA_FAULT_N",
      "6": "PA_TX_EN",
      "9": "PA_MCU_EN", "10": "PA_FAULT_N", "12": "PA_3V3", "13": "PA_3V3",
      "8": "PA_INTLK_DRV", "3": "NC", "11": "NC", "14": "PA_3V3", "7": "GND"},
     fp="Package_SO:SOIC-14_3.9x8.7mm_P1.27mm",
     fields=P.fields("74HC21D,653", P.sim("HC21", "1=A1 2=B1 4=C1 5=D1 6=Y1 7=GND 8=Y2 9=A2 "
                                                   "10=B2 12=C2 13=D2 14=VCC")))
P.dec(b, "PA_3V3", ["100nF"])
P.r(b, "100k", "PA_TX_EN", "GND")
P.r(b, "100k", "PA_MCU_EN", "GND")
b.ic("xqsdr:74LVC1G74_DCU", "SN74LVC1G74DCUR",
     {"1": "GND", "2": "GND", "7": "PA_FAULT_TRIP_N", "6": "PA_MCU_EN",
      "5": "PA_FAULT", "3": "PA_FAULT_N", "8": "PA_3V3", "4": "GND"},
     fp="Package_SO:VSSOP-8_2.3x2mm_P0.5mm",
     fields=P.fields("SN74LVC1G74DCUR", P.sim("LVC1G74", "1=CLK 2=D 3=QN 4=GND 5=Q 6=CLRN "
                                                         "7=PREN 8=VCC")))
P.dec(b, "PA_3V3", ["100nF"])
P.tp(b, "PA_TX_EN")
P.tp(b, "PA_FAULT_N")

P.check_missing()
write(s)
print("04_bias:", len(b.parts), "parts")
