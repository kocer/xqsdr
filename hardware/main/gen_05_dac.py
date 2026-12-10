#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 05: AD9744 transmit DAC, output transformer, reconstruction LPF,
split to the HF transmit output and to the wideband IF.

Source: Analog Devices AD9744 data sheet Rev. C (TSSOP-28, stock symbol
Analog_DAC:AD9744; pins 19 NC and 23 RESERVED are not in the symbol and
stay open, Table 6).

Signal path (CONNECTIONS.md section 5):
  DAC_IOUTA / DAC_IOUTB - 200 ohm across - ADT4-6T+ (1:4) - RF_DAC_OUT
  - relay K501
      released:  RF_DAC_HF - dac_lpf_54m - RF_HF_TX_OUT (SMA, PA board)
      energised: DACS_IF_IN - if_tx_bpf - IF_TX (sheet 07 TX mixer input)
  The split is BEFORE the filters (not LPF then split). Reason: the two
  filters are designed for 50 ohm at both ports (calc/FILTERS.md). In a
  direct cascade LPF -> BPF the LPF output is reactive at 90 MHz (its
  transition band) and the BPF rejection of the 90 MHz image (160 - 70)
  drops from 42.9 dB to 32.9 dB (ideal parts, ABCD calculation of the
  filters_final.json ladders; 34.5 dB in bench_dac.py). With the split in
  front, each filter sees its design terminations.

Full-scale current: RSET 2 kohm -> IOUTFS = 32 x 1.2 V / 2 kohm = 19.2 mA
  (Equation 4). 2 kohm is the value of the data sheet test circuit
  (Figure 24) and a basic part that the board already uses.
Reference: internal 1.2 V, REFLO to ACOM, 0.1 uF at REFIO (Table 6).
Output network:
  - The transformer secondary (centre tap to GND) is on the DAC side.
    The DC current (9.6 mA per output) flows to GND through the
    windings: IOUTA and IOUTB stay at 0 V DC (compliance -1.0 to
    +1.25 V). The ADT4-6T+ DC limit is 30 mA.
  - Source impedance: 200 ohm differential (resistor) in parallel with
    the reflected load 4 x 50 = 200 ohm. The filter sees a 50 ohm source
    (doubly terminated design, calc/FILTERS.md).
  - Swing: 9.6 mA x 100 ohm = 0.96 V peak differential, 0.48 V peak per
    pin: at the "<= 0.5 V" level for the best distortion (page 15).
  - Level: 0.96^2 / (2 x 200) = 2.3 mW = +3.6 dBm into the transformer,
    about +3.3 dBm at RF_DAC_OUT for a full-scale sine before the
    zero-order-hold (sinc) loss. A 1:1 transformer gives 6 dB less, which
    is too low for the WB transmit chain (below).
  - ADT4-6T+: 0.06-300 MHz, case CD637 (symbol in lib/sym_conv.py).
    JLC stock 12 at the time of the design: order the part early.
Levels (bench_dac.py; full-scale sine incl. the sinc loss, before the
DSP back-off):
  - RF_HF_TX_OUT into 50 ohm: +3.3 / +3.2 / +2.8 / +1.6 dBm at 1.8 / 14 /
    30 / 54 MHz. The PA driver needs about 0 dBm (CONNECTIONS.md 6): about
    3 dB of digital back-off is left for DPD headroom.
  - IF_TX into 50 ohm: +1.8 / +1.1 / +0.3 dBm at 50 / 60 / 70 MHz.
    Sheet 07 needs about +1 dBm for +10 dBm at 2.4 GHz and about -4 dBm
    at 145 MHz: the level is sufficient (no margin at 70 MHz).
    More is not possible from this DAC without an amplifier (IOUTFS is
    near its 20 mA limit, and the 1:4 transformer already sets the
    0.5 V per-pin swing).
  - Peak swing at IOUTA: 0.47-0.50 V at all test frequencies.
  - Images: 106 MHz (of 54 MHz) 66 dB below the tone; 90 MHz (of
    70 MHz) 44.9 dB; 110 MHz (of 50 MHz) 54 dB.
Split: G6K-2F-Y (DECISIONS.md: HF TX and WB TX do not run at the same
  time; the relay switches only between modes). Released = HF path.
  Pole 2 terminates the IF filter input in 49.9 ohm while the HF path
  is selected, so the if_tx_bpf and the TX mixer input see a defined
  source. The relay is also a good isolator at HF/IF (66 dB at 10 MHz,
  52 dB at 50 MHz).
