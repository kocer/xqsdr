#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: junction temperature of the two PD55015-E (calculation).

Thermal path (DECISIONS.md 6.1): junction to heat sink 3.5-3.8 K/W design
value (RthJC 1.2-1.3 C/W + via field 0.65-1.15 K/W + interfaces; ST test
board measurement 2.5 K/W). Heat sink at most 55 C (35 C ambient,
Rsa <= 0.4 K/W with fan). Tj max 165 C (Table 2).
Dissipation per device:
  idle, bias on, no RF (the worst case of class A): VDS x Idq, with VDS =
    supply - shunt - choke DCR - switch drops (bench_pa_logic case A:
    13.65 V at the drains for 13.8 V input); at 15 V input about 14.85 V;
  15 W output per band: pdis1/pdis2 from bench_pa_chain.json;
  100 % bias PWM (1.96 A, setpoint limit, MCU fault).
Over-temperature trip: NTC at 60.4 C (sheet 04), assumed equal to the heat
sink (worst case): Tj at trip with the idle dissipation.
Limits: Tj <= 150 C in normal operation (Ths 55 C, 13.8 V and 15 V);
Tj <= 165 C at the trip point and for the 100 % PWM fault at 13.8 V.
"""
import json
import os
import sys

import sim

RTH = (3.5, 3.8)
THS = 55.0
TRIP = 60.4
IDQ = 1.65
IMAX = 1.96


def main():
    ok = True
    path = os.path.join(sim.OUT, "bench_pa_chain.json")
    chain = json.load(open(path)) if os.path.exists(path) else {}
    cases = [("idle, 13.8 V", 13.65 * IDQ, THS, 150.0),
             ("idle, 15.0 V", 14.85 * IDQ, THS, 150.0),
             ("100 % PWM fault, 13.8 V", 13.6 * IMAX, THS, 165.0),
             ("OT trip point, 15.0 V idle", 14.85 * IDQ, TRIP, 165.0),
             ("OT trip point, 13.8 V idle", 13.65 * IDQ, TRIP, 165.0)]
    for band, r in chain.items():
        if "pdis1" in r:
            cases.append((f"15 W {band}", max(r["pdis1"], r["pdis2"]), THS, 150.0))
    print(f"== junction temperature, Rth(j-hs) {RTH[0]}-{RTH[1]} K/W")
    for name, p, ths, lim in cases:
        tj = [ths + p * r for r in RTH]
        good = tj[1] <= lim
        ok &= good
        print(f"   {'PASS' if good else 'FAIL'}  {name:28s} P = {p:5.2f} W  Ths {ths:5.1f} C  "
              f"Tj {tj[0]:6.1f}-{tj[1]:6.1f} C   limit {lim}")
    tot = 2 * 14.85 * IDQ + 3.0
    print(f"   info  heat into the heat sink at 15 V idle: {tot:.1f} W (two devices + LDOs);"
          f" Rsa <= {(THS - 35) / tot:.2f} K/W for Ths <= 55 C at 35 C ambient")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
