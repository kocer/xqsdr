#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""BOM check: each LCSC code in the schematic must belong to the MPN beside it.

A wrong LCSC code makes JLCPCB assemble a different part. Two errors of this
kind were found by hand on 2026-12-10 (a 3.3 V LDO code on a 1.8 V LDO, and
placeholder codes). This check queries JLCPCB for each code and compares the
part name.

Usage: bom_check.py <board.kicad_sch>   (exports the BOM with kicad-cli)
Exit status 1 on a mismatch, a missing code or a part out of stock.
"""
import csv, io, json, os, re, subprocess, sys, time, urllib.request

URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".jlc_cache.json")


def query(code):
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    if (code in cache and time.time() - cache[code]["t"] < 86400
            and all("lib" in x for x in cache[code]["rows"])):
        return cache[code]["rows"]
    body = json.dumps({"keyword": code, "currentPage": 1, "pageSize": 10}).encode()
    req = urllib.request.Request(URL, data=body, headers={
        "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = json.load(r).get("data", {}).get("componentPageInfo", {}).get("list", []) or []
    rows = [{"code": x.get("componentCode"), "model": x.get("componentModelEn") or "",
             "stock": x.get("stockCount") or 0, "pkg": x.get("componentSpecificationEn") or "",
             # "base" = JLC basic part, "expand" = extended part (setup fee)
             "lib": x.get("componentLibraryType") or "",
             "pref": str(x.get("preferredComponentFlag")) == "True",
             "desc": x.get("describe") or "", "type": x.get("componentTypeEn") or ""}
            for x in rows]
    cache[code] = {"t": time.time(), "rows": rows}
    json.dump(cache, open(CACHE, "w"))
    return rows


def norm(s):
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def main(sch):
    out = subprocess.run(["kicad-cli", "sch", "export", "bom", sch, "-o", "/dev/stdout",
                          "--fields", "Reference,Value,LCSC,MPN,Footprint,${DNP}",
                          "--group-by", "LCSC,MPN,Value"],
                         capture_output=True, text=True, timeout=120).stdout
    rows = list(csv.reader(io.StringIO(out)))
    bad = 0
    for r in rows[1:]:
        r = r + [""] * (4 - len(r))
        refs, val, lcsc, mpn = r[0], r[1], r[2].strip(), r[3].strip()
        if not lcsc:
            if mpn:
                print(f"NO CODE   {refs:30s} {mpn}")
                bad += 1
            continue
        hits = [h for h in query(lcsc) if h["code"] == lcsc]
        if not hits:
            print(f"UNKNOWN   {refs:30s} {lcsc} {mpn}")
            bad += 1
            continue
        h = hits[0]
        m1, m2 = norm(mpn), norm(h["model"])
        same = m1 and (m1 in m2 or m2 in m1 or m1[:10] == m2[:10])
        stock = h["stock"]
        tag = "OK" if same and stock > 0 else ("MISMATCH" if not same else "NO STOCK")
        if tag != "OK":
            bad += 1
        print(f"{tag:9s} {refs[:30]:30s} {lcsc:10s} MPN {mpn:28s} JLC {h['model'][:28]:28s} stock {stock}")
    print(f"{bad} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
