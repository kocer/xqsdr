// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// GPIF master against the FX3 model: start-up read training, then RX
// stream, TX stream and command/response loop-back at the same time.
// +tco=<ns> FX3 clock-to-output delay (the read window moves with it).
`timescale 1ns/1ps
module tb_gpif;
    reg clk = 0;
    always #5 clk = ~clk;
    real rxph;   // FX3 tCO (ns)
    reg rst = 1;
    wire pclk, cs_n, wr_n, rd_n, oe_n, pe_n;
    wire [1:0] a;
    wire [15:0] dq_o, dq;
    wire dq_oe;
    wire [3:0] fl;
    assign dq = dq_oe ? dq_o : 16'hzzzz;
    genvar gp;
    generate for (gp = 0; gp < 16; gp = gp + 1) begin : g_pd
        pulldown (dq[gp]);   // a floating bus reads as 0
    end endgenerate
    fx3_model #(.BUF0(256), .BUF1(256), .TCO(7.0)) fx3 (.pclk(pclk), .slcs_n(cs_n), .slwr_n(wr_n),
        .slrd_n(rd_n), .sloe_n(oe_n), .pktend_n(pe_n), .a(a), .dq(dq), .fpga_oe(dq_oe), .flag(fl));

    wire [3:0] rd_lat;
    wire train, train_clr;
    wire rd_edge;
    wire g_loadn, g_move, g_dir;
    // RX source: counter with random gaps
    reg rx_en = 0;
    reg [15:0] rx_cnt = 0;
    reg rx_gap = 0;
    integer seed = 5;
    wire rx_take;
    always @(posedge clk) begin
        rx_gap <= ($random(seed) % 4) == 0;
        if (rx_take) rx_cnt <= rx_cnt + 1'b1;
    end
    // TX sink with occasional back-pressure
    wire tx_wr; wire [15:0] tx_word;
    reg [11:0] tx_space = 2000;
    integer tx_n = 0, tx_bad = 0;
    reg [15:0] tx_exp = 0;
    always @(posedge clk) begin
        tx_space <= (($random(seed) & 255) < 20) ? 12'd4 : 12'd2000;
        if (tx_wr) begin
            if (tx_n > 0 && tx_word != tx_exp) begin tx_bad = tx_bad + 1; if (tx_bad < 6) $display("TX word %0d = %h expected %h at %0t", tx_n, tx_word, tx_exp, $time); end
            tx_exp <= tx_word + 1'b1;
            tx_n = tx_n + 1;
        end
    end
    // command loop-back
    wire cmd_wr; wire [15:0] cmd_word;
    wire rsp_valid, rsp_take; wire [15:0] rsp_data; wire [4:0] rsp_cnt; wire rsp_full;
    xq_sfifo #(.W(16), .AW(4)) u_lb (.clk(clk), .rst(rst), .wr_en(cmd_wr), .wr_data(cmd_word),
        .full(rsp_full), .rd_en(rsp_take), .rd_data(rsp_data), .rd_valid(rsp_valid), .count(rsp_cnt));
    wire [15:0] tf, tw, te; wire el_err;
    xq_gpif dut (.clk(clk), .rst(rst),
        .pclk_o(pclk), .slcs_n_o(cs_n), .slwr_n_o(wr_n), .slrd_n_o(rd_n), .sloe_n_o(oe_n),
        .pktend_n_o(pe_n), .a_o(a), .dq_o(dq_o), .dq_oe(dq_oe), .dq_i(dq), .flag_i(fl),
        .buf_words(16'd256), .guard(8'd16), .rd_lat(rd_lat), .burst_max(11'd100),
        .train(train), .train_clr(train_clr), .rd_edge(rd_edge),
        .tx_en(1'b1), .t0_resync(1'b0), .t1_resync(1'b0),
        .dly_loadn(g_loadn), .dly_move(g_move), .dly_dir(g_dir),
        .rx_valid(rx_en && !rx_gap), .rx_data(rx_cnt), .rx_take(rx_take),
        .tx_wr(tx_wr), .tx_word(tx_word), .tx_space(tx_space),
        .cmd_wr(cmd_wr), .cmd_word(cmd_word), .cmd_space(rsp_cnt < 12),
        .rsp_valid(rsp_valid), .rsp_data(rsp_data), .rsp_last(rsp_cnt == 1), .rsp_take(rsp_take),
        .flags(), .train_first(tf), .train_words(tw), .train_errs(te), .elastic_err(el_err));

    // ---- start-up trainer (as in the core) drives train/rd_lat/edge/delay
    wire t_act, t_ok, t_clr, t_edge, t_dwr;
    wire [3:0] t_lat; wire [2:0] t_dcmd; wire [6:0] g_pos, eye_lo, eye_hi;
    xq_gpif_train u_tr (.clk(clk), .rst(rst), .enable(1'b1), .tr_first(tf), .tr_words(tw),
        .tr_errs(te), .dly_pos(g_pos), .active(t_act), .ok(t_ok), .train_clr(t_clr), .lat(t_lat),
        .edge_sel(t_edge), .dly_cmd(t_dcmd), .dly_wr(t_dwr), .eye_lo(eye_lo), .eye_hi(eye_hi));
    xq_dly_ctl #(.START(16)) u_dc (.clk(clk), .wr(t_dwr), .cmd(t_dcmd), .loadn(g_loadn),
        .move(g_move), .dir(g_dir), .pos(g_pos));
    assign train = t_act, train_clr = t_clr, rd_lat = t_lat, rd_edge = t_edge;

    integer i, fails = 0;
    real t_start;
    initial begin
        if (!$value$plusargs("tco=%f", rxph)) rxph = 7.0;
        fx3.tco_r = rxph;
        fx3.t1_pat = 1;                 // firmware training pattern 0..255 per buffer
        repeat (20) @(posedge clk);
        rst = 0;
        t_start = $realtime;
        wait (!t_act);
        if (!t_ok) begin $display("FAIL gpif training: no setting works"); $finish; end
        $display("training: eye %0d..%0d taps, centre %0d, edge %0d, rd_lat %0d, %0d buffers, %0.1f us",
                 eye_lo, eye_hi, g_pos, t_edge, t_lat, fx3.t1_bufs, ($realtime - t_start) / 1000.0);
        // the host switches to normal data; restart the TX check after the
        // buffer that was in progress (one discontinuity is expected there)
        fx3.t1_pat = 0;
        fx3.t1_next = 0;
        i = fx3.t1_bufs;
        wait (fx3.t1_bufs >= i + 2);
        tx_n = 0; tx_bad = 0;
        // ---- streams and commands
        rx_en = 1;
        for (i = 0; i < 40; i = i + 1) begin
            fx3.queue_cmd(16'h4000 | i, 16'h1234 + i, 16'h5678 ^ i);
            repeat (200 + ($unsigned($random(seed)) % 400)) @(posedge clk);
        end
        wait (fx3.t0_words >= 8 * 256);
        rx_en = 0;
        repeat (3000) @(posedge clk);
        // ---- checks
        for (i = 0; i < fx3.t0_words; i = i + 1)
            if (fx3.rx_log[i] !== i[15:0]) begin
                if (fails < 5) $display("RX word %0d = %h", i, fx3.rx_log[i]);
                fails = fails + 1;
            end
        for (i = 0; i < 120; i = i + 1)
            if (fx3.rsp[i] !== fx3.cq[i]) begin
                if (fails < 10) $display("response word %0d = %h, command %h", i, fx3.rsp[i], fx3.cq[i]);
                fails = fails + 1;
            end
        $display("RX words %0d, TX words %0d (bad %0d), responses %0d words in %0d packets, FX3 errors %0d, elastic %0d",
                 fx3.t0_words, tx_n, tx_bad, fx3.rsp_n, fx3.rsp_pkts, fx3.errors, el_err);
        if (fails == 0 && tx_bad == 0 && fx3.errors == 0 && !el_err && fx3.rsp_n == 120
            && tx_n > 2000 && fx3.t0_words >= 2048 && fx3.t3_cur == 0)
            $display("PASS gpif tCO %0.2f ns", rxph);
        else
            $display("FAIL gpif tCO %0.2f ns", rxph);
        $finish;
    end
    initial begin #20000000; $display("FAIL gpif timeout"); $finish; end
endmodule
