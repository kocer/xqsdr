#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
# Run every gateware testbench (iverilog) and the Python checks.
#   gateware/sim/run_all.sh [BUILD_DIR] [test ...]
# Tools: iverilog/vvp (OSS CAD Suite), python3 with numpy (system python:
# set PY if the OSS CAD Suite python comes first in PATH).
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
rtl=$(cd "$here/../rtl" && pwd)
out=${1:-$here/build}
shift || true
if [ -n "${OSS_CAD:-}" ]; then PATH="$OSS_CAD/bin:$PATH"; fi
if ! command -v iverilog >/dev/null && [ -d "$HOME/opt/oss-cad-suite/bin" ]; then
  PATH="$HOME/opt/oss-cad-suite/bin:$PATH"
fi
PY=${PY:-/usr/bin/python3}
mkdir -p "$out"
cd "$here"
IV=(iverilog -g2012 "-I$here")
ALL=(nco decim ddcdelay duc txburst iq_eq stream cmd gpif ptt flash adc spi uart gpsdo core)
TESTS=("${@:-${ALL[@]}}")
declare -A RES

comp() {  # comp NAME TOP FILES...
  local n=$1 top=$2; shift 2
  "${IV[@]}" -s "$top" -o "$out/$n.vvp" "$@" > "$out/$n.compile.log" 2>&1
}
run() {   # run NAME ARGS... -> log
  vvp -n "$out/$1.vvp" "${@:2}"
}

