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
  PA_BIAS_EN   = PA_TX_EN delayed (PA_TX_DLY) AND drain power-good AND
                 valid band (wired AND of three LM339 outputs, U2):
    - PA_TX_DLY: PA_TX_EN through 100 kohm into 100 nF, compared with
      PA_LOGIC_TH (1.65 V). With the 1 Mohm hysteresis resistor to the
      (low) output the node charges to 3.0 V through 90.9 kohm: 1.65 V
      after 9.09 ms x ln(3.0 / 1.35) = 7.3 ms from 0 V, 6.8 ms from
      0.15 V. Worst case (100 nF -10 %, -5 % DC bias derating): 5.8 ms.
      PTT off: 100 nF discharges through 1 kohm and one BAT54S diode into
      the 74HC21 output (tau 0.1 ms, 3 mA peak, below the 4 mA rating);
      it stays at about 0.15 V (diode knee) and decays further through
      the 100 kohm. PTT off kills the bias at once: a second BAT54S pulls
      PA_BIAS_EN low with PA_TX_EN (the delayed node alone would take
      about 90 us). Thus EVERY PTT, also one after a 1 ms gap, waits at
      least 5.8 ms before the bias starts: the T/R relay (G6S operate
      time 4 ms max) is closed first, also after a band change just
      before PTT (filter relays, same 4 ms). bench_pa_bias "reptt"
      checks gaps of 1, 10, 100 and 300 ms.
      First design: the delay came from the PA_VDRAIN power-good RC.
      PA_VDRAIN stays charged for 0.3-0.6 s after PTT off (bias off,
      nothing discharges it), so a quick re-PTT had no delay.
    - Drain power-good: PA_VD_SNS (PA_VDRAIN x 12/112, 470 nF) against
      PA_VIN_REF (PA_VIN x 10/110). The ratio is 0.0909 / 0.1071 =
      0.848; with the 1 Mohm hysteresis resistor from the output
      (10.7 kohm source, +-35 mV) PG comes on above 0.86 x PA_VIN and
      goes off below 0.83 x PA_VIN.
    - SNAP ACTION (review of 2026-12-10): the 1 Mohm hysteresis resistor
      alone acts slowly: into 470 nF (PG) the 35 mV builds up with
      tau = 10.6 kohm x 470 nF = 5 ms, into 100 nF (TX delay) with
      tau = 90.9 kohm x 100 nF = 9 ms. At a slow input crossing the
      output can chatter and pulse PA_KILL. A 1 nF C0G in parallel with
      each 1 Mohm gives an immediate step at each output edge:
      3.3 V x 1 nF / 471 nF = 7 mV (PG) and 3.3 V x 1 nF / 101 nF =
      33 mV (TX delay), then the resistor takes over (the hysteresis
      grows to its DC value, it does not decay). Cost: PA_BIAS_EN rises
      through its 10 kohm pull-up into 2 nF: tau 20 us (bias enable
      only; the kill edge is the LM339 / BAT54S pull-down, fast).
    - Valid band: the band decoder output Y0 (band code 0 = no filter,
      sheet 05) is compared with PA_LOGIC_TH: code 0 holds the bias off.
      The decoder (74HC237) latches the band code while PA_TX_EN is high,
      so a band change during transmit does not move a filter relay
      (sheet 05).
  PA_TX_EN controls the drain switch, the driver supply (sheet 01) and the
  T/R relay (sheet 06). The MCU only reads it (TCA9534, sheet 07).

