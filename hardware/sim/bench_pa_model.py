#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: the PD55015 and PHA13HLN models in models/pa.lib against the data
sheets. This bench does not use the board netlist.

PD55015-E, ST Doc ID 12596 Rev 3:
  Fig. 4 ID-VGS at VDS 10 V (digitised from the 300 dpi page image,
    grid-line calibrated), Fig. 3 Crss/Coss/Ciss at VGS 0 V (same method),
    Table 4 VDS(on) <= 0.8 V at 10 V / 2.5 A, Table 9-11 S-parameters
    (VDS 12.5 V; 0.225, 1.2, 2.25 A).
PHA-13HLN+ REV. B: gain 24.6 dB with the page 4 circuit (R1 1500 ohm,
    C3 0.1 uF, L1 15 uH), |S11| < 0.29 (input RL > 10.8 dB).
Limits: ID within 10 % (> 0.1 A) or 0.02 A; capacitances within 15 %;
|S21| at 50 MHz within 1 dB, angle within 10 deg; |S11|, |S22| within
0.06; PHA gain within 0.6 dB of the data sheet (the model is flat: 24.6 dB).
The fit itself (least squares) is fit_pd55015.py; it uses these data.
"""
import os, re, subprocess, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "models", "pa.lib")
CONV = os.path.join(HERE, "models", "conv.lib")

IDVG = [(3.0, 0.03), (3.2, 0.106), (3.3, 0.189), (3.4, 0.281), (3.5, 0.40), (3.8, 0.964),
        (4.0, 1.324), (4.2, 1.832), (4.4, 2.339), (4.6, 2.865), (4.8, 3.42), (4.95, 3.834)]
CRSS = [(0.1, 17.5), (1, 13.8), (2, 12.6), (3, 11.7), (5, 10.2), (8, 8.5), (12.5, 6.7),
        (20, 4.6), (28, 3.6)]
COSS = [(0.1, 160), (0.5, 116), (1, 103), (3, 83.6), (6, 72.3), (8, 67.7), (15, 57.9),
        (20, 52.8), (28, 46.9)]
CISS = [(0.5, 97.8), (4, 94.1), (6, 92.8), (20, 88.1), (28, 86.9)]
# Table 9/10/11 (formed lead): f MHz: |S11| ang |S21| ang |S12| ang |S22| ang
SPAR = {
    0.225: {50: (0.783, -164, 10.63, 89, 0.027, -2, 0.762, -164),
            100: (0.831, -170, 5.23, 77, 0.027, -12, 0.775, -170),
            200: (0.873, -174, 2.40, 60, 0.024, -24, 0.810, -172)},
    1.2: {50: (0.837, -171, 11.65, 85, 0.015, 0, 0.845, -173),
          100: (0.882, -174, 5.65, 79, 0.014, -6, 0.848, -176),
          200: (0.913, -178, 2.82, 71, 0.014, -10, 0.858, -178)},
    2.25: {50: (0.845, -172, 11.69, 85, 0.013, 0, 0.858, -174),
           100: (0.891, -175, 5.68, 80, 0.012, -3, 0.862, -177),
           200: (0.923, -179, 2.85, 73, 0.012, -6, 0.866, -179)},
}


def run(deck):
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "x.cir")
        open(f, "w").write(deck)
        r = subprocess.run(["ngspice", "-b", f], capture_output=True, text=True, timeout=300)
    return r.stdout + r.stderr


def meas(out):
    return {m.group(1).lower(): float(m.group(2))
            for m in re.finditer(r"^\s*([A-Za-z_]\w*)\s*=\s*([-+0-9.eE]+)", out, re.M)}


def dc_and_caps():
    L = ["* pd55015 dc and capacitance", f".include {LIB}"]
    for i, (vg, _) in enumerate(IDVG):
        L += [f"Vd{i} d{i} 0 10", f"Vg{i} g{i} 0 {vg}", f"X{i} d{i} g{i} 0 PD55015"]
    L += ["Ir 0 dr 2.5", "Vgr gr 0 10", "Xr dr gr 0 PD55015"]
    biases = sorted(set(v for v, _ in CRSS + COSS + CISS))
    for j, v in enumerate(biases):
        L += [f"Vga{j} ga{j} 0 dc 0 ac 1", f"Vda{j} da{j} 0 dc {v}", f"Xa{j} da{j} ga{j} 0 PD55015",
              f"Vgb{j} gb{j} 0 dc 0", f"Vdb{j} db{j} 0 dc {v} ac 1", f"Xb{j} db{j} gb{j} 0 PD55015"]
    L += [".control", "op"]
    L += [f"let id{i} = -i(vd{i})" for i in range(len(IDVG))]
    L += [f"print id{i}" for i in range(len(IDVG))] + ["print v(dr)", "ac lin 3 0.9meg 1.1meg"]
    for j, _ in enumerate(biases):
        L += [f"let cr{j} = abs(imag(i(vda{j})))/6.2832e6", f"let ci{j} = abs(imag(i(vga{j})))/6.2832e6",
              f"let co{j} = abs(imag(i(vdb{j})))/6.2832e6",
              f"meas ac crx{j} find cr{j} at=1meg", f"meas ac cix{j} find ci{j} at=1meg",
              f"meas ac cox{j} find co{j} at=1meg"]
    L += [".endc", ".end"]
    out = run("\n".join(L))
    vals = {m.group(1).lower(): float(m.group(2)) for m in
            re.finditer(r"^(id\d+|v\(dr\))\s*=\s*([-+0-9.eE]+)", out, re.M)}
    m = meas(out)
    ids = [vals[f"id{i}"] for i in range(len(IDVG))]
    caps = {v: (m[f"crx{j}"] * 1e12, m[f"cix{j}"] * 1e12, m[f"cox{j}"] * 1e12)
            for j, v in enumerate(biases)}
    return ids, vals["v(dr)"], caps


def sparams(ids):
    out = run(f"* vgs\n.include {LIB}\nVd d 0 12.5\nVg g 0 3\nX1 d g 0 PD55015\n.control\n"
              f"dc vg 2 7 0.0005\nlet id = -i(vd)\nmeas dc vgs when id={ids}\n.endc\n.end\n")
    vgs = meas(out)["vgs"]
    res = {}
    for port in (1, 2):
        a1, a2 = ("2", "0") if port == 1 else ("0", "2")
        deck = f"""* sparam
