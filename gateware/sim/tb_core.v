// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// Core test: xqsdr_core with the FX3, AD9251 and W25Q128 models
// (PROTOCOL.md 4, 5, 8, 10).
//  1. PLL lock, GPIF start-up training (FX3 training pattern)
//  2. command buffers: several records, status codes, register access
//  3. RX CS16 stream: packet headers, sequence, time stamps, DDC level
//  4. flash JEDEC ID through the registers (USRMCLK path), PA UART
//  5. PTT: refused when not armed (reason 4, SYS_ERROR bit 3, W1C);
//     armed HF transmit, RF drive after PTT_RF_DELAY, TX packets to DAC 1
//  6. WBRX_LOOP (0x0049): forced off during TX unless the CAL bit is set
//  7. HFRX_LF_ON (HF_BPF 7), WBRX_WIDE_SEL (0x004A)
//  8. PA drive limit per band (0x0151-0x0157, unlock 0x0150) clamps DAC 1;
//     PA_INTLK_IN low mutes the DAC within a few clk_dac_i clocks
// The PTT timers run 100 times faster in this test (core parameters).
`timescale 1ns/1ps
module tb_core;
`include "tb_core_nets.vh"
    xqsdr_core #(.POR_BITS(4), .PTT_TPMS_LONG(28), .PTT_TPMS_SHORT(20), .PTT_FAULT_TICKS(3)) dut (.*);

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

    // ---- command buffers (PROTOCOL.md 4.2)
    integer fails = 0;
    reg [31:0] rd, status, cseq = 1;
    reg [31:0] rdv [0:127];
    always @(*) PA_RS485_RX = PA_RS485_TX;   // RS-485 loop-back
    integer nrec = 0;
    reg [15:0] ra_l [0:127];
    reg [15:0] op_l [0:127];
    reg [31:0] d_l [0:127];
    task rec(input [15:0] a, input [15:0] op, input [31:0] d);
        begin ra_l[nrec] = a; op_l[nrec] = op; d_l[nrec] = d; nrec = nrec + 1; end
    endtask
    // send the queued records as one buffer, wait for the response
    task go;
        integer k, b, p0, m;
        begin
            b = fx3.cq_wr;
            fx3.cq[b % 4096] = 16'hC3A5; fx3.cq[(b + 1) % 4096] = nrec;
            fx3.cq[(b + 2) % 4096] = cseq[15:0]; fx3.cq[(b + 3) % 4096] = cseq[31:16];
            for (k = 0; k < nrec; k = k + 1) begin
                fx3.cq[(b + 4 + 4 * k) % 4096] = ra_l[k];
                fx3.cq[(b + 5 + 4 * k) % 4096] = op_l[k];
                fx3.cq[(b + 6 + 4 * k) % 4096] = d_l[k][15:0];
                fx3.cq[(b + 7 + 4 * k) % 4096] = d_l[k][31:16];
            end
            p0 = fx3.rsp_pkts;
            b = fx3.rsp_n;
            fx3.queue_pkt(4 + 4 * nrec);
            while (fx3.rsp_pkts <= p0) @(posedge dut.clk100);
            if (fx3.rsp[b % 4096] !== 16'hC3A6 || {fx3.rsp[(b + 3) % 4096], fx3.rsp[(b + 2) % 4096]} !== cseq) begin
                fails = fails + 1;
                $display("FAIL response header %h seq %h%h", fx3.rsp[b % 4096], fx3.rsp[(b + 3) % 4096], fx3.rsp[(b + 2) % 4096]);
            end
            m = fx3.rsp[(b + 1) % 4096];
            status = {fx3.rsp[(b + 5) % 4096], fx3.rsp[(b + 4) % 4096]};
            for (k = 0; k < m; k = k + 1)
                rdv[k] = {fx3.rsp[(b + 7 + 2 * k) % 4096], fx3.rsp[(b + 6 + 2 * k) % 4096]};
            rd = rdv[0];
            nrec = 0; cseq = cseq + 1;
        end
    endtask
    task wr(input [15:0] a, input [31:0] d); begin rec(a, 0, d); go; end endtask
    task rdr(input [15:0] a); begin rec(a, 1, 0); go; end endtask
    task check(input cond, input [8*72-1:0] what);
        begin
            if (cond !== 1'b1) begin fails = fails + 1; $display("FAIL  %0s", what); end
            else $display("ok    %0s", what);
        end
    endtask
    // heartbeat writes every 200 us while hb_on (arm time-out 200 ms, timers x100)
    reg hb_on = 0, hb_busy = 0;
    wire [13:0] dac1_w = {DAC_D13, DAC_D12, DAC_D11, DAC_D10, DAC_D9, DAC_D8, DAC_D7, DAC_D6,
                          DAC_D5, DAC_D4, DAC_D3, DAC_D2, DAC_D1, DAC_D0};

    integer i, f, k, base, frames;
    reg [63:0] ts0, ts1;
    real mag, mi, mq, si_, sq_, ph_;
    initial begin
        fx3.t1_pat = 1;
        #3000 FX3_FPGA_RESET_N = 1;
        @(posedge dut.pll_lock);
        $display("PLL lock at %0.1f us", $realtime / 1000.0);
        @(negedge dut.t_act);
        check(dut.t_ok, "GPIF start-up training");
        $display("      delay %0d, edge %0d, rd_lat %0d, at %0.1f us", dut.g_pos, dut.t_edge, dut.t_lat,
                 $realtime / 1000.0);
        fx3.t1_pat = 0;
        fx3.t1_limit = 0;                          // no TX buffers from now on
        #500 fx3.t1_avail = 0;
        // ---- command buffer with several records
        rec(16'h0000, 1, 0); rec(16'h0004, 0, 32'hCAFEF00D); rec(16'h0004, 1, 0);
        rec(16'h0024, 1, 0); rec(16'h0006, 1, 0); rec(16'h0000, 2, 5);
        go;
        check(status == 0, "command buffer: status 0");
        check(rdv[0] == 32'h58515344 && rdv[1] == 32'hCAFEF00D && rdv[2] == 16384,
              "SYS_ID XQSD, SYS_SCRATCH write/read, PKT_BYTES 16384");
        check(rdv[3][0] && rdv[3][2] && rdv[3][4] && rdv[3][5], "SYS_STATUS: PLL lock, CLK_BUF_OE, PG_3V3_A, DC");
        rec(16'h0004, 1, 0); rec(16'h0055, 1, 0); rec(16'h0004, 1, 0); go;
        check(status == 32'h0001_0002, "bad address 0x0055: cause 1 at record 2, stop");
        rec(16'h0000, 0, 1); go;
        check(status == 32'h0004_0001, "write to SYS_ID: cause 4 (refused)");
        rec(16'h0080, 0, 32'hA55A0005); go;
        check(status == 32'h0004_0001, "PTT_ARM with time-out 5 ms: refused");
        // ---- HF band lines (one at a time, 7 = LW/MW) and the WB wide path
        wr(16'h0041, 7);
        check(HFRX_LF_ON === 1'b1 && {HFRX_BPF_K6, HFRX_BPF_K5, HFRX_BPF_K4, HFRX_BPF_K3,
              HFRX_BPF_K2, HFRX_BPF_K1} === 6'b0, "HF_BPF 7: HFRX_LF_ON high, K1-K6 low");
        wr(16'h0041, 3);
        check(HFRX_LF_ON === 1'b0 && HFRX_BPF_K3 === 1'b1, "HF_BPF 3: K3 only");
        wr(16'h0041, 0);
        check(WBRX_WIDE_SEL === 1'b0, "WBRX_WIDE reset value 0: bank path");
        wr(16'h004A, 1);
        check(WBRX_WIDE_SEL === 1'b1, "WBRX_WIDE = 1: WBRX_WIDE_SEL high");
        wr(16'h004A, 0);
        // GPIF buffer size to the model's 256 words, keep the trained values
        wr(16'h0100, {2'b00, dut.r_rdedge, 1'b0, dut.r_rdlat, 8'd32, 16'd256});
        // ---- RX CS16: NCO 0.5 MHz, decimation 8 (10 MSPS)
        rec(16'h0030, 0, 32'd26843546); rec(16'h0022, 0, 8); rec(16'h0021, 0, 0);
        rec(16'h0022, 1, 0); rec(16'h0029, 1, 0); rec(16'h000D, 1, 0);
        rec(16'h0020, 0, 1); go;
        check(rdv[0] == 8 && rdv[1] == 32'h1F8, "RX_DECIM reads 8, DECIM_CAPS 0x1F8");
        $display("      DDC_DELAY %0d ticks", rdv[2]);
        base = fx3.t0_words;
        while (fx3.t0_words < base + 2 * 8192 + 8) @(posedge dut.clk100);
        f = base;
        while (fx3.rx_log[f] !== 16'h5158) f = f + 1;
        frames = 0;
        for (i = 0; i < 2; i = i + 1) begin
            k = f + i * 8192;
            if (fx3.rx_log[k] === 16'h5158 && fx3.rx_log[k + 1] === 16'h0001 && fx3.rx_log[k + 2] === 16'd16368
                && fx3.rx_log[k + 3][7:0] === 8'h01 && fx3.rx_log[k + 3][15:8] === i) frames = frames + 1;
            else $display("      packet %0d: %h %h %h %h", i, fx3.rx_log[k], fx3.rx_log[k + 1],
                          fx3.rx_log[k + 2], fx3.rx_log[k + 3]);
        end
        check(frames == 2, "2 packets: magic 5158, version 1, CS16, 16368 bytes, TS_VALID, sequence 0, 1");
        ts0 = {fx3.rx_log[f + 7], fx3.rx_log[f + 6], fx3.rx_log[f + 5], fx3.rx_log[f + 4]};
        ts1 = {fx3.rx_log[f + 8192 + 7], fx3.rx_log[f + 8192 + 6], fx3.rx_log[f + 8192 + 5], fx3.rx_log[f + 8192 + 4]};
        check(ts1 - ts0 == 64'd32736, "time stamp step 4092 x 8 ticks");
        mi = 0; mq = 0;
        for (i = 0; i < 500; i = i + 1) begin
            si_ = $signed(fx3.rx_log[f + 8192 + 8 + 2 * i]);
            sq_ = $signed(fx3.rx_log[f + 8192 + 9 + 2 * i]);
            ph_ = 6.283185307 * 0.05 * i;          // 0.5 MHz / 10 MSPS
            mi = mi + si_ * $cos(ph_) + sq_ * $sin(ph_);
            mq = mq + sq_ * $cos(ph_) - si_ * $sin(ph_);
        end
        mag = $sqrt(mi * mi + mq * mq) / 500.0;
        $display("      DDC output, +0.5 MHz component: %0.1f (expected 4000 / 8192 * 16384 = 8000)", mag);
        check(mag > 7800 && mag < 8200, "DDC output level");
        wr(16'h0020, 0);
        // ---- flash JEDEC ID
        wr(16'h0140, {5'd0, 9'd3, 9'd0, 1'b0, 8'h9F});
        repeat (400) @(posedge dut.clk100);
        rdr(16'h0142);
        check(rd == 32'h00EF4018, "flash JEDEC ID through USRMCLK path");
        // ---- PA UART loop-back
        wr(16'h00A0, 32'hA5); wr(16'h00A0, 32'h5A);
        #190000;
        rec(16'h00A1, 1, 0); rec(16'h00A1, 1, 0); go;
        check(rdv[0][8:0] == 9'h1A5 && rdv[1][8:0] == 9'h15A, "PA UART loop-back: A5 then 5A (read with pop)");
        // ---- PTT without arming: refused
        rec(16'h0050, 0, 1); rec(16'h0053, 0, 0); rec(16'h0082, 0, 1); go;
        #20000;
        rec(16'h0083, 1, 0); rec(16'h0007, 1, 0); go;
        check(rdv[0][23:16] == 8'd4 && rdv[1][3] && PA_PTT_N && DAC_SLEEP,
              "PTT not armed: refusal reason 4, SYS_ERROR bit 3, PA_PTT_N inactive");
        rec(16'h0082, 0, 0); rec(16'h0007, 0, 32'h8); go;
        #10000; rdr(16'h0007);
        check(rd[3] == 1'b0, "SYS_ERROR bit 3 cleared (W1C)");
        // ---- loop-back before TX, then armed HF transmit
        wr(16'h0049, 1);
        check(WBRX_LOOP_SEL === 1'b1, "WBRX_LOOP = 1, no TX: WBRX_LOOP_SEL high");
        FX3_FPGA_MODE = 1;
        rec(16'h0081, 0, 0); rec(16'h0080, 0, 32'hA55A00C8); rec(16'h0039, 0, 1);
        rec(16'h0023, 0, 16); rec(16'h003C, 0, 0); rec(16'h0053, 0, 4); go;
        hb_on = 1;
        #20000;
        rdr(16'h0083);
        check(rd[0] && rd[3] && rd[4] && rd[6] && rd[7], "armed: TX permit, DC, heartbeat, plan valid");
        wr(16'h0082, 1);
        @(posedge dut.rf_gate_o);
        #2000;
        check(WBRX_LOOP_SEL === 1'b0 && DAC_SLEEP === 1'b0, "TX on: WBRX_LOOP_SEL forced low, DAC awake");
        wr(16'h0049, 3);
        check(WBRX_LOOP_SEL === 1'b1, "TX on, WBRX_LOOP CAL bit: WBRX_LOOP_SEL high");
        wr(16'h0049, 1);
        check(WBRX_LOOP_SEL === 1'b0, "TX on, CAL bit cleared: WBRX_LOOP_SEL low again");
        // TX packets: constant I = 10000, Q = 0
        for (k = 0; k < 2 * 8192; k = k + 1) begin
            i = k % 8192;
            fx3.t1_mem[k] = (i == 0) ? 16'h5158 : (i == 1) ? 16'h0001 : (i == 2) ? 16'd16368 :
                            (i == 3) ? ((k / 8192) << 8) : (i < 8) ? 16'h0000 :
                            (i % 2 == 0) ? 16'd10000 : 16'd0;
        end
        fx3.t1_src = 1; fx3.t1_next = 0; fx3.t1_bufs = 0; fx3.t1_limit = 64;
        wr(16'h0020, 2);
        #60000;
        $display("      DAC 1 word during TX: %h (mid-scale 2000, I = 10000 gives about 29c4)", dac1_w);
        check(dac1_w > 14'h2900 && dac1_w < 14'h2a80, "TX packet samples reach DAC 1 (DC level of I = 10000)");
        // ---- band limit (PA band 4, default 5289 > 2500: no clamp above)
        rdr(16'h0154);
        check(rd == 32'd5289, "GW_LIMIT band 4 default 5289 (-3.8 dBFS)");
        wr(16'h0154, 1000);
        check(status == 0, "lower limit: accepted without unlock");
        #2000;
        $display("      DAC 1 word with limit 1000: %h (expected 23e8)", dac1_w);
        check(dac1_w == 14'h23E8, "limit 1000 clamps DAC 1 to mid-scale + 1000");
        wr(16'h0154, 6000);
        check(status == 32'h0004_0001, "higher limit without unlock: refused (cause 4)");
        rec(16'h0150, 0, 32'h4C494D54); rec(16'h0154, 0, 4000); go;
        check(status == 32'h0004_0002, "higher limit with unlock during TX: refused");
        // ---- interlock opens: DAC 1 to mid-scale in hardware
        PA_INTLK_IN = 0;
        repeat (4) @(posedge dut.clk_dac_i);
        #1;
        check(dac1_w == 14'h2000 && PA_PTT_N, "PA_INTLK_IN low: DAC 1 mid-scale within 4 clk_dac_i clocks, PA_PTT_N off");
        while (dut.tx_active_o) @(posedge dut.clk100);
        #1000;
        rdr(16'h0083);
        check(rd[15:8] == 8'd6, "PTT_STATUS: off reason 6 (interlock)");
        PA_INTLK_IN = 1;
        wr(16'h0082, 0);
        check(WBRX_LOOP_SEL === 1'b1 && PA_PTT_N && DAC_SLEEP, "TX off: loop-back on again, PTT inactive");
        // disarmed, no transmit: the unlock allows one higher limit
        wr(16'h0080, 0);
        #10000;
        rec(16'h0150, 0, 32'h4C494D54); rec(16'h0154, 0, 4000); rec(16'h0154, 0, 4500);
        rec(16'h0154, 1, 0); go;
        check(status == 32'h0004_0003, "unlock: one higher write accepted, the next one refused");
        rdr(16'h0154);
        check(rd == 32'd4000, "GW_LIMIT band 4 = 4000 after the unlocked write");
        hb_on = 0;
        wr(16'h0020, 0);
        check(fx3.errors == 0 && fx3.t3_cur == 0, "FX3 model: no protocol errors, responses committed");
        $display("%s core (%0d failures)", fails ? "FAIL" : "PASS", fails);
        $finish;
    end
    // heartbeat: the PTT block sees a toggle; driven directly (no command
    // buffer interleaving with the main sequence)
    always begin
        #200000;
        if (hb_on) dut.hb_tgl = ~dut.hb_tgl;
    end
    initial begin #8000000; $display("FAIL core timeout"); $finish; end
endmodule
