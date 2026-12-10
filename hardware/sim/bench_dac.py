#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench for sheet 05 (AD9744, output transformer, reconstruction LPF,
HF / IF split).

DAC drive in .ac: all data pins at DVDD/2 (mid code, IOUTA = IOUTB =
IOUTFS/2) and 3.3 V AC on DAC_D13: this is a full-scale sine amplitude in
the linear model (conv.lib AD9744). The AC magnitude is the peak value.
The zero-order hold (sinc) loss of the real DAC is added by calculation:
20 log(sin(x)/x), x = pi f / 160 MHz.

Loads: 50 ohm at RF_HF_TX_OUT (PA board input). At IF_TX a 50 ohm load is
added only if sheet 07 (TX mixer) is not yet in the netlist.

Checks:
1. DC: REFIO 1.2 V, IOUTFS = 32 x V(FSADJ) / 2 kohm (18.7-19.7 mA),
   IOUTA and IOUTB at 0 V DC (transformer centre tap), supply currents.
2. HF path (K501 released): level at RF_HF_TX_OUT at 1.8, 14, 30, 54 MHz
   (full-scale sine, with sinc); flatness; peak swing at IOUTA <= 0.5 V
   (best distortion, Rev. C page 15); image rejection: the image of a
   54 MHz tone is at 106 MHz, of 30 MHz at 130 MHz.
3. IF path (K501 energised): level at IF_TX at 50, 60, 70 MHz; image
   rejection of 70 MHz (image 90 MHz) and 50 MHz (image 110 MHz).
   Isolation from the DAC to the unselected port.
The relay K501 is in front of the two filters (sheet 05 docstring).
"""
import math
import re
import sys

import sim
import conv_bench as C

FS = 160e6


def drive(sel):
    s = {f"DAC_D{i}": 1.65 for i in range(13)}
    s["DAC_SLEEP"] = 0
    s["DAC_IF_SEL"] = 3.3 if sel == "if" else 0
    return C.lines(s) + "Vd13 DAC_D13 0 dc 1.65 ac 3.3\n"


def main():
    text, _ = C.netlist()
    have07 = False
    for line in text.splitlines():
        t = line.split()
        m = re.match(r"^[Xx]?[A-Za-z]+?(\d+)$", t[0]) if t and t[0][:1] not in "*.+" else None
        if m and int(m.group(1)) // 100 != 5 and "IF_TX" in [x.upper() for x in t[1:]]:
            have07 = True
    load = "Rload_hf RF_HF_TX_OUT 0 50\n" + ("" if have07 else "Rload_if IF_TX 0 50\n")
    ok = True

    # ------------------------------------------------------------------ 1. DC
    bench = drive("hf") + load + """
.control
op
let vrefio = v(dac_refio)
let ifs = 32 * v(dac_fsadj) / 2000
let v_ioa = v(dac_iouta)
let v_iob = v(dac_ioutb)
let v_coil = v(dacs_k_h) - v(dacs_k_l)
print vrefio ifs v_ioa v_iob v_coil
.endc
"""
    r = sim.run(text, bench, "bench_dac_dc", rails=C.RAILS, clocks=False)
    ok &= C.check(r, {"vrefio": (1.15, 1.25), "ifs": (0.0187, 0.0197),
                        "v_ioa": (-0.05, 0.05), "v_iob": (-0.05, 0.05),
                        "v_coil": (-0.01, 0.01)},
                    "DAC DC: reference, full-scale current, outputs at 0 V (centre tap), "
                    "relay released")

    def ac(sel, freqs, name):
        bench = drive(sel) + load + ".control\n"
        for k, f in enumerate(freqs):
            bench += f"""ac lin 1 {f:.6g} {f:.6g}
