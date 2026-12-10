#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""S5 scenarios c, d1, d2, e (control timing, no RF carrier).

Both boards and the cables (system.world). Main-board rails are stub
sources that ramp with the PA supply (0.2-1.2 ms); FPGA configured at
2 ms (interlock source high); PA MCU running at 3 ms (PA_MCU_EN, band
30-20 m, bias PWM 1.50 A per device). The interlock relay closes about
4 ms later.

Cases (the PTT and the faults come from the FPGA pins and the cable):
  tr          c: RS-485 frame (8 bits, 1 Mbit/s) at 8 ms; PTT on at 10 ms
              (ADCB_SEL high at the same time), off at 55 ms; end 70 ms.
  unplug      d1: PTT on at 10 ms; at 50 ms the RJ45 opens at the PA end
              (all 8 conductors and the shield; the coax links and their
              shields stay connected); end 60 ms.
  vin_open    d2: PTT on at 10 ms; at 50 ms the PA supply opens (lead
              off; the board discharges into its own load); end 70 ms.
  vin_short   d2: as vin_open, but the PA input is pulled to 0 V through
              0.1 ohm (supply crowbar / short on the lead).
  gnd         e: as tr, with the PA ground offset of scen_e_ground.py
              (worst case: PA negative lead open) in series with every
              cable conductor (int_gpa).
Limits (DECISIONS 6.2, gen_04_bias, gen_06_tr_cpl, G6S 4 ms):
  bias enable >= 5.8 ms after PTT; T/R relay closed before the bias;
  PTT off: bias off < 0.1 ms (kill tau 3.3 us), drain current < 10 %
  before the T/R contact moves (no hot switching); RX path closed
  (T/R NC contact) <= 10 ms after PTT off (ASSUMED limit); fault cases:
  bias off and drain current < 10 % within 1 ms (ASSUMED limit) and
  before the T/R relay releases.
