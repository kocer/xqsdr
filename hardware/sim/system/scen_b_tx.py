#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""S5 scenarios b and d3: transmit through the complete system.

Path: AD9744 (DAC_D13 sine, conv.lib model) - ADT4-6T+ - K501 released -
dac_lpf_54m - RF_HF_TX_OUT (J501) - coax 1 m - J2001 PB_RF_HF_TX_OUT - PA
(pad, PHA-13HLN+, ADT4-6T+, 2x PD55015, LPF of the band, T/R relay,
coupler) - PA_ANT - load to the shell island. Coupler sample J6003 - coax
- J1102 - K401 energised - ADC channel B. RX return J6001 (shorted by the
T/R relay) - coax - J301 main HF RX front end (bypass, PE4312 at its
power-up state 31.5 dB).

Operating point: system.settle() runs power-up, PTT and the bias servo
(60 ms, no RF) and writes every node voltage; the RF run starts from it
(.nodeset + .op), then 25 RF periods (dt = T/120). The fourier analysis
uses the last period.

DAC level: dBFS = digital sine amplitude. The ZOH (sinc) loss at f is put
on the amplitude. Levels per band: -20 dBFS (small signal), the level for
15 W at the antenna (two iterations), 0 dBFS (full scale: overdrive).
Image at 160 MHz - f: .ac run from the DAC to the antenna;
image (dBc) = 20 log(f / (160 MHz - f)) (ZOH) + |H(f_img)| - |H(f)|.

Limits (DECISIONS 6, bench_pa_chain, CONNECTIONS 6, gen_03_hf_rx):
  15 W at the antenna (14.85 W min) with <= -1 dBFS (1 dB DPD headroom,
  ASSUMED; the DAC sheet plans about 3 dB);
  H2, H3, image <= -43 dBc (20 m), <= -60 dBc (6 m);
  VDS max < 36 V; no fault latch at 15 W;
  coupler sample at J1102 -10..0 dBm at 15 W; ADC channel B <= -3 dBFS
  (ASSUMED headroom) at 15 W;
  leakage into J301 (main HF RX IN) during transmit <= +15 dBm (ASSUMED:
  10 dB below the front-end survival level +25 dBm, gen_03_hf_rx).
