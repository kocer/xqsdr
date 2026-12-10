#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""S5 scenario a: power-up of both boards together.

Main board: DC input PWR_DCIN_RAW 0 -> 12 V (2 ms ramp), no USB, typical
loads (bench_power.loads "typ"), all regulator models of sheet 01 active.
PA board: PA_VIN_RAW 0 -> 13.8 V (1 ms ramp).

FPGA model (system.fpga): the user IO have the weak pull-down only
(150 uA max) until configuration is done. ASSUMPTION: configuration is
done 60 ms after FX3 RESET# rises (FX3 boot from SPI flash and the slave
SPI bitstream load; no measured value). The pins of sheet 11 then go to
their firmware levels.
PA MCU model (system.mcu): pins high impedance until 10 ms after PA_3V3
passes 2.9 V (ASSUMPTION: STM32G0 reset and firmware start). Then the
firmware sets PA_MCU_EN high, band code 30-20 m, bias PWM for 1.50 A.

Cases:
  early_ptt  main first (DC at 0.5 ms); the FPGA asserts PTT (PA_PTT_N
             low) and drives the interlock source at configuration, before
             the PA has power (PA at 95 ms). Firmware-fault case: PTT must
             not reach the PA before the interlock loop is closed, and the
             bias must wait >= 5.8 ms after PTT reaches the PA.
  pa_first   PA first (0.5 ms), main DC at 20 ms, no PTT. The PA must not
             see PTT and must not bias at any time, while the main board
             powers up and while the FPGA is not configured.
Limits:
  - PA_TX_EN, PA_BIAS_EN < 0.8 V and gate < 1.0 V (VGS(th) min 2 V,
    PD55015 data) and drain current < 20 mA before PTT reaches the PA
    with a closed interlock (DECISIONS 6.2 hardware gate).
  - PA PTT receiver output (PA_PTT_RX_N) > 2.0 V (no PTT) whenever
    PA_3V3 > 3.0 V and PTT is not asserted with a closed loop.
  - bias enable >= 5.8 ms after PTT active at the PA (gen_04_bias).
  - main PA_INTLK_IN < 0.8 V while the FPGA is not configured.
