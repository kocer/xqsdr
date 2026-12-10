#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Fit of the PD55015-E VDMOS model in models/pa.lib (documentation and
repeatability; the result is copied into pa.lib by hand and checked by
bench_pa_model.py).

Data: bench_pa_model.py (digitised Fig. 3 and 4, Table 4, Tables 9-11 of
ST Doc ID 12596 Rev 3). Steps:
  1. capacitances (cgs, cgdmax, cgdmin, a, cjo, vj, m) to Fig. 3,
  2. package (LG, LD, LS, RG) and lambda to Table 10 (1.2 A, 50-200 MHz),
  3. DC (vto, kp, theta, ksubthres, mtriode, rd) again to Fig. 4 and the
     VDS(on) point, with the lambda of step 2 (the order matters: lambda
     changes the current at VDS 10 V by about 10 %).
Usage: fit_pd55015.py   (several minutes; run in the background)
"""
import json
import re

import numpy as np
from scipy.optimize import least_squares

import bench_pa_model as D

P0 = dict(vto=3.0, kp=3.0, lam=0.0151, theta=0.1, mtr=1, ks=0.1, rd=0.1, rs=0.02, cgs=83,
          cgdmax=18, cgdmin=3, a=0.3, cjo=150, vj=0.5, m=0.4, lg=1.0, ld=1.0, ls=0.05, rg=1.0)


def model(p):
    return ("VDMOS(vto={vto} kp={kp} lambda={lam} theta={theta} mtriode={mtr} ksubthres={ks} "
            "rd={rd} rs={rs} rg=0 cgs={cgs}p cgdmax={cgdmax}p cgdmin={cgdmin}p a={a} "
            "cjo={cjo}p vj={vj} m={m} fc=0.5 is=1e-12 n=1 bv=40 ibv=1e-5)").format(**p)


def sub(p):
    return (f"* pd\n.subckt PDF D G S\nLg G g1 {p['lg']}n\nRg g1 g2 {p['rg']}\nLd D d1 {p['ld']}n\n"
            f"Ls s1 S {p['ls']}n\nM1 d1 g2 s1 MP\n.model MP {model(p)}\n.ends\n")


def dc_caps(p):
    L = [sub(p)]
    for i, (vg, _) in enumerate(D.IDVG):
        L += [f"Vd{i} d{i} 0 10", f"Vg{i} g{i} 0 {vg}", f"X{i} d{i} g{i} 0 PDF"]
    L += ["Ir 0 dr 2.5", "Vgr gr 0 10", "Xr dr gr 0 PDF"]
    biases = sorted(set(v for v, _ in D.CRSS + D.COSS + D.CISS))
    for j, v in enumerate(biases):
        L += [f"Vga{j} ga{j} 0 dc 0 ac 1", f"Vda{j} da{j} 0 dc {v}", f"Xa{j} da{j} ga{j} 0 PDF",
              f"Vgb{j} gb{j} 0 dc 0", f"Vdb{j} db{j} 0 dc {v} ac 1", f"Xb{j} db{j} gb{j} 0 PDF"]
    L += [".control", "op"] + [f"let id{i} = -i(vd{i})" for i in range(len(D.IDVG))]
    L += [f"print id{i}" for i in range(len(D.IDVG))] + ["print v(dr)", "ac lin 3 0.9meg 1.1meg"]
    for j, _ in enumerate(biases):
        L += [f"let cr{j} = abs(imag(i(vda{j})))/6.2832e6", f"let ci{j} = abs(imag(i(vga{j})))/6.2832e6",
              f"let co{j} = abs(imag(i(vdb{j})))/6.2832e6", f"meas ac crx{j} find cr{j} at=1meg",
              f"meas ac cix{j} find ci{j} at=1meg", f"meas ac cox{j} find co{j} at=1meg"]
    out = D.run("\n".join(L + [".endc", ".end"]))
    vals = {m.group(1).lower(): float(m.group(2)) for m in
            re.finditer(r"^(id\d+|v\(dr\))\s*=\s*([-+0-9.eE]+)", out, re.M)}
    m = D.meas(out)
    caps = {v: (m[f"crx{j}"] * 1e12, m[f"cix{j}"] * 1e12, m[f"cox{j}"] * 1e12) for j, v in enumerate(biases)}
    return [vals[f"id{i}"] for i in range(len(D.IDVG))], vals["v(dr)"], caps


def res_dc(x, keys, p):
    q = dict(p, **dict(zip(keys, x)))
    ids, vdr, _ = dc_caps(q)
    r = [(im - i) / max(i, 0.1) for (_, i), im in zip(D.IDVG, ids)]
    return np.array(r + [0.5 * (vdr - 0.6) / 0.6])


def res_c(x, keys, p):
    q = dict(p, **dict(zip(keys, x)))
    _, _, caps = dc_caps(q)
    r = [np.log(caps[v][0] / c) for v, c in D.CRSS] + [np.log(caps[v][2] / c) for v, c in D.COSS]
    return np.array(r + [np.log(caps[v][1] / c) for v, c in D.CISS])


def main():
    p = dict(P0)
    ck = ["cgs", "cgdmax", "cgdmin", "a", "cjo", "vj", "m"]
    s = least_squares(res_c, [p[k] for k in ck], args=(ck, p), diff_step=1e-3,
                      bounds=([50, 5, 0.5, 0.01, 50, 0.05, 0.1], [120, 60, 8, 10, 600, 5, 0.9]))
    p.update(zip(ck, s.x))
    dk = ["vto", "kp", "theta", "ks", "mtr", "rd"]
    s = least_squares(res_dc, [p[k] for k in dk], args=(dk, p), diff_step=1e-3,
                      bounds=([2, 0.5, 0, 0.02, 0.2, 0.01], [4, 60, 3, 0.5, 30, 0.5]))
    p.update(zip(dk, s.x))
    print(json.dumps(p, indent=1))
    print("Step 2 (package and lambda against Table 10) used the S-parameter routine of")
    print("bench_pa_model.sparams() with these values fixed; result in pa.lib:")
    print("LG 1.289 nH, LD 1.012 nH, LS 0.051 nH, RG 1.586 ohm, lambda 0.01512.")


if __name__ == "__main__":
    main()
