#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bit-exact check of xq_iq_eq (TIMING.md G10: 8-tap Q FIR, gain, phase).
Line 0: gI gQ ph i_dly q_dly h0..h7. Then: re, im applied in this clock and
the outputs seen in this clock. Finds the latency (constant, the same for I
and Q)."""
import sys
L = open(sys.argv[1]).read().split("\n")
c = [int(v) for v in L[0].split()]
gi, gq, ph, idl, qdl = c[:5]
h = c[5:13]
d = [[int(v) for v in l.split()] for l in L[1:] if l.strip()]
re = [r[0] for r in d]; im = [r[1] for r in d]; oi = [r[2] for r in d]; oq = [r[3] for r in d]
n = len(re)
at = lambda x, k: x[k] if 0 <= k < n else 0
sat = lambda v: max(-131072, min(131071, v))
ei, eq = [], []
for t in range(n):
    rd = lambda k: at(re, k - idl)
    qd = lambda k: at(im, k - qdl)
    f = sat((sum(h[k] * qd(t - k) for k in range(8)) + 32768) >> 16)
    ei.append((gi * rd(t - 3) + 16384) >> 15)
    eq.append((gq * f + ph * rd(t - 3) + 16384) >> 15)
best = None
for lat in range(4, 20):
    if all(oi[t + lat] == ei[t] and oq[t + lat] == eq[t] for t in range(50, n - 25)):
        best = lat
        break
print(f"gI {gi} gQ {gq} ph {ph} delays {idl} {qdl} taps {h}: latency {best}")
ok = best is not None
print("PASS" if ok else "FAIL", "iq equaliser (8-tap Q FIR) bit-exact")
sys.exit(0 if ok else 1)