Filters: calc/filters_final.json "dac_lpf_54m" (HF path) and
  "if_tx_bpf" (50-70 MHz, IF path). Images: 160-54 = 106 MHz (HF path)
  and 160-70 = 90 MHz (IF path), bench_dac.py.
Data: 14 bits from FPGA bank 2 (3.3 V), 33 ohm in series at the FPGA
  side (TIMING.md S1: with 22 ohm the overshoot at the DAC pins was 0.67 V
  above DVDD, above the AD9744 DVDD + 0.3 V absolute maximum; 33 ohm
  source-matches the 71.8 ohm L3 trace with the ECP5 driver). LAYOUT:
  the resistor within 5 mm of the FPGA ball (driver end); DAC_D0-13
  matched +-2.5 mm (TIMING.md section 6). The ECP5 outputs use
  SLEWRATE=SLOW DRIVE=8 (.lpf). Data latched
  on the rising CLOCK edge; setup 2.0 ns, hold 1.5 ns (Rev. C digital
  specifications): the FPGA changes the data near the falling edge
  (page 16). MODE = DVDD: twos complement.
CLOCK: CLK_DAC (LMK00105 bank B, 3.3 V CMOS, sheet 02).
SLEEP: DAC_SLEEP from the FPGA (active high, internal pull-down).
Supplies: AVDD and DVDD both from 3V3_A through separate ferrite beads.
  DVDD is on 3V3_A, not 3V3_D: 3V3_A rises with 3V3_CLK (both LDOs follow
  V3P8, sheet 01), so CLOCK never drives an unpowered DVDD; 3V3_D (FPGA
  data bank) rises several ms later, so the data inputs also stay below
  DVDD + 0.3 V. The power sheet budget has DVDD on 3V3_A.
  100 nF + 10 uF at each pin.
Relay driver: TPL7407LA (conv_common.driver), DAC_IF_SEL from bank 2.
I/Q mode (DECISIONS.md 14, added with sheet 07): relay K502 between the DAC
  outputs and the transformer; energised (DAC_IQ_SEL) it gives the DC-coupled
  DAC outputs to the ADL5375 I channel on sheet 07. Released, the HF / IF
  path is as before (the relay contacts add a few nH at <= 75 MHz).
