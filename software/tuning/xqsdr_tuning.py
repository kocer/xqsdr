#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""xqsdr tuning plan: reference implementation (PROTOCOL.md section 9).

For an RX or TX frequency the planner selects the path (HF direct or
wideband converter), the filter (HF band-pass, sub-band arm, PA filter), the
LO side, the IF or baseband offset, the MAX2871 integer-N setting with its
register words, and the NCO of the DDC / DUC.

software/soapy-xqsdr/src/TuningPlan.cpp is the same algorithm in C++. The
test (test_tuning.py) compares both over a sweep. Change both together.

Usage:
    python3 xqsdr_tuning.py rx 145.8e6
    python3 xqsdr_tuning.py tx 2400.25e6

Sources of the rules:
  - Arms, bands, IF per arm, forced LO sides: calc/wb_filters.py ARMS_RX,
    ARMS_TX, LC_DESIGNS (lo_side), wb_filters.json lo_side_centre and
    tx_bank RF8 image table (best side low).
  - IF windows: firmware/NOTES.md 3.2 (IF 60 path 50-70 MHz; IF 140 path
    130-150 MHz; the 1525-1635 MHz arm 140-150 MHz, wb_filters.py).
  - TX IQ baseband offset 5-50 MHz: calc/lo_loop.py; the largest offset
    gives the most filter rejection of the sideband and the LO
    (wb_filters.json tx_iq).
  - MAX2871: data sheet 19-7106 rev 4 tables 3-8; R = 2..5, N <= 150
    (firmware/NOTES.md 3.1); CP rule calc/lo_loop.py.
  - HF filters: calc/hf_filters.py (RX band-pass), calc/pa_lpf.py (PA LPF,
    code k = k-th filter, 74HC237 output Yk, hardware/pa/gen_05_lpf.py).
  - LW/MW arm (HF_BPF code 7, user decision 2026-12-11): 40 kHz - 1.71 MHz
    (JJY 40 kHz, MSF 60 kHz, DCF77 77.5 kHz, 2200 m, LW, NDB, 630 m, MW).
    The arm bypasses the PE4312 and the preamp in hardware (sheet 03):
    HF_ATT and HF_PRE have no effect, the software keeps HF_PRE = 0
    (PHA-13LN+ is specified from 1 MHz, firmware/NOTES.md).
  - Wide RX path (WBRX_WIDE = 1, sheet 06, calc/wb_wide.py): 54 MHz - 4 GHz
    outside the sub-band arms. No image filter: the image (f -+ 2 IF) is in
    the pass band; the software removes images and IF feed-through with two
    LO settings (dual-LO scan, firmware/NOTES.md 3.12). IF rule: below
    100 MHz IF 140 with high-side LO (the IF 60 band-pass 45-75 MHz would
    hold the wanted signal itself, and the low-side LO is below the
    MAX2871 range); from 100 MHz IF 60 with low-side LO (100-170 MHz: the
    image f - 120 MHz is below 50 MHz, in the stop band of the high-pass).
