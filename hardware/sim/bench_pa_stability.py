#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: stability of the PA chain, board netlist, transmit state, no RF.

1. Two-port from RF_HF_TX_OUT (port 1) to the antenna port (PA_ANT to
   PA_ANT_SH, port 2), 50 ohm reference, each band, 1 MHz to 1 GHz:
   Edwards-Sinsky mu (input side) and mu' (load side). mu > 1 and
   mu' > 1 at every frequency: unconditionally stable for any passive
   source and any passive antenna (open, short, any VSWR).
   Limit: min(mu, mu') > 1.0. The minimum is close to 1 (about 1.02) in
   the stop band of the selected filter: there the output port is an
   almost lossless reflection (|S22| -> 1, S21 -> 0), and mu -> 1 for a
   lossless port by definition. This is not a small stability margin of
   the active part; the gate mode test (2) and the kick test (3) check
   the active part directly.
2. Odd and even mode at the gates (the two devices in parallel): AC
   current injected into PA_G_1 and PA_G_2 (same sign = even, opposite
   sign = odd); the real part of the mode impedance must stay >= 0 from
   1 MHz to 1 GHz (no negative resistance for a mode between the two
   devices). Bands 60-40 m and 6 m.
3. Transient kick: 2 ns, 50 mA current pulse into PA_G_1, antenna open
   (worst case for the drain), band 6 m: the gate difference voltage after
   0.6 us must be below 5 % of its first peak (decay, no oscillation).
"""
import os
import sys

import numpy as np

import sim
import pa_bench as PB


def sparams(text, band):
    res = {}
    for port in (1, 2):
        if port == 1:
            src = "Vs1 int_s1 0 dc 0 ac 2\nRs1 int_s1 RF_HF_TX_OUT 50\nRl2 PA_ANT PA_ANT_SH 50"
        else:
            src = "Rs1 RF_HF_TX_OUT 0 50\nVs2 int_s2 PA_ANT_SH dc 0 ac 2\nRs2 int_s2 PA_ANT 50"
        dat = os.path.join(sim.OUT, f"bench_pa_stab_{band}_{port}.dat")
        bench = "\n".join([PB.world(band), src, PB.opts(), PB.nodeset(band=band), ".control", "op",
                           "ac dec 100 1e6 1e9", "let v2 = v(pa_ant) - v(pa_ant_sh)",
                           f"wrdata {dat} v(rf_hf_tx_out) v2", ".endc"])
        r = sim.run(text, bench, f"bench_pa_stab_{band}_{port}")
        d = np.loadtxt(dat)
        res[port] = (d[:, 0], d[:, 1] + 1j * d[:, 2], d[:, 4] + 1j * d[:, 5], r)
    f, v1a, v2a, _ = res[1]
    _, v1b, v2b, _ = res[2]
    s11, s21 = v1a - 1, v2a
    s12, s22 = v1b, v2b - 1
    dlt = s11 * s22 - s12 * s21
    mu = (1 - abs(s11) ** 2) / (abs(s22 - dlt * np.conj(s11)) + abs(s12 * s21))
    mup = (1 - abs(s22) ** 2) / (abs(s11 - dlt * np.conj(s22)) + abs(s12 * s21))
    errs = res[1][3]["_errors"] + res[2][3]["_errors"]
    return f, mu, mup, s21, errs


def modes(text, band):
    out = {}
    for mode, sign in (("even", 1), ("odd", -1)):
        dat = os.path.join(sim.OUT, f"bench_pa_mode_{band}_{mode}.dat")
        bench = "\n".join([PB.world(band), PB.load_r(50), "Rrf RF_HF_TX_OUT 0 50",
                           "Ig1 0 PA_G_1 dc 0 ac 1", f"Ig2 0 PA_G_2 dc 0 ac {sign}",
                           PB.opts(), PB.nodeset(band=band), ".control", "op", "ac dec 100 1e6 1e9",
                           f"let zm = (v(pa_g_1) + {sign}*v(pa_g_2))/2",
                           f"wrdata {dat} zm", ".endc"])
        r = sim.run(text, bench, f"bench_pa_mode_{band}_{mode}")
        d = np.loadtxt(dat)
        out[mode] = (d[:, 0], d[:, 1] + 1j * d[:, 2], r["_errors"])
    return out


def kick(text, band="6m"):
    bench = "\n".join([PB.world(band), "Rl PA_ANT PA_ANT_SH 1e6", "Rrf RF_HF_TX_OUT 0 50",
                       "Ik 0 PA_G_1 dc 0 PULSE(0 50m 10n 0.2n 0.2n 2n 10)",
                       PB.opts(), PB.nodeset(band=band), ".tran 0.2n 1u 0 0.2n", ".control", "run",
                       "let vd = v(pa_g_1) - v(pa_g_2)",
                       "meas tran pk_early pp vd from=10n to=200n",
                       "meas tran pk_late pp vd from=600n to=1u",
                       "meas tran dpk_early pp v(int_dm1) from=10n to=200n",
                       "meas tran dpk_late pp v(int_dm1) from=600n to=1u", ".endc"])
    return sim.run(text, bench, "bench_pa_kick", timeout=3000)


def main(parts):
    text = PB.netlist()
    ok = True
    if "mu" in parts:
        print("== two-port stability (mu, mu'), 1 MHz - 1 GHz")
        for band in PB.BANDS:
            f, mu, mup, s21, errs = sparams(text, band)
            m = np.minimum(mu, mup)
            i = int(np.argmin(m))
            good = m[i] > 1.0 and not errs
            ok &= good
            g = 20 * np.log10(abs(s21))
            print(f"   {'PASS' if good else 'FAIL'}  {band:7s} min(mu, mu') = {m[i]:6.3f} at "
                  f"{f[i] / 1e6:7.1f} MHz   |S21| max {g.max():5.1f} dB at {f[np.argmax(g)] / 1e6:6.1f} MHz"
                  + (f"   ngspice: {errs[:2]}" if errs else ""))
    if "modes" in parts:
        print("== gate mode impedance (real part), 1 MHz - 1 GHz")
        for band in ("60-40m", "6m"):
            for mode, (f, z, errs) in modes(text, band).items():
                i = int(np.argmin(z.real))
                good = z.real[i] >= 0 and not errs
                ok &= good
                print(f"   {'PASS' if good else 'FAIL'}  {band:7s} {mode:4s} min Re(Z) = {z.real[i]:8.3f} ohm "
                      f"at {f[i] / 1e6:7.1f} MHz")
    if "kick" in parts:
        r = kick(text)
        ratio = (r.get("pk_late") or 9) / max(r.get("pk_early") or 1e-9, 1e-9)
        good = ratio < 0.05 and not r["_errors"]
        ok &= good
        print(f"== kick test, 6 m, antenna open: gate difference {r.get('pk_early')} V early, "
              f"{r.get('pk_late')} V late (ratio {ratio:.4f})   {'PASS' if good else 'FAIL'} (limit 0.05)")
        print(f"   info  drain pp early {r.get('dpk_early')} V, late {r.get('dpk_late')} V")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1:] or ["mu", "modes", "kick"]) else 1)
