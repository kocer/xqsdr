// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Transmit I/Q correction and Q-path equaliser, DAC clock domain (160 MSPS),
// hardware/TIMING.md G10. The I and Q baseband paths (DAC #1 + relay K502,
// DAC #2; two dac_lpf_54m filters with part tolerances) differ in gain and
// phase as a function of frequency; one gain/phase pair calibrates one
// frequency only. This block applies:
//   rd = re delayed by i_dly samples, qd = im delayed by q_dly samples
//   f[n]  = sat18(round(sum(k = 0..7) h[k] * qd[n-k] / 2**16))
//   I'[n] = gI * rd[n-3] / 2**15
//   Q'[n] = (gQ * f[n] + ph * rd[n-3]) / 2**15        (rounded)
// h[k]: 18-bit signed, 1.0 = 0x10000 (TX_QFIR_TAP0-7). Identity: h[3] =
// 0x10000, others 0 (h[3] is the centre: the I path has 3 samples delay).
// gI, gQ: 18-bit signed, 1.0 = 0x8000; ph: s0.15 (sine of the phase error).
// The core computes gI = TX_SCALE, gQ = TX_SCALE * (1 + gain),
// ph = TX_SCALE * phase (PROTOCOL.md 8.4 TX_IQ_GAIN_PHASE).
// The host fits h[] from a tone sweep (5-50 MHz) with the TX -> RX
// loop-back (WBRX_LOOP). DSP: 8 (FIR) + 3. Output scale = input scale.
`default_nettype none
`timescale 1ns/1ps

module xq_iq_eq (
    input  wire               clk,
    input  wire signed [17:0] re,
    input  wire signed [17:0] im,
    input  wire signed [17:0] gain_i,
    input  wire signed [17:0] gain_q,
    input  wire signed [15:0] phase,
    input  wire        [143:0] taps,      // h[k] = taps[18k +: 18]
    input  wire        [2:0]  i_dly,
    input  wire        [2:0]  q_dly,
    output reg  signed [36:0] out_i = 0,   // scale: same as re/im
    output reg  signed [36:0] out_q = 0
);
    // integer delays
    reg signed [17:0] rl [0:7];
    reg signed [17:0] il [0:7];
    integer n;
`ifndef SYNTHESIS   // simulation start values (the FPGA starts at 0)
    initial for (n = 0; n < 8; n = n + 1) begin rl[n] = 0; il[n] = 0; end
`endif
    always @(posedge clk) begin
        rl[0] <= re;
        il[0] <= im;
        for (n = 1; n < 8; n = n + 1) begin rl[n] <= rl[n-1]; il[n] <= il[n-1]; end
    end
    reg signed [17:0] rd = 0, qd = 0;
    always @(posedge clk) begin
        rd <= (i_dly == 0) ? re : rl[i_dly - 1];
        qd <= (q_dly == 0) ? im : il[q_dly - 1];
    end
    // Q FIR: direct form, one DSP per tap (latency 2), adder tree of 3 levels
    reg signed [17:0] x [1:7];
`ifndef SYNTHESIS
    initial for (n = 1; n < 8; n = n + 1) x[n] = 0;
`endif
    always @(posedge clk) begin
        x[1] <= qd;
        for (n = 2; n < 8; n = n + 1) x[n] <= x[n-1];
    end
    wire signed [35:0] p [0:7];
    genvar k;
    generate for (k = 0; k < 8; k = k + 1) begin : g_tap
        if (k == 0) begin : g0
            xq_mul u_m (.clk(clk), .a(qd), .b(taps[17:0]), .p(p[0]));
        end else begin : gk
            xq_mul u_m (.clk(clk), .a(x[k]), .b(taps[18*k +: 18]), .p(p[k]));
        end
    end endgenerate
    reg signed [37:0] s01 = 0, s23 = 0, s45 = 0, s67 = 0, t0 = 0, t1 = 0, fs = 0;
    reg signed [22:0] fr = 0;              // rounded sum (|sum| <= 2**37: 23 bits)
    reg signed [17:0] fq = 0;
    wire signed [37:0] fr_w = (fs + 38'sd32768) >>> 16;
    always @(posedge clk) begin
        s01 <= p[0] + p[1]; s23 <= p[2] + p[3]; s45 <= p[4] + p[5]; s67 <= p[6] + p[7];
        t0  <= s01 + s23;   t1  <= s45 + s67;
        fs  <= t0 + t1;
        fr  <= fr_w[22:0];                  // round, then saturate (two stages, timing)
        fq  <= (fr > 23'sd131071) ? 18'sd131071 : (fr < -23'sd131072) ? -18'sd131072 : fr[17:0];
    end
    // I path: rd delayed to the FIR output (7 clocks) plus the centre (3)
    reg signed [17:0] ra [0:9];
`ifndef SYNTHESIS
    initial for (n = 0; n < 10; n = n + 1) ra[n] = 0;
`endif
    always @(posedge clk) begin
        ra[0] <= rd;
        for (n = 1; n < 10; n = n + 1) ra[n] <= ra[n-1];
    end
    wire signed [17:0] r_al = ra[9];
    wire signed [35:0] p_gi, p_gq, p_ph;
    xq_mul u_gi (.clk(clk), .a(r_al), .b(gain_i), .p(p_gi));
    xq_mul u_gq (.clk(clk), .a(fq), .b(gain_q), .p(p_gq));
    xq_mul u_ph (.clk(clk), .a(r_al), .b({{2{phase[15]}}, phase}), .p(p_ph));
    reg signed [38:0] si = 0, sq = 0;
    always @(posedge clk) begin
        si <= p_gi;
        sq <= p_gq + p_ph;
        out_i <= (si + 39'sd16384) >>> 15;
        out_q <= (sq + 39'sd16384) >>> 15;
    end
endmodule

`default_nettype wire
