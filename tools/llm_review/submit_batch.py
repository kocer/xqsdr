#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Step 5: submit the batch request files. THIS SPENDS MONEY.

Usage:
  submit_batch.py FILE [FILE ...] [--only ID ...] [--out-low N --out-high N]
  submit_batch.py FILE [FILE ...] --i-approve-spend

FILE is a name in DATA/batch/: opus_all.jsonl, fable_critical.jsonl,
fable_whole.jsonl. Without --i-approve-spend the script prints the cost
estimate and stops (exit code 2): no API call at all. With the flag it
prints the estimate again, then creates the Message Batches (split so that
each batch stays below 200 MB) and writes the batch ids to
DATA/results/batches.json. collect_results.py downloads the results.

The estimate uses DATA/batch/token_counts.json (count_tokens.py). A request
line that changed after the count stops the script: count again first.
"""
import argparse
import datetime
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import BATCH_DIR, RESULTS_DIR, batch_price, load_json, save_json  # noqa: E402

COUNTS = os.path.join(BATCH_DIR, "token_counts.json")
BATCHES = os.path.join(RESULTS_DIR, "batches.json")
MAX_BATCH_BYTES = 200 * 1024 * 1024
MAX_BATCH_REQUESTS = 100_000
WHOLE_OUT = (20000, 40000)


def load_requests(files, only):
    counts = load_json(COUNTS, {})
    reqs, problems = [], []
    for fname in files:
        path = os.path.join(BATCH_DIR, fname)
        if not os.path.exists(path):
            raise SystemExit(f"missing {path}: run build_requests.py / whole_design.py")
        with open(path) as f:
            for ln in f:
                if not ln.strip():
                    continue
                req = json.loads(ln)
                if only and req["custom_id"] not in only:
                    continue
                key = f"{fname}:{req['custom_id']}"
                h = hashlib.sha256(ln.encode()).hexdigest()[:16]
                c = counts.get(key)
                if not c or c["hash"] != h:
                    problems.append(key)
                reqs.append({"file": fname, "key": key, "line": ln, "req": req,
                             "tokens": c["input_tokens"] if c else None})
    return reqs, problems


def estimate(reqs, out_low, out_high):
    tot = {}
    for r in reqs:
        model = r["req"]["params"]["model"]
        lo, hi = (WHOLE_OUT if r["file"] == "fable_whole.jsonl" else (out_low, out_high))
        t = tot.setdefault((r["file"], model), [0, 0, 0, 0])
        t[0] += 1
        t[1] += r["tokens"] or 0
        t[2] += lo
        t[3] += hi
    print("Cost estimate (Message Batches = 50 % of list price):")
    print(f"  {'file':24s} {'model':18s} {'req':>4s} {'input tok':>11s} {'output tok (est.)':>19s}"
          f" {'USD low':>8s} {'USD high':>8s}")
    glo = ghi = 0.0
    for (fname, model), (n, tin, olo, ohi) in sorted(tot.items()):
        pi, po = batch_price(model)
        lo = tin / 1e6 * pi + olo / 1e6 * po
        hi = tin / 1e6 * pi + ohi / 1e6 * po
        glo, ghi = glo + lo, ghi + hi
        print(f"  {fname:24s} {model:18s} {n:4d} {tin:11,d} {olo:>9,d}-{ohi:<9,d}"
              f" {lo:8.2f} {hi:8.2f}")
    print(f"  TOTAL{'':58s}{glo:9.2f} {ghi:8.2f}")
    return glo, ghi


def chunks(reqs):
    cur, size = [], 0
    for r in reqs:
        n = len(r["line"])
        if cur and (size + n > MAX_BATCH_BYTES or len(cur) >= MAX_BATCH_REQUESTS):
            yield cur
            cur, size = [], 0
        cur.append(r)
        size += n
    if cur:
        yield cur


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--out-low", type=int, default=3000)
    ap.add_argument("--out-high", type=int, default=6000)
    ap.add_argument("--i-approve-spend", action="store_true",
                    help="really create the batches (billed)")
    args = ap.parse_args()
    reqs, problems = load_requests(args.files, set(args.only or []))
    if not reqs:
        raise SystemExit("no requests selected")
    ids = [r["key"] for r in reqs]
    dup = {k for k in ids if ids.count(k) > 1}
    if dup:
        raise SystemExit(f"duplicate custom_id: {sorted(dup)}")
    estimate(reqs, args.out_low, args.out_high)
    if problems:
        print(f"\nSTOP: {len(problems)} request(s) not counted or changed since the count "
              f"(first: {problems[:5]}). Run count_tokens.py first.")
        sys.exit(3)
    if not args.i_approve_spend:
        print("\nNOT SUBMITTED. This would spend the money above. To submit, run again with "
              "--i-approve-spend.")
        sys.exit(2)

    from common import client
    cl = client()
    record = load_json(BATCHES, [])
    by_file = {}
    for r in reqs:
        by_file.setdefault(r["file"], []).append(r)
    # One batch per file (custom_id is unique inside a file, and the same
    # part id is in opus_all and fable_critical), split at 200 MB.
    for part in (c for f in by_file.values() for c in chunks(f)):
        batch = cl.messages.batches.create(
            requests=[{"custom_id": r["req"]["custom_id"], "params": r["req"]["params"]}
                      for r in part])
        rec = {"batch_id": batch.id, "created": datetime.datetime.now().isoformat(),
               "files": sorted({r["file"] for r in part}),
               "requests": [{"custom_id": r["req"]["custom_id"], "file": r["file"],
                             "model": r["req"]["params"]["model"]} for r in part],
               "status": batch.processing_status}
        record.append(rec)
        save_json(BATCHES, record)
        print(f"created {batch.id}: {len(part)} requests ({batch.processing_status})")
    print(f"batch ids -> {BATCHES}. Collect with collect_results.py.")


if __name__ == "__main__":
    main()
