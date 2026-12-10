#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Step 3: write the Message Batch request files (JSONL). No API call.

Usage: build_requests.py

One request per review group (DATA/parts/parts.json). Content of the user
turn: the data sheet PDF(s) as base64 document blocks, then the schematic
context of the part (DATA/parts/<id>.txt) and hardware/CONNECTIONS.md
(rails, bank plan, cable). The answer is a JSON report (output_config.format
JSON schema, see FINDINGS_SCHEMA).

Output (in DATA/batch/):
  opus_all.jsonl          claude-opus-5-5, effort high, every group with a PDF
  fable_critical.jsonl    claude-fable-5-2, effort high, CRITICAL groups only
  manifest.json           per request: id, model, PDF pages and bytes, size
Each line: {"custom_id": "<id>", "params": {...Messages API body...}}.
"""
import base64
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import BATCH_DIR, HW, PARTS_JSON, PDF_INDEX, load_json, save_json  # noqa: E402

OPUS = "claude-opus-5-5"
FABLE = "claude-fable-5-2"
MAX_TOKENS = 48000          # upper limit only; billing is for tokens produced
MAX_REQUEST_BYTES = 31 * 1024 * 1024

# Review groups that also get a Claude Fable 5.2 pass.
CRITICAL = [
    "LFE5U-25F-7BG256I", "CYUSB3014-BZXI", "AD9251BCPZ-80", "AD9744ARUZRL7",
    "LMK00105SQX_NOPB", "SiT9365AI-2E2-33E160_000000", "MAX2871ETJ_T",
    "LTC5510IUF_TRPBF", "ADL5375-05ACPZ-R7", "HD3SS3220IRNHR", "PD55015-E",
    "STM32G031F8P6", "REF3325AIDBZR", "LM339DR2G", "OPA2171AIDR",
    "TPS2121RUXR", "TPS63070RNMR", "TPS62933FDRLR", "TPS62A02ADRLR",
    "TQL9092", "PE42420F-Z", "SKY13418-485LF", "MAX-M10S-00B", "THVD1450DR",
    # other regulators
    "TPS7A20xx", "LP5907MFX", "TLV75725PDBVR", "LM317MDT-TR",
]

SEVERITY = ["KILLER", "MAJOR", "MINOR"]
CATEGORIES = ["pin_mismatch", "abs_max", "missing_external_part", "strap_config",
              "footprint", "thermal_pad", "decoupling", "power_sequence",
              "operating_condition", "wrong_part", "other"]
CHECKS = ["pin_mapping", "abs_max", "recommended_operating", "application_circuit",
          "strap_config_pins", "footprint_land_pattern", "thermal_pad", "decoupling",
          "power_sequencing", "unused_pins", "mpn_vs_symbol_vs_footprint"]

FINDINGS_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["part_group", "datasheet", "summary", "findings", "checks"],
    "properties": {
        "part_group": {"type": "string"},
        "datasheet": {
            "type": "object", "additionalProperties": False,
            "required": ["title", "document_number_revision", "covers_mpns", "notes"],
            "properties": {
                "title": {"type": "string"},
                "document_number_revision": {"type": "string"},
                "covers_mpns": {"type": "boolean",
                                "description": "true if the PDF covers every MPN of the group"},
                "notes": {"type": "string"},
            },
        },
        "summary": {"type": "string"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["severity", "category", "title", "refdes", "pins", "nets",
                             "description", "datasheet_page", "datasheet_location",
                             "datasheet_evidence", "recommended_fix", "confidence"],
                "properties": {
                    "severity": {"type": "string", "enum": SEVERITY},
                    "category": {"type": "string", "enum": CATEGORIES},
                    "title": {"type": "string"},
                    "refdes": {"type": "array", "items": {"type": "string"}},
                    "pins": {"type": "array", "items": {"type": "string"}},
                    "nets": {"type": "array", "items": {"type": "string"}},
                    "description": {"type": "string"},
                    "datasheet_page": {
                        "type": "string",
                        "description": "PDF page number (1-based) and the printed page "
                                       "number if different, e.g. 'PDF 12 (printed 11)'"},
                    "datasheet_location": {"type": "string",
                                           "description": "section, table or figure"},
                    "datasheet_evidence": {"type": "string",
                                           "description": "short quote or value from the data sheet"},
                    "recommended_fix": {"type": "string"},
                    "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                },
            },
        },
        "checks": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["check", "status", "note"],
                "properties": {
                    "check": {"type": "string", "enum": CHECKS},
                    "status": {"type": "string",
                               "enum": ["pass", "fail", "not_applicable", "not_checked"]},
                    "note": {"type": "string"},
                },
            },
        },
    },
}

SYSTEM = """You are an expert hardware design reviewer (analog, RF, power, high-speed digital). You review one part of a two-board software-defined radio (a main board with FPGA, USB 3, ADC/DAC, RF front ends and LOs, and an HF power amplifier board) against the attached manufacturer data sheet.

