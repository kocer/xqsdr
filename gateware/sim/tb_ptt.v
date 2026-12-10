// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// Transmit safety cases for xq_ptt (real timing: 2.42 MHz oscillator,
// default tick constants).
`timescale 1ns/1ps
module tb_ptt;
    reg clk = 0;
    always #206.6 clk = ~clk;            // 2.42 MHz nominal
    reg hb_tgl = 0, arm_tgl = 0, disarm_tgl = 0, clr_tgl = 0;
    reg [7:0] clr_mask = 8'hff;
    reg req = 0, ext_allow = 0, exp_en = 0;
    reg [2:0] path = 1, band = 3, sb = 0;
    reg [15:0] rf_ms = 10, tail_ms = 1;
    reg [11:0] hb_ms = 100;
    reg [2:0] rails = 3'b000;
    reg dc = 1, intlk = 1, ext_n = 1, lock = 1, pg = 1;
    wire armed, hb_ok, ptt_pa, ptt_exp, rf, txa, pre;
    wire [2:0] lpath, lband, lsb, st;
    wire [7:0] fault, last;
    xq_ptt dut (.clk(clk), .hb_tgl(hb_tgl), .arm_tgl(arm_tgl), .disarm_tgl(disarm_tgl),
        .clr_tgl(clr_tgl), .clr_mask(clr_mask), .req_host(req), .ext_allow(ext_allow),
        .exp_out_en(exp_en), .path_in(path), .band_in(band), .sb_in(sb), .pre_in(1'b0),
        .rf_ms_in(rf_ms), .tail_ms_in(tail_ms), .hb_ms_in(hb_ms), .rails_in(rails),
        .dc_in(dc), .intlk_in(intlk), .ext_ptt_n_in(ext_n), .lock_in(lock), .pg3v3a_in(pg),
        .armed(armed), .hb_ok(hb_ok), .ptt_pa(ptt_pa), .ptt_exp(ptt_exp), .rf_gate(rf),
        .tx_active(txa), .path(lpath), .band(lband), .sb(lsb), .pre(pre), .state(st),
        .fault(fault), .last_drop(last));
    // PA_PTT_N as in the core: gated by the interlock pin
    wire PA_PTT_N = ~(ptt_pa & intlk);

    integer fails = 0;
    task check(input cond, input [8*64-1:0] what);
        begin
            if (!cond) begin fails = fails + 1; $display("FAIL  %0s (t = %0.3f ms) fault %b armed %b hb %b st %0d rf %b ptt_n %b", what, $realtime / 1e6, fault, armed, hb_ok, st, rf, PA_PTT_N); end
            else $display("ok    %0s", what);
        end
    endtask
    // heartbeat every 20 ms while hb_run
    reg hb_run = 0;
    always begin #20000000; if (hb_run) hb_tgl = ~hb_tgl; end
    task ms(input real m); #(m * 1e6); endtask
    task clear_faults; begin clr_tgl = ~clr_tgl; ms(0.1); end endtask

    real t_ptt, t_rf, t_rfoff, t_pttoff, t_hb;
    always @(hb_tgl) t_hb = $realtime;
    always @(negedge PA_PTT_N) t_ptt = $realtime;
    always @(posedge PA_PTT_N) t_pttoff = $realtime;
    always @(posedge rf) t_rf = $realtime;
    always @(negedge rf) t_rfoff = $realtime;

    initial begin
        ms(1);
        check(PA_PTT_N && !rf && !armed && !txa, "after configuration: PTT inactive, RF gate closed, not armed");
        // 1. request without heartbeat / arm
        req = 1; ms(5);
        check(PA_PTT_N && !rf && fault[4], "request while not armed: refused, fault REJ");
        req = 0; clear_faults;
        arm_tgl = ~arm_tgl; ms(1);
        check(!armed, "arm without heartbeat: not armed");
        // 2. heartbeat + arm + valid HF PA band
        hb_run = 1; hb_tgl = ~hb_tgl; ms(1);
        arm_tgl = ~arm_tgl; ms(1);
        check(armed && hb_ok, "heartbeat + arm key: armed");
        req = 1; ms(30);
        check(!PA_PTT_N && rf, "HF PA transmit: PTT active, RF gate open");
        check(t_rf - t_ptt >= 10.0e6, "RF gate opens >= 10 ms after PTT");
        $display("      PTT -> RF %0.3f ms", (t_rf - t_ptt) / 1e6);
        // 3. latched configuration
        band = 0; path = 4; ms(2);
        check(lpath == 1 && lband == 3 && !PA_PTT_N, "configuration change during TX: latched values kept");
        path = 1; band = 3;
        // 4. release
        req = 0; ms(20);
        check(PA_PTT_N && !rf && t_pttoff > t_rfoff, "request released: RF off before PTT off");
        check(t_pttoff - t_rfoff >= 1.0e6, "PTT held >= 1 ms after RF off");
        $display("      RF off -> PTT off %0.3f ms", (t_pttoff - t_rfoff) / 1e6);
        // 5. heartbeat loss during TX
        req = 1; ms(15);
        check(rf, "second transmit running");
        hb_run = 0; ms(140);
        check(PA_PTT_N && !rf && fault[0] && !armed, "heartbeat lost: PTT dropped, fault HB, disarmed");
        $display("      last heartbeat -> PTT off %0.3f ms (timeout 100 ms)", (t_pttoff - t_hb) / 1e6);
        req = 0;
        hb_run = 1; hb_tgl = ~hb_tgl; ms(1); clear_faults;
        req = 1; ms(5);
        check(PA_PTT_N && fault[4], "after heartbeat loss: no TX until re-armed");
        req = 0; clear_faults; arm_tgl = ~arm_tgl; ms(1);
        // 6. interlock opens during TX
        req = 1; ms(15);
        check(rf && !PA_PTT_N, "third transmit running");
        intlk = 0; #2000;
        check(PA_PTT_N, "interlock open: PA_PTT_N inactive at once (gate)");
        ms(1);
        check(!rf && fault[1], "interlock open: RF gate closed, fault INTLK");
        intlk = 1; req = 0; ms(15); clear_faults;
        // 7. invalid band selections
        band = 0; req = 1; ms(15);
        check(PA_PTT_N && !rf && fault[4], "path HF+PA, band code 0: refused");
        req = 0; band = 3; clear_faults;
        path = 4; sb = 3'd2; rails = 3'b101; req = 1; ms(15);
        check(!rf && !txa && fault[4], "path WB IQ, spare arm RF3: refused");
        req = 0; clear_faults;
        path = 3; sb = 3'd0; rails = 3'b011; req = 1; ms(15);
        check(!rf && fault[4], "path WB 144, arm RF1: refused");
        req = 0; clear_faults;
        path = 4; sb = 3'd6; rails = 3'b001; req = 1; ms(15);
        check(!rf && fault[4], "path WB IQ without EN_5V0_IQ: refused");
        req = 0; clear_faults;
        // 8. valid WB IQ transmit: no PA PTT
        path = 4; sb = 3'd6; rails = 3'b101; req = 1; ms(15);
        check(rf && txa && PA_PTT_N, "WB IQ transmit (arm RF7): RF on, PA PTT stays inactive");
        // 9. DC input lost
        dc = 0; ms(1);
        check(!rf && fault[2], "DC input lost: RF gate closed, fault DC");
        dc = 1; req = 0; ms(15); clear_faults;
        // 10. PLL unlock
        path = 1; band = 5; rails = 0; req = 1; ms(15);
        check(rf, "fourth transmit running");
        lock = 0; ms(1);
        check(!rf && fault[3], "PLL unlock: RF gate closed, fault LOCK");
        ms(1);
        check(PA_PTT_N, "PLL unlock: PTT released after the fault tail");
        lock = 1; req = 0; ms(15); clear_faults;
        // 11. external PTT
        ext_n = 0; ms(15);
        check(PA_PTT_N && !rf, "EXP_PTT_IN_N without ext_allow: no TX");
        ext_allow = 1; ms(15);
        check(!PA_PTT_N && rf, "EXP_PTT_IN_N with ext_allow: TX");
        ext_n = 1; ms(15);
        check(PA_PTT_N && !rf, "EXP_PTT_IN_N released: TX ends");
        // 12. disarm write during TX
        req = 1; ms(15);
        disarm_tgl = ~disarm_tgl; ms(1);
        check(!rf && fault[5], "disarm during TX: RF gate closed, fault ARM");
        req = 0; ms(15);
        $display("%s ptt safety (%0d failures)", fails ? "FAIL" : "PASS", fails);
        $finish;
    end
endmodule
