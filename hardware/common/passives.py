#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""LCSC code and MPN for a resistor, capacitor, inductor or ferrite bead.

A part without an LCSC code is a part that JLCPCB cannot assemble. This
module selects a code from the requirements of the part:

  kind        R, C, L or FB
  value       "10k", "100nF", "27nH", "600R@100MHz" (as in the schematic)
  footprint   the package comes from the footprint name (0402, 0603 ...)
  dielectric  capacitors: C0G for 1 nF and less (signal and RF rule of
              GENERATORS.md), else X5R/X7R/X7S/X6S/C0G
  voltage     capacitors: at least 2 x the working voltage. The working
              voltage comes from the net names (3V3_* = 3.3 V, V5P6 = 5.6 V
              ...); a net without a voltage in its name counts as 5.6 V
  tolerance   resistors 1 % (0 ohm: any), inductors 5 % or better

Order of preference (JLCPCB charges a setup fee for each different extended
part, basic parts have no fee):
  1. JLC basic part that is already on a board
  2. JLC basic part
  3. extended part that is already on a board (its fee is paid)
  4. extended part, "preferred" flag first, then the largest stock
A candidate must have stock for at least 200 parts.

The selection is kept in passives.json (next to this file). A generator
that asks again gets the same code without a network query. Delete a line
of passives.json to select again.

Sources of candidates: the codes on the boards (part_census.py census,
from passives_board.json, written by --census) and the JLCPCB search (query
and cache of bom_check.py).

Usage:
  passives.py --census                 write passives_board.json from both boards
  passives.py R 4.7k R_0402            select one part and print it
  passives.py --list                   print passives.json
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE = os.path.join(HERE, "passives.json")
BOARD = os.path.join(HERE, "passives_board.json")
MIN_STOCK = 200
DEFAULT_NET_V = 5.6

_table = None
_board = None


# ---------------------------------------------------------------- values
_SI = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3,
       "M": 1e6, "": 1.0}


def parse_value(text, unit):
    """'4.7k' -> 4700.0, '100nF' -> 1e-7, '27nH' -> 2.7e-8, '0R5' -> 0.5.
    unit: 'R', 'F' or 'H'. Returns None if the text is not a value."""
    t = text.strip().replace("Ω", "").replace("ohm", "")
    if unit == "R":
        m = re.fullmatch(r"(\d+)([RkKM])(\d+)", t)          # 4K7, 0R5
        if m:
            return float(f"{m.group(1)}.{m.group(3)}") * _SI[m.group(2).replace("R", "")]
    if unit in ("F", "H") and t.endswith(unit):
        t = t[:-1]
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([pnuµmkKM]?)", t)
    if not m:
        return None
    return float(m.group(1)) * _SI[m.group(2)]


def package(fp):
    m = re.search(r"_(\d{4})_\d{4}Metric", fp or "")
    return m.group(1) if m else None


_RAIL = [(re.compile(r"(?:^|_)(\d)V(\d)(?:_|$)"), lambda m: float(f"{m.group(1)}.{m.group(2)}")),
         (re.compile(r"^V(\d)P(\d)"), lambda m: float(f"{m.group(1)}.{m.group(2)}")),
         (re.compile(r"^VSYS|^PWR_DCIN|^VIN|^PA_VIN"), lambda m: 16.0),
         (re.compile(r"^VBUS|^5V0"), lambda m: 5.5)]


def net_voltage(net):
    if net in ("GND", "NC", "", None):
        return 0.0
    for rx, fn in _RAIL:
        m = rx.search(net)
        if m:
            return fn(m)
    return DEFAULT_NET_V


# ---------------------------------------------------------------- JLC data
def _desc_info(desc):
    """Value, voltage, dielectric and tolerance from a JLC description."""
    d = desc.replace("µ", "u")
    out = {}
    m = re.search(r"(\d+(?:\.\d+)?)\s*([pnu]?)F\b", d)
    if m:
        out["F"] = float(m.group(1)) * _SI[m.group(2)]
    m = re.search(r"(\d+(?:\.\d+)?)\s*([pnu]?)H\b", d)
    if m:
        out["H"] = float(m.group(1)) * _SI[m.group(2)]
    m = re.search(r"(\d+(?:\.\d+)?)\s*([mkM]?)Ω", d)
    if m:
        out["R"] = float(m.group(1)) * _SI[m.group(2)]
    m = re.search(r"(\d+(?:\.\d+)?)\s*Ω\s*@\s*100\s*MHz", d)
    if m:
        out["Z100"] = float(m.group(1))
    m = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)\s*V\b", d)
    if m:
        out["V"] = float(m.group(1))
    for key, name in (("C0G", "C0G"), ("NP0", "C0G"), ("NPO", "C0G"), ("X7R", "X7R"),
                      ("X5R", "X5R"), ("X7S", "X7S"), ("X6S", "X6S"), ("X7T", "X7T"),
                      ("Y5V", "Y5V"), ("X5S", "X5S")):
        if key in d.upper():
            out["diel"] = name
            break
    m = re.search(r"±\s*(\d+(?:\.\d+)?)\s*%", d)
    if m:
        out["tol"] = float(m.group(1))
    m = re.search(r"\b(0201|0402|0603|0805|1206|1210|1008|1812|2010|2512)\b", d)
    if m:
        out["pkg"] = m.group(1)
    return out


