// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// FX3 GPIF II synchronous slave FIFO master, 16 bit, PCLK = 100 MHz from
// the FPGA (AN65974; hardware/TIMING.md 4.3, rules G3-G6).
//
// Threads (A1:A0) and flags (FX3 GPIF configuration, firmware must match):
//   0  FPGA -> host  RX stream     FLAGA = thread 0 DMA ready
//   1  host -> FPGA  TX stream     FLAGB = thread 1 DMA ready
//   2  host -> FPGA  commands      FLAGC = thread 2 DMA ready
//   3  FPGA -> host  responses     FLAGD = thread 3 DMA ready
//   Flag polarity: high = ready (parameter FLAG_LOW inverts all four).
//
// I/O (rule G3, G4): PCLK = ODDRX1F(1, 0). Every output is an ODDRX1F
// with D0 = previous value, D1 = new value, so it changes at the falling
// edge of clk100, in the middle of the PCLK low time. DQ inputs: DELAYF +
// IDDRX1F on clk100 (TIMING.md G4 planned IFS1P3DX on a second clock;
// nextpnr allows one IOLOGIC clock per pin, and DQ is bidirectional). The
// delay, the capture edge and the read latency rd_lat (SLRD# decision to
// data) are found by training with a known pattern.
//
// Flags (rule G5): two flip-flops in clk100, so they are late and their
// exact latency is not known. The design does not depend on it:
//  - Stream threads 0 and 1 move whole FX3 DMA buffers: the master counts
//    the words of the buffer (buf_words) and stops at the end of each
//    buffer. After a buffer end it ignores the flag of that thread for
//    `guard` clocks (FX3 tFAD 3 cycles + 2 synchroniser + output pipeline
//    + margin). No watermark flag is necessary. Host rule: TX transfers
//    are whole buffers (pad the last one).
//  - Command thread 2: one word per read, then `guard` clocks before the
//    flag is used again (commands are short packets).
//  - Response thread 3: each batch of responses ends with PKTEND# on its
//    last word (short packet), then `guard` clocks.
// Turn-around (rule G6): DQ drivers off two cycles before SLOE# goes low;
// after SLOE# goes high, four idle cycles before DQ is driven.
`default_nettype none
`timescale 1ns/1ps

