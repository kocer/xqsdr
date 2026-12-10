#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""S5 scenario e: ground loop and common mode between the boards.

The two boards connect their grounds through the three coax shields and
the RJ45 ground pair. If both supplies have a common negative (one bench
supply or battery for both boards, or two supplies with the negative
terminals joined, for example through the mains earth), part of the PA
supply current returns through the cables and the main board ground.

Network (ASSUMPTIONS, no wiring is specified in CONNECTIONS.md 6):
  PA negative lead   1.0 m, 1.5 mm2 Cu (11.5 mohm) + XT60 1 mohm: 12.5 mohm, 1 uH
  main negative lead 1.0 m, 0.5 mm2 Cu (34.5 mohm) + XT30 1.5 mohm: 36 mohm, 1 uH
  interconnect: 3 coax shields in parallel (RG316 braid 20 mohm/m x 1 m
    + 2 SMA outer contacts 2 mohm each: 24 mohm each) and the RJ45 ground
    pair (2 x 24 AWG, 2 m: 0.168 ohm each + 2 contacts of 20 mohm: 0.104
    ohm for the pair): R_ic = 7.4 mohm; partial inductance 0.5 uH.
  PA current: from the tr case of scen_c_control.py (i(vin_raw)).
Cases:
  star       both negative leads to one supply terminal (normal wiring):
             the share of the PA current in the interconnect is
             R_pn / (R_pn + R_ic + R_mn) at DC and L_pn / (L_pn + L_ic +
             L_mn) for fast edges.
  lead_open  the PA negative lead is open (loose XT60): all PA current
             returns through the interconnect and the main board.
The lead_open DC offset (worst case) plus a 1 V, 3 us pulse after each
PTT edge (about 6 x the computed inductive spike) goes into the system run
(scen_c_control case "gnd": int_gpa in series with every cable conductor
at the PA end; an independent source, see gnd_source()).
Limits: RS-485 common mode -7..+12 V (THVD1450 SLLSEY3E 7.4); PTT and
RS-485 levels as in case tr; current per RJ45 contact <= 1.5 A and per
24 AWG conductor <= 0.5 A (ASSUMED ratings, CAT5e PoE 802.3bt allows
0.96 A per conductor); main board ground copper: no limit (report).
"""
import json
import os
import subprocess
import sys

import numpy as np

import system as S

R_PN, L_PN = 12.5e-3, 1e-6
R_MN, L_MN = 36e-3, 1e-6
R_SH = 20e-3 + 2 * 2e-3
R_RJP = (2 * 0.084 + 2 * 20e-3) / 2
R_IC = 1 / (3 / R_SH + 1 / R_RJP)
L_IC = 0.5e-6


def network(case, i_pa, didt):
    if case == "star":
        sh_dc = R_PN / (R_PN + R_IC + R_MN)
        sh_hf = L_PN / (L_PN + L_IC + L_MN)
    else:
        sh_dc = sh_hf = 1.0
    i_ic = sh_dc * i_pa
    return {"share_dc": sh_dc, "share_hf": sh_hf, "i_ic": i_ic,
            "dv_dc_mV": i_ic * R_IC * 1e3,
            "dv_spike_mV": sh_hf * L_IC * didt * 1e3,
            "i_rj_conductor": i_ic * R_IC / R_RJP / 2,
            "i_coax_shield": i_ic * R_IC / R_SH}


def main():
    # PA current waveform of the tr case (run scen_c_control.py tr first)
    p = os.path.join(S.OUT, "scen_c_tr.dat")
    if not os.path.exists(p):
        raise SystemExit("run scen_c_control.py tr first")
    w = S.load_wr(p)
    t, ipa = w["time"], -w["i(vin_raw)"]
    m = t > 5e-3
    i_max = float(ipa[m].max())
    # dI/dt on a uniform 0.5 us grid (the raw time points have breakpoint
    # pairs with almost zero spacing)
    tg = np.arange(t[m][0], t[m][-1], 0.5e-6)
    ig = np.interp(tg, t, ipa)
    didt = float(np.abs(np.diff(ig) / 0.5e-6).max())
    print(f"PA supply current max {i_max:.2f} A, |dI/dt| max {didt:.3g} A/s (tr case)")
    rows = []
    out = {}
    for case in ("star", "lead_open"):
        n = network(case, i_max, didt)
        out[case] = n
        rows += [
            (f"{case}: share of PA current in the cables (DC)", n["share_dc"], None, None, ""),
            (f"{case}: interconnect current (A)", n["i_ic"], None, None, "A"),
            (f"{case}: ground offset DC (mV)", n["dv_dc_mV"], None, 7000.0, "mV"),
            (f"{case}: ground offset spike at PTT edges (mV)", n["dv_spike_mV"], None, 7000.0, "mV"),
            (f"{case}: current per RJ45 GND conductor (A)", n["i_rj_conductor"], None, 0.5, "A"),
            (f"{case}: current per coax shield (A)", n["i_coax_shield"], None, None, "A"),
            (f"{case}: PA current in main board ground (A)", n["i_ic"], None, None, "A"),
        ]
    ok, rep = S.report(rows, "scenario e, ground network (R_ic %.1f mohm)" % (R_IC * 1e3))
    json.dump({"r_ic": R_IC, "l_ic": L_IC, "share": 1.0, "network": out, "rows": rep},
              open(os.path.join(S.OUT, "scen_e_gpa.json"), "w"), indent=1)
    # system run with the worst-case offset
    r = subprocess.run([sys.executable, os.path.join(S.HERE, "scen_c_control.py"), "gnd"])
    return ok and r.returncode == 0


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
