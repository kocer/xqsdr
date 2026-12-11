// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Transmit digital up-converter, DAC clock domain (160 MHz).
//   16-bit I/Q at fs / 2**(rlog + 1) (rlog 3..7: 10, 5, 2.5, 1.25, 0.625,
//   0.3125 MSPS at 160 MHz)
//   -> 32-tap interpolate-by-2 FIR (CIC pre-compensation, 4 DSP)
//   -> CIC interpolator, K = 5, rate 2**rlog
//   -> NCO and complex mixer (4 DSP): z = (I + jQ) * exp(+j*phi)
//   -> IQ correction and 8-tap Q equaliser (11 DSP, xq_iq_eq, TIMING.md G10):
//        I' = gI * Re(z), Q' = gQ * FIR8(Im(z)) + ph * Re(z)
//   -> DC offset, 14-bit saturation, offset binary (AD9744 is straight
//      binary).
// out_mode (TX_OUT_MODE): 0 zeros, 1 real (DAC1 = I', DAC2 mid-scale),
// 2 complex (DAC1 = I', DAC2 = Q').
// Usable band +-0.35 x input rate (image rejection of the FIR >= 87 dB).
// Scale: |I + jQ| = 32767 gives a full-scale DAC sine (gain 1.0 = 0x8000).
// Bursts (PROTOCOL.md 5.1): the stream words are {first, timed, last, eob,
// I, Q}. Idle: the filters are held in reset (output zero). A first
// sample of a TIMED packet starts the filters when t_now + start_lat >=
// its time stamp (start_lat = DUC_DELAY: the release-to-DAC delay, so
// the sample leaves the DAC at the time stamp); if that time is already
// past, the packet is dropped (late pulse). Other samples start at once.
// After the last sample of an EOB packet the filters run 32 x the
// interpolation factor with zero input, then go idle. A missing sample
// while running gives a zero sample and an underflow pulse.
// gate low (no RF drive): DAC outputs at mid-scale; samples are still taken
// (PROTOCOL.md 10.1 rule 7).
`default_nettype none
`timescale 1ns/1ps

