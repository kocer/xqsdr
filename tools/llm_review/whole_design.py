#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Whole-design review requests (Claude Fable 5.2). No API call.

Usage: whole_design.py [--list]

Takes the design source of the repository (generators, common code, symbol
generators, calculations, simulation, documents, gateware, firmware; no
PDFs, no KiCad files, no large raw filter tables). All of it is about
1.4 M tokens, more than the 1 M context, so each review pass (PASSES) gets
the CORE files plus the files of its focus. One request per pass goes to
DATA/batch/fable_whole.jsonl. The core text is the first block of the user
turn and carries cache_control (1 h), so passes 2..4 can read it from the
cache when they run in that time.

--list prints the included files and sizes and exits.
"""
import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import BATCH_DIR, DATA, REPO, save_json  # noqa: E402

MODEL = "claude-fable-5-2"
MAX_TOKENS = 64000

INCLUDE_EXT = {".py", ".md", ".v", ".sv", ".vh", ".lpf", ".lib", ".cir", ".json",
               ".c", ".h", ".ld", ".s", ".S", ".mk", ".sh", ".txt", ".toml", ".cfg",
               ".dru"}
EXCLUDE_PREFIX = ("tools/llm_review/", "tools/kicad_live/", "tools/cost/")
EXCLUDE_NAMES = {"LICENSE-GPL-3.0", "LICENSE-CERN-OHL-S-v2", "COPYRIGHT", ".gitignore",
                 "sheet_uuids.json", "floorplan.json", "erc.rpt"}
# Raw synthesis tables and candidate lists: the selected values are in the
# *_final / *_real files and in FILTERS.md.
EXCLUDE_FILES = {"calc/hf_filters.json", "calc/wb_filters_candidates.json",
                 "calc/wb_filters_candidates_lc_145.json",
                 "calc/wb_filters_candidates_lc_1270_lc_1580_lc_1690.json",
                 "calc/jlc_cache.json", "hardware/common/passives_board.json",
                 "calc/part_merges.json"}
MAX_FILE_BYTES = 200_000

# Files in every pass (first block, cached).
CORE = ["README.md", "PLAN.md", "DECISIONS.md", "hardware/CONNECTIONS.md",
        "hardware/GENERATORS.md", "hardware/main/board.py", "hardware/pa/board.py",
        "hardware/common/blocks.py"]

# (id, focus, file patterns). The whole corpus is about 1.4 M tokens: more
# than the 1 M context. Each pass gets the core plus the files of its focus.
PASSES = [
    ("power", "Power: input protection, source selection, converters and LDOs "
              "(values, compensation, current limits, thermal), rail loads against "
              "ratings, power sequencing, reverse current, USB-only mode, PA board supply.",
     ["hardware/main/gen_01_power.py", "hardware/main/gen_02_clock.py",
      "hardware/main/gen_09_fpga.py", "hardware/main/gen_10_usb.py",
      "hardware/main/gen_06_wb_rx.py", "hardware/main/gen_07_wb_tx.py",
      "hardware/pa/gen_01_power.py", "hardware/pa/gen_03_final.py",
      "hardware/sim/bench_power.py", "hardware/sim/bench_fpga_power.py",
      "hardware/sim/bench_pa_power.py", "hardware/sim/models/power.lib",
      "hardware/sim/system/scen_a_power.py", "hardware/sim/system/scen_e_ground.py",
      "hardware/sim/system/README.md", "hardware/lib/sym_power2.py",
      "hardware/lib/sym_clkpwr.py", "hardware/main/FLOORPLAN.md", "BRINGUP.md",
      "bringup/*", "COST.md"]),
    ("rf_analog", "RF and analog: HF receive chain, ADC and DAC interfaces, wideband "
                  "receive and transmit chains, mixers, filters, LOs, clock tree and "
                  "phase noise, levels and gain budget, compression, isolation, "
                  "bias tees, protection of RF inputs.",
     ["hardware/main/gen_0[2-8]_*.py", "hardware/main/wb_common.py",
      "hardware/main/conv_common.py", "calc/*.py", "calc/*.md", "calc/wb_filters.json",
      "calc/lo_loop.json", "calc/pcb_impedance.json", "calc/filters_final.json", "calc/em/wb_*", "calc/em/coil*",
      "calc/em/fasthenry*", "hardware/sim/bench_adc_in.py", "hardware/sim/bench_clock.py",
      "hardware/sim/bench_dac.py", "hardware/sim/bench_hf_rx.py", "hardware/sim/bench_lo.py",
      "hardware/sim/bench_wb_rx.py", "hardware/sim/bench_wb_tx.py",
      "hardware/sim/conv_bench.py", "hardware/sim/sim.py", "hardware/sim/models/rf.lib",
      "hardware/sim/models/conv.lib", "hardware/sim/models/clock.lib",
      "hardware/lib/sym_rf.py", "hardware/lib/sym_wb.py", "hardware/lib/sym_conv.py",
      "software/tuning/*"]),
    ("digital", "Digital: FPGA bank plan and pin map against the schematic nets, IO "
                "standards and bank voltages, configuration, JTAG, FX3 and USB 3 / "
                "USB-C (HD3SS3220), GPIF, clocks into the FPGA, gateware top level and "
                "constraints against the schematic, firmware.",
     ["hardware/main/gen_09_fpga.py", "hardware/main/fpga_pinmap.py",
      "hardware/main/ball_map.json", "hardware/lib/ecp5u25_cabga256.json",
      "hardware/main/gen_10_usb.py", "hardware/main/gen_11_pa_if.py",
      "hardware/main/gen_02_clock.py", "hardware/main/gen_04_adc.py",
      "hardware/main/gen_05_dac.py", "hardware/main/nets/*", "gateware/*",
      "firmware/NOTES.md", "firmware/fx3/*", "PROTOCOL.md", "software/include/*",
      "software/tools/*", "hardware/TIMING.md", "hardware/sim/timing/*",
      "hardware/sim/bench_usb.py", "hardware/sim/models/usb.lib",
      "hardware/sim/models/digital.lib", "hardware/sim/system/scen_c_control.py",
      "hardware/lib/sym_digital.py", "hardware/lib/FOOTPRINTS.md"]),
    ("pa_system", "PA board and system: final stage, bias servo and trips, LPF bank and "
                  "relays, T/R and coupler, MCU and firmware, interlock and PTT chain, "
                  "cable and connector pinouts between the boards, failure modes that "
                  "damage hardware, test and bring-up risks.",
     ["hardware/pa/*.py", "hardware/pa/*.md", "hardware/main/gen_11_pa_if.py",
      "firmware/pa/*", "calc/pa_*", "calc/em/pa_*", "hardware/sim/bench_pa_*",
      "hardware/sim/fit_pd55015.py", "hardware/sim/pa_bench.py",
      "hardware/sim/models/pa*.lib", "hardware/sim/system/*", "hardware/lib/sym_pa.py",
      "hardware/TIMING.md"]),
]
# Excluded from every pass (layout scripts, tests, tools).
PASS_EXCLUDE = ["firmware/pa/tests/*", "hardware/main/mkpcb.py", "hardware/pa/pa_parts_query.py",
                "hardware/pa/pa_jlc_codes.json"]

SYSTEM = """You are an expert hardware and system design reviewer (RF, analog, power, FPGA and USB 3, HF power amplifiers). You review the design source of an open-hardware two-board software-defined radio. The schematic is generated by the Python scripts in the corpus; their docstrings hold the design intent, the calculations and the data sheet references. The corpus also has the specifications (CONNECTIONS.md, DECISIONS.md, PLAN.md), calculations, simulation decks, gateware and firmware notes.

