// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// NCO: dump N samples of cos/sin for a frequency word; check_nco.py
// computes the spur level. +freq=<hex> +dither=<0|1> +n=<samples> +out=<file>
`timescale 1ns/1ps
module tb_nco;
    reg clk = 0;
    always #3.125 clk = ~clk;
    reg rst = 1;
    reg [31:0] freq = 0;
    reg dither = 0;
    wire signed [17:0] c, s;
    xq_nco dut (.clk(clk), .rst(rst), .ce(1'b1), .freq(freq), .dither(dither), .cos_o(c), .sin_o(s));
    integer n, i, fd, d;
    reg [1023:0] fname;
    initial begin
        if (!$value$plusargs("freq=%h", freq)) freq = 32'h12344000;
        if (!$value$plusargs("dither=%d", d)) d = 0;
        dither = d[0];
        if (!$value$plusargs("n=%d", n)) n = 262144;
        if (!$value$plusargs("out=%s", fname)) fname = "nco.txt";
        fd = $fopen(fname, "w");
        repeat (4) @(posedge clk);
        rst = 0;
        repeat (8) @(posedge clk);
        for (i = 0; i < n; i = i + 1) begin
            @(posedge clk);
            $fwrite(fd, "%0d %0d\n", c, s);
        end
        $fclose(fd);
        $finish;
    end
endmodule