module xq_duc (
    input  wire               clk,
    input  wire               rst,
    input  wire        [2:0]  rlog,
    input  wire        [31:0] freq,
    input  wire               dither,
    input  wire        [1:0]  out_mode,
    input  wire               gate,       // RF drive allowed
    input  wire               src_const,  // use const_i/const_q (calibration)
    input  wire signed [15:0] const_i,
    input  wire signed [15:0] const_q,
    input  wire signed [17:0] gain_i,     // 1.0 = 0x8000
    input  wire signed [17:0] gain_q,
    input  wire signed [15:0] phase,      // s0.15, Q' += phase * I
    input  wire        [143:0] taps,      // Q FIR (xq_iq_eq)
    input  wire        [2:0]  i_dly,      // integer delays (samples)
    input  wire        [2:0]  q_dly,
    input  wire signed [13:0] dc_i,
    input  wire signed [13:0] dc_q,
    input  wire        [12:0] lim,        // hard amplitude limit, DAC LSB (|v| <= lim, <= 8191)
    input  wire               mute,       // synchronised PA interlock open: mid-scale now
    // stream (first-word-fall-through FIFO): {first, timed, last, eob, I, Q}
    input  wire               s_valid,
    input  wire        [35:0] s_d,
    output wire               s_take,
    // time stamps of TIMED packets, time (80 MHz ticks)
    input  wire               ts_valid,
    input  wire        [63:0] ts_data,
    output reg                ts_take = 1'b0,
    input  wire        [63:0] t_now,
    input  wire        [15:0] start_lat,
    output reg                underflow = 1'b0,   // pulse
    output reg                late = 1'b0,        // pulse
    output wire               running,
    output reg         [15:0] delay_ticks = 0,  // DUC_DELAY (80 MHz ticks) for rlog
    // DAC data, offset binary, registered
    output reg         [13:0] dac1 = 14'h2000,
    output reg         [13:0] dac2 = 14'h2000
);
    // ---------------- sample source and burst control
    wire fir_req;
    reg  gate_r = 1'b0;
    always @(posedge clk) gate_r <= gate;
    // one-sample prefetch register (timing at 160 MHz)
    reg               nv = 1'b0;
    reg        [3:0]  nt = 0;              // first, timed, last, eob
    reg signed [15:0] ni = 0, nq = 0;
    localparam B_IDLE = 2'd0, B_RUN = 2'd1, B_FLUSH = 2'd2, B_DROP = 2'd3;
    reg  [1:0]  bst = B_IDLE;
    reg  [13:0] fl_n = 0;                  // counts down to -1 (bit 13: done, no compare)
    reg         go = 1'b0;
    reg  [63:0] t_go = 0;
    reg         tsr = 1'b0;                // time stamp of the head is loaded
    reg         tsv = 1'b0;                // ... and the compare flags are valid
    reg         t_eq = 1'b0, t_gt = 1'b0;  // registered 64-bit compares (timing)
    // 64-bit compares in two stages (timing at 160 MHz; t_now changes every
    // second clock)
    reg [3:0] eqk = 0, gtk = 0;           // per 16-bit quarter
    reg tsv0 = 1'b0;
    reg [63:0] tn = 0;                   // local copy of the time (routing distance)
    integer qk;
    always @(posedge clk) begin
        tn <= t_now;
        for (qk = 0; qk < 4; qk = qk + 1) begin
            eqk[qk] <= (tn[16*qk +: 16] == t_go[16*qk +: 16]);
            gtk[qk] <= (tn[16*qk +: 16] >  t_go[16*qk +: 16]);
        end
        t_eq <= &eqk;
        t_gt <= gtk[3] || (eqk[3] && (gtk[2] || (eqk[2] && (gtk[1] || (eqk[1] && gtk[0])))));
        tsv0 <= tsr && !ts_take;
        tsv  <= tsv0 && tsr;
    end
    // filter reset, registered (timing): release one clock after the state
    reg  drst = 1'b1;
    always @(posedge clk) drst <= rst || (bst == B_IDLE) || (bst == B_DROP) || (bst == B_FLUSH && fl_n[13]);
    assign running = !drst;
    // filter reset: a separate register (large fan-out, timing), one clock later
    reg  frst = 1'b1;
    always @(posedge clk) frst <= drst && !src_const;
    wire head_timed = nv && nt[3] && nt[2];
    // a TIMED packet in the middle of a run ends the run (no EOB was sent)
    reg  own = 1'b0;                       // the head started this run
    wire use_n = (bst == B_RUN) && nv && (!head_timed || own);
    // the FIR takes x_i in the clock of fir_req; the control reacts one
    // clock later (timing): hit = the head sample was taken, miss = none
    reg  hit = 1'b0, miss = 1'b0, h_tl = 1'b0, m_tm = 1'b0;
    always @(posedge clk) begin
        hit  <= (bst == B_RUN) && fir_req && use_n && !rst;
        miss <= (bst == B_RUN) && fir_req && !use_n && !rst;
        h_tl <= nt[1] && nt[0];            // last sample of an EOB packet
        m_tm <= head_timed;
    end
    wire n_pop = hit || (bst == B_DROP && nv);
    // refill only when empty (the FIR takes one sample per 16 or more clocks)
    assign s_take = s_valid && !nv && !rst;
    always @(posedge clk) begin
        if (rst) nv <= 1'b0;
        else if (s_take) begin nv <= 1'b1; nt <= s_d[35:32]; ni <= s_d[31:16]; nq <= s_d[15:0]; end
        else if (n_pop) nv <= 1'b0;
    end
    always @(posedge clk) begin
        if (rst || n_pop) own <= 1'b0;
        else if (bst == B_IDLE && head_timed && tsr && tsv && t_eq && !t_gt) own <= 1'b1;
    end
    always @(posedge clk) begin
        ts_take   <= 1'b0;
        late      <= 1'b0;
        underflow <= 1'b0;
        if (rst) begin
            bst <= B_IDLE; tsr <= 1'b0; go <= 1'b0;
        end else case (bst)
        B_IDLE: begin
            go <= 1'b0;
            if (head_timed) begin
                if (!tsr && ts_valid && !ts_take) begin
                    t_go <= ts_data - {48'd0, start_lat} - 64'd2;   // -2: compare pipeline (2 stages)
                    tsr <= 1'b1; ts_take <= 1'b1;
                end else if (tsr && tsv) begin
                    if (t_gt) begin late <= 1'b1; tsr <= 1'b0; bst <= B_DROP; end
                    else if (t_eq) begin tsr <= 1'b0; bst <= B_RUN; end
                end
            end else if (nv) bst <= B_RUN;
        end
        B_DROP: if (nv && nt[1]) bst <= B_IDLE;          // last sample of the late packet
        B_RUN: begin
            if (hit && h_tl) begin
                bst <= B_FLUSH; fl_n <= ({1'b0, 13'd32 << rlog}) - 14'd1;
            end else if (miss) begin
                if (m_tm) begin bst <= B_FLUSH; fl_n <= ({1'b0, 13'd32 << rlog}) - 14'd1; end
                else underflow <= 1'b1;
            end
        end
        default: begin                                   // B_FLUSH
            if (fl_n[13]) bst <= B_IDLE;
            else fl_n <= fl_n - 1'b1;
        end
        endcase
    end
    // release-to-DAC delay of the impulse-response peak, in 80 MHz ticks
    // (measured: sim/tb_txburst.v; it checks these values)
    always @(posedge clk) case (rlog)
        3'd3: delay_ticks <= 16'd101;
        3'd4: delay_ticks <= 16'd177;
        3'd5: delay_ticks <= 16'd321;
        3'd6: delay_ticks <= 16'd625;
        default: delay_ticks <= 16'd1233;
    endcase
    wire feed = (bst == B_RUN) && use_n;
    wire signed [15:0] x_i = src_const ? const_i : (feed ? ni : 16'sd0);
    wire signed [15:0] x_q = src_const ? const_q : (feed ? nq : 16'sd0);

    // ---------------- FIR, x2
    wire cic_req, q_valid;
    wire signed [17:0] f_i, f_q;
    xq_fir_int2 #(.IW(16), .OW(18)) u_fir (
        .clk(clk), .rst(frst), .in_req(fir_req), .in_i(x_i), .in_q(x_q),
        .o_take(cic_req && q_valid), .o_i(f_i), .o_q(f_q), .o_valid(q_valid));

    // ---------------- CIC, x 2**rlog
    wire signed [17:0] c_i, c_q;
    xq_cic_int #(.K(5), .WIN(18), .WOUT(18), .RLMAX(7)) u_cic (
        .clk(clk), .rst(frst), .rlog(rlog), .in_req(cic_req),
        .in_i(q_valid ? f_i : 18'sd0), .in_q(q_valid ? f_q : 18'sd0),
        .out_i(c_i), .out_q(c_q));

    // ---------------- NCO and mixer
    wire signed [17:0] nc, ns;
    xq_nco #(.OREG(1)) u_nco (.clk(clk), .rst(rst), .ce(1'b1), .freq(freq), .dither(dither),
                  .cos_o(nc), .sin_o(ns));
    wire signed [35:0] p_ic, p_qs, p_is, p_qc;
    xq_mul u_m0 (.clk(clk), .a(c_i), .b(nc), .p(p_ic));
    xq_mul u_m1 (.clk(clk), .a(c_q), .b(ns), .p(p_qs));
    xq_mul u_m2 (.clk(clk), .a(c_i), .b(ns), .p(p_is));
    xq_mul u_m3 (.clk(clk), .a(c_q), .b(nc), .p(p_qc));

    function signed [17:0] sat18(input signed [36:0] v);
        sat18 = (v > 37'sd131071) ? 18'sd131071 : (v < -37'sd131072) ? -18'sd131072 : v[17:0];
    endfunction
    reg signed [36:0] d_re = 0, d_im = 0, s_re = 0, s_im = 0;
    reg signed [17:0] re = 0, im = 0;
    always @(posedge clk) begin
        d_re <= p_ic - p_qs;
        d_im <= p_is + p_qc;
        s_re <= (d_re + 37'sd65536) >>> 17;
        s_im <= (d_im + 37'sd65536) >>> 17;
        re   <= sat18(s_re);
        im   <= sat18(s_im);
    end

    // ---------------- IQ correction and Q-path equaliser
    wire signed [36:0] ci, cq;
    xq_iq_eq u_eq (.clk(clk), .re(re), .im(im), .gain_i(gain_i), .gain_q(gain_q),
        .phase(phase), .taps(taps),
        .i_dly(i_dly), .q_dly(q_dly), .out_i(ci), .out_q(cq));

    // ---------------- DAC scale (18 -> 14 bit), DC offset, saturation
    // two stages: scale and round, then DC offset and saturation
    reg signed [21:0] ui = 0, uq = 0;
    always @(posedge clk) begin
        ui <= ($signed(ci[24:0]) + 25'sd4) >>> 3;   // |ci|, |cq| < 2**20: fits 25 bits
        uq <= ($signed(cq[24:0]) + 25'sd4) >>> 3;
    end
    // DC offset add, then saturation and format (two stages: 160 MHz)
    reg signed [22:0] vi = 0, vq = 0;
    always @(posedge clk) begin
        vi <= ui + dc_i;
        vq <= uq + dc_q;
    end
    // clamp to +-lim (the band limit; lim <= 8191 is also the 14-bit range),
    // two stages (timing at 160 MHz): compare, then select and format
    reg signed [22:0] wi = 0, wq = 0;
    reg        [12:0] lr = 13'd0;
    reg               hi_i = 1'b0, lo_i = 1'b0, hi_q = 1'b0, lo_q = 1'b0;
    reg signed [13:0] lp = 0, ln = 0;
    always @(posedge clk) begin
        lr   <= lim;
        lp   <= $signed({1'b0, lim});
        ln   <= -$signed({1'b0, lim});
        wi   <= vi;
        wq   <= vq;
        hi_i <= (vi > $signed({10'd0, lr}));
        lo_i <= (vi < -$signed({10'd0, lr}));
        hi_q <= (vq > $signed({10'd0, lr}));
        lo_q <= (vq < -$signed({10'd0, lr}));
    end
    function [13:0] fmt(input signed [13:0] c);
        fmt = {~c[13], c[12:0]};
    endfunction
    reg [1:0] om = 2'd0;
    always @(posedge clk) begin
        om <= out_mode;
        dac1 <= (!gate_r || mute || om == 2'd0) ? 14'h2000 :
                fmt(hi_i ? lp : lo_i ? ln : wi[13:0]);
        dac2 <= (!gate_r || mute || om != 2'd2) ? 14'h2000 :
                fmt(hi_q ? lp : lo_q ? ln : wq[13:0]);
    end
endmodule

`default_nettype wire
