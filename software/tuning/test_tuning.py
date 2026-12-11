#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Tests of the tuning planner (xqsdr_tuning.py and its C++ port).

    python3 -m pytest software/tuning -q        tests
    python3 software/tuning/test_tuning.py      worst-case table per arm

The sweep covers 1.8 MHz to 2.5 GHz (RX: plus the LW/MW arm 40 kHz -
1.71 MHz and the wide path up to 4 GHz in separate tests). Each frequency
in a supported band must get a valid plan; each frequency outside must get
none. Wide RX path (no sub-band arm, user decision 2026-12-11): no image
target (the image is in the pass band; dual-LO scan in the software). For each
wideband plan the image rejection of the bank (rf_tables.json, the
calc/wb_filters.py model) must reach the target of DECISIONS.md:
  - RX: 50 dB (section 14: ">= 50 dB" for the IF 140 arms; section 13
    estimate 52-61 dB for the GHz arms). Known deviation: RF1 (B40 SAW
    pair) 48.6 dB at its lower edge, the data sheet guarantee of the SAW
    (wb_filters.py result "B40 pair 49 dB").
  - TX IQ: 60 dB total = 45 dB sideband calibration (firmware/NOTES.md 2.5,
    wb_filters.py CAL_SB) + filter rejection of the sideband.
    Known deviation: RF5 (1240-1300 MHz) reaches only about 51 dB: the LC
    arm is wide (designed for the RX IF 140 image). wb_filters.json tx_iq
    gives the same (-52.6 dBc at 50 MHz offset).
  - TX mixer (144-146 MHz): 60 dB filter rejection of the image.