Inputs in the user turn:
1. The data sheet PDF (and sometimes an extra application document).
2. The schematic context made from the KiCad netlist: every instance of the part with its pins (number, symbol pin name, pin type, connected net), the footprint pad list from the .kicad_mod file (pad number, shape, position, size, layers), and the design-intent text of the generator scripts that produce the schematic (docstrings, comments and code; nets, rail voltages, calculations and the data sheet references the designer used).
3. hardware/CONNECTIONS.md: the board specification (power tree and rail voltages, FPGA bank plan, clocks, cable between the boards).

Check, for every instance:
- pin_mapping: each symbol pin number and name against the data sheet pin table for the exact package of the MPN. Swapped, missing or wrong pins; pins that must not be left open; pins tied to a wrong rail.
- abs_max and recommended_operating: the real voltage on each pin (from the net name and the rail voltages, including tolerances, the worst case of the supply range, transients the design text mentions, and RF levels) against the absolute maximum ratings and the recommended operating conditions.
- application_circuit: external parts the data sheet requires (bootstrap, compensation, soft start, feedback divider values and the resulting output, current limit resistors, bias tees, DC blocks, pull-ups, termination, crystal load capacitors) and whether their values match the data sheet equations.
- strap_config_pins: the state of every mode, address, enable, configuration and boot pin, and whether it gives the mode the design text says it wants.
- footprint_land_pattern: pad count, pad numbering, pitch, pad size and position, pin 1 location, and the land pattern against the data sheet recommended footprint or package drawing for this package. Report a mismatch only when the numbers show it.
- thermal_pad: exposed pad connection (net, vias, paste), and the thermal limits at the expected dissipation.
- decoupling: required capacitors per supply pin (value, placement notes, type).
- power_sequencing and unused_pins where the data sheet gives rules.
- mpn_vs_symbol_vs_footprint: the MPN, the symbol and the footprint describe the same device and package. Different MPN variants in one group: check each.

