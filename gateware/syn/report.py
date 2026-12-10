#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Summarise a nextpnr-ecp5 log: utilisation, Fmax per clock (last report,
after routing) and the cells of each critical path.
    gateware/syn/report.py build/nextpnr.log"""
import re
import sys

log = open(sys.argv[1]).read().split("\n")
util = {}
for i, l in enumerate(log):
    if "Device utilisation" in l:
        util = {}
        for m in log[i + 1:i + 40]:
            r = re.search(r"(\w+):\s+(\d+)/\s*(\d+)\s+(\d+)%", m)
            if r:
                util[r.group(1)] = (int(r.group(2)), int(r.group(3)), int(r.group(4)))
fmax = {}
for l in log:
    r = re.search(r"Max frequency for clock\s+'([^']+)': ([\d.]+) MHz \((PASS|FAIL) at ([\d.]+) MHz\)", l)
    if r:
        name = r.group(1).replace("$glbnet$", "").replace("$TRELLIS_IO_IN", "")
        fmax[name] = (float(r.group(2)), r.group(3), float(r.group(4)))
print("| Resource | Used | Available | % |")
print("|---|---|---|---|")
for k in ("TRELLIS_COMB", "TRELLIS_FF", "TRELLIS_RAMW", "DP16KD", "MULT18X18D", "EHXPLLL",
          "IOLOGIC", "SIOLOGIC", "TRELLIS_IO", "DCCA", "OSCG", "USRMCLK"):
    if k in util:
        u = util[k]
        print(f"| {k} | {u[0]} | {u[1]} | {u[2]} |")
print()
print("| Clock | Fmax (MHz) | Target (MHz) | Result |")
print("|---|---|---|---|")
for k, v in fmax.items():
    print(f"| {k} | {v[0]:.1f} | {v[2]:.0f} | {v[1]} |")
# critical paths (last report)
starts = [i for i, l in enumerate(log) if "Critical path report for clock" in l]
seen = set()
for i in reversed(starts):
    clk = re.search(r"clock '([^']+)'", log[i]).group(1)
    if clk in seen:
        continue
    seen.add(clk)
    cells = []
    for l in log[i + 1:i + 400]:
        if "Critical path report" in l or l.strip() == "Info:":
            if cells:
                break
        r = re.search(r"(Source|Sink) (\S+)", l)
        if r:
            c = re.sub(r"(_TRELLIS|_LUT4|_CCU2C|\$CCU2|_PFUMX|_DPR|_MULT|_L6MUX).*", "", r.group(2))
            c = c.rsplit(".", 1)[0] if c.count(".") > 1 else c
            if not cells or cells[-1] != c:
                cells.append(c)
    print(f"\ncritical path {clk.replace('$glbnet$', '')}: " + " -> ".join(cells[:12]))
