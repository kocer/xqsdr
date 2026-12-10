#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: the 7 PA low-pass filters on the board netlist (AC analysis).

The calc/ Monte Carlo (FILTERS.md 5) uses the filter alone between a
4.5 ohm source and 50 ohm. This bench uses the complete board in the
transmit state (bias on, no RF): the drain capacitances (2 x Coss), the
drain chokes (SRF 7 MHz), the clamp diodes, the relay contacts (5 nH per
pole, 0.8 pF open), the six unused filters on the two buses, the T/R relay
and the coupler at the antenna port.
Source: 1 A AC current at PA_RF_OUT (after the drain DC blocks). The node
also has the output impedance of the PA itself (the drain-gate feedback
makes it about 4.5 ohm); a run with band code 0 (no filter) gives it, and
the bench removes it. The filter results then use an ideal 4.5 ohm Norton
source (FILTERS.md definition) with all board parasitics in the filter
input impedance. Load: 50 ohm from PA_ANT to PA_ANT_SH.
Results per band (definitions of FILTERS.md 5.1):
  IL   transducer loss in the band (max),
  RL   return loss of the network at PA_RF_OUT against 4.5 ohm (min),
  A2   transducer loss from 2 f_low to 3 f_low (min),
  A3   transducer loss from 3 f_low to 12 f_high (min, up to 1 GHz),
and the difference to the nominal values of calc/pa_lpf_real.json.
Limits: the Monte Carlo pass criteria of FILTERS.md 5.1: RL >= 17 dB,
A2 >= 40 dB (6 m: 45 dB), A3 >= 45 dB; IL <= nominal + 0.5 dB.
ACCEPTED DEVIATION: 12-10 m A3 limit 42 dB (about 320 MHz, 11th harmonic
and above; board parasitics; reason in hardware/pa/gen_05_lpf.py).
Band code 0 holds the bias off (valid-band term, sheet 04). The run
without a filter needs the PA output impedance with bias ON, so that run
forces PA_BAND_Y0 low (test override, no filter relay is energised).
"""
import json
import math
import os
import sys

import numpy as np

import sim
import pa_bench as PB

HERE = os.path.dirname(os.path.abspath(__file__))
LPF = {f["name"]: f for f in json.load(open(os.path.join(HERE, "..", "..", "calc",
                                                           "pa_lpf_real.json")))}
RPA = 4.5
A3_LIM = {"12-10m": 42.0}      # accepted deviation (gen_05_lpf.py docstring)


def run(text, band):
    """AC current injection at PA_RF_OUT (no other source): V/I is the
    filter input impedance in parallel with the PA output impedance."""
    tag = band or "none"
    dat = os.path.join(sim.OUT, f"bench_pa_lpf_{tag}.dat")
    force = "" if band else "Vy0_force PA_BAND_Y0 0 dc 0"   # bias on without a filter
    bench = "\n".join([PB.world(band), PB.load_r(50), "Rrf RF_HF_TX_OUT 0 50", force,
                       "Iinj 0 PA_RF_OUT dc 0 ac 1",
                       PB.opts(), PB.nodeset(band=band),
                       ".control", "op", "ac dec 400 1e6 1e9",
                       "let vo = v(pa_ant) - v(pa_ant_sh)",
                       f"wrdata {dat} vo v(pa_rf_out)", ".endc"])
    r = sim.run(text, bench, f"bench_pa_lpf_{tag}")
    d = np.loadtxt(dat)
    return r, d[:, 0], d[:, 1] + 1j * d[:, 2], d[:, 4] + 1j * d[:, 5]


def analyse(band, f, vo, vi, zpa):
    """Remove the PA output impedance zpa (band code 0 run), then apply the
    FILTERS.md definitions with an ideal 4.5 ohm Norton source."""
    zf = 1.0 / (1.0 / vi - 1.0 / zpa)            # filter bank input impedance
    hv = vo / vi                                  # filter voltage transfer
    vin = RPA * zf / (RPA + zf)                   # 1 A into RPA || zf
    il = 10 * np.log10((RPA / 4.0) / (np.abs(vin * hv) ** 2 / 50.0))
    rl = -20 * np.log10(np.abs((zf - RPA) / (zf + RPA)))
    lo, hi = LPF[band]["band_MHz"]
    lo, hi = lo * 1e6, hi * 1e6
    ib = (f >= lo) & (f <= hi)
    i2 = (f >= 2 * lo) & (f <= 3 * lo)
    i3 = (f >= 3 * lo) & (f <= min(12 * hi, 1e9))
    return {"IL": il[ib].max(), "RL": rl[ib].min(), "A2": il[i2].min(), "A3": il[i3].min(),
            "zin_mag": float(np.abs(zf[ib]).mean()), "zin_deg": float(np.degrees(np.angle(zf[ib])).mean()),
            "zpa_mag": float(np.abs(zpa[ib]).mean()), "zpa_deg": float(np.degrees(np.angle(zpa[ib])).mean())}


def main(bands):
    text = PB.netlist()
    ok = True
    out = {}
    r0, f0, _, zpa = run(text, None)          # no filter: PA output impedance
    for band in bands:
        r, f, vo, vi = run(text, band)
        a = analyse(band, f, vo, vi, zpa)
        nom = LPF[band]["nominal"]
        lim2 = 45.0 if band == "6m" else 40.0
        lim = {"IL": (None, nom["IL"] + 0.5), "RL": (17.0, None), "A2": (lim2, None),
               "A3": (A3_LIM.get(band, 45.0), None)}
        print(f"== {band}: filter input {a['zin_mag']:.2f} ohm / {a['zin_deg']:+.1f} deg, PA output "
              f"impedance {a['zpa_mag']:.2f} ohm / {a['zpa_deg']:+.1f} deg (means in band)")
        if r["_errors"]:
            print("   ngspice:", r["_errors"][:3])
            ok = False
        for k, (lo, hi) in lim.items():
            v = a[k]
            good = (lo is None or v >= lo) and (hi is None or v <= hi)
            ok &= good
            print(f"   {'PASS' if good else 'FAIL'}  {k:3s} = {v:7.2f} dB   nominal (calc) {nom[k]:6.2f}"
                  f"   MC worst {LPF[band]['mc_worst'][k]:6.2f}   limits [{lo}, {hi}]")
        out[band] = a
    json.dump(out, open(os.path.join(sim.OUT, "bench_pa_lpf.json"), "w"), indent=1)
    return ok


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1:] or PB.BANDS) else 1)
