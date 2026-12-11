#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 03: HF receive front end, 1.8-54 MHz, and LW/MW arm 0.04-1.71 MHz.

Signal path (CONNECTIONS.md section 5):
  RF_HF_RX_IN (SMA) - GDT, ESD diode, 100 kohm static bleed - DC block
  - RF_HF_BPF_IN - 6 band-pass filters + bypass, relay cascade
  - RF_HF_BPF_OUT - limiter 1 (BAV99) - PE4312 step attenuator
  - RF_HF_ATT_OUT - preamp PHA-13LN+ with limiter 2 (BAT54S) or bypass
  - RF_HF_PRE_OUT - LW/MW output relay (released) - RF_HF_AAF_IN
  - anti-alias LPF aaf_54m - RF_HF_AAF_OUT
  LW/MW arm (energised): RF_HF_BPF_IN - 17-10 m input relay (released)
  - LW/MW input relay - low-pass lpf_lw_mw - limiter 3 (BAV99)
  - LW/MW output relay - RF_HF_AAF_IN. The PE4312 and the preamp are
  not in this path (see "LW/MW arm").

Interface to sheet 04: RF_HF_AAF_OUT, 50 ohm single-ended. Sheet 04 has
the 49.9 ohm termination and the ADT1-6T+ transformer (the filter is
designed for a 50 ohm load).

Protection (design choice and reason):
  - GDT SMD4532-075NF (75 V, 0.5 pF, 3 kA) at the connector: lightning and
    static energy. PESD5V0C1BSF (0.2 pF, 5 V stand-off; +24 dBm is 5 V
    peak) for fast ESD edges that the GDT does not catch. 100 kohm drains
    static charge (0.02 dB loss).
  - DC block 1 uF / 50 V X7R 0805 (CL21B105KBFNNNE, JLC basic part;
    was 100 nF 0402 before the LW/MW arm): no DC from the antenna (a
    bias-tee on the cable) reaches the bypass path, the limiter or the
    PE4312 (RF pins must be at 0 V DC, DOC-81482-5 Table 10 note 3). It
    is also the high-pass corner of the LW/MW arm: 4.0 ohm at 40 kHz in
    the 100 ohm loop (0.007 dB; 100 nF would be 40 ohm, 0.64 dB), -3 dB
    at about 1.6 kHz. With 12 V from a bias-tee on the cable the X7R
    keeps more than half of its value (0.2 dB at 40 kHz). X7R is
    acceptable here: the RF voltage across it is millivolts at
    in-band levels, so its voltage coefficient makes no distortion.
  - GDT (0.5 pF), ESD diode (0.2 pF) and 100 kohm bleed: no effect at
    40 kHz (shunt impedances above 8 Mohm / 20 Mohm / 100 kohm).
  - Limiter 1, two BAV99 anti-parallel pairs in parallel, AFTER the filter bank at
    RF_HF_BPF_OUT. Reason: a diode limiter is a nonlinear part; behind the
    band-pass filter only in-band signals reach it, so strong broadcast
    signals outside the band make no intermodulation in it. The filters,
    the relays (125 VAC rated) and the 50 V C0G capacitors take the
    voltage up to the GDT spark-over. With two pairs in parallel the
    PE4312 input is +9.6 dBm for +20 dBm at the SMA and +11.6 dBm for
    +27 dBm (bench_hf_rx.py, maximum-VF model); with one pair it was
    +13.1 dBm at +27 dBm, above the +12.5 dBm limit at 2 MHz. This keeps the PE4312 input inside its derated CW
    limit (+11.5 dBm at 1 MHz, +12.5 dBm at 1.8 MHz, Figure 4) and the
    ADC input in the preamp-bypass path below its absolute maximum.
  - Limiter 2, BAT54S anti-parallel pair at the preamp input (relay side
    of the DC block, 0 V DC). PHA-13LN+ absolute maximum input is +6 dBm
    at 1-10 MHz (+8 dBm above 10 MHz). With the PE4312 at 0 dB and the
    filter bank in bypass, limiter 1 lets about +10 dBm through; the
    BAT54S pair holds the preamp input at +5.1 dBm for +20 dBm at the SMA
    and at about +6 dBm for +25 dBm (bench_hf_rx.py, maximum-VF diode
    models). Survival level of the front end: +25 dBm CW at the SMA.
    The limiter is after the attenuator, so its level at ADC full scale
    does not depend on the attenuator setting: about -15 dBm (0.056 V
    peak) at the preamp input. Estimated third-order distortion of the
    Schottky pair at that level: about -74 dBc (exponential diode law),
    -86 dBc at -6 dBFS; the PHA-13LN+ itself (OIP3 +40 dBm) gives about
    -72 dBc for two tones at -6 dBFS each. A higher-barrier diode would
    be cleaner but clamps too high (series resistance).
  - Overdrive of the ADC: a saturated preamp (input above about -2 dBm)
    is clamped at the ADC pins on sheet 04 (BAT15-04W).