module xq_gpif #(
    parameter FLAG_LOW = 0
) (
    input  wire        clk,          // clk100
    input  wire        rst,          // clk100 domain
    // pads
    output wire        pclk_o,
    output wire        slcs_n_o,
    output wire        slwr_n_o,
    output wire        slrd_n_o,
    output wire        sloe_n_o,
    output wire        pktend_n_o,
    output wire [1:0]  a_o,
    output wire [15:0] dq_o,
    output reg         dq_oe = 1'b0,
    input  wire [15:0] dq_i,
    input  wire [3:0]  flag_i,       // {D, C, B, A} pads
    // configuration
    input  wire [15:0] buf_words,    // FX3 DMA buffer size in 16-bit words
    input  wire [7:0]  guard,
    input  wire [3:0]  rd_lat,
    input  wire [10:0] burst_max,
    input  wire        train,        // thread 1 data to the training checker
    input  wire        train_clr,    // pulse: clear the training counters
    input  wire        rd_edge,      // DQ capture: 0 rising, 1 falling edge
    input  wire        tx_en,        // read thread 1 only when the TX stream is on
    input  wire        t0_resync,    // pulse: a new FX3 buffer starts (stream reset)
    input  wire        t1_resync,
    input  wire        dly_loadn,    // DQ input delay control (DELAYF)
    input  wire        dly_move,
    input  wire        dly_dir,
    // RX stream (first-word-fall-through)
    input  wire        rx_valid,
    input  wire [15:0] rx_data,
    output wire        rx_take,
    // TX stream
    output reg         tx_wr = 1'b0,
    output reg  [15:0] tx_word = 0,
    input  wire [11:0] tx_space,     // 16-bit words that the sink can take
    // commands in
    output reg         cmd_wr = 1'b0,
    output reg  [15:0] cmd_word = 0,
    input  wire        cmd_space,    // at least one word of space
    // responses out (first-word-fall-through)
    input  wire        rsp_valid,
    input  wire [15:0] rsp_data,
    input  wire        rsp_last,     // rsp_data is the last word available
    output wire        rsp_take,
    // status
    output wire [3:0]  flags,
    output reg  [15:0] train_first = 0,
    output reg  [15:0] train_words = 0,
    output reg  [15:0] train_errs = 0,
    output reg         elastic_err = 1'b0   // unused (always 0), kept for the register map
);
    // ---------------- output registers and ODDR
    reg        cs_n = 1'b1, wr_n = 1'b1, rd_n = 1'b1, oe_n = 1'b1, pe_n = 1'b1;
    reg [1:0]  addr = 2'd0;
    reg [15:0] dout = 0;
    reg        p_cs_n = 1'b1, p_wr_n = 1'b1, p_rd_n = 1'b1, p_oe_n = 1'b1, p_pe_n = 1'b1;
    reg [1:0]  p_addr = 2'd0;
    reg [15:0] p_dout = 0;
    always @(posedge clk) begin
        p_cs_n <= cs_n; p_wr_n <= wr_n; p_rd_n <= rd_n; p_oe_n <= oe_n; p_pe_n <= pe_n;
        p_addr <= addr; p_dout <= dout;
    end
    xq_oddr u_pclk (.clk(clk), .d0(1'b1), .d1(1'b0), .q(pclk_o));
    xq_oddr u_cs   (.clk(clk), .d0(p_cs_n), .d1(cs_n), .q(slcs_n_o));
    xq_oddr u_wr   (.clk(clk), .d0(p_wr_n), .d1(wr_n), .q(slwr_n_o));
    xq_oddr u_rd   (.clk(clk), .d0(p_rd_n), .d1(rd_n), .q(slrd_n_o));
    xq_oddr u_oe   (.clk(clk), .d0(p_oe_n), .d1(oe_n), .q(sloe_n_o));
    xq_oddr u_pe   (.clk(clk), .d0(p_pe_n), .d1(pe_n), .q(pktend_n_o));
    genvar gi;
    generate for (gi = 0; gi < 2; gi = gi + 1) begin : g_a
        xq_oddr u_a (.clk(clk), .d0(p_addr[gi]), .d1(addr[gi]), .q(a_o[gi]));
    end endgenerate
    generate for (gi = 0; gi < 16; gi = gi + 1) begin : g_dq
        xq_oddr u_d (.clk(clk), .d0(p_dout[gi]), .d1(dout[gi]), .q(dq_o[gi]));
    end endgenerate

    // ---------------- DQ input: DELAYF + IDDRX1F on clk100 (one IOLOGIC
    // clock per bidirectional pin: the ODDR outputs and the input register
    // share clk100). The read window (TIMING.md 4.3: 13.65-15.45 ns after
    // the PCLK-launching edge) is moved onto a capture edge by the trained
    // delay (dly_*) and the edge select rd_edge (0: rising, 1: falling).
    wire [15:0] q_r, q_f;
    generate for (gi = 0; gi < 16; gi = gi + 1) begin : g_di
        wire dl;
        xq_idelay #(.DEL_VALUE(16)) u_d (.a(dq_i[gi]), .loadn(dly_loadn), .move(dly_move),
            .direction(dly_dir), .z(dl), .cflag());
        xq_iddr u_i (.clk(clk), .d(dl), .q0(q_r[gi]), .q1(q_f[gi]));
    end endgenerate
    reg [15:0] din_r = 0;
    always @(posedge clk) din_r <= rd_edge ? q_f : q_r;
    always @(posedge clk) elastic_err <= 1'b0;
    wire [15:0] din = din_r;        // DQ in clk100, fixed latency (rd_lat)

    // ---------------- flags: two flip-flops (rule G5)
    wire [3:0] fl_s;
    xq_sync #(.W(4)) u_fl (.clk(clk), .d(FLAG_LOW ? ~flag_i : flag_i), .q(fl_s));
    assign flags = fl_s;
    reg [7:0] gd0 = 0, gd1 = 0, gd2 = 0, gd3 = 0;     // guard counters
    wire ok0 = fl_s[0] && (gd0 == 0);
    wire ok1 = fl_s[1] && (gd1 == 0);
    wire ok2 = fl_s[2] && (gd2 == 0);
    wire ok3 = fl_s[3] && (gd3 == 0);

    // ---------------- read return pipeline
    reg [15:0] rp_v = 0;     // read issued, by age in clocks
    reg [15:0] rp_t = 0;     // 1 = thread 2 (command), 0 = thread 1
    always @(posedge clk) begin
        rp_v <= {rp_v[14:0], !rd_n && !oe_n};
        rp_t <= {rp_t[14:0], addr == 2'd2};
    end
    wire ret_v = rp_v[rd_lat];
    wire ret_t = rp_t[rd_lat];
    // expected training word of each read: its position in the FX3 buffer
    // (a wrong latency shifts the data against this tag: every word fails)
    reg  [7:0] rd_idx = 0;
    reg  [7:0] rp_i [0:15];
    integer ri;
`ifndef SYNTHESIS
    initial for (ri = 0; ri < 16; ri = ri + 1) rp_i[ri] = 0;
`endif
    always @(posedge clk) begin
        rp_i[0] <= rd_idx;
        for (ri = 1; ri < 16; ri = ri + 1) rp_i[ri] <= rp_i[ri-1];
    end
    wire [7:0] ret_i = rp_i[rd_lat];
    reg        chk_v = 1'b0, chk_bad = 1'b0, ck_v = 1'b0;
    reg [15:0] ck_d = 0;
    reg [7:0]  ck_i = 0;
    reg [15:0] chk_w = 0;
    always @(posedge clk) begin
        // two stages (timing): sample, then compare
        ck_v    <= ret_v && !ret_t && train && !rst && !train_clr;
        ck_d    <= din;
        ck_i    <= ret_i;
        chk_v   <= ck_v && !rst && !train_clr;
        chk_bad <= (ck_d != {8'd0, ck_i});
        chk_w   <= ck_d;
    end
    always @(posedge clk) begin
        tx_wr  <= ret_v && !ret_t && !train && !rst;
        cmd_wr <= ret_v &&  ret_t && !rst;
        tx_word  <= din;
        cmd_word <= din;
        if (rst || train_clr) begin
            train_words <= 0;
            train_errs  <= 0;
        end else begin
            // pattern: 0, 1, .. 255 in each 256-word buffer; each word must
            // equal its position in the buffer (compare registered first)
            if (chk_v) begin
                if (train_words == 0) train_first <= chk_w;
                if (chk_bad && !(&train_errs)) train_errs <= train_errs + 1'b1;
                if (!(&train_words)) train_words <= train_words + 1'b1;
            end
        end
    end

    // ---------------- master state machine
    localparam S_IDLE = 3'd0, S_ADDR = 3'd1, S_WR = 3'd2, S_RDOE = 3'd3,
               S_RD = 3'd4, S_DRAIN = 3'd5, S_TURN = 3'd6;
    reg [2:0]  st = S_IDLE;
    reg [1:0]  th = 2'd0;
    reg [4:0]  wcnt = 0;          // wait counter (rd_lat + 2 <= 17)
    reg [15:0] left0 = 16'd256, left1 = 16'd256;  // words left in the current FX3 buffer
    reg [10:0] bleft = 0;                         // words left in this burst
    reg        rr = 1'b0;         // round robin between RX and TX
    reg        bus_wr = 1'b0;     // DQ drivers are (or were last) on
    reg        rs0 = 1'b0, rs1 = 1'b0;
    reg [11:0] inflight = 0;      // TX reads issued and not yet returned
    // reads in flight: count of rp_v ones for thread 1
    always @(posedge clk) begin
        if (rst) inflight <= 0;
        else inflight <= inflight + {11'd0, (!rd_n && !oe_n && addr == 2'd1)}
                                  - {11'd0, (ret_v && !ret_t)};
    end
    reg  tx_room = 1'b0;                  // registered (one clock late, margin 12)
    always @(posedge clk) tx_room <= (tx_space > inflight + 12'd12);

    // write data source
    wire wr_have = (th == 2'd0) ? rx_valid : rsp_valid;
    wire [15:0] wr_word = (th == 2'd0) ? rx_data : rsp_data;
    wire wr_go = (st == S_WR) && wr_have &&
                 ((th == 2'd0) ? (left0 != 0 && bleft != 0) : 1'b1);
    assign rx_take  = wr_go && (th == 2'd0);
    assign rsp_take = wr_go && (th == 2'd3);

    always @(posedge clk) begin
        // defaults: one-cycle strobes
        wr_n <= 1'b1;
        rd_n <= 1'b1;
        pe_n <= 1'b1;
        if (gd0 != 0) gd0 <= gd0 - 1'b1;
        if (gd1 != 0) gd1 <= gd1 - 1'b1;
        if (gd2 != 0) gd2 <= gd2 - 1'b1;
        if (gd3 != 0) gd3 <= gd3 - 1'b1;
        if (wcnt != 0) wcnt <= wcnt - 1'b1;
        // resync requests wait until the state machine is idle
        if (t0_resync) rs0 <= 1'b1;
        if (t1_resync) rs1 <= 1'b1;
        if (rs0 && st == S_IDLE && !t0_resync) begin left0 <= buf_words; gd0 <= guard; rs0 <= 1'b0; end
        if (rs1 && st == S_IDLE && !t1_resync) begin left1 <= buf_words; gd1 <= guard; rs1 <= 1'b0; end
        if (rst) begin
            st <= S_IDLE; cs_n <= 1'b1; oe_n <= 1'b1; dq_oe <= 1'b0; bus_wr <= 1'b0;
            left0 <= buf_words; left1 <= buf_words; gd0 <= 0; gd1 <= 0; gd2 <= 0; gd3 <= 0;
            addr <= 2'd0; th <= 2'd0;
        end else begin
            cs_n <= 1'b0;
            case (st)
            S_IDLE: begin
                bleft <= burst_max;
                if (rsp_valid && ok3) begin
                    th <= 2'd3; addr <= 2'd3; st <= S_ADDR; wcnt <= 5'd2;
                end else if (ok2 && cmd_space) begin
                    th <= 2'd2; addr <= 2'd2; st <= S_ADDR; wcnt <= 5'd2;
                end else if (rx_valid && ok0 && (!rr || !(ok1 && tx_room && (tx_en || train)))) begin
                    th <= 2'd0; addr <= 2'd0; st <= S_ADDR; wcnt <= 5'd2; rr <= 1'b1;
                end else if (ok1 && tx_room && (tx_en || train)) begin
                    th <= 2'd1; addr <= 2'd1; st <= S_ADDR; wcnt <= 5'd2; rr <= 1'b0;
                end
            end
            S_ADDR: if (wcnt == 0) begin
                if (th == 2'd0 || th == 2'd3) begin
                    if (!bus_wr) begin           // read -> write turn-around
                        st <= S_TURN; wcnt <= 5'd4;
                    end else begin
                        st <= S_WR;
                    end
                end else begin
                    dq_oe <= 1'b0;               // drivers off before SLOE#
                    bus_wr <= 1'b0;
                    st <= S_RDOE; wcnt <= 5'd2;
                end
            end
            S_TURN: if (wcnt == 0) begin
                dq_oe <= 1'b1; bus_wr <= 1'b1; st <= S_WR;
            end
            S_WR: begin
                if (wr_go) begin
                    wr_n <= 1'b0;
                    dout <= wr_word;
                    bleft <= bleft - 1'b1;
                    if (th == 2'd0) begin
                        if (left0 == 16'd1) begin
                            left0 <= buf_words; gd0 <= guard; st <= S_IDLE;
                        end else begin
                            left0 <= left0 - 1'b1;
                        end
                    end else if (rsp_last) begin
                        pe_n <= 1'b0; gd3 <= guard; st <= S_IDLE;
                    end
                end else begin
                    st <= S_IDLE;                // no data or burst limit
                end
            end
            S_RDOE: if (wcnt == 0) begin
                oe_n <= 1'b0; st <= S_RD;
            end
            S_RD: begin
                if (th == 2'd2) begin
                    rd_n <= 1'b0; gd2 <= guard; st <= S_DRAIN; wcnt <= {1'b0, rd_lat} + 5'd2;
                end else if (left1 != 0 && bleft != 0 && tx_room && (tx_en || train)) begin
                    rd_n <= 1'b0;
                    rd_idx <= buf_words[7:0] - left1[7:0];
                    bleft <= bleft - 1'b1;
                    if (left1 == 16'd1) begin
                        left1 <= buf_words; gd1 <= guard; st <= S_DRAIN; wcnt <= {1'b0, rd_lat} + 5'd2;
                    end else begin
                        left1 <= left1 - 1'b1;
                    end
                end else begin
                    st <= S_DRAIN; wcnt <= {1'b0, rd_lat} + 5'd2;
                end
            end
            S_DRAIN: if (wcnt == 0) begin
                oe_n <= 1'b1; st <= S_IDLE;     // write needs S_TURN next (bus_wr = 0)
            end
            default: st <= S_IDLE;
            endcase
        end
    end
endmodule

// Start-up training of the GPIF read path (no register access is possible
// before it: commands use the same read path).
// FX3 firmware rule: after FX3_FPGA_RESET_N goes high, send thread-1
// buffers of 256 words with the pattern 0, 1, 2, .. 255 until the FPGA
// stops reading thread 1. A test passes when 256 consecutive words follow
// the pattern (8-bit wrap between buffers).
// 1. Coarse search: for each delay setting (start tap, then +32 taps, 4
//    settings) try edge 0/1 and rd_lat 0..15; stop at the first pass.
// 2. Eye search with that edge and latency: step the delay down in 4-tap
//    steps while it passes (low edge), then up while it passes (high
//    edge), then move to the centre.
// While it runs, commands are not executed.
module xq_gpif_train (
    input  wire        clk,
    input  wire        rst,
    input  wire        enable,        // 0: skip (tests)
    input  wire [15:0] tr_first,
    input  wire [15:0] tr_words,
    input  wire [15:0] tr_errs,
    input  wire [6:0]  dly_pos,       // tap position (xq_dly_ctl)
    output reg         active = 1'b1,
    output reg         ok = 1'b0,
    output reg         train_clr = 1'b0,
    output reg  [3:0]  lat = 0,
    output reg         edge_sel = 1'b0,
    output reg  [2:0]  dly_cmd = 0,   // bit 0 load, bit 1 up, bit 2 down
    output reg         dly_wr = 1'b0,
    output reg  [6:0]  eye_lo = 0,    // result of the eye search
    output reg  [6:0]  eye_hi = 0
);
    localparam T_LOAD = 4'd0, T_SETL = 4'd1, T_TEST = 4'd2, T_COARSE = 4'd3,
               T_MOVE = 4'd4, T_DOWN = 4'd5, T_UP = 4'd6, T_CTR = 4'd7, T_DONE = 4'd8;
    reg [3:0] st = T_LOAD;
    reg [3:0] ret = T_COARSE;        // state after a test
    reg [3:0] mret = T_TEST;         // state after a move
    reg [1:0] dset = 0;
    reg [6:0] mv = 0;                // taps still to move
    reg       mdir = 1'b0;           // 0 up, 1 down
    reg [7:0] w = 0;
    reg       pass = 1'b0;
    wire [7:0] eye_sum = {1'b0, eye_lo} + {1'b0, eye_hi};
    wire [6:0] eye_mid = eye_sum[7:1];
    always @(posedge clk) begin
        train_clr <= 1'b0;
        dly_wr <= 1'b0;
        if (rst) begin
            st <= T_LOAD; active <= enable; ok <= 1'b0; dset <= 0; lat <= 0; edge_sel <= 1'b0;
            w <= 0;
        end else case (st)
        T_LOAD: if (active) begin                    // start tap
            dly_cmd <= 3'b001; dly_wr <= 1'b1; w <= 0; ret <= T_COARSE; st <= T_SETL;
        end
        T_SETL: begin                                // let the words in flight pass
            w <= w + 1'b1;
            if (&w) begin train_clr <= 1'b1; w <= 0; st <= T_TEST; end
        end
        T_TEST: begin                                // one buffer (counters clear first)
            w <= (w == 8'd3) ? w : w + 1'b1;
            if (w == 8'd3 && tr_words >= 16'd256) begin
                pass <= (tr_errs == 0);
                st <= ret;
            end
        end
        T_COARSE: begin
            if (pass) begin
                eye_lo <= dly_pos; eye_hi <= dly_pos;
                st <= T_DOWN;
            end else begin
                {edge_sel, lat} <= {edge_sel, lat} + 1'b1;
                w <= 0; st <= T_SETL;
                if ({edge_sel, lat} == 5'h1f) begin
                    if (dset == 2'd3) begin active <= 1'b0; st <= T_DONE; end   // failed
                    else begin
                        dset <= dset + 1'b1; mv <= 7'd32; mdir <= 1'b0; mret <= T_SETL;
                        st <= T_MOVE;
                    end
                end
            end
        end
        T_MOVE: begin                                // mv taps in mdir, 64 clocks each
            w <= w + 1'b1;
            if (w == 8'd0) begin
                if (mv == 0) begin w <= 0; st <= mret; end
                else begin dly_cmd <= mdir ? 3'b100 : 3'b010; dly_wr <= 1'b1; mv <= mv - 1'b1; end
            end else if (w == 8'd70) w <= 0;
        end
        T_DOWN: begin                                // previous test result in pass
            if (pass && dly_pos >= 7'd4) begin
                eye_lo <= dly_pos;
                mv <= 7'd4; mdir <= 1'b1; mret <= T_SETL; ret <= T_DOWN; w <= 0; st <= T_MOVE;
            end else begin
                if (pass) eye_lo <= dly_pos;
                // go 4 taps above the highest tested good tap, test there,
                // and continue upwards (T_UP)
                mv <= eye_hi + 7'd4 - dly_pos; mdir <= 1'b0; mret <= T_SETL; ret <= T_UP;
                w <= 0; st <= T_MOVE;
            end
        end
        T_UP: begin
            if (pass && dly_pos <= 7'd123) begin
                eye_hi <= dly_pos;
                mv <= 7'd4; mdir <= 1'b0; mret <= T_SETL; ret <= T_UP; w <= 0; st <= T_MOVE;
            end else begin
                if (pass) eye_hi <= dly_pos;
                st <= T_CTR;
            end
        end
        T_CTR: begin                                 // move down to the centre
            mv <= dly_pos - eye_mid; mdir <= 1'b1; mret <= T_DONE; w <= 0;
            st <= T_MOVE;
            ok <= 1'b1;
        end
        T_DONE: begin
            if (w == 8'd0 && active) begin w <= 8'd1; end
            else if (active) begin
                w <= w + 1'b1;
                if (&w) begin active <= 1'b0; end     // settle after the last move
            end
        end
        default: st <= T_DONE;
        endcase
    end
endmodule

`default_nettype wire
