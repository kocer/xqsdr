#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Cascade budget for the wideband receive converter, per image-handling option.

Values marked DS come from datasheets (offline library / JLC catalogue);
values marked ASSUMED must be replaced once the actual part is chosen.
"""
import math

def db2lin(x): return 10 ** (x / 10)
def lin2db(x): return 10 * math.log10(x)

# --- parts -------------------------------------------------------------------
# PGA-103+ DS (Mini-Circuits, VD=5 V): gain 26.5@50M 22.1@400M 16.2@1G 11.0@2G 8.1@3G
# NF 0.5@0.05-0.4G 0.6@1G 0.9@2G ; OIP3 ~ +45 dBm @2G
LNA_G = {145: 25.3, 435: 21.8, 1575: 13.2, 2440: 9.7}      # DS, interpolated
LNA_NF = {145: 0.5, 435: 0.5, 1575: 0.75, 2440: 1.0}       # DS, interpolated
LNA_OIP3 = 44.0                                             # DS ~45 @2G, 1 dB margin
SW_IL = {145: 0.5, 435: 0.5, 1575: 0.8, 2440: 1.0}          # ASSUMED SPxT switch
BPF_IL = {145: 2.0, 435: 2.0, 1575: 2.5, 2440: 3.0}         # ASSUMED band filter
MIX = dict(g=1.5, nf=11.6, iip3=27.0)                       # DS LTC5510
IQD = dict(g=6.9, nf=10.9, iip3=30.0)                       # DS ADL5380 (400M-6G)
IF_FILT_IL = 1.0                                            # ASSUMED
IFAMP = dict(g=20.0, nf=3.0, oip3=38.0)                     # ASSUMED (GALI-74 class)

# AD9251-80 DS: SNR 74.3 dBFS, 2 Vpp. Full scale referred to 50 ohm ASSUMED +10 dBm.
ADC_FS = 10.0
ADC_SNR = 74.3
FS = 80e6

def adc_snr(f_if, tj):
    jit = -20 * math.log10(2 * math.pi * f_if * tj)
    return -lin2db(db2lin(-ADC_SNR) + db2lin(-jit))

def adc_stage(f_if, tj):
    # noise density -> equivalent noise figure of the ADC as a 50 ohm stage
    nsd = ADC_FS - adc_snr(f_if, tj) - lin2db(FS / 2)
    return dict(g=0.0, nf=nsd + 174.0, iip3=99.0)

def passive(il):
    return dict(g=-il, nf=il, iip3=99.0)

def amp(g, nf, oip3):
    return dict(g=g, nf=nf, iip3=oip3 - g)

def cascade(stages):
    g, F, ip = 0.0, None, 0.0
    for s in stages:
        if F is None:
            F = db2lin(s["nf"])
        else:
            F += (db2lin(s["nf"]) - 1) / db2lin(g)
        ip += db2lin(g) / db2lin(s["iip3"])
        g += s["g"]
    return g, lin2db(F), -lin2db(ip)

def bpf_rej(f, f0, bw, n=5):
    """Butterworth band-pass attenuation (dB) of an n-pole filter."""
    x = (f / f0 - f0 / f) * f0 / bw
    return 10 * math.log10(1 + x ** (2 * n))

def report(name, f, stages, f_if, img_rej):
    g, nf, iip3 = cascade(stages)
    mds = -174 + nf + lin2db(500)
    clip = ADC_FS - g
    sfdr = 2 / 3 * (iip3 - mds)
    print(f"  {f:5d} MHz  gain {g:5.1f} dB  NF {nf:4.1f} dB  IIP3 {iip3:+5.1f} dBm  "
          f"MDS(500Hz) {mds:6.1f} dBm  ADC clip {clip:+5.1f} dBm  "
          f"SFDR3 {sfdr:5.1f} dB  ADC SNR@IF {adc_snr(f_if, TJ):4.1f}  image {img_rej}")

TJ = 0.5e-12
BANDS = {145: (141.5, 13), 435: (435, 10), 1575: (1450, 500), 2440: (2400, 200)}
SUB = {145: (141.5, 13), 435: (435, 10), 1575: (1580, 110), 2440: (2440, 90)}

def chain_single(f, f_if):
    return [amp(LNA_G[f], LNA_NF[f], LNA_OIP3), passive(SW_IL[f]), passive(BPF_IL[f]),
            passive(SW_IL[f]), MIX, passive(IF_FILT_IL),
            amp(IFAMP["g"], IFAMP["nf"], IFAMP["oip3"]), adc_stage(f_if, TJ)]

def chain_iq(f, f_if):
    return [amp(LNA_G[f], LNA_NF[f], LNA_OIP3), passive(SW_IL[f]), passive(BPF_IL[f]),
            passive(SW_IL[f]), IQD, passive(IF_FILT_IL),
            amp(IFAMP["g"], IFAMP["nf"], IFAMP["oip3"]), adc_stage(f_if, TJ)]

def img_single(f, filt, f_if, n=5):
    f0, bw = filt
    best = max(bpf_rej(f - 2 * f_if, f0, bw, n), bpf_rej(f + 2 * f_if, f0, bw, n))
    return f"{best:5.1f} dB (best LO side, {n}-pole)"

print(f"jitter {TJ*1e12:.1f} ps; full scale {ADC_FS:+.0f} dBm ASSUMED\n")
print("O0  current plan: IF 30 MHz, wide filters (1.2-1.7 G, 2.3-2.5 G)")
for f in BANDS: report("O0", f, chain_single(f, 30e6), 30e6, img_single(f, BANDS[f], 30))
print("\nA   IF 60 MHz (2nd Nyquist) + sub-band filters <=110 MHz")
for f in SUB: report("A", f, chain_single(f, 60e6), 75e6, img_single(f, SUB[f], 60))
print("\nA'  IF 30 MHz + sub-band filters <=50 MHz (more filters)")
SUB2 = {145: (141.5, 13), 435: (435, 10), 1575: (1575, 50), 2440: (2440, 50)}
for f in SUB2: report("A'", f, chain_single(f, 30e6), 35e6, img_single(f, SUB2[f], 30))
print("\nB   IQ demod (ADL5380, >=400 MHz) on both ADC channels, wide filters")
for f in (435, 1575, 2440):
    report("B", f, chain_iq(f, 20e6), 20e6, "30-35 dB raw / 50-60 dB calibrated (+filter)")
print("    145 MHz is below ADL5380 range -> LTC5510 path kept for 2 m")

print("\nC   wide filters + LO side choice, IF 30: share of band with image > 40 dB down")
for f, (f0, bw) in BANDS.items():
    lo, hi = f0 - bw / 2, f0 + bw / 2
    pts = [lo + i * (hi - lo) / 400 for i in range(401)]
    ok = sum(1 for p in pts if max(bpf_rej(p - 60, f0, bw), bpf_rej(p + 60, f0, bw)) > 40)
    print(f"  {f0:7.1f} MHz +-{bw/2:5.1f}: {100*ok/len(pts):5.1f} % of band usable")

def chain_two_lna(f, f_if):
    st = chain_single(f, f_if)
    return st[:4] + [amp(LNA_G[f], LNA_NF[f], LNA_OIP3)] + st[4:]

print("\nA+  as A, second PGA-103+ after the band filter, 7-pole sub-band filters")
for f in SUB: report("A+", f, chain_two_lna(f, 60e6), 75e6, img_single(f, SUB[f], 60, 7))
print("\nB+  as B, second PGA-103+ after the band filter")
for f in (435, 1575, 2440):
    st = chain_iq(f, 20e6); st = st[:4] + [amp(LNA_G[f], LNA_NF[f], LNA_OIP3)] + st[4:]
    report("B+", f, st, 20e6, "50-60 dB calibrated")
