#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: directional coupler, detectors and sample output (sheet 06),
board netlist in the transmit state (T/R relay closed), no filter
selected (band code 0: the filter relays are open, the bus sees only
their 0.8 pF contacts).

Source: 50 ohm generator on PA_LPF_BUS (the LPF output impedance in the
pass band). The incident wave is Vs/2 for every load.
1. AC, 1.5-60 MHz, loads 50 ohm, open, short, 150 ohm, 16.7 ohm,
   (30 + j40) ohm and (30 - j40) ohm (|G| = 0.5): directivity
   D = 20 log(|refl(open)| / |refl(50 ohm)|), forward-path flatness, and
   the reflected reading for |G| = 0.5 at all phases (spread <= 3 dB).
   Sample output at RF_CPL_IN for 15 W forward (scaled from AC).
   Limits: D >= 20 dB from 1.8 to 30 MHz, >= 15 dB on 6 m; sample
   -10 to 0 dBm; forward reading flat within 3 dB.
2. Transient at 7.1 MHz with 15 W incident: detector voltages for
   50 ohm, 107.5 ohm (2.0 W reflected, the trip level) and 150 ohm
   (VSWR 3, 3.75 W): PA_REFL_DET at 2.0 W reflected must be within
   +-30 % of the comparator threshold PA_REFL_TH, and VSWR 3 must be above
   the threshold, a matched load below it.
3. "temp": trip power against temperature (finding B4 of 2026-12-10).
   BAT54S temperature -10, 0, 25 and 60 C (dtemp on the detector and
   threshold diodes; the rest of the board at 27 C). Loads 100, 115 and 130 ohm (1.67, 2.33,
   2.90 W reflected at 15 W incident, 7.1 MHz); the detector voltage is
   fitted as a + b sqrt(P), and the trip power is where it equals
   PA_REFL_TH at that temperature. Limit: trip power within +-10 % of the
   25 C value at 0 and 60 C. For comparison the bench also gives the
   trip power with a fixed threshold (the 25 C value of PA_REFL_TH, as
   the first design had).
   Usage: bench_pa_cpl.py temp   (about 12 transients, background)