"""
import json
import os
import sys

import numpy as np

import system as S

VECS = ["v(pa_ptt_n)", "v(pa_intlk_in)", "v(pa_ptt_a)", "v(pa_ptt_b)",
        "v(pa_rs485_tx)", "v(pa_rs485_de)", "v(adcb_sel)", "v(adcb_k_h)", "v(adcb_k_l)",
        "v(pb_pa_vin)", "v(pb_pa_3v3)", "v(pb_pa_5v)", "v(pb_pa_v8)",
        "v(pb_pa_mcu_en)", "v(pb_pa_intlk_ok)", "v(pb_pa_ptt_a)", "v(pb_pa_ptt_b)",
        "v(pb_pa_ptt_rx_n)", "v(pb_pa_ptt_act)", "v(pb_pa_tx_en)", "v(pb_pa_tx_dly)",
        "v(pb_pa_bias_en)", "v(pb_pa_kill)", "v(pb_pa_g_1)", "v(pb_pa_g_2)",
        "v(pb_pa_vdrain)", "v(pb_pa_v8_drv)", "v(pb_pa_tr_coil)", "v(pb_pa_fault)",
        "v(pb_pa_rs485_rx)", "v(int_gpa)", "v(xpbk6001.int_k)", "v(xpbk7001.int_k)",
        "i(vpbmd1)", "i(vpbmd2)", "i(vin_raw)"]

T_ON, T_FRAME = 10e-3, 8e-3


def frame_pwl(t0, bits, tb=1e-6):
    """RS-485 data and DE from the FPGA: DE high 2 bit times before the
    first bit to 2 after the last; idle (1) outside."""
    d = [f"0 1 {t0} 1"]
    t = t0 + 2 * tb
    for b in bits:
        d.append(f"{t + 1e-9:.9g} {b} {t + tb:.9g} {b}")
        t += tb
    d.append(f"{t + 1e-9:.9g} 1")
    de = f"0 0 {t0} 0 {t0 + 1e-9:.9g} 1 {t + 2 * tb:.9g} 1 {t + 2 * tb + 1e-9:.9g} 0"
    return " ".join(d), de, t0 + 2 * tb


BITS = [0, 1, 0, 1, 0, 0, 1, 1, 0, 1]     # start bit, 0xCA LSB first, stop bit


def bench(case):
    t_off = {"tr": 55e-3, "gnd": 55e-3}.get(case)
    t_f = 50e-3
    t_end = {"tr": 70e-3, "gnd": 70e-3, "unplug": 60e-3}.get(case, 70e-3)
    ptt = f"0 1 {T_ON} 1 {T_ON + 1e-6} 0" + (f" {t_off} 0 {t_off + 1e-6} 1" if t_off else "")
    adcb = f"0 0 {T_ON} 0 {T_ON + 1e-6} 1" + (f" {t_off} 1 {t_off + 1e-6} 0" if t_off else "")
    kw = {}
    extra = []
    if case == "unplug":
        kw["plug"] = "int_plug"
        extra.append(f"Vplug int_plug 0 pwl(0 1 {t_f} 1 {t_f + 1e-6} 0)")
    if case in ("vin_open", "vin_short"):
        g_off = "1e-9" if case == "vin_open" else "10"
        kw["vin"] = "Vin_raw int_vsrc 0 pwl(0 0 0.2m 0 1.2m 13.8)"
        extra += [f"Vsw int_sw 0 pwl(0 1 {t_f} 1 {t_f + 10e-6} 0)",
                  # supply lead: 20 mohm closed, open after t_f
                  "Bvsw int_vsrc PB_PA_VIN_RAW I = V(int_vsrc,PB_PA_VIN_RAW)*(50*V(int_sw) + 1e-9)",
                  f"Bvsh PB_PA_VIN_RAW 0 I = V(PB_PA_VIN_RAW)*(1-V(int_sw))*{g_off}"]
    if case == "gnd":
        kw["gpa_src"] = gnd_source()
    L = S.world(band="30-20m", ptt=ptt, adcb=adcb, **kw)
    # RS-485 frame from the main board (FPGA drives D and DE)
    d, de, tfirst = frame_pwl(T_FRAME, BITS)
    L = [x for x in L if not x.startswith(("Vlv_pa_rs485_tx", "Vlv_pa_rs485_de"))]
    L += [f"Vlv_pa_rs485_tx int_lv_pa_rs485_tx 0 PWL({d})",
          f"Vlv_pa_rs485_de int_lv_pa_rs485_de 0 PWL({de})"]
    L += extra
    path = os.path.join(S.OUT, f"scen_c_{case}.dat")
    L += [".options method=gear reltol=1e-3 abstol=1e-9 itl4=200",
          ".control", f"tran 1u {t_end} 0 10u"] + S.wr(path, VECS) + [".endc"]
    return "\n".join(L), path, t_off, t_f, tfirst


def gnd_source():
    """PA ground offset for case gnd: an independent source (a source that
    follows i(vin_raw) with its derivative made a loop through the cable
    receivers and stopped the solver at the PTT edge, timestep too small).
    Value: the lead_open DC offset of scen_e_ground.py (R_ic x 3.35 A),
    plus a 1.0 V, 3 us pulse after each PTT edge: about 6 x the computed
    inductive spike (155 mV), as a margin test."""
    g = json.load(open(os.path.join(S.OUT, "scen_e_gpa.json")))
    dc = g["network"]["lead_open"]["dv_dc_mV"] * 1e-3
    pts = [(0, 0), (5e-3, 0), (5.1e-3, dc)]
    for te in (T_ON, 55e-3):
        pts += [(te + 1e-6, dc), (te + 2.5e-6, dc + 1.0), (te + 4e-6, dc)]
    pts.append((1.0, dc))
    return "Vgpa int_gpa 0 pwl(" + " ".join(f"{a:.9g} {b:.6g}" for a, b in pts) + ")"


def analyse(case, path, res, t_off, t_f, tfirst):
    w = S.load_wr(path)
    t = w["time"]
    g = w.__getitem__
    tc = lambda k, lv, rise=True, after=0.0: S.t_cross(t, g(k), lv, rise, after)
    idr = g("i(vpbmd1)") + g("i(vpbmd2)")
    k_tr, k_il = g("v(xpbk6001.int_k)"), g("v(xpbk7001.int_k)")
    rows = []
    t_ok = tc("v(pb_pa_intlk_ok)", 1.65)
    t_ptt = tc("v(pb_pa_ptt_rx_n)", 1.65, rise=False, after=T_ON - 1e-6)
    t_txen = tc("v(pb_pa_tx_en)", 1.65, after=T_ON - 1e-6)
    t_trc = S.t_cross(t, k_tr, 0.5, True, T_ON - 1e-6)
    t_bias = tc("v(pb_pa_bias_en)", 1.65, after=T_ON - 1e-6)
    t_g2 = tc("v(pb_pa_g_1)", 2.0, after=T_ON - 1e-6)
    i_ss = S.win(t, idr, (t_f or t_off) - 2e-3, (t_f or t_off) - 1e-4, "mean")
    t_i90 = S.t_cross(t, idr, 0.9 * 2 * 1.5, True, T_ON)
    kcoil = g("v(adcb_k_h)") - g("v(adcb_k_l)")
    t_k401 = S.t_cross(t, kcoil, 2.5, True, T_ON - 1e-6)
    rows += [
        ("interlock contact closed (ms)", t_ok and t_ok * 1e3, None, 9.0, "ms"),
        ("PTT on -> PA receiver low (us)", t_ptt and (t_ptt - T_ON) * 1e6, None, 10.0, "us"),
        ("PTT on -> PA_TX_EN (us)", t_txen and (t_txen - T_ON) * 1e6, None, 20.0, "us"),
        ("PTT on -> T/R contact closed (ms)", t_trc and (t_trc - T_ON) * 1e3, None, 4.05, "ms"),
        ("PTT on -> bias enable (ms)", t_bias and (t_bias - T_ON) * 1e3, 5.8, None, "ms"),
        ("T/R closed -> bias enable margin (ms)",
         (t_bias - t_trc) * 1e3 if (t_bias and t_trc) else None, 0.0, None, "ms"),
        ("PTT on -> gate > 2 V (ms)", t_g2 and (t_g2 - T_ON) * 1e3, 5.8, None, "ms"),
        ("gate peak, PTT on to bias enable (V)",
         S.win(t, np.maximum(g("v(pb_pa_g_1)"), g("v(pb_pa_g_2)")), T_ON, (t_bias or T_ON) - 1e-6),
         None, 2.0, "V"),
        ("drain current max, PTT on to bias enable (A)",
         S.win(t, idr, T_ON, (t_bias or T_ON) - 1e-6), None, 0.02, "A"),
        ("PA_V8 min at PTT on (driver switch inrush) (V)",
         S.win(t, g("v(pb_pa_v8)"), T_ON, T_ON + 2e-3, "min"), None, None, "V"),
        ("PA supply current peak at PTT on (A)",
         S.win(t, -g("i(vin_raw)"), T_ON, T_ON + 2e-3), None, None, "A"),
        ("PTT on -> drain current 90 % of 3.0 A (ms)", t_i90 and (t_i90 - T_ON) * 1e3, None, 50.0, "ms"),
        ("drain current, steady (A)", i_ss, 2.7, 3.3, "A"),
        ("K401 coil on after PTT (ms; model has no operate time)",
         t_k401 and (t_k401 - T_ON) * 1e3, None, None, "ms"),
        ("main PA_INTLK_IN during TX (min)",
         S.win(t, g("v(pa_intlk_in)"), T_ON, (t_f or t_off) - 1e-5, "min"), 2.0, None, "V"),
    ]
    if case in ("tr", "gnd"):
        # RS-485 frame at the PA receiver: sample the bit centres
        tb = 1e-6
        rx = g("v(pb_pa_rs485_rx)")
        errs, lo_max, hi_min = 0, 0.0, 3.3
        for k, b in enumerate(BITS):
            tc_ = tfirst + (k + 0.5) * tb
            v = float(np.interp(tc_, t, rx))
            if b:
                hi_min = min(hi_min, v)
            else:
                lo_max = max(lo_max, v)
            errs += (v > 1.65) != bool(b)
        rows += [("RS-485 bit errors at PA (10 bits)", float(errs), 0.0, 0.0, ""),
                 ("RS-485 PA RX low level max", lo_max, None, 0.8, "V"),
                 ("RS-485 PA RX high level min", hi_min, 2.0, None, "V")]
        t_boff = tc("v(pb_pa_bias_en)", 1.65, rise=False, after=t_off)
        t_goff = tc("v(pb_pa_g_1)", 1.0, rise=False, after=t_off)
        t_i10 = S.t_cross(t, idr, 0.1 * i_ss, False, t_off) if i_ss else None
        t_tro = S.t_cross(t, k_tr, 0.5, False, t_off)
        t_vd = tc("v(pb_pa_vdrain)", 1.0, rise=False, after=t_off)
        t_k401o = S.t_cross(t, kcoil, 2.5, False, t_off)
        rows += [
            ("PTT off -> bias enable low (us)", t_boff and (t_boff - t_off) * 1e6, None, 100.0, "us"),
            ("PTT off -> gate < 1 V (us)", t_goff and (t_goff - t_off) * 1e6, None, 100.0, "us"),
            ("PTT off -> drain current < 10 % (us)", t_i10 and (t_i10 - t_off) * 1e6, None, 100.0, "us"),
            ("PTT off -> T/R contact released (ms)", t_tro and (t_tro - t_off) * 1e3, None, 10.0, "ms"),
            ("current < 10 % before T/R moves, margin (ms)",
             (t_tro - t_i10) * 1e3 if (t_tro and t_i10) else None, 0.0, None, "ms"),
            ("PTT off -> drain supply < 1 V (ms)", t_vd and (t_vd - t_off) * 1e3, None, None, "ms"),
            ("PTT off -> K401 released (ms)", t_k401o and (t_k401o - t_off) * 1e3, None, None, "ms"),
            ("RX path recovery = T/R NC closed (ms)", t_tro and (t_tro - t_off) * 1e3, None, 10.0, "ms"),
        ]
    if case == "gnd":
        rows += [("PA ground offset max (mV)", S.win(t, np.abs(g("v(int_gpa)")), 0, t[-1]) * 1e3,
                  None, None, "mV")]
    if case in ("unplug", "vin_open", "vin_short"):
        t_boff = tc("v(pb_pa_bias_en)", 1.65, rise=False, after=t_f)
        t_goff = tc("v(pb_pa_g_1)", 1.0, rise=False, after=t_f)
        t_i10 = S.t_cross(t, idr, 0.1 * i_ss, False, t_f) if i_ss else None
        t_tro = S.t_cross(t, k_tr, 0.5, False, t_f)
        t_txo = tc("v(pb_pa_tx_en)", 1.65, rise=False, after=t_f)
        t_rxh = tc("v(pb_pa_ptt_rx_n)", 1.65, rise=True, after=t_f)
        rows += [
            ("fault -> PA PTT receiver high (us)", t_rxh and (t_rxh - t_f) * 1e6, None, None, "us"),
            ("fault -> PA_TX_EN low (us)", t_txo and (t_txo - t_f) * 1e6, None, None, "us"),
            ("fault -> bias enable low (us)", t_boff and (t_boff - t_f) * 1e6, None, 1000.0, "us"),
            ("fault -> gate < 1 V (us)", t_goff and (t_goff - t_f) * 1e6, None, 1000.0, "us"),
            ("fault -> drain current < 10 % (us)", t_i10 and (t_i10 - t_f) * 1e6, None, 1000.0, "us"),
            ("fault -> T/R contact released (ms)", t_tro and (t_tro - t_f) * 1e3, None, None, "ms"),
            ("current < 10 % before T/R moves, margin (ms)",
             (t_tro - t_i10) * 1e3 if (t_tro and t_i10) else None, 0.0, None, "ms"),
            ("drain current max after fault (A)", S.win(t, idr, t_f, t[-1]), None, 3.5, "A"),
            ("gate max after fault (V)", S.win(t, np.maximum(g("v(pb_pa_g_1)"), g("v(pb_pa_g_2)")),
                                                t_f + 2e-3, t[-1]), None, 2.0, "V"),
        ]
        if case == "unplug":
            t_il = tc("v(pa_intlk_in)", 0.8, rise=False, after=t_f)
            rows.append(("fault -> main PA_INTLK_IN low (us)", t_il and (t_il - t_f) * 1e6,
                         None, 100.0, "us"))
        else:
            for k, lab in (("v(pb_pa_3v3)", "PA_3V3"), ("v(pb_pa_v8)", "PA_V8"),
                           ("v(pb_pa_vin)", "PA_VIN")):
                tt = tc(k, 0.5 * w[k][int(np.searchsorted(t, t_f)) - 1], rise=False, after=t_f)
                rows.append((f"fault -> {lab} at 50 % (ms)", tt and (tt - t_f) * 1e3,
                             None, None, "ms"))
            t_il = tc("v(pa_intlk_in)", 0.8, rise=False, after=t_f)
            rows.append(("fault -> main PA_INTLK_IN low (ms)", t_il and (t_il - t_f) * 1e3,
                         None, None, "ms"))
            rows.append(("PA_VIN min after fault (reverse) (V)", S.win(t, g("v(pb_pa_vin)"), t_f, t[-1], "min"),
                         -0.5, None, "V"))
    rows.append(("ngspice run time", res["_runtime_s"], None, None, "s"))
    if res["_errors"]:
        print("   ngspice:", res["_errors"][:3])
    return S.report(rows, f"scenario {case}")


if __name__ == "__main__":
    cases = sys.argv[1:] or ["tr", "unplug", "vin_open", "vin_short"]
    ok = True
    p = os.path.join(S.OUT, "scen_c.json")
    allres = json.load(open(p)) if os.path.exists(p) else {}
    for c in cases:
        b, path, t_off, t_f, tfirst = bench(c)
        res = S.run(f"scen_c_{c}", b, rails=S.MAIN_RAILS, ramp=(0.2e-3, 1.2e-3))
        try:
            good, rows = analyse(c, path, res, t_off, t_f if c not in ("tr", "gnd") else None, tfirst)
        except Exception as e:      # no data: report the ngspice errors
            print(f"== scenario {c}: analysis failed: {e!r}; ngspice: {res['_errors'][:3]}")
            good, rows = False, []
        ok &= good and not res["_errors"]
        allres[c] = {"rows": rows, "runtime_s": res["_runtime_s"], "errors": res["_errors"][:3]}
        json.dump(allres, open(p, "w"), indent=1)
    sys.exit(0 if ok else 1)
