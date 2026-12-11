// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Numerically controlled oscillator.
//   - 32-bit phase accumulator: f = freq * fclk / 2**32.
//   - 14 bits of phase address a quarter-wave table of 4096 x 17 bit in
//     four block RAMs (xq_nco_rom.v, two read ports each: sin and cos);
//     every block RAM output is registered before the segment select.
//   - Optional phase dither: a 32-bit LFSR adds a uniform random value
//     below the truncation point. This turns the phase-truncation spurs
//     (about -84 dBc) into noise.
//   - Output 18-bit signed, peak 131071. Latency: 7 clocks from the
//     accumulator to the output.
// The table comes from gateware/tools/gen_tables.py.
`default_nettype none
`timescale 1ns/1ps

module xq_nco #(
    // 1: the block RAM output registers are used (REGMODE OUTREG, set on
    // the cells by syn/build_core.sh after synth_ecp5): one more clock in
    // the RAM path, matched here in synthesis only
    parameter OREG = 0
) (
    input  wire               clk,
    input  wire               rst,
    input  wire               ce,        // advance one step
    input  wire        [31:0] freq,
    input  wire               dither,
    output reg  signed [17:0] cos_o = 0,
    output reg  signed [17:0] sin_o = 0
);

    reg [31:0] acc = 0;
    reg [31:0] lfsr = 32'h1;
    always @(posedge clk) begin
        if (rst) acc <= 0;
        else if (ce) acc <= acc + freq;
        // Galois LFSR x^32 + x^22 + x^2 + x + 1
        lfsr <= {1'b0, lfsr[31:1]} ^ (lfsr[0] ? 32'h80200003 : 32'h0);
    end

    // stage 1: dither and quadrant split
    reg [13:0] ph = 0;
    always @(posedge clk) ph <= (acc + (dither ? {14'd0, lfsr[17:0]} : 32'd0)) >> 18;

    wire [13:0] phc = ph + 14'd4096;      // cos = sin(phase + pi/2)
    reg  [11:0] as = 0, ac = 0;
    reg         ns = 1'b0, nc = 1'b0;
    always @(posedge clk) begin
        as <= ph[12]  ? ~ph[11:0]  : ph[11:0];
        ac <= phc[12] ? ~phc[11:0] : phc[11:0];
        ns <= ph[13];
        nc <= phc[13];
    end

    // stage 3: table read, four 1024-entry block RAMs (xq_nco_rom.v)
    wire [16:0] qs0, qs1, qs2, qs3, qc0, qc1, qc2, qc3;
    xq_nco_seg0 u_s0 (.clk(clk), .aa(as[9:0]), .ab(ac[9:0]), .qa(qs0), .qb(qc0));
    xq_nco_seg1 u_s1 (.clk(clk), .aa(as[9:0]), .ab(ac[9:0]), .qa(qs1), .qb(qc1));
    xq_nco_seg2 u_s2 (.clk(clk), .aa(as[9:0]), .ab(ac[9:0]), .qa(qs2), .qb(qc2));
    xq_nco_seg3 u_s3 (.clk(clk), .aa(as[9:0]), .ab(ac[9:0]), .qa(qs3), .qb(qc3));
    reg [1:0] hs0 = 0, hc0 = 0, hs = 0, hc = 0;
    reg       ns1 = 1'b0, nc1 = 1'b0, ns2 = 1'b0, nc2 = 1'b0;
    always @(posedge clk) begin
        hs0 <= as[11:10]; hc0 <= ac[11:10];
        ns1 <= ns; nc1 <= nc;
    end
`ifdef SYNTHESIS
    localparam XTRA = OREG;
`else
    localparam XTRA = 0;
`endif
    generate if (XTRA) begin : g_oreg
        always @(posedge clk) begin hs <= hs0; hc <= hc0; ns2 <= ns1; nc2 <= nc1; end
    end else begin : g_noreg
        always @(*) begin hs = hs0; hc = hc0; ns2 = ns1; nc2 = nc1; end
    end endgenerate
    // stage 4: each block RAM output goes straight into a flip-flop (the
    // block RAM clock-to-out is 5 ns: no logic in front of these)
    reg [16:0] rs0 = 0, rs1 = 0, rs2 = 0, rs3 = 0, rc0 = 0, rc1 = 0, rc2 = 0, rc3 = 0;
    reg [1:0]  hs2 = 0, hc2 = 0;
    reg        ns3 = 1'b0, nc3 = 1'b0;
    always @(posedge clk) begin
        rs0 <= qs0; rs1 <= qs1; rs2 <= qs2; rs3 <= qs3;
        rc0 <= qc0; rc1 <= qc1; rc2 <= qc2; rc3 <= qc3;
        hs2 <= hs; hc2 <= hc; ns3 <= ns2; nc3 <= nc2;
    end
    // stage 5: segment select
    reg [16:0] ts2 = 0, tc2 = 0;
    reg        ns4 = 1'b0, nc4 = 1'b0;
    always @(posedge clk) begin
        case (hs2) 2'd0: ts2 <= rs0; 2'd1: ts2 <= rs1; 2'd2: ts2 <= rs2; default: ts2 <= rs3; endcase
        case (hc2) 2'd0: tc2 <= rc0; 2'd1: tc2 <= rc1; 2'd2: tc2 <= rc2; default: tc2 <= rc3; endcase
        ns4 <= ns3; nc4 <= nc3;
    end
    // stage 6: sign
    always @(posedge clk) begin
        sin_o <= ns4 ? -$signed({1'b0, ts2}) : $signed({1'b0, ts2});
        cos_o <= nc4 ? -$signed({1'b0, tc2}) : $signed({1'b0, tc2});
    end
endmodule

`default_nettype wire
