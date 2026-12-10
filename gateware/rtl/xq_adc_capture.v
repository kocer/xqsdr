// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// AD9251 capture, interleaved CMOS output on port A (ADC register 0x14
// bit 5), hardware/TIMING.md 4.1 and rule G1.
// DCOA runs at the sample rate (80 MHz). Each data pin carries channel A
// and channel B alternately, one word per DCO half period. Each pin:
// DELAYF (common setting for the 15 pins) -> IDDRX1F clocked by ADC_DCO.
// Without the delay the hold side fails by 3.7 ns; the delay is trained
// with the ADC test patterns (xq_adc_check).
// Which half period carries channel A: the swap input exchanges the two
// (find it with a test pattern on one channel only).
// Output (DCO domain, every clock): 14-bit twos complement per channel and
// the over-range bit of each word. offset_bin = 1 inverts the MSB (ADC
// register 0x14 bits 1:0 = 00).
`default_nettype none
`timescale 1ns/1ps

module xq_adc_capture #(
    parameter integer DEL_VALUE = 32
) (
    input  wire               dco,          // ADC_DCO, the clock
    input  wire        [13:0] d,            // ADC_D13..ADC_D0 pads
    input  wire               ovr,          // ADC_OR pad
    input  wire               dly_loadn,    // delay control (asynchronous,
    input  wire               dly_move,     // from slow register logic)
    input  wire               dly_dir,
    output wire               dly_cflag,
    input  wire               swap,         // quasi-static
    input  wire               offset_bin,   // quasi-static
    output reg  signed [13:0] a = 0,
    output reg  signed [13:0] b = 0,
    output reg                a_or = 1'b0,
    output reg                b_or = 1'b0
);
    wire [14:0] q0, q1, cf;
    genvar i;
    generate for (i = 0; i < 15; i = i + 1) begin : g_pin
        wire pin;
        if (i == 14) begin : g_or
            assign pin = ovr;
        end else begin : g_d
            assign pin = d[i];
        end
        wire dl;
        xq_idelay #(.DEL_VALUE(DEL_VALUE)) u_dly (
            .a(pin), .loadn(dly_loadn), .move(dly_move), .direction(dly_dir),
            .z(dl), .cflag(cf[i]));
        xq_iddr u_iddr (.clk(dco), .d(dl), .q0(q0[i]), .q1(q1[i]));
    end endgenerate
    assign dly_cflag = cf[0];

    wire sw, ob;
    xq_sync #(.W(2)) u_cfg (.clk(dco), .d({swap, offset_bin}), .q({sw, ob}));

    wire [14:0] wa = sw ? q1 : q0;
    wire [14:0] wb = sw ? q0 : q1;
    always @(posedge dco) begin
        a    <= {wa[13] ^ ob, wa[12:0]};
        b    <= {wb[13] ^ ob, wb[12:0]};
        a_or <= wa[14];
        b_or <= wb[14];
    end
endmodule

// Test-pattern checker for the delay training (DCO domain).
// For each channel: mode 0 = every word equals exp, mode 1 = words
// alternate between exp and ~exp (AD9251 0x0D: checkerboard, one/zero
// word toggle). A start pulse clears the counters and checks the next
// 2**16 words of each channel. Comparison is done on the raw word (before
// the offset-binary conversion and the sign).
module xq_adc_check #(
    parameter NB = 16
) (
    input  wire        clk,
    input  wire        start,        // pulse (DCO domain)
    input  wire [13:0] a,
    input  wire [13:0] b,
    input  wire [13:0] exp_a,
    input  wire [13:0] exp_b,
    input  wire        mode_a,
    input  wire        mode_b,
    output reg  [16:0] err_a = 0,    // saturating
    output reg  [16:0] err_b = 0,
    output reg         busy = 1'b0
);
    reg [NB:0] n = 0;
    reg [13:0] pa = 0, pb = 0;
    wire ok_a = mode_a ? ((a ^ pa) == 14'h3FFF) && (a == exp_a || a == ~exp_a) : (a == exp_a);
    wire ok_b = mode_b ? ((b ^ pb) == 14'h3FFF) && (b == exp_b || b == ~exp_b) : (b == exp_b);
    always @(posedge clk) begin
        pa <= a;
        pb <= b;
        if (start) begin
            err_a <= 0; err_b <= 0; n <= 0; busy <= 1'b1;
        end else if (busy) begin
            if (n != 0) begin   // the first word has no previous word
                if (!ok_a && !err_a[16]) err_a <= err_a + 1'b1;
                if (!ok_b && !err_b[16]) err_b <= err_b + 1'b1;
            end
            n <= n + 1'b1;
            if (n[NB]) busy <= 1'b0;
        end
    end
endmodule

`default_nettype wire
