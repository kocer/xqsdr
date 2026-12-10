// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Frequency measurement for the digital GPS discipline (DECISIONS.md 4).
// The FPGA only measures; the host computes the ppm error and corrects the
// NCO words, the MAX2871 settings and the reported sample rate.
//   pps160  160 MHz cycles between the last two GPS PPS edges (nominal
//           160e6): XO error against GPS, +-1 count = 6.25 ppb per second.
//   pps40   TCXO cycles between the last two PPS edges (nominal 40e6).
//   gate160 160 MHz cycles in GATE TCXO cycles (nominal 160e6 for
//           GATE = 40e6): XO against TCXO without GPS (holdover).
//   gateref EXP_REF_IN rising edges in the same gate (10e6 for a 10 MHz
//           external reference).
//   ts_pps  ADC sample counter (80 MHz) at the last PPS: aligns the RX
//           frame time stamps with GPS time.
// Every value has an update counter in the clk100 domain.
`default_nettype none
`timescale 1ns/1ps

module xq_gpsdo #(
    parameter integer GATE = 40000000
) (
    input  wire        clk160,
    input  wire        clk_tcxo,
    input  wire        clk_adc,
    input  wire [63:0] adc_ts,       // clk_adc domain
    input  wire        pps_in,       // GPS_PPS pad (asynchronous)
    input  wire        ref_in,       // EXP_REF_IN pad (asynchronous, <= 40 MHz)
    input  wire        clk100,
    output wire [31:0] pps160,
    output wire [31:0] pps40,
    output wire [31:0] gate160,
    output wire [31:0] gateref,
    output wire [63:0] ts_pps,
    output reg  [15:0] pps_seq = 0,
    output reg  [15:0] gate_seq = 0
);
    // ---- 160 MHz domain
    wire pps_a;
    xq_sync u_p160 (.clk(clk160), .d(pps_in), .q(pps_a));
    reg  pps_a_d = 1'b0;
    reg  [31:0] ctr = 0, ctr_pps = 0, ctr_gate = 0, d_pps = 0, d_gate = 0, rcnt = 0, d_ref = 0;
    reg  ld_pps = 1'b0, ld_gate = 1'b0;
    wire gate_s;
    reg  gate_d = 1'b0;
    wire ref_s;
    reg  ref_d = 1'b0;
    xq_sync u_ref (.clk(clk160), .d(ref_in), .q(ref_s));
    always @(posedge clk160) begin
        ctr <= ctr + 1'b1;
        pps_a_d <= pps_a;
        gate_d <= gate_s;
        ref_d <= ref_s;
        ld_pps <= 1'b0;
        ld_gate <= 1'b0;
        if (pps_a && !pps_a_d) begin
            d_pps <= ctr - ctr_pps; ctr_pps <= ctr; ld_pps <= 1'b1;
        end
        if (gate_s ^ gate_d) begin
            d_gate <= ctr - ctr_gate; ctr_gate <= ctr; ld_gate <= 1'b1;
            d_ref <= rcnt + (ref_s && !ref_d);
            rcnt <= 0;
        end else if (ref_s && !ref_d) begin
            rcnt <= rcnt + 1'b1;
        end
    end

    // ---- TCXO domain
    wire pps_t;
    xq_sync u_pt (.clk(clk_tcxo), .d(pps_in), .q(pps_t));
    reg  pps_t_d = 1'b0, gtgl = 1'b0, ld40 = 1'b0;
    reg  [31:0] tctr = 0, tc_pps = 0, d40 = 0, gcnt = 0;
    always @(posedge clk_tcxo) begin
        tctr <= tctr + 1'b1;
        pps_t_d <= pps_t;
        ld40 <= 1'b0;
        if (pps_t && !pps_t_d) begin d40 <= tctr - tc_pps; tc_pps <= tctr; ld40 <= 1'b1; end
        if (gcnt == GATE - 1) begin gcnt <= 0; gtgl <= ~gtgl; end
        else gcnt <= gcnt + 1'b1;
    end
    xq_sync u_gs (.clk(clk160), .d(gtgl), .q(gate_s));

    // ---- ADC domain: sample counter at PPS
    wire pps_c;
    xq_sync u_pc (.clk(clk_adc), .d(pps_in), .q(pps_c));
    reg pps_c_d = 1'b0, ld_ts = 1'b0;
    reg [63:0] ts_c = 0;
    always @(posedge clk_adc) begin
        pps_c_d <= pps_c;
        ld_ts <= pps_c && !pps_c_d;
        if (pps_c && !pps_c_d) ts_c <= adc_ts;
    end

    // ---- to clk100
    wire u1, u2;
    xq_bus_sync #(.W(32)) s_pps (.src_clk(clk160), .src_load(ld_pps), .src_d(d_pps),
        .dst_clk(clk100), .dst_q(pps160), .dst_upd(u1));
    xq_bus_sync #(.W(64)) s_gate (.src_clk(clk160), .src_load(ld_gate), .src_d({d_gate, d_ref}),
        .dst_clk(clk100), .dst_q({gate160, gateref}), .dst_upd(u2));
    xq_bus_sync #(.W(32)) s_40 (.src_clk(clk_tcxo), .src_load(ld40), .src_d(d40),
        .dst_clk(clk100), .dst_q(pps40), .dst_upd());
    xq_bus_sync #(.W(64)) s_ts (.src_clk(clk_adc), .src_load(ld_ts), .src_d(ts_c),
        .dst_clk(clk100), .dst_q(ts_pps), .dst_upd());
    always @(posedge clk100) begin
        if (u1) pps_seq  <= pps_seq + 1'b1;
        if (u2) gate_seq <= gate_seq + 1'b1;
    end
endmodule

// Clock activity detector: alive = the signal toggled in the last 2**16
// clk cycles (655 us at 100 MHz). Feed a slow toggle (a counter bit) of
// the watched clock domain, not the clock itself.
module xq_alive (
    input  wire clk,
    input  wire sig,
    output reg  alive = 1'b0
);
    wire s;
    xq_sync u_s (.clk(clk), .d(sig), .q(s));
    reg sd = 1'b0;
    reg [16:0] t = 17'h10000;
    always @(posedge clk) begin
        sd <= s;
        if (s ^ sd) t <= 0;
        else if (!t[16]) t <= t + 1'b1;
        alive <= !t[16];
    end
endmodule

`default_nettype wire