Run time: about 5-15 min per case (background).
"""
import json
import os
import sys

import system as S
sys.path.insert(0, S.SIM)
import bench_power as BP   # noqa: E402  (loads(): typical rail loads)

T_CFG_AFTER_RST = 60e-3
T_MCU_AFTER_3V3 = 10e-3
VECS = ["v(pwr_dcin_raw)", "v(3v3_d)", "v(fx3_reset_n)", "v(int_cfg)", "v(pa_ptt_n)",
        "v(pa_intlk_drv)", "v(pa_intlk_in)", "v(pa_ptt_a)", "v(pa_ptt_b)",
        "v(pb_pa_vin)", "v(pb_pa_3v3)", "v(pb_pa_5v)", "v(pb_pa_v8)", "v(int_mcu_on)",
        "v(pb_pa_mcu_en)", "v(pb_pa_intlk_ok)", "v(pb_pa_ptt_a)", "v(pb_pa_ptt_b)",
        "v(pb_pa_ptt_rx_n)", "v(pb_pa_ptt_act)", "v(pb_pa_tx_en)", "v(pb_pa_tx_dly)",
        "v(pb_pa_bias_en)", "v(pb_pa_g_1)", "v(pb_pa_g_2)", "v(pb_pa_vdrain)",
        "v(pb_pa_tr_coil)", "v(pb_pa_fault)", "i(vpbmd1)", "i(vpbmd2)"]


def bench(case, t_main, t_pa, t_end):
    mb, pb, inc, info = S.boards()
    ptt_early = case == "early_ptt"
    L = [f"Vdc PWR_DCIN_RAW 0 pwl(0 0 {t_main} 0 {t_main + 2e-3} 12)",
         "Rvbusoff VBUS 0 1k",
         BP.loads("\n".join(mb), "typ"),
         f"Vin_raw PB_PA_VIN_RAW 0 pwl(0 0 {t_pa} 0 {t_pa + 1e-3} 13.8)",
         "Rant PB_PA_ANT PB_PA_ANT_SH 50",
         # FPGA configuration timer: starts when FX3 RESET# is high
         f"Bcfgt 0 int_cfgt I = 1u/{T_CFG_AFTER_RST}*0.5*(1+tanh((V(fx3_reset_n)-2.0)/0.05))",
         "Ccfgt int_cfgt 0 1u", "Rcfgt int_cfgt 0 1g",
         "Bcfg int_cfg 0 V = 0.5*(1+tanh((V(int_cfgt)-1)/0.001))",
         # PA MCU start timer: PA_3V3 above 2.9 V for 10 ms
         f"Bmcut 0 int_mcut I = 1u/{T_MCU_AFTER_3V3}*0.5*(1+tanh((V(pb_pa_3v3)-2.9)/0.02))",
         "Cmcut int_mcut 0 1u", "Rmcut int_mcut 0 1g",
         "Bmcu int_mcu_on 0 V = 0.5*(1+tanh((V(int_mcut)-1)/0.001))"]
    L += S.cables()
    L += S.fpga({"PA_PTT_N": "dc 0" if ptt_early else "dc 1", "PA_INTLK_DRV": "dc 1",
                 "PA_RS485_DE": "dc 0", "PA_RS485_TX": "dc 1"})
    L += S.mcu(S.mcu_tx("30-20m"))
    path = os.path.join(S.OUT, f"scen_a_{case}.dat")
    L += [".options method=gear reltol=1e-3 itl4=200",
          ".control", f"tran 10u {t_end} 0 20u"] + S.wr(path, VECS) + [".endc"]
    return "\n".join(L), path


def analyse(case, path, res):
    import numpy as np
    w = S.load_wr(path)
    t = w["time"]
    g = lambda k: w[k]
    tc = lambda k, lv, rise=True, after=0.0: S.t_cross(t, g(k), lv, rise, after)
    t_3v3d = tc("v(3v3_d)", 3.13)
    t_rst = tc("v(fx3_reset_n)", 2.0)
    t_cfg = tc("v(int_cfg)", 0.5)
    t_pa3 = tc("v(pb_pa_3v3)", 3.0)
    t_mcu = tc("v(int_mcu_on)", 0.5)
    # contact closure: PA_INTLK_OK (relay pole 2, 10 k pull-down) above 10 %
    t_ok = tc("v(pb_pa_intlk_ok)", 0.33)
    t_in = tc("v(pa_intlk_in)", 2.0)
    # PA logic valid from PA_3V3 > 3.0 V. Below it the THVD1450 receiver
    # output is not driven (model: VCC < 2.8 V) and PA_PTT_RX_N has no
    # pull-up: PA_PTT_ACT can be high for a short time (reported apart).
    t_ptt = tc("v(pb_pa_ptt_act)", 1.65, after=(t_pa3 or 0) + 1e-4)
    t_txen = tc("v(pb_pa_tx_en)", 1.65)
    t_bias = tc("v(pb_pa_bias_en)", 1.65)
    t_gate = tc("v(pb_pa_g_1)", 2.0)
    t_end = t[-1]
    # window "before PTT with closed loop": until PTT_ACT rises (or end)
    t_safe = (t_ptt if t_ptt else t_end)
    idrain = np.maximum(np.abs(g("i(vpbmd1)")), np.abs(g("i(vpbmd2)")))
    gate = np.maximum(g("v(pb_pa_g_1)"), g("v(pb_pa_g_2)"))
    # PTT receiver: output must be high whenever PA_3V3 > 3.0 V and the
    # PTT is not legitimately on (before t_safe)
    m = (g("v(pb_pa_3v3)") > 3.0) & (t < t_safe)
    rx_min = float(g("v(pb_pa_ptt_rx_n)")[m].min()) if m.any() else None
    pdiff = g("v(pb_pa_ptt_a)") - g("v(pb_pa_ptt_b)")
    mcfg = t < (t_cfg if t_cfg else t_end)
    rows = [
        ("t main 3V3_D in regulation (ms)", t_3v3d and t_3v3d * 1e3, None, None, "ms"),
        ("t FX3 RESET# release (ms)", t_rst and t_rst * 1e3, None, None, "ms"),
        ("t FPGA configured (assumed +60 ms) (ms)", t_cfg and t_cfg * 1e3, None, None, "ms"),
        ("t PA_3V3 > 3.0 V (ms)", t_pa3 and t_pa3 * 1e3, None, None, "ms"),
        ("t PA MCU running (assumed +10 ms) (ms)", t_mcu and t_mcu * 1e3, None, None, "ms"),
        ("t PA interlock contact closed (OK > 10 %) (ms)", t_ok and t_ok * 1e3, None, None, "ms"),
        ("t main PA_INTLK_IN high (ms)", t_in and t_in * 1e3, None, None, "ms"),
        ("t PTT active at PA (ms)", t_ptt and t_ptt * 1e3, None, None, "ms"),
        ("t PA_TX_EN (ms)", t_txen and t_txen * 1e3, None, None, "ms"),
        ("t PA_BIAS_EN (ms)", t_bias and t_bias * 1e3, None, None, "ms"),
        ("PA_TX_EN max before PTT at PA", S.win(t, g("v(pb_pa_tx_en)"), 0, t_safe), None, 0.8, "V"),
        ("PA_BIAS_EN max before PTT at PA", S.win(t, g("v(pb_pa_bias_en)"), 0, t_safe), None, 0.8, "V"),
        ("gate max before PTT at PA", S.win(t, gate, 0, t_safe), None, 1.0, "V"),
        ("drain current max before PTT at PA", S.win(t, idrain, 0, t_safe), None, 0.02, "A"),
        ("PA_VDRAIN max before PTT at PA", S.win(t, g("v(pb_pa_vdrain)"), 0, t_safe), None, 1.0, "V"),
        ("PA_PTT_RX_N min (PA_3V3 up, no PTT)", rx_min, 2.0, None, "V"),
        ("PA_PTT_ACT max before PTT (PA_3V3 > 3.0 V)",
         S.win(t, np.where(g("v(pb_pa_3v3)") > 3.0, g("v(pb_pa_ptt_act)"), 0.0), 0,
               t_safe - 1e-6 if t_ptt else t_end), None, 0.8, "V"),
        ("main PA_INTLK_IN max, FPGA unconfigured", S.win(t, g("v(pa_intlk_in)"), 0,
                                                          (t_cfg or t_end) - 0.2e-3), None, 0.8, "V"),
        ("PTT A-B at PA min, FPGA unconfigured", S.win(t, pdiff, 0, (t_cfg or t_end) - 0.2e-3, "min"),
         None, None, "V"),
        ("PA_PTT_ACT max while PA_3V3 1.0-3.0 V (glitch)",
         S.win(t, np.where((g("v(pb_pa_3v3)") > 1.0) & (g("v(pb_pa_3v3)") < 3.0),
                           g("v(pb_pa_ptt_act)"), 0.0), 0, t_end), None, None, "V"),
        ("PA_FAULT at the end", float(g("v(pb_pa_fault)")[-1]), None, 0.8, "V"),
        ("PA rails min before PA power (model artifact)",
         S.win(t, g("v(pb_pa_3v3)"), 0, (t_pa3 or t_end), "min"), None, None, "V"),
    ]
    if case == "early_ptt":
        rows += [
            ("PTT at PA after interlock closed (ms)",
             (t_ptt - t_ok) * 1e3 if (t_ptt and t_ok) else None, 0.0, None, "ms"),
            ("bias enable after PTT at PA (ms)",
             (t_bias - t_ptt) * 1e3 if (t_bias and t_ptt) else None, 5.8, None, "ms"),
            ("gate > 2 V after PTT at PA (ms)",
             (t_gate - t_ptt) * 1e3 if (t_gate and t_ptt) else None, 5.8, None, "ms"),
            ("gate peak, PTT at PA to bias enable (V)",
             S.win(t, gate, t_ptt or 0, (t_bias or t_end) - 1e-6), None, 2.0, "V"),
            ("drain current max, PTT at PA to bias enable (A)",
             S.win(t, idrain, t_ptt or 0, (t_bias or t_end) - 1e-6), None, 0.02, "A"),
        ]
    else:
        rows += [("PTT never active at PA (t_ptt is None)", 0.0 if t_ptt is None else 1.0, 0.0, 0.0, ""),
                 ("bias never enabled", 0.0 if t_bias is None else 1.0, 0.0, 0.0, "")]
    rows.append(("ngspice run time", res["_runtime_s"], None, None, "s"))
    if res["_errors"]:
        print("   ngspice:", res["_errors"][:3])
    return S.report(rows, f"scenario a, {case}")


CASES = {"early_ptt": (0.5e-3, 95e-3, 135e-3), "pa_first": (20e-3, 0.5e-3, 125e-3)}

if __name__ == "__main__":
    cases = sys.argv[1:] or list(CASES)
    ok = True
    allres = {}
    for c in cases:
        tm, tp, te = CASES[c]
        b, path = bench(c, tm, tp, te)
        res = S.run(f"scen_a_{c}", b, rails=None)
        good, rows = analyse(c, path, res)
        ok &= good and not res["_errors"]
        allres[c] = {"rows": rows, "runtime_s": res["_runtime_s"], "errors": res["_errors"][:3]}
    json.dump(allres, open(os.path.join(S.OUT, "scen_a.json"), "w"), indent=1)
    sys.exit(0 if ok else 1)
