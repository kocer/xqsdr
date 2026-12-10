#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Step 2: download one data sheet PDF per review group.

Usage: fetch_datasheets.py [--only ID ...] [--force]

Order of sources for each group:
  1. the LCSC data sheet as stored by JLC (JLC parts API field
     dataManualFileAccessIdUrl, a signed URL; the lcsc.com/datasheet URL
     gives an HTML viewer to scripts and is tried second),
  2. the manufacturer link of the JLC API (dataManualOfficialLink; for TI
     the English ti.com/lit/ds/symlink PDF first),
  3. MANUAL_URLS (parts without an LCSC code, or a fallback).
PREFER_URLS go before 1 (LCSC copy too old). A file put by hand into
DATA/pdf_manual/<id>/main.pdf wins over all downloads (use it for sites that
block scripts: Molex, Amphenol, Wurth, Coilcraft, Infineon, analog.com).
Each download goes to its own file DATA/pdf/<id>/<n>.pdf. A file is kept
only if it starts with "%PDF" and pypdf can read its page count. The PDFs
are untrusted data: this script never opens them with anything but pypdf.

Output: DATA/pdf/index.json (source URL, pages, size, sha256, first-page
text for the revision check, the "split" flag for files > 32 MB or > 600
pages).
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import PARTS_JSON, PDF_DIR, PDF_INDEX, load_json, save_json  # noqa: E402

UA = ("Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0")
JLC_URL = ("https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/"
           "selectSmtComponentList")
MAX_BYTES = 32 * 1024 * 1024
MAX_PAGES = 600

# group id -> list of URLs tried after the LCSC and manufacturer links.
MANUAL_URLS = {
    "132289": ["https://www.amphenolrf.com/media/downloads/1825/132289.pdf"],
    "61300611121": ["https://www.we-online.com/components/products/datasheet/61300611121.pdf"],
    "61300311121": ["https://www.we-online.com/components/products/datasheet/61300311121.pdf"],
    "G6S-2F": ["https://omronfs.omron.com/en_US/ecb/products/pdf/en-g6s.pdf"],
    "CYUSB3014-BZXI": ["https://www.infineon.com/dgdl/Infineon-EZ-USB_FX3_SuperSpeed_USB_Controller-DataSheet-v29_00-EN.pdf?fileId=8ac78c8c7d0d8da4017d0ecfb6a64a17"],
}

# group id -> URLs tried BEFORE the LCSC copy (the LCSC copy is an old
# revision and the design text cites a newer one).
PREFER_URLS = {
    "TPS62A02ADRLR": ["https://www.ti.com/lit/ds/symlink/tps62a02a.pdf"],  # LCSC: SLUSEG9B
    # LCSC: FPGA-DS-02012-2.2 (2020); the design cites v3.4.
    "LFE5U-25F-7BG256I": ["https://www.latticesemi.com/view_document?document_id=50461"],
    # LCSC: DS12992 Rev 3; the design cites Rev 4.
    "STM32G031F8P6": ["https://www.st.com/resource/en/datasheet/stm32g031f8.pdf"],
}

# Files put here by hand win over every download:
# DATA/pdf_manual/<group id>/main.pdf (and extra_<name>.pdf).
MANUAL_DIR = os.path.join(os.path.dirname(PDF_DIR), "pdf_manual")

# Optional second documents (application notes, checklists) for a group.
EXTRA_URLS = {
    "LFE5U-25F-7BG256I": [
        ("sysio_guide_TN-02032", "https://www.latticesemi.com/view_document?document_id=50464"),
    ],
}


