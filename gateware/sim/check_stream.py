#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Check RX packets of tb_stream (PROTOCOL.md 5): header, sequence, time
stamps, OVERFLOW after drops, PPS flag, payload (ramp step 3, RAW14P
unpacking LSB first, CS16 I = k, Q = ~k)."""
import sys
fn, fmt = sys.argv[1], int(sys.argv[2])
w = [int(v) for v in open(fn).read().split()]
npk = len(w) // 8192
spp = {0: 4092, 1: 8184, 2: 9352}[fmt]
vb = {0: 16368, 1: 16368, 2: 16366}[fmt]
ok, prev, ovr_seen, pps_seen = True, None, 0, 0
def fail(m):
    global ok
    ok = False
    print("FAIL", m)
for p in range(npk):
    h = w[p * 8192: p * 8192 + 8]
    pl = w[p * 8192 + 8: (p + 1) * 8192]
    if h[0] != 0x5158 or (h[1] & 0xFF) != 1 or (h[1] >> 8) != fmt or h[2] != vb:
        fail(f"packet {p}: header {h[:3]}")
    fl, seq = h[3] & 0xFF, h[3] >> 8
    ts = h[4] | h[5] << 16 | h[6] << 32 | h[7] << 48
    if not fl & 1:
        fail("TS_VALID missing")
    if fl & 4:
        pps_seen += 1
    # samples
    if fmt == 1:
        smp = [(v >> 2) for v in pl]
    elif fmt == 2:
        smp = []
        for g in range(1169):
            bits = 0
            for j in range(7):
                bits |= pl[g * 7 + j] << (16 * j)
            smp += [(bits >> (14 * i)) & 0x3FFF for i in range(8)]
        if pl[8183] != 0:
            fail("RAW14P pad word not 0")
    else:
        smp = [pl[2 * i] for i in range(4092)]
        if any(pl[2 * i + 1] != (~pl[2 * i]) & 0xFFFF for i in range(4092)):
            fail("CS16 Q != ~I")
    step = 3 if fmt else 1
    mod = 1 << (14 if fmt else 16)
    if any((smp[i + 1] - smp[i]) % mod != step for i in range(len(smp) - 1)):
        fail(f"packet {p}: payload not continuous")
    if prev:
        pseq, pts, psmp = prev
        gap = (seq - pseq) % 256
        dt = ts - pts
        per = spp * (8 if fmt == 0 else 1)          # clocks per packet
        if dt != gap * per:
            fail(f"packet {p}: time stamp step {dt}, expected {gap * per}")
        if (smp[0] - psmp[-1]) % mod != (step * (gap - 1) * spp + step) % mod:
            fail(f"packet {p}: first sample does not follow the time stamp")
        if gap > 1:
            ovr_seen += 1
            if not fl & 2:
                fail(f"packet {p}: {gap - 1} packets dropped, no OVERFLOW flag")
        elif fl & 2:
            fail(f"packet {p}: OVERFLOW without a drop")
    prev = (seq, ts, smp)
print(f"format {fmt}: {npk} packets, drop events {ovr_seen}, PPS flags {pps_seen}")
if fmt and ovr_seen == 0:
    fail("no drop event seen (test needs one)")
print("PASS" if ok else "FAIL", f"rx packets format {fmt}")
sys.exit(0 if ok else 1)
