#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 10: USB 3 (FX3, HD3SS3220, USB-C receptacle, boot flash).

Sources:
  FX3   Infineon CYUSB301X data sheet 001-52136 Rev *Z (2022-09-29).
  AN    Infineon AN70707 Rev *Q, FX3 hardware design guidelines and
        schematic checklist.
  SF    AN65974 Rev *P (slave FIFO interface).
  KIT   CYUSB3KIT-003 schematic 630-60194-01 rev 04.
  HD    TI HD3SS3220 SLLSES1E (July 2025).
  ESD   TI TPD4E05U06 SLVSBO7O. NCP360: onsemi NCP360/D.

FX3 POWER (FX3 Table 8 p.33, AN Table 2 p.6, AN Table 3 p.8, AN Fig. 6 p.10)
  VDD (8 balls)      1V2_FX3 direct (AN Fig. 6: no choke on VDD). 22 uF for
                     the group; 0.01 + 0.1 uF at B10 and J11; 0.1 uF at H1,
                     L7, F11, L5; 0.01 uF at C3 and E9.
  AVDD (A7)          1V2_FX3 through MPZ2012S601A; 2.2 uF + 0.1 uF.
  U3TXVDDQ (B5)      1V2_FX3 through MPZ2012S601A; 22 uF + 0.1 uF.
  U3RXVDDQ (A2)      1V2_FX3 through MPZ2012S601A; 22 uF + 0.1 uF.
                     (FX3 p.33: "22-uF bypass is required" on the U3 rails.
                     AN 4.2: the PHY inrush is up to 800 mA for 10 us; VDD
                     below 0.83 V for 200 ns resets the part. The 22 uF
                     capacitors after the beads supply it.)
                     VDD, AVDD, U3TXVDDQ, U3RXVDDQ come from one source
                     (FX3 section 11 p.21).
  CVDDQ (B6)         3V3_D through MPZ2012S601A; 0.01 + 0.1 uF. 3.3 V is
                     allowed (1.7-3.6 V); RESET# and FSLC are in this domain.
  VIO1 (H11, L9)     1V8_D: GPIF II to FPGA bank 7 (1.8 V); 0.1 uF per ball,
                     0.01 uF for the group. VIO1 = 1.8 V: VIH = VCC - 0.4 V =
                     1.4 V (Table 8); the FPGA LVCMOS18 output gives
                     VOH >= VCCIO - 0.45 V. CHECK in the IBIS/IO setting.
  VIO2 (F1), VIO3 (E3), VIO4 (B1), VIO5 (C11)
                     3V3_D; 0.01 + 0.1 uF each. VIO3: UART and FPGA control
                     GPIO50-52. VIO4: SPI flash (3.3 V part) and FPGA_SN.
                     VIO5: I2C to the HD3SS3220, JTAG.
  VBUS (E11)         connector VBUS through the NCP360 OVP switch (FX3 p.11:
                     6 V max on VBUS; AN p.7, KIT). 1 uF + 0.1 uF (AN #14).
                     NCP360 variant (review C10, onsemi NCP360/D Rev. 11):
                     SN/MU OVLO 5.43/5.675/5.9 V, SNAE 6.0/6.25/6.5 V, SNAF
                     6.75/7.07/7.4 V (discontinued). vSafe5V is up to 5.5 V,
                     so a part at the low OVLO limit can turn the FX3 VBUS
                     off with a legal source at 5.43-5.5 V. SNAE is not
                     used: its OVLO up to 6.5 V exceeds the FX3 VBUS
                     maximum (6 V, Table 8), and JLC stock is 35 (C892445).
                     The effect of a false trip is only a USB disconnect
                     (the FX3 VBUS pin is the VBUS detect; the board power
                     path is the TPS2121, OV2 5.87-6.39 V). Kept: SNT1G.
  VBATT (E10)        not connected (KIT, bus-powered design; VBUS is present
                     whenever USB is in use, AN section 4).
  Sequencing: none required (FX3 section 11 note). RESET# low >= 1 ms after
  the supplies are stable (Table 23); here PG_DIG from sheet 01 holds it
  low, then 100 kohm / 100 nF (KIT values) releases it about 10 ms later.
  PMODE straps are on VIO1 (1V8_D): PG_DIG goes high only when 3V3_D and
  1V2_FX3 are good; the 1V2_FX3 buck starts with 1V8_D (both from
  PG_3V3_A, sheet 01 sequencing steps 5-7), and RESET# follows about
  10 ms later (bench_power.py rst_margin).

FX3 CLOCK AND STRAPS
  19.2 MHz crystal, FSLC[2:0] = 000 (FX3 Table 3), all three through one
  10 kohm to GND (KIT, AN Fig. 9). CLKIN and CLKIN_32 open (FX3 section 10,
  KIT). Crystal YXC XL2EL89COI-111YLC-19.2M: CL 12 pF, ESR 50 ohm max,
  +-10 ppm, -40..85 C (FX3 needs +-100 ppm). Load capacitors: C = 2 x (CL -
  Cs) = 2 x (12 - 6) = 12 pF C0G (AN: Cs about 5-7 pF). No series resistor
  (AN p.12). Drive level (AN Eq. 1, Vx = 1.32 V, C0 3 pF assumed):
  2 x (pi x 19.2 MHz x 15 pF x 1.32 V)^2 x 50 ohm = 0.14 mW. CHECK the
  crystal maximum drive level (not in the JLC data).
  PMODE[2:0] = 0Z1: SPI boot, USB fallback (AN Table 9, AN76405 Table 1).
  PMODE0 10k to VIO1, PMODE1 open, PMODE2 10k to GND. Each PMODE ball has
  pull-up and pull-down positions (AN p.18); the unused ones are DNP.
  R_USB2 (C8) 6.04 kohm 1 % to GND, R_USB3 (B3) 200 ohm 1 % to GND
  (FX3 Table 7 p.29). OTG_ID open (device only, AN section 7).
  JTAG: internal pulls (FX3 section 12), test pads only. INT# (L8) open.

GPIF II (16-bit synchronous slave FIFO, the FPGA is the master; SF Table 2)
  DQ0-15 = GPIO0-15, PCLK = GPIO16 (FPGA drives it, 100 MHz max),
  CTL0 SLCS#, CTL1 SLWR#, CTL2 SLOE#, CTL3 SLRD#, CTL4 FLAGA, CTL5 FLAGB,
  CTL6 FLAGC, CTL7 PKTEND#, CTL8 FLAGD, CTL11 A1, CTL12 A0.
  CTL9 (GPIO26) = FX3_FPGA_RESET_N, CTL10 (GPIO27) = FX3_FPGA_MODE: GPIOs
  from the FX3 to the FPGA (CONNECTIONS.md section 3).
  22 ohm in series on every GPIF line (AN section 6, checklist #9).
  LAYOUT RULE (TIMING.md S2, replaces the review C13 rule): each series
  resistor sits at the DRIVER end. FX3-driven lines (FLAGA-D,
  FX3_FPGA_RESET_N, FX3_FPGA_MODE): 22 ohm at the FX3. FPGA-driven lines
  (PCLK, SLCS#, SLWR#, SLRD#, SLOE#, PKTEND#, A0, A1): 22 ohm at the FPGA
  (with it at the FX3 end the overshoot at the FX3 pins was 0.69 V, above
  VCC + 0.3 V). DQ0-15 (both directions): two 22 ohm, one at each end
  (USB_DQn - 22 at the FX3 - USB_DQn_L - 22 at the FPGA - GPIF_DQn). All
  GPIF lines matched +-5 mm to GPIF_PCLK on one layer pair (TIMING.md
  section 6). The ECP5 outputs use SLEWRATE=SLOW (.lpf).
  PCLK loop-back (TIMING.md S4): USB_PCLK (the FX3 pin) - 33 ohm -
  GPIF_PCLK_FB to FPGA ball K1 (PCLKT7_0, bank 7): the FPGA can capture
  read data with the clock as it arrives at the FX3 (+0.5 ns read
  margin). Route the return next to GPIF_PCLK, same length.
  SLCS# (review C9): 1 kohm pull-up to 1V8_D at the FPGA side. Active
  low (slave FIFO chip select, "#" = active low in the FX3 pin names):
  high = slave FIFO not selected, so SLWR#,
  SLRD#, SLOE# and PKTEND# have no effect while the FPGA is not
  configured (ECP5 I/Os tri-state with a weak pull-down, IPD up to
  150 uA, FPGA-DS-02012 Table 3.7: 1.71 V - 1 kohm x 150 uA = 1.56 V
  > VIH 1.4 V of VIO1). 10 kohm would give 0.2 V (fail). FIRMWARE RULE:
  the FX3 starts the GPIF II state machine only after FPGA_DONE is high.

FX3 SERIAL PORTS (FX3 Table 7 column "16-bit + UART + SPI + I2S")
  SPI (VIO4): GPIO53 SCK, GPIO54 SSN (flash), GPIO55 MISO, GPIO56 MOSI.
  The same SCK/MOSI/MISO go to the ECP5 slave-SPI port (sheet 09: 33 ohm /
  0 ohm links, FPGA_CCLK/FPGA_MOSI/FPGA_MISO).
  FPGA configuration GPIOs: GPIO57 (VIO4) = FPGA_SN, GPIO50 = FPGA_PROGRAMN,
  GPIO51 = FPGA_INITN, GPIO52 = FPGA_DONE (VIO3, 3.3 V). Pull-ups on sheet 09.
  UART (VIO3): GPIO48 TX, GPIO49 RX to test pads (debug).
  I2C (VIO5): HD3SS3220 at address 0x47 (ADDR = GND), 4.7 kohm pull-ups to
  3V3_D (HD Table 7-1). The FPGA bank 1 is also on this bus (open drain).

BOOT FLASH W25Q128JVSIQ (3.3 V, 128 Mbit = FX3 maximum, 03h read with
  3-byte address, uniform 4 KB sectors; AN 8.5)
  SSN, WP#, HOLD#: 4.7 kohm to VIO4 (AN Fig. 11). MISO: 2 kohm to GND, no
  pull-up on MISO/MOSI (AN 8.4: else the FX3 cannot boot from SPI).
  1 kohm in series with CS# (FX3 side to flash side) and the 2-pin header
  J1002 from the flash CS# to 3V3_D: a jumper cap on J1002 forces the USB
  boot (flash recovery, BRINGUP.md M2) without rework next to the BGA.
  The CS# pull-up is on the flash side.

USB-C (Molex 105450-0101) AND HD3SS3220 (UFP)
  PORT = GND (UFP: Rd on both CC pins; dead-battery Rd 5.1 kohm without
  supply, so a source turns VBUS on). ENn_CC = GND, ENn_MUX = GND.
  VDD5 = 5V0_USBC (always on, sheet 01), VCC33 = 3V3_D: VDD5 is stable
  more than 2 ms before VCC33 (sheet 01 sequencing, bench_power.py).
  VBUS_DET: 887 kohm from VBUS (HD table: 855/887/920 kohm).
  DIR: 200 kohm to VCC33 (required). INT_N: 200 kohm to 3V3_D, to the FPGA
  and to FX3 GPIO45. ID, VCONN_FAULT_N, CURRENT_MODE: not used in UFP.
  SuperSpeed: FX3 SSTX -> HD TXp/TXn (DC; the mux needs a common mode of
  0-2 V); HD TX1/TX2 -> 100 nF -> connector TX1/TX2 (HD Table 7-1: TX
  pairs only, 75-200 nF). RX pairs are DC (biased by the FX3 receiver).
  USB 2: connector D+/D- (A6/B6, A7/B7) straight to the FX3 (no series
  resistors, KIT).
  ESD: 3 x TPD4E05U06 (0.5 pF, AN 10: <= 0.5 pF on the SS lines) on TX1,
  RX1, TX2, RX2, D+, D-, CC1, CC2 at the connector. VBUS: SMF6.0A
  (VRWM 6 V > 5.5 V USB maximum).
  Shield: 100 kohm // 2.2 nF to GND (AN Fig. 35).
  VBUS capacitance: 1 uF (NCP360 IN) + 1 uF (TPS2121 IN2, sheet 01) = 2 uF,
  below the 10 uF USB limit.
"""
import json
import os

from board import sheet, write, HERE
from blocks import FP_C, FP_C0603, FP_C0805, FP_R

s, b = sheet("10_usb")
s.paper = "A1"

FX3 = "xqsdr:CYUSB3014-BZXI"
FX3_FP = "xqsdr:BGA-121_10x10mm_Layout11x11_P0.8mm_Ball0.3mm_Pad0.28mm_NSMD"
USBLIB = "../sim/models/usb.lib"
FP_TP = "TestPoint:TestPoint_Pad_D1.0mm"

CAP = {
    "100nF": (FP_C, "C1525", "CL05B104KO5NNNC"),          # 16 V, rails <= 5 V
    "10nF": (FP_C, "C15195", "CL05B103KB5NNNC"),
    "12pF": (FP_C, "C1547", "0402CG120J500NT"),
    "2.2nF": (FP_C0603, "C1604", "0603B222K500NT"),       # X7R 50 V, JLC basic (0603)
    "1uF": (FP_C0603, "C15849", "CL10A105KB8NNNC"),
    "2.2uF": (FP_C0603, "C23630", "CL10A225KO8NNNC"),
    "22uF": (FP_C0805, "C45783", "CL21A226MAQNNNE"),       # X5R 25 V, JLC basic
}
RES = {"22": ("C25092", "0402WGF220JTCE"), "0": ("C17168", "0402WGF0000TCE"),
       "10k": ("C25744", "0402WGF1002TCE"), "4.7k": ("C25900", "0402WGF4701TCE"),
       "2k": ("C4109", "0402WGF2001TCE"), "100k": ("C25741", "0402WGF1003TCE"),
       "200k": ("C25764", "0402WGF2003TCE"), "6.04k": ("C25913", "0402WGF6041TCE"),
       "200": ("C25087", "0402WGF2000TCE"), "887k": ("C423127", "0402WGF8873TCE"),
       "1k": ("C11702", "0402WGF1001TCE")}


def C(value, n1, n2="GND", dnp=False):
    fp, lcsc, mpn = CAP[value]
    return b.two("C", value, n1, n2, fp=fp, fields={"LCSC": lcsc, "MPN": mpn}, dnp=dnp)


def R(value, n1, n2, dnp=False):
    lcsc, mpn = RES[value]
    return b.two("R", value, n1, n2, fp=FP_R, fields={"LCSC": lcsc, "MPN": mpn}, dnp=dnp)


def FB(n1, n2):
    return b.two("FB", "600R@100MHz", n1, n2, fp="Inductor_SMD:L_0805_2012Metric",
                 fields={"LCSC": "C21519", "MPN": "MPZ2012S601AT000",
                         "Sim.Device": "R", "Sim.Params": "r=0.1"})


def tp(net):
    b.ic("Connector:TestPoint", "TP", {"1": net}, prefix="TP", fp=FP_TP, sim=False)


def flag(net):
    x, y = b._next(10.16, 10.16)
    s.power("PWR_FLAG", x, y)
    s.glabel(net, x, y)


FX3_REF = b.ref("U")                              # U1001, five units
FX3_FIELDS = {"LCSC": "C57294", "MPN": "CYUSB3014-BZXI",
              "Sim.Device": "SUBCKT", "Sim.Library": USBLIB, "Sim.Name": "FX3_SUPPLY",
              "Sim.Pins": "B10=VDD A7=AVDD B5=U3TX A2=U3RX B6=CVDDQ H11=VIO1 F1=VIO2 "
                          "E3=VIO3 B1=VIO4 C11=VIO5 E11=VBUS A8=GND"}

# FPGA nets (main/nets/10_usb.json), written at the end.
NETS = []


def fnet(net, d, v, group, note, clock=False):
    NETS.append({"net": net, "dir": d, "bank_v": v, "clock": clock,
                 "group": group, "note": note})


# ====================================================================== FX3 unit 1: GPIF II
u1 = {}
dq = ["F10", "F9", "F7", "G10", "G9", "F8", "H10", "H9",
      "J10", "J9", "K11", "L10", "K10", "K9", "J8", "G8"]
for i, ball in enumerate(dq):
    u1[ball] = f"USB_DQ{i}"
ctl = [  # (ball, FX3 function, FPGA net, dir seen from the FPGA, note)
    ("J6", "PCLK", "GPIF_PCLK", "out", "GPIF II PCLK from the FPGA, 100 MHz max"),
    ("K8", "CTL0", "GPIF_SLCS_N", "out", "slave FIFO SLCS#"),
    ("K7", "CTL1", "GPIF_SLWR_N", "out", "slave FIFO SLWR#"),
    ("J7", "CTL2", "GPIF_SLOE_N", "out", "slave FIFO SLOE#"),
    ("H7", "CTL3", "GPIF_SLRD_N", "out", "slave FIFO SLRD#"),
    ("G7", "CTL4", "GPIF_FLAGA", "in", "slave FIFO FLAGA"),
    ("G6", "CTL5", "GPIF_FLAGB", "in", "slave FIFO FLAGB"),
    ("K6", "CTL6", "GPIF_FLAGC", "in", "slave FIFO FLAGC (AN65974)"),
    ("H8", "CTL7", "GPIF_PKTEND_N", "out", "slave FIFO PKTEND#"),
    ("G5", "CTL8", "GPIF_FLAGD", "in", "slave FIFO FLAGD (AN65974)"),
    ("H6", "CTL9", "FX3_FPGA_RESET_N", "in", "FX3 GPIO26 to FPGA: reset request"),
    ("K5", "CTL10", "FX3_FPGA_MODE", "in", "FX3 GPIO27 to FPGA: mode"),
    ("J5", "CTL11", "GPIF_A1", "out", "slave FIFO address A1"),
    ("H5", "CTL12", "GPIF_A0", "out", "slave FIFO address A0"),
]
for ball, fn, net, d, note in ctl:
    u1[ball] = "USB_" + fn
u1["L8"] = "NC"                                    # INT#/CTL15: open (AN p.14)
b.ic(FX3, "CYUSB3014-BZXI", u1, fp=FX3_FP, unit=1, ref=FX3_REF, fields=FX3_FIELDS)
for i in range(16):
    R("22", f"USB_DQ{i}", f"USB_DQ{i}_L")
    fnet(f"GPIF_DQ{i}", "inout", 1.8, "gpif",
         f"GPIF II DQ{i} (FX3 GPIO{i}), 22 ohm at the FX3 and 22 ohm at the FPGA")
for ball, fn, net, d, note in ctl:
    R("22", "USB_" + fn, net)
    fnet(net, d, 1.8, "gpif", note + f" ({fn}), 22 ohm series"
         + (", 1 kohm pull-up to 1V8_D (not selected before configuration)"
            if net == "GPIF_SLCS_N" else ""))
# FPGA output edge rate of the GPIF lines (review C12, docstring layout
# rule). DRIVE is not given: nextpnr-ecp5 (Trellis) sets DRIVE only on
# 3.3 V pins ("DRIVE can only be set on 3V3 IO pins"); the 1.8 V outputs
# keep the default drive.
for rec in NETS:
    if rec["group"] == "gpif" and rec["dir"] in ("out", "inout"):
        rec["slew"] = "SLOW"
    if rec["net"] == "GPIF_SLCS_N":
        rec["pull"] = "up"
# PCLK loop-back input (TIMING.md S4), own group, fixed ball K1 (PCLKT7_0).
NETS.append({"net": "GPIF_PCLK_FB", "dir": "in", "bank_v": 1.8, "clock": True,
             "group": "gpif_fb", "ball": "K1", "freq_mhz": 100.0,
             "note": "GPIF PCLK loop-back from the FX3 pin, 33 ohm at the FX3, 100 MHz"})

# ====================================================================== FX3 unit 2: VIO2/VIO3
u2 = {p: "NC" for p in ["K2", "J4", "K1", "J2", "J3", "J1", "H2", "H3", "F4",
                        "G2", "G3", "F3", "F5", "E1"]}
u2["F2"] = "USBC_INT_N"                           # GPIO45 (VIO2): HD3SS3220 interrupt
u2["E5"] = "FX3_UART_TX"                          # GPIO48
u2["E4"] = "FX3_UART_RX"                          # GPIO49
b.ic(FX3, "CYUSB3014-BZXI", u2, fp=FX3_FP, unit=2, ref=FX3_REF, fields=FX3_FIELDS)
tp("FX3_UART_TX")
tp("FX3_UART_RX")
R("100k", "FX3_UART_RX", "3V3_D")                 # idle high when no cable

# ====================================================================== FX3 unit 3: USB, clock
u3 = {"A4": "USB_SSRX_P", "A3": "USB_SSRX_N", "A5": "USB_SSTX_P", "A6": "USB_SSTX_N",
      "A9": "USB_DP", "A10": "USB_DM", "C9": "NC", "B3": "USB_RUSB3", "C8": "USB_RUSB2",
      "C6": "USB_XTALIN", "C7": "USB_XTALOUT", "D7": "NC", "D6": "NC",
      "B2": "USB_FSLC", "B4": "USB_FSLC", "E6": "USB_FSLC"}
b.ic(FX3, "CYUSB3014-BZXI", u3, fp=FX3_FP, unit=3, ref=FX3_REF, fields=FX3_FIELDS)
R("200", "USB_RUSB3", "GND")
R("6.04k", "USB_RUSB2", "GND")
R("10k", "USB_FSLC", "GND")
b.ic("Device:Crystal_GND24", "19.2MHz",
     {"1": "USB_XTALIN", "3": "USB_XTALOUT", "2": "GND", "4": "GND"},
     prefix="Y", fp="Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
     fields={"LCSC": "C18213026", "MPN": "XL2EL89COI-111YLC-19.2M"}, sim=False)
C("12pF", "USB_XTALIN")
C("12pF", "USB_XTALOUT")

# ====================================================================== FX3 unit 4: serial, boot, JTAG
u4 = {"D4": "FX3_SPI_SCK", "C1": "USB_SPI_SSN", "C2": "FX3_SPI_MISO", "D5": "FX3_SPI_MOSI",
      "D1": "FPGA_PROGRAMN", "D2": "FPGA_INITN", "D3": "FPGA_DONE", "C4": "FPGA_SN",
      "D9": "USBC_SCL", "D10": "USBC_SDA",
      "G4": "USB_PMODE0", "H4": "USB_PMODE1", "L4": "USB_PMODE2",
      "C5": "FX3_RESET_N", "F6": "FX3_TCK", "E8": "FX3_TMS", "E7": "FX3_TDI",
      "C10": "FX3_TDO", "B11": "FX3_TRST_N", "D11": "NC"}
b.ic(FX3, "CYUSB3014-BZXI", u4, fp=FX3_FP, unit=4, ref=FX3_REF, fields=FX3_FIELDS)
# PMODE = 0Z1. Fitted: PMODE0 up, PMODE2 down. DNP: the other positions.
for pm, up, down in (("USB_PMODE0", True, False), ("USB_PMODE1", False, False),
                     ("USB_PMODE2", False, True)):
    R("10k", pm, "1V8_D", dnp=not up)
    R("10k", pm, "GND", dnp=not down)
# RESET#: PG_DIG (open-drain PG outputs of the sheet 01 bucks) through 4.7k
# (limits the PG sink current to 0.7 mA; TPS62A02 PG 1 mA max), 100 kohm
# pull-up to CVDDQ, 100 nF (KIT).
R("4.7k", "PG_DIG", "FX3_RESET_N")
R("100k", "FX3_RESET_N", "USB_CVDDQ")
C("100nF", "FX3_RESET_N")
tp("FX3_RESET_N")
for n in ("FX3_TCK", "FX3_TMS", "FX3_TDI", "FX3_TDO", "FX3_TRST_N"):
    tp(n)
# I2C pull-ups (HD3SS3220 Table 7-1: 4.7 kohm).
R("4.7k", "USBC_SCL", "3V3_D")
R("4.7k", "USBC_SDA", "3V3_D")

# ====================================================================== boot flash
# 1 kohm (was 0 ohm, BRINGUP.md M2): the jumper J1002 (at the end of the
# sheet) pulls the flash CS# to 3V3_D; the FX3 then cannot select the
# flash and falls back to USB boot. The FX3 SSN pin sees 3.3 mA. CS# is a
# slow line (one edge per transfer): 1 kohm x 10 pF = 10 ns.
R("1k", "USB_SPI_SSN", "USB_FLASH_CS_N")          # force USB boot: jumper J1002
R("4.7k", "USB_FLASH_CS_N", "3V3_D")
b.ic("Memory_Flash:W25Q128JVS", "W25Q128JVSIQ",
     {"1": "USB_FLASH_CS_N", "2": "FX3_SPI_MISO", "3": "USB_FLASH_WP_N", "4": "GND",
      "5": "FX3_SPI_MOSI", "6": "FX3_SPI_SCK", "7": "USB_FLASH_HOLD_N", "8": "3V3_D"},
     fp="Package_SO:SOIC-8_5.3x5.3mm_P1.27mm",
     fields={"LCSC": "C97521", "MPN": "W25Q128JVSIQ",
             "Sim.Device": "SUBCKT", "Sim.Library": USBLIB, "Sim.Name": "W25Q128",
             "Sim.Pins": "8=VCC 4=GND"})
R("4.7k", "USB_FLASH_WP_N", "3V3_D")
R("4.7k", "USB_FLASH_HOLD_N", "3V3_D")
R("2k", "FX3_SPI_MISO", "GND")                    # AN 8.4
C("100nF", "3V3_D")

# ====================================================================== FX3 unit 5: power
u5 = {}
for ball in ("B10", "C3", "E9", "F11", "H1", "J11", "L5", "L7"):
    u5[ball] = "1V2_FX3"
u5.update({"A7": "USB_AVDD", "B5": "USB_U3TX", "A2": "USB_U3RX", "B6": "USB_CVDDQ",
           "H11": "1V8_D", "L9": "1V8_D", "F1": "3V3_D", "E3": "3V3_D", "B1": "3V3_D",
           "C11": "3V3_D", "E11": "USB_VBUS_FX3", "E10": "NC", "A11": "NC"})
for ball in ("A8", "B8", "B9", "D8", "E2", "G1", "G11", "K3", "K4", "L1", "L2", "L3",
             "L6", "L11", "B7", "A1"):
    u5[ball] = "GND"
b.ic(FX3, "CYUSB3014-BZXI", u5, fp=FX3_FP, unit=5, ref=FX3_REF, fields=FX3_FIELDS)
# VDD group (AN Table 3)
C("22uF", "1V2_FX3")
for _ in range(6):
    C("100nF", "1V2_FX3")
for _ in range(4):
    C("10nF", "1V2_FX3")
# AVDD, U3TX, U3RX, CVDDQ through beads
FB("1V2_FX3", "USB_AVDD")
C("2.2uF", "USB_AVDD")
C("100nF", "USB_AVDD")
FB("1V2_FX3", "USB_U3TX")
C("22uF", "USB_U3TX")
C("100nF", "USB_U3TX")
FB("1V2_FX3", "USB_U3RX")
C("22uF", "USB_U3RX")
C("100nF", "USB_U3RX")
FB("3V3_D", "USB_CVDDQ")
C("10nF", "USB_CVDDQ")
C("100nF", "USB_CVDDQ")
for n in ("USB_AVDD", "USB_U3TX", "USB_U3RX", "USB_CVDDQ"):
    flag(n)
# VIO1: 0.1 uF per ball + 0.01 uF group. VIO2-5: 0.01 + 0.1 uF each.
C("100nF", "1V8_D")
C("100nF", "1V8_D")
C("10nF", "1V8_D")
for _ in range(4):
    C("100nF", "3V3_D")
    C("10nF", "3V3_D")

# FX3 VBUS through the NCP360 over-voltage switch (OVLO 5.43-5.9 V).
b.ic("Power_Protection:NCP361SN", "NCP360SNT1G",
     {"1": "VBUS", "2": "GND", "3": "GND", "4": "NC", "5": "USB_VBUS_FX3"},
     fp="Package_TO_SOT_SMD:SOT-23-5",
     fields={"LCSC": "C603707", "MPN": "NCP360SNT1G",
             "Sim.Device": "SUBCKT", "Sim.Library": "../sim/models/power.lib",
             "Sim.Name": "NCP360", "Sim.Pins": "1=IN 3=EN 4=FLAG 5=OUT 2=GND"})
C("1uF", "VBUS")
C("1uF", "USB_VBUS_FX3")
C("100nF", "USB_VBUS_FX3")

# ====================================================================== USB-C receptacle
b.ic("Connector:USB_C_Receptacle", "105450-0101",
     {"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND",
      "A4": "VBUS", "A9": "VBUS", "B4": "VBUS", "B9": "VBUS",
      "A5": "USB_CC1", "B5": "USB_CC2", "A6": "USB_DP", "B6": "USB_DP",
      "A7": "USB_DM", "B7": "USB_DM", "A8": "NC", "B8": "NC",
      "A2": "USB_C_TX1_P", "A3": "USB_C_TX1_N", "B11": "USB_C_RX1_P", "B10": "USB_C_RX1_N",
      "B2": "USB_C_TX2_P", "B3": "USB_C_TX2_N", "A11": "USB_C_RX2_P", "A10": "USB_C_RX2_N",
      "SH": "USB_SHIELD"},
     prefix="J", fp="Connector_USB:USB_C_Receptacle_Molex_105450-0101",
     fields={"LCSC": "C134092", "MPN": "105450-0101"}, sim=False)
R("100k", "USB_SHIELD", "GND")
C("2.2nF", "USB_SHIELD")
flag("VBUS")
b.two("D", "SMF6.0A", "VBUS", "GND", fp="Diode_SMD:D_SOD-123F",
      fields={"LCSC": "C123790", "MPN": "SMF6.0A"})
tp("VBUS")

# ESD at the connector (TPD4E05U06, pins 6, 7, 9, 10 not connected inside).
for a, bb, c, d in (("USB_C_TX1_P", "USB_C_TX1_N", "USB_C_RX1_P", "USB_C_RX1_N"),
                    ("USB_C_TX2_P", "USB_C_TX2_N", "USB_C_RX2_P", "USB_C_RX2_N"),
                    ("USB_DP", "USB_DM", "USB_CC1", "USB_CC2")):
    b.ic("Power_Protection:TPD4E05U06DQA", "TPD4E05U06DQAR",
         {"1": a, "2": bb, "4": c, "5": d, "3": "GND", "8": "GND",
          "6": "NC", "7": "NC", "9": "NC", "10": "NC"},
         fp="Package_SON:USON-10_2.5x1.0mm_P0.5mm",
         fields={"LCSC": "C138714", "MPN": "TPD4E05U06DQAR",
                 "Sim.Device": "SUBCKT", "Sim.Library": USBLIB, "Sim.Name": "TPD4E05U06",
                 "Sim.Pins": "1=D1P 2=D1N 4=D2P 5=D2N 3=GND"})

# ====================================================================== HD3SS3220
b.ic("xqsdr:HD3SS3220", "HD3SS3220IRNHR",
     {"6": "USB_SSTX_P", "7": "USB_SSTX_N", "9": "USB_SSRX_P", "10": "USB_SSRX_N",
      "5": "USB_VBUS_DET", "4": "GND", "22": "GND", "3": "NC", "29": "GND", "12": "GND",
      "17": "USB_MUX_TX1_P", "16": "USB_MUX_TX1_N", "15": "USB_C_RX1_P", "14": "USB_C_RX1_N",
      "21": "USB_MUX_TX2_P", "20": "USB_MUX_TX2_N", "19": "USB_C_RX2_P", "18": "USB_C_RX2_N",
      "2": "USB_CC1", "1": "USB_CC2", "26": "USBC_SCL", "25": "USBC_SDA",
      "23": "USBC_INT_N", "11": "USB_C_DIR", "27": "NC", "24": "NC",
      "30": "5V0_USBC", "8": "3V3_D", "13": "GND", "28": "GND", "31": "GND"},
     fp="xqsdr:Texas_RNH0030A_WQFN-30-1EP_2.5x4.5mm_P0.4mm_EP1.2x3.2mm_TI",
     fields={"LCSC": "C701817", "MPN": "HD3SS3220IRNHR",
             "Sim.Device": "SUBCKT", "Sim.Library": USBLIB, "Sim.Name": "HD3SS3220",
             "Sim.Pins": "30=VDD5 8=VCC33 13=GND"})
R("887k", "VBUS", "USB_VBUS_DET")
R("200k", "USB_C_DIR", "3V3_D")
R("200k", "USBC_INT_N", "3V3_D")
tp("USB_C_DIR")
for p, n in (("USB_MUX_TX1_P", "USB_C_TX1_P"), ("USB_MUX_TX1_N", "USB_C_TX1_N"),
             ("USB_MUX_TX2_P", "USB_C_TX2_P"), ("USB_MUX_TX2_N", "USB_C_TX2_N")):
    C("100nF", p, n)
C("100nF", "5V0_USBC")
C("1uF", "5V0_USBC")
C("100nF", "3V3_D")
C("1uF", "3V3_D")

# SLCS# pull-up (review C9, docstring). Placed after the other parts: the
# references of the other parts keep their numbers.
R("1k", "GPIF_SLCS_N", "1V8_D")
# DQ0-15: second 22 ohm at the FPGA end (TIMING.md S2).
for i in range(16):
    R("22", f"USB_DQ{i}_L", f"GPIF_DQ{i}")
# PCLK loop-back (TIMING.md S4): 33 ohm at the FX3 PCLK pin.
b.two("R", "33", "USB_PCLK", "GPIF_PCLK_FB")
# BRINGUP.md M2: force-USB-boot jumper (2-pin header, jumper cap fitted by
# hand when needed): flash CS# to 3V3_D.
b.ic("Connector_Generic:Conn_01x02", "USB_BOOT", {"1": "USB_FLASH_CS_N", "2": "3V3_D"},
     prefix="J", fp="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", sim=False)
# BRINGUP.md M5: GND test point.
b.ic("Connector:TestPoint", "TP", {"1": "GND"}, prefix="TP", fp=FP_TP, sim=False)

fnet("USBC_INT_N", "in", 3.3, "usbc", "HD3SS3220 INT_N, open drain, 200 kohm pull-up")
fnet("USBC_SCL", "od", 3.3, "usbc", "I2C to HD3SS3220 (0x47), shared with FX3, 4.7 kohm pull-up")
fnet("USBC_SDA", "od", 3.3, "usbc", "I2C to HD3SS3220 (0x47), shared with FX3, 4.7 kohm pull-up")

write(s)

# Configuration nets go to dedicated sysCONFIG balls of bank 8 (sheet 09
# assigns them). They are listed under "dedicated", not under "nets", so the
# ball assignment does not put them on IO balls.
DEDICATED = [
    {"net": "FX3_SPI_SCK", "fpga": "FPGA_CCLK", "note": "FX3 GPIO53 SPI SCK, 33 ohm on sheet 09"},
    {"net": "FX3_SPI_MOSI", "fpga": "FPGA_MOSI", "note": "FX3 GPIO56 SPI MOSI"},
    {"net": "FX3_SPI_MISO", "fpga": "FPGA_MISO", "note": "FX3 GPIO55 SPI MISO, 2 kohm to GND here"},
    {"net": "FPGA_SN", "fpga": "FPGA_SN", "note": "FX3 GPIO57 (VIO4) slave SPI chip select"},
    {"net": "FPGA_PROGRAMN", "fpga": "FPGA_PROGRAMN", "note": "FX3 GPIO50 (VIO3)"},
    {"net": "FPGA_INITN", "fpga": "FPGA_INITN", "note": "FX3 GPIO51 (VIO3)"},
    {"net": "FPGA_DONE", "fpga": "FPGA_DONE", "note": "FX3 GPIO52 (VIO3)"},
]
path = os.path.join(HERE, "nets", "10_usb.json")
open(path, "w").write(json.dumps({"nets": NETS, "dedicated": DEDICATED}, indent=1) + "\n")
print("10_usb:", len(b.parts), "parts,", len(NETS), "FPGA nets")
