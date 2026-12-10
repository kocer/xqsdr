#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""LC ladder analysis and optimisation.

A ladder is a list of arms. Each arm is a tuple (kind, values):

    ("sL",  L)          series inductor
    ("sC",  C)          series capacitor
    ("pL",  L)          shunt inductor
    ("pC",  C)          shunt capacitor
    ("sLC", L, C)       series arm: L parallel C (elliptic notch)
    ("pLC", L, C)       shunt arm: L series C to ground (series resonator)
    ("pLpC", L, C)      shunt arm: L parallel C to ground (parallel resonator)

Losses: each inductor has Q = QL at the analysis frequency (constant Q model).
Each capacitor has Q = QC. The model is a first-order loss model. It is
sufficient for insertion loss and stop-band estimates at HF.

Units: H, F, Hz, ohm.
"""
import math
import numpy as np

QL_DEFAULT = 25.0
QC_DEFAULT = 500.0

E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]
E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0,
       3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]


def snap(x, series=E24):
    """Return the nearest value of the E series."""
    if x <= 0:
        return x
    d = math.floor(math.log10(x))
    best = None
    for dd in (d - 1, d, d + 1):
        for m in series:
            v = m * 10 ** dd
            if best is None or abs(math.log(v / x)) < abs(math.log(best / x)):
                best = v
    return best


def _zl(L, w, q):
    return 1j * w * L + (w * L / q if q else 0.0)


def _zc(C, w, q):
    xc = 1.0 / (w * C)
    return -1j * xc + (xc / q if q else 0.0)


def abcd(ladder, f, ql=QL_DEFAULT, qc=QC_DEFAULT):
    """ABCD matrices of the ladder at the frequencies f (array)."""
    f = np.atleast_1d(np.asarray(f, dtype=float))
    w = 2 * math.pi * f
    A = np.ones_like(w, dtype=complex)
    B = np.zeros_like(w, dtype=complex)
    C = np.zeros_like(w, dtype=complex)
    D = np.ones_like(w, dtype=complex)
    for arm in ladder:
        kind = arm[0]
        if kind == "sL":
            z = _zl(arm[1], w, ql); m = (1, z, 0, 1)
        elif kind == "sC":
            z = _zc(arm[1], w, qc); m = (1, z, 0, 1)
        elif kind == "pL":
            y = 1 / _zl(arm[1], w, ql); m = (1, 0, y, 1)
        elif kind == "pC":
            y = 1 / _zc(arm[1], w, qc); m = (1, 0, y, 1)
        elif kind == "sLC":
            zl, zc = _zl(arm[1], w, ql), _zc(arm[2], w, qc)
            z = zl * zc / (zl + zc); m = (1, z, 0, 1)
        elif kind == "pLC":
            z = _zl(arm[1], w, ql) + _zc(arm[2], w, qc)
            m = (1, 0, 1 / z, 1)
        elif kind == "pLpC":
            y = 1 / _zl(arm[1], w, ql) + 1 / _zc(arm[2], w, qc)
            m = (1, 0, y, 1)
        else:
            raise ValueError(kind)
        a, b, c, d = m
        A, B, C, D = A * a + B * c, A * b + B * d, C * a + D * c, C * b + D * d
    return A, B, C, D


def s21_s11(ladder, f, z0=50.0, **kw):
    """S21 and S11 in dB for source and load z0."""
    A, B, C, D = abcd(ladder, f, **kw)
    den = A + B / z0 + C * z0 + D
    s21 = 2 / den
    s11 = (A + B / z0 - C * z0 - D) / den
    return 20 * np.log10(np.abs(s21)), 20 * np.log10(np.abs(s11) + 1e-15)


def values(ladder):
    """Flat list of the component values (for optimisation)."""
    out = []
    for arm in ladder:
        out += list(arm[1:])
    return out


def rebuild(ladder, vals):
    """Return a ladder with the same topology and new values."""
    out, i = [], 0
    for arm in ladder:
        n = len(arm) - 1
        out.append((arm[0],) + tuple(vals[i:i + n]))
        i += n
    return out


def monte_carlo(ladder, f, tol_l=0.05, tol_c=0.05, n=500, seed=1, **kw):
    """S21 statistics with uniform tolerances. Returns (min, median, max) arrays."""
    rng = np.random.default_rng(seed)
    runs = []
    for _ in range(n):
        lad = []
        for arm in ladder:
            new = [arm[0]]
            kinds = {"sL": "L", "pL": "L", "sC": "C", "pC": "C"}
            if arm[0] in kinds:
                t = tol_l if kinds[arm[0]] == "L" else tol_c
                new.append(arm[1] * (1 + rng.uniform(-t, t)))
            else:
                new.append(arm[1] * (1 + rng.uniform(-tol_l, tol_l)))
                new.append(arm[2] * (1 + rng.uniform(-tol_c, tol_c)))
            lad.append(tuple(new))
        runs.append(s21_s11(lad, f, **kw)[0])
    r = np.array(runs)
    return r.min(0), np.median(r, 0), r.max(0)


def spice(ladder, name, z0=50.0, ql=QL_DEFAULT):
    """ngspice subcircuit text of the ladder (ports: in out gnd).

    Inductor loss is a series resistor computed at the frequency fq, which the
    caller passes in the name as a comment only. The schematic simulation uses
    the real part models, so this netlist is for a cross-check of the Python
    analysis only."""
    lines = [f".subckt {name} in out 0"]
    node, k = "in", 0
    for arm in ladder:
        kind, v = arm[0], arm[1:]
        k += 1
        if kind == "sL":
            lines.append(f"L{k} {node} n{k} {v[0]:.6e}"); node = f"n{k}"
        elif kind == "sC":
            lines.append(f"C{k} {node} n{k} {v[0]:.6e}"); node = f"n{k}"
        elif kind == "pL":
            lines.append(f"L{k} {node} 0 {v[0]:.6e}")
        elif kind == "pC":
            lines.append(f"C{k} {node} 0 {v[0]:.6e}")
        elif kind == "sLC":
            lines.append(f"L{k} {node} n{k} {v[0]:.6e}")
            lines.append(f"C{k} {node} n{k} {v[1]:.6e}"); node = f"n{k}"
        elif kind == "pLC":
            lines.append(f"L{k} {node} m{k} {v[0]:.6e}")
            lines.append(f"C{k} m{k} 0 {v[1]:.6e}")
        elif kind == "pLpC":
            lines.append(f"L{k} {node} 0 {v[0]:.6e}")
            lines.append(f"C{k} {node} 0 {v[1]:.6e}")
    lines.append(f"Rlink {node} out 1e-6")
    lines.append(f".ends {name}")
    return "\n".join(lines)
