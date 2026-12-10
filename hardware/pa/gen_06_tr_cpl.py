#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 06: T/R relay, toroid-free directional coupler, detectors, coupler
sample output.

SIGNAL PATH
  PA_LPF_BUS (sheet 05) - T/R relay K (G6S-2F) pole 1 NO - PA_ANT - J (ANT)
  Receive: PA_ANT - pole 1 NC - PA_RX_MID - pole 2 NC - RF_HF_RX_IN - J (RX
  return coax to the main board HF RX IN). Transmit: pole 2 NO connects
  RF_HF_RX_IN to GND (receiver port shorted, two open contacts in series
  between the antenna and the receiver port).
  The relay coil follows PA_TX_EN (hardware gate) through the TPL7407LA:
  a released relay (no power, no PTT) is the receive position.
  Split mode (main board on its own antenna): the RX return is not
  connected; nothing changes on this board.

COUPLER (no transformer, no toroid)
  Forward and reflected waves: V+ = (V + Z0 I) / 2, V- = (V - Z0 I) / 2.
  Voltage sample a = k V: capacitive divider 8.2 pF / 1 nF at PA_ANT
    (8.2 pF: C0G 250 V, 0603, Murata GQM1875C2E8R2CB12D; PA_ANT has 58 V
    peak at VSWR 3, so a 50 V part is not sufficient)
    (k = 8.2 / 1012.7 = 0.0081 with 2 x 2 pF op-amp input and 0.5 pF pads).
    0.47 ohm in series with the 1 nF: compensates the shunt inductance
    (below).
  Current sample b = R_sh I: the shunt is in the RETURN conductor. The
    shell of the antenna SMA is a separate copper island; four 1.6 ohm
    0805 resistors (0.4 ohm) are the only connection from the island to
    GND. Then b = V(island) is referenced to GND.
    ISLAND RULE (LAYOUT and MECHANICAL, DECISIONS.md 6.2; text note on
    this sheet): the antenna SMA body, its mounting legs and the island
    copper must not touch GND by any other path: no contact to the
    front panel, the heat sink, the enclosure or the bottom GND copper
    (keep-out on all layers under the island, no stitching vias). The
    SMA jacks are vertical through-hole parts (BWSMA-KE-Z001, all four
    leg pads on PA_ANT_SH); panel access is a short pigtail to an
    isolated bulkhead jack (insulating washer or isolated panel hole),
    so the pigtail shield also stays off the panel. A second
    path in parallel with the 0.4 ohm shunt makes the current sample
    wrong: the directivity and the reflected-power trip fail without
    any visible fault.
    Reason: a shunt in the centre conductor has the full line voltage
    (38.7 V peak) on both ends. The difference 0.4 ohm x 0.775 A = 0.31 V
    is 42 dB below the common mode; 25 dB directivity would need about
    70 dB CMRR at 54 MHz. No op-amp has this. In the return conductor the
    sample has no common mode.
  Scale: k = R_sh / Z0 = 0.4 / 50 = 0.008. a + b = 2k V+, a - b = 2k V-.
  At 15 W: V+ = 38.7 V peak, 2k V+ = 0.62 V peak.
  Shunt: 0.55 A rms at 15 W (0.82 A at VSWR 3): 0.12 W (0.27 W) in four
  0805 parts: 30 (68) mW each, rating 125 mW. Loss 0.035 dB.
  Shunt inductance: about 0.6 nH per 0805 with pads, 0.15-0.2 nH for four
  (ESTIMATE): tau = L / R_sh = 0.44 ns, 8.5 deg at 54 MHz (22 dB
  directivity limit). Compensation: R2 = tau / C2 = 0.47 ohm in series with
  the 1 nF gives a the same zero. R2 is a 0402 position: change it after
  a measurement with a 50 ohm load and with an open load.
  Common-mode current on the outside of the antenna feed line also flows
  in the shunt: the coupler reads it as part of the line current (open
  item, report).
  ESD: the shunt (0.4 ohm) takes the discharge to GND.

