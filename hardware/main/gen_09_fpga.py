#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 09: ECP5 LFE5U-25F-7BG256I, supplies, configuration, JTAG, LEDs,
expansion headers P1/P2 (with their power switches), debug UART,
temperature sensor.

The IO balls get their nets from main/ball_map.json. This generator runs
fpga_pinmap.py first, so the map always agrees with main/nets/*.json. A
ball with no net gets a no-connect flag (unused IO: tri-state with a weak
pull-down, FPGA-DS-02012 v3.4 signal descriptions).

Sources:
  Lattice FPGA-TN-02038 v2.1 "ECP5 and ECP5-5G Hardware Checklist":
    Table 3.1  VCC 3 x 10 uF + 100 nF per pin; VCCAUX 120 ohm FB + 10 uF +
               100 nF per pin; VCCIO 10 uF + 100 nF per pin, 22 uF for banks
               with many outputs (banks 2 and 7 here).
    3.2        FB drop (ESR x I) < 1 % of the rail (bench_fpga_power.py).
    Table 6.1  JTAG: TDI, TMS, TDO 4.7 kohm pull-up to VCCIO8, TCK 4.7 kohm
               pull-down.
    Table 6.2  PROGRAMN, INITN 4.7 kohm pull-up; MCLK/CCLK 510 ohm-1 kohm
               pull-up and a series resistor near the driver; CSSPIN
               4.7-10 kohm pull-up; CFG 1-10 kohm pull-up or 0 = GND.
    Section 4  "VCCIO supplies should be powered up before or together
               with the VCC and VCCAUX supplies." Not followed since
               2026-12-10: FPGA-DS-02012 v3.4 section 3.6 / Table 3.5 note 5
               (A/B and C/D pairs of banks 2, 3, 6, 7 are a low-impedance
               path, +-33 mA, possible damage, while VCCIO is present and
               VCC is below POR). The board brings VCC and VCCAUX up first
               (sheet 01 CHANGE 7, bench_power.py seq).
  Lattice FPGA-TN-02039 v2.6 "sysCONFIG User Guide":
    Table 4.6  CFGMDN[2:0]: SSPI = 001, MSPI = 010.
    Table 4.5  SN 4.7 kohm pull-up (SSPI), CSSPIN 4.7 kohm pull-up (MSPI),
               MOSI and MISO 10 kohm pull-up (MSPI), MCLK 1 kohm pull-up.
               HOLDN shares the CSSPIN ball (N8): in SSPI mode it must be
               high, the CSSPIN pull-up does this.
    4.6.4      DONE: open drain with a weak pull-up.
    4.8        JTAG is powered by VCCIO8.
  Lattice FPGA-DS-02012 v3.4: user IO tri-state with pull-down during
    configuration.

Configuration (CONNECTIONS.md section 3; DECISIONS.md "FPGA
configuration from its own flash", user decision 2026-12-10):
  Normal: master SPI (CFG[2:0] = 010, TN-02039 Table 4.6) from the
  W25Q128JVSIQ U902 (fitted). Reason: in slave SPI the FX3 must hold the
  bitstream in its RAM (192 KB max), but the LFE5U-25 bitstream is about
  582 KB uncompressed, and the FX3 boot flash shares the SPI bus, so the
  bitstream cannot be streamed in chunks. MSPI pull-ups (TN-02039 Table
  4.5): MOSI and MISO 10 kohm, CSSPIN 4.7 kohm, MCLK 1 kohm, IO2/IO3 10
  kohm (quad read). 33 ohm in MCLK at the FPGA (driver, checklist Table
  6.2 note 1). The FX3 links (33 ohm SCK, 0 ohm MOSI, 0 ohm MISO) are DNP:
  the FX3 SPI bus (its own boot flash) is separate. The FX3 keeps
  PROGRAMN, INITN and DONE: it can restart the FPGA and read DONE.
  Flash update: host -> FX3 -> GPIF -> gateware -> MSPI pins (USRMCLK)
  (firmware/NOTES.md); recovery through JTAG J901.
  Fallback: slave SPI from the FX3 (CFG = 001): swap the fitted and DNP
  strap positions, fit the three FX3 links, remove the MOSI/MISO
  pull-ups (else the FX3 SPI boot fails, AN70707 8.4) or U902.
  Power sequence (FPGA-DS-02012 v3.4 section 3.5): in master SPI mode
  VCCIO8 must be above the flash VIH before VCC or VCCAUX reach POR, or
  PROGRAMN/INITN must be held low until it is. VCCIO8 (3V3_D) comes after
  VCC and VCCAUX (sheet 01 CHANGE 7). Hardware hold: INITN is an
  open-drain I/O of the ECP5 (DS-02012 pin table: "Open Drain pin.
  Indicates the FPGA is ready to be configured"; an external low delays
  the configuration, TN-02039 INITN). Q902 (2N7002) pulls FPGA_INITN low
  while PG_DIG is low (3V3_D or 1V2_FX3 not good); Q901 inverts PG_DIG
  (gate on PG_DIG: no DC load on the FX3 reset RC), its drain has 100
  kohm to V3P8. PG_DIG rises with the FX3 RESET# RC, so the FPGA starts
  to read its flash with 3V3_D at 3.3 V. The FX3 GPIO51 on INITN is an
  input (firmware/NOTES.md) and the FX3 is in reset while PG_DIG is low,
  so nothing drives against the hold. bench_fpga_power.py: INITN
  released only after 3V3_D is good.

Rails: 1V1_CORE (VCC), 2V5_AUX -> FB -> FPGA_VCCAUX, 3V3_D (VCCIO 0, 1, 2,
3, 8), 1V8_D (VCCIO 6, 7).

EXPANSION HEADERS (2026-12-10, HackRF style, female, on top; CONNECTIONS.md
section 3.3 has the pinout tables)
  P1 2x20 and P2 2x8, 2.54 mm, Samtec ESQ-120-14-G-D and ESQ-108-14-G-D:
  through-hole elevated sockets, 11.05 mm insulator height (user decision
  2026-12-10: 11 mm so an add-on board clears the 6.0 mm shield cans of
  regions 03/04/05a). JLC has no 10-12 mm 2x20/2x8 socket in usable
  stock (2026-12-10), so both are fitted by hand (Assembly=hand).
  Keep-out under an add-on: CONNECTIONS.md 3.3. KiCad footprints
  PinSocket_2x20/2x08_P2.54mm_Vertical (pin 1 odd row).
  FPGA IO: the 3.3 V banks 0-3 have 31 free balls after the board nets
  (the 8 SPARE_IO of the old J903 included; J903 is deleted). P2, the
  I2C pair and the power control use 12 of them, so P1 got 19 GPIO
  (target was 24). User decision 2026-12-11: two of them (bank 3, P12
  and R16, the former EXP_IO17 and EXP_IO18) are now the control lines
  of the LW/MW arm (HFRX_LF_ON, sheet 03) and of the wideband wide-path
  switch (WBRX_WIDE_SEL, sheet 06). P1 has 17 GPIO: EXP_IO0-8 on bank 0,
  EXP_IO9-12 on bank 2, EXP_IO13-16 on bank 3; P1 pins 36 and 37 are not
  connected (reserved). Every EXP net has a fixed ball ("ball" in the
  nets file).
  Banks 0 and 1 are top banks with hot-socket support (FPGA-DS-02012
  3.6, IDK_HS 1 mA): all P2 inputs and the control lines are there.
  EXP_IO9-16 are on left/right banks (no hot socketing): an add-on must
  not drive them while the main board is unpowered (firmware/NOTES.md).
  Pair rule (fpga_pinmap.py): EXP_VSYS_EN sits on N12, the pair ball of
  WBRX_BT_EN; both are outputs with pull-downs (no external drive). No
  EXP input or IO shares a pair with a safety output.
  GPIO: 33 ohm in series at the FPGA side; TPD4E05U06 (on the board
  already, 0.5 pF, 5.5 V working) at the header side, one per 4 lines.
  EXP_IO0-3 = default SPI of an add-on (SCK, MOSI, MISO, CS).
  I2C for add-ons: own FPGA balls (EXP_SCL, EXP_SDA, open drain), 33 ohm,
  4.7 kohm pull-ups to 3V3_D at the header side. Not the HD3SS3220/FX3
  bus.
  P2 lines (all 3.3 V):
    EXP_PPS_OUT  FPGA EXP_PPS_N -> 74LVC1G04 (same part as the TCXO
                 squarer) -> 33 ohm. 4.7 kohm pull-up on EXP_PPS_N: the
                 output is low before configuration (ECP5 IPD up to 150 uA:
                 3.3 - 0.7 = 2.6 V > VIH 2.3 V).
    EXP_TRIG_IN  100 kohm pull-down, 1 kohm series (current into an
                 unpowered input below 3 mA), FPGA bank 1.
    EXP_PTT_IN   active low (footswitch to GND): 10 kohm pull-up, 1 kohm
                 series.
    EXP_PTT_OUT  open drain, active low: 2N7002 (60 V, 115 mA), gate from
                 the FPGA through 100 ohm, 100 kohm gate pull-down: off
                 (PTT inactive) before configuration and with the board
                 off. SMF24A TVS at the drain (24 V stand-off: keys a 12 V
                 amplifier line; 2N7002 Vds 60 V > clamp 38.9 V). Load
                 limit 30 V, 100 mA (CONNECTIONS.md).
    EXP_UART     FPGA UART (gateware: GPS UART passthrough or own): TX 33
                 ohm, RX 1 kohm + 100 kohm pull-up.
    FX3_UART     FX3 GPIO48/49 (VIO3 = 3.3 V): the UART of the "16-bit +
                 UART + SPI + I2S" GPIF configuration (001-52136 Table 7),
                 free in this design (it went to test pads). TX 33 ohm, RX
                 1 kohm (100 kohm pull-up on sheet 10).
    EXP_REF_IN   external 10 MHz reference, 0-3.3 V CMOS or sine up to
                 +10 dBm (2 Vpp in 50 ohm; the input is high impedance, a
                 50 ohm source sees about 10 kohm // 5 pF). Circuit: 100
                 ohm series - 100 nF DC block - 74LVC1GU04 with 1 Mohm
                 feedback (self bias at the switching threshold, about 1.65
                 V; the TCXO squarer of sheet 02) - 74LVC1G04 - 33 ohm -
                 EXP_REF_IN on C8 (PCLKT1_0, bank 1, a top bank). Input
                 swing at the inverter: +10 dBm sine 0.65-2.65 V, 3.3 V
                 CMOS 0-3.3 V (AC coupled around 1.65 V): inside the
                 74LVC input range (-0.5 to 6.5 V, SN74LVC1GU04 abs max); a
                 negative excursion is limited by the 100 ohm to the input
                 clamp current (< 10 mA for -1 V; IIK 50 mA abs max). ESD:
                 TPD4E05U06 at the pin. (A BAT54S rail clamp was removed:
                 not needed, and it stopped the DC operating point of the
                 benches with the self-biased stage.) Minimum level about
                 0.3 Vpp (bench_clock.py: 0.6 Vpp gives full swing). A
                 49.9 ohm termination position (DNP) is at the header pin.
  Power (enables from the FPGA, 100 kohm pull-downs: off before
  configuration):
    3V3_EXP   TPS2553 (on the board) from 3V3_D, RILIM 49.9 kohm: 475 /
              520 / 565 mA (SLVS841G, Table 7.5); FAULT open drain to
              EXP_PWR_FAULT_N (10 kohm pull-up). Budget: 3V3_D buck
              (TPS62A02A 2 A) 365 + 565 mA = 47 %; V3P8 buck 1.57 + 0.56 A
              = 71 % of 3 A.
    5V0_EXP   TPS7A2050 (on the board) from V5P6, current limit 360-730
              mA (foldback), same enable as 3V3_EXP (EXP_PWR_EN). V5P6
              (TPS63070 2 A): 1095 + 300 mA = 70 %. 1N5819WS OUT -> IN
              (add-on capacitance, sheet 01 CHANGE 8). 5 V logic safe
              (5.0 V +-1.5 %), unlike V5P6 (5.61 V).
    VSYS_EXP  board input after the TPS2121 (5 V on USB, 9-16 V on DC):
              AO3407A P-FET switch (on the board) + PTC fuse 0.5 A hold /
              1.0 A trip, 30 V (SMD1812P050TF/30). Gate: 100 kohm to the
              source, BZT52C12 (VGS >= -12 V up to the 23.4 V TVS clamp),
              10 kohm to a 2N7002 driven by EXP_VSYS_EN (pin N12).
  BUDGET WARNING: all three EXP rails at their limits add about 1.9 + 1.9
  + 4.5 W (VSYS_EXP at 9 V) = 8.3 W at VSYS. With the board worst case
  (17.6 W, sheet 01) that is 26 W: 3.0 A at DC 9 V (fuse 3 A, TPS2121
  ILIM 3.0 A min). FIRMWARE RULE (firmware/NOTES.md): at DC below 12 V
  the expansion rails and the transmit chain are not on at the same
  time; on USB only the 3V3_EXP rail fits the 7.5 W budget (Type-C
  1.5 A) together with HF receive.

Bulk capacitors (review B7, 2026-12-10): 1V1_CORE and 3V3_D come from
TPS62A02A bucks, COUT 10-47 uF (SLUSEG9E 8.2.2.3). Table 3.1 asks for
3 x 10 uF on VCC and 10 uF (22 uF for busy banks) per VCCIO bank; on one
plane that is 30 uF and 62 uF. With the 22 uF at each buck output:
  VCC:  2 x 10 uF here + 22 uF at the buck = 42 uF of bulk on the plane
        (Table 3.1: 30 uF), 42.6 uF nominal with the 6 x 100 nF.
  3V3_D: bank 2 (DAC data, 160 MHz) 10 uF, bank 1 (DAC #2 data) 4.7 uF,
        banks 0, 3 and 8 (LEDs, UART, relays, SPI, configuration: few and
        slow outputs) 1 uF ("unused bank" value of Table 3.1) + 22 uF at
        the buck: 41.7 uF of bulk on the plane; all banks share it. The
        100 nF per VCCIO ball stays (Table 3.1).
  1V8_D (LDO, TPS7A20 COUT 1-200 uF): unchanged, bank 7 22 uF, bank 6
        10 uF.
VCCIO8 (ball L6, review C8): 1 uF + 100 nF at the ball (it had none).
PROGRAMN and SN pull-ups 2.2 kohm (review C11): the FX3 GPIOs have a
firmware-controlled 10 kohm pull-down (001-52136 "Digital I/Os"); with
4.7 kohm a 10 kohm pull-down gives 3.3 x 10/14.7 = 2.24 V, close to
VIH 2.0 V (LVCMOS33). With 2.2 kohm: 2.70 V. FPGA_SN low during the FX3
SPI boot would select the FPGA slave SPI port while the FX3 reads its
flash on the same lines. The FX3 drives the lines low with 1.5 mA.
"""
import json
import os
import sys

from board import sheet, write, HERE
from blocks import FP_C0805
import schlib
import fpga_pinmap

ECP5 = "xqsdr:ECP5-BGA256"
FP_ECP5 = "xqsdr:Lattice_caBGA-256_14.0x14.0mm_Layout16x16_P0.8mm_Ball0.45mm_Pad0.36mm_NSMD"
FP_HDR = "Connector_PinHeader_2.54mm:PinHeader_1x{n:02d}_P2.54mm_Vertical"
FP_TP = "TestPoint:TestPoint_Pad_D1.0mm"

# ------------------------------------------------------------------ expansion balls
# Free 3.3 V balls after the board nets (ball_map.json of 2026-12-10). See
# the docstring "EXPANSION HEADERS". P12 and R16 (EXP_IO17, EXP_IO18 until
# 2026-12-11) are now HFRX_LF_ON and WBRX_WIDE_SEL.
EXP_IO_BALLS = (["A2", "B3", "A3", "A4", "E4", "D4", "C4", "B4", "A8"]     # bank 0
                + ["J15", "J16", "K15", "K16"]                              # bank 2
                + ["L15", "M15", "N11", "P11"])                             # bank 3


def EXP_BANK(i):
    return 0 if i < 9 else (2 if i < 13 else 3)


# (net, dir, clock, group, ball, note, extra fields)
EXP_CTRL = [
    ("EXP_SCL", "od", False, "exp_b0", "B6", "expansion I2C clock, 4.7 kohm pull-up", {}),
    ("EXP_SDA", "od", False, "exp_b0", "B7", "expansion I2C data, 4.7 kohm pull-up", {}),
    ("EXP_PTT_OUT", "out", False, "exp_b0", "C7",
     "2N7002 gate (100 kohm pull-down): high = P2 PTT_OUT pulled low (PTT active)", {}),
    ("EXP_PWR_EN", "out", False, "exp_b0", "D7",
     "TPS2553 (3V3_EXP) and TPS7A2050 (5V0_EXP) enable, 100 kohm pull-down", {}),
    ("EXP_PWR_FAULT_N", "in", False, "exp_b0", "E7",
     "TPS2553 FAULT (3V3_EXP over-current), open drain, 10 kohm pull-up", {"pull": "up"}),
    ("EXP_REF_IN", "in", True, "exp_b1", "C8",
     "external 10 MHz reference after the squarer (P2), 10 MHz", {"freq_mhz": 10.0}),
    ("EXP_TRIG_IN", "in", False, "exp_b1", "D8",
     "P2 trigger input, 1 kohm series, 100 kohm pull-down", {"pull": "down"}),
    ("EXP_PTT_IN_N", "in", False, "exp_b1", "E8",
     "P2 PTT input, active low, 1 kohm series, 10 kohm pull-up", {"pull": "up"}),
    ("EXP_UART_RX", "in", False, "exp_b1", "B8",
     "P2 UART receive, 1 kohm series, 100 kohm pull-up (idle high)", {"pull": "up"}),
    ("EXP_UART_TX", "out", False, "exp_b1", "A15", "P2 UART transmit, 33 ohm", {}),
    ("EXP_PPS_N", "out", False, "exp_b1", "B14",
     "P2 PPS out through a 74LVC1G04 (inverted), 4.7 kohm pull-up: output low "
     "before configuration", {"pwrup_high": False}),
    ("EXP_VSYS_EN", "out", False, "exp_vsys", "N12",
     "VSYS_EXP switch (2N7002 -> AO3407A), 100 kohm pull-down; pair ball of "
     "WBRX_BT_EN (both outputs with pull-downs)", {}),
]

# ------------------------------------------------------------------ nets file
# FPGA nets that this sheet owns (bank 0, 3.3 V, CONNECTIONS.md section 3).
NETS = (
    [{"net": f"FPGA_LED{i}", "dir": "out", "bank_v": 3.3, "clock": False,
      "group": "led", "note": "status LED, active high, 1 kohm series"} for i in range(3)]
    + [{"net": f"EXP_IO{i}", "dir": "inout", "bank_v": 3.3, "clock": False,
        "group": f"exp_b{EXP_BANK(i)}", "ball": EXP_IO_BALLS[i], "slew": "SLOW",
        "note": f"expansion P1 GPIO {i}, 33 ohm, ESD at the header"
                + (" (default SPI " + ["SCK", "MOSI", "MISO", "CS"][i] + ")" if i < 4 else "")}
       for i in range(len(EXP_IO_BALLS))]
    + [{"net": n, "dir": d, "bank_v": 3.3, "clock": clk, "group": g, "ball": ball,
        "note": note, **extra}
       for n, d, clk, g, ball, note, extra in EXP_CTRL]
    + [{"net": "DBG_UART_TX", "dir": "out", "bank_v": 3.3, "clock": False,
        "group": "dbg_uart", "note": "debug UART, FPGA transmit, header J902"},
       {"net": "DBG_UART_RX", "dir": "in", "bank_v": 3.3, "clock": False,
        "group": "dbg_uart", "pull": "up", "note": "debug UART, FPGA receive (idle high)"},
       {"net": "TEMP_SCL", "dir": "od", "bank_v": 3.3, "clock": False,
        "group": "temp", "note": "TMP102 I2C clock, 4.7 kohm pull-up"},
       {"net": "TEMP_SDA", "dir": "od", "bank_v": 3.3, "clock": False,
        "group": "temp", "note": "TMP102 I2C data, 4.7 kohm pull-up"},
       {"net": "TEMP_ALERT_N", "dir": "in", "bank_v": 3.3, "clock": False,
        "group": "temp", "note": "TMP102 ALERT (open drain), 10 kohm pull-up"}])


def write_nets():
    path = os.path.join(HERE, "nets", "09_fpga.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = json.dumps({"nets": NETS}, indent=1) + "\n"
    if not os.path.exists(path) or open(path).read() != text:
        open(path, "w").write(text)


write_nets()
if fpga_pinmap.run() != 0:
    raise SystemExit("09_fpga: the FPGA pin map check failed (see FAIL lines above)")
BALLS = {b: d["net"] for b, d in json.load(open(fpga_pinmap.MAP_PATH))["_balls"].items()}

s, b = sheet("09_fpga")
REF = b.ref("U")          # U901: all eight units of the ECP5
FIELDS = {"LCSC": "C1550762", "MPN": "LFE5U-25F-7BG256I",
          "Sim.Device": "SUBCKT", "Sim.Library": "../sim/models/digital.lib",
          "Sim.Name": "ECP5_25F",
          "Sim.Pins": "G6=VCC G11=VCCAUX F6=VCCIO0 F10=VCCIO1 H11=VCCIO2 "
                      "K11=VCCIO3 J6=VCCIO6 H6=VCCIO7 L6=VCCIO8 A1=GND"}

VCCIO_RAIL = {0: "3V3_D", 1: "3V3_D", 2: "3V3_D", 3: "3V3_D",
              6: "1V8_D", 7: "1V8_D", 8: "3V3_D"}
for bank, rail in VCCIO_RAIL.items():
    v = fpga_pinmap.BANK_V[bank]
    if (rail.startswith("3V3") and v != 3.3) or (rail.startswith("1V8") and v != 1.8):
        raise SystemExit(f"bank {bank}: rail {rail} does not agree with VCCIO {v} V")

# ------------------------------------------------------------------ unit 1: supplies
up = schlib.unit_pins(ECP5, 1)
m = {}
for ball, name in up.items():
    if name.startswith("VCCAUX"):
        m[ball] = "FPGA_VCCAUX"
    elif name.startswith("VCC"):
        m[ball] = "1V1_CORE"
    elif name.startswith("GND"):
        m[ball] = "GND"
    else:
        raise SystemExit(f"unit 1: unknown pin {ball} {name}")
b.ic(ECP5, "LFE5U-25F-7BG256I", m, fp=FP_ECP5, unit=1, ref=REF, fields=FIELDS)

# VCC 1.1 V core: 2 x 10 uF (+ 22 uF at the buck, docstring) + 100 nF per
# pin (6 pins).
b.decouple("1V1_CORE", ["10u", "10u"])
b.decouple("1V1_CORE", ["100n"] * sum(1 for n in up.values() if n.startswith("VCC_")))
# VCCAUX 2.5 V: 120 ohm FB (DCR 50 mohm, 2 A) + 10 uF + 100 nF per pin (2 pins).
b.two("FB", "120R@100MHz", "2V5_AUX", "FPGA_VCCAUX", fp="Inductor_SMD:L_0603_1608Metric",
      fields={"LCSC": "C14709", "MPN": "BLM18PG121SN1D",
              "Sim.Device": "R", "Sim.Params": "r=0.05"})
b.decouple("FPGA_VCCAUX", ["10u", "100n", "100n"])
# FPGA_VCCAUX is driven through the bead (a passive part): flag it as driven.
_x, _y = b._next(10.16, 10.16)
s.power("PWR_FLAG", _x, _y)
s.glabel("FPGA_VCCAUX", _x, _y)
b.ic("Connector:TestPoint", "TP", {"1": "FPGA_VCCAUX"}, prefix="TP", fp=FP_TP, sim=False)

# ------------------------------------------------------------------ units 2-7: IO banks
for bank in fpga_pinmap.IO_BANKS:
    unit = fpga_pinmap.BANK_UNIT[bank]
    pins_u = schlib.unit_pins(ECP5, unit)
    m = {}
    nio = 0
    for ball, name in pins_u.items():
        if name.startswith("VCCIO"):
            m[ball] = VCCIO_RAIL[bank]
        else:
            m[ball] = BALLS.get(ball, "NC")
            nio += 1
    b.ic(ECP5, "LFE5U-25F-7BG256I", m, fp=FP_ECP5, unit=unit, ref=REF, fields=FIELDS)
    nvio = sum(1 for n in pins_u.values() if n.startswith("VCCIO"))
    # Bulk per bank (docstring, review B7). 1V8_D banks: bank 7 (GPIF II,
    # 100 MHz) 22 uF, bank 6 10 uF (checklist Table 3.1). 3V3_D banks: the
    # buck output limit (47 uF) sets the values.
    bulk = {7: "22u", 6: "10u", 2: "10u", 1: "4.7u", 0: "1u", 3: "1u"}[bank]
    b.decouple(VCCIO_RAIL[bank], [bulk] + ["100n"] * nvio)

# ------------------------------------------------------------------ unit 8: configuration
cfg = {
    "L6": "3V3_D",                     # VCCIO8
    "N9": "FPGA_CCLK",                 # MCLK/CCLK
    "T8": "FPGA_MOSI",                 # D0/MOSI
    "T7": "FPGA_MISO",                 # D1/MISO
    "R8": "FPGA_SN",                   # CSN/SN: slave SPI chip select
    "N8": "FPGA_CSSPIN",               # HOLDN/DI/BUSY/CSSPIN
    "M7": "FPGA_IO2",                  # D2/IO2 (quad MSPI fallback)
    "N7": "FPGA_IO3",                  # D3/IO3
    "R9": "FPGA_PROGRAMN", "T9": "FPGA_INITN", "P9": "FPGA_DONE",
    "N10": "FPGA_CFG0", "P10": "FPGA_CFG1", "R10": "FPGA_CFG2",
    "T10": "FPGA_TCK", "R11": "FPGA_TDI", "T11": "FPGA_TMS", "M10": "FPGA_TDO",
    # Not used in SSPI or MSPI: leave open (checklist Table 6.3 note 1).
    "T6": "NC", "R6": "NC", "R7": "NC", "P7": "NC",   # D7, D6, D5, D4
    "P8": "NC", "M9": "NC", "M8": "NC",               # CS1N, WRITEN, DOUT/CSON
}
u8 = schlib.unit_pins(ECP5, 8)
if set(u8) != set(cfg):
    raise SystemExit(f"unit 8 pins differ: {sorted(set(u8) ^ set(cfg))}")
for ball in cfg:
    if ball in BALLS:
        raise SystemExit(f"configuration ball {ball} has an IO net {BALLS[ball]}")
b.ic(ECP5, "LFE5U-25F-7BG256I", cfg, fp=FP_ECP5, unit=8, ref=REF, fields=FIELDS)

# Configuration pull-ups (to VCCIO8 = 3V3_D).
for net, val in (("FPGA_PROGRAMN", "2.2k"), ("FPGA_INITN", "4.7k"), ("FPGA_DONE", "4.7k"),
                 ("FPGA_SN", "2.2k"), ("FPGA_CSSPIN", "4.7k"), ("FPGA_CCLK", "1k")):
    b.two("R", val, net, "3V3_D")
# MOSI/MISO 10 kohm pull-ups (MSPI, TN-02039 Table 4.5). The FX3 SPI bus is
# separated by the DNP links below (a pull-up on it would stop the FX3 SPI
# boot, AN70707 8.4): remove these two for the slave SPI fallback.
for net in ("FPGA_MOSI", "FPGA_MISO"):
    b.two("R", "10k", net, "3V3_D")

# CFG straps. Fitted: MSPI = 010. Fallback SSPI = 001: fit the DNP parts,
# remove the fitted ones.
#   pin    MSPI (fitted)        SSPI (fallback)
#   CFG0   0 ohm to GND         4.7k to 3V3_D
#   CFG1   4.7k to 3V3_D        0 ohm to GND
#   CFG2   0 ohm to GND         0 ohm to GND
for net, high in (("FPGA_CFG0", False), ("FPGA_CFG1", True), ("FPGA_CFG2", False)):
    b.two("R", "4.7k", net, "3V3_D", dnp=not high)
    b.two("R", "0", net, "GND", dnp=high)

# FX3 slave SPI links: DNP (fit them for the SSPI fallback). The series
# parts sit near the FX3 (the driver in SSPI).
b.two("R", "33", "FX3_SPI_SCK", "FPGA_CCLK", dnp=True)
b.two("R", "0", "FX3_SPI_MOSI", "FPGA_MOSI", dnp=True)
b.two("R", "0", "FPGA_MISO", "FX3_SPI_MISO", dnp=True)

# Configuration flash (MSPI, normal mode). VCC = VCCIO8 (checklist 7.1).
b.ic("Memory_Flash:W25Q128JVS", "W25Q128JVSIQ",
     {"1": "FPGA_CSSPIN", "2": "FPGA_MISO", "3": "FPGA_IO2", "4": "GND",
      "5": "FPGA_MOSI", "6": "FPGA_MCLK_F", "7": "FPGA_IO3", "8": "3V3_D"},
     fp="Package_SO:SOIC-8_5.3x5.3mm_P1.27mm", sim=False,
     fields={"LCSC": "C97521", "MPN": "W25Q128JVSIQ"})
b.two("C", "100nF", "3V3_D", "GND")
b.two("R", "10k", "FPGA_IO2", "3V3_D")      # quad mode: TN-02039 Table 4.5 note 5
b.two("R", "10k", "FPGA_IO3", "3V3_D")
# MCLK series resistor at the FPGA (driver end, checklist Table 6.2 note 1).
b.two("R", "33", "FPGA_CCLK", "FPGA_MCLK_F")
# INITN hold while 3V3_D / 1V2_FX3 are not good (docstring): Q901 inverts
# PG_DIG, Q902 pulls FPGA_INITN low.
b.ic("Transistor_FET:2N7002", "2N7002", {"1": "PG_DIG", "2": "GND", "3": "FPGA_INIT_HOLD"},
     prefix="Q", fp="Package_TO_SOT_SMD:SOT-23",
     fields={"LCSC": "C8545", "MPN": "2N7002", "Sim.Device": "SUBCKT",
             "Sim.Library": "../sim/models/digital.lib", "Sim.Name": "NMOS_2N7002",
             "Sim.Pins": "1=G 2=S 3=D"})
b.two("R", "100k", "V3P8", "FPGA_INIT_HOLD")
b.ic("Transistor_FET:2N7002", "2N7002", {"1": "FPGA_INIT_HOLD", "2": "GND", "3": "FPGA_INITN"},
     prefix="Q", fp="Package_TO_SOT_SMD:SOT-23",
     fields={"LCSC": "C8545", "MPN": "2N7002", "Sim.Device": "SUBCKT",
             "Sim.Library": "../sim/models/digital.lib", "Sim.Name": "NMOS_2N7002",
             "Sim.Pins": "1=G 2=S 3=D"})

for net in ("FPGA_PROGRAMN", "FPGA_INITN", "FPGA_DONE"):
    b.ic("Connector:TestPoint", "TP", {"1": net}, prefix="TP", fp=FP_TP, sim=False)

# ------------------------------------------------------------------ JTAG
b.two("R", "4.7k", "FPGA_TDI", "3V3_D")
b.two("R", "4.7k", "FPGA_TMS", "3V3_D")
b.two("R", "4.7k", "FPGA_TDO", "3V3_D")
b.two("R", "4.7k", "FPGA_TCK", "GND")
# J901: 1 VCCIO8 reference, 2 TCK, 3 TDO, 4 TDI, 5 TMS, 6 GND.
b.ic("Connector_Generic:Conn_01x06", "JTAG",
     {"1": "3V3_D", "2": "FPGA_TCK", "3": "FPGA_TDO", "4": "FPGA_TDI",
      "5": "FPGA_TMS", "6": "GND"}, prefix="J", fp=FP_HDR.format(n=6), sim=False)

# ------------------------------------------------------------------ debug UART
# J902: 1 GND, 2 FPGA transmit, 3 FPGA receive. 100 ohm series: short-circuit
# and ESD current limit for a pin on a cable.
b.two("R", "100", "DBG_UART_TX", "FPGA_DBG_TX_J")
b.two("R", "100", "FPGA_DBG_RX_J", "DBG_UART_RX")
b.ic("Connector_Generic:Conn_01x03", "UART",
     {"1": "GND", "2": "FPGA_DBG_TX_J", "3": "FPGA_DBG_RX_J"},
     prefix="J", fp=FP_HDR.format(n=3), sim=False)

# ------------------------------------------------------------------ expansion headers
# Docstring "EXPANSION HEADERS"; pinout tables in CONNECTIONS.md 3.3.
NEXP = len(EXP_IO_BALLS)
P1 = {}
p1_sig = ["VSYS_EXP", "VSYS_EXP", "GND", "GND", "5V0_EXP", "5V0_EXP", "3V3_EXP", "3V3_EXP",
          "GND", "GND", "EXP_SCL_H", "EXP_SDA_H"]
# The two former GPIO positions (pins 36, 37) stay in the list as "NC", so
# the pinout and the ESD array grouping of the other lines do not move.
io = [f"EXP_IO{i}_H" for i in range(NEXP)] + ["NC", "NC"]
# pins 13-40: IO0 at 13, then pairs with a GND every third pin of the even row
rest = [io[0], "GND", io[1], io[2], io[3], "GND", io[4], io[5], io[6], "GND", io[7], io[8],
        io[9], "GND", io[10], io[11], io[12], "GND", io[13], io[14], io[15], "GND",
        io[16], io[17], io[18], "GND", "GND", "GND"]
for k, n in enumerate(p1_sig + rest):
    P1[str(k + 1)] = n
assert len(P1) == 40 and sum(1 for v in P1.values() if v == "GND") >= 8
b.ic("Connector_Generic:Conn_02x20_Odd_Even", "ESQ-120-14-G-D", P1, prefix="P",
     fp="Connector_PinSocket_2.54mm:PinSocket_2x20_P2.54mm_Vertical",
     fields={"MPN": "Samtec ESQ-120-14-G-D", "Assembly": "hand"}, sim=False)
P2 = {"1": "EXP_PPS_OUT_H", "2": "GND", "3": "EXP_TRIG_H", "4": "GND",
      "5": "EXP_PTT_IN_H", "6": "EXP_PTT_OUT_H", "7": "EXP_UART_TX_H", "8": "EXP_UART_RX_H",
      "9": "FX3_UART_TX_H", "10": "FX3_UART_RX_H", "11": "GND", "12": "GND",
      "13": "EXP_REF_H", "14": "GND", "15": "GND", "16": "GND"}
b.ic("Connector_Generic:Conn_02x08_Odd_Even", "ESQ-108-14-G-D", P2, prefix="P",
     fp="Connector_PinSocket_2.54mm:PinSocket_2x08_P2.54mm_Vertical",
     fields={"MPN": "Samtec ESQ-108-14-G-D", "Assembly": "hand"}, sim=False)

# P1 GPIO and I2C: 33 ohm at the FPGA side
for i in range(NEXP):
    b.two("R", "33", f"EXP_IO{i}", f"EXP_IO{i}_H")
for n in ("EXP_SCL", "EXP_SDA"):
    b.two("R", "33", n, n + "_H")
    b.two("R", "4.7k", n + "_H", "3V3_D")

# P2 lines
b.two("R", "4.7k", "EXP_PPS_N", "3V3_D")
b.ic("74xGxx:74LVC1G04", "74LVC1G04",
     {"1": "NC", "2": "EXP_PPS_N", "3": "GND", "4": "EXP_PPS_OUT_S", "5": "3V3_D"},
     fp="Package_TO_SOT_SMD:SOT-23-5",
     fields={"LCSC": "C7827", "MPN": "SN74LVC1G04DBVR",
             "Sim.Device": "SUBCKT", "Sim.Library": "../sim/models/clock.lib",
             "Sim.Name": "LVC1G04", "Sim.Pins": "2=A 4=Y 5=VCC 3=GND"})
b.two("R", "33", "EXP_PPS_OUT_S", "EXP_PPS_OUT_H")
b.two("R", "100k", "EXP_TRIG_H", "GND")
b.two("R", "1k", "EXP_TRIG_H", "EXP_TRIG_IN")
b.two("R", "10k", "EXP_PTT_IN_H", "3V3_D")
b.two("R", "1k", "EXP_PTT_IN_H", "EXP_PTT_IN_N")
b.two("R", "100", "EXP_PTT_OUT", "EXP_PTT_G")
b.two("R", "100k", "EXP_PTT_G", "GND")
b.ic("Transistor_FET:2N7002", "2N7002", {"1": "EXP_PTT_G", "2": "GND", "3": "EXP_PTT_OUT_H"},
     prefix="Q", fp="Package_TO_SOT_SMD:SOT-23",
     fields={"LCSC": "C8545", "MPN": "2N7002"}, sim=False)
b.two("D", "SMF24A", "EXP_PTT_OUT_H", "GND", lib_id="Device:D_TVS",
      fp="Diode_SMD:D_SOD-123F", fields={"LCSC": "C169430", "MPN": "SMF24A"})
b.two("R", "33", "EXP_UART_TX", "EXP_UART_TX_H")
b.two("R", "1k", "EXP_UART_RX_H", "EXP_UART_RX")
b.two("R", "100k", "EXP_UART_RX_H", "3V3_D")
b.two("R", "33", "FX3_UART_TX", "FX3_UART_TX_H")
b.two("R", "1k", "FX3_UART_RX_H", "FX3_UART_RX")
# 10 MHz reference input
b.two("R", "49.9", "EXP_REF_H", "GND", dnp=True)        # 50 ohm termination option
b.two("R", "100", "EXP_REF_H", "EXP_REF_S")
b.two("C", "100nF", "EXP_REF_S", "EXP_REF_AC")
b.ic("74xGxx:74LVC1GU04", "74LVC1GU04",
     {"1": "NC", "2": "EXP_REF_AC", "3": "GND", "4": "EXP_REF_LIN", "5": "3V3_D"},
     fp="Package_TO_SOT_SMD:SOT-23-5",
     fields={"LCSC": "C81934", "MPN": "SN74LVC1GU04DBVR",
             "Sim.Device": "SUBCKT", "Sim.Library": "../sim/models/clock.lib",
             "Sim.Name": "LVC1GU04", "Sim.Pins": "2=A 4=Y 5=VCC 3=GND"})
b.two("R", "1M", "EXP_REF_AC", "EXP_REF_LIN")
b.ic("74xGxx:74LVC1G04", "74LVC1G04",
     {"1": "NC", "2": "EXP_REF_LIN", "3": "GND", "4": "EXP_REF_SQ", "5": "3V3_D"},
     fp="Package_TO_SOT_SMD:SOT-23-5",
     fields={"LCSC": "C7827", "MPN": "SN74LVC1G04DBVR",
             "Sim.Device": "SUBCKT", "Sim.Library": "../sim/models/clock.lib",
             "Sim.Name": "LVC1G04", "Sim.Pins": "2=A 4=Y 5=VCC 3=GND"})
b.two("R", "33", "EXP_REF_SQ", "EXP_REF_IN")
b.decouple("3V3_D", ["100n", "100n", "100n"])

# ESD at the header: TPD4E05U06 (4 lines each; pins 6, 7, 9, 10 open)
esd_lines = io + ["EXP_SCL_H", "EXP_SDA_H", "EXP_PPS_OUT_H", "EXP_TRIG_H", "EXP_PTT_IN_H",
                  "EXP_UART_TX_H", "EXP_UART_RX_H", "FX3_UART_TX_H", "FX3_UART_RX_H",
                  "EXP_REF_H"]
while len(esd_lines) % 4:
    esd_lines.append("NC")
for k in range(0, len(esd_lines), 4):
    a, bb, c, d = esd_lines[k:k + 4]
    b.ic("Power_Protection:TPD4E05U06DQA", "TPD4E05U06DQAR",
         {"1": a, "2": bb, "4": c, "5": d, "3": "GND", "8": "GND",
          "6": "NC", "7": "NC", "9": "NC", "10": "NC"},
         fp="Package_SON:USON-10_2.5x1.0mm_P0.5mm",
         fields={"LCSC": "C138714", "MPN": "TPD4E05U06DQAR",
                 "Sim.Device": "SUBCKT", "Sim.Library": "../sim/models/usb.lib",
                 "Sim.Name": "TPD4E05U06", "Sim.Pins": "1=D1P 2=D1N 4=D2P 5=D2N 3=GND"})

# 3V3_EXP: TPS2553 from 3V3_D, 520 mA typ (RILIM 49.9 kohm)
b.ic("xqsdr:TPS2553DBV", "TPS2553DBVR",
     {"1": "3V3_D", "3": "EXP_PWR_EN", "6": "3V3_EXP", "4": "EXP_PWR_FAULT_N",
      "5": "EXP_ILIM", "2": "GND"},
     fp="Package_TO_SOT_SMD:SOT-23-6",
     fields={"LCSC": "C55266", "MPN": "TPS2553DBVR", "Sim.Device": "SUBCKT",
             "Sim.Library": "../sim/models/rf.lib", "Sim.Name": "TPS2553",
             "Sim.Pins": "1=IN 3=EN 2=GND 4=FAULT 5=ILIM 6=OUT"})
b.two("R", "49.9k", "EXP_ILIM", "GND")
b.two("R", "100k", "EXP_PWR_EN", "GND")
b.two("R", "10k", "EXP_PWR_FAULT_N", "3V3_D")
b.decouple("3V3_D", ["1u"])
b.decouple("3V3_EXP", ["1u", "100n"])
# 5V0_EXP: TPS7A2050 from V5P6, same enable
b.ic("Regulator_Linear:TPS7A20xxxDQN", "TPS7A2050PDQNR",
     {"4": "V5P6", "3": "EXP_PWR_EN", "1": "5V0_EXP", "2": "GND", "5": "GND"},
     fp="Package_SON:Texas_X2SON-4_1x1mm_P0.65mm",
     fields={"LCSC": "C2866499", "MPN": "TPS7A2050PDQNR", "Sim.Device": "SUBCKT",
             "Sim.Library": "../sim/models/power.lib", "Sim.Name": "TPS7A20",
             "Sim.Pins": "4=IN 3=EN 1=OUT 2=GND", "Sim.Params": "VOUT=5.0 BODY=1"})
b.decouple("V5P6", ["1u"])
b.decouple("5V0_EXP", ["4.7u", "100n"])
b.two("D", "1N5819WS", "V5P6", "5V0_EXP", fp="Diode_SMD:D_SOD-323",
      fields={"LCSC": "C191023", "MPN": "1N5819WS", "Sim.Device": "SUBCKT",
              "Sim.Library": "../sim/models/power.lib", "Sim.Name": "D1N5819WS",
              "Sim.Pins": "1=K 2=A"})
# VSYS_EXP: AO3407A + PTC 0.5 A
b.ic("Transistor_FET:AO3401A", "AO3407A",
     {"1": "EXP_VSYS_G", "2": "VSYS", "3": "EXP_VSYS_SW"},
     prefix="Q", fp="Package_TO_SOT_SMD:SOT-23",
     fields={"LCSC": "C15155", "MPN": "AO3407A", "Sim.Device": "SUBCKT",
             "Sim.Library": "../sim/models/power.lib", "Sim.Name": "AO3407A",
             "Sim.Pins": "1=G 2=S 3=D"})
b.two("R", "100k", "VSYS", "EXP_VSYS_G")
b.two("D", "BZT52C12", "VSYS", "EXP_VSYS_G", lib_id="Device:D_Zener",
      fp="Diode_SMD:D_SOD-123",
      fields={"LCSC": "C173429", "MPN": "BZT52C12", "Sim.Device": "SUBCKT",
              "Sim.Library": "../sim/models/power.lib", "Sim.Name": "BZT52C12",
              "Sim.Pins": "1=K 2=A"})
b.two("R", "10k", "EXP_VSYS_G", "EXP_VSYS_D")
b.ic("Transistor_FET:2N7002", "2N7002", {"1": "EXP_VSYS_EN", "2": "GND", "3": "EXP_VSYS_D"},
     prefix="Q", fp="Package_TO_SOT_SMD:SOT-23",
     fields={"LCSC": "C8545", "MPN": "2N7002"}, sim=False)
b.two("R", "100k", "EXP_VSYS_EN", "GND")
b.two("F", "0.5A", "EXP_VSYS_SW", "VSYS_EXP", lib_id="Device:Polyfuse",
      fp="Fuse:Fuse_1812_4532Metric",
      fields={"LCSC": "C12559", "MPN": "SMD1812P050TF/30",
              "Sim.Device": "R", "Sim.Params": "r=0.3"})
b.decouple("VSYS_EXP", ["100n"])
for n in ("3V3_EXP", "5V0_EXP", "VSYS_EXP"):
    b.ic("Connector:TestPoint", "TP", {"1": n}, prefix="TP", fp=FP_TP, sim=False)
# VSYS_EXP is driven through the PTC fuse (a passive part): PWR_FLAG.
_x, _y = b._next(10.16, 10.16)
s.power("PWR_FLAG", _x, _y)
s.glabel("VSYS_EXP", _x, _y)

# ------------------------------------------------------------------ LEDs
for i in range(3):
    b.two("R", "1k", f"FPGA_LED{i}", f"FPGA_LED{i}_A")     # (3.3 - 2.0) / 1k = 1.3 mA
    b.two("D", "red", "GND", f"FPGA_LED{i}_A", lib_id="Device:LED",
          fp="LED_SMD:LED_0603_1608Metric",
          fields={"LCSC": "C2286", "MPN": "KT-0603R"})

# ------------------------------------------------------------------ temperature sensor
# TMP102 (TI SBOS397): V+ 1.4-3.6 V, ADD0 = GND -> address 0x48, ALERT open drain.
b.ic("Sensor_Temperature:TMP102xxDRL", "TMP102AIDRLR",
     {"1": "TEMP_SCL", "2": "GND", "3": "TEMP_ALERT_N", "4": "GND", "5": "3V3_D",
      "6": "TEMP_SDA"}, fp="Package_TO_SOT_SMD:SOT-563", sim=False,
     fields={"LCSC": "C99269", "MPN": "TMP102AIDRLR"})
b.decouple("3V3_D", ["100n"])
b.two("R", "4.7k", "TEMP_SCL", "3V3_D")
b.two("R", "4.7k", "TEMP_SDA", "3V3_D")
b.two("R", "10k", "TEMP_ALERT_N", "3V3_D")

# VCCIO8 (L6) local decoupling (review C8). Placed last: the other
# references keep their numbers.
b.decouple("3V3_D", ["1u", "100n"])

write(s)
print("09_fpga:", len(b.parts), "parts,", len(BALLS), "IO balls with a net")
