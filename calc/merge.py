#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Part merges for the JLCPCB part census (PLAN.md S8).

JLCPCB charges a setup fee for each different extended part. This module
removes part codes from the filters without a loss of verified margin:

1. Part preference (no change of value or tolerance). A value that the
   board has with two codes of the same grade gets one code.
   - Main board filters (final.py): MAIN_PREFER_GJM.
   - PA board filters (pa_lpf.py, this file --write-pa): PA_SWAP, a C0G part
     of a higher voltage rating with the same tolerance.
2. Value merges. A filter part goes to a value that is already on the board
   (or to a JLC basic part). The search (--search-main, --search-pa) runs
   the Monte Carlo of the filter tool again (same samples, same seed, same
   worst-case statistics) and accepts a change only if each mask segment
   stays as good as the limit:
   - main board (synth.report, 1000 samples, seed 11, as final.py): the
     nominal design and the Monte Carlo worst case pass the mask;
   - wideband LC filters (wb_filters.report, same runs as wb_filters.py):
     each stop segment (nominal, Monte Carlo, parasitics) at least
     min(goal, value before), loss and return loss not worse than
     max/min(goal, value before);
   - PA board (pa_lpf.mc, 600 samples seed 5 as pa_lpf.py, and 1000
     samples seed 21 as final.py): each worst-case value (RL, A2, A3) is at
     least min(target, value before the change), the insertion loss is at
     most max(0.8 dB, value before), the nominal design keeps the targets
     (or its value before), the voltage rating stays >= 2 x the matched
     peak voltage and >= 1.25 x the VSWR 3 peak voltage, and the
     dissipation per part stays <= P_PART_MAX.
   The accepted changes are written to part_merges.json (with the
   statistics). final.py, pa_lpf.py and wb_filters.py read that file.
   A change is a move of every position of one part code; the search
   tries the nearest values first.

Usage:
  python3 merge.py --search-main      main board filters -> part_merges.json
  python3 merge.py --search-main --only bpf_17_10m   only codes used by that filter
  python3 merge.py --search-pa        PA filters -> part_merges.json
  python3 merge.py --search-wb        wideband LC filters -> part_merges.json
  python3 merge.py --write-pa         apply the PA merges to pa_lpf_real.json
