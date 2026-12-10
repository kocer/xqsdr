// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Register access over the GPIF command channel (threads 2 and 3).
// Command, 3 words: w0 = {op[1:0], 6'b0, addr[7:0]}, w1 = data[31:16],
// w2 = data[15:0].
//   op 01 write, with a response
//   op 10 read, with a response
//   op 11 write, no response (posted: bulk flash data)
//   op 00 no operation, with a response (synchronisation)
// Response, 3 words: {op[1:0], 5'b0, err, addr[7:0]}, data[31:16],
// data[15:0] (read data, or the written data). A batch of responses is
// one short packet (PKTEND# on its last word).
// Register bus: wr_stb with wr_addr/wr_data; rd_stb with rd_addr, the
// read data is taken two clocks later (rd_data from a registered mux).
`default_nettype none
`timescale 1ns/1ps

module xq_cmd (
    input  wire        clk,
    input  wire        rst,
    input  wire        cmd_wr,
    input  wire [15:0] cmd_word,
    output wire        cmd_space,
    output wire        rsp_valid,
    output wire [15:0] rsp_data,
    output wire        rsp_last,
    input  wire        rsp_take,
    output reg         wr_stb = 1'b0,
    output reg         rd_stb = 1'b0,
    output reg  [7:0]  addr = 0,
    output reg  [31:0] wdata = 0,
    input  wire [31:0] rd_data,
    input  wire [7:0]  n_regs          // addresses >= n_regs give err
);
    wire        c_v;
    wire [15:0] c_d;
    wire [4:0]  c_n;
    reg         c_pop = 1'b0;
    xq_sfifo #(.W(16), .AW(4)) u_c (.clk(clk), .rst(rst), .wr_en(cmd_wr), .wr_data(cmd_word),
        .full(), .rd_en(c_pop), .rd_data(c_d), .rd_valid(c_v), .count(c_n));
    assign cmd_space = (c_n < 5'd12);

    reg         r_push = 1'b0;
    reg  [15:0] r_w = 0;
    wire [5:0]  r_n;
    xq_sfifo #(.W(16), .AW(5)) u_r (.clk(clk), .rst(rst), .wr_en(r_push), .wr_data(r_w),
        .full(), .rd_en(rsp_take), .rd_data(rsp_data), .rd_valid(rsp_valid), .count(r_n));

    localparam P_W0 = 3'd0, P_W1 = 3'd1, P_W2 = 3'd2, P_EXE = 3'd3, P_RD = 3'd4,
               P_R0 = 3'd5, P_R1 = 3'd6, P_R2 = 3'd7;
    reg [2:0]  st = P_W0;
    reg [1:0]  op = 0;
    reg [1:0]  rw = 0;
    reg        err = 1'b0;
    reg [31:0] rdat = 0;
    assign rsp_last = (r_n == 1) && (st == P_W0) && !c_v && !r_push;

    always @(posedge clk) begin
        c_pop  <= 1'b0;
        wr_stb <= 1'b0;
        rd_stb <= 1'b0;
        r_push <= 1'b0;
        if (rst) begin
            st <= P_W0;
        end else case (st)
        P_W0: if (c_v && !c_pop) begin
            op <= c_d[15:14]; addr <= c_d[7:0]; c_pop <= 1'b1; st <= P_W1;
        end
        P_W1: if (c_v && !c_pop) begin wdata[31:16] <= c_d; c_pop <= 1'b1; st <= P_W2; end
        P_W2: if (c_v && !c_pop) begin wdata[15:0]  <= c_d; c_pop <= 1'b1; st <= P_EXE; end
        P_EXE: begin
            err <= (addr >= n_regs);
            if (op == 2'b10) begin
                rd_stb <= (addr < n_regs); rw <= 2'd2; st <= P_RD;
            end else begin
                wr_stb <= (op[0]) && (addr < n_regs);
                rdat   <= wdata;
                st     <= (op == 2'b11) ? P_W0 : P_R0;
            end
        end
        P_RD: begin
            if (rw != 0) rw <= rw - 1'b1;
            else begin rdat <= rd_data; st <= P_R0; end
        end
        P_R0: if (r_n <= 6'd28) begin
            r_push <= 1'b1; r_w <= {op, 5'd0, err, addr}; st <= P_R1;
        end
        P_R1: begin r_push <= 1'b1; r_w <= rdat[31:16]; st <= P_R2; end
        default: begin r_push <= 1'b1; r_w <= rdat[15:0]; st <= P_W0; end
        endcase
    end
endmodule

`default_nettype wire
