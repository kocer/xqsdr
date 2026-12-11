#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 04: AD9251-80 dual ADC, input networks, channel B source relay.

Source: Analog Devices AD9251 data sheet Rev. B (9/2016; the newest
revision that was available for this work, see the note at the end).

Channel A (HF 1.8-54 MHz and LW/MW 0.04-1.71 MHz): RF_HF_AAF_OUT (50 ohm,
sheet 03) - 49.9 ohm termination - ADT1-6T+ 1:1, centre tap to VCM - 33 ohm
in series with each input - 22 pF across the inputs - VIN+A / VIN-A.
  - Figure 42 (differential transformer-coupled configuration): 49.9 ohm
    across the primary, VCM to the secondary centre tap with 0.1 uF.
  - Table 9 (example RC network) 0-70 MHz: 33 ohm each, 22 pF
    differential. The series resistors isolate the switched-capacitor
    input (kick-back) from the transformer; the RC is a low-pass filter
    for broadband noise (page 20).
  - Channel A transformer ADT1-6T+ (Mini-Circuits REV. F, M175723;
    user decision 2026-12-11, LW/MW arm down to 40 kHz): 50 ohm, 1:1,
    0.03-125 MHz; loss relative to mid band (0.1 dB) 2 dB max at
    0.04-75 MHz, 1 dB max at 0.05-50 MHz; typical 0.17 / 0.08 / 0.42 /
    1.16 dB at 0.03 / 0.05 / 50 / 100 MHz, return loss 16.4 / 14.6 dB at
    0.03 / 50 MHz. Pins: 3 primary dot, 1 primary, 4 secondary dot,
    6 secondary, 5 secondary centre tap, 2 not used (case CD637, as the
    ADT4-6T+). The ADT1-1WT+ (0.4-800 MHz) cannot be used below 0.4 MHz.
    The upper limit (125 MHz) covers the 80-120 MHz alias band, where
    the AAF gives the attenuation. Alternatives checked (JLC stock
    2026-12-11): ADTT1-1+ (3 kHz-300 MHz) no stock; ADTT1-6+
    (15 kHz-100 MHz, 1 dB band only 0.06-30 MHz, 0.59 dB at 50 MHz)
    100 in stock; T1-1T+ starts at 80 kHz. ADT1-6T+ C3304884, 334 in
    stock.
  - Channel B transformer ADT1-1WT+ (REV. G, unchanged): pin 3 primary
    dot, 1 primary, 6 secondary dot, 4 secondary, 2 secondary centre tap
    (not 5). 75 ohm part, 1:1 impedance ratio: correct in a 50 ohm
    system (0.38 dB at 10-50 MHz).
Channel B (IF 45-75 MHz from IF_RX_AMP, or the PA coupler sample
RF_CPL_IN at 1.8-54 MHz): relay K401 - 49.9 ohm - ADT1-1WT+ - 33 ohm -
VIN+B / VIN-B; 12 pF position across the inputs NOT fitted.
  - Table 9 gives 33 ohm / 22 pF for 0-70 MHz and 125 ohm / open for
    70-200 MHz ("a starting guide"). The IF band (45-75 MHz) crosses
    70 MHz. Simulation (sheet 04 alone, 50 ohm source), full-scale level
    at 45 / 60 / 75 MHz and return loss: 12 pF: 10.6 / 11.0 / 11.5 dBm,
    16-20 dB; 5.6 pF: 10.2 / 10.3 / 10.5 dBm, 20-25 dB; open: 10.0 dBm
    flat, 28-33 dB. Open is selected (flattest, best match for the IF
    band-pass filter, and the data sheet row for the upper part of the
    band). The 12 pF footprint stays on the board (repair margin,
    DECISIONS.md 9) in case the kick-back needs more filtering. 33 ohm is
    kept (not 125 ohm) so the coupler sample at 1.8-54 MHz sees the same
    network as channel A.
  - Channel A with 22 pF: full scale 10.1 / 10.8 / 12.1 dBm at 1.8 / 30 /
    54 MHz (RC roll-off), return loss 19.8 / 19.7 / 15.6 dB at
    RF_HF_AAF_OUT (the anti-alias filter output).
  - K401 G6K-2F-Y, released: pole 1 IF_RX_AMP -> ADC; pole 2 terminates
    RF_CPL_IN in 49.9 ohm. Energised (ADCB_SEL high, during HF transmit
    only): pole 1 RF_CPL_IN -> ADC, the termination is open. The relay
    switches only at PTT (DECISIONS.md 3.1). Released = WB receive, so a
    firmware fault cannot leave the coupler on the ADC by default.
