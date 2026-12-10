#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: bias servo (sheet 04) and the transmit sequence, board netlist.

1. Loop gain of servo 1 (Middlebrook voltage injection at the OPA2171 output
   pin, PTT on, no RF): crossover frequency and phase margin.
   Limits: phase margin >= 45 deg, gain margin >= 10 dB.
2. Transmit sequence (transient, 13.8 V; MCU enable high, then PTT on at
   2 ms, setpoint step 1.50 -> 1.35 A at 70 ms, PTT off at 90 ms; the
   design Idq 1.50 A is 91 % PWM, below the hardware limit 1.647 A
   nominal / 1.57 A low corner, so the step goes down):
   - drain-switch inrush peak (PA_VIN_RAW current) <= 6 A (mini blade fuse 7.5 A, 029707.5WXNV),
   - T/R relay closed (coil current, operate time 4 ms max) before the
     bias starts: drain current < 50 mA until PG + relay time,
   - Id settles to 1.50 A +-3 % within 40 ms of PTT, overshoot <= 10 %,
   - setpoint step: undershoot <= 10 %, within 0.05 A after 18 ms,
   - PTT off: Id < 0.1 A within 50 us (bias kill), drain peak < 36 V.
3. Spread of the device threshold (VGS(Q) 2-5 V, Table 4: DVT -1.2 V and
   +1.75 V on one device each) and 100 % PWM: the servo reaches 1.50 A on
   both devices; at 100 % PWM Id <= 1.75 A per device (setpoint limit
   1.647 A nominal, 1.723 A worst case, sheet 04; thermal limit in
   bench_pa_thermal).
4. Quick re-PTT ("reptt", finding of 2026-12-10): PTT on at 2 ms, off at
   22 ms, on again after a gap of 1, 10, 100 and 300 ms. For each PTT
   edge: the bias enable comes at least 5 ms (relay operate time 4 ms
   max + 1 ms margin) after the T/R relay coil is switched on, and the
   drain current stays below 50 mA in the first 5 ms after PTT. The first
   design took the delay from the PA_VDRAIN power-good RC, which does not
   discharge in a short gap.
   Usage: bench_pa_bias.py reptt (all gaps) or reptt1 / reptt10 / ...