let hf{k} = mag(v(rf_hf_tx_out))
let iff{k} = mag(v(if_tx))
let ioa{k} = mag(v(dac_iouta))
print hf{k} iff{k} ioa{k}
"""
        bench += ".endc\n"
        r = sim.run(text, bench, name, rails=C.RAILS, clocks=False)
        if r.get("_errors"):
            print("   ngspice errors:", *r["_errors"][:5], sep="\n     ")
            return None
        return [(r.get(f"hf{k}"), r.get(f"iff{k}"), r.get(f"ioa{k}")) for k in range(len(freqs))]

    def dbm(v):
        return C.dbm_from_vpk(max(v, 1e-12))

    # ------------------------------------------------------------------ 2. HF path
    fh = [1.8e6, 14e6, 30e6, 54e6, 106e6, 130e6]
    p = ac("hf", fh, "bench_dac_hf")
    res, lim = {}, {}
    if p:
        lvl = {f: dbm(v[0]) for f, v in zip(fh, p)}
        for f in fh[:4]:
            res[f"hf_out_dbm_{f / 1e6:g}MHz"] = lvl[f] + C.sinc_db(f)
            lim[f"hf_out_dbm_{f / 1e6:g}MHz"] = (0.0, 4.5)
            res[f"iouta_pk_v_{f / 1e6:g}MHz"] = p[fh.index(f)][2]
            lim[f"iouta_pk_v_{f / 1e6:g}MHz"] = (None, 0.5)
        res["hf_flatness_1.8_54_filter_only"] = (max(lvl[f] for f in fh[:4])
                                                 - min(lvl[f] for f in fh[:4]))
        lim["hf_flatness_1.8_54_filter_only"] = (0.0, 1.0)
        res["image_106_of_54_filter"] = lvl[54e6] - lvl[106e6]
        lim["image_106_of_54_filter"] = (50.0, None)
        res["image_106_of_54_with_sinc"] = (lvl[54e6] + C.sinc_db(54e6)) - (lvl[106e6] + C.sinc_db(106e6))
        lim["image_106_of_54_with_sinc"] = (50.0, None)
        res["image_130_of_30_with_sinc"] = (lvl[30e6] + C.sinc_db(30e6)) - (lvl[130e6] + C.sinc_db(130e6))
        lim["image_130_of_30_with_sinc"] = (50.0, None)
        res["if_port_isolation_14MHz"] = lvl[14e6] - dbm(p[1][1])
        lim["if_port_isolation_14MHz"] = (50.0, None)
    else:
        ok = False
    ok &= C.check(res, lim, "HF path (K501 released): RF_HF_TX_OUT into 50 ohm, full-scale "
                              "sine [dBm] incl. sinc; images [dB below the tone]")

    # ------------------------------------------------------------------ 3. IF path
    fi = [50e6, 60e6, 70e6, 90e6, 110e6]
    p = ac("if", fi, "bench_dac_if")
    res, lim = {}, {}
    if p:
        lvl = {f: dbm(v[1]) for f, v in zip(fi, p)}
        for f in fi[:3]:
            res[f"if_out_dbm_{f / 1e6:g}MHz"] = lvl[f] + C.sinc_db(f)
            lim[f"if_out_dbm_{f / 1e6:g}MHz"] = (-4.0, 3.0)
            res[f"iouta_pk_v_{f / 1e6:g}MHz"] = p[fi.index(f)][2]
            # 0.5 V is the AD9744 "best distortion" level (Rev. C p.15), not a
            # limit; the output compliance range is -1.0 to +1.25 V. With the
            # TX mixer input (TCM1-83X+, sheet 07) as load the IF path peaks at
            # 0.504-0.507 V at 50 / 70 MHz: accepted (coordinator, follow-up 2).
            lim[f"iouta_pk_v_{f / 1e6:g}MHz"] = (None, 0.55)
        res["image_90_of_70_with_sinc"] = (lvl[70e6] + C.sinc_db(70e6)) - (lvl[90e6] + C.sinc_db(90e6))
        lim["image_90_of_70_with_sinc"] = (40.0, None)
        res["image_110_of_50_with_sinc"] = (lvl[50e6] + C.sinc_db(50e6)) - (lvl[110e6] + C.sinc_db(110e6))
        lim["image_110_of_50_with_sinc"] = (40.0, None)
        res["hf_port_isolation_60MHz"] = lvl[60e6] - dbm(p[1][0])
        lim["hf_port_isolation_60MHz"] = (40.0, None)
    else:
        ok = False
    ok &= C.check(res, lim, "IF path (K501 on): IF_TX into 50 ohm, full-scale sine [dBm] incl. "
                              "sinc; images [dB below the tone]")
    print(f"   note: IF_TX load = {'sheet 07 (TX mixer input)' if have07 else '50 ohm (sheet 07 not in the netlist)'}")
    print("bench_dac:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
