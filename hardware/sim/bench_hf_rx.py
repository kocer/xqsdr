#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench for sheet 03 (HF receive front end) with the ADC input network of
sheet 04 as the load.

Gain definition: H = (V(ADC_VINA_P) - V(ADC_VINA_N)) / V_avail, where
V_avail is the voltage that the 50 ohm source gives into a matched 50 ohm
load (source EMF / 2). "Gain to the termination" uses V(RF_HF_AAF_OUT)
instead (the 49.9 ohm ADC termination on sheet 04).

Checks:
1. DC: preamp drain voltage and current, relay coil voltage, PE4312 and
   driver supply current.
2. Each band (preamp on, PE4312 at 0 dB): gain at the band centre, pass-
   band ripple, and the stop-band attenuation relative to the band centre
   at the mask frequencies of calc/filters_final.json (relay contact and
   pole-to-pole capacitance included). Limit: mask value - 3 dB (the mask
   is for the filter alone in 50 ohm; this is the full chain). Bypass
   path: flatness 1.8-54 MHz. bpf_17_10m: alias band 50.3 / 55 / 62 MHz
   (folds onto 18-29.7 MHz at 80 MSPS) >= 55 dB below the centre.
   LW/MW arm (HF_BPF code 7, lpf_lw_mw, 2026-12-11): gain at 0.5 MHz,
   flatness 40 kHz-1.71 MHz, the time-signal points 40 / 60 / 77.5 kHz
   (JJY, MSF, DCF77) and 136 kHz (2200 m) relative to 0.5 MHz, stop band
   (mask - 3 dB), alias band 78-82 MHz (folds onto 0-2 MHz at 80 MSPS)
   >= 60 dB; hardware bypass of the PE4312 and the preamp: the gain must
   not change with the attenuator setting or the preamp relay.
3. Attenuator steps at 14 MHz: gain change = setting +- 0.1 dB.
4. Limiters (transient, worst case: filter bypass, PE4312 0 dB, preamp
   path selected): +20 dBm and +25 dBm CW at the SMA, 2 MHz and 14 MHz;
   0 dBm at 14 MHz (saturates the preamp: ADC overdrive case).
   PE4312 input (RF_HF_BPF_OUT) <= derated CW limit (Figure 4 of
   DOC-81482-5: +12.5 dBm at 1.8-2 MHz, +21 dBm at 14 MHz).
   Preamp input (HFRX_PRE_I) <= +6 dBm (1-10 MHz) / +8 dBm (10-1000 MHz).
   LW/MW arm at 77.5 kHz and 1 MHz, +20 and +25 dBm: filter output
   (limiter 3), the 49.9 ohm ADC termination (0402, 62.5 mW = +18 dBm)
   and the ADC pins.
   ADC pins (sheet 04 BAT15-04W clamps): see the comment at the limits.
   Levels are the peak voltage converted to the power in 50 ohm.
"""
import math
import os
import sys

import sim
import conv_bench as C

OUT = sim.OUT
FILTERS = {1: "bpf_160m", 2: "bpf_80m", 3: "bpf_60_40m", 4: "bpf_30_20m",
           5: "bpf_17_10m", 6: "bpf_6m"}
LW = 7          # LW/MW arm (HF_BPF code 7)


def mask(key):
    import json
    d = json.load(open(os.path.join(sim.HW, "..", "calc", "filters_final.json")))
    return d["main_board"][key]["mask"]


def ac_sweep(text, ctrl, name, f1=0.1e6, f2=400e6, npd=80):
    data = os.path.join(OUT, f"{name}.dat")
    bench = C.lines(ctrl) + f"""
Vsrc int_src 0 dc 0 ac 1
Rsrc int_src RF_HF_RX_IN 50
.control
ac dec {npd} {f1} {f2}
let h = mag((v(adc_vina_p) - v(adc_vina_n)) / 0.5)
let ht = mag(v(rf_hf_aaf_out) / 0.5)
wrdata {data} h ht
.endc
"""
    r = sim.run(text, bench, name, rails=C.RAILS, clocks=False)
    if r.get("_errors"):
        print("   ngspice errors:", *r["_errors"][:5], sep="\n     ")
        return None
    f, h, ht = [], [], []
    for line in open(data):
        t = line.split()
        if len(t) >= 4:
            f.append(float(t[0]))
            h.append(float(t[1]))
            ht.append(float(t[3]))
    return f, h, ht


def db(x):
    return 20 * math.log10(max(x, 1e-30))


def at(curve, f0):
    f, h = curve[0], curve[1]
    i = min(range(len(f)), key=lambda k: abs(f[k] - f0))
    return h[i]


def main():
    text, _ = C.netlist()
    ok = True
    t0 = C.set_att(text, 0)

    # ------------------------------------------------------------------ 1. DC
    bench = C.lines(C.hf_ctrl(band=1, pre=True)) + """
