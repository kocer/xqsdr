#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Write gateware/sim/tb_core_nets.vh: one declaration per core port
(hardware/main/nets/*.json plus the bank 8 flash pins). Inputs that the
testbench drives are `reg` with a start value, all others `wire`.
Run it again when the nets files change (then check tb_core.v)."""
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIRMAP = {"in": "input", "out": "output", "inout": "inout", "od": "inout"}
# inputs driven by tb_core.v and their start values; other inputs (ADC data,
# GPIF flags, FPGA_MISO) are driven by models through wires
DRIVEN = {"PWR_ST_DC": 1, "PG_V5P6": 1, "PG_3V3_A": 1, "CLK_FPGA": 0, "CLK_TCXO_SQ": 0,
          "GPS_TX": 1, "GPS_PPS": 0, "ADC_DCO": 0, "WBRX_BT_FAULT_N": 1, "LO1_MUX": 0,
          "LO1_LD": 1, "LO2_MUX": 0, "LO2_LD": 1, "EXP_PWR_FAULT_N": 1, "EXP_REF_IN": 0,
          "EXP_TRIG_IN": 0, "EXP_PTT_IN_N": 1, "EXP_UART_RX": 1, "DBG_UART_RX": 1,
          "TEMP_ALERT_N": 1, "FX3_FPGA_RESET_N": 0, "FX3_FPGA_MODE": 0, "GPIF_PCLK_FB": 0,
          "USBC_INT_N": 1, "PA_RS485_RX": 1, "PA_INTLK_IN": 1}

nets = {}
for f in sorted(glob.glob(os.path.join(ROOT, "hardware/main/nets/*.json"))):
    d = json.load(open(f))
    for it in (d.get("nets", []) if isinstance(d, dict) else d):
        nets[it["net"]] = DIRMAP[it["dir"]]
nets.update({"FPGA_MOSI": "inout", "FPGA_MISO": "input", "FPGA_CSSPIN": "output"})
lines = ["// SPDX-FileCopyrightText: 2026 kocer",
         "// SPDX-License-Identifier: GPL-3.0-only",
         "// Generated from hardware/main/nets/*.json for tb_core.v (tools/gen_tb_nets.py)"]
for n, d in nets.items():
    if d == "input" and n in DRIVEN:
        lines.append(f"    reg  {n} = 1'b{DRIVEN[n]};")
    else:
        lines.append(f"    wire {n};")
out = os.path.join(ROOT, "gateware/sim/tb_core_nets.vh")
open(out, "w").write("\n".join(lines) + "\n")
print("wrote", out, len(nets), "nets")
