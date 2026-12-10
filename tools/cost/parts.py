#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Part data from JLCPCB (assembly library) and LCSC (lifecycle), with a cache.

JLCPCB query: the same public endpoint as jlc.py at the repository root.
For each LCSC code the JLC row gives the price tiers, the JLC stock, the
library type ("base" = basic, "expand" = extended), the "preferred" flag,
the attrition (lossNumber) and the minimum quantities. The LCSC detail
gives the lifecycle ("productCycle": normal, notRecommended, discontinued,
...) and the LCSC stock.

The cache is a JSON file (default ~/.cache/xqsdr-cost/parts.json, or
$XQSDR_COST_CACHE). An entry is used for 24 h.

Usage as a script: parts.py C1550762 C57294 ...   (prints one line each)
"""
import json, os, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

JLC_URL = ("https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/"
           "selectSmtComponentList")
LCSC_URL = "https://wmsc.lcsc.com/ftps/wm/product/detail?productCode="
CACHE = os.environ.get("XQSDR_COST_CACHE",
                       os.path.expanduser("~/.cache/xqsdr-cost/parts.json"))
MAX_AGE = 86400
UA = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"}
_lock = threading.Lock()


def _get(req, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                print(f"  !! {req.full_url[:80]}: {e}", file=sys.stderr)
                return None
            time.sleep(1.5 * (i + 1))


def jlc_row(code):
    body = json.dumps({"keyword": code, "currentPage": 1, "pageSize": 10}).encode()
    d = _get(urllib.request.Request(JLC_URL, data=body, headers=UA))
    rows = ((d or {}).get("data") or {}).get("componentPageInfo", {}) or {}
    for x in rows.get("list") or []:
        if x.get("componentCode") == code:
            return {
                "model": x.get("componentModelEn") or "",
                "brand": x.get("componentBrandEn") or "",
                "pkg": x.get("componentSpecificationEn") or "",
                "type": x.get("componentTypeEn") or "",
                "desc": x.get("describe") or "",
                "stock": x.get("stockCount") or 0,
                "lib": x.get("componentLibraryType") or "",
                "pref": str(x.get("preferredComponentFlag")) == "True",
                "loss": x.get("lossNumber") or 0,
                "least": x.get("leastPatchNumber") or 0,
                "min_buy": x.get("minPurchaseNum") or 1,
                "buyable": str(x.get("isBuyComponent")) == "1",
                "no_buy_reason": x.get("noBuyReason"),
                "prices": sorted([(p["startNumber"], p["endNumber"], p["productPrice"])
                                  for p in (x.get("componentPrices") or [])
                                  if p.get("productPrice") is not None]),
                "datasheet": x.get("dataManualUrl") or "",
            }
    return None


def lcsc_row(code):
    d = _get(urllib.request.Request(LCSC_URL + code, headers={"User-Agent": "Mozilla/5.0"}))
    r = (d or {}).get("result") or {}
    if not r:
        return None
    return {"cycle": r.get("productCycle") or "", "lcsc_stock": r.get("stockNumber") or 0,
            "lcsc_prices": sorted([(p.get("ladder"), p.get("usdPrice") or p.get("productPrice"))
                                   for p in (r.get("productPriceList") or [])
                                   if p.get("ladder") is not None])}


def _load():
    if os.path.exists(CACHE):
        try:
            return json.load(open(CACHE))
        except ValueError:
            return {}
    return {}


def _save(cache):
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    tmp = CACHE + ".tmp"
    json.dump(cache, open(tmp, "w"))
    os.replace(tmp, CACHE)


def fetch(codes, workers=6, refresh=False):
    """Return {code: {"jlc": row or None, "lcsc": row or None}}."""
    cache = _load()
    now = time.time()
    todo = [c for c in sorted(set(codes))
            if refresh or c not in cache or now - cache[c]["t"] > MAX_AGE]

    def one(c):
        j, l = jlc_row(c), lcsc_row(c)
        with _lock:
            cache[c] = {"t": time.time(), "jlc": j, "lcsc": l}
        return c

    if todo:
        print(f"querying {len(todo)} codes (JLC + LCSC) ...", file=sys.stderr)
        with ThreadPoolExecutor(workers) as ex:
            for i, _ in enumerate(ex.map(one, todo), 1):
                if i % 25 == 0:
                    print(f"  {i}/{len(todo)}", file=sys.stderr)
                    with _lock:
                        _save(cache)
        _save(cache)
    return {c: cache[c] for c in set(codes)}


def unit_price(prices, n):
    """Unit price for an order of n pieces from [(start, end, price)]."""
    if not prices:
        return None
    best = prices[0][2]
    for start, end, p in prices:
        if n >= start:
            best = p
    return best


if __name__ == "__main__":
    for c, v in sorted(fetch(sys.argv[1:]).items()):
        j, l = v["jlc"] or {}, v["lcsc"] or {}
        print(f"{c:10s} {j.get('model', '?')[:26]:26s} {j.get('lib', '?'):6s} "
              f"stock {j.get('stock', 0):>8} lcsc {l.get('lcsc_stock', 0):>8} "
              f"cycle {l.get('cycle', '?'):10s} p1 {unit_price(j.get('prices'), 1)}")
