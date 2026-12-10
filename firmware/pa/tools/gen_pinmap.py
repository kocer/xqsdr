#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Make src/pinmap.h from the PA board netlist (hardware/pa).

The schematic is the source of the pin map. This script exports the
netlist with kicad-cli (or reads a netlist file given with --netlist),
and finds:
  - the MCU part and package (must be STM32G031F8P6, TSSOP-20),
  - for each MCU pin: the net and the GPIO ports bonded to the pin
    (KiCad pin function, for example "PB3/PB4/PB5/PB6"),
  - the TCA9534 port bit of each expander net and the I2C addresses
    of the TCA9534 and the TMP102 (address pins),
  - the 74HC237 address bit of each band net and the band filter of each
    decoder output (74HC237 Yn -> TPL7407LA INn -> OUTn -> coil net).

For each MCU net the firmware needs one function (FUNC below). The
script selects the bonded port that has this function (AF table below,
STM32G031x4/x6/x8 data sheet DS12992 Rev 4, Tables 14 and 15). It stops
when no port or more than one port fits, and PREFER does not decide.
The other ports on the same pin are listed: the firmware keeps them in
their reset state (analog mode).

  ./gen_pinmap.py                 write ../src/pinmap.h
  ./gen_pinmap.py --check         compare, exit 1 when the file is old
  ./gen_pinmap.py --netlist F     use an exported netlist (kicadxml)
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
SCH = os.path.normpath(os.path.join(HERE, "..", "..", "..", "hardware", "pa", "xqsdr_pa.kicad_sch"))
OUT = os.path.normpath(os.path.join(HERE, "..", "src", "pinmap.h"))

MCU_VALUE = "STM32G031F8P6"
MCU_FP = "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm"

# Function that the firmware needs on each MCU net.
FUNC = {
    "PA_ISNS_1": "ADC", "PA_ISNS_2": "ADC", "PA_FWD_DET": "ADC", "PA_REFL_DET": "ADC",
    "PA_VIN_MON": "ADC", "PA_NTC_HS": "ADC",
    "PA_RS485_TX": "USART2_TX", "PA_RS485_RX": "USART2_RX", "PA_RS485_DE": "USART2_DE",
    "PA_SCL": "I2C2_SCL", "PA_SDA": "I2C2_SDA",
    "PA_BIAS_PWM": "TIM3_CH1", "PA_FAN_PWM": "TIM16_CH1",
    "PA_MCU_EN": "GPIO_OUT", "PA_IO_INT_N": "GPIO_IN",
    "PA_SWDIO": "SWDIO", "PA_SWCLK": "SWCLK", "PA_NRST": "NRST",
}
# Tie-break when more than one bonded port has the function. Source:
# hardware/pa/gen_07_mcu.py docstring (the schematic does not say it).
PREFER = {"PA_NTC_HS": "PB0"}
# Power pins: no function.
POWER = {"PA_3V3", "GND"}

# Port -> {function: AF number (None = analog / not an AF)}. Only the
# functions this firmware can use. DS12992 Rev 4 Tables 12, 14, 15.
ADC_CH = {"PA0": 0, "PA1": 1, "PA2": 2, "PA3": 3, "PA4": 4, "PA5": 5, "PA6": 6,
          "PA7": 7, "PB0": 8, "PB1": 9, "PB2": 10}
