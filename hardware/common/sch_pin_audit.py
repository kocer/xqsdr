#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Compare the NAME of each symbol pin with the NET that it connects to.

    python3 sch_pin_audit.py BOARD.kicad_pcb [BOARD2.kicad_pcb ...]
        [--sch-dir DIR] [--libdir DIR ...] [--supply-prefix P ...]

    --sch-dir        directory of the .kicad_sch files (default: the
                     directory of each .kicad_pcb file)
    --libdir         more symbol library directories (before the
                     defaults of schlib.LIBDIRS)
    --supply-prefix  more net name prefixes that are supply nets

A pad-without-net check finds a pin that connects to nothing. No tool
finds a pin that connects to the WRONG net: the pad has a net, the
netlist is consistent, ERC and DRC pass. Examples: a footprint with the
wrong pitch connects each pin to the net of its neighbour; a crystal
pin goes to the body pad of the footprint.

Method: read the pin NAME from the symbol library and the NET of that
pin number from the board. Then check these name patterns:

  1  GROUND-named pin on a ground net     GND/VSS/AGND/EP/PAD/EPAD
  2  SUPPLY-named pin on a supply net     VDD/VCC/AVDD/VBAT/VIN/VEE
     (2a: a supply pin on GROUND is the most dangerous case)
  3  NC-named pin connected               the datasheet says "do not connect"
  4  DECOUPLING CAPACITOR                 each supply rail of each IC has
     at least one decoupling capacitor within 15 mm
  5  EXPOSED PAD on ground (covered by 1)

CAUTION: this tool is not exact. Pin names differ between vendors
(VDD_1, VDDIO, VCCA ...) and there are valid exceptions (for example a
current-sense input on a supply rail). Examine each reported line. The
tool writes why it reports a line.

