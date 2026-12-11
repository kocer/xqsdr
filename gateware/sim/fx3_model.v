// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Behavioural model of the FX3 synchronous slave FIFO (AN65974) with the
// thread plan of xq_gpif.v, for simulation only.
//  - Samples all controls at the PCLK rising edge.
//  - Read latency 2 cycles (data driven tCO after the second edge).
//  - DQ driven while SLOE# (sampled) is low; checks bus contention with
//    the FPGA output enable.
//  - Flags = thread DMA ready, internal latency FLAT cycles, then tCO.
//  - Thread 0 (RX up): BUF0 words per buffer, NB0 buffers, the host drains
//    a committed buffer after a random delay. Words are logged to rx_log.
//  - Thread 1 (TX down): buffers of BUF1 words with an incrementing
//    pattern, made available after random delays.
//  - Thread 2 (commands): short buffers queued by the testbench.
//  - Thread 3 (responses): words collected until PKTEND# commits them.
// Errors (write without a buffer, read without data, contention, wrong
// thread) increment `errors` and print a message.
`timescale 1ns/1ps
module fx3_model #(
    parameter BUF0 = 256,
    parameter BUF1 = 256,
    parameter NB0  = 2,
    parameter FLAT = 3,
    parameter real TCO = 7.0
) (
    input  wire        pclk,
    input  wire        slcs_n,
    input  wire        slwr_n,
    input  wire        slrd_n,
    input  wire        sloe_n,
    input  wire        pktend_n,
    input  wire [1:0]  a,
    inout  wire [15:0] dq,
    input  wire        fpga_oe,       // FPGA DQ output enable (for contention check)
    output wire [3:0]  flag
);
    integer errors = 0;
    real tco_r = TCO;     // run-time clock-to-output delay
    integer t1_pat = 0;   // 1: thread-1 data = word index in the buffer (training pattern)
    // thread 0
    integer t0_fill = 0, t0_bufs_free = NB0, t0_words = 0;
    reg [15:0] rx_log [0:1048575];
    // thread 1
    integer t1_avail = 0, t1_next = 0, t1_words = 0, t1_total = 0, t1_bufs = 0;
    integer t1_limit = 1000000;       // number of buffers the host sends
    // thread 2
    reg [15:0] cq [0:4095];
    integer cq_wr = 0, cq_rd = 0, c_pkt_left = 0;
    integer cpk_len [0:1023];
    integer cpk_wr = 0, cpk_rd = 0;
    // thread 3
    reg [15:0] rsp [0:4095];
    integer rsp_n = 0, rsp_pkts = 0, t3_cur = 0;
    integer seed = 11;

    // thread 1 data from t1_mem (TX packets) when t1_src = 1
    integer t1_src = 0;
    reg [15:0] t1_mem [0:65535];
    // a command buffer of len words already written at cq[cq_wr ...]
    task queue_pkt(input integer len);
        begin
            cq_wr = cq_wr + len;
            cpk_len[cpk_wr % 1024] = len; cpk_wr = cpk_wr + 1;
        end
    endtask
    task queue_cmd(input [15:0] w0, input [15:0] w1, input [15:0] w2);
        begin
            cq[cq_wr % 4096] = w0; cq[(cq_wr + 1) % 4096] = w1; cq[(cq_wr + 2) % 4096] = w2;
            cq_wr = cq_wr + 3;
            cpk_len[cpk_wr % 1024] = 3; cpk_wr = cpk_wr + 1;
        end
    endtask

    // ready state (before latency)
    wire r0 = (t0_bufs_free > 0);
    wire r1 = (t1_avail > 0);
    wire r2 = (c_pkt_left > 0) || (cpk_rd < cpk_wr);
    wire r3 = 1'b1;
    reg [3:0] fl_pipe [0:7];
    integer k;
    initial for (k = 0; k < 8; k = k + 1) fl_pipe[k] = 4'b0;
    reg [3:0] flag_q = 4'b0;
    assign flag = flag_q;

    // read pipeline
    reg [15:0] rd_d1, rd_d2;
    reg rd_v1 = 0, rd_v2 = 0;
    reg oe_s = 1'b0;
    reg [15:0] dq_drv = 16'h0;
    assign dq = oe_s ? dq_drv : 16'hzzzz;

    always @(posedge pclk) begin : model
        reg [15:0] w;
        // flags
        fl_pipe[0] <= {r3, r2, r1, r0};
        for (k = 1; k < 8; k = k + 1) fl_pipe[k] <= fl_pipe[k-1];
        flag_q <= #(tco_r) fl_pipe[FLAT-1];
        // output enable and read data
        oe_s <= #(tco_r) (!slcs_n && !sloe_n);
        rd_v2 <= rd_v1; rd_d2 <= rd_d1;
        rd_v1 <= 1'b0;
        if (rd_v1) dq_drv <= #(tco_r) rd_d1;
        if (!slcs_n && !slwr_n) begin
            if (!(a == 2'd0 || a == 2'd3)) begin
                errors = errors + 1; $display("FX3 ERROR %0t: write to read thread %0d", $time, a);
            end else if (a == 2'd0) begin
                if (t0_bufs_free == 0) begin
                    errors = errors + 1; $display("FX3 ERROR %0t: thread 0 write without buffer", $time);
                end else begin
                    rx_log[t0_words] = dq;
                    t0_words = t0_words + 1;
                    t0_fill = t0_fill + 1;
                    if (t0_fill == BUF0) begin
                        t0_fill = 0;
                        t0_bufs_free = t0_bufs_free - 1;
                        fork begin : drain
                            #(200 + ($unsigned($random(seed)) % 3000));
                            t0_bufs_free = t0_bufs_free + 1;
                        end join_none
                    end
                end
            end else begin
                rsp[rsp_n % 4096] = dq; rsp_n = rsp_n + 1; t3_cur = t3_cur + 1;
            end
        end
        if (!slcs_n && !pktend_n) begin
            if (a == 2'd3) begin rsp_pkts = rsp_pkts + 1; t3_cur = 0; end
            else if (a == 2'd0) begin
                errors = errors + 1; $display("FX3 ERROR %0t: PKTEND on thread 0", $time);
            end
        end
        if (!slcs_n && !slrd_n) begin
            if (sloe_n) begin
                errors = errors + 1; $display("FX3 ERROR %0t: SLRD# without SLOE#", $time);
            end
            if (a == 2'd1) begin
                if (t1_avail == 0) begin
                    errors = errors + 1; $display("FX3 ERROR %0t: thread 1 read without data", $time);
                    rd_d1 <= 16'hdead;
                end else begin
                    rd_d1 <= t1_pat ? (t1_next % BUF1) : t1_src ? t1_mem[t1_next % 65536] : t1_next[15:0];
                    t1_next = t1_next + 1;
                    t1_avail = t1_avail - 1;
                    t1_words = t1_words + 1;
                end
                rd_v1 <= 1'b1;
            end else if (a == 2'd2) begin
                if (c_pkt_left == 0 && cpk_rd < cpk_wr) begin
                    c_pkt_left = cpk_len[cpk_rd % 1024]; cpk_rd = cpk_rd + 1;
                end
                if (c_pkt_left == 0) begin
                    errors = errors + 1; $display("FX3 ERROR %0t: thread 2 read without data", $time);
                    rd_d1 <= 16'hdead;
                end else begin
                    rd_d1 <= cq[cq_rd % 4096]; cq_rd = cq_rd + 1;
                    c_pkt_left = c_pkt_left - 1;
                end
                rd_v1 <= 1'b1;
            end else begin
                errors = errors + 1; $display("FX3 ERROR %0t: read from write thread %0d", $time, a);
            end
        end
        if (oe_s && fpga_oe) begin
            errors = errors + 1; $display("FX3 ERROR %0t: DQ contention", $time);
        end
    end
    // data driven tCO after the second edge: rd_v1 set at edge e, the
    // assignment above happens at edge e+1 -> valid after e+1+TCO, so the
    // FPGA sees it as a 2-cycle latency from the SLRD# edge.

    // host: TX buffers arrive after random delays
    initial begin
        #500;
        forever begin
            #(100 + ($unsigned($random(seed)) % 2000));
            if (t1_avail == 0 && t1_bufs < t1_limit) begin
                t1_avail = BUF1; t1_bufs = t1_bufs + 1;
            end
        end
    end
endmodule
