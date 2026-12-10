#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: the complete PA chain on the board netlist, one band at a time.

Path: RF_HF_TX_OUT (50 ohm source) - pad - PHA-13HLN+ - ADT4-6T+ - 2x
PD55015 - DC block - LPF relays - LPF - T/R relay - antenna 50 ohm
(PA_ANT to the shell island PA_ANT_SH, coupler shunt to GND).
Supply 13.8 V on PA_VIN_RAW through the fuse, the reverse FET, the drain
switch and the current shunts. PTT active, MCU enable, bias setpoint
1.50 A per device (pa_bench.IDQ; the servo finds VGS in the operating
point).

For each band (centre frequency) the bench searches the drive level that
gives 15 W at the antenna (or stops at +3.3 dBm, the main-board maximum
at 1.8 MHz), then a transient with Fourier analysis gives:
  output power, harmonics H2-H5 at the antenna, DC input power, drain
  efficiency, dissipation and VDS range of each device, coupler sample
  level at RF_CPL_IN, detector voltages.
A second run at -20 dBm (small signal) gives the gain for the flatness
check.

Limits (DECISIONS 6, FILTERS.md 5.1, coordinator data):
  drive for 15 W at the antenna <= main-board maximum - 2 dB
    (+1.6 dBm at 54 MHz, +3.3 dBm at 1.8 MHz; 2 dB margin, of which
    0.6 dB covers the model gain error, bench_pa_model);
    160 m: the LPF loss is 0.9 dB, see the report (limit: 14 W).
  H2 <= -43 dBc below 30 MHz, <= -60 dBc on 6 m (spurious limit, FILTERS);
  H3 <= -43 dBc / -60 dBc;
  VDS max < 36 V (BVDSS 40 V with 10 % margin), VDS min > 0;
  dissipation per device <= 26 W (thermal bench uses it);
  device current difference < 10 %;
  small-signal gain flatness over the 7 bands: max - min <= 3 dB;
  coupler sample at 15 W: -10 to 0 dBm.
