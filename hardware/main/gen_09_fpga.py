#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 09: ECP5 LFE5U-25F-7BG256I, supplies, configuration, JTAG, LEDs,
spare IO header, debug UART, temperature sensor.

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
    Section 4  VCCIO before or together with VCC and VCCAUX (power sheet).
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

Configuration (CONNECTIONS.md section 3):
  Normal: slave SPI (CFG = 001) from the FX3. The FX3 SPI master drives
  FX3_SPI_SCK/MOSI and reads FX3_SPI_MISO; FPGA_SN is an FX3 GPIO chip
  select. PROGRAMN, INITN and DONE go to FX3 GPIOs.
  Fallback: master SPI (CFG = 010) from W25Q128 (U902, not populated).
  Change: fit U902, C9xx and the IO2/IO3 pull-ups, remove R9xx in the FX3
  lines (SCK, MOSI, MISO; else the FX3 and the FPGA drive CCLK together),
  move the CFG0 and CFG1 straps (see the strap table in the code).

Rails: 1V1_CORE (VCC), 2V5_AUX -> FB -> FPGA_VCCAUX, 3V3_D (VCCIO 0, 1, 2,
3, 8), 1V8_D (VCCIO 6, 7).
"""
import json
import os
import sys

from board import sheet, write, HERE
from blocks import FP_C0805
import schlib
import fpga_pinmap

ECP5 = "xqsdr:ECP5-BGA256"
FP_ECP5 = "Package_BGA:BGA-256_14.0x14.0mm_Layout16x16_P0.8mm_Ball0.45mm_Pad0.32mm_NSMD"
FP_HDR = "Connector_PinHeader_2.54mm:PinHeader_1x{n:02d}_P2.54mm_Vertical"
FP_TP = "TestPoint:TestPoint_Pad_D1.0mm"

# ------------------------------------------------------------------ nets file
# FPGA nets that this sheet owns (bank 0, 3.3 V, CONNECTIONS.md section 3).
NETS = (
    [{"net": f"FPGA_LED{i}", "dir": "out", "bank_v": 3.3, "clock": False,
      "group": "led", "note": "status LED, active high, 1 kohm series"} for i in range(3)]
    + [{"net": f"SPARE_IO{i}", "dir": "inout", "bank_v": 3.3, "clock": False,
        "group": "spare", "note": "spare IO header J903"} for i in range(8)]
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

# VCC 1.1 V core: 3 x 10 uF + 100 nF per pin (6 pins).
b.decouple("1V1_CORE", ["10u", "10u", "10u"])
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
    # Banks 2 (DAC data, 160 MHz) and 7 (GPIF II, 100 MHz) have many outputs:
    # 22 uF instead of 10 uF (checklist Table 3.1).
    bulk = "22u" if bank in (2, 7) else "10u"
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
for net, val in (("FPGA_PROGRAMN", "4.7k"), ("FPGA_INITN", "4.7k"), ("FPGA_DONE", "4.7k"),
                 ("FPGA_SN", "4.7k"), ("FPGA_CSSPIN", "4.7k"), ("FPGA_CCLK", "1k")):
    b.two("R", val, net, "3V3_D")
# MOSI/MISO pull-ups: not fitted. The FX3 shares this SPI bus for its own
# boot, and a pull-up on MOSI or MISO stops the FX3 SPI boot (Infineon
# AN70707 section 8.4). Fit them only for the master SPI fallback.
for net in ("FPGA_MOSI", "FPGA_MISO"):
    b.two("R", "10k", net, "3V3_D", dnp=True)

# CFG straps. Fitted: SSPI = 001. Fallback MSPI = 010: fit the DNP parts,
# remove the fitted ones (CFG0 to GND, CFG1 to 4.7 kohm pull-up).
#   pin    SSPI (fitted)        MSPI (fallback)
#   CFG0   4.7k to 3V3_D        0 ohm to GND
#   CFG1   0 ohm to GND         4.7k to 3V3_D
#   CFG2   0 ohm to GND         0 ohm to GND
for net, high in (("FPGA_CFG0", True), ("FPGA_CFG1", False), ("FPGA_CFG2", False)):
    b.two("R", "4.7k", net, "3V3_D", dnp=not high)
    b.two("R", "0", net, "GND", dnp=high)

# FX3 slave SPI lines. The series parts sit near the FX3 (the driver side,
# checklist Table 6.2 note 1). Remove them for the MSPI fallback.
b.two("R", "33", "FX3_SPI_SCK", "FPGA_CCLK")
b.two("R", "0", "FX3_SPI_MOSI", "FPGA_MOSI")
b.two("R", "0", "FPGA_MISO", "FX3_SPI_MISO")

# MSPI fallback flash (not populated). VCC = VCCIO8 (checklist 7.1).
b.ic("Memory_Flash:W25Q128JVS", "W25Q128JVSIQ",
     {"1": "FPGA_CSSPIN", "2": "FPGA_MISO", "3": "FPGA_IO2", "4": "GND",
      "5": "FPGA_MOSI", "6": "FPGA_CCLK", "7": "FPGA_IO3", "8": "3V3_D"},
     fp="Package_SO:SOIC-8_5.3x5.3mm_P1.27mm", dnp=True, sim=False,
     fields={"LCSC": "C97521", "MPN": "W25Q128JVSIQ"})
b.two("C", "100nF", "3V3_D", "GND", dnp=True)
b.two("R", "10k", "FPGA_IO2", "3V3_D", dnp=True)      # quad mode: TN-02039 Table 4.5 note 5
b.two("R", "10k", "FPGA_IO3", "3V3_D", dnp=True)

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

# ------------------------------------------------------------------ spare IO
# J903: 1 3V3_D, 2-9 SPARE_IO0-7, 10 GND.
spare = {"1": "3V3_D", "10": "GND"}
spare.update({str(i + 2): f"SPARE_IO{i}" for i in range(8)})
b.ic("Connector_Generic:Conn_01x10", "SPARE_IO", spare, prefix="J",
     fp=FP_HDR.format(n=10), sim=False)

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

write(s)
print("09_fpga:", len(b.parts), "parts,", len(BALLS), "IO balls with a net")