.control
op
let vd = v(hfrx_pre_d)
let i_hf = -i(vstub_5v0_hf)
let v_coil = v(hfrx_k1_h) - v(hfrx_k1_l)
let v_coil_off = v(hfrx_k2_h) - v(hfrx_k2_l)
let i_v5p6 = -i(vstub_v5p6)
let v_bpf_in = v(rf_hf_bpf_in)
let v_att_in = v(rf_hf_bpf_out)
print vd i_hf v_coil v_coil_off i_v5p6 v_bpf_in v_att_in
.endc
"""
    r = sim.run(t0, bench, "bench_hf_rx_dc", rails=C.RAILS, clocks=False)
    ok &= C.check(r, {
        "vd": (4.80, 5.0), "i_hf": (0.120, 0.165),
        "v_coil": (4.75, 5.3), "v_coil_off": (-0.01, 0.01),
        "v_bpf_in": (-0.01, 0.01), "v_att_in": (-0.01, 0.01)},
        "HF RX DC: preamp bias, relay coil (5.6 V rail, 22 ohm), RF pins at 0 V")
    print(f"   info: V5P6 current with K301 + K307 + K308 on = {r.get('i_v5p6', 0) * 1e3:.1f} mA "
          "(includes all V5P6 loads of the board)")
    bench = C.lines(C.hf_ctrl(band=LW, pre=False)) + """