LO leakage of the IQ path (50 dB calibrated + filter) is reported, not
tested: the LO is inside the filter for RF1, RF2 and RF5.
"""
import json
import math
import os
import shutil
import subprocess
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import xqsdr_tuning as T  # noqa: E402

TABLES = json.load(open(os.path.join(HERE, "rf_tables.json")))
WBF = json.load(open(os.path.join(ROOT, "calc", "wb_filters.json")))

RX_TARGET_DB = 50.0
RX_KNOWN = {1: 48.5}             # arm: accepted minimum (see module docstring)
TX_CAL_SB_DB = 45.0
TX_CAL_LO_DB = 50.0
TX_TARGET_DB = 60.0
TX_KNOWN = {5: 50.5}             # arm: accepted minimum total sideband suppression
STEP = 50e3                      # sweep step
LO_SPAN, HI_SPAN = 1.8e6, 2500e6

_PG = TABLES["pga_gain_db"]


def pga(f):
    return float(np.interp(math.log(max(f, 50e6)), [math.log(a) for a, _ in _PG],
                           [b for _, b in _PG]))


def s21(bank, arm, f):
    a = TABLES[bank][f"RF{arm}"]
    i = (f - a["start_hz"]) / a["step_hz"]
    v = a["s21_cdb"]
    assert 0 <= i <= len(v) - 1, f"{f} outside the table of {bank} RF{arm}"
    return float(np.interp(i, np.arange(len(v)), v)) / 100.0


def rx_image_rej(arm, f, fi):
    """Image rejection as calc/wb_filters.py image_table: bank response
    difference plus the PGA-103+ gain slope (2 LNAs above 1 GHz)."""
    n_lna = 2 if T.RX_ARMS[arm][0] > 400e6 else 1      # LNA2 from 430 MHz (wb_filters.py LNA2_MIN)
    return s21("rx", arm, f) - s21("rx", arm, fi) + (pga(f) - pga(fi)) * n_lna


def tx_rej(arm, f, fx):
    a = TABLES["tx"][f"RF{arm}"]
    if fx < a["start_hz"]:
        return 200.0
    return s21("tx", arm, f) - s21("tx", arm, fx)


def in_ranges(f, ranges):
    return any(a <= f <= b for a, b in ranges)


def sweep(ranges):
    fs = list(np.arange(LO_SPAN, HI_SPAN + 1, STEP))
    for a, b in ranges:                  # band edges and just outside
        fs += [a, b, a - 1e3, b + 1e3]
    return sorted(f for f in fs if LO_SPAN - 1e3 <= f <= HI_SPAN + 1e3)


# ------------------------------------------------------------ data checks
def test_arms_match_wb_filters():
    for port, ent in WBF["rx_bank"].items():
        arm = int(port[2:])
        lo, hi, ifk, side_map = T.RX_ARMS[arm]
        assert (lo / 1e6, hi / 1e6) == tuple(ent["band_MHz"]), port
        assert ifk == ent["if_MHz"], port
        if ent.get("lo_side") == "high":
            assert all(s == T.HIGH for _, s, _ in side_map), port
    for name, d in (("lc_1270", 5), ("lc_1580", 3), ("lc_1690", 4)):
        assert all(s == T.LOW for _, s, _ in T.RX_ARMS[d][3]), name
    tx = {int(p[2:]): e for p, e in WBF["tx_bank"].items() if e.get("band_MHz")}
    assert sorted(tx) == sorted(T.TX_ARMS)
    for arm, e in tx.items():
        lo, hi, src, pre, _ = T.TX_ARMS[arm]
        assert (lo / 1e6, hi / 1e6) == tuple(e["band_MHz"]), arm
        assert src == e["src"], arm
        assert pre == e.get("pre", True), arm
    for port, a in TABLES["rx"].items():
        assert tuple(a["band_hz"]) == T.RX_ARMS[int(port[2:])][:2], "regenerate rf_tables.json"


def test_tables_reproduce_wb_filters():
    """The table model gives the same best-side worst case as
    calc/wb_filters.py image_table (41 points over the band)."""
    forced = {3: "low", 4: "low", 5: "low", 8: "high"}
    for port, rows in TABLES["wb_filters_image_worst"].items():
        arm = int(port[2:])
        lo, hi = T.RX_ARMS[arm][:2]
        for if_mhz, worst in rows:
            w = 1e9
            for f in np.linspace(lo, hi, 41):
                vals = [rx_image_rej(arm, f, f + sg * 2 * if_mhz * 1e6)
                        for sd, sg in (("low", -1), ("high", 1))
                        if forced.get(arm, sd) == sd]
                w = min(w, max(vals))
            assert abs(w - worst) <= 0.2, (port, if_mhz, w, worst)


# ------------------------------------------------------------ RX
def check_lo(lo):
    assert lo["enabled"]
    assert lo["r_div"] in T.R_SET
    assert lo["out_div"] in T.DIVS
    assert T.N_MIN <= lo["n"] <= T.N_MAX
    assert T.VCO_MIN <= lo["vco_hz"] <= T.VCO_MAX
    assert abs(lo["vco_hz"] - lo["n"] * T.F_REF / lo["r_div"]) < 1e-3
    assert abs(lo["freq_hz"] - lo["vco_hz"] / lo["out_div"]) < 1e-3


def test_rx_sweep():
    ranges = T.rx_ranges()
    n_valid = 0
    for f in sweep(ranges):
        p = T.plan_rx(f)
        assert p["valid"] == in_ranges(f, ranges), (f, p["error"])
        if not p["valid"]:
            continue
        n_valid += 1
        assert abs(p["nco_hz"]) <= T.ADC_FS / 2
        assert p["nco_ftw"] == T.ftw(p["nco_hz"], T.ADC_FS)
        if p["path"] == T.RX_HF:
            assert not p["lo"]["enabled"] and not p["wide"]
            assert abs(T.fold(f, T.ADC_FS) - p["nco_hz"]) < 1e-6
            codes = [c for c, a, b in T.HF_BPF if a <= f <= b]
            assert p["hf_bpf"] == (codes[0] if codes else 0)
            assert p["hf_pre_allowed"] == (p["hf_bpf"] != T.HF_LWMW)
            continue
        assert p["path"] == T.RX_WB
        lo = p["lo"]
        check_lo(lo)
        assert not lo["output_b"]
        if p["wide"]:
            check_wide(p, f)
            continue
        arm = p["arm"]
        a, b, ifk, _ = T.RX_ARMS[arm]
        assert a <= f <= b
        w_min, w_max, _, if_reg = T.IF_WIN[ifk]
        assert p["if_sel"] == if_reg
        assert w_min - 1e-6 <= p["if_hz"] <= w_max + 1e-6
        s = 1 if p["side"] == T.SIDE_LOW else -1
        assert abs(lo["freq_hz"] + s * p["if_hz"] - f) < 1e-3          # RF = LO + s IF
        assert abs(p["image_hz"] - (f - 2 * s * p["if_hz"])) < 1e-3
        assert abs(abs(p["nco_hz"]) - abs(T.fold(p["if_hz"], T.ADC_FS))) < 1e-3
        assert abs(p["nco_hz"]) >= 4e6            # away from DC of the ADC
        if arm == 8:
            assert p["side"] == T.SIDE_HIGH       # firmware/NOTES.md 3.3
        if arm == 3:
            assert p["if_hz"] >= 140e6 - 1e-6     # wb_filters.py rule
    assert n_valid > 9000


def check_wide(p, f):
    """Wide path plan: no arm, IF rule of xqsdr_tuning.py (IF 140 high side
    below 100 MHz, IF 60 low side from 100 MHz), RF = LO + s IF."""
    assert T.WIDE_MIN < f <= T.WIDE_MAX
    assert p["arm"] == 0 and not any(a <= f <= b for a, b, _, _ in T.RX_ARMS.values())
    ifk = 140 if f < T.WIDE_IF140_BELOW else 60
    pref = T.SIDE_HIGH if ifk == 140 else T.SIDE_LOW
    if any("preferred IF or LO side" in w for w in p["warnings"]):
        ifk = 140 if p["if_sel"] == 1 else 60          # fallback (grid gap)
    else:
        assert p["side"] == pref
    w_min, w_max, _, if_reg = T.IF_WIN[ifk]
    assert p["if_sel"] == if_reg and w_min - 1e-6 <= p["if_hz"] <= w_max + 1e-6
    s = 1 if p["side"] == T.SIDE_LOW else -1
    assert abs(p["lo"]["freq_hz"] + s * p["if_hz"] - f) < 1e-3
    assert abs(p["image_hz"] - (f - 2 * s * p["if_hz"])) < 1e-3
    assert abs(abs(p["nco_hz"]) - abs(T.fold(p["if_hz"], T.ADC_FS))) < 1e-3
    assert any("dual-LO" in w for w in p["warnings"])


def test_rx_wide_path():
    fs = list(np.arange(55e6, 4000e6, 0.5e6)) + [54e6 + 1e3, 99.99e6, 100e6, 148.001e6,
                                                   4000e6, 4000e6 + 1e3]
    for f in fs:
        p = T.plan_rx(f)
        if f > T.WIDE_MAX:
            assert not p["valid"]
            continue
        assert p["valid"], (f, p["error"])
        if p["arm"]:
            assert not p["wide"]
            continue
        assert p["wide"] and p["path"] == T.RX_WB
        check_lo(p["lo"])
        check_wide(p, f)
    assert T.plan_rx(54e6)["path"] == T.RX_HF            # 6 m: HF direct sampling
    assert T.plan_rx(145e6)["arm"] == 8 and not T.plan_rx(145e6)["wide"]
    assert T.rx_ranges() == [(T.HF_MIN, T.WIDE_MAX)]


def test_lw_mw_arm():
    for f in (40e3, 60e3, 77.5e3, 136e3, 475e3, 1000e3, 1.71e6):
        p = T.plan_rx(f)
        assert p["valid"] and p["path"] == T.RX_HF and p["hf_bpf"] == T.HF_LWMW
        assert not p["hf_pre_allowed"] and not p["lo"]["enabled"]
        assert abs(p["nco_hz"] - f) < 1e-6
    assert T.plan_rx(1.75e6)["hf_bpf"] == 0 and T.plan_rx(1.75e6)["hf_pre_allowed"]
    assert not T.plan_rx(39e3)["valid"]
    assert not T.plan_tx(1.0e6)["valid"]                   # RX only


def rx_worst():
    worst = {}
    for arm, (a, b, _, _) in T.RX_ARMS.items():
        for f in np.arange(a, b + 1, 0.25e6):
            p = T.plan_rx(f)
            if p["arm"] != arm:
                continue
            r = rx_image_rej(p["arm"], f, p["image_hz"])
            if p["arm"] not in worst or r < worst[p["arm"]][0]:
                worst[p["arm"]] = (r, f, p["side"], p["if_hz"])
    return worst


def test_rx_image_rejection():
    for arm, (r, f, side, ifr) in rx_worst().items():
        target = RX_KNOWN.get(arm, RX_TARGET_DB)
        assert r >= target, f"RF{arm}: {r:.1f} dB at {f / 1e6:.2f} MHz (IF {ifr / 1e6:.2f})"


def test_hf_rx():
    p = T.plan_rx(14.2e6)
    assert p["hf_bpf"] == 4 and p["nco_hz"] == 14.2e6 and not p["warnings"]
    p = T.plan_rx(50.1e6)                     # second Nyquist zone, inverted
    assert p["hf_bpf"] == 6 and abs(p["nco_hz"] + 29.9e6) < 1e-6
    p = T.plan_rx(40.68e6)                    # bypass, alias of 39.32 MHz
    assert p["hf_bpf"] == 0 and any("alias" in w for w in p["warnings"])


# ------------------------------------------------------------ TX
def test_tx_sweep():
    ranges = T.tx_ranges()
    for f in sweep(ranges) + [2400.75e6]:
        p = T.plan_tx(f)
        assert p["valid"] == in_ranges(f, ranges), (f, p["error"])
        if not p["valid"]:
            continue
        assert p["nco_ftw"] == T.ftw(p["nco_hz"], T.DAC_FS)
        if p["path"] == T.TX_HF:
            assert p["out_mode"] == T.OUT_REAL and p["nco_hz"] == f
            codes = [c for c, a, b in T.PA_BANDS if a <= f <= b]
            assert p["pa_band"] == (codes[0] if codes else 0)
            continue
        check_lo(p["lo"])
        arm = p["arm"]
        a, b, src, pre, _ = T.TX_ARMS[arm]
        assert a <= f <= b and p["pre_driver"] == pre
        assert abs(p["lo"]["freq_hz"] + p["nco_hz"] - f) < 1e-3          # RF = LO + nco
        if src == "mix":
            assert p["path"] == T.TX_WB_MIX and not p["lo"]["output_b"]
            assert 50e6 - 1e-6 <= p["offset_hz"] <= 70e6 + 1e-6
            assert p["out_mode"] == T.OUT_REAL
        else:
            assert p["path"] == T.TX_WB_IQ and p["lo"]["output_b"]
            assert 5e6 - 1e-6 <= p["offset_hz"] <= 50e6 + 1e-6
            assert p["out_mode"] == T.OUT_COMPLEX
    assert not T.plan_tx(2400.75e6)["valid"]   # TX arm gap, PROTOCOL.md 13.8


def test_qo100_high_side():
    for f in (2400.0e6, 2400.25e6, 2400.5e6):
        p = T.plan_tx(f)
        assert p["arm"] == 1 and p["side"] == T.SIDE_HIGH   # firmware/NOTES.md 3.4


def tx_worst():
    worst = {}
    for arm, (a, b, src, _, _) in T.TX_ARMS.items():
        for f in np.arange(a, b + 1, 0.25e6):
            p = T.plan_tx(f)
            if p["arm"] != arm:
                continue
            sb = tx_rej(arm, f, p["image_hz"])
            lo = tx_rej(arm, f, p["lo_leak_hz"])
            if src == "iq":
                sb += TX_CAL_SB_DB
                lo += TX_CAL_LO_DB
            w = worst.setdefault(arm, [1e9, None, 1e9, None])
            if sb < w[0]:
                w[0], w[1] = sb, f
            if lo < w[2]:
                w[2], w[3] = lo, f
    return worst


def test_tx_image_rejection():
    for arm, (sb, f, _, _) in tx_worst().items():
        target = TX_KNOWN.get(arm, TX_TARGET_DB)
        assert sb >= target, f"TX RF{arm}: {sb:.1f} dB at {f / 1e6:.2f} MHz"


def test_pa_band_codes():
    assert T.plan_tx(1.9e6)["pa_band"] == 1
    assert T.plan_tx(21.2e6)["pa_band"] == 5
    assert T.plan_tx(28.5e6)["pa_band"] == 6
    assert T.plan_tx(50.2e6)["pa_band"] == 7
    assert T.plan_tx(16e6)["pa_band"] == 0


# ------------------------------------------------------------ MAX2871
def bits(w, hi, lo):
    return (w >> lo) & ((1 << (hi - lo + 1)) - 1)


@pytest.mark.parametrize("r,n,div,b", [(2, 41, 16, False), (5, 153, 2, True), (3, 112, 4, False)])
def test_max2871_fields(r, n, div, b):
    regs = T.max2871_registers(r, n, div, b)
    for k, w in enumerate(regs):
        assert bits(w, 2, 0) == k                  # address bits
        assert 0 <= w < 2 ** 32
    r0, r1, r2, r3, r4, r5 = regs
    assert bits(r0, 31, 31) == 1 and bits(r0, 30, 15) == n and bits(r0, 14, 3) == 0
    assert bits(r1, 31, 31) == 0 and bits(r1, 30, 29) == 0 and bits(r1, 14, 3) >= 2
    pfd = T.F_REF / r
    assert bits(r2, 23, 14) == r and bits(r2, 31, 31) == (1 if pfd > 32e6 else 0)
    assert bits(r2, 8, 8) == 1 and bits(r2, 28, 26) == 0b110 and bits(r2, 25, 24) == 0
    assert bits(r3, 25, 25) == 0 and bits(r3, 24, 24) == 1 and bits(r3, 14, 3) >= 1
    assert bits(r4, 31, 29) == 0b011 and bits(r4, 23, 23) == 1
    assert 1 << bits(r4, 22, 20) == div
    bs = (bits(r4, 25, 24) << 8) | bits(r4, 19, 12)
    assert bs == min(1023, round(pfd / 50e3))
    assert bits(r4, 8, 8) == (1 if b else 0) and bits(r4, 5, 5) == (0 if b else 1)
    assert bits(r5, 31, 31) == 0 and bits(r5, 30, 29) == 0b11 and bits(r5, 23, 22) == 0b01
    assert bits(r5, 21, 19) == 0 and bits(r5, 17, 7) == 0 and bits(r5, 18, 18) == 0


def test_xo_correction():
    ppb = 850.0
    e = ppb * 1e-9
    for f in (7.1e6, 145.8e6, 1575.42e6, 2441e6):
        p = T.plan_rx(f, ppb)
        lo = p["lo"]["freq_hz"] if p["lo"]["enabled"] else 0.0
        s = -1 if p["side"] == T.SIDE_HIGH else 1
        real_if = p["if_hz"] if p["lo"]["enabled"] else f / (1 + e)
        assert abs((lo + s * real_if) * (1 + e) - f) < 1e-3


# ------------------------------------------------------------ C++ port
def plan_dump_binary(tmp):
    exe = os.environ.get("XQSDR_PLAN_DUMP")
    if exe:
        return exe
    cxx = shutil.which("g++") or shutil.which("clang++")
    if not cxx:
        return None
    src = os.path.join(ROOT, "software", "soapy-xqsdr")
    out = os.path.join(tmp, "plan_dump")
    subprocess.run([cxx, "-std=c++17", "-O2", "-I", os.path.join(src, "src"),
                    "-I", os.path.join(ROOT, "software", "include"),
                    os.path.join(src, "tests", "plan_dump.cpp"),
                    os.path.join(src, "src", "TuningPlan.cpp"), "-o", out], check=True)
    return out


def py_row(p):
    lo = p["lo"]
    on = lo["enabled"]
    regs = lo["regs"] if on else [0] * 6
    common = [lo["freq_hz"] if on else 0.0, lo["r_div"], lo["n"], lo["out_div"] if on else 0]
    if p["dir"] == "rx":
        if not p["valid"]:
            return [0] * 22
        path = p["path"]
        return ([1, path, p["hf_bpf"], int(p["hf_pre_allowed"]), int(p["wide"]), p["arm"],
                 p["if_sel"], p["side"], p["if_hz"]] + common
                + [p["nco_hz"], p["nco_ftw"], p["image_hz"]] + regs)
    if not p["valid"]:
        return [0] * 23
    return ([1, p["path"], p["pa_band"], p["arm"], int(p["pre_driver"]), p["side"],
             p["offset_hz"]] + common + [int(lo["output_b"]), p["out_mode"], p["nco_hz"],
                                         p["nco_ftw"], p["image_hz"], p["lo_leak_hz"]] + regs)


def test_cpp_matches_python(tmp_path):
    try:
        exe = plan_dump_binary(str(tmp_path))
    except subprocess.CalledProcessError as e:
        pytest.fail(f"plan_dump does not compile: {e}")
    if not exe:
        pytest.skip("no C++ compiler")
    spans = [(1.7e6, 60e6, 0.0), (130e6, 450e6, 0.0), (1230e6, 1720e6, 0.0),
             (2290e6, 2500e6, 0.0), (1550e6, 1610e6, -1234.5), (2295e6, 2460e6, 850.0),
             (0.02e6, 2.0e6, 0.0), (50e6, 130e6, 0.0), (2480e6, 4010e6, 0.0)]
    for d, plan in (("rx", T.plan_rx), ("tx", T.plan_tx)):
        for a, b, ppb in spans:
            step = 0.001e6 if b <= 2e6 else 0.01e6 if b < 100e6 else 0.25e6
            out = subprocess.run([exe, "--ppb", repr(ppb), d, "sweep", repr(a), repr(b),
                                  repr(step)], capture_output=True, text=True, check=True).stdout
            lines = out.strip().splitlines()
            assert lines, "plan_dump printed nothing"
            for line in lines:
                c = line.split(",")
                assert c[0] == d
                f = float(c[1])
                exp = py_row(plan(f, ppb))
                got = c[2:]
                assert len(got) == len(exp), (line, exp)
                for g, e in zip(got, exp):
                    if isinstance(e, float) or "." in g:
                        assert abs(float(g) - e) < 2e-3, (d, f, line, exp)
                    else:
                        assert int(g, 0) == int(e), (d, f, line, exp)


if __name__ == "__main__":
    print("RX image rejection, worst case per arm (target %.0f dB)" % RX_TARGET_DB)
    for arm, (r, f, side, ifr) in sorted(rx_worst().items()):
        print(f"  RF{arm}: {r:5.1f} dB at {f / 1e6:8.2f} MHz, side "
              f"{'low' if side == 1 else 'high'}, IF {ifr / 1e6:.2f} MHz")
    print("TX: sideband suppression (IQ: 45 dB cal + filter; mixer: filter), LO leakage")
    for arm, (sb, f, lo, flo) in sorted(tx_worst().items()):
        print(f"  RF{arm}: sideband {sb:5.1f} dB at {f / 1e6:.2f} MHz, "
              f"LO {lo:5.1f} dB at {flo / 1e6:.2f} MHz")
