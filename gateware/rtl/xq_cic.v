// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// CIC filters, two rails (I and Q), differential delay 1, rate 2**rlog.
//   xq_cic_dec: K integrators at the input rate, K combs at the output
//               rate. DC gain is normalised: y = x / 2 (WOUT = WIN - 1).
//   xq_cic_int: K combs at the input rate, zero stuffing, K integrators at
//               the output rate. DC gain is normalised: y = x.
// Register widths use two's complement wrap-around (Hogenauer):
//   decimator    W = WIN + K * RLMAX
//   interpolator W = WIN + (K - 1) * RLMAX + 1
// Change rlog only while rst is high.
`default_nettype none
`timescale 1ns/1ps

module xq_cic_dec #(
    parameter K     = 5,
    parameter WIN   = 18,
    parameter WOUT  = 17,
    parameter RLMAX = 7
) (
    input  wire                   clk,
    input  wire                   rst,
    input  wire [2:0]             rlog,
    input  wire                   in_v,
    input  wire signed [WIN-1:0]  in_i,
    input  wire signed [WIN-1:0]  in_q,
    output reg                    out_v = 1'b0,
    output reg  signed [WOUT-1:0] out_i = 0,
    output reg  signed [WOUT-1:0] out_q = 0
);
    localparam W = WIN + K * RLMAX;

    // ---------------- integrators (input rate)
    wire signed [W-1:0] int_i [0:K];
    wire signed [W-1:0] int_q [0:K];
    assign int_i[0] = {{(W-WIN){in_i[WIN-1]}}, in_i};
    assign int_q[0] = {{(W-WIN){in_q[WIN-1]}}, in_q};
    genvar g;
    generate for (g = 0; g < K; g = g + 1) begin : g_int
        reg signed [W-1:0] ai = 0, aq = 0;
        always @(posedge clk) begin
            if (rst) begin
                ai <= 0; aq <= 0;
            end else if (in_v) begin
                ai <= ai + int_i[g];
                aq <= aq + int_q[g];
            end
        end
        assign int_i[g+1] = ai;
        assign int_q[g+1] = aq;
    end endgenerate

    // ---------------- decimation
    reg [RLMAX-1:0] cnt = 0;
    reg             dv  = 1'b0;
    reg signed [W-1:0] di = 0, dq = 0;
    wire [RLMAX-1:0] last = (1 << rlog) - 1;
    always @(posedge clk) begin
        dv <= 1'b0;
        if (rst) begin
            cnt <= 0;
        end else if (in_v) begin
            if (cnt == last) begin
                cnt <= 0;
                dv  <= 1'b1;
                di  <= int_i[K];
                dq  <= int_q[K];
            end else begin
                cnt <= cnt + 1'b1;
            end
        end
    end

    // ---------------- combs (output rate), one pipeline stage each
    wire signed [W-1:0] cb_i [0:K];
    wire signed [W-1:0] cb_q [0:K];
    wire [K:0] cb_v;
    assign cb_i[0] = di;
    assign cb_q[0] = dq;
    assign cb_v[0] = dv;
    generate for (g = 0; g < K; g = g + 1) begin : g_comb
        reg signed [W-1:0] zi = 0, zq = 0, yi = 0, yq = 0;
        reg v = 1'b0;
        always @(posedge clk) begin
            v <= 1'b0;
            if (rst) begin
                zi <= 0; zq <= 0;
            end else if (cb_v[g]) begin
                yi <= cb_i[g] - zi;
                yq <= cb_q[g] - zq;
                zi <= cb_i[g];
                zq <= cb_q[g];
                v  <= 1'b1;
            end
        end
        assign cb_i[g+1] = yi;
        assign cb_q[g+1] = yq;
        assign cb_v[g+1] = v;
    end endgenerate

    // ---------------- gain: divide by 2**(K*rlog + WIN - WOUT), round, saturate.
    // The DC gain is normalised, so the result fits WOUT bits (+1 for the
    // rounding): select a WOUT+2 bit window with a mux on rlog (no barrel
    // shifter on the W-bit word), round, saturate.
    // (function + assign: evaluated at time zero in every simulator)
    function [WOUT+1:0] win(input [W+2:0] x, input [2:0] rl);
        integer r;
        begin
            win = 0;
            for (r = 1; r <= RLMAX; r = r + 1)
                if (rl == r) win = x[K * r + (WIN - WOUT) - 1 +: WOUT + 2];
        end
    endfunction
    wire [WOUT+1:0] wi = win({{3{cb_i[K][W-1]}}, cb_i[K]}, rlog);
    wire [WOUT+1:0] wq = win({{3{cb_q[K][W-1]}}, cb_q[K]}, rlog);
    reg signed [WOUT+1:0] ri = 0, rq = 0;
    reg rv = 1'b0;
    always @(posedge clk) begin
        rv <= cb_v[K] && !rst;
        ri <= ($signed(wi) + 1) >>> 1;
        rq <= ($signed(wq) + 1) >>> 1;
    end
    localparam signed [WOUT+1:0] MAXV = (1 <<< (WOUT - 1)) - 1;
    localparam signed [WOUT+1:0] MINV = -(1 <<< (WOUT - 1));
    always @(posedge clk) begin
        out_v <= rv;
        out_i <= (ri > MAXV) ? MAXV[WOUT-1:0] : (ri < MINV) ? MINV[WOUT-1:0] : ri[WOUT-1:0];
        out_q <= (rq > MAXV) ? MAXV[WOUT-1:0] : (rq < MINV) ? MINV[WOUT-1:0] : rq[WOUT-1:0];
    end