AF = {
    "PA1": {"USART2_DE": 1},
    "PA2": {"USART2_TX": 1},
    "PA3": {"USART2_RX": 1},
    "PA6": {"TIM3_CH1": 1, "TIM16_CH1": 5},
    "PA9": {"I2C1_SCL": 6},
    "PA10": {"I2C1_SDA": 6},
    "PA11": {"I2C2_SCL": 6},
    "PA12": {"I2C2_SDA": 6},
    "PA13": {"SWDIO": 0},
    "PA14": {"SWCLK": 0, "USART2_TX": 1},
    "PA15": {"USART2_RX": 1},
    "PB4": {"TIM3_CH1": 1},
    "PB5": {"TIM3_CH2": 1},
    "PB6": {"I2C1_SCL": 6},
    "PB7": {"I2C1_SDA": 6},
    "PB8": {"TIM16_CH1": 2, "I2C1_SCL": 6},
    "PB9": {"I2C1_SDA": 6},
    "PF2": {"NRST": None},
}
# PC13-PC15: 3 mA sink, no source (DS12992 Table 12 note 1): input only.
NO_OUTPUT = {"PC13", "PC14", "PC15"}
# Pins 16/17: PA11/PA12 by default, PA9/PA10 only with SYSCFG_CFGR1
# PA11_RMP/PA12_RMP (DS12992 Table 12 note 4). The firmware uses the
# default mapping, so a remapped port is not accepted.
REMAP_ONLY = {"PA9", "PA10"}

TCA_VALUE = "TCA9534PWR"
TMP_VALUE = "TMP102AIDRLR"
DEC_VALUE = "74HC237D"
DRV_VALUE = "TPL7407LAPWR"
# Coil net suffix -> band name (hardware/pa/gen_05_lpf.py TAG).
BAND_TAG = {"160": "160m", "80": "80m", "6040": "60-40m", "3020": "30-20m",
            "1715": "17-15m", "1210": "12-10m", "6": "6m"}


def die(msg):
    sys.exit(f"gen_pinmap: {msg}")


def export_netlist(dst):
    if not os.path.exists(SCH):
        die(f"schematic not found: {SCH}")
    r = subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml",
                        "-o", dst, SCH], capture_output=True, text=True, timeout=120)
    if r.returncode != 0 or not os.path.exists(dst):
        die(f"kicad-cli failed: {r.stderr.strip()}")


def load(path):
    root = ET.parse(path).getroot()
    comps = {c.get("ref"): c for c in root.iter("comp")}
    pins = {}          # ref -> {pin number: (pin function, net)}
    for net in root.iter("net"):
        for nd in net.iter("node"):
            fn = re.sub(r"_\d+$", "", nd.get("pinfunction") or "")
            pins.setdefault(nd.get("ref"), {})[nd.get("pin")] = (fn, net.get("name"))
    return comps, pins


def one(comps, value):
    refs = [r for r, c in comps.items() if (c.findtext("value") or "") == value]
    if len(refs) != 1:
        die(f"expected one {value}, found {refs}")
    return refs[0]


def by_func(pinlist):
    return {fn: net for fn, net in pinlist.values()}


def mcu_map(comps, pins):
    ref = one(comps, MCU_VALUE)
    fp = comps[ref].findtext("footprint")
    if fp != MCU_FP:
        die(f"{ref} footprint {fp}, expected {MCU_FP}")
    rows = []
    seen = set()
    for num, (fn, net) in sorted(pins[ref].items(), key=lambda x: int(x[0])):
        ports = [p for p in fn.split("/") if re.fullmatch(r"P[A-F]\d+", p)]
        if net in POWER:
            continue
        if net not in FUNC:
            die(f"{ref} pin {num} net {net}: no firmware function (add it to FUNC)")
        want = FUNC[net]
        ok = []
        for p in ports:
            if want == "ADC":
                if p in ADC_CH:
                    ok.append(p)
            elif want == "GPIO_OUT":
                if p not in NO_OUTPUT:
                    ok.append(p)
            elif want == "GPIO_IN":
                ok.append(p)
            elif want in AF.get(p, {}):
                ok.append(p)
        ok = [p for p in ok if p not in REMAP_ONLY]
        if len(ok) > 1 and net in PREFER:
            if PREFER[net] not in ok:
                die(f"{net}: preferred port {PREFER[net]} not in {ok}")
            ok = [PREFER[net]]
        if len(ok) != 1:
            die(f"{ref} pin {num} net {net} ({fn}): {want} on {ok or 'no port'}")
        port = ok[0]
        seen.add(net)
        rows.append({"pin": int(num), "net": net, "func": want, "port": port,
                     "others": [p for p in ports if p != port],
                     "af": AF.get(port, {}).get(want),
                     "adc": ADC_CH.get(port) if want == "ADC" else None})
    missing = set(FUNC) - seen
    if missing:
        die(f"nets not on the MCU: {sorted(missing)}")
    return ref, rows


