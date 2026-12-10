// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// ECP5 I/O primitive wrappers (hardware/TIMING.md rule G1). With
// SYNTHESIS defined (yosys) they instantiate the IOLOGIC primitives; in
// simulation they are behavioural models with the same cycle behaviour.
// Connect the pad side of each wrapper directly to a top-level port.
//   xq_oddr  : ODDRX1F. q = d0 after the rising edge of clk, d1 after the
//              falling edge. d0 = d1 = x gives a registered output.
//   xq_iddr  : IDDRX1F. q0 = pad at the rising edge, q1 = pad at the
//              following falling edge, both presented after the next
//              rising edge.
//   xq_ireg  : IFS1P3DX input register.
//   xq_idelay: DELAYF, 128 taps (about 25 ps each, FPGA-TN-02035). loadn
//              low resets to DEL_VALUE; a rising edge on move changes the
//              delay by one tap (direction 0 = more delay in the model;
//              check the polarity on hardware: the training does not
//              depend on it). cflag = at the end of the range.
`default_nettype none
`timescale 1ns/1ps

module xq_oddr (
    input  wire clk,
    input  wire d0,
    input  wire d1,
    output wire q
);
`ifdef SYNTHESIS
    ODDRX1F u (.SCLK(clk), .RST(1'b0), .D0(d0), .D1(d1), .Q(q));
`else
    // 0.2 ns inertial output delay: no zero-time glitch at the clock edge
    reg r0 = 1'b0, r1 = 1'b0;
    always @(posedge clk) begin r0 <= d0; r1 <= d1; end
    assign #0.2 q = clk ? r0 : r1;
`endif
endmodule

module xq_iddr (
    input  wire clk,
    input  wire d,
    output wire q0,
    output wire q1
);
`ifdef SYNTHESIS
    IDDRX1F u (.D(d), .SCLK(clk), .RST(1'b0), .Q0(q0), .Q1(q1));
`else
    reg r = 1'b0, f = 1'b0, o0 = 1'b0, o1 = 1'b0;
    always @(posedge clk) r <= d;
    always @(negedge clk) f <= d;
    always @(posedge clk) begin o0 <= r; o1 <= f; end
    assign q0 = o0;
    assign q1 = o1;
`endif
endmodule

module xq_ireg (
    input  wire clk,
    input  wire d,
    output wire q
);
`ifdef SYNTHESIS
    IFS1P3DX u (.D(d), .SP(1'b1), .SCLK(clk), .CD(1'b0), .Q(q));
`else
    reg r = 1'b0;
    always @(posedge clk) r <= d;
    assign q = r;
`endif
endmodule

module xq_idelay #(
    parameter integer DEL_VALUE = 0
) (
    input  wire a,
    input  wire loadn,
    input  wire move,
    input  wire direction,
    output wire z,
    output wire cflag
);
`ifdef SYNTHESIS
    DELAYF #(.DEL_MODE("USER_DEFINED"), .DEL_VALUE(DEL_VALUE)) u (
        .A(a), .LOADN(loadn), .MOVE(move), .DIRECTION(direction), .Z(z), .CFLAG(cflag));
`else
    integer tap = DEL_VALUE;
    always @(negedge loadn) tap = DEL_VALUE;
    always @(posedge move) if (loadn) begin
        if (!direction && tap < 127) tap = tap + 1;
        else if (direction && tap > 0) tap = tap - 1;
    end
    assign cflag = (tap == 0) || (tap == 127);
    reg zr = 1'b0;
    always @(a) zr <= #(0.025 * tap) a;
    assign z = zr;
`endif
endmodule

`default_nettype wire
