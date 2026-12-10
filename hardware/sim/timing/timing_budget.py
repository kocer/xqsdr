#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Static timing budgets of the digital interfaces of the main board.
Used by hardware/TIMING.md (plan item S6). All times in ns.

Each number has a source key (SRC below) or "ASSUMED" with the reason.
The script prints one table per interface and the margins:
  margin > 0  : PASS, the value is the slack on the worse side
  margin < 0  : FAIL for this budget

Inputs from the other scripts of this directory:
  out/lengths.json     floorplan_lengths.py (trace length estimate)
  out/si_results.json  si_sim.py (edge time and delay at the receiver)

Usage: python3 timing_budget.py
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))

SRC = {
    "AD9251": "AD9251 data sheet Rev. B, Table 4 (switching) and Table 16 (0x17)",
    "AD9744": "AD9744 data sheet Rev. C, Table 3 (digital specifications)",
    "LMK": "LMK00105 data sheet SNAS579 (rev. G), electrical characteristics, outputs",
    "DS": "Lattice FPGA-DS-02012 v2.2, Table 3.22 (external switching), -7 column",
    "PLL": "Lattice FPGA-DS-02012 v2.2, Table 3.23 (sysCLOCK PLL timing)",
    "TRELLIS": "Project Trellis timing database ECP5 speed_7 cells.json "
               "(Diamond SDF data, oss-cad-suite share/trellis)",
    "FX3": "Infineon CYUSB301X data sheet 001-52136 Rev. *R, Table 9 and Table 11",
    "LEN": "floorplan_lengths.py estimate, 7.00 ps/mm (calc/pcb_impedance.py, L3)",
    "SI": "si_sim.py parametric ngspice model (driver brackets ASSUMED)",
}


def load(name):
    return json.load(open(os.path.join(HERE, "out", name)))


LEN = {r["net"]: r for r in load("lengths.json")}


def fl(net):
    return LEN[net]["flight_ns"]


def group_fl(prefix):
    v = [r["flight_ns"] for n, r in LEN.items() if n.startswith(prefix)]
    return min(v), max(v)


def table(title, rows):
    print(f"\n## {title}\n")
    print("| Item | Value (ns) | Source |")
    print("|---|---|---|")
    for item, val, src in rows:
        print(f"| {item} | {val} | {src} |")


def result(name, margin, note=""):
    verdict = "PASS" if margin >= 0 else "FAIL"
    print(f"\n**{name}: {verdict}, margin {margin:+.2f} ns** {note}")
    return verdict, margin


RESULTS = []


# ====================================================================== ADC
def adc():
    ui = 1e3 / 80.0 / 2                     # 6.25 ns, DDR on DCO 80 MHz
    skew = 0.5                              # +-, tSKEW typ 0.1, no limit: ASSUMED +-0.5
    duty = 0.31                             # +-, DCO duty 50 +-2.5 %: ASSUMED
    dlo, dhi = group_fl("ADC_D")
    board_unm = max(abs(dhi - fl("ADC_DCO")), abs(dlo - fl("ADC_DCO")), fl("ADC_OR") - fl("ADC_DCO"))
    board = 5.0 * 7.0e-3                    # +-5 mm matching rule
    edge = 0.15                             # +-, threshold variation (SI: 0.27-0.66 ns band)
    jit = 0.05                              # +-, DCO jitter: ASSUMED
    req_al = 2 * 0.55                       # GDDRX1 aligned window (DS, interpretation)
    req_ce = 0.52 + 0.52                    # GDDRX1 centred tSU + tHD (DS)
    table("ADC: AD9251 port A (interleaved) -> ECP5 bank 6, IDDRX1F on DCO", [
        ("UI (DDR, DCO 80 MHz)", f"{ui:.3f}", "AD9251 Fig. 3"),
        ("tPD, tDCO", "3 typ (no min/max)", SRC["AD9251"]),
        ("tSKEW DCO to data", "0.1 typ; budget +-0.5", "AD9251 Table 4; limit ASSUMED"),
        ("DCO duty (both edges used)", f"+-{duty}", "ASSUMED (50 +-2.5 %, /2 divider)"),
        ("Board skew data vs DCO, unmatched", f"{board_unm:.3f}", SRC["LEN"]),
        ("Board skew, matched +-5 mm", f"+-{board:.3f}", "layout rule, section 5"),
        ("Threshold / edge variation", f"+-{edge}", SRC["SI"]),
        ("DCO jitter", f"+-{jit}", "ASSUMED"),
        ("ECP5 window, GDDRX1 aligned (DELAYG SCLK_ALIGNED)", f"{req_al:.2f}", SRC["DS"]),
        ("ECP5 window, GDDRX1 centred (DELAYG SCLK_CENTERED)", f"{req_ce:.2f}", SRC["DS"]),
        ("ECP5 SDR input, no PLL, no delay: tSU / tH", "0 / 3.0", SRC["DS"]),
        ("PAD->PADDI LVCMOS18 / LVDS", "1.228-1.352 / 0.465", SRC["TRELLIS"]),
    ])
    # Table 3.22 generic DDR numbers are for LVDS inputs. LVCMOS18 input
    # buffer: PAD->PADDI 1.228-1.352 ns, LVDS 0.465-0.467 ns (TRELLIS):
    # the window moves by up to 0.89 ns (fixed DELAYG; no training).
    lv_off = 1.352 - 0.465
    unc = skew + duty + board + edge + jit
    m_al = (ui - 2 * unc - req_al) / 2
    RESULTS.append(("ADC -> FPGA, IDDRX1F + DELAYF trained", *result(
        "ADC capture, IDDRX1F + DELAYF, delay trained with the ADC test pattern", m_al,
        f"(each side; eye {ui - 2 * unc:.2f} ns vs {req_al:.2f} ns)")))
    RESULTS.append(("ADC -> FPGA, IDDRX1F + DELAYG SCLK_ALIGNED (fixed)", *result(
        "ADC capture, fixed DELAYG SCLK_ALIGNED", m_al - lv_off,
        f"(LVCMOS18 input buffer {lv_off:.2f} ns slower than the LVDS data sheet case)")))
    # no delay element: data must stay 3.0 ns after the DCO edge at the pin,
    # but it changes at the edge +- skew
    m_nd = (0 - skew - board - edge) - 3.0
    RESULTS.append(("ADC -> FPGA, IDDRX1F without DELAYG", *result(
        "ADC capture without an input delay (direct IDDRX1F)", m_nd, "(hold side)")))


