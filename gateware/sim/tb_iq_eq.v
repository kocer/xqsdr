// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// I/Q equaliser: random input and random coefficients, dump for the
// bit-exact model (check_iq_eq.py). +out=<file> +seed=<n>
`timescale 1ns/1ps
module tb_iq_eq;
    reg clk = 0;
    always #3.125 clk = ~clk;
    reg signed [17:0] re = 0, im = 0;
    reg [15:0] gi, gq;
    reg signed [15:0] ph, t0, t1, t3, t4;
    reg [2:0] idl, qdl;
    wire signed [36:0] oi, oq;
    xq_iq_eq dut (.clk(clk), .re(re), .im(im), .gain_i(gi), .gain_q(gq), .phase(ph),
        .tap1(t1), .tap3(t3), .i_dly(idl), .q_dly(qdl),
        .out_i(oi), .out_q(oq));
    integer i, fd, seed;
    reg [1023:0] fname;
    initial begin
        if (!$value$plusargs("out=%s", fname)) fname = "eq.txt";
        if (!$value$plusargs("seed=%d", seed)) seed = 1;
        gi = $random(seed); gq = $random(seed); ph = $random(seed);
        t0 = 0; t1 = $random(seed); t3 = $random(seed); t4 = 0;
        idl = $random(seed); qdl = $random(seed);
        fd = $fopen(fname, "w");
        $fwrite(fd, "%0d %0d %0d %0d %0d %0d %0d %0d %0d\n", gi, gq, ph, t0, t1, t3, t4, idl, qdl);
        for (i = 0; i < 3000; i = i + 1) begin
            @(posedge clk); #0.5;
            re = (i % 7 == 0) ? 18'sh1ffff : (i % 11 == 0) ? -18'sh20000 : $random(seed);
            im = (i % 5 == 0) ? -18'sh20000 : $random(seed);
            $fwrite(fd, "%0d %0d %0d %0d\n", re, im, oi, oq);
        end
        $fclose(fd);
        $finish;
    end
endmodule
