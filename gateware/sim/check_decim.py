#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Compare tb_decim output with the bit-exact model. check_decim.py PREFIX RLOG GAIN"""
import sys
import numpy as np
import xqmodel as m
pfx, rlog, gain = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
x = np.loadtxt(pfx + "_in.txt", dtype=np.int64)
c = np.loadtxt(pfx + "_cic.txt", dtype=np.int64)
f = np.loadtxt(pfx + "_fir.txt", dtype=np.int64)
ok = True
for rail in (0, 1):
    ce = m.cic_dec([int(v) for v in x[:, rail]], rlog)
    n = min(len(ce), len(c))
    bad = np.nonzero(np.array(ce[:n]) != c[:n, rail])[0]
    fe = m.fir_dec2(ce, gain)
    nf = min(len(fe), len(f))
    fbad = np.nonzero(np.array([v for v, _ in fe[:nf]]) != f[:nf, rail])[0]
    print(f"rail {rail}: CIC {n} samples, {len(bad)} mismatches; FIR {nf} samples, {len(fbad)} mismatches")
    if len(bad):
        print("  first CIC mismatch", bad[0], ce[bad[0]], c[bad[0], rail])
    if len(fbad):
        print("  first FIR mismatch", fbad[0], fe[fbad[0]], f[fbad[0], rail])
    ok = ok and n > 100 and nf > 50 and not len(bad) and not len(fbad)
print("PASS" if ok else "FAIL", f"CIC + FIR bit-exact, rlog {rlog}, gain {gain}")
sys.exit(0 if ok else 1)
