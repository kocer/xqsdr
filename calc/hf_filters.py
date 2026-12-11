#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Main board filters: HF RX band-pass bank, anti-alias LPF, DAC reconstruction
LPF, RX IF band-pass, TX IF band-pass.

Method (synth.py): exact prototype (elliptic or Chebyshev) -> transform ->
bounded least-squares refinement with the real part models -> realisation
(JLC stock inductors and capacitors) -> Monte Carlo. Each filter has several
candidate topologies. The selected design is the candidate that meets the mask
in the Monte Carlo worst case with the fewest inductors (then the largest
worst-case margin).

Usage: python3 hf_filters.py [name ...]   (no argument: all filters)
Output: hf_filters.json (all candidates and the selection).
"""
import json, math, os, sys, time
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from synth import (ellip_proto, cheby_g, cheby_proto, lp_ladder, hp_ladder, bp_ladder,
                   dishal_topc, refine, realise, report, passes, fmt, cost, grids)
from ladder import n_inductors, s21_s11
from parts import FAMILIES, Cap, stock_values, l_tol, cap_table

M = 1e6
CAP = Cap(qc=500.0, esl=0.5e-9)     # C0G 0603: Q 500, ESL 0.5 nH

# ---------------------------------------------------------------------------
# Masks. Changes against the first version are explained in FILTERS.md.
# ---------------------------------------------------------------------------
SPECS = {
    "bpf_160m": dict(fam="LQW2UAS", lmin=0.33e-6, lmax=5.6e-6, margin=(0.3, 2.5, 4.5), mask={
        "pass": [(1.8 * M, 2.0 * M, 4.0, 10)],
        "stop": [(0.1 * M, 1.0 * M, 30), (4.0 * M, 60 * M, 30)]}),
    "bpf_80m": dict(fam="LQW2UAS", lmin=0.22e-6, lmax=5.6e-6, mask={
        "pass": [(3.5 * M, 4.0 * M, 3.5, 10)],
        "stop": [(0.1 * M, 1.8 * M, 30), (7.5 * M, 60 * M, 30)]}),
    "bpf_60_40m": dict(fam="LQW2UAS", lmin=0.1e-6, lmax=5.6e-6, mask={
        "pass": [(5.25 * M, 7.3 * M, 2.5, 12)],
        "stop": [(0.1 * M, 2.6 * M, 30), (14.6 * M, 60 * M, 30)]}),
    "bpf_30_20m": dict(fam="LQW2UAS", lmin=0.056e-6, lmax=5.6e-6, mask={
        "pass": [(10.1 * M, 14.35 * M, 2.5, 12)],
        "stop": [(0.1 * M, 5.0 * M, 30), (28.7 * M, 60 * M, 30)]}),
    # Review round 3 M3: at 80 MSPS 50.3-62 MHz folds onto 18-29.7 MHz
    # (80 - f). The anti-alias LPF passes up to 54 MHz and has its stop band
    # from 80 MHz only, so this filter alone must stop 50-62 MHz: 55 dB
    # (the old 59-120 MHz / 30 dB mask gave 20.5 dB at 50.3 MHz). 62-120 MHz
    # keeps 30 dB (98-110 MHz also folds onto the band, the AAF adds 50 dB
    # there). An LP5e cannot give 55 dB at 1.68 x the pass-band edge
    # (elliptic order 5, 0.1 dB ripple: 55 dB needs 1.86 x): LP7e
    # candidates (lp_* keys, used only by this filter). Run of 2026-12-10
    # with rs 60/65/70: the 4-inductor rs 70 design passes this Monte Carlo
    # (400 samples) but gives 54.9 dB at 50-62 MHz in the final.py check
    # (1000 samples, seed 11, merge.py part tolerances); rs 60 fails. rs 65
    # passes both (55.6 dB worst case): only rs 65 is kept, so a new run
    # gives the same selection.
    "bpf_17_10m": dict(fam="LQW2UAS", lmin=0.033e-6, lmax=5.6e-6,
                       lp_orders=(7,), lp_rs=(65,), lp_sl=(1.0, 1.04, 1.08, 1.12),
                       mask={
        "pass": [(18.0 * M, 29.7 * M, 2.5, 12)],
        "stop": [(0.1 * M, 9.0 * M, 30), (50 * M, 62 * M, 55), (62 * M, 120 * M, 30)]}),
    "bpf_6m": dict(fam="LQW2UAS", lmin=0.033e-6, lmax=1.0e-6, mask={
        "pass": [(50 * M, 54 * M, 3.0, 10)],
        # 26-30 MHz and 106-110 MHz alias onto 50-54 MHz at 80 MSPS
        "stop": [(0.1 * M, 30 * M, 45), (106 * M, 110 * M, 45), (80 * M, 400 * M, 30)]}),
    # LW/MW arm (user decision 2026-12-11, spec change: DCF77). Pass band
    # 40 kHz (JJY 40 kHz, MSF 60 kHz, DCF77 77.5 kHz, 2200 m, LW, NDB,
    # 630 m) to 1.71 MHz (MW to 1705 kHz). Low-pass only: the high-pass
    # corner is the DC block (1 uF at the SMA, about 1.6 kHz in 100 ohm).
    # Stop band: >= 40 dB from 3.5 MHz (80 m and all higher HF bands with
    # the strong broadcast signals) to 60 MHz; >= 30 dB at 60-200 MHz
    # (78-82 MHz folds onto 0-2 MHz at 80 MSPS: the AAF adds >= 50 dB from
    # 80 MHz). IL <= 3 dB, RL >= 10 dB (as the 160 m and 80 m filters).
    "lpf_lw_mw": dict(fam="LQW2UAS", lmin=1.0e-6, lmax=5.6e-6, margin=(0.3, 2.5, 3.0), mask={
        "pass": [(0.04 * M, 1.71 * M, 3.0, 10)],
        "stop": [(3.5 * M, 60 * M, 40), (60 * M, 200 * M, 30)]}),
    "aaf_54m": dict(fam="LQW2UAS", lmin=0.033e-6, lmax=1.0e-6, margin=(0.3, 3.0, 3.0), n_lcand=3, max_ltol=0.02, mask={
        # IL 1.5 dB (was 1.2 dB): see FILTERS.md section 3, note 2
        "pass": [(1.0 * M, 54 * M, 1.5, 15)],
        # 80-120 MHz folds into 0-40 MHz (FM broadcast at 88-108 MHz)
        "stop": [(80 * M, 400 * M, 50)]}),
    "dac_lpf_54m": dict(fam="LQW2UAS", lmin=0.033e-6, lmax=1.0e-6, mask={
        "pass": [(1.0 * M, 54 * M, 1.2, 15)],
        # first image of 54 MHz at 160 MSPS is 106 MHz
        "stop": [(106 * M, 400 * M, 50)]}),
    "if_rx_bpf": dict(fam="LQW2UAS", lmin=0.033e-6, lmax=1.0e-6, mask={
        "pass": [(45 * M, 75 * M, 3.0, 12)],
        # 1st and 3rd Nyquist zones fold into the IF
        "stop": [(1 * M, 33 * M, 25), (88 * M, 400 * M, 25)]}),
    "if_tx_bpf": dict(fam="LQW2UAS", lmin=0.033e-6, lmax=1.0e-6, mask={
        "pass": [(50 * M, 70 * M, 3.0, 12)],
        # DAC image of 70 MHz at 160 MSPS is 90 MHz
        "stop": [(1 * M, 30 * M, 30), (90 * M, 400 * M, 40)]}),
}

# Information only (not in the mask): FM broadcast at the preamp input.
INFO_BANDS = [(88 * M, 108 * M), (60 * M, 400 * M)]


def edges(mask):
    p = mask["pass"][0]
    return p[0], p[1]


def candidates(name):
    """List of (label, start ladder)."""
    s = SPECS[name]
    f1, f2 = edges(s["mask"])
    out = []
    lowstop = [x for x in s["mask"]["stop"] if x[1] <= f1]
    if name.startswith("bpf") and "lp_orders" in s:
        # high stop-band LP candidates (bpf_17_10m, alias band 50-62 MHz)
        for nh in (3, 5):
            for nl in s["lp_orders"]:
                for rs in s["lp_rs"]:
                    for sl in s["lp_sl"]:
                        for sh in (0.92, 0.85):
                            hp = hp_ladder(ellip_proto(nh, 0.1, 40), f1 * sh) if lowstop else []
                            lp = lp_ladder(ellip_proto(nl, 0.1, rs), f2 * sl)
                            out.append((f"HP{nh}e+LP{nl}e rs{rs} x{sh} xl{sl}", hp + lp))
    elif name.startswith("bpf"):
        for nh in (3, 5):
            for nl in (3, 5):
                for rs in (30, 40):
                    for sh, sl in ((0.92, 1.08), (0.85, 1.15)):
                        if lowstop:
                            hp = hp_ladder(ellip_proto(nh, 0.1, rs), f1 * sh)
                        else:
                            hp = []
                        lp = lp_ladder(ellip_proto(nl, 0.1, rs), f2 * sl)
                        out.append((f"HP{nh}e+LP{nl}e rs{rs} x{sh}", hp + lp))
        if (f2 - f1) / math.sqrt(f1 * f2) < 0.25:
            f0 = math.sqrt(f1 * f2)
            for n in (2, 3, 4):
                for wide in (1.0, 1.4):
                    a = f0 - (f0 - f1) * wide; b = f0 + (f2 - f0) * wide
                    for Lr in np.geomspace(s["lmin"] * 1.2, s["lmax"] * 0.9, 4):
                        lad = dishal_topc(cheby_g(n, 0.1), a, b, Lr)
                        if lad:
                            out.append((f"Dishal{n} topC Lr{Lr*1e9:.0f}n w{wide}", lad))
        else:
            for n in (3, 5):
                out.append((f"BP{n} cheb", bp_ladder(cheby_proto(n, 0.1), f1 * 0.95, f2 * 1.05)))
    elif name.startswith("lpf"):    # LW/MW: elliptic low-pass only
        for n in (5, 7):
            for rp in (0.05, 0.1):
                for rs in (45, 50, 55):
                    for sl in (1.03, 1.08, 1.13):
                        out.append((f"LP{n}e rp{rp} rs{rs} x{sl}",
                                    lp_ladder(ellip_proto(n, rp, rs), f2 * sl)))
    elif name in ("aaf_54m", "dac_lpf_54m"):
        for n in (5, 7, 9):
            for rp in (0.02, 0.05):
                for rs in (50, 60, 70):
                    for sl in (1.02, 1.06, 1.1):
                        out.append((f"LP{n}e rp{rp} rs{rs} x{sl}",
                                    lp_ladder(ellip_proto(n, rp, rs), f2 * sl)))
    else:   # IF band-pass: HP + LP elliptic
        for nh in (3, 5):
            for nl in (5, 7):
                for rs in (35, 45, 55):
                    for sh, sl in ((0.95, 1.03), (0.9, 1.06)):
                        hp = hp_ladder(ellip_proto(nh, 0.1, rs), f1 * sh)
                        lp = lp_ladder(ellip_proto(nl, 0.1, rs), f2 * sl)
                        out.append((f"HP{nh}e+LP{nl}e rs{rs} x{sh}", hp + lp))
    return out


MARGIN = (0.4, 2.5, 3.0)     # IL, RL, attenuation (dB) during the design steps

# Capacitors: only values in JLC stock (Yageo C0G, 50 V, 0402/0603/0805, best
# grade per value). From 2.2 nF up, two equal parts in parallel are allowed.
CTAB = cap_table(50, ("0402", "0603", "0805"))
for _pf, _e in list(CTAB.items()):
    if _pf >= 2200 and 2 * _pf not in CTAB:
        CTAB[2 * _pf] = {**_e, "count": 2, "pf": 2 * _pf}
CALLOWED = sorted(pf * 1e-12 for pf in CTAB)


def cpart(C):
    """Stocked part entry for the capacitor value C (F)."""
    pf = min(CTAB, key=lambda p: abs(math.log(p * 1e-12 / C)))
    return CTAB[pf]


def ctol(C):
    return cpart(C)["tol_rel"]


def env_for(name):
    return {"lm": FAMILIES[SPECS[name]["fam"]], "cm": CAP}


def ltol_fn(fam):
    return lambda L: l_tol(fam, L * 1e9)


def run_candidate(args):
    name, label, lad0 = args
    s = SPECS[name]
    env = env_for(name)
    t0 = time.time()
    try:
        mg = s.get("margin", MARGIN)
        lad1, c1 = refine(lad0, s["mask"], env, mg, s["lmin"], s["lmax"], cmax=CALLOWED[-1])
        avail = [L for L in stock_values(s["fam"]) if s["lmin"] * 0.99 <= L <= s["lmax"] * 1.01
                 and l_tol(s["fam"], L * 1e9) <= s.get("max_ltol", 1.0)]
        lad2, c2 = realise(lad1, s["mask"], env, mg, avail, s["lmin"], s["lmax"],
                           n_lcand=s.get("n_lcand", 2), callowed=CALLOWED, cmax=CALLOWED[-1])
        rep = report(lad2, s["mask"], env, ltol_fn(s["fam"]), n=400, ctol=ctol)
    except Exception as e:      # a failed candidate must not stop the run
        return {"name": name, "label": label, "error": repr(e)}
    return {"name": name, "label": label, "cost_cont": c1, "cost_real": c2,
            "ladder": [list(a) for a in lad2], "nL": n_inductors(lad2),
            "pass_mc": passes(rep, "mc"), "pass_nom": passes(rep, "nom"),
            "report": rep, "fmt": fmt(lad2), "seconds": round(time.time() - t0, 1)}


def worst_margin(rep):
    m = []
    for p in rep["pass"]:
        m += [p["spec_IL_max_dB"] - p["IL_mc_dB"], p["RL_mc_dB"] - p["spec_RL_min_dB"]]
    m += [x["att_mc_dB"] - x["spec_att_min_dB"] for x in rep["stop"]]
    return min(m)


def select(results):
    ok = [r for r in results if "error" not in r and r["pass_mc"]]
    pool = ok or [r for r in results if "error" not in r]
    return min(pool, key=lambda r: (not r["pass_mc"], r["nL"] if r["pass_mc"] else 0,
                                    -worst_margin(r["report"])))


def info(name, lad):
    env = env_for(name)
    out = {}
    for a, b in INFO_BANDS:
        f = np.geomspace(a, b, 200)
        out[f"att_{a/M:.0f}_{b/M:.0f}_MHz"] = round(float(-s21_s11(lad, f, **env)[0].max()), 1)
    return out


if __name__ == "__main__":
    names = sys.argv[1:] or list(SPECS)
    jobs = [(n, lab, lad) for n in names for lab, lad in candidates(n)]
    print(f"{len(jobs)} candidates", flush=True)
    res = []
    with Pool(min(6, os.cpu_count() or 4)) as pool:      # machine limit: 6 workers
        for i, r in enumerate(pool.imap_unordered(run_candidate, jobs, chunksize=1)):
            res.append(r)
            print(f"  [{i + 1}/{len(jobs)}] {r['name']} {r['label']} "
                  f"{'MC-PASS' if r.get('pass_mc') else 'fail'} nL={r.get('nL')} {r.get('seconds')} s "
                  f"{r.get('error', '')}", flush=True)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hf_filters.json")
    old = json.load(open(path)) if os.path.exists(path) else {}
    old = {k: v for k, v in old.items() if isinstance(v, dict) and "selected" in v}
    for n in names:
        rr = [r for r in res if r["name"] == n]
        sel = select(rr)
        sel["info"] = info(n, [tuple(a) for a in sel["ladder"]])
        old[n] = {"selected": sel, "candidates": rr, "spec": SPECS[n]}
        print(f"{n:12s} {'PASS' if sel['pass_mc'] else 'FAIL'} nL={sel['nL']} "
              f"{sel['label']}  margin {worst_margin(sel['report']):+.2f} dB\n    {sel['fmt']}")
        for p in sel["report"]["pass"]:
            print(f"    pass {p['band_MHz']}: IL {p['IL_nom_dB']}/{p['IL_mc_dB']} "
                  f"(<= {p['spec_IL_max_dB']}), RL {p['RL_nom_dB']}/{p['RL_mc_dB']} (>= {p['spec_RL_min_dB']})")
        for x in sel["report"]["stop"]:
            print(f"    stop {x['band_MHz']}: att {x['att_nom_dB']}/{x['att_mc_dB']} (>= {x['spec_att_min_dB']})")
        print(f"    info {sel['info']}", flush=True)
    json.dump(old, open(path, "w"), indent=1, default=float)