FAULT LATCH (74LVC1G74, asynchronous use, CLK and D low): any comparator
pulls PA_FAULT_TRIP_N low -> /PRE -> Q = PA_FAULT high, /Q = PA_FAULT_N
low -> PA_TX_EN low, interlock loop open. Reset: PA_MCU_EN low (/CLR).
The MCU re-arms by PA_MCU_EN low then high; a fault that is still present
sets the latch again at once (/PRE low, /CLR high -> Q high).
Trip sources (LM339, open collector, wired OR):
  1 reflected power > PA_REFL_TH (coupler detector, sheet 06; the
    threshold has a matched BAT54S for temperature compensation)
  2 device 1 current > 2.58 A,  3 device 2 current > 2.58 A
  4 heat-sink NTC above 52.5 C (PA_NTC_HS, sheet 07)
  5 heat-sink NTC open (or colder than -22 C): an open NTC reads as the
    coldest value, so without this trip it would disable trip 4.
    PA_NTC_HS < PA_NTC_OPEN_TH (100 k / 1 k from PA_3V3 = 32.7 mV; NTC
    1.5 Mohm = -22 C). Open NTC: PA_NTC_HS is held at 0 V by 15 kohm;
    the LM339 input bias currents (2 x 250 nA max, out of the pins) give
    7.5 mV max, below the threshold.
  7 PA_VIN under-voltage, 8 PA_VIN over-voltage (input window; system
    review P3 and user request 2026-12-11). Divider PA_VIN - 75 k -
    PA_VIN_UV - 8.66 k - PA_VIN_OV - 15 k - GND (98.66 k), against
    PA_OVP_REF (2.500 V):
      UV: PA_VIN_UV = PA_VIN x 23.66 / 98.66 < 2.5 V: below 10.42 V
          (hysteresis 1 Mohm from PA_FAULT_TRIP_N into 18.0 kohm: trips
          at about 10.36 V falling, releases at about 10.61 V rising).
      OV: PA_VIN_OV = PA_VIN x 15 / 98.66 > PA_VIN_OV_TH (2.5 V through
          10 kohm, 1 Mohm from PA_FAULT_TRIP_N): above about 16.49 V,
          release below about 16.27 V.
    1 nF on each node (18 us): fast enough for a hot plug (the bias is
    killed within tens of microseconds; the SMBJ24A takes the edge).
    Both outputs go into the PA_FAULT_TRIP_N wired OR: latch set, bias
    killed, PA_TX_EN low (drain switch and driver supply off), interlock
    open. The latch holds until the MCU re-arms with PA_VIN back in the
    window (11-16 V; PA_VIN_MON on the ADC). At power-up the reference
    rises with PA_3V3 after PA_VIN, so the UV trip does not set the
    latch at a normal power-up. At 24 V PA_VIN_UV is 5.76 V, above the
    LM339 common-mode range (VCC - 2 V) but below its 36 V input rating;
    the output stays correct because the other input (2.5 V) is inside
    the range (LM339 data sheet). Benches: bench_pa_vin.
  6 drain over-voltage: PA_CLAMP_SNS (clamp node x 0.0855, 0.1 %
    divider, sheet 03) > PA_OVP_REF (REF3325, 2.500 V +-0.15 %,
    30 ppm/K): clamp node above 29.24 V nominal, 28.89-29.54 V worst
    case (tolerance stack on sheet 03), between the normal clamp node
    (27.9 V) and the TVS conduction (30.0 V at -10 C). LM339 U3 unit 1. The reference is a precision part,
    not a PA_3V3 divider: PA_3V3 (+-1.5 %) alone takes half of the
    window. With the 2.5 V reference the LM339 offset (9 mV) is 0.36 %.
    PA_CLAMP_SNS above 3.0 V (clamp node above 35 V) is outside the
    LM339 input range (VCC - 2 V); the output stays correct because the
    other input (2.5 V) is inside it (LM339 data sheet, input
    common-mode note). No reference (PA_3V3 off): PA_OVP_REF = 0 V,
    the comparator trips (fail-safe direction).

BIAS KILL: PA_BIAS_EN low -> 2N7002 off -> PA_KILL pulled to PA_V8
(10 kohm) -> per device: 33 ohm + 2N7002 pull PA_BIAS_n to GND
(tau = 33 ohm x 101 nF = 3.3 us) and a 2N7002 shorts the integrator
capacitor (the servo restarts from zero). The pull-up is on PA_V8, not on
the logic rail: without PA_3V3 or PA_5V the kill is active.

