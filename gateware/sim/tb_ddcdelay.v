// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// DDC group delay per decimation (register DDC_DELAY): impulse at the DDC
// input, centroid of the (linear-phase) output pulse. Compares with the
// table in xq_ddc.v (delay_ticks).
`timescale 1ns/1ps
module tb_ddcdelay;
    reg clk = 0;
    always #6.25 clk = ~clk;
    reg rst = 1;
    reg [2:0] rlog = 2;
    reg signed [13:0] x = 0;
    wire ov, sat;
    wire signed [15:0] oi, oq;
    wire [15:0] dly;
    xq_ddc dut (.clk(clk), .rst(rst), .x(x), .freq(32'd0), .dither(1'b0), .rlog(rlog),
        .gain(rlog), .out_v(ov), .out_i(oi), .out_q(oq), .sat(sat), .delay_ticks(dly));
    integer cyc = 0;
    always @(posedge clk) cyc = cyc + 1;
    real sw, swc;
    always @(posedge clk) if (ov) begin sw = sw + oi; swc = swc + oi * 1.0 * cyc; end
    integer r, c_imp, fails = 0;
    real tau;
    initial begin
        for (r = 2; r <= 7; r = r + 1) begin
            rst = 1; rlog = r; x = 0;
            repeat (20) @(posedge clk); rst = 0;
            repeat (3000) @(posedge clk);
            sw = 0; swc = 0;
            @(negedge clk); x = 14'sd8191; c_imp = cyc + 1;   // sampled at the next edge
            @(negedge clk); x = 0;
            repeat (100 << r) @(posedge clk);
            tau = swc / sw - c_imp;
            $display("rlog %0d: group delay %0.2f ticks (table %0d)", r, tau, dly);
            if (tau - dly > 1.0 || dly - tau > 1.0) fails = fails + 1;
        end
        $display("%s ddc delay (%0d failures)", fails ? "FAIL" : "PASS", fails);
        $finish;
    end
endmodule
