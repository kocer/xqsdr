// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Command channel, PROTOCOL.md 4.2 (threads 2 and 3). 16-bit words, little
// endian (the GPIF word is the 16-bit value).
// Command buffer: 0xC3A5, n (1-126), sequence (2 words, low first), then n
// records of 4 words: address, operation, data low, data high.
//   operation 0 WRITE, 1 READ, 2 DELAY_US (data = us, <= 100000),
//   3 WAIT_SET (until (register & data) == data, time-out 10 ms).
// Response buffer (one short packet, PKTEND# on the last word): 0xC3A6, m
// (read results), sequence (2 words), status (2 words: 0 = all done; else
// bits 15:0 = failed record index + 1, bits 23:16 = cause: 1 bad address,
// 2 WAIT_SET time-out, 3 bad operation, 4 access refused), then m read
// words of 32 bit (low half first). Execution stops at the first failure;
// the remaining records are read and ignored. Words before a 0xC3A5 are
// skipped (resynchronisation).
// Register bus: wr_stb / rd_stb with addr and wdata; rd_data is valid 3
// clocks after rd_stb. addr_ok and wr_ok (registered from addr and wdata,
// valid two clocks after wdata) give causes 1 and 4. A write completes when `busy` (SPI shift) is low.
`default_nettype none
`timescale 1ns/1ps

