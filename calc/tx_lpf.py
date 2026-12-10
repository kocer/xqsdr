#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""2 m transmit harmonic low-pass filter after the PHA-1+ driver (sheet 07,
review round 3 M4) and the harmonic budget at the WB TX output.

Usage: python3 tx_lpf.py     writes tx_lpf.json (gen_07_wb_tx.py reads it)

Reason: the sub-band filters of sheet 07 are in front of the PHA-1+
driver, so the driver harmonics reach RF_WB_TX_OUT unfiltered. At 144-146
MHz the third harmonic (432-438 MHz) falls on the 70 cm satellite downlink
of the full-duplex mode (DECISIONS.md 1). A PE42420 pair after the driver
selects this filter in the LTC5510 mixer mode (144-146 MHz only) and a
through line in the IQ modes (430-2450 MHz).

Moving the sub-band bank after the driver is not done: the SAW parts in
the bank (RSFP2312E, KH-SAWF244A) have no input power rating above about
+10 dBm in their data sheets, and the driver output would have to be
+13.5 to +18.6 dBm in front of 3.5-8.6 dB of bank loss.

Method: the same as hf_filters.py (synth.py): elliptic prototype, bounded
least squares with the real part models (parts.py LQW2UAS, C0G), stocked
values, Monte Carlo (part tolerance, Q spread).

Harmonic levels of the PHA-1+ (REV. F, Vd 5 V): the data sheet has no
harmonic data. ESTIMATE from the third-order intercept (OIP3 +41.4 dBm at
50 MHz, cubic law, single tone): HD3 = 2 (OIP3 - Pout) + 9.5 dB. HD2: no
intercept is given; E-pHEMT gain stages 10-12 dB below P1dB typically give
-35 to -45 dBc: -35 dBc is used (worst case of that range).
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from synth import ellip_proto, lp_ladder, refine, realise, report, passes, fmt  # noqa: E402
from ladder import n_inductors, s21_s11  # noqa: E402
from parts import FAMILIES, Cap, stock_values, l_tol, cap_table, JLC_L  # noqa: E402

M = 1e6
FAM = "LQW2UAS"
CAP = Cap(qc=500.0, esl=0.5e-9)
ENV = {"lm": FAMILIES[FAM], "cm": CAP}
# Mask: pass 140-150 MHz (TX 144-146 MHz plus margin), stop at the
# harmonics: H2 288-292, H3 432-438 (70 cm downlink), H4-H6, and up to
# 2.5 GHz (the LQW2UAS parasitic capacitance limits the far stop band).
MASK = {"pass": [(140 * M, 150 * M, 1.2, 12)],
        "stop": [(280 * M, 300 * M, 40), (420 * M, 450 * M, 60), (570 * M, 590 * M, 45),
                 (700 * M, 900 * M, 40), (900 * M, 2500 * M, 30)]}
MARGIN = (0.2, 2.0, 3.0)
LMIN, LMAX = 22e-9, 330e-9

CTAB = cap_table(50, ("0402",))
CALLOWED = sorted(pf * 1e-12 for pf in CTAB)


def cpart(C):
    pf = min(CTAB, key=lambda p: abs(math.log(p * 1e-12 / C)))
    return CTAB[pf]


def candidates():
    out = []
    for n in (5, 7):
        for rs in (50, 60, 70):
            for sl in (1.05, 1.12, 1.2):
                out.append((f"LP{n}e rs{rs} x{sl}",
                            lp_ladder(ellip_proto(n, 0.05, rs), 150 * M * sl)))
    return out


def run(label, lad0):
    avail = [L for L in stock_values(FAM) if LMIN * 0.99 <= L <= LMAX * 1.01]
    try:
        lad1, _ = refine(lad0, MASK, ENV, MARGIN, LMIN, LMAX, cmax=CALLOWED[-1])
        lad2, c2 = realise(lad1, MASK, ENV, MARGIN, avail, LMIN, LMAX, n_lcand=2,
                           callowed=CALLOWED, cmax=CALLOWED[-1])
        rep = report(lad2, MASK, ENV, lambda L: l_tol(FAM, L * 1e9), n=400,
                     ctol=lambda C: cpart(C)["tol_rel"])
    except Exception as e:
        return {"label": label, "error": repr(e)}
    return {"label": label, "ladder": [list(a) for a in lad2], "nL": n_inductors(lad2),
            "pass_mc": passes(rep, "mc"), "report": rep, "fmt": fmt(lad2), "cost": c2}


