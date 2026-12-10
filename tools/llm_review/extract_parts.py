#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Step 1: list the parts to review and their schematic context.

Usage: extract_parts.py [--no-export]

1. Exports the netlists of both boards with kicad-cli (kicadxml) into
   DATA/netlist/ (skip with --no-export: use the files that are there).
2. Selects the fitted parts that a data sheet review is useful for
   (ICs, RF parts, oscillators, crystals, connectors, transistors, relays,
   protection diodes, transformers, air-core and power inductors).
   Plain R, C, FB, LEDs, fuses, test points and DNP parts are skipped.
3. Groups the instances by review group (one MPN, or one data sheet family:
   see FAMILIES). For each instance: refdes, board, sheet, value, footprint,
   pin -> (pin name, pin type, net).
4. Reads the pad list of each footprint (.kicad_mod).
5. Collects the generator text that describes the part (design intent).

Output: DATA/parts/parts.json and DATA/parts/<id>.txt (the context text
that goes into the request).
"""
import argparse
import collections
import glob
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import BOARDS, DATA, HW, KICAD_FP, PARTS_JSON, save_json  # noqa: E402

NETDIR = os.path.join(DATA, "netlist")
PARTDIR = os.path.join(DATA, "parts")

# Parts that share one data sheet go into one request.
# group id -> regex on the MPN.
FAMILIES = {
    "TPS7A20xx": r"^TPS7A20\d\d",
    "LP5907MFX": r"^LP5907MFX",
    "IHLP2525CZ": r"^IHLP2525CZ",
    "Coilcraft_1812SMS": r"^1812SMS",
    "Coilcraft_XR2929SQ": r"^XR2929SQ",
    "BAT15-04W": r"^BAT1504W",
    "G6K-2F-Y": r"^G6K-2F-Y",
    "G6S-2F": r"^G6S-2F",
}

# Inductors that are reviewed (air-core families and power inductors of the
# switching regulators). Other inductors are plain parts.
L_INCLUDE = r"^(1812SMS|XR2929SQ|4310LC|IHLP|XAL4020|SRP1265A)"

# Extra words to find the part in the generator files.
EXTRA_KEYS = {
    "LFE5U-25F-7BG256I": ["ECP5", "LFE5U", "ball_map", "BANK"],
    "CYUSB3014-BZXI": ["FX3", "CYUSB3014"],
    "X1G0054210307": ["TG2520", "TCXO"],
    "132289": ["SMA", "132289"],
    "BWSMA-KE-Z001": ["SMA", "BWSMA"],
    "105450-0101": ["USB-C", "105450"],
    "RC01937": ["RJ45", "RC01937"],
    "TPD4E05U06DQAR": ["TPD4E05"],
    "NCP360SNT1G": ["NCP360", "NCP361"],
    "PHA-13HLN+": ["PHA-13HLN", "PHA-13LN"],
    "REF3325AIDBZR": ["REF3325", "REF3025", "VREF"],
    "SMD4532-075NF": ["GDT", "SMD4532"],
    "XL2EL89COI-111YLC-19.2M": ["19.2", "XL2EL89", "crystal", "Crystal"],
}

SKIP_PREFIX = {"R", "C", "FB", "TP", "F", "XF", "H", "MH", "NT"}
INCLUDE_PREFIX = {"U", "Q", "K", "T", "FL", "Y", "J", "P", "E", "D", "L", "X"}


def export_netlists():
    os.makedirs(NETDIR, exist_ok=True)
    for b, sch in BOARDS.items():
        out = os.path.join(NETDIR, b + ".xml")
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format",
                        "kicadxml", "-o", out, sch], check=True,
                       stdout=subprocess.DEVNULL)


def prefix(ref):
    m = re.match(r"[A-Z]+", ref)
    return m.group() if m else ref


def group_id(mpn):
    for gid, rx in FAMILIES.items():
        if re.match(rx, mpn):
            return gid
    return mpn


def safe_id(s):
    s = re.sub(r"[^A-Za-z0-9_-]+", "_", s).strip("_")
    return s[:64]


def selected(ref, mpn, libpart, props):
    if any(k in props for k in ("dnp", "exclude_from_bom", "exclude_from_board")):
        return False, "dnp/excluded"
    px = prefix(ref)
    if px in SKIP_PREFIX:
        return False, "plain"
    if px not in INCLUDE_PREFIX:
        return False, "prefix"
    if not mpn:
        return False, "no MPN"
    if px == "D" and libpart.startswith("LED"):
        return False, "LED"
    if px == "L" and not re.match(L_INCLUDE, mpn):
        return False, "plain inductor"
    return True, ""


# --------------------------------------------------------------- netlist
def read_netlist(board):
    root = ET.parse(os.path.join(NETDIR, board + ".xml")).getroot()
    libpins = {}
    for lp in root.find("libparts").findall("libpart"):
        key = (lp.get("lib"), lp.get("part"))
        pins = {}
        pe = lp.find("pins")
        if pe is not None:
            for p in pe.findall("pin"):
                pins[p.get("num")] = (p.get("name"), p.get("type"))
        libpins[key] = pins
    nodes = collections.defaultdict(dict)  # ref -> pin -> (net, func, type)
    for n in root.find("nets").findall("net"):
        name = n.get("name")
        for nd in n.findall("node"):
            nodes[nd.get("ref")][nd.get("pin")] = (name, nd.get("pinfunction"),
                                                  nd.get("pintype"))
    comps = []
    for c in root.find("components").findall("comp"):
        props = {p.get("name"): p.get("value") for p in c.findall("property")}
        ls = c.find("libsource")
        comps.append({
            "ref": c.get("ref"), "board": board, "value": c.findtext("value"),
            "footprint": c.findtext("footprint") or "",
            "mpn": props.get("MPN"), "lcsc": props.get("LCSC"),
            "assembly": props.get("Assembly"),
            "lib": ls.get("lib"), "libpart": ls.get("part"),
            "libdesc": ls.get("description"),
            "sheetfile": props.get("Sheetfile"), "sheetname": props.get("Sheetname"),
            "props": props,
            "pins_lib": libpins.get((ls.get("lib"), ls.get("part")), {}),
            "nodes": nodes.get(c.get("ref"), {}),
        })
    return comps


def pin_sort_key(p):
    m = re.match(r"([A-Za-z]*)(\d*)", p)
    return (m.group(1), int(m.group(2)) if m.group(2) else 0, p)


# ------------------------------------------------------------- footprints
def tokenize(s):
    return re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', s)


def parse_sexpr(tokens):
    stack = [[]]
    for t in tokens:
        if t == "(":
            stack.append([])
        elif t == ")":
            x = stack.pop()
            stack[-1].append(x)
        else:
            stack[-1].append(t[1:-1] if t.startswith('"') else t)
    return stack[0][0]


def fp_path(fp):
    if ":" not in fp:
        return None
    lib, name = fp.split(":", 1)
    if lib == "xqsdr":
        p = os.path.join(HW, "lib", "xqsdr.pretty", name + ".kicad_mod")
    else:
        p = os.path.join(KICAD_FP, lib + ".pretty", name + ".kicad_mod")
    return p if os.path.exists(p) else None


def read_footprint(fp):
    p = fp_path(fp)
    if not p:
        return {"name": fp, "path": None, "pads": [], "descr": "FOOTPRINT FILE NOT FOUND"}
    tree = parse_sexpr(tokenize(open(p).read()))
    out = {"name": fp, "path": os.path.relpath(p, HW) if p.startswith(HW) else p,
           "descr": "", "attr": "", "pads": []}
    for el in tree[1:]:
        if not isinstance(el, list) or not el:
            continue
        if el[0] == "descr":
            out["descr"] = el[1]
        elif el[0] == "attr":
            out["attr"] = " ".join(x for x in el[1:] if isinstance(x, str))
        elif el[0] == "pad":
            pad = {"num": el[1], "type": el[2], "shape": el[3]}
            for sub in el[4:]:
                if not isinstance(sub, list) or not sub:
                    continue
                k = sub[0]
                if k == "at":
                    pad["at"] = [float(v) for v in sub[1:] if re.match(r"^-?[\d.]+$", v)]
                elif k == "size":
                    pad["size"] = [float(v) for v in sub[1:3]]
                elif k == "drill":
                    pad["drill"] = " ".join(x for x in sub[1:] if isinstance(x, str))
                elif k == "layers":
                    pad["layers"] = " ".join(sub[1:])
                elif k == "property":
                    pad["prop"] = sub[1]
                elif k in ("solder_paste_margin", "solder_mask_margin",
                           "solder_paste_margin_ratio", "zone_connect"):
                    pad[k] = sub[1]
            out["pads"].append(pad)
    return out


def fmt_footprint(f):
    lines = [f"Footprint {f['name']}", f"  file: {f.get('path')}",
             f"  description: {f.get('descr', '')}", f"  attributes: {f.get('attr', '')}",
             "  pads (number, type, shape, x y [rot] mm, size w h mm, drill, layers, extra):"]
    for p in f["pads"]:
        at = " ".join(f"{v:g}" for v in p.get("at", []))
        sz = " x ".join(f"{v:g}" for v in p.get("size", []))
        extra = " ".join(f"{k}={p[k]}" for k in ("prop", "solder_paste_margin",
                                                    "solder_mask_margin",
                                                    "solder_paste_margin_ratio",
                                                    "zone_connect") if k in p)
        lines.append(f"    {p['num'] or '(none)'}\t{p['type']}\t{p['shape']}\t{at}\t{sz}"
                     f"\t{p.get('drill', '')}\t{p.get('layers', '')}\t{extra}")
    lines.append(f"  pad count: {len(f['pads'])}")
    return "\n".join(lines)


# ------------------------------------------------------------- generators
def gen_file(board, sheetfile):
    if not sheetfile:
        return None
    base = os.path.splitext(os.path.basename(sheetfile))[0]
    p = os.path.join(HW, board, "gen_" + base + ".py")
    return p if os.path.exists(p) else None


def module_docstring(text):
    m = re.search(r'^[^\n]*?("""|\'\'\')(.*?)\1', text, re.S | re.M)
    return m.group(2) if m else ""