Rules:
- Use only the attached data sheet and the given design data. Do not guess a value from memory. If the data sheet does not give the information, set the check to not_checked and say why.
- Every finding gives the data sheet page: the PDF page number (1-based) and the printed page number if it is different, the section/table/figure and a short quote or value as evidence.
- Severity: KILLER = the board or the part is damaged, or the function does not work at all (wrong pinout, abs-max exceeded, missing required part, footprint that cannot be soldered). MAJOR = works badly or out of specification, reliability risk, a margin of less than about 10 percent to an absolute maximum, or a likely rework. MINOR = deviation from a recommendation with a small effect, or documentation.
- Do not report a thing that the design text already handles correctly. Do not report style. If a statement in the design text contradicts the data sheet, report it.
- When the design text says a value is a deliberate deviation, check that the reason is correct.
- Give pins as numbers with names (for example "7 (IN1)") and nets with their exact net names.
- Write in plain technical English. Keep descriptions short and exact.
- Output only the JSON object of the schema. Give an entry in "checks" for each check type in the list above."""


def read(path):
    with open(path) as f:
        return f.read()


def doc_block(path, title):
    with open(path, "rb") as f:
        data = base64.standard_b64encode(f.read()).decode("ascii")
    return {"type": "document", "title": title[:200],
            "source": {"type": "base64", "media_type": "application/pdf", "data": data}}


def build_params(model, group, pdfrec, context, connections):
    content = []
    m = pdfrec["main"]
    content.append(doc_block(m["file"], f"Data sheet: {', '.join(group['mpns'])}"))
    for ex in pdfrec.get("extra", []):
        content.append(doc_block(ex["file"], f"Extra document ({ex['src']})"))
    text = ("Review this part group against the attached data sheet.\n\n"
            f"Data sheet source: {m['url']} ({m['pages']} pages)\n\n"
            "========== PART CONTEXT ==========\n" + context +
            "\n\n========== hardware/CONNECTIONS.md ==========\n" + connections)
    content.append({"type": "text", "text": text})
    return {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "system": SYSTEM,
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": "high",
                          "format": {"type": "json_schema", "schema": FINDINGS_SCHEMA}},
        "messages": [{"role": "user", "content": content}],
    }


def main():
    parts = load_json(PARTS_JSON)
    pdfs = load_json(PDF_INDEX, {})
    connections = read(os.path.join(HW, "CONNECTIONS.md"))
    os.makedirs(BATCH_DIR, exist_ok=True)
    manifest = {"requests": [], "skipped": []}
    files = {OPUS: open(os.path.join(BATCH_DIR, "opus_all.jsonl"), "w"),
             FABLE: open(os.path.join(BATCH_DIR, "fable_critical.jsonl"), "w")}
    missing_crit = [c for c in CRITICAL if c not in {g["id"] for g in parts}]
    if missing_crit:
        print("WARNING: critical ids not in parts.json:", missing_crit)
    for g in parts:
        rec = pdfs.get(g["id"], {})
        if not rec.get("main"):
            manifest["skipped"].append({"id": g["id"], "why": "no PDF"})
            continue
        if rec["main"].get("split_needed"):
            manifest["skipped"].append({"id": g["id"], "why": "PDF > 32 MB or > 600 pages: split"})
            continue
        context = read(g["context_file"])
        models = [OPUS] + ([FABLE] if g["id"] in CRITICAL else [])
        for model in models:
            params = build_params(model, g, rec, context, connections)
            line = json.dumps({"custom_id": g["id"], "params": params})
            if len(line) > MAX_REQUEST_BYTES:
                manifest["skipped"].append({"id": g["id"], "model": model,
                                            "why": f"request {len(line)} bytes > limit"})
                continue
            files[model].write(line + "\n")
            pages = rec["main"]["pages"] + sum(e["pages"] for e in rec.get("extra", []))
            manifest["requests"].append({
                "custom_id": g["id"], "model": model, "pdf_pages": pages,
                "pdf_bytes": rec["main"]["bytes"] + sum(e["bytes"] for e in rec.get("extra", [])),
                "request_bytes": len(line), "mpns": g["mpns"], "refs": g["refs"],
                "critical": g["id"] in CRITICAL})
    for f in files.values():
        f.close()
    save_json(os.path.join(BATCH_DIR, "manifest.json"), manifest)
    n_o = sum(1 for r in manifest["requests"] if r["model"] == OPUS)
    n_f = sum(1 for r in manifest["requests"] if r["model"] == FABLE)
    mb = {m: sum(r["request_bytes"] for r in manifest["requests"] if r["model"] == m) / 1e6
          for m in (OPUS, FABLE)}
    print(f"opus_all.jsonl: {n_o} requests, {mb[OPUS]:.1f} MB")
    print(f"fable_critical.jsonl: {n_f} requests, {mb[FABLE]:.1f} MB")
    for s in manifest["skipped"]:
        print("  skipped:", s)


if __name__ == "__main__":
    main()
