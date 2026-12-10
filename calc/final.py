#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Final assembly of the filter designs.

- Reads hf_filters.json (main board) and pa_lpf_real.json (PA board).
- Attaches the JLC part of each inductor and capacitor. The designs use only
  values in JLC stock (parts.py: JLC_L, cap_table from jlc_cache.json).
- Applies the part merges of merge.py (part_merges.json, PLAN.md S8): one
  code per value, and value merges checked with the same Monte Carlo.
- Re-checks the JLC stock of each part that the designs use (--refresh).
- Repeats the Monte Carlo of the main-board filters with 1000 samples.
- Cross-checks each design with ngspice (spicecheck.py).
- Writes filters_final.json.

The stock scan that fills jlc_cache.json: scan_caps() (--scan).

Usage: python3 final.py [--refresh] [--scan]
"""
import json, math, os, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from ladder import kinds, E24
from parts import JLC_L, l_tol
from synth import report, passes, fmt
import spicecheck
import hf_filters as HF
import pa_lpf as PA
import merge

CACHE = os.path.join(HERE, "jlc_cache.json")


def code3(pf):
    """Yageo/EIA capacitance code: 2R2, 100, 101, 152 ..."""
    if pf < 10:
        return f"{pf:.1f}".replace(".", "R")
    e = int(math.floor(math.log10(pf))) - 1
    return f"{int(round(pf / 10 ** e)):02d}{e}"


def jlc_query(mpns):
    """Exact-MPN JLC query. Returns dict mpn -> {code, stock, ...} or None."""
    argv = sys.argv
    sys.argv = [argv[0]]
    import jlc
    sys.argv = argv

    def one(m):
        for r in jlc.q(m, page_size=10):
            if (r.get("componentModelEn") or "").upper() == m.upper():
                return m, {"code": r.get("componentCode"), "stock": r.get("stockCount") or 0,
                           "price": jlc.price1(r), "lib": r.get("componentLibraryType"),
                           "desc": (r.get("describe") or "")[:80]}
        return m, None
    with ThreadPoolExecutor(8) as ex:
        return dict(ex.map(one, mpns))


def scan_caps():
    """Fill jlc_cache.json with the Yageo C0G series used by the designs."""
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    vals = sorted({round(m * 10 ** d, 3) for d in range(0, 5) for m in E24
                   if 1 <= m * 10 ** d <= 22000})
    pats_small = ["CC0402BRNPO9BN", "CC0603BRNPO9BN"]
    pats = ["CC0402FRNPO9BN", "CC0603FRNPO9BN", "CC0805FRNPO9BN", "CC0603JRNPO9BN",
            "CC0805JRNPO9BN", "CC1206FRNPO9BN", "CC1206JRNPO9BN", "CC0805FRNPO0BN",
            "CC0805GRNPO0BN", "CC1206FRNPO0BN", "CC0805JRNPO0BN", "CC1206JRNPO0BN",
            "CC1206JRNPOABN", "CC1206GRNPOABN", "CC1206JRNPOBBN", "CC1206JKNPOCBN"]
    mpns = [p + code3(pf) for pf in vals for p in (pats_small if pf < 10 else pats)]
    todo = [m for m in mpns if m not in cache]
    cache.update(jlc_query(todo))
    json.dump(cache, open(CACHE, "w"), indent=1)


def main():
    if "--scan" in sys.argv:
        scan_caps()
    hf = json.load(open(os.path.join(HERE, "hf_filters.json")))
    pa = json.load(open(os.path.join(HERE, "pa_lpf_real.json")))
    out = {"date": "2026-12-10",
           "notes": ["Values in F, H and ohm in 'ladder'. Each ladder runs from the source "
                     "port (main board: filter input; PA board: PA drain side) to the load port.",
                     "Monte Carlo: uniform tolerances of the stocked part grades, inductor "
                     "loss factor 0.8 to 1.25.",
                     "Method and part models: calc/FILTERS.md."],
           "main_board": {}, "pa_board": {}}
    for n in HF.SPECS:
        if n not in hf:
            continue
        sel = hf[n]["selected"]
        lad = merge.main_ladder(n, [tuple(a) for a in sel["ladder"]])
        merged = lad != [tuple(a) for a in sel["ladder"]]
        spec = HF.SPECS[n]
        env = HF.env_for(n)
        fam = spec["fam"]
        comps = []
        for i, arm in enumerate(lad):
            for v, k in zip(arm[1:], kinds([arm])):
                if k == "L":
                    mpn, code, stock = JLC_L.get((fam, int(round(v * 1e9))), (None, None, 0))
                    comps.append({"arm": i, "pos": arm[0], "type": "L",
                                  "value_nH": round(v * 1e9, 1), "count": 1,
                                  "mpn": mpn, "jlc": code, "stock": stock,
                                  "tol": l_tol(fam, v * 1e9)})
                else:
                    p = merge.main_cpart(v)
                    comps.append({"arm": i, "pos": arm[0], "type": "C",
                                  "value_pF": round(v * 1e12, 3), "count": p.get("count", 1),
                                  "part_value_pF": p["pf"] / p.get("count", 1)
                                  if p.get("count", 1) > 1 else p["pf"],
                                  "mpn": p["mpn"], "jlc": p["jlc"],
                                  "stock": p["stock"], "pkg": p["pkg"], "volt": p["volt"],
                                  "tol": p["tol_rel"]})
        rep = report(lad, spec["mask"], env, HF.ltol_fn(fam), n=1000, seed=11,
                     ctol=merge.main_ctol)
        f1, f2 = HF.edges(spec["mask"])
        fpass = list(np.linspace(f1, f2, 5))
        fstop = [x for seg in spec["mask"]["stop"] for x in (seg[0], seg[1])][:6]
        sc = spicecheck.check(lad, env, fpass, fstop)
        out["main_board"][n] = {
            "topology": sel["label"], "inductor_family": fam, "inductors": sel["nL"],
            "mask": spec["mask"], "pass_mc": passes(rep, "mc"), "pass_nominal": passes(rep, "nom"),
            "report": rep, "info_attenuation_dB": HF.info(n, lad) if merged else sel.get("info"),
            "components": comps, "ladder": [list(a) for a in lad],
            "summary": fmt(lad) if merged else sel["fmt"],
            "ngspice": sc,
        }
        print(f"{n:12s} MC {'PASS' if passes(rep) else 'FAIL'}  nL {sel['nL']}  "
              f"ngspice dS21 pass {sc['max_dS21_pass_dB']} stop {sc['max_dS21_stop_dB']}", flush=True)

    for q in pa:
        # older runs stored numpy booleans as 0.0/1.0
        q["meets_targets_mc"] = bool(q["meets_targets_mc"])
        for i in q["inductors"]:
            i["current_ok"] = bool(i["current_ok"])
        for a in q["alternatives"]:
            a["ok"] = bool(a["ok"])
        lad = [tuple(a) for a in q["ladder"]]
        flo, fhi = q["band_MHz"]
        # independent Monte Carlo check (1000 samples, other seed)
        # tolerances of the selected parts (pa_lpf.cap_tols gives the part
        # of the lowest rating, which is not always the selected part)
        nom, worst = PA.mc(q["name"], lad, q["strings_nH"], flo * 1e6, fhi * 1e6,
                           merge.pa_tols(q), n=1000, seed=21)
        t = q["targets"]
        q["mc_check_1000"] = {k: round(v, 2) for k, v in worst.items()}
        q["meets_targets_mc_1000"] = bool(worst["RL"] >= t["RL_dB"] - 3 and worst["A2"] >= t["A2_dB"]
                                          and worst["A3"] >= t["A3_dB"])
        sc = spicecheck.check(lad, PA.ENV, list(np.linspace(flo * 1e6, fhi * 1e6, 5)),
                              [2 * flo * 1e6, 3 * flo * 1e6, 5 * flo * 1e6])
        q["ngspice"] = sc
        out["pa_board"][q["name"]] = q
        print(f"PA {q['name']:7s} MC1000 {'PASS' if q['meets_targets_mc_1000'] else 'FAIL'} "
              f"{q['mc_check_1000']}  ngspice dS21 pass {sc['max_dS21_pass_dB']} "
              f"stop {sc['max_dS21_stop_dB']}", flush=True)

    if "--refresh" in sys.argv:
        used = set()
        for r in out["main_board"].values():
            used |= {c["mpn"] for c in r["components"] if c["mpn"]}
        for q in out["pa_board"].values():
            for i in q["inductors"]:
                used |= set(i["mpn"])
            for c in q["capacitors"]:
                if c.get("part"):
                    used.add(c["part"]["mpn"])
                if c.get("dc_block"):
                    used.add(c["dc_block"]["mpn"])
        now = jlc_query(sorted(used))
        out["stock_check"] = {m: (v["stock"] if v else None) for m, v in now.items()}
        low = {m: s for m, s in out["stock_check"].items() if not s or s < 100}
        print("stock below 100:", low)
    json.dump(out, open(os.path.join(HERE, "filters_final.json"), "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
