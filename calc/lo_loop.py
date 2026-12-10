#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""MAX2871 loop filter (sheet 08_lo) and LO frequency-plan check.

Usage: python3 lo_loop.py      writes lo_loop.json (the generator reads it)

Data (Maxim MAX2871 data sheet rev 4, 6/20):
  - fREF = 160 MHz, R = 2: fPFD = 80 MHz (integer-N limit 140 MHz, p.1).
  - ICP = 1.63 V / RSET * (1 + CP[3:0]); RSET = 5.1 kohm: 0.32-5.12 mA.
  - VCO 3000-6000 MHz, KVCO 100 MHz/V typ (p.3). The model checks
    60-140 MHz/V (assumption: +-40 %, the data sheet gives no limits).
  - VCO open-loop phase noise at 4.5 GHz: -77 / -106 / -132 dBc/Hz at
    10 k / 100 k / 1 MHz; at 6 GHz -71 / -101 / -128 dBc/Hz (p.3).
  - In-band floor -230 dBc/Hz normalised, 1/f -122 dBc/Hz normalised (p.3).
  - Loop filter topology: p.26 typical application circuit (C1 at CP_OUT,
    C2 + R2 to ground, R3 to TUNE, C3 at TUNE). SW (fast-lock) not used.

Loop bandwidth choice (justification):
  - PLL in-band noise at the VCO, N = 60 (4.8 GHz): -230 + 10 log(80e6) +
    20 log(60) = -115.4 dBc/Hz; 1/f part at 100 kHz: -122 + 20 log(4.8) - 10
    = -118.4 dBc/Hz; sum about -113.7 dBc/Hz.
  - VCO open loop at 4.5-4.8 GHz: about -106 dBc/Hz at 100 kHz, -20 dB/dec.
    It crosses the PLL in-band level near 240 kHz. The integrated phase noise
    is lowest for a loop bandwidth near this crossing.
  - Integer-N: the only spurs are the PFD spurs at 80 MHz offset (outside
    the 30 MHz IF window and attenuated by about 100 dB by the third-order
    filter). A narrow loop is not necessary for spur reasons.
  - The 160 MHz XO (SiT9365, 0.215 ps 12 k-20 MHz) multiplied by N/R = 30
    adds about -150 + 29.5 = -120 dBc/Hz inside the loop: below the PLL floor.
  - KVCO and N vary by a factor 2 each. The software scales CP with N so that
    ICP * KVCO / N stays near the design value; the filter is checked over
    the full range with a fixed CP as well.
  Result: loop bandwidth 150 kHz (below the 240 kHz optimum, so that a
  KVCO 40 % high still keeps the bandwidth below the crossing), phase margin
  55 degrees.