Run time: several minutes (run it in the background).
"""
import re
import sys

import numpy as np

import sim
import pa_bench as PB


def loop_gain(text):
    """Middlebrook double injection (voltage and current) between the
    servo output resistor and the bias node of device 1:
    T = (Tv Ti - 1) / (Tv + Ti + 2)."""
    t, n = re.subn(r"^(R\d+)\s+PA_SRV_O_1\s+PA_BIAS_1\s+1k", r"\1 PA_SRV_O_1 int_x 1k", text,
                   flags=re.M)
    if n != 1:
        raise SystemExit("servo output resistor not found")
    res = {}
    for mode in ("v", "i"):
        inj = ("Vinj int_x PA_BIAS_1 dc 0 ac 1" if mode == "v" else
               "Vinj int_x PA_BIAS_1 dc 0\nIinj 0 PA_BIAS_1 dc 0 ac 1")
        expr = ("let tl = -v(int_x)/v(pa_bias_1)" if mode == "v" else
                "let tl = -i(vinj)/(i(vinj) + 1)")
        bench = "\n".join([PB.world("60-40m"), PB.load_r(50), "Rrf RF_HF_TX_OUT 0 50", inj,
                           PB.opts(), PB.nodeset(), ".control", "op", "ac dec 50 0.1 100k", expr,
                           f"wrdata {sim.OUT}/bench_pa_bias_loop_{mode}.dat tl", ".endc"])
        r = sim.run(t, bench, f"bench_pa_bias_loop_{mode}")
        d = np.loadtxt(f"{sim.OUT}/bench_pa_bias_loop_{mode}.dat")
        res[mode] = d[:, 1] + 1j * d[:, 2]
        f = d[:, 0]
    tv, ti = res["v"], res["i"]
    T = (tv * ti - 1) / (tv + ti + 2)
    np.savetxt(f"{sim.OUT}/bench_pa_bias_loop.dat", np.c_[f, T.real, T.imag])
    mag = 20 * np.log10(np.abs(T))
    ph = np.degrees(np.unwrap(np.angle(T)))
    i = np.where((mag[:-1] > 0) & (mag[1:] <= 0))[0]
    if not len(i):
        return r, None, None, None
    i = i[0]
    fc = f[i]
    pm = (180 + ph[i] + 180) % 360 - 180
    j = np.where((ph[:-1] > -180) & (ph[1:] <= -180))[0]
    gm = -mag[j[0]] if len(j) else 99.0
    return r, fc, pm, gm


def sequence(text, name, idq=PB.IDQ, idq2=0.9 * PB.IDQ, dvt=(0.0, 0.0)):
    t = PB.set_dvt(text, *dvt)
    pwm1, pwm2 = PB.pwm_for(idq), PB.pwm_for(idq2)
    w = PB.world("60-40m", ptt_pwl="0 0 2m 0 2.01m 1 90m 1 90.01m 0", mcu_pwl="0 0 0.5m 0 0.51m 3.3")
    w = w.replace(f"Vpwm int_pwm 0 dc {PB.pwm_for(PB.IDQ):.4f}",
                  f"Vpwm int_pwm 0 PWL(0 {pwm1:.4f} 70m {pwm1:.4f} 70.01m {pwm2:.4f})")
    bench = "\n".join([w, PB.load_r(50), "Rrf RF_HF_TX_OUT 0 50", PB.opts(), PB.nodeset(tx=False),
                       ".tran 2u 95m 0 20u",
                       ".control", "run",
                       "let itot = i(vmd1) + i(vmd2)",
                       "meas tran inrush max i(vin_raw) from=1m to=20m",
                       "meas tran inrush_n min i(vin_raw) from=1m to=20m",
                       "meas tran t_pg when v(pa_bias_en)=1.65 rise=1",
                       "meas tran t_trrelay when v(pa_tr_coil)=2.5 fall=1",
                       "meas tran id_at_pg find i(vmd1) when v(pa_bias_en)=1.65 rise=1",
                       "meas tran id1_peak max i(vmd1) from=2m to=69m",
                       "meas tran id2_peak max i(vmd2) from=2m to=69m",
                       "meas tran id1_62 find i(vmd1) at=62m",
                       "meas tran id2_62 find i(vmd2) at=62m",
                       f"meas tran t_settle when i(vmd1)={0.97 * idq:.4f} rise=1",
                       "meas tran id1_step_peak max i(vmd1) from=70m to=89m",
                       "meas tran id1_step_min min i(vmd1) from=70m to=89m",
                       "meas tran id1_88 find i(vmd1) at=88m",
                       "meas tran t_kill when i(vmd1)=0.1 fall=1 td=90m",
                       "meas tran vd_peak max v(int_dm1) from=89m to=95m",
                       "meas tran vg1_62 find v(pa_bias_1) at=62m",
                       "meas tran vg2_62 find v(pa_bias_2) at=62m",
                       f"wrdata {sim.OUT}/bench_pa_bias_{name}.dat i(vmd1) i(vmd2) v(pa_bias_en) v(pa_vdrain)",
                       ".endc"])
    return sim.run(t, bench, f"bench_pa_bias_{name}", timeout=3000)


GAPS = (1, 10, 100, 300)          # ms between PTT off and PTT on
T_ON1, T_OFF1 = 2e-3, 22e-3


def reptt(text, gap_ms, ok):
    """PTT on / off / on with a gap; bias must wait for the T/R relay."""
    t2 = T_OFF1 + gap_ms * 1e-3
    T = t2 + 15e-3
    w = PB.world("60-40m", ptt_pwl=f"0 0 {T_ON1} 0 {T_ON1 + 10e-6} 1 {T_OFF1} 1 {T_OFF1 + 10e-6} 0 "
                                   f"{t2} 0 {t2 + 10e-6} 1",
                 mcu_pwl="0 0 0.5m 0 0.51m 3.3")
    meas = []
    for k, t in ((1, T_ON1), (2, t2)):
        meas += [f"meas tran t_tx{k} when v(pa_tx_en)=1.65 rise={k}",
                 f"meas tran t_coil{k} when v(pa_tr_coil)=2.5 fall={k}",
                 f"meas tran t_bias{k} when v(pa_bias_en)=1.65 rise={k}",
                 f"meas tran id_early{k} max i(vmd1) from={t} to={t + 5e-3}"]
    bench = "\n".join([w, PB.load_r(50), "Rrf RF_HF_TX_OUT 0 50", PB.opts(), PB.nodeset(tx=False),
                       f".tran 5u {T:.6g} 0 50u", ".control", "run", *meas,
                       "meas tran vdrain_at_ptt2 find v(pa_vdrain) at=" + f"{t2:.6g}",
                       "meas tran txdly_at_ptt2 find v(pa_tx_dly) at=" + f"{t2:.6g}",
                       ".endc"])
    r = sim.run(text, bench, f"bench_pa_bias_reptt{gap_ms}", timeout=6000)
    print(f"== quick re-PTT, gap {gap_ms} ms")
    if r["_errors"]:
        print("   ngspice:", r["_errors"][:3]); ok = False
    for k in (1, 2):
        if r.get(f"t_bias{k}") is not None and r.get(f"t_coil{k}") is not None:
            r[f"relay_to_bias{k}"] = r[f"t_bias{k}"] - r[f"t_coil{k}"]
    ok = chk(r, {"relay_to_bias1": (5e-3, None), "relay_to_bias2": (5e-3, None),
                 "id_early1": (None, 0.05), "id_early2": (None, 0.05)}, ok)
    for k in ("vdrain_at_ptt2", "txdly_at_ptt2"):
        print(f"   info  {k:16s} = {r.get(k)}")
    return ok


def chk(r, lim, ok):
    for k, (lo, hi) in lim.items():
        v = r.get(k)
        good = v is not None and (lo is None or v >= lo) and (hi is None or v <= hi)
        ok &= good
        print(f"   {'PASS' if good else 'FAIL'}  {k:16s} = {v!s:>14}   limits [{lo}, {hi}]")
    return ok


def main(parts):
    text = PB.netlist()
    ok = True
    if "loop" in parts:
        r, fc, pm, gm = loop_gain(text)
        print("== servo loop gain (device 1)")
        ok = chk({"crossover_hz": fc, "phase_margin": pm, "gain_margin_db": gm},
                 {"crossover_hz": (5, 200), "phase_margin": (45, None), "gain_margin_db": (10, None)}, ok)
    if "seq" in parts:
        r = sequence(text, "nominal")
        r["t_bias_after_ptt"] = (r.get("t_pg") or 0) - 2.01e-3
        r["t_relay_after_ptt"] = (r.get("t_trrelay") or 0) - 2.01e-3
        r["relay_before_bias"] = r["t_bias_after_ptt"] - r["t_relay_after_ptt"]
        r["t_settle_after_ptt"] = (r.get("t_settle") or 1) - 2.01e-3
        r["t_kill_after"] = (r.get("t_kill") or 1) - 90.01e-3
        r["inrush_a"] = -min(r.get("inrush_n", 0), 0)
        print("== transmit sequence (nominal parts)")
        if r["_errors"]:
            print("   ngspice:", r["_errors"][:3]); ok = False
        ok = chk(r, {"inrush_a": (None, 6.0), "relay_before_bias": (4.0e-3, None),
                     "id_at_pg": (None, 0.05), "id1_peak": (None, 1.65), "id2_peak": (None, 1.65),
                     "id1_62": (1.455, 1.545), "id2_62": (1.455, 1.545),
                     "t_settle_after_ptt": (None, 40e-3), "id1_step_peak": (None, 1.545),
                     "id1_step_min": (1.215, None),
                     "id1_88": (1.30, 1.40), "t_kill_after": (None, 50e-6), "vd_peak": (None, 36.0)}, ok)
        for k in ("t_bias_after_ptt", "t_relay_after_ptt", "vg1_62", "vg2_62"):
            print(f"   info  {k:16s} = {r.get(k)}")
    if "spread" in parts:
        r = sequence(text, "spread", dvt=(-1.2, 1.75))
        print("== VGS(Q) spread: device 1 DVT -1.2 V, device 2 DVT +1.75 V")
        if r["_errors"]:
            print("   ngspice:", r["_errors"][:3]); ok = False
        ok = chk(r, {"id1_62": (1.455, 1.545), "id2_62": (1.455, 1.545), "id1_peak": (None, 1.65),
                     "id2_peak": (None, 1.65), "vg2_62": (None, 6.5)}, ok)
        print(f"   info  vg1_62 = {r.get('vg1_62')}  vg2_62 = {r.get('vg2_62')}")
    if "pwm100" in parts:
        r = sequence(text, "pwm100", idq=3.3 * PB.PWM_DIV / PB.SET_PER_A,
                     idq2=3.3 * PB.PWM_DIV / PB.SET_PER_A)
        print("== MCU sets 100 % PWM (setpoint limit)")
        if r["_errors"]:
            print("   ngspice:", r["_errors"][:3]); ok = False
        ok = chk(r, {"id1_62": (None, 1.75), "id2_62": (None, 1.75)}, ok)
    for gap in GAPS:
        if "reptt" in parts or f"reptt{gap}" in parts:
            ok = reptt(text, gap, ok)
    return ok


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1:] or ["loop", "seq", "spread", "pwm100", "reptt"]) else 1)
