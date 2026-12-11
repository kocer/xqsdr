#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: drain clamp margin on 6 m at 15 V input and VSWR 2 (finding B3 of
the 2026-12-10 review), board netlist.

The reflected-power trip is at about 2.1 W (VSWR 2.2) on 40 m and at about
3.1 W on 6 m (bench_pa_cpl), so the PA must run CONTINUOUSLY at VSWR 2
(1.67 W reflected at 15 W) without a trip. At this load the drain clamp
(ES1D to PA_CLAMP, SMBJ28A to GND, sheet 03) must not conduct, and the
drain peak must stay below 38 V (BVDSS 40 V, 5 % margin).
Conditions: 6 m (52 MHz), 15.0 V input, drive for 15 W into 50 ohm
(bench_pa_chain.json, 6 m), load with |G| = 1/3 at 8 phases (0, 45, ...,
315 deg; series R-L or R-C at 52 MHz between PA_ANT and the shell island).
TVS corners (Littelfuse SMBJ28A: VBR 31.1-34.4 V at 1 mA, 25 C):
  vbr_min  31.1 V (the clamp starts first: conduction check),
  vbr_hot  34.4 V x (1 + 0.1 %/K x 45 K) = 35.95 V (TVS at 70 C:
           drain copper at the 52.5 C trip plus 17.5 K; VDS check).
The bench replaces the SMBJ28A model of the netlist by a local diode with
the corner BV (RS 0.83 ohm, CJO 500 pF as in pa.lib).
Per run, after 60 RF cycles (last 10 cycles): VDS peak of both devices,
clamp node peak, mean TVS current and power.
Result of the first run (SMBJ28A alone): at vbr_min the TVS conducts on
every cycle (7 mA mean, 0.26 W at 0 deg); the drain peak without the
clamp reaches 36.4 V (vbr_hot, 45 deg). Change (sheet 03/04): drain
over-voltage trip on the clamp node, PA_CLAMP > 29.24 V nominal (28.89-29.54 V over the
tolerance stack, sheet 03: 0.1 % divider 200 k / 18.7 k against a
REF3325 2.5 V; the first divider against PA_OC_TH gave 28.0-31.4 V)
sets the fault latch, so the clamp cannot conduct continuously.
Limits per run: VDS peak <= 38 V; and either the clamp node stays below
the trip level and the mean TVS current is <= 1 mA (the IBV point), or
the clamp node is above the trip level (the PA trips: "TRIP", the
firmware must fold back the drive, DECISIONS.md 6.2).
"detect" run (no RF, seconds): the clamp node is driven through 10 ohm
(step at 2 us from the operating point) to 29.8 V (upper end of the
required window, above the 29.54 V worst-case trip), to 31.5 V (the
vbr_min clamp level at VSWR 2, 0 deg) and to 28.3 V (lower end of the
window, below the 28.89 V worst-case trip: no trip). Above the level: the comparator trips, the latch holds
the fault and the bias kill acts (drain current below 0.1 A) within
20 us; below the level: no trip. The kill stops the RF swing (as in
bench_pa_foldback), so the TVS conduction ends with it.
"trip" run (full RF, vbr_min, 0 deg; options T=<us> ppc=<steps per
cycle>; about 1 hour and several GB, the RF run of the first try did
not reach the trip in 12 us): the trip fires, the latch holds the
fault, the bias is killed, and the mean TVS current in the last 2 us is
below 1 mA.
"rf" run (system review P7, 2026-12-11): the same 6 m VSWR 2 loads and a
matched load, with RF for 6 us (drive ramped over 20 periods), TVS at
vbr_min: the peak detector must hold the drain peak (2.2 nF hold
capacitor) and the latch must trip if and only if the held peak is
above the worst-case window (28.89-29.54 V; between, either is
accepted); TVS current in the last 1 us <= 1 mA, VDS <= 38 V.
Options: ph=0,45,... (subset of phases), nomatch. About 10-20 min per
load (background; two processes with ph= subsets).
Usage: bench_pa_clamp.py [corner ...] [vin=13.8] [vswr=1.5]   (vbr_min, vbr_hot;
default both corners at 15.0 V);  bench_pa_clamp.py detect | trip [vin=...]
Run time: about 2 min per transient (16 per supply voltage); the trip
run about 1 hour (background).
"""
import cmath
import json
import math
import os
import re
import sys

import sim
import pa_bench as PB

F = 52e6
VIN = 15.0
CORNERS = {"vbr_min": 31.1, "vbr_hot": round(34.4 * (1 + 0.001 * 45), 2)}
OV_REF = 2.5                             # PA_OVP_REF, REF3325 (sheet 04)
OV_TRIP = OV_REF * (200 + 18.7) / 18.7   # clamp node trip level, V (sheet 03)
PHASES = range(0, 360, 45)


def tvs_model(bv):
    return f""".subckt SMBJ28A_B K A
