#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 05: 7 transforming low-pass filters (R_PA 4.5 ohm to 50 ohm) with
relay selection. Values, part numbers and LCSC codes come from
calc/pa_lpf_real.json (read here, not copied by hand).

Topology per band (star, two relays per band, one driver channel):
  PA_RF_OUT (drain DC block, sheet 03) - input relay, both poles in
  parallel (G6S-2F: 2 A carry per pole, 4 A together; worst case filter
  input current 2.84 A at VSWR 3, FILTERS.md 5.7) - filter - output
  relay pole 1 - PA_LPF_BUS (coupler and T/R relay, sheet 06).
  Output relay pole 2 grounds the output of a filter that is not selected
  (NC contact to GND), so an unused filter has a defined state.
  The DC block (sC, 400 nF) of each filter model is the drain DC block on
  sheet 03 (one block for all filters, FILTERS.md 5.1).
Relay choice: G6S-2F DC5 (Omron): rated carry 2 A per pole, contact
  resistance 75 mohm max (two poles in parallel: 38 mohm, 0.07 dB at
  4.5 ohm), 125 VAC / 220 VDC switching voltage, 1000 Vrms open contacts.
  Peak voltage at the 50 ohm side: 58 V at VSWR 3 (FILTERS.md 5.6). The
  relays switch only without RF: the band decoder latches the band code
  while PA_TX_EN is high (hardware, below).
  G6K (main board relay) is rated 1 A carry: not sufficient at 4.5 ohm.
Band select: 3 bits from the TCA9534 (sheet 07) -> 74HC237 (one output
  high at a time: two filters can never be selected together) ->
  TPL7407LA (coils from PA_5V; two G6S coils per channel, 56 mA).
  Code 0 (power-up, bits pulled low) = no filter.
  HARDWARE BAND INTERLOCK (first design: firmware rule only):
  - The 74HC237 has address latches: /LE = PA_TX_EN. While PA_TX_EN is
    high the decoder holds the band code of the moment PTT came on; a
    band change from the MCU during transmit does not move a relay (the
    new code takes effect at PTT off, when the bias is already killed).
  - Y0 (code 0, no filter) goes to PA_BAND_Y0: the bias enable gate
    (sheet 04, LM339 U2) holds the bias off for code 0, so the PA never
    has bias without a filter in the path.
  - A band change just before PTT: the bias waits at least 5.8 ms after
    PA_TX_EN (sheet 04), longer than the relay operate time (4 ms).

Air-core strings: the string parts sit end to end on one axis
  (DECISIONS 6). Mutual inductance raises the string inductance (not in
  the model; FastHenry or a measurement corrects it with the trim
  positions). Each inductive arm of the 160 m, 80 m and 60-40 m filters,
  and each string of three or more parts, has a fallback toroid footprint
  (T50-2, DNP) in parallel, with a 0 ohm link (DNP) in series with it. To
  use the toroid: remove the string, fit the toroid and the link.
  The link carries the arm current, up to 2.75 A RMS at the 4.5 ohm side
  (Irms_A in the JSON): 2512 footprint and a 7 A jumper (Vishay
  CRCW25120000Z0EG; first design: 1206, 2 A class).

Current rating (DNP links excluded): each string part must have an Irms
  rating at or above the worst-case RMS current of its arm (VSWR 3;
  current_ok in calc/pa_lpf_real.json). The generator stops on a string
  with current_ok false. 12-10 m arm 7 was one 1812SMS-R10 (1.7 A) at
  1.77 A; now 56 + 22 + 22 nH (3.0 A parts), same 100 nH
  (calc/part_merges.json, note there). Cost: Monte Carlo A2 40.79 ->
  38.82 dB (600 samples; the 22 nH parts are 5 %), nominal A2 49.1 dB
  unchanged. Accepted with the trim positions, as the misses below.
  ACCEPTED LOW MARGIN (review of 2026-12-10): 12-10 m arms 1 and 3 are
  one 1812SMS-22N each (3.0 A) at 2.79 / 2.88 A RMS worst case: margin
  7 % / 4 %. The current is the VSWR 3 worst case; the reflected-power
  trip opens at VSWR 2.2 (40 m) to 2.7 (6 m) (bench_pa_cpl), so operation stays
  below it. A split into a higher-current string is not possible
  without a new filter response: 22 nH is the smallest value of the
  series (no 2 x 11 nH), and parallel parts are not supported by the
  generator. Decision: accept.

