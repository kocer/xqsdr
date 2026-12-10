#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""NCO spur check. The frequency word is a multiple of 2**14, so the
sequence repeats every 2**18 samples and a 2**18-point FFT is coherent
(no window). Reports the carrier amplitude, the largest spur (dBc), the
image (negative frequency of cos + j sin) and checks the limits.
  check_nco.py FILE FREQ_HEX MIN_SFDR_DB"""
import sys
import numpy as np
fn, fw, lim = sys.argv[1], int(sys.argv[2], 16), float(sys.argv[3])
d = np.loadtxt(fn)
n = 1 << 18
z = (d[:n, 0] + 1j * d[:n, 1])
Z = np.abs(np.fft.fft(z)) / n
k = (fw * n) >> 32
car = Z[k]
img = Z[-k]
Z2 = Z.copy(); Z2[k] = 0
spur_i = int(np.argmax(Z2))
sfdr = 20 * np.log10(car / Z2[spur_i])
print(f"carrier bin {k} amplitude {car:.1f} (ideal 131071), largest spur at bin {spur_i}: "
      f"SFDR {sfdr:.1f} dBc, image {20*np.log10(img/car + 1e-30):.1f} dBc")
ok = sfdr >= lim and abs(car / 131071 - 1) < 1e-3
print("PASS" if ok else "FAIL", f"nco SFDR >= {lim} dB")
sys.exit(0 if ok else 1)
