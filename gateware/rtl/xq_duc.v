// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Transmit digital up-converter, DAC clock domain (160 MHz).
//   16-bit I/Q at fs / 2**(rlog + 1) (rlog 3..7: 10, 5, 2.5, 1.25, 0.625,
//   0.3125 MSPS at 160 MHz)
//   -> 32-tap interpolate-by-2 FIR (CIC pre-compensation, 4 DSP)
//   -> CIC interpolator, K = 5, rate 2**rlog
//   -> NCO and complex mixer (4 DSP): z = (I + jQ) * exp(+j*phi)
//   -> IQ correction and Q equaliser (3 DSP + 2 LUT multipliers, xq_iq_eq):
//        I' = gI * Re(z), Q' = 3-tap FIR(Im(z)) (centre gQ) + ph * Re(z)
//   -> DC offset, 14-bit saturation, offset binary (AD9744 is straight
//      binary).
// mode 0 (real, HF direct and the 60 MHz IF): DAC1 = I', DAC2 = mid-scale.
// mode 1 (IQ, ADL5375):                      DAC1 = I', DAC2 = Q'.
// Usable band +-0.35 x input rate (image rejection of the FIR >= 87 dB).
// Scale: |I + jQ| = 32767 gives a full-scale DAC sine (gain 1.0 = 0x8000).
// gate low: both DACs at mid-scale and no samples are taken from the
// stream (the stream waits in the FIFO).
`default_nettype none
`timescale 1ns/1ps

module xq_duc (
    input  wire               clk,
    input  wire               rst,
    input  wire        [2:0]  rlog,
    input  wire        [31:0] freq,
    input  wire               dither,
    input  wire               mode,       // 0 real, 1 IQ
    input  wire               gate,       // RF drive allowed
    input  wire               src_const,  // use const_i/const_q (calibration)
    input  wire signed [15:0] const_i,
    input  wire signed [15:0] const_q,
    input  wire        [15:0] gain_i,     // u1.15
    input  wire        [15:0] gain_q,     // u1.15
    input  wire signed [15:0] phase,      // s0.15, Q' += phase * I
    input  wire signed [15:0] eq_t1,      // s0.15 outer Q taps (xq_iq_eq)
    input  wire signed [15:0] eq_t3,
    input  wire        [2:0]  i_dly,      // integer delays (samples)
    input  wire        [2:0]  q_dly,
    input  wire signed [13:0] dc_i,
    input  wire signed [13:0] dc_q,
    // stream (first-word-fall-through FIFO)
    input  wire               s_valid,
    input  wire signed [15:0] s_i,
    input  wire signed [15:0] s_q,
    output wire               s_take,
    output reg                underflow = 1'b0,   // pulse
    // DAC data, offset binary, registered
    output reg         [13:0] dac1 = 14'h2000,
    output reg         [13:0] dac2 = 14'h2000
);
    // ---------------- sample source
    wire fir_req;
    reg  gate_r = 1'b0;
    always @(posedge clk) gate_r <= gate;
    wire use_stream = gate_r && !src_const;
    // one-sample prefetch register: the FIFO read does not depend on the
    // FIR request in the same clock (timing at 160 MHz)
    reg               nv = 1'b0;
    reg signed [15:0] ni = 0, nq = 0;
    // refill only when empty (the FIR takes one sample per 16 or more clocks)
    assign s_take = use_stream && s_valid && !nv;
    always @(posedge clk) begin
        if (rst || !use_stream) nv <= 1'b0;
        else if (s_take) begin nv <= 1'b1; ni <= s_i; nq <= s_q; end
        else if (fir_req) nv <= 1'b0;
    end
    wire signed [15:0] x_i = !gate_r ? 16'sd0 : src_const ? const_i : (nv ? ni : 16'sd0);
    wire signed [15:0] x_q = !gate_r ? 16'sd0 : src_const ? const_q : (nv ? nq : 16'sd0);
    always @(posedge clk) underflow <= fir_req && use_stream && !nv && !rst;

    // ---------------- FIR, x2
    wire cic_req, q_valid;
    wire signed [17:0] f_i, f_q;
    xq_fir_int2 #(.IW(16), .OW(18)) u_fir (
        .clk(clk), .rst(rst), .in_req(fir_req), .in_i(x_i), .in_q(x_q),
        .o_take(cic_req && q_valid), .o_i(f_i), .o_q(f_q), .o_valid(q_valid));

    // ---------------- CIC, x 2**rlog
    wire signed [17:0] c_i, c_q;
    xq_cic_int #(.K(5), .WIN(18), .WOUT(18), .RLMAX(7)) u_cic (
        .clk(clk), .rst(rst), .rlog(rlog), .in_req(cic_req),
        .in_i(q_valid ? f_i : 18'sd0), .in_q(q_valid ? f_q : 18'sd0),
        .out_i(c_i), .out_q(c_q));

    // ---------------- NCO and mixer
    wire signed [17:0] nc, ns;
    xq_nco u_nco (.clk(clk), .rst(rst), .ce(1'b1), .freq(freq), .dither(dither),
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
        .phase(phase), .tap1(eq_t1), .tap3(eq_t3),
        .i_dly(i_dly), .q_dly(q_dly), .out_i(ci), .out_q(cq));

    // ---------------- DAC scale (18 -> 14 bit), DC offset, saturation
    // two stages: scale and round, then DC offset and saturation
    reg signed [21:0] ui = 0, uq = 0;
    always @(posedge clk) begin
        ui <= ($signed(ci[24:0]) + 25'sd4) >>> 3;   // |ci|, |cq| < 2**20: fits 25 bits
        uq <= ($signed(cq[24:0]) + 25'sd4) >>> 3;
    end
    function [13:0] dacw(input signed [21:0] v, input signed [13:0] dc);
        reg signed [22:0] t;
        begin
            t = v + dc;
            if (t > 23'sd8191)       t = 23'sd8191;
            else if (t < -23'sd8192) t = -23'sd8192;
            dacw = {~t[13], t[12:0]};
        end
    endfunction
    always @(posedge clk) begin
        if (rst || !gate_r) begin
            dac1 <= 14'h2000;
            dac2 <= 14'h2000;
        end else begin
            dac1 <= dacw(ui, dc_i);
            dac2 <= mode ? dacw(uq, dc_q) : 14'h2000;
        end
    end
endmodule

`default_nettype wire
