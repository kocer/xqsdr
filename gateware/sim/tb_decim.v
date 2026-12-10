// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// CIC decimator + compensating FIR: random input, dump input and both
// outputs for the bit-exact model in check_decim.py.
// +rlog=<2..7> +gain=<0..3> +n=<input samples> +out=<prefix>
`timescale 1ns/1ps
module tb_decim;
    reg clk = 0;
    always #6.25 clk = ~clk;
    reg rst = 1;
    integer rl, gn, n, i, fi, fc, ff, seed;
    reg [1023:0] pfx;
    reg [2:0] rlog = 2;
    reg [1:0] gain = 0;
    reg signed [17:0] xi = 0, xq = 0;
    wire cv, fv, sat;
    wire signed [16:0] ci, cq;
    wire signed [15:0] yi, yq;
    xq_cic_dec #(.K(5), .WIN(18), .WOUT(17), .RLMAX(7)) u_cic (
        .clk(clk), .rst(rst), .rlog(rlog), .in_v(!rst), .in_i(xi), .in_q(xq),
        .out_v(cv), .out_i(ci), .out_q(cq));
    xq_fir_dec2 #(.IW(17), .OW(16)) u_fir (
        .clk(clk), .rst(rst), .gain(gain), .in_v(cv), .in_i(ci), .in_q(cq),
        .out_v(fv), .out_i(yi), .out_q(yq), .sat(sat));
    real ph;
    initial begin
        if (!$value$plusargs("rlog=%d", rl)) rl = 2;
        if (!$value$plusargs("gain=%d", gn)) gn = 0;
        if (!$value$plusargs("n=%d", n)) n = 20000;
        if (!$value$plusargs("out=%s", pfx)) pfx = "decim";
        rlog = rl; gain = gn; seed = 7;
        fi = $fopen({pfx, "_in.txt"}, "w");
        fc = $fopen({pfx, "_cic.txt"}, "w");
        ff = $fopen({pfx, "_fir.txt"}, "w");
        repeat (5) @(posedge clk);
        #1 rst = 0;
        for (i = 0; i < n; i = i + 1) begin
            // tone near DC (large) + full-band noise (small) + a step
            ph = 6.2831853 * i * 0.0123 / (1 << rl);
            xi = $rtoi(90000.0 * $cos(ph)) + ($random(seed) % 4096) + ((i > n/2) ? 20000 : 0);
            xq = $rtoi(90000.0 * $sin(ph)) + ($random(seed) % 4096);
            $fwrite(fi, "%0d %0d\n", xi, xq);
            @(posedge clk); #1;
        end
        repeat (400) @(posedge clk);
        $fclose(fi); $fclose(fc); $fclose(ff);
        $finish;
    end
    always @(posedge clk) begin
        if (cv) $fwrite(fc, "%0d %0d\n", ci, cq);
        if (fv) $fwrite(ff, "%0d %0d %0d\n", yi, yq, sat);
    end
endmodule