def keywords(group):
    keys = set()
    for inst in group["instances"]:
        mpn = inst["mpn"] or ""
        keys.update(EXTRA_KEYS.get(mpn, []))
        stem = re.match(r"^([A-Za-z0-9]*\d)", mpn.split("-")[0])
        if stem and len(stem.group(1)) >= 4:
            keys.add(stem.group(1))
        keys.add(mpn.split(" ")[0])
        keys.add(inst["libpart"])
        if inst["value"] and len(inst["value"]) >= 5 and re.search(r"[A-Z]{2}", inst["value"]):
            keys.add(inst["value"])
    return sorted(k for k in keys if k and len(k) >= 4)


def windows(lines, keys, span=30):
    hit = [i for i, ln in enumerate(lines) if any(k in ln for k in keys)]
    rng = []
    for i in hit:
        a, b = max(0, i - span), min(len(lines), i + span + 1)
        if rng and a <= rng[-1][1]:
            rng[-1][1] = max(rng[-1][1], b)
        else:
            rng.append([a, b])
    return rng


def design_text(group, max_chars=160000):
    keys = keywords(group)
    sheets = sorted({(i["board"], i["sheetfile"]) for i in group["instances"]})
    gens = [gen_file(b, s) for b, s in sheets]
    gens = [g for g in gens if g]
    parts = []
    whole = len(gens) <= 2
    for g in gens:
        txt = open(g).read()
        rel = os.path.relpath(g, os.path.dirname(HW))
        if whole:
            parts.append(f"=== {rel} (whole file)\n{txt}")
        else:
            lines = txt.splitlines()
            doc = module_docstring(txt)
            body = [f"=== {rel} (module docstring)\n{doc}"]
            for a, b in windows(lines, keys):
                body.append(f"--- {rel} lines {a + 1}-{b}\n" + "\n".join(lines[a:b]))
            parts.append("\n".join(body))
    # helper modules that place parts for several sheets
    helpers = []
    for b in sorted({i["board"] for i in group["instances"]}):
        helpers += glob.glob(os.path.join(HW, b, "*_common.py"))
        helpers += glob.glob(os.path.join(HW, b, "fpga_pinmap.py"))
    helpers += [os.path.join(HW, "common", "blocks.py")]
    for h in sorted(set(helpers)):
        if not os.path.exists(h):
            continue
        lines = open(h).read().splitlines()
        rel = os.path.relpath(h, os.path.dirname(HW))
        for a, b in windows(lines, keys, span=20):
            parts.append(f"--- {rel} lines {a + 1}-{b}\n" + "\n".join(lines[a:b]))
    out = "\n\n".join(parts)
    if len(out) > max_chars:
        out = out[:max_chars] + "\n[TRUNCATED: design text over the limit]"
    return out, [os.path.relpath(g, os.path.dirname(HW)) for g in gens], keys