Exit code: 1 if there is a finding, else 0.
"""
import argparse
import collections
import os
import re
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))

# Net names that are ground.
GROUND_NET = re.compile(r"^(GND|AGND|DGND|PGND|VSS|GND[_A-Z0-9]*|.*_GND)$")
# Net name prefixes that are supply. KiCad power symbols are like "+3V3".
SUPPLY_NET_PREFIXES = [r"\+[\d]", "VIN", "VCC", "VDD", "VBUS", "VBAT"]

# Pin names that must be ground.
GROUND_PIN = re.compile(
    r"^(GND|GND\d|AGND|DGND|PGND|VSS|VSSA|VSSD|AVSS|DVSS|"
    r"EP|PAD|EPAD|GND_PAD|THERMAL|~)$", re.I)
# Pin names that must be supply.
SUPPLY_PIN = re.compile(
    r"^(VDD|VCC|AVDD|DVDD|VDDA|VDDD|VDDIO|VCCIO|VCCA|VCCD|AVCC|DVCC|"
    r"VBAT|VEE|VS|V\+|VIN|VDD[_A-Z0-9]*|VCC[_A-Z0-9]*|AVDD[_A-Z0-9]*|"
    r"DVDD[_A-Z0-9]*)$", re.I)
NC_PIN = re.compile(r"^(NC|N\.C\.|DNC|NC\d+)$", re.I)

# Upper limit of a decoupling capacitor value, in uF.
DECOUPLING_MAX_UF = 10.0
NEAR_MM = 15.0


def uf(s):
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*([pnuµm]?)F", s or "")
    if not m:
        return None
    return float(m.group(1)) * {"p": 1e-6, "n": 1e-3, "u": 1.0,
                                "µ": 1.0, "m": 1e3, "": 1.0}[m.group(2)]


def sch_lib_ids(sch_dir):
    """{reference: lib_id} from the schematic files."""
    out = {}
    for fname in sorted(os.listdir(sch_dir)):
        if not fname.endswith(".kicad_sch"):
            continue
        s = open(os.path.join(sch_dir, fname), encoding="utf-8").read()
        for m in re.finditer(
                r'\(symbol\s+\(lib_id "([^"]+)"\).*?'
                r'\(property "Reference" "([^"]+)"', s, re.S):
            out.setdefault(m.group(2), m.group(1))
    return out


def pin_names(lib_id, _c={}):
    """{pin_no: name} from the library.

    Use schlib.pins(), not a local regex. schlib.pins() follows the
    extends chain. A local regex does not find the pins of a derived
    symbol, and the part is then not checked.
    """
    if lib_id in _c:
        return _c[lib_id]
    import schlib
    try:
        out = {num: v[3] for num, v in schlib.pins(lib_id).items()}
    except Exception:
        out = {}
    _c[lib_id] = out
    return out


def check_board(pcb_path, sch_dir, supply_net):
    b = pcbnew.LoadBoard(pcb_path)
    lib_ids = sch_lib_ids(sch_dir)

    # Capacitors: (net, position). Used for the decoupling check.
    caps = []
    for f in b.GetFootprints():
        if not f.GetReference().startswith("C"):
            continue
        k = uf(f.GetValue())
        if k is None or k > DECOUPLING_MAX_UF:
            continue
        nets = {p.GetNetname() for p in f.Pads() if p.GetNetname()}
        if not any(GROUND_NET.match(n) for n in nets):
            continue                       # no ground pin: not decoupling
        p = f.GetPosition()
        for n in nets:
            if not GROUND_NET.match(n):
                caps.append((n, p.x / 1e6, p.y / 1e6, f.GetReference()))

    # Identify a supply rail by its structure, not only by its name.
    # The name pattern does not find rails that the board makes itself
    # (for example the output of an internal regulator of an IC).
    # Rule: a net with two or more decoupling capacitors to GND is a
    # supply rail.
    cap_count = collections.Counter(n for (n, _x, _y, _r) in caps)

    def is_supply(n):
        return bool(supply_net.match(n)) or cap_count[n] >= 2

    findings = collections.defaultdict(list)
    no_library = []

    for f in sorted(b.GetFootprints(), key=lambda x: x.GetReference()):
        ref = f.GetReference()
        if not re.match(r"^U\d", ref):
            continue                       # ICs only
        lid = lib_ids.get(ref)
        if not lid:
            continue
        pb = pin_names(lid)
        if not pb:
            no_library.append("%s (%s)" % (ref, lid))
            continue
        pad_net = {}
        for p in f.Pads():
            n = p.GetNumber()
            if n:
                pad_net.setdefault(n, p.GetNetname())

        supplies = set()
        for num, pad in sorted(pb.items()):
            net = pad_net.get(num)
            if net is None:
                continue                   # a pad-without-net check finds this
            # KiCad gives the name "unconnected-(U4-NC-Pad4)" to a pad
            # with no connection. It is not a net.
            connected = not net.startswith("unconnected-")
            pad_t = pad.strip()

            if GROUND_PIN.match(pad_t) and connected and not GROUND_NET.match(net):
                findings["1 ground-named pin NOT ON GROUND"].append(
                    "%-6s %-16s pin %-4s name %-10s -> %s"
                    % (ref, f.GetValue()[:16], num, pad_t, net))

            if SUPPLY_PIN.match(pad_t) and connected:
                if GROUND_NET.match(net):
                    findings["2a SUPPLY PIN ON GROUND (dangerous)"].append(
                        "%-6s %-16s pin %-4s name %-10s -> %s"
                        % (ref, f.GetValue()[:16], num, pad_t, net))
                elif not is_supply(net):
                    findings["2b supply-named pin not on a supply net"].append(
                        "%-6s %-16s pin %-4s name %-10s -> %s"
                        % (ref, f.GetValue()[:16], num, pad_t, net))
                else:
                    supplies.add(net)

            if NC_PIN.match(pad_t) and connected and not GROUND_NET.match(net):
                findings["3 NC-named pin connected to a net"].append(
                    "%-6s %-16s pin %-4s name %-10s -> %s"
                    % (ref, f.GetValue()[:16], num, pad_t, net))

        # 4) decoupling capacitor
        p = f.GetPosition()
        fx, fy = p.x / 1e6, p.y / 1e6
        for rail in sorted(supplies):
            n = sum(1 for (a, cx, cy, _r) in caps
                    if a == rail and abs(cx - fx) < NEAR_MM
                    and abs(cy - fy) < NEAR_MM)
            if n == 0:
                findings["4 no NEAR decoupling capacitor on supply rail"].append(
                    "%-6s %-16s rail %-10s (none within %.0f mm)"
                    % (ref, f.GetValue()[:16], rail, NEAR_MM))

    name = os.path.basename(pcb_path)
    print("=" * 74)
    print("BOARD %s" % name)
    if no_library:
        print("   (symbol not found in library: %s)"
              % ", ".join(no_library[:8]))
    t = 0
    for k in sorted(findings):
        print("\n%s  - %d" % (k, len(findings[k])))
        for line in findings[k]:
            print("   " + line)
        t += len(findings[k])
    if not t:
        print("   no findings")
    print("\n=> BOARD %s: %d findings" % (name, t))
    return t


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Compare symbol pin names with their nets.")
    ap.add_argument("pcb", nargs="+", help=".kicad_pcb file(s)")
    ap.add_argument("--sch-dir", help="schematic directory "
                    "(default: directory of each .kicad_pcb)")
    ap.add_argument("--libdir", action="append", default=[],
                    help="more symbol library directories")
    ap.add_argument("--supply-prefix", action="append", default=[],
                    help="more supply net name prefixes")
    a = ap.parse_args(argv)

    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import schlib
    schlib.LIBDIRS[:0] = a.libdir
    supply_net = re.compile("^(" + "|".join(
        SUPPLY_NET_PREFIXES + [re.escape(p) for p in a.supply_prefix]) + ")")

    total = sum(check_board(p, a.sch_dir or os.path.dirname(os.path.abspath(p)),
                            supply_net) for p in a.pcb)
    print("\nTOTAL %d findings" % total)
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
