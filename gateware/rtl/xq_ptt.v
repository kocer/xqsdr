// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Transmit safety: PTT, interlock, RF gate, heartbeat watchdog.
// Clock: the ECP5 internal oscillator (about 2.4 MHz), so the logic works
// when the PLL, CLK_FPGA or the host clock domain stops. All inputs from
// other domains are synchronised here; multi-bit settings are used only
// when two consecutive samples agree.
//
// After configuration: not armed, PTT inactive, RF gate closed. A transmit
// starts only when ALL of these are true:
//   - armed: the host wrote the arm key (register TX_ARM) while the
//     heartbeat was alive; a heartbeat timeout disarms (re-arm needed)
//   - heartbeat alive: a host write to HEARTBEAT within hb_ms
//   - request: host PTT bit, or EXP_PTT_IN_N when ext_allow is set
//   - valid band/path selection (cfg_valid below)
//   - DC input present, PLL locked, 3V3_A good, the transmit rails of the
//     path enabled, PA interlock closed for the PA path
//   - no sticky fault
// Paths (tx_path): 1 HF with PA (PTT to the PA), 2 HF direct (no PA PTT),
//   3 WB 144 MHz (DAC IF 60 MHz -> LTC5510), 4 WB IQ (ADL5375). Others:
//   invalid.
// Valid band: path 1: PA band code 1..7; path 3: WB TX arm RF8 (code 7);
//   path 4: arm RF1, RF2, RF5 or RF7 (codes 0, 1, 4, 6; calc/wb_filters.py
//   ARMS_TX). The configuration is latched at the start of a transmit and
//   cannot change until it ends.
// Sequence (firmware/NOTES.md 2.4):
//   SETUP   relays and switches set, PTT active, wait rf_ms (>= 10 ms)
//   ON      RF gate open
//   TAIL    request released: RF gate closed, PTT held tail_ms (>= 1 ms)
//   RELEASE PTT inactive, relays held 10 ms more, bias-tee kept off
//   Fault in SETUP/ON/TAIL: RF gate closed at once, PTT released after
//   about 100 us (FAULT_TAIL), sticky fault bit set.
// Timers: TPMS_LONG ticks per ms for minimum delays (oscillator +15 %
// fast case: the delay is never shorter), TPMS_SHORT for the heartbeat
// timeout (-15 % slow case: the timeout is never longer).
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
    input  wire        arm_tgl,        // toggles on each arm-key write
    input  wire        disarm_tgl,     // toggles on each other TX_ARM write
    input  wire        clr_tgl,        // toggles on each fault clear
    input  wire [7:0]  clr_mask,       // bits to clear (stable before clr_tgl)
    input  wire        req_host,
    input  wire        ext_allow,
    input  wire        exp_out_en,
    input  wire [2:0]  path_in,
    input  wire [2:0]  band_in,
    input  wire [2:0]  sb_in,
    input  wire        pre_in,
    input  wire [15:0] rf_ms_in,
    input  wire [15:0] tail_ms_in,
    input  wire [11:0] hb_ms_in,
    input  wire [2:0]  rails_in,       // {EN_5V0_IQ, EN_5V0_TXMIX, EN_5V0_TX} (register bits)
    // pins and status (asynchronous)
    input  wire        dc_in,          // PWR_ST_DC
    input  wire        intlk_in,       // PA_INTLK_IN, high = loop closed
    input  wire        ext_ptt_n_in,   // EXP_PTT_IN_N
    input  wire        lock_in,        // PLL lock
    input  wire        pg3v3a_in,      // PG_3V3_A
    // outputs (clk domain, registered)
    output reg         armed = 1'b0,
    output wire        hb_ok,
    output reg         ptt_pa = 1'b0,  // PA PTT active (before the interlock gate)
    output reg         ptt_exp = 1'b0,
    output reg         rf_gate = 1'b0,
    output reg         tx_active = 1'b0,
    output reg  [2:0]  path = 3'd0,    // latched
    output reg  [2:0]  band = 3'd0,
    output reg  [2:0]  sb = 3'd0,
    output reg         pre = 1'b0,
    output reg  [2:0]  state = 3'd0,
    output reg  [7:0]  fault = 8'd0,   // sticky
    output reg  [7:0]  last_drop = 8'd0
);
    localparam S_IDLE = 3'd0, S_SETUP = 3'd1, S_ON = 3'd2, S_TAIL = 3'd3,
               S_REL = 3'd4, S_FTAIL = 3'd5;
    localparam F_HB = 0, F_INTLK = 1, F_DC = 2, F_LOCK = 3, F_REJ = 4, F_ARM = 5,
               F_RAIL = 6, F_PG = 7;

    // ---- synchronisers
    wire [3:0] tg_s;
    xq_sync #(.W(4)) u_tg (.clk(clk), .d({clr_tgl, disarm_tgl, arm_tgl, hb_tgl}), .q(tg_s));
    reg  [3:0] tg_d = 4'd0;
    always @(posedge clk) tg_d <= tg_s;
    wire hb_ev = tg_s[0] ^ tg_d[0];
    wire arm_ev = tg_s[1] ^ tg_d[1];
    wire disarm_ev = tg_s[2] ^ tg_d[2];
    // the clear mask goes through the agreement filter (3+ ticks): use
    // the clear event 4 ticks late so that the mask has arrived
    reg [3:0] clr_dl = 4'd0;
    always @(posedge clk) clr_dl <= {clr_dl[2:0], tg_s[3] ^ tg_d[3]};
    wire clr_ev = clr_dl[3];

    wire [3:0] pin_s;
    xq_sync #(.W(4)) u_pin (.clk(clk),
        .d({dc_in, intlk_in, ~ext_ptt_n_in, lock_in}), .q(pin_s));
    wire s_dc = pin_s[3], s_intlk = pin_s[2], s_ext_ptt = pin_s[1], s_lock = pin_s[0];
    wire s_pg;
    xq_sync #(.W(1)) u_pg (.clk(clk), .d(pg3v3a_in), .q(s_pg));

    // multi-bit settings and the host request bits: use only when two
    // samples agree (the request never overtakes a configuration write)
    localparam CW = 3 + 3 + 3 + 1 + 16 + 16 + 12 + 3 + 8 + 3;
    wire [CW-1:0] c_s;
    xq_sync #(.W(CW)) u_cfg (.clk(clk),
        .d({path_in, band_in, sb_in, pre_in, rf_ms_in, tail_ms_in, hb_ms_in, rails_in, clr_mask,
            req_host, ext_allow, exp_out_en}),
        .q(c_s));
    reg [CW-1:0] c_d = 0, c_ok = 0;
    always @(posedge clk) begin
        c_d <= c_s;
        if (c_s == c_d) c_ok <= c_s;
    end
    wire [2:0]  q_path = c_ok[CW-1 -: 3];
    wire [2:0]  q_band = c_ok[CW-4 -: 3];
    wire [2:0]  q_sb   = c_ok[CW-7 -: 3];
    wire        q_pre  = c_ok[CW-10];
    wire [15:0] q_rf   = c_ok[CW-11 -: 16];
    wire [15:0] q_tail = c_ok[CW-27 -: 16];
    wire [11:0] q_hb   = c_ok[CW-43 -: 12];
    wire [2:0]  q_rail = c_ok[CW-55 -: 3];
    wire [7:0]  q_clr  = c_ok[10:3];
    wire s_req_host = c_ok[2], s_ext_allow = c_ok[1], s_exp_en = c_ok[0];

    // ---- heartbeat watchdog
    wire [11:0] hb_ms = (q_hb < 12'd10) ? 12'd10 : (q_hb > 12'd2000) ? 12'd2000 : q_hb;
    // ms counter with its own prescaler (restarted by each heartbeat)
    reg  [15:0] hb_pre = 0;
    reg  [11:0] hb_cnt = 12'hFFF;             // start expired
    assign hb_ok = (hb_cnt < hb_ms);
    always @(posedge clk) begin
        if (hb_ev) begin
            hb_cnt <= 0; hb_pre <= 0;
        end else if (hb_cnt != 12'hFFF) begin
            if (hb_pre == TPMS_SHORT - 1) begin hb_pre <= 0; hb_cnt <= hb_cnt + 1'b1; end
            else hb_pre <= hb_pre + 1'b1;
        end
    end

    // ---- arming
    always @(posedge clk) begin
        if (!hb_ok || disarm_ev) armed <= 1'b0;
        else if (arm_ev) armed <= 1'b1;
    end

    // ---- configuration and power checks
    function cfg_valid(input [2:0] p, input [2:0] b, input [2:0] s);
        case (p)
            3'd1: cfg_valid = (b != 3'd0);
            3'd2: cfg_valid = 1'b1;
            3'd3: cfg_valid = (s == 3'd7);
            3'd4: cfg_valid = (s == 3'd0) || (s == 3'd1) || (s == 3'd4) || (s == 3'd6);
            default: cfg_valid = 1'b0;
        endcase
    endfunction
    function rails_ok(input [2:0] p, input [2:0] r);
        case (p)
            3'd3: rails_ok = r[0] && r[1];      // EN_5V0_TX, EN_5V0_TXMIX
            3'd4: rails_ok = r[0] && r[2];      // EN_5V0_TX, EN_5V0_IQ
            default: rails_ok = 1'b1;
        endcase
    endfunction
    wire req = s_req_host || (s_ext_allow && s_ext_ptt);
    // checks with the latched configuration (during a transmit)
    wire [7:0] run_bad;
    assign run_bad[F_HB]    = !hb_ok;
    assign run_bad[F_INTLK] = (path == 3'd1) && !s_intlk;
    assign run_bad[F_DC]    = !s_dc;
    assign run_bad[F_LOCK]  = !s_lock;
    assign run_bad[F_REJ]   = 1'b0;
    assign run_bad[F_ARM]   = !armed;
    assign run_bad[F_RAIL]  = !rails_ok(path, q_rail);
    assign run_bad[F_PG]    = !s_pg;
    wire start_ok = armed && hb_ok && cfg_valid(q_path, q_band, q_sb) && s_dc && s_lock && s_pg
                    && rails_ok(q_path, q_rail) && (q_path != 3'd1 || s_intlk) && (fault == 8'd0);

    // ---- sequencer
    // tmr counts ms (prescaler tpre restarts at each load, so a delay of
    // n ms is n * TPMS_LONG ticks or more); ftmr counts raw ticks
    reg [15:0] tmr = 0;
    reg [15:0] tpre = 0;
    reg [15:0] ftmr = 0;
    wire [15:0] rf_ticks   = (q_rf < 16'd10) ? 16'd10 : q_rf;
    wire [15:0] tail_ticks = (q_tail < 16'd1) ? 16'd1 : q_tail;
    wire [15:0] rel_ticks  = 16'd10;
    reg req_d = 1'b0;
    always @(posedge clk) begin
        req_d <= req;
        if (clr_ev) fault <= fault & ~q_clr;
        if (tmr != 0) begin
            if (tpre == TPMS_LONG - 1) begin tpre <= 0; tmr <= tmr - 1'b1; end
            else tpre <= tpre + 1'b1;
        end
        if (ftmr != 0) ftmr <= ftmr - 1'b1;
        case (state)
        S_IDLE: begin
            ptt_pa <= 1'b0; ptt_exp <= 1'b0; rf_gate <= 1'b0; tx_active <= 1'b0;
            path <= q_path; band <= q_band; sb <= q_sb; pre <= q_pre;
            if (req && start_ok) begin
                tx_active <= 1'b1;
                ptt_pa    <= (q_path == 3'd1);
                ptt_exp   <= s_exp_en;
                tmr <= rf_ticks; tpre <= 0;
                state     <= S_SETUP;
            end else if (req && !req_d) begin
                fault[F_REJ] <= 1'b1;                 // request refused
            end
        end
        S_SETUP, S_ON, S_TAIL: begin
            if (run_bad != 8'd0) begin
                rf_gate   <= 1'b0;
                fault     <= fault | run_bad;
                last_drop <= run_bad;
                ftmr      <= FAULT_TICKS;
                state     <= S_FTAIL;
            end else if (state == S_SETUP) begin
                if (!req) begin
                    tmr <= rel_ticks; tpre <= 0; ptt_pa <= 1'b0; ptt_exp <= 1'b0; state <= S_REL;
                end else if (tmr == 0) begin
                    rf_gate <= 1'b1; state <= S_ON;
                end
            end else if (state == S_ON) begin
                if (!req) begin
                    rf_gate <= 1'b0; tmr <= tail_ticks; tpre <= 0; state <= S_TAIL;
                end
            end else begin   // S_TAIL
                if (tmr == 0) begin
                    ptt_pa <= 1'b0; ptt_exp <= 1'b0; tmr <= rel_ticks; tpre <= 0; state <= S_REL;
                end
            end
        end
        S_FTAIL: begin
            rf_gate <= 1'b0;
            if (ftmr == 0) begin
                ptt_pa <= 1'b0; ptt_exp <= 1'b0; tmr <= rel_ticks; tpre <= 0; state <= S_REL;
            end
        end
        S_REL: begin
            rf_gate <= 1'b0; ptt_pa <= 1'b0; ptt_exp <= 1'b0;
            if (tmr == 0) begin tx_active <= 1'b0; state <= S_IDLE; end
        end
        default: begin
            rf_gate <= 1'b0; ptt_pa <= 1'b0; ptt_exp <= 1'b0; state <= S_REL; tmr <= rel_ticks; tpre <= 0;
        end
        endcase
    end
endmodule

`default_nettype wire
