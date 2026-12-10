#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
import json, sys, time, urllib.request

URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"

def q(keyword, page_size=20):
    body = json.dumps({"keyword": keyword, "currentPage": 1, "pageSize": page_size}).encode()
    req = urllib.request.Request(URL, data=body, headers={
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0",
    })
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.load(r)
            return d.get("data", {}).get("componentPageInfo", {}).get("list", []) or []
        except Exception as e:
            if attempt == 1:
                print(f"  !! {keyword}: {e}", file=sys.stderr)
                return []
            time.sleep(2)

def price1(row):
    ps = row.get("componentPrices") or []
    if not ps:
        return None
    return min(p.get("productPrice") for p in ps if p.get("productPrice") is not None)

def show(keyword, want=4):
    rows = q(keyword)
    if not rows:
        print(f"\n### {keyword}\n  (no result)")
        return
    rows.sort(key=lambda r: (-(r.get("stockCount") or 0),))
    print(f"\n### {keyword}   ({len(rows)} results)")
    for r in rows[:want]:
        p = price1(r)
        print("  {:<22} {:<10} {:>8} stock  {:<9} {:<28} {}".format(
            (r.get("componentModelEn") or "")[:22],
            r.get("componentCode") or "",
            r.get("stockCount") or 0,
            (("%.4f" % p) if p is not None else "-"),
            (r.get("componentSpecificationEn") or "")[:28],
            (r.get("componentLibraryType") or "")))

KEYWORDS = sys.argv[1:]
for k in KEYWORDS:
    show(k)