Band-pass bank (calc/filters_final.json, read here):
  bpf_160m, bpf_80m, bpf_60_40m, bpf_30_20m, bpf_17_10m, bpf_6m.
  One G6K-2F-Y per filter, pole 1 on the input side, pole 2 on the output
  side, except bpf_17_10m (two relays, see below). The relays form a
  cascade: a relay energised selects its filter; released, it passes the
  signal to the next relay. Cascade order from the input: 17-10 m, 160 m,
  80 m, 60-40 m, 30-20 m, 6 m. All released = bypass (the NC1 and NC2
  contacts of the last relay are joined). Power-up and firmware fault
  state: bypass. The FPGA line HFRX_BPF_Kn and the driver input n stay
  with the band (BANDS), not with the cascade position.
  Isolation of the unselected filters: an unselected filter is open at
  both ends (two open contacts, 0.16 pF each: 46 dB at 100 MHz each). The
  selected filter's signal passes the NC contacts of the relays before
  it; each of these single relays couples its two poles (estimate
  0.16 pF). The low-frequency filters, which need stop-band attenuation up
  to 60 MHz, are early in the cascade (fewest single relays before them).
  The 6 m filter is last (its stop band is below 30 MHz, where the
  coupling is small). bench_hf_rx.py includes these capacitances.
  Alias stop band of bpf_17_10m (review round 3, M3): the ADC samples at
  80 MSPS, so 50.3-62 MHz folds onto 18-29.7 MHz (80 MHz - f). The
  anti-alias LPF aaf_54m passes up to 54 MHz and stops only from 80 MHz,
  so the band-pass filter alone must stop 50-62 MHz: >= 55 dB (mask in
  calc/hf_filters.py; the first design gave only 20.5 dB at 50.3 MHz).
  98-110 MHz also folds onto the band; there the AAF adds >= 50 dB.
  With one relay (filter input on pole 1, output on pole 2) and four
  relays before it, the pole-to-pole coupling (5 x 0.16 pF) bypassed the
  filter: 39.2-40.1 dB at 50-62 MHz (bench_hf_rx.py, 2026-12-11). Fix
  (user decision 2026-12-11): the 17-10 m filter is first in the cascade
  (no single relay before it) and has its own input relay and output
  relay, so its input and output are never on one relay body. Pole 1 of
  each switches the signal; pole 2 is a shunt to GND (COM2 = GND, NO2 =
  the next cascade node): when 17-10 m is selected, the rest of the
  cascade is at GND at both ends, so the open NC contacts (0.16 pF each)
  cannot couple the input to the output through the bypass joint. The
  pole-to-pole capacitance of these relays is then a 0.16 pF shunt at
  RF_HF_BPF_IN and RF_HF_BPF_OUT (-j18 kohm at 54 MHz). Both coils are on
  driver output 5 (2 x 21 mA, as K307/K308). Board level: see
  bench_hf_rx.py results in DECISIONS.md 14.1.
  Bypass (all relays released) is for 0-40 MHz only (first Nyquist
  zone): without a band-pass filter, 40-54 MHz passes the AAF and folds
  onto 26-40 MHz. Above 40 MHz only the 6 m filter (50-54 MHz) is a
  valid path; 40-50 MHz is not a receive range of this front end.