# ====================================================================== DAC
def dac():
    t = 1e3 / 160.0
    ts, th = 2.0, 1.5
    avail = t - ts - th
    tco_max = 3.8 + 0.59 + 0.6     # DS max + LVCMOS33 adder (TRELLIS) + SLOW adder (ASSUMED)
    tco_min = 1.5                  # ASSUMED (no data sheet minimum)
    lmk_ab = (-0.15, 0.6)          # tPD(bank A 1.8 V) - tPD(bank B 3.3 V): ASSUMED
    spo = 0.4                      # PLL static phase offset p-p (PLL)
    tph = 2 * 0.05 * t             # +-5 % output phase accuracy (PLL), as range
    jit = 0.2                      # p-p, PLL output phase jitter (PLL)
    bus = 0.15                     # +-, IO to IO skew in one bank: ASSUMED from tDIA/tDIB
    board = 2.5 * 7.0e-3           # +- 2.5 mm match
    edge = 0.15                    # +-, SI: band 0.26-0.61 ns with 33 ohm
    drift = 0.6                    # range, tCO + LMK drift over temperature/voltage after cal.: ASSUMED
    table("DAC: ECP5 banks 2 / 1 -> AD9744 #1 / #2 at 160 MSPS (system synchronous)", [
        ("Period", f"{t:.3f}", "160 MHz"),
        ("AD9744 tS / tH", f"{ts} / {th}", SRC["AD9744"]),
        ("Available for all uncertainties", f"{avail:.2f}", "T - tS - tH"),
        ("LMK00105 tPD bank B (VDDO 3.3 V)", "0.85-1.4-2.2", SRC["LMK"]),
        ("LMK00105 tPD bank A (VDDO 1.8 V)", "not specified (1.5 V row 1.1-1.8-2.8)", SRC["LMK"]),
        ("LMK00105 output skew, same VDDO", "0.025 max", SRC["LMK"]),
        ("tPD(A) - tPD(B), budget", f"{lmk_ab[0]} ... +{lmk_ab[1]}", "ASSUMED"),
        ("ECP5 tCOPLL max (LVCMOS25 12 mA fast)", "3.8", SRC["DS"]),
        ("LVCMOS33 vs LVCMOS25 PADDO->PAD", "+0.06 ... +0.59", SRC["TRELLIS"]),
        ("SLEWRATE=SLOW adder", "+0.6", "ASSUMED"),
        ("ECP5 tCO range used", f"{tco_min} ... {tco_max:.2f}", "min ASSUMED"),
        ("PLL static phase offset", f"{spo} p-p", SRC["PLL"]),
        ("PLL output phase accuracy +-5 %", f"{tph:.2f} p-p", SRC["PLL"]),
        ("PLL phase jitter", f"{jit} p-p", SRC["PLL"]),
        ("Bus skew in the FPGA", f"+-{bus}", "ASSUMED"),
        ("Board skew, matched +-2.5 mm", f"+-{board:.3f}", "layout rule"),
        ("Edge / threshold at the DAC", f"+-{edge}", SRC["SI"]),
        ("CLK_FPGA / CLK_DAC / CLK_DACQ flight", f"{fl('CLK_FPGA'):.2f} / {fl('CLK_DAC'):.2f} / "
         f"{fl('CLK_DACQ'):.2f}", SRC["LEN"]),
        ("Drift after calibration (temperature, voltage)", f"{drift} range", "ASSUMED"),
    ])
    static = (tco_max - tco_min) + (lmk_ab[1] - lmk_ab[0]) + spo + tph
    dyn = jit + 2 * (bus + board + edge)
    m_fix = (avail - static - dyn) / 2
    RESULTS.append(("FPGA -> DAC, one fixed PLL phase", *result(
        "DAC, fixed phase (no calibration)", m_fix,
        f"(uncertainty {static + dyn:.2f} ns vs {avail:.2f} ns available)")))
    m_cal = (avail - drift - dyn) / 2
    RESULTS.append(("FPGA -> DAC, phase calibrated at each start", *result(
        "DAC, PLL phase calibrated after each PLL lock", m_cal,
        f"(uncertainty {drift + dyn:.2f} ns)")))
    m_cal1 = (avail - drift - spo - dyn) / 2
    RESULTS.append(("FPGA -> DAC, phase calibrated once (stored)", *result(
        "DAC, phase calibrated once and stored", m_cal1, "(the PLL static offset stays)")))
    # nominal launch phase: data change at the DAC clock falling edge
    lmk_a, lmk_b, tco_typ, rise = 1.6, 1.4, 3.2, 0.7
    for name, ck, dnet in (("DAC #1", "CLK_DAC", "DAC_D"), ("DAC #2", "CLK_DACQ", "TXQ_D")):
        dlo, dhi = group_fl(dnet)
        arr = lmk_a + fl("CLK_FPGA") + tco_typ + (dlo + dhi) / 2 + rise
        clk = lmk_b + fl(ck)
        want = clk + t / 2
        ph = (want - arr) % t
        print(f"\n{name}: nominal data change {arr:.2f} ns, DAC clock rise {clk:.2f} ns; "
              f"start phase of the launch clock = +{ph:.2f} ns ({ph / t * 360:.0f} deg) "
              f"= CPHASE {int(ph // 1.25)} + FPHASE {round((ph % 1.25) / 0.15625)} at VCO 800 MHz")
    # I/Q sampling skew -> image rejection
    import math
    for d_mm in (fl("CLK_DAC") / 7e-3 - fl("CLK_DACQ") / 7e-3, 2.0):
        dt = d_mm * 7e-3
        for f in (5e6, 20e6):
            th_ = 2 * math.pi * f * dt * 1e-9
            irr = 10 * math.log10(4 / th_ ** 2)
            print(f"I/Q clock skew {d_mm:5.1f} mm = {dt * 1e3:5.0f} ps: image rejection limit "
                  f"{irr:4.1f} dB at {f / 1e6:.0f} MHz baseband")


