#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench for sheet 11 (PA interface): PTT fail-safe and interlock logic.

The PA board is not in this netlist. The bench adds its cable end: 120 ohm
termination on both pairs, a THVD1450 PTT receiver (RE low, driver off) and
a switch that closes the interlock loop (pins 7-8).

FPGA pins: each output is a weak pull-down current sink (150 uA, the
maximum of FPGA-DS-02012 v3.4 Table 3.7, worst case against the pull-ups)
plus a 30 ohm driver that is enabled when the FPGA is configured.

Phases:
  A  0-20 us   FPGA not configured, PA loop closed.
               Expect: PA_PTT_N high (> 2 V), PA_INTLK_IN low, PA receiver
               output high (no PTT), RS-485 receiver output high (idle bus).
  B 20-60 us   FPGA drives INTLK_DRV high, PTT_N low, RS-485 DE high, TX high.
               Expect: PA_INTLK_IN > 2 V, PTT differential < -1.5 V, PA
               receiver output low (PTT active), RS-485 VOD > 1.5 V.
  C 60-120 us  PA opens the loop. PTT_N stays low (FPGA still asks for PTT).
               Expect: PA_INTLK_IN < 0.8 V, PTT driver disabled, PA receiver
               output high (no PTT) in hardware.
"""
import sys
import sim

RAILS = {"3V3_D": 3.3, "1V8_D": 1.8, "1V1_CORE": 1.1, "2V5_AUX": 2.5, "3V3_CLK": 3.3}

BENCH = """
* configuration done at 20 us
Vcfg int_cfg 0 PWL(0 0 20u 0 20.2u 1)
* FPGA pin capacitance 5 pF (FPGA-DS-02012 v3.4 Table 3.7)
Cp1 PA_PTT_N 0 5p
Cp2 PA_INTLK_DRV 0 5p
Cp3 PA_RS485_DE 0 5p
Cp4 PA_RS485_TX 0 5p
* FPGA weak pull-down (150 uA max) on each output
Bpd1 PA_PTT_N 0 I = 150u*tanh(V(PA_PTT_N)/0.05)
Bpd2 PA_INTLK_DRV 0 I = 150u*tanh(V(PA_INTLK_DRV)/0.05)
Bpd3 PA_RS485_DE 0 I = 150u*tanh(V(PA_RS485_DE)/0.05)
Bpd4 PA_RS485_TX 0 I = 150u*tanh(V(PA_RS485_TX)/0.05)
* FPGA drivers after configuration: 30 ohm (LVCMOS33 8 mA) to the level
Bd1 0 PA_PTT_N I = V(int_cfg)*(0 - V(PA_PTT_N))/30
Bd2 0 PA_INTLK_DRV I = V(int_cfg)*(3.3 - V(PA_INTLK_DRV))/30
Bd3 0 PA_RS485_DE I = V(int_cfg)*(3.3 - V(PA_RS485_DE))/30
Bd4 0 PA_RS485_TX I = V(int_cfg)*(3.3 - V(PA_RS485_TX))/30
* FPGA input load on the RS-485 receiver output
Rrx PA_RS485_RX 0 1meg
* PA board end of the cable
Rpa1 PA_PTT_A PA_PTT_B 120
Rpa2 PA_RS485_A PA_RS485_B 120
Vpa int_pa_vcc 0 3.3
XPA int_pa_r 0 0 0 PA_PTT_A PA_PTT_B int_pa_vcc 0 THVD1450
Rpar int_pa_r 0 1meg
* PA closes the loop 7-8 (2 ohm cable + contact), opens it at 60 us
Vloop int_loop 0 PWL(0 1 60u 1 60.2u 0)
Bloop PA_INTLK_SRC PA_INTLK_RET I = (V(int_loop)/2 + 1e-9)*V(PA_INTLK_SRC,PA_INTLK_RET)
.option method=gear
.tran 20n 120u
.meas tran a_ptt_n find v(pa_ptt_n) at=15u
.meas tran a_intlk find v(pa_intlk_in) at=15u
.meas tran a_pa_r find v(int_pa_r) at=15u
.meas tran a_rx find v(pa_rs485_rx) at=15u
.meas tran b_intlk find v(pa_intlk_in) at=50u
.meas tran b_ptt_a find v(pa_ptt_a) at=50u
.meas tran b_ptt_b find v(pa_ptt_b) at=50u
.meas tran b_ptt_vod param='b_ptt_a - b_ptt_b'
.meas tran b_pa_r find v(int_pa_r) at=50u
.meas tran b_rs_a find v(pa_rs485_a) at=50u
.meas tran b_rs_b find v(pa_rs485_b) at=50u
.meas tran b_rs_vod param='b_rs_a - b_rs_b'
.meas tran c_intlk find v(pa_intlk_in) at=110u
.meas tran c_ptt_a find v(pa_ptt_a) at=110u
.meas tran c_ptt_b find v(pa_ptt_b) at=110u
.meas tran c_ptt_vod param='c_ptt_a - c_ptt_b'
.meas tran c_pa_r find v(int_pa_r) at=110u
.meas tran c_pa_r_t when v(int_pa_r)=1.65 rise=1 td=60u
.meas tran c_delay param='c_pa_r_t - 60u'
"""

LIMITS = {
    "a_ptt_n": (2.0, 3.4), "a_intlk": (-0.05, 0.8), "a_pa_r": (3.0, 3.4),
    "a_rx": (3.0, 3.4),
    "b_intlk": (2.0, 3.4), "b_ptt_vod": (None, -1.5), "b_pa_r": (-0.05, 0.4),
    "b_rs_vod": (1.5, None),
    "c_intlk": (-0.05, 0.8), "c_ptt_vod": (-0.2, 0.2), "c_pa_r": (3.0, 3.4),
    "c_delay": (0.0, 20e-6),
}

if __name__ == "__main__":
    cir = sim.netlist("main")
    r = sim.run(cir, BENCH, "bench_pa_if", rails=RAILS, clocks=False)
    ok = sim.check(r, LIMITS, "PA interface (PTT fail-safe, interlock)")
    sys.exit(0 if ok else 1)