Overdrive clamps (BAT15-04W at each of the four ADC input pins, pin 1 to
  GND, pin 2 to 1V8_A, pin 3 on the input): absolute maximum of VIN is
  -0.3 V to AVDD + 0.2 V (Rev. B Table 6). The full-scale swing is
  0.4-1.4 V per pin, only 0.6 V from the limits. A saturated PHA-13LN+
  (about +24 dBm) or IF amplifier gives about 5 V peak at the
  transformer; without a clamp the pins go to -0.9 / +2.75 V and the
  internal ESD diodes conduct about 27 mA peak (bench_hf_rx.py, generic
  ESD model). That happens with only 0 dBm at the antenna (preamp on,
  PE4312 at 0 dB). The low-barrier Schottky pair (0.3 pF, VR 4 V) is
  reverse biased by at least 0.4 V at full scale, so it adds no
  distortion; under overdrive it holds the pin at about -0.3 / +2.2 V and
  takes the current from the 33 ohm resistor instead of the ADC (the
  current goes into 1V8_A, whose 80 mA ADC load absorbs it). A
  diode limiter across the transformer cannot do this: it must be clean
  at 1 V peak and clamp below 2.2 V peak.
Full-scale: VREF = 1.0 V (SENSE to GND, Table 10) -> 2 V p-p differential.
  2 V p-p across the 49.9 ohm termination is +10 dBm (bench_adc_in.py).
Common mode: VCM (0.9 V) through each transformer centre tap
  (0.1 uF at each centre tap and 0.1 uF at the VCM pin, page 21 and
  "VCM" in Applications Information). Input range 0.5-1.3 V (Table 1).
Reference: VREF 1.0 uF || 0.1 uF ("Reference Decoupling"), SENSE to GND,
  RBIAS 10 kohm 1 % to GND (Table 8).
Clock: CLK_ADC (LMK00105 bank A, 1.8 V CMOS, sheet 02) DC coupled into
  CLK+ (Figure 54, single-ended 1.8 V CMOS). CLK- to GND through 0.1 uF
  in parallel with 33 kohm (CONNECTIONS.md 4). The resistor pulls CLK-
  below the 0.9 V internal bias (10 kohm, Table 3): 0.9 x 33/43 = 0.69 V.
  33 kohm (basic part, already on the board) replaces 39 kohm (an
  extended part): CLK- moves from 0.72 to 0.69 V; the 0-1.8 V clock
  crosses both levels with the same edge, and the /2 divider (SPI
  register 0x0B = 1) removes any duty-cycle effect.
  The ADC runs at 160 MSPS (divider 1) from power-up until the FPGA
  writes register 0x0B (input clock rate limit 625 MHz, Table 4).
Outputs: channel-multiplexed (interleaved) CMOS on port A, DRVDD 1.8 V
  (register 0x14 bit 5 "output mux", Figure 3: CH A and CH B data on the
  channel A pins, DCOA). Reason for one port: FPGA bank 6 has 32 IO. With
  the SKY13418 and PE42420 lines (sheet 06), CLK_FPGA and the SPI it has
  room for 16 data lines, not 30. Port B (D0B-D13B, ORB, DCOB) stays open.
  Data rate per pin: 160 Mbit/s DDR on DCOA (80 MHz). tSKEW DCO to data
  0.1 ns typ (Table 4): the FPGA captures with IDDRX1 and a fixed delay.
  22 ohm in series at each ADC output (source termination at the
  driver; it also limits the output switching current that couples into
  the analogue part, page 27 "Digital Outputs").
  Default state before the SPI write: two ports, channel A data on port
  A. The FPGA can always read channel A.
