// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Time-multiplexed FIR filters, two rails (I and Q).
//
// xq_fir_dec2: 48-tap symmetric decimate-by-2 FIR (CIC compensator).
//   Delay line: a 64-word circular buffer in block RAM, two copies per
//   lane (read ports for sample n-k and sample n-47+k). A pre-adder adds
//   each tap pair (k, 47-k), then M = 3 multipliers per rail work through
//   C = 8 pairs each. One output takes 8 clocks: the input period must be
//   4 clocks or more (CIC rate >= 4 at 80 MHz).
//   out = round(sum(h * x) / 2**SHIFT), saturated to OW bits.
//
// xq_fir_int2: 32-tap symmetric interpolate-by-2 FIR (CIC pre-compensator).
//   Even phase y0[n] = sum c[j] x[n-j], odd phase y1[n] = sum c[j]
//   x[n-15+j] (the odd-phase coefficients are the even ones reversed).
//   One multiplier per phase and rail (4 in total), 16 clocks per input.
//   The output pairs go to a 4-entry queue; the consumer takes y0 then y1.
`default_nettype none
`timescale 1ns/1ps

module xq_fir_dec2 #(
    parameter IW = 17,     // input width (pre-add result must fit 18 bits)
    parameter OW = 16
) (
    input  wire                 clk,
    input  wire                 rst,
    input  wire [2:0]           gain,    // output gain 2**gain (0-7)
    input  wire                 in_v,
    input  wire signed [IW-1:0] in_i,
    input  wire signed [IW-1:0] in_q,
    output reg                  out_v = 1'b0,
    output reg  signed [OW-1:0] out_i = 0,
    output reg  signed [OW-1:0] out_q = 0,
    output reg                  sat = 1'b0   // pulse: an output saturated
);
    localparam L  = 48;
    localparam M  = 3;
    localparam C  = L / 2 / M; // 8 clocks per output
    localparam AW = 36 + 5;    // accumulator width
    localparam signed [AW-1:0] Z = 0;

    // ---------------- delay line: circular buffer of 64 words {I, Q}.
    // Each lane has two copies (one per read port: sample n-k and sample
    // n-47+k), all written with every input sample (block RAM).
    reg  [5:0] wp = 0;           // address of the next write
    reg        ph = 1'b0;
    reg  [5:0] base = 0;         // address of the newest sample of this output
    wire shift = in_v && ph && !rst;
    always @(posedge clk) begin
        if (rst) begin
            ph <= 1'b0; wp <= 0;
        end else if (in_v) begin
            wp <= wp + 1'b1;
            ph <= ~ph;
            if (ph) base <= wp;
        end
    end

    // ---------------- sequencer: starts in the clock after the even sample
    reg [2:0] j = 0;
    reg       run = 1'b0;
    always @(posedge clk) begin
        if (rst) begin
            run <= 1'b0;
            j   <= 0;
        end else if (shift) begin
            run <= 1'b1;
            j   <= 0;
        end else if (run) begin
            j   <= j + 1'b1;
            if (j == C - 1) run <= 1'b0;
        end
    end
    wire first = run && (j == 0);
    wire lastc = run && (j == C - 1);
    // tags: t0 = address cycle, t1 = RAM data, t2 = pre-add, t3/t4 = multiplier
    reg v1 = 0, f1 = 0, l1 = 0, v2 = 0, f2 = 0, l2 = 0, v3 = 0, f3 = 0, l3 = 0;
    reg v4 = 0, f4 = 0, l4 = 0;
    always @(posedge clk) begin
        v1 <= run; f1 <= first; l1 <= lastc;
        v2 <= v1;  f2 <= f1;    l2 <= l1;
        v3 <= v2;  f3 <= f2;    l3 <= l2;
        v4 <= v3;  f4 <= f3;    l4 <= l3;
    end

    wire signed [AW-1:0] fin_i [0:M-1];
    wire signed [AW-1:0] fin_q [0:M-1];
    reg  fin_v = 1'b0;
    always @(posedge clk) fin_v <= v4 && l4;

    // the base of the running output (the write of the next samples does
    // not change it: base updates only at the next shift, 8+ clocks later)
    reg [5:0] rbase = 0;
    always @(posedge clk) if (shift) rbase <= wp;

    genvar m;
    generate for (m = 0; m < M; m = m + 1) begin : g_lane
        (* ram_style = "block" *) reg [2*IW-1:0] ma [0:63];
        (* ram_style = "block" *) reg [2*IW-1:0] mb [0:63];
        // the block RAM starts at 0 after configuration; after a stream
        // reset the first 24 outputs contain older samples (transient)
