#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bit-exact check of xq_iq_eq. Each line: input re, im applied in this
clock and the outputs seen in this clock. Finds the latency (constant, the same for I and Q)."""
import sys
import numpy as np
L = open(sys.argv[1]).read().split("\n")
gi, gq, ph, t0, t1, t3, t4, idl, qdl = [int(v) for v in L[0].split()]
d = np.array([[int(v) for v in l.split()] for l in L[1:] if l.strip()], dtype=object)
re, im, oi, oq = d[:, 0], d[:, 1], d[:, 2], d[:, 3]
n = len(re)
def at(x, k):
    return x[k] if 0 <= k < n else 0
ei, eq = [], []
for t in range(n):
    rd = lambda k: at(re, k - idl)
    qd = lambda k: at(im, k - qdl)
    si = gi * rd(t - 2)
    sq = gq * qd(t - 2) + ph * rd(t - 2) + t0 * qd(t) + t1 * qd(t - 1) + t3 * qd(t - 3) + t4 * qd(t - 4)
    ei.append((si + 16384) >> 15)
    eq.append((sq + 16384) >> 15)
best = None
for lat in range(4, 16):
    m = sum(1 for t in range(50, n - 20) if oi[t + lat] != ei[t] or oq[t + lat] != eq[t])
    if m == 0:
        best = lat
        break
print(f"coefficients gi {gi} gq {gq} ph {ph} taps {t0} {t1} {t3} {t4} delays {idl} {qdl}: latency {best}")
ok = best is not None
print("PASS" if ok else "FAIL", "iq equaliser bit-exact")
sys.exit(0 if ok else 1)