SERVO (one per device, OPA2171 on PA_V8 = 8.25 V):
  Gate range: the worst-case part needs 6.07 V for 1.65 A (VGS(Q) max
  5.0 V at 150 mA + slope of Fig. 4). The first design had an LM358:
  its output swings to 1.5-3 V below VCC (TI SLOS068AB, 5.7: 2 V typ,
  3 V max at RL >= 10 kohm), so with PA_V8 at its minimum (7.85 V, LM317M
  VREF 1.2 V) the maximum output is 4.85-6.35 V: margin below 0.5 V or
  negative. OPA2171 (TI SBOS516H): rail-to-rail output, (V+) - 0.35 V
  over temperature at 10 kohm (the DC load here is only the kill FET
  leakage): 7.5 V minimum, margin 1.4 V. Supply 4.5-36 V; input range
  (V-) - 0.1 V to (V+) - 2 V (inputs below 1 V).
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
  1 uF - 30.1 k / (10 k || 1 uF): DC divider 10 / 50.1, 0-0.659 V =
  0-1.647 A nominal. The MCU cannot set more than this per device
  (HARDWARE LIMIT). Ripple below 10 uV.
  Limit tolerance stack (review of 2026-12-10, A3):
    PA_3V3 (TPS7A2033, PWM high level)        +-1.5 %
    divider 10 k / 30.1 k / 10 k, 1 %: (1 - 0.1996) x 2 %   +-1.6 %
    shunt 20 mohm 1 %                          +-1.0 %
    INA240A1 gain error                        +-0.2 %
    INA240A1 offset 25 uV / 20 mohm = 1.25 mA  +-0.08 %
    OPA2171 offset 1.8 mV / 0.659 V            +-0.27 %
    sum +-4.65 %: limit 1.57-1.72 A (with 28.7 k: 1.62-1.77 A, Tj
    152 C at the trip point, above the 150 C design limit).
  DESIGN IDQ 1.50 A per device (DECISIONS.md 6.2, decision of
  2026-12-10; was 1.65 A): 91 % PWM nominal (1.50 x 0.4 / 0.659 V).
  The setpoint is below the hardware limit on every board (low corner
  1.57 A), so the servo, not the limit, sets Idq. Setpoint table and
  trim rule: firmware/NOTES.md section 6.
  One setpoint for both servos (equal Idq); separate sense and servo per
  device (current sharing).

THERMAL LIMIT (bench_pa_thermal; DECISIONS.md 6.1/6.2): worst case 15 V
input, 35 C ambient, Rsa 0.4 K/W, 3.8 K/W junction to heat sink, MCU
fault at 100 % PWM. First design: limit 1.96 A, trip 60.4 C: 29.1 W per
device, heat sink 59.5 C in steady state, Tj 170 C (above Tj max 165 C),
no trip before it. Now: limit 1.647 A nominal, 1.723 A at the high
tolerance corner (25.6 W at 14.84 V drain) and trip 52.5 C:
Tj <= 52.5 + 25.6 x 3.8 = 149.7 C at the trip point, and in steady
state below the trip the heat sink is colder. Cost: at 13.8 V and 35 C
ambient the heat sink reaches 54.2 C with Rsa 0.4 K/W in continuous
class A transmit, so the trip opens the PA; continuous transmit at 35 C
ambient needs Rsa <= 0.35 K/W (51.8 C).

Thresholds (from PA_3V3, ratiometric with the NTC divider):
  PA_OC_TH   22 k / 10 k = 1.031 V = 2.58 A per device (above the
             1.72 A worst-case setpoint limit; trips a servo or gate
             failure)
  PA_OVP_REF REF3325 2.500 V (drain over-voltage trip 6; REF33xx data
             sheet Rev. I: +-0.15 %, 30 ppm/K, supply up to 5.5 V, +-5 mA).
             Supply PA_3V3; 100 nF on input and output (CHECK the
             output-capacitor range in the data sheet).
  PA_OT_TH   20 k / 10 k = 1.100 V: NTC 100 k (B 4250) = 30.0 k at
             52.5 C in the 15 k divider (sheet 07). The NTC reads the
             heat sink at HS5 (sheet 07 layout note); the trip is a
             heat-sink temperature.
  PA_NTC_OPEN_TH 100 k / 1 k = 32.7 mV (trip 5).
  PA_LOGIC_TH 10 k / 10 k = 1.65 V
  PA_REFL_TH reflected-power trip, see sheet 06 (temperature
             compensated threshold there).

Bring-up aids (BRINGUP.md section 10): test points on the trip and
servo nodes, three hardware-driven LEDs (PWR = PA_3V3, TX = PA_TX_EN,
FLT = latched fault PA_FAULT), GND test point.

Sources: TI REF33xx (Rev. I), TI INA240 SBOS662 (pinout D package, 20 V/V, 400 kHz, IB 90 uA),
TI OPA2171 SBOS516H, TI LM358 SLOS068AB, TI LM339 SLCS006, Nexperia
74HC21, TI SN74LVC1G74 SCES203 Table 8-1, Nexperia BAT54 series,
PD55015-E Fig. 4, DECISIONS.md 6 and 6.1.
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
P.r(b, "30.1k", "PA_BSET_F", "PA_BIAS_SET")       # hardware limit 1.647 A (1.57-1.72 A)
P.r(b, "10k", "PA_BIAS_SET", "GND")
P.c(b, "1uF", "PA_BIAS_SET")

