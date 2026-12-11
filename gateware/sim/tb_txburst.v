// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// DUC bursts (PROTOCOL.md 5.1): release-to-DAC delay per interpolation
// (DUC_DELAY), TIMED start at the time stamp, late drop, EOB, underflow.
`timescale 1ns/1ps
module tb_txburst;
    reg clk = 0;
    always #3.125 clk = ~clk;
    reg rst = 1;
    reg [2:0] rlog = 3;
    reg [63:0] t_now = 0;
    reg ph = 0;
    always @(posedge clk) begin ph <= ~ph; if (ph) t_now <= t_now + 1; end
    // stream model
    reg [35:0] mem [0:4095];
    integer wp = 0, rp = 0;
    wire s_valid = rp < wp;
    wire s_take;
    always @(posedge clk) if (s_take) rp <= rp + 1;
    reg [63:0] tsq [0:7];
    integer twp = 0, trp = 0;
    wire ts_take;
    always @(posedge clk) if (ts_take) trp <= trp + 1;
    wire uf, late, running;
    wire [15:0] dly;
    wire [13:0] d1, d2;
    xq_duc dut (.clk(clk), .rst(rst), .rlog(rlog), .freq(32'd0), .dither(1'b0), .out_mode(2'd1),
        .gate(1'b1), .src_const(1'b0), .const_i(16'sd0), .const_q(16'sd0),
        .gain_i(18'sh8000), .gain_q(18'sh8000), .phase(16'sd0),
        .taps({72'd0, 18'h10000, 54'd0}), .i_dly(3'd0), .q_dly(3'd0), .dc_i(14'sd0), .dc_q(14'sd0), .lim(13'd8191), .mute(1'b0),
        .s_valid(s_valid), .s_d(mem[rp]), .s_take(s_take),
        .ts_valid(trp < twp), .ts_data(tsq[trp]), .ts_take(ts_take), .t_now(t_now),
        .start_lat(dly), .underflow(uf), .late(late), .running(running), .delay_ticks(dly),
        .dac1(d1), .dac2(d2));
    integer ufn = 0, laten = 0;
    always @(posedge clk) begin if (uf) ufn = ufn + 1; if (late) laten = laten + 1; end
    // packet: n samples, impulse in sample 0, flags
    task pkt(input integer n, input timed, input eob);
        integer k;
        begin
            for (k = 0; k < n; k = k + 1)
                mem[wp + k] = {k == 0, timed && k == 0, k == n - 1, eob && k == n - 1,
                               (k == 0) ? 16'sd30000 : 16'sd0, 16'sd0};
            wp = wp + n;
        end
    endtask
    // peak of |d1 - mid| after the release; returns clock and t_now
    integer pk_c, cyc = 0, best;
    reg [63:0] pk_t;
    always @(posedge clk) cyc = cyc + 1;
    task peak(input integer win);
        integer k, v;
        begin
            best = 0;
            for (k = 0; k < win; k = k + 1) begin
                @(posedge clk); #0.1;
                v = d1 - 8192; if (v < 0) v = -v;
                if (v > best) begin best = v; pk_c = cyc; pk_t = t_now; end
            end
        end
    endtask
    integer fails = 0, c0, meas, r;
    task check(input cond, input [8*64-1:0] what);
        begin if (cond !== 1'b1) fails = fails + 1; $display("%s  %0s", (cond === 1'b1) ? "ok  " : "FAIL", what); end
    endtask
    reg [63:0] ts;
    initial begin
        for (r = 3; r <= 7; r = r + 1) begin
            rst = 1; rlog = r; wp = 0; rp = 0; twp = 0; trp = 0;
            repeat (10) @(posedge clk); rst = 0;
            repeat (10) @(posedge clk);
            check(!running && d1 == 14'h2000, "idle: filters in reset, DAC mid-scale");
            pkt(64, 0, 1);
            @(posedge running); c0 = cyc;
            peak(64 << (r + 1));
            meas = pk_c - c0;
            $display("      rlog %0d: release -> peak %0d clocks = %0d ticks (table %0d)", r, meas, meas / 2, dly);
            check((meas + 1) / 2 >= dly - 1 && (meas + 1) / 2 <= dly + 1, "DUC_DELAY table matches (+-1 tick)");
            // EOB: back to idle, no underflow
            wait (!running);
            check(ufn == 0, "EOB: idle after the flush, no underflow");
            // timed packet: peak at the time stamp
            ts = t_now + 3000;
            tsq[twp] = ts; twp = twp + 1;
            pkt(64, 1, 1);
            @(posedge running);
            peak(64 << (r + 1));
            $display("      timed: peak at t %0d, time stamp %0d", pk_t, ts);
            check(pk_t >= ts - 1 && pk_t <= ts + 1, "TIMED: first sample leaves the DAC at the time stamp (+-1 tick)");
            wait (!running);
        end
        // late packet: dropped, the next one plays
        ts = t_now + 10;
        tsq[twp] = ts; twp = twp + 1;
        pkt(64, 1, 1);
        repeat (200) @(posedge clk);
        check(laten == 1 && !running && rp == wp, "late TIMED packet: dropped, late pulse");
        // underflow: a run without EOB
        pkt(32, 0, 0);
        repeat (40 << 8) @(posedge clk);
        check(ufn > 0 && running, "no EOB: underflow counted, still running");
        // a TIMED packet ends the run
        ts = t_now + 4000;
        tsq[twp] = ts; twp = twp + 1;
        pkt(64, 1, 1);
        @(negedge running);
        @(posedge running);
        peak(64 << 8);
        check(pk_t >= ts - 1 && pk_t <= ts + 1, "TIMED packet after a run without EOB: starts at its time");
        $display("%s txburst (%0d failures)", fails ? "FAIL" : "PASS", fails);
        $finish;
    end
endmodule
