#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench for sheet 06 (wideband receive).

Checks (limits from the data sheets and DECISIONS.md):
1. DC: PGA-103+ drain voltage and current (LNA1, LNA2, IF amplifier),
   LTC5510 supply current and EN level, switch states.
2. Bias-tee (TPS2553, RILIM 86.6 kohm): 50 mA load -> output >= 5.4 V and
   no fault; short circuit -> current 271-347 mA (CONNECTIONS.md 2) and
   FAULT low after the deglitch time; EN low -> output off.
3. Front end small-signal gain and noise figure from RF_WB_RX_IN (50 ohm
   source, bias-tee off) to the mixer input node RF_WB_MIX_RF (after the
   mixer limiter and the 3 dB pad, sheet 06) at each band centre, with the band selected on both SKY13418 and the LNA2 setting of
   the band (bypass below 1 GHz). SAW arms are the data sheet pass-band loss
   in SPICE; the rejection is in calc/wb_filters.py.
4. LNA1 bypass: gain change at 435 MHz.
5. IF chain: response from IF_RX to IF_RX_AMP (review round 3 M1: IF
   amplifier PHA-13LN+, then the IF band-pass, then IF_RX_AMP; M2: the
   mixer output is a 4:1 TC4-1W-7ALN+, so IF_RX is a 50 ohm node).
   Pass-band edges: IF 60 45-75 MHz, IF 140 130-150 MHz (the IF window of
   calc/lo_loop.py and software/tuning; the band-pass is 125-155 MHz).
6. TX -> RX loop-back (review round 3 M5): WBRX_LOOP_SEL high, AC source at
   RF_WB_TX_OUT (sheet 07 tap 2.2 kohm / 49.9 ohm, PE42420 on sheet 06)
   to RF_WB_SB_IN: 28-42 dB below the TX output at 145 / 435 / 2441 MHz;
   select low: >= 60 dB.
7. Wide path (2026-12-11, WBRX_WIDE_SEL high, 3.3 V): gain and noise
   figure to RF_WB_MIX_RF at 75 / 300 MHz (LNA2 bypassed) and 1000 /
   2440 / 3800 MHz (LNA2 on); HF rejection at 10 / 27 MHz relative to
   145 MHz (calc/wb_wide.py mask 40 / 25 dB minus 3 dB: the bench includes
   the PGA-103+ gain slope, about +1 dB at 27 MHz); the bank is off:
   145 MHz with the bank selected but WBRX_WIDE_SEL high and the RF8 arm
   selected passes only through the wide filter. The wide filter is drawn
   with ideal parts in SPICE (like the GHz LC arms): above 2 GHz the
   values are information; calc/wb_wide.py has the part models.
   WBRX_WIDE_SEL low (all other cases): bank path, default.

The mixer itself is a load in .ac (no conversion). Conversion gain, image
rejection and the complete cascade: calc/wb_filters.py.
"""
import math
import re
import sys
import sim

RAILS = {"5V0_LNA": 5.0, "5V0_IF": 5.0, "3V3_A": 3.3, "1V8_D": 1.8, "V5P6": 5.6,
         "3V3_D": 3.3, "5V0_TX": 5.0, "5V0_TXMIX": 5.0, "3V3_LO1": 3.3, "3V3_LO2": 3.3}

# band: (centre Hz, (V1,V2,V3), LNA2 in path)
BANDS = {
    "b2355": (2355e6, (0, 0, 0), True),     # RF1
    "b2441": (2441e6, (0, 0, 1), True),     # RF2
    "b1580": (1580e6, (0, 1, 0), True),     # RF3
    "b1690": (1690e6, (0, 1, 1), True),     # RF4
    "b1270": (1270e6, (1, 0, 0), True),     # RF5
    "b435": (435e6, (1, 1, 0), True),       # RF7 (LNA2 on, review round 3 M7)
    "b145": (141.5e6, (1, 1, 1), False),    # RF8
}


def ctrl(v123, l1=1, l2=1, bt=0, wide=0):
    v = [f"Vc_v{k} WBRX_SB_V{k} 0 dc {1.8 * x}" for k, x in enumerate(v123, 1)]
    v += [f"Vc_l1 WBRX_L1_SEL 0 dc {1.8 * l1}", f"Vc_l2 WBRX_L2_SEL 0 dc {1.8 * l2}",
          f"Vc_bt WBRX_BT_EN 0 dc {3.3 * bt}", f"Vc_wd WBRX_WIDE_SEL 0 dc {3.3 * wide}"]
    return "\n".join(v) + "\n"


def zero_ohm(text, a, b):
    """Name of the 0 ohm link (1 mohm after sim.fix) between nets a and b."""
    for line in text.splitlines():
        t = line.split()
        if len(t) == 4 and t[0].startswith("R") and t[3] == "1m" and \
                {t[1].upper(), t[2].upper()} == {a.upper(), b.upper()}:
            return t[0]
    return None


def main():
    cir = sim.netlist("main")
    text = cir[0]
    ok = True

    # ---------------------------------------------------------------- 1. DC
    bench = ctrl((1, 1, 1)) + """