# ---------------------------------------------------------------- servo
b.ic("xqsdr:OPA2171_1U", "OPA2171AIDR",
     {"3": "PA_BIAS_SET", "2": "PA_SRV_N_1", "1": "PA_SRV_O_1",
      "5": "PA_BIAS_SET", "6": "PA_SRV_N_2", "7": "PA_SRV_O_2", "8": "PA_V8", "4": "GND"},
     fp="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
     fields=P.fields("OPA2171AIDR", P.sim("OPA2171", "1=OUTA 2=INAN 3=INAP 4=VSN 5=INBP "
                                                    "6=INBN 7=OUTB 8=VSP", lib=P.PROT)))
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
P.r(b, "20k", "PA_3V3", "PA_OT_TH")                 # 52.5 C
P.r(b, "10k", "PA_OT_TH", "GND")
P.r(b, "100k", "PA_3V3", "PA_NTC_OPEN_TH")          # open NTC (-22 C)
P.r(b, "1k", "PA_NTC_OPEN_TH", "GND")
P.r(b, "10k", "PA_3V3", "PA_LOGIC_TH")
P.r(b, "10k", "PA_LOGIC_TH", "GND")
P.dec(b, "PA_OC_TH", ["100nF"])
# Drain over-voltage trip reference (trip 6): REF3325, pins 1 IN, 2 OUT, 3 GND
# (DBZ, same pin order as the KiCad REF3025 symbol).
b.ic("Reference_Voltage:REF3025", "REF3325AIDBZR",
     {"1": "PA_3V3", "2": "PA_OVP_REF", "3": "GND"}, fp="Package_TO_SOT_SMD:SOT-23",
     fields=P.fields("REF3325AIDBZR", P.sim("REF33", "1=IN 2=OUT 3=GND", "VOUT=2.5")))
P.dec(b, "PA_3V3", ["100nF"])
P.dec(b, "PA_OVP_REF", ["100nF"])
P.dec(b, "PA_OT_TH", ["100nF"])
P.dec(b, "PA_NTC_OPEN_TH", ["100nF"])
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
# U3: unit 1 drain over-voltage trip (sheet 03 clamp node divider);
# unit 2 PA_VIN under-voltage, unit 3 PA_VIN over-voltage (input window,
# docstring trips 7 and 8); unit 4 unused
b.ic("xqsdr:LM339_1U", "LM339DR2G",
     {"5": "PA_OVP_REF", "4": "PA_CLAMP_SNS", "2": "PA_FAULT_TRIP_N",
      "7": "PA_VIN_UV", "6": "PA_OVP_REF", "1": "PA_FAULT_TRIP_N",
      "9": "PA_VIN_OV_TH", "8": "PA_VIN_OV", "14": "PA_FAULT_TRIP_N",
      "11": "GND", "10": "PA_LOGIC_TH", "13": "NC",
      "3": "PA_5V", "12": "GND"},
     fp="Package_SO:SOIC-14_3.9x8.7mm_P1.27mm", fields=CMP)
P.dec(b, "PA_5V", ["100nF"])
# Input window divider: PA_VIN - 75k - PA_VIN_UV - 8.66k - PA_VIN_OV - 15k - GND
P.r(b, "75k", "PA_VIN", "PA_VIN_UV")
P.r(b, "8.66k", "PA_VIN_UV", "PA_VIN_OV")
P.r(b, "15k", "PA_VIN_OV", "GND")
P.c(b, "1nF", "PA_VIN_UV")
P.c(b, "1nF", "PA_VIN_OV")
P.r(b, "1M", "PA_FAULT_TRIP_N", "PA_VIN_UV")          # UV hysteresis
P.r(b, "10k", "PA_OVP_REF", "PA_VIN_OV_TH")
P.r(b, "1M", "PA_FAULT_TRIP_N", "PA_VIN_OV_TH")       # OV hysteresis
# U2: bias enable (drain PG, TX delay, valid band) and open-NTC trip
b.ic("xqsdr:LM339_1U", "LM339DR2G",
     {"5": "PA_VD_SNS", "4": "PA_VIN_REF", "2": "PA_BIAS_EN",
      "7": "PA_TX_DLY", "6": "PA_LOGIC_TH", "1": "PA_BIAS_EN",
      "9": "PA_LOGIC_TH", "8": "PA_BAND_Y0", "14": "PA_BIAS_EN",
      "11": "PA_NTC_HS", "10": "PA_NTC_OPEN_TH", "13": "PA_FAULT_TRIP_N",
      "3": "PA_5V", "12": "GND"},
     fp="Package_SO:SOIC-14_3.9x8.7mm_P1.27mm", fields=CMP)