for t in "${TESTS[@]}"; do
  ok=1
  case $t in
  nco)
    comp nco tb_nco tb_nco.v "$rtl/xq_nco.v" "$rtl/xq_nco_rom.v" || ok=0
    run nco +freq=1234C000 +dither=0 +out="$out/nco0.txt" > "$out/nco.log" &&
      $PY check_nco.py "$out/nco0.txt" 1234C000 82 >> "$out/nco.log" || ok=0
    run nco +freq=1234C000 +dither=1 +out="$out/nco1.txt" >> "$out/nco.log" &&
      $PY check_nco.py "$out/nco1.txt" 1234C000 110 >> "$out/nco.log" || ok=0 ;;
  decim)
    comp decim tb_decim tb_decim.v "$rtl"/xq_cic.v "$rtl"/xq_fir.v "$rtl"/xq_mul.v "$rtl"/xq_coefs.v \
      "$rtl"/xq_fifo.v "$rtl"/xq_cdc.v || ok=0
    : > "$out/decim.log"
    for c in "2 1 20000" "3 2 30000" "4 0 40000" "7 3 300000"; do
      set -- $c
      run decim +rlog=$1 +gain=$2 +n=$3 +out="$out/dec$1" >> "$out/decim.log" &&
        $PY check_decim.py "$out/dec$1" $1 $2 >> "$out/decim.log" || ok=0
    done ;;
  duc)
    comp duc tb_duc tb_duc.v "$rtl"/*.v || ok=0
    : > "$out/duc.log"
    while IFS='|' read -r args chk; do
      run duc $args +out="$out/duc.txt" >> "$out/duc.log" &&
        eval $PY check_duc.py "$out/duc.txt" $chk >> "$out/duc.log" || ok=0
    done <<'EOF'
+mode=1|1 410 5735 23000 --sfdr 80
+mode=0|0 410 5735 23000 --sfdr 80
+rlog=7 +kb=20|1 20 5735 23000 --sfdr 80
+gq=16384|1 410 5735 23000 --image -9.54 --car 0.75
+ph=3277|1 410 5735 23000 --image -26.02
+dci=100 +dcq=-50|1 410 5735 23000 --dc 100 -50
+qdly=1 +idly=1|1 410 5735 23000 --sfdr 80
EOF
    grep -q "^FAIL" "$out/duc.log" && ok=0 ;;
  iq_eq)
    comp iq_eq tb_iq_eq tb_iq_eq.v "$rtl"/xq_iq_eq.v "$rtl"/xq_mul.v || ok=0
    : > "$out/iq_eq.log"
    for s in 1 2 3; do
      run iq_eq +seed=$s +out="$out/eq$s.txt" >> "$out/iq_eq.log" &&
        $PY check_iq_eq.py "$out/eq$s.txt" >> "$out/iq_eq.log" || ok=0
    done ;;
  gpif)
    comp gpif tb_gpif tb_gpif.v fx3_model.v "$rtl"/xq_gpif.v "$rtl"/xq_io.v "$rtl"/xq_fifo.v \
      "$rtl"/xq_cdc.v "$rtl"/xq_periph.v || ok=0
    : > "$out/gpif.log"
    for tco in 2.0 4.0 7.0 9.5; do
      run gpif +tco=$tco > "$out/gpif_$tco.log"
      cat "$out/gpif_$tco.log" >> "$out/gpif.log"
      grep -q "^PASS" "$out/gpif_$tco.log" || ok=0
    done ;;
  stream)
    comp stream tb_stream tb_stream.v "$rtl"/xq_stream.v "$rtl"/xq_fifo.v "$rtl"/xq_cdc.v || ok=0
    : > "$out/stream.log"
    for p in 0 1 2; do
      run stream +fmt=$p +out="$out/stream$p.txt" >> "$out/stream.log" &&
        $PY check_stream.py "$out/stream$p.txt" $p >> "$out/stream.log" || ok=0
    done ;;
  cmd)   comp cmd tb_cmd tb_cmd.v "$rtl"/xq_cmd.v "$rtl"/xq_fifo.v "$rtl"/xq_cdc.v || ok=0
         run cmd > "$out/cmd.log"; grep -q "^PASS" "$out/cmd.log" || ok=0 ;;
  ddcdelay)
    comp ddcdelay tb_ddcdelay tb_ddcdelay.v "$rtl"/xq_ddc.v "$rtl"/xq_fir.v "$rtl"/xq_cic.v \
      "$rtl"/xq_nco.v "$rtl"/xq_nco_rom.v "$rtl"/xq_mul.v "$rtl"/xq_coefs.v "$rtl"/xq_fifo.v "$rtl"/xq_cdc.v || ok=0
    run ddcdelay > "$out/ddcdelay.log"; grep -q "^PASS" "$out/ddcdelay.log" || ok=0 ;;
  txburst)
    comp txburst tb_txburst tb_txburst.v "$rtl"/*.v || ok=0
    run txburst > "$out/txburst.log"; grep -q "^PASS" "$out/txburst.log" || ok=0 ;;
  ptt)   comp ptt tb_ptt tb_ptt.v "$rtl"/xq_ptt.v "$rtl"/xq_cdc.v || ok=0
         run ptt > "$out/ptt.log"; grep -q "^PASS" "$out/ptt.log" || ok=0 ;;
  flash) comp flash tb_flash tb_flash.v w25q_model.v "$rtl"/xq_flash.v "$rtl"/xq_fifo.v || ok=0
         run flash > "$out/flash.log"; grep -q "^PASS" "$out/flash.log" || ok=0 ;;
  adc)   comp adc tb_adc tb_adc.v "$rtl"/xq_adc_capture.v "$rtl"/xq_io.v "$rtl"/xq_cdc.v || ok=0
         run adc > "$out/adc.log"; grep -q "^PASS" "$out/adc.log" || ok=0 ;;
  spi)   comp spi tb_spi tb_spi.v "$rtl"/xq_periph.v "$rtl"/xq_fifo.v "$rtl"/xq_cdc.v || ok=0
         run spi > "$out/spi.log"; grep -q "^PASS" "$out/spi.log" || ok=0 ;;
  uart)  comp uart tb_uart tb_uart.v "$rtl"/xq_periph.v "$rtl"/xq_fifo.v "$rtl"/xq_cdc.v || ok=0
         run uart > "$out/uart.log"; grep -q "^PASS" "$out/uart.log" || ok=0 ;;
  gpsdo) comp gpsdo tb_gpsdo tb_gpsdo.v "$rtl"/xq_gpsdo.v "$rtl"/xq_cdc.v || ok=0
         run gpsdo > "$out/gpsdo.log"; grep -q "^PASS" "$out/gpsdo.log" || ok=0 ;;
  core)  comp core tb_core tb_core.v fx3_model.v w25q_model.v "$rtl"/*.v || ok=0
         run core > "$out/core.log"; grep -q "^PASS" "$out/core.log" || ok=0 ;;
  *) echo "unknown test $t"; ok=0 ;;
  esac
  RES[$t]=$ok
  printf "%-6s %s   (log %s)\n" "$t" "$([ $ok = 1 ] && echo PASS || echo FAIL)" "$out/$t.log"
done
fail=0
for t in "${TESTS[@]}"; do [ "${RES[$t]}" = 1 ] || fail=1; done
exit $fail
