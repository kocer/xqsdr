// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// I/O timing probe for hardware/TIMING.md (plan item S6). This is NOT the
// gateware: it only puts the I/O structures that TIMING.md recommends on
// the real balls of gateware/constraints/xqsdr_main.lpf, so that
// nextpnr-ecp5 (Trellis speed grade 7 data) reports the pad-to-register
// and register-to-pad delays that the static budget uses.
//
//   ADC  : IDDRX1F on ADC_D0-13 and ADC_OR, clocked by ADC_DCO (ball L1,
//          PCLKT6_1) through the primary clock tree, no PLL.
//   DAC  : EHXPLLL on CLK_FPGA (ball P6, GPLL input), CLKOP 160 MHz,
//          ODDRX1F (D0 = D1) on DAC_D0-13 (bank 2) and TXQ_D0-13 (bank 1).
//   GPIF : same PLL, CLKOS 100 MHz. PCLK from an ODDRX1F (D0 = 0, D1 = 1,
//          inverted forwarded clock). DQ0-7 as outputs (write direction),
//          DQ8-15 and FLAGA-D as inputs in IFS1P3DX input registers (a
//          plain always block is NOT packed into the IOLOGIC by nextpnr).
//          ADC data through DELAYG (DEL_MODE SCLK_ALIGNED) into IDDRX1F.
`default_nettype none
module io_timing_top (
    input  wire        ADC_DCO,
    input  wire [13:0] ADC_D,
    input  wire        ADC_OR,
    input  wire        CLK_FPGA,
    output wire [13:0] DAC_D,
    output wire [13:0] TXQ_D,
    output wire        GPIF_PCLK,
    output wire [7:0]  GPIF_DQO,
    input  wire [7:0]  GPIF_DQI,
    input  wire [3:0]  GPIF_FLAG,
    output wire        GPIF_SLWR_N,
    output wire        SINK
);
    // ------------------------------------------------------------ ADC
    wire [14:0] adc_in = {ADC_OR, ADC_D};
    wire [14:0] adc_q0, adc_q1;
    genvar i;
    generate for (i = 0; i < 15; i = i + 1) begin : g_adc
        wire dly;
        DELAYG #(.DEL_MODE("SCLK_ALIGNED")) u_dly (.A(adc_in[i]), .Z(dly));
        IDDRX1F u_iddr (.D(dly), .SCLK(ADC_DCO), .RST(1'b0),
                        .Q0(adc_q0[i]), .Q1(adc_q1[i]));
    end endgenerate
    reg [29:0] adc_r = 0;
    always @(posedge ADC_DCO) adc_r <= {adc_q1, adc_q0} ^ {adc_r[28:0], adc_r[29]};

    // ------------------------------------------------------------ PLL
    // VCO 800 MHz: CLKOP 800/5 = 160 MHz, CLKOS 800/8 = 100 MHz.
    wire clk160, clk100, lock;
    (* FREQUENCY_PIN_CLKI="160" *) (* FREQUENCY_PIN_CLKOP="160" *) (* FREQUENCY_PIN_CLKOS="100" *)
    EHXPLLL #(.CLKI_DIV(1), .CLKFB_DIV(1), .CLKOP_DIV(5), .CLKOS_DIV(8),
              .CLKOP_ENABLE("ENABLED"), .CLKOS_ENABLE("ENABLED"),
              .FEEDBK_PATH("CLKOP"), .CLKOP_CPHASE(4), .CLKOP_FPHASE(0),
              .CLKOS_CPHASE(7), .CLKOS_FPHASE(0))
        u_pll (.CLKI(CLK_FPGA), .CLKFB(clk160), .CLKOP(clk160), .CLKOS(clk100),
               .RST(1'b0), .STDBY(1'b0), .PHASESEL0(1'b0), .PHASESEL1(1'b0),
               .PHASEDIR(1'b0), .PHASESTEP(1'b0), .PHASELOADREG(1'b0),
               .PLLWAKESYNC(1'b0), .ENCLKOP(1'b0), .LOCK(lock));

    // ------------------------------------------------------------ DACs
    reg [27:0] nco = 0;
    always @(posedge clk160) nco <= nco + 28'h1234567;
    generate for (i = 0; i < 14; i = i + 1) begin : g_dac
        ODDRX1F u_oi (.D0(nco[i + 14]), .D1(nco[i + 14]), .SCLK(clk160), .RST(1'b0), .Q(DAC_D[i]));
        ODDRX1F u_oq (.D0(nco[i]),      .D1(nco[i]),      .SCLK(clk160), .RST(1'b0), .Q(TXQ_D[i]));
    end endgenerate

    // ------------------------------------------------------------ GPIF
    ODDRX1F u_pclk (.D0(1'b0), .D1(1'b1), .SCLK(clk100), .RST(1'b0), .Q(GPIF_PCLK));
    reg [8:0] cnt = 0;
    always @(posedge clk100) cnt <= cnt + 9'd1;
    generate for (i = 0; i < 8; i = i + 1) begin : g_dq
        ODDRX1F u_od (.D0(cnt[i]), .D1(cnt[i]), .SCLK(clk100), .RST(1'b0), .Q(GPIF_DQO[i]));
    end endgenerate
    ODDRX1F u_wr (.D0(cnt[8]), .D1(cnt[8]), .SCLK(clk100), .RST(1'b0), .Q(GPIF_SLWR_N));
    wire [11:0] in_pin = {GPIF_FLAG, GPIF_DQI};
    wire [11:0] in_r;
    generate for (i = 0; i < 12; i = i + 1) begin : g_in
        IFS1P3DX u_if (.D(in_pin[i]), .SP(1'b1), .SCLK(clk100), .CD(1'b0), .Q(in_r[i]));
    end endgenerate
    reg [11:0] in_s = 0;
    always @(posedge clk100) in_s <= in_r ^ {in_s[10:0], in_s[11]};

    assign SINK = ^adc_r ^ ^in_s ^ lock;
endmodule
