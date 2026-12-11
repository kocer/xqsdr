#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: PA_VIN input window (sheet 01 / sheet 04, system review P3 and
user request of 2026-12-11), board netlist, transients.

The PA starts in the transmit state (operating point of bench_pa_logic
case A: PTT, interlock, MCU enable, 20 m band, bias on at 1.50 A, no RF)
at 13.8 V, then the supply changes:
  ramp24  slow ramp 13.8 -> 24 V in 10 ms (wrong supply turned up):
          the over-voltage trip (about 16.5 V) sets the latch, the bias
          is killed, the drain switch opens; the SMBJ24A does not
          conduct (24 V = VRWM); VDS of the devices stays below 38 V.
  hot24   hot plug of a 24 V supply: the input steps 0 -> 24 V in 1 us
          with all control inputs active (PTT, interlock, MCU enable):
          no drain current, the drain switch stays open, TVS current
          only during the edge, VDS below 38 V.
  brown9  brown-out 13.8 -> 9 V in 5 ms, then back to 13.8 V at 8 ms:
          the under-voltage trip (about 10.4 V) kills the bias; the
          latch holds it off after the return (re-arm by the MCU).
Measured: PA_VIN at the trip, trip time, drain current after the trip,
peak drain voltage, PA_VDRAIN at the end, TVS mean and peak current.
Supply: 10 mohm + 1 uH lead (bench), fuse and reverse FET of the board.
Usage: bench_pa_vin.py [ramp24] [hot24] [brown9]   (default all)
Run time: a few minutes per case (background).
"""
import re
import sys

import sim
import pa_bench as PB

CASES = {
    "ramp24": ("PWL(0 13.8 1m 13.8 11m 24 16m 24)", 16e-3),
    "hot24": ("PWL(0 0 0.1m 0 0.101m 24 6m 24)", 6e-3),
    "brown9": ("PWL(0 13.8 1m 13.8 6m 9 7m 9 8m 13.8 12m 13.8)", 12e-3),
}


def tvs_probe(text):
    t, n = re.subn(r"^(XD\d+)\s+PA_VIN\s+GND\s+SMBJ24A\s*$", r"\1 int_tvsv GND SMBJ24A\nVtvsv PA_VIN int_tvsv 0",
                   text, flags=re.M | re.I)
    if n != 1:
        raise SystemExit("SMBJ24A line not found")
    return t


def run(text, name):
    pwl, T = CASES[name]
    w = PB.world("30-20m")
    w = re.sub(r"^Vin_raw PA_VIN_RAW 0 dc \S+$",
               f"Vin_raw int_vs 0 {pwl}\nRlead int_vs int_vl 10m\nLlead int_vl PA_VIN_RAW 1u", w, flags=re.M)
    t_ev = {"ramp24": 1e-3, "hot24": 0.1e-3, "brown9": 1e-3}[name]
    ic = "uic" if name == "hot24" else ""
    bench = "\n".join([w, PB.load_r(50), "Rrf RF_HF_TX_OUT 0 50", PB.opts(),
                       ".options reltol=1e-3 abstol=1e-8",
                       "" if ic else PB.nodeset(tx=True, band="30-20m"),
                       f".tran 1u {T:.6g} 0 5u {ic}",
                       ".save v(pa_vin) v(pa_vdrain) v(pa_fault_n) v(pa_fault_trip_n) i(vmd1) i(vmd2) "
                       "v(int_dm1) v(int_dm2) i(vtvsv) v(pa_kill) v(pa_tx_en) v(pa_bias_1)",
                       ".control", "run",
                       f"meas tran t_trip when v(pa_fault_trip_n)=1.65 fall=1 td={t_ev}",
                       f"meas tran vin_trip find v(pa_vin) when v(pa_fault_trip_n)=1.65 fall=1 td={t_ev}",
                       f"meas tran t_id when i(vmd1)=0.1 fall=1 td={t_ev}",
                       f"meas tran id_max max i(vmd1) from={t_ev} to={T}",
                       f"meas tran vds_pk max v(int_dm1) from={t_ev} to={T}",
                       f"meas tran vin_pk max v(pa_vin) from={t_ev} to={T}",
                       f"meas tran vdrain_end find v(pa_vdrain) at={T - 1e-6:.6g}",
                       f"meas tran id_end find i(vmd1) at={T - 1e-6:.6g}",
                       f"meas tran fault_n_end find v(pa_fault_n) at={T - 1e-6:.6g}",
                       f"meas tran itvs_avg avg i(vtvsv) from={t_ev + 0.5e-3:.6g} to={T}",
                       f"meas tran itvs_pk max i(vtvsv) from={t_ev} to={T}",
                       f"meas tran bias_end find v(pa_bias_1) at={T - 1e-6:.6g}",
                       ".endc"])
    return sim.run(text, bench, f"bench_pa_vin_{name}", timeout=6000)


LIMITS = {
    "ramp24": {"vin_trip": (16.0, 17.0), "id_end": (None, 0.01), "vds_pk": (None, 38.0),
               "itvs_avg": (None, 1e-3), "fault_n_end": (None, 0.4), "vdrain_end": (None, 1.0)},
    "hot24": {"id_max": (None, 0.05), "vds_pk": (None, 38.0), "itvs_avg": (None, 1e-3),
              "fault_n_end": (None, 0.4), "vdrain_end": (None, 1.0)},
    "brown9": {"vin_trip": (10.0, 10.8), "id_end": (None, 0.01), "fault_n_end": (None, 0.4),
               "bias_end": (None, 1.0)},
}


def main(names):
    text = tvs_probe(PB.netlist())
    ok = True
    for n in names:
        r = run(text, n)
        r["_errors"] = [e for e in r["_errors"] if "out of interval" not in e]
        if r.get("t_trip") is not None and r.get("t_id") is not None:
            r["kill_after_trip"] = r["t_id"] - r["t_trip"]
        ok &= sim.check(r, LIMITS[n], f"{n}")
        print(f"   info  t_trip {r.get('t_trip')} s, Id < 0.1 A {r.get('kill_after_trip')} s after the trip, "
              f"PA_VIN peak {r.get('vin_pk')} V, TVS peak {r.get('itvs_pk')} A", flush=True)
    return ok


if __name__ == "__main__":
    sel = [a for a in sys.argv[1:] if a in CASES] or list(CASES)
    sys.exit(0 if main(sel) else 1)
