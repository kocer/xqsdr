#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Port co-simulation of the GHz LC filters: openEMS layout N-port
(wb_lc_ems.py) + part models of calc/wb_filters.py.

Usage: python3 wb_lc_cosim.py lc_1580 [lc_1690]  -> wb_<name>_cosim.json/.png

Steps:
 1. S-matrix of the layout from the columns col_<k>.npz: S = B A^-1 with
    the incident (A) and outgoing (B) waves of all ports in all runs.
 2. Part k terminates its port with Z_k (Murata LQW18AN_80 model, GJM1555
    C0G: ESR 0.15 ohm + ESL 0.35 nH, the wb_filters.py models):
      Gamma_k = (Z_k - 50) / (Z_k + 50)
      S_red = S_ee + S_ei G (I - S_ii G)^-1 S_ie
 3. References: (a) parts only, no layout (wb_filters.sparams with pad 0,
    via 0); (b) the design assumption of wb_filters.py (0.06 pF pad per
    node, 0.2 nH per shunt via).
 4. Equivalent parasitics: pad C per node and via L per shunt branch of
    the wb_filters.py model fitted to the EM result (least squares on dB,
    0.3-3.5 GHz).
 5. Retune: all part values re-optimised on the EM network (least squares
    on the mask of wb_filters.py, then snapped to stocked values and
    polished one stocked step at a time).
