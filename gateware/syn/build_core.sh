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
# The DUC NCO tables (160 MHz) use the block RAM output register: a DP16KD
# read without it has a 5 ns clock-to-out (yosys maps with REGMODE NOREG).
# xq_nco #(.OREG(1)) adds the matching pipeline stage in synthesis.
{
  echo "read_verilog $files"
  echo "synth_ecp5 -top xqsdr_core"
  echo "select -set nco_oreg t:DP16KD */u_duc.u_nco.* %i"
  echo "select -count @nco_oreg"
  echo 'setparam -set REGMODE_A "OUTREG" -set REGMODE_B "OUTREG" @nco_oreg'
  echo "write_json core.json"
  echo "stat -top xqsdr_core"
} > core.ys
yosys -q -l yosys.log core.ys > /dev/null
echo "DUC NCO block RAMs with OUTREG: $(grep -oE '[0-9]+ objects' yosys.log | tail -1)"
# bounded run (a stuck router never ends): PNR_TIMEOUT seconds, PNR_ROUTER
# router1 or router2 (default router2), PNR_EXTRA more nextpnr options
# (for example "--placer-heap-beta 0.75" against routing congestion)
timeout "${PNR_TIMEOUT:-2400}" nextpnr-ecp5 --25k --package CABGA256 --speed 7 --json core.json --lpf "$lpf" \
  --textcfg core.config --seed "$seed" --timing-allow-fail --report report.json \
  --router "${PNR_ROUTER:-router2}" ${PNR_EXTRA:-} \
  --log nextpnr.log > /dev/null 2>&1 || { grep -E "ERROR" nextpnr.log | head -20; exit 1; }
grep -A40 "Device utilisation" nextpnr.log | grep -E "TRELLIS_COMB|TRELLIS_FF|DP16KD|MULT18X18D|EHXPLLL|TRELLIS_IO|IOLOGIC|DELAYF|OSCG|USRMCLK|TRELLIS_RAMW" || true
grep -E "Max frequency for clock" nextpnr.log | tail -12
