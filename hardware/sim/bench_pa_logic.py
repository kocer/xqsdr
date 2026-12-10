#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: hardware enable gate of the PA board (DC operating points).

PA_TX_EN = PTT active AND PA_INTLK_OK AND PA_MCU_EN AND PA_FAULT_N;
PA_BIAS_EN = PA_TX_EN AND drain power-good; PA_KILL = NOT PA_BIAS_EN.
Cases (CONNECTIONS.md 6, DECISIONS.md 6):
  A all conditions true          -> TX on, bias on, 1.65 A per device,
                                    T/R relay in TX, interlock loop closed
  B PTT not active (A > B)       -> TX off, drain switch off, Id 0
  C PTT cable open (no driver)   -> receiver fail-safe HIGH -> TX off
                                    (power-up transient, 3 ms: the DC
                                    operating point of the open pair does
                                    not converge)
  D MCU enable low               -> TX off, interlock loop open
  E heat-sink NTC at 80 C        -> fault latch set -> TX off, loop open
  F PA_3V3 shorted (logic dead)  -> KILL high from PA_V8 -> Id 0
  G PA_5V and PA_3V3 shorted     -> Id 0 (INA240 dead: servo would run
                                    the gate up; the kill holds it)
Loop check: resistance between PA_INTLK_SRC and PA_INTLK_RET through the
relay contact (main-board source 3.3 V / 470 ohm, return 470 ohm + 10 k).
"""
import sys

import sim
import pa_bench as PB


def case(text, name, tx_expected, extra="", ns=None, **kw):
    wk = {k: v for k, v in kw.items() if k != "ptt_open"}
    if kw.get("ptt_open"):
        wk["ptt"] = False
    w = PB.world("60-40m", **wk)
    analysis = "op"
    if kw.get("ptt_open"):
        # Power-up with the cable unplugged (10 Mohm instead of the driver):
        # the operating point of the open pair does not converge, so this case
        # is a transient from zero (uic) over 3 ms (all rails up after 1 ms).
        w = PB.world("60-40m", ptt_open=True)
        analysis = "tran 1u 3m uic\nrun"
    bench = "\n".join([w, PB.load_r(50), "Rrf RF_HF_TX_OUT 0 50", extra,
                       PB.opts(), PB.nodeset(tx=tx_expected, **(ns or {})),
                       ".control", analysis,
                       *([f"meas tran {n} find {e} at=3m" for n, e in
                          (("tx_en", "v(pa_tx_en)"), ("kill", "v(pa_kill)"), ("bias_1", "v(pa_bias_1)"),
                           ("bias_2", "v(pa_bias_2)"), ("id1", "i(vmd1)"), ("id2", "i(vmd2)"),
                           ("tr_coil", "v(pa_tr_coil)"), ("ptt_rx_n", "v(pa_ptt_rx_n)")
                           )] if kw.get("ptt_open") else
                         ["print v(pa_tx_en) v(pa_bias_en) v(pa_kill) v(pa_fault_n) v(pa_intlk_ok)",
                          "print i(vmd1) i(vmd2) v(pa_vdrain) v(pa_tr_coil) v(pa_intlk_ret) v(pa_ptt_rx_n)",
                          "print v(pa_bias_1) v(pa_bias_2) v(pa_isns_1) v(pa_bias_set)"]),
                       ".endc"])
    r = sim.run(text, bench, f"bench_pa_logic_{name}")
    return r


def main():
    text = PB.netlist()
    ok = True
    import re
    # NTC 100 k, B 4250 K at 80 C: 100k x exp(4250 (1/353.15 - 1/298.15)) = 10.86 k
    ntc80, n = re.subn(r"^(R\d+\s+PA_3V3\s+PA_NTC_HS\s+)\S+", r"\g<1>10.86k", text, flags=re.M)
    if n != 1:
        raise SystemExit("NTC line not found")
    cases = [
        ("A_all_true", True, text, "", {}),
        ("B_ptt_off", False, text, "", {"ptt": False}),
        ("C_ptt_open", False, text, "", {"ptt_open": True}),
        ("D_mcu_off", False, text, "", {"mcu_en": False}),
        ("E_ntc_80C", False, ntc80, "", {}),
        ("F_3v3_dead", False, text, "Rshort3 PA_3V3 0 0.01", {}),
        ("G_5v_dead", False, text, "Rshort5 PA_5V 0 0.01", {}),
    ]
    sel = sys.argv[1:]
    for name, tx, t, extra, kw in cases:
        if sel and not any(name.startswith(x) for x in sel):
            continue
        ptt_open = kw.get("ptt_open", False)
        r = case(t, name, tx, extra, **kw)
        lim = {}
        if tx:
            lim = {"v(pa_tx_en)": (3.0, 3.4), "v(pa_bias_en)": (3.0, 3.4), "v(pa_kill)": (None, 0.3),
                   "i(vmd1)": (1.55, 1.75) if name.startswith("A") else (None, 2.05),
                   "i(vmd2)": (1.55, 1.75) if name.startswith("A") else (None, 2.05),
                   "v(pa_tr_coil)": (None, 0.5), "v(pa_intlk_ret)": (2.5, None)}
        else:
            lim = {"v(pa_tx_en)": (None, 0.4), "v(pa_bias_1)": (None, 1.0), "v(pa_bias_2)": (None, 1.0),
                   "i(vmd1)": (None, 0.01), "i(vmd2)": (None, 0.01)}
            if name.startswith(("B", "C", "D", "E")):
                lim["v(pa_kill)"] = (7.0, None)
                lim["v(pa_tr_coil)"] = (4.5, None)
            if name.startswith(("D", "E")):
                lim["v(pa_intlk_ret)"] = (None, 0.3)
            if name.startswith("C"):
                lim["v(pa_ptt_rx_n)"] = (3.0, None)
            if name.startswith("E"):
                lim["v(pa_fault_n)"] = (None, 0.4)
        vals = {}
        log = open(r["_log"], errors="replace").read()
        import re as _re
        for m in _re.finditer(r"^(v\(\S+\)|i\(\S+\))\s*=\s*([-+0-9.eE]+)", log, _re.M):
            vals[m.group(1).lower()] = float(m.group(2))
        names = {"tx_en": "v(pa_tx_en)", "kill": "v(pa_kill)", "bias_1": "v(pa_bias_1)",
                 "bias_2": "v(pa_bias_2)", "id1": "i(vmd1)", "id2": "i(vmd2)",
                 "tr_coil": "v(pa_tr_coil)", "ptt_rx_n": "v(pa_ptt_rx_n)"}
        for k, v in r.items():
            if k in names:
                vals[names[k]] = v
        if "vod" in r:
            print(f"   info  PTT pair after unplug: A - B = {r['vod']:.3f} V")
        print(f"== case {name}")
        if r["_errors"]:
            print("   ngspice:", r["_errors"][:3])
            ok = False
        for k, (lo, hi) in lim.items():
            v = vals.get(k)
            good = v is not None and (lo is None or v >= lo) and (hi is None or v <= hi)
            ok &= good
            print(f"   {'PASS' if good else 'FAIL'}  {k:16s} = {v!s:>14}   limits [{lo}, {hi}]")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
