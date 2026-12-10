#!/usr/bin/env bash
# Build the main board schematic: project skeleton, all sheet generators,
# canonical form (KiCad writes the file once), ERC.
set -e
cd "$(dirname "$0")"
python3 -c "import sys; sys.path.insert(0,'../common'); import mkproject, board; mkproject.main('.', board.PROJECT, board.SHEETS)"
for g in gen_*.py; do [ -e "$g" ] || continue; echo "== $g"; python3 "$g"; done
for f in *.kicad_sch; do kicad-cli sch upgrade --force "$f" >/dev/null 2>&1 || true; done
kicad-cli sch erc xqsdr_main.kicad_sch -o erc.rpt --severity-all >/dev/null 2>&1 || true
grep -E "^\*\*|Found|violation" erc.rpt | tail -3
grep -oP '\[[a-z_]+\]' erc.rpt | sort | uniq -c | sort -rn
