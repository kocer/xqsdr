// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// AD9251 interleaved DDR capture: delay training sweep with a test
// pattern, then channel separation, swap and offset-binary checks.
// ADC model: channel A word around each DCO rising edge, channel B around
// each falling edge; the data changes TC ns after the DCO edge and is
// unknown (a random word) for +-TU ns around the change (skew, jitter, the clock
// tree of the FPGA in the real board), so a delay window must be found.
`timescale 1ns/1ps
module tb_adc;
    real TC = 1.5, TU = 2.0;
    reg dco = 0;
    always #6.25 dco = ~dco;
    reg [14:0] wa = 0, wb = 0;     // {or, data} of the next words
    reg [14:0] pin = 0;
    reg dmode = 0;                 // 0: test pattern, 1: ramps
    integer k = 0;
    // A word (sampled around the rising edges) changes TC after each falling
    // edge, B after each rising edge; a random word for +-TU around each change.
    // Scheduled from the edge before (positive delays only).
    always @(posedge dco) begin
        pin <= #(6.25 + TC - TU) $random;   // unknown word
        pin <= #(6.25 + TC + TU) wa;
    end
    always @(negedge dco) begin
        pin <= #(6.25 + TC - TU) $random;   // unknown word
        pin <= #(6.25 + TC + TU) wb;
    end
    always @(posedge dco) begin
        k = k + 1;
        if (!dmode) begin
            wa <= (k % 2) ? 15'h2AAA : 15'h1555;   // checkerboard on A
            wb <= 15'h0F0F;                        // fixed word on B
        end else begin
            wa <= {1'b0, k[13:0]};
            wb <= {(k % 7 == 0), ~k[13:0]};
        end
    end
    reg loadn = 1, move = 0, dir = 0, swap = 0, ob = 0, start = 0;
    wire cflag, a_or, b_or;
    wire signed [13:0] a, b;
    xq_adc_capture #(.DEL_VALUE(0)) dut (.dco(dco), .d(pin[13:0]), .ovr(pin[14]),
        .dly_loadn(loadn), .dly_move(move), .dly_dir(dir), .dly_cflag(cflag),
        .swap(swap), .offset_bin(ob), .a(a), .b(b), .a_or(a_or), .b_or(b_or));
    wire [16:0] ea, eb;
    wire busy;
    xq_adc_check #(.NB(8)) chk (.clk(dco), .start(start), .a(a), .b(b),
        .exp_a(14'h2AAA), .exp_b(14'h0F0F), .mode_a(1'b1), .mode_b(1'b0),
        .err_a(ea), .err_b(eb), .busy(busy));
    integer t, lo = -1, hi = -1, fails = 0, i, bad;
    reg good [0:127];
    reg [13:0] pa, pb;
    initial begin
        #100 loadn = 0; #50 loadn = 1;
        for (t = 0; t < 128; t = t + 1) begin
            repeat (8) @(posedge dco);
            @(posedge dco) #1 start = 1; @(posedge dco) #1 start = 0;
            while (busy) @(posedge dco);
            good[t] = (ea == 0 && eb == 0);
            if (good[t] && lo < 0) lo = t;
            if (good[t]) hi = t;
            if (t % 8 == 0) $display("tap %3d: errors A %0d B %0d", t, ea, eb);
            #5 move = 1; #20 move = 0;
        end
        $display("error-free taps %0d..%0d, centre %0d", lo, hi, (lo + hi) / 2);
        bad = 0;
        for (t = lo; t <= hi; t = t + 1) if (!good[t]) bad = bad + 1;
        // expected window: delay 2.5..4.75 ns minus TC -> taps 20..110 (25 ps each)
        if (lo < 0 || hi - lo < 60 || bad != 0) begin fails = fails + 1; $display("FAIL window"); end
        // go to the centre
        dir = 1;
        for (t = 127; t > (lo + hi) / 2; t = t - 1) begin #5 move = 1; #20 move = 0; end
        // channel separation with ramps
        dmode = 1;
        repeat (20) @(posedge dco);
        bad = 0;
        for (i = 0; i < 200; i = i + 1) begin
            @(posedge dco); #1;
            pa = a; pb = b;
            @(posedge dco); #1;
            if (a != pa + 1'b1 || b != pb - 1'b1) bad = bad + 1;
            if (a_or) bad = bad + 1;
        end
        if (bad) begin fails = fails + 1; $display("FAIL deinterleave: %0d errors", bad); end
        else $display("ok    channel A ramp up, channel B ramp down, OR bits on B only");
        swap = 1; repeat (10) @(posedge dco); #1; pa = a;
        @(posedge dco); #1;
        if (a != pa - 1'b1) begin fails = fails + 1; $display("FAIL swap"); end
        else $display("ok    swap exchanges the channels");
        swap = 0; ob = 1; repeat (10) @(posedge dco); #1; pa = a;
        @(posedge dco); #1;
        if (a[12:0] != pa[12:0] + 1'b1 && !(pa[12:0] == 13'h1fff)) begin fails = fails + 1; $display("FAIL offset binary"); end
        else $display("ok    offset-binary MSB inversion");
        $display("%s adc capture (%0d failures)", fails ? "FAIL" : "PASS", fails);
        $finish;
    end
endmodule