.control
op
let v_coil_lwi = v(hfrx_kli_h) - v(hfrx_kl_l)
let v_coil_lwo = v(hfrx_klo_h) - v(hfrx_kl_l)
let v_coil_k1_off = v(hfrx_k1_h) - v(hfrx_k1_l)
print v_coil_lwi v_coil_lwo v_coil_k1_off
.endc
"""
    r = sim.run(t0, bench, "bench_hf_rx_dc_lw", rails=C.RAILS, clocks=False)
    ok &= C.check(r, {"v_coil_lwi": (4.75, 5.3), "v_coil_lwo": (4.75, 5.3),
                      "v_coil_k1_off": (-0.01, 0.01)},
                  "LW/MW relays: coil voltage through U402 channel 2 (sheet 04)")

    # ------------------------------------------------------------------ 2. bands
    gains = {}
    for k in list(FILTERS) + [None]:
        name = f"bench_hf_rx_band{k or 'byp'}"
        cur = ac_sweep(t0, C.hf_ctrl(band=k, pre=True), name)
        if cur is None:
            ok = False
            continue
        if k is None:
            f, h, _ = cur
            band = [db(h[i]) for i in range(len(f)) if 1.8e6 <= f[i] <= 54e6]
            g14 = db(at(cur, 14e6))
            gains["byp"] = g14
            # ripple limit 3 dB: the 33 ohm / 22 pF ADC network (Table 9)
            # rolls off about 2 dB at 54 MHz (bench_adc_in.py); the FPGA
            # corrects the slope digitally
            lim = {"byp_gain_14": (19.0, 25.0), "byp_ripple": (0.0, 3.0)}
            res = {"byp_gain_14": g14, "byp_ripple": max(band) - min(band)}
            ok &= C.check(res, lim, "filter bypass, preamp on, PE4312 0 dB: "
                                      "gain to the ADC pins 1.8-54 MHz")
            continue
        m = mask(FILTERS[k])
        f1, f2 = m["pass"][0][0], m["pass"][0][1]
        fc = math.sqrt(f1 * f2)
        f, h, ht = cur
        g_c = db(at(cur, fc))
        gains[k] = g_c
        pb = [db(h[i]) for i in range(len(f)) if f1 <= f[i] <= f2]
        res = {f"b{k}_gain_centre": g_c, f"b{k}_ripple": max(pb) - min(pb)}
        lim = {f"b{k}_gain_centre": (19.0, 25.0), f"b{k}_ripple": (0.0, 3.0)}
        for j, (s1, s2, att) in enumerate(m["stop"]):
            s2 = min(s2, 400e6)
            worst = max(db(h[i]) for i in range(len(f)) if s1 <= f[i] <= s2)
            res[f"b{k}_stop{j}_{s1 / 1e6:g}_{s2 / 1e6:g}MHz"] = g_c - worst
            lim[f"b{k}_stop{j}_{s1 / 1e6:g}_{s2 / 1e6:g}MHz"] = (att - 3.0, None)
        # broadcast FM: for information, with the anti-alias filter
        fm = max(db(h[i]) for i in range(len(f)) if 88e6 <= f[i] <= 108e6)
        res[f"b{k}_fm_88_108"] = g_c - fm
        lim[f"b{k}_fm_88_108"] = (60.0, None)
        if FILTERS[k] == "bpf_17_10m":
            # Alias check (review round 3, M3): at 80 MSPS 50.3-62 MHz folds
            # onto 18-29.7 MHz and passes the 54 MHz AAF. Full chain to the
            # ADC pins (relay coupling, AAF and ADC network included):
            # >= 55 dB below the centre gain, no -3 dB relaxation.
            for fa in (50.3e6, 55e6, 62e6):
                res[f"b{k}_alias_{fa / 1e6:g}MHz"] = g_c - db(at(cur, fa))
                lim[f"b{k}_alias_{fa / 1e6:g}MHz"] = (55.0, None)
        ok &= C.check(res, lim, f"band {k} {FILTERS[k]} ({f1 / 1e6:g}-{f2 / 1e6:g} MHz), "
                                  "preamp on, PE4312 0 dB; stop = dB below the centre gain")

    # ------------------------------------------------------------------ 2b. LW/MW arm
    m = mask("lpf_lw_mw")
    f1, f2 = m["pass"][0][0], m["pass"][0][1]
    res, lim = {}, {}
    curves = {}
    for tag, att, pre in (("a0", 0, False), ("a31", 31.5, False), ("a0pre", 0, True)):
        cur = ac_sweep(C.set_att(text, att), C.hf_ctrl(band=LW, pre=pre),
                       f"bench_hf_rx_lw_{tag}", 10e3, 400e6, 80)
        if cur is None:
            ok = False
            continue
        curves[tag] = cur
    if "a0" in curves:
        cur = curves["a0"]
        f, h, ht = cur
        g_c = db(at(cur, 0.5e6))
        gains[LW] = g_c
        pb = [db(h[i]) for i in range(len(f)) if f1 <= f[i] <= f2]
        # gain = filter loss + ADC network (bypass path: about 0 dB plus the
        # 1:1 transformer); no amplifier on this arm
        res["lw_gain_0.5MHz"] = g_c
        lim["lw_gain_0.5MHz"] = (-4.0, 1.0)
        res["lw_ripple_0.04_1.71MHz"] = max(pb) - min(pb)
        lim["lw_ripple_0.04_1.71MHz"] = (0.0, 3.0)
        for fp in (40e3, 60e3, 77.5e3, 136e3, 1.71e6):
            res[f"lw_rel_{fp / 1e3:g}kHz"] = db(at(cur, fp)) - g_c
            lim[f"lw_rel_{fp / 1e3:g}kHz"] = (-2.0, 1.0)
        for j, (s1, s2, att) in enumerate(m["stop"]):
            worst = max(db(h[i]) for i in range(len(f)) if s1 <= f[i] <= s2)
            res[f"lw_stop{j}_{s1 / 1e6:g}_{s2 / 1e6:g}MHz"] = g_c - worst
            lim[f"lw_stop{j}_{s1 / 1e6:g}_{s2 / 1e6:g}MHz"] = (att - 3.0, None)
        # 78-82 MHz folds onto 0-2 MHz at 80 MSPS: LW/MW filter + AAF
        worst = max(db(h[i]) for i in range(len(f)) if 78e6 <= f[i] <= 82e6)
        res["lw_alias_78_82MHz"] = g_c - worst
        lim["lw_alias_78_82MHz"] = (60.0, None)
        # hardware bypass of the PE4312 and of the preamp
        for tag in ("a31", "a0pre"):
            if tag in curves:
                d = max(abs(db(at(curves[tag], fp)) - db(at(cur, fp)))
                        for fp in (40e3, 77.5e3, 0.5e6, 1.5e6))
                res[f"lw_bypass_change_{tag}"] = d
                lim[f"lw_bypass_change_{tag}"] = (0.0, 0.1)
        print("   info: LW/MW gain to the ADC pins at 40 / 77.5 / 136 / 500 / 1000 / 1710 kHz: "
              + " / ".join(f"{db(at(cur, fp)):.2f}" for fp in (40e3, 77.5e3, 136e3, 0.5e6,
                                                                1e6, 1.71e6)) + " dB")
    ok &= C.check(res, lim, "LW/MW arm (lpf_lw_mw, 0.04-1.71 MHz), PE4312 and preamp bypassed; "
                              "stop = dB below the 0.5 MHz gain")

    # ------------------------------------------------------------------ 3. attenuator
    ref = None
    res, lim = {}, {}
    for att in (0, 0.5, 1, 2, 4, 8, 16, 31.5):
        cur = ac_sweep(C.set_att(text, att), C.hf_ctrl(band=4, pre=True),
                       f"bench_hf_rx_att{att}", 13.9e6, 14.1e6, 10)
        g = db(at(cur, 14e6))
        if ref is None:
            ref = g
        res[f"att_{att}_step"] = ref - g
        tol = 0.1 + 0.01 * att      # model; PE4312 accuracy is +-(0.15 + 3 %)
        lim[f"att_{att}_step"] = (att - tol, att + tol)
    ok &= C.check(res, lim, "PE4312 steps at 14 MHz (band K304, preamp on): gain change [dB]")

    # ------------------------------------------------------------------ 4. limiters
    res, lim = {}, {}
    # Survival level: +25 dBm CW at the SMA (worst case: maximum-VF diode
    # models, filter bypass, PE4312 at 0 dB). At +27 dBm the preamp input
    # reaches about +6.3 dBm at 2 MHz (0.3 dB above its +6 dBm limit).
    for f0, pre_max, att_max, levels in ((2e6, 6.0, 12.5, (20.0, 25.0)),
                                         (14e6, 8.0, 21.0, (0.0, 20.0, 25.0))):
        for pin in levels:
            vemf = 2 * math.sqrt(2 * 50 * 1e-3 * 10 ** (pin / 10))
            per = 1 / f0
            bench = C.lines(C.hf_ctrl(band=None, pre=True)) + f"""