LW/MW arm (user decision 2026-12-11; pass band changed to 40 kHz for
DCF77 / MSF / JJY):
  - Filter lpf_lw_mw (calc/filters_final.json): elliptic low-pass order 5,
    two LQW2UAS inductors (4.7 uH, 5.6 uH, parts already on the board),
    pass band 0.04-1.71 MHz IL <= 3 dB, RL >= 10 dB; stop band >= 40 dB at
    3.5-60 MHz, >= 30 dB at 60-200 MHz. High-pass corner: the 1 uF DC
    block only. Monte Carlo (1000 samples): IL 1.87 / 2.39 dB, RL 17.7 /
    14.6 dB, attenuation 44.6 / 41.3 dB (3.5-60 MHz), 58.3 / 57.5 dB
    (60-200 MHz) (nominal / worst case).
  - Relays: own input relay and own output relay (the topology of the
    17-10 m fix), both coils on one TPL7407LA output: driver U402 on
    sheet 04 (spare channel 2, FPGA line HFRX_LF_ON, a ball taken from
    the P1 expansion header; coil net HFRX_KL_L). Input relay: in the
    input cascade after the 17-10 m input relay (17-10 m keeps its
    position and its isolation), pole 1 switches the signal, pole 2
    shunts the rest of the input cascade (HFRX_CI1) to GND when the arm
    is selected. Output relay: at the anti-alias filter input. Released,
    pole 1 joins RF_HF_PRE_OUT (the HF chain) to RF_HF_AAF_IN; energised,
    it joins the LW/MW filter output and pole 2 shunts RF_HF_PRE_OUT to
    GND. Thus the arm bypasses the PE4312 and the PHA-13LN+ in hardware:
    PE4312 operation frequency is 1-4000 MHz (DOC-81482-5 Table 1) and
    Figure 4 (power derating) starts at 1 MHz with +11.5 dBm, so its
    behaviour at 40 kHz-1 MHz is not specified; PHA-13LN+ is specified
    from 1 MHz. No attenuator on this arm: at LW/MW the external noise is
    far above the noise of a passive path (ITU-R P.372), and the full
    scale at the SMA is about +12 dBm (ADC +10 dBm plus the filter loss).
  - Limiter 3: two BAV99 pairs at the filter output (in-band signals
    only, as limiter 1): the PE4312 and its limiter 1 are not in this
    path, and +25 dBm would burn the 49.9 ohm ADC termination (0402).
  - Relays at 40 kHz: G6K contacts have no lower frequency limit.
  - Power-up and fault state: both relays released (TPL7407LA input
    pull-down, FPGA line low): HF chain connected, LW/MW arm open.

Step attenuator PE4312C-Z (pSemi DOC-81482-5), serial mode:
  - P/S = 1 (3V3_A). The six parallel pins set the power-up state in
    serial mode: all high = 31.5 dB (CONNECTIONS.md 3.2). C16 through
    10 kohm at the pin (Table 10 note 1); C8-C0.5 to 3V3_A directly.
  - Data: 10 kohm in series at pin 3 (Table 10 note 1). With about 5 pF
    pin capacitance the time constant is 50 ns: run the serial clock at
    1 MHz or less (Table 8 allows 10 MHz).
  - Clock and LE: 1 kohm in series at the pin (CONNECTIONS.md 3.2: the
    FPGA bank 3V3_D can be on while 3V3_A is off).
  - LE 100 kohm pull-down at the FPGA side: the latch keeps the power-up
    state until the FPGA writes a word (the internal 2 Mohm pull-up
    alone would make the latch transparent).
  - PUP1, PUP2 to GND (used only in parallel mode). VSS_EXT to GND
    (internal negative supply on). VDD 3V3_A, 100 nF + 100 pF.

Preamp PHA-13LN+ (Mini-Circuits REV. A, TB-969-13LN+ circuit, page 4):
  - 15 uH choke LQH32DN150K53L (the part of the application circuit;
    300 mA, 0.58 ohm: Vd = 5.0 - 0.162 x 0.58 = 4.91 V at the maximum
    current), 1 nF + 10 uF at the supply end, from 5V0_HF.
  - Feedback 1500 ohm + 100 nF from pin 3 to pin 1 (part of the
    characterised circuit).
  - DC blocks 100 nF instead of 2.2 uF: 1.8 Mhz lowest frequency, 0.9 ohm.
  - Input match L2 5.1 nH / C1 1.5 pF of the application circuit: omitted.
    They tune the match near 1 GHz; below 54 MHz they are 1.7 ohm and
    2 kohm (no effect).
  - Bypass: two G6K-2F-Y (input side, output side), not one. One relay
    would put the amplifier input and output on the two poles of one
    relay: with 22 dB gain up to 1 GHz the pole-to-pole coupling could
    close a feedback loop. Pole 2 of each relay terminates the unused
    amplifier port in 49.9 ohm while the amplifier is bypassed. Released
    = bypass (power-up state; the preamp also needs EN_5V0_HF, sheet 01).
  - Both coils on one TPL7407LA output (2 x 21 mA).

