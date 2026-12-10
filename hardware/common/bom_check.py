#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""BOM check: each LCSC code in the schematic must belong to the MPN beside it,
and each placed part must have a footprint and an assembly path.

A wrong LCSC code makes JLCPCB assemble a different part. Two errors of this
kind were found by hand on 2026-12-10 (a 3.3 V LDO code on a 1.8 V LDO, and
placeholder codes). This check queries JLCPCB for each code and compares the
part name.

Placement rules (review of 2026-12-10):
  NO FOOTPRINT  a part (fitted or DNP) without a footprint: the board gets
                no pads for it (two AO4407A on the PA board had none).
  NOT ASSEMBLED a fitted part (not DNP) with no LCSC code and no field
                Assembly=hand: JLCPCB does not place it and nobody else
                is told to (40 parts of the main clock sheet had this).
                Exception: pad-only test points (TestPoint:TestPoint_Pad*),
                which have no part.
  A part with Assembly=hand needs an MPN (what to buy and fit).

Usage: bom_check.py <board.kicad_sch>   (exports the BOM with kicad-cli)
Exit status 1 on a mismatch, a missing code, a part out of stock, or a
placement rule above.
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


PAD_ONLY = ("TestPoint:TestPoint_Pad",)


def export(sch, fields, group=""):
    out = subprocess.run(["kicad-cli", "sch", "export", "bom", sch, "-o", "/dev/stdout",
                          "--fields", fields, "--group-by", group],
                         capture_output=True, text=True, timeout=120).stdout
    # kicad-cli also prints "Wrote bill of materials ..." on stdout: keep
    # only the CSV rows (quoted fields).
    lines = [l for l in out.splitlines() if l.startswith('"')]
    return list(csv.reader(io.StringIO("\n".join(lines))))[1:]


def placement(sch):
    """Footprint and assembly path of each part. Returns the problem count."""
    bad = 0
    hand = 0
    for r in export(sch, "Reference,Value,Footprint,${DNP},LCSC,MPN,Assembly"):
        r = r + [""] * (7 - len(r))
        ref, val, fp, dnp, lcsc, mpn, asm = (x.strip() for x in r[:7])
        is_dnp = bool(dnp)
        if not fp:
            print(f"NO FOOTPRINT  {ref:10s} {val:20s} {mpn}")
            bad += 1
            continue
        if is_dnp or lcsc or fp.startswith(PAD_ONLY):
            continue
        if asm.lower() == "hand":
            hand += 1
            if not mpn:
                print(f"HAND, NO MPN  {ref:10s} {val:20s} {fp}")
                bad += 1
            continue
        print(f"NOT ASSEMBLED {ref:10s} {val:20s} {mpn or '-':24s} {fp}")
        bad += 1
    print(f"placement: {bad} problem(s), {hand} part(s) fitted by hand")
    return bad


def main(sch):
    rows = export(sch, "Reference,Value,LCSC,MPN,Footprint,${DNP}", "LCSC,MPN,Value")
    bad = 0
    for r in rows:
        r = r + [""] * (4 - len(r))
        refs, val, lcsc, mpn = r[0], r[1], r[2].strip(), r[3].strip()
        if not lcsc:
            continue            # placement() reports a fitted part without a code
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
    print(f"codes: {bad} problem(s)")
    bad += placement(sch)
    print(f"{bad} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