"""
import math
import os
import re
import sys

import numpy as np

import sim
import pa_bench as PB

LOADS = {"match": "Rl PA_ANT PA_ANT_SH 50", "open": "Rl PA_ANT PA_ANT_SH 1e7",
         "short": "Rl PA_ANT PA_ANT_SH 0.01", "r150": "Rl PA_ANT PA_ANT_SH 150",
         "r16": "Rl PA_ANT PA_ANT_SH 16.67",
         "zpos": "Rl PA_ANT int_zl 30\nLl int_zl PA_ANT_SH {L}",
         "zneg": "Rl PA_ANT int_zl 30\nCl int_zl PA_ANT_SH {C}"}


def ac_run(text, load, f0=7.1e6):
    dat = os.path.join(sim.OUT, f"bench_pa_cpl_{load}.dat")
    ld = LOADS[load]
    # reactive loads: +-j40 ohm at each frequency is not possible with one
    # part; use the value for 7.1 MHz and report that frequency only
    ld = ld.replace("{L}", f"{40 / (2 * math.pi * f0):.4g}").replace("{C}",
                                                                      f"{1 / (40 * 2 * math.pi * f0):.4g}")
    bench = "\n".join([PB.world(None), ld, "Rrf RF_HF_TX_OUT 0 50",
                       "Vsrc int_src 0 dc 0 ac 2", "Rsrc int_src PA_LPF_BUS 50",
                       PB.opts(), PB.nodeset(band=None), ".control", "op", "ac dec 100 1.5e6 60e6",
                       f"wrdata {dat} v(pa_cpl_fwd) v(pa_cpl_refl) v(rf_cpl_in)", ".endc"])
    r = sim.run(text, bench, f"bench_pa_cpl_{load}")
    d = np.loadtxt(dat)
    f = d[:, 0]
    c = lambda k: d[:, 1 + 3 * k] + 1j * d[:, 2 + 3 * k]
    return r, f, c(0), c(1), c(2)


def tran_run(text, rload, f=7.1e6, temp=None):
    vs = 2 * math.sqrt(2 * 50 * 15.0)        # 15 W incident from a 50 ohm source
    T = 60e-6
    tl = diode_temp(temp) if temp is not None else ""
    tag = f"_t{temp}" if temp is not None else ""
    bench = "\n".join([PB.world(None), tl, f"Rl PA_ANT PA_ANT_SH {rload}", "Rrf RF_HF_TX_OUT 0 50",
                       f"Vsrc int_src 0 dc 0 sin(0 {vs:.4g} {f})", "Rsrc int_src PA_LPF_BUS 50",
                       PB.opts(), PB.nodeset(band=None), f".tran {1 / (f * 100):.4g} {T} 0 {1 / (f * 100):.4g}",
                       ".control", "run",
                       f"meas tran refl_det avg v(pa_refl_det) from={T - 5e-6} to={T}",
                       f"meas tran fwd_det avg v(pa_fwd_det) from={T - 5e-6} to={T}",
                       f"meas tran refl_th avg v(pa_refl_th) from={T - 5e-6} to={T}",
                       f"meas tran trip_n min v(pa_fault_trip_n) from=0 to={T}", ".endc"])
    return sim.run(text, bench, f"bench_pa_cpl_tran_{rload}{tag}", timeout=3000)


def diode_temp(temp):
    """BAT54S pair at temp (C), the rest of the board at 27 C: a global
    .options temp also moves the PD55015 VDMOS model, which then does not
    find the initial point at 60 C (first run). The bench copies the
    BAT54S model of conv.lib with a dtemp instance parameter."""
    lib = open(os.path.join(sim.HERE, "models", "conv.lib")).read()
    m = re.search(r"^\.model dbat54 (.*)$", lib, re.M)
    if not m:
        raise SystemExit("BAT54 model not found in conv.lib")
    dt = temp - 27
    return (f".subckt BAT54S_PAIR_T A K C\nD1 A C dbat54t dtemp={dt}\nD2 C K dbat54t dtemp={dt}\n"
            f".model dbat54t {m.group(1)}\n.ends BAT54S_PAIR_T")


def with_diode_temp(text):
    t, n = re.subn(r"\sBAT54S_PAIR\s*$", " BAT54S_PAIR_T", text, flags=re.M)
    if n < 3:
        raise SystemExit("BAT54S instances not found")
    return t


TEMPS = (-10, 0, 25, 60)
TLOADS = (100.0, 115.0, 130.0)


def trip_power(points, th):
    """points: [(P, det)]; fit det = a + b sqrt(P); P where det = th."""
    x = np.sqrt([p for p, _ in points])
    y = np.array([d for _, d in points])
    b, a = np.polyfit(x, y, 1)
    return ((th - a) / b) ** 2


def temp_part(text):
    text = with_diode_temp(text)
    ok = True
    pts, ths = {}, {}
    print("== reflected-power trip against temperature (15 W incident, 7.1 MHz)")
    for t in TEMPS:
        pts[t] = []
        for rl in TLOADS:
            r = tran_run(text, rl, temp=t)
            if r["_errors"]:
                print("   ngspice:", r["_errors"][:3]); ok = False
            g = (rl - 50) / (rl + 50)
            pts[t].append((15 * g * g, r.get("refl_det", 0.0)))
            ths[t] = r.get("refl_th")
        print(f"   {t:4d} C: PA_REFL_TH {ths[t]:.4f} V, detector "
              + ", ".join(f"{p:.2f} W -> {d:.4f} V" for p, d in pts[t]), flush=True)
    p25 = trip_power(pts[25], ths[25])
    for t in TEMPS:
        pc = trip_power(pts[t], ths[t])
        pf = trip_power(pts[t], ths[25])
        dc, df = pc / p25 - 1, pf / p25 - 1
        lim = t in (0, 60)
        good = abs(dc) <= 0.10 if lim else True
        ok &= good
        print(f"   {'PASS' if good else 'FAIL' if lim else 'info'}  {t:4d} C: trip {pc:5.2f} W "
              f"({dc * 100:+5.1f} %)   fixed threshold (first design): {pf:5.2f} W ({df * 100:+5.1f} %)"
              + ("   limit +-10 %" if lim else ""))
    return ok


def main(parts):
    text = PB.netlist()
    ok = True
    if "ac" in parts:
        res = {k: ac_run(text, k) for k in LOADS}
        f = res["match"][1]
        fwd = {k: np.abs(v[2]) for k, v in res.items()}
        refl = {k: np.abs(v[3]) for k, v in res.items()}
        D = 20 * np.log10(refl["open"] / refl["match"])
        Ds = 20 * np.log10(refl["short"] / refl["match"])
        print("== coupler directivity (incident wave 1 V)")
        for fm in (1.8e6, 3.75e6, 7.1e6, 14.2e6, 21.2e6, 28.5e6, 52e6):
            i = np.argmin(abs(f - fm))
            lim = 15.0 if fm > 40e6 else 20.0
            good = D[i] >= lim and Ds[i] >= lim
            ok &= good
            print(f"   {'PASS' if good else 'FAIL'}  {fm / 1e6:5.2f} MHz  D(open) {D[i]:5.1f} dB  "
                  f"D(short) {Ds[i]:5.1f} dB  fwd {20 * np.log10(fwd['match'][i]):6.2f} dB(V/V)  "
                  f"refl(open) {20 * np.log10(refl['open'][i]):6.2f} dB   limit {lim}")
        i7 = np.argmin(abs(f - 7.1e6))
        g05 = [refl[k][i7] for k in ("r150", "r16", "zpos", "zneg")]
        spread = 20 * np.log10(max(g05) / min(g05))
        good = spread <= 3.0
        ok &= good
        print(f"   {'PASS' if good else 'FAIL'}  |G| = 0.5 at four phases, 7.1 MHz: reflected reading "
              f"spread {spread:.2f} dB (limit 3)")
        band = (f >= 1.8e6) & (f <= 54e6)
        fl = 20 * np.log10(fwd["match"][band].max() / fwd["match"][band].min())
        good = fl <= 3.0
        ok &= good
        print(f"   {'PASS' if good else 'FAIL'}  forward reading flatness 1.8-54 MHz {fl:.2f} dB (limit 3)")
        # sample output at 15 W: incident 38.73 V peak = 38.73 x (AC result for 1 V)
        samp = np.abs(res["match"][4]) * math.sqrt(2 * 50 * 15.0)
        sdbm = 10 * np.log10(samp ** 2 / 100.0 * 1000)
        for fm in (1.8e6, 7.1e6, 28.5e6, 52e6):
            i = np.argmin(abs(f - fm))
            good = -10.0 <= sdbm[i] <= 0.0
            ok &= good
            print(f"   {'PASS' if good else 'FAIL'}  sample RF_CPL_IN at 15 W, {fm / 1e6:5.2f} MHz: "
                  f"{sdbm[i]:6.2f} dBm (limits -10, 0)")
    if "tran" in parts:
        print("== detectors, 15 W incident at 7.1 MHz")
        out = {}
        for rl in (50, 107.5, 150):
            r = tran_run(text, rl)
            out[rl] = r
            g = (rl - 50) / (rl + 50)
            print(f"   load {rl:6.1f} ohm (reflected {15 * g * g:5.2f} W): refl_det {r.get('refl_det')}"
                  f"  fwd_det {r.get('fwd_det')}  threshold {r.get('refl_th')}  "
                  f"min PA_FAULT_TRIP_N {r.get('trip_n')}")
            if r["_errors"]:
                print("   ngspice:", r["_errors"][:3]); ok = False
        th = out[50].get("refl_th")
        lim = {"match below threshold": out[50].get("refl_det", 9) < th,
               "VSWR 3 above threshold": out[150].get("refl_det", 0) > th,
               "2 W reading within 30 % of threshold": abs(out[107.5].get("refl_det", 0) / th - 1) <= 0.3}
        for k, v in lim.items():
            ok &= v
            print(f"   {'PASS' if v else 'FAIL'}  {k}")
    if "temp" in parts:
        ok &= temp_part(text)
    return ok


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1:] or ["ac", "tran", "temp"]) else 1)