"""
import json, math, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))

F_REF = 160e6
R_DIV = 2
F_PFD = F_REF / R_DIV
RSET = 5.1e3
CP = 15
ICP = 1.63 / RSET * (1 + CP)
KVCO = 100e6            # Hz/V
F_C = 150e3
PM = 55.0
T31 = 0.3
N_DESIGN = 60           # VCO 4.8 GHz
E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]
E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0,
       3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]


def snap(x, series):
    d = math.floor(math.log10(x))
    cand = [m * 10 ** k for k in (d - 1, d, d + 1) for m in series]
    return min(cand, key=lambda v: abs(math.log(v / x)))


def design(icp=ICP, kvco=KVCO, n=N_DESIGN, fc=F_C, pm=PM, t31=T31):
    """Third-order passive filter (Banerjee, 'PLL Performance, Simulation
    and Design', 5th ed., chapter on third-order passive filters)."""
    wc = 2 * math.pi * fc
    phi = math.radians(pm)
    kphi = icp / (2 * math.pi)
    kv = 2 * math.pi * kvco
    T1 = (1 / math.cos(phi) - math.tan(phi)) / (wc * (1 + t31))
    T3 = T1 * t31
    T2 = 1 / (wc ** 2 * (T1 + T3))
    A0 = kphi * kv / (wc ** 2 * n) * math.sqrt(
        (1 + (wc * T2) ** 2) / ((1 + (wc * T1) ** 2) * (1 + (wc * T3) ** 2)))
    A1 = A0 * (T1 + T3)
    A2 = A0 * T1 * T3
    C1 = A2 / T2 ** 2 * (1 + math.sqrt(1 + T2 / A2 * (T2 * A0 - A1)))
    C3 = (-T2 ** 2 * C1 ** 2 + T2 * A1 * C1 - A2 * A0) / (T2 ** 2 * C1 - A2)
    C2 = A0 - C1 - C3
    R2 = T2 / C2
    R3 = A2 / (C1 * C3 * T2)
    return dict(C1=C1, C2=C2, R2=R2, R3=R3, C3=C3)


def open_loop(f, v, icp, kvco, n):
    s = 2j * math.pi * np.asarray(f, float)
    C1, C2, R2, R3, C3 = v["C1"], v["C2"], v["R2"], v["R3"], v["C3"]
    z2 = R2 + 1 / (s * C2)                 # series R2-C2
    zc1 = 1 / (s * C1)
    zc3 = 1 / (s * C3)
    zsh = 1 / (1 / zc1 + 1 / z2 + 1 / (R3 + zc3))   # node at CP_OUT
    vt = zsh * zc3 / (R3 + zc3)            # transimpedance ICP -> TUNE
    return icp / (2 * math.pi) * 2 * math.pi * kvco / (s * n) * vt


def margins(v, icp, kvco, n):
    f = np.logspace(2, 8, 6000)
    g = open_loop(f, v, icp, kvco, n)
    mag = np.abs(g)
    i = np.where(mag < 1)[0][0]
    fc = f[i]
    pm = 180 + math.degrees(np.angle(g[i]))
    # attenuation of the PFD spur (80 MHz) by the closed loop ~ |G| there
    spur = 20 * math.log10(abs(open_loop([F_PFD], v, icp, kvco, n)[0]))
    return fc, pm, spur


# R divider set and N limit (review round 3 m8): R = 5 (fPFD 32 MHz) at a
# 6 GHz VCO is N = 187.5 and a phase margin of 37 deg with the fixed loop
# filter (KVCO 60 MHz/V). Rule: N <= 150 for every R (phase margin >= 40
# deg). R = 5 stays for the VCO range where N <= 150 (VCO <= 4.8 GHz): the
# TX IQ plan needs its 16 MHz LO grid for large baseband offsets (example
# 2350.25 MHz: offset 46.25 MHz with R = 5, 30.25 MHz with R = 2-4, 51 dB
# in place of >= 60 dB of sideband rejection, software/tuning test).
R_SET = (2, 3, 4, 5)
N_LOOP_MAX = 150


def freq_plan(bands, rdivs=R_SET, if_lo=50e6, if_hi=70e6):
    """Share of each band for which an integer-N LO exists with the IF in
    [if_lo, if_hi] (either side), for R = 2 only and for the R set."""
    out = {}
    for name, (a, b) in bands.items():
        fs = np.linspace(a, b, 2001)

        def ok(f, rs):
            for r in rs:
                step = F_REF / r
                for div in (1, 2, 4, 8, 16, 32, 64):
                    for side in (-1, 1):
                        lo = f + side * 0.5 * (if_lo + if_hi)
                        vco = lo * div
                        if not 3000e6 <= vco <= 6000e6:
                            continue
                        nn = round(vco / step)
                        if nn + 1 > N_LOOP_MAX:
                            continue
                        lo_r = nn * step / div
                        ifr = abs(f - lo_r)
                        if if_lo <= ifr <= if_hi and np.sign(lo_r - f) == side:
                            return True
                        for dn in (-1, 1):
                            lo_r = (nn + dn) * step / div
                            ifr = abs(f - lo_r)
                            if if_lo <= ifr <= if_hi:
                                return True
            return False
        out[name] = {"R2_only_pct": round(100 * np.mean([ok(f, (2,)) for f in fs]), 1),
                     "R_set_pct": round(100 * np.mean([ok(f, rdivs) for f in fs]), 1),
                     "R_set": list(rdivs)}
    return out


def main():
    v = design()
    vr = {"C1": snap(v["C1"], E12), "C2": snap(v["C2"], E12),
          "R2": snap(v["R2"], E24), "R3": snap(v["R3"], E24), "C3": snap(v["C3"], E12)}
    print("ideal:", {k: f"{x:.4g}" for k, x in v.items()})
    print("E-series:", {k: f"{x:.4g}" for k, x in vr.items()})
    checks = []
    worst_pm = 999
    # N = VCO / fPFD: 37.5 (3 GHz / 80 MHz) to the planner limit N_LOOP_MAX = 150
    for n in (37.5, 50, 60, 75, 112.5, 150):
        for kv in (60e6, 100e6, 140e6):
            for scaled in (False, True):
                cp = CP
                if scaled:   # software rule: CP = round(16 * N / 60) - 1, limited to 0-15
                    cp = max(0, min(15, round(16 * n / N_DESIGN) - 1))
                icp = 1.63 / RSET * (1 + cp)
                fc, pm, spur = margins(vr, icp, kv, n)
                worst_pm = min(worst_pm, pm)
                checks.append(dict(N=n, kvco_MHz_V=kv / 1e6, cp=cp, icp_mA=round(icp * 1e3, 2),
                                   fc_kHz=round(fc / 1e3, 1), pm_deg=round(pm, 1),
                                   G_at_fpfd_dB=round(spur, 1)))
    for c in checks:
        print(c)
    # IF windows (DECISIONS.md 14): IF 60 bands 50-70 MHz, IF 140 bands
    # 130-150 MHz (5 MHz inside the band-pass edges for a 10 MHz channel);
    # TX IQ bands: LO 5-50 MHz from the carrier (baseband offset);
    # TX 144-146 MHz: IF_TX 50-70 MHz.
    plan = {}
    for name, band, win in (
            ("rx_145", (135e6, 148e6), (50e6, 70e6)), ("rx_435", (430e6, 440e6), (50e6, 70e6)),
            ("rx_gnss", (1559e6, 1606e6), (50e6, 70e6)),
            ("rx_2355", (2300e6, 2400e6), (50e6, 70e6)),
            ("rx_2441", (2400e6, 2483.5e6), (50e6, 70e6)),
            ("rx_1270_if140", (1240e6, 1300e6), (130e6, 150e6)),
            ("rx_1580_if140", (1525e6, 1635e6), (130e6, 150e6)),
            ("rx_1690_if140", (1670e6, 1710e6), (130e6, 150e6)),
            ("tx_145", (144e6, 146e6), (50e6, 70e6)),
            ("tx_435_iq", (430e6, 440e6), (5e6, 50e6)),
            ("tx_1270_iq", (1240e6, 1300e6), (5e6, 50e6)),
            ("tx_2400_iq", (2300e6, 2450e6), (5e6, 50e6))):
        plan.update(freq_plan({name: band}, if_lo=win[0], if_hi=win[1]))
        plan[name]["window_MHz"] = (win[0] / 1e6, win[1] / 1e6)
    for k, x in plan.items():
        print("frequency plan", k, x)
    out = {"generated_by": "calc/lo_loop.py", "f_pfd_MHz": F_PFD / 1e6, "rset_ohm": RSET,
           "cp": CP, "icp_mA": ICP * 1e3, "kvco_MHz_V": KVCO / 1e6, "f_c_kHz": F_C / 1e3,
           "pm_design_deg": PM, "n_design": N_DESIGN, "ideal": v, "values": vr,
           "checks": checks, "worst_pm_deg": worst_pm, "freq_plan": plan}
    json.dump(out, open(os.path.join(HERE, "lo_loop.json"), "w"), indent=1)
    print("worst phase margin over the checks: %.1f deg" % worst_pm)


if __name__ == "__main__":
    main()
