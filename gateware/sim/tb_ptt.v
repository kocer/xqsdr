// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// Transmit safety cases for xq_ptt (PROTOCOL.md 10), real timing:
// 2.42 MHz oscillator, default tick constants.
`timescale 1ns/1ps
module tb_ptt;
    reg clk = 0;
    always #206.6 clk = ~clk;            // 2.42 MHz nominal
    reg hb_tgl = 0, arm_tgl = 0, disarm_tgl = 0, clr_tgl = 0;
    reg [7:0] clr_mask = 8'hff;
    reg req = 0;
    reg [1:0] path = 1;
    reg [3:0] arm = 0;
    reg [2:0] band = 3;
    reg [15:0] rf_ms = 10, tot_s = 0;
    reg [9:0] hb_ms = 200;
    reg permit = 1, dc = 1, intlk = 1, lo2 = 1, lock = 1;
    wire armed, hb_ok, ptt_pa, rf, txa, wbtx, en_tx, en_mix, en_iq, pre, plan_ok, refused;
    wire [1:0] lpath; wire [3:0] larm; wire [2:0] lband, st;
    wire [7:0] fault, offr, refr;
    xq_ptt dut (.clk(clk), .hb_tgl(hb_tgl), .arm_tgl(arm_tgl), .disarm_tgl(disarm_tgl),
        .clr_tgl(clr_tgl), .clr_mask(clr_mask), .req_host(req), .path_in(path), .arm_in(arm),
        .pre_in(1'b0), .band_in(band), .rf_ms_in(rf_ms), .hb_ms_in(hb_ms), .tot_s_in(tot_s),
        .permit_in(permit), .dc_in(dc), .intlk_in(intlk), .lo2_in(lo2), .lock_in(lock),
        .armed(armed), .hb_ok(hb_ok), .ptt_pa(ptt_pa), .rf_gate(rf), .tx_active(txa),
        .wb_tx(wbtx), .en_tx(en_tx), .en_mix(en_mix), .en_iq(en_iq), .path(lpath), .arm(larm),
        .pre(pre), .band(lband), .plan_ok(plan_ok), .state(st), .fault(fault),
        .off_reason(offr), .ref_reason(refr), .refused(refused));
    // as in the core: PA_PTT_N gated by the interlock pin; rails gated by DC
    wire PA_PTT_N = ~(ptt_pa & intlk);
    wire EN_TX = en_tx & dc;

    integer fails = 0;
    task check(input cond, input [8*72-1:0] what);
        begin
            if (!cond) begin
                fails = fails + 1;
                $display("FAIL  %0s (t %0.1f ms, fault %b armed %b st %0d rf %b off %0d ref %0d)",
                         what, $realtime / 1e6, fault, armed, st, rf, offr, refr);
            end else $display("ok    %0s", what);
        end
    endtask
    reg hb_run = 0;
    real t_hb, t_ptt, t_rf, t_rfoff, t_pttoff;
    always begin #50000000; if (hb_run) hb_tgl = ~hb_tgl; end   // every 50 ms
    always @(hb_tgl) t_hb = $realtime;
    always @(negedge PA_PTT_N) t_ptt = $realtime;
    always @(posedge PA_PTT_N) t_pttoff = $realtime;
    always @(posedge rf) t_rf = $realtime;
    always @(negedge rf) t_rfoff = $realtime;
    task ms(input real m); #(m * 1e6); endtask
    task clear; begin clr_tgl = ~clr_tgl; ms(0.1); end endtask
    task do_arm; begin arm_tgl = ~arm_tgl; ms(1); end endtask
    task stop; begin req = 0; ms(15); end endtask

    initial begin
        ms(1);
        check(PA_PTT_N && !rf && !armed && !txa && !EN_TX, "after configuration: PTT off, RF off, rails off, not armed");
        req = 1; ms(5);
        check(PA_PTT_N && refr == 4 && refused, "request while not armed: refused, reason 4");
        req = 0; clear;
        do_arm;
        check(!armed, "arm without heartbeat: not armed");
        hb_run = 1; hb_tgl = ~hb_tgl; ms(1); do_arm;
        check(armed && hb_ok, "heartbeat + arm: armed");
        // HF with PA
        req = 1; ms(30);
        check(!PA_PTT_N && rf && !EN_TX, "HF + PA band 3: PTT on, RF on, no WB rails");
        check(t_rf - t_ptt >= 10.0e6, "RF drive >= 10 ms after PTT");
        $display("      PTT -> RF %0.3f ms", (t_rf - t_ptt) / 1e6);
        path = 3; band = 0; ms(2);
        check(lpath == 1 && lband == 3, "settings written during TX: latched values kept");
        path = 1; band = 3;
        stop;
        check(PA_PTT_N && !rf && t_pttoff > t_rfoff && t_pttoff - t_rfoff >= 1.0e6 && offr == 1,
              "PTT off: RF off first, PTT 1 ms later, reason 1");
        // heartbeat loss
        req = 1; ms(15);
        hb_run = 0; ms(250);
        check(PA_PTT_N && !rf && !armed && fault[0] && offr == 2, "heartbeat lost: off, disarmed, reason 2");
        $display("      last heartbeat -> PTT off %0.1f ms (time-out 200 ms)", (t_pttoff - t_hb) / 1e6);
        req = 0; hb_run = 1; hb_tgl = ~hb_tgl; ms(1); do_arm;
        req = 1; ms(5);
        check(PA_PTT_N && refr == 13, "latched heartbeat fault blocks TX: reason 13");
        req = 0; clear;
        req = 1; ms(15);
        check(rf, "after the fault clear: TX again");
        // TX PERMIT
        permit = 0; ms(1);
        check(!rf && offr == 10, "TX PERMIT low: RF off, reason 10");
        ms(1); check(PA_PTT_N, "TX PERMIT low: PTT off after the fault tail");
        permit = 1; stop; clear;
        // interlock
        req = 1; ms(15);
        intlk = 0; #2000;
        check(PA_PTT_N, "interlock open: PA_PTT_N inactive at once (pin gate)");
        ms(1);
        check(!rf && offr == 6, "interlock open: RF off, reason 6");
        stop; clear;
        band = 0; req = 1; ms(15);
        check(rf && PA_PTT_N, "HF path, PA band 0: TX without PA PTT, interlock not needed");
        intlk = 1; stop; band = 3;
        // plan checks
        path = 0; req = 1; ms(5);
        check(!txa && refr == 11, "TX_PATH 0: refused, reason 11");
        req = 0; clear;
        path = 3; arm = 3; req = 1; ms(5);
        check(!txa && refr == 11, "WB IQ, spare arm 3: refused, reason 11");
        req = 0; clear;
        path = 2; arm = 1; req = 1; ms(5);
        check(!txa && refr == 11, "WB mixer, arm 1: refused, reason 11");
        req = 0; clear;
        path = 3; arm = 7; lo2 = 0; req = 1; ms(5);
        check(!txa && refr == 9, "WB IQ without LO2 lock: refused, reason 9");
        req = 0; clear; lo2 = 1;
        // WB IQ transmit
        path = 3; arm = 7; req = 1; ms(15);
        check(rf && txa && wbtx && EN_TX && en_iq && !en_mix && PA_PTT_N,
              "WB IQ arm 7: RF on, EN_5V0_TX + EN_5V0_IQ, no PA PTT");
        lo2 = 0; ms(1);
        check(!rf && offr == 9, "LO2 unlock during WB TX: RF off, reason 9");
        lo2 = 1; stop; clear;
        check(!EN_TX && !en_iq && !wbtx, "after release: WB rails off");
        path = 2; arm = 8; req = 1; ms(15);
        check(rf && EN_TX && en_mix && !en_iq, "WB mixer arm 8: EN_5V0_TX + EN_5V0_TXMIX");
        dc = 0; ms(0.5);
        check(!rf && !EN_TX && offr == 5, "DC lost: RF off, rails off < 1 ms, reason 5");
        dc = 1; stop; clear;
        // transmit time-out
        path = 1; band = 3; tot_s = 1; req = 1; ms(1100);
        check(!rf && offr == 8 && fault[4], "transmit time-out 1 s: off, reason 8");
        stop; clear; tot_s = 0;
        // disarm during TX
        req = 1; ms(15);
        disarm_tgl = ~disarm_tgl; ms(1);
        check(!rf && offr == 12 && !armed, "disarm during TX: off, reason 12");
        stop;
        $display("%s ptt safety (%0d failures)", fails ? "FAIL" : "PASS", fails);
        $finish;
    end
endmodule
