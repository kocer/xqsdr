// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// SPI masters with device models: AD9251 three-wire read (SDIO turns
// around after the 16-bit instruction), MAX2871 32-bit write latched at
// LE rising, PE4312 6-bit word, MSB (C16) first, latched by an LE pulse.
`timescale 1ns/1ps
module tb_spi;
    reg clk = 0;
    always #5 clk = ~clk;
    reg rst = 1;
    integer fails = 0;
    // ---- AD9251 (3-wire) -------------------------------------------------
    reg a_go = 0, a_rd = 0; reg [31:0] a_w = 0;
    wire a_busy, a_sclk, a_mosi, a_moe, a_cs; wire [31:0] a_rdata;
    wire sdio;
    xq_spi ua (.clk(clk), .rst(rst), .div(8'd8), .start(a_go), .nbits(6'd24),
        .turn(a_rd ? 6'd16 : 6'd0), .data(a_w), .busy(a_busy), .rdata(a_rdata),
        .sclk(a_sclk), .mosi(a_mosi), .mosi_oe(a_moe), .miso(sdio), .cs(a_cs), .le());
    assign sdio = a_moe ? a_mosi : 1'bz;
    // model: register file, 16-bit instruction then 8 data bits
    reg [7:0] adc_regs [0:255];
    reg [15:0] instr; reg [7:0] din; integer nb; reg drv = 0; reg dbit = 0;
    assign sdio = drv ? dbit : 1'bz;
    always @(posedge a_cs) begin nb = 0; drv = 0; end   // cs is active high in xq_spi
    always @(posedge a_sclk) if (a_cs) begin
        if (nb < 16) instr = {instr[14:0], sdio};
        else if (!instr[15]) din = {din[6:0], sdio};
        nb = nb + 1;
        if (nb == 24 && !instr[15]) adc_regs[instr[7:0]] = din;
    end
    always @(negedge a_sclk) if (a_cs && nb >= 16 && instr[15]) begin
        drv = 1; dbit = adc_regs[instr[7:0]][23 - nb];
    end
    always @(posedge a_cs or negedge a_cs) if (!a_cs) drv = 0;
    // ---- MAX2871 ---------------------------------------------------------
    reg l_go = 0; reg [31:0] l_w = 0;
    wire l_busy, l_clk, l_dat, l_cs;
    xq_spi ul (.clk(clk), .rst(rst), .div(8'd8), .start(l_go), .nbits(6'd32), .turn(6'd0),
        .data(l_w), .busy(l_busy), .rdata(), .sclk(l_clk), .mosi(l_dat), .mosi_oe(), .miso(1'b0),
        .cs(l_cs), .le());
    wire LE = ~l_cs;
    reg [31:0] l_sh, l_latched;
    always @(posedge l_clk) if (!LE) l_sh = {l_sh[30:0], l_dat};
    always @(posedge LE) l_latched = l_sh;
    // ---- PE4312 ----------------------------------------------------------
    reg p_go = 0; reg [31:0] p_w = 0;
    wire p_busy, p_clk, p_dat, p_le;
    xq_spi up (.clk(clk), .rst(rst), .div(8'd64), .start(p_go), .nbits(6'd6), .turn(6'd0),
        .data(p_w), .busy(p_busy), .rdata(), .sclk(p_clk), .mosi(p_dat), .mosi_oe(), .miso(1'b0),
        .cs(), .le(p_le));
    reg [5:0] p_sh, p_att;
    always @(posedge p_clk) p_sh = {p_sh[4:0], p_dat};
    always @(posedge p_le) p_att = p_sh;

    task go(input integer w);   // 0 ADC, 1 LO, 2 PE4312 (task arguments are copies)
        begin
            @(posedge clk) #1 begin a_go = (w == 0); l_go = (w == 1); p_go = (w == 2); end
            @(posedge clk) #1 begin a_go = 0; l_go = 0; p_go = 0; end
        end
    endtask
    initial begin
        repeat (5) @(posedge clk); #1 rst = 0;
        // write 0x5A to ADC register 0x14, read it back
        a_rd = 0; a_w = {16'h0014, 8'h5A, 8'd0}; go(0); while (a_busy) @(posedge clk);
        if (adc_regs[8'h14] !== 8'h5A) begin fails = fails + 1; $display("FAIL ADC write"); end
        a_rd = 1; a_w = {16'h8014, 8'h00, 8'd0}; go(0); while (a_busy) @(posedge clk);
        if (a_rdata[7:0] !== 8'h5A) begin fails = fails + 1; $display("FAIL ADC read %h", a_rdata[7:0]); end
        else $display("ok    AD9251 3-wire write and read back 0x14 = 5A");
        // SCLK period
        l_w = 32'h8040_1235; go(1); while (l_busy) @(posedge clk);
        if (l_latched !== 32'h8040_1235) begin fails = fails + 1; $display("FAIL MAX2871 %h", l_latched); end
        else $display("ok    MAX2871 32-bit word latched at LE rising");
        p_w = {6'b101101, 26'd0}; go(2); while (p_busy) @(posedge clk);
        if (p_att !== 6'b101101) begin fails = fails + 1; $display("FAIL PE4312 %b", p_att); end
        else $display("ok    PE4312 6-bit word, MSB first, LE pulse");
        $display("%s spi (%0d failures)", fails ? "FAIL" : "PASS", fails);
        $finish;
    end
    // clock rates (TIMING.md G8)
    real ta, tb2; real pa_ = 0, pp_ = 0;
    always @(posedge a_sclk) begin tb2 = $realtime; if (ta > 0) pa_ = tb2 - ta; ta = tb2; end
    real tp1 = 0; always @(posedge p_clk) begin if (tp1 > 0) pp_ = $realtime - tp1; tp1 = $realtime; end
    final $display("      SCLK period ADC/LO %0.0f ns (<= 10 MHz), PE4312 %0.0f ns (<= 1 MHz)", pa_, pp_);
endmodule