"""
import math
import sys

M = 1e6
ADC_FS = 80e6
DAC_FS = 160e6
F_REF = 160e6
R_SET = (2, 3, 4, 5)
# Loop filter limit (calc/lo_loop.py, review round 3 m8): N <= 150. N = 187.5
# (R = 5, VCO 6 GHz) gives a phase margin of only 37 deg with the fixed loop
# filter; N <= 150 keeps it >= 40 deg (KVCO 60-140 MHz/V).
N_LOOP_MAX = 150
VCO_MIN, VCO_MAX = 3000e6, 6000e6
DIVS = (1, 2, 4, 8, 16, 32, 64, 128)
N_MIN, N_MAX = 16, 65535

# RX path / TX path codes (xqsdr_protocol.h)
RX_HF, RX_WB = 0, 1
TX_NONE, TX_HF, TX_WB_MIX, TX_WB_IQ = 0, 1, 2, 3
TX_HF_MIN = 1.8e6          # HF transmit starts at 160 m (the LW/MW arm is RX only)
OUT_REAL, OUT_COMPLEX = 1, 2
SIDE_NONE, SIDE_LOW, SIDE_HIGH = 0, 1, 2

HF_MIN, HF_MAX = 40e3, 54e6
# Wide RX path (sheet 06 PE42420 pair around the sub-band bank)
WIDE_MIN, WIDE_MAX = 54e6, 4000e6
WIDE_IF140_BELOW = 100e6

# HF RX band-pass bank (calc/hf_filters.py), code = relay K30k
HF_BPF = [(1, 1.8e6, 2.0e6), (2, 3.5e6, 4.0e6), (3, 5.25e6, 7.3e6),
          (4, 10.1e6, 14.35e6), (5, 18.0e6, 29.7e6), (6, 50e6, 54e6),
          (7, 40e3, 1.71e6)]
HF_LWMW = 7               # LW/MW arm: PE4312 and preamp bypassed in hardware
# PA LPF bank (calc/pa_lpf.py BANDS), code = filter index + 1
PA_BANDS = [(1, 1.8e6, 2.0e6), (2, 3.5e6, 4.0e6), (3, 5.25e6, 7.3e6),
            (4, 10.1e6, 14.35e6), (5, 18.068e6, 21.45e6), (6, 24.89e6, 29.7e6),
            (7, 50e6, 54e6)]

# IF windows: (min, max, preferred centre, register value WBRX_IF).
# IF 140 (review round 3, firmware/NOTES.md 3.2, calc/lo_loop.py): 130-150
# MHz, 5 MHz inside the 125-155 MHz band-pass edges for a 10 MHz channel
# (the window was 130-155 MHz: a centre at 155 MHz put half of the channel
# outside the band-pass). RF3 (1525-1635 MHz) starts at 140 MHz (side map
# below: 48.9 dB image rejection at IF 125 MHz). Coverage of all three IF
# 140 arms stays 100 % (N <= 150 included).
IF_WIN = {60: (50e6, 70e6, 60e6, 0), 140: (130e6, 150e6, 140e6, 1)}

# LO side: +1 = LO below the RF (low side), -1 = LO above the RF (high side).
LOW, HIGH = 1, -1

# RX arms: arm -> (lo, hi, IF key, side map). The side map is a list of
# (from frequency, side, lowest IF or None); the last entry with "from" <= f
# applies. The lowest IF narrows the IF window to [lowest IF, window max].
# - RF3, RF4, RF5 low, RF8 high: calc/wb_filters.py (LC_DESIGNS, ARMS_RX).
# - RF7 low: wb_filters.json image table (best side low over the band).
# - SAW arms RF1, RF2, RF6: side and lowest IF with the largest worst-case
#   image rejection over the remaining IF window, from rf_tables.json (bank
#   model of calc/wb_filters.py, leak paths through the other arms
#   included). The simple rule "image farther outside the arm" is wrong for
#   RF2 and RF6: their images fall into the RF1 / RF4 arms, which leak
#   through the switch isolation. The SAW model is the data sheet guarantee
#   in steps, so the break points are model artifacts: replace them with
#   measured values after the first board. test_tuning.py checks the result.
RX_ARMS = {
    1: (2300e6, 2400e6, 60, [(0.0, LOW, None), (2311.25e6, HIGH, 58e6),
                             (2319.25e6, HIGH, 54e6), (2327.25e6, HIGH, None)]),
    2: (2400e6, 2483.5e6, 60, [(0.0, HIGH, 58e6), (2402.25e6, HIGH, 54e6),
                               (2410.25e6, HIGH, None), (2440.25e6, LOW, None),
                               (2470e6, LOW, 54e6), (2478e6, LOW, 58e6)]),
    3: (1525e6, 1635e6, 140, [(0.0, LOW, 140e6)]),
    4: (1670e6, 1710e6, 140, [(0.0, LOW, None)]),
    5: (1240e6, 1300e6, 140, [(0.0, LOW, None)]),
    6: (1559.1e6, 1605.9e6, 60, [(0.0, LOW, None), (1567.1e6, LOW, 54e6),
                                 (1572.1e6, LOW, 58e6), (1603.1e6, HIGH, 54e6),
                                 (1605.1e6, HIGH, None)]),
    7: (430e6, 440e6, 60, [(0.0, LOW, None)]),
    8: (135e6, 148e6, 60, [(0.0, HIGH, None)]),
}
# Arm priority where arms overlap (lower first): the GNSS SAW arm RF6
# before the LC arm RF3 (wb_filters.py ARMS_RX RF6 reason).
RX_ARM_PRIORITY = {6: 0}

# TX arms: arm -> (lo, hi, source, pre-driver, side map). None = distance
# rule (the sideband image farther outside the arm pass band; this gives
# the high-side LO for the QO-100 uplink 2400.0-2400.5 MHz,
# firmware/NOTES.md 3.4). RF2 and RF7 low: more sideband rejection over the
# whole arm (rf_tables.json, test_tuning.py). RF8 low:
# wb_filters.json tx_bank RF8 (best side low).
TX_ARMS = {
    1: (2300e6, 2400.5e6, "iq", True, None),
    2: (2401e6, 2450e6, "iq", True, [(0.0, LOW, None)]),
    5: (1240e6, 1300e6, "iq", True, None),
    7: (430e6, 440e6, "iq", False, [(0.0, LOW, None)]),
    8: (144e6, 146e6, "mix", True, [(0.0, LOW, None)]),
}
TX_MIX_IF = (50e6, 70e6, 60e6)        # IF_TX band-pass 50-70 MHz
TX_IQ_OFFSET = (5e6, 50e6, 50e6)      # baseband offset window, preferred


def rhalf(x):
    """Round half up (identical in the C++ port: std::floor(x + 0.5))."""
    return math.floor(x + 0.5)


def fold(x, fs):
    """Signed alias of x in [-fs/2, fs/2]; the sign keeps the orientation."""
    return x - rhalf(x / fs) * fs


def ftw(f, fs):
    v = int(rhalf(f / fs * 4294967296.0))
    v = max(-2147483648, min(2147483647, v))
    return v


# ---------------------------------------------------------------- MAX2871
def max2871_registers(r_div, n, out_div, output_b):
    """Register words R0..R5 (index = register address), integer-N mode,
    fundamental feedback. Data sheet 19-7106 rev 4, tables 3-8."""
    pfd = F_REF / r_div
    diva = DIVS.index(out_div)
    cp = max(0, min(15, int(rhalf(16.0 * n / 60.0)) - 1))
    bs = max(1, min(1023, int(rhalf(pfd / 50e3))))
    cdiv = max(1, min(4095, int(rhalf(pfd / 100e3))))
    lds = 1 if pfd > 32e6 else 0
    r0 = (1 << 31) | (n << 15) | 0                      # INT = 1, FRAC = 0
    r1 = (1 << 15) | (4095 << 3) | 1                    # CPL 0, P = 1, M = 4095
    r2 = ((lds << 31) | (0b110 << 26) | (r_div << 14) | (cp << 9)
          | (1 << 8) | (1 << 7) | (1 << 6) | 2)         # MUX digital LD, LDF, LDP, PDP
    r3 = (1 << 24) | (cdiv << 3) | 3                    # VAS_TEMP = 1
    out = ((1 << 8) | (3 << 6)) if output_b else ((1 << 5) | (3 << 3))
    r4 = ((0b011 << 29) | (((bs >> 8) & 3) << 24) | (1 << 23) | (diva << 20)
          | ((bs & 0xFF) << 12) | (1 << 10) | out | 4)  # FB = 1, MTLD = 1, +5 dBm
    r5 = (0b11 << 29) | (1 << 24) | (0b01 << 22) | 5    # VAS_DLY 11, F01, LD = DLD
    return [r0, r1, r2, r3, r4, r5]


def lo_candidates(lo_min, lo_max):
    """All integer-N LO settings with lo_min <= f_LO <= lo_max."""
    out = []
    for r in R_SET:
        pfd = F_REF / r
        for div in DIVS:
            n_lo = max(math.ceil(lo_min * div / pfd - 1e-9), math.ceil(VCO_MIN / pfd - 1e-9), N_MIN)
            n_hi = min(math.floor(lo_max * div / pfd + 1e-9), math.floor(VCO_MAX / pfd + 1e-9), N_MAX,
                       N_LOOP_MAX)
            for n in range(n_lo, n_hi + 1):
                out.append((r, div, n, n * pfd / div))
    return out


def lo_setting(r, div, n, output_b=False):
    pfd = F_REF / r
    return {"enabled": True, "freq_hz": n * pfd / div, "vco_hz": n * pfd, "pfd_hz": pfd,
            "r_div": r, "n": n, "out_div": div, "output_b": output_b,
            "regs": max2871_registers(r, n, div, output_b)}


LO_OFF = {"enabled": False, "freq_hz": 0.0, "vco_hz": 0.0, "pfd_hz": 0.0, "r_div": 0,
          "n": 0, "out_div": 1, "output_b": False, "regs": [0] * 6}


def pick_lo(f, sign, win_min, win_max, centre, prefer_offset=False):
    """LO on the integer-N grid with offset = sign * (f - LO) in the window.
    sign +1: LO below f; -1: LO above f.
    Preference (RX): lowest R (highest PFD, lowest in-band phase noise),
    then the offset nearest to the centre (1 Hz resolution), then the
    smallest divider, then the smallest N.
    prefer_offset (TX IQ): the offset nearest to the centre first (1 MHz
    resolution), then lowest R: the offset sets the sideband and LO
    rejection of the filter."""
    if sign > 0:
        lo_min, lo_max = f - win_max, f - win_min
    else:
        lo_min, lo_max = f + win_min, f + win_max
    best = None
    for r, div, n, lo in lo_candidates(lo_min, lo_max):
        off = sign * (f - lo)
        if not (win_min - 1e-6 <= off <= win_max + 1e-6):
            continue
        if prefer_offset:
            key = (int(rhalf(abs(off - centre) / 1e6)), r, div, n)
        else:
            key = (r, int(rhalf(abs(off - centre))), div, n)
        if best is None or key < best[0]:
            best = (key, r, div, n, lo, off)
    return None if best is None else best[1:]


def map_side(side_map, f):
    """(side, lowest IF or None) of the map entry for f."""
    side, if_min = side_map[0][1], side_map[0][2]
    for f0, sd, im in side_map:
        if f >= f0:
            side, if_min = sd, im
    return side, if_min


def image_side(f, lo, hi, offset):
    """Side that puts the image (f -+ 2 offset) farther outside [lo, hi].
    Returns +1 (LO below f, image below) or -1 (LO above f, image above).
    Tie: +1."""
    d_low = lo - (f - 2 * offset)
    d_high = (f + 2 * offset) - hi
    return 1 if d_low >= d_high else -1


def _base(direction, f):
    p = {"dir": direction, "rf_hz": f, "valid": False, "error": "", "warnings": [],
         "lo": dict(LO_OFF), "side": SIDE_NONE, "nco_hz": 0.0, "nco_ftw": 0,
         "image_hz": 0.0, "arm": 0}
    return p


def _rx_base(p):
    p.update(path=-1, hf_bpf=0, if_sel=0, if_hz=0.0, adc_channel=0, wide=False,
             hf_pre_allowed=True)
    return p


# ---------------------------------------------------------------- RX
def rx_ranges():
    r = [(HF_MIN, HF_MAX)]
    spans = sorted([(a[0], a[1]) for a in RX_ARMS.values()] + [(WIDE_MIN, WIDE_MAX)])
    for a, b in spans:
        if r and a <= r[-1][1]:
            r[-1] = (r[-1][0], max(r[-1][1], b))
        else:
            r.append((a, b))
    return r


def plan_rx(f_in, xo_ppb=0.0):
    f = f_in / (1.0 + xo_ppb * 1e-9)
    p = _rx_base(_base("rx", f_in))
    if HF_MIN <= f <= HF_MAX:
        p["path"] = RX_HF
        p["adc_channel"] = 0
        for code, a, b in HF_BPF:
            if a <= f <= b:
                p["hf_bpf"] = code
                break
        nco = fold(f, ADC_FS)
        p["nco_hz"] = nco
        p["nco_ftw"] = ftw(nco, ADC_FS)
        if p["hf_bpf"] == HF_LWMW:
            p["hf_pre_allowed"] = False
            p["warnings"].append("LW/MW arm: preamp off, PE4312 bypassed (HF_ATT has no effect)")
        if p["hf_bpf"] == 0 and f > ADC_FS - HF_MAX:
            p["warnings"].append("alias: 80 MHz - f is in the pass band (bypass, no band filter)")
        if abs(nco) > 0.95 * ADC_FS / 2:
            p["warnings"].append("near fs/2 of the ADC")
        p["valid"] = True
        return p
    cands = [a for a, v in RX_ARMS.items() if v[0] <= f <= v[1]]
    if not cands:
        if WIDE_MIN < f <= WIDE_MAX:
            return plan_rx_wide(p, f)
        p["error"] = "frequency not in a supported RX band"
        return p
    arm = min(cands, key=lambda a: (RX_ARM_PRIORITY.get(a, 1),
                                    -min(f - RX_ARMS[a][0], RX_ARMS[a][1] - f), a))
    lo_b, hi_b, ifk, side_map = RX_ARMS[arm]
    w_min, w_max, centre, if_sel = IF_WIN[ifk]
    s0, if_min = map_side(side_map, f)
    tries = []
    if if_min is not None:
        tries.append((s0, if_min, w_max, 0.5 * (if_min + w_max)))
    tries.append((s0, w_min, w_max, centre))
    if len(side_map) > 1:
        tries.append((-s0, w_min, w_max, centre))
    sel = None
    for k, (s, a, b, c) in enumerate(tries):
        sel = pick_lo(f, s, a, b, c)
        if sel:
            if s != s0:
                p["warnings"].append("preferred LO side not available: less image rejection")
            break
    if sel is None:
        p["error"] = "no integer-N LO with the IF in its window"
        return p
    r, div, n, lo, ifr = sel
    p.update(path=RX_WB, arm=arm, if_sel=if_sel, if_hz=ifr, adc_channel=1,
             side=SIDE_LOW if s > 0 else SIDE_HIGH, lo=lo_setting(r, div, n, False),
             image_hz=f - s * 2 * ifr)
    nco = fold(s * ifr, ADC_FS)
    p["nco_hz"] = nco
    p["nco_ftw"] = ftw(nco, ADC_FS)
    p["valid"] = True
    return p


def plan_rx_wide(p, f):
    """Wide path (no sub-band arm): IF rule in the module docstring."""
    ifk0, s0 = (140, HIGH) if f < WIDE_IF140_BELOW else (60, LOW)
    # Fallbacks: the integer-N grid has gaps (for example 3118.5 MHz has no
    # LO for IF 50-70 MHz on either side): other side, then the other IF.
    sel = None
    for ifk, s in ((ifk0, s0), (ifk0, -s0), (200 - ifk0, s0), (200 - ifk0, -s0)):
        w_min, w_max, centre, if_sel = IF_WIN[ifk]
        sel = pick_lo(f, s, w_min, w_max, centre)
        if sel is not None:
            break
    if sel is None:
        p["error"] = "no integer-N LO with the IF in its window"
        return p
    if (ifk, s) != (ifk0, s0):
        p["warnings"].append("preferred IF or LO side not available")
    r, div, n, lo, ifr = sel
    p.update(path=RX_WB, arm=0, wide=True, if_sel=if_sel, if_hz=ifr, adc_channel=1,
             side=SIDE_LOW if s > 0 else SIDE_HIGH, lo=lo_setting(r, div, n, False),
             image_hz=f - s * 2 * ifr)
    p["warnings"].append("wide path: low image rejection (use a dual-LO scan)")
    nco = fold(s * ifr, ADC_FS)
    p["nco_hz"] = nco
    p["nco_ftw"] = ftw(nco, ADC_FS)
    p["valid"] = True
    return p


# ---------------------------------------------------------------- TX
def tx_ranges():
    r = [(TX_HF_MIN, HF_MAX)]
    for a, b in sorted((v[0], v[1]) for v in TX_ARMS.values()):
        if r and a <= r[-1][1]:
            r[-1] = (r[-1][0], max(r[-1][1], b))
        else:
            r.append((a, b))
    return r


def plan_tx(f_in, xo_ppb=0.0):
    f = f_in / (1.0 + xo_ppb * 1e-9)
    p = _base("tx", f_in)
    p.update(path=TX_NONE, pa_band=0, pre_driver=False, offset_hz=0.0, out_mode=0,
             lo_leak_hz=0.0)
    if TX_HF_MIN <= f <= HF_MAX:
        p.update(path=TX_HF, out_mode=OUT_REAL, offset_hz=f)
        for code, a, b in PA_BANDS:
            if a <= f <= b:
                p["pa_band"] = code
                break
        if p["pa_band"] == 0:
            p["warnings"].append("no PA filter for this frequency: main board output only")
        p["nco_hz"] = f
        p["nco_ftw"] = ftw(f, DAC_FS)
        p["valid"] = True
        return p
    cands = [a for a, v in TX_ARMS.items() if v[0] <= f <= v[1]]
    if not cands:
        p["error"] = "frequency not in a supported TX band"
        return p
    arm = min(cands, key=lambda a: (-min(f - TX_ARMS[a][0], TX_ARMS[a][1] - f), a))
    lo_b, hi_b, src, pre, side_map = TX_ARMS[arm]
    if src == "mix":
        w_min, w_max, centre = TX_MIX_IF
        s = map_side(side_map, f)[0]
        sel = pick_lo(f, s, w_min, w_max, centre)
        if sel is None:
            p["error"] = "no integer-N LO with the TX IF in its window"
            return p
        r, div, n, lo, off = sel
        p.update(path=TX_WB_MIX, out_mode=OUT_REAL, lo=lo_setting(r, div, n, False))
    else:
        w_min, w_max, centre = TX_IQ_OFFSET
        s0 = map_side(side_map, f)[0] if side_map else image_side(f, lo_b, hi_b, centre)
        sel = None
        for s in (s0, -s0):
            sel = pick_lo(f, s, w_min, w_max, centre, prefer_offset=True)
            if sel:
                break
        if sel is None:
            p["error"] = "no integer-N LO with the baseband offset in its window"
            return p
        r, div, n, lo, off = sel
        p.update(path=TX_WB_IQ, out_mode=OUT_COMPLEX, lo=lo_setting(r, div, n, True))
    nco = s * off                  # RF = LO + nco
    p.update(arm=arm, pre_driver=pre, side=SIDE_LOW if s > 0 else SIDE_HIGH,
             offset_hz=off, nco_hz=nco, nco_ftw=ftw(nco, DAC_FS),
             image_hz=f - 2 * nco, lo_leak_hz=lo, valid=True)
    return p


def _show(p):
    lo = p["lo"]
    print(f"{p['dir']} {p['rf_hz'] / M:.6f} MHz valid={p['valid']} {p['error']}")
    for k in ("path", "hf_bpf", "wide", "hf_pre_allowed", "pa_band", "arm", "if_sel", "side",
              "if_hz", "offset_hz",
              "nco_hz", "nco_ftw", "image_hz", "lo_leak_hz", "out_mode", "pre_driver"):
        if k in p:
            print(f"  {k:10s} {p[k]}")
    if lo["enabled"]:
        print(f"  LO {lo['freq_hz'] / M:.6f} MHz VCO {lo['vco_hz'] / M:.3f} R {lo['r_div']} "
              f"N {lo['n']} DIVA {lo['out_div']} out {'B' if lo['output_b'] else 'A'}")
        print("  regs R0..R5 " + " ".join(f"{x:08X}" for x in lo["regs"]))
    for w in p["warnings"]:
        print("  WARNING", w)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("rx", "tx"):
        print(__doc__.split("Usage:")[1].split("Sources")[0])
        sys.exit(2)
    fr = float(sys.argv[2])
    _show(plan_rx(fr) if sys.argv[1] == "rx" else plan_tx(fr))
