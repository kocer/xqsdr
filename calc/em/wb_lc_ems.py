#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""openEMS FDTD of the layout of one GHz LC filter (wb_lc_layout.py) with
every part as an internal lumped port (port co-simulation).

Usage (openEMS Python bindings, see EM.md):
    python3 wb_lc_ems.py lc_1580 [first_port last_port]
Writes WORK/<name>/col_<k>.npz (one excitation per port). wb_lc_cosim.py
assembles the N-port S-matrix and connects the part models.

FDTD set-up:
  - z = 0: L1 copper (PEC sheets). z = -0.2234 mm: L2 GND = PEC boundary
    (the layers below L2 do not see the filter). Dielectric Er 4.13,
    tan d 0.02 at 1.6 GHz (conductivity model). Air to z = +3 mm.
  - x, y and z max: PML_8. Domain 2.5 mm beyond the copper.
  - Vias: PEC cylinders, drill 0.3 mm, L1 to L2.
  - Ports: external 50 ohm, vertical, at the feed line ends; part ports
    across the pad gap (sheet at z = 0, current along the part axis), 50 ohm.
  - Mesh: all copper edges, max 0.1 mm in the copper area, 0.4 mm outside;
    4 cells in the dielectric.
  - Gaussian excitation 1-5 GHz (-20 dB points; f0 3 GHz, fc 2 GHz), end
    fixed length 24000 steps (2.6 ns; the port signals are constant after
    1.7 ns). An excitation that reaches down to DC (f0 = fc) leaves a
    constant DC state at all ports after the pulse (about 20 % of the
    peak; the energy stays at -12 dB and the end criterion never
    triggers); its size follows the DC content of the excitation. With
    f0 = 1.5 fc it is about 2 % of the peak; remove_dc() subtracts it
    from the probe signals before the DFT. Below 0.3 GHz the EM result is not used
    (the layout parasitics there are negligible; wb_lc_cosim.py takes the
    circuit model with the fitted parasitics for 100-200 MHz).
