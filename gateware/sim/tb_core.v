// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// Core smoke test: xqsdr_core with the FX3, AD9251 and W25Q128 models.
//  1. PLL lock, GPIF start-up training (FX3 training pattern)
//  2. register access over the command channel (ID, scratch, status)
//  3. DDC stream: frames with sync word, sequence and plausible samples
//  4. flash JEDEC ID through the registers (USRMCLK path)
//  5. PTT: a request without arming is refused, PA_PTT_N stays inactive
`timescale 1ns/1ps
module tb_core;
`include "tb_core_nets.vh"
    xqsdr_core #(.POR_BITS(4)) dut (.*);

    // ---- clocks
    always #3.125 CLK_FPGA = ~CLK_FPGA;
    always #12.5  CLK_TCXO_SQ = ~CLK_TCXO_SQ;
    always #6.25  ADC_DCO = ~ADC_DCO;      // 80 MHz (ADC divider set)

    // ---- AD9251 model: interleaved DDR, A = 1 MHz tone, B = -1/4 FS DC
    reg [14:0] pin = 0;
    assign {ADC_OR, ADC_D13, ADC_D12, ADC_D11, ADC_D10, ADC_D9, ADC_D8, ADC_D7, ADC_D6, ADC_D5,
            ADC_D4, ADC_D3, ADC_D2, ADC_D1, ADC_D0} = pin;
    integer n = 0;
    reg signed [13:0] sa;
    always @(negedge ADC_DCO) begin
        n = n + 1;
        sa = $rtoi(4000.0 * $cos(6.283185307 * 1.0e6 * n / 80.0e6));
        pin <= #2 {1'b0, sa};                    // A word, sampled at the rising edge
    end
    always @(posedge ADC_DCO) pin <= #2 {1'b0, -14'sd2048};   // B word

    // ---- FX3
    wire [3:0] fl;
    assign {GPIF_FLAGD, GPIF_FLAGC, GPIF_FLAGB, GPIF_FLAGA} = fl;
    wire [15:0] dq = {GPIF_DQ15, GPIF_DQ14, GPIF_DQ13, GPIF_DQ12, GPIF_DQ11, GPIF_DQ10, GPIF_DQ9,
                      GPIF_DQ8, GPIF_DQ7, GPIF_DQ6, GPIF_DQ5, GPIF_DQ4, GPIF_DQ3, GPIF_DQ2,
                      GPIF_DQ1, GPIF_DQ0};
    fx3_model #(.BUF0(256), .BUF1(256), .TCO(7.0)) fx3 (.pclk(GPIF_PCLK), .slcs_n(GPIF_SLCS_N),
        .slwr_n(GPIF_SLWR_N), .slrd_n(GPIF_SLRD_N), .sloe_n(GPIF_SLOE_N),
        .pktend_n(GPIF_PKTEND_N), .a({GPIF_A1, GPIF_A0}),
        .dq({GPIF_DQ15, GPIF_DQ14, GPIF_DQ13, GPIF_DQ12, GPIF_DQ11, GPIF_DQ10, GPIF_DQ9,
             GPIF_DQ8, GPIF_DQ7, GPIF_DQ6, GPIF_DQ5, GPIF_DQ4, GPIF_DQ3, GPIF_DQ2,
             GPIF_DQ1, GPIF_DQ0}),
        .fpga_oe(dut.u_gpif.dq_oe), .flag(fl));

    // ---- configuration flash
    w25q_model #(.SIZE(1 << 16)) flash (.clk(dut.u_mclk.mclk), .cs_n(FPGA_CSSPIN), .di(FPGA_MOSI),
        .dout(FPGA_MISO));

    // ---- register access through the command channel
    integer fails = 0;
    reg [31:0] rd, rd_save;
    always @(*) PA_RS485_RX = PA_RS485_TX;   // RS-485 loop-back
    task cmd(input [1:0] op, input [7:0] a, input [31:0] d, output [31:0] r);
        integer n0;
        begin
            n0 = fx3.rsp_n;
            fx3.queue_cmd({op, 6'd0, a}, d[31:16], d[15:0]);
            wait (fx3.rsp_n >= n0 + 3);
            r = {fx3.rsp[(n0 + 1) % 4096], fx3.rsp[(n0 + 2) % 4096]};
            if (fx3.rsp[n0 % 4096] !== {op, 6'd0, a}) begin
                fails = fails + 1;
                $display("FAIL response header %h for op %0d addr %h", fx3.rsp[n0 % 4096], op, a);
            end
        end
    endtask
    task wr(input [7:0] a, input [31:0] d); begin cmd(2'b01, a, d, rd); end endtask
    task rdr(input [7:0] a); begin cmd(2'b10, a, 32'd0, rd); end endtask
    task check(input cond, input [8*64-1:0] what);
        begin
            if (!cond) begin fails = fails + 1; $display("FAIL  %0s", what); end
            else $display("ok    %0s", what);
        end
    endtask

    integer i, f, base, seq0, frames;
    real mag, mi, mq, si_, sq_, ph_;
    initial begin
        fx3.t1_pat = 1;
        #3000 FX3_FPGA_RESET_N = 1;
        wait (dut.pll_lock);
        $display("PLL lock at %0.1f us", $realtime / 1000.0);
        wait (!dut.t_act);
        check(dut.t_ok, "GPIF start-up training");
        check(GPIF_SLCS_N === 1'b0, "GPIF chip select active after the reset release");
        $display("      delay %0d, edge %0d, rd_lat %0d, at %0.1f us", dut.g_pos, dut.t_edge, dut.t_lat,
                 $realtime / 1000.0);
        // firmware: training done (no more thread-1 reads), reset the
        // thread-1 DMA channel (the partial training buffer is dropped)
        fx3.t1_pat = 0;
        fx3.t1_limit = 0;                          // no TX buffers from now on
        #500 fx3.t1_avail = 0;                     // after the last read in flight
        rdr(8'h00);
        check(rd == 32'h58515344, "register 0x00 ID = XQSD");
        wr(8'h02, 32'hCAFEF00D); rdr(8'h02);
        check(rd == 32'hCAFEF00D, "scratch register write/read");
        rdr(8'h03);
        check(rd[0] && rd[1] && rd[3], "status: PLL lock, DC input, PG_3V3_A");
        // GPIF buffer size to the model's 256 words, keep the trained values
        wr(8'h50, {2'b00, dut.r_rdedge, 1'b0, dut.r_rdlat, 8'd32, 16'd256});
        // ADC on, DDC0 at 0.5 MHz, 10 MSPS (rlog 2), stream 0
        wr(8'h12, 32'h1);
        wr(8'h21, 32'd26843546);                   // 0.5 MHz * 2**32 / 80 MHz
        wr(8'h20, 32'h0000_0201);                  // rlog 2, stream 0 on
        wr(8'h2E, 32'h1);                          // stream reset
        base = fx3.t0_words;
        wait (fx3.t0_words >= base + 4 * 1024);
        // frames start at the first sync word
        f = base;
        while (fx3.rx_log[f] !== 16'hA55A) f = f + 1;
        frames = 0; mag = 0;
        seq0 = fx3.rx_log[f + 2];
        for (i = 0; i < 3; i = i + 1) begin
            if (fx3.rx_log[f + i * 1024] !== 16'hA55A || fx3.rx_log[f + i * 1024 + 2] !== seq0 + i
                || fx3.rx_log[f + i * 1024 + 3] !== 16'd1016)
                $display("      frame %0d: %h %h %h %h", i, fx3.rx_log[f + i * 1024],
                         fx3.rx_log[f + i * 1024 + 1], fx3.rx_log[f + i * 1024 + 2],
                         fx3.rx_log[f + i * 1024 + 3]);
            else frames = frames + 1;
        end
        check(frames == 3, "3 consecutive frames: sync A55A, sequence, 1016 payload words");
        // amplitude of the +0.5 MHz component (the real input tone also
        // gives -1.5 MHz): correlation over 500 samples (25 and 75 cycles)
        mi = 0; mq = 0;
        for (i = 0; i < 500; i = i + 1) begin
            si_ = $signed(fx3.rx_log[f + 1024 + 8 + 2 * i]);
            sq_ = $signed(fx3.rx_log[f + 1024 + 9 + 2 * i]);
            ph_ = 6.283185307 * 0.05 * i;          // 0.5 MHz / 10 MSPS
            mi = mi + si_ * $cos(ph_) + sq_ * $sin(ph_);
            mq = mq + sq_ * $cos(ph_) - si_ * $sin(ph_);
        end
        mag = $sqrt(mi * mi + mq * mq) / 500.0;
        $display("      DDC output, +0.5 MHz component: %0.1f (expected 4000 / 8192 * 16384 = 8000)", mag);
        check(mag > 7800 && mag < 8200, "DDC output level");
        wr(8'h20, 32'h0000_0200);                  // stream off
        // flash JEDEC ID
        wr(8'h58, {5'd0, 9'd3, 9'd0, 1'b0, 8'h9F});
        repeat (400) @(posedge dut.clk100);
        rdr(8'h5A);
        check(rd == 32'h00EF4018, "flash JEDEC ID through USRMCLK path");
        // PA UART loop-back (TX -> RX): reads with a pop return the bytes in order
        wr(8'h40, 32'hA5); wr(8'h40, 32'h5A);
        #190000;
        rdr(8'h40); rd_save = rd;
        rdr(8'h40);
        check(rd_save[8:0] == 9'h1A5 && rd[8:0] == 9'h15A, "PA UART loop-back: A5 then 5A (read with pop)");
        // PTT request while not armed: refused
        wr(8'h08, 32'h0000_0031);                  // path 1 (HF + PA), band 3
        wr(8'h07, 32'h1);                          // PTT request
        #20000;
        rdr(8'h0B);
        check(rd[4] && PA_PTT_N && DAC_SLEEP, "PTT without arming: refused (fault REJ), PA_PTT_N inactive");
        wr(8'h07, 32'h0);
        check(fx3.errors == 0 && fx3.t3_cur == 0, "FX3 model: no protocol errors, responses committed");
        $display("%s core (%0d failures)", fails ? "FAIL" : "PASS", fails);
        $finish;
    end
    initial begin #4000000; $display("FAIL core timeout"); $finish; end
endmodule
