#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench for sheet 07 (wideband transmit, IQ modulator path).

SPICE (complete board netlist, no sample clocks):
1. DC with relay K502 energised (DAC_IQ_SEL high) and both DACs at mid
   code: ADL5375-05 baseband pins at 0.45-0.55 V (data sheet: 500 mV bias),
   differential offset < 10 mV, 5V0_IQ LDO output and ADL5375 current.
2. Baseband response DAC -> ADL5375 inputs, I and Q: full-scale sine
   amplitude (3.3 V AC on D13 = full scale in the conv.lib AD9744 model):
   differential swing 0.8-1.1 V p-p in the pass band (data sheet nominal
   1 V p-p), flat within 1 dB to 50 MHz, >= 45 dB down at 110 MHz (first
   DAC image of 50 MHz), I/Q gain match < 0.3 dB and phase match < 2 deg
   at 20 MHz (before calibration; the software calibrates the rest).
Calculation (calc/wb_filters.json "tx_bank", from calc/wb_filters.py):
3. Output level at RF_WB_TX_OUT per IQ band at full drive: >= +10 dBm
   (target), from the ADL5375 data sheet output power, the bank loss
   and the PHA-1+ gain.
4. Sideband and LO suppression after calibration plus the sub-band filter
   at the best baseband offset: >= 60 dBc (DECISIONS.md 14).
5. 2 m harmonics at RF_WB_TX_OUT (review round 3 M4, calc/tx_lpf.json):
   PHA-1+ H2 / H3 estimate at +10 dBm minus the 2 m low-pass after the
   driver: <= -60 dBc. SPICE: the output switch selects the low-pass in
   the mixer mode (WBTX_MOD_SEL low): |S21| at 290 and 435 MHz relative to
   145 MHz from WBTX_DRV_O to RF_WB_TX_OUT >= 30 dB (ideal-part SPICE
   model of the filter) and the through path in the IQ mode within 1.5 dB
   of 0 dB at 435 MHz.
"""
import json
import math
import os
import sys
import sim
import conv_bench as C

HERE = os.path.dirname(os.path.abspath(__file__))
CALC = os.path.normpath(os.path.join(HERE, "..", "..", "calc"))
RAILS = dict(C.RAILS)
# V5P6_TX: input of the 5V0_IQ / 5V0_IQ2 LDOs (sheet 01 TPS62933F, off
# without the DC input; this bench has no board input).
RAILS.update({"3V3_LO1": 3.3, "3V3_LO2": 3.3, "V5P6_TX": 5.6})


def drive(ac_i=False, ac_q=False):
    s = {f"DAC_D{i}": 1.65 for i in range(13)}
    s.update({f"TXQ_D{i}": 1.65 for i in range(13)})
    s.update({"DAC_SLEEP": 0, "DAC_IQ_SEL": 3.3, "DAC_IF_SEL": 0, "EN_5V0_IQ": 3.3,
              "WBTX_MOD_SEL": 1.8})
    out = C.lines(s)
    out += f"Vd13 DAC_D13 0 dc 1.65 {'ac 3.3' if ac_i else ''}\n"
    out += f"Vq13 TXQ_D13 0 dc 1.65 {'ac 3.3' if ac_q else ''}\n"
    return out


def main():
    text, _ = C.netlist()
    cir = (text, [])
    ok = True
    # ---------------------------------------------------------------- 1. DC
    bench = drive() + """
Vdmy int_dmy 0 dc 0
.dc Vdmy 0 1 1
.meas dc v_ibbp find v(txi_bbp) at=0.5
.meas dc v_ibbn find v(txi_bbn) at=0.5
.meas dc v_qbbp find v(txq_bbp) at=0.5
.meas dc v_qbbn find v(txq_bbn) at=0.5
.meas dc v_ioff find par('v(txi_bbp)-v(txi_bbn)') at=0.5
.meas dc v_qoff find par('v(txq_bbp)-v(txq_bbn)') at=0.5
.meas dc v_5v0iq find v(5v0_iq) at=0.5
"""
    r = sim.run(cir, bench, "bench_wb_tx_dc", rails=RAILS, clocks=False)
    ok &= sim.check(r, {"v_ibbp": (0.43, 0.55), "v_ibbn": (0.43, 0.55),
                        "v_qbbp": (0.43, 0.55), "v_qbbn": (0.43, 0.55),
                        "v_ioff": (-0.01, 0.01), "v_qoff": (-0.01, 0.01),
                        "v_5v0iq": (4.9, 5.1)}, "IQ baseband DC bias (K502 energised)")

    # ---------------------------------------------------------------- 2. baseband
    res = {}
    for ch, ai, aq in (("i", True, False), ("q", False, True)):
        n = "txi" if ch == "i" else "txq"
        bench = drive(ai, aq) + f"""