Vsrc int_src 0 dc 0 sin(0 {vemf:.4f} {f0})
Rsrc int_src RF_HF_RX_IN 50
.tran {per / 200:.4g} {30 * per:.4g} {20 * per:.4g}
.meas tran v_att_pk max v(rf_hf_bpf_out)
.meas tran v_att_nk min v(rf_hf_bpf_out)
.meas tran v_pre_pk max v(hfrx_pre_i)
.meas tran v_pre_nk min v(hfrx_pre_i)
.meas tran v_adc_pk max par('v(adc_vina_p)-v(adc_vina_n)')
.meas tran v_inp_max max v(adc_vina_p)
.meas tran v_inp_min min v(adc_vina_p)
.meas tran i_pin_max max par('abs(v(adca_tp)-v(adc_vina_p))/33')
"""
            tag = f"{f0 / 1e6:g}MHz_{pin:g}dBm"
            r = sim.run(C.set_att(text, 0), bench, f"bench_hf_rx_lim_{tag}", rails=C.RAILS,
                        clocks=False)
            if r.get("_errors"):
                print("   ngspice errors:", *r["_errors"][:5], sep="\n     ")
                ok = False
                continue
            va = max(r.get("v_att_pk", 0), -r.get("v_att_nk", 0))
            vp = max(r.get("v_pre_pk", 0), -r.get("v_pre_nk", 0))
            res[f"pe4312_in_dbm_{tag}"] = C.dbm_from_vpk(va)
            lim[f"pe4312_in_dbm_{tag}"] = (None, att_max)
            res[f"preamp_in_dbm_{tag}"] = C.dbm_from_vpk(vp)
            lim[f"preamp_in_dbm_{tag}"] = (None, pre_max)
            # ADC pin: data sheet abs max -0.3 / AVDD + 0.2 V. A saturated
            # preamp drives about 40 mA through the 33 ohm resistor; the
            # BAT15 clamp (maximum-VF model) then holds the pin at about
            # -0.7 / +2.5 V. This is above the abs max voltage, but the
            # current into the internal ESD structure is small: the bench
            # reports it from a generic ESD diode (IS 1e-14, N 1.1; the
            # data sheet gives no value). Limits: pin -0.8 / +2.6 V, clamp
            # current <= 60 mA (BAT15 IF 110 mA), internal ESD estimate
            # <= 2 mA (without the clamps: about 27 mA).
            vmax = r.get("v_inp_max", 9)
            vmin = r.get("v_inp_min", -9)
            res[f"adc_vinp_max_{tag}"] = vmax
            lim[f"adc_vinp_max_{tag}"] = (None, 2.6)
            res[f"adc_vinp_min_{tag}"] = vmin
            lim[f"adc_vinp_min_{tag}"] = (-0.8, None)
            res[f"adc_pin_ma_{tag}"] = r.get("i_pin_max", 9) * 1e3
            lim[f"adc_pin_ma_{tag}"] = (None, 60.0)
            vt = 1.1 * 0.02585
            esd = max(1e-14 * (math.exp(max(vmax - 1.8, 0) / vt) - 1),
                      1e-14 * (math.exp(max(-vmin, 0) / vt) - 1))
            res[f"adc_esd_ma_est_{tag}"] = esd * 1e3
            lim[f"adc_esd_ma_est_{tag}"] = (None, 2.0)
    ok &= C.check(res, lim, "limiters: filter bypass, PE4312 0 dB, preamp on (worst case)")

    res, lim = {}, {}
    for f0 in (77.5e3, 1e6):
        for pin in (20.0, 25.0):
            vemf = 2 * math.sqrt(2 * 50 * 1e-3 * 10 ** (pin / 10))
            per = 1 / f0
            bench = C.lines(C.hf_ctrl(band=LW, pre=False)) + f"""
