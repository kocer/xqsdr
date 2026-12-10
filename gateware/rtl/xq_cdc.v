// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Clock domain crossing primitives.
//   xq_sync      : two-flop synchroniser for a level (one bit per instance,
//                  or a bus of independent quasi-static bits).
//   xq_pulse_sync: one-cycle pulse in the source domain -> one-cycle pulse
//                  in the destination domain (toggle method). The source
//                  pulses must be at least 3 destination cycles apart.
//   xq_rst_sync  : asynchronous assert, synchronous release.
//   xq_bus_sync  : multi-bit value that changes slowly. The source loads a
//                  hold register and toggles a flag; the destination copies
//                  the hold register two cycles after the toggle arrives.
`default_nettype none
`timescale 1ns/1ps

module xq_sync #(
    parameter W = 1,
    parameter [W-1:0] INIT = {W{1'b0}}
) (
    input  wire         clk,
    input  wire [W-1:0] d,
    output wire [W-1:0] q
);
    (* async_reg = "true" *) reg [W-1:0] s1 = INIT;
    (* async_reg = "true" *) reg [W-1:0] s2 = INIT;
    always @(posedge clk) begin
        s1 <= d;
        s2 <= s1;
    end
    assign q = s2;
endmodule

module xq_pulse_sync (
    input  wire src_clk,
    input  wire src_pulse,
    input  wire dst_clk,
    output wire dst_pulse
);
    reg tgl = 1'b0;
    always @(posedge src_clk) if (src_pulse) tgl <= ~tgl;
    wire t_s;
    xq_sync #(.W(1)) u_s (.clk(dst_clk), .d(tgl), .q(t_s));
    reg t_d = 1'b0;
    always @(posedge dst_clk) t_d <= t_s;
    assign dst_pulse = t_s ^ t_d;
endmodule

module xq_rst_sync (
    input  wire clk,
    input  wire arst,      // active high, asynchronous
    output wire rst        // active high, released synchronously
);
    (* async_reg = "true" *) reg r1 = 1'b1;
    (* async_reg = "true" *) reg r2 = 1'b1;
    always @(posedge clk or posedge arst) begin
        if (arst) begin
            r1 <= 1'b1;
            r2 <= 1'b1;
        end else begin
            r1 <= 1'b0;
            r2 <= r1;
        end
    end
    assign rst = r2;
endmodule

module xq_bus_sync #(
    parameter W = 32
) (
    input  wire         src_clk,
    input  wire         src_load,   // pulse: capture src_d
    input  wire [W-1:0] src_d,
    input  wire         dst_clk,
    output reg  [W-1:0] dst_q = {W{1'b0}},
    output reg          dst_upd = 1'b0   // one-cycle pulse when dst_q changes
);
    reg [W-1:0] hold = {W{1'b0}};
    reg         tgl = 1'b0;
    always @(posedge src_clk) if (src_load) begin
        hold <= src_d;
        tgl  <= ~tgl;
    end
    wire t_s;
    xq_sync #(.W(1)) u_s (.clk(dst_clk), .d(tgl), .q(t_s));
    reg t_d = 1'b0;
    always @(posedge dst_clk) begin
        t_d     <= t_s;
        dst_upd <= 1'b0;
        if (t_s ^ t_d) begin
            dst_q   <= hold;        // hold is stable: it changed >= 2 dst cycles ago
            dst_upd <= 1'b1;
        end
    end
endmodule

`default_nettype wire
