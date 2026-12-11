// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Low-speed peripherals (clk100 domain).
//
// xq_spi: SPI master, mode 0 (data out after the falling edge, sampled at
// the rising edge), MSB first, up to 32 bits, fsck = fclk / (2 * div).
//   - cs is high (active) during the transfer; the core maps it to the
//     device select (ADC_CSB = ~cs, LOx_LE = ~cs (latch at the end),
//     PE4312 LE = le).
//   - turn > 0: three-wire read (AD9251 SDIO): mosi_oe goes low after
//     `turn` bits and the remaining bits are read from miso.
//   - le: a pulse of one half period after the transfer (PE4312 latch).
//   Rates (hardware/TIMING.md G8): ADC <= 10 MHz, LO <= 10 MHz, PE4312
//   <= 1 MHz.
// xq_uart: 8N1, 16-byte transmit and receive FIFOs, baud = fclk / div,
//   de = transmitter active (RS-485 driver enable, from the start bit to
//   the end of the stop bit of the last byte).
`default_nettype none
`timescale 1ns/1ps

module xq_spi (
    input  wire        clk,
    input  wire        rst,
    input  wire [7:0]  div,
    input  wire        start,
    input  wire [5:0]  nbits,
    input  wire [5:0]  turn,       // 0 = write only
    input  wire [31:0] data,       // MSB-aligned
    output reg         busy = 1'b0,
    output reg  [31:0] rdata = 0,
    output reg         sclk = 1'b0,
    output reg         mosi = 1'b0,
    output reg         mosi_oe = 1'b0,
    input  wire        miso,
    output reg         cs = 1'b0,
    output reg         le = 1'b0
);
    reg [7:0]  hc = 0;
    reg [5:0]  n = 0, nb = 0, tn = 0;
    reg [31:0] sh = 0;
    reg [1:0]  st = 0;            // 0 idle, 1 shift, 2 end, 3 latch pulse
    always @(posedge clk) begin
        if (rst) begin
            st <= 0; busy <= 1'b0; cs <= 1'b0; sclk <= 1'b0; mosi_oe <= 1'b0; le <= 1'b0;
        end else case (st)
        2'd0: if (start) begin
            busy <= 1'b1; cs <= 1'b1; sh <= data; nb <= nbits; tn <= turn; n <= 0;
            mosi <= data[31]; mosi_oe <= 1'b1; hc <= div; st <= 2'd1; rdata <= 0;
        end
        2'd1: begin
            if (hc != 0) hc <= hc - 1'b1;
            else begin
                hc <= div;
                if (!sclk) begin
                    sclk <= 1'b1;
                    rdata <= {rdata[30:0], miso};
                end else begin
                    sclk <= 1'b0;
                    n  <= n + 1'b1;
                    sh <= {sh[30:0], 1'b0};
                    mosi <= sh[30];
                    if (tn != 0 && n + 1'b1 == tn) mosi_oe <= 1'b0;
                    if (n + 1'b1 == nb) st <= 2'd2;
                end
            end
        end
        2'd2: begin
            if (hc != 0) hc <= hc - 1'b1;
            else begin cs <= 1'b0; mosi_oe <= 1'b0; le <= 1'b1; hc <= div; st <= 2'd3; end
        end
        default: begin
            if (hc != 0) hc <= hc - 1'b1;
            else begin le <= 1'b0; busy <= 1'b0; st <= 2'd0; end
        end
        endcase
    end
endmodule

module xq_uart (
    input  wire        clk,
    input  wire        rst,
    input  wire [15:0] div,
    input  wire        tx_push,
    input  wire [7:0]  tx_byte,
    output wire        tx_full,
    input  wire        rx_pop,
    output wire [7:0]  rx_byte,
    output wire        rx_valid,
    output reg         rx_ovf = 1'b0,
    output reg         txd = 1'b1,
    output reg         de = 1'b0,
    input  wire        rxd
);
    // transmitter
    wire       tq_v;
    wire [7:0] tq_d;
    reg        tq_pop = 1'b0;
    xq_sfifo #(.W(8), .AW(4)) u_tq (.clk(clk), .rst(rst), .wr_en(tx_push), .wr_data(tx_byte),
        .full(tx_full), .rd_en(tq_pop), .rd_data(tq_d), .rd_valid(tq_v), .count());
    reg [15:0] tc = 0;
    reg [3:0]  tb = 0;
    reg [9:0]  ts = 10'h3FF;
    reg        tact = 1'b0;
    always @(posedge clk) begin
        tq_pop <= 1'b0;
        if (rst) begin
            tact <= 1'b0; txd <= 1'b1; de <= 1'b0;
        end else if (!tact) begin
            txd <= 1'b1;
            if (tq_v && !tq_pop) begin
                ts <= {1'b1, tq_d, 1'b0}; tq_pop <= 1'b1; tact <= 1'b1; tb <= 0; tc <= div;
                de <= 1'b1; txd <= 1'b0;
            end else de <= 1'b0;
        end else begin
            if (tc != 0) tc <= tc - 1'b1;
            else begin
                tc <= div;
                if (tb == 4'd9) begin
                    tact <= 1'b0; txd <= 1'b1;
                end else begin
                    tb  <= tb + 1'b1;
                    txd <= ts[tb + 1];
                end
            end
        end
    end
    // receiver: start bit detection, sample in the middle of each bit
    wire rs;
    xq_sync #(.W(1), .INIT(1'b1)) u_rs (.clk(clk), .d(rxd), .q(rs));
    reg [15:0] rc = 0;
    reg [3:0]  rb = 0;
    reg [7:0]  rsh = 0;
    reg        ract = 1'b0;
    reg        rq_push = 1'b0;
    wire       rq_full;
    xq_sfifo #(.W(8), .AW(4)) u_rq (.clk(clk), .rst(rst), .wr_en(rq_push), .wr_data(rsh),
        .full(rq_full), .rd_en(rx_pop), .rd_data(rx_byte), .rd_valid(rx_valid), .count());
    always @(posedge clk) begin
        rq_push <= 1'b0;
        if (rst) begin
            ract <= 1'b0; rx_ovf <= 1'b0;
        end else if (!ract) begin
            if (!rs) begin ract <= 1'b1; rc <= div >> 1; rb <= 0; end
        end else begin
            if (rc != 0) rc <= rc - 1'b1;
            else begin
                rc <= div;
                if (rb == 0) begin
                    if (rs) ract <= 1'b0;           // false start
                    rb <= 1;
                end else if (rb <= 8) begin
                    rsh <= {rs, rsh[7:1]};
                    rb  <= rb + 1'b1;
                end else begin
                    ract <= 1'b0;
                    if (rs) begin
                        if (rq_full) rx_ovf <= 1'b1;
                        else rq_push <= 1'b1;
                    end
                end
            end
        end
    end
endmodule

// Delay line control (DELAYF): load / up / down pulses, position count.
module xq_dly_ctl #(
    parameter START = 32
) (
    input  wire       clk,
    input  wire       wr,
    input  wire [2:0] cmd,
    output reg        loadn = 1'b1,
    output reg        move = 1'b0,
    output reg        dir = 1'b0,
    output reg  [6:0] pos = START
);
    reg [5:0] t = 0;
    reg       ld = 1'b0;
    always @(posedge clk) begin
        if (t != 0) begin
            t <= t + 1'b1;
            if (ld) loadn <= !(t >= 6'd16 && t < 6'd32);
            else    move  <= (t >= 6'd16 && t < 6'd32);
            if (t == 6'd63) t <= 0;
        end else if (wr && cmd != 3'd0) begin
            t <= 6'd1;
            if (cmd[0])      begin ld <= 1'b1; pos <= START; end
            else if (cmd[1]) begin ld <= 1'b0; dir <= 1'b0; if (pos != 7'd127) pos <= pos + 1'b1; end
            else             begin ld <= 1'b0; dir <= 1'b1; if (pos != 7'd0)   pos <= pos - 1'b1; end
        end
    end
endmodule

`default_nettype wire

// Sequential multiply: p = (a * b) >>> 15, a unsigned 17 bit, b signed
// 18 bit; 18 clocks after start (shift and add). For settings only.
module xq_seqmul (
    input  wire               clk,
    input  wire               start,
    input  wire        [16:0] a,
    input  wire signed [17:0] b,
    output reg  signed [17:0] p = 0,
    output wire               busy
);
    reg [4:0]  n = 0;
    reg [16:0] ar = 0;
    reg signed [35:0] acc = 0, bx = 0;
    assign busy = (n != 0);
    wire signed [35:0] r = (acc + 36'sd16384) >>> 15;
    always @(posedge clk) begin
        if (start) begin
            n <= 5'd17; ar <= a; acc <= 0; bx <= b;
        end else if (n != 0) begin
            if (ar[0]) acc <= acc + bx;
            ar <= ar >> 1; bx <= bx <<< 1; n <= n - 1'b1;
        end else begin
            p <= (r > 36'sd131071) ? 18'sd131071 : (r < -36'sd131072) ? -18'sd131072 : r[17:0];
        end
    end
endmodule

// Sequential divide: q = num / den (unsigned 32 bit), 33 clocks.
module xq_seqdiv (
    input  wire        clk,
    input  wire        start,
    input  wire [31:0] num,
    input  wire [31:0] den,
    output reg  [31:0] q = 0,
    output wire        busy
);
    reg [5:0]  n = 0;
    reg [31:0] nr = 0, d = 0, qq = 0;
    reg [32:0] rem = 0;
    assign busy = (n != 0);
    wire [32:0] t = {rem[31:0], nr[31]};
    always @(posedge clk) begin
        if (start) begin
            n <= 6'd32; nr <= num; d <= den; rem <= 0; qq <= 0;
        end else if (n != 0) begin
            if (t >= {1'b0, d}) begin rem <= t - {1'b0, d}; qq <= {qq[30:0], 1'b1}; end
            else begin rem <= t; qq <= {qq[30:0], 1'b0}; end
            nr <= nr << 1;
            n <= n - 1'b1;
            if (n == 6'd1) q <= (t >= {1'b0, d}) ? {qq[30:0], 1'b1} : {qq[30:0], 1'b0};
        end
    end
endmodule
