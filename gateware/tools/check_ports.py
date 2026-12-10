#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Compare the ports of gateware/rtl/xqsdr_core.v with the FPGA nets of
hardware/main/nets/*.json (name and direction). The bank 8 flash pins
(FPGA_MOSI, FPGA_MISO, FPGA_CSSPIN) are expected in addition.
Exit status 1 on a difference."""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXTRA = {"FPGA_MOSI": "inout", "FPGA_MISO": "input", "FPGA_CSSPIN": "output"}
DIRMAP = {"in": "input", "out": "output", "inout": "inout", "od": "inout"}

nets = {}
for f in sorted(glob.glob(os.path.join(ROOT, "hardware/main/nets/*.json"))):
    d = json.load(open(f))
    for it in (d.get("nets", []) if isinstance(d, dict) else d):
        nets[it["net"]] = DIRMAP[it["dir"]]
nets.update(EXTRA)

src = open(os.path.join(ROOT, "gateware/rtl/xqsdr_core.v")).read()
hdr = src[src.index("module xqsdr_core"):src.index(");", src.index("module xqsdr_core"))]
ports = {}
for line in hdr.split("\n"):
    line = line.split("//")[0].strip()
    m = re.match(r"(input|output|inout)\s+wire\s+(.*)", line)
    if m:
        for n in m.group(2).split(","):
            n = n.strip()
            if n:
                ports[n] = m.group(1)
bad = 0
for n, d in sorted(nets.items()):
    if n not in ports:
        print(f"MISSING in core: {n} ({d})"); bad += 1
    elif ports[n] != d:
        print(f"DIRECTION {n}: core {ports[n]}, nets {d}"); bad += 1
for n in sorted(set(ports) - set(nets)):
    print(f"EXTRA in core: {n}"); bad += 1
print(f"{len(ports)} core ports, {len(nets)} nets: {'PASS' if not bad else 'FAIL'}")
sys.exit(1 if bad else 0)
