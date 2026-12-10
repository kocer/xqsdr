// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Transmit I/Q correction and equaliser, DAC clock domain (160 MSPS).
// The image rejection of the ADL5375 path is limited by the mismatch of
// the I and Q paths (DAC sample clock skew, reconstruction filters), a
// frequency-dependent error that a single gain/phase pair cannot remove
// (hardware/TIMING.md 4.2, Q8). This block applies:
//   re_d = re delayed by i_dly samples, im_d = im delayed by q_dly samples
//   I' = gI * re_d[n-2]
//   Q' = sum(k = 1..3) hq[k] * im_d[n-k] + ph * re_d[n-2]
// with hq[2] = gQ (centre tap, DSP) and hq[1], hq[3] programmable
// (fractional delay up to +-1 sample and slope; LUT multipliers: the 28
// DSP blocks are in use). The expected I/Q skew is about 0.05 sample
// (307 ps at 160 MSPS, TIMING.md 4.2); integer delays: i_dly, q_dly. Gains u1.15 (0x8000 = 1.0), ph and the outer taps s0.15.
// Identity: gI = gQ = 0x8000, all others 0. Output scale = input scale.
// Latency: 9 clocks from re/im to out, the same for I and Q.
`default_nettype none
`timescale 1ns/1ps

module xq_iq_eq (
    input  wire               clk,
    input  wire signed [17:0] re,
    input  wire signed [17:0] im,
    input  wire        [15:0] gain_i,
    input  wire        [15:0] gain_q,
    input  wire signed [15:0] phase,
    input  wire signed [15:0] tap1,
    input  wire signed [15:0] tap3,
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
    reg signed [17:0] re_d = 0, im_d = 0;
    always @(posedge clk) begin
        re_d <= (i_dly == 0) ? re : rl[i_dly - 1];
        im_d <= (q_dly == 0) ? im : il[q_dly - 1];
    end
    // FIR taps of im_d
    reg signed [17:0] x1 = 0, x2 = 0, x3 = 0, x4 = 0, r1 = 0, r2 = 0;
    always @(posedge clk) begin
        x1 <= im_d; x2 <= x1; x3 <= x2; x4 <= x3;
        r1 <= re_d; r2 <= r1;
    end
    // centre and I path: DSP (latency 2), outer taps: LUT (latency 5)
    wire signed [35:0] p_gi, p_gq, p_ph;
    xq_mul u_gi (.clk(clk), .a(r2), .b({2'b00, gain_i}), .p(p_gi));
    xq_mul u_gq (.clk(clk), .a(x2), .b({2'b00, gain_q}), .p(p_gq));
    xq_mul u_ph (.clk(clk), .a(r2), .b({{2{phase[15]}}, phase}), .p(p_ph));
    wire signed [33:0] p1, p3;
    xq_lmul u_t1 (.clk(clk), .a(x1),   .b(tap1), .p(p1));
    xq_lmul u_t3 (.clk(clk), .a(x3),   .b(tap3), .p(p3));
    // All products start in the same clock (the inputs of sample n are
    // x0..x4, r2 at the same time). DSP latency 2, LUT latency 5: delay the
    // DSP products by 3.
    reg signed [35:0] gi_d [0:2];
    reg signed [35:0] gq_d [0:2];
    reg signed [35:0] ph_d [0:2];
`ifndef SYNTHESIS   // simulation start values (the FPGA starts at 0)
    initial for (n = 0; n < 3; n = n + 1) begin gi_d[n] = 0; gq_d[n] = 0; ph_d[n] = 0; end
`endif
    always @(posedge clk) begin
        gi_d[0] <= p_gi; gi_d[1] <= gi_d[0]; gi_d[2] <= gi_d[1];
        gq_d[0] <= p_gq; gq_d[1] <= gq_d[0]; gq_d[2] <= gq_d[1];
        ph_d[0] <= p_ph; ph_d[1] <= ph_d[0]; ph_d[2] <= ph_d[1];
    end
    reg signed [38:0] sq = 0, si = 0, sa = 0, sb = 0, si0 = 0;
    always @(posedge clk) begin
        si0 <= gi_d[2];
        sa  <= gq_d[2] + ph_d[2];
        sb  <= p1 + p3;
        si  <= si0;
        sq  <= sa + sb;
    end
    always @(posedge clk) begin
        out_i <= (si + 39'sd16384) >>> 15;
        out_q <= (sq + 39'sd16384) >>> 15;
    end
endmodule

// Pipelined signed 18 x 16 multiplier in LUTs (shift-and-add, adder tree).
// Latency 5 (input register + 4 tree levels).
module xq_lmul (
    input  wire               clk,
    input  wire signed [17:0] a,
    input  wire signed [15:0] b,
    output wire signed [33:0] p
);
    reg signed [17:0] ar = 0;
    reg        [15:0] br = 0;
    always @(posedge clk) begin ar <= a; br <= b; end
    wire signed [33:0] ax = {{16{ar[17]}}, ar};
    wire signed [33:0] pp [0:15];
    genvar k;
    generate for (k = 0; k < 16; k = k + 1) begin : g_pp
        if (k == 15) begin : g_neg
            assign pp[k] = br[k] ? -(ax <<< k) : 34'sd0;
        end else begin : g_pos
            assign pp[k] = br[k] ? (ax <<< k) : 34'sd0;
        end
    end endgenerate
    reg signed [33:0] l1 [0:7];
    reg signed [33:0] l2 [0:3];
    reg signed [33:0] l3 [0:1];
    reg signed [33:0] l4 = 0;
    integer i;
`ifndef SYNTHESIS
    initial begin
        for (i = 0; i < 8; i = i + 1) l1[i] = 0;
        for (i = 0; i < 4; i = i + 1) l2[i] = 0;
        l3[0] = 0; l3[1] = 0;
    end
`endif
    always @(posedge clk) begin
        for (i = 0; i < 8; i = i + 1) l1[i] <= pp[2*i] + pp[2*i+1];
        for (i = 0; i < 4; i = i + 1) l2[i] <= l1[2*i] + l1[2*i+1];
        l3[0] <= l2[0] + l2[1];
        l3[1] <= l2[2] + l2[3];
        l4    <= l3[0] + l3[1];
    end
    assign p = l4;
endmodule

`default_nettype wire