Usage: bench_pa_chain.py [band ...]   (default: all 7 bands)
Run time: about 1-2 minutes per band (run it in the background).
"""
import json
import math
import os
import re
import sys

import sim
import pa_bench as PB

TARGET_W = 15.0
DRIVE_MAX = {"160m": 3.3, "80m": 3.2, "60-40m": 3.1, "30-20m": 2.9, "17-15m": 2.6,
             "12-10m": 2.3, "6m": 1.6}     # main-board maximum (coordinator), dBm


def fourier(out, name):
    """Harmonic magnitudes 1..9 from an ngspice fourier table of 'name'."""
    i = out.find(f"Fourier analysis for {name}")
    if i < 0:
        return {}
    seg = out[i + 10:]
    j = seg.find("Fourier analysis for")
    seg = seg[:j] if j >= 0 else seg
    rows = re.findall(r"^\s*(\d)\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)\s", seg, re.M)
    return {int(k): float(m) for k, _, m in rows}


def run_band(text, band, p_dbm, ncyc=25, tag=""):
    f = PB.CENTRE[band]
    T = ncyc / f
    t0 = T - 10 / f
    dt = 1 / (f * 120)
    bench = f"""{PB.world(band)}
{PB.drive(f, p_dbm)}
{PB.load_r(50)}
{PB.opts()}
{PB.nodeset(band=band)}
.tran {dt:.4g} {T:.6g} 0 {dt:.4g}
.control
run
let vo = v(pa_ant) - v(pa_ant_sh)
let pdc = -v(pa_vin_raw)*i(vin_raw)
let pd1 = v(int_dm1)*i(vmd1)
let pd2 = v(int_dm2)*i(vmd2)
meas tran pdc_w avg pdc from={t0} to={T}
meas tran id1 avg i(vmd1) from={t0} to={T}
meas tran id2 avg i(vmd2) from={t0} to={T}
meas tran pdis1 avg pd1 from={t0} to={T}
meas tran pdis2 avg pd2 from={t0} to={T}
meas tran vds1_max max v(int_dm1) from={t0} to={T}
meas tran vds1_min min v(int_dm1) from={t0} to={T}
meas tran vds2_max max v(int_dm2) from={t0} to={T}
meas tran vdrain avg v(pa_vdrain) from={t0} to={T}
meas tran vclamp max v(pa_clamp) from={t0} to={T}
meas tran fwd_det avg v(pa_fwd_det) from={t0} to={T}
meas tran refl_det avg v(pa_refl_det) from={t0} to={T}
meas tran vdrv_pp pp v(pa_drv_out) from={t0} to={T}
fourier {f} vo
fourier {f} v(rf_cpl_in)
.endc
"""
    res = sim.run(text, bench, f"bench_pa_chain_{band}{tag}")
    out = open(res["_log"], errors="replace").read()
    h = fourier(out, "vo")
    hc = fourier(out, "v(rf_cpl_in)")
    r = {k: v for k, v in res.items() if not k.startswith("_")}
    r["errors"] = res["_errors"][:3]
    if h.get(1):
        r["pout_w"] = h[1] ** 2 / 100.0
        for k in (2, 3, 4, 5):
            if h.get(k):
                r[f"h{k}_dbc"] = 20 * math.log10(max(h[k], 1e-12) / h[1])
    if hc.get(1):
        r["cpl_dbm"] = 10 * math.log10(hc[1] ** 2 / 100.0 * 1000)
    r["p_dbm"] = p_dbm
    return r


def gain(r):
    return 10 * math.log10(r["pout_w"] * 1000) - r["p_dbm"]


def main(bands):
    text = PB.netlist()
    results = {}
    ok = True
    for band in bands:
        ss = run_band(text, band, -20.0, ncyc=20, tag="_ss")
        g_ss = gain(ss)
        p = 41.76 - (g_ss - 0.8)            # first guess with 0.8 dB compression
        r = None
        for _ in range(2):
            p = min(p, DRIVE_MAX[band])
            r = run_band(text, band, round(p, 2))
            err = 10 * math.log10(TARGET_W / r["pout_w"])
            if abs(err) < 0.1 or p >= DRIVE_MAX[band]:
                break
            p += 1.3 * err                    # compression: more than 1 dB per dB
        r["g_ss"] = g_ss
        results[band] = r
        print(f"== {band} ({PB.CENTRE[band]/1e6:.2f} MHz): small-signal gain {g_ss:.2f} dB, "
              f"drive {r['p_dbm']:+.2f} dBm -> {r['pout_w']:.2f} W", flush=True)
        lim_drive = DRIVE_MAX[band] - 2.0
        lim_h = -60.0 if band == "6m" else -43.0
        lim_p = 14.0 if band == "160m" else 14.85
        checks = {
            "pout_w": (lim_p, None), "drive_dbm": (None, lim_drive),
            "h2_dbc": (None, lim_h), "h3_dbc": (None, lim_h),
            "vds1_max": (None, 36.0), "vds2_max": (None, 36.0), "vds1_min": (0.0, None),
            "pdis1": (None, 26.0), "pdis2": (None, 26.0), "id_match": (None, 0.10),
            "cpl_dbm": (-10.0, 0.0),
        }
        r["drive_dbm"] = r["p_dbm"]
        r["id_match"] = abs(r["id1"] - r["id2"]) / max(r["id1"], r["id2"])
        r["eff_drain"] = r["pout_w"] / (r["vdrain"] * (r["id1"] + r["id2"]))
        for k, (lo, hi) in checks.items():
            v = r.get(k)
            good = v is not None and (lo is None or v >= lo) and (hi is None or v <= hi)
            ok &= good
            print(f"   {'PASS' if good else 'FAIL'}  {k:12s} = {v if v is None else round(v, 3)!s:>10}"
                  f"   limits [{lo}, {hi}]")
        for k in ("h4_dbc", "h5_dbc", "pdc_w", "eff_drain", "id1", "id2", "vdrain", "vclamp",
                  "vds2_max", "fwd_det", "refl_det", "vdrv_pp"):
            v = r.get(k)
            print(f"   info  {k:12s} = {v if v is None else round(v, 3)}")
        if r["errors"]:
            print("   ngspice:", r["errors"])
            ok = False
    if len(results) > 1:
        gs = [r["g_ss"] for r in results.values()]
        good = max(gs) - min(gs) <= 3.0
        ok &= good
        print(f"== flatness: small-signal gain {min(gs):.2f} to {max(gs):.2f} dB "
              f"({max(gs) - min(gs):.2f} dB)   {'PASS' if good else 'FAIL'} (limit 3 dB)")
    path = os.path.join(sim.OUT, "bench_pa_chain.json")
    old = json.load(open(path)) if os.path.exists(path) else {}
    old.update(results)
    json.dump(old, open(path, "w"), indent=1)
    return ok


if __name__ == "__main__":
    bands = sys.argv[1:] or PB.BANDS
    sys.exit(0 if main(bands) else 1)