def tca_map(comps, pins):
    ref = one(comps, TCA_VALUE)
    f = by_func(pins[ref])
    addr = 0x20
    for i in range(3):
        n = f[f"A{i}"]
        if n == "PA_3V3":
            addr |= 1 << i
        elif n != "GND":
            die(f"TCA9534 A{i} on {n}")
    bits = {}
    for i in range(8):
        bits[f[f"P{i}"]] = i
    if f.get("~{INT}") != "PA_IO_INT_N":
        die("TCA9534 INT is not on PA_IO_INT_N")
    return addr, bits


def tmp_addr(comps, pins):
    ref = one(comps, TMP_VALUE)
    f = by_func(pins[ref])
    a = {"GND": 0x48, "PA_3V3": 0x49, "PA_SDA": 0x4A, "PA_SCL": 0x4B}.get(f["ADD0"])
    if a is None:
        die(f"TMP102 ADD0 on {f['ADD0']}")
    return a


def band_map(comps, pins):
    dec = one(comps, DEC_VALUE)
    f = by_func(pins[dec])
    if f.get("~{LE}") != "PA_TX_EN":
        die("74HC237 /LE is not PA_TX_EN (band latch during transmit)")
    addr_bits = {f["A0"]: 0, f["A1"]: 1, f["A2"]: 2}
    y = {i: f[f"Y{i}"] for i in range(8)}
    drv = [r for r, c in comps.items() if (c.findtext("value") or "") == DRV_VALUE]
    bands = {}
    for r in drv:
        g = by_func(pins[r])
        for k in range(1, 8):
            inp, out = g.get(f"IN{k}"), g.get(f"OUT{k}")
            for code, yn in y.items():
                if inp == yn and out and out.startswith("PA_LPF_COIL_"):
                    tag = out[len("PA_LPF_COIL_"):]
                    if tag not in BAND_TAG:
                        die(f"unknown coil net {out}")
                    bands[code] = BAND_TAG[tag]
    if 0 in bands:
        die("band code 0 drives a filter relay (code 0 must be 'no filter')")
    if sorted(bands) != list(range(1, 8)):
        die(f"band codes {sorted(bands)}: expected 1..7")
    return addr_bits, bands


