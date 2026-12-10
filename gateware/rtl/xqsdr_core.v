// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// xqsdr main board gateware v0, core. The ports are the FPGA nets of
// hardware/main/nets/*.json (same names and directions), plus the three
// configuration-flash user pins of bank 8 (FPGA_MOSI, FPGA_MISO,
// FPGA_CSSPIN; MCLK goes through USRMCLK). A generated top level connects
// every port by name. gateware/tools/check_ports.py compares the list
// with the nets files. Block diagram, clock domains and register map:
// gateware/README.md.
`default_nettype none
`timescale 1ns/1ps

module xqsdr_core #(
    parameter GPIF_TRAIN = 1,      // 1: GPIF read training after each reset (0: tests)
    parameter POR_BITS   = 12      // PLL reset time: 2**POR_BITS oscillator ticks
) (
    // 01_power
    input  wire PWR_ST_DC, PG_V5P6, PG_3V3_A,
    output wire PWR_SYNC_V5P6, EN_5V0_LNA, EN_5V0_IF, EN_5V0_HF, EN_5V0_TX, EN_5V0_TXMIX,
    // 02_clock
    input  wire CLK_FPGA, CLK_TCXO_SQ, GPS_TX, GPS_PPS,
    output wire GPS_RX, CLK_BUF_OE,
    inout  wire GPS_RESET_N,
    // 03_hf_rx
    output wire HFRX_BPF_K1, HFRX_BPF_K2, HFRX_BPF_K3, HFRX_BPF_K4, HFRX_BPF_K5, HFRX_BPF_K6,
    output wire HFRX_PRE_ON, HFRX_ATT_CLK, HFRX_ATT_DATA, HFRX_ATT_LE,
    // 04_adc
    input  wire ADC_D0, ADC_D1, ADC_D2, ADC_D3, ADC_D4, ADC_D5, ADC_D6, ADC_D7, ADC_D8, ADC_D9,
    input  wire ADC_D10, ADC_D11, ADC_D12, ADC_D13, ADC_DCO, ADC_OR,
    output wire ADC_SCLK, ADC_CSB, ADC_OEB, ADCB_SEL,
    inout  wire ADC_SDIO,
    // 05_dac
    output wire DAC_D0, DAC_D1, DAC_D2, DAC_D3, DAC_D4, DAC_D5, DAC_D6, DAC_D7, DAC_D8, DAC_D9,
    output wire DAC_D10, DAC_D11, DAC_D12, DAC_D13, DAC_SLEEP, DAC_IF_SEL, DAC_IQ_SEL,
    // 06_wb_rx
    input  wire WBRX_BT_FAULT_N,
    output wire WBRX_SB_V1, WBRX_SB_V2, WBRX_SB_V3, WBRX_L1_SEL, WBRX_L2_SEL, WBRX_IF_SEL, WBRX_BT_EN,
    // 07_wb_tx
    output wire TXQ_D0, TXQ_D1, TXQ_D2, TXQ_D3, TXQ_D4, TXQ_D5, TXQ_D6, TXQ_D7, TXQ_D8, TXQ_D9,
    output wire TXQ_D10, TXQ_D11, TXQ_D12, TXQ_D13,
    output wire WBTX_MOD_SEL, WBTX_PRE_SEL, EN_5V0_IQ, WBTX_SB_V1, WBTX_SB_V2, WBTX_SB_V3,
    // 08_lo
    input  wire LO1_MUX, LO1_LD, LO2_MUX, LO2_LD,
    output wire LO_SPI_CLK, LO_SPI_DATA, LO1_LE, LO1_CE, LO1_RFEN, LO2_LE, LO2_CE, LO2_RFEN,
    // 09_fpga
    input  wire EXP_PWR_FAULT_N, EXP_REF_IN, EXP_TRIG_IN, EXP_PTT_IN_N, EXP_UART_RX, DBG_UART_RX,
    input  wire TEMP_ALERT_N,
    output wire FPGA_LED0, FPGA_LED1, FPGA_LED2, EXP_PTT_OUT, EXP_PWR_EN, EXP_UART_TX, EXP_PPS_N,
    output wire EXP_VSYS_EN, DBG_UART_TX,
    inout  wire EXP_IO0, EXP_IO1, EXP_IO2, EXP_IO3, EXP_IO4, EXP_IO5, EXP_IO6, EXP_IO7, EXP_IO8,
    inout  wire EXP_IO9, EXP_IO10, EXP_IO11, EXP_IO12, EXP_IO13, EXP_IO14, EXP_IO15, EXP_IO16,
    inout  wire EXP_IO17, EXP_IO18, EXP_SCL, EXP_SDA, TEMP_SCL, TEMP_SDA,
    // 10_usb
    input  wire GPIF_FLAGA, GPIF_FLAGB, GPIF_FLAGC, GPIF_FLAGD, FX3_FPGA_RESET_N, FX3_FPGA_MODE,
    input  wire GPIF_PCLK_FB, USBC_INT_N,
    output wire GPIF_PCLK, GPIF_SLCS_N, GPIF_SLWR_N, GPIF_SLOE_N, GPIF_SLRD_N, GPIF_PKTEND_N,
    output wire GPIF_A1, GPIF_A0,
    inout  wire GPIF_DQ0, GPIF_DQ1, GPIF_DQ2, GPIF_DQ3, GPIF_DQ4, GPIF_DQ5, GPIF_DQ6, GPIF_DQ7,
    inout  wire GPIF_DQ8, GPIF_DQ9, GPIF_DQ10, GPIF_DQ11, GPIF_DQ12, GPIF_DQ13, GPIF_DQ14, GPIF_DQ15,
    inout  wire USBC_SCL, USBC_SDA,
    // 11_pa_if
    input  wire PA_RS485_RX, PA_INTLK_IN,
    output wire PA_RS485_TX, PA_RS485_DE, PA_PTT_N, PA_INTLK_DRV,
    // bank 8 configuration flash (master SPI boot), user mode
    inout  wire FPGA_MOSI,
    input  wire FPGA_MISO,
    output wire FPGA_CSSPIN
);
    // =====================================================================
    // Clocks and resets
    // =====================================================================
    // LMK00105 OE: constant high after configuration, no clock needed
    // (firmware/NOTES.md 5.1).
    assign CLK_BUF_OE = 1'b1;

    wire clk100, clk100_rx, clk_dac_i, clk_dac_q, pll_lock, clk_osc;
    wire [1:0] ph_sel;
    wire       ph_dir, ph_step;
    // PLL reset: released about 1.7 ms after configuration (osc domain),
    // when the LMK00105 outputs run (TIMING.md G9)
    reg [POR_BITS:0] por = 0;
    always @(posedge clk_osc) if (!por[POR_BITS]) por <= por + 1'b1;
    wire pll_rst = !por[POR_BITS];
    xq_clocks u_clk (.clk_in(CLK_FPGA), .pll_rst(pll_rst), .phasesel(ph_sel), .phasedir(ph_dir),
        .phasestep(ph_step), .clk100(clk100), .clk100_rx(clk100_rx), .clk_dac_i(clk_dac_i),
        .clk_dac_q(clk_dac_q), .lock(pll_lock), .clk_osc(clk_osc));
    wire clk_adc = ADC_DCO;

    wire rst100;
    xq_rst_sync u_r100 (.clk(clk100), .arst(!pll_lock || !FX3_FPGA_RESET_N), .rst(rst100));

    // =====================================================================
    // Register file (clk100)
    // =====================================================================
    wire        reg_wr, reg_rd;
    wire [7:0]  ra;
    wire [31:0] rwd;
    reg  [31:0] rrd = 0;

    reg [31:0] r_scratch = 0;
    reg [11:0] r_hb_ms = 12'd250;
    reg        hb_tgl = 1'b0, arm_tgl = 1'b0, disarm_tgl = 1'b0, clr_tgl = 1'b0;
    reg [7:0]  r_clr_mask = 0;
    reg [15:0] r_hb_cnt = 0;
    reg [4:0]  r_txctl = 0;        // ptt_req, ext_allow, auto_cpl, exp_ptt_en, exp_pps_en
    reg [12:0] r_txcfg = 0;        // [2:0] path [6:4] pa band [10:8] wbtx arm [12] pre
    reg [31:0] r_txtim = {16'd1, 16'd10};
    reg [8:0]  r_pwr = 0;
    reg [17:0] r_rf = 18'h00070;   // L1, L2, IF_SEL high (board pull-ups)
    reg [2:0]  r_adc = 0;
    reg [31:0] r_chk = 0;
    reg [17:0] r_rx = 18'h00300;        // rlog 3
    reg [31:0] r_f0 = 0, r_f1 = 0, r_fd = 0;
    reg [8:0]  r_tx = 9'h030;          // rlog 3
    reg [31:0] r_tconst = 0;
    reg [31:0] r_iqg = 32'h8000_8000;
    reg [15:0] r_iqp = 0;
    reg [31:0] r_iqdc = 0, r_eq01 = 0;
    reg [8:0]  r_iqdly = 0;
    reg [15:0] r_div_pa = 16'd868, r_div_gps = 16'd10417, r_div_exp = 16'd868;
    reg [6:0]  r_od = 0;
    reg [18:0] r_gpio_oe = 0, r_gpio_out = 0;
    reg [3:0]  r_led = 0;
    reg [15:0] r_bufw = 16'd8192;
    reg [7:0]  r_guard = 8'd32;
    reg [3:0]  r_rdlat = 4'd11;
    reg        r_train = 1'b0;
    reg        r_rdedge = 1'b1;
    reg [10:0] r_burst = 11'd1024;
    reg [23:0] r_faddr = 0;
    reg [7:0]  r_fdiv = 8'd4;
    reg        r_frel = 1'b0, r_funl = 1'b0;

    // ---- status from other domains (synchronised)
    wire armed_o, hb_ok_o, ptt_pa_o, ptt_exp_o, rf_gate_o, tx_active_o, pre_o;
    wire [2:0] path_o, band_o, sb_o, pst_o;
    wire [7:0] fault_o, drop_o;
    wire [34:0] safe_s;
    xq_sync #(.W(35)) u_safe (.clk(clk100),
        .d({armed_o, hb_ok_o, ptt_pa_o, rf_gate_o, tx_active_o, path_o, pst_o, fault_o, drop_o,
            band_o, sb_o, ptt_exp_o, pre_o}), .q(safe_s));
    wire s_armed = safe_s[34], s_hb_ok = safe_s[33], s_ptt = safe_s[32], s_rf = safe_s[31];
    wire s_txa = safe_s[30];
    wire [2:0] s_path = safe_s[29:27], s_pst = safe_s[26:24];
    wire [7:0] s_fault = safe_s[23:16], s_drop = safe_s[15:8];

    wire [15:0] pin_s;
    xq_sync #(.W(16)) u_pins (.clk(clk100), .d({PWR_ST_DC, PG_V5P6, PG_3V3_A, PA_INTLK_IN,
        ~WBRX_BT_FAULT_N, ~TEMP_ALERT_N, ~USBC_INT_N, LO1_LD, LO1_MUX, LO2_LD, LO2_MUX,
        ~EXP_PWR_FAULT_N, ~EXP_PTT_IN_N, EXP_TRIG_IN, FX3_FPGA_MODE, GPS_PPS}), .q(pin_s));
    wire s_dc = pin_s[15], s_pg3v3a = pin_s[13], s_btfault = pin_s[11];

    // ---- clock activity
    reg [9:0] dco_div = 0, tcxo_div = 0;
    always @(posedge clk_adc) dco_div <= dco_div + 1'b1;
    always @(posedge CLK_TCXO_SQ) tcxo_div <= tcxo_div + 1'b1;
    wire dco_alive, tcxo_alive, ref_alive, fb_alive;
    xq_alive u_al0 (.clk(clk100), .sig(dco_div[9]), .alive(dco_alive));
    xq_alive u_al1 (.clk(clk100), .sig(tcxo_div[9]), .alive(tcxo_alive));
    reg [3:0] ref_div = 0, fb_div = 0;
    always @(posedge EXP_REF_IN) ref_div <= ref_div + 1'b1;
    always @(posedge GPIF_PCLK_FB) fb_div <= fb_div + 1'b1;
    xq_alive u_al2 (.clk(clk100), .sig(ref_div[3]), .alive(ref_alive));
    xq_alive u_al3 (.clk(clk100), .sig(fb_div[3]), .alive(fb_alive));   // GPIF_PCLK_FB: monitor only in v0

    // =====================================================================
    // Command channel and GPIF
    // =====================================================================
    wire        cmd_wr, cmd_space, rsp_valid, rsp_last, rsp_take;
    wire [15:0] cmd_word, rsp_data;
    wire [15:0] tr_first, tr_words, tr_errs;
    wire gd_loadn, gd_move, gd_dir;
    wire rx_resync, tx_resync;
    // start-up read training (commands are blocked while it runs)
    wire t_act, t_ok, t_clr, t_edge, t_dwr;
    wire [3:0] t_lat;
    wire [2:0] t_dcmd;
    xq_gpif_train u_gtr (.clk(clk100), .rst(rst100), .enable(GPIF_TRAIN != 0),
        .tr_first(tr_first), .tr_words(tr_words), .tr_errs(tr_errs), .active(t_act), .ok(t_ok),
        .train_clr(t_clr), .lat(t_lat), .edge_sel(t_edge), .dly_cmd(t_dcmd), .dly_wr(t_dwr));
    xq_cmd u_cmd (.clk(clk100), .rst(rst100), .cmd_wr(cmd_wr && !t_act), .cmd_word(cmd_word),
        .cmd_space(cmd_space), .rsp_valid(rsp_valid), .rsp_data(rsp_data), .rsp_last(rsp_last),
        .rsp_take(rsp_take), .wr_stb(reg_wr), .rd_stb(reg_rd), .addr(ra), .wdata(rwd),
        .rd_data(rrd), .n_regs(8'h60));

    wire        rx_valid, rx_take, tx_wr;
    wire [15:0] rx_word, tx_word;
    wire [11:0] tx_space;
    wire [15:0] dq_o, dq_i;
    wire        dq_oe;
    wire [3:0]  gflags;
    wire        el_err;
    reg         train_clr = 1'b0;
    wire [15:0] DQ_PAD_IN = {GPIF_DQ15, GPIF_DQ14, GPIF_DQ13, GPIF_DQ12, GPIF_DQ11, GPIF_DQ10,
                             GPIF_DQ9, GPIF_DQ8, GPIF_DQ7, GPIF_DQ6, GPIF_DQ5, GPIF_DQ4,
                             GPIF_DQ3, GPIF_DQ2, GPIF_DQ1, GPIF_DQ0};
    xq_gpif u_gpif (.clk(clk100), .rst(rst100),
        .pclk_o(GPIF_PCLK), .slcs_n_o(GPIF_SLCS_N), .slwr_n_o(GPIF_SLWR_N), .slrd_n_o(GPIF_SLRD_N),
        .sloe_n_o(GPIF_SLOE_N), .pktend_n_o(GPIF_PKTEND_N), .a_o({GPIF_A1, GPIF_A0}),
        .dq_o(dq_o), .dq_oe(dq_oe), .dq_i(DQ_PAD_IN),
        .flag_i({GPIF_FLAGD, GPIF_FLAGC, GPIF_FLAGB, GPIF_FLAGA}),
        .buf_words(t_act ? 16'd256 : r_bufw), .guard(r_guard),
        .rd_lat(t_act ? t_lat : r_rdlat), .burst_max(r_burst),
        .train(r_train || t_act), .train_clr(train_clr || t_clr), .rd_edge(t_act ? t_edge : r_rdedge),
        .tx_en(r_tx[0]), .t0_resync(rx_resync), .t1_resync(tx_resync),
        .dly_loadn(gd_loadn), .dly_move(gd_move), .dly_dir(gd_dir),
        .rx_valid(rx_valid), .rx_data(rx_word), .rx_take(rx_take),
        .tx_wr(tx_wr), .tx_word(tx_word), .tx_space(tx_space),
        .cmd_wr(cmd_wr), .cmd_word(cmd_word), .cmd_space(cmd_space),
        .rsp_valid(rsp_valid), .rsp_data(rsp_data), .rsp_last(rsp_last), .rsp_take(rsp_take),
        .flags(gflags), .train_first(tr_first), .train_words(tr_words), .train_errs(tr_errs),
        .elastic_err(el_err));
    assign {GPIF_DQ15, GPIF_DQ14, GPIF_DQ13, GPIF_DQ12, GPIF_DQ11, GPIF_DQ10, GPIF_DQ9, GPIF_DQ8,
            GPIF_DQ7, GPIF_DQ6, GPIF_DQ5, GPIF_DQ4, GPIF_DQ3, GPIF_DQ2, GPIF_DQ1, GPIF_DQ0}
           = dq_oe ? dq_o : 16'hzzzz;

    // ---- stream resets: write STREAM_RST, also with the clk100 reset
    reg [4:0] rxr_c = 5'h1f, txr_c = 5'h1f;
    always @(posedge clk100) begin
        if (rst100) begin rxr_c <= 5'h1f; txr_c <= 5'h1f; end
        else begin
            if (reg_wr && ra == 8'h2E && rwd[0]) rxr_c <= 5'h1f;
            else if (rxr_c != 0) rxr_c <= rxr_c - 1'b1;
            if (reg_wr && ra == 8'h2E && rwd[1]) txr_c <= 5'h1f;
            else if (txr_c != 0) txr_c <= txr_c - 1'b1;
        end
    end
    wire rx_arst = (rxr_c != 0) || !pll_lock;
    // FX3 buffer counters restart with the stream resets and after training
    // (firmware rule: reset the thread DMA channels at the same time)
    reg t_act_q = 1'b0;
    always @(posedge clk100) t_act_q <= t_act;
    assign rx_resync = (rxr_c == 5'd1) || (t_act_q && !t_act);
    assign tx_resync = (txr_c == 5'd1) || (t_act_q && !t_act);
    wire tx_arst = (txr_c != 0) || !pll_lock;

    // =====================================================================
    // ADC domain: capture, DDC x2, raw, framing
    // =====================================================================
    reg dly_loadn, dly_move, dly_dir;
    wire dly_cflag;
    wire signed [13:0] adc_a, adc_b;
    wire adc_a_or, adc_b_or;
    xq_adc_capture u_adc (.dco(clk_adc),
        .d({ADC_D13, ADC_D12, ADC_D11, ADC_D10, ADC_D9, ADC_D8, ADC_D7, ADC_D6, ADC_D5, ADC_D4,
            ADC_D3, ADC_D2, ADC_D1, ADC_D0}), .ovr(ADC_OR),
        .dly_loadn(dly_loadn), .dly_move(dly_move), .dly_dir(dly_dir), .dly_cflag(dly_cflag),
        .swap(r_adc[1]), .offset_bin(r_adc[2]),
        .a(adc_a), .b(adc_b), .a_or(adc_a_or), .b_or(adc_b_or));

    wire rst_adc;
    xq_rst_sync u_radc (.clk(clk_adc), .arst(rx_arst), .rst(rst_adc));
    reg [63:0] adc_ts = 0;
    always @(posedge clk_adc) adc_ts <= adc_ts + 1'b1;

    // configuration (quasi-static; change it with a stream reset)
    wire [17:0] rxc;
    xq_sync #(.W(18)) u_rxc (.clk(clk_adc), .d(r_rx), .q(rxc));
    wire       c_en0 = rxc[0], c_en1 = rxc[1], c_raw = rxc[2], c_rawb = rxc[3], c_pack = rxc[4];
    wire [2:0] c_rlog = (rxc[10:8] < 3'd2) ? 3'd2 : rxc[10:8];
    wire [1:0] c_g0 = rxc[13:12], c_g1 = rxc[15:14];
    wire [31:0] f0_a, f1_a;
    xq_bus_sync #(.W(32)) u_f0 (.src_clk(clk100), .src_load(reg_wr && ra == 8'h21), .src_d(rwd),
        .dst_clk(clk_adc), .dst_q(f0_a), .dst_upd());
    xq_bus_sync #(.W(32)) u_f1 (.src_clk(clk100), .src_load(reg_wr && ra == 8'h22), .src_d(rwd),
        .dst_clk(clk_adc), .dst_q(f1_a), .dst_upd());

    wire d0_v, d1_v, d0_sat, d1_sat;
    wire signed [15:0] d0_i, d0_q, d1_i, d1_q;
    xq_ddc u_ddc0 (.clk(clk_adc), .rst(rst_adc), .x(adc_a), .freq(f0_a), .dither(rxc[16]),
        .rlog(c_rlog), .gain(c_g0), .out_v(d0_v), .out_i(d0_i), .out_q(d0_q), .sat(d0_sat));
    xq_ddc u_ddc1 (.clk(clk_adc), .rst(rst_adc), .x(adc_b), .freq(f1_a), .dither(rxc[17]),
        .rlog(c_rlog), .gain(c_g1), .out_v(d1_v), .out_i(d1_i), .out_q(d1_q), .sat(d1_sat));

    wire        rp_v;
    wire [31:0] rp_u;
    xq_raw_pack u_pack (.clk(clk_adc), .rst(rst_adc || !c_raw), .pack(c_pack),
        .s(c_rawb ? adc_b : adc_a), .s_or(c_rawb ? adc_b_or : adc_a_or), .u_v(rp_v), .u(rp_u));

    wire        s0_v = c_en0 && (c_raw ? rp_v : d0_v);
    wire [31:0] s0_u = c_raw ? rp_u : {d0_i, d0_q};
    wire [1:0]  s0_fmt = c_raw ? (c_pack ? 2'd2 : 2'd1) : 2'd0;
    wire        s1_v = c_en1 && !c_raw && d1_v;
    wire [15:0] drops0, drops1;
    wire [31:0] q0_d, q1_d;
    wire        q0_v, q1_v, q0_r, q1_r;
    wire [11:0] q0_c, q1_c;
    xq_rx_framer #(.AW(11)) u_fr0 (.clk(clk_adc), .rst(rst_adc), .arst(rx_arst), .fmt(s0_fmt),
        .stream(4'd0), .u_v(s0_v), .u(s0_u), .ts(adc_ts),
        .f_or(c_rawb && c_raw ? adc_b_or : adc_a_or), .f_sat(d0_sat), .drops(drops0),
        .rclk(clk100), .rd_en(q0_r), .rd_data(q0_d), .rd_valid(q0_v), .rd_count(q0_c));
    xq_rx_framer #(.AW(11)) u_fr1 (.clk(clk_adc), .rst(rst_adc), .arst(rx_arst), .fmt(2'd0),
        .stream(4'd1), .u_v(s1_v), .u({d1_i, d1_q}), .ts(adc_ts),
        .f_or(adc_b_or), .f_sat(d1_sat), .drops(drops1),
        .rclk(clk100), .rd_en(q1_r), .rd_data(q1_d), .rd_valid(q1_v), .rd_count(q1_c));
    wire        mx_valid, mx_take, sk_full;
    wire [15:0] mx_word;
    wire [3:0]  sk_cnt;
    xq_rx_mux #(.AW(11)) u_mux (.clk(clk100), .rst(rst100 || rx_arst), .en(r_rx[1:0]),
        .d0(q0_d), .v0(q0_v), .c0(q0_c), .r0(q0_r), .d1(q1_d), .v1(q1_v), .c1(q1_c), .r1(q1_r),
        .w_valid(mx_valid), .w_data(mx_word), .w_take(mx_take));
    // skid FIFO: the GPIF take signal does not reach the frame FIFO RAM
    // enable in the same clock (timing at 100 MHz)
    assign mx_take = mx_valid && (sk_cnt < 4'd6);
    xq_sfifo #(.W(16), .AW(3)) u_rxsk (.clk(clk100), .rst(rst100 || rx_arst), .wr_en(mx_take),
        .wr_data(mx_word), .full(sk_full), .rd_en(rx_take), .rd_data(rx_word), .rd_valid(rx_valid),
        .count(sk_cnt));
    wire [31:0] drops_s;
    xq_sync #(.W(32)) u_drs (.clk(clk100), .d({drops1, drops0}), .q(drops_s));  // slow counters: read twice

    // ADC test-pattern checker
    wire chk_start_a;
    xq_pulse_sync u_chs (.src_clk(clk100), .src_pulse(reg_wr && ra == 8'h14 && rwd[31]),
        .dst_clk(clk_adc), .dst_pulse(chk_start_a));
    wire [16:0] err_a, err_b;
    wire chk_busy;
    xq_adc_check u_chk (.clk(clk_adc), .start(chk_start_a),
        .a({adc_a[13] ^ r_adc[2], adc_a[12:0]}), .b({adc_b[13] ^ r_adc[2], adc_b[12:0]}),
        .exp_a(r_chk[13:0]), .exp_b(r_chk[29:16]), .mode_a(r_chk[14]), .mode_b(r_chk[30]),
        .err_a(err_a), .err_b(err_b), .busy(chk_busy));
    wire [34:0] chk_s;
    xq_sync #(.W(35)) u_chk_s (.clk(clk100), .d({chk_busy, err_a, err_b}), .q(chk_s));
    wire [29:0] peek_s;
    xq_sync #(.W(30)) u_peek (.clk(clk100), .d({adc_a_or, adc_b_or, adc_a, adc_b}), .q(peek_s));

    // =====================================================================
    // DAC domain: DUC, DAC outputs
    // =====================================================================
    wire rst_dac;
    xq_rst_sync u_rdac (.clk(clk_dac_i), .arst(tx_arst || !r_tx[0]), .rst(rst_dac));
    wire [31:0] tf_d;
    wire tf_v, tf_take;
    xq_tx_pack #(.AW(11)) u_txp (.clk(clk100), .rst(rst100 || tx_arst), .arst(tx_arst),
        .wr(tx_wr && r_tx[0]), .word(tx_word), .space(tx_space),
        .rclk(clk_dac_i), .rd_en(tf_take), .rd_data(tf_d), .rd_valid(tf_v));
    wire [8:0] txc;
    xq_sync #(.W(9)) u_txc (.clk(clk_dac_i), .d(r_tx), .q(txc));
    wire [2:0] t_rlog = (txc[6:4] < 3'd3) ? 3'd3 : txc[6:4];
    wire [3:0] g_s;      // rf gate, path is IQ
    xq_sync #(.W(4)) u_gs (.clk(clk_dac_i), .d({rf_gate_o, path_o == 3'd4, r_pwr[6], 1'b0}), .q(g_s));
    wire [31:0] fd_d;
    xq_bus_sync #(.W(32)) u_fd (.src_clk(clk100), .src_load(reg_wr && ra == 8'h25), .src_d(rwd),
        .dst_clk(clk_dac_i), .dst_q(fd_d), .dst_upd());
    // calibration settings: quasi-static (change them with RF off)
    wire [31:0] tconst_d, iqg_d, iqdc_d, eq01_d;
    wire [15:0] iqp_d;
    wire [8:0]  iqdly_d;
    xq_sync #(.W(32)) u_s1 (.clk(clk_dac_i), .d(r_tconst), .q(tconst_d));
    xq_sync #(.W(32)) u_s2 (.clk(clk_dac_i), .d(r_iqg), .q(iqg_d));
    xq_sync #(.W(32)) u_s3 (.clk(clk_dac_i), .d(r_iqdc), .q(iqdc_d));
    xq_sync #(.W(32)) u_s4 (.clk(clk_dac_i), .d(r_eq01), .q(eq01_d));
    xq_sync #(.W(16)) u_s6 (.clk(clk_dac_i), .d(r_iqp), .q(iqp_d));
    xq_sync #(.W(9))  u_s7 (.clk(clk_dac_i), .d(r_iqdly), .q(iqdly_d));
    wire uflow;
    wire [13:0] dac1, dac2;
    xq_duc u_duc (.clk(clk_dac_i), .rst(rst_dac), .rlog(t_rlog), .freq(fd_d), .dither(txc[8]),
        .mode(g_s[2]), .gate(g_s[3]), .src_const(txc[1]),
        .const_i(tconst_d[15:0]), .const_q(tconst_d[31:16]),
        .gain_i(iqg_d[15:0]), .gain_q(iqg_d[31:16]), .phase(iqp_d),
        .eq_t1(eq01_d[15:0]), .eq_t3(eq01_d[31:16]),
        .i_dly(iqdly_d[2:0]), .q_dly(iqdly_d[6:4]),
        .dc_i(iqdc_d[13:0]), .dc_q(iqdc_d[29:16]),
        .s_valid(tf_v), .s_i(tf_d[31:16]), .s_q(tf_d[15:0]), .s_take(tf_take), .underflow(uflow),
        .dac1(dac1), .dac2(dac2));
    reg [15:0] uf_cnt = 0;
    always @(posedge clk_dac_i) if (rst_dac) uf_cnt <= 0; else if (uflow && !(&uf_cnt)) uf_cnt <= uf_cnt + 1'b1;
    wire [15:0] uf_s;
    xq_sync #(.W(16)) u_ufs (.clk(clk100), .d(uf_cnt), .q(uf_s));

    // DAC #1: ODDRX1F (D0 = D1) on clk_dac_i
    wire [13:0] dac1_pad, dac2_pad;
    genvar gi;
    generate for (gi = 0; gi < 14; gi = gi + 1) begin : g_dac1
        xq_oddr u_o (.clk(clk_dac_i), .d0(dac1[gi]), .d1(dac1[gi]), .q(dac1_pad[gi]));
    end endgenerate
    // DAC #2: the data come from clk_dac_i; clk_dac_q has a calibrated
    // phase. Register r_iqdly[8] selects a falling-edge stage so that the
    // clk_dac_i -> clk_dac_q transfer has at least half a period of slack
    // (choose it from the two PLL phases, README).
    reg [13:0] dac2_n = 14'h2000;
    always @(negedge clk_dac_i) dac2_n <= dac2;
    wire [13:0] dac2_x = iqdly_d[8] ? dac2_n : dac2;
    generate for (gi = 0; gi < 14; gi = gi + 1) begin : g_dac2
        xq_oddr u_o (.clk(clk_dac_q), .d0(dac2_x[gi]), .d1(dac2_x[gi]), .q(dac2_pad[gi]));
    end endgenerate
    assign {DAC_D13, DAC_D12, DAC_D11, DAC_D10, DAC_D9, DAC_D8, DAC_D7, DAC_D6, DAC_D5, DAC_D4,
            DAC_D3, DAC_D2, DAC_D1, DAC_D0} = dac1_pad;
    assign {TXQ_D13, TXQ_D12, TXQ_D11, TXQ_D10, TXQ_D9, TXQ_D8, TXQ_D7, TXQ_D6, TXQ_D5, TXQ_D4,
            TXQ_D3, TXQ_D2, TXQ_D1, TXQ_D0} = dac2_pad;

    // TPS63070 synchronisation: 160 MHz / 64 = 2.5 MHz (2.1-2.8 MHz window)
    reg [5:0] sync_div = 0;
    always @(posedge clk_dac_i) sync_div <= sync_div + 1'b1;
    assign PWR_SYNC_V5P6 = g_s[1] ? sync_div[5] : 1'b0;

    // =====================================================================
    // GPS discipline counters
    // =====================================================================
    wire [31:0] pps160, pps40, gate160, gateref;
    wire [63:0] ts_pps;
    wire [15:0] pps_seq, gate_seq;
    xq_gpsdo u_gps (.clk160(clk_dac_i), .clk_tcxo(CLK_TCXO_SQ), .clk_adc(clk_adc), .adc_ts(adc_ts),
        .pps_in(GPS_PPS), .ref_in(EXP_REF_IN), .clk100(clk100), .pps160(pps160), .pps40(pps40),
        .gate160(gate160), .gateref(gateref), .ts_pps(ts_pps), .pps_seq(pps_seq),
        .gate_seq(gate_seq));

    // =====================================================================
    // Transmit safety (internal oscillator)
    // =====================================================================
    xq_ptt u_ptt (.clk(clk_osc), .hb_tgl(hb_tgl), .arm_tgl(arm_tgl), .disarm_tgl(disarm_tgl),
        .clr_tgl(clr_tgl), .clr_mask(r_clr_mask), .req_host(r_txctl[0]), .ext_allow(r_txctl[1]),
        .exp_out_en(r_txctl[3]), .path_in(r_txcfg[2:0]), .band_in(r_txcfg[6:4]),
        .sb_in(r_txcfg[10:8]), .pre_in(r_txcfg[12]), .rf_ms_in(r_txtim[15:0]),
        .tail_ms_in(r_txtim[31:16]), .hb_ms_in(r_hb_ms), .rails_in({r_pwr[5], r_pwr[4], r_pwr[3]}),
        .dc_in(PWR_ST_DC), .intlk_in(PA_INTLK_IN), .ext_ptt_n_in(EXP_PTT_IN_N), .lock_in(pll_lock),
        .pg3v3a_in(PG_3V3_A), .armed(armed_o), .hb_ok(hb_ok_o), .ptt_pa(ptt_pa_o),
        .ptt_exp(ptt_exp_o), .rf_gate(rf_gate_o), .tx_active(tx_active_o), .path(path_o),
        .band(band_o), .sb(sb_o), .pre(pre_o), .state(pst_o), .fault(fault_o), .last_drop(drop_o));

    // PTT to the PA: gated by the interlock pin as well (no clock in the path)
    assign PA_PTT_N     = ~(ptt_pa_o & PA_INTLK_IN);
    assign PA_INTLK_DRV = 1'b1;            // interlock loop source
    assign EXP_PTT_OUT  = ptt_exp_o;
    wire wb_tx = tx_active_o && (path_o == 3'd3 || path_o == 3'd4);
    assign DAC_SLEEP  = ~tx_active_o;
    assign DAC_IF_SEL = tx_active_o && (path_o == 3'd3);
    assign DAC_IQ_SEL = tx_active_o && (path_o == 3'd4);
    assign ADCB_SEL   = r_rf[13] || (r_txctl[2] && tx_active_o && path_o == 3'd1);

    // =====================================================================
    // Power, RF switches, relays
    // =====================================================================
    // transmit rails: only with the DC input (firmware/NOTES.md 2.1), gated
    // by the pin itself (no clock in the path) and cleared in the register
    assign EN_5V0_LNA   = r_pwr[0];
    assign EN_5V0_IF    = r_pwr[1];
    assign EN_5V0_HF    = r_pwr[2];
    assign EN_5V0_TX    = r_pwr[3] & PWR_ST_DC;
    assign EN_5V0_TXMIX = r_pwr[4] & PWR_ST_DC;
    assign EN_5V0_IQ    = r_pwr[5] & PWR_ST_DC;
    assign EXP_PWR_EN   = r_pwr[7];
    assign EXP_VSYS_EN  = r_pwr[8];

    // switch controls on 3V3_A parts: Hi-Z (board pulls) until PG_3V3_A
    // (CONNECTIONS.md 3.2: no control before the switch VDD)
    wire pg = PG_3V3_A;
    assign WBRX_SB_V1  = pg ? r_rf[10] : 1'bz;
    assign WBRX_SB_V2  = pg ? r_rf[9]  : 1'bz;
    assign WBRX_SB_V3  = pg ? r_rf[8]  : 1'bz;
    assign WBRX_L1_SEL = pg ? r_rf[4]  : 1'bz;
    assign WBRX_L2_SEL = pg ? r_rf[5]  : 1'bz;
    assign WBRX_IF_SEL = pg ? r_rf[6]  : 1'bz;
    assign WBTX_SB_V1  = pg ? sb_o[2] : 1'bz;
    assign WBTX_SB_V2  = pg ? sb_o[1] : 1'bz;
    assign WBTX_SB_V3  = pg ? sb_o[0] : 1'bz;
    assign WBTX_MOD_SEL = pg ? (path_o == 3'd4) : 1'bz;
    assign WBTX_PRE_SEL = pg ? pre_o : 1'bz;
    // bias-tee: off during each WB transmit and after a fault
    assign WBRX_BT_EN = r_rf[12] && !wb_tx;
    // HF band relays: one at a time
    wire [2:0] bpf = r_rf[2:0];
    assign {HFRX_BPF_K6, HFRX_BPF_K5, HFRX_BPF_K4, HFRX_BPF_K3, HFRX_BPF_K2, HFRX_BPF_K1} =
        (bpf >= 3'd1 && bpf <= 3'd6) ? (6'b1 << (bpf - 1'b1)) : 6'b0;
    assign HFRX_PRE_ON = r_rf[3];
    assign LO1_CE = r_rf[14];
    assign LO1_RFEN = r_rf[15];
    assign LO2_CE = r_rf[16];
    assign LO2_RFEN = r_rf[17];
    assign ADC_OEB = ~r_adc[0];

    // =====================================================================
    // SPI masters
    // =====================================================================
    reg        adc_go = 1'b0, lo_go = 1'b0, att_go = 1'b0, lo_sel = 1'b0;
    reg [31:0] adc_w = 0, lo_w = 0, att_w = 0;
    reg        adc_rd = 1'b0;
    wire adc_busy, lo_busy, att_busy, adc_sclk, adc_mosi, adc_moe, adc_cs, lo_clk, lo_dat, lo_cs;
    wire att_clk, att_dat, att_le;
    wire [31:0] adc_rdata;
    xq_spi u_spi_adc (.clk(clk100), .rst(rst100), .div(8'd8), .start(adc_go), .nbits(6'd24),
        .turn(adc_rd ? 6'd16 : 6'd0), .data(adc_w), .busy(adc_busy), .rdata(adc_rdata),
        .sclk(adc_sclk), .mosi(adc_mosi), .mosi_oe(adc_moe), .miso(ADC_SDIO), .cs(adc_cs), .le());
    assign ADC_SCLK = adc_sclk;
    assign ADC_CSB  = ~adc_cs;
    assign ADC_SDIO = adc_moe ? adc_mosi : 1'bz;
    xq_spi u_spi_lo (.clk(clk100), .rst(rst100), .div(8'd8), .start(lo_go), .nbits(6'd32),
        .turn(6'd0), .data(lo_w), .busy(lo_busy), .rdata(), .sclk(lo_clk), .mosi(lo_dat),
        .mosi_oe(), .miso(1'b0), .cs(lo_cs), .le());
    assign LO_SPI_CLK  = lo_clk;
    assign LO_SPI_DATA = lo_dat;
    assign LO1_LE = ~(lo_cs && !lo_sel);   // low while shifting, latch at the rising edge
    assign LO2_LE = ~(lo_cs &&  lo_sel);
    xq_spi u_spi_att (.clk(clk100), .rst(rst100), .div(8'd64), .start(att_go), .nbits(6'd6),
        .turn(6'd0), .data(att_w), .busy(att_busy), .rdata(), .sclk(att_clk), .mosi(att_dat),
        .mosi_oe(), .miso(1'b0), .cs(), .le(att_le));
    assign HFRX_ATT_CLK  = pg ? att_clk : 1'bz;
    assign HFRX_ATT_DATA = pg ? att_dat : 1'bz;
    assign HFRX_ATT_LE   = pg ? att_le  : 1'bz;

    // =====================================================================
    // UARTs, open-drain lines, GPIO, LEDs
    // =====================================================================
    wire [7:0] u0_d, u1_d, u2_d;
    wire u0_v, u1_v, u2_v, u0_f, u1_f, u2_f, u0_o, u1_o, u2_o, pa_de, pa_tx, gps_txd, exp_txd;
    wire u_push0 = reg_wr && ra == 8'h40, u_push1 = reg_wr && ra == 8'h41, u_push2 = reg_wr && ra == 8'h42;
    wire u_pop0 = reg_rd && ra == 8'h40, u_pop1 = reg_rd && ra == 8'h41, u_pop2 = reg_rd && ra == 8'h42;
    xq_uart u_u0 (.clk(clk100), .rst(rst100), .div(r_div_pa), .tx_push(u_push0), .tx_byte(rwd[7:0]),
        .tx_full(u0_f), .rx_pop(u_pop0), .rx_byte(u0_d), .rx_valid(u0_v), .rx_ovf(u0_o),
        .txd(pa_tx), .de(pa_de), .rxd(PA_RS485_RX));
    xq_uart u_u1 (.clk(clk100), .rst(rst100), .div(r_div_gps), .tx_push(u_push1), .tx_byte(rwd[7:0]),
        .tx_full(u1_f), .rx_pop(u_pop1), .rx_byte(u1_d), .rx_valid(u1_v), .rx_ovf(u1_o),
        .txd(gps_txd), .de(), .rxd(GPS_TX));
    xq_uart u_u2 (.clk(clk100), .rst(rst100), .div(r_div_exp), .tx_push(u_push2), .tx_byte(rwd[7:0]),
        .tx_full(u2_f), .rx_pop(u_pop2), .rx_byte(u2_d), .rx_valid(u2_v), .rx_ovf(u2_o),
        .txd(exp_txd), .de(), .rxd(EXP_UART_RX));
    assign PA_RS485_TX = pa_tx;
    assign PA_RS485_DE = pa_de;
    assign GPS_RX      = gps_txd;
    assign EXP_UART_TX = exp_txd;
    assign DBG_UART_TX = 1'b1;

    assign TEMP_SCL    = r_od[0] ? 1'b0 : 1'bz;
    assign TEMP_SDA    = r_od[1] ? 1'b0 : 1'bz;
    assign USBC_SCL    = r_od[2] ? 1'b0 : 1'bz;
    assign USBC_SDA    = r_od[3] ? 1'b0 : 1'bz;
    assign EXP_SCL     = r_od[4] ? 1'b0 : 1'bz;
    assign EXP_SDA     = r_od[5] ? 1'b0 : 1'bz;
    assign GPS_RESET_N = r_od[6] ? 1'b0 : 1'bz;
    wire [6:0] od_s;
    xq_sync #(.W(7)) u_ods (.clk(clk100), .d({GPS_RESET_N, EXP_SDA, EXP_SCL, USBC_SDA, USBC_SCL,
        TEMP_SDA, TEMP_SCL}), .q(od_s));

    wire [18:0] gpio_pad = {EXP_IO18, EXP_IO17, EXP_IO16, EXP_IO15, EXP_IO14, EXP_IO13, EXP_IO12,
        EXP_IO11, EXP_IO10, EXP_IO9, EXP_IO8, EXP_IO7, EXP_IO6, EXP_IO5, EXP_IO4, EXP_IO3,
        EXP_IO2, EXP_IO1, EXP_IO0};
    generate for (gi = 0; gi < 19; gi = gi + 1) begin : g_gpio
        wire o = r_gpio_out[gi];
        wire e = r_gpio_oe[gi];
        case (gi)
            0: assign EXP_IO0 = e ? o : 1'bz;   1: assign EXP_IO1 = e ? o : 1'bz;
            2: assign EXP_IO2 = e ? o : 1'bz;   3: assign EXP_IO3 = e ? o : 1'bz;
            4: assign EXP_IO4 = e ? o : 1'bz;   5: assign EXP_IO5 = e ? o : 1'bz;
            6: assign EXP_IO6 = e ? o : 1'bz;   7: assign EXP_IO7 = e ? o : 1'bz;
            8: assign EXP_IO8 = e ? o : 1'bz;   9: assign EXP_IO9 = e ? o : 1'bz;
            10: assign EXP_IO10 = e ? o : 1'bz; 11: assign EXP_IO11 = e ? o : 1'bz;
            12: assign EXP_IO12 = e ? o : 1'bz; 13: assign EXP_IO13 = e ? o : 1'bz;
            14: assign EXP_IO14 = e ? o : 1'bz; 15: assign EXP_IO15 = e ? o : 1'bz;
            16: assign EXP_IO16 = e ? o : 1'bz; 17: assign EXP_IO17 = e ? o : 1'bz;
            default: assign EXP_IO18 = e ? o : 1'bz;
        endcase
    end endgenerate
    wire [18:0] gpio_s;
    xq_sync #(.W(19)) u_gpi (.clk(clk100), .d(gpio_pad), .q(gpio_s));

    // EXP PPS output through an inverter on the board: drive low = PPS high
    assign EXP_PPS_N = ~(r_txctl[4] & GPS_PPS);

    // LEDs: 0 = heartbeat alive (blinks while armed), 1 = transmit, 2 = PLL
    // locked and GPIF out of reset
    reg [21:0] blink = 0;
    always @(posedge clk_osc) blink <= blink + 1'b1;
    assign FPGA_LED0 = r_led[3] ? r_led[0] : (hb_ok_o && (!armed_o || blink[19]));
    assign FPGA_LED1 = r_led[3] ? r_led[1] : tx_active_o;
    assign FPGA_LED2 = r_led[3] ? r_led[2] : (pll_lock && FX3_FPGA_RESET_N);

    // =====================================================================
    // Configuration flash
    // =====================================================================
    reg        fl_go = 1'b0, fl_push = 1'b0, fl_pop = 1'b0;
    reg [31:0] fl_cmd = 0, fl_wd = 0;
    wire       fl_busy, fl_ref, fl_sck, fl_sck_oe, fl_mosi, fl_mosi_oe, fl_cs_n, fl_rv;
    wire [31:0] fl_rd;
    wire [6:0] fl_wc, fl_rc;
    xq_flash u_flash (.clk(clk100), .rst(rst100), .div(r_fdiv), .start(fl_go),
        .opcode(fl_cmd[7:0]), .has_addr(fl_cmd[8]), .addr(r_faddr), .wlen(fl_cmd[17:9]),
        .rlen(fl_cmd[26:18]), .tx_lock(s_armed || s_txa), .golden_unlock(r_funl),
        .wf_push(fl_push), .wf_data(fl_wd), .wf_count(fl_wc), .rf_pop(fl_pop), .rf_data(fl_rd),
        .rf_valid(fl_rv), .rf_count(fl_rc), .busy(fl_busy), .refused(fl_ref),
        .sck(fl_sck), .sck_oe(fl_sck_oe), .mosi(fl_mosi), .mosi_oe(fl_mosi_oe), .cs_n(fl_cs_n),
        .miso(FPGA_MISO));
    xq_usrmclk u_mclk (.clk_i(fl_sck), .tristate(!fl_sck_oe), .mclk());
    assign FPGA_MOSI   = fl_mosi_oe ? fl_mosi : 1'bz;
    assign FPGA_CSSPIN = r_frel ? 1'bz : fl_cs_n;

    // =====================================================================
    // PLL dynamic phase and ADC delay control
    // =====================================================================
    reg [1:0] r_psel = 0;
    reg       r_pdir = 0;
    reg [7:0] p_left = 0;
    reg [4:0] p_t = 0;
    reg [7:0] pos_i = 0, pos_q = 0, pos_rx = 0;
    reg       p_step = 1'b0;
    assign ph_sel = r_psel;
    assign ph_dir = r_pdir;
    assign ph_step = p_step;
    always @(posedge clk100) begin
        if (rst100) begin
            p_left <= 0; p_step <= 1'b0; p_t <= 0;
        end else if (reg_wr && ra == 8'h54 && p_left == 0) begin
            r_psel <= rwd[1:0]; r_pdir <= rwd[2]; p_left <= rwd[15:8]; p_t <= 0;
        end else if (p_left != 0) begin
            p_t <= p_t + 1'b1;
            p_step <= (p_t >= 5'd4 && p_t < 5'd12);
            if (p_t == 5'd31) begin
                p_left <= p_left - 1'b1;
                case (r_psel)
                    2'd0: pos_i  <= r_pdir ? pos_i  - 1'b1 : pos_i  + 1'b1;
                    2'd1: pos_q  <= r_pdir ? pos_q  - 1'b1 : pos_q  + 1'b1;
                    default: pos_rx <= r_pdir ? pos_rx - 1'b1 : pos_rx + 1'b1;
                endcase
            end
        end else p_step <= 1'b0;
    end
    // Input delays (DELAYF): ADC data (register 0x13) and GPIF DQ (0x55).
    // Write: bit 0 = load the start value, bit 1 = one tap up, bit 2 = one
    // tap down. Pulses of 16 clocks.
    wire [6:0] d_pos, g_pos;
    wire dly_loadn_w, dly_move_w, dly_dir_w;
    xq_dly_ctl #(.START(32)) u_dadc (.clk(clk100), .wr(reg_wr && ra == 8'h13), .cmd(rwd[2:0]),
        .loadn(dly_loadn_w), .move(dly_move_w), .dir(dly_dir_w), .pos(d_pos));
    xq_dly_ctl #(.START(16)) u_dgp (.clk(clk100), .wr((reg_wr && ra == 8'h55) || t_dwr),
        .cmd(t_dwr ? t_dcmd : rwd[2:0]),
        .loadn(gd_loadn), .move(gd_move), .dir(gd_dir), .pos(g_pos));
    always @(*) begin dly_loadn = dly_loadn_w; dly_move = dly_move_w; dly_dir = dly_dir_w; end

    // =====================================================================
    // Register writes
    // =====================================================================
    reg [31:0] bt_flt_t = 0;
    reg t_act_d = 1'b0;
    always @(posedge clk100) begin
        adc_go <= 1'b0; lo_go <= 1'b0; att_go <= 1'b0; fl_go <= 1'b0; fl_push <= 1'b0;
        fl_pop <= 1'b0; train_clr <= 1'b0;
        t_act_d <= t_act;
        if (rst100) begin
            r_txctl <= 0; r_pwr <= 0; r_rf <= 18'h00070; r_adc <= 0; r_rx[1:0] <= 0; r_tx[0] <= 1'b0;
            r_od <= 0; r_gpio_oe <= 0; r_funl <= 1'b0;
        end else begin
            // training result into the registers
            if (t_act_d && !t_act && t_ok) begin r_rdlat <= t_lat; r_rdedge <= t_edge; end
            // DC input lost: clear the transmit rail enables (NOTES 2.2)
            if (!s_dc) r_pwr[5:3] <= 3'b000;
            // bias-tee fault for more than 100 us: switch it off
            if (s_btfault && r_rf[12]) begin
                if (bt_flt_t == 32'd10000) r_rf[12] <= 1'b0; else bt_flt_t <= bt_flt_t + 1'b1;
            end else bt_flt_t <= 0;
            if (reg_wr) case (ra)
                8'h02: r_scratch <= rwd;
                8'h04: begin hb_tgl <= ~hb_tgl; r_hb_cnt <= r_hb_cnt + 1'b1; end
                8'h05: r_hb_ms <= rwd[11:0];
                8'h06: if (rwd == 32'h41524D21) arm_tgl <= ~arm_tgl; else disarm_tgl <= ~disarm_tgl;
                8'h07: r_txctl <= rwd[4:0];
                8'h08: r_txcfg <= rwd[12:0];
                8'h09: r_txtim <= rwd;
                8'h0B: begin r_clr_mask <= rwd[7:0]; clr_tgl <= ~clr_tgl; end
                8'h10: r_pwr <= {rwd[8:6], rwd[5:3] & {3{s_dc}}, rwd[2:0]};
                8'h11: r_rf <= rwd[17:0];
                8'h12: r_adc <= rwd[2:0];
                8'h14: r_chk <= {1'b0, rwd[30:0]};
                8'h18: if (!adc_busy) begin
                    adc_go <= 1'b1; adc_rd <= rwd[24]; adc_w <= {rwd[23:0], 8'd0};
                end
                8'h19, 8'h1A: if (!lo_busy) begin lo_go <= 1'b1; lo_sel <= ra[1]; lo_w <= rwd; end
                8'h1B: if (!att_busy) begin att_go <= 1'b1; att_w <= {rwd[5:0], 26'd0}; end
                8'h20: r_rx <= rwd[17:0];
                8'h21: r_f0 <= rwd;
                8'h22: r_f1 <= rwd;
                8'h24: r_tx <= rwd[8:0];
                8'h25: r_fd <= rwd;
                8'h26: r_tconst <= rwd;
                8'h27: r_iqg <= rwd;
                8'h28: r_iqp <= rwd[15:0];
                8'h29: r_iqdc <= rwd;
                8'h2A: r_eq01 <= rwd;
                8'h2C: r_iqdly <= rwd[8:0];
                8'h43: r_div_pa <= rwd[15:0];
                8'h44: r_div_gps <= rwd[15:0];
                8'h45: r_div_exp <= rwd[15:0];
                8'h46: r_od <= rwd[6:0];
                8'h47: r_gpio_oe <= rwd[18:0];
                8'h48: r_gpio_out <= rwd[18:0];
                8'h4A: r_led <= rwd[3:0];
                8'h50: begin r_bufw <= rwd[15:0]; r_guard <= rwd[23:16]; r_rdlat <= rwd[27:24];
                             r_train <= rwd[28]; r_rdedge <= rwd[29]; end
                8'h51: r_burst <= rwd[10:0];
                8'h52: train_clr <= 1'b1;
                8'h58: if (!fl_busy) begin fl_cmd <= rwd; fl_go <= 1'b1; end
                8'h59: r_faddr <= rwd[23:0];
                8'h5A: begin fl_push <= 1'b1; fl_wd <= rwd; end
                8'h5B: begin r_fdiv <= (rwd[7:0] < 8'd2) ? 8'd2 : rwd[7:0]; r_frel <= rwd[8]; end
                8'h5C: r_funl <= (rwd == 32'h474F4C44);
                default: ;
            endcase
            if (reg_rd && ra == 8'h5A) fl_pop <= fl_rv;
        end
    end

    // =====================================================================
    // Register reads (registered mux, loaded on the read strobe: a read with
    // a side effect (UART, flash data) returns the value before the pop)
    // =====================================================================
    always @(posedge clk100) if (reg_rd) begin
        case (ra)
            8'h00: rrd <= 32'h58515344;                          // "XQSD"
            8'h01: rrd <= 32'h0000_0001;                         // v0.1
            8'h02: rrd <= r_scratch;
            8'h03: rrd <= {4'd0, gflags, 2'd0, fb_alive, dly_cflag, el_err, ref_alive, tcxo_alive,
                           dco_alive, pin_s[1], pin_s[2], pin_s[3], pin_s[4], pin_s[5], pin_s[6],
                           pin_s[7], pin_s[8], pin_s[9], pin_s[10], pin_s[11], pin_s[12],
                           pin_s[13], pin_s[14], pin_s[15], pll_lock};
            8'h04: rrd <= {16'd0, r_hb_cnt};
            8'h05: rrd <= {20'd0, r_hb_ms};
            8'h06: rrd <= {30'd0, s_hb_ok, s_armed};
            8'h07: rrd <= {27'd0, r_txctl};
            8'h08: rrd <= {19'd0, r_txcfg};
            8'h09: rrd <= r_txtim;
            8'h0A: rrd <= {16'd0, s_drop, 2'd0, s_ptt, s_txa, s_rf, s_pst};
            8'h0B: rrd <= {24'd0, s_fault};
            8'h10: rrd <= {23'd0, r_pwr};
            8'h11: rrd <= {14'd0, r_rf};
            8'h12: rrd <= {29'd0, r_adc};
            8'h13: rrd <= {24'd0, dly_cflag, d_pos};
            8'h14: rrd <= r_chk;
            8'h15: rrd <= {chk_s[34], 14'd0, chk_s[33:17]};
            8'h16: rrd <= {15'd0, chk_s[16:0]};
            8'h17: rrd <= {peek_s[29:28], peek_s[27:14], 2'd0, peek_s[13:0]};
            8'h18: rrd <= {adc_busy, 23'd0, adc_rdata[7:0]};
            8'h19, 8'h1A: rrd <= {lo_busy, 31'd0};
            8'h1B: rrd <= {att_busy, 31'd0};
            8'h20: rrd <= {14'd0, r_rx};
            8'h21: rrd <= r_f0;
            8'h22: rrd <= r_f1;
            8'h23: rrd <= drops_s;
            8'h24: rrd <= {23'd0, r_tx};
            8'h25: rrd <= r_fd;
            8'h26: rrd <= r_tconst;
            8'h27: rrd <= r_iqg;
            8'h28: rrd <= {16'd0, r_iqp};
            8'h29: rrd <= r_iqdc;
            8'h2A: rrd <= r_eq01;
            8'h2C: rrd <= {23'd0, r_iqdly};
            8'h2D: rrd <= {16'd0, uf_s};
            8'h30: rrd <= pps160;
            8'h31: rrd <= pps40;
            8'h32: rrd <= gate160;
            8'h33: rrd <= gateref;
            8'h34: rrd <= {gate_seq, pps_seq};
            8'h35: rrd <= ts_pps[63:32];
            8'h36: rrd <= ts_pps[31:0];
            8'h40: rrd <= {21'd0, u0_o, u0_f, u0_v, u0_d};
            8'h41: rrd <= {21'd0, u1_o, u1_f, u1_v, u1_d};
            8'h42: rrd <= {21'd0, u2_o, u2_f, u2_v, u2_d};
            8'h43: rrd <= {16'd0, r_div_pa};
            8'h44: rrd <= {16'd0, r_div_gps};
            8'h45: rrd <= {16'd0, r_div_exp};
            8'h46: rrd <= {17'd0, od_s, 1'b0, r_od};
            8'h47: rrd <= {13'd0, r_gpio_oe};
            8'h48: rrd <= {13'd0, r_gpio_out};
            8'h49: rrd <= {13'd0, gpio_s};
            8'h4A: rrd <= {28'd0, r_led};
            8'h50: rrd <= {2'd0, r_rdedge, r_train, r_rdlat, r_guard, r_bufw};
            8'h51: rrd <= {21'd0, r_burst};
            8'h52: rrd <= {tr_words, tr_first};
            8'h53: rrd <= {14'd0, t_ok, t_act, tr_errs};
            8'h54: rrd <= {(p_left != 0), 7'd0, pos_rx, pos_q, pos_i};
            8'h55: rrd <= {25'd0, g_pos};
            8'h58: rrd <= {fl_busy, fl_ref, s_armed || s_txa, r_funl, 12'd0, 1'b0, fl_rc, 1'b0, fl_wc} ;
            8'h59: rrd <= {8'd0, r_faddr};
            8'h5A: rrd <= fl_rd;
            8'h5B: rrd <= {23'd0, r_frel, r_fdiv};
            8'h5C: rrd <= {31'd0, r_funl};
            default: rrd <= 32'd0;
        endcase
    end
    // pins not used in v0 (no unused-input warnings in the top level)
    wire unused = &{1'b0, PG_V5P6, DBG_UART_RX, TEMP_ALERT_N, rx_valid, safe_s[7:0], band_o, s_path};
endmodule

`default_nettype wire
