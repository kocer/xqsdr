// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// FIFOs.
//   xq_afifo: dual-clock FIFO, Gray-code pointers, block RAM with a
//             registered read port (maps to DP16KD), a flip-flop stage
//             after the RAM output (its clock-to-out is long), first-word-
//             fall-through output. wr_free and rd_count are conservative
//             (they lag the other side by about four cycles).
//   xq_sfifo: single-clock FIFO, first-word-fall-through, small depths
//             (distributed RAM or registers).
`default_nettype none
`timescale 1ns/1ps

module xq_afifo #(
    parameter W  = 32,
    parameter AW = 11              // depth 2**AW
) (
    input  wire          arst,     // asynchronous reset, both sides
    // write side
    input  wire          wclk,
    input  wire          wr_en,
    input  wire [W-1:0]  wr_data,
    output wire          wr_full,
    output reg  [AW:0]   wr_free = {1'b1, {AW{1'b0}}},
    // read side
    input  wire          rclk,
    input  wire          rd_en,    // acknowledge of rd_data (FWFT)
    output wire [W-1:0]  rd_data,
    output wire          rd_valid,
    output reg  [AW:0]   rd_count = {(AW+1){1'b0}}
);
    localparam DEPTH = 1 << AW;

    wire wrst, rrst;
    xq_rst_sync u_wrst (.clk(wclk), .arst(arst), .rst(wrst));
    xq_rst_sync u_rrst (.clk(rclk), .arst(arst), .rst(rrst));

    function [AW:0] bin2gray(input [AW:0] b);
        bin2gray = b ^ (b >> 1);
    endfunction
    function [AW:0] gray2bin(input [AW:0] g);
        integer i;
        begin
            gray2bin[AW] = g[AW];
            for (i = AW - 1; i >= 0; i = i - 1)
                gray2bin[i] = gray2bin[i+1] ^ g[i];
        end
    endfunction

    reg [W-1:0] mem [0:DEPTH-1];

    // ---------------- write side
    reg  [AW:0] wbin = 0, wgray = 0;
    reg  [AW:0] rbin = 0, rgray = 0;      // read side: address of the next RAM read
    wire [AW:0] rgray_w;
    xq_sync #(.W(AW+1)) u_rg (.clk(wclk), .d(rgray), .q(rgray_w));
    reg  [AW:0] rbin_w = 0;               // registered: shorter paths, one clock later
    always @(posedge wclk) rbin_w <= gray2bin(rgray_w);
    wire [AW:0] wused  = wbin - rbin_w;
    assign wr_full = (wused == DEPTH[AW:0]);
    wire do_wr = wr_en && !wr_full;

    always @(posedge wclk) if (do_wr) mem[wbin[AW-1:0]] <= wr_data;

    always @(posedge wclk or posedge wrst) begin
        if (wrst) begin
            wbin    <= 0;
            wgray   <= 0;
            wr_free <= DEPTH[AW:0];
        end else begin
            wbin    <= wbin + {{AW{1'b0}}, do_wr};
            wgray   <= bin2gray(wbin + {{AW{1'b0}}, do_wr});
            wr_free <= DEPTH[AW:0] - wused - {{AW{1'b0}}, do_wr};
        end
    end

    // ---------------- read side
    wire [AW:0] wgray_r;
    xq_sync #(.W(AW+1)) u_wg (.clk(rclk), .d(wgray), .q(wgray_r));
    reg  [AW:0] wbin_r = 0;               // registered: shorter paths, one clock later
    always @(posedge rclk) wbin_r <= gray2bin(wgray_r);
    wire        ram_has = (wbin_r != rbin);

    // Output pipeline: RAM output (stage A, block RAM clock-to-out), a plain
    // register (stage B: the RAM output only loads a flip-flop), output
    // register (first word fall through).
    reg [W-1:0] ram_q;
    reg         va = 1'b0;
    reg [W-1:0] qb;
    reg         vb = 1'b0;
    reg [W-1:0] out_q;
    reg         out_v = 1'b0;
    wire out_take = rd_en && out_v;
    wire out_free = !out_v || out_take;
    wire b_move   = vb && out_free;
    wire b_free   = !vb || b_move;
    wire a_move   = va && b_free;
    wire a_free   = !va || a_move;
    wire issue    = ram_has && a_free;

    always @(posedge rclk) if (issue) ram_q <= mem[rbin[AW-1:0]];
    always @(posedge rclk) if (a_move) qb <= ram_q;
    always @(posedge rclk) if (b_move) out_q <= qb;

    always @(posedge rclk or posedge rrst) begin
        if (rrst) begin
            rbin  <= 0;
            rgray <= 0;
            va <= 1'b0; vb <= 1'b0; out_v <= 1'b0;
            rd_count <= 0;
        end else begin
            if (issue) begin
                rbin  <= rbin + 1'b1;
                rgray <= bin2gray(rbin + 1'b1);
            end
            va    <= issue  ? 1'b1 : (va && !a_move);
            vb    <= a_move ? 1'b1 : (vb && !b_move);
            out_v <= b_move ? 1'b1 : (out_v && !out_take);
            rd_count <= (wbin_r - rbin) + {{AW{1'b0}}, va} + {{AW{1'b0}}, vb}
                        + {{AW{1'b0}}, out_v} - {{AW{1'b0}}, out_take};
        end
    end
    assign rd_data  = out_q;
    assign rd_valid = out_v;
endmodule

module xq_sfifo #(
    parameter W  = 16,
    parameter AW = 4
) (
    input  wire         clk,
    input  wire         rst,
    input  wire         wr_en,
    input  wire [W-1:0] wr_data,
    output wire         full,
    input  wire         rd_en,
    output wire [W-1:0] rd_data,
    output wire         rd_valid,
    output reg  [AW:0]  count = 0
);
    localparam DEPTH = 1 << AW;
    reg [W-1:0] mem [0:DEPTH-1];
    reg [AW-1:0] wp = 0, rp = 0;
    assign full     = (count == DEPTH[AW:0]);
    assign rd_valid = (count != 0);
    assign rd_data  = mem[rp];
    wire do_wr = wr_en && !full;
    wire do_rd = rd_en && rd_valid;
    always @(posedge clk) if (do_wr) mem[wp] <= wr_data;
    always @(posedge clk) begin
        if (rst) begin
            wp <= 0; rp <= 0; count <= 0;
        end else begin
            if (do_wr) wp <= wp + 1'b1;
            if (do_rd) rp <= rp + 1'b1;
            count <= count + {{AW{1'b0}}, do_wr} - {{AW{1'b0}}, do_rd};
        end
    end
endmodule

`default_nettype wire