Relay drivers: TPL7407LA (see conv_common.driver), coils from V5P6 with
22 ohm in series (see conv_common.relay). Inputs from FPGA bank 3 (3.3 V),
internal pull-down: all relays released before the FPGA is configured.
The seven channels of the driver on this sheet are used; the LW/MW relays
use channel 2 of U402 (sheet 04).

Anti-alias LPF: calc/filters_final.json "aaf_54m" (50 ohm in and out),
from RF_HF_AAF_IN.

Sources: pSemi PE4312 DOC-81482-5; Mini-Circuits PHA-13LN+ REV. A; Omron
G6K data sheet (coil table, high-frequency characteristics); TI
TPL7407LA SLRS073A; Nexperia BAV99 and BAT54 series data sheets; JLC
C9234 data (GDT); calc/FILTERS.md.
"""
from board import sheet, write
import conv_common as V

BANDS = [  # (band number = driver input, filter key, FPGA line); cascade order: CASCADE
    (1, "bpf_160m", "HFRX_BPF_K1"),
    (2, "bpf_80m", "HFRX_BPF_K2"),
    (3, "bpf_60_40m", "HFRX_BPF_K3"),
    (4, "bpf_30_20m", "HFRX_BPF_K4"),
    (5, "bpf_17_10m", "HFRX_BPF_K5"),
    (6, "bpf_6m", "HFRX_BPF_K6"),
]

NETS = (
    [{"net": n, "dir": "out", "bank_v": 3.3, "clock": False, "group": "hfrx",
      "note": f"TPL7407LA IN{k}: high = band relay(s) on = {key} selected"
             + (" (input and output relay on one output)" if k == 5 else "")}
     for k, key, n in BANDS]
    + [{"net": "HFRX_PRE_ON", "dir": "out", "bank_v": 3.3, "clock": False, "group": "hfrx",
        "note": "TPL7407LA IN7: high = relays K307/K308 on = PHA-13LN+ in the path "
                "(also needs EN_5V0_HF); low = bypass"},
       {"net": "HFRX_ATT_CLK", "dir": "out", "bank_v": 3.3, "clock": False, "group": "hfrx",
        "note": "PE4312 serial clock, 1 kohm at the pin, <= 1 MHz (10 kohm on Data)"},
       {"net": "HFRX_ATT_DATA", "dir": "out", "bank_v": 3.3, "clock": False, "group": "hfrx",
        "note": "PE4312 serial data, MSB (C16) first, 10 kohm at the pin"},
       {"net": "HFRX_ATT_LE", "dir": "out", "bank_v": 3.3, "clock": False, "group": "hfrx",
        "note": "PE4312 latch enable, 1 kohm at the pin, 100 kohm pull-down"},
       # ball P12: was EXP_IO17 of P1 (user decision 2026-12-11, P1 19 -> 17 GPIO)
       {"net": "HFRX_LF_ON", "dir": "out", "bank_v": 3.3, "clock": False, "group": "hfrx",
        "ball": "P12",
        "note": "TPL7407LA IN2 (U402, sheet 04): high = LW/MW input and output relays on "
                "= lpf_lw_mw selected (0.04-1.71 MHz, PE4312 and preamp bypassed); "
                "low = HF chain. Internal driver pull-down: low before configuration"}])

V.write_nets("03_hf_rx", NETS)
s, b = sheet("03_hf_rx")

# ------------------------------------------------------------------ input protection
V.sma(b, "RF_HF_RX_IN")
b.ic("Device:GDT_2Pin", "SMD4532-075NF", {"1": "RF_HF_RX_IN", "2": "GND"}, prefix="E",
     fp="Resistor_SMD:R_1812_4532Metric",
     fields={"LCSC": "C9234", "MPN": "SMD4532-075NF", "Sim.Device": "SUBCKT",
             "Sim.Library": V.LIB, "Sim.Name": "GDT_75V", "Sim.Pins": "1=1 2=2"})
V.esd(b, "RF_HF_RX_IN")
V.r(b, "100k", "RF_HF_RX_IN", "GND")
b.two("C", "1uF", "RF_HF_RX_IN", "RF_HF_BPF_IN", fp=V.FP_C0805,      # DC block (docstring)
      fields={"LCSC": "C28323", "MPN": "CL21B105KBFNNNE"})

# ------------------------------------------------------------------ band-pass bank
# CASCADE: relay order from the input. SPLIT: bands with one relay on the
# input side and one on the output side (see the docstring, "Alias stop
# band of bpf_17_10m"). Pole 2 of a split relay is a shunt to GND: when the
# band is selected it connects the rest of the cascade (HFRX_CI*/HFRX_CO*)
# to GND, so the open NC contacts cannot couple the input to the output
# through the bypass connection at the end of the cascade.
CASCADE = [5, 1, 2, 3, 4, 6]
SPLIT = {5}
key_of = {k: key for k, key, _ in BANDS}
ins = [line for _, _, line in BANDS]
outs = [f"HFRX_K{k}_L" for k, _, _ in BANDS]
# LW_AFTER: the LW/MW input relay sits in the input cascade after this band
# (node HFRX_CIL); the LW/MW arm has no relay in the output cascade.
LW_AFTER = 5
for pos, k in enumerate(CASCADE):
    ci = "RF_HF_BPF_IN" if pos == 0 else f"HFRX_CI{k}"
    co = "RF_HF_BPF_OUT" if pos == 0 else f"HFRX_CO{k}"
    last = pos == len(CASCADE) - 1
    nci = "HFRX_BPF_BYP" if last else f"HFRX_CI{CASCADE[pos + 1]}"
    if k == LW_AFTER:
        nci = "HFRX_CIL"
    nco = "HFRX_BPF_BYP" if last else f"HFRX_CO{CASCADE[pos + 1]}"
    fi, fo = f"HFRX_B{k}_I", f"HFRX_B{k}_O"
    if k in SPLIT:
        assert not last
        # both coils on one driver output (2 x 21 mA, as K307/K308)
        V.relay(b, f"HFRX_K{k}I", f"HFRX_K{k}_L", ci, nci, fi, "GND", "NC", nci)
        V.relay(b, f"HFRX_K{k}O", f"HFRX_K{k}_L", co, nco, fo, "GND", "NC", nco)
    else:
        V.relay(b, f"HFRX_K{k}", f"HFRX_K{k}_L", ci, nci, fi, co, nco, fo)
    V.place_filter(b, key_of[k], fi, fo, f"HFRX_B{k}")

# ------------------------------------------------------------------ LW/MW arm
# Input relay: pole 1 HFRX_CIL -> next cascade node (released) or the
# filter input; pole 2 shunts the rest of the input cascade to GND when the
# arm is selected. Coils on HFRX_KL_L (U402 OUT2, sheet 04).
lw_next = f"HFRX_CI{CASCADE[CASCADE.index(LW_AFTER) + 1]}"
V.relay(b, "HFRX_KLI", "HFRX_KL_L", "HFRX_CIL", lw_next, "HFRX_BL_I", "GND", "NC", lw_next)
V.place_filter(b, "lpf_lw_mw", "HFRX_BL_I", "HFRX_BL_O", "HFRX_BL")
V.limiter(b, "BAV99", "HFRX_BL_O")         # limiter 3, two pairs as limiter 1
V.limiter(b, "BAV99", "HFRX_BL_O")
# Output relay at the AAF input: released = HF chain (RF_HF_PRE_OUT),
# energised = LW/MW filter; pole 2 shunts the HF chain output to GND.
V.relay(b, "HFRX_KLO", "HFRX_KL_L", "RF_HF_AAF_IN", "RF_HF_PRE_OUT", "HFRX_BL_O",
        "GND", "NC", "RF_HF_PRE_OUT")

# ------------------------------------------------------------------ limiter 1 + attenuator
V.limiter(b, "BAV99", "RF_HF_BPF_OUT")     # two pairs in parallel: lower clamp
V.limiter(b, "BAV99", "RF_HF_BPF_OUT")     # voltage at high current (see docstring)
b.ic("xqsdr:PE4312", "PE4312C-Z",
     {"2": "RF_HF_BPF_OUT", "14": "RF_HF_ATT_OUT",
      "3": "HFRX_ATT_D_P", "4": "HFRX_ATT_C_P", "5": "HFRX_ATT_L_P",
      "13": "3V3_A", "7": "GND", "8": "GND",
      "1": "HFRX_ATT_C16", "15": "3V3_A", "16": "3V3_A", "17": "3V3_A", "19": "3V3_A",
      "20": "3V3_A", "12": "GND", "6": "3V3_A", "9": "3V3_A",
      "10": "GND", "11": "GND", "18": "GND", "21": "GND"},
     fp="Package_DFN_QFN:TQFN-20-1EP_4x4mm_P0.5mm_EP2.1x2.1mm",
     fields={"LCSC": "C500480", "MPN": "PE4312C-Z", "Sim.Device": "SUBCKT",
             "Sim.Library": V.LIB, "Sim.Name": "PE4312", "Sim.Params": "ATT=31.5 IL=1.3",
             "Sim.Pins": "2=RF1 14=RF2 3=DATA 4=CLOCK 5=LE 13=PS 1=C16 15=C8 16=C4 "
                         "17=C2 19=C1 20=C05 7=PUP1 8=PUP2 6=VDD 12=VSS 21=GND"})
V.r(b, "10k", "HFRX_ATT_C16", "3V3_A")          # pin 1 series resistor, power-up high
V.r(b, "10k", "HFRX_ATT_DATA", "HFRX_ATT_D_P")  # pin 3 series resistor
V.r(b, "1k", "HFRX_ATT_CLK", "HFRX_ATT_C_P")
V.r(b, "1k", "HFRX_ATT_LE", "HFRX_ATT_L_P")
V.r(b, "100k", "HFRX_ATT_LE", "GND")
V.dec(b, "3V3_A", ["100nF", "100pF"])

# ------------------------------------------------------------------ preamp + bypass
# K307: input side. K308: output side. Released: bypass, amplifier ports
# terminated in 49.9 ohm.
V.relay(b, "HFRX_KPI", "HFRX_KP_L", "RF_HF_ATT_OUT", "HFRX_PRE_BYP", "HFRX_PRE_I",
        "HFRX_PRE_I", "HFRX_PRE_TI", "NC")
V.r(b, "49.9", "HFRX_PRE_TI", "GND")
V.relay(b, "HFRX_KPO", "HFRX_KP_L", "RF_HF_PRE_OUT", "HFRX_PRE_BYP", "HFRX_PRE_O",
        "HFRX_PRE_O", "HFRX_PRE_TO", "NC")
V.r(b, "49.9", "HFRX_PRE_TO", "GND")

V.limiter(b, "BAT54S", "HFRX_PRE_I")
V.c(b, "100nF", "HFRX_PRE_I", "HFRX_PRE_G")                 # input DC block
b.ic("xqsdr:PHA-13LN", "PHA-13LN+", {"1": "HFRX_PRE_G", "3": "HFRX_PRE_D", "2": "GND"},
     fp="xqsdr:SOT-89-3_MiniCircuits_DF782_ThermalVias",
     fields={"LCSC": "C3008204", "MPN": "PHA-13LN+", "Sim.Device": "SUBCKT",
             "Sim.Library": V.LIB, "Sim.Name": "PHA13LN",
             "Sim.Pins": "1=RFIN 3=RFOUT 2=GND"})
V.r(b, "1.5k", "HFRX_PRE_D", "HFRX_PRE_FB")                 # feedback R1
V.c(b, "100nF", "HFRX_PRE_FB", "HFRX_PRE_G")                # feedback C3
b.two("L", "15uH", "5V0_HF", "HFRX_PRE_D", fp="Inductor_SMD:L_1210_3225Metric",
      fields={"LCSC": "C341771", "MPN": "LQH32DN150K53L"})
V.dec(b, "5V0_HF", ["1nF", "10uF"])
V.c(b, "100nF", "HFRX_PRE_D", "HFRX_PRE_O")                 # output DC block

# ------------------------------------------------------------------ anti-alias LPF
V.place_filter(b, "aaf_54m", "RF_HF_AAF_IN", "RF_HF_AAF_OUT", "HFRX_AAF")

# ------------------------------------------------------------------ relay driver
V.driver(b, ins + ["HFRX_PRE_ON"], outs + ["HFRX_KP_L"])
V.dec(b, "V5P6", ["10uF"])

write(s)
print("03_hf_rx:", len(b.parts), "parts")
