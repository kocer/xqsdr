#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Part census: count the different JLCPCB extended parts of each board.

JLCPCB charges a setup fee for each different extended part in an order.
Basic parts have no fee. This script exports the BOM of each board with
kicad-cli, queries JLCPCB for each LCSC code (query and cache of
bom_check.py) and prints for each board:

  - the number of different extended codes and the setup fee,
  - the extended codes, grouped by part kind (resistor, capacitor by
    dielectric / voltage / package, inductor, IC, connector, ...),
  - the values that occur with more than one code (merge candidates).

Usage:
  part_census.py                     both boards
  part_census.py main/xqsdr_main.kicad_sch ...
  part_census.py --json out.json     also write the census as JSON

DNP parts are not assembled; they are listed but not counted.
"""
import csv, io, json, os, re, subprocess, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from bom_check import query  # noqa: E402

FEE_USD = 3.0
BOARDS = [os.path.join(HERE, "..", "main", "xqsdr_main.kicad_sch"),
          os.path.join(HERE, "..", "pa", "xqsdr_pa.kicad_sch")]


def bom(sch):
    """Rows (refs list, value, lcsc, mpn, footprint, dnp) grouped by LCSC/MPN/value/DNP."""
    out = subprocess.run(["kicad-cli", "sch", "export", "bom", sch, "-o", "/dev/stdout",
                          "--fields", "Reference,Value,LCSC,MPN,Footprint,${DNP}",
                          "--group-by", "LCSC,MPN,Value,${DNP}", "--ref-range-delimiter", ""],
                         capture_output=True, text=True, timeout=120, check=True).stdout
    rows = []
    for r in list(csv.reader(io.StringIO(out)))[1:]:
        r = r + [""] * (6 - len(r))
        rows.append((r[0].split(","), r[1], r[2].strip(), r[3].strip(), r[4], bool(r[5].strip())))
    return rows


def pkg_of(fp, jlc_pkg):
    m = re.search(r"_(\d{4})_\d{4}Metric", fp)
    return m.group(1) if m else (jlc_pkg or fp.split(":")[-1])


def dielectric(desc, mpn):
    d = (desc + " " + mpn).upper()
    for key, name in (("C0G", "C0G"), ("NP0", "C0G"), ("NPO", "C0G"), ("X7R", "X7R"),
                      ("X5R", "X5R"), ("X7S", "X7S"), ("X6S", "X6S"), ("X7T", "X7T"),
                      ("Y5V", "Y5V")):
        if key in d:
            return name
    if "TANTALUM" in d:
        return "tantalum"
    if "ALUMIN" in d or "POLYMER" in d or "ELECTROLYTIC" in d:
        return "electrolytic"
    return "?"


def volts(desc):
    m = re.search(r"(\d+(?:\.\d+)?)\s*V\b", desc)
    return m.group(1) + "V" if m else "?V"


def kind(refs, fp, info):
    """Part kind for the grouped list."""
    pre = re.match(r"[A-Z]+", refs[0]).group(0)
    t = (info.get("type", "") + " " + info.get("desc", "")).lower()
    if pre == "R" or "resistor" in t and pre not in ("U", "RN"):
        return "resistor " + pkg_of(fp, info.get("pkg"))
    if pre == "C":
        return (f"capacitor {dielectric(info.get('desc', ''), info.get('model', ''))} "
                f"{volts(info.get('desc', ''))} {pkg_of(fp, info.get('pkg'))}")
    if pre == "FB" or "ferrite" in t:
        return "ferrite bead"
    if pre == "L":
        return "inductor " + pkg_of(fp, info.get("pkg"))
    if pre == "T":
        return "transformer"
    if pre == "J" or "connector" in t:
        return "connector"
    if pre == "D":
        return "diode"
    if pre == "Q":
        return "transistor"
    if pre in ("Y", "X") or "crystal" in t or "oscillator" in t:
        return "crystal / oscillator"
    if pre in ("U", "IC"):
        return "IC"
    if pre == "K":
        return "relay"
    if pre == "F":
        return "fuse"
    return "other"


def census(sch):
    rows = bom(sch)
    parts = {}            # lcsc -> dict
    nocode = []
    for refs, val, lcsc, mpn, fp, dnp in rows:
        if not lcsc:
            if not refs[0].startswith(("TP", "#")) and mpn:
                nocode.append((refs, val, mpn))
            continue
        p = parts.setdefault(lcsc, {"refs": [], "dnp_refs": [], "values": set(), "mpn": mpn,
                                    "fp": fp})
        (p["dnp_refs"] if dnp else p["refs"]).extend(refs)
        p["values"].add(val)
    out = []
    for lcsc, p in sorted(parts.items()):
        hits = [h for h in query(lcsc) if h["code"] == lcsc]
        info = hits[0] if hits else {}
        lib = info.get("lib", "?")
        refs = p["refs"] or p["dnp_refs"]
        out.append({"lcsc": lcsc, "mpn": p["mpn"], "values": sorted(p["values"]),
                    "fp": p["fp"], "qty": len(p["refs"]), "dnp_qty": len(p["dnp_refs"]),
                    "refs": refs, "lib": lib, "pref": info.get("pref", False),
                    "desc": info.get("desc", ""), "kind": kind(refs, p["fp"], info)})
    return out, nocode


def report(sch, data, nocode):
    name = os.path.basename(sch)
    placed = [d for d in data if d["qty"] > 0]
    ext = [d for d in placed if d["lib"] != "base"]
    unknown = [d for d in placed if d["lib"] not in ("base", "expand")]
    pref = [d for d in ext if d["pref"]]
    print(f"=== {name}")
    print(f"different codes placed: {len(placed)}   basic: {len(placed) - len(ext)}   "
          f"extended: {len(ext)} (of these 'preferred': {len(pref)})   "
          f"setup fee: {len(ext) * FEE_USD:.0f} USD")
    if unknown:
        print(f"codes without a JLC library type: {' '.join(d['lcsc'] for d in unknown)}")
    groups = defaultdict(list)
    for d in ext:
        groups[d["kind"]].append(d)
    for k in sorted(groups, key=lambda k: (-len(groups[k]), k)):
        print(f"-- {k}: {len(groups[k])}")
        for d in sorted(groups[k], key=lambda d: d["values"]):
            refs = ",".join(d["refs"][:6]) + (",..." if len(d["refs"]) > 6 else "")
            print(f"   {d['lcsc']:10s} {'/'.join(d['values'])[:14]:14s} x{d['qty']:<3d} "
                  f"{d['mpn'][:26]:26s} {d['desc'][:44]:44s} {refs}")
    byval = defaultdict(list)
    for d in placed:
        if d["kind"].startswith(("resistor", "capacitor", "inductor", "ferrite")):
            for v in d["values"]:
                byval[(d["kind"].split()[0], v)].append(d)
    dup = {k: v for k, v in byval.items() if len(v) > 1}
    if dup:
        print("-- same value, more than one code:")
        for (kd, v), ds in sorted(dup.items()):
            print(f"   {kd:10s} {v:10s} " + "  ".join(
                f"{d['lcsc']}({d['lib'][:4]},{d['kind'].partition(' ')[2]},x{d['qty']})" for d in ds))
    dnp = [d for d in data if d["qty"] == 0]
    if dnp:
        print(f"-- DNP only (not counted): {' '.join(d['lcsc'] for d in dnp)}")
    if nocode:
        print(f"-- parts with an MPN but no LCSC code: {len(nocode)}")
        for refs, val, mpn in nocode:
            print(f"   {','.join(refs)[:30]:30s} {val:10s} {mpn}")
    return len(ext)


def main(argv):
    js = None
    if "--json" in argv:
        i = argv.index("--json")
        js = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    schs = argv or BOARDS
    total, dump = 0, {}
    for sch in schs:
        data, nocode = census(sch)
        total += report(sch, data, nocode)
        dump[os.path.basename(sch)] = data
        print()
    print(f"TOTAL extended codes: {total}   setup fee: {total * FEE_USD:.0f} USD")
    if js:
        json.dump(dump, open(js, "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
