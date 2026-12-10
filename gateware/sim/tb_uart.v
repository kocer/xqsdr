// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// UART loop-back (txd -> rxd) at 115200 baud: bytes, order, RS-485 DE
// window (active from the start bit to the end of the last stop bit).
`timescale 1ns/1ps
module tb_uart;
    reg clk = 0;
    always #5 clk = ~clk;
    reg rst = 1, push = 0, pop = 0;
    reg [7:0] b = 0;
    wire full, rv, ovf, txd, de;
    wire [7:0] rb;
    xq_uart u (.clk(clk), .rst(rst), .div(16'd868), .tx_push(push), .tx_byte(b), .tx_full(full),
        .rx_pop(pop), .rx_byte(rb), .rx_valid(rv), .rx_ovf(ovf), .txd(txd), .de(de), .rxd(txd));
    reg [7:0] msg [0:4];
    integer i, fails = 0, de_bad = 0;
    // DE must be high whenever txd is low (start or data bits)
    always @(posedge clk) if (!txd && !de) de_bad = de_bad + 1;
    initial begin
        msg[0] = 8'h55; msg[1] = 8'h00; msg[2] = 8'hFF; msg[3] = 8'hA3; msg[4] = 8'h0F;
        repeat (5) @(posedge clk); #1 rst = 0;
        for (i = 0; i < 5; i = i + 1) begin
            @(posedge clk) #1 begin push = 1; b = msg[i]; end
        end
        @(posedge clk) #1 push = 0;
        #(5 * 10 * 8680 + 20000);
        for (i = 0; i < 5; i = i + 1) begin
            if (!rv || rb !== msg[i]) begin fails = fails + 1; $display("FAIL byte %0d: %h valid %b", i, rb, rv); end
            @(posedge clk) #1 pop = 1; @(posedge clk) #1 pop = 0;
        end
        if (de) begin fails = fails + 1; $display("FAIL DE still high after the last stop bit"); end
        if (de_bad) begin fails = fails + 1; $display("FAIL DE low while transmitting"); end
        if (ovf || rv) begin fails = fails + 1; $display("FAIL overrun or extra byte"); end
        $display("%s uart (%0d failures)", fails ? "FAIL" : "PASS", fails);
        $finish;
    end
endmodule