Vdmy int_dmy 0 dc 0
.dc Vdmy 0 1 1
.meas dc vd_l1 find v(wbrx_l1_d) at=0.5
.meas dc vd_l2 find v(wbrx_l2_d) at=0.5
.meas dc vd_ifa find v(wbrx_ifa_d) at=0.5
.meas dc v_mixen find v(wbrx_mix_en) at=0.5
.meas dc i_l1 find par('(v(5v0_lna)-v(wbrx_l1_v))/1e-3') at=0.5
.meas dc i_l2 find par('(v(5v0_lna)-v(wbrx_l2_v))/1e-3') at=0.5
.meas dc i_ifa find par('(v(5v0_if)-v(wbrx_ifa_v))/1e-3') at=0.5
"""
    r = sim.run(cir, bench, "bench_wb_rx_dc", rails=RAILS, clocks=False)
    ok &= sim.check(r, {
        "vd_l1": (4.7, 5.05), "vd_l2": (4.7, 5.05), "vd_ifa": (4.7, 5.05),
        "v_mixen": (4.5, 5.05),
        "i_l1": (0.085, 0.120), "i_l2": (0.055, 0.080), "i_ifa": (0.120, 0.165)},
        "WB RX DC bias and supply currents (IF amplifier PHA-13LN+: 139 mA typ, 162 max)")

    # ---------------------------------------------------------------- 2. bias-tee
    cases = {
        "bt_load": (ctrl((1, 1, 1), bt=1) + "Rload RF_WB_RX_IN 0 112\n",
                    {"v_out": (5.4, 5.65), "i_out": (0.045, 0.055), "v_fault": (3.0, 3.4)}),
        "bt_short": (ctrl((1, 1, 1), bt=1) + "Rload RF_WB_RX_IN 0 0.5\n",
                     {"i_out": (0.271, 0.347), "v_fault": (0.0, 0.4)}),
        "bt_off": (ctrl((1, 1, 1), bt=0) + "Rload RF_WB_RX_IN 0 112\n",
                   {"v_out": (-0.05, 0.1), "v_fault": (3.0, 3.4)}),
    }
    for name, (b, lim) in cases.items():
        bench = b + """
.tran 20u 25m
.meas tran v_out avg v(rf_wb_rx_in) from=20m to=25m
.meas tran i_out avg par('v(rf_wb_rx_in)/rload_val') from=20m to=25m
.meas tran v_fault avg v(wbrx_bt_fault_n) from=20m to=25m
"""
        rl = re.search(r"Rload RF_WB_RX_IN 0 (\S+)", b).group(1)
        bench = bench.replace("rload_val", rl)
        r = sim.run(cir, bench, f"bench_wb_rx_{name}", rails=RAILS, clocks=False)
        ok &= sim.check(r, lim, f"bias-tee: {name}")

    # ---------------------------------------------------------------- 3. gain and NF
    res = {}
    for name, (f, code, lna2) in BANDS.items():
        bench = ctrl(code, l1=1, l2=int(lna2)) + f"""
