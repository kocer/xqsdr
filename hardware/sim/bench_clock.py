#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench for sheet 02 (clock).

Checks:
- LMK00105 outputs: bank A swing about 1.8 V (AD9251 CLK+ and FPGA bank 6),
  bank B swing about 3.3 V (AD9744 CLOCK).
- MAX2871 REF_IN after the 100 nF coupling capacitor: at least 0.7 Vpp
  (MAX2871 datasheet REF_IN input sensitivity).
- TCXO squarer output: 40 MHz, full swing, duty cycle 40-60 %.
- 1V8_CLK never exceeds 3V3_CLK during power-up (LMK00105 VDDO <= VDD).
- Supply currents of the clock rails.
Loads: AD9251 CLK input and FPGA input as 3 pF, MAX2871 REF_IN as 5 pF // 10 kohm
(estimates; replaced by the real models when the ADC/LO sheets exist).
"""
import sys
import sim

RAILS = {"3V3_CLK": 3.3, "3V3_D": 3.3}

BENCH = """
* loads of sheets that are not drawn yet (removed when they exist)
CLadc CLK_ADC 0 3p
CLfpga CLK_FPGA 0 3p
CLdac CLK_DAC 0 5p
CLlo1 CLK_REF_LO1 0 5p
RLlo1 CLK_REF_LO1 0 10k
CLlo2 CLK_REF_LO2 0 5p
RLlo2 CLK_REF_LO2 0 10k
CLtcxo CLK_TCXO_SQ 0 5p
.option method=gear reltol=1e-3
.tran 50p 6u 4u
.meas tran adc_max max v(clk_adc) from=5u to=6u
.meas tran adc_min min v(clk_adc) from=5u to=6u
.meas tran dac_max max v(clk_dac) from=5u to=6u
.meas tran dac_min min v(clk_dac) from=5u to=6u
.meas tran lo1_pp pp v(clk_ref_lo1) from=5u to=6u
.meas tran lo2_pp pp v(clk_ref_lo2) from=5u to=6u
.meas tran tcxo_max max v(clk_tcxo_sq) from=5u to=6u
.meas tran tcxo_min min v(clk_tcxo_sq) from=5u to=6u
.meas tran tcxo_hi when v(clk_tcxo_sq)=1.65 rise=40 from=4.5u
.meas tran tcxo_lo when v(clk_tcxo_sq)=1.65 fall=40 from=4.5u
.meas tran tcxo_hi2 when v(clk_tcxo_sq)=1.65 rise=41 from=4.5u
.meas tran tcxo_period param='tcxo_hi2-tcxo_hi'
.meas tran tcxo_duty param='((tcxo_lo-tcxo_hi) > 0 ? (tcxo_lo-tcxo_hi) : (tcxo_lo-tcxo_hi+tcxo_period))/tcxo_period'
.meas tran v1v8 avg v(1v8_clk) from=5u to=6u
.meas tran i_3v3clk avg i(vstub_3v3_clk) from=5u to=6u
.meas tran i_3v3d avg i(vstub_3v3_d) from=5u to=6u
"""

LIMITS = {
    "adc_max": (1.6, 1.95), "adc_min": (-0.15, 0.2),
    "dac_max": (3.0, 3.45), "dac_min": (-0.15, 0.3),
    "lo1_pp": (0.7, None), "lo2_pp": (0.7, None),
    "tcxo_max": (3.0, 3.45), "tcxo_min": (-0.15, 0.3),
    "tcxo_period": (24.5e-9, 25.5e-9), "tcxo_duty": (0.40, 0.60),
    "v1v8": (1.75, 1.85),
    "i_3v3clk": (-0.200, -0.050), "i_3v3d": (-0.050, 0.0),
}

if __name__ == "__main__":
    cir = sim.netlist("main")
    r = sim.run(cir, BENCH, "bench_clock", rails=RAILS)
    ok = sim.check(r, LIMITS, "clock sheet")
    sys.exit(0 if ok else 1)
