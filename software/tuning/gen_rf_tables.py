#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Write rf_tables.json: the sub-band bank responses for the tuning tests.

Usage: python3 gen_rf_tables.py

For each RX and TX arm, |S21| of the complete bank path (SKY13418 pair,
arm, leak paths through the other arms; calc/wb_filters.py bank_path) on a
0.25 MHz grid from 400 MHz below the arm to 400 MHz above it. The LC
designs come from calc/wb_filters.json (the values on the board), the SAW
models and the switch S-parameters from calc/wb_filters.py (SKY13418 S9P
files in XQSDR_CACHE, downloaded by wb_filters.py on first use).

Run it again after calc/wb_filters.py changes the bank (the test checks the
arm bands against calc/wb_filters.json).

Values are stored as integers in 0.01 dB (|S21| in dB, so negative).
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CALC = os.path.normpath(os.path.join(HERE, "..", "..", "calc"))
STEP = 0.25e6
SPAN = 400e6


def main():
    sys.path.insert(0, CALC)
    saved = sys.argv
    sys.argv = [saved[0]]            # wb_filters reads sys.argv at import
    import wb_filters as W
    sys.argv = saved
    src = json.load(open(os.path.join(CALC, "wb_filters.json")))
    designs = {n: dict(ind=d["inductor_family"], lad=[tuple(a) for a in d["ladder"]])
               for n, d in src["lc"].items()}
    sw = W.Switch()
    out = {"generated_by": "software/tuning/gen_rf_tables.py",
           "source": "calc/wb_filters.json + calc/wb_filters.py bank_path",
           "unit": "0.01 dB, |S21| of the bank path",
           "pga_gain_db": [[f * 1e9, g] for f, g in W.PGA_G],
           "rx": {}, "tx": {}}
    for key, arms in (("rx", W.ARMS_RX), ("tx", W.ARMS_TX)):
        for port, a in arms.items():
            if not a["band"]:
                continue
            lo, hi = a["band"]
            start = max(1e6, lo - SPAN)
            n = int(round((hi + SPAN - start) / STEP)) + 1
            f = start + STEP * np.arange(n)
            m, l = W.bank_path(arms, sw, port, f, designs)
            db = 20 * np.log10(np.maximum(m + l, 1e-12))
            out[key][port] = {"band_hz": [lo, hi], "start_hz": start, "step_hz": STEP,
                              "s21_cdb": [int(round(x * 100)) for x in db]}
            print(f"{key} {port}: {lo / 1e6:.1f}-{hi / 1e6:.1f} MHz, {n} points")
    # wb_filters image results, to check the table reproduction
    out["wb_filters_image_worst"] = {
        p: [[r["if_MHz"], r["worst_dB"]] for r in v["image"]]
        for p, v in src["rx_bank"].items() if "image" in v}
    path = os.path.join(HERE, "rf_tables.json")
    with open(path, "w") as fo:
        json.dump(out, fo, separators=(",", ":"))
    print("wrote", path, os.path.getsize(path), "bytes")


if __name__ == "__main__":
    main()
