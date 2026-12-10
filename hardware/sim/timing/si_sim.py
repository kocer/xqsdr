#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Signal-integrity estimate of the worst digital nets (ngspice, lossless
transmission line). Used by hardware/TIMING.md section 4.

No IBIS model was available for this work (analog.com refused the
automated download of ad9251.ibs / ad9744.ibs; the Lattice ECP5 IBIS
and the Infineon FX3 IBIS are not on a public direct link). Thus each
driver is a parametric model, swept over a bracket:

  driver   = PWL ramp 0 -> VCCIO (10-90 % time tr) + R_drv + package
             (L 1.5 nH, C 1 pF)
  receiver = package (L 1.5 nH) + C_in + ESD clamp diodes to VCC and GND
  line     = ngspice lossless T element, Z0 and TD from calc/pcb_impedance.py
             (0.15 mm Default track on L3: 71.8 ohm, 7.00 ps/mm; CLK50
             0.36 mm on L3: 49.8 ohm) and floor-plan lengths
             (floorplan_lengths.py, estimate column).

Bracket values (R_drv, tr, C_in) are ASSUMPTIONS unless a source is
given in the CASES table. The results show trends and the ringing risk,
not sign-off numbers. Replace the drivers with IBIS data when the models
are available (see TIMING.md section 8).

Checks per case (at the receiver die node):
  - overshoot above VCC and undershoot below GND (peak, V)
  - monotonic crossing of the receiver threshold band [VIL, VIH]: number
    of crossings of each band edge during one edge (1 = monotonic)
  - time in the band (VIL -> VIH) = edge time at the input
  - delay: driver ramp 50 % -> receiver crosses VCC / 2