AMPLIFIERS (ADA4891-2 x 2 on PA_5V, mid-supply reference PA_CPL_REF 2.5 V
from a 10 k / 10 k divider with 10 uF + 1 uF + 100 nF):
  U1A buffer of a (high impedance: the 8.2 pF divider must not see a
      resistive load; 10 kohm bias to the reference only).
  U1B buffer of b. The follower delay (220 MHz: 13 deg at 52 MHz) must be
      the same in both samples: with a buffer only in the a path the
      directivity on 6 m falls to 18 dB (bench_pa_cpl, first version).
  U2A forward: non-inverting sum (a + b) / 2 x gain 2 (510/510) ->
      PA_CPL_FWD = 2k V+ = 0.62 V peak at 15 W. Noise gain 2: -3 dB at
      110 MHz.
  U2B reflected: difference amplifier (510 ohm / 1 kohm, matched
      ratios), gain 1.96 for a and -1.96 for b ->
      PA_CPL_REFL = 2 x 2k V-. Noise gain 3: -3 dB at 73 MHz (-1.7 dB at
      54 MHz: the trip level on 6 m is 1.5 x higher in power).
  b is AC coupled (100 nF, 10 kohm bias to the reference: 160 Hz).
DETECTORS: BAT54S voltage doublers (100 nF in, 10 nF hold, 10 kohm load:
  100 us decay; rise in a few RF cycles) -> PA_FWD_DET, PA_REFL_DET (MCU
  ADC; PA_REFL_DET also to the trip comparator, sheet 04). The MCU
  removes the diode offset with a reading at zero power before each
  transmission (firmware).
TRIP LEVEL, TEMPERATURE COMPENSATED: the doubler output is about
  2 x (Vpeak - VF); VF of each diode falls about 1.5-2 mV/K. With a fixed
  threshold (first design: 47 k / 5.1 k, 0.323 V) the trip power moved
  by much more than 10 % from 0 to 60 C. Now the threshold is made with
  a matched BAT54S (same part, both diodes in series, about 50 uA):
  PA_3V3 - 3.3 k / 1 k (0.767 V, 767 ohm) - BAT54S D1 + D2 - PA_REFL_TH
  - 6.8 kohm to GND, 100 nF. PA_REFL_TH = (0.767 V - 2 VF) x 0.90 =
  about 0.32 V at 25 C; it falls when VF rises (cold) and rises when VF
  falls (hot), as the detector output does. The divider source
  resistance must be low against the 6.8 k load: the share of the diode
  drift that reaches PA_REFL_TH is RL / (RL + Rsource). The first
  version (22 k / 10 k, 8.2 k load: share 0.54) gave +8 % / -8 % trip
  power at -10 / 60 C; with the share 0.90: 1.95 / 1.96 / 1.96 / 1.96 W
  at -10 / 0 / 25 / 60 C (within 0.3 %; fixed threshold: +26 % / -23 %).
  The temperature data of the BAT54 model (EG, XTI) are estimates
  (sim/models/conv.lib): the bench shows the tracking, a measurement
  in a freezer and with a hot-air gun confirms it. bench_pa_cpl ("temp"): trip
  power at -10, 25 and 60 C. Place the reference BAT54S next to the two
  detector BAT54S (same copper temperature; LAYOUT NOTE).
  Trip level at 25 C (bench_pa_cpl, 15 W incident, 7.1 MHz): 1.96 W
  reflected (VSWR 2.1 at 15 W; PA_REFL_TH 0.302 V); on 6 m the reflected
  reading is 1.7 dB lower: trip at about 2.9 W, still below VSWR 3 at
  15 W. The drain over-voltage trip (sheets 03/04) acts in addition.
SAMPLE OUTPUT (RF_CPL_IN, SMA, coax to the main board ADC channel B,
  +10 dBm full scale): PA_CPL_FWD - 100 nF - 100 ohm - 100 ohm shunt:
  source impedance 50 ohm, -6.2 dBm at 15 W forward into 50 ohm
  (16 dB below the ADC full scale; agreed range -10 to 0 dBm).
  bench_pa_cpl measures it.

