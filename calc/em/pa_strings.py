#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""PA low-pass filters: self and mutual inductance of the air-core strings
(1812SMS, 2929SQ) and the effect on the filter response.

Usage: python3 pa_strings.py            -> pa_strings.json, pa_*.png (this folder)
       python3 pa_strings.py --filters  same, pair study taken from pa_strings.json
       python3 pa_strings.py --refit    -> pa_refit_max.json (stronger capacitor refit)

Inputs: calc/pa_lpf_real.json (ladders and strings), coils.py (geometry,
Neumann integral, PEC image plane).

Placement model (KiCad footprints of the project):
  - 1812SMS (xqsdr:L_Coilcraft_1812SMS): pads at x = +-2.16 mm, 1.48 mm
    wide, so "pads end to end" (outer pad edges touching) is a part pitch of
    5.80 mm. The coil axis is along x (pad to pad).
  - 2929SQ: pads at x = +-D/2, 2.29 mm wide: pitch = D1/2 + D2/2 + 2.29 mm.
  - Board: top copper at z = 0. GND plane cases: none (cut-out under the
    filter), L2 at 0.2 mm (4-layer 0.8 mm PA board, prepreg), and the
    bottom layer at 0.8 mm.
Filter response: nodal analysis (MNA) of the ladder with the full arm
inductance matrix (coupling inside a string and between arms) and the
part models of calc/ladder.py (AIR loss/SRF model, C0G with 1 nH ESL),
source R_PA = 4.5 ohm, load 50 ohm. Without coupling it reproduces
ladder.s21_s11 (checked in main()).
"""
import json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import coils as C
from ladder import s21_s11
from parts import FAMILIES, Cap

LM = FAMILIES["AIR"]
CM = Cap(qc=1000.0, esl=1.0e-9)
R_PA, R_L = 4.5, 50.0
SMS_PITCH = 2 * (C.SMS_PAD_X + 0.74e-3)          # 5.80 mm, pads end to end
PLANES = {"none": None, "L2 0.2 mm": -0.2e-3, "bottom 0.8 mm": -0.8e-3}
GEO_FILE = os.path.join(HERE, "coil_geometry.json")


# ------------------------------------------------------------ part geometry
def geometry():
    """Calibrated geometry of every part value (cached)."""
    if os.path.exists(GEO_FILE):
        g = json.load(open(GEO_FILE))
        return {int(k): v for k, v in g.items()}
    g = {}
    for L in (22, 47, 56, 68, 100, 120):
        b = C.calibrate_sms(L)
        g[L] = {"family": "1812SMS", "n": b["n"], "d_mm": b["d"] * 1e3, "dm_mm": b["dm"] * 1e3,
                "od_mm": b["od"] * 1e3, "pitch_mm": b["pitch"] * 1e3}
    for L in (330, 360, 500):
        b = C.calibrate_sq(L)
        g[L] = {"family": "2929SQ", "n": b["n"], "d_mm": b["d"] * 1e3, "w_mm": b["w"] * 1e3,
                "h_mm": b["h"] * 1e3, "span_mm": C.SQ[L][1] * 1e3, "pitch_mm": b["pitch"] * 1e3}
    json.dump({str(k): v for k, v in g.items()}, open(GEO_FILE, "w"), indent=1)
    return g


def part(L, x=0.0, y=0.0, rot=False, reverse=False, G=None):
    """Conductor of one part centred at (x, y); rot: axis along y;
    reverse: current from pad 2 to pad 1 (part used in a meander)."""
    g = G[L]
    if g["family"] == "1812SMS":
        c = C.sms_coil(g["n"], g["d_mm"] * 1e-3, dm=g["dm_mm"] * 1e-3, x0=x, y0=y)
    else:
        c = C.sq_coil(g["n"], g["d_mm"] * 1e-3, g["span_mm"] * 1e-3, w=g["w_mm"] * 1e-3,
                      h=g["h_mm"] * 1e-3, x0=x, y0=y)
    if rot:
        c = c.rotated_z90(x, y)
    if reverse:
        c = C.Conductor(c.p[::-1], c.a, c.name)
    return c


def half_len(L, G):
    """Distance from the part centre to the outer pad edge along the axis."""
    if G[L]["family"] == "1812SMS":
        return C.SMS_PAD_X + 0.74e-3
    return C.SQ[L][1] / 2 + 1.145e-3


def body_half_width(L, G):
    g = G[L]
    return (g["od_mm"] if g["family"] == "1812SMS" else 7.49) * 0.5e-3


# ------------------------------------------------------------ pair coupling
def k_pair(c1, c2, zp):
    Lm = C.l_matrix([c1, c2], zp)
    return Lm[0, 1] / math.sqrt(Lm[0, 0] * Lm[1, 1]), Lm


def pair_studies(G):
    out = {"inline": {}, "side": {}, "side_rot90": {}, "inline_rot90": {}}
    for L in (22, 56, 100, 500):
        for pn, zp in PLANES.items():
            # in line: pitch from pads touching to +10 mm
            p0 = 2 * half_len(L, G)
            rows = []
            for extra in (0.0, 1.0, 2.0, 4.0, 6.0, 10.0):
                p = p0 + extra * 1e-3
                k, Lm = k_pair(part(L, G=G), part(L, x=p, G=G), zp)
                rows.append({"pitch_mm": round(p * 1e3, 2), "k": round(k, 4),
                             "L_self_nH": round(Lm[0, 0] * 1e9, 2)})
            out["inline"][f"{L} nH / {pn}"] = rows
            # side by side, parallel axes, same current direction; gap = body edge to edge
            rows, rows90, rowsil90 = [], [], []
            for gap in (3.0, 4.0, 5.0, 7.0, 10.0):
                dy = 2 * body_half_width(L, G) + gap * 1e-3
                k, _ = k_pair(part(L, G=G), part(L, y=dy, G=G), zp)
                rows.append({"gap_mm": gap, "centre_mm": round(dy * 1e3, 2), "k": round(k, 4)})
                # neighbour rotated by 90 degrees, beside the first one
                dy90 = body_half_width(L, G) + half_len(L, G) + gap * 1e-3
                k90, _ = k_pair(part(L, G=G), part(L, y=dy90, rot=True, G=G), zp)
                rows90.append({"gap_mm": gap, "centre_mm": round(dy90 * 1e3, 2),
                               "k": round(k90, 4)})
                # neighbour rotated by 90 degrees, on the axis of the first one
                dx90 = half_len(L, G) + body_half_width(L, G) + gap * 1e-3
                ki, _ = k_pair(part(L, G=G), part(L, x=dx90, rot=True, G=G), zp)
                rowsil90.append({"gap_mm": gap, "centre_mm": round(dx90 * 1e3, 2),
                                 "k": round(ki, 4)})
            out["side"][f"{L} nH / {pn}"] = rows
            out["side_rot90"][f"{L} nH / {pn}"] = rows90
            out["inline_rot90"][f"{L} nH / {pn}"] = rowsil90
            print(L, pn, out["inline"][f"{L} nH / {pn}"][0], rows[0], rows90[0], rowsil90[0],
                  flush=True)
    return out


# ------------------------------------------------------------ strings
def string_conductors(parts_nH, G, x0=0.0, y0=0.0, axis="x", reverse=False, links=True):
    """Parts of one string end to end (pads touching) on one axis, with the
    pad copper links between the parts."""
    cs, x = [], x0
    seq = list(parts_nH)
    for i, L in enumerate(seq):
        if i:
            x += half_len(seq[i - 1], G) + half_len(L, G)
        cs.append((L, x))
    out = []
    for L, xx in cs:
        if axis == "x":
            out.append(part(L, x=xx, y=y0, G=G, reverse=reverse))
        else:
            out.append(part(L, x=x0, y=y0 + (xx - x0), rot=True, G=G, reverse=reverse))
    if reverse:
        out = out[::-1]              # current runs from the last part to the first
    if links:
        full = [out[0]]
        for i in range(1, len(out)):
            w = 1.48e-3 if G[seq[i]]["family"] == "1812SMS" else 2.29e-3
            full += [C.link(out[i - 1], out[i], w), out[i]]
        out = full
    length = (cs[-1][1] - cs[0][1]) + half_len(seq[0], G) + half_len(seq[-1], G)
    return out, length


def arm_matrix(arms, zp):
    """Arm inductance matrix: arms = list of lists of conductors."""
    flat = [c for a in arms for c in a]
    idx = [i for i, a in enumerate(arms) for _ in a]
    Lf = C.l_matrix(flat, zp)
    n = len(arms)
    La = np.zeros((n, n))
    for i in range(len(flat)):
        for j in range(len(flat)):
            La[idx[i], idx[j]] += Lf[i, j]
    return La


# ------------------------------------------------------------ layouts
def layout(strings, kind, G, gap=4e-3, node=3e-3):
    """Arms (lists of conductors) of one filter for a layout kind:
       inline : all arms on one axis, `node` mm between the pad ends of
                neighbour arms (shunt capacitor node),
       meander: arms parallel, stacked in y with `gap` between the bodies,
                current direction alternates,
       rot90  : arms on one line, every second arm turned by 90 degrees,
                `gap` between the bodies."""
    arms, x, y = [], 0.0, 0.0
    for i, s in enumerate(strings):
        if kind == "inline":
            cs, ln = string_conductors(s, G, x0=x + half_len(s[0], G))
            x += ln + node
        elif kind == "meander":
            cs, ln = string_conductors(s, G, x0=half_len(s[0], G), y0=y, reverse=bool(i % 2))
            y += 2 * max(body_half_width(L, G) for L in s) + gap
        elif kind == "rot90":
            if i % 2 == 0:
                cs, ln = string_conductors(s, G, x0=x + half_len(s[0], G))
                x += ln + gap
            else:
                w = max(body_half_width(L, G) for L in s)
                cs, ln = string_conductors(s, G, x0=x + w, y0=half_len(s[0], G) - ln_half(s, G),
                                           axis="y")
                x += 2 * w + gap
        arms.append(cs)
    return arms


def ln_half(s, G):
    return 0.5 * (sum(2 * half_len(L, G) for L in s))


# ------------------------------------------------------------ MNA
def mna(ladder, Lmat, f):
    """S21, S11 (dB) of the ladder with the arm inductance matrix Lmat
    (order = order of the inductive arms). Arm loss and Cp from the AIR
    model of the nominal arm value (as in ladder.py)."""
    arms = [a for a in ladder]
    # nodes: 0 = source node (after R_PA), then one node per series arm
    nn = 1 + sum(1 for a in arms if a[0] in ("sC", "sL", "sLC"))
    ind = [a for a in arms if a[0] in ("sL", "sLC")]
    K = len(ind)
    s21, s11 = [], []
    for fr in np.atleast_1d(f):
        w = 2 * math.pi * fr
        Y = np.zeros((nn + K, nn + K), complex)
        node, k = 0, 0
        Y[0, 0] += 1 / R_PA
        for a in arms:
            kind = a[0]
            if kind == "pC":
                Y[node, node] += 1 / CM.z(a[1], w)
                continue
            nxt = node + 1
            if kind == "sC":
                y = 1 / CM.z(a[1], w)
                Y[node, node] += y; Y[nxt, nxt] += y; Y[node, nxt] -= y; Y[nxt, node] -= y
            else:
                L0 = a[1]
                Rs, aa, al, R1, Cp = LM.params(L0)
                ycp = 1j * w * Cp
                if kind == "sLC":
                    ycp += 1 / CM.z(a[2], w)
                Y[node, node] += ycp; Y[nxt, nxt] += ycp
                Y[node, nxt] -= ycp; Y[nxt, node] -= ycp
                r = nn + k
                Y[node, r] += 1; Y[nxt, r] -= 1          # branch current leaves node
                Y[r, node] += 1; Y[r, nxt] -= 1          # V_a - V_b - Z I = 0
                Y[r, r] -= Rs + aa * fr ** al
                for m in range(K):
                    Y[r, nn + m] -= 1j * w * Lmat[k, m]
                k += 1
            node = nxt
        Y[node, node] += 1 / R_L
        J = np.zeros(nn + K, complex)
        J[0] = 1 / R_PA                                  # 1 V source behind R_PA
        V = np.linalg.solve(Y, J)
        vout, v1 = V[node], V[0]
        s21.append(2 * math.sqrt(R_PA / R_L) * vout)
        zin = v1 / ((1 - v1) / R_PA)
        s11.append((zin - R_PA) / (zin + R_PA))
    s21, s11 = np.array(s21), np.array(s11)
    return 20 * np.log10(np.abs(s21) + 1e-300), 20 * np.log10(np.abs(s11) + 1e-15)


def metrics(name, ladder, Lmat, band):
    flo, fhi = band
    fp = np.linspace(flo, fhi, 41)
    a2 = 45.0 if name == "6m" else 40.0
    f2 = np.linspace(2 * flo, 3 * flo, 61)
    f3 = np.geomspace(3 * flo, 12 * fhi, 241)
    s21p, s11p = mna(ladder, Lmat, fp)
    return {"IL": round(float(-s21p.min()), 2), "RL": round(float(-s11p.max()), 2),
            "A2": round(float(-mna(ladder, Lmat, f2)[0].max()), 2),
            "A3": round(float(-mna(ladder, Lmat, f3)[0].max()), 2),
            "A2_target": a2}


def notch_freqs(ladder, Lmat):
    """Tank resonance of each sLC arm with the coupled self value of the arm."""
    out, k = [], 0
    for a in ladder:
        if a[0] == "sL":
            k += 1
        elif a[0] == "sLC":
            out.append(round(1 / (2 * math.pi * math.sqrt(Lmat[k, k] * a[2])) / 1e6, 2))
            k += 1
    return out


def retune_tanks(ladder, Lmat):
    """Tank capacitors scaled so that each notch is back at its design
    frequency with the arm self inductance of Lmat (diagonal; the coupling
    to the other arms stays in the analysis)."""
    out, tanks, k = [], [], 0
    for a in ladder:
        if a[0] == "sLC":
            c = a[2] * a[1] / Lmat[k, k]
            out.append(("sLC", a[1], c))
            tanks.append([round(a[2] * 1e12, 1), round(c * 1e12, 1)])
            k += 1
        else:
            if a[0] == "sL":
                k += 1
            out.append(a)
    return out, tanks


def refit_caps(name, ladder, Lmat, band, span=0.3, nfev=400, a2_margin=6.0, rl=22.0):
    """All capacitors (not the DC block) refitted with the coupled
    inductance matrix: least squares on the mask of pa_lpf.py (RL >= 22 dB
    in the pass band, A2 >= target + 6 dB, A3 >= 51 dB, IL <= 0.5 dB).
    Shows what a capacitor-only retune can reach for one layout."""
    from scipy.optimize import least_squares
    flo, fhi = band
    a2 = 45.0 if name == "6m" else 40.0
    fp = np.linspace(flo, fhi, 21)
    f2 = np.linspace(2 * flo, 3 * flo, 31)
    f3 = np.geomspace(3 * flo, 12 * fhi, 61)
    idx = [(i, len(a) - 1) for i, a in enumerate(ladder) if a[0] in ("pC", "sLC")]
    x0 = np.log([ladder[i][j] for i, j in idx])

    def lad_of(x):
        out = [list(a) for a in ladder]
        for (i, j), v in zip(idx, np.exp(x)):
            out[i][j] = v
        return [tuple(a) for a in out]

    def res(x):
        l2 = lad_of(x)
        s21p, s11p = mna(l2, Lmat, fp)
        r = [np.maximum(s11p + rl, 0), np.maximum(-s21p - 0.5, 0),
             np.maximum(mna(l2, Lmat, f2)[0] + a2 + a2_margin, 0),
             np.maximum(mna(l2, Lmat, f3)[0] + 51.0, 0)]
        return np.concatenate(r)
    r = least_squares(res, x0, bounds=(x0 + math.log(1 - span), x0 + math.log(1 + span)),
                      max_nfev=nfev, diff_step=1e-3)
    l2 = lad_of(r.x)
    caps = [[round(ladder[i][j] * 1e12, 1), round(l2[i][j] * 1e12, 1)] for i, j in idx]
    return l2, caps


# ------------------------------------------------------------ main
def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    G = geometry()
    print("geometry", json.dumps(G), flush=True)
    res = {"geometry": G, "notes": {
        "pitch": "1812SMS pads end to end = 5.80 mm part pitch; 2929SQ D1/2 + D2/2 + 2.29 mm",
        "plane": "PEC image; z = 0 top copper", "gap": "edge to edge of the coil bodies"}}

    # ---- pair studies (cached with --filters)
    old = os.path.join(HERE, "pa_strings.json")
    if "--filters" in sys.argv and os.path.exists(old):
        prev = json.load(open(old))
        ps = res["pairs"] = prev["pairs"]
    else:
        ps = pair_studies(G)
        res["pairs"] = ps

    # ---- strings of all bands, in line, pads end to end
    lpf = json.load(open(os.path.join(HERE, "..", "pa_lpf_real.json")))
    res["strings"] = {}
    for q in lpf:
        for ind in q["inductors"]:
            s = ind["string_nH"]
            if len(s) < 2:
                continue
            row = {"parts": s, "sum_nH": sum(s)}
            for pn, zp in PLANES.items():
                cs, _ = string_conductors(s, G)
                Lm = C.l_matrix(cs, zp)
                row[pn] = round(Lm.sum() * 1e9, 1)
                row[pn + " self_sum"] = round(np.trace(Lm) * 1e9, 1)
            row["increase_free_%"] = round(100 * (row["none"] / sum(s) - 1), 1)
            res["strings"][f"{q['name']} arm {ind['arm']}"] = row
            print(q["name"], ind["arm"], row, flush=True)

    # ---- filters 12-10 m and 6 m
    res["filters"] = {}
    for q in lpf:
        if q["name"] not in ("12-10m", "6m"):
            continue
        lad = [tuple(a) for a in q["ladder"]]
        band = (q["band_MHz"][0] * 1e6, q["band_MHz"][1] * 1e6)
        strings = q["strings_nH"]
        Lnom = np.diag([a[1] for a in lad if a[0] in ("sL", "sLC")])
        # check: MNA without coupling = ladder.py
        fchk = np.linspace(band[0], 12 * band[1], 300)
        ref = s21_s11(lad, fchk, lm=LM, cm=CM, zs=R_PA, zl=R_L)
        mine = mna(lad, Lnom, fchk)
        err = float(np.max(np.abs(ref[0] - mine[0])[ref[0] > -80]))
        cases = {"nominal (no coupling)": Lnom}
        for pn in ("none", "L2 0.2 mm"):
            zp = PLANES[pn]
            for kind, kw in (("inline", {"node": 3e-3}), ("inline", {"node": 8e-3}),
                             ("meander", {"gap": 4e-3}), ("meander", {"gap": 8e-3}),
                             ("rot90", {"gap": 4e-3}), ("rot90", {"gap": 8e-3})):
                arms = layout(strings, kind, G, **kw)
                La = arm_matrix(arms, zp)
                tag = f"{kind} {list(kw.values())[0]*1e3:.0f} mm / plane {pn}"
                cases[tag] = La
        fr = {"mna_vs_ladder_max_dB": round(err, 4), "cases": {}}
        retuned = {}
        for tag, La in cases.items():
            m = metrics(q["name"], lad, La, band)
            arm_self = np.diag(La) * 1e9
            k_nb = [round(La[i, i + 1] / math.sqrt(La[i, i] * La[i + 1, i + 1]), 4)
                    for i in range(len(La) - 1)]
            lad_rt, tanks = retune_tanks(lad, La)
            retuned[tag] = lad_rt
            m_rt = metrics(q["name"], lad_rt, La, band)
            kmat = La / np.sqrt(np.outer(np.diag(La), np.diag(La)))
            refit = {}
            if "plane L2" in tag or tag.startswith("nominal"):
                lad_rf, caps = refit_caps(q["name"], lad_rt, La, band)
                refit = {"caps_pF_old_new": caps, "metrics": metrics(q["name"], lad_rf, La, band)}
                print("   refit", refit, flush=True)
            fr["cases"][tag] = {"metrics": m, "arm_L_nH": arm_self.round(2).tolist(),
                                "cap_refit": refit,
                                "k_neighbour_arms": k_nb, "k_matrix": kmat.round(4).tolist(),
                                "notch_MHz": notch_freqs(lad, La),
                                "tank_C_retuned_pF": tanks, "metrics_retuned": m_rt}
            print(q["name"], tag, m, arm_self.round(1), k_nb, "retuned", tanks, m_rt, flush=True)
        res["filters"][q["name"]] = fr

        # plot
        f = np.geomspace(band[0] * 0.5, 15 * band[1], 1500)
        fig, ax = plt.subplots(2, 1, figsize=(9, 7), sharex=True)
        for tag in ("nominal (no coupling)", "inline 3 mm / plane none",
                    "meander 4 mm / plane none", "rot90 4 mm / plane none",
                    "inline 3 mm / plane L2 0.2 mm", "rot90 4 mm / plane L2 0.2 mm"):
            s21, s11 = mna(lad, cases[tag], f)
            ax[0].semilogx(f / 1e6, s21, label=tag, lw=1.2)
            ax[1].semilogx(f / 1e6, s11, lw=1.2)
        for tag in ("rot90 4 mm / plane L2 0.2 mm",):
            s21, s11 = mna(retuned[tag], cases[tag], f)
            ax[0].semilogx(f / 1e6, s21, "k--", label=tag + ", tank C retuned", lw=1.4)
            ax[1].semilogx(f / 1e6, s11, "k--", lw=1.4)
        a2 = 45 if q["name"] == "6m" else 40
        ax[0].hlines([-a2], 2 * band[0] / 1e6, 3 * band[0] / 1e6, colors="k", lw=2)
        ax[0].hlines([-45], 3 * band[0] / 1e6, 12 * band[1] / 1e6, colors="k", lw=2,
                     linestyles="dashed")
        ax[0].axvspan(band[0] / 1e6, band[1] / 1e6, color="0.9")
        ax[1].axvspan(band[0] / 1e6, band[1] / 1e6, color="0.9")
        ax[0].set_ylim(-90, 2); ax[1].set_ylim(-40, 0)
        ax[0].set_ylabel("S21 (dB), 4.5 ohm to 50 ohm"); ax[1].set_ylabel("S11 at PA port (dB)")
        ax[1].set_xlabel("MHz"); ax[0].legend(fontsize=7); ax[0].grid(True, which="both", alpha=.3)
        ax[1].grid(True, which="both", alpha=.3)
        ax[0].set_title(f"PA LPF {q['name']}: air-core coupling (MNA, calc/em/pa_strings.py)")
        fig.tight_layout(); fig.savefig(os.path.join(HERE, f"pa_lpf_{q['name']}.png"), dpi=110)
        plt.close(fig)

    # ---- pair plots
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.4))
    col = {"22": "C0", "56": "C1", "100": "C2", "500": "C3"}
    sty = {"none": ":", "L2 0.2 mm": "-", "bottom 0.8 mm": "--"}
    for key, rows in ps["inline"].items():
        v, pn = key.split(" nH / ")
        ax[0].plot([r["pitch_mm"] for r in rows], [r["k"] for r in rows], sty[pn], marker="o",
                   ms=3, color=col[v], label=f"{v} nH, plane {pn}")
    ax[0].set_xlabel("part pitch on one axis (mm); first point = pads end to end")
    ax[0].set_ylabel("coupling k"); ax[0].set_title("in line (coaxial), aiding")
    ax[0].grid(alpha=.3); ax[0].legend(fontsize=6, ncol=2)
    for key, rows in ps["side"].items():
        v, pn = key.split(" nH / ")
        if pn == "bottom 0.8 mm":
            continue
        ax[1].plot([r["gap_mm"] for r in rows], [r["k"] for r in rows], sty[pn], marker="o",
                   ms=3, color=col[v], label=f"parallel {v} nH, plane {pn}")
    for key, rows in ps["side_rot90"].items():
        v, pn = key.split(" nH / ")
        if pn != "L2 0.2 mm":
            continue
        ax[1].plot([r["gap_mm"] for r in rows], [abs(r["k"]) for r in rows], "-", marker="x",
                   ms=5, lw=0.8, color=col[v], alpha=0.6, label=f"|k| 90 deg {v} nH, plane L2")
    ax[1].axhline(0, color="k", lw=0.6)
    ax[1].set_xlabel("gap between coil bodies (mm)"); ax[1].set_ylabel("coupling k")
    ax[1].set_title("side by side: o parallel, x |k| turned 90 deg")
    ax[1].grid(alpha=.3); ax[1].legend(fontsize=6, ncol=2)
    fig.suptitle("Air-core pairs (Neumann + PEC image), calc/em/pa_strings.py", fontsize=9)
    fig.tight_layout(); fig.savefig(os.path.join(HERE, "pa_coupling_pairs.png"), dpi=110)
    plt.close(fig)
    json.dump(res, open(os.path.join(HERE, "pa_strings.json"), "w"), indent=1)


def refit_max():
    """Capacitor refit with the stronger goals (A2 >= target + 10 dB, RL >=
    23 dB) for three layouts with the L2 plane -> pa_refit_max.json."""
    G = geometry()
    lpf = {q["name"]: q for q in json.load(open(os.path.join(HERE, "..", "pa_lpf_real.json")))}
    out = {}
    for name in ("12-10m", "6m"):
        q = lpf[name]
        lad = [tuple(a) for a in q["ladder"]]
        band = (q["band_MHz"][0] * 1e6, q["band_MHz"][1] * 1e6)
        for kind, kw in (("rot90", {"gap": 4e-3}), ("rot90", {"gap": 8e-3}),
                         ("inline", {"node": 3e-3})):
            La = arm_matrix(layout(q["strings_nH"], kind, G, **kw), PLANES["L2 0.2 mm"])
            lad_rt, _ = retune_tanks(lad, La)
            l2, caps = refit_caps(name, lad_rt, La, band, a2_margin=10.0, rl=23.0, nfev=800)
            tag = f"{name} {kind} {list(kw.values())[0] * 1e3:.0f} mm"
            out[tag] = {"caps_pF_old_new": caps, "metrics": metrics(name, l2, La, band)}
            print(tag, out[tag], flush=True)
    json.dump(out, open(os.path.join(HERE, "pa_refit_max.json"), "w"), indent=1, default=float)


if __name__ == "__main__":
    if "--refit" in sys.argv:
        refit_max()
    else:
        main()
