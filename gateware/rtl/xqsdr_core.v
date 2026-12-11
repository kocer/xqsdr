// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// xqsdr main board gateware, core. The ports are the FPGA nets of
// hardware/main/nets/*.json (same names and directions), plus the three
// configuration-flash user pins of bank 8 (FPGA_MOSI, FPGA_MISO,
// FPGA_CSSPIN; MCLK goes through USRMCLK). A generated top level connects
// every port by name. gateware/tools/check_ports.py compares the list
// with the nets files.
// Host interface: PROTOCOL.md 4 (GPIF threads, command buffers), 5 (stream
// packets), 8 (register map, 16-bit addresses), 10 (transmit safety).
// Registers 0x0100-0x01FF are gateware specific (gateware/README.md).
`default_nettype none
`timescale 1ns/1ps

module xqsdr_core #(
    parameter GPIF_TRAIN = 1,              // 1: GPIF read training after each reset (0: tests)
    parameter POR_BITS   = 12,             // PLL reset time: 2**POR_BITS oscillator ticks
    parameter [31:0] BUILD_ID = 32'h0,     // SYS_BUILD (git commit), set by the build
    parameter integer CLK_PER_US = 100,    // clk100 clocks per us (DELAY_US)
    parameter integer PTT_TPMS_LONG = 2800,   // xq_ptt timer constants (tests scale them)
    parameter integer PTT_TPMS_SHORT = 2050,
    parameter integer PTT_FAULT_TICKS = 280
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
    output wire HFRX_PRE_ON, HFRX_ATT_CLK, HFRX_ATT_DATA, HFRX_ATT_LE, HFRX_LF_ON,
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
    output wire WBRX_LOOP_SEL, WBRX_WIDE_SEL,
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
    inout  wire EXP_SCL, EXP_SDA, TEMP_SCL, TEMP_SDA,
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
    // LMK00105 OE: constant high after configuration (firmware/NOTES.md 5.1)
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
    // Register bus (clk100)
    // =====================================================================
    wire        c_wr, reg_rd;
    wire [15:0] ra;                     // command address (reads, checks)
    wire [31:0] c_wd;
    // writes one clock after the command strobe (timing of the decode)
    reg         reg_wr = 1'b0;
    reg  [15:0] wa = 0;
    reg  [31:0] rwd = 0;
    // flags of the write data, made in the same stage (wide compares off the
    // decode path: timing)
    reg wd_z3 = 1'b0, wd_z4 = 1'b0, wd_z13 = 1'b0, wd_zero = 1'b0, wd_gold = 1'b0, wd_limt = 1'b0;
    reg [4:0] wd_log = 0;                // one-hot: bits 31:8, 7, 6, 5, 4 not zero
    always @(posedge clk100) begin
        reg_wr <= c_wr; wa <= ra; rwd <= c_wd;
        wd_z3   <= (c_wd[31:3] == 0);
        wd_z4   <= (c_wd[31:4] == 0);
        wd_z13  <= (c_wd[31:13] == 0);
        wd_zero <= (c_wd == 32'd0);
        wd_gold <= (c_wd == 32'h474F4C44);
        wd_limt <= (c_wd == 32'h4C494D54);
        wd_log  <= {|c_wd[31:8], c_wd[7], c_wd[6], c_wd[5], c_wd[4]};
    end
    reg  [31:0] rrd = 0;
    genvar gi;

    // ---- 8.1 system
    reg [31:0] r_scratch = 0;
    reg [2:0]  r_pwr = 0;
    reg [3:0]  r_led = 0;
    // ---- 8.2 time
    reg [63:0] r_tset = 0;
    reg [31:0] tnow_hi = 0, ppst_hi = 0;
    // ---- 8.3 stream
    reg [2:0]  r_sctl = 0;              // RX enable, TX enable, RX at start time
    reg [1:0]  r_fmt = 0;
    reg        r_rawb = 1'b0;
    reg [2:0]  r_rlog = 3'd2;           // RX_DECIM = 2**(rlog + 1)
    reg [2:0]  r_tlog = 3'd3;           // TX_INTERP = 2**(rlog + 1)
    reg [63:0] r_rxst = 0;
    // ---- 8.4 DDC, DUC
    reg [31:0] r_rxftw = 0, r_txftw = 0;
    reg        r_adcsel = 1'b0;
    reg [2:0]  r_rxgain = 0;
    reg [1:0]  r_omode = 0;
    reg [15:0] r_scale = 16'h8000;
    reg [31:0] r_iqgp = 0, r_dc = 0;
    // ---- 8.5 RX RF
    reg        r_rxpath = 1'b0, r_pre = 1'b0, r_if = 1'b0, r_bt = 1'b0, r_adcb = 1'b0;
    reg [2:0]  r_bpf = 0;
    reg [5:0]  r_att = 0;
    reg [3:0]  r_wbarm = 0;
    reg [1:0]  r_lna = 2'b11;
    reg [1:0]  r_loop = 0;              // bit 0 loop-back, bit 1 calibration mode (also during TX)
    reg        r_wide = 1'b0;           // WBRX_WIDE: 1 = wide path, 0 = sub-band bank
    // ---- 8.6 TX RF (latched by the PTT sequencer)
    reg [1:0]  r_txpath = 0;
    reg [3:0]  r_wbtxarm = 0;
    reg        r_wbtxpre = 1'b0;
    reg [2:0]  r_paband = 0;
    // ---- 8.7 LO
    reg [1:0]  r_lo1 = 0, r_lo2 = 0;
    // ---- 8.8 PTT
    reg        hb_tgl = 1'b0, arm_tgl = 1'b0, disarm_tgl = 1'b0, clr_tgl = 1'b0;
    reg [7:0]  r_clr_mask = 0;
    reg [9:0]  r_hb_ms = 10'd1000;
    reg        r_ptt = 1'b0;
    reg [15:0] r_rfdly = 16'd10, r_tot = 16'd300;
    // ---- 8.9 GPS, PA
    reg        r_gpsrst = 1'b0;
    reg [23:0] r_gpsbaud = 24'd9600;
    // ---- gateware registers
    reg [15:0] r_bufw = 16'd8192;
    reg [7:0]  r_guard = 8'd32;
    reg [3:0]  r_rdlat = 4'd5;          // overwritten by the start-up training
    reg        r_train = 1'b0, r_rdedge = 1'b0;
    reg [10:0] r_burst = 11'd1024;
    reg [2:0]  r_adc = 0;               // ADC_OEB low, swap, offset binary
    reg [31:0] r_chk = 0;
    reg        chk_run = 1'b0;
    reg [17:0] r_tap [0:7];
    reg [8:0]  r_iqdly = 0;
    reg [31:0] r_const = 0;
    reg        r_csrc = 1'b0;
    reg [15:0] r_div_pa = 16'd868, r_div_exp = 16'd868;
    reg [5:0]  r_od = 0;
    reg [16:0] r_gpio_oe = 0, r_gpio_out = 0;
    reg [3:0]  r_exp = 0;               // EXP_PWR_EN, EXP_VSYS_EN, EXP_PPS out, EXP_PTT_OUT enable
    // PA drive limits per PA band 1-7 (DAC LSB peak, 8191 = 0 dBFS), hardware
    // clamp on the HF path with the PA (TX_PATH 1, PA_BAND != 0). 0 dBFS
    // drives the PA to 21.5 W; 15 W needs -3.83 dBFS on 30-20 m and -2.08
    // dBFS on 6 m (hardware/sim/system/README.md). Defaults: -3.8 dBFS
    // (5289) for bands 1-6 (only 30-20 m simulated: ASSUMED for the
    // others), -2.1 dBFS (6431) for 6 m. Lower values are always accepted;
    // a higher value needs GW_LIMIT_UNLOCK first and no transmit.
    reg [12:0] r_lim [1:7];
    reg        r_limunl = 1'b0;
    initial begin
        r_lim[1] = 13'd5289; r_lim[2] = 13'd5289; r_lim[3] = 13'd5289; r_lim[4] = 13'd5289;
        r_lim[5] = 13'd5289; r_lim[6] = 13'd5289; r_lim[7] = 13'd6431;
    end
    reg [23:0] r_faddr = 0;
    reg [7:0]  r_fdiv = 8'd4;
    reg        r_frel = 1'b0, r_funl = 1'b0;
    integer ti;
    initial for (ti = 0; ti < 8; ti = ti + 1) r_tap[ti] = (ti == 3) ? 18'h10000 : 18'h0;

    // ---- transmit safety outputs (xq_ptt, osc domain)
    wire armed_o, hb_ok_o, ptt_pa_o, rf_gate_o, tx_active_o, wb_tx_o, en_tx_o, en_mix_o, en_iq_o;
    wire pre_o, plan_ok_o, refused_o;
    wire [1:0] path_o;
    wire [3:0] arm_o;
    wire [2:0] band_o, pst_o;
    wire [7:0] fault_o, offr_o, refr_o;

    // ---- synchronised pins
    wire [15:0] pin_s;
    xq_sync #(.W(16)) u_pins (.clk(clk100), .d({PWR_ST_DC, PG_V5P6, PG_3V3_A, PA_INTLK_IN,
        ~WBRX_BT_FAULT_N, ~TEMP_ALERT_N, ~USBC_INT_N, LO1_LD, LO1_MUX, LO2_LD, LO2_MUX,
        ~EXP_PWR_FAULT_N, ~EXP_PTT_IN_N, EXP_TRIG_IN, FX3_FPGA_MODE, GPS_PPS}), .q(pin_s));
    wire s_dc = pin_s[15], s_pg5v6 = pin_s[14], s_pg3v3a = pin_s[13], s_intlk = pin_s[12];
    wire s_btfault = pin_s[11], s_temp = pin_s[10], s_lo1ld = pin_s[8], s_lo1mux = pin_s[7];
    wire s_lo2ld = pin_s[6], s_lo2mux = pin_s[5], s_permit = pin_s[1];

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
    xq_alive u_al3 (.clk(clk100), .sig(fb_div[3]), .alive(fb_alive));   // GPIF_PCLK_FB: monitor only

    // =====================================================================
    // Command channel and GPIF
    // =====================================================================
    wire        cmd_wr, cmd_space, rsp_valid, rsp_last, rsp_take;
    wire [15:0] cmd_word, rsp_data, cmd_errs;
    wire [15:0] tr_first, tr_words, tr_errs;
    wire gd_loadn, gd_move, gd_dir;
    wire rx_resync, tx_resync;
    wire [6:0] eye_lo, eye_hi, g_pos;
    // start-up read training (commands are blocked while it runs)
    wire t_act, t_ok, t_clr, t_edge, t_dwr;
    wire [3:0] t_lat;
    wire [2:0] t_dcmd;
    xq_gpif_train u_gtr (.clk(clk100), .rst(rst100), .enable(GPIF_TRAIN != 0),
        .tr_first(tr_first), .tr_words(tr_words), .tr_errs(tr_errs), .dly_pos(g_pos),
        .active(t_act), .ok(t_ok),
        .train_clr(t_clr), .lat(t_lat), .edge_sel(t_edge), .dly_cmd(t_dcmd), .dly_wr(t_dwr),
        .eye_lo(eye_lo), .eye_hi(eye_hi));
    reg [15:0] g_bufw = 16'd256;
    reg [3:0]  g_rdlat = 4'd0;
    reg        g_train = 1'b1, g_edge = 1'b0;
    always @(posedge clk100) begin
        g_bufw  <= t_act ? 16'd256 : r_bufw;
        g_rdlat <= t_act ? t_lat : r_rdlat;
        g_train <= r_train || t_act;
        g_edge  <= t_act ? t_edge : r_rdedge;
    end
    wire addr_ok, wr_ok, bus_busy;
    xq_cmd #(.CLK_PER_US(CLK_PER_US)) u_cmd (.clk(clk100), .rst(rst100),
        .cmd_wr(cmd_wr && !t_act), .cmd_word(cmd_word),
        .cmd_space(cmd_space), .rsp_valid(rsp_valid), .rsp_data(rsp_data), .rsp_last(rsp_last),
        .rsp_take(rsp_take), .wr_stb(c_wr), .rd_stb(reg_rd), .addr(ra), .wdata(c_wd),
        .rd_data(rrd), .addr_ok(addr_ok), .wr_ok(wr_ok), .busy(bus_busy), .n_errors(cmd_errs));

    // ---- stream resets: stream enable 0 -> 1, SYS_RESET, clk100 reset
    reg [4:0] rxr_c = 5'h1f, txr_c = 5'h1f;
    reg [1:0] sctl_d = 0;
    always @(posedge clk100) begin
        sctl_d <= r_sctl[1:0];
        if (rst100) begin rxr_c <= 5'h1f; txr_c <= 5'h1f; end
        else begin
            if ((reg_wr && wa == 16'h0005 && (rwd[0] || rwd[1])) || (r_sctl[0] && !sctl_d[0]))
                rxr_c <= 5'h1f;
            else if (rxr_c != 0) rxr_c <= rxr_c - 1'b1;
            if ((reg_wr && wa == 16'h0005 && (rwd[0] || rwd[1])) || (r_sctl[1] && !sctl_d[1]))
                txr_c <= 5'h1f;
            else if (txr_c != 0) txr_c <= txr_c - 1'b1;
        end
    end
    wire        rx_valid, rx_take, tx_wr;
    wire [15:0] rx_word, tx_word;
    wire [11:0] tx_space;
    wire [15:0] dq_o;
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
        .buf_words(g_bufw), .guard(r_guard),
        .rd_lat(g_rdlat), .burst_max(r_burst),
        .train(g_train), .train_clr(train_clr || t_clr), .rd_edge(g_edge),
        .tx_en(r_sctl[1] && txr_c == 5'd0), .t0_resync(rx_resync), .t1_resync(tx_resync),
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

    wire rx_arst = (rxr_c != 0) || !pll_lock;
    wire tx_arst = (txr_c != 0) || !pll_lock;
    reg t_act_q = 1'b0;
    always @(posedge clk100) t_act_q <= t_act;
    assign rx_resync = (rxr_c == 5'd1) || (t_act_q && !t_act);
    assign tx_resync = (txr_c == 5'd1) || (t_act_q && !t_act);

    // =====================================================================
    // ADC domain: capture, time, DDC, raw, packets
    // =====================================================================
    wire dly_cflag;
    wire dly_loadn, dly_move, dly_dir;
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

    // ---- time counter (80 MHz ticks), PROTOCOL.md 5.3. TIME_CTRL: 1 load
    // now, 2 load at the next PPS edge. The DAC domain has its own counter
    // (below) with the same loads.
    wire [65:0] tl_a;
    wire        tl_a_upd;
    reg  [1:0]  tctl_cmd = 0;
    xq_bus_sync #(.W(66)) u_tla (.src_clk(clk100), .src_load(reg_wr && wa == 16'h0014),
        .src_d({rwd[1:0], r_tset}), .dst_clk(clk_adc), .dst_q(tl_a), .dst_upd(tl_a_upd));
    wire pps_a;
    xq_sync u_ppsa (.clk(clk_adc), .d(GPS_PPS), .q(pps_a));
    reg pps_a_d = 1'b0, tl_a_arm = 1'b0;
    always @(posedge clk_adc) pps_a_d <= pps_a;
    wire pps_a_ev = pps_a && !pps_a_d;
    reg [63:0] adc_ts = 0;
    always @(posedge clk_adc) begin
        if (tl_a_upd && tl_a[64]) adc_ts <= tl_a[63:0];
        else if (tl_a_arm && pps_a_ev) adc_ts <= tl_a[63:0];
        else adc_ts <= adc_ts + 1'b1;
        if (tl_a_upd) tl_a_arm <= tl_a[65];
        else if (pps_a_ev) tl_a_arm <= 1'b0;
    end
    // time for register reads: copy every 16 clocks
    reg [3:0] tcp = 0;
    always @(posedge clk_adc) tcp <= tcp + 1'b1;
    wire [63:0] tnow_s;
    xq_bus_sync #(.W(64)) u_tnow (.src_clk(clk_adc), .src_load(tcp == 0), .src_d(adc_ts),
        .dst_clk(clk100), .dst_q(tnow_s), .dst_upd());

    // ---- configuration (quasi-static; a change restarts the stream)
    wire [11:0] rxc;
    xq_sync #(.W(12)) u_rxc (.clk(clk_adc),
        .d({r_sctl[2], r_sctl[0], r_fmt, r_rawb, r_adcsel, r_rxgain, r_rlog}), .q(rxc));
    wire       c_sten = rxc[11], c_en = rxc[10];
    wire [1:0] c_fmt = rxc[9:8];
    wire       c_rawb = rxc[7], c_sel = rxc[6];
    wire [2:0] c_gain = rxc[5:3];
    reg  [2:0] c_rlog = 3'd2;
    always @(posedge clk_adc) c_rlog <= (rxc[2:0] < 3'd2) ? 3'd2 : rxc[2:0];
    wire [31:0] ftw_a;
    xq_bus_sync #(.W(32)) u_fa (.src_clk(clk100), .src_load(reg_wr && wa == 16'h0030), .src_d(rwd),
        .dst_clk(clk_adc), .dst_q(ftw_a), .dst_upd());
    wire [63:0] rxst_a;
    wire [63:0] r_rxst_n = (wa == 16'h0025) ? {r_rxst[63:32], rwd} : {rwd, r_rxst[31:0]};
    xq_bus_sync #(.W(64)) u_sta (.src_clk(clk100), .src_load(reg_wr && (wa == 16'h0025 || wa == 16'h0026)),
        .src_d(r_rxst_n), .dst_clk(clk_adc), .dst_q(rxst_a), .dst_upd());
    // start: enable, and the start time reached (STREAM_CTRL bit 2)
    reg rx_go = 1'b0, st_hit = 1'b0;
    always @(posedge clk_adc) st_hit <= (adc_ts >= rxst_a);   // registered 64-bit compare
    always @(posedge clk_adc) begin
        if (rst_adc || !c_en) rx_go <= 1'b0;
        else if (!c_sten || st_hit) rx_go <= 1'b1;
    end
    wire rst_s;
    xq_rst_sync u_rs (.clk(clk_adc), .arst(rx_arst || !rx_go), .rst(rst_s));

    // ---- DDC (one, PROTOCOL.md 8.4 RX_ADC_SEL)
    wire d_v, d_sat;
    wire signed [15:0] d_i, d_q;
    wire [15:0] ddc_dly;
    xq_ddc u_ddc (.clk(clk_adc), .rst(rst_adc), .x(c_sel ? adc_b : adc_a), .freq(ftw_a),
        .dither(1'b1), .rlog(c_rlog), .gain(c_gain), .out_v(d_v), .out_i(d_i), .out_q(d_q),
        .sat(d_sat), .delay_ticks(ddc_dly));
    // CS16 words: I in the clock of the DDC output, Q in the next clock
    reg        q_pend = 1'b0;
    reg [15:0] q_hold = 0;
    always @(posedge clk_adc) begin
        if (rst_s) q_pend <= 1'b0;
        else begin q_pend <= d_v; q_hold <= d_q; end
    end
    // raw words
    wire        pw_v;
    wire [15:0] pw;
    xq_raw_pack u_pack (.clk(clk_adc), .rst(rst_s || c_fmt == 2'd0), .pack(c_fmt == 2'd2),
        .s(c_rawb ? adc_b : adc_a), .w_v(pw_v), .w(pw));
    wire        sw_v = (c_fmt == 2'd0) ? ((d_v && !rst_s) || q_pend) : pw_v;
    wire [15:0] sw   = (c_fmt == 2'd0) ? (q_pend ? q_hold : d_i) : pw;
    // time stamp delay: ADC capture output to the first word of a packet
    wire [15:0] ts_dly = (c_fmt == 2'd0) ? ddc_dly : (c_fmt == 2'd2) ? 16'd2 : 16'd1;
    // events: ADC over range of the streamed channel, PPS, TX late
    wire ovr_a = (c_fmt == 2'd0) ? (c_sel ? adc_b_or : adc_a_or) : (c_rawb ? adc_b_or : adc_a_or);
    wire late_dac, late_a;
    xq_pulse_sync u_lts (.src_clk(clk_dac_i), .src_pulse(late_dac), .dst_clk(clk_adc), .dst_pulse(late_a));
    wire [15:0] drops;
    wire        pk_v;
    wire [15:0] pk_d;
    wire        pk_take;
    xq_rx_packet #(.AW(13)) u_pkt (.clk(clk_adc), .rst(rst_s), .arst(rx_arst), .fmt(c_fmt),
        .w_v(sw_v), .w(sw), .ts(adc_ts), .ts_delay(ts_dly), .ev_pps(pps_a_ev), .ev_ovr(ovr_a),
        .ev_late(late_a), .drops(drops), .rclk(clk100), .rrst(rst100 || rx_arst),
        .o_valid(pk_v), .o_data(pk_d), .o_take(pk_take));
    // skid FIFO: the GPIF take signal does not reach the FIFO RAM enable in
    // the same clock (timing at 100 MHz)
    wire [3:0] sk_cnt;
    assign pk_take = pk_v && (sk_cnt < 4'd6);
    xq_sfifo #(.W(16), .AW(3)) u_rxsk (.clk(clk100), .rst(rst100 || rx_arst), .wr_en(pk_take),
        .wr_data(pk_d), .full(), .rd_en(rx_take), .rd_data(rx_word), .rd_valid(rx_valid),
        .count(sk_cnt));
    wire [15:0] drops_s, ddc_dly_s;
    xq_sync #(.W(16)) u_drs (.clk(clk100), .d(drops), .q(drops_s));    // slow counter: read twice
    xq_sync #(.W(16)) u_dds (.clk(clk100), .d(ddc_dly), .q(ddc_dly_s));
    wire [2:0] aev_s;                     // ADC over range, A or B (level)
    xq_sync #(.W(2)) u_aev (.clk(clk100), .d({ovr_a, d_sat}), .q(aev_s[1:0]));
    assign aev_s[2] = 1'b0;

    // ADC test-pattern checker
    wire chk_start_a;
    xq_pulse_sync u_chs (.src_clk(clk100), .src_pulse(reg_wr && wa == 16'h010A && rwd[31]),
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
    wire adc_aligned = chk_run && !chk_s[34] && (chk_s[33:0] == 34'd0);

    // =====================================================================
    // DAC domain: time, TX packets, DUC, DAC outputs
    // =====================================================================
    wire rst_dac;
    xq_rst_sync u_rdac (.clk(clk_dac_i), .arst(tx_arst || !r_sctl[1]), .rst(rst_dac));
    // time counter, same loads as the ADC domain (offset: +-2 ticks after a
    // load, the two synchronisers; gateware/README.md)
    wire [65:0] tl_d;
    wire        tl_d_upd;
    xq_bus_sync #(.W(66)) u_tld (.src_clk(clk100), .src_load(reg_wr && wa == 16'h0014),
        .src_d({rwd[1:0], r_tset}), .dst_clk(clk_dac_i), .dst_q(tl_d), .dst_upd(tl_d_upd));
    wire pps_d;
    xq_sync u_ppsd (.clk(clk_dac_i), .d(GPS_PPS), .q(pps_d));
    reg pps_d_d = 1'b0, tl_d_arm = 1'b0, t_ph = 1'b0;
    always @(posedge clk_dac_i) pps_d_d <= pps_d;
    wire pps_d_ev = pps_d && !pps_d_d;
    reg [63:0] t_dac = 0;
    // 64-bit count in two halves (timing at 160 MHz): the carry into the
    // high half is prepared in the clock without a tick (t_ph = 0)
    reg lo_full = 1'b0, t_ld = 1'b0;
    always @(posedge clk_dac_i) begin
        lo_full <= (t_dac[31:0] == 32'hFFFF_FFFF);
        t_ld <= (tl_d_upd && tl_d[64]) || (tl_d_arm && pps_d_ev);   // one clock later (fan-out)
        if (t_ld) begin
            t_dac <= tl_d[63:0]; t_ph <= 1'b0;
        end else begin
            t_ph <= ~t_ph;
            if (t_ph) begin
                t_dac[31:0]  <= t_dac[31:0] + 1'b1;
                t_dac[63:32] <= t_dac[63:32] + {31'd0, lo_full};
            end
        end
        if (tl_d_upd) tl_d_arm <= tl_d[65];
        else if (pps_d_ev) tl_d_arm <= 1'b0;
    end

    wire [35:0] tf_d;
    wire        tf_v, tf_take;
    wire [63:0] tts_d;
    wire        tts_v, tts_take;
    wire [15:0] bad_magic;
    xq_tx_rx #(.AW(11)) u_txp (.clk(clk100), .rst(rst100 || tx_arst), .arst(tx_arst),
        .wr(tx_wr && r_sctl[1]), .word(tx_word), .space(tx_space), .bad_magic(bad_magic),
        .rclk(clk_dac_i), .rd_en(tf_take), .rd_data(tf_d), .rd_valid(tf_v),
        .ts_rd(tts_take), .ts_data(tts_d), .ts_valid(tts_v));
    // settings (quasi-static: change them with the RF drive off)
    wire [7:0] txc;
    xq_sync #(.W(8)) u_txc (.clk(clk_dac_i), .d({rf_gate_o, r_csrc, r_omode, 1'b0, r_tlog}), .q(txc));   // 1+1+2+1+3
    reg  [2:0] t_rlog = 3'd3;           // registered (timing: fan-out into the CIC)
    always @(posedge clk_dac_i) t_rlog <= (txc[2:0] < 3'd3) ? 3'd3 : txc[2:0];
    wire [31:0] ftw_d;
    xq_bus_sync #(.W(32)) u_fd (.src_clk(clk100), .src_load(reg_wr && wa == 16'h0038), .src_d(rwd),
        .dst_clk(clk_dac_i), .dst_q(ftw_d), .dst_upd());
    // gains: gI = TX_SCALE, gQ = TX_SCALE * (1 + gain), ph = TX_SCALE * phase
    wire signed [17:0] gq_c, ph_c;
    wire gq_busy, ph_busy;
    reg  gp_go = 1'b0;
    xq_seqmul u_mq (.clk(clk100), .start(gp_go), .a({1'b0, r_scale}),
        .b(18'sd32768 + {{2{r_iqgp[15]}}, r_iqgp[15:0]}), .p(gq_c), .busy(gq_busy));
    xq_seqmul u_mp (.clk(clk100), .start(gp_go), .a({1'b0, r_scale}),
        .b({{2{r_iqgp[31]}}, r_iqgp[31:16]}), .p(ph_c), .busy(ph_busy));
    wire [53:0] gains_d;
    xq_sync #(.W(54)) u_gn (.clk(clk_dac_i), .d({{2'b00, r_scale}, gq_c, ph_c}), .q(gains_d));
    wire [143:0] taps_c = {r_tap[7], r_tap[6], r_tap[5], r_tap[4], r_tap[3], r_tap[2], r_tap[1], r_tap[0]};
    wire [143:0] taps_d;
    xq_sync #(.W(144)) u_tp (.clk(clk_dac_i), .d(taps_c), .q(taps_d));
    wire [31:0] dc_d, const_d;
    wire [8:0]  iqdly_d;
    xq_sync #(.W(32)) u_dcs (.clk(clk_dac_i), .d(r_dc), .q(dc_d));
    xq_sync #(.W(32)) u_cns (.clk(clk_dac_i), .d(r_const), .q(const_d));
    xq_sync #(.W(9))  u_dls (.clk(clk_dac_i), .d(r_iqdly), .q(iqdly_d));
    // hard limit and interlock mute (TX_PATH 1 with a PA band: the PA path)
    wire [5:0] pb_d;
    xq_sync #(.W(6)) u_pbd (.clk(clk_dac_i), .d({path_o == 2'd1, band_o, PA_INTLK_IN, 1'b0}), .q(pb_d));
    wire       pa_used = pb_d[5] && (pb_d[4:2] != 3'd0);
    wire [90:0] lim_tab;
    xq_sync #(.W(91)) u_lmt (.clk(clk_dac_i), .d({r_lim[7], r_lim[6], r_lim[5], r_lim[4], r_lim[3],
        r_lim[2], r_lim[1]}), .q(lim_tab));
    reg  [12:0] lim_d = 13'd0;
    always @(posedge clk_dac_i)
        if (!pa_used) lim_d <= 13'd8191;
        else case (pb_d[4:2])                    // a mux (no index arithmetic: no DSP)
            3'd1: lim_d <= lim_tab[12:0];   3'd2: lim_d <= lim_tab[25:13];
            3'd3: lim_d <= lim_tab[38:26];  3'd4: lim_d <= lim_tab[51:39];
            3'd5: lim_d <= lim_tab[64:52];  3'd6: lim_d <= lim_tab[77:65];
            default: lim_d <= lim_tab[90:78];
        endcase
    wire       mute_d = pa_used && !pb_d[1];   // two flip-flops from the pin
    wire uflow, duc_run;
    wire [15:0] duc_dly;
    wire [13:0] dac1, dac2;
    xq_duc u_duc (.clk(clk_dac_i), .rst(rst_dac), .rlog(t_rlog), .freq(ftw_d), .dither(1'b1),
        .out_mode(txc[5:4]), .gate(txc[7]), .src_const(txc[6]),
        .const_i(const_d[15:0]), .const_q(const_d[31:16]),
        .gain_i(gains_d[53:36]), .gain_q(gains_d[35:18]), .phase(gains_d[15:0]),
        .taps(taps_d), .i_dly(iqdly_d[2:0]), .q_dly(iqdly_d[6:4]),
        .dc_i(dc_d[13:0]), .dc_q(dc_d[29:16]), .lim(lim_d), .mute(mute_d),
        .s_valid(tf_v), .s_d(tf_d), .s_take(tf_take),
        .ts_valid(tts_v), .ts_data(tts_d), .ts_take(tts_take), .t_now(t_dac),
        .start_lat(duc_dly), .underflow(uflow), .late(late_dac), .running(duc_run),
        .delay_ticks(duc_dly), .dac1(dac1), .dac2(dac2));
    reg [15:0] uf_cnt = 0, late_cnt = 0;
    always @(posedge clk_dac_i) begin
        if (rst_dac) begin uf_cnt <= 0; late_cnt <= 0; end
        else begin
            if (uflow && !(&uf_cnt)) uf_cnt <= uf_cnt + 1'b1;
            if (late_dac && !(&late_cnt)) late_cnt <= late_cnt + 1'b1;
        end
    end
    wire [47:0] txcnt_s;
    xq_sync #(.W(48)) u_ufs (.clk(clk100), .d({duc_dly, late_cnt, uf_cnt}), .q(txcnt_s));
    wire [15:0] uf_s = txcnt_s[15:0], late_s = txcnt_s[31:16], duc_dly_s = txcnt_s[47:32];

    // DAC #1: ODDRX1F (D0 = D1) on clk_dac_i
    wire [13:0] dac1_pad, dac2_pad;
    generate for (gi = 0; gi < 14; gi = gi + 1) begin : g_dac1
        xq_oddr u_o (.clk(clk_dac_i), .d0(dac1[gi]), .d1(dac1[gi]), .q(dac1_pad[gi]));
    end endgenerate
    // DAC #2: data from clk_dac_i, ODDR on clk_dac_q (calibrated phase).
    // TX_IQ_DLY bit 8 selects a falling-edge stage so that the transfer has
    // at least half a period of slack (README).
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
    assign PWR_SYNC_V5P6 = sync_div[5];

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
    // PPS present: an edge in the last 1.5 s; XO error in ppb from the last
    // full PPS second (1 count of 160 MHz = 6.25 ppb)
    reg [15:0] pps_seq_d = 0;
    reg [27:0] pps_age = 28'hFFFFFFF;
    reg [15:0] cal_s = 16'hFFFF;
    reg [26:0] s_cnt = 0;
    reg        pps_ok = 1'b0, was_cal = 1'b0, pps_ev = 1'b0, s_tick = 1'b0;
    reg signed [31:0] xo_ppb = 0, xo_e = 0;
    // registered stages (timing): event, error, scaled error
    always @(posedge clk100) begin
        pps_seq_d <= pps_seq;
        pps_ev    <= (pps_seq != pps_seq_d);
        xo_e      <= $signed(pps160) - 32'sd160000000;
        s_tick    <= (s_cnt == 27'd99999998);
        s_cnt     <= (s_cnt == 27'd99999999 || pps_ev) ? 27'd0 : s_cnt + 1'b1;
    end
    always @(posedge clk100) begin
        if (pps_ev) begin
            pps_age <= 0;
            if (pps_ok) begin xo_ppb <= ((xo_e <<< 4) + (xo_e <<< 3) + xo_e) >>> 2; was_cal <= 1'b1; cal_s <= 0; end
        end else begin
            if (pps_age != 28'hFFFFFFF) pps_age <= pps_age + 1'b1;
            if (s_tick && cal_s != 16'hFFFF) cal_s <= cal_s + 1'b1;
        end
        pps_ok <= (pps_age < 28'd150000000);
    end

    // =====================================================================
    // Transmit safety (internal oscillator), PROTOCOL.md 10
    // =====================================================================
    xq_ptt #(.TPMS_LONG(PTT_TPMS_LONG), .TPMS_SHORT(PTT_TPMS_SHORT), .FAULT_TICKS(PTT_FAULT_TICKS))
        u_ptt (.clk(clk_osc), .hb_tgl(hb_tgl), .arm_tgl(arm_tgl), .disarm_tgl(disarm_tgl),
        .clr_tgl(clr_tgl), .clr_mask(r_clr_mask), .req_host(r_ptt), .path_in(r_txpath),
        .arm_in(r_wbtxarm), .pre_in(r_wbtxpre), .band_in(r_paband), .rf_ms_in(r_rfdly),
        .hb_ms_in(r_hb_ms), .tot_s_in(r_tot),
        .permit_in(FX3_FPGA_MODE), .dc_in(PWR_ST_DC), .intlk_in(PA_INTLK_IN), .lo2_in(LO2_LD),
        .lock_in(pll_lock),
        .armed(armed_o), .hb_ok(hb_ok_o), .ptt_pa(ptt_pa_o), .rf_gate(rf_gate_o),
        .tx_active(tx_active_o), .wb_tx(wb_tx_o), .en_tx(en_tx_o), .en_mix(en_mix_o),
        .en_iq(en_iq_o), .path(path_o), .arm(arm_o), .pre(pre_o), .band(band_o),
        .plan_ok(plan_ok_o), .state(pst_o), .fault(fault_o), .off_reason(offr_o),
        .ref_reason(refr_o), .refused(refused_o));
    wire [36:0] safe_s;
    xq_sync #(.W(37)) u_safe (.clk(clk100),
        .d({armed_o, tx_active_o, rf_gate_o, hb_ok_o, plan_ok_o, refused_o, wb_tx_o, pst_o, path_o,
            fault_o, offr_o, refr_o, 1'b0}), .q(safe_s));
    wire s_armed = safe_s[36], s_txa = safe_s[35], s_rf = safe_s[34], s_hb = safe_s[33];
    wire s_plan = safe_s[32];
    wire [7:0] s_fault = safe_s[24:17], s_offr = safe_s[16:9], s_refr = safe_s[8:1];

    // PTT to the PA: also gated by the interlock pin (no clock in the path)
    assign PA_PTT_N     = ~(ptt_pa_o & PA_INTLK_IN);
    assign PA_INTLK_DRV = 1'b1;            // interlock loop source
    assign EXP_PTT_OUT  = r_exp[3] & tx_active_o;
    assign DAC_SLEEP    = ~tx_active_o;
    assign DAC_IF_SEL   = tx_active_o && (path_o == 2'd2);   // K501: IF_TX to the mixer
    assign DAC_IQ_SEL   = tx_active_o && (path_o == 2'd3);   // K502: I to the ADL5375
    // transmit rails: PTT sequencer only, gated by the DC pin (NOTES 2.1, 2.2)
    assign EN_5V0_TX    = en_tx_o  & PWR_ST_DC;
    assign EN_5V0_TXMIX = en_mix_o & PWR_ST_DC;
    assign EN_5V0_IQ    = en_iq_o  & PWR_ST_DC;
    assign ADCB_SEL     = r_adcb;

    // =====================================================================
    // Power, RF switches, relays
    // =====================================================================
    assign EN_5V0_LNA  = r_pwr[0];
    assign EN_5V0_IF   = r_pwr[1];
    assign EN_5V0_HF   = r_pwr[2];
    assign EXP_PWR_EN  = r_exp[0];
    assign EXP_VSYS_EN = r_exp[1];
    // SKY13418 arm -> V3 V2 V1 = arm - 1 (arm 0: code 0). CHECK the data
    // sheet truth table before the first power-up (README open item).
    function [2:0] sb_code(input [3:0] arm);
        sb_code = (arm == 4'd0) ? 3'd0 : (arm[2:0] - 3'd1);
    endfunction
    wire [2:0] rx_sb = sb_code(r_wbarm);
    wire [2:0] tx_sb = sb_code(arm_o);
    // switch controls on 3V3_A parts: Hi-Z (board pulls) until PG_3V3_A
    // (CONNECTIONS.md 3.2: no control before the switch VDD)
    wire pg = PG_3V3_A;
    assign WBRX_SB_V1  = pg ? rx_sb[0] : 1'bz;
    assign WBRX_SB_V2  = pg ? rx_sb[1] : 1'bz;
    assign WBRX_SB_V3  = pg ? rx_sb[2] : 1'bz;
    assign WBRX_L1_SEL = pg ? r_lna[0] : 1'bz;
    assign WBRX_L2_SEL = pg ? r_lna[1] : 1'bz;
    assign WBRX_IF_SEL = pg ? ~r_if : 1'bz;
    assign WBRX_WIDE_SEL = pg ? r_wide : 1'bz;        // LPF pull-down: bank path
    // TX -> RX loop-back (NOTES 3.9, TIMING.md G10): off while transmitting
    // (PTT or TX rails) unless the calibration mode bit is set; the tap
    // (-33 to -39 dB) would overload the receiver in normal transmit
    wire tx_pwr = tx_active_o || en_tx_o || en_mix_o || en_iq_o;
    assign WBRX_LOOP_SEL = pg ? (r_loop[0] && (r_loop[1] || !tx_pwr)) : 1'bz;
    assign WBTX_SB_V1  = pg ? tx_sb[0] : 1'bz;
    assign WBTX_SB_V2  = pg ? tx_sb[1] : 1'bz;
    assign WBTX_SB_V3  = pg ? tx_sb[2] : 1'bz;
    assign WBTX_MOD_SEL = pg ? (path_o == 2'd3) : 1'bz;  // low: 2 m low-pass (mixer path)
    assign WBTX_PRE_SEL = pg ? pre_o : 1'bz;
    // bias-tee: off during each WB transmit and after a fault
    assign WBRX_BT_EN = r_bt && !wb_tx_o;
    // HF band relays: one at a time
    assign {HFRX_BPF_K6, HFRX_BPF_K5, HFRX_BPF_K4, HFRX_BPF_K3, HFRX_BPF_K2, HFRX_BPF_K1} =
        (r_bpf >= 3'd1 && r_bpf <= 3'd6) ? (6'b1 << (r_bpf - 1'b1)) : 6'b0;
    assign HFRX_LF_ON  = (r_bpf == 3'd7);            // LW/MW arm (one band line at a time)
    assign HFRX_PRE_ON = r_pre;
    assign LO1_CE   = r_lo1[0];
    assign LO1_RFEN = r_lo1[1];
    assign LO2_CE   = r_lo2[0];
    assign LO2_RFEN = r_lo2[1];
    assign ADC_OEB  = r_adc[0];

    // =====================================================================
    // SPI masters
    // =====================================================================
    reg        adc_go = 1'b0, lo_go = 1'b0, att_go = 1'b0, lo_sel = 1'b0, lo_rb = 1'b0;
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
    // MAX2871: 32 bit, MSB first, LE pulse; a word with address 6 also
    // captures MUX (register 6 read-back, MUX = 1100) at each rising clock
    xq_spi u_spi_lo (.clk(clk100), .rst(rst100), .div(8'd8), .start(lo_go), .nbits(6'd32),
        .turn(6'd0), .data(lo_w), .busy(lo_busy), .rdata(), .sclk(lo_clk), .mosi(lo_dat),
        .mosi_oe(), .miso(1'b0), .cs(lo_cs), .le());
    assign LO_SPI_CLK  = lo_clk;
    assign LO_SPI_DATA = lo_dat;
    assign LO1_LE = ~(lo_cs && !lo_sel);   // low while shifting, latch at the rising edge
    assign LO2_LE = ~(lo_cs &&  lo_sel);
    reg lo_clk_d = 1'b0;
    reg [31:0] lo_rb1 = 0, lo_rb2 = 0;
    always @(posedge clk100) begin
        lo_clk_d <= lo_clk;
        if (lo_rb && lo_clk && !lo_clk_d) begin
            if (lo_sel) lo_rb2 <= {lo_rb2[30:0], s_lo2mux};
            else        lo_rb1 <= {lo_rb1[30:0], s_lo1mux};
        end
    end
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
    wire u_push0 = reg_wr && wa == 16'h00A0, u_push1 = reg_wr && wa == 16'h0091;
    wire u_push2 = reg_wr && wa == 16'h0130;
    // pops one clock after the read strobe (the read stage 1 has the byte)
    reg  u_pop0 = 1'b0, u_pop1 = 1'b0, u_pop2 = 1'b0;
    always @(posedge clk100) begin
        u_pop0 <= reg_rd && ra == 16'h00A1;
        u_pop1 <= reg_rd && ra == 16'h0090;
        u_pop2 <= reg_rd && ra == 16'h0130;
    end
    reg  [15:0] div_gps = 16'd10417;
    wire [31:0] div_q;
    wire div_busy;
    reg  div_go = 1'b0, div_wait = 1'b0;
    xq_seqdiv u_div (.clk(clk100), .start(div_go), .num(32'd100000000), .den({8'd0, r_gpsbaud}),
        .q(div_q), .busy(div_busy));
    always @(posedge clk100) begin
        if (div_go) div_wait <= 1'b1;
        else if (div_wait && !div_busy) begin
            div_wait <= 1'b0;
            div_gps <= (div_q > 32'd65535) ? 16'd65535 : (div_q < 32'd8) ? 16'd8 : div_q[15:0];
        end
    end
    xq_uart u_u0 (.clk(clk100), .rst(rst100), .div(r_div_pa), .tx_push(u_push0), .tx_byte(rwd[7:0]),
        .tx_full(u0_f), .rx_pop(u_pop0), .rx_byte(u0_d), .rx_valid(u0_v), .rx_ovf(u0_o),
        .txd(pa_tx), .de(pa_de), .rxd(PA_RS485_RX));
    xq_uart u_u1 (.clk(clk100), .rst(rst100), .div(div_gps), .tx_push(u_push1), .tx_byte(rwd[7:0]),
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

    // open drain: I2C bit-bang (TMP102, HD3SS3220, expansion), GPS reset
    assign TEMP_SCL    = r_od[0] ? 1'b0 : 1'bz;
    assign TEMP_SDA    = r_od[1] ? 1'b0 : 1'bz;
    assign USBC_SCL    = r_od[2] ? 1'b0 : 1'bz;
    assign USBC_SDA    = r_od[3] ? 1'b0 : 1'bz;
    assign EXP_SCL     = r_od[4] ? 1'b0 : 1'bz;
    assign EXP_SDA     = r_od[5] ? 1'b0 : 1'bz;
    assign GPS_RESET_N = r_gpsrst ? 1'b0 : 1'bz;
    wire [6:0] od_s;
    xq_sync #(.W(7)) u_ods (.clk(clk100), .d({GPS_RESET_N, EXP_SDA, EXP_SCL, USBC_SDA, USBC_SCL,
        TEMP_SDA, TEMP_SCL}), .q(od_s));

    wire [16:0] gpio_pad = {EXP_IO16, EXP_IO15, EXP_IO14, EXP_IO13, EXP_IO12,
        EXP_IO11, EXP_IO10, EXP_IO9, EXP_IO8, EXP_IO7, EXP_IO6, EXP_IO5, EXP_IO4, EXP_IO3,
        EXP_IO2, EXP_IO1, EXP_IO0};
    generate for (gi = 0; gi < 17; gi = gi + 1) begin : g_gpio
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
            default: assign EXP_IO16 = e ? o : 1'bz;
        endcase
    end endgenerate
    wire [16:0] gpio_s;
    xq_sync #(.W(17)) u_gpi (.clk(clk100), .d(gpio_pad), .q(gpio_s));

    // EXP PPS output through an inverter on the board: drive low = PPS high
    assign EXP_PPS_N = ~(r_exp[2] & GPS_PPS);

    // LEDs (LED bit 3 = 0): 0 = heartbeat fresh (blinks while armed),
    // 1 = transmit, 2 = PLL locked and FX3 reset released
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
    // PLL dynamic phase and input delay control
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
        end else if (reg_wr && wa == 16'h011B && p_left == 0) begin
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
    // DELAYF: ADC data (0x0109) and GPIF DQ (0x0104). Write: bit 0 = load the
    // start value, bit 1 = one tap up, bit 2 = one tap down.
    wire [6:0] d_pos;
    // delay commands one clock after the decode (timing)
    reg       dw_adc = 1'b0, dw_gp = 1'b0;
    reg [2:0] dc_adc = 0, dc_gp = 0;
    always @(posedge clk100) begin
        dw_adc <= reg_wr && wa == 16'h0109;  dc_adc <= rwd[2:0];
        dw_gp  <= (reg_wr && wa == 16'h0104) || t_dwr;
        dc_gp  <= t_dwr ? t_dcmd : rwd[2:0];
    end
    xq_dly_ctl #(.START(32)) u_dadc (.clk(clk100), .wr(dw_adc), .cmd(dc_adc),
        .loadn(dly_loadn), .move(dly_move), .dir(dly_dir), .pos(d_pos));
    xq_dly_ctl #(.START(16)) u_dgp (.clk(clk100), .wr(dw_gp), .cmd(dc_gp),
        .loadn(gd_loadn), .move(gd_move), .dir(gd_dir), .pos(g_pos));

    // =====================================================================
    // Address decode (command channel causes 1 and 4)
    // =====================================================================
    function a_valid(input [15:0] a);
        begin
            a_valid = 1'b0;
            if (a[15:9] == 0) begin
                if (a[8] == 1'b0) case (a[7:4])
                    4'h0: a_valid = (a[3:0] <= 4'hE);
                    4'h1: a_valid = (a[3:0] <= 4'h7);
                    4'h2: a_valid = (a[3:0] <= 4'hB);
                    4'h3: a_valid = (a[3:0] <= 4'h3) || (a[3:0] >= 4'h8 && a[3:0] <= 4'hC);
                    4'h4: a_valid = (a[3:0] <= 4'hA);
                    4'h5: a_valid = (a[3:0] <= 4'h3);
                    4'h6, 4'h7: a_valid = (a[3:0] <= 4'h3);
                    4'h8: a_valid = (a[3:0] <= 4'h5);
                    4'h9: a_valid = (a[3:0] <= 4'h3);
                    4'hA: a_valid = (a[3:0] <= 4'h2);
                    default: a_valid = 1'b0;
                endcase else case (a[7:4])
                    4'h0: a_valid = (a[3:0] <= 4'h4) || (a[3:0] >= 4'h8 && a[3:0] <= 4'hD);
                    4'h1: a_valid = (a[3:0] <= 4'hB);
                    4'h2: a_valid = (a[3:0] <= 4'h6);
                    4'h3: a_valid = (a[3:0] <= 4'h8);
                    4'h4: a_valid = (a[3:0] <= 4'h4);
                    4'h5: a_valid = (a[3:0] <= 4'h7);
                    default: a_valid = 1'b0;
                endcase
            end
        end
    endfunction
    function a_ro(input [15:0] a);
        case (a)
            16'h0000, 16'h0001, 16'h0002, 16'h0003, 16'h0006, 16'h000A, 16'h000B, 16'h000C,
            16'h000D, 16'h000E, 16'h0010, 16'h0011, 16'h0015, 16'h0016, 16'h0017, 16'h0024,
            16'h0027, 16'h0028, 16'h0029, 16'h002A, 16'h002B, 16'h0061, 16'h0063, 16'h0071,
            16'h0073, 16'h0083, 16'h0090, 16'h0093, 16'h00A1, 16'h00A2, 16'h0103, 16'h010B,
            16'h010C, 16'h010D, 16'h0120, 16'h0121, 16'h0122, 16'h0123, 16'h0124, 16'h0125,
            16'h0126, 16'h0135, 16'h0137: a_ro = 1'b1;
            default: a_ro = 1'b0;
        endcase
    endfunction
    reg addr_ok_r = 1'b0, wr_ok_r = 1'b0;
    // a limit above the current value needs the unlock and no transmit
    reg  [12:0] lim_cur = 0;                     // registered (ra is stable 3 clocks before)
    always @(posedge clk100) lim_cur <= (ra[2:0] == 3'd0) ? 13'd0 : r_lim[ra[2:0]];

    assign addr_ok = addr_ok_r;
    assign wr_ok = wr_ok_r;
    // refused: read-only register, PTT_ARM with a bad key or time-out
    wire arm_ok = (c_wd == 32'd0) ||
                  (c_wd[31:16] == 16'hA55A && c_wd[15:0] >= 16'd100 && c_wd[15:0] <= 16'd1000);
    // two stages (timing): terms, then the result
    reg ro_r = 1'b0, arm_bad_r = 1'b0, lim_rng_r = 1'b0, lim_gt_r = 1'b0, unl_ok_r = 1'b0;
    reg lim_hi_r = 1'b0, wd_hi13_r = 1'b0;
    always @(posedge clk100) begin
        addr_ok_r <= a_valid(ra);
        ro_r      <= a_ro(ra);
        arm_bad_r <= (ra == 16'h0080) && !arm_ok;
        lim_rng_r <= (ra >= 16'h0151 && ra <= 16'h0157);
        lim_hi_r  <= (|c_wd[31:13]) && (lim_cur != 13'h1FFF);   // > 8191: clamps to 8191
        lim_gt_r  <= (c_wd[12:0] > lim_cur);
        unl_ok_r  <= r_limunl && !s_txa && !s_armed;
        wr_ok_r   <= !ro_r && !arm_bad_r &&
                     !(lim_rng_r && (lim_hi_r || (lim_gt_r && !wd_hi13_r)) && !unl_ok_r);
        wd_hi13_r <= |c_wd[31:13];
    end
    reg bus_busy_r = 1'b0;               // registered (timing; the command channel waits 6 clocks first)
    always @(posedge clk100) bus_busy_r <= adc_busy || lo_busy || att_busy || fl_busy || gq_busy || ph_busy;
    assign bus_busy = bus_busy_r;

    // =====================================================================
    // SYS_ERROR (W1C). Bits 2-5, 10, 11 and 3 come from the PTT block (its
    // latched faults, cleared there); 13 = PLL unlock during TX, 14 = TX
    // PERMIT lost during TX (gateware specific).
    // =====================================================================
    reg [15:0] e_lat = 0;           // locally latched bits
    reg [15:0] drops_d = 0, uf_d = 0, late_d = 0, cerr_d = 0;
    reg [31:0] bt_flt_t = 0;
    wire [15:0] e_ptt = {1'b0, s_fault[6], s_fault[7], 1'b0, s_fault[4], s_fault[3], 1'b0, 1'b0,
                         1'b0, 1'b0, s_fault[2], s_fault[1], s_fault[5], s_fault[0], 1'b0, 1'b0};
    wire [15:0] sys_err = e_lat | e_ptt;
    // W1C mask to the PTT block fault bits
    function [7:0] ptt_mask(input [31:0] w);
        ptt_mask = {w[13], w[14], w[3], w[11], w[10], w[5], w[4], w[2]};
    endfunction

    // =====================================================================
    // Register writes
    // =====================================================================
    reg t_act_d = 1'b0, rf_rst = 1'b0;
    always @(posedge clk100) begin
        adc_go <= 1'b0; lo_go <= 1'b0; att_go <= 1'b0; fl_go <= 1'b0; fl_push <= 1'b0;
        fl_pop <= 1'b0; train_clr <= 1'b0; gp_go <= 1'b0; div_go <= 1'b0;
        t_act_d <= t_act;
        drops_d <= drops_s; uf_d <= uf_s; late_d <= late_s; cerr_d <= cmd_errs;
        if (!lo_busy) lo_rb <= 1'b0;
        if (rst100) begin
            r_sctl <= 0; r_ptt <= 1'b0; r_loop <= 0; r_bt <= 1'b0; r_od <= 0; r_gpio_oe <= 0;
            r_funl <= 1'b0; r_gpsrst <= 1'b0; e_lat <= 0;
            gp_go <= 1'b1;
        end else begin
            if (t_act_d && !t_act && t_ok) begin r_rdlat <= t_lat; r_rdedge <= t_edge; end
            // latched errors
            if (drops_s != drops_d) e_lat[0] <= 1'b1;
            if (uf_s != uf_d)       e_lat[1] <= 1'b1;
            if (late_s != late_d)   e_lat[12] <= 1'b1;
            if (cmd_errs != cerr_d) e_lat[8] <= 1'b1;
            if (aev_s[1])           e_lat[7] <= 1'b1;
            // bias-tee fault for more than 100 us: off and latched
            if (s_btfault && r_bt) begin
                if (bt_flt_t == 32'd10000) begin r_bt <= 1'b0; e_lat[6] <= 1'b1; end
                else bt_flt_t <= bt_flt_t + 1'b1;
            end else bt_flt_t <= 0;
            if (reg_wr) case (wa)
                // 8.1
                16'h0004: r_scratch <= rwd;
                16'h0005: ;                      // SYS_RESET bit 2: one clock later (rf_rst)
                16'h0007: begin
                    e_lat <= e_lat & ~rwd[15:0];
                    r_clr_mask <= ptt_mask(rwd); clr_tgl <= ~clr_tgl;
                end
                16'h0008: r_pwr <= rwd[2:0];
                16'h0009: r_led <= rwd[3:0];
                // 8.2
                16'h0012: r_tset[31:0]  <= rwd;
                16'h0013: r_tset[63:32] <= rwd;
                // 8.3
                16'h0020: r_sctl <= rwd[2:0];
                16'h0021: begin r_fmt <= (rwd[1:0] == 2'd3) ? 2'd0 : rwd[1:0]; r_rawb <= rwd[4]; end
                16'h0022: r_rlog <= wd_log[4] ? 3'd7 : wd_log[3] ? 3'd6 : wd_log[2] ? 3'd5 :
                                    wd_log[1] ? 3'd4 : wd_log[0] ? 3'd3 : 3'd2;
                16'h0023: r_tlog <= wd_log[4] ? 3'd7 : wd_log[3] ? 3'd6 : wd_log[2] ? 3'd5 :
                                    wd_log[1] ? 3'd4 : 3'd3;
                16'h0025: r_rxst[31:0]  <= rwd;
                16'h0026: r_rxst[63:32] <= rwd;
                // 8.4
                16'h0030: r_rxftw <= rwd;
                16'h0031: r_adcsel <= rwd[0];
                16'h0032: r_rxgain <= rwd[2:0];
                16'h0033: if (!adc_busy) begin
                    adc_go <= 1'b1; adc_rd <= rwd[23];
                    adc_w <= {rwd[23], 2'b00, rwd[20:8], rwd[7:0], 8'd0};
                end
                16'h0038: r_txftw <= rwd;
                16'h0039: r_omode <= (rwd[1:0] == 2'd3) ? 2'd0 : rwd[1:0];
                16'h003A: begin r_scale <= rwd[15:0]; gp_go <= 1'b1; end
                16'h003B: begin r_iqgp <= rwd; gp_go <= 1'b1; end
                16'h003C: r_dc <= rwd;
                // 8.5
                16'h0040: r_rxpath <= rwd[0];
                16'h0041: r_bpf <= wd_z3 ? rwd[2:0] : 3'd0;            // 7 = LW/MW
                16'h0042: if (!att_busy) begin
                    r_att <= rwd[5:0]; att_go <= 1'b1; att_w <= {rwd[5:0], 26'd0};
                end
                16'h0043: r_pre <= rwd[0];
                16'h0044: r_wbarm <= (wd_z4 && rwd[3:0] <= 4'd8) ? rwd[3:0] : 4'd0;
                16'h0045: r_lna <= rwd[1:0];
                16'h0046: r_if <= rwd[0];
                16'h0047: r_bt <= rwd[0] && !s_btfault;
                16'h0048: r_adcb <= rwd[0];
                16'h0049: r_loop <= rwd[1:0];
                16'h004A: r_wide <= rwd[0];
                // 8.6
                16'h0050: r_txpath <= rwd[1:0];
                16'h0051: r_wbtxarm <= (wd_z4 && rwd[3:0] <= 4'd8) ? rwd[3:0] : 4'd0;
                16'h0052: r_wbtxpre <= rwd[0];
                16'h0053: r_paband <= rwd[2:0];
                // 8.7
                16'h0060: r_lo1 <= rwd[1:0];
                16'h0070: r_lo2 <= rwd[1:0];
                16'h0062, 16'h0072: if (!lo_busy) begin
                    lo_go <= 1'b1; lo_sel <= wa[4]; lo_w <= rwd; lo_rb <= (rwd[2:0] == 3'd6);
                end
                // 8.8
                16'h0080: if (wd_zero) disarm_tgl <= ~disarm_tgl;
                          else begin r_hb_ms <= rwd[9:0]; arm_tgl <= ~arm_tgl; end
                16'h0081: hb_tgl <= ~hb_tgl;
                16'h0082: r_ptt <= rwd[0];
                16'h0084: r_rfdly <= rwd[15:0];
                16'h0085: r_tot <= rwd[15:0];
                // 8.9
                16'h0092: begin r_gpsrst <= rwd[0]; r_gpsbaud <= rwd[31:8]; div_go <= (rwd[31:8] != 0); end
                // gateware
                16'h0100: begin r_bufw <= rwd[15:0]; r_guard <= rwd[23:16]; r_rdlat <= rwd[27:24];
                                r_train <= rwd[28]; r_rdedge <= rwd[29]; end
                16'h0101: r_burst <= rwd[10:0];
                16'h0102: train_clr <= 1'b1;
                16'h0108: r_adc <= rwd[2:0];
                16'h010A: begin r_chk <= {1'b0, rwd[30:0]}; chk_run <= rwd[31]; end
                16'h0110, 16'h0111, 16'h0112, 16'h0113, 16'h0114, 16'h0115, 16'h0116, 16'h0117:
                    r_tap[wa[2:0]] <= rwd[17:0];
                16'h0118: r_iqdly <= rwd[8:0];
                16'h0119: r_const <= rwd;
                16'h011A: r_csrc <= rwd[0];
                16'h0131: r_div_exp <= rwd[15:0];
                16'h0132: r_od <= rwd[5:0];
                16'h0133: r_gpio_oe <= rwd[16:0];
                16'h0134: r_gpio_out <= rwd[16:0];
                16'h0136: r_exp <= rwd[3:0];
                16'h0138: r_div_pa <= rwd[15:0];
                16'h0140: if (!fl_busy) begin fl_cmd <= rwd; fl_go <= 1'b1; end
                16'h0141: r_faddr <= rwd[23:0];
                16'h0142: begin fl_push <= 1'b1; fl_wd <= rwd; end
                16'h0143: begin r_fdiv <= (rwd[7:0] < 8'd2) ? 8'd2 : rwd[7:0]; r_frel <= rwd[8]; end
                16'h0144: r_funl <= wd_gold;
                16'h0150: r_limunl <= wd_limt;                         // "LIMT"
                16'h0151, 16'h0152, 16'h0153, 16'h0154, 16'h0155, 16'h0156, 16'h0157: begin
                    r_lim[wa[2:0]] <= wd_z13 ? rwd[12:0] : 13'd8191;
                    r_limunl <= 1'b0;                              // one write per unlock
                end
                default: ;
            endcase
            if (reg_rd && ra == 16'h0142) fl_pop <= fl_rv;
            // SYS_RESET bit 2: RF control registers to the reset values
            rf_rst <= reg_wr && wa == 16'h0005 && rwd[2];
            if (rf_rst) begin
                r_bpf <= 0; r_att <= 0; r_pre <= 1'b0; r_wbarm <= 0; r_lna <= 2'b11; r_if <= 1'b0;
                r_bt <= 1'b0; r_adcb <= 1'b0; r_loop <= 0; r_wide <= 1'b0; r_rxpath <= 1'b0; r_pwr <= 0;
                r_lo1 <= 0; r_lo2 <= 0; r_txpath <= 0; r_wbtxarm <= 0; r_wbtxpre <= 1'b0;
                r_paband <= 0; r_ptt <= 1'b0;
            end
            if (reg_rd && ra == 16'h0010) tnow_hi <= tnow_s[63:32];
            if (reg_rd && ra == 16'h0015) ppst_hi <= ts_pps[63:32];
        end
    end

    // =====================================================================
    // Register reads: two stages (page mux, then page select). Read data is
    // valid 2 clocks after the read strobe; reads with side effects (UART,
    // flash data, TIME_NOW_LO) return the value before the side effect.
    // =====================================================================
    reg [31:0] pg0 = 0, pg1 = 0, pg2 = 0, pg3 = 0, pg4 = 0, pg5 = 0, pg6 = 0, pg8 = 0, pg9 = 0;
    reg [31:0] pgx0 = 0, pgx1 = 0, pgx2 = 0, pgx3 = 0, pgx4 = 0, pgx5 = 0;
    reg [4:0]  rpage = 0;
    reg        rd1 = 1'b0;
    wire [3:0] a4 = ra[3:0];
    wire [15:0] sys_status = {2'b00, 1'b0, s_intlk, pps_ok, pps_ok, s_temp, s_btfault, s_lo2ld,
                              s_lo1ld, s_dc, s_pg3v3a, s_pg5v6, 1'b1, adc_aligned, pll_lock};
    always @(posedge clk100) begin
        rd1 <= reg_rd;
        if (reg_rd) begin
            rpage <= {ra[8], ra[7:4]};
            case (a4)                                            // 0x000x
                4'h0: pg0 <= 32'h58515344;                       // "XQSD"
                4'h1: pg0 <= 32'h0001_0000;                      // 1.0.0
                4'h2: pg0 <= BUILD_ID;
                4'h3: pg0 <= 32'h0000_00FF;                      // DDC DUC RAW16 RAW14P TS GPS IQ PA
                4'h4: pg0 <= r_scratch;
                4'h6: pg0 <= {16'd0, sys_status};
                4'h7: pg0 <= {16'd0, sys_err};
                4'h8: pg0 <= {29'd0, r_pwr};
                4'h9: pg0 <= {28'd0, r_led};
                4'hA: pg0 <= 32'd0;                              // TEMP: not read by the gateware (bit 31 = 0)
                4'hB: pg0 <= xo_ppb;
                4'hC: pg0 <= {cal_s, 14'd0, was_cal && !pps_ok, pps_ok};
                4'hD: pg0 <= {16'd0, ddc_dly_s};
                4'hE: pg0 <= {16'd0, duc_dly_s};
                default: pg0 <= 32'd0;
            endcase
            case (a4)                                            // 0x001x
                4'h0: pg1 <= tnow_s[31:0];
                4'h1: pg1 <= tnow_hi;
                4'h2: pg1 <= r_tset[31:0];
                4'h3: pg1 <= r_tset[63:32];
                4'h5: pg1 <= ts_pps[31:0];
                4'h6: pg1 <= ppst_hi;
                4'h7: pg1 <= {16'd0, pps_seq};
                default: pg1 <= 32'd0;
            endcase
            case (a4)                                            // 0x002x
                4'h0: pg2 <= {29'd0, r_sctl};
                4'h1: pg2 <= {27'd0, r_rawb, 2'd0, r_fmt};
                4'h2: pg2 <= 32'd2 << r_rlog;
                4'h3: pg2 <= 32'd2 << r_tlog;
                4'h4: pg2 <= 32'd16384;
                4'h5: pg2 <= r_rxst[31:0];
                4'h6: pg2 <= r_rxst[63:32];
                4'h7: pg2 <= {16'd0, drops_s};
                4'h8: pg2 <= {16'd0, uf_s};
                4'h9: pg2 <= 32'h0000_01F8;
                4'hA: pg2 <= 32'h0000_01F0;
                4'hB: pg2 <= {16'd0, late_s};
                default: pg2 <= 32'd0;
            endcase
            case (a4)                                            // 0x003x
                4'h0: pg3 <= r_rxftw;
                4'h1: pg3 <= {31'd0, r_adcsel};
                4'h2: pg3 <= {29'd0, r_rxgain};
                4'h3: pg3 <= {adc_busy, 23'd0, adc_rdata[7:0]};
                4'h8: pg3 <= r_txftw;
                4'h9: pg3 <= {30'd0, r_omode};
                4'hA: pg3 <= {16'd0, r_scale};
                4'hB: pg3 <= r_iqgp;
                4'hC: pg3 <= r_dc;
                default: pg3 <= 32'd0;
            endcase
            case (a4)                                            // 0x004x
                4'h0: pg4 <= {31'd0, r_rxpath};
                4'h1: pg4 <= {29'd0, r_bpf};
                4'h2: pg4 <= {att_busy, 25'd0, r_att};
                4'h3: pg4 <= {31'd0, r_pre};
                4'h4: pg4 <= {28'd0, r_wbarm};
                4'h5: pg4 <= {30'd0, r_lna};
                4'h6: pg4 <= {31'd0, r_if};
                4'h7: pg4 <= {31'd0, r_bt};
                4'h8: pg4 <= {31'd0, r_adcb};
                4'h9: pg4 <= {30'd0, r_loop};
                4'hA: pg4 <= {31'd0, r_wide};
                default: pg4 <= 32'd0;
            endcase
            case (a4)                                            // 0x005x
                4'h0: pg5 <= {30'd0, r_txpath};
                4'h1: pg5 <= {28'd0, r_wbtxarm};
                4'h2: pg5 <= {31'd0, r_wbtxpre};
                4'h3: pg5 <= {29'd0, r_paband};
                default: pg5 <= 32'd0;
            endcase
            case ({ra[4], a4})                                   // 0x006x, 0x007x
                5'h00: pg6 <= {30'd0, r_lo1};
                5'h01: pg6 <= {29'd0, lo_busy && !lo_sel, s_lo1mux, s_lo1ld};
                5'h03: pg6 <= lo_rb1;
                5'h10: pg6 <= {30'd0, r_lo2};
                5'h11: pg6 <= {29'd0, lo_busy && lo_sel, s_lo2mux, s_lo2ld};
                5'h13: pg6 <= lo_rb2;
                default: pg6 <= 32'd0;
            endcase
            case (a4)                                            // 0x008x
                4'h2: pg8 <= {31'd0, r_ptt};
                4'h3: pg8 <= {8'd0, s_refr, s_offr, s_plan, s_hb, s_intlk, s_dc, s_permit,
                              s_rf, s_txa, s_armed};
                4'h4: pg8 <= {16'd0, r_rfdly};
                4'h5: pg8 <= {16'd0, r_tot};
                default: pg8 <= 32'd0;
            endcase
            case ({ra[5], a4})                                   // 0x009x, 0x00Ax
                5'h00: pg9 <= {23'd0, u1_v, u1_d};
                5'h02: pg9 <= {r_gpsbaud, 7'd0, r_gpsrst};
                5'h03: pg9 <= {16'd0, 7'd0, u1_v, 7'd0, pps_ok};
                5'h11: pg9 <= {23'd0, u0_v, u0_d};
                5'h12: pg9 <= {30'd0, 1'b0, 1'b0};               // PA link: protocol open (13.4)
                default: pg9 <= 32'd0;
            endcase
            case (a4)                                            // 0x010x
                4'h0: pgx0 <= {2'd0, r_rdedge, r_train, r_rdlat, r_guard, r_bufw};
                4'h1: pgx0 <= {21'd0, r_burst};
                4'h2: pgx0 <= {tr_words, tr_first};
                4'h3: pgx0 <= {13'd0, el_err, t_ok, t_act, tr_errs};
                4'h4: pgx0 <= {9'd0, eye_hi, 1'b0, eye_lo, 1'b0, g_pos};
                4'h8: pgx0 <= {29'd0, r_adc};
                4'h9: pgx0 <= {24'd0, dly_cflag, d_pos};
                4'hA: pgx0 <= {chk_run, r_chk[30:0]};
                4'hB: pgx0 <= {chk_s[34], 14'd0, chk_s[33:17]};
                4'hC: pgx0 <= {15'd0, chk_s[16:0]};
                4'hD: pgx0 <= {peek_s[29:28], peek_s[27:14], 2'd0, peek_s[13:0]};
                default: pgx0 <= 32'd0;
            endcase
            case (a4)                                            // 0x011x
                4'h0, 4'h1, 4'h2, 4'h3, 4'h4, 4'h5, 4'h6, 4'h7:
                       pgx1 <= {{14{r_tap[a4[2:0]][17]}}, r_tap[a4[2:0]]};
                4'h8: pgx1 <= {23'd0, r_iqdly};
                4'h9: pgx1 <= r_const;
                4'hA: pgx1 <= {31'd0, r_csrc};
                4'hB: pgx1 <= {(p_left != 0), 7'd0, pos_rx, pos_q, pos_i};
                default: pgx1 <= 32'd0;
            endcase
            case (a4)                                            // 0x012x
                4'h0: pgx2 <= pps160;
                4'h1: pgx2 <= pps40;
                4'h2: pgx2 <= gate160;
                4'h3: pgx2 <= gateref;
                4'h4: pgx2 <= {gate_seq, pps_seq};
                4'h5: pgx2 <= {16'd0, bad_magic};
                4'h6: pgx2 <= {16'd0, cmd_errs};
                default: pgx2 <= 32'd0;
            endcase
            case (a4)                                            // 0x013x
                4'h0: pgx3 <= {21'd0, u2_o, u2_f, u2_v, u2_d};
                4'h1: pgx3 <= {16'd0, r_div_exp};
                4'h2: pgx3 <= {18'd0, od_s, 1'b0, r_od};
                4'h3: pgx3 <= {15'd0, r_gpio_oe};
                4'h4: pgx3 <= {15'd0, r_gpio_out};
                4'h5: pgx3 <= {15'd0, gpio_s};
                4'h6: pgx3 <= {28'd0, r_exp};
                4'h7: pgx3 <= {20'd0, pin_s[4], pin_s[3], pin_s[2], u0_o, u1_o, gflags,
                               fb_alive, ref_alive, tcxo_alive, dco_alive};
                4'h8: pgx3 <= {16'd0, r_div_pa};
                default: pgx3 <= 32'd0;
            endcase
            case (a4)                                            // 0x014x
                4'h0: pgx4 <= {fl_busy, fl_ref, s_armed || s_txa, r_funl, 12'd0, 1'b0, fl_rc, 1'b0, fl_wc};
                4'h1: pgx4 <= {8'd0, r_faddr};
                4'h2: pgx4 <= fl_rd;
                4'h3: pgx4 <= {23'd0, r_frel, r_fdiv};
                4'h4: pgx4 <= {31'd0, r_funl};
                default: pgx4 <= 32'd0;
            endcase
        end
        if (reg_rd) case (a4)                                // 0x015x
            4'h0: pgx5 <= {31'd0, r_limunl};
            4'h1, 4'h2, 4'h3, 4'h4, 4'h5, 4'h6, 4'h7: pgx5 <= {19'd0, r_lim[a4[2:0]]};
            default: pgx5 <= 32'd0;
        endcase
        if (rd1) case (rpage)
            5'h00: rrd <= pg0;   5'h01: rrd <= pg1;   5'h02: rrd <= pg2;   5'h03: rrd <= pg3;
            5'h04: rrd <= pg4;   5'h05: rrd <= pg5;   5'h06, 5'h07: rrd <= pg6;
            5'h08: rrd <= pg8;   5'h09, 5'h0A: rrd <= pg9;
            5'h10: rrd <= pgx0;  5'h11: rrd <= pgx1;  5'h12: rrd <= pgx2;  5'h13: rrd <= pgx3;
            5'h14: rrd <= pgx4;  5'h15: rrd <= pgx5;
            default: rrd <= 32'd0;
        endcase
    end
    // pins not used (no unused-input warnings in the top level)
    wire unused = &{1'b0, DBG_UART_RX, EXP_TRIG_IN, EXP_PTT_IN_N, EXP_PWR_FAULT_N, USBC_INT_N,
                    clk100_rx, safe_s[31:25], safe_s[0], band_o, arm_o, duc_run, d_sat, aev_s,
                    u0_f, u1_f, u1_o, u2_f, refused_o};
endmodule

`default_nettype wire