# ------------------------------------------------------------------ main
def fmt_instance(inst):
    lines = [f"Instance {inst['ref']} (board {inst['board']}, sheet "
             f"{inst['sheetname']} / {inst['sheetfile']})",
             f"  value: {inst['value']}  MPN: {inst['mpn']}  LCSC: {inst['lcsc']}"
             f"  assembly: {inst['assembly'] or 'JLC SMT'}",
             f"  symbol: {inst['lib']}:{inst['libpart']} ({inst['libdesc']})",
             f"  footprint: {inst['footprint']}",
             "  pins (number, symbol pin name, pin type, net):"]
    for num in sorted(set(inst["pins_lib"]) | set(inst["nodes"]), key=pin_sort_key):
        name, ptype = inst["pins_lib"].get(num, ("?", "?"))
        net, func, ntype = inst["nodes"].get(num, ("(not in netlist)", None, None))
        if net.startswith("unconnected-"):
            net = "NO CONNECTION (" + net + ")"
        pname = name if name != "?" else (func or "?")
        lines.append(f"    {num}\t{pname}\t{ntype or ptype}\t{net}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-export", action="store_true")
    args = ap.parse_args()
    if not args.no_export:
        export_netlists()
    groups = collections.OrderedDict()
    skipped = collections.Counter()
    for board in BOARDS:
        for c in read_netlist(board):
            ok, why = selected(c["ref"], c["mpn"], c["libpart"] or "", c["props"])
            if not ok:
                skipped[(prefix(c["ref"]), why)] += 1
                continue
            gid = group_id(c["mpn"])
            g = groups.setdefault(gid, {"id": safe_id(gid), "group": gid,
                                        "mpns": [], "lcsc": [], "instances": []})
            if c["mpn"] not in g["mpns"]:
                g["mpns"].append(c["mpn"])
            if c["lcsc"] and c["lcsc"] not in g["lcsc"]:
                g["lcsc"].append(c["lcsc"])
            g["instances"].append(c)
    os.makedirs(PARTDIR, exist_ok=True)
    fpcache = {}
    out = []
    for gid, g in groups.items():
        fps = sorted({i["footprint"] for i in g["instances"]})
        for fp in fps:
            if fp not in fpcache:
                fpcache[fp] = read_footprint(fp)
        dtext, gens, keys = design_text(g)
        txt = [f"PART GROUP: {gid}", f"MPN(s): {', '.join(g['mpns'])}",
               f"LCSC code(s): {', '.join(g['lcsc']) or '-'}",
               f"Instances: {len(g['instances'])}: "
               + ", ".join(f"{i['ref']}({i['board']})" for i in g["instances"]), "",
               "##### SCHEMATIC INSTANCES (from the KiCad netlist)"]
        txt += [fmt_instance(i) for i in g["instances"]]
        txt += ["", "##### FOOTPRINTS (pad list from the .kicad_mod library file)"]
        txt += [fmt_footprint(fpcache[fp]) for fp in fps]
        txt += ["", "##### DESIGN INTENT (generator source text: docstrings, comments, code)",
                dtext]
        path = os.path.join(PARTDIR, g["id"] + ".txt")
        with open(path, "w") as f:
            f.write("\n".join(txt))
        out.append({
            "id": g["id"], "group": gid, "mpns": g["mpns"], "lcsc": g["lcsc"],
            "boards": sorted({i["board"] for i in g["instances"]}),
            "refs": [i["ref"] for i in g["instances"]],
            "kind": prefix(g["instances"][0]["ref"]),
            "libparts": sorted({i["libpart"] for i in g["instances"]}),
            "values": sorted({i["value"] for i in g["instances"]}),
            "descs": sorted({i["libdesc"] or "" for i in g["instances"]}),
            "footprints": fps, "fp_found": [bool(fpcache[f]["path"]) for f in fps],
            "generators": gens, "keys": keys,
            "context_file": path, "context_chars": len("\n".join(txt)),
        })
    save_json(PARTS_JSON, out)
    print(f"{len(out)} review groups, "
          f"{sum(len(g['refs']) for g in out)} instances -> {PARTS_JSON}")
    for (px, why), n in sorted(skipped.items()):
        print(f"  skipped {px:3s} {why:16s} {n}")
    for g in out:
        if not all(g["fp_found"]):
            print("  FOOTPRINT FILE MISSING:", g["id"], g["footprints"])


if __name__ == "__main__":
    main()
