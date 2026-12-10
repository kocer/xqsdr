// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
// Raw packer + frame builder: an ADC ramp in raw 16-bit and packed 14-bit
// format; the frames are read on the clk100 side and checked by
// check_stream.py (headers, time stamps, unpacking).  +pack=<0|1> +out=<file>
`timescale 1ns/1ps
module tb_stream;
    reg clk = 0, rclk = 0;
    always #6.25 clk = ~clk;
    always #5 rclk = ~rclk;
    reg rst = 1, arst = 1;
    integer pk, fd, n = 0;
    reg pack = 0;
    reg [13:0] s = 0;
    reg [63:0] ts = 0;
    wire uv; wire [31:0] u;
    xq_raw_pack up (.clk(clk), .rst(rst), .pack(pack), .s(s), .s_or(s[5:0] == 0), .u_v(uv), .u(u));
    wire [31:0] rd; wire rv; wire [11:0] rc;
    reg take = 0;
    xq_rx_framer #(.AW(11)) fr (.clk(clk), .rst(rst), .arst(arst), .fmt(pack ? 2'd2 : 2'd1),
        .stream(4'd0), .u_v(uv), .u(u), .ts(ts), .f_or(1'b0), .f_sat(1'b0), .drops(),
        .rclk(rclk), .rd_en(take), .rd_data(rd), .rd_valid(rv), .rd_count(rc));
    always @(posedge clk) if (!rst) begin s <= s + 3; ts <= ts + 1; end
    always @(posedge rclk) begin
        take <= rv && !take;
        if (rv && take) begin $fwrite(fd, "%08x\n", rd); n = n + 1; end
    end
    reg [1023:0] fname;
    initial begin
        if (!$value$plusargs("pack=%d", pk)) pk = 0;
        if (!$value$plusargs("out=%s", fname)) fname = "stream.txt";
        pack = pk[0];
        fd = $fopen(fname, "w");
        #100 arst = 0; #100 rst = 0;
        #200000;
        $fclose(fd);
        $display("units %0d", n);
        $finish;
    end
endmodule
