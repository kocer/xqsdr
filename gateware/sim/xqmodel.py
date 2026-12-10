# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bit-exact Python models of the gateware filters (integer arithmetic)."""
import os
import re
import numpy as np

RTL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rtl")


def coefs(name):
    """Read a coefficient ROM from rtl/xq_coefs.v."""
    txt = open(os.path.join(RTL, "xq_coefs.v")).read()
    body = txt.split(f"module {name}")[1].split("endmodule")[0]
    vals = {}
    for m in re.finditer(r"(\d+)'d(\d+): rom = (-?)18'sd(\d+);", body):
        vals[int(m.group(2))] = int(m.group(4)) * (-1 if m.group(3) else 1)
    return [vals[i] for i in range(len(vals))]


def ddc_taps():
    h = coefs("xq_coef_ddc")
    return h + h[::-1]          # 48 taps


def duc_taps():
    c = coefs("xq_coef_duc")    # even phase h[0], h[2], ...
    h = [0] * 32
    for j, v in enumerate(c):
        h[2 * j] = v
        h[2 * j + 1] = c[15 - j]
    return h


def wrap(v, w):
    m = 1 << w
    v = v % m
    return v - m if v >= m // 2 else v


def sat(v, w):
    hi = (1 << (w - 1)) - 1
    return max(-hi - 1, min(hi, v))


def cic_dec(x, rlog, K=5, WIN=18, WOUT=17, RLMAX=7):
    """x: list of ints, one per clock. Returns decimated outputs."""
    W = WIN + K * RLMAX
    N = 1 << rlog
    integ = [0] * K
    out = []
    z = [0] * K
    sh = K * rlog + (WIN - WOUT)
    cnt = 0
    for v in x:
        # integrators use the previous values (registered pipeline)
        prev = integ[:]
        integ[0] = wrap(prev[0] + v, W)
        for k in range(1, K):
            integ[k] = wrap(prev[k] + prev[k - 1], W)
        if cnt == N - 1:
            s = prev[K - 1]           # value registered at this clock
            cnt = 0
            for k in range(K):
                y = wrap(s - z[k], W)
                z[k] = s
                s = y
            r = (s + (1 << (sh - 1))) >> sh
            out.append(sat(r, WOUT))
        else:
            cnt += 1
    return out


def fir_dec2(s, gain, OW=16):
    h = ddc_taps()
    sh = 18 - gain
    out = []
    buf = [0] * 48
    for t, v in enumerate(s):
        buf = [v] + buf[:-1]
        if t % 2 == 1:
            acc = sum(hk * bk for hk, bk in zip(h, buf))
            r = (acc + (1 << (sh - 1))) >> sh
            out.append((sat(r, OW), int(r != sat(r, OW))))
    return out
