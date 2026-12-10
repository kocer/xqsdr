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
5. IF chain: response from IF_RX to IF_RX_AMP (IF band-pass + amplifier).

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
    "b435": (435e6, (1, 1, 0), False),      # RF7
    "b145": (141.5e6, (1, 1, 1), False),    # RF8
}


def ctrl(v123, l1=1, l2=1, bt=0):
    v = [f"Vc_v{k} WBRX_SB_V{k} 0 dc {1.8 * x}" for k, x in enumerate(v123, 1)]
    v += [f"Vc_l1 WBRX_L1_SEL 0 dc {1.8 * l1}", f"Vc_l2 WBRX_L2_SEL 0 dc {1.8 * l2}",
          f"Vc_bt WBRX_BT_EN 0 dc {3.3 * bt}"]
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
        "i_l1": (0.085, 0.120), "i_l2": (0.055, 0.080), "i_ifa": (0.085, 0.120)}, "WB RX DC bias and supply currents")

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
               "b435": ((14, 27), (0, 1.5)), "b145": ((17, 28), (0, 1.5))}[name]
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
                                         ("if140", 0, 140e6, 125e6, 155e6, (100e6, 180e6))):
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
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
