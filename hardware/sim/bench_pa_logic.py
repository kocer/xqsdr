#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: hardware enable gate of the PA board (DC operating points).

PA_TX_EN = PTT active AND PA_INTLK_OK AND PA_MCU_EN AND PA_FAULT_N;
PA_BIAS_EN = PA_TX_EN AND drain power-good; PA_KILL = NOT PA_BIAS_EN.
Cases (CONNECTIONS.md 6, DECISIONS.md 6):
  A all conditions true          -> TX on, bias on, 1.50 A per device,
                                    T/R relay in TX, interlock loop closed
  B PTT not active (A > B)       -> TX off, drain switch off, Id 0
  C PTT cable open (no driver)   -> receiver fail-safe HIGH -> TX off
                                    (power-up transient, 3 ms: the DC
                                    operating point of the open pair does
                                    not converge)
  D MCU enable low               -> TX off, interlock loop open
                                    (transient: transmit state, MCU
                                    enable low at 1 ms, read at 8 ms)
  E heat-sink NTC at 80 C        -> fault latch set -> TX off, loop open
  F PA_3V3 shorted (logic dead)  -> KILL high from PA_V8 -> Id 0
  G PA_5V and PA_3V3 shorted     -> Id 0 (INA240 dead: servo would run
                                    the gate up; the kill holds it)
    F and G are transients: the operating point of case A (all true,
    bias on) first, then a switch (10 mohm) shorts the rail at 1 ms;
    the values are read at 8 ms. A DC operating point with the short
    in place does not converge (gmin and source stepping fail) and the
    transient-OP fallback of ngspice returned a state that had not
    settled (67 A in the 220 uF input capacitor), so its values meant
    nothing (2026-12-10).
  H band code 0 (no filter), PTT -> TX_EN on (relays, drain), bias held
                                    off by the valid-band term (Y0)
  I heat-sink NTC open           -> open-sensor trip: fault latch set ->
                                    TX off (an open NTC reads coldest)
  J band change during TX        -> transient: code 3 (60-40 m) -> 7 (6 m)
                                    at 2 ms with PTT on: the 74HC237
                                    latch keeps the 60-40 m relays, the
                                    bias stays on; PTT off at 10 ms: the
                                    new code then moves the relays