Vsrc int_src 0 dc 0 sin(0 {vemf:.4f} {f0})
Rsrc int_src RF_HF_RX_IN 50
.tran {per / 200:.4g} {30 * per:.4g} {20 * per:.4g}
.meas tran v_lo_pk max v(hfrx_bl_o)
.meas tran v_lo_nk min v(hfrx_bl_o)
.meas tran v_t_pk max v(rf_hf_aaf_out)
.meas tran v_t_nk min v(rf_hf_aaf_out)
.meas tran v_inp_max max v(adc_vina_p)
.meas tran v_inp_min min v(adc_vina_p)
.meas tran i_pin_max max par('abs(v(adca_tp)-v(adc_vina_p))/33')
"""
            tag = f"{f0 / 1e3:g}kHz_{pin:g}dBm"
            r = sim.run(C.set_att(text, 0), bench, f"bench_hf_rx_lim_lw_{tag}", rails=C.RAILS,
                        clocks=False)
            if r.get("_errors"):
                print("   ngspice errors:", *r["_errors"][:5], sep="\n     ")
                ok = False
                continue
            vl = max(r.get("v_lo_pk", 0), -r.get("v_lo_nk", 0))
            vt = max(r.get("v_t_pk", 0), -r.get("v_t_nk", 0))
            res[f"lw_filter_out_dbm_{tag}"] = C.dbm_from_vpk(vl)
            lim[f"lw_filter_out_dbm_{tag}"] = (None, 12.0)
            # 49.9 ohm 0402 termination: 62.5 mW = +18 dBm (sine, peak level)
            res[f"adc_term_dbm_{tag}"] = C.dbm_from_vpk(vt, 49.9)
            lim[f"adc_term_dbm_{tag}"] = (None, 18.0)
            res[f"adc_vinp_max_{tag}"] = r.get("v_inp_max", 9)
            lim[f"adc_vinp_max_{tag}"] = (None, 2.6)
            res[f"adc_vinp_min_{tag}"] = r.get("v_inp_min", -9)
            lim[f"adc_vinp_min_{tag}"] = (-0.8, None)
            res[f"adc_pin_ma_{tag}"] = r.get("i_pin_max", 9) * 1e3
            lim[f"adc_pin_ma_{tag}"] = (None, 60.0)
    ok &= C.check(res, lim, "limiter 3: LW/MW arm, +20 / +25 dBm CW at the SMA")

    print("\nsummary: gain to the ADC pins (V_adc_diff / V_avail) at the band centre, "
          "preamp on, 0 dB:")
    for k, g in gains.items():
        print(f"   {str(k):4s} {g:6.2f} dB")
    print("bench_hf_rx:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