.include {LIB}
Vgb gb 0 {vgs}
Vdb db 0 12.5
Lbg gb g 1
Lbd db d 1
Vs1 s1 0 dc 0 ac {a1}
R1 s1 p1 50
C1 p1 g 1
Vs2 s2 0 dc 0 ac {a2}
R2 s2 p2 50
C2 p2 d 1
X1 d g 0 PD55015
.control
ac lin 4 50e6 200e6
print v(p1)
print v(p2)
.endc
.end
"""
        o = run(deck)
        rows = re.findall(r"^\d+\s+\S+\s+([-+0-9.eE]+),\s*([-+0-9.eE]+)\s*$", o, re.M)
        v = [complex(float(a), float(b)) for a, b in rows]
        v1, v2 = v[:4], v[4:8]
        for k, f in enumerate((50, 100, 150, 200)):
            r = res.setdefault(f, [0, 0, 0, 0])
            if port == 1:
                r[0], r[1] = v1[k] - 1, v2[k]
            else:
                r[3], r[2] = v2[k] - 1, v1[k]
    return vgs, res


def pha_gain():
    out = run(f"""* pha
.include {LIB}
Vs s 0 dc 0 ac 2
Rs s p1 50
C2 p1 in 2.2u
X1 in o 0 PHA13HLN
R1 o r1 1500
C3 r1 in 100n
L1 v8 o 15u
V8 v8 0 8.0
C4 o p2 2.2u
Rl p2 0 50
.control
ac dec 20 1e6 100e6
let g = db(mag(v(p2)))
let s11 = mag(v(p1)-1)
meas ac g1 find g at=1.12e6
meas ac g20 find g at=20e6
meas ac s11max max s11 from=1e6 to=60e6
.endc
.end
""")
    return meas(out)


def main():
    ok = True
    ids, vdr, caps = dc_and_caps()
    print("== PD55015 ID-VGS (VDS 10 V), Fig. 4")
    for (vg, i), im in zip(IDVG, ids):
        good = abs(im - i) <= max(0.1 * i, 0.02)
        ok &= good
        print(f"   {'PASS' if good else 'FAIL'}  VGS {vg:4.2f} V  data {i:5.3f} A  model {im:5.3f} A")
    good = vdr <= 0.8
    ok &= good
    print(f"   {'PASS' if good else 'FAIL'}  VDS(on) 10 V / 2.5 A = {vdr:.3f} V  (max 0.8 V)")
    print("== PD55015 capacitances (VGS 0, 1 MHz), Fig. 3")
    for name, data, k in (("Crss", CRSS, 0), ("Ciss", CISS, 1), ("Coss", COSS, 2)):
        for v, c in data:
            cm = caps[v][k]
            good = abs(cm / c - 1) <= 0.15
            ok &= good
            print(f"   {'PASS' if good else 'FAIL'}  {name} {v:5.1f} V  data {c:6.1f} pF  model {cm:6.1f} pF")
    print("== PD55015 S-parameters (VDS 12.5 V), Tables 9-11")
    for i_ds, tab in SPAR.items():
        vgs, s = sparams(i_ds)
        for f, row in tab.items():
            m = s[f]
            d = [row[0] * np.exp(1j * np.radians(row[1])), row[2] * np.exp(1j * np.radians(row[3])),
                 row[4] * np.exp(1j * np.radians(row[5])), row[6] * np.exp(1j * np.radians(row[7]))]
            e21 = 20 * np.log10(abs(m[1]) / abs(d[1]))
            a21 = (np.degrees(np.angle(m[1]) - np.angle(d[1])) + 180) % 360 - 180
            e11, e22 = abs(abs(m[0]) - abs(d[0])), abs(abs(m[3]) - abs(d[3]))
            lim = (1.0, 10, 0.06) if f == 50 else (1.5, 15, 0.08)
            good = abs(e21) <= lim[0] and abs(a21) <= lim[1] and e11 <= lim[2] and e22 <= lim[2]
            ok &= good
            print(f"   {'PASS' if good else 'FAIL'}  {i_ds:5.3f} A {f:3d} MHz (VGS {vgs:.3f})"
                  f"  S21 {abs(m[1]):6.2f}/{np.degrees(np.angle(m[1])):5.1f} (data {row[2]}/{row[3]}, "
                  f"{e21:+.2f} dB)  |S11| {abs(m[0]):.3f} ({row[0]})  |S22| {abs(m[3]):.3f} ({row[6]})")
    print("== PHA-13HLN+ with the page 4 circuit")
    m = pha_gain()
    for k, lo, hi in (("g1", 24.4, 25.6), ("g20", 23.7, 24.9), ("s11max", 0, 0.29)):
        good = lo <= m[k] <= hi
        ok &= good
        print(f"   {'PASS' if good else 'FAIL'}  {k:8s} = {m[k]:.3f}   limits [{lo}, {hi}]"
              + ("   (data: 25.0 dB at 1 MHz, 24.3 dB at 20 MHz)" if k != "s11max" else ""))
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
