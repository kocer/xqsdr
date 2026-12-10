#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""LC filter synthesis: classical prototypes, then bounded refinement, then
E-series realisation, then Monte Carlo.

Steps:
  1. Exact prototype: Chebyshev g values (closed form) or elliptic (Cauer)
     low-pass prototype by Darlington synthesis with zero shifting.
  2. Frequency and impedance transforms: LP, HP (dual T form, fewest
     inductors), LP to BP, and Dishal coupled resonators (top-C).
  3. Refinement against the mask with the real part models (losses, parasitic
     capacitance, ESL): scipy least_squares on log values with bounds.
  4. Realisation: inductors from the JLC stock list, capacitors from E24.
     Discrete neighbour search (coordinate and pair moves).
  5. Monte Carlo with part tolerances and loss spread.

A mask is:
    {"pass": [(f1, f2, il_max_dB, rl_min_dB), ...],
     "stop": [(f1, f2, att_min_dB), ...]}
"""
import itertools
import math
import numpy as np
from scipy import signal
from scipy.optimize import least_squares
from ladder import s21_s11, rebuild, values, kinds, E24

# ---------------------------------------------------------------------------
# 1. Prototypes (normalised: 1 ohm, pass-band edge 1 rad/s)
# ---------------------------------------------------------------------------


def cheby_g(n, ripple_db):
    """Chebyshev low-pass g values g1..gn (odd n: equal terminations)."""
    beta = math.log(1 / math.tanh(ripple_db * math.log(10) / 40))
    gam = math.sinh(beta / (2 * n))
    a = [math.sin((2 * k - 1) * math.pi / (2 * n)) for k in range(1, n + 1)]
    b = [gam ** 2 + math.sin(k * math.pi / n) ** 2 for k in range(1, n + 1)]
    g = [2 * a[0] / gam]
    for k in range(1, n):
        g.append(4 * a[k - 1] * a[k] / (b[k - 1] * g[k - 1]))
    return g


def _pmul(a, b):
    return np.polymul(a, b)


def _peval(p, s):
    return np.polyval(p, s)


def ellip_proto(n, rp, rs, order=None):
    """Elliptic low-pass prototype, odd n, pi form:
    [("C", c1), ("T", L2, C2), ("C", c3), ..., ("C", cn)].
    Darlington synthesis: S11 = F/E from the Feldtkeller equation, input
    admittance Y = (E + F)/(E - F), then zero shifting: a partial shunt C makes
    the rest of Y zero at the next transmission zero, then a parallel LC tank
    in the series arm removes the pole. Returns None when an element is not
    positive for every extraction order."""
    assert n % 2 == 1
    z, p, k = signal.ellipap(n, rp, rs)
    E = np.real(np.poly(p))
    P = np.real(k * np.poly(z))
    wz = sorted(set(round(abs(x.imag), 12) for x in z))
    # |E(jw)|^2 - |P(jw)|^2 as a polynomial in x = w^2
    def mag2(c):
        cj = np.array([ci * (1j) ** (len(c) - 1 - i) for i, ci in enumerate(c)])
        m = np.real(np.polymul(cj, np.conj(cj)))
        m = m[::-1][::2][::-1]         # even powers of w -> polynomial in x
        return m
    me, mp = mag2(E), mag2(P)
    mp = np.concatenate([np.zeros(len(me) - len(mp)), mp])
    g = me - mp
    g[np.abs(g) < 1e-14 * np.abs(g).max()] = 0.0
    g = np.trim_zeros(g, "b")
    # g(x) = x * prod (x - xr)^2 ; remove the root at 0
    if abs(g[-1]) < 1e-12 * np.abs(g).max():
        g = g[:-1]
    xr = np.sort(np.real(np.roots(g)))
    xr = [(xr[2 * i] + xr[2 * i + 1]) / 2 for i in range(len(xr) // 2)]
    F = np.array([1.0, 0.0])
    for x in xr:
        F = _pmul(F, [1.0, 0.0, max(x, 0.0)])
    best = None
    for perm in (itertools.permutations(wz) if order is None else [order]):
        res = _extract(E, F, list(perm))
        if res is not None:
            best = res
            break
    return best


def _extract(E, F, zeros):
    num = np.polyadd(E, F)
    den = np.polysub(E, F)
    den = np.trim_zeros(den, "f")
    out = []
    for wz in zeros:
        s = 1j * wz
        y = _peval(num, s) / _peval(den, s)
        c = y.imag / wz
        if c <= 0:
            return None
        out.append(("C", c))
        # Y_rem = Y - s c = (num - s c den)/den ; Z_rem = den / num_rem
        num_r = np.polysub(num, _pmul([c, 0.0], den))
        num_r = np.trim_zeros(np.where(np.abs(num_r) < 1e-12 * np.abs(num_r).max(), 0, num_r), "f")
        # Z_rem = den/num_r has poles at +-j wz: num_r = (s^2+wz^2) q
        q, r = np.polydiv(num_r, [1.0, 0.0, wz ** 2])
        # residue: Z = K s/(s^2+wz^2) + rest  -> K = den(s)/(s q(s)) at s = j wz
        K = np.real(_peval(den, s) / (s * _peval(q, s)))
        if K <= 0:
            return None
        Ct = 1 / K
        Lt = 1 / (Ct * wz ** 2)
        out.append(("T", Lt, Ct))
        # Z_next = den/num_r - K s/(s^2+wz^2) = (den - K s q)/num_r ... over (s^2+wz^2) q
        zn = np.polysub(den, _pmul([K, 0.0], q))
        # zn has the factor (s^2+wz^2): divide it out
        zn2, r2 = np.polydiv(zn, [1.0, 0.0, wz ** 2])
        # Z_next = zn2 / q  -> Y_next = q / zn2
        num, den = q, np.trim_zeros(zn2, "f")
    # last: Y = (num)/(den) = s Cn + 1
    qq, rr = np.polydiv(num, den)
    if len(qq) < 2 or qq[0] <= 0:
        return None
    out.append(("C", float(qq[0])))
    out = [tuple([e[0]] + [float(x) for x in e[1:]]) for e in out]
    return out


def proto_response(proto, w):
    """|S21| dB of a normalised pi prototype (for verification)."""
    lad = lp_ladder(proto, 1 / (2 * math.pi), 1.0)
    return s21_s11(lad, np.asarray(w) / (2 * math.pi), z0=1.0, ql=1e12, qc=1e12)[0]


def cheby_proto(n, ripple_db):
    g = cheby_g(n, ripple_db)
    return [("C", gi) if i % 2 == 0 else ("L", gi) for i, gi in enumerate(g)]


# ---------------------------------------------------------------------------
# 2. Transforms
# ---------------------------------------------------------------------------


def lp_ladder(proto, fc, z0=50.0):
    """Pi low-pass: shunt C, series L or series tank."""
    w = 2 * math.pi * fc
    out = []
    for e in proto:
        if e[0] == "C":
            out.append(("pC", e[1] / (w * z0)))
        elif e[0] == "L":
            out.append(("sL", e[1] * z0 / w))
        else:
            out.append(("sLC", e[1] * z0 / w, e[2] / (w * z0)))
    return out


def hp_ladder(proto, fc, z0=50.0):
    """High-pass from the dual (T) of the pi prototype: series C, shunt L or
    shunt series-LC (one inductor per transmission zero)."""
    w = 2 * math.pi * fc
    out = []
    for e in proto:
        if e[0] == "C":           # dual: series L of value c -> HP: series C
            out.append(("sC", 1 / (w * e[1] * z0)))
        elif e[0] == "L":         # dual: shunt C of value l -> HP: shunt L
            out.append(("pL", z0 / (w * e[1])))
        else:                     # dual: shunt series (L'=Ct, C'=Lt) -> HP
            Lt, Ct = e[1], e[2]
            out.append(("pLC", z0 / (w * Lt), 1 / (w * Ct * z0)))
    return out


def bp_ladder(proto, f1, f2, z0=50.0):
    """LP to BP transform of an all-pole pi prototype."""
    w0 = 2 * math.pi * math.sqrt(f1 * f2)
    bw = 2 * math.pi * (f2 - f1)
    out = []
    for e in proto:
        if e[0] == "C":
            C = e[1] / (bw * z0)
            out.append(("pLpC", 1 / (w0 ** 2 * C), C))
        elif e[0] == "L":
            L = e[1] * z0 / bw
            out.append(("sLsC", L, 1 / (w0 ** 2 * L)))
        else:
            raise ValueError("BP transform of elliptic prototypes is not used")
    return out


def dishal_topc(g, f1, f2, Lr, z0=50.0):
    """Dishal coupled-resonator band-pass: shunt parallel resonators (Lr),
    top-C coupling, series-C coupling to the terminations.
    g: Chebyshev g1..gn. Returns the ladder or None (end coupling not
    possible: the resonator impedance is too low)."""
    n = len(g)
    f0 = math.sqrt(f1 * f2)
    fbw = (f2 - f1) / f0
    w0 = 2 * math.pi * f0
    Cr = 1 / (w0 ** 2 * Lr)
    qe = g[0] / fbw
    k = [fbw / math.sqrt(g[i] * g[i + 1]) for i in range(n - 1)]
    cc = [ki * Cr for ki in k]
    rp = qe * w0 * Lr
    if rp <= z0:
        return None
    qs = math.sqrt(rp / z0 - 1)
    ce = 1 / (w0 * z0 * qs)
    cep = ce * qs ** 2 / (1 + qs ** 2)
    lad = [("sC", ce)]
    for i in range(n):
        c = Cr - (cc[i - 1] if i > 0 else 0) - (cc[i] if i < n - 1 else 0)
        if i == 0 or i == n - 1:
            c -= cep
        if c <= 0:
            return None
        lad.append(("pLpC", Lr, c))
        if i < n - 1:
            lad.append(("sC", cc[i]))
    lad.append(("sC", ce))
    return lad


# ---------------------------------------------------------------------------
# 3. Mask evaluation and refinement
# ---------------------------------------------------------------------------


def grids(mask, npass=41, nstop=61):
    gp = [(np.linspace(a, b, npass), il, rl) for a, b, il, rl in mask["pass"]]
    gs = [(np.geomspace(a, b, nstop), att) for a, b, att in mask["stop"]]
    return gp, gs


def _sp(x):
    return np.logaddexp(0.0, x)


def residuals(lad, mask, env, margin, G=None, tau=0.4):
    """Soft-hinge residual vector (dB). margin = (m_il, m_rl, m_att)."""
    gp, gs = G or grids(mask)
    m_il, m_rl, m_att = margin
    out = []
    for f, il, rl in gp:
        s21, s11 = s21_s11(lad, f, **env)
        w = 1 / math.sqrt(len(f))
        out.append(w * tau * _sp((-s21 - il + m_il) / tau))
        out.append(w * tau * _sp((s11 + rl + m_rl) / tau))
    for f, att in gs:
        s21, _ = s21_s11(lad, f, **env)
        w = 1 / math.sqrt(len(f))
        out.append(w * tau * _sp((s21 + att + m_att) / tau))
    return np.concatenate(out)


def cost(lad, mask, env, margin, G=None):
    r = residuals(lad, mask, env, margin, G)
    return float(r @ r)


def bounds_for(lad, lmin, lmax, cmin=1e-12, cmax=47e-9):
    lo, hi = [], []
    for k in kinds(lad):
        if k == "L":
            lo.append(math.log(lmin)); hi.append(math.log(lmax))
        else:
            lo.append(math.log(cmin)); hi.append(math.log(cmax))
    return np.array(lo), np.array(hi)


def refine(lad0, mask, env, margin, lmin, lmax, fixed=None, reg=0.01, cmin=1e-12, nfev=600,
           cmax=47e-9):
    """Bounded least squares on log values. fixed: set of value indices that
    stay constant (for example realised inductors)."""
    v0 = np.array(values(lad0), dtype=float)
    lo, hi = bounds_for(lad0, lmin, lmax, cmin, cmax)
    x0 = np.clip(np.log(v0), lo + 1e-9, hi - 1e-9)
    free = [i for i in range(len(v0)) if not fixed or i not in fixed]
    G = grids(mask)

    def full(xf):
        x = x0.copy()
        x[free] = xf
        return x

    def fun(xf):
        lad = rebuild(lad0, np.exp(full(xf)))
        r = residuals(lad, mask, env, margin, G)
        return np.concatenate([r, reg * (xf - x0[free])])

    r = least_squares(fun, x0[free], bounds=(lo[free], hi[free]), method="trf",
                      diff_step=1e-4, max_nfev=nfev, xtol=1e-8, ftol=1e-10)
    lad = rebuild(lad0, np.exp(full(r.x)))
    return lad, cost(lad, mask, env, margin, G)


# ---------------------------------------------------------------------------
# 4. Realisation
# ---------------------------------------------------------------------------


def e_neighbours(v, series=E24, k=2, vmin=1e-12):
    d = math.floor(math.log10(v))
    allv = sorted(m * 10 ** dd for dd in (d - 1, d, d + 1) for m in series)
    allv = [a for a in allv if a >= vmin * 0.999]
    i = min(range(len(allv)), key=lambda j: abs(math.log(allv[j] / v)))
    return allv[max(0, i - k): i + k + 1]


def nearest(v, avail, k=2):
    s = sorted(avail, key=lambda a: abs(math.log(a / v)))
    return s[:k]


def list_neighbours(v, allowed, k=2):
    """k values on each side of v in the sorted list allowed (F)."""
    i = min(range(len(allowed)), key=lambda j: abs(math.log(allowed[j] / v)))
    return allowed[max(0, i - k): i + k + 1]


def realise(lad, mask, env, margin, avail_l, lmin, lmax, n_lcand=2, cmin=1e-12, callowed=None,
            cmax=47e-9):
    """Inductors from avail_l (list of H), capacitors from E24 or from the
    sorted list callowed (F), for example the values in JLC stock."""
    if callowed:
        nb = lambda v, k=2: list_neighbours(v, callowed, k)
    else:
        nb = lambda v, k=2: e_neighbours(v, vmin=cmin, k=k)
    ks = kinds(lad)
    v = values(lad)
    li = [i for i, k in enumerate(ks) if k == "L"]
    ci = [i for i, k in enumerate(ks) if k == "C"]
    G = grids(mask)
    cands = [nearest(v[i], avail_l, n_lcand) for i in li]
    trials = []
    for combo in itertools.product(*cands):
        vv = list(v)
        for i, L in zip(li, combo):
            vv[i] = L
        lad2, c = refine(rebuild(lad, vv), mask, env, margin, lmin, lmax,
                         fixed=set(li), reg=0.002, cmin=cmin, nfev=150, cmax=cmax)
        trials.append((c, lad2))
    trials.sort(key=lambda t: t[0])
    best = None
    for c0, lad2 in trials[:3]:
        vv = values(lad2)
        for i in ci:
            vv[i] = nb(vv[i], 0)[0]
        cur = cost(rebuild(lad, vv), mask, env, margin, G)
        for _ in range(8):
            improved = False
            for i in ci:
                for nv in nb(vv[i]):
                    t = list(vv); t[i] = nv
                    ct = cost(rebuild(lad, t), mask, env, margin, G)
                    if ct < cur - 1e-12:
                        vv, cur, improved = t, ct, True
            if not improved:
                # pair moves: one step each on two capacitors
                for i, j in itertools.combinations(ci, 2):
                    for di in (-1, 1):
                        for dj in (-1, 1):
                            ni = _step(vv[i], di, nb); nj = _step(vv[j], dj, nb)
                            if ni is None or nj is None:
                                continue
                            t = list(vv); t[i] = ni; t[j] = nj
                            ct = cost(rebuild(lad, t), mask, env, margin, G)
                            if ct < cur - 1e-12:
                                vv, cur, improved = t, ct, True
            if not improved:
                break
        if best is None or cur < best[0]:
            best = (cur, rebuild(lad, vv))
    return best[1], best[0]


def _step(v, d, nbf):
    nb = nbf(v, 1)
    i = min(range(len(nb)), key=lambda j: abs(math.log(nb[j] / v)))
    j = i + d
    if j < 0 or j >= len(nb):
        return None
    return nb[j]


# ---------------------------------------------------------------------------
# 5. Monte Carlo and report
# ---------------------------------------------------------------------------


def c_tol(C, tol_c=0.01, abs_small=0.1e-12):
    """Capacitor tolerance (fraction): tol_c, or +-abs_small below 10 pF."""
    return abs_small / C if C < 10e-12 else tol_c


def mc_runs(lad, ltol, n=500, seed=7, tol_c=0.01, rspread=(0.8, 1.25), ctol=None):
    """List of (ladder, rscale) samples. Sample 0 is the nominal design.
    ltol: function L -> tolerance fraction. ctol: optional function C ->
    tolerance fraction (default: c_tol)."""
    rng = np.random.default_rng(seed)
    ks = kinds(lad)
    v0 = values(lad)
    nl = ks.count("L")
    out = [(lad, None)]
    for _ in range(n):
        v = []
        for x, k in zip(v0, ks):
            t = ltol(x) if k == "L" else (ctol(x) if ctol else c_tol(x, tol_c))
            v.append(x * (1 + rng.uniform(-t, t)))
        rs = list(rng.uniform(rspread[0], rspread[1], nl))
        out.append((rebuild(lad, v), rs))
    return out


def report(lad, mask, env, ltol, n=500, seed=7, tol_c=0.01, ctol=None):
    runs = mc_runs(lad, ltol, n, seed, tol_c, ctol=ctol)
    gp, gs = grids(mask, 61, 81)
    out = {"pass": [], "stop": []}
    for (f, il, rl), seg in zip(gp, mask["pass"]):
        ils, rls = [], []
        for l2, rs in runs:
            s21, s11 = s21_s11(l2, f, rs=rs, **env)
            ils.append(float(-s21.min())); rls.append(float(-s11.max()))
        out["pass"].append({"band_MHz": [seg[0] / 1e6, seg[1] / 1e6],
                            "IL_nom_dB": round(ils[0], 2), "IL_mc_dB": round(max(ils), 2),
                            "RL_nom_dB": round(rls[0], 1), "RL_mc_dB": round(min(rls), 1),
                            "spec_IL_max_dB": il, "spec_RL_min_dB": rl})
    for (f, att), seg in zip(gs, mask["stop"]):
        atts = []
        for l2, rs in runs:
            s21, _ = s21_s11(l2, f, rs=rs, **env)
            atts.append(float(-s21.max()))
        out["stop"].append({"band_MHz": [seg[0] / 1e6, seg[1] / 1e6],
                            "att_nom_dB": round(atts[0], 1), "att_mc_dB": round(min(atts), 1),
                            "spec_att_min_dB": att})
    return out


def passes(rep, which="mc"):
    s = "_mc_dB" if which == "mc" else "_nom_dB"
    ok = all(p["IL" + s] <= p["spec_IL_max_dB"] and p["RL" + s] >= p["spec_RL_min_dB"]
             for p in rep["pass"])
    return ok and all(x["att" + s] >= x["spec_att_min_dB"] for x in rep["stop"])


def fmt(lad):
    def u(v, kind):
        if kind == "L":
            return f"{v * 1e9:.0f}n" if v < 1e-6 else f"{v * 1e6:.2f}u"
        return f"{v * 1e12:.3g}p"
    parts = []
    for arm in lad:
        ks = list({"sL": "L", "pL": "L", "sC": "C", "pC": "C"}.get(arm[0], "LC"))
        parts.append(arm[0] + ":" + "/".join(u(v, k) for v, k in zip(arm[1:], ks)))
    return " ".join(parts)


if __name__ == "__main__":
    # Self-test: prototypes against scipy responses
    w = np.geomspace(0.05, 6, 400)
    for n, rp, rs in ((3, 0.1, 30), (5, 0.1, 50), (7, 0.05, 60), (9, 0.05, 70)):
        pr = ellip_proto(n, rp, rs)
        b, a = signal.ellip(n, rp, rs, 1, analog=True)
        ref = 20 * np.log10(np.abs(signal.freqs(b, a, w)[1]))
        got = proto_response(pr, w)
        print(f"elliptic n={n}: max error {np.max(np.abs(got - ref)):.2e} dB  "
              + " ".join(f"{e[0]}{tuple(round(x, 4) for x in e[1:])}" for e in pr))
    for n in (3, 5, 7):
        g = cheby_g(n, 0.1)
        b, a = signal.cheby1(n, 0.1, 1, analog=True)
        ref = 20 * np.log10(np.abs(signal.freqs(b, a, w)[1]))
        got = proto_response(cheby_proto(n, 0.1), w)
        print(f"chebyshev n={n}: g {[round(x, 4) for x in g]}  max error "
              f"{np.max(np.abs(got - ref)):.2e} dB")
