#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench: junction temperature of the two PD55015-E (calculation).

Thermal path (DECISIONS.md 6.1): junction to heat sink 3.5-3.8 K/W design
value (RthJC 1.2-1.3 C/W + via field 0.65-1.15 K/W + interfaces; ST test
board measurement 2.5 K/W). Heat sink to air Rsa 0.4 K/W (fan), ambient
35 C (worst case). Tj max 165 C (Table 2); design limit 150 C.
Heat-sink temperature: steady state Ths = Tamb + Rsa x (2 P + 3 W) (two
devices and the LDOs), but not above the over-temperature trip: the NTC
trip (sheet 04, 52.5 C; the NTC reads the heat sink at HS5, sheet 07
layout note) opens the PA when the heat sink reaches it. An NTC between
the device slugs would read 22-31 K higher (hardware/pa/FLOORPLAN.md). Thus Ths = min(steady state, trip).
Dissipation per device:
  idle, bias on, no RF (the worst case of class A): VDS x Idq, with VDS =
    supply - drops (bench_pa_logic case A: 13.65 V at the drains for
    13.8 V input at 1.65 A; the drops scale with the current); design
    Idq 1.50 A (DECISIONS.md 6.2; 1.65 A before 2026-12-10, printed for
    comparison);
  hardware limit (MCU fault, 100 % bias PWM): 1.647 A per device
    nominal (sheet 04 setpoint divider 10 k / 30.1 k / 10 k) and 1.723 A
    at the high corner of the tolerance stack (+4.65 %: PA_3V3 1.5 %,
    divider 1.6 %, shunt 1 %, INA240 0.28 %, OPA2171 offset 0.27 %;
    sheet 04), at 13.8 V and at 15 V;
  15 W output per band: pdis1/pdis2 from bench_pa_chain.json.
Limit: Tj <= 150 C for every case, 15 V included.
The first design (limit 1.96 A, trip 60.4 C) is printed for comparison:
Tj 170 C at 15 V, 100 % PWM (finding A3 of the 2026-12-10 review). The
second design (28.7 k: 1.694 A nominal, 1.773 A worst case) gave Tj
152.5 C at the trip point (second review).
"""
import json
import os
import sys

import sim

RTH = (3.5, 3.8)          # junction to heat sink, K/W
RSA = 0.4                 # heat sink to air, K/W
TAMB = 35.0               # worst-case ambient, C
P_AUX = 3.0               # LDOs on the heat sink, W
TRIP = 52.5               # NTC trip, C (sheet 04: 20 k / 10 k, NTC 30.0 k)
IDQ = 1.50                # design Idq per device (pa_bench.IDQ)
IDQ_OLD = 1.65
I_REF = 1.65              # current of the 0.15 V drop measurement
IMAX = 3.3 * 10.0 / 50.1 / 0.4      # 1.647 A: PWM 3.3 V x divider / 0.4 V/A
TOL = 0.0465                          # limit tolerance stack (sheet 04)
IMAX_WC = IMAX * (1 + TOL)          # 1.723 A
TJ_LIM = 150.0


def vds(vin, i):
    """Drain voltage: 0.15 V of drops at 1.65 A (bench_pa_logic, 13.8 V)."""
    return vin - 0.15 * i / I_REF


def ths(p, trip=TRIP):
    ss = TAMB + RSA * (2 * p + P_AUX)
    return min(ss, trip), ss


def main():
    ok = True
    path = os.path.join(sim.OUT, "bench_pa_chain.json")
    chain = json.load(open(path)) if os.path.exists(path) else {}
    cases = [("idle, 13.8 V", vds(13.8, IDQ) * IDQ),
             ("idle, 15.0 V", vds(15.0, IDQ) * IDQ),
             (f"100 % PWM ({IMAX:.3f} A), 13.8 V", vds(13.8, IMAX) * IMAX),
             (f"100 % PWM ({IMAX:.3f} A), 15.0 V", vds(15.0, IMAX) * IMAX),
             (f"100 % PWM ({IMAX_WC:.3f} A, tol.), 15.0 V", vds(15.0, IMAX_WC) * IMAX_WC)]
    for band, r in chain.items():
        if "pdis1" in r:
            cases.append((f"15 W {band}, 13.8 V", max(r["pdis1"], r["pdis2"])))
    print(f"== junction temperature: Rth(j-hs) {RTH[0]}-{RTH[1]} K/W, Rsa {RSA} K/W, "
          f"ambient {TAMB} C, trip {TRIP} C")
    for name, p in cases:
        t, ss = ths(p)
        tj = [t + p * r for r in RTH]
        good = tj[1] <= TJ_LIM
        ok &= good
        note = "trip" if ss > TRIP else "no trip"
        print(f"   {'PASS' if good else 'FAIL'}  {name:30s} P = {p:5.2f} W  Ths {t:5.1f} C "
              f"(steady {ss:5.1f}, {note})  Tj {tj[0]:6.1f}-{tj[1]:6.1f} C   limit {TJ_LIM}")
    # trip point itself with the highest dissipation (15 V, hardware limit
    # at the high tolerance corner)
    p = vds(15.0, IMAX_WC) * IMAX_WC
    tj = TRIP + p * RTH[1]
    good = tj <= TJ_LIM
    ok &= good
    print(f"   {'PASS' if good else 'FAIL'}  {'OT trip point, 15 V, 100 % PWM':30s} P = {p:5.2f} W  "
          f"Ths {TRIP:5.1f} C  Tj {tj:6.1f} C   limit {TJ_LIM}")
    # first design, for comparison
    p0 = vds(15.0, 1.96) * 1.96
    t0, ss0 = ths(p0, trip=60.4)
    print(f"   info  first design (1.96 A, trip 60.4 C), 15 V, 100 % PWM: P = {p0:.1f} W, "
          f"Ths {t0:.1f} C, Tj {t0 + p0 * RTH[1]:.1f} C")
    i1 = 1.694 * (1 + TOL)
    p1 = vds(15.0, i1) * i1
    print(f"   info  second design (28.7 k, {i1:.3f} A worst case), 15 V, trip point: "
          f"P = {p1:.1f} W, Tj {TRIP + p1 * RTH[1]:.1f} C")
    for vin in (13.8, 15.0):
        po = vds(vin, IDQ_OLD) * IDQ_OLD
        to, _ = ths(po)
        print(f"   info  Idq {IDQ_OLD} A (before), idle {vin} V: P = {po:.2f} W, Tj {to + po * RTH[0]:.1f}-"
              f"{to + po * RTH[1]:.1f} C, Rsa for no trip {(TRIP - TAMB) / (2 * po + P_AUX):.2f} K/W")
    for vin in (13.8, 15.0):
        pi = vds(vin, IDQ) * IDQ
        rsa = (TRIP - TAMB) / (2 * pi + P_AUX)
        print(f"   info  continuous class A at {vin} V without a trip at {TAMB} C ambient needs "
              f"Rsa <= {rsa:.2f} K/W")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
