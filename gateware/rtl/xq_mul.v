// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Signed 18 x 18 multiplier with input and output registers (latency 2).
// One MULT18X18D. Keep both operands at 18 bits or less, otherwise yosys
// splits the product over more than one DSP block.
`default_nettype none
`timescale 1ns/1ps

module xq_mul #(
    parameter AW = 18,
    parameter BW = 18
) (
    input  wire                    clk,
    input  wire signed [AW-1:0]    a,
    input  wire signed [BW-1:0]    b,
    output reg  signed [AW+BW-1:0] p = 0
);
    reg signed [AW-1:0] a_r = 0;
    reg signed [BW-1:0] b_r = 0;
    always @(posedge clk) begin
        a_r <= a;
        b_r <= b;
        p   <= a_r * b_r;
    end
endmodule

`default_nettype wire
