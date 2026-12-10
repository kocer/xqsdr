#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Generate the gateware tables.

Output (in gateware/rtl):
  nco_qlut.hex  quarter-wave sine table, 4096 x 17 bit, T[a] =
                round(131071 * sin(2 pi (a + 0.5) / 16384)) (reference copy).
  xq_nco_rom.v  the same table as four 1024-entry ROM modules.
  xq_coefs.v    FIR coefficient ROMs (combinational case statements):
                xq_coef_ddc: 48-tap decimate-by-2 CIC compensator, 24 unique
                             coefficients, sum of all taps = 2**17.
                xq_coef_duc: 32-tap interpolate-by-2 CIC pre-compensator,
                             16 coefficients of the even phase (the odd phase
                             is the same set reversed), sum per phase = 2**16.

Design method: weighted least squares on a dense grid. Pass band: the
inverse of the CIC droop, sinc(f)**K with K = 5 (asymptotic form, valid for
a CIC rate of 8 or more; at rate 4 the pass-band error is below 0.2 dB).
Frequencies are normalised to the higher of the two FIR rates.

    python3 gateware/tools/gen_tables.py [--check]
"""
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RTL = os.path.join(os.path.dirname(HERE), "rtl")

K_CIC = 5
DDC = dict(L=48, fp=0.20, fs=0.30, w_stop=50.0, sum_bits=17)
DUC = dict(L=32, fp=0.175, fs=0.325, w_stop=50.0, sum_bits=17)  # 2**16 per phase


def cic_droop(f, k=K_CIC):
    x = np.pi * np.asarray(f, dtype=float)
    r = np.ones_like(x)
    nz = x != 0
    r[nz] = np.abs(np.sin(x[nz]) / x[nz]) ** k
    return r


def design(L, fp, fs, w_stop, **_):
    n = np.arange(L) - (L - 1) / 2.0
    fpg = np.linspace(0.0, fp, 600)
    fsg = np.linspace(fs, 0.5, 600)
    A = np.vstack([np.cos(2 * np.pi * np.outer(fpg, n)),
                   w_stop * np.cos(2 * np.pi * np.outer(fsg, n))])
    d = np.concatenate([1.0 / cic_droop(fpg), np.zeros_like(fsg)])
    h = np.linalg.lstsq(A, d, rcond=None)[0]
    h = 0.5 * (h + h[::-1])          # exact symmetry
    return h / h.sum()


def quantise(h, sum_bits):
    q = np.round(h * 2 ** sum_bits).astype(int)
    # make the sum exact: correct the centre pair
    err = 2 ** sum_bits - q.sum()
    c = len(q) // 2
    q[c - 1] += err // 2
    q[c] += err - err // 2
    assert (q == q[::-1]).all(), "coefficients not symmetric"
    assert np.abs(q).max() < 2 ** 17, "coefficient does not fit 18 bits"
    return q


def response(q, nfft=1 << 16):
    H = np.fft.rfft(q, nfft)
    f = np.arange(len(H)) / nfft
    return f, np.abs(H) / q.sum()


def report(name, q, fp, fs):
    f, H = response(q)
    tot = H * cic_droop(f)
    pb = tot[f <= fp]
    sb = H[f >= fs]
    rip = 20 * np.log10(pb.max() / pb.min())
    att = -20 * np.log10(sb.max())
    print(f"{name}: {len(q)} taps, max |c| {np.abs(q).max()}, "
          f"pass-band ripple with CIC {rip:.3f} dB, stop-band {att:.1f} dB")
    return rip, att


def nco_table():
    a = np.arange(4096)
    t = np.round(131071 * np.sin(2 * np.pi * (a + 0.5) / 16384)).astype(int)
    assert t.min() >= 0 and t.max() <= 131071
    return t


def verilog_rom(name, coefs, abits, comment):
    # function + continuous assignment: evaluated at time zero in every
    # simulator (an always @(*) block is not)
    lines = [f"// {comment}",
             f"module {name} (",
             f"    input  wire [{abits-1}:0] k,",
             "    output wire signed [17:0] c",
             ");",
             f"    function signed [17:0] rom(input [{abits-1}:0] a);",
             "        case (a)"]
    for i, v in enumerate(coefs):
        s = "-" if v < 0 else ""
        lines.append(f"            {abits}'d{i}: rom = {s}18'sd{abs(int(v))};")
    lines += ["            default: rom = 18'sd0;", "        endcase", "    endfunction",
              "    assign c = rom(k);", "endmodule", ""]
    return "\n".join(lines)


def main():
    hd = design(**DDC)
    qd = quantise(hd, DDC["sum_bits"])
    hu = design(**DUC)
    qu = quantise(hu, DUC["sum_bits"])
    rd = report("DDC FIR", qd, DDC["fp"], DDC["fs"])
    ru = report("DUC FIR", qu, DUC["fp"], DUC["fs"])
    ph0, ph1 = qu[0::2], qu[1::2]
    assert (ph1 == ph0[::-1]).all()
    assert ph0.sum() == 2 ** 16
    if "--check" in sys.argv:
        return 0
    t = nco_table()
    with open(os.path.join(RTL, "nco_qlut.hex"), "w") as fh:
        fh.write("\n".join(f"{v:05x}" for v in t) + "\n")
    # four 1024-entry ROM segments (one block RAM each, two read ports)
    seg = []
    for k in range(4):
        lines = [f"// quarter-wave table entries {1024*k}..{1024*k+1023}",
                 f"module xq_nco_seg{k} (",
                 "    input  wire        clk,",
                 "    input  wire [9:0]  aa,",
                 "    input  wire [9:0]  ab,",
                 "    output reg  [16:0] qa = 0,",
                 "    output reg  [16:0] qb = 0",
                 ");",
                 "    function [16:0] rom(input [9:0] a);",
                 "        case (a)"]
        for i in range(1024):
            lines.append(f"            10'd{i}: rom = 17'h{t[1024*k+i]:05x};")
        lines += ["            default: rom = 17'h0;", "        endcase", "    endfunction",
                  "    always @(posedge clk) begin", "        qa <= rom(aa);",
                  "        qb <= rom(ab);", "    end", "endmodule", ""]
        seg.append("\n".join(lines))
    with open(os.path.join(RTL, "xq_nco_rom.v"), "w") as fh:
        fh.write("// SPDX-FileCopyrightText: 2026 kocer\n"
                 "// SPDX-License-Identifier: GPL-3.0-only\n"
                 "// Generated by gateware/tools/gen_tables.py. Do not edit.\n"
                 "// NCO quarter-wave table, 4096 x 17 bit, T[a] = round(131071 sin(2 pi (a + 0.5) / 16384)),\n"
                 "// in four segments of 1024 (one block RAM each, synchronous read).\n"
                 "`default_nettype none\n`timescale 1ns/1ps\n\n" + "\n".join(seg) + "`default_nettype wire\n")
    hdr = ("// SPDX-FileCopyrightText: 2026 kocer\n"
           "// SPDX-License-Identifier: GPL-3.0-only\n"
           "// Generated by gateware/tools/gen_tables.py. Do not edit.\n"
           "`default_nettype none\n`timescale 1ns/1ps\n\n")
    body = verilog_rom(
        "xq_coef_ddc", qd[:DDC["L"] // 2], 5,
        f"DDC: h[0..23] of a {DDC['L']}-tap symmetric filter, sum 2**17, "
        f"pass {DDC['fp']} stop {DDC['fs']} of the input rate, "
        f"ripple {rd[0]:.3f} dB, stop {rd[1]:.1f} dB")
    body += "\n" + verilog_rom(
        "xq_coef_duc", ph0, 4,
        f"DUC: even phase h[0], h[2], .. h[30] of a {DUC['L']}-tap symmetric filter, "
        f"sum per phase 2**16, pass {DUC['fp']} stop {DUC['fs']} of the output rate, "
        f"ripple {ru[0]:.3f} dB, stop {ru[1]:.1f} dB")
    with open(os.path.join(RTL, "xq_coefs.v"), "w") as fh:
        fh.write(hdr + body + "`default_nettype wire\n")
    print("wrote", os.path.join(RTL, "nco_qlut.hex"), os.path.join(RTL, "xq_nco_rom.v"),
          os.path.join(RTL, "xq_coefs.v"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
