// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Receive digital down-converter, one ADC channel.
//   NCO (f = freq * fs / 2**32) -> real-to-complex mixer (2 DSP)
//   -> CIC decimator, K = 5, rate 2**rlog (rlog 2..7)
//   -> 48-tap compensating FIR, decimate by 2 (6 DSP)
//   -> 16-bit I/Q, scale 2**gain.
// Output rate: fs / 2**(rlog + 1). At fs = 80 MSPS: 10, 5, 2.5, 1.25,
// 0.625, 0.3125 MSPS. Usable band: +-0.4 x output rate (alias rejection
// >= 85 dB, pass-band ripple < 0.05 dB for rlog >= 3, < 0.2 dB at rlog 2).
// Scale: a full-scale ADC sine at the NCO frequency gives |I + jQ| =
// 16384 * 2**gain (the real-to-complex conversion halves the amplitude).
// Sign convention: I + jQ = x * exp(-j*phi): +f_nco moves to 0 Hz.
`default_nettype none
`timescale 1ns/1ps

module xq_ddc (
    input  wire               clk,
    input  wire               rst,
    input  wire signed [13:0] x,
    input  wire        [31:0] freq,
    input  wire               dither,
    input  wire        [2:0]  rlog,
    input  wire        [2:0]  gain,       // 0-7 (RX_DDC_GAIN)
    output wire               out_v,
    output wire signed [15:0] out_i,
    output wire signed [15:0] out_q,
    output wire               sat,
    output reg         [15:0] delay_ticks = 0   // DDC_DELAY: group delay, input to output (sim/tb_ddcdelay.v)
);
    always @(posedge clk) case (rlog)
        3'd2: delay_ticks <= 16'd134;
        3'd3: delay_ticks <= 16'd237;
        3'd4: delay_ticks <= 16'd445;
        3'd5: delay_ticks <= 16'd861;
        3'd6: delay_ticks <= 16'd1693;
        default: delay_ticks <= 16'd3357;
    endcase
    wire signed [17:0] nco_c, nco_s;
    xq_nco u_nco (.clk(clk), .rst(rst), .ce(1'b1), .freq(freq), .dither(dither),
                  .cos_o(nco_c), .sin_o(nco_s));

    wire signed [31:0] pc, ps;
    xq_mul #(.AW(14), .BW(18)) u_mc (.clk(clk), .a(x), .b(nco_c), .p(pc));
    xq_mul #(.AW(14), .BW(18)) u_ms (.clk(clk), .a(x), .b(nco_s), .p(ps));

    // scale to 18 bits: ADC full scale (8192) x 131071 / 8192
    reg signed [17:0] mi = 0, mq = 0;
    wire signed [31:0] rc = (pc + 32'sd4096) >>> 13;
    wire signed [31:0] rs = (ps + 32'sd4096) >>> 13;
    always @(posedge clk) begin
        mi <= rc[17:0];
        mq <= -rs[17:0];
    end

    wire               cic_v;
    wire signed [16:0] cic_i, cic_q;
    xq_cic_dec #(.K(5), .WIN(18), .WOUT(17), .RLMAX(7)) u_cic (
        .clk(clk), .rst(rst), .rlog(rlog), .in_v(1'b1), .in_i(mi), .in_q(mq),
        .out_v(cic_v), .out_i(cic_i), .out_q(cic_q));

    xq_fir_dec2 #(.IW(17), .OW(16)) u_fir (
        .clk(clk), .rst(rst), .gain(gain), .in_v(cic_v), .in_i(cic_i), .in_q(cic_q),
        .out_v(out_v), .out_i(out_i), .out_q(out_q), .sat(sat));
endmodule

`default_nettype wire