def margin(rep):
    m = []
    for p in rep["pass"]:
        m += [p["spec_IL_max_dB"] - p["IL_mc_dB"], p["RL_mc_dB"] - p["spec_RL_min_dB"]]
    m += [x["att_mc_dB"] - x["spec_att_min_dB"] for x in rep["stop"]]
    return min(m)


def components(lad):
    out = []
    for i, arm in enumerate(lad):
        k = arm[0]
        letters = [c for c in k[1:] if c in "LC"]
        for t, v in zip(letters, arm[1:]):
            if t == "L":
                key = (FAM, int(round(v * 1e9)))
                mpn, code, stock = JLC_L[key]
                out.append({"arm": i, "pos": k, "type": "L", "value_nH": round(v * 1e9, 1),
                            "mpn": mpn, "jlc": code, "stock": stock})
            else:
                e = cpart(v)
                out.append({"arm": i, "pos": k, "type": "C", "value_pF": round(v * 1e12, 2),
                            "mpn": e["mpn"], "jlc": e["jlc"], "stock": e.get("stock"),
                            "tol": e["tol_rel"]})
    return out


def harmonics(lad, pout=10.0, oip3=41.4, hd2=-35.0, f0=145 * M):
    """Harmonic levels (dBc) at the driver output and at RF_WB_TX_OUT."""
    s21 = lambda f: float(s21_s11(lad, np.array([f]), **ENV)[0][0])
    ref = s21(f0)
    hd3 = -(2 * (oip3 - pout) + 9.5)
    rows = []
    for k, lvl in ((2, hd2), (3, hd3)):
        att = ref - s21(k * f0)
        rows.append({"harmonic": k, "f_MHz": k * f0 / M, "driver_dBc": round(lvl, 1),
                     "lpf_dB": round(att, 1), "out_dBc": round(lvl - att, 1)})
    return rows


def main():
    from concurrent.futures import ProcessPoolExecutor
    cands = candidates()
    with ProcessPoolExecutor(max_workers=6) as ex:       # machine limit: 6 workers
        res = list(ex.map(run, *zip(*cands)))
    ok = [r for r in res if "error" not in r and r["pass_mc"]]
    pool = ok or [r for r in res if "error" not in r]
    sel = min(pool, key=lambda r: (not r["pass_mc"], r["nL"], -margin(r["report"])))
    for r in sorted((r for r in res if "error" not in r), key=lambda r: -margin(r["report"]))[:6]:
        print(f"  {r['label']}: {'MC-PASS' if r['pass_mc'] else 'fail'} nL={r['nL']} "
              f"margin {margin(r['report']):+.1f} dB")
    lad = [tuple(a) for a in sel["ladder"]]
    sel["components"] = components(lad)
    # Harmonics at J7001 (driver at +10 dBm), without and with the filter.
    sel["harmonics_145"] = harmonics(lad)
    out = {"generated_by": "calc/tx_lpf.py", "family": FAM, "mask": MASK, "selected": sel,
           "candidates": [{k: v for k, v in r.items() if k != "report"} for r in res]}
    json.dump(out, open(os.path.join(HERE, "tx_lpf.json"), "w"), indent=1, default=float)
    print(f"selected {sel['label']} {'PASS' if sel['pass_mc'] else 'FAIL'} nL={sel['nL']}\n"
          f"  {sel['fmt']}")
    for p in sel["report"]["pass"]:
        print(f"  pass {p['band_MHz']}: IL {p['IL_nom_dB']}/{p['IL_mc_dB']} RL "
              f"{p['RL_nom_dB']}/{p['RL_mc_dB']}")
    for x in sel["report"]["stop"]:
        print(f"  stop {x['band_MHz']}: {x['att_nom_dB']}/{x['att_mc_dB']} (>= {x['spec_att_min_dB']})")
    for h in sel["harmonics_145"]:
        print(f"  H{h['harmonic']} {h['f_MHz']:.0f} MHz: driver {h['driver_dBc']} dBc, LPF "
              f"{h['lpf_dB']} dB, output {h['out_dBc']} dBc")
    return 0 if sel["pass_mc"] else 1


if __name__ == "__main__":
    sys.exit(main())
