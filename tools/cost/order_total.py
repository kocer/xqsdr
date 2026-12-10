#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Order totals from bom_cost.py output and assumptions.json.

Usage: order_total.py DIR/cost.json [--pcb low|mid|high] [--pcba economic|standard]
Prints a markdown table: one column per order quantity (N main + N PA).
"""
import argparse, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def totals(cost, asm, n, pcb="mid", pcba="economic"):
    b = cost["boards"]
    row = {}
    for name in ("main", "pa"):
        c = b[name][str(n)]
        row[f"JLC parts, {name}"] = c["parts_usd"]
        row[f"JLC assembly fees ({pcba}), {name}"] = c[f"{pcba}_total"]
        row[f"PCB fabrication, {name} ({asm['pcb'][name]['pcs']} pcs, {pcb})"] = \
            asm["pcb"][name][pcb]
    hand = sum(p["qty"] * p["unit"] * n for k in ("main", "pa") for p in asm["hand_fit"][k])
    row["Hand-fit parts (+ separate shipping)"] = hand + asm["hand_fit"]["separate_order_shipping"]
    row["Shipping to Turkey"] = asm["shipping"][str(n)]
    sub = sum(row.values())
    t = asm["import_tr"]
    duty = sub * t["duty"]
    vat = (sub + duty) * t["vat"]
    row["= ex-works + shipping"] = sub
    row["Import: duty + VAT + clearance"] = duty + vat + t["broker_fee"]
    row["= landed total"] = sub + duty + vat + t["broker_fee"]
    row["landed per set (1 main + 1 PA)"] = row["= landed total"] / n
    return row


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("cost")
    ap.add_argument("--pcb", default="mid", choices=["low", "mid", "high"])
    ap.add_argument("--pcba", default="economic", choices=["economic", "standard"])
    a = ap.parse_args(argv)
    cost = json.load(open(a.cost))
    asm = json.load(open(os.path.join(HERE, "assumptions.json")))
    ns = sorted(int(n) for n in cost["boards"]["main"])
    cols = {n: totals(cost, asm, n, a.pcb, a.pcba) for n in ns}
    print("| Item | " + " | ".join(f"{n} + {n}" for n in ns) + " |")
    print("|---|" + "---:|" * len(ns))
    for k in cols[ns[0]]:
        bold = k.startswith("=")
        cells = [f"{cols[n][k]:,.0f}" for n in ns]
        if bold:
            print(f"| **{k[2:]}** | " + " | ".join(f"**{c}**" for c in cells) + " |")
        else:
            print(f"| {k} | " + " | ".join(cells) + " |")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