endmodule

module xq_cic_int #(
    parameter K     = 5,
    parameter WIN   = 18,
    parameter WOUT  = 18,
    parameter RLMAX = 7
) (
    input  wire                   clk,
    input  wire                   rst,
    input  wire [2:0]             rlog,       // input period 2**rlog clocks (>= K+1)
    output wire                   in_req,     // in_* is taken in this cycle
    input  wire signed [WIN-1:0]  in_i,
    input  wire signed [WIN-1:0]  in_q,
    output reg  signed [WOUT-1:0] out_i = 0,  // one sample per clock
    output reg  signed [WOUT-1:0] out_q = 0
);
    localparam W = WIN + (K - 1) * RLMAX + 1;

    // in_req is a register (no reset or compare logic in front of the
    // consumer's FIFO): high in the clock after cnt == last
    reg [RLMAX-1:0] cnt = 0;
    reg [RLMAX-1:0] last = 0;
    reg             req = 1'b0;
    assign in_req = req;
    always @(posedge clk) begin
        last <= (1 << rlog) - 1;
        if (rst) begin
            cnt <= 0; req <= 1'b0;
        end else begin
            cnt <= (cnt == last) ? {RLMAX{1'b0}} : cnt + 1'b1;
            req <= (cnt == last);
        end
    end

    // ---------------- combs (input rate)
    wire signed [W-1:0] cb_i [0:K];
    wire signed [W-1:0] cb_q [0:K];
    wire [K:0] cb_v;
    // input register (the sample comes from a LUT RAM read)
    reg signed [WIN-1:0] xi = 0, xq = 0;
    reg xv = 1'b0;
    always @(posedge clk) begin
        xv <= in_req;
        if (in_req) begin xi <= in_i; xq <= in_q; end
    end
    assign cb_i[0] = {{(W-WIN){xi[WIN-1]}}, xi};
    assign cb_q[0] = {{(W-WIN){xq[WIN-1]}}, xq};
    assign cb_v[0] = xv && !rst;
    genvar g;
    generate for (g = 0; g < K; g = g + 1) begin : g_comb
        reg signed [W-1:0] zi = 0, zq = 0, yi = 0, yq = 0;
        reg v = 1'b0;
        always @(posedge clk) begin
            v <= 1'b0;
            if (rst) begin
                zi <= 0; zq <= 0;
            end else if (cb_v[g]) begin
                yi <= cb_i[g] - zi;
                yq <= cb_q[g] - zq;
                zi <= cb_i[g];
                zq <= cb_q[g];
                v  <= 1'b1;
            end
        end
        assign cb_i[g+1] = yi;
        assign cb_q[g+1] = yq;
        assign cb_v[g+1] = v;
    end endgenerate

    // ---------------- zero stuffing and integrators (output rate)
    wire signed [W-1:0] int_i [0:K];
    wire signed [W-1:0] int_q [0:K];
    assign int_i[0] = cb_v[K] ? cb_i[K] : {W{1'b0}};
    assign int_q[0] = cb_v[K] ? cb_q[K] : {W{1'b0}};
    generate for (g = 0; g < K; g = g + 1) begin : g_int
        reg signed [W-1:0] ai = 0, aq = 0;
        always @(posedge clk) begin
            if (rst) begin
                ai <= 0; aq <= 0;
            end else begin
                ai <= ai + int_i[g];
                aq <= aq + int_q[g];
            end
        end
        assign int_i[g+1] = ai;
        assign int_q[g+1] = aq;
    end endgenerate

    // ---------------- gain: divide by 2**(rlog*(K-1) + WIN - WOUT) (truncate),
    // output window selected with an AND-OR mux on a local one-hot select
    // (timing: the select flip-flops sit next to the mux)
    reg [RLMAX:1] sel = 0;
    integer r;
    always @(posedge clk)
        for (r = 1; r <= RLMAX; r = r + 1) sel[r] <= (rlog == r);
    function [WOUT-1:0] win(input [W-1:0] x, input [RLMAX:1] oh);
        integer q;
        begin
            win = 0;
            for (q = 1; q <= RLMAX; q = q + 1)
                win = win | ({WOUT{oh[q]}} & x[(K - 1) * q + (WIN - WOUT) +: WOUT]);
        end
    endfunction
    wire [WOUT-1:0] ti = win(int_i[K], sel);
    wire [WOUT-1:0] tq = win(int_q[K], sel);
    always @(posedge clk) begin
        out_i <= ti;
        out_q <= tq;
    end
endmodule

`default_nettype wire
