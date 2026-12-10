#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""DUC spectrum check (coherent, 65536 points at 160 MSPS).
check_duc.py FILE MODE KB K0 AMP [--image DB] [--dc I Q] [--sfdr DB] [--car SCALE]"""
import sys
import numpy as np
a = sys.argv
fn, mode, kb, k0, amp = a[1], int(a[2]), int(a[3]), int(a[4]), float(a[5])
opt = {a[i]: a[i + 1:i + 3] for i in range(6, len(a)) if a[i].startswith("--")}
d = np.loadtxt(fn)
n = len(d)
x1 = d[:, 0] - 8192
x2 = d[:, 1] - 8192
ok = True
exp = amp / 32768 * 8192 * (float(opt["--car"][0]) if "--car" in opt else 1.0)
k = (k0 + kb) % n
if mode == 1:
    z = x1 + 1j * x2
    Z = np.fft.fft(z) / n
    car = abs(Z[k]); img = abs(Z[(-k) % n])
    print(f"IQ: carrier {car:.1f} (expected {exp:.1f}, {20*np.log10(car/exp):+.3f} dB), "
          f"image {20*np.log10(img/car + 1e-30):.1f} dBc, DC {Z[0].real:.2f} {Z[0].imag:.2f}")
    mask = np.ones(n, bool); mask[[k, (-k) % n, 0]] = False
else:
    Z = np.fft.fft(x1) / n
    car = 2 * abs(Z[k])
    print(f"real: carrier {car:.1f} (expected {exp:.1f}, {20*np.log10(car/exp):+.3f} dB), "
          f"DAC2 range {x2.min()}..{x2.max()}, DC {Z[0].real:.2f}")
    ok &= x2.min() == 0 and x2.max() == 0
    mask = np.ones(n, bool); mask[[k, (-k) % n, 0]] = False
    img = 0
spur = np.abs(Z) * mask
si = int(np.argmax(spur))
sfdr = 20 * np.log10(abs(Z[k]) / spur[si])
print(f"largest other component at bin {si} ({(si if si < n/2 else si - n) * 160e6 / n / 1e6:.3f} MHz): SFDR {sfdr:.1f} dB")
ok &= abs(20 * np.log10(car / exp)) < 0.2
if "--sfdr" in opt:
    ok &= sfdr >= float(opt["--sfdr"][0])
if "--image" in opt:
    want = float(opt["--image"][0])
    got = 20 * np.log10(img / car)
    ok &= abs(got - want) < 0.3
    print(f"image {got:.2f} dBc, expected {want:.2f}")
if "--dc" in opt:
    di, dq = float(opt["--dc"][0]), float(opt["--dc"][1])
    ok &= abs(Z[0].real - di) < 0.6 and (mode == 0 or abs(Z[0].imag - dq) < 0.6)
print("PASS" if ok else "FAIL", "duc", " ".join(a[2:]))
sys.exit(0 if ok else 1)
