// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Sample streams between the converter domains and the GPIF.
//
// Up-stream frame (to the host, thread 0), 1024 words of 16 bit = 2048
// bytes, 512 units of 32 bit (a unit is sent high half first):
//   unit 0  {16'hA55A, fmt[3:0], stream[3:0], flags[7:0]}
//   unit 1  {seq[15:0], payload_words[15:0]}
//   unit 2  timestamp[63:32]   ADC clock count (80 MHz) when the first
//   unit 3  timestamp[31:0]    payload unit of the frame was made
//   unit 4..511  payload (508 units)
//   fmt 0: DDC, one unit = {I[15:0], Q[15:0]}, 508 complex samples
//   fmt 1: raw, one unit = two samples {s0, s1}, s = {adc[13:0], 0, or}
//   fmt 2: raw packed, 14-bit samples as an MSB-first bit stream, 16
//          samples in 7 units; 72 groups (1152 samples, 504 units) and 4
//          zero units; payload_words = 1008.
//   flags: bit 0 = frames were dropped before this frame (FIFO full),
//          bit 1 = ADC over-range, bit 2 = DDC saturation, both seen since
//          the previous header of this stream.
// A frame is written to the FIFO only if the whole frame fits, so the
// host always gets complete frames.
`default_nettype none
`timescale 1ns/1ps

// Raw sample packer (ADC domain, one sample per clock).
module xq_raw_pack (
    input  wire        clk,
    input  wire        rst,
    input  wire        pack,       // 0: 16-bit units, 1: 14-bit packed
    input  wire [13:0] s,
    input  wire        s_or,
    output reg         u_v = 1'b0,
    output reg  [31:0] u = 0
);
    reg        ph = 1'b0;
    reg [15:0] s0 = 0;
    reg [45:0] acc = 0;        // up to 31 + 14 bits
    reg [5:0]  nb = 0;         // valid bits in acc
    always @(posedge clk) begin
        u_v <= 1'b0;
        if (rst) begin
            ph <= 1'b0; nb <= 0; acc <= 0;
        end else if (!pack) begin
            ph <= ~ph;
            if (!ph) s0 <= {s, 1'b0, s_or};
            else begin u_v <= 1'b1; u <= {s0, s, 1'b0, s_or}; end
        end else begin
            if (nb + 6'd14 >= 6'd32) begin
                // emit the top 32 of the nb + 14 valid bits
                u_v <= 1'b1;
                u   <= ({acc, s} >> (nb + 6'd14 - 6'd32));
                nb  <= nb + 6'd14 - 6'd32;
                acc <= {acc, s};
            end else begin
                nb  <= nb + 6'd14;
                acc <= {acc, s};
            end
        end
    end
endmodule

