// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Configuration flash access (W25Q128JV, U902) after the ECP5 has booted
// from it in master SPI mode. MCLK is driven through the USRMCLK primitive;
// MOSI, MISO and CSSPIN are user I/O after configuration. SPI mode 0,
// fsck = fclk / (2 * div).
//
// One transaction: CS low, opcode, optional 24-bit address, wlen bytes
// from the write FIFO, rlen bytes into the read FIFO, CS high. FIFO words
// are 32 bit, the first byte on the bus is bits 31:24. A partial last read
// word holds its bytes in the low bits (use rlen = 4 * n).
//
// Protection (refused transactions set `refused` and do not touch the bus):
//   - always allowed:     9F JEDEC ID, 03 read, 05/35/15 status, 04 WRDI,
//                         AB release power-down, 4B unique ID, 5A SFDP
//   - allowed when tx_lock is low (no transmit enabled, PTT safety rule):
//                         06 WREN, 02 page program, 20 4 KB erase,
//                         52 32 KB erase, D8 64 KB erase
//   - program and erase below GOLDEN_END (golden image, dual boot) only
//     with golden_unlock set
//   - every other opcode (chip erase, status register writes, security
//     registers, reset) is refused.
// When idle the block releases the bus: CS high, MOSI and MCLK Hi-Z.
`default_nettype none
`timescale 1ns/1ps

