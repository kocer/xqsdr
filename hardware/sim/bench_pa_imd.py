#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: two-tone third-order intermodulation, board netlist (one band).

Purpose: compare Idq 1.65 A (design before 2026-12-10) and 1.50 A (design
now, DECISIONS.md 6.2) at the same drive.
Conditions: 30-20 m filter, tones 14.15 and 14.25 MHz (100 kHz spacing,
beat period 10 us), 13.8 V input, 50 ohm antenna load. Each tone has
half the amplitude of the single-tone drive that gives 15 W at 1.65 A
(bench_pa_chain.json, 30-20 m): about 15 W PEP. Settling 5 us (filter
and DC-block transients; the bias servo, 100 Hz, does not move in this
time and the class A average current does not change with the
envelope), then 20 us (two beat periods) for the spectrum: the antenna
voltage is resampled on a uniform grid and transformed with a
rectangular window (all tones fall on bins).
Result per Idq: tone power (each), PEP, IMD3 and IMD5 in dBc (worst of
the lower and upper product, relative to one tone).
No limit: information for DECISIONS.md 6.2 (the main board uses DPD).
Usage: bench_pa_imd.py [idq ...]   (default 1.65 1.50)
Run time: about 15-30 min per Idq (run it in the background).
"""
import json
import math
import os
import sys

import numpy as np

import sim
import pa_bench as PB

BAND = "30-20m"
F1, F2 = 14.15e6, 14.25e6
DF = F2 - F1
T_SET, T_WIN = 5e-6, 20e-6


def run(text, idq, p_dbm):
    a = 2 * math.sqrt(2 * 50 * 10 ** (p_dbm / 10) / 1000) / 2      # half amplitude per tone
    T = T_SET + T_WIN
    dt = 1 / (F2 * 60)
    dat = os.path.join(sim.OUT, f"bench_pa_imd_{idq:.2f}.dat")
    bench = "\n".join([PB.world(BAND, idq=idq),
                       f"Vrf1 int_rf1 0 dc 0 sin(0 {a:.6g} {F1:.6g})",
                       f"Vrf2 int_rf int_rf1 dc 0 sin(0 {a:.6g} {F2:.6g})",
                       "Rrf int_rf RF_HF_TX_OUT 50",
                       PB.load_r(50), PB.opts(), PB.nodeset(band=BAND, isns=0.4 * idq),
                       f".tran {dt:.4g} {T:.6g} 0 {dt:.4g}",
                       ".save v(pa_ant) v(pa_ant_sh) i(vmd1) i(vmd2)",
                       ".control", "run",
                       "let vo = v(pa_ant) - v(pa_ant_sh)",
                       f"meas tran id1 avg i(vmd1) from={T_SET} to={T}",
                       f"wrdata {dat} vo", ".endc"])
    r = sim.run(text, bench, f"bench_pa_imd_{idq:.2f}", timeout=6000)
    d = np.loadtxt(dat)
    t, v = d[:, 0], d[:, 1]
    n = 4096
    tu = T_SET + np.arange(n) * (T_WIN / n)
    vu = np.interp(tu, t, v)
    spec = np.abs(np.fft.rfft(vu)) * 2 / n
    fbin = np.fft.rfftfreq(n, T_WIN / n)

    def amp(f):
        return spec[int(round(f / fbin[1]))]

    a1, a2 = amp(F1), amp(F2)
    im3 = max(amp(2 * F1 - F2), amp(2 * F2 - F1))
    im5 = max(amp(3 * F1 - 2 * F2), amp(3 * F2 - 2 * F1))
    ref = min(a1, a2)
    res = {"idq": idq, "id1": r.get("id1"), "errors": r["_errors"][:3],
           "p_tone_w": (a1 ** 2 + a2 ** 2) / 2 / 50 / 2,
           "pep_w": (a1 + a2) ** 2 / 2 / 50,
           "imd3_dbc": 20 * math.log10(im3 / ref), "imd5_dbc": 20 * math.log10(im5 / ref)}
    return res


def main(idqs):
    path = os.path.join(sim.OUT, "bench_pa_chain.json")
    chain = json.load(open(path)) if os.path.exists(path) else {}
    p = chain.get(BAND, {}).get("p_dbm", -1.08)
    text = PB.netlist()
    out = {}
    print(f"== two-tone IMD, {BAND}, {F1 / 1e6} + {F2 / 1e6} MHz, 13.8 V, single-tone drive "
          f"{p:+.2f} dBm split into two tones")
    for idq in idqs:
        r = run(text, idq, p)
        out[f"{idq:.2f}"] = r
        if r["errors"]:
            print("   ngspice:", r["errors"])
        print(f"   info  Idq {idq:.2f} A (Id {r['id1']}): tone {r['p_tone_w']:.2f} W each, PEP "
              f"{r['pep_w']:.2f} W, IMD3 {r['imd3_dbc']:.1f} dBc, IMD5 {r['imd5_dbc']:.1f} dBc",
              flush=True)
    json.dump(out, open(os.path.join(sim.OUT, "bench_pa_imd.json"), "w"), indent=1)
    return True


if __name__ == "__main__":
    ids = [float(a) for a in sys.argv[1:]] or [1.65, 1.50]
    sys.exit(0 if main(ids) else 1)
