#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 08: local oscillators, 2x MAX2871 (LO1 = RX mixer, LO2 = TX mixer).

Sources: Maxim MAX2871 data sheet rev 4 (6/20); hardware/lib/sym_rf.py
ELECTRICAL FACTS; CONNECTIONS.md sections 3, 3.2 and 4; calc/lo_loop.py.

Reference input:
  CLK_REF_LOx comes from LMK00105 bank B (3.3 V LVCMOS, about 50 ohm source),
  AC coupled through 100 nF on sheet 02. Clock bench: 3.28 Vpp into
  10 kohm // 5 pF. MAX2871 REF_IN sensitivity is 0.7 Vpp to VCC (p.2): 3.28
  Vpp is at the upper limit and above it when VCC is at its 3.0 V minimum.
  Divider 220 ohm series + 150 ohm shunt: 3.3 V x 150 / (50 + 220 + 150) =
  1.18 Vpp (1.0-1.4 Vpp for a 20-80 ohm source). Load on the LMK00105 output
  about 420 ohm (8 mA peak). Then 1 nF into REF_IN (internal bias VCC/2,
  2 pF). Corner of 89 ohm Thevenin with 3 pF: 600 MHz.

Loop filter (calc/lo_loop.json): fPFD 80 MHz (R = 2), CP = 15 (5.12 mA with
  RSET 5.1 kohm), KVCO 100 MHz/V, loop bandwidth 150 kHz, phase margin 55 deg
  at N = 60. C1 at CP_OUT, R2 + C2 to GND, R3 to TUNE, C3 at TUNE (p.26).
  SW (fast-lock) is not used: no connection.

RF output:
  RFOUTA+ : 49.9 ohm pull-up to VCC_RF, 1 nF DC block, pi-pad position
  (series 0 ohm fitted, 300 ohm shunts not fitted; review round 3 M6),
  RF_LOx. LTC5510 LO input: -6 to +6 dBm, 0 dBm typ, 50 ohm per pin
  (5510fa p.2). MAX2871 single-ended output power -7 to +2 dBm over APWR
  0-3 (rev 4 p.18; the -4 to +5 dBm of p.3 is differential). With the
  former 3 dB pad the mixers saw -10 to -1 dBm. Firmware: APWR = 3.
  U.FL test ports (not connected: 0 ohm link not fitted) at RF_LO1 and
  RF_LO2B (BRINGUP.md M6, wb_common.ufl_port).
  RFOUTA- : same pull-up, 1 nF, 49.9 ohm to GND (equal load, sym_rf.py).
  RFOUTB: LO1 not used (both pins to VCC_RF, data sheet). LO2 output B
  drives the ADL5375 IQ modulator (RF_LO2B, same network as output A;
  ADL5375 LO -6 to +6 dBm). The software enables one TX output at a time.

Supplies (data sheet: separate rails for RF, DIG, PLL; one capacitor per pin):
  3V3_LOx -> 0 ohm -> LOx_VRF (VCC_RF 16, VCC_VCO 17, output pull-ups)
  3V3_LOx -> bead -> LOx_VPLL (VCC_CP 6, VCC_PLL 10)
  3V3_LOx -> bead -> LOx_VDIG (VCC_DIG 28, VCC_SD 32)
  NOISE_FILT, BIAS_FILT, REG: 1 uF each. RSET 5.1 kohm 1 %.
  GND pins each to the plane with its own via (layout note in sym_rf.py).

Logic (bank 2, 3.3 V): CLK and DATA shared, LE, CE, RFOUT_EN, MUX, LD per
  device. 1 kohm in series at each MAX2871 pin: limits the current into the
  ESD diodes if the FPGA bank is on and 3V3_LOx is off (abs max VCC + 0.3 V).
  CE and RFOUT_EN: 10 kohm pull-down on the FPGA side (off and muted during
  FPGA configuration). MUX and LD swing to VCC - 0.4 V (3.3 V bank only).
  Power-up: program all registers twice, 20 ms apart (p.13).
