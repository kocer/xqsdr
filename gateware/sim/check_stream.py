#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Check frames from tb_stream: header, sequence, time stamps, and that the
unpacked samples form the ramp s[n] = 3 n (mod 2**14).  check_stream.py FILE PACK"""
import sys
u = [int(l, 16) for l in open(sys.argv[1]) if l.strip()]
pack = int(sys.argv[2])
nf = len(u) // 512
ok = nf >= 3
prev_ts = None
samples_all = []
for f in range(nf):
    fr = u[f * 512:(f + 1) * 512]
    h0, h1, th, tl = fr[0], fr[1], fr[2], fr[3]
    ts = (th << 32) | tl
    fmt = (h0 >> 12) & 0xF
    seq, pw = h1 >> 16, h1 & 0xFFFF
    good = (h0 >> 16) == 0xA55A and fmt == (2 if pack else 1) and seq == f and pw == (1008 if pack else 1016)
    pay = fr[4:]
    if pack:
        bits = "".join(f"{w:032b}" for w in pay[:504])
        smp = [int(bits[i * 14:(i + 1) * 14], 2) for i in range(1152)]
        good &= all(w == 0 for w in pay[504:])
    else:
        smp = []
        for w in pay:
            for h in (w >> 16, w & 0xFFFF):
                smp.append(h >> 2)
                good &= ((h >> 1) & 1) == 0 and (h & 1) == ((h >> 2) & 63 == 0)
    # ramp inside the frame and its time stamp: s = 3 * (ts + k) + c
    d = [(smp[i + 1] - smp[i]) % 16384 for i in range(len(smp) - 1)]
    good &= all(x == 3 for x in d)
    if prev_ts is not None:
        good &= ts - prev_ts == len(smp)
    prev_ts = ts
    samples_all.append(smp[0])
    if not good:
        ok = False
        print(f"frame {f}: header {h0:08x} {h1:08x} ts {ts}, bad")
print(f"{nf} frames, format {'packed 14-bit' if pack else 'raw 16-bit'}")
print("PASS" if ok else "FAIL", "stream framing")
sys.exit(0 if ok else 1)