# ====================================================================== GPIF
def gpif():
    t = 10.0
    duty = 0.5                      # +-, PLL tDT 45-55 % (PLL)
    skew_io = 0.3                   # +-, tDIA/tDIB GDDRX1 aligned (DS)
    plo, phi = group_fl("GPIF_")
    board = 5 * 7.0e-3              # +- 5 mm match to PCLK
    edge = 0.2                      # +-, SI
    su, ho = 2.0, 0.5               # FX3 tDS/tWRS/tAS/tRDS/tPES, tDH/... (FX3)
    # write: PCLK = ODDRX1F(1, 0) on clk100 (rises at the clk100 rising edge),
    # data and controls change at the clk100 falling edge (ODDRX1F D0 = old,
    # D1 = new) -> PCLK rising edge in the middle of the data
    s_m = t / 2 - duty - skew_io - board - edge - su
    h_m = t / 2 - duty - skew_io - board - edge - ho
    table("GPIF II write (FPGA -> FX3), PCLK from the FPGA, 100 MHz", [
        ("Period", "10", "FX3 Table 11 (100 MHz max)"),
        ("FX3 setup tDS / tWRS / tAS / tRDS / tPES", "2.0", SRC["FX3"]),
        ("FX3 hold tDH / tWRH / tAH / tRDH / tPEH", "0.5", SRC["FX3"]),
        ("Data change to PCLK rise (half period)", "5.0", "gateware rule G3"),
        ("Duty cycle error of clk100", f"+-{duty}", SRC["PLL"] + " tDT 45-55 %"),
        ("ECP5 output skew data vs clock (GDDRX1 aligned)", f"+-{skew_io}", SRC["DS"]),
        ("Board skew data vs PCLK, matched +-5 mm", f"+-{board:.3f}", "layout rule"),
        ("Edge / threshold at the FX3", f"+-{edge}", SRC["SI"]),
        ("PCLK tCH / tCL min", "4.0", SRC["FX3"]),
    ])
    RESULTS.append(("FPGA -> FX3 write, setup", *result("GPIF write setup", s_m)))
    RESULTS.append(("FPGA -> FX3 write, hold", *result("GPIF write hold", h_m)))
    RESULTS.append(("PCLK high / low time", *result(
        "PCLK tCH / tCL", t / 2 - duty - edge - 4.0)))
    # read: round trip. IOLOGIC clock -> PCLK pad -> FX3 -> DQ pad -> IREG
    dp_max = 0.865 + 1.794 + 0.3    # ODDRX1F + PIO LVCMOS18 (TRELLIS) + SLOW adder (ASSUMED)
    dp_min = 0.6 * (0.861 + 1.520)  # fast corner = 0.6 x slow: ASSUMED
    di_max = 1.352                  # PIO LVCMOS18 PAD -> PADDI (TRELLIS)
    di_min = 0.6 * 1.228
    su_r, ho_r = 0.378, 0.285       # IOLOGIC IREG DI setup / hold (TRELLIS)
    cap = 0.2 + 2 * 0.1             # capture clock jitter p-p + skew between two PLL outputs
    rt_min = fl("GPIF_PCLK") + plo
    rt_max = fl("GPIF_PCLK") + phi
    tco_fx3, tcdh, tflag_h = 8.0, 2.0, 0.0
    start = dp_max + rt_max + tco_fx3 + di_max
    end_d = t + dp_min + rt_min + tcdh + di_min
    end_f = t + dp_min + rt_min + tflag_h + di_min
    table("GPIF II read and flags (FX3 -> FPGA), round trip through PCLK", [
        ("ECP5 IOLOGIC clock -> PCLK pad", f"{dp_min:.2f} ... {dp_max:.2f}",
         SRC["TRELLIS"] + "; fast corner x0.6 and SLOW +0.3 ASSUMED"),
        ("Round-trip flight PCLK + DQ", f"{rt_min:.2f} ... {rt_max:.2f}", SRC["LEN"]),
        ("FX3 tCO (data) / tCFLG (flags) max", "8.0 / 8.0", SRC["FX3"]),
        ("FX3 tCDH (data hold) / tCOH (CTL hold) min", "2.0 / 0", SRC["FX3"]),
        ("ECP5 pad -> IOLOGIC DI", f"{di_min:.2f} ... {di_max:.2f}", SRC["TRELLIS"] + "; x0.6 ASSUMED"),
        ("IREG setup / hold", f"{su_r} / {ho_r}", SRC["TRELLIS"]),
        ("Capture clock jitter + skew", f"{cap:.2f}", SRC["PLL"] + "; skew ASSUMED"),
        ("Data valid window at the IOLOGIC (after clk100 edge)", f"{start:.2f} ... {end_d:.2f}", "calc."),
        ("Flag valid window at the IOLOGIC", f"{start:.2f} ... {end_f:.2f}", "calc."),
    ])
    win_d = end_d - start - su_r - ho_r - cap
    win_f = end_f - start - su_r - ho_r - cap
    pha = 0.05 * t * 2              # +-5 % phase accuracy of a fixed capture phase (PLL)
    RESULTS.append(("FX3 -> FPGA read data, capture phase calibrated", *result(
        "GPIF read data, capture phase trained", win_d / 2,
        f"(each side; capture edge {((start + end_d) / 2) - t:.2f} ns after the clk100 edge)")))
    RESULTS.append(("FX3 -> FPGA read data, fixed capture phase", *result(
        "GPIF read data, fixed phase", (win_d - pha) / 2)))
    RESULTS.append(("FX3 -> FPGA flags, single-cycle capture", *result(
        "GPIF flags, synchronous in one cycle", win_f / 2,
        "-> treat the flags as 1 cycle late (gateware rule G4)")))


def main():
    print("# Generated by timing_budget.py. Values in ns.")
    adc()
    dac()
    gpif()
    print("\n## Summary\n")
    print("| Path | Result | Margin (ns) |")
    print("|---|---|---|")
    for name, v, m in RESULTS:
        print(f"| {name} | {v} | {m:+.2f} |")


if __name__ == "__main__":
    main()