"""
import json
import os

from board import sheet, write, HERE
import wb_common as W

s, b = sheet("08_lo")
LOOP = json.load(open(os.path.join(W.CALC, "lo_loop.json")))["values"]


def ctext(v):
    pf = v * 1e12
    return f"{pf:.3g}pF" if pf < 1000 else f"{pf / 1000:.3g}nF"


def rtext(v):
    return f"{v:.3g}"


LOOP_C = {"1.2nF": "1.2nF", "27nF": "27nF", "470pF": "470pF"}
assert ctext(LOOP["C1"]) == "1.2nF" and ctext(LOOP["C2"]) == "27nF" \
    and ctext(LOOP["C3"]) == "470pF" and round(LOOP["R2"]) == 120 and round(LOOP["R3"]) == 270, \
    "calc/lo_loop.json changed: update the part codes in gen_08_lo.py"

MAX_FIELDS = {"LCSC": "C7458627", "MPN": "MAX2871ETJ+T", "Sim.Device": "SUBCKT",
              "Sim.Library": W.LIB, "Sim.Name": "MAX2871",
              "Sim.Pins": "29=REF_IN 1=CLK 2=DATA 3=LE 4=CE 26=RFOUT_EN 30=MUX 25=LD "
                          "12=RFOUTA_P 13=RFOUTA_N 14=RFOUTB_P 15=RFOUTB_N 7=CP_OUT 5=SW "
                          "20=TUNE 22=RSET 24=REG 23=BIAS_FILT 19=NOISE_FILT 6=VCC_CP "
                          "10=VCC_PLL 16=VCC_RF 17=VCC_VCO 28=VCC_DIG 32=VCC_SD 33=GND"}


def pad(n1, n2):
    """LO output pad position (review round 3 M6): series 0 ohm fitted, the
    two 300 ohm shunts not fitted (footprints kept: a 3 dB pad is 300 / 18 /
    300 ohm). MAX2871 rev 4 p.18: single-ended RFOUT -7 to +2 dBm over the
    APWR range (the -4 to +5 dBm of p.3 is the differential power); with the
    3 dB pad the mixer saw -10 to -1 dBm, below the LTC5510 / ADL5375 LO
    range (-6 to +6 dBm, 0 dBm typ). Without the pad: -7 to +2 dBm; the
    firmware uses APWR = 3 (+2 dBm, firmware/NOTES.md 3)."""
    W.r(b, "300", n1, "GND", dnp=True)
    W.r(b, "0", n1, n2)
    W.r(b, "300", n2, "GND", dnp=True)


def lo(k):
    t = f"LO{k}"
    rail = f"3V3_LO{k}"
    vrf, vpll, vdig = f"{t}_VRF", f"{t}_VPLL", f"{t}_VDIG"
    # reference divider and coupling
    W.r(b, "220", f"CLK_REF_LO{k}", f"{t}_REF_A")
    W.r(b, "150", f"{t}_REF_A", "GND")
    W.c(b, "1nF", f"{t}_REF_A", f"{t}_REF")
    nm = {"29": f"{t}_REF", "1": f"{t}_CLK", "2": f"{t}_DATA", "3": f"{t}_LE_P",
          "4": f"{t}_CE_P", "26": f"{t}_RFEN_P", "30": f"{t}_MUX_P", "25": f"{t}_LD_P",
          "12": f"{t}_OA_P", "13": f"{t}_OA_N",
          "14": f"{t}_OB_P" if k == 2 else vrf, "15": f"{t}_OB_N" if k == 2 else vrf,
          "7": f"{t}_CP", "5": "NC", "20": f"{t}_TUNE", "22": f"{t}_RSET",
          "24": f"{t}_REG", "23": f"{t}_BIAS", "19": f"{t}_NOISE",
          "6": vpll, "10": vpll, "16": vrf, "17": vrf, "28": vdig, "32": vdig,
          "8": "GND", "9": "GND", "11": "GND", "18": "GND", "21": "GND", "27": "GND",
          "31": "GND", "33": "GND"}
    b.ic("xqsdr:MAX2871", "MAX2871ETJ+T", nm, fp="Package_DFN_QFN:TQFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm",
         fields=dict(MAX_FIELDS))
    # supplies
    W.r(b, "0", rail, vrf)
    W.fb(b, rail, vpll)
    W.fb(b, rail, vdig)
    for n in (vrf, vpll, vdig):
        W.flag(s, b, n)
    W.dec(b, rail, ["10uF"])
    W.dec(b, vrf, ["100nF", "100nF", "100pF", "10uF"])
    W.dec(b, vpll, ["100nF", "100nF", "10uF"])
    W.dec(b, vdig, ["100nF", "100nF", "10uF"])
    W.dec(b, f"{t}_REG", ["1uF"])
    W.dec(b, f"{t}_BIAS", ["1uF"])
    W.dec(b, f"{t}_NOISE", ["1uF"])
    W.r(b, "5.1k", f"{t}_RSET", "GND")
    # loop filter
    W.c(b, "1.2nF", f"{t}_CP", "GND")                  # C1
    W.r(b, "120", f"{t}_CP", f"{t}_LF2")              # R2
    W.c(b, "27nF", f"{t}_LF2", "GND")                  # C2
    W.r(b, "270", f"{t}_CP", f"{t}_TUNE")             # R3
    W.c(b, "470pF", f"{t}_TUNE", "GND")                # C3
    # RF output A+: pull-up, DC block, 3 dB pad to RF_LOx
    W.r(b, "49.9", f"{t}_OA_P", vrf)
    W.r(b, "49.9", f"{t}_OA_N", vrf)
    W.c(b, "1nF", f"{t}_OA_P", f"{t}_PAD")
    pad(f"{t}_PAD", f"RF_LO{k}")
    if k == 1:
        W.ufl_port(b, f"{t}_PAD", "LO1_TP")       # BRINGUP.md M6 test port
    W.c(b, "1nF", f"{t}_OA_N", f"{t}_DUMMY")
    W.r(b, "49.9", f"{t}_DUMMY", "GND")
    if k == 2:
        # RFOUTB of LO2 drives the ADL5375 IQ modulator (sheet 07, RF_LO2B),
        # RFOUTA the LTC5510 TX mixer: the same network as output A.
        W.r(b, "49.9", f"{t}_OB_P", vrf)
        W.r(b, "49.9", f"{t}_OB_N", vrf)
        W.c(b, "1nF", f"{t}_OB_P", f"{t}_PADB")
        pad(f"{t}_PADB", "RF_LO2B")
        W.ufl_port(b, f"{t}_PADB", "LO2B_TP")    # BRINGUP.md M6 test port
        W.c(b, "1nF", f"{t}_OB_N", f"{t}_DUMMYB")
        W.r(b, "49.9", f"{t}_DUMMYB", "GND")
    # logic, 1 kohm at each pin
    W.r(b, "1k", "LO_SPI_CLK", f"{t}_CLK")
    W.r(b, "1k", "LO_SPI_DATA", f"{t}_DATA")
    for sig in ("LE", "CE", "RFEN", "MUX", "LD"):
        W.r(b, "1k", f"{t}_{sig}", f"{t}_{sig}_P")
    W.r(b, "10k", f"{t}_CE", "GND")
    W.r(b, "10k", f"{t}_RFEN", "GND")


lo(1)
lo(2)
write(s)

NETS = [
    {"net": "LO_SPI_CLK", "dir": "out", "bank_v": 3.3, "clock": False, "group": "lo",
     "note": "MAX2871 CLK, shared by LO1 and LO2 (1 kohm at each pin)"},
    {"net": "LO_SPI_DATA", "dir": "out", "bank_v": 3.3, "clock": False, "group": "lo",
     "note": "MAX2871 DATA, shared"},
]
for k in (1, 2):
    use = "RX mixer" if k == 1 else "TX mixer"
    NETS += [
        {"net": f"LO{k}_LE", "dir": "out", "bank_v": 3.3, "clock": False, "group": "lo",
         "note": f"MAX2871 #{k} ({use}) LE"},
        {"net": f"LO{k}_CE", "dir": "out", "bank_v": 3.3, "clock": False, "group": "lo",
         "note": f"MAX2871 #{k} CE, 10 kohm pull-down"},
        {"net": f"LO{k}_RFEN", "dir": "out", "bank_v": 3.3, "clock": False, "group": "lo",
         "note": f"MAX2871 #{k} RFOUT_EN, 10 kohm pull-down (muted)"},
        {"net": f"LO{k}_MUX", "dir": "in", "bank_v": 3.3, "clock": False, "group": "lo",
         "note": f"MAX2871 #{k} MUX (register read-back), VOH = VCC - 0.4 V"},
        {"net": f"LO{k}_LD", "dir": "in", "bank_v": 3.3, "clock": False, "group": "lo",
         "note": f"MAX2871 #{k} lock detect (digital mode)"},
    ]
os.makedirs(os.path.join(HERE, "nets"), exist_ok=True)
json.dump({"nets": NETS}, open(os.path.join(HERE, "nets", "08_lo.json"), "w"), indent=1)
print("08_lo:", len(b.parts), "parts")