Usage: python3 si_sim.py   (writes out/si_results.json and prints a table)
"""
import json
import os
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
PS_MM = 7.00e-12

# ------------------------------------------------------------------ cases
# Each case: name, vcc, vil, vih, list of branches (for a split clock),
# driver brackets, receiver C_in, series R and its position ("src" =
# at the driver, "rcv" = at the receiver, "both" = one R at each end;
# the bidirectional GPIF DQ lines).
DEF = 71.8      # ohm, 0.15 mm Default track on L3/L4 (calc/pcb_impedance.py)
CLK = 49.8      # ohm, CLK50 0.36 mm on L3

CASES = [
    dict(name="DAC_D (ECP5 LVCMOS33 8 mA -> AD9744), 22 ohm at the FPGA",
         vcc=3.3, vil=0.9, vih=2.1, rdrv=(20, 30, 45), tr=(0.5, 1.2),
         branches=[dict(z0=DEF, mm=49.3, rs=22, pos="src", cin=5e-12)]),
    dict(name="DAC_D, 22 ohm at the DAC (wrong end)",
         vcc=3.3, vil=0.9, vih=2.1, rdrv=(20, 30, 45), tr=(0.5, 1.2),
         branches=[dict(z0=DEF, mm=49.3, rs=22, pos="rcv", cin=5e-12)]),
    dict(name="DAC_D, 33 ohm at the FPGA (proposal)",
         vcc=3.3, vil=0.9, vih=2.1, rdrv=(20, 30, 45), tr=(0.5, 1.2),
         branches=[dict(z0=DEF, mm=49.3, rs=33, pos="src", cin=5e-12)]),
    dict(name="TXQ_D (ECP5 LVCMOS33 8 mA -> AD9744 #2), 22 ohm at the FPGA",
         vcc=3.3, vil=0.9, vih=2.1, rdrv=(20, 30, 45), tr=(0.5, 1.2),
         branches=[dict(z0=DEF, mm=61.7, rs=22, pos="src", cin=5e-12)]),
    dict(name="ADC_D (AD9251 1.8 V CMOS -> ECP5 LVCMOS18), 22 ohm at the ADC",
         vcc=1.8, vil=0.63, vih=1.17, rdrv=(30, 50, 80), tr=(0.4, 0.8),
         branches=[dict(z0=DEF, mm=45.7, rs=22, pos="src", cin=8e-12)]),
    dict(name="GPIF_PCLK (ECP5 LVCMOS18 -> FX3), 22 ohm at the FX3 (as drawn)",
         vcc=1.8, vil=0.45, vih=1.4, rdrv=(25, 40, 60), tr=(0.6, 1.5),
         branches=[dict(z0=DEF, mm=91.8, rs=22, pos="rcv", cin=5e-12)]),
    dict(name="GPIF_PCLK, 22 ohm moved to the FPGA end",
         vcc=1.8, vil=0.45, vih=1.4, rdrv=(25, 40, 60), tr=(0.6, 1.5),
         branches=[dict(z0=DEF, mm=91.8, rs=22, pos="src", cin=5e-12)]),
    dict(name="GPIF_DQ write (ECP5 LVCMOS18 -> FX3), 22 ohm at the FX3",
         vcc=1.8, vil=0.45, vih=1.4, rdrv=(25, 40, 60), tr=(0.6, 1.5),
         branches=[dict(z0=DEF, mm=100.1, rs=22, pos="rcv", cin=5e-12)]),
    dict(name="GPIF_DQ write, 22 ohm at the FX3 + 22 ohm at the FPGA (proposal)",
         vcc=1.8, vil=0.45, vih=1.4, rdrv=(25, 40, 60), tr=(0.6, 1.5),
         branches=[dict(z0=DEF, mm=100.1, rs=22, pos="both", cin=5e-12)]),
    dict(name="GPIF_DQ read (FX3 -> ECP5 LVCMOS18), 22 ohm at the FX3",
         vcc=1.8, vil=0.63, vih=1.17, rdrv=(25, 45, 70), tr=(0.5, 1.0),
         branches=[dict(z0=DEF, mm=100.1, rs=22, pos="src", cin=8e-12)]),
    dict(name="GPIF_DQ read, 22 ohm at the FX3 + 22 ohm at the FPGA (proposal)",
         vcc=1.8, vil=0.63, vih=1.17, rdrv=(25, 45, 70), tr=(0.5, 1.0),
         branches=[dict(z0=DEF, mm=100.1, rs=22, pos="both", cin=8e-12)]),
    dict(name="CLK_DACQ own output, 10 ohm (proposal)",
         vcc=3.3, vil=0.9, vih=2.1, rdrv=(35, 50, 70), tr=(0.3,),
         branches=[dict(z0=CLK, mm=62.4, rs=10, pos="src", cin=5e-12)]),
    dict(name="CLK_FPGA (LMK00105 bank A 1.8 V -> ECP5 P6), 33 ohm",
         vcc=1.8, vil=0.63, vih=1.17, rdrv=(35, 50, 70), tr=(0.25,),
         branches=[dict(z0=CLK, mm=33.8, rs=33, pos="src", cin=7e-12)]),
    dict(name="CLK_ADC (LMK00105 bank A -> AD9251 CLK+, CLK- 0.69 V), 33 ohm",
         vcc=1.8, vil=0.69, vih=0.69, rdrv=(35, 50, 70), tr=(0.25,),
         branches=[dict(z0=CLK, mm=60.5, rs=33, pos="src", cin=4e-12)]),
    dict(name="CLK_DAC + CLK_DACQ split at Q2 (as drawn: 2 x 33 ohm)",
         vcc=3.3, vil=0.9, vih=2.1, rdrv=(35, 50, 70), tr=(0.3,), split=True,
         branches=[dict(z0=CLK, mm=62.4, rs=33, pos="src", cin=5e-12),
                   dict(z0=CLK, mm=18.5, rs=33, pos="src", cin=5e-12)]),
    dict(name="CLK_DAC + CLK_DACQ split at Q2, 2 x 0 ohm",
         vcc=3.3, vil=0.9, vih=2.1, rdrv=(35, 50, 70), tr=(0.3,), split=True,
         branches=[dict(z0=CLK, mm=62.4, rs=0, pos="src", cin=5e-12),
                   dict(z0=CLK, mm=18.5, rs=0, pos="src", cin=5e-12)]),
    dict(name="CLK_DAC + CLK_DACQ split, lengths matched 62.4 mm, 2 x 10 ohm",
         vcc=3.3, vil=0.9, vih=2.1, rdrv=(35, 50, 70), tr=(0.3,), split=True,
         branches=[dict(z0=CLK, mm=62.4, rs=10, pos="src", cin=5e-12),
                   dict(z0=CLK, mm=62.4, rs=10, pos="src", cin=5e-12)]),
    dict(name="CLK_DACQ on its own LMK output, 33 ohm (proposal)",
         vcc=3.3, vil=0.9, vih=2.1, rdrv=(35, 50, 70), tr=(0.3,),
         branches=[dict(z0=CLK, mm=62.4, rs=33, pos="src", cin=5e-12)]),
]

T_EDGE = 1.0e-9      # start of the rising edge
T_HIGH = 7.0e-9      # start of the falling edge
T_STOP = 14e-9


def netlist(case, rdrv, tr):
    v = case["vcc"]
    tr_full = tr * 1e-9 / 0.8          # 10-90 % -> 0-100 % ramp
    lines = [f"* {case['name']}", ".option noacct",
             f"VCC vcc 0 {v}",
             f"VS s 0 PWL(0 0 {T_EDGE} 0 {T_EDGE + tr_full} {v} {T_HIGH} {v} "
             f"{T_HIGH + tr_full} 0)",
             f"RDRV s d1 {rdrv}", "LPD d1 d2 1.5n", "CPD d2 0 1p",
             ".model desd D(IS=1e-14 N=1.0 RS=2 CJO=0.3p)"]
    for k, br in enumerate(case["branches"]):
        a = f"b{k}a"; b = f"b{k}b"; r = f"rx{k}"
        td = br["mm"] * PS_MM
        if br["pos"] == "both":
            lines.append(f"RS{k} d2 {a} {br['rs']}")
            lines.append(f"T{k} {a} 0 {b}m 0 Z0={br['z0']} TD={td:.4e}")
            lines.append(f"RS{k}b {b}m {b} {br['rs']}")
            lines.append(f"LPR{k} {b} {r} 1.5n")
        elif br["pos"] == "src":
            lines.append(f"RS{k} d2 {a} {max(br['rs'], 1e-3)}")
            lines.append(f"T{k} {a} 0 {b} 0 Z0={br['z0']} TD={td:.4e}")
            lines.append(f"LPR{k} {b} {r} 1.5n")
        else:
            lines.append(f"T{k} d2 0 {a} 0 Z0={br['z0']} TD={td:.4e}")
            lines.append(f"RS{k} {a} {b} {max(br['rs'], 1e-3)}")
            lines.append(f"LPR{k} {b} {r} 1.5n")
        lines.append(f"CIN{k} {r} 0 {br['cin']}")
        lines.append(f"DUP{k} {r} vcc desd")
        lines.append(f"DDN{k} 0 {r} desd")
    lines += [".tran 2p {:.3e} 0 2p".format(T_STOP), ".control", "run",
              "wrdata {out} " + " ".join(f"v(rx{k})" for k in range(len(case["branches"]))),
              "quit", ".endc", ".end"]
    return "\n".join(lines) + "\n"


def crossings(t, y, level, t0, t1):
    n = 0
    for i in range(1, len(t)):
        if t0 <= t[i] <= t1 and (y[i - 1] - level) * (y[i] - level) < 0:
            n += 1
    return n


def first_cross(t, y, level, t0, rising=True):
    for i in range(1, len(t)):
        if t[i] < t0:
            continue
        if rising and y[i - 1] < level <= y[i]:
            return t[i - 1] + (level - y[i - 1]) / (y[i] - y[i - 1]) * (t[i] - t[i - 1])
        if not rising and y[i - 1] > level >= y[i]:
            return t[i - 1] + (level - y[i - 1]) / (y[i] - y[i - 1]) * (t[i] - t[i - 1])
    return float("nan")


def run_case(case, rdrv, tr):
    with tempfile.TemporaryDirectory() as td:
        data = os.path.join(td, "w.txt")
        cir = os.path.join(td, "c.cir")
        open(cir, "w").write(netlist(case, rdrv, tr).replace("{out}", data))
        subprocess.run(["ngspice", "-b", cir], check=True, capture_output=True, timeout=60)
        rows = [list(map(float, l.split())) for l in open(data) if l.strip()]
    t = [r[0] for r in rows]
    res = []
    v, vil, vih = case["vcc"], case["vil"], case["vih"]
    t_mid_r = T_EDGE + tr * 1e-9 / 0.8 / 2
    t_mid_f = T_HIGH + tr * 1e-9 / 0.8 / 2
    for k in range(len(case["branches"])):
        y = [r[2 * k + 1] for r in rows]
        rise = (T_EDGE, T_HIGH)
        fall = (T_HIGH, T_STOP)
        over = max(y) - v
        under = -min(y)
        mono = max(crossings(t, y, vil, *rise), crossings(t, y, vih, *rise),
                   crossings(t, y, vil, *fall), crossings(t, y, vih, *fall))
        t_il = first_cross(t, y, vil, T_EDGE, True)
        t_ih = first_cross(t, y, vih, T_EDGE, True)
        t_50 = first_cross(t, y, v / 2, T_EDGE, True)
        f_50 = first_cross(t, y, v / 2, T_HIGH, False)
        res.append(dict(branch=k, over_v=round(over, 3), under_v=round(under, 3),
                        crossings=mono,
                        band_ns=round((t_ih - t_il) * 1e9, 3),
                        delay_rise_ns=round((t_50 - t_mid_r) * 1e9, 3),
                        delay_fall_ns=round((f_50 - t_mid_f) * 1e9, 3)))
    return res


def main():
    os.makedirs(OUT, exist_ok=True)
    allres = []
    for case in CASES:
        print(f"\n{case['name']}")
        print(f"  {'Rdrv':>5} {'tr':>4} {'br':>2} {'over V':>7} {'under V':>8} "
              f"{'cross':>5} {'band ns':>8} {'tpd_r ns':>8} {'tpd_f ns':>8}")
        for rd in case["rdrv"]:
            for tr in case["tr"]:
                for r in run_case(case, rd, tr):
                    print(f"  {rd:5} {tr:4} {r['branch']:2} {r['over_v']:7.2f} {r['under_v']:8.2f} "
                          f"{r['crossings']:5} {r['band_ns']:8.3f} {r['delay_rise_ns']:8.3f} "
                          f"{r['delay_fall_ns']:8.3f}")
                    allres.append(dict(case=case["name"], rdrv=rd, tr_ns=tr, **r))
    json.dump(allres, open(os.path.join(OUT, "si_results.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