def _close(a, b):
    return a is not None and b is not None and abs(a - b) <= 1e-3 * max(abs(a), abs(b), 1e-15)


def _fits(spec, row):
    """True if the JLC row meets the spec."""
    info = _desc_info(row.get("desc", "") + " " + row.get("pkg", ""))
    if spec["pkg"] and info.get("pkg") != spec["pkg"] and spec["pkg"] not in row.get("pkg", ""):
        return False
    k = spec["kind"]
    typ = (row.get("type", "") + " " + row.get("desc", "")).lower()
    if k == "R":
        if "resistor" not in typ or "array" in typ or "network" in typ:
            return False
        if not _close(info.get("R"), spec["v"]) and not (spec["v"] == 0 and info.get("R") == 0):
            return False
        if spec["v"] > 0 and info.get("tol", 99) > spec["tol"]:
            return False
        return True
    if k == "C":
        if "capacitor" not in typ or "ceramic" not in typ and "mlcc" not in typ:
            return False
        if not _close(info.get("F"), spec["v"]):
            return False
        if info.get("V", 0) < spec["vmin"]:
            return False
        if info.get("diel") not in spec["diel"]:
            return False
        return True
    if k == "L":
        if "inductor" not in typ or "ferrite" in typ or "bead" in typ:
            return False
        if not _close(info.get("H"), spec["v"]):
            return False
        return info.get("tol", 99) <= spec["tol"]
    if k == "FB":
        if "bead" not in typ and "ferrite" not in typ:
            return False
        return _close(info.get("Z100"), spec["v"])
    return False


# ---------------------------------------------------------------- spec
def spec_of(kind, value, fp, nets=(), dielectric=None, vmin=None, tol=None):
    pkg = package(fp)
    if kind == "R":
        v = parse_value(value, "R")
        return {"kind": "R", "v": v, "pkg": pkg, "tol": tol or 1.0,
                "key": f"R|{v:g}|{pkg}|{tol or 1.0:g}"}
    if kind == "C":
        v = parse_value(value, "F")
        if dielectric:
            diel = (dielectric,) if isinstance(dielectric, str) else tuple(dielectric)
        elif v <= 1e-9 + 1e-15:
            diel = ("C0G",)
        else:
            diel = ("X7R", "X5R", "X7S", "X6S", "C0G")
        wv = max([net_voltage(n) for n in nets] or [DEFAULT_NET_V])
        vm = vmin if vmin is not None else 2 * wv
        return {"kind": "C", "v": v, "pkg": pkg, "diel": diel, "vmin": vm,
                "key": f"C|{v:g}|{pkg}|{'/'.join(diel)}|{vm:g}"}
    if kind == "L":
        v = parse_value(value, "H")
        return {"kind": "L", "v": v, "pkg": pkg, "tol": tol or 5.0,
                "key": f"L|{v:g}|{pkg}|{tol or 5.0:g}"}
    if kind == "FB":
        m = re.match(r"(\d+(?:\.\d+)?)\s*R\s*@\s*100\s*MHz", value)
        v = float(m.group(1)) if m else None
        return {"kind": "FB", "v": v, "pkg": pkg, "key": f"FB|{v:g}|{pkg}"}
    raise ValueError(kind)


def _search_words(spec):
    k, v, pkg = spec["kind"], spec["v"], spec["pkg"] or ""

    def eng(x, unit):
        for p, s in ((1e-12, "p"), (1e-9, "n"), (1e-6, "u")):
            if x < p * 1000 * 0.9999:
                return f"{x / p:g}{s}{unit}"
        return f"{x:g}{unit}"
    if k == "R":
        if v == 0:
            return [f"0Ω {pkg}"]
        if v >= 1e6:
            return [f"{v / 1e6:g}MΩ {pkg}"]
        if v >= 1e3:
            return [f"{v / 1e3:g}kΩ {pkg}"]
        return [f"{v:g}Ω {pkg}"]
    if k == "C":
        words = [f"{eng(v, 'F')} {pkg}"]
        if spec["diel"] == ("C0G",):
            words.append(f"{eng(v, 'F')} {pkg} C0G")
        else:
            words.append(f"{eng(v, 'F')} {pkg} X7R")
        return words
    if k == "L":
        return [f"{eng(v, 'H')} {pkg}"]
    if k == "FB":
        return [f"{v:g}Ω@100MHz {pkg}"]
    return []


