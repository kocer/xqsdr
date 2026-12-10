#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Step 4: count the input tokens of every request (free) and print the cost.

Usage: count_tokens.py [--only-table] [--out-low N] [--out-high N]

Calls only two free endpoints: GET /v1/models (are the models visible to
the key) and POST /v1/messages/count_tokens (one call per request line of
DATA/batch/*.jsonl). Results are stored in DATA/batch/token_counts.json
(key: file:custom_id, with a hash of the request line; a line that did not
change is not counted again). --only-table prints the table from the
stored counts without an API call.

Cost model: Message Batches = 50 % of the list price.
  claude-opus-5-5   list 4 / 20 USD per MTok in/out  -> batch 2 / 10
  claude-fable-5-2  list 8 / 40 USD per MTok in/out  -> batch 4 / 20
Output tokens (thinking included) are not known before the run: the table
gives a range (--out-low .. --out-high per request, default 3000..6000; the
whole-design passes use 20000..40000).
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import BATCH_DIR, PRICES, batch_price, client, load_json, save_json  # noqa: E402

FILES = ["opus_all.jsonl", "fable_critical.jsonl", "fable_whole.jsonl"]
COUNTS = os.path.join(BATCH_DIR, "token_counts.json")
WHOLE_OUT = (20000, 40000)
COUNT_KEYS = ("model", "system", "messages", "thinking", "output_config", "tools",
              "tool_choice")


def lines(fname):
    path = os.path.join(BATCH_DIR, fname)
    if not os.path.exists(path):
        return
    with open(path) as f:
        for ln in f:
            if ln.strip():
                yield ln


def count_all():
    cl = client()
    have = {m.id for m in cl.models.list()}
    for m in PRICES:
        print(f"model {m}: {'visible' if m in have else 'NOT VISIBLE to this key'}")
    counts = load_json(COUNTS, {})
    jobs = []
    for fname in FILES:
        for ln in lines(fname):
            req = json.loads(ln)
            key = f"{fname}:{req['custom_id']}"
            h = hashlib.sha256(ln.encode()).hexdigest()[:16]
            if counts.get(key, {}).get("hash") == h:
                continue
            jobs.append((key, h, req))

    def one(job):
        key, h, req = job
        p = req["params"]
        kw = {k: p[k] for k in COUNT_KEYS if k in p}
        r = cl.messages.count_tokens(**kw)
        return key, {"hash": h, "model": p["model"], "input_tokens": r.input_tokens}

    print(f"{len(jobs)} requests to count ({len(counts)} stored)")
    with cf.ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(one, j) for j in jobs]
        for i, fu in enumerate(cf.as_completed(futs), 1):
            try:
                key, rec = fu.result()
            except Exception as e:  # noqa: BLE001 - report and go on
                print("  count failed:", type(e).__name__, str(e)[:300])
                continue
            counts[key] = rec
            if i % 10 == 0:
                save_json(COUNTS, counts)
                print(f"  {i}/{len(jobs)}", flush=True)
    save_json(COUNTS, counts)
    return counts


def cost(model, tin, tout):
    pi, po = batch_price(model)
    return tin / 1e6 * pi + tout / 1e6 * po


def list_cost(model, tin, tout):
    p = PRICES[model]
    return tin / 1e6 * p["list_in"] + tout / 1e6 * p["list_out"]


def table(counts, out_low, out_high):
    manifest = load_json(os.path.join(BATCH_DIR, "manifest.json"), {"requests": []})
    pages = {(r["model"], r["custom_id"]): r["pdf_pages"] for r in manifest["requests"]}
    rows = {}
    for key, rec in counts.items():
        fname, cid = key.split(":", 1)
        if fname not in FILES:
            continue
        rows.setdefault(fname, []).append((cid, rec["model"], rec["input_tokens"]))
    out = []
    p = out.append
    p("## Per part (input tokens from count_tokens)\n")
    p("| Part group | PDF pages | Opus 5.5 in | Opus cost (batch) | Fable 5.2 in | Fable cost (batch) |")
    p("|---|---:|---:|---:|---:|---:|")
    opus = {c: t for c, m, t in rows.get("opus_all.jsonl", [])}
    fab = {c: t for c, m, t in rows.get("fable_critical.jsonl", [])}
    for cid in sorted(opus, key=lambda c: -opus[c]):
        o = opus[cid]
        oc = f"{cost('claude-opus-5-5', o, out_low):.2f}-{cost('claude-opus-5-5', o, out_high):.2f}"
        f = fab.get(cid)
        fc = (f"{cost('claude-fable-5-2', f, out_low):.2f}-"
              f"{cost('claude-fable-5-2', f, out_high):.2f}") if f else ""
        p(f"| {cid} | {pages.get(('claude-opus-5-5', cid), '')} | {o:,} | {oc} | "
          f"{f'{f:,}' if f else ''} | {fc} |")

    def scen(name, model, tins, olo, ohi, batch=True):
        n, tin = len(tins), sum(tins)
        fn = cost if batch else list_cost
        lo, hi = fn(model, tin, n * olo), fn(model, tin, n * ohi)
        p(f"| {name} | {model} | {n} | {tin:,} | {n * olo:,}-{n * ohi:,} | "
          f"${lo:.2f} | ${hi:.2f} |")
        return lo, hi

    p("\n## Totals\n")
    p("| Scenario | Model | Requests | Input tokens | Output tokens (est.) | Cost low | Cost high |")
    p("|---|---|---:|---:|---:|---:|---:|")
    a = scen("(a) all parts, batch", "claude-opus-5-5", list(opus.values()), out_low, out_high)
    b = scen("(b) critical parts, batch", "claude-fable-5-2", list(fab.values()), out_low, out_high)
    p(f"| (c) = (a) + (b) | both | {len(opus) + len(fab)} | "
      f"{sum(opus.values()) + sum(fab.values()):,} | | ${a[0] + b[0]:.2f} | ${a[1] + b[1]:.2f} |")
    whole = [t for c, m, t in rows.get("fable_whole.jsonl", [])]
    if whole:
        w = scen("(d) whole-design passes, batch", "claude-fable-5-2", whole, *WHOLE_OUT)
        wl = scen("(d') whole-design passes, no batch, no cache", "claude-fable-5-2", whole,
                  *WHOLE_OUT, batch=False)
        p(f"| (c) + (d') | | | | | ${a[0] + b[0] + wl[0]:.2f} | ${a[1] + b[1] + wl[1]:.2f} |")
        p(f"| (c) + (d) | | | | | ${a[0] + b[0] + w[0]:.2f} | ${a[1] + b[1] + w[1]:.2f} |")
    for c, m, t in sorted(rows.get("fable_whole.jsonl", [])):
        p(f"\nWhole-design pass {c}: {t:,} input tokens.")
    p("\nThe passes share only the CORE block (about 25-40k tokens); prompt caching "
      "saves less than $1 on them, so it is not in the table.")
    p(f"\nOutput estimate: {out_low}-{out_high} tokens per part request, "
      f"{WHOLE_OUT[0]}-{WHOLE_OUT[1]} per whole-design pass (thinking included). "
      "Batch prices: Opus 5.5 $2/$10, Fable 5.2 $4/$20 per MTok in/out.")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only-table", action="store_true")
    ap.add_argument("--out-low", type=int, default=3000)
    ap.add_argument("--out-high", type=int, default=6000)
    args = ap.parse_args()
    counts = load_json(COUNTS, {}) if args.only_table else count_all()
    txt = table(counts, args.out_low, args.out_high)
    with open(os.path.join(BATCH_DIR, "cost.md"), "w") as f:
        f.write(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
