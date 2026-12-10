#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Symbol pin numbers against footprint pad numbers, for each placed part.

ERC checks the schematic only. If a symbol pin number has no pad with
the same number in the footprint, the schematic is connected but the
copper is not: the pad gets no net and the PCB has no track to it. The
G6K-2F-Y relay symbol had pins 1..8 on a footprint with pads A1, A2,
11 ... 24: eleven relays had no connection, and ERC showed no error.

For each part of the board (kicad-cli netlist export) this script reads
the symbol pin numbers (all units) and the pad numbers of the footprint
(KiCad stock library or a library in the project fp-lib-table). It
fails when:
  - the part has no footprint or the footprint file is not found,
  - a symbol pin number has no pad,
  - a copper pad has no symbol pin and is not in ALLOW (below).
Pads without a number and non-plated holes are mechanical: not checked.

Usage: fp_pin_check.py BOARD.kicad_sch [BOARD2.kicad_sch ...] [-v]
Exit status 1 on a failure.
"""
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

STOCK = "/usr/share/kicad/footprints"

# Pads that are on the footprint but have no symbol pin, on purpose.
# (symbol lib:part regex, footprint regex, pad number regex) -> reason.
# Keep it short. Each entry must say why the pad needs no net.
ALLOW = {
    (r"^Analog_DAC:AD9744$", r"^Package_SO:TSSOP-28_", r"^(19|23)$"):
        "AD9744 TSSOP-28: pin 19 NC and pin 23 RESERVED stay open "
        "(data sheet Rev. C Table 6); the stock symbol has no pin for them",
}


def fp_tables(proj_dir):
    """Library name -> directory, from the project fp-lib-table, then stock."""
    libs = {}
    t = os.path.join(proj_dir, "fp-lib-table")
    if os.path.exists(t):
        for name, uri in re.findall(r'\(name "([^"]+)"\)\s*\(type "[^"]+"\)\s*\(uri "([^"]+)"\)',
                                    open(t, encoding="utf-8").read()):
            libs[name] = os.path.normpath(uri.replace("${KIPRJMOD}", proj_dir))
    return libs


def fp_pads(fp, libs, cache):
    """Set of copper pad numbers of footprint 'lib:name', or None if not found."""
    if fp in cache:
        return cache[fp]
    lib, _, name = fp.partition(":")
    d = libs.get(lib, os.path.join(STOCK, lib + ".pretty"))
    p = os.path.join(d, name + ".kicad_mod")
    if not os.path.exists(p):
        cache[fp] = None
        return None
    pads = set()
    for num, kind in re.findall(r'\(pad\s+"([^"]*)"\s+(\w+)', open(p, encoding="utf-8").read()):
        if num and kind != "np_thru_hole":
            pads.add(num)
    cache[fp] = pads
    return pads


def allowed(part, fp, pad):
    for (sre, fre, pre), why in ALLOW.items():
        if re.search(sre, part) and re.search(fre, fp) and re.search(pre, pad):
            return why
    return None


def check(sch, verbose=False):
    sch = os.path.abspath(sch)
    proj_dir = os.path.dirname(sch)
    libs = fp_tables(proj_dir)
    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as f:
        xml = f.name
    try:
        r = subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml",
                            sch, "-o", xml], capture_output=True, text=True, timeout=180)
        if r.returncode != 0 or not os.path.getsize(xml):
            print(f"FAIL  netlist export: {(r.stderr or r.stdout).strip()[:300]}")
            return 1
        root = ET.parse(xml).getroot()
    finally:
        os.remove(xml)
    cache, fails, nparts, used_allow = {}, 0, 0, {}
    for c in root.find("components"):
        ref = c.get("ref")
        if ref.startswith("#"):
            continue
        props = {p.get("name"): p.get("value") for p in c.findall("property")}
        if "exclude_from_board" in props:
            continue
        nparts += 1
        fp = (c.findtext("footprint") or "").strip()
        pins = {p.get("num") for p in c.iter("pin")}
        ls = c.find("libsource")
        part = f"{ls.get('lib')}:{ls.get('part')}" if ls is not None else ""
        if not fp:
            print(f"FAIL  {ref:8s} no footprint")
            fails += 1
            continue
        pads = fp_pads(fp, libs, cache)
        if pads is None:
            print(f"FAIL  {ref:8s} footprint not found: {fp}")
            fails += 1
            continue
        no_pad = sorted(pins - pads, key=lambda v: (len(v), v))
        extra = sorted(pads - pins, key=lambda v: (len(v), v))
        bad_extra = []
        for p in extra:
            why = allowed(part, fp, p)
            if why:
                used_allow[why] = used_allow.get(why, 0) + 1
            else:
                bad_extra.append(p)
        if no_pad:
            print(f"FAIL  {ref:8s} {fp}: symbol pins without pad {no_pad} "
                  f"(pads {sorted(pads, key=lambda v: (len(v), v))[:12]})")
            fails += 1
        if bad_extra:
            print(f"FAIL  {ref:8s} {fp}: pads without symbol pin {bad_extra}")
            fails += 1
        if verbose and not no_pad and not bad_extra:
            print(f"OK    {ref:8s} {fp}")
    for why, n in sorted(used_allow.items()):
        print(f"ALLOW {n:4d} pad(s): {why}")
    print(f"{os.path.basename(sch)}: {nparts} parts, {len(cache)} footprints, "
          f"{fails} failure(s)")
    return fails


def main(argv):
    verbose = "-v" in argv
    schs = [a for a in argv if a != "-v"]
    if not schs:
        print(__doc__)
        return 2
    total = sum(check(s, verbose) for s in schs)
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