// Frame builder (producer domain) with the frame FIFO to clk100.
module xq_rx_framer #(
    parameter AW = 11              // FIFO depth 2**AW units (4 frames)
) (
    input  wire        clk,         // producer clock (ADC DCO)
    input  wire        rst,         // producer domain
    input  wire        arst,        // asynchronous, both FIFO sides
    input  wire [1:0]  fmt,
    input  wire [3:0]  stream,
    input  wire        u_v,
    input  wire [31:0] u,
    input  wire [63:0] ts,
    input  wire        f_or,        // over-range seen (pulse or level)
    input  wire        f_sat,
    output reg  [15:0] drops = 0,   // frames dropped (producer domain)
    // clk100 side
    input  wire        rclk,
    input  wire        rd_en,
    output wire [31:0] rd_data,
    output wire        rd_valid,
    output wire [AW:0] rd_count
);
    localparam PAY = 508;
    wire [9:0] pay_src = (fmt == 2'd2) ? 10'd504 : 10'd508;

    // ---- input side: skid FIFO, frame start time stamp
    wire        sk_full, sk_valid;
    wire [31:0] sk_data;
    wire [4:0]  sk_cnt;
    reg  [9:0]  in_idx = 0;
    reg  [63:0] ts_hold = 0;
    always @(posedge clk) begin
        if (rst) in_idx <= 0;
        else if (u_v) begin
            if (in_idx == 0) ts_hold <= ts;
            in_idx <= (in_idx == pay_src - 1'b1) ? 10'd0 : in_idx + 1'b1;
        end
    end
    reg sk_ovf = 1'b0;
    always @(posedge clk) if (rst) sk_ovf <= 1'b0; else if (u_v && sk_full) sk_ovf <= 1'b1;

    reg sk_rd;
    xq_sfifo #(.W(32), .AW(4)) u_sk (.clk(clk), .rst(rst), .wr_en(u_v), .wr_data(u),
        .full(sk_full), .rd_en(sk_rd), .rd_data(sk_data), .rd_valid(sk_valid), .count(sk_cnt));

    // ---- frame FIFO
    reg         f_wr = 1'b0;
    reg  [31:0] f_d = 0;
    wire        f_full;
    wire [AW:0] f_free;
    xq_afifo #(.W(32), .AW(AW)) u_f (.arst(arst),
        .wclk(clk), .wr_en(f_wr), .wr_data(f_d), .wr_full(f_full), .wr_free(f_free),
        .rclk(rclk), .rd_en(rd_en), .rd_data(rd_data), .rd_valid(rd_valid), .rd_count(rd_count));

    // ---- output side
    localparam O_IDLE = 2'd0, O_HDR = 2'd1, O_PAY = 2'd2, O_PAD = 2'd3;
    reg [1:0]  ost = O_IDLE;
    reg [9:0]  oidx = 0;
    reg        keep = 1'b0;     // this frame is written
    reg        dropped = 1'b0;
    reg        fl_or = 1'b0, fl_sat = 1'b0;
    reg [15:0] seq = 0;
    reg [63:0] ts_f = 0;
    reg [7:0]  hflags = 0;
    always @(*) sk_rd = (ost == O_PAY) && sk_valid;
    always @(posedge clk) begin
        f_wr <= 1'b0;
        if (f_or)  fl_or  <= 1'b1;
        if (f_sat) fl_sat <= 1'b1;
        if (rst) begin
            ost <= O_IDLE; seq <= 0; dropped <= 1'b0; drops <= 0;
            fl_or <= 1'b0; fl_sat <= 1'b0;
        end else case (ost)
        O_IDLE: if (sk_valid) begin
            ts_f <= ts_hold;
            oidx <= 0;
            if (f_free >= 512) begin
                keep   <= 1'b1;
                hflags <= {5'd0, fl_sat, fl_or, dropped};
                dropped <= 1'b0; fl_or <= f_or; fl_sat <= f_sat;
                ost    <= O_HDR;
            end else begin
                keep    <= 1'b0;
                dropped <= 1'b1;
                if (!(&drops)) drops <= drops + 1'b1;
                ost     <= O_PAY;
            end
        end
        O_HDR: begin
            f_wr <= 1'b1;
            case (oidx[1:0])
                2'd0: f_d <= {16'hA55A, 2'b00, fmt, stream, hflags};
                2'd1: f_d <= {seq, (fmt == 2'd2) ? 16'd1008 : 16'd1016};
                2'd2: f_d <= ts_f[63:32];
                default: f_d <= ts_f[31:0];
            endcase
            oidx <= oidx + 1'b1;
            if (oidx == 3) begin oidx <= 0; ost <= O_PAY; seq <= seq + 1'b1; end
        end
        O_PAY: if (sk_valid) begin
            f_wr <= keep;
            f_d  <= sk_data;
            if (oidx == pay_src - 1'b1) begin
                oidx <= 0;
                ost  <= (pay_src != PAY) ? O_PAD : O_IDLE;
            end else oidx <= oidx + 1'b1;
        end
        O_PAD: begin
            f_wr <= keep;
            f_d  <= 32'd0;
            oidx <= oidx + 1'b1;
            if (oidx == PAY - pay_src - 1) begin oidx <= 0; ost <= O_IDLE; end
        end
        endcase
    end
endmodule

// clk100: choose a stream with a whole frame, send its 512 units as 1024
// words. First-word-fall-through word output for xq_gpif.
module xq_rx_mux #(
    parameter AW = 11
) (
    input  wire        clk,
    input  wire        rst,
    input  wire [1:0]  en,          // stream enables
    input  wire [31:0] d0,
    input  wire        v0,
    input  wire [AW:0] c0,
    output wire        r0,
    input  wire [31:0] d1,
    input  wire        v1,
    input  wire [AW:0] c1,
    output wire        r1,
    output wire        w_valid,
    output wire [15:0] w_data,
    input  wire        w_take
);
    reg       act = 1'b0, sel = 1'b0, hi = 1'b1, last = 1'b1;
    reg [8:0] n = 0;
    wire      v = sel ? v1 : v0;
    wire [31:0] d = sel ? d1 : d0;
    assign w_valid = act && v;
    assign w_data  = hi ? d[31:16] : d[15:0];
    wire unit_done = w_valid && w_take && !hi;
    assign r0 = unit_done && !sel;
    assign r1 = unit_done &&  sel;
    wire f0 = en[0] && (c0 >= 512);
    wire f1 = en[1] && (c1 >= 512);
    always @(posedge clk) begin
        if (rst) begin
            act <= 1'b0; hi <= 1'b1; n <= 0;
        end else if (!act) begin
            hi <= 1'b1; n <= 0;
            if (f0 && (!f1 || last)) begin act <= 1'b1; sel <= 1'b0; last <= 1'b0; end
            else if (f1)             begin act <= 1'b1; sel <= 1'b1; last <= 1'b1; end
        end else if (w_valid && w_take) begin
            hi <= ~hi;
            if (!hi) begin
                n <= n + 1'b1;
                if (n == 511) act <= 1'b0;
            end
        end
    end
endmodule

// clk100: 16-bit TX words (I then Q) to 32-bit units in the TX FIFO.
module xq_tx_pack #(
    parameter AW = 11
) (
    input  wire        clk,
    input  wire        rst,
    input  wire        arst,
    input  wire        wr,
    input  wire [15:0] word,
    output wire [11:0] space,       // words
    input  wire        rclk,        // clk_dac_i
    input  wire        rd_en,
    output wire [31:0] rd_data,
    output wire        rd_valid
);
    reg        ph = 1'b0;
    reg [15:0] wi = 0;
    reg        f_wr = 1'b0;
    reg [31:0] f_d = 0;
    wire [AW:0] free;
    wire full;
    always @(posedge clk) begin
        f_wr <= 1'b0;
        if (rst) ph <= 1'b0;
        else if (wr) begin
            ph <= ~ph;
            if (!ph) wi <= word;
            else begin f_wr <= 1'b1; f_d <= {wi, word}; end
        end
    end
    wire [AW+1:0] fw = {free, 1'b0};
    assign space = (fw > 13'd4000) ? 12'd4000 : (fw[11:0] > 12'd4 ? fw[11:0] - 12'd4 : 12'd0);
    xq_afifo #(.W(32), .AW(AW)) u_f (.arst(arst),
        .wclk(clk), .wr_en(f_wr), .wr_data(f_d), .wr_full(full), .wr_free(free),
        .rclk(rclk), .rd_en(rd_en), .rd_data(rd_data), .rd_valid(rd_valid), .rd_count());
endmodule

`default_nettype wire
