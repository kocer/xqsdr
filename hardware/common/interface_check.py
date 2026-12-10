#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Check the interface between boards, pin by pin.

    python3 interface_check.py A.kicad_sch:J1 B.kicad_sch:J2 \\
        [C.kicad_sch:J3 D.kicad_sch:J4 ...] [--ignore NET ...]

Each two arguments are one pair: the board-to-board connector on board
A and its mating connector on board B. For each pin number, the net on
A must have the same name as the net on B.

Each board is a separate KiCad project, and KiCad does not compare
them. A name difference (ATT1_DATA on one board, ATT_DATA on the other)
or a shifted pin passes ERC on both boards. The signals go to the wrong
place when the cable is connected.

--ignore NET: a pin is not reported if the nets on both sides are in
this set (for example two ground nets with different names). Default:
GND, CHASSIS. Do not put supply rails with different voltages in this
set: a pin with +3V3 on one side and +5V on the other is then not
reported.

Exit code: 1 if there is a difference, else 0.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

DEFAULT_IGNORE = {"GND", "CHASSIS"}


def nets(sch, _c={}):
    """{net_name: [(ref, pin), ...]} from the netlist of one schematic."""
    if sch in _c:
        return _c[sch]
    proj = os.path.splitext(os.path.basename(sch))[0]
    out = os.path.join(tempfile.gettempdir(), f"if_{proj}.net")
    subprocess.run(["kicad-cli", "sch", "export", "netlist", sch,
                    "-o", out, "--format", "kicadsexpr"],
                   capture_output=True, check=True)
    t = open(out, encoding="utf-8").read()
    d = {}
    for m in re.finditer(r'\(net\s*\(code "\d+"\)\s*\(name "([^"]*)"\)(.*?)\n\t\t\)',
                         t, re.S):
        nm, body = m.groups()
        d[nm] = re.findall(r'\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', body)
    _c[sch] = d
    return d


def connector_pins(d, ref):
    """{pin_no: net_name}: the pin map of one connector."""
    out = {}
    for nm, pins in d.items():
        for r, pn in pins:
            if r == ref:
                out[pn] = nm
    return out


def _pin_key(p):
    # Numeric pins in numeric order; other pin names after them.
    return (0, int(p), "") if p.isdigit() else (1, 0, p)


def compare(a, b, ignore):
    """a, b = (schematic, connector_ref). Return the number of errors."""
    (sa, ra), (sb, rb) = a, b
    ka = os.path.splitext(os.path.basename(sa))[0]
    kb = os.path.splitext(os.path.basename(sb))[0]
    pa = connector_pins(nets(sa), ra)
    pb = connector_pins(nets(sb), rb)
    if not pa or not pb:
        print(f"\n=== {ka}.{ra} <-> {kb}.{rb}: connector not found")
        return 1
    diff = [(p, pa.get(p), pb.get(p)) for p in sorted(set(pa) | set(pb), key=_pin_key)
            if pa.get(p) != pb.get(p)
            and not (pa.get(p) in ignore and pb.get(p) in ignore)]
    if diff:
        print(f"\n=== {ka}.{ra} <-> {kb}.{rb}: {len(diff)} PINS DO NOT AGREE")
        for p, x, y in diff:
            print(f"    pin {p:>3}:  {ka}={x}   {kb}={y}")
        return len(diff)
    print(f"\n=== {ka}.{ra} <-> {kb}.{rb}: {len(pa)} pins, all agree")
    return 0


def _side(s):
    sch, sep, ref = s.rpartition(":")
    if not sep or not sch or not ref:
        raise argparse.ArgumentTypeError(f"expected SCHEMATIC:REF, got {s!r}")
    return (sch, ref)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Compare board-to-board connectors pin by pin.")
    ap.add_argument("side", nargs="+", type=_side,
                    help="SCHEMATIC:REF, two per pair")
    ap.add_argument("--ignore", action="append", default=None,
                    help="net names to ignore (default: GND, CHASSIS)")
    a = ap.parse_args(argv)
    if len(a.side) % 2:
        ap.error("give the connectors in pairs")
    ignore = set(a.ignore) if a.ignore else DEFAULT_IGNORE
    total = sum(compare(a.side[i], a.side[i + 1], ignore)
                for i in range(0, len(a.side), 2))
    print("\nRESULT:", "CONSISTENT" if total == 0 else f"{total} DIFFERENCES")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
