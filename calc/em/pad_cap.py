#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Quasi-static capacitance of one L1 pad to the GND plane below it
(3D finite differences, Laplace equation with dielectric). An
independent check of the pad capacitance that the openEMS co-simulation
gives, and the scaling for the pad-size and L2-opening rules.

Usage: python3 pad_cap.py   -> prints a table, writes pad_cap.json
Stack-up: L1 copper sheet on 0.2234 mm Er 4.13 over L2 (solid), or with
L2 opened under the pad: 0.2234 mm Er 4.13 + 0.3152 mm Er 4.41 to L3 GND.
Grid 0.025 mm, box 1.5 mm beyond the pad and 1.5 mm above, potential 0
on the outer box (box size effect: see the check in __main__).
"""
import json, os
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

EPS0 = 8.8541878128e-12
HERE = os.path.dirname(os.path.abspath(__file__))


def pad_cap(w, l, layers, h=0.025e-3, margin=1.5e-3, air=1.5e-3, ring=None):
    """w, l: pad size (m). layers: list of (thickness, er) from L1 down to
    the GND plane. Returns C (F)."""
    hsub = sum(t for t, _ in layers)
    nx = int(round((w + 2 * margin) / h)) + 1
    ny = int(round((l + 2 * margin) / h)) + 1
    nz_sub = int(round(hsub / h))
    nz = nz_sub + int(round(air / h)) + 1
    x = np.arange(nx) * h - (w / 2 + margin)
    y = np.arange(ny) * h - (l / 2 + margin)
    z = np.arange(nz) * h - hsub                       # z = 0: L1
    # permittivity on cells (between nodes): cell k spans z[k]..z[k+1]
    zc = 0.5 * (z[:-1] + z[1:])
    erz = np.ones(nz - 1)
    top = 0.0
    for t, er in layers:
        erz[(zc < top) & (zc > top - t)] = er
        top -= t
    N = nx * ny * nz
    idx = np.arange(N).reshape(nx, ny, nz)
    fixed = np.zeros((nx, ny, nz), bool)
    val = np.zeros((nx, ny, nz))
    fixed[:, :, 0] = True                               # GND plane
    fixed[0, :, :] = fixed[-1, :, :] = True
    fixed[:, 0, :] = fixed[:, -1, :] = True
    fixed[:, :, -1] = True
    k0 = nz_sub
    pad = (np.abs(x)[:, None] <= w / 2 + 1e-12) & (np.abs(y)[None, :] <= l / 2 + 1e-12)
    fixed[:, :, k0][pad] = True
    val[:, :, k0][pad] = 1.0
    if ring is not None:                       # L1 GND pour, `ring` clearance
        out = (np.abs(x)[:, None] > w / 2 + ring) | (np.abs(y)[None, :] > l / 2 + ring)
        fixed[:, :, k0][out] = True
    # face permittivities: x/y faces at node height k average the cells k-1, k
    epn = np.empty(nz)
    epn[0], epn[-1] = erz[0], erz[-1]
    epn[1:-1] = 0.5 * (erz[:-1] + erz[1:])
    rows, cols, data = [], [], []
    diag = np.zeros(N)
    def add(a, b, g):
        rows.extend([a, b]); cols.extend([b, a]); data.extend([-g, -g])
        np.add.at(diag, a, g); np.add.at(diag, b, g)
    # x links
    a = idx[:-1, :, :].ravel(); b = idx[1:, :, :].ravel()
    add(a, b, np.broadcast_to(epn, (nx - 1, ny, nz)).ravel())
    a = idx[:, :-1, :].ravel(); b = idx[:, 1:, :].ravel()
    add(a, b, np.broadcast_to(epn, (nx, ny - 1, nz)).ravel())
    a = idx[:, :, :-1].ravel(); b = idx[:, :, 1:].ravel()
    add(a, b, np.broadcast_to(erz, (nx, ny, nz - 1)).ravel())
    rows = np.concatenate([np.atleast_1d(r) for r in rows])
    cols = np.concatenate([np.atleast_1d(c) for c in cols])
    data = np.concatenate([np.atleast_1d(d) for d in data])
    A = sp.csr_matrix((data, (rows, cols)), shape=(N, N)) + sp.diags(diag)
    f = fixed.ravel()
    v = val.ravel()
    free = ~f
    Aff = A[free][:, free]
    rhs = -A[free][:, f] @ v[f]
    sol, info = spla.cg(Aff, rhs, rtol=1e-8, maxiter=20000,
                        M=sp.diags(1 / Aff.diagonal()))
    phi = v.copy()
    phi[free] = sol
    # charge on the pad = sum of fluxes out of the pad nodes (A phi at pad nodes)
    q = (A @ phi)[(fixed & (val > 0)).ravel()].sum()
    return float(q * EPS0 * h)


if __name__ == "__main__":
    solid = [(0.2234e-3, 4.13)]
    opened = [(0.2234e-3, 4.13), (0.3152e-3, 4.41)]
    rows = {}
    for name, w, l in (("0402 pad KiCad 0.56 x 0.62", 0.56e-3, 0.62e-3),
                       ("0402 pad small 0.45 x 0.50", 0.45e-3, 0.50e-3),
                       ("0603 pad KiCad 0.875 x 0.95", 0.875e-3, 0.95e-3),
                       ("0603 pad small 0.70 x 0.80", 0.70e-3, 0.80e-3),
                       ("bridge 0.30 x 0.40", 0.30e-3, 0.40e-3)):
        c1 = pad_cap(w, l, solid)
        c2 = pad_cap(w, l, opened)
        pp = EPS0 * 4.13 * w * l / 0.2234e-3
        rows[name] = {"solid_L2_fF": round(c1 * 1e15, 1), "L2_opened_fF": round(c2 * 1e15, 1),
                      "parallel_plate_fF": round(pp * 1e15, 1)}
        print(name, rows[name], flush=True)
    # L1 GND pour around a 0402 pad (solid L2): clearance study
    for g in (0.2e-3, 0.3e-3, 0.5e-3, 0.75e-3):
        rows[f"0402 pad, L1 pour at {g*1e3:.2f} mm"] = round(
            pad_cap(0.56e-3, 0.62e-3, solid, ring=g) * 1e15, 1)
        print(f"pour {g*1e3:.2f} mm", rows[f"0402 pad, L1 pour at {g*1e3:.2f} mm"], flush=True)
    # discretisation check (0402 pad, solid L2): box and grid
    rows["check 0402: box 2.2 mm"] = round(pad_cap(0.56e-3, 0.62e-3, solid, margin=2.2e-3,
                                                    air=2.2e-3) * 1e15, 1)
    rows["check 0402: grid 0.035 mm"] = round(pad_cap(0.56e-3, 0.62e-3, solid, h=0.035e-3) * 1e15, 1)
    print({k: v for k, v in rows.items() if k.startswith("check")}, flush=True)
    json.dump(rows, open(os.path.join(HERE, "pad_cap.json"), "w"), indent=1)
