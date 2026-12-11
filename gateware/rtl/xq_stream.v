// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Sample streams, PROTOCOL.md 5. A packet is 8192 words of 16 bit (16384
// bytes): an 8-word header and 8184 payload words.
//   w0 0x5158, w1 {format, version 1}, w2 valid payload bytes,
//   w3 {sequence, flags}, w4..w7 time stamp (64 bit, low word first).
//   Formats: 0 CS16 (I, Q int16, I first; 4092 samples), 1 RAW16 (ADC word
//   << 2; 8184 samples), 2 RAW14P (8 samples in 7 words, sample k at bit
//   14k of the group, LSB first; 1169 groups, 16366 valid bytes).
//   RX flags: bit 0 TS_VALID, 1 OVERFLOW (packets were dropped before this
//   one), 2 PPS (a PPS edge in this packet), 3 ADC_OVR (in this packet),
//   4 TX_LATE (a timed TX packet was late since the last RX packet).
// RX: the payload goes to a two-packet FIFO; the header is made at the end
// of each packet (the flags then describe this packet) and goes to a small
// header FIFO; the reader on clk100 sends a header, then its payload. A
// packet is dropped whole when the FIFO cannot take it.
// TX: xq_tx_rx parses the TX packet headers (clk100) and tags the samples
// for the DAC side (first sample, TIMED, last sample, EOB).
`default_nettype none
`timescale 1ns/1ps

