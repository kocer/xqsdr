#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: reflected-power trip ("foldback") with a load fault, board netlist.

The PA runs at 15 W into 50 ohm (drive level from bench_pa_chain.json, or
the given level). At t1 = 6 us the antenna load changes in 20 ns to:
  r150  150 ohm (VSWR 3)     r17  16.7 ohm (VSWR 3, other phase)
  open  1 Mohm               short 0.01 ohm
Measured after t1:
  t_trip  PA_FAULT_TRIP_N low (detector + LM339),
  t_kill  PA_KILL high (latch, gate, inverter),
  t_off   bias node of device 1 below 3.0 V (below the threshold of the
          typical part: no gain),
  VDS peak of both devices, clamp node peak,
  output: antenna voltage amplitude in the last 2 us relative to before.
Limits: t_off <= 20 us; VDS peak <= 40 V (BVDSS; the clamp works above
  about 35 V); the latch stays set (PA_FAULT_N low at the end).
Usage: bench_pa_foldback.py [band] [load ...]   (default 60-40m, all loads)
Run time: about 10 minutes per case at 7 MHz (background).
"""
import json
import math
import os
import sys

import sim
import pa_bench as PB

T1 = 6e-6
LOADS = {"r150": 150.0, "r17": 16.67, "open": 1e6, "short": 0.01}


def run(text, band, load, p_dbm):
    f = PB.CENTRE[band]
    T = T1 + 20e-6
    dt = 1 / (f * 60)
    rl = LOADS[load]
    bench = "\n".join([
        PB.world(band), PB.drive(f, p_dbm),
        f"Vsw int_sw 0 PWL(0 0 {T1} 0 {T1 + 20e-9} 1)",
        f"Bload PA_ANT PA_ANT_SH I = V(PA_ANT,PA_ANT_SH)*((1-V(int_sw))/50 + V(int_sw)/{rl})",
        PB.opts(), PB.nodeset(band=band), f".tran {dt:.4g} {T:.6g} 0 {dt:.4g}",
        ".control", "run",
        f"meas tran t_trip when v(pa_fault_trip_n)=1.65 fall=1 td={T1}",
        f"meas tran t_kill when v(pa_kill)=4 rise=1 td={T1}",
        f"meas tran t_off when v(pa_bias_1)=3.0 fall=1 td={T1}",
        f"meas tran vds1_pk max v(int_dm1) from={T1} to={T}",
        f"meas tran vds2_pk max v(int_dm2) from={T1} to={T}",
        f"meas tran vds_pre max v(int_dm1) from={T1 - 2e-6} to={T1}",
        f"meas tran clamp_pk max v(pa_clamp) from={T1} to={T}",
        f"meas tran vo_pre pp v(pa_ant) from={T1 - 2e-6} to={T1}",
        f"meas tran vo_post pp v(pa_ant) from={T - 2e-6} to={T}",
        f"meas tran fault_end find v(pa_fault_n) at={T - 0.1e-6}",
        f"meas tran kill_end find v(pa_kill) at={T - 0.1e-6}",
        f"meas tran id_pk max i(vmd1) from={T1} to={T}",
        ".endc"])
    return sim.run(text, bench, f"bench_pa_foldback_{band}_{load}", timeout=5000)


def main(band, loads, p_dbm):
    text = PB.netlist()
    ok = True
    for load in loads:
        r = run(text, band, load, p_dbm)
        for k in ("t_trip", "t_kill", "t_off"):
            if r.get(k) is not None:
                r[k] = r[k] - T1
        if r.get("vo_pre") and r.get("vo_post") is not None:
            r["out_drop_db"] = 20 * math.log10(max(r["vo_post"], 1e-6) / r["vo_pre"])
        print(f"== {band}, load step 50 ohm -> {load} at {T1 * 1e6:.0f} us, drive {p_dbm:+.2f} dBm")
        if r["_errors"]:
            print("   ngspice:", r["_errors"][:3]); ok = False
        lim = {"t_off": (0, 20e-6), "vds1_pk": (None, 40.0), "vds2_pk": (None, 40.0),
               "fault_end": (None, 0.4)}
        for k, (lo, hi) in lim.items():
            v = r.get(k)
            good = v is not None and (lo is None or v >= lo) and (hi is None or v <= hi)
            ok &= good
            print(f"   {'PASS' if good else 'FAIL'}  {k:12s} = {v!s:>14}   limits [{lo}, {hi}]")
        for k in ("t_trip", "t_kill", "kill_end", "vds_pre", "clamp_pk", "id_pk", "out_drop_db"):
            print(f"   info  {k:12s} = {r.get(k)}")
    return ok


if __name__ == "__main__":
    args = sys.argv[1:]
    band = args[0] if args and args[0] in PB.BANDS else "60-40m"
    loads = [a for a in args if a in LOADS] or list(LOADS)
    p = None
    path = os.path.join(sim.OUT, "bench_pa_chain.json")
    if os.path.exists(path):
        p = json.load(open(path)).get(band, {}).get("p_dbm")
    if p is None:
        p = -1.0
    sys.exit(0 if main(band, loads, p) else 1)