"""
from board import sheet, write
import conv_common as V

NETS = (
    [{"net": f"DAC_D{i}", "dir": "out", "bank_v": 3.3, "clock": False, "group": "dac",
      "drive": 8, "slew": "SLOW",
      "note": f"AD9744 DB{i} (twos complement), 33 ohm at the FPGA (TIMING.md S1), 160 MHz"}
     for i in range(14)]
    + [{"net": "DAC_SLEEP", "dir": "out", "bank_v": 3.3, "clock": False, "group": "dac",
        "note": "AD9744 SLEEP, active high (internal pull-down)"},
       {"net": "DAC_IF_SEL", "dir": "out", "bank_v": 3.3, "clock": False, "group": "dac",
        "note": "TPL7407LA IN1 (U502): high = relay K501 on = DAC to IF_TX (WB transmit); "
                "low = RF_HF_TX_OUT"},
       {"net": "DAC_IQ_SEL", "dir": "out", "bank_v": 3.3, "clock": False, "group": "wbtx_ctrl",
        "note": "TPL7407LA IN2: high = relay K502 on = DAC outputs to the ADL5375 I inputs "
                "(sheet 07, DC coupled); low = transformer (HF / IF path)"}])

V.write_nets("05_dac", NETS)
s, b = sheet("05_dac")

# ------------------------------------------------------------------ DAC
m = {str(1 + k): f"DAC_D{13 - k}_P" for k in range(14)}     # pin 1 = D13 ... pin 14 = D0
m.update({"15": "DAC_SLEEP", "16": "GND", "17": "DAC_REFIO", "18": "DAC_FSADJ",
          "20": "GND", "21": "DAC_IOUTB", "22": "DAC_IOUTA", "24": "DAC_AVDD",
          "25": "DAC_DVDD", "26": "GND", "27": "DAC_DVDD", "28": "CLK_DAC"})
pins = " ".join(f"{1 + k}=D{13 - k}" for k in range(14))
b.ic("Analog_DAC:AD9744", "AD9744ARUZRL7", m, fp="Package_SO:TSSOP-28_4.4x9.7mm_P0.65mm",
     fields={"LCSC": "C461519", "MPN": "AD9744ARUZRL7", "Sim.Device": "SUBCKT",
             "Sim.Library": V.LIB, "Sim.Name": "AD9744",
             "Sim.Pins": pins + " 15=SLEEP 16=REFLO 17=REFIO 18=FSADJ 20=ACOM 21=IOUTB "
                                "22=IOUTA 24=AVDD 25=MODE 26=DCOM 27=DVDD 28=CLOCK"})
for i in range(14):
    V.r(b, "33", f"DAC_D{i}", f"DAC_D{i}_P")
V.c(b, "100nF", "DAC_REFIO", "GND")
V.r(b, "2k", "DAC_FSADJ", "GND")
V.fb(b, "3V3_A", "DAC_AVDD")
V.dec(b, "DAC_AVDD", ["100nF", "10uF"])
V.fb(b, "3V3_A", "DAC_DVDD")
V.dec(b, "DAC_DVDD", ["100nF", "10uF"])
V.dec(b, "3V3_A", ["1uF"])
V.pwr_flag(b, "DAC_AVDD")
V.pwr_flag(b, "DAC_DVDD")

# ------------------------------------------------------------------ output transformer
V.r(b, "200", "DAC_TA", "DAC_TB")
b.ic("xqsdr:ADT4-6T", "ADT4-6T+",
     {"4": "DAC_TA", "6": "DAC_TB", "5": "GND", "3": "RF_DAC_OUT", "1": "GND", "2": "NC"},
     prefix="T", fp="RF_Mini-Circuits:Mini-Circuits_CD637_H5.23mm",
     fields={"LCSC": "C3304892", "MPN": "ADT4-6T+", "Sim.Device": "SUBCKT",
             "Sim.Library": V.LIB, "Sim.Name": "ADT4_6T",
             "Sim.Pins": "3=PD 1=P 4=SD 6=S 5=CT"})

# ------------------------------------------------------------------ split (before the filters)
V.relay(b, "DACS_K", "DACS_K_L", "RF_DAC_OUT", "RF_DAC_HF", "DACS_IF_IN",
        "DACS_IF_IN", "DACS_IF_T", "NC")
V.r(b, "49.9", "DACS_IF_T", "GND")

# ------------------------------------------------------------------ I/Q mode relay
# DECISIONS.md 14: this DAC is also the I channel of the ADL5375 IQ
# modulator (sheet 07). The modulator needs DC coupling (500 mV bias, LO
# leakage nulling with DC offsets), which the transformer cannot pass.
# K502 (G6K-2F-Y, DPDT) connects the DAC outputs either to the transformer
# (released: the HF / IF path, unchanged) or to TXI_P / TXI_N (sheet 07:
# 50 ohm to GND each, baseband LPF, ADL5375 I inputs). Placed after the
# split relay so that the references agree with the text: K501 = split,
# K502 = I/Q.
V.relay(b, "DACI_K", "DACI_K_L", "DAC_IOUTA", "DAC_TA", "TXI_P",
        "DAC_IOUTB", "DAC_TB", "TXI_N")
V.driver(b, ["DAC_IF_SEL", "DAC_IQ_SEL"] + ["GND"] * 5, ["DACS_K_L", "DACI_K_L"] + ["NC"] * 5)

# ------------------------------------------------------------------ HF path: reconstruction LPF
V.place_filter(b, "dac_lpf_54m", "RF_DAC_HF", "RF_HF_TX_OUT", "DAC_LPF")
V.sma(b, "RF_HF_TX_OUT")
V.esd(b, "RF_HF_TX_OUT")

# ------------------------------------------------------------------ IF path: band-pass
V.place_filter(b, "if_tx_bpf", "DACS_IF_IN", "IF_TX", "DACS_IFB")

# Bring-up test point (BRINGUP.md M5)
for n in ('GND',):
    b.ic("Connector:TestPoint", "TP", {"1": n}, prefix="TP", fp="TestPoint:TestPoint_Pad_D1.0mm", sim=False)

write(s)
print("05_dac:", len(b.parts), "parts")