MONTE CARLO MISSES (calc/pa_lpf_real.json, FILTERS.md 5.4/5.5; values
  after the part merges of calc/merge.py, 600 / 1000 samples), decision:
  80 m A2 40.49 / 39.67 dB (limit 40), 6 m A2 45.56 / 44.31 dB (limit 45)
  and RL 16.4 / 15.97 dB (limit 17). 30-20 m passes after the merges (A2
  40.56 / 40.29 dB; before: 37.92 / 39.17 dB). 12-10 m A2 38.82 dB
  (600 samples, limit 40) after the current-rating change above. Nominal
  values meet all targets (A2 48.7 / 54.6 dB). Decision: accept, with measured trim.
  Reasons:
  1. The misses are the worst case of 1000 samples with 5 % tank
     capacitors and 2-5 % inductors; the notch frequencies move with both.
     Replacing only the 5 % capacitors (series pairs of 1 % parts) does
     not remove the inductor part of the spread.
  2. The string mutual inductance and the board parasitics (relay
     inductance, pads) move the notches more than the 0.5-1 dB miss.
     Air-core parts end to end on one axis couple: ESTIMATE +5 to +10 %
     string inductance against the sum of the part values (FastHenry or
     the measurement gives the value); the trim starts with the tank
     capacitors 5-10 % below the calc values in mind. Only
     a measurement on the assembled board can correct them, so each tank
     capacitor and each output shunt capacitor has a DNP trim position
     (0805) in parallel (DECISIONS 6: "the final adjustment uses a
     measurement on the assembled board").
  3. Effect of the miss: 2nd harmonic 0.5-2 dB above the 40 dB target in
     a few percent of boards before trim; the drain H2 is -31 to -26 dBc on
     80 m and 30-20 m (bench_pa_chain), so the output H2 stays below
     -66 dBc even then. 6 m RL 16 dB instead of 17 dB at the drain:
     0.1 dB less power at 15 W (bench_pa_lpf).

ACCEPTED DEVIATION, 12-10 m A3 (bench_pa_lpf, board netlist): 42.4 dB
  at about 320 MHz against the 45 dB target (calc nominal 57.9 dB). This
  is the 11th harmonic of 29 MHz and above. The difference to the calc
  value comes from the board parasitics in the model (relay contact
  inductance 5 nH per pole, capacitor ESL 0.8-1.0 nH, the open-contact
  capacitance of six unused filters on the two buses). A trap capacitor
  does not fix it cheaply: the stop band above 300 MHz is set by the
  parasitic resonances, which move with the layout. Spurious effect:
  the -43 dBc limit needs only that the drain level of the 11th and
  higher harmonics is below -1 dBc; a class A stage near 1 dB
  compression has its high-order harmonics far lower (ESTIMATE: no
  bench measures above H5; bench_pa_chain gives H2-H5 at the antenna).
  Accepted; the bench reports it as a deviation with this limit (42 dB).

Footprints: XR2929SQ (copy of Coilcraft 2929SQ): KiCad 2929SQ footprints by
value (501: xqsdr:L_Coilcraft_2929SQ-501, derived, see its description);
1812SMS: Coilcraft Document 184-2 land pattern (staggered pads). The same
document confirms the Irms ratings of FILTERS.md 7 item 3 (22-56 nH 3.0 A,
68 nH 2.5 A, 100 nH 1.7 A).

Sources: calc/pa_lpf_real.json (values, MPNs, LCSC codes, stress),
calc/FILTERS.md 5, DECISIONS.md 6, Omron G6S data sheet, Nexperia
74HC237 (KiCad 74xx:74HC237: pin 4 /LE, 5 /E1, 6 E2), Vishay D/CRCW e3
(jumper Imax), calc/parts.py
(air-core loss and SRF model, used for the simulation fields).
"""
import json
import math
import os
import sys

from board import sheet, write, HERE
import pa_common as P

sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "calc")))
import parts as calc_parts  # noqa: E402

LPF = json.load(open(os.path.join(HERE, "..", "..", "calc", "pa_lpf_real.json")))
TAG = {"160m": "160", "80m": "80", "60-40m": "6040", "30-20m": "3020",
       "17-15m": "1715", "12-10m": "1210", "6m": "6"}
FALLBACK_BANDS = ("160m", "80m", "60-40m")
AIR = calc_parts.FAMILIES["AIR"]
FP_C = {"0805": "Capacitor_SMD:C_0805_2012Metric", "1206": "Capacitor_SMD:C_1206_3216Metric"}
ESL = {"0805": "0.8n", "1206": "1.0n"}

s, b = sheet("05_lpf")


def l_fp(mpn):
    if mpn.startswith("XR2929SQ-"):
        v = mpn[9:12]
        if v == "501":
            return "xqsdr:L_Coilcraft_2929SQ-501"
        return f"Inductor_SMD:L_Coilcraft_2929SQ-{v}"
    if mpn.startswith("1812SMS-"):
        # Coilcraft Document 184-2 land pattern: staggered pads, NOT a
        # standard 1812 footprint (xqsdr:L_Coilcraft_1812SMS).
        return "xqsdr:L_Coilcraft_1812SMS"
    raise SystemExit(f"no footprint rule for {mpn}")


def l_sim(L, fc):
    """Air-core model at the band centre: Rs + a f^alpha, SRF capacitance."""
    rs, a, al, _r1, cp = AIR.params(L)
    r = rs + a * fc ** al
    return P.sim("LQ", "1=1 2=2", f"L={L:.4g} RS={r:.4g} CP={cp:.4g}")


def string(tag, arm, ind, n1, n2, fc, fallback):
    """Series string of air-core parts from n1 to n2."""
    if not ind.get("current_ok"):
        raise SystemExit(f"{tag} arm {arm}: string {ind['string_nH']} has a part rated "
                         f"{ind.get('min_part_rating_A')} A below the worst-case "
                         f"{ind.get('Irms_A')} A RMS (calc/pa_lpf_real.json current_ok)")
    parts = list(zip(ind["string_nH"], ind["mpn"], ind["jlc"]))
    nodes = [n1] + [f"PA_LPF{tag}_A{arm}_{j}" for j in range(1, len(parts))] + [n2]
    for j, (nh, mpn, jlc) in enumerate(parts):
        b.two("L", f"{nh}nH", nodes[j], nodes[j + 1], fp=l_fp(mpn),
              fields={"LCSC": jlc, "MPN": mpn, **l_sim(nh * 1e-9, fc)})
    if fallback or len(parts) >= 3:
        t = f"PA_LPF{tag}_T{arm}"
        P.jumper_2512(b, n1, t)
        b.two("L", f"T50-2 {ind['L_nH']:.0f}nH", t, n2, fp="xqsdr:L_Toroid_T50_Vertical",
              dnp=True)


def caps(cap, n1, n2):
    part = cap["part"]
    pkg = part["pkg"]
    for _ in range(cap["parallel_parts"]):
        b.two("C", f"{part['C_pF_each']}pF", n1, n2, fp=FP_C[pkg],
              fields={"LCSC": part["jlc"], "MPN": part["mpn"],
                      **P.sim("CESL", "1=1 2=2", f"C={part['C_pF_each']}p LS={ESL[pkg]}")})


def trim(n1, n2):
    b.two("C", "trim", n1, n2, fp=FP_C["0805"], dnp=True)


for k, f in enumerate(LPF):
    tag = TAG[f["name"]]
    fc = 1e6 * math.sqrt(f["band_MHz"][0] * f["band_MHz"][1])
    n_in, n_out = f"PA_LPF{tag}_IN", f"PA_LPF{tag}_OUT"
    coil = f"PA_LPF_COIL_{tag}"
    fb = f["name"] in FALLBACK_BANDS
    # input relay: both poles in parallel
    P.relay(b, coil, n_in, "NC", "PA_RF_OUT", n_in, "NC", "PA_RF_OUT")
    ind = {i["arm"]: i for i in f["inductors"]}
    cap = {c["arm"]: c for c in f["capacitors"]}
    node = n_in
    arms = [(i, a) for i, a in enumerate(f["ladder"]) if a[0] != "sC"]
    last_series = max(i for i, a in arms if a[0] in ("sL", "sLC"))
    last_shunt = max(i for i, a in arms if a[0] == "pC")
    for i, a in arms:
        kind = a[0]
        if kind in ("sL", "sLC"):
            nxt = n_out if i == last_series else f"PA_LPF{tag}_N{i}"
            string(tag, i, ind[i], node, nxt, fc, fb)
            if kind == "sLC":
                caps(cap[i], node, nxt)
                trim(node, nxt)
            node = nxt
        elif kind == "pC":
            caps(cap[i], node, "GND")
            if i == last_shunt:
                trim(node, "GND")
        else:
            raise SystemExit(f"{f['name']}: arm kind {kind}")
    if node != n_out:
        raise SystemExit(f"{f['name']}: the ladder does not end at the output node")
    # output relay: pole 1 to the bus, pole 2 grounds the unused filter
    P.relay(b, coil, n_out, "NC", "PA_LPF_BUS", n_out, "GND", "NC")

# ---------------------------------------------------------------- band select
for net in ("PA_BAND_A", "PA_BAND_B", "PA_BAND_C"):
    P.r(b, "100k", net, "GND")
b.ic("74xx:74HC237", "74HC237D",
     {"1": "PA_BAND_A", "2": "PA_BAND_B", "3": "PA_BAND_C", "4": "PA_TX_EN", "5": "GND",
      "6": "PA_3V3", "15": "PA_BAND_Y0",
      "14": "PA_BAND_Y1", "13": "PA_BAND_Y2", "12": "PA_BAND_Y3", "11": "PA_BAND_Y4",
      "10": "PA_BAND_Y5", "9": "PA_BAND_Y6", "7": "PA_BAND_Y7",
      "8": "GND", "16": "PA_3V3"},
     fp="Package_SO:SOIC-16_3.9x9.9mm_P1.27mm",
     fields=P.fields("74HC237D,653", P.sim("HC237", "1=A0 2=A1 3=A2 4=LEN 5=E1N 6=E2 7=Y7 8=GND "
                                                    "9=Y6 10=Y5 11=Y4 12=Y3 13=Y2 14=Y1 15=Y0 "
                                                    "16=VCC", lib=P.PROT)))
P.dec(b, "PA_3V3", ["100nF"])
P.tpl7407(b, [f"PA_BAND_Y{i}" for i in range(1, 8)],
          [f"PA_LPF_COIL_{TAG[f['name']]}" for f in LPF])
P.dec(b, "PA_5V", ["100nF", "10uF/25V"])

P.check_missing()
write(s)
print("05_lpf:", len(b.parts), "parts")
