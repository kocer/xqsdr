#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: PA power sheet (01) in DC operating points, board netlist.

  TX at 13.8 V, 11.0 V and 15.0 V input: rails PA_V8 (8.24 V), PA_5V
    (5.09 V), PA_3V3 (3.3 V); PHA-13HLN+ pin 3 voltage (8.0 V, data
    sheet operating point); drain voltage; input current; LDO dissipation.
  RX at 13.8 V: input current (drain and driver off).
  Reverse polarity (-13.8 V on the input): input current below 1 mA,
    PA_VIN between -1 V and 0 V (the body-diode leakage, about 1 uA,
    flows into the SMBJ16A forward direction: PA_VIN rests near -0.7 V
    at microamps). The first LM317 model gave +0.94 V here (its
    constant Iq and an output that could sink biased the rails); a
    positive PA_VIN with a reversed input is a model error.
The drain-switch inrush and the sequence are in bench_pa_bias.py.
"""
import sys

import sim
import pa_bench as PB

# Reverse polarity: start values (without them gmin and source stepping
# fail and ngspice prints a non-solution with the reverse FET on).
REV_NODESET = (".nodeset v(pa_vin)=-0.5 v(pa_rev_g)=0 v(pa_vin_f)=-13.7 v(pa_v8)=-0.4 "
               "v(pa_5v)=-0.4 v(pa_3v3)=0 v(pa_vdrain)=0")
PRINT = ("v(pa_vin) v(pa_vdrain) v(pa_v8) v(pa_5v) v(pa_3v3) v(pa_v8_drv) v(pa_drv_out) "
         "i(vin_raw) i(vmd1) i(vmd2)")


def op(text, name, vin, tx):
    bench = "\n".join([PB.world("60-40m", vin=vin, ptt=tx), PB.load_r(50), "Rrf RF_HF_TX_OUT 0 50",
                       PB.opts(), PB.nodeset(tx=tx, vin=abs(vin)) if vin > 0 else REV_NODESET,
                       ".control", "op", f"print {PRINT}", ".endc"])
    r = sim.run(text, bench, f"bench_pa_power_{name}")
    import re
    v = {m.group(1).lower(): float(m.group(2)) for m in
         re.finditer(r"^(v\(\S+\)|i\(\S+\))\s*=\s*([-+0-9.eE]+)", open(r["_log"]).read(), re.M)}
    v["_errors"] = r["_errors"]
    return v


def chk(v, lim):
    ok = not v["_errors"]
    if v["_errors"]:
        print("   ngspice:", v["_errors"][:3])
    for k, (lo, hi) in lim.items():
        x = v.get(k)
        good = x is not None and (lo is None or x >= lo) and (hi is None or x <= hi)
        ok &= good
        print(f"   {'PASS' if good else 'FAIL'}  {k:14s} = {x!s:>14}   limits [{lo}, {hi}]")
    return ok


def main():
    text = PB.netlist()
    ok = True
    for vin in (13.8, 11.0, 15.0):
        v = op(text, f"tx_{vin}", vin, True)
        iin = -v.get("i(vin_raw)", 0)
        print(f"== TX, {vin} V input: input current {iin:.3f} A, {iin * vin:.1f} W")
        ok &= chk(v, {"v(pa_v8)": (8.0, 8.5), "v(pa_5v)": (4.9, 5.3), "v(pa_3v3)": (3.2, 3.4),
                      "v(pa_drv_out)": (7.6, 8.4), "i(vmd1)": (1.45, 1.55), "i(vmd2)": (1.45, 1.55),
                      "v(pa_vdrain)": (vin - 0.4, vin)})
        p8 = (v["v(pa_vin)"] - v["v(pa_v8)"]) * 0.26
        p5 = (v["v(pa_vin)"] - v["v(pa_5v)"]) * 0.20
        print(f"   info  LM317 dissipation: PA_V8 about {p8:.2f} W, PA_5V about {p5:.2f} W (estimated load)")
    v = op(text, "rx", 13.8, False)
    iin = -v.get("i(vin_raw)", 0)
    print(f"== RX, 13.8 V input")
    ok &= chk(dict(v, iin=iin), {"iin": (None, 0.2), "v(pa_vdrain)": (None, 1.0),
                                 "v(pa_v8_drv)": (None, 0.5)})
    v = op(text, "reverse", -13.8, False)
    iin = abs(v.get("i(vin_raw)", 1))
    print("== reverse polarity, -13.8 V input")
    ok &= chk(dict(v, iin=iin), {"iin": (None, 1e-3), "v(pa_vin)": (-1.0, 0.0)})
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
