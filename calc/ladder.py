#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""LC ladder analysis (ABCD matrices) and ngspice export.

A ladder is a list of arms. Each arm is a tuple (kind, values):

    ("sL",  L)          series inductor
    ("sC",  C)          series capacitor
    ("pL",  L)          shunt inductor
    ("pC",  C)          shunt capacitor
    ("sLC", L, C)       series arm: L parallel C (elliptic notch tank)
    ("sLsC", L, C)      series arm: L in series with C (series resonator)
    ("pLC", L, C)       shunt arm: L in series with C to ground (series resonator)
    ("pLpC", L, C)      shunt arm: L parallel C to ground (parallel resonator)

Part models: `lm` is the inductor model and `cm` the capacitor model (see
parts.py). Each model has a method z(value, w, rscale) that returns the
complex impedance. Without models the analysis uses constant Q (ql, qc), as in
the first version of this file.

Units: H, F, Hz, ohm.
"""
import math
import numpy as np
from parts import ConstQ, Cap

QL_DEFAULT = 25.0
QC_DEFAULT = 500.0

E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]
E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0,
       3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]

# Value kinds per arm, in the order of the values
KINDS = {"sL": "L", "sC": "C", "pL": "L", "pC": "C",
         "sLC": "LC", "sLsC": "LC", "pLC": "LC", "pLpC": "LC"}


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


def kinds(ladder):
    """Flat list 'L'/'C' for the values of the ladder."""
    out = []
    for arm in ladder:
        out += list(KINDS[arm[0]])
    return out


def _models(lm, cm, ql, qc):
    return (lm if lm is not None else ConstQ(ql),
            cm if cm is not None else Cap(qc, 0.0))


def abcd(ladder, f, ql=QL_DEFAULT, qc=QC_DEFAULT, lm=None, cm=None, rs=None):
    """ABCD matrices of the ladder at the frequencies f (array).
    rs: optional list of loss scale factors, one per inductor (Monte Carlo)."""
    lm, cm = _models(lm, cm, ql, qc)
    f = np.atleast_1d(np.asarray(f, dtype=float))
    w = 2 * math.pi * f
    A = np.ones_like(w, dtype=complex)
    B = np.zeros_like(w, dtype=complex)
    C = np.zeros_like(w, dtype=complex)
    D = np.ones_like(w, dtype=complex)
    li = 0

    def zl(L):
        nonlocal li
        s = 1.0 if rs is None else rs[li]
        li += 1
        return lm.z(L, w, s)

    for arm in ladder:
        kind = arm[0]
        if kind == "sL":
            m = (1, zl(arm[1]), 0, 1)
        elif kind == "sC":
            m = (1, cm.z(arm[1], w), 0, 1)
        elif kind == "pL":
            m = (1, 0, 1 / zl(arm[1]), 1)
        elif kind == "pC":
            m = (1, 0, 1 / cm.z(arm[1], w), 1)
        elif kind == "sLC":
            a, b = zl(arm[1]), cm.z(arm[2], w)
            m = (1, a * b / (a + b), 0, 1)
        elif kind == "sLsC":
            m = (1, zl(arm[1]) + cm.z(arm[2], w), 0, 1)
        elif kind == "pLC":
            m = (1, 0, 1 / (zl(arm[1]) + cm.z(arm[2], w)), 1)
        elif kind == "pLpC":
            m = (1, 0, 1 / zl(arm[1]) + 1 / cm.z(arm[2], w), 1)
        else:
            raise ValueError(kind)
        a, b, c, d = m
        A, B, C, D = A * a + B * c, A * b + B * d, C * a + D * c, C * b + D * d
    return A, B, C, D


def s21_s11(ladder, f, z0=50.0, zs=None, zl=None, **kw):
    """S21 and S11 in dB. Source zs and load zl (both real, default z0).
    S21 is the transducer gain: 2 sqrt(zs zl) / (A zl + B + C zs zl + D zs).
    S11 is the reflection at the source port (reference zs)."""
    zs = z0 if zs is None else zs
    zl = z0 if zl is None else zl
    A, B, C, D = abcd(ladder, f, **kw)
    den = A * zl + B + C * zs * zl + D * zs
    s21 = 2 * math.sqrt(zs * zl) / den
    s11 = (A * zl + B - C * zs * zl - D * zs) / den
    return 20 * np.log10(np.abs(s21) + 1e-300), 20 * np.log10(np.abs(s11) + 1e-15)


def values(ladder):
    """Flat list of the component values."""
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


def n_inductors(ladder):
    return sum(1 for k in kinds(ladder) if k == "L")


def monte_carlo(ladder, f, tol_l=0.05, tol_c=0.05, n=500, seed=1, **kw):
    """S21 statistics with uniform tolerances. Returns (min, median, max) arrays."""
    rng = np.random.default_rng(seed)
    ks = kinds(ladder)
    v0 = values(ladder)
    runs = []
    for _ in range(n):
        v = [x * (1 + rng.uniform(-(tol_l if k == "L" else tol_c), tol_l if k == "L" else tol_c))
             for x, k in zip(v0, ks)]
        runs.append(s21_s11(rebuild(ladder, v), f, **kw)[0])
    r = np.array(runs)
    return r.min(0), np.median(r, 0), r.max(0)


def spice(ladder, name, z0=50.0, ql=QL_DEFAULT, lm=None, cm=None, fq=None):
    """ngspice subcircuit text of the ladder (ports: in out, ground 0).

    With part models (lm, cm) the netlist contains the same loss model as the
    Python analysis (frequency-dependent resistors through 'hertz'). Without
    models, each inductor gets a fixed series resistor wL/ql at the frequency
    fq (band centre), and the capacitors are ideal."""
    lines = [f".subckt {name} in out"]
    node, k = "in", 0

    def ind(tag, a, b, L):
        if lm is not None:
            lines.extend(lm.spice(tag, a, b, L))
        else:
            r = 2 * math.pi * fq * L / ql if fq else 0.0
            lines.append(f"R{tag} {a} {tag}_r {r:.6e}")
            lines.append(f"L{tag} {tag}_r {b} {L:.6e}")

    def cap(tag, a, b, C):
        if cm is not None:
            lines.extend(cm.spice(tag, a, b, C))
        else:
            lines.append(f"C{tag} {a} {b} {C:.6e}")

    for arm in ladder:
        kind, v = arm[0], arm[1:]
        k += 1
        nxt = f"n{k}"
        if kind == "sL":
            ind(f"x{k}", node, nxt, v[0]); node = nxt
        elif kind == "sC":
            cap(f"c{k}", node, nxt, v[0]); node = nxt
        elif kind == "pL":
            ind(f"x{k}", node, "0", v[0])
        elif kind == "pC":
            cap(f"c{k}", node, "0", v[0])
        elif kind == "sLC":
            ind(f"x{k}", node, nxt, v[0]); cap(f"c{k}", node, nxt, v[1]); node = nxt
        elif kind == "sLsC":
            ind(f"x{k}", node, f"m{k}", v[0]); cap(f"c{k}", f"m{k}", nxt, v[1]); node = nxt
        elif kind == "pLC":
            ind(f"x{k}", node, f"m{k}", v[0]); cap(f"c{k}", f"m{k}", "0", v[1])
        elif kind == "pLpC":
            ind(f"x{k}", node, "0", v[0]); cap(f"c{k}", node, "0", v[1])
    lines.append(f"Vlink {node} out 0")
    lines.append(f".ends {name}")
    return "\n".join(lines)
