# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Main board: project name, sheet list and the common setup for generators."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "common"))
import schlib  # noqa: E402

PROJECT = "xqsdr_main"
SHEETS = [
    ("01_power",  "Power",            "USB-C VBUS, DC input, TPS2121, TPS63070, bucks, LDOs"),
    ("02_clock",  "Clock",            "SiT9365 160 MHz, LMK00105, TCXO, MAX-M10S"),
    ("03_hf_rx",  "HF receive",       "Protection, BPF bank, PE4312, PHA-13LN+, anti-alias LPF"),
    ("04_adc",    "ADC",              "AD9251, input transformers, channel B relay"),
    ("05_dac",    "DAC",              "AD9744, reconstruction LPF, HF TX out, IF TX split"),
    ("06_wb_rx",  "Wideband receive", "Bias-tee, LNAs, sub-band filters, LTC5510, IF chain"),
    ("07_wb_tx",  "Wideband transmit","LTC5510, sub-band filters, PHA-1+"),
    ("08_lo",     "Local oscillators","2x MAX2871"),
    ("09_fpga",   "FPGA",             "ECP5 LFE5U-25F banks, configuration, JTAG, LEDs"),
    ("10_usb",    "USB 3",            "FX3, HD3SS3220, USB-C, boot flash"),
    ("11_pa_if",  "PA interface",     "RJ45, RS-485, PTT, interlock, coupler input"),
]


def setup():
    schlib.configure(PROJECT, HERE)
    lib = os.path.normpath(os.path.join(HERE, "..", "lib"))
    if lib not in schlib.LIBDIRS:
        schlib.LIBDIRS.append(lib)


def sheet(name):
    """Return (Sheet, Board) for a sheet name of SHEETS."""
    import json
    from blocks import Board
    setup()
    uu = json.load(open(os.path.join(HERE, "sheet_uuids.json")))
    title = [t for n, t, d in SHEETS if n == name][0]
    desc = [d for n, t, d in SHEETS if n == name][0]
    s = schlib.Sheet(name, title, uu[name], desc, paper="A2", project=PROJECT)
    b = Board(s, int(name[:2]))
    # R, C, L and FB without an LCSC code get one from common/passives.py
    # (value, package, dielectric, voltage of the nets; JLC basic first).
    b.auto_parts = True
    return s, b


def write(s):
    s.write(os.path.join(HERE, f"{s.name}.kicad_sch"))