Antenna SMA: 15 W, 58 V peak at VSWR 3 (FILTERS.md 5.6); an SMA jack
is rated far above this (typically 335 V RMS working voltage, several
100 W at 30 MHz; ESTIMATE from common SMA ratings, check the BAT
WIRELESS drawing).

Sources: Omron G6S data sheet; Murata GQM1875C2E8R2CB12D (C0G 250 V); ADI ADA4891 Rev. E (2.7-5.5 V, 220 MHz,
rail-to-rail output); Nexperia BAT54 series; UNI-ROYAL 0805W8F (0.125 W).
"""
from board import sheet, write
import pa_common as P

s, b = sheet("06_tr_cpl")
BAT = P.fields("BAT54S,215", P.sim("BAT54S_PAIR", "1=A 2=K 3=C", lib=P.CONV))
ADA = P.fields("ADA4891-2ARMZ-R7", P.sim("ADA4891_2", "1=OUTA 2=INAN 3=INAP 4=VSN 5=INBP "
                                                      "6=INBN 7=OUTB 8=VSP"))

# ---------------------------------------------------------------- T/R relay
P.relay(b, "PA_TR_COIL", "PA_ANT", "PA_RX_MID", "PA_LPF_BUS",
        "RF_HF_RX_IN", "PA_RX_MID", "GND")
P.sma(b, "RF_HF_RX_IN")
P.tpl7407(b, ["PA_TX_EN", "PA_INTLK_DRV", "GND", "GND", "GND", "GND", "GND"],
          ["PA_TR_COIL", "PA_INTLK_COIL", "NC", "NC", "NC", "NC", "NC"])
P.dec(b, "PA_5V", ["100nF"])

# ---------------------------------------------------------------- antenna port
P.sma(b, "PA_ANT", "SMA (ANT)", shell="PA_ANT_SH")
b.note("ANTENNA SMA SHELL = COUPLER SHUNT ISLAND (PA_ANT_SH).\n"
       "SMA body, legs and island copper connect to GND ONLY through the\n"
       "four 1.6 ohm shunt resistors. No contact to the front panel, heat\n"
       "sink, enclosure or bottom GND copper: keep-out under the island on\n"
       "all layers, no stitching vias. Vertical SMA: panel access by a\n"
       "short pigtail to an ISOLATED bulkhead (washer or isolated hole).\n"
       "J6002 carries 15 W, 58 V peak at VSWR 3. DECISIONS.md 6.2.")
for _ in range(4):
    # simulation: 1.6 ohm with 0.75 nH (0805 part with pads and vias, ESTIMATE)
    b.two("R", "1.6", "PA_ANT_SH", "GND", fp=P.FP["0805"],
          fields=P.fields(P.r_mpn("1.6", "0805"), P.sim("RL", "1=1 2=2", "R=1.6 L=0.75n")))

# ---------------------------------------------------------------- samples
P.c(b, "8.2pF/250V", "PA_ANT", "PA_CPL_V")
P.c(b, "1nF/C0G", "PA_CPL_V", "PA_CPL_VC")
P.r(b, "0.47", "PA_CPL_VC", "GND")
P.c(b, "1nF/C0G", "PA_CPL_V", "GND", dnp=True)        # divider trim position
P.r(b, "10k", "PA_CPL_V", "PA_CPL_REF")
P.c(b, "100nF", "PA_ANT_SH", "PA_CPL_I")              # b, AC coupled
P.r(b, "10k", "PA_CPL_I", "PA_CPL_REF")

# ---------------------------------------------------------------- amplifiers
# mid-supply reference: divider, decoupled (only DC and small AC currents)
P.r(b, "10k", "PA_5V", "PA_CPL_REF")
P.r(b, "10k", "PA_CPL_REF", "GND")
P.dec(b, "PA_CPL_REF", ["10uF/25V", "1uF", "100nF"])
# U1A buffers a, U1B buffers b: both samples see the same follower delay
b.ic("xqsdr:ADA4891-2", "ADA4891-2ARMZ",
     {"3": "PA_CPL_V", "2": "PA_CPL_VB", "1": "PA_CPL_VB",
      "5": "PA_CPL_I", "6": "PA_CPL_IB", "7": "PA_CPL_IB",
      "8": "PA_5V", "4": "GND"},
     fp="Package_SO:MSOP-8_3x3mm_P0.65mm", fields=ADA)
P.dec(b, "PA_5V", ["100nF", "1uF"])
# forward: (+) = (a + b) / 2 through 1 k / 1 k; gain 1 + 510/510 = 2
P.r(b, "1k", "PA_CPL_VB", "PA_CPL_FP")
P.r(b, "1k", "PA_CPL_IB", "PA_CPL_FP")
P.r(b, "510", "PA_CPL_FWD", "PA_CPL_FN")
P.r(b, "510", "PA_CPL_FN", "PA_CPL_REF")
# reflected: (+) = a x 1k/(510+1k) referred to REF; (-) from b through 510,
# feedback 1 k: OUT = 1.96 x (a - b) around REF
P.r(b, "510", "PA_CPL_VB", "PA_CPL_RP")
P.r(b, "1k", "PA_CPL_RP", "PA_CPL_REF")
P.r(b, "510", "PA_CPL_IB", "PA_CPL_RN")
P.r(b, "1k", "PA_CPL_REFL", "PA_CPL_RN")
b.ic("xqsdr:ADA4891-2", "ADA4891-2ARMZ",
     {"3": "PA_CPL_FP", "2": "PA_CPL_FN", "1": "PA_CPL_FWD",
      "5": "PA_CPL_RP", "6": "PA_CPL_RN", "7": "PA_CPL_REFL",
      "8": "PA_5V", "4": "GND"},
     fp="Package_SO:MSOP-8_3x3mm_P0.65mm", fields=ADA)
P.dec(b, "PA_5V", ["100nF", "1uF"])

# ---------------------------------------------------------------- detectors
for src, ac, det in (("PA_CPL_FWD", "PA_FWD_AC", "PA_FWD_DET"),
                     ("PA_CPL_REFL", "PA_REFL_AC", "PA_REFL_DET")):
    P.c(b, "100nF", src, ac)
    b.ic("Device:D_Dual_Series_AKC", "BAT54S", {"1": "GND", "3": ac, "2": det},
         prefix="D", fp="Package_TO_SOT_SMD:SOT-23", fields=BAT)
    P.c(b, "10nF", det)
    P.r(b, "10k", det, "GND")
# trip threshold (sheet 04 comparator), temperature compensated with a
# matched BAT54S (docstring): (0.767 V - 2 VF) x 0.9 -> about 0.32 V at 25 C
P.r(b, "3.3k", "PA_3V3", "PA_REFL_REF")
P.r(b, "1k", "PA_REFL_REF", "GND")
b.ic("Device:D_Dual_Series_AKC", "BAT54S", {"1": "PA_REFL_REF", "3": "NC",
                                            "2": "PA_REFL_TH"},
     prefix="D", fp="Package_TO_SOT_SMD:SOT-23", fields=BAT)
P.r(b, "6.8k", "PA_REFL_TH", "GND")
P.c(b, "100nF", "PA_REFL_TH")
P.tp(b, "PA_REFL_DET")

# ---------------------------------------------------------------- sample output
P.c(b, "100nF", "PA_CPL_FWD", "PA_CPL_SO")
P.r(b, "100", "PA_CPL_SO", "RF_CPL_IN")
P.r(b, "100", "RF_CPL_IN", "GND")
P.sma(b, "RF_CPL_IN")

P.check_missing()
write(s)
print("06_tr_cpl:", len(b.parts), "parts")
