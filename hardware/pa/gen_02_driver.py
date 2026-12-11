#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 02: driver. RF_HF_TX_OUT (SMA from the main board) - 3 dB pad -
PHA-13HLN+ - ADT4-6T+ (50 ohm to 12.5 ohm) - PA_GDRV (gates, sheet 03).

Gain budget (board netlist, hardware/sim/bench_pa_chain.py; the model gain
of the PD55015 is up to 0.6 dB high, bench_pa_model.py):
  input from the main board: +3.3 dBm (1.8 MHz) to +1.6 dBm (54 MHz) at
    the DAC maximum (coordinator, 2026-12-10).
  3.2 dB pad: input match (PHA-13HLN+ input RL 10.8 dB at 1 MHz becomes
    better than 16 dB) and a defined source for the main-board filter.
  PHA-13HLN+: 24.6 dB (data sheet p.2: 25.0 dB at 1 MHz, 24.3 at 20 MHz).
  ADT4-6T+ and the final stage: 21-22 dB transducer gain from the 50 ohm
    driver output to the 4.5 ohm drain load (flat to +-0.2 dB, sheet 03).
  Total small-signal gain (SMA to the drain load): 45 dB; 15 W
  (41.8 dBm) at about -2.5 dBm input. Margin to the DAC maximum: 4 dB at
  54 MHz (3.5 dB with the model correction).
Driver level at 15 W: about +16 dBm into the transformer, 10 dB below the
PHA-13HLN+ P1dB (+26.2 dBm at 1 MHz, +27.3 dBm at 20 MHz).
PHA-13HLN+ absolute maximum input: +10 dBm (1-10 MHz, continuous); the
DAC maximum is +3.3 dBm minus 3 dB.

Transformer: ADT4-6T+ (impedance ratio 4, 0.06-300 MHz, 0.25 W, DC 30 mA:
both windings are DC free here). The 50 ohm driver drives the 200 ohm
(secondary) winding; the gate network (2 x 22 ohm swamping, 11 ohm) loads
the primary: 12.5 ohm on the primary is 50 ohm on the secondary. This is a
stocked SMD transformer at 0.03 W, not a hand-wound part (DECISIONS 6:
the decision excludes hand-wound magnetics). Secondary centre tap (pin 5)
not connected.

PHA-13HLN+ application circuit (data sheet p.4, characterised circuit):
L1 15 uH LQH32DN150K53L, C5 1000 pF + C6 10 uF on Vdd, C4/C2 2.2 uF DC
blocks (here 1 uF X7R: X = 0.09 ohm at 1.8 MHz), R1 1500 ohm + C3 0.1 uF
feedback pin 3 to pin 1. L2/C1 (input match above 500 MHz) are not used.
Supply PA_V8_DRV is switched by PA_TX_EN (sheet 01).
"""
from board import sheet, write
import pa_common as P

s, b = sheet("02_driver")

P.sma(b, "RF_HF_TX_OUT")
b.ic("Device:D_TVS", "PESD5V0C1BSF", {"1": "RF_HF_TX_OUT", "2": "GND"}, prefix="D",
     fp="Diode_SMD:Nexperia_DSN0603-2_0.6x0.3mm_P0.4mm",
     fields=P.fields("PESD5V0C1BSFYL"), sim=False)
# 3.2 dB pi pad from JLC basic parts: 330 / 22 / 330 ohm (exact 3 dB:
# 292 / 17.6 ohm). Input impedance 54.6 ohm with a 50 ohm load.
P.r(b, "330", "RF_HF_TX_OUT", "GND")
P.r(b, "22", "RF_HF_TX_OUT", "PA_PAD_OUT")
P.r(b, "330", "PA_PAD_OUT", "GND")
P.c(b, "1uF", "PA_PAD_OUT", "PA_DRV_IN")
# Drive mute (system review P6): a 2N7002 from PA_PAD_OUT to GND, gate
# PA_KILL. PA_KILL is high whenever the bias is off (PTT off, the bias
# delay, any fault), so the driver input is shorted at once (Ron about
# 2-3 ohm against the 54 ohm node: about -20 dB). Before: after a trip
# the PHA-13HLN+ kept driving the gates for about 0.3 ms from C2004, and
# the devices conducted on the RF peaks with the gate DC at 0 V (6 m,
# open or shorted antenna: 0.5-0.7 A, VDS 37.4 V). In transmit the FET
# is off (gate low); its output capacitance (about 25 pF, 2N7002) loads
# the 50 ohm input: X = 118 ohm at 54 MHz (bench_pa_chain 6 m drive).
# The node has no DC (330 ohm to GND) and the drive is +3 dBm max
# (0.45 V peak), so the body diode stays off.
P.n7002(b, "PA_KILL", "GND", "PA_PAD_OUT")

b.ic("xqsdr:PHA-13LN", "PHA-13HLN+", {"1": "PA_DRV_IN", "3": "PA_DRV_OUT", "2": "GND"},
     fp="xqsdr:SOT-89-3_MiniCircuits_DF782_ThermalVias",   # FOOTPRINTS.md (DF782 land pattern)
     fields=P.fields("PHA-13HLN+", P.sim("PHA13HLN", "1=RFIN 3=RFOUT 2=GND")))
P.r(b, "1.5k", "PA_DRV_OUT", "PA_DRV_FB")
P.c(b, "100nF", "PA_DRV_FB", "PA_DRV_IN")
# L1: LQH32DN150K53L, 15 uH +-10 %, DCR 0.97 ohm max (Murata); the
# Mini-Circuits characterisation board uses this part at 234 mA.
# Model: SRF about 25 MHz (CP 2.7 pF, ESTIMATE).
b.two("L", "15uH", "PA_V8_DRV", "PA_DRV_OUT", fp="Inductor_SMD:L_1210_3225Metric",
      fields=P.fields("LQH32DN150K53L", P.sim("LQ", "1=1 2=2", "L=15u RS=0.8 CP=2.7p")))
P.dec(b, "PA_V8_DRV", ["1nF", "10uF/25V"])
P.c(b, "1uF", "PA_DRV_OUT", "PA_XF_SEC")

b.ic("xqsdr:ADT4-6T", "ADT4-6T+",
     {"3": "PA_GDRV", "1": "GND", "4": "PA_XF_SEC", "6": "GND", "5": "NC", "2": "NC"},
     prefix="T", fp="RF_Mini-Circuits:Mini-Circuits_CD637_H5.23mm",
     fields=P.fields("ADT4-6T+", P.sim("ADT4_6T", "3=PD 1=P 4=SD 6=S 5=CT", lib=P.CONV)))
P.tp(b, "PA_GDRV")

P.check_missing()
write(s)
print("02_driver:", len(b.parts), "parts")
