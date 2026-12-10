#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""FastHenry check of the Neumann results of coils.py / pa_strings.py.

FastHenry: MIT 3.0 code with the 64-bit Linux fixes of FastFieldSolvers
(github.com/ediloren/FastHenry2, master, commit 363e43e), built from
source (make fasthenry). Set FASTHENRY to the binary path.

Model: round wire -> square cross-section of the same area (side
0.886 d), 3 x 3 filaments; pad links as 35 um copper strips. Ground plane:
35 um copper sheet ("g" statement), 0.25 mm cells, 9 mm beyond the parts
(mesh study: 0.4 -> 0.2 mm cells and 6 -> 12 mm margin change L by
< 0.5 % and M by < 3 %).
  - Free space: each arm is an open path, port between its two ends.
  - With the plane: each arm is a closed loop. Its start is the port to the
    plane node below it, its end is shorted to the plane node below it,
    so the return current flows in the plane (the real filter: the
    shunt capacitors and the GND plane close the loop). The image method
    of coils.py is the same physical case.
Usage: python3 fasthenry.py   -> fasthenry_check.json
"""
import json, os, re, subprocess, tempfile, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
import sys
sys.path.insert(0, HERE)
import coils as C

FH = os.environ.get("FASTHENRY", os.path.expanduser("~/opt/src/FastHenry2/bin/fasthenry"))
SIGMA_CU = 5.8e7


def inp(arms, freq, plane=None, ninc=3):
    """arms: list of lists of conductors (each list = one series path).
    plane = (x0, x1, y0, y1, z_centre, cell) in m, or None."""
    L = ["* xqsdr air-core check", ".units mm", f".default sigma={SIGMA_CU * 1e-3:.4g}"]
    k = 0
    ends = []
    pnodes = []
    for ai, arm in enumerate(arms):
        first = last = None
        for ci, c in enumerate(arm):
            p = c.p
            tag = f"N{ai}_{ci}_"
            for j, q in enumerate(p):
                L.append(f"{tag}{j} x={q[0]*1e3:.5f} y={q[1]*1e3:.5f} z={q[2]*1e3:.5f}")
            if c.name == "link":
                w, h, nw, nh = c.a / 0.2235 * 1e3, 0.035, 5, 1
            else:
                w = h = 0.886 * 2 * c.a * 1e3
                nw = nh = ninc
            for j in range(len(p) - 1):
                L.append(f"E{k} {tag}{j} {tag}{j+1} w={w:.4f} h={h:.4f} nwinc={nw} nhinc={nh}")
                k += 1
            if last is not None:
                L.append(f".equiv {last} {tag}0")
            if first is None:
                first = f"{tag}0"
            last = f"{tag}{len(p) - 1}"
        ends.append((first, last, arm[0].p[0], arm[-1].p[-1]))
    if plane is not None:
        x0, x1, y0, y1, z, cell = plane
        s1, s2 = int(round((x1 - x0) / cell)), int(round((y1 - y0) / cell))
        L += [f"g1 x1={x0*1e3:.4f} y1={y0*1e3:.4f} z1={z*1e3:.4f}",
              f"+ x2={x1*1e3:.4f} y2={y0*1e3:.4f} z2={z*1e3:.4f}",
              f"+ x3={x1*1e3:.4f} y3={y1*1e3:.4f} z3={z*1e3:.4f}",
              f"+ thick=0.035 seg1={s1} seg2={s2}"]
        for ai, (_, _, ps, pe) in enumerate(ends):
            L.append(f"+ nga{ai} ({ps[0]*1e3:.4f},{ps[1]*1e3:.4f},{z*1e3:.4f})")
            L.append(f"+ ngb{ai} ({pe[0]*1e3:.4f},{pe[1]*1e3:.4f},{z*1e3:.4f})")
        for ai, (s, e, ps, pe) in enumerate(ends):
            # vertical drops from the arm ends to the plane
            L.append(f"NVa{ai} x={ps[0]*1e3:.5f} y={ps[1]*1e3:.5f} z={z*1e3:.5f}")
            L.append(f"NVb{ai} x={pe[0]*1e3:.5f} y={pe[1]*1e3:.5f} z={z*1e3:.5f}")
            L.append(f"E{k} NVa{ai} {s} w=0.3 h=0.3"); k += 1
            L.append(f"E{k} {e} NVb{ai} w=0.3 h=0.3"); k += 1
            L.append(f".equiv NVb{ai} ngb{ai}")
            L.append(f".external NVa{ai} nga{ai}")
    else:
        for s, e, _, _ in ends:
            L.append(f".external {s} {e}")
    L += [f".freq fmin={freq:.4g} fmax={freq:.4g} ndec=1", ".end"]
    return "\n".join(L) + "\n"


def run(arms, freq=28e6, plane=None):
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "c.inp")
        open(path, "w").write(inp(arms, freq, plane))
        subprocess.run([FH, path], cwd=td, capture_output=True, text=True, timeout=3000)
        zc = open(os.path.join(td, "Zc.mat")).read()
    rows = []
    for line in zc.splitlines()[1:]:
        vals = re.findall(r"([-+0-9.eE]+)\s*([-+][0-9.eE]+)j", line)
        if vals:
            rows.append([complex(float(a), float(b)) for a, b in vals])
    Z = np.array(rows)
    return Z.imag / (2 * np.pi * freq), Z.real


def bbox(arms, ext=9e-3):
    p = np.vstack([c.p for a in arms for c in a])
    return p[:, 0].min() - ext, p[:, 0].max() + ext, p[:, 1].min() - ext, p[:, 1].max() + ext


if __name__ == "__main__":
    import pa_strings as P
    G = P.geometry()
    zp = -0.2e-3                    # L2 top surface
    zc = zp - 0.0175e-3             # plane centre (35 um)
    out = {}
    cases = []
    for L in (22, 56, 47):
        cases.append((f"single {L} nH", [[P.part(L, G=G)]]))
    c1, c2 = P.part(56, G=G), P.part(56, x=P.SMS_PITCH, G=G)
    cases.append(("pair 56 nH in line, 5.8 mm (2 loops)", [[c1], [c2]]))
    for s in ([56, 22, 22], [22, 22], [47, 47]):
        cs, _ = P.string_conductors(s, G)
        cases.append((f"string {s}", [cs]))
    for name, arms in cases:
        row = {}
        for mode in ("free", "L2 0.2 mm"):
            t = time.time()
            pl = None
            if mode != "free":
                x0, x1, y0, y1 = bbox(arms)
                pl = (x0, x1, y0, y1, zc, 0.25e-3)
            Lfh, _ = run(arms, plane=pl)
            # Neumann: arm matrix (sum over the conductors of each arm)
            La = P.arm_matrix(arms, None if mode == "free" else zp)
            row[mode] = {"fasthenry_nH": (Lfh * 1e9).round(2).tolist(),
                         "neumann_nH": (La * 1e9).round(2).tolist(),
                         "seconds": round(time.time() - t)}
        out[name] = row
        print(name, json.dumps(row), flush=True)
    json.dump(out, open(os.path.join(HERE, "fasthenry_check.json"), "w"), indent=1)
