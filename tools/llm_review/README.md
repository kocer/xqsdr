# LLM data sheet review (Claude Message Batches)

These scripts check each important part of the main board and the PA board
against its manufacturer data sheet with the Claude API, and run whole-design
review passes. They prepare the requests and estimate the cost without
spending money. Only `submit_batch.py --i-approve-spend` makes a billed call.

## Rules

- Data sheet PDFs, netlists, requests and results are in a data directory
  outside the repository: `~/opt/llm-review-data` (set `LLM_REVIEW_DATA` to
  change it). Do not put PDFs into this repository (copyright).
- The API key is read from `~/.config/anthropic/xqsdr-api-key` (set
  `LLM_REVIEW_KEY_FILE` to change it) by the script that needs it, into that
  process only. Do not export it in a shell profile, print it or commit it.
- Free calls: `GET /v1/models`, `POST /v1/messages/count_tokens`, and the
  batch status and result downloads. Billed: `submit_batch.py
  --i-approve-spend` only.
- Python environment: `~/opt/llm-review-venv` (packages `anthropic`, `pypdf`,
  `cryptography`). Run the scripts with `~/opt/llm-review-venv/bin/python -I`.

## Steps

```
PY="$HOME/opt/llm-review-venv/bin/python -I"
$PY tools/llm_review/extract_parts.py       # 1. netlists -> parts.json + context per part
$PY tools/llm_review/fetch_datasheets.py    # 2. one PDF per part group (index.json)
$PY tools/llm_review/build_requests.py      # 3. opus_all.jsonl, fable_critical.jsonl
$PY tools/llm_review/whole_design.py        # 3b. fable_whole.jsonl (4 passes)
$PY tools/llm_review/count_tokens.py        # 4. free token count -> cost.md
$PY tools/llm_review/submit_batch.py opus_all.jsonl fable_critical.jsonl fable_whole.jsonl
                                             # 5. prints the cost, submits nothing
$PY tools/llm_review/submit_batch.py opus_all.jsonl --i-approve-spend   # billed
$PY tools/llm_review/collect_results.py     # 6. results -> findings.md
```

Run the steps again after a schematic change: step 1 exports new netlists,
step 2 downloads only the missing PDFs (`--force` or `--only ID` to load
again), steps 3-4 build and count again (unchanged lines are not counted
again). `submit_batch.py` stops if a request changed after the count.

### 1. Parts (`extract_parts.py`)

Exports the netlists with `kicad-cli sch export netlist --format kicadxml`.
Selects the fitted parts (no DNP, not excluded from the BOM or the board):
ICs, RF parts, oscillators, crystals, connectors, transistors, relays,
protection diodes, transformers, GDT, air-core inductor families (Coilcraft
1812SMS, 2929SQ, 4310LC) and the power inductors of the switching
regulators. It skips plain R, C, FB, other inductors, LEDs, fuses and test
points. One review group per MPN; MPNs with one shared data sheet are one
group (`FAMILIES`, for example TPS7A2018/2033/2050).

For each group, `DATA/parts/<id>.txt` has every instance (refdes, board,
sheet, symbol, footprint, pin number -> symbol pin name, pin type, net), the
pad list of each footprint from the `.kicad_mod` file (KiCad library or
`hardware/lib/xqsdr.pretty`), and the design-intent text: the whole
generator file of the sheet (one or two sheets) or its docstring and the code
near the part (more sheets), plus matching lines of the helper modules.

### 2. Data sheets (`fetch_datasheets.py`)

Sources in order: `PREFER_URLS` (the LCSC copy is older than the revision the
design cites), the JLC copy of the LCSC data sheet (JLC parts API
`dataManualFileAccessIdUrl`; `lcsc.com/datasheet` URLs give an HTML viewer to
scripts), the TI English PDF, the manufacturer link, `MANUAL_URLS`. curl uses
`--connect-timeout 5 --max-time 60` and a browser User-Agent. A file is kept
only if it starts with `%PDF-` and pypdf reads it. Encrypted PDFs (owner
password only) get a decrypted copy `*_plain.pdf`, which the request uses.
`index.json` records the URL, pages, bytes, sha256, the first-page text (for
the revision check) and `split_needed` (> 32 MB or > 600 pages).

