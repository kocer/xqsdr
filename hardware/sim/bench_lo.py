#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench for sheet 08 (local oscillators, 2x MAX2871).

Checks:
1. Supplies: 3V3_LO1 / 3V3_LO2 current with CE and RFOUT_EN high
   (MAX2871 rev 4: 165 mA typ, 200 mA max per device); split rails
   VCC_PLL and VCC_DIG within 50 mV of the rail.
2. Reference input: the LMK00105 bank B output (sheet 02 models) through
   the 220/150 ohm divider gives 0.7 Vpp <= REF_IN <= 2.9 Vpp (sensitivity
   0.7 Vpp to VCC, VCC min 3.0 V; 0.1 V margin).
3. Disabled state: CE low -> supply current below 10 mA.
4. Loop filter: the R and C values are read from the netlist (not from the
   calculation), then the linear PLL model of calc/lo_loop.py gives the
   phase margin: >= 45 deg at the design point, >= 30 deg over N 37.5-150
   and KVCO 60-140 MHz/V (the planner limits N to 150, calc/lo_loop.py
   N_LOOP_MAX, review round 3 m8: N 187.5 gave 37 deg).
"""
import os
import re
import sys
import sim

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "calc")))
import lo_loop  # noqa: E402

RAILS = {"3V3_LO1": 3.3, "3V3_LO2": 3.3, "3V3_CLK": 3.3, "3V3_D": 3.3}


def ctrl(ce, rf):
    return "\n".join([f"Vce1 LO1_CE 0 dc {3.3 * ce}", f"Vce2 LO2_CE 0 dc {3.3 * ce}",
                      f"Vrf1 LO1_RFEN 0 dc {3.3 * rf}", f"Vrf2 LO2_RFEN 0 dc {3.3 * rf}"]) + "\n"


def parse_value(v):
    m = re.match(r"^([0-9.eE+-]+)\s*([a-zA-Z]*)", v)
    x = float(m.group(1))
    mult = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3,
            "meg": 1e6, "g": 1e9}
    suf = m.group(2).lower()
    for k in ("meg", "f", "p", "n", "u", "m", "k", "g"):
        if suf.startswith(k):
            return x * mult[k]
    return x


def loop_values(text, k):
    """C1 (CP-GND), R2 (CP-LF2), C2 (LF2-GND), R3 (CP-TUNE), C3 (TUNE-GND)."""
    cp, lf2, tune = f"LO{k}_CP", f"LO{k}_LF2", f"LO{k}_TUNE"
    found = {}
    for line in text.splitlines():
        t = line.split()
        if len(t) < 4 or t[0][0] not in "RC":
            continue
        a, b = t[1].upper(), t[2].upper()
        a, b = ("0" if a == "GND" else a), ("0" if b == "GND" else b)
        pair = {a, b}
        v = parse_value(t[3])
        if t[0][0] == "C" and pair == {cp, "0"}:
            found["C1"] = v
        elif t[0][0] == "R" and pair == {cp, lf2}:
            found["R2"] = v
        elif t[0][0] == "C" and pair == {lf2, "0"}:
            found["C2"] = v
        elif t[0][0] == "R" and pair == {cp, tune}:
            found["R3"] = v
        elif t[0][0] == "C" and pair == {tune, "0"}:
            found["C3"] = v
    return found


def main():
    cir = sim.netlist("main")
    text = cir[0]
    ok = True
    # ---------------------------------------------------------------- 1 + 2
    # CLK_BUF_OE high (FPGA configured): the LMK00105 outputs run (sheet 02
    # review B1: OE comes from the FPGA, 10 kohm pull-down).
    bench = ctrl(1, 1) + "Roe_drv CLK_BUF_OE int_oe 100\nVoe int_oe 0 dc 3.3\n" + """
.option method=gear reltol=1e-3
.tran 50p 3u 2u
.meas tran i_lo1 avg i(vstub_3v3_lo1) from=2.5u to=3u
.meas tran i_lo2 avg i(vstub_3v3_lo2) from=2.5u to=3u
.meas tran v_pll1 avg v(lo1_vpll) from=2.5u to=3u
.meas tran v_dig1 avg v(lo1_vdig) from=2.5u to=3u
.meas tran ref1_pp pp v(lo1_ref) from=2.5u to=3u
.meas tran ref2_pp pp v(lo2_ref) from=2.5u to=3u
"""
    r = sim.run(cir, bench, "bench_lo_on", rails=RAILS)
    ok &= sim.check(r, {"i_lo1": (-0.200, -0.140), "i_lo2": (-0.200, -0.140),
                        "v_pll1": (3.25, 3.31), "v_dig1": (3.25, 3.31),
                        "ref1_pp": (0.7, 2.9), "ref2_pp": (0.7, 2.9)},
                    "LO on: supplies and reference level")
    # ---------------------------------------------------------------- 3
    bench = ctrl(0, 0) + """
.op
.control
op
let i_off1 = i(vstub_3v3_lo1)
let i_off2 = i(vstub_3v3_lo2)
print i_off1 i_off2
.endc
"""
    r = sim.run(cir, bench, "bench_lo_off", rails=RAILS, clocks=False)
    ok &= sim.check(r, {"i_off1": (-0.010, 0.0), "i_off2": (-0.010, 0.0)}, "LO disabled (CE low)")
    # ---------------------------------------------------------------- 4
    for k in (1, 2):
        v = loop_values(text, k)
        print(f"== loop filter LO{k} from the netlist: "
              + ", ".join(f"{a}={b:.4g}" for a, b in sorted(v.items())))
        if len(v) != 5:
            print("   FAIL  loop filter parts not found")
            ok = False
            continue
        _, pm0, spur0 = lo_loop.margins(v, lo_loop.ICP, lo_loop.KVCO, lo_loop.N_DESIGN)
        worst = 999.0
        for n in (37.5, 60, 75, 112.5, 150):
            for kv in (60e6, 100e6, 140e6):
                worst = min(worst, lo_loop.margins(v, lo_loop.ICP, kv, n)[1])
        res = {"pm_design": pm0, "pm_worst": worst, "g_fpfd": spur0}
        ok &= sim.check(res, {"pm_design": (45, None), "pm_worst": (30, None),
                              "g_fpfd": (None, -80)}, f"LO{k} loop stability")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