Vsrc int_src 0 dc 0 ac 1
Rsrc int_src RF_WB_RX_IN 50
.control
ac lin 1 {f} {f}
let g = db(2 * v(rf_wb_mix_rf) / v(int_src))
print g
noise v(rf_wb_mix_rf) vsrc lin 1 {f} {f}
setplot noise1
let nf = 10 * log10(inoise_spectrum^2 / (4 * 1.380649e-23 * 300.15 * 50))
print nf
.endc
"""
        r = sim.run(cir, bench, f"bench_wb_rx_{name}", rails=RAILS, clocks=False)
        res[name] = (r.get("g"), r.get("nf"))
        # limits: gain of LNA1 (+LNA2) minus arm loss and the 3 dB mixer pad;
        # NF from the cascade
        # The GHz LC arms are drawn with ideal L and C in SPICE (no ESL, no
        # via, no pad capacitance, no inductor loss): their response there is
        # detuned and not meaningful. calc/wb_filters.py has the part models;
        # for these bands the bench prints the values as INFO only.
        # GHz bands: LNA1 + TQL9092 in front of the bank (follow-up 1)
        lim = {"b2355": ((15, 32), (0, 2.5)), "b2441": ((15, 32), (0, 2.5)),
               "b1580": None, "b1690": None, "b1270": None,
               "b435": ((32, 46), (0, 1.5)), "b145": ((17, 28), (0, 1.5))}[name]
        if lim is None:
            print(f"== front end {name} ({f/1e6:.1f} MHz): INFO g = {r.get('g')}, "
                  f"nf = {r.get('nf')} (ideal-part LC arm, see calc/wb_filters.py)")
            continue
        ok &= sim.check(r, {"g": lim[0], "nf": lim[1]}, f"front end {name} ({f/1e6:.1f} MHz)")

    # ---------------------------------------------------------------- 4. LNA1 bypass
    bench = ctrl((1, 1, 0), l1=0, l2=0) + """
Vsrc int_src 0 dc 0 ac 1
Rsrc int_src RF_WB_RX_IN 50
.control
ac lin 1 435e6 435e6
let g_byp = db(2 * v(rf_wb_mix_rf) / v(int_src))
print g_byp
.endc
"""
    r = sim.run(cir, bench, "bench_wb_rx_bypass", rails=RAILS, clocks=False)
    ok &= sim.check(r, {"g_byp": (-12, -1)}, "LNA1 and LNA2 bypassed, 435 MHz")

    # ---------------------------------------------------------------- 5. IF chains
    # IF 60 (WBRX_IF_SEL high) and IF 140 (low, DECISIONS.md 14): response
    # to an AC current into IF_RX (the mixer output is a current source; its
    # 201 ohm output network through the balun stays in the circuit), as
    # transimpedance V(IF_RX_AMP) / I in dB(ohm); the checks use the shape
    # relative to the IF centre. And the level at the ADC pins (sheet 04
    # network, ADC_VINB_P - ADC_VINB_N) relative to IF_RX_AMP.
    for name, sel, fc, fl, fh, alias in (("if60", 1, 60e6, 45e6, 75e6, (20e6, 100e6)),
                                         ("if140", 0, 140e6, 130e6, 150e6, (100e6, 180e6))):
        lets = []
        for tag, f in (("c", fc), ("l", fl), ("h", fh), ("a1", alias[0]), ("a2", alias[1])):
            lets.append(f"ac lin 1 {f} {f}\nlet g_{tag} = db(v(if_rx_amp) / 1e-3)\n"
                        f"let adc_{tag} = db((v(adc_vinb_p) - v(adc_vinb_n)) / v(if_rx_amp))\n"
                        f"print g_{tag} adc_{tag}")
        bench = ctrl((1, 0, 0)) + \
            f"Vc_ifs WBRX_IF_SEL 0 dc {1.8 * sel}\n" + """
Isrc 0 IF_RX dc 0 ac 1m
.control
""" + "\n".join(lets) + "\n.endc\n"
        r = sim.run(cir, bench, f"bench_wb_rx_{name}", rails=RAILS, clocks=False)
        if r.get("g_c") is not None:
            for k in ("l", "h", "a1", "a2"):
                if r.get(f"g_{k}") is not None:
                    r[f"g_{k}_rel"] = r[f"g_{k}"] - r["g_c"]
                if r.get(f"adc_{k}") is not None and r.get("adc_c") is not None:
                    r[f"adc_{k}_rel"] = r[f"adc_{k}"] - r["adc_c"]
        ok &= sim.check(r, {"g_c": (None, None), "g_l_rel": (-3.5, 2.0), "g_h_rel": (-3.5, 2.0),
                            "g_a1_rel": (None, -20), "g_a2_rel": (None, -20),
                            "adc_c": (None, None), "adc_l_rel": (-1.0, 1.0),
                            "adc_h_rel": (-1.0, 1.0)},
                        f"IF chain {name}: IF_RX -> IF_RX_AMP and ADC input flatness")

    # ---------------------------------------------------------------- 6. loop-back
    # Each frequency with its RX arm selected (the bank input is reflective
    # outside the selected arm). 2441 MHz: SAW arm (SAW_PASS model; the GHz
    # LC arms are ideal parts in SPICE, see 3).
    for sel in (1, 0):
        r = {}
        for tag, f, code in (("145", 145e6, (1, 1, 1)), ("435", 435e6, (1, 1, 0)),
                             ("2441", 2441e6, (0, 0, 1))):
            bench = ctrl(code) + f"Vc_lp WBRX_LOOP_SEL 0 dc {1.8 * sel}\n" + f"""