Then: python3 final.py (filters_final.json). After wideband merges also
python3 wb_filters.py --bank-only (merged ladders, reports, bank analysis).
Worker processes: at most WORKERS (machine limit).
"""
import copy, json, math, os, re, sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PATH = os.path.join(HERE, "part_merges.json")
WORKERS = int(os.environ.get("XQSDR_WORKERS", "4"))     # machine limit: at most 4
HW_MAIN = os.path.normpath(os.path.join(HERE, "..", "hardware", "main"))


def load():
    return json.load(open(PATH)) if os.path.exists(PATH) else {"main": {}, "pa": {}}


# ---------------------------------------------------------------------------
# JLC basic C0G capacitors (50 V, 5 %), JLC API scan of 2026-12-10
# (componentLibraryType "base"). value pF -> (MPN, LCSC, package).
# ---------------------------------------------------------------------------
BASIC_C0G = {
    10: ("CL05C100JB5NNNC", "C32949", "0402"), 12: ("0402CG120J500NT", "C1547", "0402"),
    15: ("0402CG150J500NT", "C1548", "0402"), 18: ("0402CG180J500NT", "C1549", "0402"),
    20: ("0402CG200J500NT", "C1554", "0402"), 22: ("0402CG220J500NT", "C1555", "0402"),
    30: ("0603CG300J500NT", "C1658", "0603"), 33: ("0402CG330J500NT", "C1562", "0402"),
    47: ("0402CG470J500NT", "C1567", "0402"), 100: ("0402CG101J500NT", "C1546", "0402"),
    330: ("CL10C331JB8NNNC", "C1664", "0603"), 2200: ("CL21C222JBFNNNE", "C28260", "0805"),
}


def basic_part(pf):
    mpn, code, pkg = BASIC_C0G[pf]
    return {"pf": pf, "mpn": mpn, "jlc": code, "pkg": pkg, "volt": 50, "tol": 0.05,
            "tol_abs": False, "tol_rel": 0.05, "stock": None, "lib": "base"}


# ---------------------------------------------------------------------------
# Main board: part preference. The wideband filters (calc/wb_filters.py) use
# Murata GJM1555C1H parts; the HF filters use Yageo CC parts of the same
# value and the same grade. One code per value: the GJM part (same grade,
# higher Q at GHz, where the wideband filters need it). The HF filter Monte
# Carlo does not change (same tolerance).
# ---------------------------------------------------------------------------
def _gjm(pf):
    import wb_filters as W
    mpn, code, tol = W.GJM[pf]
    rel = tol / (pf * 1e-12) if tol < 1e-9 else tol
    return {"pf": pf, "mpn": mpn, "jlc": code, "pkg": "0402", "volt": 50, "tol": tol,
            "tol_abs": tol < 1e-9, "tol_rel": rel, "stock": None}


MAIN_PREFER_GJM = (4.3, 9.1, 12.0, 15.0, 36.0)


def main_prefer():
    """value pF -> part entry (same keys as parts.cap_table entries)."""
    out = {pf: _gjm(pf) for pf in MAIN_PREFER_GJM}
    for pf, e in load()["main"].get("prefer", {}).items():
        out[float(pf)] = e
    return out


_PREF = None


def main_cpart(C):
    """Part entry for the capacitor value C (F) of a main-board filter."""
    global _PREF
    import hf_filters as HF
    if _PREF is None:
        _PREF = main_prefer()
    pf = round(C * 1e12, 2)
    for k, e in _PREF.items():
        if abs(k - pf) < 1e-6:
            return e
    return HF.cpart(C)


def main_ctol(C):
    return main_cpart(C)["tol_rel"]


def main_ladder(name, lad):
    """Ladder of a main-board filter with the accepted value merges."""
    ch = load()["main"].get("values", {}).get(name, [])
    lad = [list(a) for a in lad]
    for c in ch:
        a = lad[c["arm"]]
        i = c["index"]
        if abs(a[i] / c["old"] - 1) > 1e-6:
            raise SystemExit(f"merge {name} arm {c['arm']}: value {a[i]} is not {c['old']}")
        a[i] = c["new"]
    return [tuple(a) for a in lad]


# ---------------------------------------------------------------------------
# PA board: part swaps without a change of value or tolerance. The 50 V
# part of a value goes to the 100 V part of the same value and grade that
# the board already has (the rating only goes up).
# ---------------------------------------------------------------------------
PA_SWAP = {
    "C527186": "C576898",     # 390 pF F: 50 V -> 100 V
    "C541564": "C527075",     # 330 pF F: 50 V -> 100 V
    "C527188": "C576903",     # 560 pF F: 50 V -> 100 V
    "C326999": "C576899",     # 47 pF F: 50 V -> 100 V
}
P_PART_MAX = 0.1


def pa_parts():
    """LCSC code -> part entry for the C0G parts of pa_lpf.CTAB."""
    import pa_lpf as PA
    out = {}
    for r, tab in PA.CTAB.items():
        for pf, e in tab.items():
            out[e["jlc"]] = e
    return out


def pa_tols(q):
    """Capacitor tolerances in ladder order, from the selected parts."""
    return [c["tol"] for c in q["capacitors"]]


def _set_c(lad, arm, C):
    a = list(lad[arm])
    a[-1] = C
    lad[arm] = tuple(a)


def pa_eval(q, lad, strings, tols):
    """Monte Carlo statistics of pa_lpf.py (600, seed 5) and final.py
    (1000, seed 21)."""
    import pa_lpf as PA
    flo, fhi = q["band_MHz"]
    nom, w600 = PA.mc(q["name"], lad, strings, flo * 1e6, fhi * 1e6, tols, n=600, seed=5)
    _, w1000 = PA.mc(q["name"], lad, strings, flo * 1e6, fhi * 1e6, tols, n=1000, seed=21)
    return nom, w600, w1000


def pa_apply(q, changes=None, check=True):
    """Return a copy of a pa_lpf_real.json entry with the PA swaps and the
    value merges (changes: list of dicts from part_merges.json)."""
    import pa_lpf as PA
    q = copy.deepcopy(q)
    parts = pa_parts()
    if changes is None:
        changes = load()["pa"].get("values", {}).get(q["name"], [])
    lad = [tuple(a) for a in q["ladder"]]
    strings = [list(s) for s in q["strings_nH"]]
    caps = {c["arm"]: c for c in q["capacitors"]}
    inds = {i["arm"]: i for i in q["inductors"]}
    log = []
    changed = set()
    for c in q["capacitors"]:              # part swaps (same value and grade)
        p = c.get("part")
        if p and p["jlc"] in PA_SWAP:
            e = parts[PA_SWAP[p["jlc"]]]
            assert e["pf"] == p["C_pF_each"] and abs(e["tol_rel"] - c["tol"]) < 1e-9, (p, e)
            c["part"] = {"mpn": e["mpn"], "jlc": e["jlc"], "C_pF_each": e["pf"],
                         "volt": e["volt"], "pkg": e["pkg"], "stock": e["stock"]}
            log.append({"kind": "swap", "arm": c["arm"], "old_jlc": p["jlc"],
                        "new_jlc": e["jlc"]})
    for ch in changes:
        if ch["kind"] == "C":
            c = caps[ch["arm"]]
            if c["part"]["jlc"] == ch["new_jlc"] and c["parallel_parts"] == ch["new_n"]:
                continue            # already applied
            if c["part"]["jlc"] != ch["old_jlc"] or c["parallel_parts"] != ch["old_n"]:
                raise SystemExit(f"PA merge {q['name']} arm {ch['arm']}: part is not "
                                 f"{ch['old_n']} x {ch['old_jlc']}")
            e = parts[ch["new_jlc"]]
            C = ch["new_n"] * e["pf"] * 1e-12
            _set_c(lad, ch["arm"], C)
            c.update({"C_pF": round(C * 1e12, 2), "parallel_parts": ch["new_n"],
                      "part": {"mpn": e["mpn"], "jlc": e["jlc"], "C_pF_each": e["pf"],
                               "volt": e["volt"], "pkg": e["pkg"], "stock": e["stock"]},
                      "tol": e["tol_rel"]})
            log.append(ch)
            changed.add(ch["arm"])
        else:
            i = inds[ch["arm"]]
            if i["string_nH"] == ch["new_string"]:
                continue
            if i["string_nH"] != ch["old_string"]:
                raise SystemExit(f"PA merge {q['name']} arm {ch['arm']}: string is not "
                                 f"{ch['old_string']}")
            si = [j for j, a in enumerate(lad) if a[0] in ("sL", "sLC")].index(ch["arm"])
            strings[si] = list(ch["new_string"])
            a = list(lad[ch["arm"]])
            a[1] = a[1] + (sum(ch["new_string"]) - sum(ch["old_string"])) * 1e-9
            lad[ch["arm"]] = tuple(a)
            i.update({"L_nH": round(a[1] * 1e9, 1), "string_nH": list(ch["new_string"]),
                      "mpn": [PA.AIR_MPN[p] for p in ch["new_string"]],
                      "jlc": [PA.AIR_CODE[p] for p in ch["new_string"]]})
            log.append(ch)
    if not log:
        return q
    flo, fhi = q["band_MHz"]
    st = PA.stress(lad, flo * 1e6, fhi * 1e6)
    sm = PA.stress(lad, flo * 1e6, fhi * 1e6, vswr=1.0)
    fmid = math.sqrt(flo * fhi) * 1e6
    for j, c in enumerate(q["capacitors"]):
        arm = c["arm"]
        s, s0 = st[arm], sm[arm]
        if arm:
            C = lad[arm][-1]
            pd = s[1] ** 2 * PA.esr_cap(C, fmid)
            c.update({"Vpk_matched": round(s0[0], 1), "Vpk": round(s[0], 1),
                      "Irms_A": round(s[1], 2), "P_est_W": round(pd, 3),
                      "P_per_part_W": round(pd / c["parallel_parts"], 3),
                      "rating_V": PA.rating(s0[0], s[0])})
            if check and (c["rating_V"] is None or c["part"]["volt"] < c["rating_V"]):
                raise SystemExit(f"PA {q['name']} arm {arm}: part rating {c['part']['volt']} V "
                                 f"below {c['rating_V']} V")
            if check and arm in changed and c["P_per_part_W"] > P_PART_MAX + 1e-9:
                raise SystemExit(f"PA {q['name']} arm {arm}: {c['P_per_part_W']} W per part")
    for i in q["inductors"]:
        s = st[i["arm"]]
        i.update({"Irms_A": round(s[2], 2),
                  "min_part_rating_A": min(PA.IRMS[p] for p in i["string_nH"]),
                  "current_ok": bool(min(PA.IRMS[p] for p in i["string_nH"])
                                     >= PA.IRMS_DERATE * s[2])})
    nom, w600, w1000 = pa_eval(q, lad, strings, pa_tols(q))
    t = q["targets"]
    q.update({"ladder": [list(a) for a in lad], "strings_nH": strings,
              "parts": sum(len(s) for s in strings),
              "nominal": {k: round(v, 2) for k, v in nom.items()},
              "mc_worst": {k: round(v, 2) for k, v in w600.items()},
              "meets_targets_mc": bool(w600["RL"] >= t["RL_dB"] - 3 and w600["A2"] >= t["A2_dB"]
                                       and w600["A3"] >= t["A3_dB"]),
              "fmt": PA.fmt(lad), "merges": log})
    return q


# ---------------------------------------------------------------------------
# Search: main board
# ---------------------------------------------------------------------------
def _outside_codes():
    """LCSC codes written in the main-board generator files (used outside
    the filter JSON files)."""
    out = set()
    for f in os.listdir(HW_MAIN):
        if f.endswith(".py"):
            out |= set(re.findall(r'"(C\d{3,9})"', open(os.path.join(HW_MAIN, f)).read()))
    return out


def _main_eval(args):
    """(ok, reports) for a set of ladders and preference."""
    names, lads, prefer = args
    import hf_filters as HF
    from synth import report, passes
    global _PREF
    _PREF = {**main_prefer(), **prefer}
    out = {}
    ok = True
    for n in names:
        rep = report(lads[n], HF.SPECS[n]["mask"], HF.env_for(n), HF.ltol_fn(HF.SPECS[n]["fam"]),
                     n=1000, seed=11, ctol=main_ctol)
        p = passes(rep, "mc") and passes(rep, "nom")
        ok = ok and p
        out[n] = rep
    return ok, out


def _wb_c_parts():
    """Capacitor parts of the wideband filters (calc/wb_filters.json)."""
    import wb_filters as W
    d = json.load(open(os.path.join(HERE, "wb_filters.json")))["lc"]
    out = {}
    for n, e in d.items():
        for a in e["ladder"]:
            for v, k in zip(a[1:], W.kinds([tuple(a)])):
                if k != "C":
                    continue
                pf = round(v * 1e12, 1)
                if pf in W.GJM:
                    mpn, code, tol = W.GJM[pf]
                elif round(v * 1e12) in W.CEXTRA:
                    mpn, code, tol = W.CEXTRA[round(v * 1e12)]
                else:
                    continue
                rel = tol / (pf * 1e-12) if tol < 1e-9 else tol
                out[code] = {"pf": pf, "mpn": mpn, "jlc": code, "pkg": "0402", "volt": 50,
                             "tol": tol, "tol_abs": tol < 1e-9, "tol_rel": rel, "stock": None}
    return out


def _part(v, prefer):
    """Main-board filter part for the capacitor value v with the extra
    preference map prefer (value pF -> part)."""
    import hf_filters as HF
    pf = round(v * 1e12, 2)
    for k, e in {**main_prefer(), **prefer}.items():
        if abs(float(k) - pf) < 1e-6:
            return e
    return HF.cpart(v)


def search_main():
    import hf_filters as HF
    from ladder import kinds
    from parts import JLC_L
    hf = json.load(open(os.path.join(HERE, "hf_filters.json")))
    names = [n for n in HF.SPECS if n in hf]
    lads = {n: main_ladder(n, [tuple(a) for a in hf[n]["selected"]["ladder"]]) for n in names}
    state = load()
    prefer = {float(k): v for k, v in state["main"].get("prefer", {}).items()}
    outside = _outside_codes()
    lcode = {nh: c for (fam, nh), (_, c, _) in JLC_L.items() if fam == "LQW2UAS"}

    def positions():
        """(kind, code) -> list of (filter, arm, index, value, parts in
        parallel)."""
        pos = {}
        for n in names:
            for i, a in enumerate(lads[n]):
                for j, (v, k) in enumerate(zip(a[1:], kinds([a]))):
                    if k == "C":
                        p = _part(v, prefer)
                        code, cnt = p["jlc"], p.get("count", 1)
                    else:
                        code, cnt = lcode[int(round(v * 1e9))], 1
                    pos.setdefault((k, code), []).append((n, i, j + 1, v, cnt))
        return pos

    # candidate parts: on the board (main-board filters, wideband filters,
    # parts written in the generators) or in the JLC basic library
    cands_c = dict(_wb_c_parts())
    for n in names:
        for a in lads[n]:
            for v, k in zip(a[1:], kinds([a])):
                if k == "C":
                    p = _part(v, prefer)
                    cnt = p.get("count", 1)
                    cands_c[p["jlc"]] = p if cnt == 1 else {**p, "count": 1,
                                                             "pf": p["pf"] / cnt}
    for pf in BASIC_C0G:
        e = basic_part(pf)
        cands_c[e["jlc"]] = e
    l_board = {nh for n in names for a in lads[n] for v, k in zip(a[1:], kinds([a]))
               if k == "L" for nh in [int(round(v * 1e9))]}
    import wb_filters as W
    wb = json.load(open(os.path.join(HERE, "wb_filters.json")))["lc"]
    for e in wb.values():
        if e["inductor_family"] == "LQW2UAS":
            for a in e["ladder"]:
                for v, k in zip(a[1:], W.kinds([tuple(a)])):
                    if k == "L":
                        l_board.add(int(round(v * 1e9)))
    l_board |= {nh for nh, c in lcode.items() if c in outside}
    # codes that the wideband filters also use stay on the board anyway
    outside |= set(_wb_c_parts())
    for e in wb.values():
        if e["inductor_family"] == "LQW2UAS":
            for a in e["ladder"]:
                for v, k in zip(a[1:], W.kinds([tuple(a)])):
                    if k == "L":
                        outside.add(lcode[int(round(v * 1e9))])
    accepted = state["main"].get("values", {})
    log = state["main"].get("log", [])
    base_ok, _ = _main_eval((names, lads, prefer))
    if not base_ok:
        raise SystemExit("main-board filters do not pass before the search")
    pos = positions()
    # --only a,b: try only the part codes whose positions are all in these
    # filters (the other filters keep their parts; a redesigned filter can
    # be merged without a new search over the whole board)
    only = (sys.argv[sys.argv.index("--only") + 1].split(",")
            if "--only" in sys.argv else None)
    for kind, code in sorted(pos, key=lambda kc: (len(pos[kc]), str(kc))):
        if (kind, code) not in pos or code is None or code in outside:
            continue
        if only and any(n not in only for n, *_ in pos[(kind, code)]):
            continue
        if kind == "C" and cands_c.get(code, {}).get("lib") == "base":
            continue
        pl = pos[(kind, code)]
        v0 = pl[0][3] / pl[0][4]               # value of one part
        if kind == "C":
            board_now = {c for (k, c) in pos if k == "C"} | set(_wb_c_parts()) | {
                             basic_part(pf)["jlc"] for pf in BASIC_C0G}
            opts = [e for c, e in cands_c.items() if c != code and c in board_now
                    and abs(math.log(e["pf"] * 1e-12 / v0)) < math.log(1.15)]
            opts.sort(key=lambda e: abs(math.log(e["pf"] * 1e-12 / v0)))
            trials = [(e["pf"] * 1e-12, e) for e in opts[:4]]
        else:
            lnow = {int(round(v * 1e9)) for (k, c), ps in pos.items() if k == "L"
                    for _, _, _, v, _ in ps} | (l_board - {int(round(v0 * 1e9))})
            opts = sorted((nh for nh in lnow if nh != int(round(v0 * 1e9))
                           and abs(math.log(nh * 1e-9 / v0)) < math.log(1.25)),
                          key=lambda nh: abs(math.log(nh * 1e-9 / v0)))
            trials = [(nh * 1e-9, None) for nh in opts[:3]]
        if not trials:
            continue
        jobs = []
        for v1, e in trials:
            l2 = {n: list(lads[n]) for n in names}
            pr = dict(prefer)
            newv = set()
            for n, i, j, _, cnt in pl:
                a = list(l2[n][i])
                a[j] = cnt * v1
                l2[n][i] = tuple(a)
                newv.add(cnt * v1)
                if e is not None:
                    pr[round(cnt * e["pf"], 2)] = e if cnt == 1 else {
                        **e, "count": cnt, "pf": cnt * e["pf"]}
            hit = sorted({n for n, *_ in pl} | {n for n in names for a in lads[n]
                                                 for x in a[1:] for y in newv
                                                 if abs(x / y - 1) < 1e-6})
            jobs.append((hit, l2, pr, v1, e))
        with ProcessPoolExecutor(min(WORKERS, len(jobs))) as ex:
            res = list(ex.map(_main_eval, [(h, l2, pr) for h, l2, pr, _, _ in jobs]))
        took = None
        for (hit, l2, pr, v1, e), (ok, reps) in zip(jobs, res):
            print(f"{kind} {code:9s} {v0:.3e} x{len(pl)} -> {v1:.3e} "
                  f"{e['jlc'] if e else lcode[int(round(v1 * 1e9))]}: "
                  f"{'PASS' if ok else 'fail'}", flush=True)
            if ok and took is None:
                took = (hit, l2, pr, v1, e, reps)
        if not took:
            continue
        hit, l2, pr, v1, e, reps = took
        lads.update(l2)
        prefer = pr
        for n, i, j, v, cnt in pl:
            accepted.setdefault(n, []).append({"arm": i, "index": j, "old": v,
                                               "new": cnt * v1})
        log.append({"kind": kind, "removed": code,
                    "positions": [[n, i, cnt] for n, i, _, _, cnt in pl],
                    "old": v0, "new": v1,
                    "new_jlc": e["jlc"] if e else lcode[int(round(v1 * 1e9))],
                    "worst_mc": {n: {"IL_RL": [[p["IL_mc_dB"], p["RL_mc_dB"]] for p in r["pass"]],
                                     "att": [s["att_mc_dB"] for s in r["stop"]]}
                                 for n, r in reps.items()}})
        pos = positions()
    state["main"] = {"values": accepted, "log": log,
                     "prefer": {f"{float(k):g}": v for k, v in prefer.items()}}
    json.dump(state, open(PATH, "w"), indent=1)
    print(f"main: {len(log)} code(s) removed by value merges")


# ---------------------------------------------------------------------------
# Search: PA board
# ---------------------------------------------------------------------------
def _pa_try(args):
    q, ch = args
    try:
        q2 = pa_apply(q, ch)
    except SystemExit as e:
        return False, str(e), None
    return True, "", q2


def _pa_better(q0, q1):
    """Acceptance rule of the module docstring."""
    t = q0["targets"]
    lim = {"RL": t["RL_dB"] - 3, "A2": t["A2_dB"], "A3": t["A3_dB"]}
    for key in ("w600", "w1000"):
        a, b = q0["_" + key], q1["_" + key]
        for m in ("RL", "A2", "A3"):
            if b[m] < min(lim[m], a[m]) - 1e-9:
                return False
        if b["IL"] > max(0.8, a["IL"]) + 1e-9:
            return False
    nl = {"RL": t["RL_dB"], "A2": t["A2_dB"], "A3": t["A3_dB"]}
    for m in ("RL", "A2", "A3"):
        if q1["nominal"][m] < min(nl[m], q0["nominal"][m]) - 1e-9:
            return False
    return all(i["current_ok"] for i in q1["inductors"]) or not all(
        i["current_ok"] for i in q0["inductors"])


def _pa_stats(q):
    lad = [tuple(a) for a in q["ladder"]]
    nom, w600, w1000 = pa_eval(q, lad, q["strings_nH"], pa_tols(q))
    q = dict(q)
    q["nominal"] = nom
    q["_w600"], q["_w1000"] = w600, w1000
    return q


def _pa_job(args):
    q, ch = args
    ok, err, q2 = _pa_try((q, ch))
    if not ok:
        return False, err, None
    return True, "", _pa_stats(q2)


def search_pa():
    import pa_lpf as PA
    pa = json.load(open(os.path.join(HERE, "pa_lpf_real.json")))
    state = load()
    vals = state["pa"].get("values", {})
    log = state["pa"].get("log", [])
    parts = pa_parts()
    cur = {q["name"]: pa_apply(q, vals.get(q["name"], [])) for q in pa}
    with ProcessPoolExecutor(WORKERS) as ex:
        stats = dict(zip(cur, ex.map(_pa_stats, cur.values())))

    def usage():
        u = {}
        for q in cur.values():
            for c in q["capacitors"]:
                if c.get("part"):
                    u.setdefault(("C", c["part"]["jlc"]), []).append((q["name"], c["arm"]))
            for i in q["inductors"]:
                for p in set(i["string_nH"]):
                    u.setdefault(("L", PA.AIR_CODE[p]), []).append((q["name"], i["arm"]))
        return u

    u = usage()
    for key in sorted(u, key=lambda k: len(u[k])):
        kind, code = key
        if key not in usage():
            continue
        pl = usage()[key]
        board = {c for k, c in usage() if k == "C" and c != code}
        # options per position
        per = []
        for band, arm in pl:
            q = cur[band]
            opts = []
            if kind == "C":
                c = next(c for c in q["capacitors"] if c["arm"] == arm)
                C = c["C_pF"]
                for jc in board:
                    e = parts[jc]
                    for n in (1, 2, 3, 4):
                        v = n * e["pf"]
                        if abs(math.log(v / C)) < math.log(1.10) and e["volt"] >= c["rating_V"] \
                                and c["P_est_W"] / n <= P_PART_MAX:
                            opts.append((abs(math.log(v / C)), n, {
                                "kind": "C", "arm": arm, "old_jlc": code,
                                "old_n": c["parallel_parts"], "new_jlc": jc, "new_n": n,
                                "old_pF": C, "new_pF": v}))
            else:
                i = next(i for i in q["inductors"] if i["arm"] == arm)
                s = i["string_nH"]
                old = [p for p in s if PA.AIR_CODE[p] == code][0]
                lb = {c for k, c in usage() if k == "L" and c != code}
                others = sorted(p for p in PA.AIR_CODE if PA.AIR_CODE[p] in lb)
                for p in others:
                    if PA.IRMS[p] < i["Irms_A"] * PA.IRMS_DERATE:
                        continue
                    ns = sorted([p if x == old else x for x in s], reverse=True)
                    d = abs(math.log(sum(ns) / sum(s)))
                    if d < math.log(1.10):
                        opts.append((d, 1, {"kind": "L", "arm": arm, "old_string": s,
                                            "new_string": ns}))
            opts.sort(key=lambda x: (x[0], x[1]))
            per.append(opts[:4])
        if not all(per):
            continue
        # try the options position by position (one band at a time)
        trial_vals = {b: list(vals.get(b, [])) for b in cur}
        trial_cur = dict(cur)
        trial_stats = dict(stats)
        ok_all = True
        for (band, arm), opts in zip(pl, per):
            jobs = [(copy.deepcopy(trial_cur[band]), [o[2]]) for o in opts]
            with ProcessPoolExecutor(min(WORKERS, len(jobs))) as ex:
                res = list(ex.map(_pa_job, jobs))
            got = None
            for o, (ok, err, q1) in zip(opts, res):
                good = ok and _pa_better(trial_stats[band], q1)
                desc = (f"{o[2].get('old_n', '')}x{code} -> {o[2].get('new_n', '')}x"
                        f"{o[2].get('new_jlc', o[2].get('new_string'))}")
                print(f"PA {band} arm {arm} {kind} {desc}: "
                      f"{'PASS' if good else 'fail ' + err}", flush=True)
                if good and got is None:
                    got = (o[2], q1)
            if not got:
                ok_all = False
                break
            ch, q1 = got
            trial_vals[band].append(ch)
            trial_cur[band] = {k: v for k, v in q1.items() if not k.startswith("_")}
            trial_cur[band]["nominal"] = {k: round(v, 2) for k, v in q1["nominal"].items()}
            trial_stats[band] = q1
        if ok_all:
            vals, cur, stats = trial_vals, trial_cur, trial_stats
            log.append({"kind": kind, "removed": code, "positions": pl,
                        "worst": {b: {"w600": {k: round(v, 2) for k, v in stats[b]["_w600"].items()},
                                      "w1000": {k: round(v, 2) for k, v in stats[b]["_w1000"].items()}}
                                  for b in {b for b, _ in pl}}})
            print(f"PA: removed {code}", flush=True)
    state["pa"] = {"values": {b: v for b, v in vals.items() if v}, "log": log}
    json.dump(state, open(PATH, "w"), indent=1)
    print(f"PA: {len(log)} code(s) removed by value merges")


# ---------------------------------------------------------------------------
# Wideband LC filters (calc/wb_filters.py, sheets 06/07)
# ---------------------------------------------------------------------------
def wb_ladder(name, lad):
    """Ladder of a wideband LC design with the accepted value merges."""
    lad = [list(a) for a in lad]
    for c in load().get("wb", {}).get("values", {}).get(name, []):
        a = lad[c["arm"]]
        if abs(a[c["index"]] / c["old"] - 1) > 1e-6:
            raise SystemExit(f"merge {name} arm {c['arm']}: value {a[c['index']]} is not "
                             f"{c['old']}")
        a[c["index"]] = c["new"]
    return [tuple(a) for a in lad]


def _wb_report(args):
    name, lad, nmc = args
    import wb_filters as W
    d = W.LC_DESIGNS[name]
    return W.report([tuple(a) for a in lad], d["mask"], W.IND[d["ind"]], nmc)


def _wb_better(name, r0, r1):
    """Each stop segment: attenuation (nominal, Monte Carlo, parasitics) at
    least min(goal, value before). Pass band: loss at most max(IL goal,
    value before), return loss at least min(RL goal, value before)."""
    import wb_filters as W
    d = W.LC_DESIGNS[name]
    rl_goal = d["mask"]["rl"]
    for s0, s1 in zip(r0["stop"], r1["stop"]):
        g = s0["goal"]
        for k in ("att_nom", "att_mc", "att_sens"):
            if s1[k] < min(g, s0[k]) - 1e-9:
                return False
    for k in ("il_nom", "il_mc", "il_sens"):
        if r1[k] > max(d["ilmax"], r0[k]) + 1e-9:
            return False
    for k in ("rl_nom", "rl_mc", "rl_sens"):
        if r1[k] < min(rl_goal, r0[k]) - 1e-9:
            return False
    return True


def search_wb():
    import wb_filters as W
    wbj = json.load(open(os.path.join(HERE, "wb_filters.json")))["lc"]
    state = load()
    vals = state.get("wb", {}).get("values", {})
    log = state.get("wb", {}).get("log", [])
    lads = {n: wb_ladder(n, [tuple(a) for a in e["ladder"]]) for n, e in wbj.items()}
    nmc = wbj[next(iter(wbj))]["report"]["mc_runs"]
    with ProcessPoolExecutor(WORKERS) as ex:
        reps = dict(zip(lads, ex.map(_wb_report, [(n, lads[n], nmc) for n in lads])))
    # codes used outside the wideband LC designs stay on the board anyway
    outside = _outside_codes()
    try:
        ff = json.load(open(os.path.join(HERE, "filters_final.json")))["main_board"]
        outside |= {c["jlc"] for e in ff.values() for c in e["components"]}
    except FileNotFoundError:
        pass

    def code_of(name, v, k):
        if k == "C":
            pf = round(v * 1e12, 1)
            if pf in W.GJM:
                return W.GJM[pf][1]
            return W.CEXTRA.get(round(v * 1e12), (None, None))[1]
        return W.IND[W.LC_DESIGNS[name]["ind"]].lcsc(v)

    def positions():
        pos = {}
        for n, lad in lads.items():
            for i, a in enumerate(lad):
                for j, (v, k) in enumerate(zip(a[1:], W.kinds([a]))):
                    pos.setdefault((k, code_of(n, v, k)), []).append((n, i, j + 1, v))
        return pos

    pos = positions()
    for kind, code in sorted(pos, key=lambda kc: (len(pos[kc]), str(kc))):
        if (kind, code) not in pos or code is None or code in outside:
            continue
        pl = pos[(kind, code)]
        fams = {W.LC_DESIGNS[n]["ind"] for n, *_ in pl}
        if kind == "L" and len(fams) > 1:
            continue
        v0 = pl[0][3]
        if kind == "C":
            board = {round(v * 1e12, 1) for (k, c), ps in pos.items() if k == "C" and c != code
                     for _, _, _, v in ps}
            board |= {round(float(pf), 1) for pf in W.GJM if W.GJM[pf][1] in outside}
            opts = sorted((pf for pf in board if pf in W.GJM or round(pf) in W.CEXTRA),
                          key=lambda pf: abs(math.log(pf * 1e-12 / v0)))
            trials = [pf * 1e-12 for pf in opts if abs(math.log(pf * 1e-12 / v0)) < math.log(1.12)][:3]
        else:
            ind = W.IND[fams.pop()]
            board = {v for (k, c), ps in pos.items() if k == "L" and c != code
                     for n, _, _, v in ps if W.LC_DESIGNS[n]["ind"] == ind.name}
            trials = sorted((v for v in board if abs(math.log(v / v0)) < math.log(1.15)),
                            key=lambda v: abs(math.log(v / v0)))[:3]
        if not trials:
            continue
        hit = sorted({n for n, *_ in pl})
        jobs, l2s = [], []
        for v1 in trials:
            l2 = {n: list(lads[n]) for n in hit}
            for n, i, j, _ in pl:
                a = list(l2[n][i])
                a[j] = v1
                l2[n][i] = tuple(a)
            l2s.append(l2)
            jobs += [(n, l2[n], nmc) for n in hit]
        with ProcessPoolExecutor(min(WORKERS, len(jobs))) as ex:
            res = list(ex.map(_wb_report, jobs))
        took = None
        for t, (v1, l2) in enumerate(zip(trials, l2s)):
            r1 = dict(zip(hit, res[t * len(hit):(t + 1) * len(hit)]))
            ok = all(_wb_better(n, reps[n], r1[n]) for n in hit)
            print(f"WB {kind} {code:9s} {v0:.3e} x{len(pl)} -> {v1:.3e}: "
                  f"{'PASS' if ok else 'fail'}", flush=True)
            if ok and took is None:
                took = (v1, l2, r1)
        if not took:
            continue
        v1, l2, r1 = took
        lads.update(l2)
        reps.update(r1)
        for n, i, j, v in pl:
            vals.setdefault(n, []).append({"arm": i, "index": j, "old": v, "new": v1})
        log.append({"kind": kind, "removed": code, "positions": [[n, i] for n, i, _, _ in pl],
                    "old": v0, "new": v1, "report": {n: r1[n] for n in hit}})
        pos = positions()
    state["wb"] = {"values": vals, "log": log}
    json.dump(state, open(PATH, "w"), indent=1)
    print(f"WB: {len(log)} code(s) removed by value merges")


def write_pa():
    """Apply the PA swaps and merges to pa_lpf_real.json (idempotent)."""
    path = os.path.join(HERE, "pa_lpf_real.json")
    pa = json.load(open(path))
    out = [pa_apply(q) for q in pa]
    json.dump(out, open(path, "w"), indent=1, default=float)
    for q in out:
        print(f"{q['name']:7s} merges {len(q.get('merges', []))}  nominal {q['nominal']}  "
              f"MC600 {q['mc_worst']}")


if __name__ == "__main__":
    if "--search-main" in sys.argv:
        search_main()
    if "--search-pa" in sys.argv:
        search_pa()
    if "--search-wb" in sys.argv:
        search_wb()
    if "--write-pa" in sys.argv:
        write_pa()
