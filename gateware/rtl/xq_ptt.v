// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Transmit safety and PTT sequencer (PROTOCOL.md 10).
// Clock: the ECP5 internal oscillator (about 2.4 MHz), so the logic works
// when the PLL, CLK_FPGA or the host clock domain stops. All inputs from
// other domains are synchronised here; multi-bit settings and the request
// are used only when two consecutive samples agree, so a request never
// overtakes a configuration write.
//
// After configuration: not armed, PTT inactive, RF drive off, transmit
// rails off. A transmit starts only when ALL are true (else the refusal
// reason is stored):
//   armed (PTT_ARM key with a heartbeat time-out of 100-1000 ms)   reason 4
//   heartbeat fresh                                               reason 2
//   TX PERMIT (FX3_FPGA_MODE, pulled down in the LPF) high        reason 10
//   DC input (PWR_ST_DC) high                                     reason 5
//   TX plan valid (below)                                         reason 11
//   no latched TX fault                                           reason 13
//   WB paths: LO2 locked                                          reason 9
//   HF path with PA_BAND != 0: PA interlock closed                reason 6
// TX plan (TX_PATH): 1 HF (PA PTT when PA_BAND != 0), 2 WB mixer (WBTX arm
// 8, 144-146 MHz), 3 WB IQ (arms 1, 2, 5, 7; calc/wb_filters.py ARMS_TX).
// TX_PATH, WBTX_ARM, WBTX_PRE and PA_BAND are latched at PTT on.
// Sequence: SETUP (bias-tee off and rails on for WB, relays, PTT, wait
// PTT_RF_DELAY >= 10 ms) -> ON (RF drive) -> TAIL (RF off, PTT held 1 ms)
// -> RELEASE (PTT off, rails and relays held 10 ms). Emergency off (any
// condition lost, transmit time-out): RF off at once, PTT off about 100 us
// later, then RELEASE; the cause is latched (fault bits) and reported.
// Timers: TPMS_LONG ticks per ms for minimum delays (oscillator +15 %),
// TPMS_SHORT for the heartbeat time-out (-15 %: never longer).
`default_nettype none
`timescale 1ns/1ps

