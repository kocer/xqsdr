# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""PA board: project name, sheet list and the common setup for generators."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "common"))
import schlib  # noqa: E402

PROJECT = "xqsdr_pa"
SHEETS = [
    ("01_power",  "Power",             "DC input, protection, drain switch, logic supplies"),
    ("02_driver", "Driver",            "3 dB pad, PHA-13HLN+, ADT4-6T+ to the gates"),
    ("03_final",  "Final stage",       "2x PD55015-E parallel class A, feedback, drain chokes, DC block, clamp"),
    ("04_bias",   "Bias servo",        "Current sense, integrator servo, hardware enable gate"),
    ("05_lpf",    "Low-pass filters",  "7 elliptic LPFs with relays, air-core strings, toroid fallback"),
    ("06_tr_cpl", "T/R and coupler",   "T/R relay, return-shunt coupler, detectors, sample output"),
    ("07_mcu",    "MCU and interface", "STM32G031, RS-485, RJ45, temperature, fan"),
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
    # Sheet 05 has more than 99 capacitors: with sheet x 100 the references
    # would run into the next sheet (C5100 = C6xx range collision). Four-digit
    # references (sheet x 1000) keep each sheet in its own range.
    return s, Board(s, int(name[:2]) * 10)


def write(s):
    s.write(os.path.join(HERE, f"{s.name}.kicad_sch"))