D1 A K DTVSB
.model DTVSB D(IS=1e-12 N=1.2 RS=0.83 BV={bv} IBV=1m CJO=500p VJ=0.8 M=0.4)
.ends SMBJ28A_B"""


def swap_tvs(text):
    t, n = re.subn(r"^(XD\d+)\s+PA_CLAMP\s+(\S+)\s+SMBJ28A\s*$",
                   r"\1 PA_CLAMP int_tvs SMBJ28A_B\nVtvs int_tvs \2 0", text, flags=re.M | re.I)
    if n != 1:
        raise SystemExit("SMBJ28A line not found")
    return t


GMAG = 1 / 3                     # VSWR 2 (option vswr=...)


def load(phase_deg):
    g = cmath.rect(GMAG, math.radians(phase_deg))
    z = 50 * (1 + g) / (1 - g)
    w = 2 * math.pi * F
    lines = [f"Rl PA_ANT int_zl {z.real:.4g}"]
    if z.imag > 0.01:
        lines.append(f"Ll int_zl PA_ANT_SH {z.imag / w:.4g}")
    elif z.imag < -0.01:
        lines.append(f"Cl int_zl PA_ANT_SH {1 / (w * -z.imag):.4g}")
    else:
        lines.append("Vl0 int_zl PA_ANT_SH 0")
    return "\n".join(lines), z


def run(text, corner, phase, p_dbm, vin=VIN):
    ld, z = load(phase)
    ncyc = 60
    T = ncyc / F
    t0 = T - 10 / F
    dt = 1 / (F * 120)
    bench = "\n".join([tvs_model(CORNERS[corner]), PB.world("6m", vin=vin), PB.drive(F, p_dbm), ld,
                       PB.opts(), PB.nodeset(band="6m", vin=vin), f".tran {dt:.4g} {T:.6g} 0 {dt:.4g}",
                       ".control", "run",
                       "let ptvs = v(pa_clamp)*i(vtvs)",
                       f"meas tran vds1_pk max v(int_dm1) from={t0} to={T}",
                       f"meas tran vds2_pk max v(int_dm2) from={t0} to={T}",
                       f"meas tran clamp_pk max v(pa_clamp) from={t0} to={T}",
                       f"meas tran itvs avg i(vtvs) from={t0} to={T}",
                       f"meas tran ptvs_avg avg ptvs from={t0} to={T}",
                       f"meas tran vo_pp pp v(pa_ant) from={t0} to={T}",
                       ".endc"])
    r = sim.run(text, bench, f"bench_pa_clamp_{corner}_{phase}_{vin}_{GMAG:.3f}", timeout=3000)
    r["z"] = z
    return r


TRIP_LO, TRIP_HI = 28.89, 29.54       # worst-case trip window on the clamp node (sheet 03)


def rf_run(text, phase, p_dbm, vin=VIN, gmag=None, T=6e-6, ppc=60, tag=""):
    """Real RF into the load with the TVS at vbr_min: the peak detector
    (2.2 nF hold capacitor), the sense divider and the trip comparator
    with RF. The drive ramps up over 20 periods (a step start overshoots
    the first period, finding M6)."""
    global GMAG
    g0 = GMAG
    if gmag is not None:
        GMAG = gmag
    ld, z = load(phase)
    GMAG = g0
    a = 2 * math.sqrt(2 * 50 * 10 ** (p_dbm / 10) / 1000)
    tr = 20 / F
    dt = 1 / (F * ppc)
    t1 = T - 1e-6
    bench = "\n".join([tvs_model(CORNERS["vbr_min"]), PB.world("6m", vin=vin),
                       f"Brf int_rf 0 V = {a:.6g}*min(time/{tr:.4g},1)*sin(6.283185307*{F:.6g}*time)",
                       "Rrf int_rf RF_HF_TX_OUT 50", ld,
                       PB.opts(), PB.nodeset(band="6m", vin=vin), f".tran {dt:.4g} {T:.6g} 0 {dt:.4g}",
                       ".save v(pa_clamp) v(pa_clamp_sns) v(pa_fault_n) v(pa_fault_trip_n) v(int_dm1) "
                       "v(int_dm2) i(vtvs) i(vmd1) v(pa_kill)",
                       ".control", "run",
                       f"meas tran clamp_pk max v(pa_clamp) from=1u to={T}",
                       f"meas tran clamp_hold_min min v(pa_clamp) from={t1} to={T}",
                       f"meas tran clamp_hold_max max v(pa_clamp) from={t1} to={T}",
                       f"meas tran sns_max max v(pa_clamp_sns) from=0 to={T}",
                       f"meas tran sns_end find v(pa_clamp_sns) at={T - 1e-9}",
                       f"meas tran fault_n_end find v(pa_fault_n) at={T - 1e-9}",
                       "meas tran t_trip when v(pa_fault_trip_n)=1.65 fall=1",
                       f"meas tran vds_pk max v(int_dm1) from=1u to={T}",
                       f"meas tran vds2_pk max v(int_dm2) from=1u to={T}",
                       f"meas tran itvs_end avg i(vtvs) from={t1} to={T}",
                       f"meas tran id_end avg i(vmd1) from={t1} to={T}",
                       ".endc"])
    r = sim.run(text, bench, f"bench_pa_clamp_rf_{phase}_{vin}_{tag}", timeout=9000)
    r["z"] = z
    return r


def rf_main(phases, vin=VIN, matched=True):
    """RF check of the over-voltage trip (system review P7): 6 m, VSWR 2
    at the given phases, and a matched load. Per run: does the clamp node
    hold the peak (ripple in the last 1 us), does the sense follow it,
    and does the trip fire if and only if the held peak is above the
    worst-case window (no trip below 28.89 V, trip above 29.54 V)."""
    text = swap_tvs(PB.netlist())
    path = os.path.join(sim.OUT, "bench_pa_chain.json")
    p = json.load(open(path)).get("6m", {}).get("p_dbm", -1.0) if os.path.exists(path) else -1.0
    ok = True
    cases = [(ph, None) for ph in phases] + ([("matched", 0.0)] if matched else [])
    print(f"== RF over-voltage trip: 6 m, {vin} V, drive {p:+.2f} dBm (15 W into 50 ohm), "
          f"TVS vbr_min, VSWR {(1 + GMAG) / (1 - GMAG):.2f}; window {TRIP_LO}-{TRIP_HI} V", flush=True)
    for ph, g in cases:
        r = rf_run(text, 0 if ph == "matched" else ph, p, vin, gmag=g, tag=str(ph))
        if r["_errors"] and not all("out of interval" in e or "t_trip" in e for e in r["_errors"]):
            print("   ngspice:", r["_errors"][:3])
        tripped = (r.get("fault_n_end") or 3.3) < 1.0
        pk = r.get("clamp_pk") or 0
        # held peak before any trip: the larger of the run maximum and the held value
        need = "trip" if pk > TRIP_HI else ("no trip" if pk < TRIP_LO else "either")
        good = (need == "either" or (need == "trip") == tripped)
        good &= (r.get("vds_pk") or 99) <= 38.0 and (r.get("vds2_pk") or 99) <= 38.0
        itvs = r.get("itvs_end")
        good &= itvs is not None and itvs <= 1e-3
        if not tripped:
            # the detector holds the peak: ripple in the last 1 us < 0.5 V,
            # and the sense matches the held peak within 2 %
            hold = (r.get("clamp_hold_max") or 0) - (r.get("clamp_hold_min") or 0)
            sns_v = (r.get("sns_end") or 0) * (200 + 18.7) / 18.7
            good &= hold < 0.5 and abs(sns_v - (r.get("clamp_hold_max") or 0)) < 0.02 * sns_v
        ok &= good
        tt = r.get("t_trip")
        print(f"   {'PASS' if good else 'FAIL'}  {str(ph):>7}  clamp pk {pk:6.2f} V (held "
              f"{r.get('clamp_hold_min') or 0:6.2f}-{r.get('clamp_hold_max') or 0:6.2f} V)  sense end "
              f"{r.get('sns_end') or 0:5.3f} V = {(r.get('sns_end') or 0) * 218.7 / 18.7:6.2f} V  "
              f"{'TRIP at %.2f us' % (tt * 1e6) if tripped and tt else 'no trip'} (need: {need})  "
              f"VDS pk {max(r.get('vds_pk') or 0, r.get('vds2_pk') or 0):5.2f} V  "
              f"TVS last 1 us {(itvs or 0) * 1e3:7.3f} mA  Id end {r.get('id_end') or 0:6.3f} A", flush=True)
    return ok


def main(corners, vin=VIN):
    text = swap_tvs(PB.netlist())
    path = os.path.join(sim.OUT, "bench_pa_chain.json")
    p = json.load(open(path)).get("6m", {}).get("p_dbm", -1.0) if os.path.exists(path) else -1.0
    ok = True
    worst = {}
    for corner in corners:
        print(f"== 6 m, {vin} V input, VSWR {(1 + GMAG) / (1 - GMAG):.2f}, drive {p:+.2f} dBm, TVS {corner} "
              f"(BV {CORNERS[corner]} V)", flush=True)
        for ph in PHASES:
            r = run(text, corner, ph, p, vin)
            if r["_errors"]:
                print("   ngspice:", r["_errors"][:3]); ok = False
            vds = max(r.get("vds1_pk") or 99, r.get("vds2_pk") or 99)
            itvs = r.get("itvs")
            trips = (r.get("clamp_pk") or 0) >= OV_TRIP
            good = vds <= 38.0 and (trips or (itvs is not None and itvs <= 1e-3))
            ok &= good
            z = r["z"]
            print(f"   {'PASS' if good else 'FAIL'}  {'TRIP ' if trips else 'run  '} phase {ph:3d} deg  Z {z.real:6.1f}{z.imag:+7.1f}j ohm  "
                  f"VDS pk {vds:6.2f} V  clamp pk {r.get('clamp_pk', 0):6.2f} V  "
                  f"TVS mean {(itvs or 0) * 1e3:8.3f} mA  {(r.get('ptvs_avg') or 0) * 1e3:8.2f} mW",
                  flush=True)
            worst[corner] = max(worst.get(corner, 0), vds)
    for c, v in worst.items():
        print(f"   info  worst VDS peak, {c}: {v:.2f} V (limit 38 V); OV trip level "
              f"{OV_TRIP:.2f} V on the clamp node")
    return ok


def detect_run(vin=VIN):
    """No RF: clamp node forced through 10 ohm; trip above the level only."""
    text = PB.netlist()
    ok = True
    for name, v, expect in (("above", 29.8, True), ("above_tvs", 31.5, True),
                            ("below", 28.3, False)):
        T = 30e-6
        bench = "\n".join([PB.world("6m", vin=vin), "Rrf RF_HF_TX_OUT 0 50", PB.load_r(50),
                           f"Vcl int_cl 0 PWL(0 {vin - 0.45} 2u {vin - 0.45} 2.1u {v})",
                           "Rcl int_cl PA_CLAMP 10",
                           PB.opts(), PB.nodeset(band="6m", vin=vin), ".tran 20n 30u 0 20n",
                           ".control", "run",
                           "meas tran t_trip when v(pa_fault_trip_n)=1.65 fall=1",
                           "meas tran t_kill when v(pa_kill)=4 rise=1",
                           f"meas tran trip_min min v(pa_fault_trip_n) from=0 to={T}",
                           f"meas tran fault_end find v(pa_fault_n) at={T - 0.1e-6}",
                           f"meas tran id_end find i(vmd1) at={T - 0.1e-6}",
                           f"meas tran sns_end find v(pa_clamp_sns) at={T - 0.1e-6}",
                           ".endc"])
        r = sim.run(text, bench, f"bench_pa_clamp_detect_{name}", timeout=3000)
        print(f"== detect: clamp node {v} V at 2 us ({name} the trip level {OV_TRIP:.2f} V), {vin} V")
        if expect:
            for k in ("t_trip", "t_kill"):
                if r.get(k) is not None:
                    r[k] -= 2.1e-6
            ok &= sim.check(r, {"t_trip": (0, 20e-6), "t_kill": (0, 20e-6), "fault_end": (None, 0.4),
                                "id_end": (None, 0.1)})
        else:
            # no trip: the t_trip / t_kill measures find no crossing (expected)
            r["_errors"] = [e for e in r["_errors"] if "out of interval" not in e]
            ok &= sim.check(r, {"trip_min": (3.0, None), "fault_end": (3.0, None),
                                "id_end": (0.97 * PB.IDQ, 1.03 * PB.IDQ)})
        print(f"   info  PA_CLAMP_SNS at the end {r.get('sns_end')} V (trip at {OV_REF} V)")
    return ok


def trip_run(vin=VIN, T=12e-6, ppc=60):
    """vbr_min, 0 deg: the over-voltage trip must stop the conduction.
    T: run time; ppc: time steps per RF cycle."""
    text = swap_tvs(PB.netlist())
    path = os.path.join(sim.OUT, "bench_pa_chain.json")
    p = json.load(open(path)).get("6m", {}).get("p_dbm", -1.0) if os.path.exists(path) else -1.0
    ld, z = load(0)
    dt = 1 / (F * ppc)
    bench = "\n".join([tvs_model(CORNERS["vbr_min"]), PB.world("6m", vin=vin), PB.drive(F, p), ld,
                       PB.opts(), PB.nodeset(band="6m", vin=vin), f".tran {dt:.4g} {T:.6g} 0 {dt:.4g}",
                       # keep only the measured vectors: a long run with all
                       # node vectors needs several GB
                       ".save v(pa_fault_trip_n) v(pa_kill) i(vtvs) v(pa_fault_n) v(int_dm1) "
                       "i(vmd1) v(pa_clamp) v(pa_clamp_sns)",
                       ".control", "run",
                       "meas tran t_trip when v(pa_fault_trip_n)=1.65 fall=1",
                       "meas tran t_kill when v(pa_kill)=4 rise=1",
                       f"meas tran itvs_end avg i(vtvs) from={T - 2e-6} to={T}",
                       f"meas tran fault_end find v(pa_fault_n) at={T - 0.1e-6}",
                       f"meas tran vds_pk max v(int_dm1) from=0 to={T}",
                       f"meas tran id_end avg i(vmd1) from={T - 1e-6} to={T}",
                       *[f"meas tran clamp_{k} max v(pa_clamp) from={k * T / 6 - 0.5e-6:.4g} to={k * T / 6:.4g}"
                         for k in range(1, 7)],
                       *[f"meas tran sns_{k} find v(pa_clamp_sns) at={k * T / 6:.4g}" for k in range(1, 7)],
                       ".endc"])
    r = sim.run(text, bench, f"bench_pa_clamp_trip_{vin}_{T * 1e6:.0f}us", timeout=9000)
    print(f"== trip run: 6 m, {vin} V, VSWR 2 at 0 deg, TVS vbr_min, drive {p:+.2f} dBm")
    if r["_errors"]:
        print("   ngspice:", r["_errors"][:3])
    for k in range(1, 7):
        print(f"   info  t = {k * T / 6 * 1e6:5.1f} us: clamp node max {r.get(f'clamp_{k}')}  "
              f"PA_CLAMP_SNS {r.get(f'sns_{k}')}  (trip at {OV_REF:.3f} V)")
    return sim.check(r, {"t_trip": (0, 10e-6), "fault_end": (None, 0.4), "vds_pk": (None, 38.0),
                         "itvs_end": (None, 1e-3), "id_end": (None, 0.1)})


if __name__ == "__main__":
    v = [float(a[4:]) for a in sys.argv[1:] if a.startswith("vin=")]
    sw = [float(a[5:]) for a in sys.argv[1:] if a.startswith("vswr=")]
    if sw:
        GMAG = (sw[0] - 1) / (sw[0] + 1)
    vin = v[0] if v else VIN
    if "rf" in sys.argv[1:]:
        phs = [a[3:] for a in sys.argv[1:] if a.startswith("ph=")]
        phases = [int(x) for x in phs[0].split(",")] if phs else list(PHASES)
        sys.exit(0 if rf_main(phases, vin, matched="nomatch" not in sys.argv[1:]) else 1)
    if "detect" in sys.argv[1:]:
        sys.exit(0 if detect_run(vin) else 1)
    if "trip" in sys.argv[1:]:
        tt = [float(a[2:]) * 1e-6 for a in sys.argv[1:] if a.startswith("T=")]
        pp = [int(a[4:]) for a in sys.argv[1:] if a.startswith("ppc=")]
        sys.exit(0 if trip_run(vin, tt[0] if tt else 12e-6, pp[0] if pp else 60) else 1)
    sys.exit(0 if main([a for a in sys.argv[1:] if a in CORNERS] or list(CORNERS), vin) else 1)