`ifndef SYNTHESIS
        integer z;
        initial for (z = 0; z < 64; z = z + 1) begin ma[z] = 0; mb[z] = 0; end
`endif
        always @(posedge clk) if (in_v && !rst) begin
            ma[wp] <= {in_i, in_q};
            mb[wp] <= {in_i, in_q};
        end
        wire [5:0] k  = m * C + j;
        wire [5:0] aa = rbase - k;
        wire [5:0] ab = rbase - 6'd47 + k;
        reg  [2*IW-1:0] qa = 0, qb = 0;
        always @(posedge clk) begin
            qa <= ma[aa];
            qb <= mb[ab];
        end
        // coefficient for this lane and cycle, delayed to the pre-add stage
        wire signed [17:0] coef;
        wire [4:0] kidx = m * C + j;
        xq_coef_ddc u_c (.k(kidx), .c(coef));
        reg signed [17:0] c1 = 0, c2 = 0;
        reg signed [17:0] si = 0, sq = 0;
        always @(posedge clk) begin
            c1 <= coef;
            c2 <= c1;
            si <= $signed(qa[2*IW-1:IW]) + $signed(qb[2*IW-1:IW]);
            sq <= $signed(qa[IW-1:0])    + $signed(qb[IW-1:0]);
        end
        wire signed [35:0] pi, pq;
        xq_mul u_mi (.clk(clk), .a(si), .b(c2), .p(pi));
        xq_mul u_mq (.clk(clk), .a(sq), .b(c2), .p(pq));
        reg signed [AW-1:0] acc_i = 0, acc_q = 0, f_i = 0, f_q = 0;
        always @(posedge clk) begin
            if (v4) begin
                acc_i <= (f4 ? Z : acc_i) + pi;
                acc_q <= (f4 ? Z : acc_q) + pq;
                if (l4) begin
                    f_i <= (f4 ? Z : acc_i) + pi;
                    f_q <= (f4 ? Z : acc_q) + pq;
                end
            end
        end
        assign fin_i[m] = f_i;
        assign fin_q[m] = f_q;
    end endgenerate

    // ---------------- sum of lanes, gain, rounding, saturation
    reg signed [AW-1:0] s_i = 0, s_q = 0;
    reg s_v = 1'b0;
    always @(posedge clk) begin
        s_v <= fin_v && !rst;
        s_i <= fin_i[0] + fin_i[1] + fin_i[2];
        s_q <= fin_q[0] + fin_q[1] + fin_q[2];
    end
    // DC gain of the coefficients is 2**17. Output scale: input / 2 * 2**gain.
    // Shift 18 - gain (eight values): an 8:1 mux on the output window only.
    // Two stages (timing): (v + 2**(sh-1)) >> sh == ((v >> (sh-1)) + 1) >> 1
    // with sh = 18 - gain: stage 1 shifts by sh - 1, stage 2 rounds and
    // saturates (bit-exact with the one-stage form).
    reg signed [AW-1:0] h_i = 0, h_q = 0;
    reg h_v = 1'b0;
    always @(posedge clk) begin
        h_v <= s_v;
        h_i <= s_i >>> (5'd17 - {2'b00, gain});
        h_q <= s_q >>> (5'd17 - {2'b00, gain});
    end
    function signed [OW+1:0] win(input signed [AW-1:0] h);
        reg signed [AW-1:0] t;
        begin
            t = (h + 1) >>> 1;
            // saturate to OW + 2 bits first (the window), then to OW
            if (t > ((1 <<< (OW + 1)) - 1)) win = (1 <<< (OW + 1)) - 1;
            else if (t < -(1 <<< (OW + 1))) win = -(1 <<< (OW + 1));
            else win = t[OW+1:0];
        end
    endfunction
    reg signed [OW+1:0] r_i = 0, r_q = 0;
    reg r_v = 1'b0;
    always @(posedge clk) begin
        r_v <= h_v;
        r_i <= win(h_i);
        r_q <= win(h_q);
    end
    localparam signed [OW+1:0] MAXV = (1 <<< (OW - 1)) - 1;
    localparam signed [OW+1:0] MINV = -(1 <<< (OW - 1));
    wire ovi = (r_i > MAXV) || (r_i < MINV);
    wire ovq = (r_q > MAXV) || (r_q < MINV);
    always @(posedge clk) begin
        out_v <= r_v;
        sat   <= r_v && (ovi || ovq);
        out_i <= (r_i > MAXV) ? MAXV[OW-1:0] : (r_i < MINV) ? MINV[OW-1:0] : r_i[OW-1:0];
        out_q <= (r_q > MAXV) ? MAXV[OW-1:0] : (r_q < MINV) ? MINV[OW-1:0] : r_q[OW-1:0];
    end
