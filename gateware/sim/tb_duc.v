// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// DUC: complex input tone from a stream model, dump both DAC words.
// +rlog +kb=<input tone, bins of 160e6/65536> +amp +k0=<NCO bins> +mode
// +gi +gq +ph +dci +dcq +idly +qdly +n +out
`timescale 1ns/1ps
module tb_duc;
    reg clk = 0;
    always #3.125 clk = ~clk;
    reg rst = 1;
    integer idly, qdly, rl, kb, amp, k0, md, gi, gq, ph, dci, dcq, n, i, fd, k, uf, cst;
    reg [1023:0] fname;
    reg [2:0] rlog;
    reg gate = 0;
    reg signed [15:0] si = 0, sq = 0;
    wire take;
    wire uflow;
    wire [13:0] d1, d2;
    reg [1:0] mode;
    reg signed [17:0] gain_i, gain_q;
    reg signed [15:0] phase;
    reg signed [13:0] dc_i, dc_q;
    reg [31:0] freq;
    reg src_const = 0;
    xq_duc dut (.clk(clk), .rst(rst), .rlog(rlog), .freq(freq), .dither(1'b0), .out_mode(mode),
        .gate(gate), .src_const(src_const), .const_i(16'sd16000), .const_q(16'sd0),
        .gain_i(gain_i), .gain_q(gain_q), .phase(phase),
        .taps({72'd0, 18'h10000, 54'd0}), .i_dly(idly[2:0]), .q_dly(qdly[2:0]),
        .dc_i(dc_i), .dc_q(dc_q), .lim(13'd8191), .mute(1'b0),
        .s_valid(1'b1), .s_d({4'b0000, si, sq}), .s_take(take),
        .ts_valid(1'b0), .ts_data(64'd0), .ts_take(), .t_now(64'd0), .start_lat(16'd0),
        .underflow(uflow), .late(), .running(), .dac1(d1), .dac2(d2));
    // stream model: next tone sample on each take
    real w;
    integer sidx = 0;
    always @(posedge clk) if (take) begin
        sidx = sidx + 1;
        si <= $rtoi(amp * $cos(w * sidx));
        sq <= $rtoi(amp * $sin(w * sidx));
    end
    integer takes = 0;
    always @(posedge clk) if (take) takes = takes + 1;
    always @(posedge clk) if (uflow) uf = uf + 1;
    initial begin
        if (!$value$plusargs("rlog=%d", rl)) rl = 3;
        if (!$value$plusargs("kb=%d", kb)) kb = 410;
        if (!$value$plusargs("amp=%d", amp)) amp = 23000;
        if (!$value$plusargs("k0=%d", k0)) k0 = 5735;
        if (!$value$plusargs("mode=%d", md)) md = 1;
        if (!$value$plusargs("gi=%d", gi)) gi = 32768;
        if (!$value$plusargs("gq=%d", gq)) gq = 32768;
        if (!$value$plusargs("ph=%d", ph)) ph = 0;
        if (!$value$plusargs("dci=%d", dci)) dci = 0;
        if (!$value$plusargs("dcq=%d", dcq)) dcq = 0;
        if (!$value$plusargs("const=%d", cst)) cst = 0;
        if (!$value$plusargs("idly=%d", idly)) idly = 0;
        if (!$value$plusargs("qdly=%d", qdly)) qdly = 0;
        if (!$value$plusargs("n=%d", n)) n = 65536;
        if (!$value$plusargs("out=%s", fname)) fname = "duc.txt";
        rlog = rl; mode = md[0] ? 2'd2 : 2'd1; gain_i = gi; gain_q = gq; phase = ph; dc_i = dci; dc_q = dcq;
        src_const = cst[0];
        uf = 0;
        freq = k0 * 65536;
        // input sample period = 2**(rl+1) output samples
        w = 6.283185307179586 * kb * (1 << (rl + 1)) / 65536.0;
        fd = $fopen(fname, "w");
        repeat (10) @(posedge clk);
        rst = 0;
        // gate closed: outputs must stay mid-scale (samples are taken and dropped)
        repeat (2000) @(posedge clk);
        if (d1 != 14'h2000 || d2 != 14'h2000) begin
            $display("FAIL gate closed: d1 %h d2 %h", d1, d2);
            $finish;
        end
        gate = 1;
        repeat (20000) @(posedge clk);
        for (i = 0; i < n; i = i + 1) begin
            @(posedge clk);
            $fwrite(fd, "%0d %0d\n", d1, d2);
        end
        $fclose(fd);
        // gate closes: mid-scale within 2 clocks
        gate = 0;
        repeat (2) @(posedge clk);
        #1;
        if (d1 != 14'h2000 || d2 != 14'h2000) $display("FAIL gate off: d1 %h d2 %h", d1, d2);
        else $display("gate off OK, takes %0d (expected about %0d), underflows %0d",
                      takes, (22000 + n) / (1 << (rl + 1)), uf);
        $finish;
    end
endmodule
