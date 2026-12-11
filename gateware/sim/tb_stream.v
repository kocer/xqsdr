// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// RX packets (PROTOCOL.md 5): xq_raw_pack + xq_rx_packet, ADC clock 80 MHz,
// reader on 100 MHz with stalls (packet drops). Dumps the words for
// check_stream.py. +fmt=<0 CS16, 1 RAW16, 2 RAW14P> +n=<words read> +out
`timescale 1ns/1ps
module tb_stream;
    reg clk = 0, rclk = 0;
    always #6.25 clk = ~clk;
    always #5 rclk = ~rclk;
    reg rst = 1;
    integer fmt, n, fd, got = 0;
    reg [1023:0] fname;
    reg [63:0] cyc = 0;
    always @(posedge clk) cyc <= cyc + 1;
    // sources: ADC ramp, CS16 samples every 8 clocks (I = k, Q = ~k)
    reg [13:0] s = 0;
    always @(posedge clk) s <= s + 14'd3;
    wire pw_v;
    wire [15:0] pw;
    reg [1:0] f = 0;
    xq_raw_pack u_pk (.clk(clk), .rst(rst), .pack(f == 2'd2), .s(s), .w_v(pw_v), .w(pw));
    reg [15:0] k = 0;
    reg [2:0] ph = 0;
    reg cs_v = 0;
    reg [15:0] cs_w = 0;
    always @(posedge clk) if (rst) begin ph <= 0; k <= 0; cs_v <= 0; end else begin
        ph <= ph + 1'b1;
        cs_v <= (ph == 0) || (ph == 1);
        cs_w <= (ph == 0) ? k : ~k;
        if (ph == 1) k <= k + 1'b1;
    end
    wire w_v = (f == 2'd0) ? cs_v : pw_v;
    wire [15:0] w = (f == 2'd0) ? cs_w : pw;
    reg pps = 0;
    always @(posedge clk) pps <= (cyc % 50000) == 777;
    wire [15:0] drops;
    wire o_v;
    wire [15:0] o_d;
    reg stall = 0;
    wire take = o_v && !stall;
    xq_rx_packet #(.AW(13)) dut (.clk(clk), .rst(rst), .arst(rst), .fmt(f), .w_v(w_v), .w(w),
        .ts(cyc), .ts_delay(16'd0), .ev_pps(pps), .ev_ovr(1'b0), .ev_late(1'b0), .drops(drops),
        .rclk(rclk), .rrst(rst), .o_valid(o_v), .o_data(o_d), .o_take(take));
    // reader: random short stalls; one long stall (drops) after 3 packets
    integer seed = 5, rw = 0;
    always @(posedge rclk) begin
        stall <= (rw > 3 * 8192 && rw < 3 * 8192 + 100) ? 1'b1 : ($random(seed) % 4 == 0);
        if (take) begin $fwrite(fd, "%0d\n", o_d); got = got + 1; end
    end
    reg long_done = 0;
    initial begin
        if (!$value$plusargs("fmt=%d", fmt)) fmt = 1;
        if (!$value$plusargs("n=%d", n)) n = 8 * 8192;
        if (!$value$plusargs("out=%s", fname)) fname = "stream.txt";
        f = fmt;
        fd = $fopen(fname, "w");
        repeat (10) @(posedge clk); rst = 0;
        // long stall: 400 us without reads (RAW: about 2 packets dropped)
        wait (got >= 3 * 8192);
        force stall = 1;
        #400000;
        release stall;
        wait (got >= n);
        $fclose(fd);
        $display("words %0d, drops %0d", got, drops);
        $finish;
    end
endmodule
