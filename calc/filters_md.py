#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Write the result tables of FILTERS.md (sections 4.1, 4.2, 5.5, 5.6, 5.7)
from filters_final.json. The text between the tables stays as it is.

Usage: python3 filters_md.py          (rewrites FILTERS.md in place)
       python3 filters_md.py --check  (exit 1 if FILTERS.md is not up to date)
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MD = os.path.join(HERE, "FILTERS.md")


def g(x):
    return f"{x:g}"


def mhz(a, b):
    return f"{g(a)}-{g(b)} MHz"


def t41(main):
    out = ["| Filter | Topology | Inductors | IL nom / MC worst (limit) | RL nom / MC worst "
           "(limit) | Attenuation nom / MC worst (limit) | MC | ngspice max ΔS21, pass band |",
           "|---|---|---|---|---|---|---|---|"]
    for n, e in main.items():
        p = e["report"]["pass"][0]
        att = "<br>".join(f"{mhz(*s['band_MHz'])}: {s['att_nom_dB']} / {s['att_mc_dB']} dB "
                          f"(≥ {g(s['spec_att_min_dB'])})" for s in e["report"]["stop"])
        out.append(f"| {n} | {e['topology']} | {e['inductors']} | {p['IL_nom_dB']} / "
                   f"{p['IL_mc_dB']} dB (≤ {g(p['spec_IL_max_dB'])}) | {p['RL_nom_dB']} / "
                   f"{p['RL_mc_dB']} dB (≥ {g(p['spec_RL_min_dB'])}) | {att} | "
                   f"{'PASS' if e['pass_mc'] else 'FAIL'} | "
                   f"{e['ngspice']['max_dS21_pass_dB']:.4f} dB |")
    out += ["", f"Total inductors on the main board: "
                f"{sum(e['inductors'] for e in main.values())}."]
    return out


def cval(pf):
    return f"{g(round(pf, 3))} pF" if pf < 1000 else f"{g(round(pf / 1000, 4))} nF"


def lval(nh):
    return f"{g(round(nh, 2))} nH" if nh < 1000 else f"{g(round(nh / 1000, 4))} µH"


def t42(main):
    out = []
    for n, e in main.items():
        out += [f"**{n}** ({e['inductor_family']}):", "",
                "| Arm | Position | Part | Value | MPN | JLC |", "|---|---|---|---|---|---|"]
        for c in e["components"]:
            if c["type"] == "L":
                v = lval(c["value_nH"])
            else:
                v = cval(c["value_pF"])
                if c.get("count", 1) > 1:
                    v += f" ({c['count']} x {g(c['part_value_pF'])} pF)"
            out.append(f"| {c['arm']} | {c['pos']} | {c['type']} | {v} | {c['mpn']} | "
                       f"{c['jlc']} |")
        out.append("")
    return out[:-1]


def t55(pa):
    out = ["| Band | k | Air-core parts | Strings (nH, PA side first) | IL nom / MC | RL nom / MC "
           "| A2 nom / MC (limit) | A3 nom / MC (limit) | MC | ngspice max ΔS21, pass band |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for n, q in pa.items():
        nm, w, t = q["nominal"], q["mc_check_1000"], q["targets"]
        out.append(
            f"| {n} | {q['k_sections']} | {q['parts']} | "
            f"{' / '.join('+'.join(str(p) for p in s) for s in q['strings_nH'])} | "
            f"{nm['IL']} / {w['IL']} dB | {nm['RL']} / {w['RL']} dB (≥ {g(t['RL_dB'] - 3)}) | "
            f"{nm['A2']} / {w['A2']} dB (≥ {g(t['A2_dB'])}) | {nm['A3']} / {w['A3']} dB "
            f"(≥ {g(t['A3_dB'])}) | {'PASS' if q['meets_targets_mc_1000'] else 'FAIL'} | "
            f"{q['ngspice']['max_dS21_pass_dB']:.4f} dB |")
    rpa = {q["R_PA_ohm"] for q in pa.values()}
    out += ["", f"Total air-core parts on the PA board: "
                f"{sum(q['parts'] for q in pa.values())} (R_PA = {g(rpa.pop())} ohm)."]
    return out


def t56(pa):
    out = ["| Band | Arm | C | Vpk matched / VSWR 3 | Irms | P est. (per part) | Rating | Parts "
           "| Tol. |", "|---|---|---|---|---|---|---|---|---|"]
    for n, q in pa.items():
        for c in q["capacitors"]:
            if c["arm"] == 0:
                d = c["dc_block"]
                parts = f"{d['count']} x {d['mpn']} ({d['jlc']})"
            else:
                parts = f"{c['parallel_parts']} x {c['part']['mpn']} ({c['part']['jlc']})"
            out.append(f"| {n} | {c['arm']} {c['pos']} | {g(c['C_pF'])} pF | {c['Vpk_matched']} / "
                       f"{c['Vpk']} V | {c['Irms_A']} A | {c['P_est_W']} W ({c['P_per_part_W']} W) "
                       f"| {c['rating_V']} V | {parts} | {g(round(c['tol'] * 100, 3))} % |")
    return out


def t57(pa):
    out = ["| Band | Arm | L | String (nH) | Parts (JLC) | Irms worst | Lowest part rating | OK |",
           "|---|---|---|---|---|---|---|---|"]
    for n, q in pa.items():
        for i in q["inductors"]:
            out.append(f"| {n} | {i['arm']} | {g(i['L_nH'])} nH | "
                       f"{'+'.join(str(p) for p in i['string_nH'])} | {', '.join(i['jlc'])} | "
                       f"{i['Irms_A']} A | {i['min_part_rating_A']} A | "
                       f"{'yes' if i['current_ok'] else 'NO'} |")
    return out


def replace_block(lines, head, new):
    """Replace the lines from the first table line after the heading 'head'
    to the line before the next heading."""
    i = lines.index(head)
    j = i + 1
    while not lines[j].startswith(("|", "**")):
        j += 1
    k = j
    while k < len(lines) and not lines[k].startswith("#"):
        k += 1
    while lines[k - 1] == "":
        k -= 1
    return lines[:j] + new + lines[k:]


def render():
    d = json.load(open(os.path.join(HERE, "filters_final.json")))
    lines = open(MD).read().split("\n")
    lines = replace_block(lines, "### 4.1 Results (Monte Carlo 1000 samples)", t41(d["main_board"]))
    lines = replace_block(lines, "### 4.2 Components (from the input port to the output port)",
                          t42(d["main_board"]))
    lines = replace_block(lines, "### 5.5 Results (Monte Carlo: final.py check, 1000 samples)",
                          t55(d["pa_board"]))
    lines = replace_block(lines, "### 5.6 Capacitors: values, stress and parts", t56(d["pa_board"]))
    lines = replace_block(lines, "### 5.7 Inductor strings and current", t57(d["pa_board"]))
    return "\n".join(lines)


if __name__ == "__main__":
    text = render()
    if "--check" in sys.argv:
        sys.exit(0 if text == open(MD).read() else 1)
    open(MD, "w").write(text)