SPI: CSB (10 kohm pull-up to 1V8_D: no SPI access before the FPGA is
  configured; the internal pull-up is 26 kohm), SCLK, SDIO on bank 6.
  PDWN, SYNC to GND (30 kohm internal pull-downs, Table 8; power down is
  an SPI function).
OEB (pin 47, Table 8: "Enable Channel A and Channel B digital outputs if
  low, tristate outputs if high", 30 kohm internal pull-down), review B3:
  with OEB at GND the outputs drove the FPGA bank 6 balls as soon as
  1V8_D was up, before configuration; seven ADC data nets share A/B or
  C/D ball pairs (FPGA-DS-02012 3.6). Now ADC_OEB: 1 kohm pull-up to
  1V8_D, FPGA ball K2 (bank 7, 1.8 V; its pair ball K1 is the GPIF
  PCLK loop-back input, an input from the FX3 side, no safety line), the
  gateware drives it low after configuration. Pull-up value: the ECP5
  weak pull-down sinks up to 150 uA (FPGA-DS-02012 Table 3.7 IPD) and
  the OEB pull-down up to 75 uA (Table 3, logic inputs with the 30 kohm
  pull-down: high-level input current 50-75 uA, VIH 1.2 V; OEB has the
  same 30 kohm pull-down, Table 8): 1.71 V - 1 kohm x 225 uA = 1.49 V
  > 1.2 V. 10 kohm would give 1.71 - 2.25 < 1.2 V (fail). Driven low:
  1.8 mA, LVCMOS18 output.
  Port A carries the interleaved data: Figure 3 "CMOS Interleaved Output
  Timing, Output as Appears on Channel A Output Pins" and register 0x14
  bit 5 (output mux). Port B stays open (checked, review B3).
Supplies: AVDD 1V8_A, DRVDD 1V8_D (two separate supplies, page 33):
  100 nF at each supply pin + 10 uF per rail.
"""
from board import sheet, write
import conv_common as V

ADC = "xqsdr:AD9251"
# Package CP-64-4 (Rev. B Figure 59): 9 x 9 mm, exposed pad 6.20 mm
# (6.05 - 6.35). The exposed pad is the only ground of the chip. A 4.7 mm
# land solders only 57 % of the pad. Project footprint: 6.2 mm land, 25
# vias in pad (0.2 mm, plated over: JLC 6-layer POFV), paste 61 %.
FP_ADC = "xqsdr:QFN-64-1EP_9x9mm_P0.5mm_EP6.2x6.2mm_ThermalVias"
FIELDS = {"LCSC": "C653380", "MPN": "AD9251BCPZ-80", "Sim.Device": "SUBCKT",
          "Sim.Library": V.LIB, "Sim.Name": "AD9251",
          "Sim.Pins": "1=CLKP 2=CLKN 51=VINPA 52=VINNA 62=VINPB 61=VINNB 55=VREF 56=SENSE "
                      "57=VCM 58=RBIAS 49=AVDD 10=DRVDD 46=CSB 45=SCLK 44=SDIO 47=OEB "
                      "48=PDWN 3=SYNC 65=GND"}
DA = ["27", "29", "30", "31", "32", "33", "34", "35", "36", "38", "39", "40", "41", "42"]
DB = ["6", "7", "8", "9", "11", "12", "13", "14", "15", "16", "17", "18", "20", "21"]

NETS = (
    [{"net": f"ADC_D{i}", "dir": "in", "bank_v": 1.8, "clock": False, "group": "adc_data",
      "note": f"AD9251 D{i}A (port A, interleaved A/B), DDR on ADC_DCO, 22 ohm at the ADC"}
     for i in range(14)]
    + [{"net": "ADC_DCO", "dir": "in", "bank_v": 1.8, "clock": True, "group": "adc_data",
        "note": "AD9251 DCOA 80 MHz, data valid around both edges (interleaved mode)"},
       {"net": "ADC_OR", "dir": "in", "bank_v": 1.8, "clock": False, "group": "adc_data",
        "note": "AD9251 ORA (out of range, interleaved A/B like the data)"},
       {"net": "ADC_SCLK", "dir": "out", "bank_v": 1.8, "clock": False, "group": "adc_spi",
        "note": "AD9251 SCLK/DFS, 30 kohm internal pull-down, period >= 40 ns"},
       {"net": "ADC_CSB", "dir": "out", "bank_v": 1.8, "clock": False, "group": "adc_spi",
        "pull": "up", "note": "AD9251 CSB, 10 kohm pull-up to 1V8_D"},
       {"net": "ADC_SDIO", "dir": "inout", "bank_v": 1.8, "clock": False, "group": "adc_spi",
        "note": "AD9251 SDIO/DCS, 3-wire SPI data"},
       {"net": "ADC_OEB", "dir": "out", "bank_v": 1.8, "clock": False, "group": "adc_oeb",
        "ball": "K2", "pull": "up",
        "note": "AD9251 OEB (pin 47), 1 kohm pull-up to 1V8_D: outputs Hi-Z before "
                "configuration; the gateware drives it low (outputs on)"},
       {"net": "ADCB_SEL", "dir": "out", "bank_v": 3.3, "clock": False, "group": "pa_cpl",
        "note": "TPL7407LA IN1 (U402): high = relay K401 on = coupler sample RF_CPL_IN "
                "on ADC channel B (HF transmit only); low = IF_RX_AMP"}])

V.write_nets("04_adc", NETS)
s, b = sheet("04_adc")
REF = b.ref("U")

# ------------------------------------------------------------------ unit 1: analog
b.ic(ADC, "AD9251BCPZ-80",
     {"1": "CLK_ADC", "2": "ADC_CLKN", "51": "ADC_VINA_P", "52": "ADC_VINA_N",
      "62": "ADC_VINB_P", "61": "ADC_VINB_N", "55": "ADC_VREF", "56": "GND",
      "57": "ADC_VCM", "58": "ADC_RBIAS",
      **{p: "1V8_A" for p in ("49", "50", "53", "54", "59", "60", "63", "64")},
      "65": "GND"},
     fp=FP_ADC, unit=1, ref=REF, fields=dict(FIELDS))
V.c(b, "100nF", "ADC_CLKN", "GND")
V.r(b, "33k", "ADC_CLKN", "GND")
V.dec(b, "ADC_VREF", ["1uF", "100nF"])
V.c(b, "100nF", "ADC_VCM", "GND")
V.r(b, "10k", "ADC_RBIAS", "GND")
V.dec(b, "1V8_A", ["100nF"] * 8 + ["10uF"])

# ------------------------------------------------------------------ unit 2: port A
m = {}
for i, p in enumerate(DA):
    m[p] = f"ADC_D{i}_S"
m["24"] = "ADC_DCO_S"
m["43"] = "ADC_OR_S"
b.ic(ADC, "AD9251BCPZ-80", m, fp=FP_ADC, unit=2, ref=REF, fields=dict(FIELDS))
for i in range(14):
    V.r(b, "22", f"ADC_D{i}_S", f"ADC_D{i}")
V.r(b, "22", "ADC_DCO_S", "ADC_DCO")
V.r(b, "22", "ADC_OR_S", "ADC_OR")

# ------------------------------------------------------------------ unit 3: port B (not used)
m = {p: "NC" for p in DB}
m["23"] = "NC"
m["22"] = "NC"
b.ic(ADC, "AD9251BCPZ-80", m, fp=FP_ADC, unit=3, ref=REF, fields=dict(FIELDS))

# ------------------------------------------------------------------ unit 4: control
b.ic(ADC, "AD9251BCPZ-80",
     {"3": "GND", "44": "ADC_SDIO", "45": "ADC_SCLK", "46": "ADC_CSB", "47": "ADC_OEB",
      "48": "GND", **{p: "1V8_D" for p in ("10", "19", "28", "37")},
      **{p: "NC" for p in ("4", "5", "25", "26")}},
     fp=FP_ADC, unit=4, ref=REF, fields=dict(FIELDS))
V.r(b, "10k", "ADC_CSB", "1V8_D")
V.dec(b, "1V8_D", ["100nF"] * 4 + ["10uF"])

# ------------------------------------------------------------------ input networks
# Channel B: ADT1-1WT+ (CD542). Channel A: ADT1-6T+ (CD637, other pin
# numbers: secondary dot 4, secondary 6, centre tap 5, pin 2 not used).
XF_B = dict(lib="xqsdr:ADT1-1WT", fp="RF_Mini-Circuits:Mini-Circuits_CD542_H2.84mm",
            mpn="ADT1-1WT+", pins=("3", "1", "6", "4", "2", "5"),
            fields={"LCSC": "C6835853", "MPN": "ADT1-1WT+", "Sim.Device": "SUBCKT",
                    "Sim.Library": V.LIB, "Sim.Name": "ADT1_1WT",
                    "Sim.Pins": "3=PD 1=P 6=SD 4=S 2=CT"})
XF_A = dict(lib="xqsdr:ADT1-6T", fp="RF_Mini-Circuits:Mini-Circuits_CD637_H5.23mm",
            mpn="ADT1-6T+", pins=("3", "1", "4", "6", "5", "2"),
            fields={"LCSC": "C3304884", "MPN": "ADT1-6T+", "Sim.Device": "SUBCKT",
                    "Sim.Library": V.LIB, "Sim.Name": "ADT1_6T",
                    "Sim.Pins": "3=PD 1=P 4=SD 6=S 5=CT"})


def input_net(src, tag, vin_p, vin_n, cdiff, xf, cdnp=False, swap_sec=False):
    V.r(b, "49.9", src, "GND")
    pd, pp, sd, ss, ct, nc = xf["pins"]
    if swap_sec:
        # Secondary dot to the N side: the signal is inverted (180 deg, no
        # effect on reception) and the P/N lines do not cross between the
        # transformer and the ADC pins on the board (layout, 2026-12-11).
        sd, ss = ss, sd
    b.ic(xf["lib"], xf["mpn"],
         {pd: src, pp: "GND", sd: f"{tag}_TP", ss: f"{tag}_TN", ct: "ADC_VCM", nc: "NC"},
         prefix="T", fp=xf["fp"], fields=dict(xf["fields"]))
    V.c(b, "100nF", "ADC_VCM", "GND")                  # at the centre tap
    V.r(b, "33", f"{tag}_TP", vin_p)
    V.r(b, "33", f"{tag}_TN", vin_n)
    V.c(b, cdiff, vin_p, vin_n, dnp=cdnp)
    V.rail_clamp(b, "BAT15", vin_p, "1V8_A")           # overdrive clamp (docstring)
    V.rail_clamp(b, "BAT15", vin_n, "1V8_A")


input_net("RF_HF_AAF_OUT", "ADCA", "ADC_VINA_P", "ADC_VINA_N", "22pF", XF_A,
          swap_sec=True)

# channel B source relay
V.relay(b, "ADCB_K", "ADCB_K_L", "ADCB_SRC", "IF_RX_AMP", "RF_CPL_IN",
        "RF_CPL_IN", "ADCB_CPL_T", "NC")
V.r(b, "49.9", "ADCB_CPL_T", "GND")
input_net("ADCB_SRC", "ADCB", "ADC_VINB_P", "ADC_VINB_N", "12pF", XF_B, cdnp=True,
          swap_sec=True)
# Channel 2: LW/MW input and output relays of sheet 03 (HFRX_LF_ON, coil
# net HFRX_KL_L, 2 x 21 mA; the sheet 03 driver has no free channel).
V.driver(b, ["ADCB_SEL", "HFRX_LF_ON"] + ["GND"] * 5, ["ADCB_K_L", "HFRX_KL_L"] + ["NC"] * 5)

# OEB pull-up (review B3, docstring). Placed last: other references keep.
V.r(b, "1k", "ADC_OEB", "1V8_D")
# Bring-up test points (BRINGUP.md M4, M5)
for n in ('ADC_OEB', 'GND'):
    b.ic("Connector:TestPoint", "TP", {"1": n}, prefix="TP", fp="TestPoint:TestPoint_Pad_D1.0mm", sim=False)

write(s)
print("04_adc:", len(b.parts), "parts")