def jlc_row(code):
    body = json.dumps({"keyword": code, "currentPage": 1, "pageSize": 5}).encode()
    req = urllib.request.Request(JLC_URL, data=body, headers={
        "Content-Type": "application/json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.load(r)
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}
    rows = d.get("data", {}).get("componentPageInfo", {}).get("list", []) or []
    for row in rows:
        if row.get("componentCode") == code:
            return row
    return rows[0] if rows else {}


def curl(url, out):
    cmd = ["curl", "-sSL", "--connect-timeout", "5", "--max-time", "60",
           "--max-filesize", str(200 * 1024 * 1024), "-A", UA,
           "-H", "Accept: application/pdf,*/*", "-o", out, "-w", "%{http_code}", url]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.stdout.strip(), r.stderr.strip()[:200]


def pdf_info(path):
    from pypdf import PdfReader
    with open(path, "rb") as f:
        head = f.read(5)
    if head != b"%PDF-":
        return None, "not a PDF (magic %r)" % head
    try:
        rd = PdfReader(path, strict=False)
        encrypted = rd.is_encrypted
        plain = None
        if encrypted:
            # Owner-password PDFs (print/copy restrictions, empty user
            # password). The API may reject encrypted files: keep a plain copy.
            if not rd.decrypt(""):
                return None, "encrypted with a user password"
            from pypdf import PdfWriter
            w = PdfWriter(clone_from=rd)
            plain = path[:-4] + "_plain.pdf"
            with open(plain, "wb") as f:
                w.write(f)
            rd = PdfReader(plain, strict=False)
        n = len(rd.pages)
        try:
            first = (rd.pages[0].extract_text() or "")[:1500]
        except Exception:  # noqa: BLE001
            first = ""
        try:
            last = (rd.pages[-1].extract_text() or "")[-800:]
        except Exception:  # noqa: BLE001
            last = ""
        info = {"pages": n, "first_text": first, "last_text": last, "encrypted": encrypted}
        if plain:
            info["plain_file"] = plain
        return info, ""
    except Exception as e:  # noqa: BLE001
        return None, "pypdf: %s" % e


def try_url(url, out):
    code, err = curl(url, out)
    if not os.path.exists(out) or os.path.getsize(out) == 0:
        return None, f"http {code} {err}"
    info, why = pdf_info(out)
    if not info:
        os.remove(out)
        return None, f"http {code} {why}"
    if info.get("plain_file"):
        out = info["plain_file"]   # the request uses the decrypted copy
    size = os.path.getsize(out)
    info.update({"url": url, "file": out, "bytes": size,
                 "sha256": hashlib.sha256(open(out, "rb").read()).hexdigest(),
                 "split_needed": size > MAX_BYTES or info["pages"] > MAX_PAGES})
    return info, ""


def fetch_group(g, force=False):
    gid = g["id"]
    d = os.path.join(PDF_DIR, gid)
    os.makedirs(d, exist_ok=True)
    rec = {"id": gid, "tries": [], "lcsc_meta": {}}
    man = os.path.join(MANUAL_DIR, gid)
    if os.path.isdir(man):
        for fn in sorted(os.listdir(man)):
            if not fn.endswith(".pdf"):
                continue
            src = os.path.join(man, fn)
            info, why = pdf_info(src)
            rec["tries"].append({"src": "local", "url": src, "ok": bool(info), "why": why})
            if not info:
                continue
            f = info.get("plain_file", src)
            info.update({"url": "local:" + src, "file": f, "bytes": os.path.getsize(f),
                         "sha256": hashlib.sha256(open(f, "rb").read()).hexdigest(),
                         "split_needed": os.path.getsize(f) > MAX_BYTES
                         or info["pages"] > MAX_PAGES, "src": "local"})
            if fn == "main.pdf":
                rec["main"] = info
            else:
                rec.setdefault("extra", []).append(info)
        if rec.get("main"):
            return rec
    urls = [("prefer", u) for u in PREFER_URLS.get(gid, [])]
    for code in g["lcsc"][:1]:
        row = jlc_row(code)
        rec["lcsc_meta"] = {k: row.get(k) for k in (
            "componentCode", "componentModelEn", "componentBrandEn",
            "dataManualUrl", "dataManualOfficialLink", "error")}
        rec["lcsc_meta"]["jlc_file"] = (row.get("dataManualFileAccessIdUrl") or "").split("?")[0]
        # JLC copy of the LCSC data sheet: signed OSS URL (valid 30 min).
        if row.get("dataManualFileAccessIdUrl"):
            urls.append(("jlc", row["dataManualFileAccessIdUrl"]))
        # lcsc.com/datasheet gives an HTML viewer to scripts; kept as a try.
        if row.get("dataManualUrl"):
            urls.append(("lcsc", row["dataManualUrl"]))
        if row.get("dataManualOfficialLink"):
            off = row["dataManualOfficialLink"]
            # TI: the /cn/ link gives the Chinese page; use the English PDF.
            m = re.match(r"https?://www\.ti\.com(?:\.cn)?/(?:cn/)?lit/gpn/([\w-]+)", off)
            if m:
                urls.append(("ti", f"https://www.ti.com/lit/ds/symlink/{m.group(1)}.pdf"))
            urls.append(("official", off))
    urls += [("manual", u) for u in MANUAL_URLS.get(gid, [])]
    for i, (src, url) in enumerate(urls):
        out = os.path.join(d, f"main_{i}_{src}.pdf")
        info, why = try_url(url, out)
        if info:
            info["url"] = url.split("?")[0] if src == "jlc" else url
        rec["tries"].append({"src": src, "url": url.split("?")[0] if src == "jlc" else url,
                             "ok": bool(info), "why": why})
        if info:
            info["src"] = src
            rec["main"] = info
            break
    rec["extra"] = rec.get("extra", [])
    for name, url in EXTRA_URLS.get(gid, []):
        out = os.path.join(d, f"extra_{name}.pdf")
        info, why = try_url(url, out)
        rec["tries"].append({"src": "extra:" + name, "url": url, "ok": bool(info), "why": why})
        if info:
            info["src"] = "extra:" + name
            rec["extra"].append(info)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    parts = load_json(PARTS_JSON)
    index = load_json(PDF_INDEX, {})
    todo = [g for g in parts
            if (not args.only or g["id"] in args.only)
            and (args.force or args.only or not index.get(g["id"], {}).get("main"))]
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(fetch_group, g, args.force): g["id"] for g in todo}
        for fu in cf.as_completed(futs):
            rec = fu.result()
            index[rec["id"]] = rec
            m = rec.get("main")
            print(f"{rec['id']:30s} "
                  + (f"OK {m['src']:8s} {m['pages']:4d} p {m['bytes'] / 1e6:6.2f} MB"
                     if m else "MISSING  " + "; ".join(t["why"] for t in rec["tries"])),
                  flush=True)
            save_json(PDF_INDEX, index)
    miss = [g["id"] for g in parts if not index.get(g["id"], {}).get("main")]
    print(f"\n{len(parts) - len(miss)} / {len(parts)} groups have a PDF. Missing: {miss}")


if __name__ == "__main__":
    main()
