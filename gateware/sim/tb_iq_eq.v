// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// I/Q equaliser (TIMING.md G10): random input, gains and 8 Q taps, dump for
// the bit-exact model (check_iq_eq.py). +out=<file> +seed=<n>
`timescale 1ns/1ps
module tb_iq_eq;
    reg clk = 0;
    always #3.125 clk = ~clk;
    reg signed [17:0] re = 0, im = 0;
    reg signed [17:0] gi, gq;
    reg signed [15:0] ph;
    reg [143:0] taps;
    reg [2:0] idl, qdl;
    wire signed [36:0] oi, oq;
    xq_iq_eq dut (.clk(clk), .re(re), .im(im), .gain_i(gi), .gain_q(gq), .phase(ph),
        .taps(taps), .i_dly(idl), .q_dly(qdl), .out_i(oi), .out_q(oq));
    integer i, k, fd, seed;
    reg [1023:0] fname;
    initial begin
        if (!$value$plusargs("out=%s", fname)) fname = "eq.txt";
        if (!$value$plusargs("seed=%d", seed)) seed = 1;
        gi = $random(seed); gq = $random(seed); ph = $random(seed);
        for (k = 0; k < 8; k = k + 1) taps[18*k +: 18] = $random(seed);
        idl = $random(seed); qdl = $random(seed);
        fd = $fopen(fname, "w");
        $fwrite(fd, "%0d %0d %0d %0d %0d", gi, gq, ph, idl, qdl);
        for (k = 0; k < 8; k = k + 1) $fwrite(fd, " %0d", $signed(taps[18*k +: 18]));
        $fwrite(fd, "\n");
        for (i = 0; i < 3000; i = i + 1) begin
            @(posedge clk); #0.5;
            re = (i % 7 == 0) ? 18'sh1ffff : (i % 11 == 0) ? -18'sh20000 : $random(seed);
            im = (i % 5 == 0) ? -18'sh20000 : (i % 13 == 0) ? 18'sh1ffff : $random(seed);
            $fwrite(fd, "%0d %0d %0d %0d\n", re, im, oi, oq);
        end
        $fclose(fd);
        $finish;
    end
endmodule