// Raw sample words (ADC domain, one sample per clock).
module xq_raw_pack (
    input  wire        clk,
    input  wire        rst,
    input  wire        pack,       // 0: RAW16, 1: RAW14P
    input  wire [13:0] s,
    output reg         w_v = 1'b0,
    output reg  [15:0] w = 0
);
    reg [29:0] acc = 0;            // up to 15 + 14 valid bits, LSB first
    reg [4:0]  nb = 0;
    always @(posedge clk) begin
        w_v <= 1'b0;
        if (rst) begin
            acc <= 0; nb <= 0;
        end else if (!pack) begin
            w_v <= 1'b1; w <= {s, 2'b00};
        end else begin
            // add 14 bits at position nb; emit 16 when available
            if (nb + 5'd14 >= 5'd16) begin
                w_v <= 1'b1;
                w   <= acc[15:0] | (s << nb);
                acc <= ({16'd0, s} << nb) >> 16;
                nb  <= nb + 5'd14 - 5'd16;
            end else begin
                acc <= acc | ({16'd0, s} << nb);
                nb  <= nb + 5'd14;
            end
        end
    end
endmodule

// Packet builder (ADC domain) with the payload and header FIFOs to clk100.
module xq_rx_packet #(
    parameter AW = 13               // payload FIFO: 2**AW units of 32 bit (two packets)
) (
    input  wire        clk,
    input  wire        rst,         // ADC domain
    input  wire        arst,        // both FIFO sides
    input  wire [1:0]  fmt,
    input  wire        w_v,         // payload word
    input  wire [15:0] w,
    input  wire [63:0] ts,          // time stamp of the word that is offered now
    input  wire [15:0] ts_delay,    // subtracted (DDC group delay)
    input  wire        ev_pps,      // pulse
    input  wire        ev_ovr,      // pulse or level
    input  wire        ev_late,     // pulse
    output reg  [15:0] drops = 0,
    // clk100 side
    input  wire        rclk,
    input  wire        rrst,
    output wire        o_valid,
    output wire [15:0] o_data,
    input  wire        o_take
);
    localparam PAYW = 13'd8184;
    wire [15:0] vbytes = (fmt == 2'd2) ? 16'd16366 : 16'd16368;

    // ---- payload FIFO (units of two words, first word in bits 31:16)
    reg         f_wr = 1'b0;
    reg  [31:0] f_d = 0;
    wire [AW:0] f_free;
    wire [31:0] f_q;
    wire        f_v;
    reg         f_rd;
    xq_afifo #(.W(32), .AW(AW)) u_f (.arst(arst),
        .wclk(clk), .wr_en(f_wr), .wr_data(f_d), .wr_full(), .wr_free(f_free),
        .rclk(rclk), .rd_en(f_rd), .rd_data(f_q), .rd_valid(f_v), .rd_count());
    // ---- header FIFO: {flags, seq, fmt, vbytes, ts}
    reg          h_wr = 1'b0;
    reg  [103:0] h_d = 0;
    wire [103:0] h_q;
    wire         h_v;
    wire [3:0]   h_free;
    reg          h_rd;
    xq_afifo #(.W(104), .AW(3)) u_h (.arst(arst),
        .wclk(clk), .wr_en(h_wr), .wr_data(h_d), .wr_full(), .wr_free(h_free),
        .rclk(rclk), .rd_en(h_rd), .rd_data(h_q), .rd_valid(h_v), .rd_count());

    // ---- builder. RAW14P: 8183 valid words (1169 groups); the last unit
    // gets a zero pad word, so every packet starts with a new group.
    reg [12:0] wi = 0;              // payload word index
    reg        keep = 1'b0, hi = 1'b1, active = 1'b0;
    reg [15:0] first = 0;
    reg [63:0] ts0 = 0;
    reg [7:0]  seq = 0;
    reg        dropped = 1'b0, f_pps = 1'b0, f_ovr = 1'b0, f_late = 1'b0;
    wire       fit  = (f_free >= 4092) && (h_free != 0);
    wire       kp   = active ? keep : fit;
    wire       endp = (fmt == 2'd2) ? (wi == 13'd8182) : (wi == PAYW - 1'b1);
    always @(posedge clk) begin
        f_wr <= 1'b0;
        h_wr <= 1'b0;
        if (rst) begin
            wi <= 0; active <= 1'b0; hi <= 1'b1; seq <= 0; dropped <= 1'b0; drops <= 0;
            f_pps <= 1'b0; f_ovr <= 1'b0; f_late <= 1'b0;
        end else begin
            if (ev_pps)  f_pps  <= 1'b1;
            if (ev_ovr)  f_ovr  <= 1'b1;
            if (ev_late) f_late <= 1'b1;
            if (w_v) begin
                if (!active) begin
                    // packet start: the whole packet must fit, else drop it
                    active <= 1'b1;
                    keep   <= fit;
                    ts0    <= ts - {48'd0, ts_delay};
                    if (!fit && !(&drops)) drops <= drops + 1'b1;
                end
                if (endp) begin
                    f_wr <= kp;
                    f_d  <= hi ? {w, 16'd0} : {first, w};
                    hi   <= 1'b1;
                    wi   <= 0; active <= 1'b0;
                    h_wr <= kp;
                    h_d  <= {{3'd0, f_late || ev_late, f_ovr || ev_ovr, f_pps || ev_pps,
                              dropped, 1'b1}, seq, 6'd0, fmt, vbytes,
                             active ? ts0 : ts - {48'd0, ts_delay}};
                    seq  <= seq + 1'b1;
                    dropped <= !kp;
                    f_pps <= 1'b0; f_ovr <= 1'b0; f_late <= 1'b0;
                end else begin
                    if (hi) first <= w;
                    else begin f_wr <= kp; f_d <= {first, w}; end
                    hi <= ~hi;
                    wi <= wi + 1'b1;
                end
            end
        end
    end

    // ---- reader (clk100): header words, then 4092 units
    reg        r_act = 1'b0, r_hdr = 1'b0, r_hi = 1'b1;
    reg [2:0]  r_hw = 0;
    reg [11:0] r_n = 0;
    wire [7:0]  hf = h_q[103:96], hs = h_q[95:88];
    wire [1:0]  hfm = h_q[81:80];
    wire [15:0] hvb = h_q[79:64];
    wire [63:0] hts = h_q[63:0];
    reg [15:0] hword;
    always @(*) begin
        case (r_hw)
            3'd0: hword = 16'h5158;
            3'd1: hword = {6'd0, hfm, 8'd1};
            3'd2: hword = hvb;
            3'd3: hword = {hs, hf};
            3'd4: hword = hts[15:0];
            3'd5: hword = hts[31:16];
            3'd6: hword = hts[47:32];
            default: hword = hts[63:48];
        endcase
    end
    assign o_valid = r_act && (r_hdr ? 1'b1 : f_v);
    assign o_data  = r_hdr ? hword : (r_hi ? f_q[31:16] : f_q[15:0]);
    always @(*) begin
        h_rd = r_act && r_hdr && o_take && (r_hw == 3'd7);
        f_rd = r_act && !r_hdr && o_take && f_v && !r_hi;
    end
    always @(posedge rclk) begin
        if (rrst) begin
            r_act <= 1'b0; r_hdr <= 1'b0; r_hi <= 1'b1; r_hw <= 0; r_n <= 0;
        end else if (!r_act) begin
            if (h_v) begin r_act <= 1'b1; r_hdr <= 1'b1; r_hw <= 0; r_hi <= 1'b1; r_n <= 0; end
        end else if (o_take && o_valid) begin
            if (r_hdr) begin
                r_hw <= r_hw + 1'b1;
                if (r_hw == 3'd7) r_hdr <= 1'b0;
            end else begin
                r_hi <= ~r_hi;
                if (!r_hi) begin
                    r_n <= r_n + 1'b1;
                    if (r_n == 12'd4091) r_act <= 1'b0;
                end
            end
        end
    end
endmodule

// TX packets (clk100): parse the 8-word header, tag the samples and write
// them as 36-bit units to the TX FIFO: {first, timed, last, eob, I, Q}.
// Samples beyond the valid byte count are dropped. The time stamp of a
// TIMED packet goes to a separate small FIFO.
module xq_tx_rx #(
    parameter AW = 11
) (
    input  wire        clk,
    input  wire        rst,
    input  wire        arst,
    input  wire        wr,          // word from GPIF thread 1
    input  wire [15:0] word,
    output wire [11:0] space,       // words the sink can take
    output reg  [15:0] bad_magic = 0,
    input  wire        rclk,        // clk_dac_i
    input  wire        rd_en,
    output wire [35:0] rd_data,
    output wire        rd_valid,
    input  wire        ts_rd,
    output wire [63:0] ts_data,
    output wire        ts_valid
);
    reg [12:0] wi = 0;              // word index in the packet
    reg [15:0] vb = 0;
    reg [7:0]  fl = 0;
    reg [63:0] ts = 0;
    reg        ok = 1'b0;           // header magic seen
    reg [15:0] wq = 0;
    reg        f_wr = 1'b0, t_wr = 1'b0;
    reg [35:0] f_d = 0;
    reg [11:0] smp = 0;             // sample index
    wire [11:0] nsmp = vb[15:2];    // valid samples
    wire [AW:0] free;
    always @(posedge clk) begin
        f_wr <= 1'b0; t_wr <= 1'b0;
        if (rst) begin
            wi <= 0; ok <= 1'b0;
        end else if (wr) begin
            wi <= (wi == 13'd8191) ? 13'd0 : wi + 1'b1;
            case (wi)
                13'd0: begin ok <= (word == 16'h5158); if (word != 16'h5158 && !(&bad_magic)) bad_magic <= bad_magic + 1'b1; end
                13'd2: vb <= (word > 16'd16368) ? 16'd16368 : word;
                13'd3: fl <= word[7:0];
                13'd4: ts[15:0]  <= word;
                13'd5: ts[31:16] <= word;
                13'd6: ts[47:32] <= word;
                13'd7: begin ts[63:48] <= word; smp <= 0; t_wr <= ok && fl[5] && (vb[15:2] != 0); end
                default: begin
                    if (!wi[0]) wq <= word;              // I word (even index), Q follows
                    else begin
                        if (ok && smp < nsmp) begin
                            f_wr <= 1'b1;
                            f_d  <= {smp == 0, fl[5] && smp == 0, smp == nsmp - 1'b1,
                                     fl[6] && smp == nsmp - 1'b1, wq, word};
                        end
                        smp <= smp + 1'b1;
                    end
                end
            endcase
        end
    end
    wire [AW+1:0] fw = {free, 1'b0};
    assign space = (fw > 13'd4000) ? 12'd4000 : (fw[11:0] > 12'd4 ? fw[11:0] - 12'd4 : 12'd0);
    // large FIFO in block RAM on clk100 (the block RAM clock-to-out of 5 ns
    // does not fit 160 MHz), then a 16-unit LUT RAM FIFO to the DAC clock
    wire [35:0] b_d;
    wire        b_v, s_full;
    wire        b_take = b_v && !s_full;
    xq_afifo #(.W(36), .AW(AW)) u_f (.arst(arst),
        .wclk(clk), .wr_en(f_wr), .wr_data(f_d), .wr_full(), .wr_free(free),
        .rclk(clk), .rd_en(b_take), .rd_data(b_d), .rd_valid(b_v), .rd_count());
    xq_afifo #(.W(36), .AW(4)) u_s (.arst(arst),
        .wclk(clk), .wr_en(b_take), .wr_data(b_d), .wr_full(s_full), .wr_free(),
        .rclk(rclk), .rd_en(rd_en), .rd_data(rd_data), .rd_valid(rd_valid), .rd_count());
    xq_afifo #(.W(64), .AW(3)) u_t (.arst(arst),
        .wclk(clk), .wr_en(t_wr), .wr_data(ts), .wr_full(), .wr_free(),
        .rclk(rclk), .rd_en(ts_rd), .rd_data(ts_data), .rd_valid(ts_valid), .rd_count());
endmodule

`default_nettype wire