"""
import json, math, os, sys, glob
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import wb_filters as W
from wb_lc_layout import build_variant, load, base_name
from wb_lc_ems import WORK

Z0 = 50.0


F_EM_MIN = 0.3e9      # below: excitation weak (f0 3 GHz, fc 2 GHz), circuit model used


def passivity(S):
    """Largest singular value of S over frequency (<= 1 for a passive
    network; the FR-4 loss makes it < 1)."""
    return float(max(np.linalg.svd(S[m], compute_uv=False)[0] for m in range(len(S))))


def smatrix(name, n):
    cols = {}
    for p in glob.glob(os.path.join(WORK, name, "col_*.npz")):
        d = np.load(p)
        cols[int(d["k"])] = d
    if len(cols) < n:
        raise SystemExit(f"{name}: {len(cols)} of {n} columns")
    f = cols[0]["f"]
    A = np.zeros((len(f), n, n), complex)
    B = np.zeros((len(f), n, n), complex)
    for k, d in cols.items():
        A[:, :, k] = d["uf_inc"].T
        B[:, :, k] = d["uf_ref"].T
    # S = B A^-1 (all incident waves of every run, not only the excited
    # port): the non-excited internal ports show incident waves up to the
    # size of the excited one (flat sheet ports next to each other), so the
    # simple S[j, k] = b_j / a_k is wrong (column power up to 1.9,
    # non-reciprocal). With B A^-1: max singular value 1.00-1.05,
    # |S - S^T| < 0.01 above 1 GHz (lc_1690).
    St = np.linalg.solve(np.transpose(A, (0, 2, 1)), np.transpose(B, (0, 2, 1)))
    return f, np.transpose(St, (0, 2, 1))


def part_z(p, f, vals=None, i=None):
    w = 2 * math.pi * f
    v = p["value"] if vals is None else vals[i]
    if p["kind"] == "L":
        return W.IND["LQW18AN80"].z(v, w)
    return W.CAP_ESR + 1j * w * W.CAP_ESL + 1 / (1j * w * v)


def reduce(f, S, ports, vals=None):
    """Two-port S (S21, S11) with the parts on the internal ports."""
    n = S.shape[1]
    G = np.zeros((len(f), n - 2), complex)
    for i, p in enumerate(ports):
        z = part_z(p, f, vals, i)
        G[:, i] = (z - Z0) / (z + Z0)
    out = np.zeros((len(f), 2, 2), complex)
    for m in range(len(f)):
        See, Sei, Sie, Sii = S[m, :2, :2], S[m, :2, 2:], S[m, 2:, :2], S[m, 2:, 2:]
        Gd = np.diag(G[m])
        X = np.linalg.solve(np.eye(n - 2) - Sii @ Gd, Sie)
        out[m] = See + Sei @ Gd @ X
    return out[:, 1, 0], out[:, 0, 0]


def metrics(f, s21, s11, mask):
    a, r = W.db(s21), W.db(s11)
    lo, hi = mask["pass"]
    pb = (f >= lo) & (f <= hi)
    ref = a[pb].max()
    m = {"IL": round(float(-a[pb].min()), 2), "RL": round(float(-r[pb].max()), 2),
         "ripple": round(float(a[pb].max() - a[pb].min()), 2), "stop": []}
    for x0, x1, att in mask["stop"]:
        sb = (f >= x0) & (f <= x1)
        m["stop"].append({"MHz": [x0 / 1e6, x1 / 1e6], "goal": att,
                          "att": round(float(ref - a[sb].max()), 1) if sb.any() else None})
    return m


def lad_from_vals(lad, ports, vals):
    """Ladder with the values of the ports (order of the layout ports)."""
    v = {}
    for p, x in zip(ports, vals):
        v.setdefault(p["arm"], []).append(x)
    out = []
    for i, a in enumerate(lad):
        if i in v:
            vv = v[i]
            out.append((a[0],) + tuple(vv))
        else:
            out.append(a)
    return out


def ref_response(lad, f, pad, via):
    # wb_filters.abcd divides by the pad capacitance: 1e-20 F stands for "none"
    env = W.Env(W.IND["LQW18AN80"], pad=max(pad, 1e-20), via=via)
    return W.sparams(lad, f, env)


def fit_parasitics(lad, f, s21_em):
    from scipy.optimize import least_squares
    band = (f > 0.3e9) & (f < 3.5e9)
    t = np.maximum(W.db(s21_em[band]), -80)

    def res(x):
        s21, _ = ref_response(lad, f[band], x[0] * 1e-12, x[1] * 1e-9)
        return np.maximum(W.db(s21), -80) - t
    r = least_squares(res, [0.06, 0.2], bounds=([1e-6, 0.0], [1.0, 2.0]))
    return {"pad_pF": round(float(r.x[0]), 3), "via_nH": round(float(r.x[1]), 3),
            "rms_dB": round(float(np.sqrt(np.mean(r.fun ** 2))), 2)}


def stocked(kind):
    if kind == "C":
        return sorted(W.CVALS + W.CVALS_EXTRA)
    return sorted(W.IND["LQW18AN80"].values)


def cost(f, S, ports, vals, mask, target):
    """Mask cost (wb_filters.py cost terms) + distance to the design response."""
    s21, s11 = reduce(f, S, ports, vals)
    a, r = W.db(s21), W.db(s11)
    lo, hi = mask["pass"]
    pb = (f >= lo) & (f <= hi)
    ref = a[pb].max()
    c = 3.0 * max(-a[pb].min(), 0) + 0.5 * np.mean(np.maximum(r[pb] + mask["rl"], 0) ** 2)
    c += 0.3 * (a[pb].max() - a[pb].min())
    for x0, x1, att in mask["stop"]:
        sb = (f >= x0) & (f <= x1)
        if sb.any():
            c += 0.05 * np.mean(np.maximum(a[sb] - ref + att, 0) ** 2)
    # stay close to the designed response in the pass band and the image band
    t21 = target
    near = (f >= mask["stop"][0][0]) & (f <= hi * 1.15)
    c += 0.02 * np.mean((np.maximum(a[near], -90) - np.maximum(t21[near], -90)) ** 2)
    return float(c)


LOW_FLOOR_DB = 50.0   # extra stop band for the retune: 0.3 GHz to the image band


def with_floor(mask):
    """Mask plus a floor below the image band (the retune must not open a
    spurious pass band there, e.g. at 0.84 GHz)."""
    m = dict(mask)
    lo_img = min(a for a, b, att in mask["stop"] if a > F_EM_MIN)
    m["stop"] = list(mask["stop"]) + [(F_EM_MIN, lo_img, LOW_FLOOR_DB)]
    return m


LAD = {}


def residuals(f, S, ports, vals, mask):
    """Mask residuals (the terms of wb_filters.residuals) for the EM network.
    Stop bands below F_EM_MIN: circuit model of the same values."""
    s21, s11 = reduce(f, S, ports, vals)
    a, r = W.db(s21), W.db(s11)
    lo, hi = mask["pass"]
    pb = (f >= lo) & (f <= hi)
    ref = a[pb].max()
    res = [-a[pb], 0.7 * np.maximum(r[pb] + mask["rl"], 0)]
    for x0, x1, att in mask["stop"]:
        if x1 <= F_EM_MIN and "lad" in LAD:
            fl = np.linspace(x0, x1, 9)
            sl, _ = ref_response(lad_from_vals(LAD["lad"], ports, vals), fl, W.PAD_C, W.VIA_L)
            res.append(0.3 * np.maximum(W.db(sl) - ref + att, 0))
            continue
        sb = (f >= x0) & (f <= x1)
        if sb.any():
            res.append(0.3 * np.maximum(a[sb] - ref + att, 0))
    return np.concatenate(res)


def retune(f, S, ports, mask, target=None, polish=3):
    """1. continuous least squares on log(values), C x0.5..x2, L x0.6..x1.6
    (L within the mask range 4.3-39 nH); 2. snap to the stocked values;
    3. coordinate polish, one stocked step at a time."""
    from scipy.optimize import least_squares
    v0 = np.array([p["value"] for p in ports])
    isL = np.array([p["kind"] == "L" for p in ports])
    lo = np.where(isL, np.maximum(v0 * 0.6, mask["lmin"]), np.maximum(v0 * 0.5, 0.1e-12))
    hi = np.where(isL, np.minimum(v0 * 1.6, mask["lmax"]), np.minimum(v0 * 2.0, 47e-12))
    sel = np.zeros(len(f), bool)
    for x0, x1, _ in [(*mask["pass"], 0)] + [s for s in mask["stop"] if s[1] > F_EM_MIN]:
        idx = np.where((f >= x0 * 0.97) & (f <= x1 * 1.03))[0]
        sel[idx[:: max(1, len(idx) // 25)]] = True
    fs, Ss = f[sel], S[sel]
    x0 = np.clip(np.log(v0), np.log(lo) + 1e-9, np.log(hi) - 1e-9)
    r = least_squares(lambda x: residuals(fs, Ss, ports, list(np.exp(x)), mask), x0,
                      bounds=(np.log(lo), np.log(hi)), max_nfev=60 * len(v0), x_scale=0.3)
    lists = [stocked(p["kind"]) for p in ports]
    vals = [min(L, key=lambda x: abs(math.log(x / v))) for L, v in zip(lists, np.exp(r.x))]
    c2 = lambda v: float(np.sum(residuals(fs, Ss, ports, v, mask) ** 2))
    cur = c2(vals)
    for _ in range(polish):
        imp = False
        for i in range(len(vals)):
            L = lists[i]
            j = L.index(vals[i])
            for jj in (j - 1, j + 1):
                if 0 <= jj < len(L) and lo[i] * 0.95 <= L[jj] <= hi[i] * 1.05:
                    t = list(vals); t[i] = L[jj]
                    c = c2(t)
                    if c < cur - 1e-9:
                        vals, cur, imp = t, c, True
        if not imp:
            break
    return vals, cur


def main(name):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    lad = load(name)
    lay = build_variant(name)
    ports = lay.ports
    f, S = smatrix(name, len(ports) + 2)
    recip = float(np.max(np.abs(S - np.transpose(S, (0, 2, 1)))))
    mask = with_floor(W.LC_DESIGNS[base_name(name)]["mask"])
    s21_em, s11_em = reduce(f, S, ports)
    s21_id, s11_id = ref_response(lad, f, 0.0, 0.0)
    s21_ds, s11_ds = ref_response(lad, f, W.PAD_C, W.VIA_L)
    fit = fit_parasitics(lad, f, s21_em)
    lowf = f < F_EM_MIN

    def low_fill(s21, s11, ladder):
        """Below F_EM_MIN: circuit model of wb_filters.py (0.06 pF / 0.2 nH;
        at 100-200 MHz parts-only and this model differ by < 0.5 dB)."""
        a, b = ref_response(ladder, f[lowf], W.PAD_C, W.VIA_L)
        s21, s11 = s21.copy(), s11.copy()
        s21[lowf], s11[lowf] = a, b
        return s21, s11
    s21_em, s11_em = low_fill(s21_em, s11_em, lad)
    pas = passivity(S[~lowf])
    res = {"name": name, "ports": len(ports) + 2, "reciprocity_max_abs": round(recip, 4),
           "passivity_max_sv": round(pas, 4),
           "metrics": {"parts only": metrics(f, s21_id, s11_id, mask),
                       "design (0.06 pF, 0.2 nH)": metrics(f, s21_ds, s11_ds, mask),
                       "openEMS layout": metrics(f, s21_em, s11_em, mask)},
           "fit": fit}
    print(name, json.dumps(res, indent=1), flush=True)
    hi = ~lowf
    LAD["lad"] = lad
    vals, c = retune(f[hi], S[hi], ports, mask, W.db(s21_ds[hi]))
    s21_rt, s11_rt = reduce(f, S, ports, vals)
    s21_rt, s11_rt = low_fill(s21_rt, s11_rt, lad_from_vals(lad, ports, vals))
    res["metrics"]["openEMS layout, retuned"] = metrics(f, s21_rt, s11_rt, mask)
    res["retune"] = [{"arm": p["arm"], "kind": p["kind"],
                      "old": round(p["value"] * (1e12 if p["kind"] == "C" else 1e9), 2),
                      "new": round(v * (1e12 if p["kind"] == "C" else 1e9), 2)}
                     for p, v in zip(ports, vals) if abs(v / p["value"] - 1) > 1e-6]
    res["retuned_ladder"] = [list(a) for a in lad_from_vals(lad, ports, vals)]
    print(json.dumps(res["metrics"]["openEMS layout, retuned"]), res["retune"], flush=True)
    # second retune with the image goal raised by 6 dB: trades pass-band
    # match for image rejection (closer to the balance of the design)
    m2 = dict(mask)
    img_lo = min(a for a, b, att in mask["stop"] if a > F_EM_MIN and att > LOW_FLOOR_DB)
    m2["stop"] = [(a, b, att + 6 if a == img_lo else att) for a, b, att in mask["stop"]]
    vals2, _ = retune(f[hi], S[hi], ports, m2)
    s21_r2, s11_r2 = reduce(f, S, ports, vals2)
    s21_r2, s11_r2 = low_fill(s21_r2, s11_r2, lad_from_vals(lad, ports, vals2))
    res["metrics"]["openEMS layout, retuned (image +6 dB)"] = metrics(f, s21_r2, s11_r2, mask)
    res["retune_image"] = [{"arm": p["arm"], "kind": p["kind"],
                            "old": round(p["value"] * (1e12 if p["kind"] == "C" else 1e9), 2),
                            "new": round(v * (1e12 if p["kind"] == "C" else 1e9), 2)}
                           for p, v in zip(ports, vals2) if abs(v / p["value"] - 1) > 1e-6]
    res["retuned_image_ladder"] = [list(a) for a in lad_from_vals(lad, ports, vals2)]
    print(json.dumps(res["metrics"]["openEMS layout, retuned (image +6 dB)"]), flush=True)
    json.dump(res, open(os.path.join(HERE, f"wb_{name}_cosim.json"), "w"), indent=1)

    fig, ax = plt.subplots(2, 1, figsize=(10, 7.5))
    for s21, s11, lab, st in ((s21_id, s11_id, "parts only (no layout)", ":"),
                              (s21_ds, s11_ds, "design model (0.06 pF / 0.2 nH)", "--"),
                              (s21_em, s11_em, "openEMS layout + parts", "-"),
                              (s21_rt, s11_rt, "openEMS layout, retuned values", "-"),
                              (s21_r2, s11_r2, "openEMS layout, retuned (image +6 dB)", "-.")):
        ax[0].plot(f / 1e9, W.db(s21), st, lw=1.2, label=lab)
        ax[1].plot(f / 1e9, W.db(s11), st, lw=1.2, label=lab)
    for x0, x1, att in mask["stop"]:
        ax[0].hlines(-att, x0 / 1e9, x1 / 1e9, colors="k", lw=2)
    for a in ax:
        a.axvspan(mask["pass"][0] / 1e9, mask["pass"][1] / 1e9, color="0.9")
        a.grid(alpha=.3)
    ax[0].set_ylim(-100, 2); ax[0].set_ylabel("S21 (dB)"); ax[0].legend(fontsize=8)
    ax[0].set_title(f"{name}: openEMS port co-simulation (black: stop goals)")
    sub = (f > mask["pass"][0] * 0.85) & (f < mask["pass"][1] * 1.15)
    ax[1].set_xlim(mask["pass"][0] * 0.85 / 1e9, mask["pass"][1] * 1.15 / 1e9)
    ax[1].set_ylim(-40, 0); ax[1].set_ylabel("S11 (dB), pass band zoom"); ax[1].set_xlabel("GHz")
    fig.tight_layout(); fig.savefig(os.path.join(HERE, f"wb_{name}_cosim.png"), dpi=110)


if __name__ == "__main__":
    for nm in sys.argv[1:]:
        main(nm)
