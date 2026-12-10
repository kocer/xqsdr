#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Rail record sheet for the bring-up (BRINGUP.md sections 4 and 7).

Usage:
  check_rails.py template main > main_rails.csv    # empty record sheet
  check_rails.py template pa   > pa_rails.csv
  (write the measured voltage in the column "measured_V")
  check_rails.py check main main_rails.csv         # PASS / FAIL per rail

Limits:
  main board: TOL in hardware/sim/bench_power.py (imported, not copied).
  PA board:   limits of hardware/sim/bench_pa_power.py main() (copied
              below; that file has them inline). PA_VDRAIN is checked
              against PA_VIN, so write PA_VIN in the same sheet.
The script reads only the CSV file. It does not talk to the hardware.
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "hardware", "sim"))

# Test point of each main-board rail (schematic of 2026-12-10). "none" =
# measure at the output capacitor of the regulator.
MAIN_TP = {
    "VSYS": "TP101", "V5P6": "TP102", "V3P8": "TP103", "3V3_D": "TP104",
    "1V2_FX3": "TP105", "1V1_CORE": "TP106", "5V0_LNA": "TP107", "5V0_IF": "TP108",
    "5V0_HF": "TP109", "5V0_TX": "TP110", "5V0_USBC": "TP111", "3V3_LO1": "TP112",
    "3V3_LO2": "TP113", "3V3_CLK": "TP114", "3V3_A": "TP115", "1V8_A": "TP116",
    "1V8_D": "TP117", "2V5_AUX": "TP118", "V5P6_TX": "TP119", "5V0_TXMIX": "TP120",
    "5V0_IQ": "none (U7012 output)", "5V0_IQ2": "none (U7013 output)",
}
# PA board: bench_pa_power.py main(), TX case (limits [lo, hi] in volt).
PA_LIM = {"PA_V8": (8.0, 8.5), "PA_5V": (4.9, 5.3), "PA_3V3": (3.2, 3.4)}
PA_TP = {"PA_VIN": "TP1001", "PA_VDRAIN": "TP1002", "PA_V8": "TP1003",
         "PA_5V": "TP1004", "PA_3V3": "TP1005"}


def limits(board):
    if board == "main":
        import bench_power                       # no side effects at import
        return {r: bench_power.TOL[r] for r in MAIN_TP if r in bench_power.TOL}
    return dict(PA_LIM)


def template(board):
    tps = MAIN_TP if board == "main" else PA_TP
    lim = limits(board)
    w = csv.writer(sys.stdout)
    w.writerow(["rail", "test_point", "low_V", "high_V", "measured_V", "note"])
    for rail, tp in tps.items():
        lo, hi = lim.get(rail, ("", ""))
        w.writerow([rail, tp, lo, hi, "", ""])


def check(board, path):
    lim = limits(board)
    rows = list(csv.DictReader(open(path)))
    meas = {r["rail"]: r["measured_V"].strip() for r in rows}
    ok = True
    for r in rows:
        rail, v = r["rail"], r["measured_V"].strip()
        if not v:
            print(f"  ----  {rail:10s} not measured")
            continue
        x = float(v)
        if board == "pa" and rail == "PA_VDRAIN":
            vin = meas.get("PA_VIN")
            if not vin:
                print(f"  ----  {rail:10s} needs PA_VIN in the same sheet")
                continue
            lo, hi = float(vin) - 0.4, float(vin)        # bench_pa_power.py, TX case
        elif rail in lim:
            lo, hi = lim[rail]
        else:
            print(f"  info  {rail:10s} = {x:.3f} V (no limit)")
            continue
        good = lo <= x <= hi
        ok &= good
        print(f"  {'PASS' if good else 'FAIL'}  {rail:10s} = {x:.3f} V   limits [{lo}, {hi}]")
    return ok


def main(argv):
    if len(argv) >= 3 and argv[1] == "template" and argv[2] in ("main", "pa"):
        template(argv[2])
        return 0
    if len(argv) >= 4 and argv[1] == "check" and argv[2] in ("main", "pa"):
        return 0 if check(argv[2], argv[3]) else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