endmodule

module xq_fir_int2 #(
    parameter IW = 16,
    parameter OW = 18
) (
    input  wire                 clk,
    input  wire                 rst,
    // input samples: in_req pulses when a new sample is taken this cycle
    output wire                 in_req,
    input  wire signed [IW-1:0] in_i,
    input  wire signed [IW-1:0] in_q,
    // output: o_take pops one sample (y0 then y1 of each pair)
    input  wire                 o_take,
    output wire signed [OW-1:0] o_i,
    output wire signed [OW-1:0] o_q,
    output wire                 o_valid
);
    localparam H  = 16;     // coefficients per phase, delay line length
    localparam AW = 18 + IW + 4;
    localparam signed [AW-1:0] Z = 0;

    reg signed [IW-1:0] di [0:H-1];
    reg signed [IW-1:0] dq [0:H-1];
    integer n;
`ifndef SYNTHESIS   // simulation start values (the FPGA starts at 0)
    initial for (n = 0; n < H; n = n + 1) begin di[n] = 0; dq[n] = 0; end
`endif

    // queue of output samples (2 per input); room for one pair in flight
    wire [4:0] q_cnt;
    reg  [2:0] inflight = 0;            // pairs started and not yet queued
    wire       q_full;
    reg        run = 1'b0;
    reg  [3:0] j = 0;
    // start a new input when the queue can hold all pairs in flight + 1
    // (a new input may start in the last clock of the previous one); the
    // room test is registered (one clock late: queue of 16, limit 12)
    reg room = 1'b0;
    always @(posedge clk) room <= ({1'b0, q_cnt} + 2 * inflight + 4) <= 12;
    reg  jlast = 1'b0;            // registered: j == H - 1 in this clock
    wire can_start = !rst && (!run || jlast) && room;
    assign in_req = can_start;

    always @(posedge clk) begin
        if (rst) begin
            run <= 1'b0;
            j   <= 0;
            jlast <= 1'b0;
        end else if (can_start) begin
            jlast <= 1'b0;
            for (n = H - 1; n > 0; n = n - 1) begin di[n] <= di[n-1]; dq[n] <= dq[n-1]; end
            di[0] <= in_i;
            dq[0] <= in_q;
            run   <= 1'b1;
            j     <= 0;
        end else if (run) begin
            j <= j + 1'b1;
            jlast <= (j == H - 2);
            if (j == H - 1) begin run <= 1'b0; jlast <= 1'b0; end
        end
    end

    wire signed [17:0] coef;
    xq_coef_duc u_c (.k(j), .c(coef));
    reg signed [IW-1:0] gai [0:3];
    reg signed [IW-1:0] gaq [0:3];
    reg signed [IW-1:0] gbi [0:3];
    reg signed [IW-1:0] gbq [0:3];
    reg [3:0] j1 = 0;
    wire [1:0] jn = ~j[1:0];      // 2-bit: ~ inside a wider expression widens first
    wire [1:0] jh = ~j1[3:2];
    reg signed [17:0] c0 = 0;
    reg v0 = 0, f0 = 0, l0 = 0;
    integer m;
`ifndef SYNTHESIS
    initial for (m = 0; m < 4; m = m + 1) begin gai[m] = 0; gaq[m] = 0; gbi[m] = 0; gbq[m] = 0; end
`endif
    reg signed [17:0] c1 = 0;
    reg signed [IW-1:0] a_i = 0, a_q = 0, b_i = 0, b_q = 0;
    reg v1 = 0, f1 = 0, l1 = 0, v2 = 0, f2 = 0, l2 = 0, v3 = 0, f3 = 0, l3 = 0;
    always @(posedge clk) begin
        // operand select in two registered 4:1 stages (timing at 160 MHz):
        // a = d[j], b = d[15 - j] = d[~j]
        for (m = 0; m < 4; m = m + 1) begin
            gai[m] <= di[4 * m + j[1:0]];   gaq[m] <= dq[4 * m + j[1:0]];
            gbi[m] <= di[4 * m + jn];       gbq[m] <= dq[4 * m + jn];
        end
        j1  <= j;
        c0  <= coef;
        v0 <= run; f0 <= run && (j == 0); l0 <= run && (j == H - 1);
        c1  <= c0;
        a_i <= gai[j1[3:2]];   a_q <= gaq[j1[3:2]];
        b_i <= gbi[jh];        b_q <= gbq[jh];
        v1 <= v0;  f1 <= f0; l1 <= l0;
        v2 <= v1;  f2 <= f1; l2 <= l1;
        v3 <= v2;  f3 <= f2; l3 <= l2;
    end
    wire signed [IW+17:0] p0i, p0q, p1i, p1q;
    xq_mul #(.AW(IW)) u_m0i (.clk(clk), .a(a_i), .b(c1), .p(p0i));
    xq_mul #(.AW(IW)) u_m0q (.clk(clk), .a(a_q), .b(c1), .p(p0q));
    xq_mul #(.AW(IW)) u_m1i (.clk(clk), .a(b_i), .b(c1), .p(p1i));
    xq_mul #(.AW(IW)) u_m1q (.clk(clk), .a(b_q), .b(c1), .p(p1q));

    reg signed [AW-1:0] a0i = 0, a0q = 0, a1i = 0, a1q = 0;
    reg signed [AW-1:0] r0i = 0, r0q = 0, r1i = 0, r1q = 0;
    reg done = 1'b0;
    always @(posedge clk) begin
        done <= 1'b0;
        if (v3) begin
            a0i <= (f3 ? Z : a0i) + p0i;
            a0q <= (f3 ? Z : a0q) + p0q;
            a1i <= (f3 ? Z : a1i) + p1i;
            a1q <= (f3 ? Z : a1q) + p1q;
            if (l3) begin
                r0i <= (f3 ? Z : a0i) + p0i;
                r0q <= (f3 ? Z : a0q) + p0q;
                r1i <= (f3 ? Z : a1i) + p1i;
                r1q <= (f3 ? Z : a1q) + p1q;
                done <= 1'b1;
            end
        end
    end

    // scale: coefficient sum per phase 2**16; output = input * 2 (one bit of
    // head room in OW = 18 for the compensator boost and overshoot)

    // round (stage A), saturate (stage B), then write y0 then y1 into the
    // queue (one carry chain per clock at 160 MHz)
    function signed [AW-1:0] rnd(input signed [AW-1:0] a);
        rnd = (a + (1 <<< 14)) >>> 15;
    endfunction
    function signed [OW-1:0] sat(input signed [AW-1:0] t);
        if (t > ((1 <<< (OW - 1)) - 1))   sat = (1 <<< (OW - 1)) - 1;
        else if (t < -(1 <<< (OW - 1)))  sat = -(1 <<< (OW - 1));
        else                             sat = t[OW-1:0];
    endfunction
    reg        da = 1'b0, wr1 = 1'b0, wr2 = 1'b0;
    reg signed [AW-1:0] t0i = 0, t0q = 0, t1i = 0, t1q = 0;
    reg signed [OW-1:0] y0i = 0, y0q = 0, y1i = 0, y1q = 0;
    always @(posedge clk) begin
        da  <= done;
        wr1 <= da;
        wr2 <= wr1;
        if (done) begin
            t0i <= rnd(r0i); t0q <= rnd(r0q); t1i <= rnd(r1i); t1q <= rnd(r1q);
        end
        if (da) begin
            y0i <= sat(t0i); y0q <= sat(t0q); y1i <= sat(t1i); y1q <= sat(t1q);
        end
    end
    wire       q_wr = wr1 || wr2;
    wire signed [OW-1:0] q_di = wr1 ? y0i : y1i;
    wire signed [OW-1:0] q_dq = wr1 ? y0q : y1q;
    always @(posedge clk) begin
        if (rst) inflight <= 0;
        else inflight <= inflight + {2'b0, can_start} - {2'b0, wr2};
    end

    wire [2*OW-1:0] q_out;
    xq_sfifo #(.W(2*OW), .AW(4)) u_q (
        .clk(clk), .rst(rst), .wr_en(q_wr), .wr_data({q_di, q_dq}), .full(q_full),
        .rd_en(o_take), .rd_data(q_out), .rd_valid(o_valid), .count(q_cnt));
    assign o_i = q_out[2*OW-1:OW];
    assign o_q = q_out[OW-1:0];
endmodule

`default_nettype wire