def render(src, mcu_ref, rows, tca_addr, tca_bits, tmp, addr_bits, bands):
    o = []
    w = o.append
    w("/* SPDX-FileCopyrightText: 2026 kocer")
    w(" * SPDX-License-Identifier: GPL-3.0-only")
    w(" *")
    w(" * GENERATED by tools/gen_pinmap.py from the PA board netlist")
    w(f" * ({src}). Do not edit. Run 'make pinmap' after a schematic change.")
    w(" */")
    w("#ifndef PINMAP_H")
    w("#define PINMAP_H")
    w("")
    w(f"/* MCU {mcu_ref}: {MCU_VALUE}, {MCU_FP} */")
    w("")
    w("/* Port letter: 0 = A, 1 = B, 2 = C, 5 = F. */")
    for r in rows:
        name = r["net"]
        p = r["port"]
        port_idx = "ABCDEF".index(p[1])
        w(f"/* pin {r['pin']:2d}  {name:<12s} {r['func']:<10s} on {p}"
          + (f"; bonded, keep in reset state: {', '.join(r['others'])}" if r["others"] else "")
          + " */")
        w(f"#define PIN_{name}_PORT {port_idx}")
        w(f"#define PIN_{name}_BIT  {int(p[2:])}")
        if r["af"] is not None:
            w(f"#define PIN_{name}_AF   {r['af']}")
        if r["adc"] is not None:
            w(f"#define PIN_{name}_ADC  {r['adc']}")
    w("")
    others = sorted({o for r in rows for o in r["others"]})
    w("/* Bonded ports that the firmware must keep in analog mode (reset state). */")
    w(f"#define PINMAP_BONDED_UNUSED \"{' '.join(others)}\"")
    w("")
    w("/* ADC scan order: the ADC (CHSELRMOD = 0) converts the selected channels")
    w(" * in ascending order. VREFINT is ADC_IN13, the temperature sensor ADC_IN12")
    w(" * (RM0444, ADC internal input channels). */")
    adc = sorted([(r["adc"], r["net"]) for r in rows if r["adc"] is not None]
                 + [(12, "TSENSE"), (13, "VREFINT")])
    for i, (ch, name) in enumerate(adc):
        w(f"#define ADC_IDX_{name} {i}   /* ADC_IN{ch} */")
    w(f"#define ADC_NCH {len(adc)}")
    mask = 0
    for ch, _ in adc:
        mask |= 1 << ch
    w(f"#define ADC_CHSELR_MASK 0x{mask:05X}u")
    w("")
    w(f"/* I2C2: TCA9534 at 0x{tca_addr:02X}, TMP102 at 0x{tmp:02X} (7-bit addresses). */")
    w(f"#define I2C_ADDR_TCA9534 0x{tca_addr:02X}")
    w(f"#define I2C_ADDR_TMP102  0x{tmp:02X}")
    w("")
    w("/* TCA9534 port bits */")
    for net, bit in sorted(tca_bits.items(), key=lambda x: x[1]):
        w(f"#define TCA_BIT_{net[3:]} {bit}")
    for net in ("PA_BAND_A", "PA_BAND_B", "PA_BAND_C", "PA_PTT_ACT", "PA_INTLK_OK",
                "PA_FAULT", "PA_BIAS_EN", "PA_TX_EN"):
        if net not in tca_bits:
            die(f"TCA9534 has no {net}")
    out_mask = sum(1 << tca_bits[n] for n in ("PA_BAND_A", "PA_BAND_B", "PA_BAND_C"))
    w(f"#define TCA_OUTPUT_MASK 0x{out_mask:02X}u   /* band bits are outputs */")
    w("")
    w("/* 74HC237 address bit of each band net (band code bit). */")
    for net in ("PA_BAND_A", "PA_BAND_B", "PA_BAND_C"):
        if net not in addr_bits:
            die(f"{net} is not on a 74HC237 address input")
        w(f"#define BANDCODE_BIT_{net[3:]} {addr_bits[net]}")
    w("")
    w("/* Band code -> filter (74HC237 Yn -> TPL7407LA -> relay coils). Code 0 = no")
    w(" * filter (bias held off by hardware). */")
    w("#define BAND_NAMES { \"none\", " + ", ".join(f"\"{bands[i]}\"" for i in range(1, 8)) + " }")
    w("")
    w("#endif")
    return "\n".join(o) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--netlist", help="kicadxml netlist (default: export with kicad-cli)")
    ap.add_argument("--check", action="store_true", help="exit 1 when pinmap.h is not up to date")
    ap.add_argument("-o", "--output", default=OUT)
    a = ap.parse_args()
    if a.netlist:
        path = a.netlist
        comps, pins = load(path)
    else:
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "pa.xml")
            export_netlist(path)
            comps, pins = load(path)
    mcu_ref, rows = mcu_map(comps, pins)
    tca_addr, tca_bits = tca_map(comps, pins)
    tmp = tmp_addr(comps, pins)
    addr_bits, bands = band_map(comps, pins)
    text = render("hardware/pa/xqsdr_pa.kicad_sch", mcu_ref, rows, tca_addr, tca_bits, tmp,
                  addr_bits, bands)
    if a.check:
        old = open(a.output).read() if os.path.exists(a.output) else ""
        if old != text:
            print(f"{a.output} is not up to date: run tools/gen_pinmap.py")
            sys.exit(1)
        print("pinmap.h up to date")
        return
    with open(a.output, "w") as f:
        f.write(text)
    print(f"wrote {a.output}")


if __name__ == "__main__":
    main()
