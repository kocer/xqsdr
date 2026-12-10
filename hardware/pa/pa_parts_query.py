#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Find the JLCPCB (LCSC) code of each PA part number and check it.

    PA_COLLECT=1 ./build.sh          (writes .pa_missing.txt)
    python3 pa_parts_query.py        (adds the codes to pa_jlc_codes.json)

A code is accepted only if the catalogue model name is the part number
(case and punctuation ignored) and the stock is not zero. For UNI-ROYAL
resistors the resistance in the catalogue name must also be the value in
the order code. Nothing is written for a part without such a match: the
build then stops, and the part needs a decision by hand.
"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
import jlc  # noqa: E402

PATH = os.path.join(HERE, "pa_jlc_codes.json")


def norm(s):
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def uni_value(mpn):
    m = re.match(r"^(0402WGF|0603WAF|0805W8F|1206W4F)(\d{3})([0-9JKL])", mpn)
    if not m:
        return None
    d, x = int(m.group(2)), m.group(3)
    return {"J": d * 0.1, "K": d * 0.01, "L": d * 0.001}.get(x, None) if x in "JKL" \
        else d * 10 ** int(x)


def ohms_in(name):
    m = re.search(r"([\d.]+)\s*(m|k|M)?\s*(?:Ω|ohm)", name)
    if not m:
        return None
    v = float(m.group(1))
    return v * {"m": 1e-3, "k": 1e3, "M": 1e6, None: 1}[m.group(2)]


def main():
    codes = json.load(open(PATH)) if os.path.exists(PATH) else {}
    want = sorted(set(l.strip() for l in open(os.path.join(HERE, ".pa_missing.txt")) if l.strip()))
    for mpn in want:
        if mpn in codes:
            continue
        rows = jlc.q(mpn, 20)
        hits = [r for r in rows if norm(r.get("componentModelEn") or "") == norm(mpn)
                and (r.get("stockCount") or 0) > 0]
        hits.sort(key=lambda r: (r.get("componentLibraryType") != "base", -(r.get("stockCount") or 0)))
        ok = None
        for h in hits:
            uv = uni_value(mpn)
            if uv is not None:
                ov = ohms_in(h.get("erpComponentName") or "")
                if ov is None or abs(ov - uv) > 1e-6 * max(1, uv):
                    continue
            ok = h
            break
        if not ok:
            print(f"NO MATCH  {mpn}  ({len(rows)} rows: "
                  + ", ".join((r.get('componentModelEn') or '')[:24] for r in rows[:4]) + ")")
            continue
        codes[mpn] = {"lcsc": ok["componentCode"], "stock": ok.get("stockCount"),
                      "type": ok.get("componentLibraryType"),
                      "name": ok.get("erpComponentName")}
        print(f"OK  {mpn:26s} {ok['componentCode']:10s} {ok.get('componentLibraryType'):7s} "
              f"stock {ok.get('stockCount'):>8} {ok.get('erpComponentName')}")
        json.dump(codes, open(PATH, "w"), indent=1, ensure_ascii=False, sort_keys=True)


if __name__ == "__main__":
    main()
