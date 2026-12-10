#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
# Synthesis and place-and-route of xqsdr_core for resource and timing
# reports (not a release build: the generated top level does that).
#   gateware/syn/build_core.sh LPF [BUILD_DIR] [SEED]
# LPF: a constraint file with the LOCATE/IOBUF lines of the core ports
# (the generated xqsdr_main.lpf plus the bank 8 flash pins) and the
# FREQUENCY lines. Tools: OSS CAD Suite (OSS_CAD or ~/opt/oss-cad-suite).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
rtl=$(cd "$here/../rtl" && pwd)
lpf=$(realpath "$1")
out=${2:-$here/build}
seed=${3:-1}
if [ -n "${OSS_CAD:-}" ]; then PATH="$OSS_CAD/bin:$PATH"; fi
if ! command -v nextpnr-ecp5 >/dev/null && [ -d "$HOME/opt/oss-cad-suite/bin" ]; then
  PATH="$HOME/opt/oss-cad-suite/bin:$PATH"
fi
mkdir -p "$out"
cd "$out"
files=$(ls "$rtl"/*.v | tr '\n' ' ')
yosys -q -l yosys.log -p "read_verilog -D XQ_NCO_LUT=\"$rtl/nco_qlut.hex\" $files; \
  synth_ecp5 -top xqsdr_core -json core.json; stat -top xqsdr_core" > /dev/null
nextpnr-ecp5 --25k --package CABGA256 --speed 7 --json core.json --lpf "$lpf" \
  --textcfg core.config --seed "$seed" --timing-allow-fail --report report.json \
  --log nextpnr.log > /dev/null 2>&1 || { grep -E "ERROR" nextpnr.log | head -20; exit 1; }
grep -A40 "Device utilisation" nextpnr.log | grep -E "TRELLIS_COMB|TRELLIS_FF|DP16KD|MULT18X18D|EHXPLLL|TRELLIS_IO|IOLOGIC|DELAYF|OSCG|USRMCLK|TRELLIS_RAMW" || true
grep -E "Max frequency for clock" nextpnr.log | tail -12
