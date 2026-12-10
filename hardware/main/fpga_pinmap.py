#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""FPGA ball assignment for the main board (LFE5U-25F-7BG256I, caBGA256).

Inputs:
  main/nets/*.json              FPGA nets of each sheet (GENERATORS.md,
                                "Nets to the FPGA").
  lib/ecp5u25_cabga256.json     ball functions. Derived from the Lattice
                                pinout file "ECP5U-25 Pinout"
                                (FPGA-SC-02033 v2.0, CABGA256 column) with
                                --import-csv. The file is not in the repo
                                (Lattice copyright); the derived table has
                                only the ball facts.
  main/ball_map.json            previous result. Balls of nets that are
                                still valid stay where they are (sticky),
                                so a new nets file does not move old nets.
                                --fresh ignores it.

Outputs:
  main/ball_map.json            {group: {net: ball}} (schlib.ball_map
                                format) and "_balls" {ball: details}.
  gateware/constraints/xqsdr_main.lpf
  gateware/top/xqsdr_top.v      top level with every port of the .lpf
                                (place-and-route check of the pin map).

Bank plan: CONNECTIONS.md section 3. VCCIO: banks 6 and 7 = 1.8 V,
banks 0, 1, 2, 3 and 8 = 3.3 V. Bank 8 is the configuration bank: all its
balls are reserved.

Assignment rules:
  - A group goes into one bank as a whole. The bank comes from the plan
    rules below (CONNECTIONS.md section 3). If the planned bank is full,
    the group goes into another bank with the same VCCIO and the tool
    prints the reason.
  - Single-ended clock inputs go on PCLKT balls only (Lattice
    FPGA-TN-02038 v2.1 item 6.4, FPGA-DS-02012 v3.4 signal table: "For
    single-ended I/O, use only PCLKT pins as primary CLK pads"). GR_PCLK
    balls are not clock balls here: the data sheet v3.4 removed the
    GR_PCLK row from the signal descriptions.
  - A clock with kind "gpll" (PLL reference) goes on the GPLL true input
    ball of a PLL (LLC_GPLL0T_IN = P6 in bank 6, LRC_GPLL0T_IN = P11 in
    bank 3). This is the dedicated PLL input path.
  - Differential pairs: true ball + its complement ball. Outputs need an
    A/B pair on the left or right side (FPGA-TN-02038 section 12).
  - Ordinary nets take balls in PIO order along the die edge, so a group
    sits on neighbouring balls. Clock-capable and VREF balls are used last.
  - A net with "ball": "X" in its nets file is fixed to ball X (the group
    of the net then uses the bank of X). Used where the pair rule below
    needs a specific ball.
  - Pair rule (FPGA-DS-02012 v3.4 section 3.6, Table 3.5 note 5): on the
    left and right banks (2, 3, 6, 7) the A/B and C/D balls of a pair are
    a low-impedance path between each other while VCCIO is present and
    VCC is below its POR trip point (+-33 mA, "device damage may occur").
    The power sequence (sheet 01) keeps VCC up before VCCIO, but at
    power-down VCC goes first. A safety output (SAFETY_NETS: it turns on
    a supply, the antenna bias-tee or the expansion PTT output when it
    goes high) must
    not share a pair with a net that another part can hold high before
    configuration (pull-up, or an output of another part). FAIL if it
    does; every other "FPGA output + externally driven net" pair is
    listed as a NOTE.

Optional nets file fields (LPF attributes, GENERATORS.md):
  "pull": "up" | "down" | "none"   PULLMODE (default: rules in pull_mode)
  "drive": 4 | 8 | 12 | 16         DRIVE in mA (outputs)
  "slew": "SLOW" | "FAST"          SLEWRATE (outputs)
  "ball": "A7"                     fixed ball
  "pwrup_high": true               the net can be high before
                                   configuration (pair rule; also
                                   inferred from "pull": "up", a pull-up
                                   in the note, or an input from another
                                   part)

Checks (exit status 1 on any FAIL):
  net in no bank, bank voltage conflict, clock net on a non-clock ball,
  ball used twice, configuration ball used as IO, SKY13418 or AD9251 net
  on a bank above 1.8 V, differential pair on a wrong pair, net defined
  twice with different data, ball not in the symbol or with a different
  PIO name, fixed ball not used or wrong, safety output on an A/B or C/D
  pair with a net that can be high before configuration (pair rule).

Usage:
  fpga_pinmap.py                 assign (sticky), write outputs, check
  fpga_pinmap.py --fresh         assign from zero
  fpga_pinmap.py --check         check main/ball_map.json only
  fpga_pinmap.py --plan-check D  add placeholder nets for every plan item
                                 that no nets file covers yet; write the
                                 outputs into directory D (capacity check
                                 of the complete bank plan)
  fpga_pinmap.py --import-csv F  make lib/ecp5u25_cabga256.json from the
                                 Lattice CSV file F
  fpga_pinmap.py --check-sch     compare the schematic (KiCad netlist of
                                 U901) with ball_map.json and the .lpf
"""
import csv
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(HERE)
REPO = os.path.dirname(HW)
DB_PATH = os.path.join(HW, "lib", "ecp5u25_cabga256.json")
NETS_DIR = os.path.join(HERE, "nets")
MAP_PATH = os.path.join(HERE, "ball_map.json")
LPF_PATH = os.path.join(REPO, "gateware", "constraints", "xqsdr_main.lpf")
TOP_PATH = os.path.join(REPO, "gateware", "top", "xqsdr_top.v")
SYMBOL = "xqsdr:ECP5-BGA256"

# VCCIO of each bank (CONNECTIONS.md section 3).
BANK_V = {0: 3.3, 1: 3.3, 2: 3.3, 3: 3.3, 6: 1.8, 7: 1.8, 8: 3.3}
IO_BANKS = (0, 1, 2, 3, 6, 7)
CONFIG_BANK = 8
# Symbol unit of each bank (xqsdr:ECP5-BGA256: unit 1 = supplies).
BANK_UNIT = {0: 2, 1: 3, 2: 4, 3: 5, 6: 6, 7: 7, 8: 8}
IO_TYPE = {3.3: "LVCMOS33", 1.8: "LVCMOS18"}

# Plan rules: (regular expression, bank). The expression is tested on the
# group name first, then on the net name (case is ignored). First match wins.
PLAN = [
    (r"^(adc|ad9251)|^ADC_", 6),
    (r"sky13418|^wb_?(rx|tx)?_?sw|_SW_V[0-9]|^SB_", 6),
    (r"^sample_clock$|^CLK_FPGA$", 6),
    (r"^(gpif|fx3)|^GPIF_|^FX3_", 7),
    (r"^(led|spare|dbg|debug|uart_dbg|temp|fpga_ui)|^LED|^SPARE_|^DBG_|^TEMP_", 0),
    (r"cc_level|usb_cc|^USB_CC|^CC[12]_", 0),
    (r"pwr_src|tps2121|^PWR_ST", 0),
    (r"^(dac|ad9744)|^DAC_", 2),
    (r"^(lo|max2871)|^LO[12]?_", 2),
    (r"^(hfrx|hf_rx|wbrx|wb_rx|wbtx|wb_tx|biast|bias_tee|adcb|pa_if|pa|gps|ref_clock)"
     r"|^(HFRX|WBRX|WBTX|BIAST|ADCB|PA|GPS)_|^CLK_TCXO", 3),
    (r"^(pg|power|pwr|en|hd3ss|usbc)|^(PG|EN|PWR|USBC|HD3SS)_", 1),
]

# Clock kind overrides, with the reason.
CLOCK_KIND = {
    # 160 MHz sample clock: the PLL makes the DAC data phase (CONNECTIONS.md
    # section 4). The dedicated PLL input (LLC_GPLL0T_IN, ball P6, bank 6)
    # gives the shortest and fixed path into the PLL.
    "CLK_FPGA": "gpll",
}

# Nets that must stay on a bank with VCCIO <= limit: (expression on
# "net group note", limit, reason).
VMAX_RULES = [
    (r"SKY13418", 1.8, "SKY13418 control absolute maximum +3.0 V (DECISIONS 3.1)"),
    (r"AD9251|^ADC_", 1.8, "AD9251 DRVDD 1.8 V, no 3.3 V CMOS (DECISIONS 4.1)"),
]

# Pair rule (module docstring): outputs that switch on a supply, the
# antenna bias-tee or the PA path when they go high.
SAFETY_NETS = r"^(WBRX_BT_EN|EN_5V0_\w+|EXP_PWR_EN|EXP_VSYS_EN|EXP_PTT_OUT)$"
# Banks without hot-socket support (left and right): FPGA-DS-02012 2.14.1.
PAIR_BANKS = (2, 3, 6, 7)


# Placeholder nets for --plan-check: CONNECTIONS.md section 3, one entry per
# plan item. A placeholder is skipped when a nets file has the same group.
def _plan_placeholders():
    p = []

    def add(group, names, d, v, clock=False, note="placeholder"):
        for n in names:
            p.append({"net": n, "dir": d, "bank_v": v, "clock": clock,
                      "group": group, "note": note, "_placeholder": True})
    add("adc_data", [f"ADC_D{i}" for i in range(14)] + ["ADC_OR"], "in", 1.8,
        note="AD9251 interleaved CMOS, DDR on DCO (placeholder)")
    add("adc_data", ["ADC_DCO"], "in", 1.8, clock=True, note="AD9251 DCO 80 MHz (placeholder)")
    add("adc_spi", ["ADC_SCLK", "ADC_CSB"], "out", 1.8)
    add("adc_spi", ["ADC_SDIO"], "inout", 1.8)
    add("wb_sw", [f"WBRX_SW_V{i}" for i in (1, 2, 3)] + [f"WBTX_SW_V{i}" for i in (1, 2, 3)],
        "out", 1.8, note="SKY13418 control (placeholder)")
    add("gpif", [f"GPIF_DQ{i}" for i in range(16)], "inout", 1.8)
    add("gpif", ["GPIF_PCLK"], "out", 1.8, clock=True, note="GPIF II PCLK 100 MHz (placeholder)")
    add("gpif", ["GPIF_SLCS_N", "GPIF_SLWR_N", "GPIF_SLRD_N", "GPIF_SLOE_N",
                 "GPIF_PKTEND_N", "GPIF_A0", "GPIF_A1"], "out", 1.8)
    add("gpif", ["GPIF_FLAGA", "GPIF_FLAGB", "FX3_FPGA_RESET_N", "FX3_FPGA_MODE"], "in", 1.8)
    add("usb_cc", ["USB_CC1_LVL", "USB_CC2_LVL"], "in", 3.3)
    add("pwr_src", ["PWR_ST_DC"], "in", 3.3)
    add("dac", [f"DAC_D{i}" for i in range(14)] + ["DAC_SLEEP"], "out", 3.3)
    add("lo", ["LO_CLK", "LO_DATA", "LO1_LE", "LO1_CE", "LO1_RFOUT_EN",
               "LO2_LE", "LO2_CE", "LO2_RFOUT_EN"], "out", 3.3)
    add("lo", ["LO1_MUX", "LO1_LD", "LO2_MUX", "LO2_LD"], "in", 3.3)
    add("hfrx", ["HFRX_ATT_CLK", "HFRX_ATT_DATA", "HFRX_ATT_LE", "HFRX_PRE_BYP"]
        + [f"HFRX_BPF_K{i}" for i in range(1, 8)], "out", 3.3)
    add("wbrx", ["WBRX_LNA1_BYP", "WBRX_LNA2_BYP", "WBRX_LNA_EN", "WBRX_IF_EN",
                 "WBRX_MIX_EN", "WBTX_DRV_EN", "ADCB_RELAY"], "out", 3.3)
    add("biast", ["BIAST_EN"], "out", 3.3)
    add("biast", ["BIAST_FAULT_N"], "in", 3.3)
    add("power", [f"PG_{n}" for n in ("V5P6", "3V3_D", "1V1", "2V5", "1V8_D", "3V3_A",
                                       "1V8_A", "5V0_RX")], "in", 3.3)
    add("power", [f"EN_{n}" for n in ("5V0_RX", "5V0_TX", "5V0_IF", "3V3_A", "1V8_A",
                                       "BIAS")], "out", 3.3)
    add("usbc", ["USBC_INT_N"], "in", 3.3)
    add("usbc", ["USBC_SCL", "USBC_SDA"], "inout", 3.3)
    return p


# --------------------------------------------------------------------------
# Ball database

def import_csv(path):
    """Make lib/ecp5u25_cabga256.json from the Lattice pinout CSV."""
    rows = [r for r in csv.reader(open(path, encoding="utf-8", errors="replace"))
            if r and r[0] and not r[0].startswith("#")]
    head = rows[0]
    col = {name: i for i, name in enumerate(head)}
    need = ["Pin/Ball Function", "Bank", "Dual Function", "Differential",
            "High Speed", "DQS", "CABGA256"]
    for n in need:
        if n not in col:
            raise SystemExit(f"CSV has no column {n!r}")
    balls = {}
    for r in rows[1:]:
        b = r[col["CABGA256"]].strip()
        if b in ("", "-"):
            continue
        f = r[col["Pin/Ball Function"]].strip()
        rec = {"function": f}
        bank = r[col["Bank"]].strip()
        if bank not in ("", "-"):
            rec["bank"] = int(bank)
        for key, cname in (("dual", "Dual Function"), ("diff", "Differential"),
                           ("dqs", "DQS")):
            v = r[col[cname]].strip()
            if v not in ("", "-"):
                rec[key] = v
        rec["hs"] = r[col["High Speed"]].strip().upper() == "TRUE"
        if b in balls:
            raise SystemExit(f"ball {b} twice in the CSV")
        balls[b] = rec
    if len(balls) != 256:
        raise SystemExit(f"CSV gives {len(balls)} balls, expected 256")
    out = {"_source": "Lattice 'ECP5U-25 Pinout' FPGA-SC-02033 v2.0 (2021-09-17), "
                      "CABGA256 column. Derived by fpga_pinmap.py --import-csv.",
           "balls": dict(sorted(balls.items(), key=lambda kv: _ball_key(kv[0])))}
    with open(DB_PATH, "w") as fh:
        json.dump(out, fh, indent=1)
        fh.write("\n")
    print(f"wrote {DB_PATH}: {len(balls)} balls")


def _ball_key(b):
    m = re.match(r"([A-Z]+)(\d+)$", b)
    return (m.group(1), int(m.group(2)))


def _pio_key(pio):
    m = re.match(r"P([LRTB])(\d+)([A-D])$", pio)
    return (int(m.group(2)), m.group(3)) if m else (9999, pio)


def is_pio(function):
    return re.match(r"P[LRTB]\d+[A-D]$", function) is not None


def load_db():
    db = json.load(open(DB_PATH))["balls"]
    io = {}
    for ball, r in db.items():
        if is_pio(r["function"]) and "bank" in r:
            io[ball] = r
    return db, io


def clock_class(rec):
    """'pclkt', 'pclkc', 'gpllt', 'gpllc', 'grpclk' or None."""
    d = rec.get("dual", "")
    if re.match(r"PCLKT\d_\d", d):
        return "pclkt"
    if re.match(r"PCLKC\d_\d", d):
        return "pclkc"
    if re.search(r"GPLL\dT_IN", d):
        return "gpllt"
    if re.search(r"GPLL\dC_IN", d):
        return "gpllc"
    if d.startswith("GR_PCLK"):
        return "grpclk"
    return None


def partner(rec):
    m = re.match(r"(True|Comp)_OF_(P[LRTB]\d+[A-D])", rec.get("diff", ""))
    return (m.group(1), m.group(2)) if m else (None, None)


# --------------------------------------------------------------------------
# Nets

def load_nets(extra=None):
    """Read nets/*.json. Return (nets, errors). nets: {name: record}."""
    nets, errs = {}, []
    files = sorted(glob.glob(os.path.join(NETS_DIR, "*.json")))
    for f in files:
        try:
            data = json.load(open(f))
        except Exception as e:
            errs.append(f"{os.path.basename(f)}: not valid JSON ({e})")
            continue
        for rec in data.get("nets", []):
            rec = dict(rec)
            rec["_file"] = os.path.basename(f)
            n = rec.get("net")
            if not n:
                errs.append(f"{rec['_file']}: entry without a net name")
                continue
            if n in nets:
                a = {k: v for k, v in nets[n].items() if not k.startswith("_")}
                b = {k: v for k, v in rec.items() if not k.startswith("_")}
                if a != b:
                    errs.append(f"{n}: defined in {nets[n]['_file']} and {rec['_file']} "
                                f"with different data")
                continue
            nets[n] = rec
    if extra:
        groups = {r.get("group") for r in nets.values()}
        for rec in extra:
            if rec["group"] in groups or rec["net"] in nets:
                continue
            rec = dict(rec)
            rec["_file"] = "(plan placeholder)"
            nets[rec["net"]] = rec
    for n, r in nets.items():
        r.setdefault("dir", "in")
        r.setdefault("clock", False)
        r.setdefault("group", n.lower())
        if r["dir"] not in ("in", "out", "inout", "od"):
            errs.append(f"{n}: dir {r['dir']!r} is not in, out, inout or od")
        if r.get("bank_v") not in (1.8, 3.3):
            errs.append(f"{n}: bank_v {r.get('bank_v')!r} is not 1.8 or 3.3 "
                        f"(no bank has this VCCIO)")
    return nets, errs


def clock_kind(n, r):
    if n in CLOCK_KIND:
        return CLOCK_KIND[n]
    c = r.get("clock")
    if c in ("pll", "gpll"):
        return "gpll"
    return "pclk" if c else None


def planned_bank(group, nets_of_group):
    for rx, bank in PLAN:
        if re.search(rx, group, re.I):
            return bank
    for n in nets_of_group:
        for rx, bank in PLAN:
            if re.search(rx, n, re.I):
                return bank
    return None


def diff_partner_name(n, r):
    if r.get("diff_pair"):
        return r["diff_pair"]
    return None


# --------------------------------------------------------------------------
# Assignment

class Fail(Exception):
    pass


def assign(nets, io, previous=None, log=print):
    """Return {net: ball}. previous: {net: ball} to keep where valid."""
    previous = previous or {}
    used = {}                     # ball -> net
    result = {}
    groups = {}
    for n, r in nets.items():
        groups.setdefault(r["group"], []).append(n)

    bank_balls = {b: sorted([k for k, v in io.items() if v["bank"] == b],
                            key=lambda k: _pio_key(io[k]["function"]))
                  for b in IO_BANKS}

    def free(bank):
        return [b for b in bank_balls[bank] if b not in used]

    def ordinary_order(bank):
        # Clock-capable and VREF balls last.
        def k(b):
            rec = io[b]
            special = clock_class(rec) in ("pclkt", "pclkc", "gpllt", "gpllc") \
                or rec.get("dual", "").startswith("VREF")
            return (1 if special else 0, _pio_key(rec["function"]))
        return sorted(free(bank), key=k)

    # Fixed balls ("ball" in the nets file) first.
    for n, r in nets.items():
        b = r.get("ball")
        if not b:
            continue
        if b not in io:
            raise Fail(f"{n}: fixed ball {b} is not a user IO ball")
        if b in used:
            raise Fail(f"{n}: fixed ball {b} is also fixed for {used[b]}")
        if BANK_V[io[b]["bank"]] != r["bank_v"]:
            raise Fail(f"{n}: fixed ball {b} is in bank {io[b]['bank']} "
                       f"(VCCIO {BANK_V[io[b]['bank']]} V), the net needs {r['bank_v']} V")
        used[b] = n
        result[n] = b

    # Group bank selection.
    gbank, notes = {}, []
    for g, members in groups.items():
        volts = {nets[n]["bank_v"] for n in members}
        if len(volts) != 1:
            raise Fail(f"group {g}: nets with different bank_v {sorted(volts)}; "
                       f"a group must be in one bank")
        v = volts.pop()
        fixed = {io[result[n]]["bank"] for n in members if n in result}
        if len(fixed) > 1:
            raise Fail(f"group {g}: fixed balls in banks {sorted(fixed)}; "
                       f"a group must be in one bank")
        prev_banks = {io[previous[n]]["bank"] for n in members
                      if previous.get(n) in io and n not in result}
        pb = planned_bank(g, members)
        if pb is not None and BANK_V[pb] != v:
            notes.append(f"group {g}: plan bank {pb} has VCCIO {BANK_V[pb]} V, the nets "
                         f"need {v} V; plan bank ignored")
            pb = None
        if len(prev_banks) == 1 and BANK_V[next(iter(prev_banks))] == v:
            pb = next(iter(prev_banks))
        if fixed:
            pb = next(iter(fixed))
        gbank[g] = (pb, v)

    def need_clock_balls(members):
        return sum(1 for n in members if clock_kind(n, nets[n]))

    # Order: groups with clocks first, then large groups, then by name.
    order = sorted(groups, key=lambda g: (-need_clock_balls(groups[g]),
                                          -len(groups[g]), g))

    # Keep previous balls (sticky) when still valid.
    for g in order:
        pb, v = gbank[g]
        for n in groups[g]:
            if n in result:
                continue
            b = previous.get(n)
            if b in io and b not in used and BANK_V[io[b]["bank"]] == v \
                    and (pb is None or io[b]["bank"] == pb) \
                    and _clock_ok(n, nets[n], io[b]):
                used[b] = n
                result[n] = b

    for g in order:
        members = groups[g]
        pb, v = gbank[g]
        todo = [n for n in members if n not in result]
        if not todo:
            continue
        cands = [pb] if pb is not None else []
        if pb is not None and any(result.get(n) for n in members):
            cands = [io[result[n]]["bank"] for n in members if n in result][:1]
        others = sorted([b for b in IO_BANKS if BANK_V[b] == v and b not in cands],
                        key=lambda b: -len(free(b)))
        placed = False
        for bank in cands + (others if not any(n in result for n in members) else []):
            trial = _try_place(todo, nets, io, bank, free(bank), ordinary_order(bank))
            if trial is not None:
                if pb is not None and bank != pb:
                    notes.append(f"group {g}: plan bank {pb} is full; placed in bank "
                                 f"{bank} (same VCCIO {v} V)")
                for n, b in trial.items():
                    used[b] = n
                    result[n] = b
                placed = True
                break
        if not placed:
            raise Fail(f"group {g} ({len(members)} nets, {v} V): no bank with VCCIO {v} V "
                       f"has room for it with its clock balls")
    for t in notes:
        log("NOTE  " + t)
    return result


def _clock_ok(n, r, rec):
    k = clock_kind(n, r)
    if not k:
        return True
    cc = clock_class(rec)
    if r.get("diff_pair_of"):
        return cc == "pclkc"
    if k == "gpll":
        return cc == "gpllt"
    return cc == "pclkt"


def _try_place(todo, nets, io, bank, free_balls, ordinary):
    """Place nets of one group in one bank. Return {net: ball} or None."""
    taken = set()
    out = {}
    pio_ball = {io[b]["function"]: b for b in free_balls}
    # Clocks first.
    for n in todo:
        k = clock_kind(n, nets[n])
        if not k:
            continue
        want = "gpllt" if k == "gpll" else "pclkt"
        c = [b for b in free_balls if b not in taken and clock_class(io[b]) == want]
        c.sort(key=lambda b: _pio_key(io[b]["function"]))
        if not c:
            return None
        out[n] = c[0]
        taken.add(c[0])
        pn = diff_partner_name(n, nets[n])
        if pn:
            _, comp = partner(io[c[0]])
            cb = pio_ball.get(comp)
            if cb is None or cb in taken:
                return None
            out[pn] = cb
            taken.add(cb)
    # Differential data pairs.
    for n in todo:
        if n in out:
            continue
        pn = diff_partner_name(n, nets[n])
        if not pn:
            continue
        outp = nets[n]["dir"] in ("out", "inout")
        found = None
        for b in ordinary:
            if b in taken:
                continue
            kind, comp = partner(io[b])
            if kind != "True":
                continue
            if outp and not io[b]["hs"]:
                continue
            cb = pio_ball.get(comp)
            if cb and cb not in taken:
                found = (b, cb)
                break
        if not found:
            return None
        out[n], out[pn] = found
        taken.update(found)
    # Ordinary nets.
    rest = [b for b in ordinary if b not in taken]
    i = 0
    for n in todo:
        if n in out:
            continue
        if i >= len(rest):
            return None
        out[n] = rest[i]
        i += 1
    return out


# --------------------------------------------------------------------------
# Check

def check(nets, mapping, db, io, symbol_units=None):
    """Return a list of FAIL texts and a list of NOTE texts."""
    fails, notes = [], []
    seen = {}
    for n, b in mapping.items():
        if b in seen:
            fails.append(f"ball {b} used twice: {seen[b]} and {n}")
        seen[b] = n
    for n, r in nets.items():
        b = mapping.get(n)
        if b is None:
            fails.append(f"{n}: in no bank (no ball)")
            continue
        rec = db.get(b)
        if rec is None:
            fails.append(f"{n}: ball {b} does not exist")
            continue
        if b not in io:
            fails.append(f"{n}: ball {b} is {rec['function']}, not a user IO")
            continue
        bank = rec["bank"]
        if bank == CONFIG_BANK:
            fails.append(f"{n}: ball {b} ({rec['function']} {rec.get('dual', '')}) is a "
                         f"configuration ball (bank 8 is reserved)")
            continue
        if BANK_V[bank] != r["bank_v"]:
            fails.append(f"{n}: needs {r['bank_v']} V, ball {b} is in bank {bank} "
                         f"(VCCIO {BANK_V[bank]} V)")
        text = f"{n} {r.get('group', '')} {r.get('note', '')}"
        for rx, vmax, why in VMAX_RULES:
            if re.search(rx, text, re.I) and BANK_V[bank] > vmax:
                fails.append(f"{n}: bank {bank} VCCIO {BANK_V[bank]} V > {vmax} V ({why})")
        k = clock_kind(n, r)
        if k and r["dir"] in ("in", "inout") and not _clock_ok(n, r, rec):
            fails.append(f"{n}: clock net ({k}) on ball {b} "
                         f"({rec['function']} {rec.get('dual', '-')}), not a "
                         f"{'GPLL true input' if k == 'gpll' else 'PCLKT'} ball")
        elif k and r["dir"] in ("out", "od") and clock_class(rec) not in ("pclkt", "gpllt"):
            notes.append(f"{n}: clock output on a non-clock ball {b} (allowed)")
        pn = diff_partner_name(n, r)
        if pn:
            pb = mapping.get(pn)
            kind, comp = partner(rec)
            if kind != "True" or pb is None or db.get(pb, {}).get("function") != comp:
                fails.append(f"{n}/{pn}: not on a true/complement pair ({b}, {pb})")
            elif r["dir"] in ("out", "inout") and not rec["hs"]:
                fails.append(f"{n}: differential output on {b}, which is not an A/B "
                             f"pair of the left or right side")
        if symbol_units is not None:
            unit = BANK_UNIT[bank]
            up = symbol_units.get(unit, {})
            if b not in up:
                fails.append(f"{n}: ball {b} is not in symbol unit {unit} (bank {bank})")
            elif not up[b].startswith(rec["function"]):
                fails.append(f"{n}: ball {b} symbol name {up[b]!r} != pinout "
                             f"{rec['function']!r}")
    for n in mapping:
        if n not in nets:
            fails.append(f"{n}: has a ball but is in no nets file")
    for n, r in nets.items():
        if r.get("ball") and mapping.get(n) != r["ball"]:
            fails.append(f"{n}: fixed ball {r['ball']}, mapped to {mapping.get(n)}")
    pf, pn = pair_check(nets, mapping, db, io)
    fails += pf
    notes += pn
    used_by_bank = {}
    for n, b in mapping.items():
        if b in io:
            used_by_bank.setdefault(io[b]["bank"], []).append(n)
    for bank in IO_BANKS:
        total = sum(1 for v in io.values() if v["bank"] == bank)
        notes.append(f"bank {bank} ({BANK_V[bank]} V): {len(used_by_bank.get(bank, []))}"
                     f" of {total} IO used")
    return fails, notes


def symbol_units():
    """{unit: {ball: name}} from the KiCad symbol (None if unavailable)."""
    try:
        sys.path.insert(0, os.path.join(HW, "common"))
        sys.path.insert(0, HERE)
        import board
        board.setup()
        import schlib
        return {u: schlib.unit_pins(SYMBOL, u) for u in range(1, 9)}
    except Exception as e:  # pragma: no cover
        print(f"NOTE  symbol not read ({e}); symbol cross-check skipped")
        return None


def symbol_db_check(db, units):
    """Each ball of the symbol must agree with the pinout database."""
    fails = []
    if units is None:
        return fails
    for unit, pins in units.items():
        for ball, name in pins.items():
            rec = db.get(ball)
            if rec is None:
                fails.append(f"symbol ball {ball} not in the pinout")
                continue
            f = rec["function"]
            if is_pio(f):
                if not (name == f or name.endswith("/" + f)):
                    fails.append(f"symbol {ball} {name!r} != pinout {f!r}")
                exp = BANK_UNIT.get(rec.get("bank"))
                if exp != unit:
                    fails.append(f"symbol {ball} in unit {unit}, pinout bank "
                                 f"{rec.get('bank')} (unit {exp})")
    n = sum(len(p) for p in units.values())
    if n != 256:
        fails.append(f"symbol has {n} pins, pinout has 256 balls")
    return fails


# --------------------------------------------------------------------------
# Outputs

def pwrup_high(n, r):
    """True if another part can hold the net high before configuration."""
    if r.get("pwrup_high") is not None:
        return bool(r["pwrup_high"])
    if str(r.get("pull", "")).lower() == "up":
        return True
    note = r.get("note", "").lower()
    if re.search(r"pull-up|pulled up|kohm to 3v3|kohm to 1v8", note) and \
            not re.search(r"pull-down", note):
        return True
    # an input or a bidirectional line is driven by another part
    return r["dir"] in ("in", "inout")


def pair_check(nets, mapping, db, io):
    """Pair rule (module docstring). Returns (fails, notes)."""
    fails, notes = [], []
    fn2ball = {rec["function"]: b for b, rec in db.items()}
    ball2net = {b: n for n, b in mapping.items()}
    seen = set()
    for n, b in sorted(mapping.items()):
        rec = io.get(b)
        if rec is None or rec["bank"] not in PAIR_BANKS:
            continue
        m = re.match(r"P[LR](\d+)([A-D])$", rec["function"])
        if not m:
            continue
        mate = {"A": "B", "B": "A", "C": "D", "D": "C"}[m.group(2)]
        pb = fn2ball.get(rec["function"][:-1] + mate)
        pnet = ball2net.get(pb)
        if pnet is None or (pb, b) in seen:
            continue
        seen.add((b, pb))
        for a, c in ((n, pnet), (pnet, n)):
            if re.match(SAFETY_NETS, a) and pwrup_high(c, nets[c]):
                fails.append(f"pair rule: safety output {a} ({mapping[a]}) shares an A/B "
                             f"or C/D pair with {c} ({mapping[c]}), which can be high "
                             f"before configuration (FPGA-DS-02012 3.6)")
        for a, c in ((n, pnet), (pnet, n)):
            if nets[a]["dir"] == "out" and pwrup_high(c, nets[c]) \
                    and not re.match(SAFETY_NETS, a):
                notes.append(f"pair {mapping[a]}/{mapping[c]}: output {a} with {c} "
                             f"(can be high before configuration)")
    return fails, notes


def pull_mode(n, r):
    if r.get("pull"):
        return r["pull"].upper()
    if r["dir"] == "od":
        return "UP"
    if r["dir"] == "out":
        return "NONE"
    if clock_kind(n, r):
        return "NONE"            # clock inputs are always driven
    if r["dir"] == "in" and re.search(r"UART", r.get("note", ""), re.I):
        return "UP"              # UART idle level is high
    if re.search(r"_N$", n):
        return "UP"
    return "DOWN"


def freq_mhz(n, r):
    if r.get("freq_mhz"):
        return float(r["freq_mhz"])
    m = re.search(r"(\d+(?:\.\d+)?)\s*MHz", r.get("note", ""))
    return float(m.group(1)) if m else None


def write_outputs(nets, mapping, io, map_path, lpf_path, top_path, notes):
    groups = {}
    for n, b in sorted(mapping.items()):
        groups.setdefault(nets[n]["group"], {})[n] = b
    balls = {}
    for n, b in sorted(mapping.items(), key=lambda kv: _ball_key(kv[1])):
        r = nets[n]
        balls[b] = {"net": n, "bank": io[b]["bank"], "pio": io[b]["function"],
                    "dual": io[b].get("dual", ""), "dir": r["dir"],
                    "io_type": r.get("io_type") or IO_TYPE[r["bank_v"]],
                    "group": r["group"], "source": r["_file"]}
    out = {"_info": "Generated by hardware/main/fpga_pinmap.py. Do not edit: change "
                    "the nets files or the plan rules and run the tool again.",
           "_balls": balls}
    out.update(dict(sorted(groups.items())))
    os.makedirs(os.path.dirname(map_path), exist_ok=True)
    with open(map_path, "w") as fh:
        json.dump(out, fh, indent=1)
        fh.write("\n")

    lines = ["# Generated by hardware/main/fpga_pinmap.py. Do not edit.",
             "# Device LFE5U-25F-7BG256I (caBGA256). Bank VCCIO: " +
             ", ".join(f"{b}={BANK_V[b]} V" for b in sorted(BANK_V)) + ".",
             "# Bank 8 (configuration) is reserved.",
             "BLOCK RESETPATHS;", "BLOCK ASYNCPATHS;", ""]
    for n, b in sorted(mapping.items(), key=lambda kv: (io[kv[1]]["bank"],
                                                        _pio_key(io[kv[1]]["function"]))):
        r = nets[n]
        iot = r.get("io_type") or IO_TYPE[r["bank_v"]]
        attrs = f"IO_TYPE={iot} PULLMODE={pull_mode(n, r)}"
        if r.get("drive"):
            attrs += f" DRIVE={int(r['drive'])}"
        if r.get("slew"):
            attrs += f" SLEWRATE={str(r['slew']).upper()}"
        if r["dir"] == "od":
            attrs += " OPENDRAIN=ON"
        lines.append(f'LOCATE COMP "{n}" SITE "{b}";   # bank {io[b]["bank"]} '
                     f'{io[b]["function"]} {io[b].get("dual", "")} {r["group"]}'.rstrip())
        lines.append(f'IOBUF PORT "{n}" {attrs};')
    lines.append("")
    for n in sorted(mapping):
        r = nets[n]
        f = freq_mhz(n, r) if clock_kind(n, r) and r["dir"] in ("in", "inout") else None
        if f:
            lines.append(f'FREQUENCY PORT "{n}" {f:.6f} MHZ;')
    os.makedirs(os.path.dirname(lpf_path), exist_ok=True)
    with open(lpf_path, "w") as fh:
        fh.write("\n".join(lines) + "\n")

    write_top(nets, mapping, top_path)


def write_top(nets, mapping, path):
    """Top level for the place-and-route check. Each input goes into a
    register, each output comes from a register, so no port is removed.
    Clock inputs drive their own counter (global clock), a gpll clock
    drives an EHXPLLL. It is a pin map check, not the real gateware."""
    names = sorted(mapping)
    clocks = [n for n in names if clock_kind(n, nets[n]) and nets[n]["dir"] == "in"]
    gpll = [n for n in clocks if clock_kind(n, nets[n]) == "gpll"]
    main_clk = gpll[0] if gpll else (clocks[0] if clocks else None)
    ins = [n for n in names if nets[n]["dir"] == "in" and n not in clocks]
    outs = [n for n in names if nets[n]["dir"] == "out"]
    bidi = [n for n in names if nets[n]["dir"] in ("inout", "od")]
    v = ["// Generated by hardware/main/fpga_pinmap.py. Do not edit.",
         "// Pin map check top level: every port of xqsdr_main.lpf.",
         "`default_nettype none", "module xqsdr_top ("]
    ports = [f"    input  wire {n}" for n in clocks + ins] + \
            [f"    output wire {n}" for n in outs] + \
            [f"    inout  wire {n}" for n in bidi]
    v.append(",\n".join(ports))
    v.append(");")
    if main_clk is None:
        v += ["endmodule"]
        open(path, "w").write("\n".join(v) + "\n")
        return
    if gpll:
        v += [f"    wire clk_main, pll_lock;",
              f"    // 160 MHz in, VCO 640 MHz, CLKOP 160 MHz.",
              f"    (* FREQUENCY_PIN_CLKI=\"160\" *) (* FREQUENCY_PIN_CLKOP=\"160\" *)",
              f"    EHXPLLL #(.CLKI_DIV(1), .CLKFB_DIV(1), .CLKOP_DIV(4), .CLKOP_ENABLE(\"ENABLED\"),",
              f"              .FEEDBK_PATH(\"CLKOP\"), .CLKOP_CPHASE(3), .CLKOP_FPHASE(0))",
              f"        u_pll (.CLKI({main_clk}), .CLKFB(clk_main), .CLKOP(clk_main),",
              f"               .RST(1'b0), .STDBY(1'b0), .PHASESEL0(1'b0), .PHASESEL1(1'b0),",
              f"               .PHASEDIR(1'b0), .PHASESTEP(1'b0), .PHASELOADREG(1'b0),",
              f"               .PLLWAKESYNC(1'b0), .ENCLKOP(1'b0), .LOCK(pll_lock));"]
    else:
        v += [f"    wire clk_main = {main_clk};"]
    v += ["    reg [31:0] lfsr = 32'h1;",
          "    always @(posedge clk_main) lfsr <= {lfsr[30:0], lfsr[31] ^ lfsr[21] ^ lfsr[1] ^ lfsr[0]};"]
    other_clocks = [c for c in clocks if c != main_clk]
    for i, c in enumerate(other_clocks):
        v += [f"    reg [7:0] cnt{i} = 8'd0;",
              f"    always @(posedge {c}) cnt{i} <= cnt{i} + 8'd1;"]
    # Rotating accumulator: each input enters one bit, the bits rotate, so
    # every input reaches every output and nothing is removed. One XOR per
    # bit keeps the logic depth at one level (the timing check is about the
    # pins, not about this logic).
    srcs = ins + bidi
    w = max(len(srcs), 2)
    v += [f"    reg [{w - 1}:0] acc = 0;"]
    feed = "{" + ", ".join(srcs) + "}" if srcs else "1'b0"
    v += [f"    always @(posedge clk_main) acc <= {{acc[{w - 2}:0], acc[{w - 1}]}} ^ {feed}"
          + (f" ^ {{{w}{{lfsr[3]}}}};" if not srcs else ";")]
    for i, c in enumerate(other_clocks):
        v += [f"    reg s{i}a = 1'b0, s{i}b = 1'b0;",
              f"    always @(posedge clk_main) begin s{i}a <= cnt{i}[7]; s{i}b <= s{i}a; end"]
    for i, n in enumerate(outs):
        extra = f" ^ s{i % len(other_clocks)}b" if other_clocks else ""
        v += [f"    reg r_{n} = 1'b0;",
              f"    always @(posedge clk_main) r_{n} <= lfsr[{i % 32}] ^ acc[{i % w}]{extra};",
              f"    assign {n} = r_{n};"]
    for i, n in enumerate(bidi):
        if nets[n]["dir"] == "od":
            v += [f"    assign {n} = lfsr[{(i + 5) % 32}] ? 1'b0 : 1'bz;"]
        else:
            v += [f"    reg t_{n} = 1'b0, d_{n} = 1'b0;",
                  f"    always @(posedge clk_main) begin t_{n} <= lfsr[{(i + 7) % 32}]; "
                  f"d_{n} <= acc[{(i + 3) % w}]; end",
                  f"    assign {n} = t_{n} ? d_{n} : 1'bz;"]
    v += ["endmodule", "`default_nettype wire"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write("\n".join(v) + "\n")


# --------------------------------------------------------------------------

def load_previous(path):
    try:
        m = json.load(open(path))
    except Exception:
        return {}
    return {d["net"]: b for b, d in m.get("_balls", {}).items()}


def run(fresh=False, plan_dir=None, check_only=False, quiet=False):
    """Assign, write and check. Return 0 if all checks pass."""
    log = (lambda s: None) if quiet else print
    if not os.path.exists(DB_PATH):
        raise SystemExit(f"{DB_PATH} missing: run --import-csv with the Lattice CSV")
    db, io = load_db()
    units = symbol_units()
    fails = symbol_db_check(db, units)
    nets, errs = load_nets(_plan_placeholders() if plan_dir else None)
    fails += errs
    map_path, lpf_path, top_path = MAP_PATH, LPF_PATH, TOP_PATH
    if plan_dir:
        os.makedirs(plan_dir, exist_ok=True)
        map_path = os.path.join(plan_dir, "ball_map.json")
        lpf_path = os.path.join(plan_dir, "xqsdr_main.lpf")
        top_path = os.path.join(plan_dir, "xqsdr_top.v")
    if check_only:
        mapping = load_previous(MAP_PATH)
    else:
        prev = {} if fresh else load_previous(map_path if plan_dir else MAP_PATH)
        try:
            mapping = assign(nets, io, prev, log=log)
        except Fail as e:
            print("FAIL  " + str(e))
            return 1
        write_outputs(nets, mapping, io, map_path, lpf_path, top_path, [])
    f2, notes = check(nets, mapping, db, io, units)
    fails += f2
    for t in notes:
        log("NOTE  " + t)
    for t in fails:
        print("FAIL  " + t)
    nfiles = len(glob.glob(os.path.join(NETS_DIR, "*.json")))
    log(f"{len(nets)} nets from {nfiles} nets files"
        + (" + plan placeholders" if plan_dir else "") + f", {len(fails)} failure(s)")
    if not check_only:
        log(f"wrote {os.path.relpath(map_path, REPO)}, {os.path.relpath(lpf_path, REPO)}, "
            f"{os.path.relpath(top_path, REPO)}")
    return 1 if fails else 0


def check_schematic():
    """U901 pin nets in the KiCad netlist == ball_map.json == .lpf."""
    import subprocess
    import tempfile
    import xml.etree.ElementTree as ET
    db, io = load_db()
    with tempfile.TemporaryDirectory() as td:
        xml = os.path.join(td, "net.xml")
        r = subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml",
                            os.path.join(HERE, "xqsdr_main.kicad_sch"), "-o", xml],
                           capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            print("FAIL  netlist export: " + r.stderr.strip())
            return 1
        root = ET.parse(xml).getroot()
    pin_net = {}
    for net in root.iter("net"):
        for node in net.iter("node"):
            if node.get("ref") == "U901":
                pin_net[node.get("pin")] = net.get("name").lstrip("/")
    balls = json.load(open(MAP_PATH))["_balls"]
    lpf = open(LPF_PATH).read()
    loc = {m.group(2): m.group(1)
           for m in re.finditer(r'LOCATE COMP "(\S+)" SITE "(\S+)"', lpf)}
    fails = []
    if len(pin_net) != 256:
        fails.append(f"U901 has {len(pin_net)} pins in the netlist, expected 256")
    for ball, rec in io.items():
        sch = pin_net.get(ball, "")
        want = balls.get(ball, {}).get("net")
        if rec["bank"] == CONFIG_BANK:
            continue
        if want is None:
            if not sch.startswith("unconnected"):
                fails.append(f"{ball}: net {sch} in the schematic, no net in ball_map.json")
        elif sch != want:
            fails.append(f"{ball}: schematic {sch!r}, ball_map.json {want!r}")
        if loc.get(ball) != want:
            fails.append(f"{ball}: .lpf {loc.get(ball)!r}, ball_map.json {want!r}")
    for t in fails:
        print("FAIL  " + t)
    print(f"schematic check: {len(balls)} mapped balls, {len(fails)} failure(s)")
    return 1 if fails else 0


def main(argv):
    if "--check-sch" in argv:
        return check_schematic()
    if "--import-csv" in argv:
        import_csv(argv[argv.index("--import-csv") + 1])
        return 0
    plan_dir = argv[argv.index("--plan-check") + 1] if "--plan-check" in argv else None
    return run(fresh="--fresh" in argv, plan_dir=plan_dir, check_only="--check" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