module xq_ptt #(
    parameter integer TPMS_LONG  = 2800,
    parameter integer TPMS_SHORT = 2050,
    parameter integer FAULT_TICKS = 280
) (
    input  wire        clk,            // internal oscillator
    // from the host domain (asynchronous)
    input  wire        hb_tgl,         // toggles on each heartbeat write
    input  wire        arm_tgl,        // toggles on each arm write (key valid)
    input  wire        disarm_tgl,     // toggles on each disarm write
    input  wire        clr_tgl,        // toggles on each fault clear
    input  wire [7:0]  clr_mask,       // fault bits to clear
    input  wire        req_host,
    input  wire [1:0]  path_in,
    input  wire [3:0]  arm_in,         // WBTX arm 1-8, 0 none
    input  wire        pre_in,
    input  wire [2:0]  band_in,        // PA band 0-7
    input  wire [15:0] rf_ms_in,
    input  wire [9:0]  hb_ms_in,       // from the PTT_ARM write
    input  wire [15:0] tot_s_in,       // 0 = no time-out
    // pins and status (asynchronous)
    input  wire        permit_in,      // FX3_FPGA_MODE
    input  wire        dc_in,          // PWR_ST_DC
    input  wire        intlk_in,       // PA_INTLK_IN, high = loop closed
    input  wire        lo2_in,         // LO2_LD
    input  wire        lock_in,        // PLL lock
    // outputs (clk domain, registered)
    output reg         armed = 1'b0,
    output wire        hb_ok,
    output reg         ptt_pa = 1'b0,  // PA PTT (before the interlock gate)
    output reg         rf_gate = 1'b0,
    output reg         tx_active = 1'b0,
    output reg         wb_tx = 1'b0,   // a WB transmit sequence is running
    output reg         en_tx = 1'b0,   // EN_5V0_TX (WB paths)
    output reg         en_mix = 1'b0,  // EN_5V0_TXMIX (path 2)
    output reg         en_iq = 1'b0,   // EN_5V0_IQ (path 3)
    output reg  [1:0]  path = 2'd0,    // latched
    output reg  [3:0]  arm = 4'd0,
    output reg         pre = 1'b0,
    output reg  [2:0]  band = 3'd0,
    output wire        plan_ok,
    output reg  [2:0]  state = 3'd0,
    output reg  [7:0]  fault = 8'd0,   // latched: see F_* below
    output reg  [7:0]  off_reason = 8'd0,
    output reg  [7:0]  ref_reason = 8'd0,
    output reg         refused = 1'b0  // pulse-stretched: a request was refused
);
    localparam S_IDLE = 3'd0, S_SETUP = 3'd1, S_ON = 3'd2, S_TAIL = 3'd3,
               S_REL = 3'd4, S_FTAIL = 3'd5;
    // fault bits (SYS_ERROR mapping in the core)
    localparam F_HB = 0, F_DC = 1, F_LO2 = 2, F_INTLK = 3, F_TOT = 4, F_REF = 5,
               F_PERMIT = 6, F_LOCK = 7;
    localparam [7:0] BLOCKING = 8'b1001_1111;   // all but "refused" and "permit"

    // ---- synchronisers
    wire [3:0] tg_s;
    xq_sync #(.W(4)) u_tg (.clk(clk), .d({clr_tgl, disarm_tgl, arm_tgl, hb_tgl}), .q(tg_s));
    reg  [3:0] tg_d = 4'd0;
    always @(posedge clk) tg_d <= tg_s;
    wire hb_ev = tg_s[0] ^ tg_d[0];
    wire arm_ev = tg_s[1] ^ tg_d[1];
    wire disarm_ev = tg_s[2] ^ tg_d[2];
    reg  [3:0] clr_dl = 4'd0;      // the mask arrives through the filter: use the event 4 ticks late
    always @(posedge clk) clr_dl <= {clr_dl[2:0], tg_s[3] ^ tg_d[3]};
    wire clr_ev = clr_dl[3];

    wire [4:0] pin_s;
    xq_sync #(.W(5)) u_pin (.clk(clk), .d({permit_in, dc_in, intlk_in, lo2_in, lock_in}), .q(pin_s));
    wire s_permit = pin_s[4], s_dc = pin_s[3], s_intlk = pin_s[2], s_lo2 = pin_s[1], s_lock = pin_s[0];

    localparam CW = 2 + 4 + 1 + 3 + 16 + 10 + 16 + 8 + 1;
    wire [CW-1:0] c_s;
    xq_sync #(.W(CW)) u_cfg (.clk(clk),
        .d({path_in, arm_in, pre_in, band_in, rf_ms_in, hb_ms_in, tot_s_in, clr_mask, req_host}),
        .q(c_s));
    reg [CW-1:0] c_d = 0, c_ok = 0;
    always @(posedge clk) begin
        c_d <= c_s;
        if (c_s == c_d) c_ok <= c_s;
    end
    wire [1:0]  q_path = c_ok[CW-1 -: 2];
    wire [3:0]  q_arm  = c_ok[CW-3 -: 4];
    wire        q_pre  = c_ok[CW-7];
    wire [2:0]  q_band = c_ok[CW-8 -: 3];
    wire [15:0] q_rf   = c_ok[CW-11 -: 16];
    wire [9:0]  q_hb   = c_ok[CW-27 -: 10];
    wire [15:0] q_tot  = c_ok[CW-37 -: 16];
    wire [7:0]  q_clr  = c_ok[8:1];
    wire        req    = c_ok[0];

    // ---- heartbeat watchdog (ms counter, prescaler restarts at each beat)
    wire [9:0] hb_ms = (q_hb < 10'd100) ? 10'd100 : (q_hb > 10'd1000) ? 10'd1000 : q_hb;
    reg [15:0] hb_pre = 0;
    reg [10:0] hb_cnt = 11'h7FF;               // start expired
    assign hb_ok = (hb_cnt < {1'b0, hb_ms});
    always @(posedge clk) begin
        if (hb_ev) begin
            hb_cnt <= 0; hb_pre <= 0;
        end else if (hb_cnt != 11'h7FF) begin
            if (hb_pre == TPMS_SHORT - 1) begin hb_pre <= 0; hb_cnt <= hb_cnt + 1'b1; end
            else hb_pre <= hb_pre + 1'b1;
        end
    end

    // ---- plan and conditions
    function plan_valid(input [1:0] p, input [3:0] a);
        case (p)
            2'd1: plan_valid = 1'b1;
            2'd2: plan_valid = (a == 4'd8);
            2'd3: plan_valid = (a == 4'd1) || (a == 4'd2) || (a == 4'd5) || (a == 4'd7);
            default: plan_valid = 1'b0;
        endcase
    endfunction
    assign plan_ok = plan_valid(q_path, q_arm);
    // refusal reason for the current settings (0 = can start)
    reg [7:0] why;
    always @(*) begin
        if (!armed)                                    why = 8'd4;
        else if (!hb_ok)                               why = 8'd2;
        else if (!s_permit)                            why = 8'd10;
        else if (!s_dc)                                why = 8'd5;
        else if (!plan_ok)                             why = 8'd11;
        else if ((fault & BLOCKING) != 8'd0)           why = 8'd13;
        else if (q_path != 2'd1 && !s_lo2)             why = 8'd9;
        else if (q_path == 2'd1 && q_band != 3'd0 && !s_intlk) why = 8'd6;
        else                                           why = 8'd0;
    end
    // conditions while transmitting (latched plan)
    reg [7:0] bad;       // fault bits that end the transmit
    reg [7:0] bad_why;   // its reason code
    always @(*) begin
        bad = 8'd0; bad_why = 8'd0;
        if (!hb_ok)        begin bad[F_HB] = 1'b1;   bad_why = 8'd2;  end
        else if (!armed)   begin                    bad_why = 8'd12; end
        else if (!s_permit) begin bad[F_PERMIT] = 1'b1; bad_why = 8'd10; end
        else if (!s_dc)    begin bad[F_DC] = 1'b1;   bad_why = 8'd5;  end
        else if (!s_lock)  begin bad[F_LOCK] = 1'b1; bad_why = 8'd13; end
        else if (path != 2'd1 && !s_lo2) begin bad[F_LO2] = 1'b1; bad_why = 8'd9; end
        else if (path == 2'd1 && band != 3'd0 && !s_intlk) begin bad[F_INTLK] = 1'b1; bad_why = 8'd6; end
    end

    // ---- arming
    always @(posedge clk) begin
        if (!hb_ok || disarm_ev) armed <= 1'b0;
        else if (arm_ev) armed <= 1'b1;
    end

    // ---- sequencer; tmr counts ms (prescaler restarts at each load)
    reg [15:0] tmr = 0, tpre = 0, ftmr = 0;
    reg [31:0] tot_cnt = 0;                    // ticks of TPMS_LONG ms ... seconds below
    reg [15:0] tot_s = 0;
    reg [9:0]  tot_ms = 0;
    reg [15:0] tot_pre = 0;
    wire [15:0] rf_ms = (q_rf < 16'd10) ? 16'd10 : q_rf;
    reg req_d = 1'b0;
    reg [15:0] ref_hold = 0;
    always @(posedge clk) begin
        req_d <= req;
        if (clr_ev) fault <= fault & ~q_clr;
        if (tmr != 0) begin
            if (tpre == TPMS_LONG - 1) begin tpre <= 0; tmr <= tmr - 1'b1; end
            else tpre <= tpre + 1'b1;
        end
        if (ftmr != 0) ftmr <= ftmr - 1'b1;
        if (ref_hold != 0) ref_hold <= ref_hold - 1'b1; else refused <= 1'b0;
        // transmit time-out: seconds while transmitting (TPMS_SHORT: never longer)
        if (state == S_ON || state == S_SETUP) begin
            if (tot_pre == TPMS_SHORT - 1) begin
                tot_pre <= 0;
                if (tot_ms == 10'd999) begin tot_ms <= 0; tot_s <= tot_s + 1'b1; end
                else tot_ms <= tot_ms + 1'b1;
            end else tot_pre <= tot_pre + 1'b1;
        end else begin
            tot_pre <= 0; tot_ms <= 0; tot_s <= 0;
        end
        case (state)
        S_IDLE: begin
            ptt_pa <= 1'b0; rf_gate <= 1'b0; tx_active <= 1'b0; wb_tx <= 1'b0;
            en_tx <= 1'b0; en_mix <= 1'b0; en_iq <= 1'b0;
            path <= q_path; arm <= q_arm; pre <= q_pre; band <= q_band;
            if (req && why == 8'd0) begin
                tx_active <= 1'b1;
                wb_tx     <= (q_path != 2'd1);
                en_tx     <= (q_path != 2'd1);
                en_mix    <= (q_path == 2'd2);
                en_iq     <= (q_path == 2'd3);
                ptt_pa    <= (q_path == 2'd1) && (q_band != 3'd0);
                tmr <= rf_ms; tpre <= 0;
                state     <= S_SETUP;
            end else if (req && !req_d) begin
                ref_reason <= why;
                fault[F_REF] <= 1'b1;
                refused <= 1'b1; ref_hold <= 16'hFFFF;
            end
        end
        S_SETUP, S_ON, S_TAIL: begin
            if (bad != 8'd0 || bad_why != 8'd0 || (q_tot != 0 && tot_s >= q_tot)) begin
                rf_gate    <= 1'b0;
                fault      <= fault | bad | ((q_tot != 0 && tot_s >= q_tot && bad_why == 8'd0) ? (8'd1 << F_TOT) : 8'd0);
                off_reason <= (bad_why != 8'd0) ? bad_why : 8'd8;
                ftmr       <= FAULT_TICKS;
                state      <= S_FTAIL;
            end else if (state == S_SETUP) begin
                if (!req) begin
                    off_reason <= 8'd1;
                    tmr <= 16'd10; tpre <= 0; ptt_pa <= 1'b0; state <= S_REL;
                end else if (tmr == 0) begin
                    rf_gate <= 1'b1; state <= S_ON;
                end
            end else if (state == S_ON) begin
                if (!req) begin
                    off_reason <= 8'd1;
                    rf_gate <= 1'b0; tmr <= 16'd1; tpre <= 0; state <= S_TAIL;
                end
            end else begin   // S_TAIL
                if (tmr == 0) begin
                    ptt_pa <= 1'b0; tmr <= 16'd10; tpre <= 0; state <= S_REL;
                end
            end
        end
        S_FTAIL: begin
            rf_gate <= 1'b0;
            if (ftmr == 0) begin
                ptt_pa <= 1'b0; tmr <= 16'd10; tpre <= 0; state <= S_REL;
            end
        end
        S_REL: begin
            rf_gate <= 1'b0; ptt_pa <= 1'b0;
            if (!s_dc) begin en_tx <= 1'b0; en_mix <= 1'b0; en_iq <= 1'b0; end
            if (tmr == 0) begin
                tx_active <= 1'b0; wb_tx <= 1'b0;
                en_tx <= 1'b0; en_mix <= 1'b0; en_iq <= 1'b0;
                state <= S_IDLE;
            end
        end
        default: begin
            rf_gate <= 1'b0; ptt_pa <= 1'b0; state <= S_REL; tmr <= 16'd10; tpre <= 0;
        end
        endcase
    end
endmodule

`default_nettype wire
