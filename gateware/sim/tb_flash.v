// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// Flash access block against the W25Q128 model: JEDEC ID, protection
// (refused opcodes, golden region, transmit lock), erase, page program,
// read back.
`timescale 1ns/1ps
module tb_flash;
    reg clk = 0;
    always #5 clk = ~clk;
    reg rst = 1;
    reg start = 0, has_addr = 0, tx_lock = 0, gunl = 0;
    reg [7:0] op = 0;
    reg [23:0] addr = 0;
    reg [8:0] wlen = 0, rlen = 0;
    reg wf_push = 0, rf_pop = 0;
    reg [31:0] wf_data = 0;
    wire [31:0] rf_data;
    wire rf_valid, busy, refused, sck, sck_oe, mosi, mosi_oe, cs_n;
    wire [6:0] wfc, rfc;
    wire mclk, fmosi, miso;
    xq_flash dut (.clk(clk), .rst(rst), .div(8'd3), .start(start), .opcode(op), .has_addr(has_addr),
        .addr(addr), .wlen(wlen), .rlen(rlen), .tx_lock(tx_lock), .golden_unlock(gunl),
        .wf_push(wf_push), .wf_data(wf_data), .wf_count(wfc), .rf_pop(rf_pop), .rf_data(rf_data),
        .rf_valid(rf_valid), .rf_count(rfc), .busy(busy), .refused(refused),
        .sck(sck), .sck_oe(sck_oe), .mosi(mosi), .mosi_oe(mosi_oe), .cs_n(cs_n), .miso(miso));
    xq_usrmclk u_mclk (.clk_i(sck), .tristate(!sck_oe), .mclk(mclk));
    assign fmosi = mosi_oe ? mosi : 1'bz;
    w25q_model #(.SIZE(1 << 21)) flash (.clk(mclk), .cs_n(cs_n), .di(fmosi), .dout(miso));

    integer fails = 0, i;
    reg [31:0] w;
    task check(input cond, input [8*64-1:0] what);
        begin
            if (!cond) begin fails = fails + 1; $display("FAIL  %0s (refused %b erases %0d programs %0d errors %0d)", what, refused, flash.erases, flash.programs, flash.errors); end
            else $display("ok    %0s", what);
        end
    endtask
    task xfer(input [7:0] o, input ha, input [23:0] ad, input [8:0] wl, input [8:0] rl);
        begin
            @(posedge clk); #1; op = o; has_addr = ha; addr = ad; wlen = wl; rlen = rl; start = 1;
            @(posedge clk); #1; start = 0;
            @(posedge clk);
            while (busy) @(posedge clk);
        end
    endtask
    task pop(output [31:0] v);
        begin v = rf_data; @(posedge clk) #1 rf_pop = 1; @(posedge clk) #1 rf_pop = 0; end
    endtask
    task wait_ready;
        begin
            w = 1;
            while (w[0]) begin xfer(8'h05, 0, 0, 0, 1); pop(w); end
        end
    endtask
    initial begin
        repeat (5) @(posedge clk); rst = 0;
        // JEDEC ID
        xfer(8'h9F, 0, 0, 0, 3); pop(w);
        check(w == 32'h00EF4018, "JEDEC ID EF 40 18");
        // refused opcodes
        xfer(8'hC7, 0, 0, 0, 0);
        check(refused && flash.erases == 0, "chip erase C7: refused");
        xfer(8'h01, 0, 0, 1, 0);
        check(refused, "status register write 01: refused");
        // golden region without unlock
        xfer(8'h06, 0, 0, 0, 0);
        xfer(8'h20, 1, 24'h000000, 0, 0);
        check(refused && flash.erases == 0, "erase in the golden region without unlock: refused");
        // transmit lock
        tx_lock = 1;
        xfer(8'h06, 0, 0, 0, 0);
        check(refused, "WREN while transmit enabled: refused");
        xfer(8'h20, 1, 24'h100000, 0, 0);
        check(refused && flash.erases == 0, "erase while transmit enabled: refused");
        xfer(8'h03, 1, 24'h100000, 0, 4); pop(w);
        check(!refused, "read while transmit enabled: allowed");
        tx_lock = 0;
        // erase 4 KB at 0x100000 (primary image)
        xfer(8'h06, 0, 0, 0, 0);
        xfer(8'h20, 1, 24'h100000, 0, 0);
        check(!refused, "erase 4 KB at 0x100000: accepted");
        wait_ready;
        // page program 256 bytes
        for (i = 0; i < 64; i = i + 1) begin
            @(posedge clk) #1 begin wf_push = 1; wf_data = {i[7:0], 8'hA5, ~i[7:0], 8'h3C}; end
        end
        @(posedge clk) #1 wf_push = 0;
        xfer(8'h06, 0, 0, 0, 0);
        xfer(8'h02, 1, 24'h100000, 256, 0);
        wait_ready;
        check(flash.programs == 1 && flash.errors == 0, "page program 256 bytes");
        // read back
        xfer(8'h03, 1, 24'h100000, 0, 256);
        check(rfc == 64, "read back 256 bytes: 64 words");
        for (i = 0; i < 64; i = i + 1) begin
            pop(w);
            if (w !== {i[7:0], 8'hA5, ~i[7:0], 8'h3C}) begin
                if (fails < 3) $display("      word %0d = %h", i, w);
                fails = fails + 1;
            end
        end
        check(flash.mem[24'h100005] == 8'hA5 && flash.mem[24'h1000FF] == 8'h3C, "flash content matches (verify)");
        // golden region with unlock
        gunl = 1;
        xfer(8'h06, 0, 0, 0, 0);
        xfer(8'hD8, 1, 24'h000000, 0, 0);
        check(!refused, "64 KB erase in the golden region with unlock: accepted");
        wait_ready;
        check(flash.erases == 2 && flash.errors == 0, "flash model: no protocol errors");
        $display("%s flash (%0d failures)", fails ? "FAIL" : "PASS", fails);
        $finish;
    end
    initial begin #20000000; $display("FAIL flash timeout"); $finish; end
endmodule
