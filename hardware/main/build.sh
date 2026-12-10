#!/usr/bin/env bash
# Build the main board schematic: project skeleton, sheet generators,
# KiCad canonical form, ERC.
#   ./build.sh                 all generators
#   ./build.sh gen_03_hf_rx.py only the given generators (others keep their file)
# Exit status 1 when fp_pin_check.py finds a pin without pad or a pad without pin.
# A lock serialises parallel builds (several authors work at the same time).
set -e
cd "$(dirname "$0")"
exec 9>.build.lock
flock -w 300 9
python3 -c "import sys; sys.path.insert(0,'../common'); import mkproject, board; mkproject.main('.', board.PROJECT, board.SHEETS)"
gens=("$@")
# gen_09_fpga.py reads the nets files of all other sheets (ball map, .lpf):
# it runs last, after every sheet has written its nets file.
[ ${#gens[@]} -eq 0 ] && gens=($(ls gen_*.py | grep -v '^gen_09_fpga.py$') gen_09_fpga.py)
for g in "${gens[@]}"; do [ -e "$g" ] || continue; echo "== $g"; python3 "$g"; done
for g in "${gens[@]}"; do f="${g#gen_}"; f="${f%.py}.kicad_sch"; [ -e "$f" ] && kicad-cli sch upgrade --force "$f" >/dev/null 2>&1 || true; done
kicad-cli sch upgrade --force xqsdr_main.kicad_sch >/dev/null 2>&1 || true
kicad-cli sch erc xqsdr_main.kicad_sch -o erc.rpt --severity-all >/dev/null 2>&1 || true
grep -E "^ ?\*\* ERC" erc.rpt | tail -2
grep -oP '\[[a-z_]+\]' erc.rpt | sort | uniq -c | sort -rn
# Symbol pin numbers against footprint pad numbers (ERC does not check this).
python3 ../common/fp_pin_check.py xqsdr_main.kicad_sch
