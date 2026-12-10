#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Generic LC filter synthesis against a mask, with E-series realisation.

A design is a topology (ladder with start values) plus a mask:

    mask = {
        "pass": [(f1, f2, il_max_dB, rl_min_dB), ...],
        "stop": [(f1, f2, att_min_dB), ...],
    }

Steps:
  1. Continuous optimisation of all values (log scale) with an upper limit on
     each inductor (available parts).
  2. Snap: inductors to E12, capacitors to E24.
  3. Coordinate descent over neighbour values.
  4. Monte Carlo with part tolerances.
"""
import math
import numpy as np
from scipy.optimize import minimize
from ladder import s21_s11, rebuild, values, E12, E24, snap


def _kinds(ladder):
    """Per value: 'L' or 'C'."""
    out = []
    for arm in ladder:
        k = arm[0]
        if k in ("sL", "pL"):
            out.append("L")
        elif k in ("sC", "pC"):
            out.append("C")
        else:
            out += ["L", "C"]
    return out


def _grid(mask, n=41):
    gp = [(np.linspace(a, b, n), il, rl) for a, b, il, rl in mask["pass"]]
    gs = [(np.geomspace(a, b, n), att) for a, b, att in mask["stop"]]
    return gp, gs


def penalty(lad, mask, ql, qc, margin=0.0, grids=None):
    gp, gs = grids or _grid(mask)
    p = 0.0
    for f, il, rl in gp:
        s21, s11 = s21_s11(lad, f, ql=ql, qc=qc)
        p += np.sum(np.maximum(-s21 - il + margin, 0) ** 2)
        p += np.sum(np.maximum(s11 + rl + margin, 0) ** 2)
    for f, att in gs:
        s21, _ = s21_s11(lad, f, ql=ql, qc=qc)
        p += np.sum(np.maximum(s21 + att + margin, 0) ** 2)
    return p


def optimise(lad0, mask, ql, qc, lmax=10e-6, lmin=10e-9, margin=1.0, iters=30000):
    kinds = _kinds(lad0)
    grids = _grid(mask)

    def clamp(v):
        return [min(max(x, lmin), lmax) if k == "L" else x for x, k in zip(v, kinds)]

    def f(x):
        return penalty(rebuild(lad0, clamp(np.exp(x))), mask, ql, qc, margin, grids)

    x = np.log(values(lad0))
    best = None
    for _ in range(3):
        r = minimize(f, x, method="Nelder-Mead",
                     options={"maxiter": iters, "xatol": 1e-7, "fatol": 1e-12,
                              "adaptive": True})
        x = r.x
        if best is None or r.fun < best.fun:
            best = r
    return rebuild(lad0, clamp(np.exp(best.x))), best.fun


def neighbours(v, series, k=2):
    d = math.floor(math.log10(v))
    allv = sorted(m * 10 ** dd for dd in (d - 1, d, d + 1) for m in series)
    i = min(range(len(allv)), key=lambda j: abs(math.log(allv[j] / v)))
    return allv[max(0, i - k): i + k + 1]


def realise(lad, mask, ql, qc, lmax=10e-6, margin=0.5):
    kinds = _kinds(lad)
    vals = values(lad)
    vals = [snap(v, E12 if k == "L" else E24) for v, k in zip(vals, kinds)]
    vals = [min(v, lmax) if k == "L" else v for v, k in zip(vals, kinds)]
    grids = _grid(mask)
    p = penalty(rebuild(lad, vals), mask, ql, qc, margin, grids)
    for _ in range(6):
        improved = False
        for i, k in enumerate(kinds):
            for v in neighbours(vals[i], E12 if k == "L" else E24):
                if k == "L" and v > lmax:
                    continue
                t = list(vals); t[i] = v
                pt = penalty(rebuild(lad, t), mask, ql, qc, margin, grids)
                if pt < p - 1e-12:
                    vals, p, improved = t, pt, True
        if not improved:
            break
    return rebuild(lad, vals), p


def report(lad, mask, ql, qc, tol_l=0.05, tol_c=0.02, n=300, seed=3):
    """Nominal and Monte Carlo worst case for each mask segment."""
    rng = np.random.default_rng(seed)
    kinds = _kinds(lad)
    vals = values(lad)
    runs = [vals] + [[v * (1 + rng.uniform(-(tol_l if k == "L" else tol_c),
                                            (tol_l if k == "L" else tol_c)))
                      for v, k in zip(vals, kinds)] for _ in range(n)]
    out = {"pass": [], "stop": []}
    for a, b, il, rl in mask["pass"]:
        f = np.linspace(a, b, 41)
        res = [s21_s11(rebuild(lad, v), f, ql=ql, qc=qc) for v in runs]
        nom = res[0]
        out["pass"].append({
            "band_MHz": (a / 1e6, b / 1e6),
            "IL_nom_dB": round(float(-nom[0].min()), 2),
            "RL_nom_dB": round(float(-nom[1].max()), 1),
            "IL_mc_dB": round(float(max(-r[0].min() for r in res)), 2),
            "RL_mc_dB": round(float(min(-r[1].max() for r in res)), 1),
            "spec": (il, rl)})
    for a, b, att in mask["stop"]:
        f = np.geomspace(a, b, 41)
        res = [s21_s11(rebuild(lad, v), f, ql=ql, qc=qc)[0] for v in runs]
        out["stop"].append({
            "band_MHz": (a / 1e6, b / 1e6),
            "att_nom_dB": round(float(-res[0].max()), 1),
            "att_mc_dB": round(float(min(-r.max() for r in res)), 1),
            "spec": att})
    return out


def passes(rep):
    ok = all(p["IL_mc_dB"] <= p["spec"][0] and p["RL_mc_dB"] >= p["spec"][1]
             for p in rep["pass"])
    return ok and all(s["att_mc_dB"] >= s["spec"] for s in rep["stop"])


def fmt(lad):
    parts = []
    for arm in lad:
        k = arm[0]
        def u(v, kind):
            return f"{v*1e9:.0f}nH" if kind == "L" and v < 1e-6 else (
                f"{v*1e6:.2f}uH" if kind == "L" else f"{v*1e12:.1f}pF")
        if k in ("sL", "pL"):
            parts.append(f"{k}:{u(arm[1],'L')}")
        elif k in ("sC", "pC"):
            parts.append(f"{k}:{u(arm[1],'C')}")
        else:
            parts.append(f"{k}:{u(arm[1],'L')}/{u(arm[2],'C')}")
    return "  ".join(parts)