Loop check: resistance between PA_INTLK_SRC and PA_INTLK_RET through the
relay contact (main-board source 3.3 V / 470 ohm, return 470 ohm + 10 k).
"""
import sys

import sim
import pa_bench as PB


def case(text, name, tx_expected, extra="", ns=None, **kw):
    band = kw.pop("band", "60-40m")
    wk = {k: v for k, v in kw.items() if k not in ("ptt_open", "short", "mcu_drop")}
    if kw.get("ptt_open"):
        wk["ptt"] = False
    w = PB.world(band, **wk)
    analysis = "op"
    post_opts = ""
    short = kw.pop("short", None)
    mcu_drop = kw.pop("mcu_drop", False)
    wk.pop("short", None)
    T_END = 3e-3
    if short:
        # good operating point (case A), then the rail short at 1 ms
        T_END = 8e-3
        extra = (f"Vshort_c int_shc 0 PWL(0 0 1m 0 1.001m 1)\n"
                 f"Sshort {short} 0 int_shc 0 SWSHORT\n"
                 ".model SWSHORT SW(VT=0.5 VH=0.1 RON=0.01 ROFF=1e9)")
        analysis = "tran 2u 8m 0 20u\nrun"
        # Looser tolerances for this transient only (the check reads DC
        # end values): with reltol 1e-4 the time step collapsed at the
        # drain-switch turn-off (node int_dm2, about 1-1.3 ms after the
        # short) in F or G, depending on the step limit.
        post_opts = ".options reltol=1e-3 abstol=1e-8"     # after PB.opts(): the last one counts
        tx_expected = True          # start values: the transmit state
    if mcu_drop:
        # case D as a transient (the DC operating point with PTT on and the
        # MCU enable low stopped converging on 2026-12-11): transmit state
        # first, MCU enable low at 1 ms, values at 8 ms (relays released)
        T_END = 8e-3
        w = PB.world(band, mcu_pwl="0 3.3 1m 3.3 1.001m 0")
        analysis = "tran 2u 8m 0 20u\nrun"
        post_opts = ".options reltol=1e-3 abstol=1e-8"
        tx_expected = True
    if kw.get("ptt_open"):
        # Power-up with the cable unplugged (10 Mohm instead of the driver):
        # the operating point of the open pair does not converge, so this case
        # is a transient from zero (uic) over 3 ms (all rails up after 1 ms).
        w = PB.world("60-40m", ptt_open=True)
        analysis = "tran 1u 3m uic\nrun"
    bench = "\n".join([w, PB.load_r(50), "Rrf RF_HF_TX_OUT 0 50", extra,
                       PB.opts(), post_opts, PB.nodeset(tx=tx_expected, band=band, **(ns or {})),
                       ".control", analysis,
                       *([f"meas tran {n} find {e} at={T_END - 0.01e-3:.6g}" for n, e in
                          (("tx_en", "v(pa_tx_en)"), ("kill", "v(pa_kill)"), ("bias_1", "v(pa_bias_1)"),
                           ("bias_2", "v(pa_bias_2)"), ("id1", "i(vmd1)"), ("id2", "i(vmd2)"),
                           ("tr_coil", "v(pa_tr_coil)"), ("ptt_rx_n", "v(pa_ptt_rx_n)"),
                           ("intlk_ret", "v(pa_intlk_ret)"), ("fault_n", "v(pa_fault_n)")
                           )] + ([f"meas tran id_before find i(vmd1) at=0.9m",
                                  f"meas tran id1_pk max i(vmd1) from=1m to={T_END:.6g}",
                                  "meas tran t_kill when i(vmd1)=0.1 fall=1 td=1m"] if short else [])
                         if (kw.get("ptt_open") or short or mcu_drop) else
                         ["print v(pa_tx_en) v(pa_bias_en) v(pa_kill) v(pa_fault_n) v(pa_intlk_ok)",
                          "print i(vmd1) i(vmd2) v(pa_vdrain) v(pa_tr_coil) v(pa_intlk_ret) v(pa_ptt_rx_n)",
                          "print v(pa_bias_1) v(pa_bias_2) v(pa_isns_1) v(pa_bias_set)"]),
                       ".endc"])
    r = sim.run(text, bench, f"bench_pa_logic_{name}")
    return r


def band_change(text):
    """Case J: band code 3 -> 7 at 2 ms during transmit, PTT off at 10 ms."""
    w = PB.world("60-40m", ptt_pwl="0 1 10m 1 10.01m 0")
    # code 3 = A 1, B 1, C 0 -> code 7 = A 1, B 1, C 1: only bit C changes
    import re
    w, n = re.subn(r"^Vband2 int_band2 0 dc \S+$", "Vband2 int_band2 0 PWL(0 0 2m 0 2.001m 3.3)", w,
                   flags=re.M)
    if n != 1:
        raise SystemExit("band source not found")
    # reltol 1e-3 as in F/G: the time step collapsed at the drain-switch
    # turn-off after PTT off (node int_dm1, 11.03 ms) with reltol 1e-4.
    bench = "\n".join([w, PB.load_r(50), "Rrf RF_HF_TX_OUT 0 50", PB.opts(),
                       ".options reltol=1e-3 abstol=1e-8",
                       PB.nodeset(tx=True, band="60-40m"), ".tran 5u 16m 0 20u",
                       ".control", "run",
                       "meas tran coil6040_max max v(pa_lpf_coil_6040) from=0 to=9.9m",
                       "meas tran coil6_min min v(pa_lpf_coil_6) from=0 to=9.9m",
                       "meas tran y7_max max v(pa_band_y7) from=0 to=9.9m",
                       "meas tran id1_min min i(vmd1) from=3m to=9.9m",
                       "meas tran biasen_min min v(pa_bias_en) from=0 to=9.9m",
                       "meas tran coil6040_end find v(pa_lpf_coil_6040) at=15.9m",
                       "meas tran coil6_end find v(pa_lpf_coil_6) at=15.9m",
                       "meas tran id1_end find i(vmd1) at=15.9m",
                       ".endc"])
    return sim.run(text, bench, "bench_pa_logic_J_band_change", timeout=3000)


def main():
    text = PB.netlist()
    ok = True
    import re
    # NTC 100 k, B 4250 K at 80 C: 100k x exp(4250 (1/353.15 - 1/298.15)) = 10.86 k
    ntc80, n = re.subn(r"^(R\d+\s+PA_3V3\s+PA_NTC_HS\s+)\S+", r"\g<1>10.86k", text, flags=re.M)
    if n != 1:
        raise SystemExit("NTC line not found")
    ntc_open, n = re.subn(r"^(R\d+\s+PA_3V3\s+PA_NTC_HS\s+)\S+", r"\g<1>1e12", text, flags=re.M)
    if n != 1:
        raise SystemExit("NTC line not found")
    cases = [
        ("A_all_true", True, text, "", {}),
        ("B_ptt_off", False, text, "", {"ptt": False}),
        ("C_ptt_open", False, text, "", {"ptt_open": True}),
        ("D_mcu_off", False, text, "", {"mcu_drop": True}),
        ("E_ntc_80C", False, ntc80, "", {}),
        ("F_3v3_dead", False, text, "", {"short": "PA_3V3"}),
        ("G_5v_dead", False, text, "", {"short": "PA_5V"}),
        ("H_band0", True, text, "", {"band": None}),
        ("I_ntc_open", False, ntc_open, "", {}),
    ]
    sel = sys.argv[1:]
    for name, tx, t, extra, kw in cases:
        if sel and not any(name.startswith(x) for x in sel):
            continue
        ptt_open = kw.get("ptt_open", False)
        r = case(t, name, tx, extra, **kw)
        lim = {}
        if name.startswith("H"):
            # TX_EN on (relays, drain switch), bias held off by code 0
            lim = {"v(pa_tx_en)": (3.0, 3.4), "v(pa_bias_en)": (None, 0.4), "v(pa_kill)": (7.0, None),
                   "i(vmd1)": (None, 0.01), "i(vmd2)": (None, 0.01), "v(pa_tr_coil)": (None, 0.5)}
        elif tx:
            lim = {"v(pa_tx_en)": (3.0, 3.4), "v(pa_bias_en)": (3.0, 3.4), "v(pa_kill)": (None, 0.3),
                   "i(vmd1)": (1.40, 1.60) if name.startswith("A") else (None, 2.05),
                   "i(vmd2)": (1.40, 1.60) if name.startswith("A") else (None, 2.05),
                   "v(pa_tr_coil)": (None, 0.5), "v(pa_intlk_ret)": (2.5, None)}
        else:
            lim = {"v(pa_tx_en)": (None, 0.4), "v(pa_bias_1)": (None, 1.0), "v(pa_bias_2)": (None, 1.0),
                   "i(vmd1)": (None, 0.01), "i(vmd2)": (None, 0.01)}
            if name.startswith(("B", "C", "D", "E", "I")):
                lim["v(pa_kill)"] = (7.0, None)
                lim["v(pa_tr_coil)"] = (4.5, None)
            if name.startswith(("D", "E", "I")):
                lim["v(pa_intlk_ret)"] = (None, 0.3)
            if name.startswith("C"):
                lim["v(pa_ptt_rx_n)"] = (3.0, None)
            if name.startswith(("E", "I")):
                lim["v(pa_fault_n)"] = (None, 0.4)
        vals = {}
        log = open(r["_log"], errors="replace").read()
        import re as _re
        for m in _re.finditer(r"^(v\(\S+\)|i\(\S+\))\s*=\s*([-+0-9.eE]+)", log, _re.M):
            vals[m.group(1).lower()] = float(m.group(2))
        names = {"tx_en": "v(pa_tx_en)", "kill": "v(pa_kill)", "bias_1": "v(pa_bias_1)",
                 "bias_2": "v(pa_bias_2)", "id1": "i(vmd1)", "id2": "i(vmd2)",
                 "tr_coil": "v(pa_tr_coil)", "ptt_rx_n": "v(pa_ptt_rx_n)",
                 "intlk_ret": "v(pa_intlk_ret)", "fault_n": "v(pa_fault_n)"}
        for k, v in r.items():
            if k in names:
                vals[names[k]] = v
        if "id_before" in r:
            print(f"   info  before the short: Id {r.get('id_before')} A; after: peak "
                  f"{r.get('id1_pk')} A, Id < 0.1 A at {(r.get('t_kill') or 0) * 1e3 - 1:.3f} ms "
                  f"after the short; PA_KILL {r.get('kill')} V")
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
    if not sel or any("J".startswith(x[:1]) for x in sel):
        r = band_change(text)
        ok &= sim.check(r, {"coil6040_max": (None, 0.5), "coil6_min": (4.5, None),
                            "y7_max": (None, 0.4), "biasen_min": (3.0, None),
                            "id1_min": (1.40, 1.60), "coil6040_end": (4.5, None),
                            "coil6_end": (None, 0.5), "id1_end": (None, 0.01)},
                        "case J_band_change (code 3 -> 7 at 2 ms during TX, PTT off at 10 ms)")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