.control
ac lin 1 1e6 1e6
let vpp1 = 2 * mag(v({n}_bbp) - v({n}_bbn))
print vpp1
ac lin 1 20e6 20e6
let vpp20 = 2 * mag(v({n}_bbp) - v({n}_bbn))
print vpp20
let ph20 = 180 / pi * ph(v({n}_bbp) - v({n}_bbn))
print ph20
ac lin 1 50e6 50e6
let vpp50 = 2 * mag(v({n}_bbp) - v({n}_bbn))
print vpp50
ac lin 1 110e6 110e6
let vpp110 = 2 * mag(v({n}_bbp) - v({n}_bbn))
print vpp110
.endc
"""
        r = sim.run(cir, bench, f"bench_wb_tx_bb_{ch}", rails=RAILS, clocks=False)
        res[ch] = r
        if r.get("vpp1") and r.get("vpp50") and r.get("vpp110"):
            r["flat50_db"] = 20 * math.log10(r["vpp50"] / r["vpp1"])
            r["rej110_db"] = 20 * math.log10(r["vpp1"] / r["vpp110"])
        ok &= sim.check(r, {"vpp1": (0.8, 1.1), "flat50_db": (-1.0, 1.0),
                            "rej110_db": (45, None)}, f"baseband {ch.upper()} channel")
    gi, gq = res["i"].get("vpp20"), res["q"].get("vpp20")
    pi_, pq = res["i"].get("ph20"), res["q"].get("ph20")
    m = {}
    if gi and gq:
        m["gain_match_db"] = abs(20 * math.log10(gi / gq))
    if pi_ is not None and pq is not None:
        m["phase_match_deg"] = abs((pi_ - pq + 180) % 360 - 180)
    ok &= sim.check(m, {"gain_match_db": (0, 0.3), "phase_match_deg": (0, 2.0)},
                    "I/Q match at 20 MHz (before calibration)")

    # ---------------------------------------------------------------- 3 + 4. calculation
    wb = json.load(open(os.path.join(CALC, "wb_filters.json")))
    for port, e in wb["tx_bank"].items():
        if "tx_iq" not in e:
            continue
        rows = e["tx_iq"]
        # JSON keys from calc/wb_filters.py: "..._dBc" (capital B).
        best = min(rows, key=lambda x: max(x["sideband_cal_dBc"], x["lo_cal_dBc"]))
        lo_b, hi_b = e["band_MHz"]
        res = {"pout_max_dbm": max(x["pout_dBm_min_max"][1] for x in rows),
               "pout_min_dbm": best["pout_dBm_min_max"][0],
               "sideband_cal_dbc": best["sideband_cal_dBc"], "lo_cal_dbc": best["lo_cal_dBc"],
               "sideband_uncal_dbc": best["sideband_uncal_dBc"],
               "lo_uncal_dbc": best["lo_uncal_dBc"]}
        print(f"== TX IQ {lo_b:.0f}-{hi_b:.0f} MHz ({port}), best baseband offset "
              f"{best['f_bb_MHz']:.0f} MHz")
        ok &= sim.check(res, {"pout_min_dbm": (10.0, None),
                              "sideband_cal_dbc": (None, -60), "lo_cal_dbc": (None, -60),
                              "sideband_uncal_dbc": (None, None), "lo_uncal_dbc": (None, None),
                              "pout_max_dbm": (None, None)})

    # ---------------------------------------------------------------- 5. 2 m harmonics
    lpf = json.load(open(os.path.join(CALC, "tx_lpf.json")))["selected"]
    res = {f"h{h['harmonic']}_out_dbc": h["out_dBc"] for h in lpf["harmonics_145"]}
    res.update({f"h{h['harmonic']}_driver_dbc": h["driver_dBc"] for h in lpf["harmonics_145"]})
    ok &= sim.check(res, {"h2_out_dbc": (None, -60), "h3_out_dbc": (None, -60),
                          "h2_driver_dbc": (None, None), "h3_driver_dbc": (None, None)},
                    "2 m harmonics at RF_WB_TX_OUT (calc/tx_lpf.py, PHA-1+ estimate)")
    for name, sel in (("lpf", 0.0), ("thru", 1.8)):
        lets = []
        for tag, f in (("145", 145e6), ("290", 290e6), ("435", 435e6)):
            lets.append(f"ac lin 1 {f} {f}\nlet g{tag} = db(v(rf_wb_tx_out) / v(wbtx_drv_o))\n"
                        f"print g{tag}")
        # drive() sets WBTX_MOD_SEL high: replace that source
        bench = drive().replace("Vc_WBTX_MOD_SEL ", "* Vc_WBTX_MOD_SEL ") + f"""
Vmods WBTX_MOD_SEL 0 dc {sel}
Vdrv int_d 0 dc 0 ac 1
Rdrv int_d WBTX_DRV_O 1m
.control
""" + "\n".join(lets) + "\n.endc\n"
        r = sim.run(cir, bench, f"bench_wb_tx_out_{name}", rails=RAILS, clocks=False)
        if name == "lpf":
            if r.get("g145") is not None:
                for k in ("290", "435"):
                    if r.get(f"g{k}") is not None:
                        r[f"rej{k}"] = r["g145"] - r[f"g{k}"]
            ok &= sim.check(r, {"g145": (-3.0, 0.0), "rej290": (30, None), "rej435": (30, None)},
                            "output switch, 2 m low-pass selected (WBTX_MOD_SEL low)")
        else:
            ok &= sim.check(r, {"g435": (-1.5, 0.0)}, "output switch, through (WBTX_MOD_SEL high)")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
