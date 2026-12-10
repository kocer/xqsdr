// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Small behavioural model of a W25Q128JV (SPI mode 0, standard SPI only)
// for simulation. SIZE bytes (address wraps). Commands: 9F, 03, 05, 06,
// 04, 02 (page program, wraps inside the 256-byte page, AND with the old
// data), 20 / 52 / D8 (4 / 32 / 64 KB erase). Program and erase need WEL
// and set BUSY for TPP / TSE ns. A command while BUSY (other than 05) is
// an error. `errors` counts protocol errors.
`timescale 1ns/1ps
module w25q_model #(
    parameter SIZE = 1 << 20,
    parameter real TPP = 3000.0,
    parameter real TSE = 20000.0
) (
    input  wire clk,
    input  wire cs_n,
    input  wire di,
    output reg  dout = 1'bz
);
    reg [7:0] mem [0:SIZE-1];
    integer i, errors = 0, programs = 0, erases = 0;
    initial for (i = 0; i < SIZE; i = i + 1) mem[i] = 8'hFF;
    reg busy = 0, wel = 0;
    reg [7:0] sr_in, op, ob;
    integer nbits, nbytes, a, pa;
    reg [7:0] page [0:255];
    reg [255:0] pmask;
    always @(negedge cs_n) begin
        nbits = 0; nbytes = 0; op = 0; pmask = 0;
    end
    always @(posedge clk) if (!cs_n) begin
        sr_in = {sr_in[6:0], di};
        nbits = nbits + 1;
        if (nbits % 8 == 0) begin
            if (nbytes == 0) begin
                op = sr_in;
                if (busy && op != 8'h05) begin errors = errors + 1; $display("FLASH ERROR: op %h while busy", op); end
                if (op == 8'h06) wel = 1;
                if (op == 8'h04) wel = 0;
            end else if (nbytes <= 3 && (op == 8'h03 || op == 8'h02 || op == 8'h20 || op == 8'h52 || op == 8'hD8)) begin
                a = (nbytes == 1) ? {sr_in, 16'd0} : (nbytes == 2) ? (a | (sr_in << 8)) : (a | sr_in);
            end else if (op == 8'h02) begin
                pa = (a & ~255) | ((a + nbytes - 4) & 255);
                page[(a + nbytes - 4) & 255] = sr_in;
                pmask[(a + nbytes - 4) & 255] = 1'b1;
            end
            nbytes = nbytes + 1;
        end
    end
    // output on the falling edge
    always @(negedge clk) if (!cs_n) begin
        if (op == 8'h9F && nbytes >= 1) begin
            ob = (nbytes == 1) ? 8'hEF : (nbytes == 2) ? 8'h40 : 8'h18;
            dout <= ob[7 - (nbits % 8)];
        end else if (op == 8'h05 && nbytes >= 1) begin
            ob = {6'd0, wel, busy};
            dout <= ob[7 - (nbits % 8)];
        end else if (op == 8'h03 && nbytes >= 4) begin
            ob = mem[(a + nbytes - 4) % SIZE];
            dout <= ob[7 - (nbits % 8)];
        end else dout <= 1'b0;
    end
    always @(posedge cs_n) begin
        dout <= 1'bz;
        if (nbits % 8 != 0 && op != 8'h03 && op != 8'h9F && op != 8'h05) begin
            errors = errors + 1; $display("FLASH ERROR: CS high after %0d bits", nbits);
        end
        if ((op == 8'h02 || op == 8'h20 || op == 8'h52 || op == 8'hD8) && !busy) begin
            if (!wel) begin errors = errors + 1; $display("FLASH ERROR: op %h without WEL", op); end
            else begin
                busy = 1;
                if (op == 8'h02) begin
                    for (i = 0; i < 256; i = i + 1)
                        if (pmask[i]) mem[((a & ~255) + i) % SIZE] = mem[((a & ~255) + i) % SIZE] & page[i];
                    programs = programs + 1;
                    #(TPP);
                end else begin
                    pa = (op == 8'h20) ? 4096 : (op == 8'h52) ? 32768 : 65536;
                    for (i = 0; i < pa; i = i + 1) mem[((a & ~(pa - 1)) + i) % SIZE] = 8'hFF;
                    erases = erases + 1;
                    #(TSE);
                end
                busy = 0; wel = 0;
            end
        end
    end
endmodule