Vtx int_tx 0 dc 0 ac 1
Rtx int_tx RF_WB_TX_OUT 1m
.control
ac lin 1 {f} {f}
let lb_{tag} = db(v(rf_wb_sb_in) / v(rf_wb_tx_out))
print lb_{tag}
.endc
"""
            r.update(sim.run(cir, bench, f"bench_wb_rx_loop{sel}_{tag}", rails=RAILS,
                             clocks=False))
        lim = (-42, -28) if sel else (None, -60)
        ok &= sim.check(r, {"lb_145": lim, "lb_435": lim, "lb_2441": lim},
                        "TX -> RX loop-back " + ("selected" if sel else "off (receive)"))

    # ---------------------------------------------------------------- 7. wide path
    # RF8 code (1,1,1) on the SKY13418 pair in every case: with the wide path
    # selected the bank must not carry the signal.
    res = {}
    for tag, f, l2 in (("75", 75e6, 0), ("300", 300e6, 0), ("1000", 1000e6, 1),
                       ("2440", 2440e6, 1), ("3800", 3800e6, 1)):
        bench = ctrl((1, 1, 1), l1=1, l2=l2, wide=1) + f"""
Vsrc int_src 0 dc 0 ac 1
Rsrc int_src RF_WB_RX_IN 50
.control
ac lin 1 {f} {f}
let g_{tag} = db(2 * v(rf_wb_mix_rf) / v(int_src))
print g_{tag}
noise v(rf_wb_mix_rf) vsrc lin 1 {f} {f}
setplot noise1
let nf_{tag} = 10 * log10(inoise_spectrum^2 / (4 * 1.380649e-23 * 300.15 * 50))
print nf_{tag}
.endc
"""
        res.update(sim.run(cir, bench, f"bench_wb_rx_wide_{tag}", rails=RAILS, clocks=False))
    # limits: LNA1 (PGA-103+ 22-26 dB below 400 MHz) - 3 x PE42420 - filter -
    # limiter - 3 dB pad; with LNA2 +20-24 dB (calc/wb_filters.py rx_wide:
    # gain to the mixer input 2-4 dB above the arms). NF: the arms' limits.
    ok &= sim.check(res, {"g_75": (17, 28), "nf_75": (0, 1.5), "g_300": (17, 28),
                          "nf_300": (0, 1.5), "g_1000": (32, 46), "nf_1000": (0, 1.5),
                          "g_2440": (15, 40), "nf_2440": (0, 2.5),
                          "g_3800": (None, None), "nf_3800": (None, None)},
                    "wide path (WBRX_WIDE_SEL high): gain and NF to RF_WB_MIX_RF")
    r = {}
    for tag, f, wide in (("ref", 145e6, 1), ("10", 10e6, 1), ("27", 27e6, 1),
                         ("bank145", 145e6, 0)):
        bench = ctrl((1, 1, 1), l1=1, l2=0, wide=wide) + f"""
Vsrc int_src 0 dc 0 ac 1
Rsrc int_src RF_WB_RX_IN 50
.control
ac lin 1 {f} {f}
let w_{tag} = db(2 * v(rf_wb_mix_rf) / v(int_src))
print w_{tag}
.endc
"""
        r.update(sim.run(cir, bench, f"bench_wb_rx_wide_rej_{tag}", rails=RAILS, clocks=False))
    if r.get("w_ref") is not None:
        for tag in ("10", "27", "bank145"):
            if r.get(f"w_{tag}") is not None:
                r[f"rej_{tag}"] = r["w_ref"] - r[f"w_{tag}"]
    ok &= sim.check(r, {"w_ref": (17, 28), "rej_10": (37, None), "rej_27": (22, None),
                        "rej_bank145": (-1.5, 1.5)},
                    "wide path: HF rejection (dB below 145 MHz); rej_bank145 = wide minus "
                    "bank (RF8) gain at 145 MHz")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
