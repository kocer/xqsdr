// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// Command channel (PROTOCOL.md 4.2): records WRITE, READ, DELAY_US,
// WAIT_SET, errors (bad address, refused write, bad operation, WAIT_SET
// time-out), resynchronisation on 0xC3A5, response format.
`timescale 1ns/1ps
module tb_cmd;
    reg clk = 0;
    always #5 clk = ~clk;
    reg rst = 1;
    reg cmd_wr = 0;
    reg [15:0] cmd_word = 0;
    wire cmd_space, rsp_valid, rsp_last, wr_stb, rd_stb;
    wire [15:0] rsp_data, addr, n_err;
    wire [31:0] wdata;
    reg  [31:0] rd_data = 0, rd1 = 0;
    reg  [31:0] regs [0:63];
    integer i;
    initial for (i = 0; i < 64; i = i + 1) regs[i] = 0;
    wire addr_ok = addr < 64;
    wire wr_ok = addr != 16'd5;
    reg busy = 0;
    reg [7:0] bcnt = 0;
    // register file model: read data two clocks after the strobe; register 7
    // sets bit 4 of register 8 some time after a write (WAIT_SET target);
    // writes to register 9 keep "busy" high for 50 clocks (SPI model)
    always @(posedge clk) begin
        if (rd_stb) rd1 <= regs[addr];
        rd_data <= rd1;
        if (wr_stb) regs[addr] <= wdata;
        if (wr_stb && addr == 9) begin busy <= 1; bcnt <= 50; end
        else if (bcnt != 0) bcnt <= bcnt - 1; else busy <= 0;
    end
    reg [31:0] t7 = 0;
    always @(posedge clk) if (wr_stb && addr == 7) t7 <= wdata; else if (t7 > 1) t7 <= t7 - 1;
        else if (t7 == 1) begin regs[8] <= regs[8] | 32'h10; t7 <= 0; end
    xq_cmd #(.CLK_PER_US(10)) dut (.clk(clk), .rst(rst), .cmd_wr(cmd_wr), .cmd_word(cmd_word),
        .cmd_space(cmd_space), .rsp_valid(rsp_valid), .rsp_data(rsp_data), .rsp_last(rsp_last),
        .rsp_take(rsp_valid), .wr_stb(wr_stb), .rd_stb(rd_stb), .addr(addr), .wdata(wdata),
        .rd_data(rd_data), .addr_ok(addr_ok), .wr_ok(wr_ok), .busy(busy), .n_errors(n_err));
    // response collector
    reg [15:0] rsp [0:1999];
    integer rn = 0, nlast = 0;
    always @(posedge clk) if (rsp_valid) begin rsp[rn] <= rsp_data; rn <= rn + 1; if (rsp_last) nlast <= nlast + 1; end
    // command buffer builder
    reg [15:0] buf_w [0:1023];
    integer bn;
    task hdr(input [15:0] n, input [31:0] seq);
        begin buf_w[0] = 16'hC3A5; buf_w[1] = n; buf_w[2] = seq[15:0]; buf_w[3] = seq[31:16]; bn = 4; end
    endtask
    task rec(input [15:0] a, input [15:0] op, input [31:0] d);
        begin buf_w[bn] = a; buf_w[bn+1] = op; buf_w[bn+2] = d[15:0]; buf_w[bn+3] = d[31:16]; bn = bn + 4; end
    endtask
    task send;
        integer k;
        begin
            for (k = 0; k < bn; k = k + 1) begin
                while (!cmd_space) @(posedge clk);
                @(negedge clk); cmd_wr = 1; cmd_word = buf_w[k];
                @(negedge clk); cmd_wr = 0;
            end
        end
    endtask
    integer fails = 0, r0, l0;
    task check(input cond, input [8*64-1:0] what);
        begin if (cond !== 1'b1) fails = fails + 1; $display("%s  %0s", (cond === 1'b1) ? "ok  " : "FAIL", what); end
    endtask
    task wait_rsp; begin l0 = nlast; while (nlast == l0) @(posedge clk); @(posedge clk); end endtask
    function [31:0] w32(input integer k); w32 = {rsp[k+1], rsp[k]}; endfunction
    integer t0;
    initial begin
        repeat (5) @(posedge clk); rst = 0;
        // 1: write, read back, scratch values
        r0 = rn;
        hdr(4, 32'h12345678);
        rec(3, 0, 32'hDEADBEEF); rec(4, 0, 32'h01020304); rec(3, 1, 0); rec(4, 1, 0);
        send; wait_rsp;
        check(rsp[r0] == 16'hC3A6 && rsp[r0+1] == 2 && w32(r0+2) == 32'h12345678, "response header: magic, m = 2, sequence");
        check(w32(r0+4) == 0, "status 0");
        check(w32(r0+6) == 32'hDEADBEEF && w32(r0+8) == 32'h01020304, "read data in record order");
        check(rn - r0 == 10, "response length 6 + 2m words");
        // 2: bad address at record 2: stop, cause 1
        r0 = rn;
        hdr(3, 2); rec(10, 0, 32'h55); rec(16'h0100, 0, 1); rec(11, 0, 32'h66);
        send; wait_rsp;
        check(w32(r0+4) == 32'h0001_0002 && regs[10] == 32'h55 && regs[11] == 0, "bad address: status 0x00010002, later records skipped");
        // 3: refused write (cause 4), bad operation (cause 3)
        r0 = rn; hdr(1, 3); rec(5, 0, 1); send; wait_rsp;
        check(w32(r0+4) == 32'h0004_0001, "refused write: cause 4");
        r0 = rn; hdr(2, 4); rec(1, 1, 0); rec(1, 7, 0); send; wait_rsp;
        check(w32(r0+4) == 32'h0003_0002 && rsp[r0+1] == 1, "bad operation: cause 3, earlier read returned");
        // 4: DELAY_US 20 us (CLK_PER_US 10 in this test: 200 clocks)
        r0 = rn; hdr(1, 5); rec(0, 2, 20); t0 = $time; send; wait_rsp;
        check(($time - t0) >= 2000, "DELAY_US: at least 20 us");
        // 5: WAIT_SET: success after 300 clocks, time-out when never set
        r0 = rn; hdr(3, 6); rec(7, 0, 300); rec(8, 3, 32'h10); rec(8, 1, 0); send; wait_rsp;
        check(w32(r0+4) == 0 && w32(r0+6) == 32'h10, "WAIT_SET: done when the bit is set");
        r0 = rn; hdr(2, 7); rec(8, 3, 32'h20); rec(3, 1, 0); t0 = $time; send; wait_rsp;
        check(w32(r0+4) == 32'h0002_0001 && rsp[r0+1] == 0, "WAIT_SET time-out: cause 2");
        check(($time - t0) >= 9_000_000, "WAIT_SET time-out after about 10 ms");
        // 6: a write waits for the SPI shift (busy)
        r0 = rn; hdr(2, 8); rec(9, 0, 1); rec(3, 1, 0); send;
        wait (busy); t0 = $time; wait_rsp;
        check(($time - t0) >= 400, "write record completes after busy");
        // 7: garbage before a buffer: skipped
        r0 = rn; buf_w[0] = 16'h1234; buf_w[1] = 16'hFFFF; bn = 2; send;
        hdr(1, 9); rec(4, 1, 0); send; wait_rsp;
        check(rsp[r0] == 16'hC3A6 && w32(r0+2) == 9 && w32(r0+6) == 32'h01020304, "resynchronisation on 0xC3A5");
        // 8: 126 reads (maximum)
        r0 = rn; hdr(126, 10); for (i = 0; i < 126; i = i + 1) rec(3, 1, 0); send; wait_rsp;
        check(rsp[r0+1] == 126 && rn - r0 == 6 + 252 && w32(r0 + 6 + 250) == 32'hDEADBEEF, "126 reads in one buffer");
        check(n_err == 4, "error counter");
        $display("%s cmd (%0d failures)", fails ? "FAIL" : "PASS", fails);
        $finish;
    end
endmodule