# ---------------------------------------------------------------- selection
def _load():
    global _table, _board
    if _table is None:
        _table = json.load(open(TABLE)) if os.path.exists(TABLE) else {}
    if _board is None:
        _board = json.load(open(BOARD)) if os.path.exists(BOARD) else {}
    return _table, _board


def _save():
    tmp = TABLE + ".tmp"
    json.dump(dict(sorted(_table.items())), open(tmp, "w"), indent=1, ensure_ascii=False)
    os.replace(tmp, TABLE)


def select(spec, prefer=()):
    """Query JLC and return the best row for spec (dict) or None."""
    sys.path.insert(0, HERE)
    from bom_check import query
    _, board = _load()
    cands = {}
    # codes already on a board
    for code, b in board.items():
        if b.get("kind") == spec["kind"]:
            rows = [r for r in query(code) if r["code"] == code]
            if rows and _fits(spec, rows[0]):
                cands[code] = dict(rows[0], on_board=True)
    for w in _search_words(spec) + [f"{p} {spec['pkg'] or ''}".strip() for p in prefer]:
        for r in query(w):
            if r["code"] not in cands and _fits(spec, r):
                cands[r["code"]] = dict(r, on_board=r["code"] in board)
    ok = [r for r in cands.values() if r["stock"] >= MIN_STOCK]
    if not ok:
        return None

    def rank(r):
        fam = any(r["model"].upper().startswith(p.upper()) for p in prefer)
        basic = r["lib"] == "base"
        return (not fam if prefer else False, not basic, not r["on_board"],
                not r.get("pref"), -r["stock"])
    return sorted(ok, key=rank)[0]


def pick(kind, value, fp, nets=(), dielectric=None, vmin=None, tol=None, prefer=(),
         resolve=True):
    """Return {"LCSC": ..., "MPN": ...} for the part, or {} if no code is
    found (the generator then keeps the part without a code and bom_check
    reports it). prefer: MPN prefixes to use first (for example a part
    family of the same circuit)."""
    spec = spec_of(kind, value, fp, nets, dielectric, vmin, tol)
    if spec["v"] is None or not spec["pkg"]:
        return {}
    key = spec["key"] + ("|" + ",".join(prefer) if prefer else "")
    table, _ = _load()
    if key in table:
        e = table[key]
        return {"LCSC": e["LCSC"], "MPN": e["MPN"]}
    if not resolve:
        return {}
    r = select(spec, prefer)
    if r is None:
        print(f"passives: no JLC part for {key}", file=sys.stderr)
        return {}
    table[key] = {"LCSC": r["code"], "MPN": r["model"], "lib": r["lib"],
                  "on_board": r["on_board"], "desc": r["desc"][:90]}
    _save()
    print(f"passives: {key} -> {r['code']} {r['model']} ({r['lib']}"
          f"{', on board' if r['on_board'] else ''})")
    return {"LCSC": r["code"], "MPN": r["model"]}


# ---------------------------------------------------------------- census
def write_census():
    """passives_board.json: R/C/L/FB codes placed on both boards."""
    import part_census
    out = {}
    for sch in part_census.BOARDS:
        data, _ = part_census.census(sch)
        for d in data:
            k = d["kind"].split()[0]
            kind = {"resistor": "R", "capacitor": "C", "inductor": "L",
                    "ferrite": "FB"}.get(k)
            if kind:
                out[d["lcsc"]] = {"kind": kind, "mpn": d["mpn"], "values": d["values"],
                                  "lib": d["lib"]}
    json.dump(dict(sorted(out.items())), open(BOARD, "w"), indent=1, ensure_ascii=False)
    print(f"{len(out)} passive codes on the boards -> {BOARD}")


def main(argv):
    if argv[:1] == ["--census"]:
        write_census()
        return 0
    if argv[:1] == ["--list"]:
        for k, v in sorted(_load()[0].items()):
            print(f"{k:40s} {v['LCSC']:10s} {v['lib']:7s} {v['MPN']}")
        return 0
    if len(argv) >= 3:
        p = argv[2].split("_")[-1]
        f = f"X:{argv[0]}_{p}_0000Metric"
        print(pick(argv[0], argv[1], f, nets=argv[3:]))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
