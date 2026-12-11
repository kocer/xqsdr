// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Signed 18 x 18 multiplier with input and output registers (latency 2).
// One MULT18X18D. Keep both operands at 18 bits or less, otherwise yosys
// splits the product over more than one DSP block.
// Synthesis: the registers are the DSP block's own input and output
// registers (nextpnr, LFE5U-25 -7: 235 MHz; with fabric registers around
// a combinational MULT18X18D only 142 MHz, too slow for the 160 MHz DUC).
// Simulation: behavioural model with the same latency.
`default_nettype none
`timescale 1ns/1ps

module xq_mul #(
    parameter AW = 18,
    parameter BW = 18
) (
    input  wire                    clk,
    input  wire signed [AW-1:0]    a,
    input  wire signed [BW-1:0]    b,
    output wire signed [AW+BW-1:0] p
);
`ifdef SYNTHESIS
    // MULT18X18D with its own input and output registers (latency 2)
    wire [17:0] ax = {{(18-AW){a[AW-1]}}, a};
    wire [17:0] bx = {{(18-BW){b[BW-1]}}, b};
    wire [35:0] pw;
    MULT18X18D #(.REG_INPUTA_CLK("CLK0"), .REG_INPUTB_CLK("CLK0"), .REG_OUTPUT_CLK("CLK0"),
                 .GSR("DISABLED"), .RESETMODE("SYNC"), .CLK0_DIV("ENABLED")) u_dsp (
        .A0(ax[0]),
        .A1(ax[1]),
        .A2(ax[2]),
        .A3(ax[3]),
        .A4(ax[4]),
        .A5(ax[5]),
        .A6(ax[6]),
        .A7(ax[7]),
        .A8(ax[8]),
        .A9(ax[9]),
        .A10(ax[10]),
        .A11(ax[11]),
        .A12(ax[12]),
        .A13(ax[13]),
        .A14(ax[14]),
        .A15(ax[15]),
        .A16(ax[16]),
        .A17(ax[17]),
        .B0(bx[0]),
        .B1(bx[1]),
        .B2(bx[2]),
        .B3(bx[3]),
        .B4(bx[4]),
        .B5(bx[5]),
        .B6(bx[6]),
        .B7(bx[7]),
        .B8(bx[8]),
        .B9(bx[9]),
        .B10(bx[10]),
        .B11(bx[11]),
        .B12(bx[12]),
        .B13(bx[13]),
        .B14(bx[14]),
        .B15(bx[15]),
        .B16(bx[16]),
        .B17(bx[17]),
        .C17(1'b0), .C16(1'b0), .C15(1'b0), .C14(1'b0), .C13(1'b0), .C12(1'b0), .C11(1'b0),
        .C10(1'b0), .C9(1'b0), .C8(1'b0), .C7(1'b0), .C6(1'b0), .C5(1'b0), .C4(1'b0),
        .C3(1'b0), .C2(1'b0), .C1(1'b0), .C0(1'b0),
        .SIGNEDA(1'b1), .SIGNEDB(1'b1), .SOURCEA(1'b0), .SOURCEB(1'b0),
        .CLK0(clk), .CLK1(1'b0), .CLK2(1'b0), .CLK3(1'b0),
        .CE0(1'b1), .CE1(1'b0), .CE2(1'b0), .CE3(1'b0),
        .RST0(1'b0), .RST1(1'b0), .RST2(1'b0), .RST3(1'b0),
        .P0(pw[0]),
        .P1(pw[1]),
        .P2(pw[2]),
        .P3(pw[3]),
        .P4(pw[4]),
        .P5(pw[5]),
        .P6(pw[6]),
        .P7(pw[7]),
        .P8(pw[8]),
        .P9(pw[9]),
        .P10(pw[10]),
        .P11(pw[11]),
        .P12(pw[12]),
        .P13(pw[13]),
        .P14(pw[14]),
        .P15(pw[15]),
        .P16(pw[16]),
        .P17(pw[17]),
        .P18(pw[18]),
        .P19(pw[19]),
        .P20(pw[20]),
        .P21(pw[21]),
        .P22(pw[22]),
        .P23(pw[23]),
        .P24(pw[24]),
        .P25(pw[25]),
        .P26(pw[26]),
        .P27(pw[27]),
        .P28(pw[28]),
        .P29(pw[29]),
        .P30(pw[30]),
        .P31(pw[31]),
        .P32(pw[32]),
        .P33(pw[33]),
        .P34(pw[34]),
        .P35(pw[35]));
    assign p = pw[AW+BW-1:0];
`else

    reg signed [AW-1:0] a_r = 0;
    reg signed [BW-1:0] b_r = 0;
    reg signed [AW+BW-1:0] p_r = 0;
    always @(posedge clk) begin
        a_r <= a;
        b_r <= b;
        p_r <= a_r * b_r;
    end
    assign p = p_r;
`endif
endmodule

`default_nettype wire