module xq_cmd #(
    parameter integer CLK_PER_US = 100
) (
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
    output reg  [15:0] addr = 0,
    output reg  [31:0] wdata = 0,
    input  wire [31:0] rd_data,
    input  wire        addr_ok,
    input  wire        wr_ok,
    input  wire        busy,
    output reg  [15:0] n_errors = 0
);
    // ---- command words in
    wire        c_v;
    wire [15:0] c_d;
    wire [5:0]  c_n;
    reg         c_pop = 1'b0;
    xq_sfifo #(.W(16), .AW(5)) u_c (.clk(clk), .rst(rst), .wr_en(cmd_wr), .wr_data(cmd_word),
        .full(), .rd_en(c_pop), .rd_data(c_d), .rd_valid(c_v), .count(c_n));
    assign cmd_space = (c_n < 6'd28);
    wire c_take = c_v && !c_pop;

    // ---- read results (32 bit), then the response words out
    reg         q_push = 1'b0, q_pop = 1'b0;
    reg  [31:0] q_w = 0;
    wire [31:0] q_d;
    wire        q_v;
    wire [7:0]  q_n;
    xq_sfifo #(.W(32), .AW(7)) u_q (.clk(clk), .rst(rst), .wr_en(q_push), .wr_data(q_w),
        .full(), .rd_en(q_pop), .rd_data(q_d), .rd_valid(q_v), .count(q_n));
    reg         r_push = 1'b0;
    reg  [16:0] r_w = 0;
    wire [16:0] r_q;
    wire [5:0]  r_n;
    xq_sfifo #(.W(17), .AW(5)) u_r (.clk(clk), .rst(rst), .wr_en(r_push), .wr_data(r_w),
        .full(), .rd_en(rsp_take), .rd_data(r_q), .rd_valid(rsp_valid), .count(r_n));
    assign rsp_data = r_q[15:0];
    assign rsp_last = r_q[16];

    localparam P_MAGIC = 4'd0, P_N = 4'd1, P_SEQ0 = 4'd2, P_SEQ1 = 4'd3, P_ADDR = 4'd4,
               P_OP = 4'd5, P_DLO = 4'd6, P_DHI = 4'd7, P_EXE = 4'd8, P_WAIT = 4'd9,
               P_RSP = 4'd10, P_RDAT = 4'd11, P_CHK = 4'd12, P_CHK2 = 4'd13;
    reg [3:0]  st = P_MAGIC;
    reg [6:0]  n = 0, idx = 0;
    reg [31:0] seq = 0;
    reg [15:0] op = 0;
    reg [15:0] fail_idx = 0;
    reg [7:0]  fail_cause = 0;
    reg [7:0]  m = 0;
    reg [23:0] wt = 0;            // wait / time-out counter (clocks)
    reg [2:0]  rw = 0;            // read latency counter
    reg [1:0]  hi = 0;            // response word index of the current item
    reg [2:0]  hdr = 0;
    reg        wtw = 1'b0;        // WAIT_SET: a read is in flight
    reg [15:0] us_pre = 0;        // DELAY_US prescaler
    reg        op_w = 1'b0, op_dl = 1'b0, op_r = 1'b0;   // decoded operation (timing)
    reg        ws_ok = 1'b0;      // WAIT_SET compare, registered (read data is stable)
    always @(posedge clk) ws_ok <= ((rd_data & wdata) == wdata);

    always @(posedge clk) begin
        c_pop  <= 1'b0;
        wr_stb <= 1'b0;
        rd_stb <= 1'b0;
        q_push <= 1'b0;
        q_pop  <= 1'b0;
        r_push <= 1'b0;
        if (rst) begin
            st <= P_MAGIC;
        end else case (st)
        P_MAGIC: if (c_take) begin
            c_pop <= 1'b1;
            if (c_d == 16'hC3A5) st <= P_N;
        end
        P_N: if (c_take) begin
            c_pop <= 1'b1;
            n <= c_d[6:0]; idx <= 0; m <= 0; fail_idx <= 0; fail_cause <= 0;
            if (c_d == 16'd0 || c_d > 16'd126) begin
                fail_cause <= 8'd3; fail_idx <= 16'd1;
                n <= 0;
            end
            st <= P_SEQ0;
        end
        P_SEQ0: if (c_take) begin c_pop <= 1'b1; seq[15:0]  <= c_d; st <= P_SEQ1; end
        P_SEQ1: if (c_take) begin
            c_pop <= 1'b1; seq[31:16] <= c_d;
            st <= (n == 0) ? P_RSP : P_ADDR; hdr <= 0;
        end
        P_ADDR: if (c_take) begin c_pop <= 1'b1; addr <= c_d; st <= P_OP; end
        P_OP:   if (c_take) begin
            c_pop <= 1'b1; op <= c_d; st <= P_DLO;
            op_w <= (c_d == 16'd0); op_dl <= (c_d == 16'd2); op_r <= (c_d == 16'd1);
        end
        P_DLO:  if (c_take) begin c_pop <= 1'b1; wdata[15:0]  <= c_d; st <= P_DHI; end
        P_DHI:  if (c_take) begin
            c_pop <= 1'b1; wdata[31:16] <= c_d;
            st <= (fail_cause != 0) ? P_WAIT : P_CHK;   // after a failure: skip
            wt <= 0; rw <= 0; wtw <= 1'b0; us_pre <= 0;
        end
        P_CHK:  st <= P_CHK2;                  // addr_ok / wr_ok: two register stages in the core
        P_CHK2: st <= P_EXE;
        P_EXE: begin
            case (op)
                16'd0: begin                                   // WRITE
                    if (!addr_ok) begin fail_cause <= 8'd1; fail_idx <= idx + 1'b1; end
                    else if (!wr_ok) begin fail_cause <= 8'd4; fail_idx <= idx + 1'b1; end
                    else begin wr_stb <= 1'b1; wt <= 24'd6; end
                    st <= P_WAIT;
                end
                16'd1: begin                                   // READ
                    if (!addr_ok) begin fail_cause <= 8'd1; fail_idx <= idx + 1'b1; st <= P_WAIT; end
                    else begin rd_stb <= 1'b1; rw <= 3'd4; st <= P_WAIT; end
                end
                16'd2: begin                                   // DELAY_US
                    wt <= (wdata > 32'd100000) ? 24'd100000 : wdata[23:0];   // us (prescaler below)
                    st <= P_WAIT;
                end
                16'd3: begin                                   // WAIT_SET
                    if (!addr_ok) begin fail_cause <= 8'd1; fail_idx <= idx + 1'b1; st <= P_WAIT; end
                    else begin rd_stb <= 1'b1; rw <= 3'd4; wtw <= 1'b1; wt <= 24'd1000000; st <= P_WAIT; end
                end
                default: begin fail_cause <= 8'd3; fail_idx <= idx + 1'b1; st <= P_WAIT; end
            endcase
        end
        P_WAIT: begin
            // finish the current record, then the next one or the response
            if (rw != 0) begin
                rw <= rw - 1'b1;
                if (rw == 3'd1) begin
                    if (wtw) begin
                        if (ws_ok) begin wtw <= 1'b0; wt <= 0; end
                        else if (wt == 0) begin
                            wtw <= 1'b0; fail_cause <= 8'd2; fail_idx <= idx + 1'b1;
                        end else begin
                            rd_stb <= 1'b1; rw <= 3'd4;             // read again
                        end
                    end else if (op_r) begin
                        q_push <= 1'b1; q_w <= rd_data; m <= m + 1'b1;
                    end
                end
            end
            if (op_dl && fail_cause == 0) begin
                if (wt != 0) begin
                    if (us_pre == CLK_PER_US - 1) begin us_pre <= 0; wt <= wt - 1'b1; end
                    else us_pre <= us_pre + 1'b1;
                end
            end else if (wt != 0 && !(op_w && busy)) wt <= wt - 1'b1;
            if (wtw && wt != 0) wt <= wt - 1'b1;
            if (rw == 0 && !wtw && (wt == 0 || fail_cause != 0) && !(op_w && busy)) begin
                idx <= idx + 1'b1;
                if (idx + 1'b1 == n) begin st <= P_RSP; hdr <= 0; end
                else st <= P_ADDR;
            end
        end
        P_RSP: if (r_n <= 6'd28) begin                         // response header
            r_push <= 1'b1;
            hdr <= hdr + 1'b1;
            case (hdr)
                3'd0: r_w <= {1'b0, 16'hC3A6};
                3'd1: r_w <= {1'b0, 8'd0, m};
                3'd2: r_w <= {1'b0, seq[15:0]};
                3'd3: r_w <= {1'b0, seq[31:16]};
                3'd4: r_w <= {1'b0, fail_idx};
                default: begin
                    r_w <= {(m == 0), 8'd0, fail_cause};
                    if (fail_cause != 0 && !(&n_errors)) n_errors <= n_errors + 1'b1;
                    st <= (m == 0) ? P_MAGIC : P_RDAT; hi <= 0;
                end
            endcase
        end
        P_RDAT: if (r_n <= 6'd28 && q_v && !q_pop) begin       // read data, low half first
            r_push <= 1'b1;
            if (hi == 0) begin
                r_w <= {1'b0, q_d[15:0]}; hi <= 1;
            end else begin
                r_w <= {(q_n == 8'd1), q_d[31:16]}; hi <= 0; q_pop <= 1'b1;
                if (q_n == 8'd1) st <= P_MAGIC;
            end
        end
        default: st <= P_MAGIC;
        endcase
    end
endmodule

`default_nettype wire
