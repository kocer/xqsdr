#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""JLCPCB order cost and stock risk of the xqsdr boards.

For each board and each order quantity N (assembled boards) this script
calculates:
  - parts: for each LCSC code, order quantity = max(N x qty + JLC attrition,
    JLC minimum), unit price from the JLC price tier of that quantity;
  - assembly fees for Economic and Standard PCBA (fee table FEES below);
  - stock risk: JLC stock < RISK x (need of 5 boards, both boards summed),
    LCSC lifecycle not "normal", or the part is not buyable.

The BOM comes from kicad-cli (grouped by LCSC, MPN, value, DNP, Assembly).
SMT and THT joint counts come from the footprint files (KiCad library and
hardware/lib/xqsdr.pretty).

Usage:
  bom_cost.py [--qty 2 5] [--out DIR] [--refresh] [--double-sided main]
              [name=path/to/board.kicad_sch ...]
Default boards: main and pa of this repository. Output (default
~/.cache/xqsdr-cost/out): DIR/cost.json,
DIR/<board>_lines.csv, DIR/stock_risk.csv and a text summary on stdout.
"""
import argparse, csv, io, json, os, re, subprocess, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import parts  # noqa: E402

BOARDS = {"main": os.path.join(ROOT, "hardware", "main", "xqsdr_main.kicad_sch"),
          "pa": os.path.join(ROOT, "hardware", "pa", "xqsdr_pa.kicad_sch")}
FP_DIRS = {"xqsdr": os.path.join(ROOT, "hardware", "lib", "xqsdr.pretty")}
KICAD_FP = os.environ.get("KICAD10_FOOTPRINT_DIR", "/usr/share/kicad/footprints")
RISK = 5            # stock must be >= RISK x need of 5 boards

# JLCPCB PCBA fee table, https://jlcpcb.com/help/article/pcb-assembly-price
# ("Last updated on Oct 22, 2026", read 2026-12-10). USD.
FEES = {
    "economic": {"setup": 8.18, "stencil": 1.53, "feeder_ext": 3.07,
                 "smt_joint": 0.0016, "confirm": 0.45},
    "standard": {"setup1": 25.56, "setup2": 51.12, "stencil1": 8.21, "stencil2": 16.42,
                 "feeder_all": 1.53, "fixtures_lt30": 16.42, "single_board": 0.48,
                 "packing": 0.50, "packing_cm2": 0.00003, "handling_min_delta": 14.93,
                 "confirm": 0.45},
    # both types
    "manual_joint": 0.0164,         # THT / manual assembly, 1-10,000 joints
    "hand_labor": 3.58,             # per order with hand soldering
    "xray": [(10, 1.64), (50, 0.82), (200, 0.49), (500, 0.33), (1000, 0.25),
             (3000, 0.16), (99999, 0.082)],
}
# Packages that JLC X-rays ("BGA, QFN and other leadless packages").
XRAY_RE = re.compile(r"BGA|QFN|DFN|SON|LGA|LFCSP|CSP|PQFV|ublox_MAX", re.I)
BGA_RE = re.compile(r"BGA", re.I)


def export_bom(sch, out_csv):
    cmd = ["kicad-cli", "sch", "export", "bom", sch, "-o", out_csv,
           "--fields", "Reference,Value,LCSC,MPN,Footprint,${DNP},Assembly,${QUANTITY}",
           "--labels", "Refs,Value,LCSC,MPN,Footprint,DNP,Assembly,Qty",
           "--group-by", "LCSC,MPN,Value,${DNP},Assembly", "--ref-range-delimiter", ""]
    subprocess.run(cmd, check=True, capture_output=True, timeout=120)
    rows = []
    for r in csv.DictReader(open(out_csv)):
        rows.append({"refs": r["Refs"].split(","), "value": r["Value"],
                     "lcsc": r["LCSC"].strip(), "mpn": r["MPN"].strip(),
                     "fp": r["Footprint"].strip(), "dnp": bool(r["DNP"].strip()),
                     "hand": r["Assembly"].strip().lower() == "hand",
                     "qty": int(r["Qty"])})
    return rows


_fp_cache = {}


def pads(fp):
    """(smd_pads, tht_pads) of a footprint 'Lib:Name'; (None, None) if unknown."""
    if fp in _fp_cache:
        return _fp_cache[fp]
    lib, _, name = fp.partition(":")
    d = FP_DIRS.get(lib, os.path.join(KICAD_FP, lib + ".pretty"))
    path = os.path.join(d, name + ".kicad_mod")
    res = (None, None)
    if os.path.exists(path):
        s = open(path).read()
        smd, tht = set(), set()
        for num, typ in re.findall(r'\(pad\s+"([^"]*)"\s+(smd|thru_hole)', s):
            if not num:
                continue
            # one joint per pad; several pads with one number (EP with
            # thermal vias, split EP) count as one joint
            (smd if typ == "smd" else tht).add(num)
        res = (len(smd), len(tht))
    _fp_cache[fp] = res
    return res


def order_qty(need, j):
    if need <= 0:
        return 0
    return max(need + (j.get("loss") or 0), j.get("least") or 0, j.get("min_buy") or 1)


def xray_price(n):
    for top, p in FEES["xray"]:
        if n <= top:
            return p
    return FEES["xray"][-1][1]


def board_cost(name, rows, data, n, double_sided):
    lines, missing = [], []
    smt_j = tht_j = 0
    xray_n = bga_n = 0
    ext_codes, ext_nonpref, all_codes = set(), set(), set()
    parts_usd = 0.0
    hand = []
    for r in rows:
        if r["dnp"]:
            continue
        s, t = pads(r["fp"])
        if r["hand"] or not r["lcsc"]:
            if r["hand"]:
                hand.append(r)
            continue
        if s is None:
            missing.append(r["fp"])
            s, t = 2, 0
        smt_j += s * r["qty"]
        tht_j += t * r["qty"]
        if XRAY_RE.search(r["fp"]):
            xray_n += r["qty"]
        if BGA_RE.search(r["fp"]):
            bga_n += r["qty"]
        j = (data.get(r["lcsc"]) or {}).get("jlc") or {}
        all_codes.add(r["lcsc"])
        if j.get("lib") != "base":
            ext_codes.add(r["lcsc"])
            if not j.get("pref"):
                ext_nonpref.add(r["lcsc"])
        lines.append((r, j))
    # parts: one line per code (a code can occur in more than one row)
    per_code = defaultdict(int)
    info = {}
    for r, j in lines:
        per_code[r["lcsc"]] += r["qty"]
        info[r["lcsc"]] = (r, j)
    out_lines = []
    for code, q in sorted(per_code.items()):
        r, j = info[code]
        oq = order_qty(q * n, j)
        up = parts.unit_price(j.get("prices"), oq)
        cost = oq * up if up is not None else None
        parts_usd += cost or 0
        out_lines.append({"lcsc": code, "mpn": r["mpn"] or j.get("model", ""),
                          "value": r["value"], "qty_board": q, "order_qty": oq,
                          "unit": up, "cost": cost, "lib": j.get("lib", "?"),
                          "pref": j.get("pref", False), "stock": j.get("stock", 0),
                          "fp": r["fp"]})
    e, s = FEES["economic"], FEES["standard"]
    xr = xray_n * n * xray_price(xray_n * n)
    tht_fee = (tht_j * n * FEES["manual_joint"] + FEES["hand_labor"]) if tht_j else 0.0
    eco = {"setup": e["setup"], "stencil": e["stencil"],
           "feeder": e["feeder_ext"] * len(ext_nonpref),
           "smt": e["smt_joint"] * smt_j * n, "tht": tht_fee, "xray": xr,
           "confirm": e["confirm"]}
    std = {"setup": s["setup2"] if double_sided else s["setup1"],
           "stencil": s["stencil2"] if double_sided else s["stencil1"],
           "feeder": s["feeder_all"] * len(all_codes),
           "smt": e["smt_joint"] * smt_j * n, "tht": tht_fee, "xray": xr,
           "fixtures": s["fixtures_lt30"] if n < 30 else None,
           "single_board": s["single_board"] * n,
           "packing": s["packing"], "confirm": s["confirm"]}
    eco_t, std_t = sum(eco.values()), sum(v for v in std.values() if v)
    delta = std_t - eco_t
    std["handling"] = max(0.0, s["handling_min_delta"] - delta)
    std_t += std["handling"]
    return {"board": name, "n": n, "parts_usd": round(parts_usd, 2),
            "codes": len(all_codes), "ext_codes": len(ext_codes),
            "ext_nonpref": len(ext_nonpref), "smt_joints_board": smt_j,
            "tht_joints_board": tht_j, "xray_parts_board": xray_n, "bga_board": bga_n,
            "economic": {k: round(v, 2) for k, v in eco.items()},
            "economic_total": round(eco_t, 2),
            "standard": {k: round(v, 2) for k, v in std.items() if v is not None},
            "standard_total": round(std_t, 2),
            "economic_allowed": not double_sided,
            "lines": out_lines, "hand": [{"refs": h["refs"], "mpn": h["mpn"],
                                          "value": h["value"], "qty": h["qty"]} for h in hand],
            "unknown_fp": sorted(set(missing))}


def stock_risk(boards, data):
    need = defaultdict(int)
    where = defaultdict(set)
    desc = {}
    for name, rows in boards.items():
        for r in rows:
            if r["dnp"] or not r["lcsc"] or r["hand"]:
                continue
            need[r["lcsc"]] += r["qty"]
            where[r["lcsc"]].add(name)
            desc[r["lcsc"]] = (r["mpn"], r["value"], r["fp"])
    out = []
    for code, q in need.items():
        d = data.get(code) or {}
        j, l = d.get("jlc") or {}, d.get("lcsc") or {}
        need5 = q * 5
        stock = j.get("stock", 0)
        cycle = l.get("cycle", "?")
        why = []
        if not j:
            why.append("not in JLC library")
        if stock < RISK * need5:
            why.append(f"stock {stock} < {RISK}x{need5}")
        if cycle and cycle not in ("normal", "?"):
            why.append(f"lifecycle {cycle}")
        if j and not j.get("buyable", True):
            why.append(f"not buyable ({j.get('no_buy_reason')})")
        if why:
            out.append({"lcsc": code, "mpn": desc[code][0] or j.get("model", ""),
                        "value": desc[code][1], "boards": "+".join(sorted(where[code])),
                        "qty_board_set": q, "need_5": need5, "jlc_stock": stock,
                        "lcsc_stock": l.get("lcsc_stock", 0), "cycle": cycle,
                        "lib": j.get("lib", "?"), "unit_1": parts.unit_price(j.get("prices"), 1),
                        "why": "; ".join(why)})
    out.sort(key=lambda x: (x["jlc_stock"] / max(1, x["need_5"])))
    return out


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("boards", nargs="*")
    ap.add_argument("--qty", type=int, nargs="+", default=[2, 5])
    ap.add_argument("--out", default=os.path.expanduser("~/.cache/xqsdr-cost/out"))
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--double-sided", nargs="*", default=[],
                    help="boards with parts on both sides (Standard PCBA only)")
    a = ap.parse_args(argv)
    schs = dict(b.split("=", 1) for b in a.boards) if a.boards else BOARDS
    os.makedirs(a.out, exist_ok=True)
    boards = {n: export_bom(p, os.path.join(a.out, f"{n}_bom.csv")) for n, p in schs.items()}
    codes = {r["lcsc"] for rows in boards.values() for r in rows if r["lcsc"]}
    data = parts.fetch(codes, refresh=a.refresh)
    res = {"boards": {}, "stock_risk": stock_risk(boards, data)}
    for name, rows in boards.items():
        res["boards"][name] = {}
        for n in a.qty:
            c = board_cost(name, rows, data, n, name in a.double_sided)
            res["boards"][name][n] = c
            with open(os.path.join(a.out, f"{name}_x{n}_lines.csv"), "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(c["lines"][0]))
                w.writeheader()
                w.writerows(sorted(c["lines"], key=lambda x: -(x["cost"] or 0)))
            print(f"{name:5s} x{n}: parts {c['parts_usd']:8.2f}  economic fees "
                  f"{c['economic_total']:7.2f}  standard fees {c['standard_total']:7.2f}  "
                  f"codes {c['codes']} ext {c['ext_codes']} (non-pref {c['ext_nonpref']})  "
                  f"joints {c['smt_joints_board']}+{c['tht_joints_board']} THT  "
                  f"xray {c['xray_parts_board']} ({c['bga_board']} BGA)")
            if c["unknown_fp"]:
                print("   footprints not found (2 pads assumed):", ", ".join(c["unknown_fp"]))
    with open(os.path.join(a.out, "stock_risk.csv"), "w", newline="") as f:
        if res["stock_risk"]:
            w = csv.DictWriter(f, fieldnames=list(res["stock_risk"][0]))
            w.writeheader()
            w.writerows(res["stock_risk"])
    json.dump(res, open(os.path.join(a.out, "cost.json"), "w"), indent=1, default=str)
    print(f"stock risk: {len(res['stock_risk'])} code(s), see {a.out}/stock_risk.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
