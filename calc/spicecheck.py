#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""ngspice cross-check of a ladder against the Python ABCD analysis.

The netlist comes from ladder.spice() with the same part models (frequency-
dependent inductor loss through the ngspice AC variable 'hertz', parasitic
capacitance, capacitor loss and ESL). The test bench has a 50 ohm source
(2 V AC) and a 50 ohm load, so S21 = V(out) and S11 = V(in) - 1.

For the PA filters the source is R_PA and the load is 50 ohm; then
S21 = V(out) sqrt(zs/zl).

A second netlist uses fixed series resistors (inductor ESR from Q at the band
centre, ideal capacitors), as in a simple hand netlist. It shows how much the
frequency dependence of the loss changes the result.
"""
import math, os, subprocess, tempfile
import numpy as np
from ladder import spice, s21_s11


def _run(net, freqs, zs=50.0, zl=50.0):
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "out.txt")
        ctl = []
        for i, f in enumerate(freqs):
            ctl.append(f"ac lin 1 {f:.6e} {f:.6e}")
            ctl.append(f"wrdata {out}.{i} v(out) v(in)")
        cir = os.path.join(d, "t.cir")
        with open(cir, "w") as fh:
            fh.write("* xqsdr filter cross-check\n" + net + "\n")
            fh.write(f"V1 src 0 dc 0 ac 2\nRs src in {zs}\nX1 in out DUT\nRl out 0 {zl}\n")
            fh.write(".control\nset wr_singlescale\n" + "\n".join(ctl) + "\n.endc\n.end\n")
        r = subprocess.run(["ngspice", "-b", cir], capture_output=True, text=True, timeout=120)
        res = []
        for i in range(len(freqs)):
            p = f"{out}.{i}"
            if not os.path.exists(p):
                raise RuntimeError("ngspice failed:\n" + r.stdout[-2000:] + r.stderr[-2000:])
            row = np.loadtxt(p).ravel()
            # columns: f re(vout) im(vout) re(vin) im(vin)
            vout = (row[1] + 1j * row[2]) * math.sqrt(zs / zl)
            vin = row[3] + 1j * row[4]
            res.append((vout, vin - 1))
        return res, net


def check(lad, env, fpass, fstop):
    """Compare S21 at the given pass-band and stop-band frequencies."""
    zs, zl = env.get("zs", 50.0), env.get("zl", 50.0)
    net = spice(lad, "DUT", lm=env["lm"], cm=env["cm"])
    freqs = list(fpass) + list(fstop)
    sp, _ = _run(net, freqs, zs, zl)
    s21p, s11p = s21_s11(lad, np.array(freqs), **env)
    rows = []
    for f, (a, b), p21, p11 in zip(freqs, sp, s21p, s11p):
        rows.append({"f_MHz": round(f / 1e6, 4),
                     "S21_python_dB": round(float(p21), 3),
                     "S21_ngspice_dB": round(20 * math.log10(abs(a)), 3),
                     "S11_python_dB": round(float(p11), 2),
                     "S11_ngspice_dB": round(20 * math.log10(abs(b) + 1e-15), 2),
                     "band": "pass" if f in fpass else "stop"})
    dp = max(abs(r["S21_python_dB"] - r["S21_ngspice_dB"]) for r in rows if r["band"] == "pass")
    ds = max(abs(r["S21_python_dB"] - r["S21_ngspice_dB"]) for r in rows if r["band"] == "stop")
    # fixed-ESR variant (Q at the band centre, ideal capacitors)
    f0 = math.sqrt(fpass[0] * fpass[-1])
    q0 = _q_at(lad, env, f0)
    net2 = spice(lad, "DUT", ql=q0, fq=f0)
    sp2, _ = _run(net2, list(fpass), zs, zl)
    d2 = max(abs(float(p) - 20 * math.log10(abs(a))) for p, (a, _) in zip(s21p, sp2))
    return {"points": rows, "max_dS21_pass_dB": round(dp, 4), "max_dS21_stop_dB": round(ds, 4),
            "accept_pass_0p2dB": bool(dp <= 0.2), "netlist": net,
            "fixed_esr_variant": {"Q_at_centre": round(q0, 1), "f_centre_MHz": round(f0 / 1e6, 3),
                                  "max_dS21_pass_dB": round(d2, 3)}}


def _q_at(lad, env, f):
    """Mean Q of the inductors of the ladder at frequency f."""
    from ladder import kinds, values
    qs = []
    w = 2 * math.pi * f
    for k, v in zip(kinds(lad), values(lad)):
        if k == "L":
            z = env["lm"].z(v, np.array([w]))[0]
            qs.append(z.imag / z.real)
    return float(np.mean(qs))
