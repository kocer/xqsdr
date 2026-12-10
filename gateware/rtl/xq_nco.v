// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Numerically controlled oscillator.
//   - 32-bit phase accumulator: f = freq * fclk / 2**32.
//   - 14 bits of phase address a quarter-wave table of 4096 x 17 bit
//     (two read ports of one DP16KD group: sin and cos).
//   - Optional phase dither: a 32-bit LFSR adds a uniform random value
//     below the truncation point. This turns the phase-truncation spurs
//     (about -84 dBc) into noise.
//   - Output 18-bit signed, peak 131071. Latency: 5 clocks from the
//     accumulator to the output.
// The table file comes from gateware/tools/gen_tables.py.
`default_nettype none
`timescale 1ns/1ps
`ifndef XQ_NCO_LUT
`define XQ_NCO_LUT "nco_qlut.hex"
`endif

module xq_nco (
    input  wire               clk,
    input  wire               rst,
    input  wire               ce,        // advance one step
    input  wire        [31:0] freq,
    input  wire               dither,
    output reg  signed [17:0] cos_o = 0,
    output reg  signed [17:0] sin_o = 0
);
    reg [16:0] rom [0:4095];
    initial $readmemh(`XQ_NCO_LUT, rom);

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

    // stage 3: table read
    reg [16:0] ts = 0, tc = 0;
    reg        ns2 = 1'b0, nc2 = 1'b0;
    always @(posedge clk) begin
        ts  <= rom[as];
        tc  <= rom[ac];
        ns2 <= ns;
        nc2 <= nc;
    end

    // stage 4: register after the block RAM (its clock-to-out is long)
    reg [16:0] ts2 = 0, tc2 = 0;
    reg        ns3 = 1'b0, nc3 = 1'b0;
    always @(posedge clk) begin
        ts2 <= ts; tc2 <= tc; ns3 <= ns2; nc3 <= nc2;
    end
    // stage 5: sign
    always @(posedge clk) begin
        sin_o <= ns3 ? -$signed({1'b0, ts2}) : $signed({1'b0, ts2});
        cos_o <= nc3 ? -$signed({1'b0, tc2}) : $signed({1'b0, tc2});
    end
endmodule

`default_nettype wire
