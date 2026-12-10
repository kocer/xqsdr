#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Step 6: download batch results and write the findings table. No billed call.

Usage: collect_results.py [--no-fetch]

For each batch in DATA/results/batches.json: get its status (free GET); when
it has ended, download the results once into DATA/results/raw/<batch>.jsonl.
--no-fetch only parses the files that are already there.

Then parses every succeeded result (the first text block is the JSON report
of the schema), and writes:
  DATA/results/findings.json   every finding with part, model, refs, files
  DATA/results/findings.md     table sorted by severity, then confidence
  DATA/results/usage.md        real tokens and cost per batch file
Errored, expired, refused or cut (max_tokens) results are listed at the top
of findings.md: submit those again with submit_batch.py --only ID.

Mapping back to the repository: each part finding carries the refdes list
and the generator files of its review group (DATA/parts/parts.json); fix the
generator, not the .kicad_sch. Whole-design findings carry the files the
model names.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import PARTS_JSON, RESULTS_DIR, batch_price, load_json, save_json  # noqa: E402

BATCHES = os.path.join(RESULTS_DIR, "batches.json")
RAW = os.path.join(RESULTS_DIR, "raw")
SEV = {"KILLER": 0, "MAJOR": 1, "MINOR": 2}
CONF = {"high": 0, "medium": 1, "low": 2}


def fetch(batches):
    from common import client
    cl = client()
    os.makedirs(RAW, exist_ok=True)
    for b in batches:
        path = os.path.join(RAW, b["batch_id"] + ".jsonl")
        if os.path.exists(path):
            continue
        info = cl.messages.batches.retrieve(b["batch_id"])
        b["status"] = info.processing_status
        b["counts"] = info.request_counts.to_dict()
        print(f"{b['batch_id']}: {info.processing_status} {b['counts']}")
        if info.processing_status != "ended":
            continue
        with open(path + ".tmp", "w") as f:
            for res in cl.messages.batches.results(b["batch_id"]):
                f.write(json.dumps(res.to_dict()) + "\n")
        os.replace(path + ".tmp", path)
    save_json(BATCHES, batches)


def cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true")
    args = ap.parse_args()
    batches = load_json(BATCHES, [])
    if not batches:
        raise SystemExit(f"no {BATCHES}: nothing was submitted")
    if not args.no_fetch:
        fetch(batches)
    parts = {g["id"]: g for g in load_json(PARTS_JSON, [])}
    file_of = {}
    for b in batches:
        for r in b["requests"]:
            file_of[(b["batch_id"], r["custom_id"])] = r["file"]
    findings, problems, usage, summaries = [], [], {}, []
    for b in batches:
        path = os.path.join(RAW, b["batch_id"] + ".jsonl")
        if not os.path.exists(path):
            problems.append((b["batch_id"], "-", "not ended / not downloaded"))
            continue
        for ln in open(path):
            res = json.loads(ln)
            cid = res["custom_id"]
            fname = file_of.get((b["batch_id"], cid), "?")
            r = res["result"]
            if r["type"] != "succeeded":
                err = r.get("error", {})
                problems.append((cid, fname, f"{r['type']} {json.dumps(err)[:200]}"))
                continue
            msg = r["message"]
            model = msg["model"]
            u = msg.get("usage", {})
            us = usage.setdefault((fname, model), [0, 0, 0, 0, 0])
            us[0] += 1
            us[1] += u.get("input_tokens", 0) or 0
            us[2] += u.get("output_tokens", 0) or 0
            us[3] += u.get("cache_read_input_tokens", 0) or 0
            us[4] += u.get("cache_creation_input_tokens", 0) or 0
            if msg.get("stop_reason") in ("refusal", "max_tokens"):
                problems.append((cid, fname, f"stop_reason {msg['stop_reason']}"))
            text = next((c["text"] for c in msg["content"] if c["type"] == "text"), "")
            try:
                rep = json.loads(text)
            except json.JSONDecodeError as e:
                problems.append((cid, fname, f"bad JSON: {e}"))
                continue
            g = parts.get(cid, {})
            summaries.append((cid, model, rep.get("summary", ""),
                              rep.get("datasheet", {}).get("document_number_revision", "")))
            for f in rep.get("findings", []):
                f = dict(f)
                f.update({"group": cid, "model": model, "batch_file": fname,
                          "all_refs": g.get("refs", []),
                          "generators": g.get("generators", f.get("files", []))})
                findings.append(f)
    findings.sort(key=lambda f: (SEV.get(f.get("severity"), 9), CONF.get(f.get("confidence"), 9),
                                 f["group"], f["model"]))
    save_json(os.path.join(RESULTS_DIR, "findings.json"), findings)

    out = ["# LLM data sheet review: findings", ""]
    if problems:
        out += ["## Requests without a usable result", "",
                "| custom_id | file | problem |", "|---|---|---|"]
        out += [f"| {cell(a)} | {cell(b)} | {cell(c)} |" for a, b, c in problems]
        out.append("")
    n = {s: sum(1 for f in findings if f.get("severity") == s) for s in SEV}
    out += [f"KILLER {n['KILLER']}, MAJOR {n['MAJOR']}, MINOR {n['MINOR']}.", "",
            "| # | Sev | Conf | Group | Model | Refdes | Pins / nets | Finding | Data sheet | "
            "Fix | Files |",
            "|---:|---|---|---|---|---|---|---|---|---|---|"]
    for i, f in enumerate(findings, 1):
        pins = ", ".join(f.get("pins", []) + f.get("nets", []) + f.get("identifiers", []))
        ds = f.get("datasheet_page", "")
        if f.get("datasheet_location"):
            ds += f" {f['datasheet_location']}"
        if f.get("evidence") and not ds:
            ds = f["evidence"]
        desc = f"**{f.get('title', '')}** {f.get('description', '')}"
        if f.get("datasheet_evidence"):
            desc += f" (DS: \"{f['datasheet_evidence']}\")"
        files = ", ".join(f.get("files") or f.get("generators", []))
        out.append(f"| {i} | {f.get('severity')} | {f.get('confidence')} | {cell(f['group'])} | "
                   f"{f['model'].replace('claude-', '')} | {cell(', '.join(f.get('refdes', [])))} | "
                   f"{cell(pins)} | {cell(desc)} | {cell(ds)} | "
                   f"{cell(f.get('recommended_fix', ''))} | {cell(files)} |")
    out += ["", "## Summaries per request", "", "| Group | Model | Data sheet | Summary |",
            "|---|---|---|---|"]
    out += [f"| {cell(a)} | {b.replace('claude-', '')} | {cell(d)} | {cell(c)} |"
            for a, b, c, d in sorted(summaries)]
    with open(os.path.join(RESULTS_DIR, "findings.md"), "w") as fh:
        fh.write("\n".join(out) + "\n")

    u = ["| File | Model | Results | Input | Output | Cache read | Cache write | USD (batch) |",
         "|---|---|---:|---:|---:|---:|---:|---:|"]
    total = 0.0
    for (fname, model), (k, tin, tout, cr, cw) in sorted(usage.items()):
        pi, po = batch_price(model)
        # Cache read 0.1 x, cache write (1 h TTL) 2 x the input price.
        usd = tin / 1e6 * pi + tout / 1e6 * po + cr / 1e6 * pi * 0.1 + cw / 1e6 * pi * 2.0
        total += usd
        u.append(f"| {fname} | {model} | {k} | {tin:,} | {tout:,} | {cr:,} | {cw:,} | {usd:.2f} |")
    u.append(f"| total | | | | | | | {total:.2f} |")
    with open(os.path.join(RESULTS_DIR, "usage.md"), "w") as fh:
        fh.write("\n".join(u) + "\n")
    print(f"{len(findings)} findings (KILLER {n['KILLER']}, MAJOR {n['MAJOR']}, "
          f"MINOR {n['MINOR']}), {len(problems)} problems, spent about ${total:.2f}")
    print(f"-> {os.path.join(RESULTS_DIR, 'findings.md')}")


if __name__ == "__main__":
    main()