P.dec(b, "PA_5V", ["100nF"])
P.r(b, "10k", "PA_BIAS_EN", "PA_3V3")
P.r(b, "1M", "PA_BIAS_EN", "PA_VD_SNS")             # PG hysteresis
P.c(b, "1nF/C0G", "PA_BIAS_EN", "PA_VD_SNS")         # snap action (docstring)
P.r(b, "1M", "PA_BIAS_EN", "PA_TX_DLY")             # delay comparator hysteresis
P.c(b, "1nF/C0G", "PA_BIAS_EN", "PA_TX_DLY")         # snap action
# TX delay with a fast reset at PTT off (relay operate time, see docstring)
P.r(b, "100k", "PA_TX_EN", "PA_TX_DLY")
P.c(b, "100nF", "PA_TX_DLY")
P.r(b, "1k", "PA_TX_DLY", "PA_TX_DLY_R")
# BAT54S: D1 (pin 1 anode, pin 3 cathode) discharges PA_TX_DLY into
# PA_TX_EN; D2 (pin 3 anode, pin 2 cathode) is shorted (both on PA_TX_EN).
b.ic("Device:D_Dual_Series_AKC", "BAT54S", {"1": "PA_TX_DLY_R", "3": "PA_TX_EN",
                                            "2": "PA_TX_EN"},
     prefix="D", fp="Package_TO_SOT_SMD:SOT-23",
     fields=P.fields("BAT54S,215", P.sim("BAT54S_PAIR", "1=A 2=K 3=C", lib=P.CONV)))
# Fast bias kill at PTT off: the delayed input of the comparator follows
# PA_TX_EN only after the 100 nF discharge (about 90 us), so a second
# BAT54S (D1 again, D2 shorted) pulls PA_BIAS_EN low directly with
# PA_TX_EN (0.3 V, below the 2N7002 threshold; 0.33 mA from the 10 k
# pull-up into the 74HC21 output).
b.ic("Device:D_Dual_Series_AKC", "BAT54S", {"1": "PA_BIAS_EN", "3": "PA_TX_EN",
                                            "2": "PA_TX_EN"},
     prefix="D", fp="Package_TO_SOT_SMD:SOT-23",
     fields=P.fields("BAT54S,215", P.sim("BAT54S_PAIR", "1=A 2=K 3=C", lib=P.CONV)))
P.tp(b, "PA_BIAS_EN")
P.tp(b, "PA_TX_DLY")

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

# ---------------------------------------------------------------- bring-up aids
# Test points (BRINGUP.md section 10). PA_BIAS_n is the DC side of the
# 22 ohm swamping resistor with 100 nF + 1 nF to GND (sheet 03), not the
# gate RF node: the pad adds no stub on the gate.
for net in ("PA_CLAMP_SNS", "PA_OVP_REF", "PA_ISNS_1", "PA_ISNS_2", "PA_BIAS_1",
            "PA_BIAS_2", "PA_OC_TH", "PA_OT_TH", "PA_FWD_DET", "PA_BIAS_SET"):
    P.tp(b, net)
P.tp(b, "GND")
# Status LEDs, driven by hardware (no firmware): red 0603 (KT-0603R),
# 1 kohm from PA_3V3: (3.3 - 1.9) / 1 k = 1.4 mA. TX and FAULT through a
# 2N7002 so the LED current does not load the logic outputs (gate input
# only: 74HC21 output, 74LVC1G74 Q).
# Sim.Pins: symbol pin 2 (A) is the model anode (system review M4: the
# export had the cathode first, so the LEDs were reversed in SPICE).
LED_SIM = P.sim("LED_RED", "1=K 2=A")


def led(name, cath):
    b.two("D", name, cath, f"PA_LED_{name}_A", lib_id="Device:LED",
          fp="LED_SMD:LED_0603_1608Metric", fields=P.fields("KT-0603R", LED_SIM))
    P.r(b, "1k", "PA_3V3", f"PA_LED_{name}_A")


led("PWR", "GND")                                   # PA_3V3 present
led("TX", "PA_LED_TX_K")
P.n7002(b, "PA_TX_EN", "GND", "PA_LED_TX_K")        # on with PA_TX_EN
led("FLT", "PA_LED_FLT_K")
P.n7002(b, "PA_FAULT", "GND", "PA_LED_FLT_K")       # on while the fault latch is set

P.check_missing()
write(s)
print("04_bias:", len(b.parts), "parts")
