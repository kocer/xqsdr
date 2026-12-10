# SPDX-License-Identifier: GPL-3.0-only
"""Paths and helpers shared by the llm_review scripts.

The data directory is outside the repository. It holds data sheet PDFs
(copyright: they must not go into the public repository), netlists,
batch request files and results. Default: ~/opt/llm-review-data.
Set LLM_REVIEW_DATA to use a different directory.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
HW = os.path.join(REPO, "hardware")
DATA = os.path.expanduser(os.environ.get("LLM_REVIEW_DATA", "~/opt/llm-review-data"))
KEY_FILE = os.path.expanduser(os.environ.get("LLM_REVIEW_KEY_FILE",
                                             "~/.config/anthropic/xqsdr-api-key"))
KICAD_FP = os.environ.get("KICAD_FOOTPRINT_DIR", "/usr/share/kicad/footprints")

BOARDS = {
    "main": os.path.join(HW, "main", "xqsdr_main.kicad_sch"),
    "pa": os.path.join(HW, "pa", "xqsdr_pa.kicad_sch"),
}

PARTS_JSON = os.path.join(DATA, "parts", "parts.json")
PDF_DIR = os.path.join(DATA, "pdf")
PDF_INDEX = os.path.join(DATA, "pdf", "index.json")
BATCH_DIR = os.path.join(DATA, "batch")
RESULTS_DIR = os.path.join(DATA, "results")

# Batch price = 50 % of the list price. USD per million tokens.
PRICES = {
    "claude-opus-5-5": {"list_in": 4.0, "list_out": 20.0},
    "claude-fable-5-2": {"list_in": 8.0, "list_out": 40.0},
}
BATCH_FACTOR = 0.5


def batch_price(model):
    p = PRICES[model]
    return p["list_in"] * BATCH_FACTOR, p["list_out"] * BATCH_FACTOR


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path) as f:
        return json.load(f)


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=False)
    os.replace(tmp, path)


def read_api_key():
    """Read the API key for this one process. Never print or log it."""
    with open(KEY_FILE) as f:
        key = f.read().strip()
    if not key:
        raise SystemExit("API key file is empty")
    return key


def client():
    """Anthropic client with the key from KEY_FILE (not from the shell)."""
    import anthropic
    return anthropic.Anthropic(api_key=read_api_key(), max_retries=3)