"""
import glob, os, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from wb_lc_layout import build_variant, H_SUB, ER, TAND, W50, VIA_DRILL, H_L2L3, ER_CORE, CU_IN

WORK = os.environ.get("XQSDR_EMS", "/var/tmp/xqsdr-build/ems")
F0 = float(os.environ.get("EMS_F0", "3.0e9"))     # Gauss centre
FC = float(os.environ.get("EMS_FC", "2.0e9"))     # -20 dB at F0 +- FC
FREQ = np.linspace(20e6, 4.5e9, 900)
THREADS = int(os.environ.get("EMS_THREADS", "4"))


def merge(v, dmin=0.045):
    """Edge coordinates -> mesh lines; lines closer than dmin merge (the
    time step follows the smallest cell)."""
    v = sorted(v)
    out = [[v[0]]]
    for x in v[1:]:
        if x - out[-1][-1] < dmin:
            out[-1].append(x)
        else:
            out.append([x])
    return [round(float(np.mean(g)), 4) for g in out]


def lines(edges, fine_edges, lo, hi, fine=0.1, coarse=0.3, near=0.5, grow=1.4, outer=0.8):
    """Mesh lines: the edges, gaps filled with `fine` spacing within `near`
    mm of a filter copper edge and `coarse` elsewhere; graded to the domain
    ends (max `outer`)."""
    fe = np.array(sorted(fine_edges))
    e = sorted(edges)
    out = [e[0]]
    for a, b in zip(e[:-1], e[1:]):
        m = 0.5 * (a + b)
        d = np.min(np.abs(fe - m)) if len(fe) else 9
        h = fine if d - 0.5 * (b - a) < near else coarse
        n = max(1, int(np.ceil((b - a) / h - 1e-9)))
        out += list(np.linspace(a, b, n + 1)[1:])
    # graded extension to the domain ends
    for sgn, end in ((-1, lo), (1, hi)):
        x, h = (out[0], fine) if sgn < 0 else (out[-1], fine)
        ext = []
        while True:
            h = min(h * grow, outer)
            x = x + sgn * h
            if (sgn < 0 and x <= end) or (sgn > 0 and x >= end):
                ext.append(end)
                break
            ext.append(x)
        out = (ext[::-1] + out) if sgn < 0 else (out + ext)
    return [round(float(v), 4) for v in out]


def model(lay, exc, sim_path):
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    from openEMS.physical_constants import EPS0

    FDTD = openEMS(EndCriteria=1e-5, NrTS=int(os.environ.get("EMS_NRTS", "24000")))
    FDTD.SetGaussExcite(F0, FC)
    FDTD.SetBoundaryCond(["PML_8", "PML_8", "PML_8", "PML_8", "PEC", "PML_8"])
    CSX = ContinuousStructure()
    FDTD.SetCSX(CSX)
    mesh = CSX.GetGrid()
    mesh.SetDeltaUnit(1e-3)

    allr = lay.rects + lay.pour
    xs = [r[0] for r in allr] + [r[2] for r in allr]
    ys = [r[1] for r in allr] + [r[3] for r in allr]
    void = lay.l2 is not None
    zb = -(H_SUB + CU_IN + H_L2L3) if void else -H_SUB     # PEC bottom: L3 or L2
    if void:                                                # edges of the L2 openings
        g = 0.10
        for r in [r for r in lay.rects if r not in lay.gnd_rects and r not in lay.feed_rects]:
            xs += [r[0] - g, r[2] + g]
            ys += [r[1] - g, r[3] + g]
    for vx, vy in lay.vias:
        xs += [vx - VIA_DRILL / 2, vx + VIA_DRILL / 2]
        ys += [vy - VIA_DRILL / 2, vy + VIA_DRILL / 2]
    xmin, xmax = min(xs) - 2.5, max(xs) + 2.5
    ymin, ymax = min(ys) - 2.5, max(ys) + 2.5
    fx = [r[0] for r in lay.rects] + [r[2] for r in lay.rects]
    fy = [r[1] for r in lay.rects] + [r[3] for r in lay.rects]
    fine = float(os.environ.get("EMS_FINE", "0.1"))          # mesh check: 0.06
    mesh.AddLine("x", lines(merge(xs), fx, xmin, xmax, fine=fine, coarse=3 * fine))
    mesh.AddLine("y", lines(merge(ys), fy, ymin, ymax, fine=fine, coarse=3 * fine))
    nz = 5 if fine >= 0.1 else 7
    zl = list(np.linspace(-H_SUB, 0, nz)) + [0.05, 0.12, 0.25, 0.5, 1.0, 1.8, 3.0]
    if void:
        zl += list(np.linspace(zb, -H_SUB, 6))
    mesh.AddLine("z", zl)
    mesh.SmoothMeshLines("z", 0.4, 1.4)

    kappa = 2 * np.pi * 1.6e9 * EPS0 * ER * TAND
    sub = CSX.AddMaterial("FR4", epsilon=ER, kappa=kappa)
    sub.AddBox([xmin, ymin, -H_SUB], [xmax, ymax, 0])
    if void:
        core = CSX.AddMaterial("core", epsilon=ER_CORE,
                               kappa=2 * np.pi * 1.6e9 * EPS0 * ER_CORE * TAND)
        core.AddBox([xmin, ymin, zb], [xmax, ymax, -H_SUB])
        l2 = CSX.AddMetal("L2")
        for r in lay.l2:
            l2.AddBox([max(r[0], xmin), max(r[1], ymin), -H_SUB],
                      [min(r[2], xmax), min(r[3], ymax), -H_SUB], priority=10)
        # L2 outside the rasterised area
        bx0, bx1, by0, by1 = lay.l2_bounds
        for a in ([xmin, ymin, bx0, ymax], [bx1, ymin, xmax, ymax],
                  [bx0, ymin, bx1, by0], [bx0, by1, bx1, ymax]):
            if a[2] > a[0] and a[3] > a[1]:
                l2.AddBox([a[0], a[1], -H_SUB], [a[2], a[3], -H_SUB], priority=10)
    cu = CSX.AddMetal("L1")
    for r in allr:
        cu.AddBox([r[0], r[1], 0], [r[2], r[3], 0], priority=10)
    via = CSX.AddMetal("via")
    for vx, vy in lay.vias:
        via.AddCylinder([vx, vy, zb], [vx, vy, 0], VIA_DRILL / 2, priority=10)

    ports = []
    x_in, x_out = lay.ext[0][0], lay.ext[1][0]
    ports.append(FDTD.AddLumpedPort(1, 50, [x_in, -W50 / 2, -H_SUB], [x_in, W50 / 2, 0], "z",
                                    excite=1 if exc == 0 else 0, priority=5))
    ports.append(FDTD.AddLumpedPort(2, 50, [x_out, -W50 / 2, -H_SUB], [x_out, W50 / 2, 0], "z",
                                    excite=1 if exc == 1 else 0, priority=5))
    for i, p in enumerate(lay.ports):
        b = p["box"]
        ports.append(FDTD.AddLumpedPort(3 + i, 50, [b[0], b[1], 0], [b[2], b[3], 0], p["dir"],
                                        excite=1 if exc == 2 + i else 0, priority=5))
    return FDTD, CSX, ports


def remove_dc(sim, tail=0.15):
    """Subtract the constant late-time value from every port probe (see
    the excitation note above). Returns the largest offset relative to the
    peak of its signal."""
    worst = 0.0
    for fn in glob.glob(os.path.join(sim, "port_[ui]t_*")):
        head = [l for l in open(fn) if l.startswith("%")]
        d = np.loadtxt(fn, comments="%")
        n = len(d)
        off = d[int((1 - tail) * n):, 1].mean()
        worst = max(worst, abs(off) / (np.abs(d[:, 1]).max() + 1e-300))
        d[:, 1] -= off
        with open(fn, "w") as fh:
            fh.writelines(head)
            np.savetxt(fh, d, delimiter="\t", fmt="%.10g")
    return worst


def run_col(name, k):
    lay = build_variant(name)
    out = os.path.join(WORK, name)
    os.makedirs(out, exist_ok=True)
    dst = os.path.join(out, f"col_{k}.npz")
    if os.path.exists(dst):
        return
    sim = os.path.join(out, f"sim_{k}")
    FDTD, CSX, ports = model(lay, k, sim)
    t = time.time()
    FDTD.Run(sim, cleanup=True, verbose=0, numThreads=THREADS)
    dc = remove_dc(sim)
    ui, ur, ii, ir = [], [], [], []
    for p in ports:
        p.CalcPort(sim, FREQ, ref_impedance=50)
        ui.append(p.uf_inc); ur.append(p.uf_ref)
    np.savez(dst, f=FREQ, uf_inc=np.array(ui), uf_ref=np.array(ur), k=k,
             seconds=time.time() - t, dc_offset=dc)
    import shutil
    shutil.rmtree(sim, ignore_errors=True)
    print(f"{name} port {k + 1}/{len(ports)} done in {time.time() - t:.0f} s, "
          f"DC offset {dc:.1e}", flush=True)


if __name__ == "__main__":
    name = sys.argv[1]
    n = len(build_variant(name).ports) + 2
    a = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    b = int(sys.argv[3]) if len(sys.argv) > 3 else n - 1
    for k in range(a, b + 1):
        run_col(name, k)
