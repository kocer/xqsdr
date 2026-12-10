// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// Clock generation (hardware/TIMING.md rules G2, G3, G4, G9).
// One EHXPLLL on CLK_FPGA (160 MHz), VCO 800 MHz, PFD 20 MHz:
//   CLKOP  clk100     100 MHz  feedback, GPIF write side, control logic
//   CLKOS  clk_dac_i  160 MHz  DUC and AD9744 #1 (DAC_D*), dynamic phase
//   CLKOS2 clk_dac_q  160 MHz  AD9744 #2 (TXQ_D*), dynamic phase
//   CLKOS3 clk100_rx  100 MHz  spare (dynamic phase; the GPIF read capture
//                      uses DELAYF on clk100, see xq_gpif.v)
// Dynamic phase: phasesel 0 = clk_dac_i, 1 = clk_dac_q, 2 = clk100_rx;
// each phasestep pulse moves that output by 1/8 VCO period (156 ps,
// FPGA-TN-02200, to be confirmed on hardware, TIMING.md Q9).
// Start phases (TIMING.md 4.2, offsets from zero phase in VCO cycles and
// eighths): clk_dac_i +4 1/8 (5.2 ns), clk_dac_q +3 7/8 (4.8 ns),
// clk100_rx +3 5/8 (4.5 ns). The *_CPHASE parameters are DIV - 1 +
// offset (ecppll convention).
// OSCG: internal oscillator, 310 MHz / 128 = 2.4 MHz nominal (+-15 %
// ASSUMED), runs without any external clock: safety logic and PLL reset.
`default_nettype none
`timescale 1ns/1ps

module xq_clocks (
    input  wire       clk_in,      // CLK_FPGA
    input  wire       pll_rst,
    input  wire [1:0] phasesel,
    input  wire       phasedir,
    input  wire       phasestep,
    output wire       clk100,
    output wire       clk100_rx,
    output wire       clk_dac_i,
    output wire       clk_dac_q,
    output wire       lock,
    output wire       clk_osc
);
`ifdef SYNTHESIS
    (* FREQUENCY_PIN_CLKI = "160", FREQUENCY_PIN_CLKOP = "100",
       FREQUENCY_PIN_CLKOS = "160", FREQUENCY_PIN_CLKOS2 = "160",
       FREQUENCY_PIN_CLKOS3 = "100", ICP_CURRENT = "12", LPF_RESISTOR = "8" *)
    EHXPLLL #(
        .PLLRST_ENA("ENABLED"), .INTFB_WAKE("DISABLED"), .STDBY_ENABLE("DISABLED"),
        .DPHASE_SOURCE("ENABLED"), .OUTDIVIDER_MUXA("DIVA"), .OUTDIVIDER_MUXB("DIVB"),
        .OUTDIVIDER_MUXC("DIVC"), .OUTDIVIDER_MUXD("DIVD"),
        .CLKI_DIV(8), .CLKFB_DIV(5), .FEEDBK_PATH("CLKOP"),
        .CLKOP_ENABLE("ENABLED"), .CLKOP_DIV(8), .CLKOP_CPHASE(7), .CLKOP_FPHASE(0),
        .CLKOS_ENABLE("ENABLED"), .CLKOS_DIV(5), .CLKOS_CPHASE(8), .CLKOS_FPHASE(1),
        .CLKOS2_ENABLE("ENABLED"), .CLKOS2_DIV(5), .CLKOS2_CPHASE(7), .CLKOS2_FPHASE(7),
        .CLKOS3_ENABLE("ENABLED"), .CLKOS3_DIV(8), .CLKOS3_CPHASE(10), .CLKOS3_FPHASE(5)
    ) u_pll (
        .CLKI(clk_in), .CLKFB(clk100), .RST(pll_rst), .STDBY(1'b0),
        .CLKOP(clk100), .CLKOS(clk_dac_i), .CLKOS2(clk_dac_q), .CLKOS3(clk100_rx),
        .LOCK(lock), .PHASESEL1(phasesel[1]), .PHASESEL0(phasesel[0]),
        .PHASEDIR(phasedir), .PHASESTEP(phasestep), .PHASELOADREG(1'b0),
        .PLLWAKESYNC(1'b0), .ENCLKOP(1'b0), .ENCLKOS(1'b0), .ENCLKOS2(1'b0),
        .ENCLKOS3(1'b0));
    OSCG #(.DIV(128)) u_osc (.OSC(clk_osc));
`else
    // ---- simulation model: phases in steps of 0.15625 ns
    reg c100 = 1'b0, osc = 1'b0, lk = 1'b0;
    always #5.0 c100 = ~c100;
    always #206.4 osc = ~osc;
    integer st_i = 33, st_q = 31, st_rx = 29;   // start offsets in 1/8 VCO cycles
    always @(posedge phasestep) begin
        case (phasesel)
            2'd0: st_i  = phasedir ? st_i  - 1 : st_i  + 1;
            2'd1: st_q  = phasedir ? st_q  - 1 : st_q  + 1;
            2'd2: st_rx = phasedir ? st_rx - 1 : st_rx + 1;
            default: ;
        endcase
    end
    reg ci = 1'b0, cq = 1'b0, crx = 1'b0;
    always @(clk_in) ci  <= #(0.15625 * (st_i  % 40)) clk_in;
    always @(clk_in) cq  <= #(0.15625 * (st_q  % 40)) clk_in;
    always @(c100)   crx <= #(0.15625 * (st_rx % 64)) c100;
    always @(posedge pll_rst) lk = 1'b0;
    always @(negedge pll_rst) begin #1000; if (!pll_rst) lk = 1'b1; end
    assign clk100    = c100;
    assign clk100_rx = crx;
    assign clk_dac_i = ci;
    assign clk_dac_q = cq;
    assign lock      = lk;
    assign clk_osc   = osc;
`endif
endmodule

`default_nettype wire