Scenario d3 (antenna open / short, sub-command "ant"): the 15 W level
into PA_ANT open (1 Mohm) and short (10 mohm), 150 periods (20 m) /
300 periods (6 m): VDS max (BVDSS 40 V), reflected detector, fault
latch and bias kill time.
Usage: scen_b_tx.py [tx|ant] [band ...]
"""
import json
import math
import os
import sys

import system as S

F = {"30-20m": 14.2e6, "6m": 52.0e6}
LIM_H = {"30-20m": -43.0, "6m": -60.0}


def fourier_meas(f, names):
    return [f"fourier {f:.6g} {n}" for n in names]


def tx_run(band, ns, dbfs, ncyc=25, ant="Rant PB_PA_ANT PB_PA_ANT_SH 50", tag="", nper=120,
           trip=False):
    f = F[band]
    T = ncyc / f
    dt = 1 / (f * nper)
    t0 = T - 10 / f
    name = f"scen_b_{band.replace('-', '')}_{tag or ('%+.1f' % dbfs).replace('.', 'p')}"
    L = S.tx_static(band, f, ant=ant) + S.dac_drive(f, dbfs)
    L += [f".include {ns}",
          ".options method=gear reltol=1e-4 abstol=1e-9 vntol=1e-5 itl1=1000 itl4=200",
          ".control",
          f"tran {dt:.4g} {T:.6g} 0 {dt:.4g}",
          "let vo = v(pb_pa_ant) - v(pb_pa_ant_sh)",
          "let vb = v(adc_vinb_p) - v(adc_vinb_n)",
          f"meas tran vds1_max max v(pb_int_dm1) from={t0} to={T}",
          f"meas tran vds2_max max v(pb_int_dm2) from={t0} to={T}",
          f"meas tran vds_max_all max v(pb_int_dm1) from=0 to={T}",
          f"meas tran vclamp max v(pb_pa_clamp) from={t0} to={T}",
          f"meas tran fault_max max v(pb_pa_fault) from=0 to={T}",
          f"meas tran fault_end find v(pb_pa_fault) at={T - 2 * dt:.6g}",
          f"meas tran bias_en_end find v(pb_pa_bias_en) at={T - 2 * dt:.6g}",
          "let idsum = i(vpbmd1) + i(vpbmd2)",
          f"meas tran refl_det avg v(pb_pa_refl_det) from={t0} to={T}",
          f"meas tran refl_th avg v(pb_pa_refl_th) from={t0} to={T}",
          f"meas tran fwd_det avg v(pb_pa_fwd_det) from={t0} to={T}",
          f"meas tran clamp_sns max v(pb_pa_clamp_sns) from=0 to={T}",
          f"meas tran ovp_ref avg v(pb_pa_ovp_ref) from={t0} to={T}",
          f"meas tran id_avg avg idsum from={t0} to={T}",
          f"meas tran vb_pk max vb from={t0} to={T}",
          f"meas tran vb_min min vb from={t0} to={T}",
          f"meas tran vrx_pk max v(rf_hf_rx_in) from={t0} to={T}",
          f"meas tran vbpf_pk max v(rf_hf_bpf_out) from={t0} to={T}"]
    if trip:
        L += [f"meas tran t_fault when v(pb_pa_fault)=1.65 rise=1",
              f"meas tran t_biasoff when v(pb_pa_bias_en)=1.65 fall=1",
              f"meas tran t_gateoff when v(pb_pa_g_1)=1.0 fall=1",
              f"meas tran refl_det_max max v(pb_pa_refl_det) from=0 to={T}",
              f"meas tran clamp_sns_max max v(pb_pa_clamp_sns) from=0 to={T}",
              f"meas tran id_end avg idsum from={t0} to={T}"]
    if trip:
        L += S.wr(os.path.join(S.OUT, name + ".dat"),
                  ["v(pb_pa_clamp)", "v(pb_pa_clamp_sns)", "v(pb_pa_fault)", "v(pb_pa_bias_en)",
                   "v(pb_int_dm1)", "v(pb_pa_refl_det)", "v(pb_pa_g_1)"])
    L += fourier_meas(f, ["vo", "v(rf_hf_tx_out)", "v(pb_rf_hf_tx_out)", "vb",
                          "v(rf_hf_rx_in)", "v(rf_paif_cpl_j)", "v(rf_hf_bpf_out)"])
    L += [".endc"]
    res = S.run(name, "\n".join(L), rails=S.MAIN_RAILS)
    out = open(res["_log"], errors="replace").read()
    r = {k: v for k, v in res.items() if not k.startswith("_")}
    r["errors"] = res["_errors"][:3]
    r["runtime_s"] = res["_runtime_s"]
    r["dbfs"] = dbfs
    dbm = lambda v, z=50.0: 10 * math.log10(max(v, 1e-12) ** 2 / (2 * z) / 1e-3)
    h = S.fourier(out, "vo")
    if h.get(1):
        r["pout_w"] = h[1] ** 2 / 100.0
        for k in (2, 3, 4, 5):
            if h.get(k):
                r[f"h{k}_dbc"] = 20 * math.log10(max(h[k], 1e-12) / h[1])
    for key, nm in (("j501_dbm", "v(rf_hf_tx_out)"), ("pa_in_dbm", "v(pb_rf_hf_tx_out)"),
                    ("j301_dbm", "v(rf_hf_rx_in)"), ("j1102_dbm", "v(rf_paif_cpl_j)"),
                    ("bpf_out_dbm", "v(rf_hf_bpf_out)")):
        hh = S.fourier(out, nm)
        if hh.get(1):
            r[key] = dbm(hh[1])
    hb = S.fourier(out, "vb")
    if hb.get(1):
        r["adcb_dbfs"] = 20 * math.log10(hb[1] / 1.0)   # 2 V p-p differential = 0 dBFS
    return r


def image_ac(band, ns):
    """Small-signal transfer from the DAC to the antenna at f and 160 MHz - f."""
    f = F[band]
    fi = 160e6 - f
    name = f"scen_b_{band.replace('-', '')}_ac"
    L = S.tx_static(band, f)
    L += [f"Vdac{i} DAC_D{i} 0 dc 1.65" for i in range(13)]
    L += ["Vdac13 DAC_D13 0 dc 1.65 ac 3.3", f".include {ns}",
          ".options method=gear reltol=1e-4 abstol=1e-9 vntol=1e-5 itl1=1000",
          ".control", f"ac lin 1 {f:.6g} {f:.6g}",
          "let g = db(v(pb_pa_ant) - v(pb_pa_ant_sh))", "print g", "let gj = db(v(rf_hf_tx_out))",
          "print gj",
          f"ac lin 1 {fi:.6g} {fi:.6g}",
          "let gi = db(v(pb_pa_ant) - v(pb_pa_ant_sh))", "print gi", "let gji = db(v(rf_hf_tx_out))",
          "print gji", ".endc"]
    res = S.run(name, "\n".join(L), rails=S.MAIN_RAILS)
    zoh = 20 * math.log10(f / fi)
    r = {"g_ant_f": res.get("g"), "g_ant_img": res.get("gi"), "g_j501_f": res.get("gj"),
         "g_j501_img": res.get("gji"), "runtime_s": res["_runtime_s"], "errors": res["_errors"][:3]}
    if r["g_ant_f"] is not None and r["g_ant_img"] is not None:
        r["img_ant_dbc"] = zoh + r["g_ant_img"] - r["g_ant_f"]
        r["img_j501_dbc"] = zoh + r["g_j501_img"] - r["g_j501_f"]
    return r


def main_tx(bands):
    p = os.path.join(S.OUT, "scen_b.json")
    allres = json.load(open(p)) if os.path.exists(p) else {}
    ok = True
    for band in bands:
        f = F[band]
        ns, sres = S.settle(band, f)
        print(f"== {band}: settle run {sres['_runtime_s']} s, errors {sres['_errors'][:2]}", flush=True)
        runs = {}
        ss = tx_run(band, ns, -20.0)
        runs["ss"] = ss
        if "pout_w" not in ss:
            print("   small-signal run failed:", ss.get("errors"))
            ok = False
            continue
        g = 10 * math.log10(ss["pout_w"] * 1e3) + 20.0     # antenna dBm at 0 dBFS (linear)
        d = 41.76 - g + 0.8
        r = None
        for _ in range(3):
            d = min(d, 0.0)
            r = tx_run(band, ns, round(d, 2))
            if "pout_w" not in r:
                break
            err = 10 * math.log10(15.0 / r["pout_w"])
            if abs(err) < 0.1 or d >= 0.0:
                break
            d += 1.3 * err
        runs["p15"] = r
        runs["fs"] = tx_run(band, ns, 0.0)
        runs["ac"] = image_ac(band, ns)
        allres[band] = runs
        json.dump(allres, open(p, "w"), indent=1)
        ok &= report_tx(band, runs)
    return ok


def report_tx(band, runs):
    r, ss, fs, ac = runs["p15"] or {}, runs["ss"], runs["fs"], runs["ac"]
    lim = LIM_H[band]
    g_ss = 10 * math.log10(ss["pout_w"] * 1e3) - ss.get("pa_in_dbm", float("nan"))
    rows = [
        ("small signal: J501 level at -20 dBFS (dBm)", ss.get("j501_dbm"), None, None, "dBm"),
        ("small signal: PA input to antenna gain (dB)", g_ss, None, None, "dB"),
        ("15 W: DAC level (dBFS)", r.get("dbfs"), None, -1.0, "dBFS"),
        ("15 W: J501 level (dBm)", r.get("j501_dbm"), None, None, "dBm"),
        ("15 W: PA input after 1 m coax (dBm)", r.get("pa_in_dbm"), None, None, "dBm"),
        ("15 W: antenna power (W)", r.get("pout_w"), 14.85, None, "W"),
        ("15 W: H2 at antenna (dBc)", r.get("h2_dbc"), None, lim, "dBc"),
        ("15 W: H3 at antenna (dBc)", r.get("h3_dbc"), None, lim, "dBc"),
        ("15 W: H4 at antenna (dBc)", r.get("h4_dbc"), None, lim, "dBc"),
        ("15 W: H5 at antenna (dBc)", r.get("h5_dbc"), None, lim, "dBc"),
        ("image 160 MHz - f at antenna (dBc, AC)", ac.get("img_ant_dbc"), None, lim, "dBc"),
        ("image 160 MHz - f at J501 (dBc, AC)", ac.get("img_j501_dbc"), None, None, "dBc"),
        ("15 W: VDS max (V)", max(r.get("vds1_max", 0), r.get("vds2_max", 0)) or None, None, 36.0, "V"),
        ("15 W: drain current (A)", r.get("id_avg"), None, None, "A"),
        ("15 W: fault latch max (V)", r.get("fault_max"), None, 0.8, "V"),
        ("15 W: coupler sample at J1102 (dBm)", r.get("j1102_dbm"), -10.0, 0.0, "dBm"),
        ("15 W: ADC channel B (dBFS)", r.get("adcb_dbfs"), None, -3.0, "dBFS"),
        ("15 W: leakage at J301 main HF RX IN (dBm)", r.get("j301_dbm"), None, 15.0, "dBm"),
        ("15 W: level at RF_HF_BPF_OUT (dBm)", r.get("bpf_out_dbm"), None, None, "dBm"),
        ("0 dBFS: antenna power (W)", fs.get("pout_w"), None, None, "W"),
        ("0 dBFS: J501 level (dBm)", fs.get("j501_dbm"), None, None, "dBm"),
        ("0 dBFS: VDS max over the run (V)", fs.get("vds_max_all"), None, 40.0, "V"),
        ("0 dBFS: clamp node max (V)", fs.get("vclamp"), None, None, "V"),
        ("0 dBFS: fault latch at end (V)", fs.get("fault_end"), None, None, "V"),
        ("0 dBFS: ADC channel B (dBFS)", fs.get("adcb_dbfs"), None, 0.0, "dBFS"),
        ("0 dBFS: H2 / H3 at antenna (dBc)", max(fs.get("h2_dbc", -999), fs.get("h3_dbc", -999)),
         None, None, "dBc"),
        ("run time: 15 W run (s)", r.get("runtime_s"), None, None, "s"),
    ]
    for k in ("ss", "p15", "fs"):
        if runs[k] and runs[k].get("errors"):
            print(f"   ngspice ({k}):", runs[k]["errors"])
    ok, _ = S.report(rows, f"scenario b, {band} ({F[band] / 1e6:.1f} MHz)")
    return ok


def main_ant(bands):
    p = os.path.join(S.OUT, "scen_d3.json")
    allres = json.load(open(p)) if os.path.exists(p) else {}
    pb = json.load(open(os.path.join(S.OUT, "scen_b.json")))
    ok = True
    for band in bands:
        ns = os.path.join(S.OUT, f"settle_{band.replace('-', '')}.nodeset")
        dbfs = pb[band]["p15"]["dbfs"]
        ncyc = 150 if band == "30-20m" else 300
        res = {}
        for tag, r, d in (("open", "1e6", dbfs), ("short", "0.01", dbfs), ("fs50", "50", 0.0)):
            res[tag] = tx_run(band, ns, d, ncyc=ncyc, ant=f"Rant PB_PA_ANT PB_PA_ANT_SH {r}",
                              tag=tag, nper=100, trip=True)
        allres[band] = res
        json.dump(allres, open(p, "w"), indent=1)
        rows = []
        for tag in ("open", "short", "fs50"):
            x = res[tag]
            rows += [
                (f"{tag}: VDS max (V)", x.get("vds_max_all"), None, 40.0, "V"),
                (f"{tag}: reflected detector max (V)", x.get("refl_det_max"), None, None, "V"),
                (f"{tag}: reflected trip threshold (V)", x.get("refl_th"), None, None, "V"),
                (f"{tag}: fault latch set (us)", x.get("t_fault") and x["t_fault"] * 1e6, None, None, "us"),
                (f"{tag}: bias enable low (us)", x.get("t_biasoff") and x["t_biasoff"] * 1e6, None, None, "us"),
                (f"{tag}: gate < 1 V (us)", x.get("t_gateoff") and x["t_gateoff"] * 1e6, None, None, "us"),
                (f"{tag}: power into the load, last period (W)", x.get("pout_w"), None, None, "W"),
                (f"{tag}: clamp node max, last 10 periods (V)", x.get("vclamp"), None, None, "V"),
                (f"{tag}: clamp sense max (trip 2.5 V)", x.get("clamp_sns_max"), None, None, "V"),
                (f"{tag}: drain current, last 10 periods (A)", x.get("id_end"), None, None, "A"),
                (f"{tag}: leakage at J301 (dBm)", x.get("j301_dbm"), None, 15.0, "dBm"),
                (f"{tag}: run time (s)", x.get("runtime_s"), None, None, "s"),
            ]
            if x.get("errors"):
                print(f"   ngspice ({tag}):", x["errors"])
        good, _ = S.report(rows, f"scenario d3, antenna open/short at {dbfs:.2f} dBFS, "
                                 f"and 0 dBFS into 50 ohm (fs50), {band}")
        ok &= good
    return ok


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "tx"
    if cmd == "fs50":       # 0 dBFS into 50 ohm, 150 / 300 periods, with waveforms
        for band in sys.argv[2:] or list(F):
            ns = os.path.join(S.OUT, f"settle_{band.replace('-', '')}.nodeset")
            x = tx_run(band, ns, 0.0, ncyc=150 if band == "30-20m" else 300, tag="fs50",
                       nper=100, trip=True)
            print(band, {k: x.get(k) for k in ("pout_w", "vds_max_all", "vclamp", "clamp_sns_max",
                                               "t_fault", "t_biasoff", "id_end", "runtime_s",
                                               "errors")}, flush=True)
        sys.exit(0)
    bands = sys.argv[2:] or list(F)
    ok = main_tx(bands) if cmd == "tx" else main_ant(bands)
    sys.exit(0 if ok else 1)
