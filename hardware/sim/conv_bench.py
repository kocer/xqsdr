# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Helpers for the converter benches (bench_hf_rx.py, bench_adc_in.py,
bench_dac.py).

- netlist(): the board netlist from sim.netlist("main") without the parts
  that are marked DNP. kicad-cli writes DNP parts into the SPICE netlist
  (for example the 51 ohm pi-pad shunts on RF_CPL_IN, sheet 11). They are
  not on the assembled board, so a bench must not see them.
- set_att(): set the PE4312 attenuation state on its instance line.
- Control-line and rail helpers.
"""
import csv
import io
import math
import os
import re
import subprocess

import sim

RAILS = {"V5P6": 5.6, "5V0_HF": 5.0, "3V3_A": 3.3, "1V8_A": 1.8, "1V8_D": 1.8,
         "3V3_D": 3.3, "3V3_CLK": 3.3, "1V8_CLK": 1.8, "5V0_IF": 5.0, "5V0_LNA": 5.0,
         "5V0_TX": 5.0, "5V0_TXMIX": 5.0}


def dnp_refs():
    sch = os.path.join(sim.HW, "main", "xqsdr_main.kicad_sch")
    out = subprocess.run(["kicad-cli", "sch", "export", "bom", sch, "-o", "/dev/stdout",
                          "--fields", "Reference,${DNP}", "--group-by", "",
                          "--exclude-dnp"], capture_output=True, text=True, timeout=120).stdout
    fitted = set()
    for row in list(csv.reader(io.StringIO(out)))[1:]:
        for ref in row[0].split(","):
            fitted.add(ref.strip())
    out = subprocess.run(["kicad-cli", "sch", "export", "bom", sch, "-o", "/dev/stdout",
                          "--fields", "Reference", "--group-by", ""],
                         capture_output=True, text=True, timeout=120).stdout
    allr = set()
    for row in list(csv.reader(io.StringIO(out)))[1:]:
        for ref in row[0].split(","):
            allr.add(ref.strip())
    return allr - fitted


def netlist():
    text, unmod = sim.netlist("main")
    dnp = dnp_refs()
    keep, removed = [], []
    for line in text.splitlines():
        t = line.split()
        name = t[0] if t else ""
        ref = name[1:] if name[:1] in ("X", "x") else name
        if ref in dnp:
            removed.append(ref)
            keep.append("* DNP: " + line)
        else:
            keep.append(line)
    return "\n".join(keep) + "\n", unmod


def set_att(text, att, ref="XU301"):
    out = []
    for line in text.splitlines():
        if line.startswith(ref + " ") and "PE4312" in line:
            line = re.sub(r"ATT=\S+", f"ATT={att}", line)
        out.append(line)
    return "\n".join(out) + "\n"


def cut(text, net, sheet):
    """Disconnect net from all parts that are not on the given sheet (the
    net keeps its name only on that sheet). A bench can then drive a sheet
    input from an ideal 50 ohm source without the other sheet in parallel."""
    out = []
    for line in text.splitlines():
        t = line.split()
        m = re.match(r"^[Xx]?[A-Za-z]+?(\d+)$", t[0]) if t and t[0][:1] not in "*.+" else None
        if m and int(m.group(1)) // 100 != sheet:
            line = " ".join((net + "_CUT") if tok.upper() == net.upper() else tok for tok in t)
        out.append(line)
    return "\n".join(out) + "\n"


def lines(levels):
    """{net: volts} -> DC sources."""
    return "\n".join(f"Vc_{n} {n} 0 dc {v}" for n, v in levels.items()) + "\n"


def hf_ctrl(band=None, pre=True, v=3.3):
    """band: 1..6 (BPF relay), 7 (LW/MW arm, HFRX_LF_ON; register HF_BPF
    code 7) or None (bypass)."""
    d = {f"HFRX_BPF_K{k}": (v if band == k else 0) for k in range(1, 7)}
    d["HFRX_LF_ON"] = v if band == 7 else 0
    d["HFRX_PRE_ON"] = v if pre else 0
    d["EN_5V0_HF"] = 3.3
    return d


def dbm_from_vpk(vpk, r=50.0):
    return 10 * math.log10(vpk * vpk / (2 * r) / 1e-3)


def sinc_db(f, fs=160e6):
    x = math.pi * f / fs
    return 20 * math.log10(math.sin(x) / x)


def check(res, limits, title=""):
    """sim.check() looks up the result with the lower-case key: make both
    lower case (the bench keys contain "MHz")."""
    r = {(k.lower() if isinstance(k, str) else k): v for k, v in res.items()}
    return sim.check(r, {k.lower(): v for k, v in limits.items()}, title)