module xq_flash #(
    parameter [23:0] GOLDEN_END = 24'h100000
) (
    input  wire        clk,
    input  wire        rst,
    input  wire [7:0]  div,            // half period in clocks (>= 2)
    input  wire        start,          // pulse
    input  wire [7:0]  opcode,
    input  wire        has_addr,
    input  wire [23:0] addr,
    input  wire [8:0]  wlen,           // bytes, <= 256
    input  wire [8:0]  rlen,           // bytes, <= 256
    input  wire        tx_lock,        // transmit enabled: no writes
    input  wire        golden_unlock,
    // write FIFO
    input  wire        wf_push,
    input  wire [31:0] wf_data,
    output wire [6:0]  wf_count,
    // read FIFO
    input  wire        rf_pop,
    output wire [31:0] rf_data,
    output wire        rf_valid,
    output wire [6:0]  rf_count,
    output reg         busy = 1'b0,
    output reg         refused = 1'b0,
    // pins
    output reg         sck = 1'b0,
    output reg         sck_oe = 1'b0,
    output reg         mosi = 1'b0,
    output reg         mosi_oe = 1'b0,
    output reg         cs_n = 1'b1,
    input  wire        miso
);
    // ---- FIFOs
    wire        wf_v;
    wire [31:0] wf_q;
    reg         wf_pop = 1'b0;
    xq_sfifo #(.W(32), .AW(6)) u_wf (.clk(clk), .rst(rst), .wr_en(wf_push), .wr_data(wf_data),
        .full(), .rd_en(wf_pop), .rd_data(wf_q), .rd_valid(wf_v), .count(wf_count));
    reg         rf_push = 1'b0;
    reg  [31:0] rf_w = 0;
    xq_sfifo #(.W(32), .AW(6)) u_rf (.clk(clk), .rst(rst), .wr_en(rf_push), .wr_data(rf_w),
        .full(), .rd_en(rf_pop), .rd_data(rf_data), .rd_valid(rf_valid), .count(rf_count));

    // ---- opcode classes
    function always_ok(input [7:0] op);
        case (op)
            8'h9F, 8'h03, 8'h05, 8'h35, 8'h15, 8'h04, 8'hAB, 8'h4B, 8'h5A: always_ok = 1'b1;
            default: always_ok = 1'b0;
        endcase
    endfunction
    function write_class(input [7:0] op);
        case (op)
            8'h06, 8'h02, 8'h20, 8'h52, 8'hD8: write_class = 1'b1;
            default: write_class = 1'b0;
        endcase
    endfunction
    function addr_class(input [7:0] op);
        case (op)
            8'h02, 8'h20, 8'h52, 8'hD8: addr_class = 1'b1;
            default: addr_class = 1'b0;
        endcase
    endfunction
    wire allowed = always_ok(opcode) ||
                   (write_class(opcode) && !tx_lock &&
                    !(addr_class(opcode) && addr < GOLDEN_END && !golden_unlock));

    // ---- shifter
    localparam S_IDLE = 3'd0, S_CS = 3'd1, S_BYTE = 3'd2, S_NEXT = 3'd3, S_END = 3'd4,
               S_CHK = 3'd5;
    reg allowed_r = 1'b0;            // registered protection decision
    always @(posedge clk) allowed_r <= allowed;
    reg [2:0]  st = S_IDLE;
    reg [7:0]  hc = 0;           // half-period counter
    reg [2:0]  bitn = 0;
    reg [7:0]  sh = 0;           // out byte
    reg [7:0]  ib = 0;           // in byte
    reg [1:0]  phase = 0;        // 0 opcode, 1 address, 2 write data, 3 read
    reg [1:0]  abyte = 0;
    reg [23:0] a_r = 0;
    reg [8:0]  wl = 0, rl = 0;
    reg [1:0]  wb = 0;           // byte within the write word
    reg [1:0]  rb = 0;           // byte within the read word
    reg [31:0] ww = 0;
    reg        rd_byte = 1'b0;   // current byte is a read byte

    always @(posedge clk) begin
        wf_pop  <= 1'b0;
        rf_push <= 1'b0;
        if (rst) begin
            st <= S_IDLE; busy <= 1'b0; cs_n <= 1'b1; sck <= 1'b0; sck_oe <= 1'b0;
            mosi_oe <= 1'b0; refused <= 1'b0;
        end else case (st)
        S_IDLE: begin
            cs_n <= 1'b1; sck <= 1'b0; sck_oe <= 1'b0; mosi_oe <= 1'b0;
            if (start) begin
                busy <= 1'b1;
                st <= S_CHK;                 // inputs are held by the caller
            end
        end
        S_CHK: begin
            begin
                if (!allowed_r) begin
                    refused <= 1'b1; busy <= 1'b0; st <= S_IDLE;
                end else begin
                    refused <= 1'b0;
                    busy <= 1'b1;
                    a_r <= addr; wl <= wlen; rl <= rlen; wb <= 0; rb <= 0; rf_w <= 0;
                    sck_oe <= 1'b1; mosi_oe <= 1'b1;
                    hc <= div; st <= S_CS;
                end
            end
        end
        S_CS: begin                       // CS low, one half period before the first edge
            cs_n <= 1'b0;
            if (hc != 0) hc <= hc - 1'b1;
            else begin
                phase <= 2'd0; sh <= opcode; rd_byte <= 1'b0; bitn <= 3'd7;
                mosi <= opcode[7]; hc <= div; st <= S_BYTE;
            end
        end
        S_BYTE: begin                     // sck low half, then high half
            if (hc != 0) hc <= hc - 1'b1;
            else begin
                hc <= div;
                if (!sck) begin
                    sck <= 1'b1;
                    ib  <= {ib[6:0], miso};           // sample at the rising edge
                end else begin
                    sck <= 1'b0;
                    if (bitn == 0) st <= S_NEXT;
                    else begin
                        bitn <= bitn - 1'b1;
                        sh   <= {sh[6:0], 1'b0};
                        mosi <= sh[6];
                    end
                end
            end
        end
        S_NEXT: begin                     // byte done: store, choose the next byte
            if (rd_byte) begin
                rf_w <= {rf_w[23:0], ib};
                rb   <= rb + 1'b1;
                if (rb == 2'd3 || rl == 9'd1) begin
                    rf_push <= 1'b1;
                end
                rl <= rl - 1'b1;
            end
            bitn <= 3'd7; hc <= div;
            if (phase == 2'd0 && has_addr) begin
                phase <= 2'd1; abyte <= 2'd2; sh <= a_r[23:16]; mosi <= a_r[23]; st <= S_BYTE;
            end else if (phase == 2'd1 && abyte != 0) begin
                abyte <= abyte - 1'b1;
                sh   <= (abyte == 2'd2) ? a_r[15:8] : a_r[7:0];
                mosi <= (abyte == 2'd2) ? a_r[15]   : a_r[7];
                st   <= S_BYTE;
            end else if (wl != 0) begin
                phase <= 2'd2;
                // byte wb of the current write word (word fetched at wb 0)
                if (wb == 0) begin
                    ww <= {wf_q[23:0], 8'd0}; sh <= wf_q[31:24]; mosi <= wf_q[31]; wf_pop <= 1'b1;
                end else begin
                    ww <= {ww[23:0], 8'd0};   sh <= ww[31:24];   mosi <= ww[31];
                end
                wb <= wb + 1'b1;
                wl <= wl - 1'b1;
                rd_byte <= 1'b0;
                st <= S_BYTE;
            end else if (rl != 0 && !(rd_byte && rl == 9'd1)) begin
                phase <= 2'd3; rd_byte <= 1'b1; mosi <= 1'b0; sh <= 8'd0; st <= S_BYTE;
            end else begin
                st <= S_END;
            end
        end
        S_END: begin
            if (hc != 0) hc <= hc - 1'b1;
            else begin
                cs_n <= 1'b1; busy <= 1'b0; st <= S_IDLE;
            end
        end
        default: st <= S_IDLE;
        endcase
    end
endmodule

// MCLK after configuration (ECP5 USRMCLK). In simulation the flash model
// reads the clock from this module (hierarchical name ...u_mclk.mclk).
module xq_usrmclk (
    input  wire clk_i,
    input  wire tristate,
    output wire mclk
);
`ifdef SYNTHESIS
    USRMCLK u (.USRMCLKI(clk_i), .USRMCLKTS(tristate));
    assign mclk = 1'b0;
`else
    assign mclk = tristate ? 1'bz : clk_i;
`endif
endmodule

`default_nettype wire
