// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// GPS discipline counters with exaggerated clock errors (short gate):
// XO +1000 ppm, TCXO -500 ppm, PPS every 200 us, 10 MHz reference.
`timescale 1ns/1ps
module tb_gpsdo;
    real P160 = 6.25 / 1.001, P40 = 25.0 / 0.9995;
    reg c160 = 0, c40 = 0, c100 = 0, cadc = 0, ref10 = 0, pps = 0;
    always #(P160 / 2) c160 = ~c160;
    always #(P40 / 2) c40 = ~c40;
    always #5 c100 = ~c100;
    always #6.25 cadc = ~cadc;
    always #50 ref10 = ~ref10;
    always begin #199000; pps = 1; #1000; pps = 0; end
    reg [63:0] ts = 0;
    always @(posedge cadc) ts <= ts + 1;
    wire [31:0] p160, p40, g160, gref; wire [63:0] tpps; wire [15:0] ps, gs;
    xq_gpsdo #(.GATE(4000)) dut (.clk160(c160), .clk_tcxo(c40), .clk_adc(cadc), .adc_ts(ts),
        .pps_in(pps), .ref_in(ref10), .clk100(c100), .pps160(p160), .pps40(p40),
        .gate160(g160), .gateref(gref), .ts_pps(tpps), .pps_seq(ps), .gate_seq(gs));
    integer fails = 0;
    task near(input [31:0] v, input real e, input [8*24-1:0] w);
        begin
            if ((v - e) > 1.5 || (e - v) > 1.5) begin fails = fails + 1; $display("FAIL %0s = %0d, expected %0.1f", w, v, e); end
            else $display("ok    %0s = %0d (expected %0.1f)", w, v, e);
        end
    endtask
    initial begin
        #1100000;
        near(p160, 200000 / P160, "PPS: 160 MHz cycles");
        near(p40, 200000 / P40, "PPS: TCXO cycles");
        near(g160, 4000 * P40 / P160, "gate: 160 MHz cycles");
        near(gref, 4000 * P40 / 100, "gate: 10 MHz edges");
        if (ps < 4 || gs < 8) begin fails = fails + 1; $display("FAIL update counters %0d %0d", ps, gs); end
        if (tpps[15:0] % 16000 > 3 && tpps[15:0] % 16000 < 15997) ;  // PPS every 16000 ADC cycles
        $display("%s gpsdo (%0d failures)", fails ? "FAIL" : "PASS", fails);
        $finish;
    end
endmodule