Sites that block scripts (Molex, Amphenol, Würth, Coilcraft product pages,
Infineon, analog.com, Mouser): download the PDF in a browser and put it into
`DATA/pdf_manual/<group id>/main.pdf` (extra documents: `extra_<name>.pdf`),
then run `fetch_datasheets.py --only <group id>`. A local file wins over
every download.

### 3. Requests (`build_requests.py`, `whole_design.py`)

One request per part group: system prompt (hardware reviewer, the checks and
the severity rules), user turn = the data sheet PDF as a base64 document
block (plus extra documents), the part context text and
`hardware/CONNECTIONS.md`. Structured output (`output_config.format`, JSON
schema `FINDINGS_SCHEMA`): each finding has severity KILLER / MAJOR / MINOR,
category, refdes, pins, nets, description, data sheet page, location and
quote, fix and confidence; plus one status per check type. Adaptive
thinking, effort `high`, `max_tokens` 48000 (an upper limit; output is billed
as produced).

- `opus_all.jsonl`: `claude-opus-5-5`, every group with a PDF.
- `fable_critical.jsonl`: `claude-fable-5-2`, the groups in `CRITICAL`.
- `fable_whole.jsonl`: `claude-fable-5-2`, four whole-design passes (power,
  RF/analog, digital, PA/system). The whole design source is about 1.4 M
  tokens (more than the 1 M context), so each pass gets the common files
  (`CORE`, cached for 1 h) plus the files of its focus.

`custom_id` = the group id (`[A-Za-z0-9_-]`, max. 64 characters). It is
unique in each file; `submit_batch.py` makes one batch per file.

### 4. Cost (`count_tokens.py`)

Counts the input tokens of every request line with `count_tokens` (free) and
writes `DATA/batch/token_counts.json` and `DATA/batch/cost.md`. Output
tokens are an estimate (3000-6000 per part request, 20000-40000 per
whole-design pass, thinking included); change it with `--out-low` and
`--out-high`. `--only-table` prints the table again without API calls.

### 5. Submit (`submit_batch.py`)

Without `--i-approve-spend`: prints the estimate and exits with code 2. With
it: prints the estimate, creates the batches (one per file, split at 200 MB)
and appends the batch ids to `DATA/results/batches.json`. `--only ID ...`
submits a subset (for example a re-run of failed requests). Batches finish in
less than 24 h (most in about 1 h); results stay available for 29 days.

### 6. Results (`collect_results.py`)

Gets the status of each batch; downloads the results of ended batches once
to `DATA/results/raw/<batch id>.jsonl` (`--no-fetch` parses only). Writes:

- `DATA/results/findings.md`: first the requests without a usable result
  (errored, expired, refusal, `max_tokens`, bad JSON: submit them again with
  `--only`), then one table of all findings sorted by severity and
  confidence, then the summary of each request;
- `DATA/results/findings.json`: the same as data;
- `DATA/results/usage.md`: real tokens and cost per file and model.

## Mapping the results back to the design

- Part findings: the `Group` column is the review group id (see
  `DATA/parts/parts.json`: MPNs, all refdes, footprints, generator files).
  `Refdes`, `Pins / nets` and `Files` point to the instance and to the
  generator (`hardware/<board>/gen_NN_*.py`) that places the part. Change the
  generator, then build the schematic again; do not edit the `.kicad_sch`.
  Footprint findings point to the footprint name: KiCad library footprints
  are replaced in the generator (`fp=`), project footprints are in
  `hardware/lib/xqsdr.pretty`.
- The data sheet page is the PDF page of the file in `DATA/pdf/<id>/`
  (source URL in `DATA/pdf/index.json`), with the printed page when it is
  different.
- When Opus 5.5 and Fable 5.2 both reviewed a part, both findings are in the
  table (column `Model`). A finding of one model only is not wrong because the
  other model did not report it: check it against the data sheet.
- Whole-design findings (`Group` = `whole_<pass>`) name the files and
  identifiers themselves.
- The model can be wrong. Check each KILLER and MAJOR finding against the
  data sheet page before changing the design.

## Not covered

- Hand-wound and DNP parts (T50-2 toroids of the PA LPF, SWD and NTC
  connectors), plain passives, LEDs and fuses.
- Part groups without a PDF (see `DATA/batch/manifest.json` "skipped"):
  put the PDF into `DATA/pdf_manual/<id>/main.pdf` and run steps 2-4 again.
