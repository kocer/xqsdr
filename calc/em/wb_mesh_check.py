#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Mesh check of the openEMS co-simulation: lc_1690 with the normal mesh
(0.1 mm near the copper) and a coarse mesh (0.15 mm, EMS_FINE=0.15, run
into /var/tmp/xqsdr-build/ems_coarse). Same part values (as designed and
the retuned values of wb_lc_1690_cosim.json) on both networks.
Usage: python3 wb_mesh_check.py   -> wb_mesh_check.json"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wb_lc_cosim as C
import wb_lc_ems as E
from wb_lc_layout import build_variant
import wb_filters as W

name = "lc_1690"
ports = build_variant(name).ports
mask = C.with_floor(W.LC_DESIGNS[name]["mask"])
rt = json.load(open(os.path.join(HERE, f"wb_{name}_cosim.json")))
out = {}
for tag, work in (("mesh 0.10 mm", E.WORK), ("mesh 0.15 mm", "/var/tmp/xqsdr-build/ems_coarse")):
    C.WORK = work
    f, S = C.smatrix(name, len(ports) + 2)
    res = {}
    for vt, vals in (("as designed", None),
                     ("retuned", [v for a in rt["retuned_ladder"] for v in a[1:]])):
        s21, s11 = C.reduce(f, S, ports, vals)
        hi = f >= C.F_EM_MIN
        m = C.metrics(f[hi], s21[hi], s11[hi], mask)
        res[vt] = m
    out[tag] = res
    print(tag, json.dumps(res), flush=True)
json.dump(out, open(os.path.join(HERE, "wb_mesh_check.json"), "w"), indent=1)