Find real errors that make the hardware fail, get damaged or miss its specification: inconsistencies between files (net names, pin maps, rail voltages, values), wrong calculations, data sheet limits that a docstring states and the design then violates, missing protection, sequencing faults, wrong IO standards, interface mismatches between the boards, and gateware or constraint errors against the schematic.

Rules:
- Each finding names the files and the line or the identifier (function, net, refdes) as evidence, and says why it is wrong. Quote the numbers.
- Severity: KILLER = damage or a function does not work at all; MAJOR = out of specification, reliability risk or a likely rework; MINOR = small effect or documentation.
- Do not report style, naming taste or things the corpus already handles correctly. Do not invent data sheet values: when a check needs a data sheet value that is not in the corpus, list it in open_questions.
- Write in plain technical English. Output only the JSON object of the schema."""

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["pass_focus", "summary", "findings", "open_questions"],
    "properties": {
        "pass_focus": {"type": "string"},
        "summary": {"type": "string"},
        "findings": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["severity", "area", "title", "files", "identifiers",
                         "description", "evidence", "recommended_fix", "confidence"],
            "properties": {
                "severity": {"type": "string", "enum": ["KILLER", "MAJOR", "MINOR"]},
                "area": {"type": "string"},
                "title": {"type": "string"},
                "files": {"type": "array", "items": {"type": "string"}},
                "identifiers": {"type": "array", "items": {"type": "string"}},
                "description": {"type": "string"},
                "evidence": {"type": "string"},
                "recommended_fix": {"type": "string"},
                "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
            }}},
        "open_questions": {"type": "array", "items": {"type": "string"}},
    },
}


def repo_files():
    out = subprocess.run(["git", "-C", REPO, "ls-files", "--cached", "--others",
                          "--exclude-standard"], capture_output=True, text=True,
                         check=True).stdout.split("\n")
    files = []
    for f in sorted(set(x for x in out if x)):
        p = os.path.join(REPO, f)
        if not os.path.isfile(p) or f.startswith(EXCLUDE_PREFIX):
            continue
        if os.path.basename(f) in EXCLUDE_NAMES or f in EXCLUDE_FILES:
            continue
        if os.path.splitext(f)[1] not in INCLUDE_EXT:
            continue
        if "__pycache__" in f or os.path.getsize(p) > MAX_FILE_BYTES:
            continue
        files.append(f)
    return files


def corpus(files):
    parts = []
    for f in files:
        with open(os.path.join(REPO, f), errors="replace") as fh:
            parts.append(f"<file path=\"{f}\">\n{fh.read()}\n</file>")
    return "\n".join(parts)


def select(files, patterns):
    from fnmatch import fnmatch
    return [f for f in files
            if any(fnmatch(f, p) for p in patterns)
            and not any(fnmatch(f, x) for x in PASS_EXCLUDE)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    files = repo_files()
    core = [f for f in CORE if f in files]
    if args.list:
        for pid, _, pats in [("core", "", CORE)] + PASSES:
            sel = core if pid == "core" else [f for f in select(files, pats) if f not in core]
            size = sum(os.path.getsize(os.path.join(REPO, f)) for f in sel)
            print(f"== {pid}: {len(sel)} files, {size} bytes")
            for f in sel:
                print(f"  {os.path.getsize(os.path.join(REPO, f)):8d} {f}")
        used = set(core)
        for _, _, pats in PASSES:
            used.update(select(files, pats))
        print("== not in any pass:")
        for f in files:
            if f not in used:
                print(f"  {os.path.getsize(os.path.join(REPO, f)):8d} {f}")
        return
    os.makedirs(BATCH_DIR, exist_ok=True)
    os.makedirs(os.path.join(DATA, "whole"), exist_ok=True)
    core_text = corpus(core)
    path = os.path.join(BATCH_DIR, "fable_whole.jsonl")
    record = {"core": core}
    with open(path, "w") as out:
        for pid, focus, pats in PASSES:
            sel = [f for f in select(files, pats) if f not in core]
            record[pid] = sel
            params = {
                "model": MODEL, "max_tokens": MAX_TOKENS, "system": SYSTEM,
                "thinking": {"type": "adaptive"},
                "output_config": {"effort": "high",
                                  "format": {"type": "json_schema", "schema": SCHEMA}},
                "messages": [{"role": "user", "content": [
                    {"type": "text", "text": "DESIGN CORPUS, PART 1 (common files)\n" + core_text,
                     "cache_control": {"type": "ephemeral", "ttl": "1h"}},
                    {"type": "text", "text": "DESIGN CORPUS, PART 2 (files for this pass)\n"
                     + corpus(sel)},
                    {"type": "text", "text": "Review pass focus: " + focus +
                     "\nReport findings in this focus area. Report a KILLER outside "
                     "the focus area too."},
                ]}],
            }
            out.write(json.dumps({"custom_id": "whole_" + pid, "params": params}) + "\n")
            print(f"pass {pid}: {len(core)} core + {len(sel)} files")
    save_json(os.path.join(DATA, "whole", "files.json"), record)
    print(f"-> {path} ({len(PASSES)} passes)")


if __name__ == "__main__":
    main()
