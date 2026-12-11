#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Wideband sub-band filters (sheets 06_wb_rx and 07_wb_tx): design, part
choice, Monte Carlo and the cascaded image rejection of the complete bank.

Usage:
    python3 wb_filters.py            design + bank analysis, writes wb_filters.json
    python3 wb_filters.py --quick    fewer Monte Carlo runs
    python3 wb_filters.py --cascade-only   RX cascade and mixer overdrive only

The schematic generators read wb_filters.json. Do not copy values by hand.

Method
------
1. Each sub-band arm is a SAW pair or a lumped LC ladder. The choice per band
   is in ARMS_RX / ARMS_TX with the reason.
2. LC ladders: coupled-resonator start values (Chebyshev, top-C coupling,
   optional series-LC traps at the two image bands), differential evolution
   with real part models, inductors snapped to stocked values, capacitors
   optimised again and snapped (CANDIDATES: several variants per band, the
   best part-tolerance Monte Carlo result is used). Part models:
     - Murata LQW15AN_80 (0402) and LQW18AN_80 (0603) wire-wound inductors:
       reference specifications (JLC file API, rev. on 2026-12-10):
       L, Q min at 250 MHz, DCR max, SRF min. The ac resistance rises with
       f^0.6 from the Q-min point (Q rises with f^0.4). Coilcraft 0402CS
       catalogue points (11 nH: Q 52 at 0.9 GHz, 78 at 1.7 GHz) are about
       10 % above this model, so the model is conservative. Cp from SRF min.
     - Murata LQW2UAS (1008): parts.py model (repository).
     - Murata GJM1555C1H (0402 C0G, high Q): ESR 0.15 ohm, ESL 0.35 nH,
       tolerance W = +-0.05 pF below 10 pF, F/G (1-2 %) above.
     - PCB: 0.06 pF pad capacitance on each node, 0.2 nH via inductance in
       each shunt branch (two 0.3 mm vias to the L2 ground plane).
   Monte Carlo: L +-2 % (G grade), C tolerance, inductor Q x0.8..1.2,
   pad 0.03..0.12 pF, via 0.1..0.35 nH, ESL x0.8..1.2.
3. SAW arms: the model is the data sheet guarantee (minimum attenuation per
   segment, maximum insertion loss), not the typical curve. Two SAW parts in
   series give the sum in dB (the shunt matching inductors make each port
   near 50 ohm; a 1 dB mismatch allowance per junction is added to the loss).
4. Bank: SKY13418 measured 9-port S-parameters (Skyworks SKY13418_SParam_25C,
   median, Vdd 3.0 V, Vctl 1.8 V, downloaded into CACHE on first use). The
   wanted path is ANT->RFk (on) for both switches. Each other arm j adds a
   leak path ANT->RFj (off) * arm_j * RFj->ANT (off). The leak paths add in
   magnitude (worst case, phase not known).
5. Image: low-side LO (image = f - 2 IF) or high-side LO (image = f + 2 IF).
   For each frequency the software selects the side with more rejection. The
   rejection includes the gain slope of the LNAs (PGA-103+ data sheet table).

Why not printed filters: on the JLCPCB FR-4 stack-up (Df about 0.02, 0.1-0.2
mm prepreg to the reference plane) a microstrip resonator has Q of about
25-50 at 1.3-1.7 GHz, below the 0603 wire-wound inductors (Q about 65-90).
No high-Q substrate is available in the one fabrication run.

Result (see wb_filters.json; DECISIONS.md 14 dual IF):
- SAW arms (IF 60): B40 pair 49 dB, WLAN pair 66 dB, GNSS pair 60 dB worst
  case (data sheet guarantees). VHF/UHF LC arms (IF 60): 145 MHz > 90 dB,
  435 MHz 61 dB (low-side LO).
- 1240-1300, 1525-1635, 1670-1710 MHz at IF 140 MHz, low-side LO, high-pass
  with traps + low-pass ("hplp"): element values of several pF / nH, loss
  3.3-3.6 dB (Monte Carlo worst 5.1-5.4 dB). Arm image rejection, Monte
  Carlo worst case on part tolerance, IF window 140-155 MHz: 69 / 50 / 57
  dB; with the full window 125-155 MHz: 53 / 39 / 57 dB (1525-1635 MHz at
  its top edge). Rule for the software: in the 1525-1635 MHz band keep the
  IF at 140-150 MHz (firmware/NOTES.md 3.2; 155 MHz was the band-pass edge). 100-200 MHz (VHF at the IF): 62-67 dB.
- The pad capacitance and via inductance are layout values (same on every
  board): check them with an EM extraction before the order.
"""
import json, math, os, sys, urllib.request, zipfile, io, hashlib
import numpy as np
from scipy.optimize import minimize

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CACHE = os.environ.get("XQSDR_CACHE", "/var/tmp/xqsdr-build/vendor")
M = 1e6
QUICK = "--quick" in sys.argv

# ======================================================================
# Part data
# ======================================================================
# Murata LQW15AN_80 (0402), reference specification: L nH, Q min @250 MHz,
# DCR max ohm, SRF min GHz, LCSC code. G grade (+-2 %) values with JLC
# stock >= 200 on 2026-12-10 (jlcparts catalogue).
LQW15AN80 = [
    (2.4, 30, 0.022, 15.5, "C412266"),
    (2.5, 30, 0.03, 15.5, "C412267"),
    (2.6, 30, 0.035, 14.5, "C412268"),
    (2.7, 28, 0.047, 14, "C412269"),
    (2.8, 27, 0.047, 13.5, "C412270"),
    (2.9, 25, 0.047, 12.5, "C412271"),
    (3.3, 30, 0.03, 14, "C412273"),
    (3.5, 30, 0.03, 10, "C412275"),
    (3.6, 30, 0.03, 10, "C412276"),
    (3.7, 35, 0.03, 10, "C412277"),
    (3.8, 35, 0.03, 10, "C412278"),
    (3.9, 35, 0.03, 10, "C412279"),
    (4, 30, 0.03, 10, "C412280"),
    (4.1, 30, 0.044, 9.6, "C412281"),
    (4.2, 30, 0.044, 9.6, "C412282"),
    (4.3, 32, 0.044, 9.6, "C412333"),
    (4.6, 32, 0.06, 9.6, "C412336"),
    (4.7, 31, 0.071, 8, "C412337"),
    (4.8, 30, 0.071, 8, "C412338"),
    (5.6, 35, 0.04, 8, "C3223887"),
    (6.7, 30, 0.078, 7, "C6652895"),
    (6.8, 30, 0.068, 7, "C882467"),
    (7.1, 32, 0.069, 7, "C2043904"),
    (7.2, 32, 0.05, 7, "C2044544"),
    (7.3, 32, 0.05, 7, "C2042200"),
    (7.6, 30, 0.05, 7, "C2048575"),
    (7.9, 30, 0.05, 7, "C2046240"),
    (8.2, 32, 0.069, 6.5, "C307610"),
    (8.6, 31, 0.07, 6.5, "C7295868"),
    (8.9, 31, 0.07, 6.5, "C3224011"),
    (9, 30, 0.07, 6.5, "C6652901"),
    (9.1, 32, 0.08, 6.5, "C7216818"),
    (9.8, 34, 0.081, 6, "C6584832"),
    (9.9, 32, 0.081, 6, "C2044471"),
    (10, 31, 0.081, 6, "C3224837"),
    (11, 32, 0.083, 6.2, "C3222850"),
    (12, 30, 0.093, 5.2, "C3223181"),
    (13, 30, 0.093, 5.2, "C1332872"),
    (15, 31, 0.114, 5.5, "C668460"),
    (18, 30, 0.13, 5.2, "C908004"),
    (20, 30, 0.186, 4.5, "C2043868"),
    (22, 30, 0.202, 4.5, "C524641"),
    (23, 29, 0.201, 4.5, "C2044466"),
    (24, 31, 0.212, 4, "C668462"),
    (27, 30, 0.288, 4, "C882469"),
    (30, 30, 0.309, 3.8, "C882468"),
    (33, 30, 0.336, 3.6, "C2043859"),
    (39, 28, 0.456, 3.4, "C269823"),
    (43, 30, 0.516, 3.4, "C2048659"),
    (47, 25, 0.648, 3.2, "C237556"),
]
# Murata LQW18AN_80 (0603): L nH, Q min (250 MHz), DCR, SRF min GHz, LCSC
# code; G grade, JLC stock >= 200 on 2026-12-10.
# 4.3 nH: LQW18AN4N3G80D (C7216857) has 3 parts in JLC stock (COST.md
# section 5, blocks the order). Two stocked replacements were checked with
# the Monte Carlo of this file (review round 3, 2026-12-10):
#   LQW18AN4N3C00D (C113127, 0603, +-0.2 nH = +-4.7 %, Q min 35, SRF 6.0
#     GHz min): image band MC worst case lc_1270 53.3 -> 47.0 dB, lc_1690
#     56.6 -> 45.0 dB (the 4.3 nH are the image traps).
#   LQW15AN4N3G80D (C412333, 0402, +-2 %, Q min 32, DCR 44 mohm, SRF 9.6 GHz
#     min; already on the board, one code less): selected.
# Optional fields 6-8: tolerance (fraction), MPN, size (footprint).
LQW18AN80 = [
    (4.3, 32, 0.044, 9.6, "C412333", 0.02, "LQW15AN4N3G80D", "0402"),
    (4.7, 25, 0.054, 10.4, "C162647"),
    (5.6, 38, 0.04, 6.65, "C909847"),
    (8.4, 38, 0.052, 4.75, "C6890567"),
    (9.1, 38, 0.052, 4.75, "C2049208"),
    (10, 38, 0.052, 4.75, "C668467"),
    (11, 40, 0.052, 4.75, "C2048900"),
    (12, 37, 0.064, 5, "C341691"),
    (15, 38, 0.075, 4.6, "C668468"),
    (17, 40, 0.075, 4.6, "C2048899"),
    (18, 40, 0.075, 4.6, "C1330613"),
    (22, 40, 0.086, 3.45, "C2041527"),
    (23, 40, 0.086, 3.45, "C2049050"),
    (24, 40, 0.086, 3.45, "C2044044"),
    (28, 40, 0.098, 3.6, "C2048875"),
    (33, 40, 0.11, 3.15, "C2050440"),
    (34, 40, 0.15, 3, "C2050436"),
    (36, 37, 0.2, 3, "C6652916"),
    (37, 37, 0.2, 3, "C2050434"),
    (39, 40, 0.16, 3.28, "C2042966"),
    (43, 40, 0.21, 2.78, "C7216842"),
    (44, 40, 0.21, 2.78, "C6890559"),
    (47, 32, 0.23, 2.7, "C524644"),
    (56, 38, 0.26, 2.6, "C3223399"),
    (58, 35, 0.3, 2.4, "C2050377"),
    (68, 37, 0.38, 2.38, "C3224367"),
    (82, 34, 0.5, 2.23, "C2043775"),
    (120, 32, 0.72, 1.65, "C307612"),
    (150, 28, 0.87, 1.58, "C307614"),
    (200, 25, 1.74, 1.35, "C6584846"),
    (210, 27, 1.98, 1.33, "C2048880"),
    (270, 24, 2.42, 1.25, "C668477"),
    (330, 25, 3.84, 1.1, "C440245"),
    (360, 25, 3.98, 1.05, "C2044012"),
    (390, 25, 4.23, 1.1, "C2048862"),
]


class Ind:
    """Wire-wound chip inductor: (R(f) + jwL) parallel Cp."""

    def __init__(self, table, name):
        self.t = sorted(table)
        self.name = name
        self.values = [r[0] * 1e-9 for r in self.t]

    def row(self, L):
        Ln = L * 1e9
        best = min(self.t, key=lambda r: abs(math.log(r[0] / Ln)))
        return best

    def lcsc(self, L):
        return self.row(L)[4]

    def tol(self, L):
        """Tolerance (fraction) of the stocked part: G grade +-2 % unless
        the row gives another value."""
        r = self.row(L)
        return r[5] if len(r) > 5 else 0.02

    def mpn(self, L):
        r = self.row(L)
        if len(r) > 6:
            return r[6]
        Ln = r[0]
        if Ln < 10:
            code = f"{int(Ln)}N{int(round(10 * (Ln - int(Ln))))}"
        elif Ln < 100:
            code = f"{int(round(Ln))}N"
        else:
            code = f"R{int(round(Ln)) // 10:02d}"
        fam = "LQW15AN" if self.name == "LQW15AN80" else "LQW18AN"
        return f"{fam}{code}G80D"

    def size(self, L=None):
        if L is not None and len(self.row(L)) > 7:
            return self.row(L)[7]
        return "0402" if self.name == "LQW15AN80" else "0603"

    def z(self, L, w, qs=1.0):
        Ln, qmin, dcr, srf = self.row(L)[:4]
        f = w / (2 * math.pi)
        r250 = 2 * math.pi * 250e6 * L / qmin
        R = dcr + max(r250 - dcr, 0.0) * (np.maximum(f, 1e6) / 250e6) ** 0.6
        R = R / qs
        cp = 1 / ((2 * math.pi * srf * 1e9) ** 2 * L)
        zl = R + 1j * w * L
        zc = 1 / (1j * w * cp)
        return zl * zc / (zl + zc)

    def q(self, L, f):
        w = 2 * math.pi * np.asarray(f, float)
        z = self.z(L, w)
        return z.imag / z.real


class Ind1008:
    """Murata LQW2UAS (1008) from parts.py (repository model)."""

    def __init__(self):
        from parts import FAMILIES, stock_values
        self.F = FAMILIES["LQW2UAS"]
        self.values = stock_values("LQW2UAS")
        self.name = "LQW2UAS"

    def z(self, L, w, qs=1.0):
        return self.F.z(L, w, 1.0 / qs)

    def _key(self, L):
        from parts import JLC_L
        k = min((k for k in JLC_L if k[0] == "LQW2UAS"),
                key=lambda k: abs(math.log(k[1] * 1e-9 / L)))
        return JLC_L[k]

    def lcsc(self, L):
        return self._key(L)[1]

    def mpn(self, L):
        return self._key(L)[0]

    def size(self):
        return "1008"

    def tol(self, L):
        from parts import l_tol
        return l_tol("LQW2UAS", L * 1e9)


IND = {"LQW15AN80": Ind(LQW15AN80, "LQW15AN80"),
       "LQW18AN80": Ind(LQW18AN80, "LQW18AN80")}
try:
    IND["LQW2UAS"] = Ind1008()
except Exception as e:  # parts.py is shared; report and continue
    print("note: LQW2UAS model not available:", e)

CAP_ESR, CAP_ESL = 0.15, 0.35e-9
PAD_C, VIA_L = 0.06e-12, 0.2e-9

# GJM1555C1H (0402 C0G high-Q) values with JLC stock >= 1000 on 2026-12-10,
# W (+-0.05 pF) or B (+-0.1 pF) below 10 pF, F/G above. From the jlcparts
# catalogue: value pF -> (MPN, LCSC, tolerance F).
GJM = {
    0.1: ("GJM1555C1HR10WB01D", "C161338", 0.05e-12),
    0.2: ("GJM1555C1HR20WB01D", "C76908", 0.05e-12),
    0.3: ("GJM1555C1HR30WB01D", "C76909", 0.05e-12),
    0.4: ("GJM1555C1HR40WB01D", "C88900", 0.05e-12),
    0.5: ("GJM1555C1HR50WB01D", "C76912", 0.05e-12),
    0.6: ("GJM1555C1HR60WB01D", "C88901", 0.05e-12),
    0.7: ("GJM1555C1HR70WB01D", "C397301", 0.05e-12),
    0.8: ("GJM1555C1HR80WB01D", "C88902", 0.05e-12),
    0.9: ("GJM1555C1HR90WB01D", "C161350", 0.05e-12),
    1.0: ("GJM1555C1H1R0WB01D", "C72134", 0.05e-12),
    1.1: ("GJM1555C1H1R1WB01D", "C88879", 0.05e-12),
    1.2: ("GJM1555C1H1R2WB01D", "C76899", 0.05e-12),
    1.3: ("GJM1555C1H1R3BB01D", "C161309", 0.1e-12),
    1.4: ("GJM1555C1H1R4WB01D", "C2181496", 0.05e-12),
    1.5: ("GJM1555C1H1R5WB01D", "C76901", 0.05e-12),
    1.6: ("GJM1555C1H1R6WB01D", "C88881", 0.05e-12),
    1.7: ("GJM1555C1H1R7WB01D", "C471379", 0.05e-12),
    1.8: ("GJM1555C1H1R8BB01D", "C76902", 0.1e-12),
    1.9: ("GJM1555C1H1R9WB01D", "C524559", 0.05e-12),
    # 2.0 pF: the W grade (C88885) has 3 parts in JLC stock (COST.md
    # section 5); B grade +-0.1 pF (C161316, 231,584 in stock, 2026-12-10).
    2.0: ("GJM1555C1H2R0BB01D", "C161316", 0.1e-12),
    2.1: ("GJM1555C1H2R1WB01D", "C2220990", 0.05e-12),
    2.2: ("GJM1555C1H2R2BB01D", "C88886", 0.1e-12),
    2.3: ("GJM1555C1H2R3WB01D", "C2220993", 0.05e-12),
    2.4: ("GJM1555C1H2R4WB01D", "C88889", 0.05e-12),
    2.5: ("GJM1555C1H2R5WB01D", "C2169634", 0.05e-12),
    2.6: ("GJM1555C1H2R6CB01D", "C907950", 0.25e-12),
    2.7: ("GJM1555C1H2R7WB01D", "C88890", 0.05e-12),
    2.8: ("GJM1555C1H2R8WB01D", "C527604", 0.05e-12),
    2.9: ("GJM1555C1H2R9WB01D", "C2220838", 0.05e-12),
    3.0: ("GJM1555C1H3R0BB01D", "C88891", 0.1e-12),
    3.1: ("GJM1555C1H3R1WB01D", "C2220915", 0.05e-12),
    3.3: ("GJM1555C1H3R3WB01D", "C88892", 0.05e-12),
    3.4: ("GJM1555C1H3R4WB01D", "C2220890", 0.05e-12),
    3.5: ("GJM1555C1H3R5WB01D", "C2220904", 0.05e-12),
    3.6: ("GJM1555C1H3R6WB01D", "C161321", 0.05e-12),
    3.7: ("GJM1555C1H3R7WB01D", "C2220873", 0.05e-12),
    3.8: ("GJM1555C1H3R8WB01D", "C2220864", 0.05e-12),
    3.9: ("GJM1555C1H3R9BB01D", "C76907", 0.1e-12),
    4.0: ("GJM1555C1H4R0WB01D", "C883563", 0.05e-12),
    4.1: ("GJM1555C1H4R1WB01D", "C2220852", 0.05e-12),
    4.3: ("GJM1555C1H4R3BB01D", "C426034", 0.1e-12),
    4.7: ("GJM1555C1H4R7WB01D", "C88894", 0.05e-12),
    5.1: ("GJM1555C1H5R1WB01D", "C437506", 0.05e-12),
    5.5: ("GJM1555C1H5R5WB01D", "C2220925", 0.05e-12),
    5.6: ("GJM1555C1H5R6BB01D", "C161329", 0.1e-12),
    6.0: ("GJM1555C1H6R0WB01D", "C882557", 0.05e-12),
    6.2: ("GJM1555C1H6R2BB01D", "C161331", 0.1e-12),
    6.8: ("GJM1555C1H6R8BB01D", "C88896", 0.1e-12),
    7.5: ("GJM1555C1H7R5BB01D", "C497526", 0.1e-12),
    8.2: ("GJM1555C1H8R2BB01D", "C161336", 0.1e-12),
    9.1: ("GJM1555C1H9R1BB01D", "C497527", 0.1e-12),
    10.0: ("GJM1555C1H100GB01D", "C85873", 0.02),
    11.0: ("GJM1555C1H110GB01D", "C2169708", 0.02),
    12.0: ("GJM1555C1H120FB01D", "C161304", 0.01),
    13.0: ("GJM1555C1H130FB01D", "C161306", 0.01),
    15.0: ("GJM1555C1H150FB01D", "C441742", 0.01),
    16.0: ("GJM1555C1H160GB01D", "C161307", 0.02),
    18.0: ("GJM1555C1H180FB01D", "C237497", 0.01),
    20.0: ("GJM1555C1H200FB01D", "C913479", 0.01),
    22.0: ("GJM1555C1H220FB01D", "C882567", 0.01),
    24.0: ("GJM1555C1H240FB01D", "C415394", 0.01),
    27.0: ("GJM1555C1H270FB01D", "C88883", 0.01),
    30.0: ("GJM1555C1H300FB01D", "C882565", 0.01),
    33.0: ("GJM1555C1H330FB01D", "C464434", 0.01),
    36.0: ("GJM1555C1H360FB01D", "C415391", 0.01),
    39.0: ("GJM1555C1H390FB01D", "C882564", 0.01),
    47.0: ("GJM1555C1H470FB01D", "C882562", 0.01),
}
CVALS = sorted(v * 1e-12 for v in GJM)
# Values above 47 pF come from the GRM/CL C0G 0402 range (1 % or 5 %).
CVALS_EXTRA = [56e-12, 68e-12, 82e-12, 100e-12]
CEXTRA = {56: ("CC0402FRNPO9BN560", "C526981", 0.01), 68: ("CC0402JRNPO9BN680", "C107009", 0.05),
          82: ("CC0402JRNPO9BN820", "C107011", 0.05), 100: ("0402CG101J500NT", "C1546", 0.05)}


def c_tol(C):
    pf = round(C * 1e12, 1)
    if pf in GJM:
        return GJM[pf][2]          # absolute (F) below 10 pF, fraction above
    if round(C * 1e12) in CEXTRA:
        return CEXTRA[round(C * 1e12)][2]
    return 0.25e-12 if C < 10e-12 else 0.05


def c_abs_tol(C):
    t = c_tol(C)
    return t if t < 1e-9 else t * C


# ======================================================================
# Ladder engine (self-contained)
# ======================================================================
# Arm kinds: ("sL",L) ("sC",C) ("pL",L) ("pC",C) ("pLpC",L,C) parallel
# resonator to ground, ("pLsC",L,C) series resonator to ground (trap),
# ("sLpC",L,C) parallel tank in the series branch (zero).
NV = {"sL": 1, "sC": 1, "pL": 1, "pC": 1, "pLpC": 2, "pLsC": 2, "sLpC": 2}
KINDS = {"sL": "L", "sC": "C", "pL": "L", "pC": "C",
         "pLpC": "LC", "pLsC": "LC", "sLpC": "LC"}


def kinds(lad):
    out = []
    for a in lad:
        out += list(KINDS[a[0]])
    return out


def values(lad):
    out = []
    for a in lad:
        out += list(a[1:])
    return out


def rebuild(lad, v):
    out, i = [], 0
    for a in lad:
        n = NV[a[0]]
        out.append((a[0],) + tuple(v[i:i + n]))
        i += n
    return out


class Env:
    """Part models and parasitics for one evaluation (nominal or MC run)."""

    def __init__(self, ind, qs=None, dl=None, dc=None, pad=None, via=None, esl=None):
        self.ind = ind
        self.qs, self.dl, self.dc = qs, dl, dc
        self.pad = pad if pad is not None else PAD_C
        self.via = via if via is not None else VIA_L
        self.esl = esl if esl is not None else CAP_ESL

    def zL(self, L, w, i):
        qs = 1.0 if self.qs is None else self.qs[i]
        dl = 1.0 if self.dl is None else self.dl[i]
        return self.ind.z(L * dl, w, qs)

    def zC(self, C, w, i):
        d = 0.0 if self.dc is None else self.dc[i]
        Ce = max(C + d, 0.05e-12)
        return CAP_ESR + 1j * w * self.esl + 1 / (1j * w * Ce)


def abcd(lad, f, env):
    w = 2 * math.pi * np.atleast_1d(np.asarray(f, float))
    A = np.ones_like(w, complex); B = np.zeros_like(w, complex)
    C = np.zeros_like(w, complex); D = np.ones_like(w, complex)
    li = ci = 0
    zpad = 1 / (1j * w * env.pad)
    zvia = 1j * w * env.via

    def mul(a, b, c, d):
        nonlocal A, B, C, D
        A, B, C, D = A * a + B * c, A * b + B * d, C * a + D * c, C * b + D * d

    for arm in lad:
        k = arm[0]
        if k in ("sL", "sC", "sLpC"):
            if k == "sL":
                z = env.zL(arm[1], w, li); li += 1
            elif k == "sC":
                z = env.zC(arm[1], w, ci); ci += 1
            else:
                a = env.zL(arm[1], w, li); li += 1
                b = env.zC(arm[2], w, ci); ci += 1
                z = a * b / (a + b)
            mul(1, z, 0, 1)
            mul(1, 0, 1 / zpad, 1)          # pad of the next node
        else:
            if k == "pL":
                z = env.zL(arm[1], w, li) + zvia; li += 1
                y = 1 / z
            elif k == "pC":
                z = env.zC(arm[1], w, ci) + zvia; ci += 1
                y = 1 / z
            elif k == "pLpC":
                zl = env.zL(arm[1], w, li) + zvia; li += 1
                zc = env.zC(arm[2], w, ci) + zvia; ci += 1
                y = 1 / zl + 1 / zc
            elif k == "pLsC":
                z = env.zL(arm[1], w, li) + env.zC(arm[2], w, ci) + zvia
                li += 1; ci += 1
                y = 1 / z
            mul(1, 0, y, 1)
    return A, B, C, D


def sparams(lad, f, env, z0=50.0):
    A, B, C, D = abcd(lad, f, env)
    den = A + B / z0 + C * z0 + D
    s21 = 2 / den
    s11 = (A + B / z0 - C * z0 - D) / den
    return s21, s11


def db(x):
    return 20 * np.log10(np.abs(x) + 1e-300)


def counts(lad):
    k = kinds(lad)
    return k.count("L"), k.count("C")


# ======================================================================
# Synthesis and optimisation of LC arms
# ======================================================================
def cheb_g(n, ripple_db):
    b = math.log(1 / math.tanh(ripple_db / 17.37))
    gam = math.sinh(b / (2 * n))
    a = [math.sin((2 * k - 1) * math.pi / (2 * n)) for k in range(1, n + 1)]
    bb = [gam ** 2 + math.sin(k * math.pi / n) ** 2 for k in range(1, n + 1)]
    g = [1.0, 2 * a[0] / gam]
    for k in range(2, n + 1):
        g.append(4 * a[k - 2] * a[k - 1] / (bb[k - 2] * g[k - 1]))
    return g


def topc_start(f0, bw, n, L, ripple=0.05, R=50.0):
    """Top-C coupled shunt resonators with series input/output capacitors."""
    g = cheb_g(n, ripple)
    fbw = bw / f0
    w = 2 * math.pi * f0
    Cr = 1 / (w * w * L)
    Qe = g[1] / fbw
    Ca = math.sqrt(Cr / (w * Qe * R))
    Cc = [fbw / math.sqrt(g[k] * g[k + 1]) * Cr for k in range(1, n)]
    Cae = Ca / (1 + (w * Ca * R) ** 2)
    # The via adds to L; the via and the ESL raise the effective C; the
    # pad capacitance of each node adds to the resonator C.
    Cr = 1 / (w * w * (L + VIA_L))
    Cc = [fbw / math.sqrt(g[k] * g[k + 1]) * Cr for k in range(1, n)]
    Ca = math.sqrt(Cr / (w * Qe * R))
    Cae = Ca / (1 + (w * Ca * R) ** 2)
    lad = [("sC", Ca)]
    for k in range(n):
        cs = Cr - (Cc[k - 1] if k > 0 else Cae) - (Cc[k] if k < n - 1 else Cae) - PAD_C
        cs = cs / (1 + w * w * (CAP_ESL + VIA_L) * cs)
        lad.append(("pLpC", L, max(cs, 0.3e-12)))
        lad.append(("sC", Cc[k] if k < n - 1 else Ca))
    return lad


def mask_grids(mask):
    gp = np.linspace(mask["pass"][0], mask["pass"][1], 31)
    gs = [(np.linspace(a, b, 15), att) for a, b, att in mask["stop"]]
    return gp, gs


def cost(lad, mask, env, grids):
    gp, gs = grids
    s21, s11 = sparams(lad, gp, env)
    a = db(s21)
    r = db(s11)
    ref = a.max()
    c = mask.get("w_il", 3.0) * max(-a.min() - mask.get("il_goal", 0.0), 0)
    c += 0.5 * np.mean(np.maximum(r + mask["rl"], 0) ** 2)
    c += 0.3 * (a.max() - a.min())
    for f, att in gs:
        s, _ = sparams(lad, f, env)
        c += 0.05 * np.mean(np.maximum(db(s) - ref + att, 0) ** 2)
    return c


def residuals(lad, mask, env, grids):
    gp, gs = grids
    s21, s11 = sparams(lad, gp, env)
    a = db(s21); r = db(s11)
    ref = a.max()
    res = [mask.get("w_il", 1.0) * (-a), 0.7 * np.maximum(r + mask["rl"], 0)]
    for f, att in gs:
        s, _ = sparams(lad, f, env)
        res.append(0.3 * np.maximum(db(s) - ref + att, 0))
    return np.concatenate(res)


def optimise_ls(lad0, mask, env, nfev=3000):
    from scipy.optimize import least_squares
    ks = kinds(lad0)
    grids = mask_grids(mask)
    lmin, lmax = mask.get("lmin", 2.2e-9), mask.get("lmax", 39e-9)
    lo = [math.log(lmin) if k == "L" else math.log(0.1e-12) for k in ks]
    hi = [math.log(lmax) if k == "L" else math.log(200e-12) for k in ks]
    x0 = np.clip(np.log(values(lad0)), np.array(lo) + 1e-9, np.array(hi) - 1e-9)
    r = least_squares(lambda x: residuals(rebuild(lad0, list(np.exp(x))), mask, env, grids),
                      x0, bounds=(lo, hi), max_nfev=nfev, x_scale=0.3)
    return rebuild(lad0, list(np.exp(r.x)))


def _cidx(lad):
    return [i for i, k in enumerate(kinds(lad)) if k == "C"]


def de_objective(lad0, mask, env, ilmax, robust=None):
    """Objective: maximise the worst stop-band rejection (relative to the
    pass-band maximum) with the insertion loss limited to ilmax and the
    return loss >= mask['rl']. Only the capacitors are variables; the
    inductors stay at their stocked values. robust: extra environments
    (part tolerance samples); the objective is the worst case."""
    gp = np.linspace(mask["pass"][0], mask["pass"][1], 25)
    gs = [(np.linspace(a, b, 9), att) for a, b, att in mask["stop"]]
    ci = _cidx(lad0)
    v0 = values(lad0)
    envs = [env] + list(robust or [])

    def one(lad, e):
        s21, s11 = sparams(lad, gp, e)
        a = db(s21); r = db(s11)
        ref = a.max()
        short = 0.0
        for f, att in gs:
            rej = ref - db(sparams(lad, f, e)[0]).max()
            short = max(short, att - rej)
        return short + 10 * max(-a.min() - ilmax, 0) + 3 * max(r.max() + mask["rl"], 0) \
            + 0.5 * (a.max() - a.min())

    def obj(x):
        v = list(v0)
        for i, xx in zip(ci, x):
            v[i] = math.exp(xx)
        lad = rebuild(lad0, v)
        return max(one(lad, e) for e in envs)
    return obj


def robust_envs(lad, ind, n=4, seed=5):
    return mc_envs(lad, ind, n, seed=seed)[1:]


def optimise_de(lad0, mask, env, ilmax, maxiter=700, span=0.7, seed=1, robust=None):
    from scipy.optimize import differential_evolution
    obj = de_objective(lad0, mask, env, ilmax, robust)
    ci = _cidx(lad0)
    x0 = np.log([values(lad0)[i] for i in ci])
    bounds = [(x - span, x + span) for x in x0]
    r = differential_evolution(obj, bounds, x0=x0, popsize=12, maxiter=maxiter,
                               tol=1e-7, seed=seed, polish=True)
    v = list(values(lad0))
    for i, xx in zip(ci, r.x):
        v[i] = math.exp(xx)
    return rebuild(lad0, v)


def realise_de(lad, mask, env, ind, ilmax, robust=None):
    """Snap the capacitors to stocked values, then a coordinate search over
    the neighbour values."""
    lad = snap_vals(lad, ind)
    ks = kinds(lad)
    ci = _cidx(lad)
    obj = de_objective(lad, mask, env, ilmax, robust)
    vals = values(lad)
    c0 = obj(np.log([vals[i] for i in ci]))
    for _ in range(6):
        improved = False
        for i in ci:
            for v in neighbours(vals[i], ks[i], ind):
                t = list(vals); t[i] = v
                ct = obj(np.log([t[j] for j in ci]))
                if ct < c0 - 1e-9:
                    vals, c0, improved = t, ct, True
        if not improved:
            break
    return rebuild(lad, vals)


def hplp_start(lo, hi, f_img, ntrap, nlp, L=5.6e-9, R=50.0):
    """High-pass with series-LC traps to GND at the image band (zeros),
    followed by a low-pass. Used where only one image side matters (low-side
    LO): element values are larger and less sensitive than the small
    coupling capacitors of a narrow coupled-resonator band-pass."""
    fhp = 0.9 * lo
    w = 2 * math.pi * fhp
    cs = 1 / (w * R)
    zs = np.linspace(f_img[0], f_img[1], ntrap) if ntrap > 1 else [0.5 * sum(f_img)]
    lad = [("sC", 2 * cs)]
    for k, fz in enumerate(zs):
        Ct = 1 / ((2 * math.pi * fz) ** 2 * (L + VIA_L))
        lad.append(("pLsC", L, Ct))
        lad.append(("sC", cs if k < len(zs) - 1 else 2 * cs))
    flp = 1.3 * hi
    wl = 2 * math.pi * flp
    for k in range(nlp):
        if k % 2 == 0:
            lad.append(("pC", (1.0 if k in (0, nlp - 1) else 2.0) / (wl * R)))
        else:
            lad.append(("sL", 1.6 * R / wl))
    return lad


def add_traps(lad, f_lo, f_hi, Lt=10e-9):
    ca = 1 / ((2 * math.pi * f_lo) ** 2 * (Lt + VIA_L))
    cb = 1 / ((2 * math.pi * f_hi) ** 2 * (Lt + VIA_L))
    return [lad[0], ("pLsC", Lt, ca)] + lad[1:-1] + [("pLsC", Lt, cb), lad[-1]]


def optimise(lad0, mask, env, iters=4000):
    ks = kinds(lad0)
    grids = mask_grids(mask)
    lmin, lmax = mask.get("lmin", 2.2e-9), mask.get("lmax", 39e-9)

    def clamp(v):
        out = []
        for x, k in zip(v, ks):
            if k == "L":
                out.append(min(max(x, lmin), lmax))
            else:
                out.append(min(max(x, 0.1e-12), 200e-12))
        return out

    def f(x):
        return cost(rebuild(lad0, clamp(np.exp(x))), mask, env, grids)

    x = np.log(values(lad0))
    best = None
    for _ in range(3):
        r = minimize(f, x, method="Nelder-Mead",
                     options={"maxiter": iters, "adaptive": True,
                              "xatol": 1e-6, "fatol": 1e-9})
        x = r.x
        if best is None or r.fun < best.fun:
            best = r
    return rebuild(lad0, clamp(np.exp(best.x)))


def snap_vals(lad, ind):
    out = []
    for v, k in zip(values(lad), kinds(lad)):
        if k == "L":
            out.append(min(ind.values, key=lambda x: abs(math.log(x / v))))
        else:
            allc = CVALS + CVALS_EXTRA
            out.append(min(allc, key=lambda x: abs(math.log(x / v))))
    return rebuild(lad, out)


def neighbours(v, k, ind, n=2):
    allv = ind.values if k == "L" else sorted(CVALS + CVALS_EXTRA)
    i = min(range(len(allv)), key=lambda j: abs(math.log(allv[j] / v)))
    return allv[max(0, i - n): i + n + 1]


def realise(lad, mask, env, ind):
    lad = snap_vals(lad, ind)
    grids = mask_grids(mask)
    ks = kinds(lad)
    vals = values(lad)
    c0 = cost(lad, mask, env, grids)
    for _ in range(5):
        improved = False
        for i, k in enumerate(ks):
            for v in neighbours(vals[i], k, ind):
                t = list(vals); t[i] = v
                ct = cost(rebuild(lad, t), mask, env, grids)
                if ct < c0 - 1e-9:
                    vals, c0, improved = t, ct, True
        if not improved:
            break
    return rebuild(lad, vals)


def mc_envs(lad, ind, n, seed=11, parasitics=False):
    """Monte Carlo environments. parasitics=False: part tolerances only
    (board-to-board spread). parasitics=True: pad capacitance and via
    inductance as well. Pad and via values are the same on every board
    (layout), so they are a systematic error: the values must be checked
    by an EM extraction of the layout before the order (DECISIONS.md 10)."""
    rng = np.random.default_rng(seed)
    nl, nc = counts(lad)
    cs = [v for v, k in zip(values(lad), kinds(lad)) if k == "C"]
    ls = [v for v, k in zip(values(lad), kinds(lad)) if k == "L"]
    lt = np.array([ind.tol(v) if hasattr(ind, "tol") else 0.02 for v in ls])
    envs = [Env(ind)]
    for _ in range(n):
        envs.append(Env(ind,
                        qs=rng.uniform(0.8, 1.2, nl),
                        dl=1 + rng.uniform(-1, 1, nl) * lt,
                        dc=np.array([rng.uniform(-1, 1) * c_abs_tol(c) for c in cs]),
                        pad=rng.uniform(0.03e-12, 0.12e-12) if parasitics else None,
                        via=rng.uniform(0.1e-9, 0.35e-9) if parasitics else None,
                        esl=CAP_ESL * (rng.uniform(0.8, 1.2) if parasitics else 1.0)))
    return envs


# ======================================================================
# SAW models from the data sheet guarantees
# ======================================================================
SAW = {
    # ROFS RSFP2312E, LTE B40, 1109-5. Data sheet p.2 (T = -30..+85 C).
    # Matching: shunt 4.3 nH at input and output (p.6 test circuit).
    "RSFP2312E": dict(
        lcsc="C336170", fp="Filter:Filter_1109-5_1.1x0.9mm", match_nH=4.3,
        pin_in="1", pin_out="4", gnd=["2", "3", "5"],
        passband=(2300e6, 2400e6), il_max=3.2,
        stop=[(10e6, 750e6, 25.0),      # not specified below 750: assume 25
              (750e6, 1577e6, 25.0), (1577e6, 1680e6, 25.0), (1680e6, 1845e6, 24.0),
              (1845e6, 1880e6, 24.0), (1880e6, 2110e6, 24.0), (2110e6, 2170e6, 25.0),
              (2170e6, 2260e6, 25.0),   # typ curve 30-45 dB; 2110-2170 spec used
              (2420e6, 2427e6, 15.0), (2427e6, 2460e6, 45.0), (2460e6, 2500e6, 35.0),
              (2500e6, 2700e6, 30.0),   # typ 31-40 dB (p.4 curve); not specified
              (4600e6, 4800e6, 35.0)],
        skirt=[(2260e6, 25.0), (2300e6, 0.0), (2400e6, 0.0), (2420e6, 15.0)]),
    # Kinghelm KH-SAWF244A, 2.4 GHz WLAN with B7/B40 coexistence, 1411-5.
    # Data sheet SP02 p.3. Matching: shunt 18 nH at input and output.
    "KH-SAWF244A": dict(
        lcsc="C7542075", fp="Filter:Filter_1411-5_1.4x1.1mm", match_nH=18,
        pin_in="1", pin_out="4", gnd=["2", "3", "5"],
        passband=(2401e6, 2483e6), il_max=2.3,
        stop=[(10e6, 800e6, 25.0), (800e6, 2300e6, 25.0), (2300e6, 2320e6, 35.0),
              (2320e6, 2370e6, 40.0), (2370e6, 2380e6, 28.0), (2380e6, 2390e6, 6.0),
              (2500e6, 2510e6, 20.0), (2510e6, 2570e6, 37.0), (2570e6, 2605e6, 32.0),
              (2605e6, 2655e6, 30.0), (2655e6, 2690e6, 20.0), (2690e6, 5000e6, 20.0)],
        skirt=[(2390e6, 6.0), (2401e6, 0.0), (2483e6, 0.0), (2500e6, 20.0)]),
    # TST TA1661A, GNSS 1559-1606 MHz, 1411-5 (rev 6.0 p.2-3): pin 1 IN,
    # pin 4 OUT, 2/3/5 GND; 50 ohm terminations, no matching parts.
    "TA1661A": dict(
        lcsc="C2961690", fp="Filter:Filter_1411-5_1.4x1.1mm", match_nH=None,
        pin_in="1", pin_out="4", gnd=["2", "3", "5"],
        passband=(1559.1e6, 1605.9e6), il_max=2.1,
        stop=[(100e6, 824e6, 40.0), (824e6, 925e6, 40.0), (925e6, 1427e6, 30.0),
              (1427e6, 1463e6, 40.0), (1710e6, 1785e6, 36.0), (1785e6, 1850e6, 30.0),
              (1850e6, 1980e6, 36.0), (1980e6, 2400e6, 30.0), (2400e6, 2570e6, 36.0),
              (2570e6, 3000e6, 33.0)],
        skirt=[(1463e6, 40.0), (1520e6, 20.0), (1559.1e6, 0.0), (1605.9e6, 0.0),
               (1650e6, 20.0), (1710e6, 36.0)]),
}


def saw_att(name, f):
    """Guaranteed attenuation (dB, positive) and IL in the pass band."""
    d = SAW[name]
    f = np.atleast_1d(np.asarray(f, float))
    out = np.full(f.shape, np.nan)
    p0, p1 = d["passband"]
    for i, x in enumerate(f):
        if p0 <= x <= p1:
            out[i] = d["il_max"]
            continue
        segs = [a for a0, a1, a in d["stop"] if a0 <= x <= a1]
        if segs:
            out[i] = d["il_max"] + min(segs)
            continue
        sk = d["skirt"]
        xs = [s[0] for s in sk]
        if xs[0] <= x <= xs[-1]:
            out[i] = d["il_max"] + float(np.interp(x, xs, [s[1] for s in sk]))
        else:
            out[i] = d["il_max"] + 20.0       # outside every table: 20 dB
    return out


# ======================================================================
# Arm definitions
# ======================================================================
IF0 = 60e6
IF_MIN, IF_MAX = 45e6, 75e6
# Second IF (DECISIONS.md 14): 1240-1300, 1525-1635 and 1670-1710 MHz use
# IF = 140 MHz (ADC fourth Nyquist zone 120-160 MHz, IF band-pass 125-155).
IF1 = 140e6
IF1_MIN, IF1_MAX = 125e6, 155e6
IFS = {60: (IF_MIN, IF0, IF_MAX), 140: (IF1_MIN, IF1, IF1_MAX)}


def lc_mask(lo, hi, images, extra=(), rl=14.0, il_goal=0.0, lmin=2.2e-9, lmax=39e-9):
    stop = [(a, b, att) for a, b, att in images] + list(extra)
    return {"pass": (lo, hi), "stop": stop, "rl": rl, "il_goal": il_goal,
            "lmin": lmin, "lmax": lmax}


# The image bands in the masks are the best-side images for IF = 60 MHz:
# low side for the lower half of the band, high side for the upper half.
def best_side_images(lo, hi, f_if=IF0, window=None):
    """Image bands for the best LO side. window=(if_min, if_max): the IF can
    be anywhere in it (signals in the whole IF band-pass)."""
    mid = 0.5 * (lo + hi)
    a, b = window if window else (f_if, f_if)
    return [(lo - 2 * b, mid - 2 * a), (mid + 2 * a, hi + 2 * b)]


LC_DESIGNS = {
    # 135-148 MHz: 1008 ceramic-core inductors (Q about 50 at 145 MHz), three
    # resonators. Low-side LO (image 15-28 MHz) is far below the top-C
    # skirt; the high-side image (255-268 MHz) gets only about 35 dB. Extra
    # stops: IF feed-through (40-80 MHz) and the TX LO (84-86 MHz low side,
    # 204-206 MHz high side) when the same design is in the TX bank.
    # 135-148 MHz: 1008 ceramic-core inductors (Q about 50 at 145 MHz).
    # Follow-up 2 (DECISIONS.md 14 review): with low-side LO the LTC5510
    # 3LO - 2RF response falls at 1.5 f - 120 / 1.5 f - 60 MHz (97-99 MHz FM
    # broadcast, 152-160 MHz marine VHF and pagers), 4-10 MHz above the band
    # edge where no LC filter helps. With high-side LO it falls at 1.5 f +
    # 60 / + 120 MHz (262-340 MHz) and the image at f + 120 MHz. One trap
    # (series LC to GND) near 262 MHz gives both >= 60 dB, so the software
    # uses high-side LO in this band. Stops: high-side image 255-268 MHz,
    # 3x2 spur zone 262-340 MHz, low-side image 15-28 MHz, IF feed-through
    # 40-80 MHz, TX LO 84-86 / 204-206 MHz.
    "lc_145": dict(ind="LQW2UAS", f0=141.5e6, bw=30e6, n=3, L=100e-9, traps=0, ilmax=3.0,
                   trap_at=[262e6], Lt=100e-9,
                   mask=lc_mask(135e6, 148e6,
                                [(255e6, 268e6, 60), (268e6, 340e6, 50)],
                                [(15e6, 28e6, 60), (40e6, 80e6, 60), (84e6, 86e6, 35),
                                 (204e6, 206e6, 30)],
                                lmin=33e-9, lmax=560e-9)),
    # 430-440 MHz: 0603 LQW18AN_80, three resonators.
    "lc_435": dict(ind="LQW18AN80", f0=435e6, bw=40e6, n=3, L=22e-9, traps=0, ilmax=3.0,
                   mask=lc_mask(430e6, 440e6,
                                [(310e6, 320e6, 55), (550e6, 560e6, 45)],
                                [(40e6, 80e6, 70), (370e6, 380e6, 25), (490e6, 500e6, 25)],
                                lmin=4.3e-9, lmax=150e-9)),
    # GHz LC arms at IF 140 MHz (DECISIONS.md 14): the image is 250-310 MHz
    # away, so the filters are wide (low sensitivity to part tolerance) with
    # 0603 LQW18AN_80 inductors. Stops: best-side images for the whole IF
    # window 125-155 MHz (>= 50 dB worst case is the goal), and 100-200 MHz
    # (>= 60 dB: VHF signals at the IF must not reach the mixer from the
    # antenna, RF-to-IF feed-through of the LTC5510 is only 23-40 dB).
    # All three: low-side LO for the whole band (image 250-310 MHz below the
    # signal). The top-C ladder is much steeper below
    # the pass band than above it, so one-sided rejection costs less.
    "lc_1270": dict(ind="LQW18AN80", f0=1270.0e6, bw=110e6, n=3, L=5.6e-9, traps=0,
                    ilmax=3.5, lo_side="low", topology="hplp",
                    mask=lc_mask(1240e6, 1300e6, [(1240e6 - 310e6, 1300e6 - 250e6, 60)],
                                 [(100e6, 200e6, 65), (1300e6 + 450e6, 3000e6, 30)],
                                 lmin=4.3e-9, lmax=39e-9)),
    "lc_1580": dict(ind="LQW18AN80", f0=1580.0e6, bw=160e6, n=3, L=5.6e-9, traps=0,
                    ilmax=3.5, lo_side="low", topology="hplp",
                    mask=lc_mask(1525e6, 1635e6, [(1525e6 - 310e6, 1635e6 - 250e6, 60)],
                                 [(100e6, 200e6, 65), (1635e6 + 450e6, 3000e6, 30)],
                                 lmin=4.3e-9, lmax=39e-9)),
    "lc_1690": dict(ind="LQW18AN80", f0=1690.0e6, bw=100e6, n=3, L=5.6e-9, traps=0,
                    ilmax=3.5, lo_side="low", topology="hplp",
                    mask=lc_mask(1670e6, 1710e6, [(1670e6 - 310e6, 1710e6 - 250e6, 60)],
                                 [(100e6, 200e6, 65), (1710e6 + 450e6, 3000e6, 30)],
                                 lmin=4.3e-9, lmax=39e-9)),
    # Second IF band-pass 125-155 MHz (sheet 06, IF140 path). The ADC
    # (80 MSPS) folds 85-115 MHz (third zone) and 165-195 MHz (fifth zone)
    # onto the same output frequencies as 125-155 MHz: the first two stops.
    # The IF60 path and the 45-75 MHz band are the third stop.
    "if_rx_bpf140": dict(ind="LQW2UAS", f0=140e6, bw=34e6, n=4, L=100e-9, traps=0,
                         ilmax=3.5, Lt=100e-9,
                         mask=lc_mask(125e6, 155e6,
                                      [(85e6, 108e6, 35), (172e6, 195e6, 35)],
                                      [(1e6, 75e6, 50), (200e6, 500e6, 40)],
                                      lmin=33e-9, lmax=820e-9)),
}

# RX bank: SKY13418 port -> arm. Port choice: the two pairs of neighbour
# bands whose images fall into each other (2300/2400 and 1580/1690) sit on
# the port pairs with the best mutual isolation in the S9P data (RF1/RF2:
# 37-40 dB at 2.4 GHz; RF3/RF4: 33-39 dB). RF7 and RF8 have the worst
# isolation from ANT (22-24 dB at 2.4 GHz) and carry the VHF/UHF arms, which
# do not pass GHz signals. RF6 (the eighth port) carries a GNSS SAW pair.
ARMS_RX = {
    "RF1": dict(band=(2300e6, 2400e6), kind="saw2", part="RSFP2312E",
                why="B40 SAW pair (2300-2400 MHz; 2401-2410 MHz is in RF2)"),
    "RF2": dict(band=(2400e6, 2483.5e6), kind="saw2", part="KH-SAWF244A",
                why="WLAN SAW pair with B7/B40 coexistence skirts"),
    "RF3": dict(band=(1525e6, 1635e6), kind="lc", design="lc_1580", if_mhz=140,
                why="no stocked SAW covers 1525-1635 MHz; IF 140 MHz (DECISIONS.md 14)"),
    "RF4": dict(band=(1670e6, 1710e6), kind="lc", design="lc_1690", if_mhz=140,
                why="SF33M6-1700 has no response data and covers only 1685-1715; IF 140 MHz"),
    "RF5": dict(band=(1240e6, 1300e6), kind="lc", design="lc_1270", if_mhz=140,
                why="stocked SAWs (TA0862A 1258-1279) do not cover 1240-1300 MHz; IF 140 MHz"),
    "RF6": dict(band=(1559.1e6, 1605.9e6), kind="saw2", part="TA1661A",
                why="GNSS SAW pair: the RF3 LC arm cannot reach the image target, "
                    "this arm gives the GNSS sub-band a high-rejection path"),
    "RF7": dict(band=(430e6, 440e6), kind="lc", design="lc_435",
                why="LC reaches the image rejection with less loss than TA1808A"),
    "RF8": dict(band=(135e6, 148e6), kind="lc", design="lc_145", lo_side="high",
                why="high-side LO: the 3LO-2RF response moves from 152-160 MHz (marine "
                    "VHF, pagers) to 262-340 MHz; trap at 262 MHz for the image"),
}
# TX bank. 2300-2450 MHz is split in two SAW arms (single SAW each): B40 for
# 2300-2400 (QO-100 uplink 2400.0-2400.5 MHz is at its upper edge, use the
# high-side LO there) and WLAN for 2401-2483.
ARMS_TX = {
    # DECISIONS.md 14: the arms at 400 MHz and above take the ADL5375 IQ
    # modulator output (src "iq"); 144-146 MHz keeps the LTC5510 (src "mix").
    "RF1": dict(band=(2300e6, 2400.5e6), kind="saw1", part="RSFP2312E", src="iq",
                why="B40 SAW, one part"),
    "RF2": dict(band=(2401e6, 2450e6), kind="saw1", part="KH-SAWF244A", src="iq",
                why="WLAN SAW, one part"),
    "RF3": dict(band=None, kind="spare", why="spare"),
    "RF4": dict(band=None, kind="spare", why="spare"),
    "RF5": dict(band=(1240e6, 1300e6), kind="lc", design="lc_1270", src="iq",
                why="same design as RX (IF 140 design: wide, low loss)"),
    "RF6": dict(band=None, kind="spare", why="spare"),
    "RF7": dict(band=(430e6, 440e6), kind="lc", design="lc_435", src="iq", pre=False,
                why="same design as RX; pre-driver bypassed"),
    "RF8": dict(band=(144e6, 146e6), kind="lc", design="lc_145", src="mix",
                why="same design as RX, LTC5510 mixer path"),
}

# PGA-103+ gain (data sheet rev A, Vd 5 V): f GHz -> dB
PGA_G = [(0.05, 26.5), (0.4, 22.1), (1.0, 16.2), (2.0, 11.0), (3.0, 8.1), (4.0, 6.2)]
PGA_NF = [(0.05, 0.5), (0.4, 0.5), (1.0, 0.6), (2.0, 0.9), (3.0, 1.2), (4.0, 1.5)]


def pga(f, tab=PGA_G):
    x = [math.log(a * 1e9) for a, _ in tab]
    return np.interp(np.log(np.maximum(np.asarray(f, float), 50e6)), x, [b for _, b in tab])


# ======================================================================
# Switch data
# ======================================================================
SKY_URL = ("https://www.skyworksinc.com/-/media/SkyWorks/Documents/Products/"
           "Designer-Info/SKY13418_SParam_25C.zip")


def sky_files():
    d = os.path.join(CACHE, "sky13418")
    want = [os.path.join(d, f"D_SKY13418_Vdd_3000mV_Vctrl_1800mV_Ant_RF{k}_25C_median.s9p")
            for k in range(1, 9)]
    if not all(os.path.exists(p) for p in want):
        os.makedirs(d, exist_ok=True)
        req = urllib.request.Request(SKY_URL, headers={"User-Agent": "Mozilla/5.0"})
        data = urllib.request.urlopen(req, timeout=60).read()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                if n.endswith(".s9p"):
                    with open(os.path.join(d, os.path.basename(n)), "wb") as fo:
                        fo.write(z.read(n))
    return want


class Switch:
    """|S| of SKY13418: on path and ANT->RFj isolation for each state."""

    def __init__(self):
        import skrf
        self.n = [skrf.Network(p) for p in sky_files()]
        self.f = self.n[0].f

    def s(self, state, port, f):
        """|S(RFport <- ANT)| in state 'RF<state>'. S9P port 0 is ANT,
        port k (1..8) is RFk (file header: THRU ports 1 2 = ANT, RF1)."""
        mag = np.abs(self.n[state - 1].s[:, port, 0])
        return np.interp(f, self.f, mag)


# ======================================================================
# Arm responses (|S21| linear) over a frequency grid
# ======================================================================
def arm_s21(arm, f, designs):
    k = arm["kind"]
    if k == "spare":
        return np.zeros_like(f)
    if k.startswith("saw"):
        n = 2 if k == "saw2" else 1
        att = n * saw_att(arm["part"], f) + (1.0 if n == 2 else 0.0)
        return 10 ** (-att / 20)
    d = designs[arm["design"]]
    s21, _ = sparams(d["lad"], f, Env(IND[d["ind"]]))
    return np.abs(s21)


def bank_path(arms, sw, port, f, designs):
    """|S21| through SW1, arm, SW2 and the summed leak paths."""
    p = int(port[2:])
    main = sw.s(p, p, f) * arm_s21(arms[port], f, designs) * sw.s(p, p, f)
    leak = np.zeros_like(f)
    for q, a in arms.items():
        j = int(q[2:])
        if j == p or a["kind"] == "spare":
            continue
        iso = sw.s(p, j, f)
        leak += iso * arm_s21(a, f, designs) * iso
    return main, leak


def image_table(arms, sw, port, designs, n_lna=1, ifs=(45e6, 60e6, 75e6), npts=41):
    """Best-side image rejection over the band for each IF. n_lna: number
    of PGA-103+ stages whose gain slope adds to the image level (RX: 1 or
    2; TX: 0). Also the rejection of the LO (at f -+ IF) on that side, which
    matters for the TX (LTC5510 LO-OUT leakage <= -31 dBm, 5510fa p.4)."""
    lo, hi = arms[port]["band"]
    fs = np.linspace(lo, hi, npts)
    rows = []
    for f_if in ifs:
        worst = (1e9, None, None)
        worst_lo = 1e9
        sides = []
        for f in fs:
            m_s, l_s = bank_path(arms, sw, port, np.array([f]), designs)
            ref = float(db(m_s + l_s)[0])
            best = None
            for side, sg in (("low", -1), ("high", 1)):
                if arms[port].get("lo_side") and side != arms[port]["lo_side"]:
                    continue
                fi = f + sg * 2 * f_if
                flo = f + sg * f_if
                m_i, l_i = bank_path(arms, sw, port, np.array([fi]), designs)
                m_l, l_l = bank_path(arms, sw, port, np.array([flo]), designs)
                g = (pga([f])[0] - pga([fi])[0]) * n_lna
                rej = ref - float(db(m_i + l_i)[0]) + g
                lrej = ref - float(db(m_l + l_l)[0])
                if best is None or rej > best[1]:
                    best = (side, rej, lrej)
            sides.append((float(f), best[0], round(best[1], 1), round(best[2], 1)))
            if best[1] < worst[0]:
                worst = (best[1], f, best[0])
            worst_lo = min(worst_lo, best[2])
        rows.append({"if_MHz": f_if / M, "worst_dB": round(worst[0], 1),
                     "worst_at_MHz": round(worst[1] / M, 1), "side": worst[2],
                     "lo_rej_worst_dB": round(worst_lo, 1),
                     "per_freq": [(round(a / M, 2), b, c, d) for a, b, c, d in sides[::5]]})
    return rows


# ======================================================================
# RX cascade: gain and noise figure per band (dual IF)
# ======================================================================
# AD9251-80 data sheet Rev. B, SNR (dBFS) at 25 C: 74.1 / 73.6 / 71.5 at
# 30.5 / 70 / 200 MHz input; jitter of the clock chain 0.35 ps worst case
# (DECISIONS.md 4.1); ADC channel B full scale +10.0 dBm at IF_RX_AMP
# (sheet 04, CONNECTIONS.md); 80 MSPS: 40 MHz Nyquist band.
ADC_SNR = [(30.5e6, 74.1), (70e6, 73.6), (200e6, 71.5)]
ADC_FS_DBM, ADC_NYQ, TJ = 10.0, 40e6, 0.35e-12
# LTC5510 down-mixer (5510fa p.4, DC1984A 44 MHz IF): NF 10.8 / 10.9 / 11.6
# dB at 140 / 456 / 900 MHz, 11.6 dB at 1575 MHz (p.3); conversion gain
# 1.9 dB with the 4:1 output transformer (DC1984A Figure 2, T2 =
# TC4-1W-7ALN+). Review round 3 M2: the board had a 1:1 TCM1-83X+ at the
# output (the 201 ohm output into 50 ohm, about 1.9 dB less, and the IF
# filters saw about 200 ohm); sheet 06 now has the DC1984A TC4-1W-7ALN+
# (VCC at the centre tap). MIX_G is the data sheet gain with that
# transformer (its 0.43 dB at 140 MHz is inside the 1.9 dB); BALUN_IL is the
# input balun TCM1-83X+ (the data sheet board has TC1-1-13M+ there; the
# difference is not known, so its loss is counted again: conservative).
MIX_NF = [(140e6, 10.8), (456e6, 10.9), (900e6, 11.6), (2600e6, 11.8)]
MIX_G = 1.9
BALUN_IL = 0.5          # TCM1-83X+ (each), data sheet 0.5-1 dB to 4 GHz
PE_IL = [(100e6, 0.35), (1e9, 0.5), (3e9, 0.8)]     # PE42420 DOC-89737 Table 1
INPUT_IL = 0.25         # 4310LC choke, 1 nF DC block, ESD, limiter

# Mixer input protection (sheet 06), reason: mixer input overdrive (see
# mixer_in_max). LTC5510 5510fa absolute maximum IN+/IN- +15 dBm; design
# limit +13 dBm (2 dB margin).
#  1. Limiter at RF_WB_SB_OUT: two BAT15-04W, each used as two diodes in
#     series (pin 1 and pin 2; pin 3 open), one string for each polarity.
#     Clamp knee near +8 dBm, compression 0.07 dB at +5 dBm. Transfer
#     (available power -> power into 50 ohm), ngspice with the conv.lib
#     BAT15_PAIR model (fit to the maximum VF: worst case for a clamp),
#     the same at 145 MHz and 2.44 GHz: LIMITER below. Small-signal loss
#     0.1 dB at 2.44 GHz (diode capacitance), 0 dB at 145 MHz: LIM_IL.
#  2. Pi pad RF_WB_SB_OUT -> RF_WB_MIX_RF: 300 / 18 / 300 ohm, 3.05 dB,
#     input 50.6 ohm into 50 ohm (values already on the board).
#  A pad alone needs about 6 dB and costs up to 3.4 dB of noise figure
#  (RF7, 435 MHz); the limiter plus 3 dB costs 0.3-1.5 dB.
MIX_PAD = 3.05
MIX_IN_LIMIT = 13.0
LIM_IL = 0.1
LIMITER = [(-20.0, -20.0), (5.0, 4.93), (10.0, 9.08), (15.0, 12.17), (18.3, 14.11),
           (20.0, 15.15), (25.0, 18.0)]
# Saturated output of the amplifiers in front of the mixer. The data sheets
# give P1dB only: PGA-103+ REV. A p.2 (Vd 5 V) P1dB 20.0 / 21.5 / 22.5 /
# 22.5 / 22.9 dBm at 0.05 / 0.4 / 1 / 2 / 3 GHz; TQL9092 Rev E P1dB +19 dBm.
# ESTIMATE: Psat = P1dB + 2 dB (E-PHEMT / GaAs pHEMT gain stages saturate
# 1-2 dB above P1dB). A strong in-band signal (the input limiter clamps at
# about +3 dBm, the LNA gain is 10-25 dB) drives the last amplifier into
# saturation.
PGA_P1DB = [(0.05, 20.0), (0.4, 21.5), (1.0, 22.5), (2.0, 22.5), (3.0, 22.9)]
TQL_P1DB = 19.0
PSAT_OVER_P1DB = 2.0


# Qorvo TQL9092 (Rev E 12-23-15): S21 of the unmatched 50 ohm device
# (5 V, 65 mA) 20.72 / 20.40 / 20.82 / 21.0 dB at 1.2 / 1.6 / 2.0 / 2.1 GHz,
# 22.6 dB at 2.6 GHz (Table); NF 0.65 dB typ, 0.95 max at 2.6 GHz (input
# trace de-embedded): model 0.9 dB. OIP3 +37 dBm, P1dB +19 dBm.
TQL_G = [(0.6e9, 23.2), (1.0e9, 21.2), (1.2e9, 20.7), (1.6e9, 20.4), (2.0e9, 20.8),
         (2.6e9, 22.6), (3.0e9, 22.9)]
TQL_NF = 0.9


# Review round 3 M7: the LNA2 high-pass (sheet 06) is now a 5th-order
# 330 MHz Butterworth (15 pF / 15 nH / 5.1 pF / 15 nH / 15 pF, GJM1555 and
# LQW15AN), so LNA2 also runs at 430-440 MHz. Insertion loss with the part
# models of this file (Env, LQW15AN80, Monte Carlo with parasitics): 0.50
# dB at 435 MHz (MC 0.43-0.59), 0.10 dB at 1.24-2.48 GHz; rejection 35 dB at
# 145 MHz, 52 dB at 100 MHz (the 0.9 GHz 3rd-order filter: 0.6 dB at 1.24
# GHz, 48 / 57 dB). HP_IL: (f, dB).
HP_IL = [(430e6, 0.53), (440e6, 0.48), (1.24e9, 0.10), (2.5e9, 0.10)]
LNA2_MIN = 400e6       # LNA2 (TQL9092) is used for the arms at and above 430 MHz
# TQL9092 below its 0.6 GHz data (ESTIMATE): S21 23.21 / 22.61 / 22.07 dB at
# 0.6 / 0.7 / 0.8 GHz (Rev E table) extrapolated with the same slope in log f
# gives 24.5 dB at 435 MHz. NF: no data below 1.7 GHz (noise parameters) and
# S11 is -11.8 dB at 0.6 GHz: 1.2 dB is used at 435 MHz (0.9 dB above 0.9 GHz).
# The data sheet says "unconditionally stable" and "can operate down to
# 600 MHz": 435 MHz is outside the characterised range (bring-up check,
# BRINGUP.md).
TQL_G = [(0.435e9, 24.5)] + TQL_G
TQL_NF_TAB = [(0.435e9, 1.2), (0.9e9, 0.9), (3.0e9, 0.9)]

# IF amplifier (review round 3 M1): PHA-13LN+ (Mini-Circuits REV. A,
# Vd 5 V) in front of the IF band-pass filters (mixer - TC4-1W-7ALN+ -
# PHA-13LN+ - PE42420 - IF BPF - PE42420 - IF_RX_AMP). Gain 24.0 / 22.8 dB
# at 20 / 250 MHz, NF 1.2 / 0.9 dB, P1dB +23.0 / +24.4 dBm, OIP3 +40.2 dBm
# (20-250 MHz). Full scale at IF_RX_AMP is +10.0 dBm; the amplifier output
# is then +10 dBm plus the filter and switch loss: +12.4 dBm (IF 60) /
# +14.5 dBm (IF 140), 8.5-11.6 dB below P1dB; IM3 of two tones at -6 dBFS
# each: about -63 to -68 dBc.
# PGA-103+ (the former IF amplifier) would give P1dB +20 dBm (5.5 dB
# above) and about -56 dBc.
IFA_G = [(20e6, 24.0), (250e6, 22.8), (500e6, 22.4), (1000e6, 20.1)]
IFA_NF = [(20e6, 1.2), (250e6, 0.9), (500e6, 1.0), (1000e6, 1.2)]
IFA_P1DB = [(20e6, 23.0), (250e6, 24.4)]
# Noise folding (review round 3 M1). The AD9251 samples at 80 MSPS: noise
# at every frequency up to its input bandwidth folds into the 0-40 MHz
# output band. AD9251 Rev. B Table 2: full power bandwidth 650 MHz
# (modelled as one pole; the ADT1-1WT+ and the 33 ohm / input capacitance
# roll off near the same frequency). FOLD_FMAX: upper limit of the sum.
ADC_FPBW, FOLD_FMAX = 650e6, 2.0e9


def _if_filter_s21(designs, if_mhz, f):
    """|S21| (dB) of the IF band-pass of the selected IF path."""
    if if_mhz == 140:
        d = designs["if_rx_bpf140"]
        return db(sparams([tuple(a) for a in d["lad"]], f, Env(IND[d["ind"]]))[0])
    from ladder import s21_s11
    from parts import FAMILIES, Cap
    d = json.load(open(os.path.join(HERE, "filters_final.json")))["main_board"]["if_rx_bpf"]
    lad = [tuple(a) for a in d["ladder"]]
    return s21_s11(lad, f, lm=FAMILIES[d["inductor_family"]],
                   cm=Cap(qc=500.0, esl=0.5e-9))[0]          # dB already


def folded_noise(f_if, n_in, g_amp, h_post):
    """Noise power (W) that folds into the wanted 40 MHz output band from all
    other Nyquist zones up to FOLD_FMAX. n_in(f): noise density (W/Hz) at the
    amplifier input including its own noise; g_amp(f), h_post(f): gain of
    the amplifier and of the stages after it (dB)."""
    zone = int(f_if // ADC_NYQ)
    f = np.linspace(1e6, FOLD_FMAX, 4000)
    df = f[1] - f[0]
    out = f // ADC_NYQ != zone
    h_adc = 1 / (1 + (f / ADC_FPBW) ** 2)
    dens = n_in(f) * 10 ** ((g_amp(f) + h_post(f)) / 10) * h_adc
    return float(np.sum(dens[out]) * df)


def tql_g(f):
    return interp_db(TQL_G, f)


def interp_db(tab, f):
    xs = [math.log(a) for a, _ in tab]
    return float(np.interp(math.log(f), xs, [b for _, b in tab]))


def adc_nf(f_if, gain_db, p_fold=0.0):
    """Input-referred noise of the ADC (and of the folded noise p_fold, W,
    at IF_RX_AMP) as a noise factor part."""
    snr_adc = interp_db(ADC_SNR, f_if)
    snr_j = -20 * math.log10(2 * math.pi * f_if * TJ)
    snr = -10 * math.log10(10 ** (-snr_adc / 10) + 10 ** (-snr_j / 10))
    nsd = ADC_FS_DBM - snr - 10 * math.log10(ADC_NYQ)       # dBm/Hz at IF_RX_AMP
    nsd_w = 10 ** (nsd / 10) * 1e-3 + p_fold / ADC_NYQ
    nsd = 10 * math.log10(nsd_w / 1e-3)
    return nsd + 174 - gain_db, snr                           # input-referred NF part


def cascade(stages):
    """stages: list of (gain dB, NF dB). Returns total gain, NF."""
    g, F = 0.0, None
    for gd, nf in stages:
        f = 10 ** (nf / 10)
        F = f if F is None else F + (f - 1) / 10 ** (g / 10)
        g += gd
    return g, 10 * math.log10(F)


def if_bpf_il(designs, if_mhz):
    if if_mhz == 140:
        return designs["if_rx_bpf140"]["report"]["il_nom"]
    d = json.load(open(os.path.join(HERE, "filters_final.json")))["main_board"]["if_rx_bpf"]
    return d["report"]["pass"][0]["IL_nom_dB"] if "pass" in d["report"] else 3.0


KT0 = 1.380649e-23 * 290.0


def wide_il(f):
    """Insertion loss (dB) of the wide-path filter (calc/wb_wide.json, the
    values on the board; nominal part models of wb_wide.py)."""
    import wb_wide
    d = json.load(open(os.path.join(HERE, "wb_wide.json")))
    lad = [tuple(a) for a in d["ladder"]]
    s21, _ = sparams(lad, np.atleast_1d(np.asarray(f, float)), Env(wb_wide.IND))
    return -db(s21)


def rx_cascade(arms, sw, port, designs, f, lna2, if_mhz, arm_il=None, old_if=False,
               lna1=True, wide=False):
    """Gain and noise figure from RF_WB_RX_IN to IF_RX_AMP and with the ADC.
    old_if=True: the IF order before review round 3 (1:1 output balun, IF
    band-pass, then PGA-103+ with no filter after it, PE42420 before the
    filter) for the before/after comparison (no wide-path switches).
    wide=True: the wide path (2026-12-11): the PE42420 pair selects the
    wide filter (calc/wb_wide.json) in place of the sub-band bank."""
    f_if = IF1 if if_mhz == 140 else IF0
    if wide:
        bank = float(wide_il(f)[0])
    else:
        m, l = bank_path(arms, sw, port, np.array([f]), designs)
        bank = arm_il if arm_il is not None else float(-db(m + l)[0])
    pe = interp_db(PE_IL, f)
    pe_if = interp_db(PE_IL, f_if)
    # Follow-up 1: LNA2 (TQL9092) sits in front of the sub-band switch
    # behind the high-pass; bypassed for 135-148 MHz.
    st = [(-INPUT_IL, INPUT_IL), (-pe, pe)]
    if lna1:
        st += [(float(pga([f])[0]), interp_db([(a * 1e9, b) for a, b in PGA_NF], f))]
    st += [(-pe, pe)]
    if lna2:
        hp = interp_db(HP_IL, f) if not old_if else 0.6
        g2 = tql_g(f) if not old_if or f > 1e9 else 0.0
        st += [(-hp, hp), (g2, interp_db(TQL_NF_TAB, f))]
    st += [(-pe, pe)]
    if not old_if:
        st += [(-pe, pe)]          # loop-back select PE42420 (review round 3 M5)
        st += [(-pe, pe), (-bank, bank), (-pe, pe)]   # bank / wide PE42420 pair (2026-12-11)
    else:
        st += [(-bank, bank)]
    st += [(-LIM_IL, LIM_IL), (-MIX_PAD, MIX_PAD)]
    ifl = if_bpf_il(designs, if_mhz)
    if old_if:
        st += [(-BALUN_IL, BALUN_IL), (0.0, interp_db(MIX_NF, f)), (-BALUN_IL, BALUN_IL),
               (-pe_if, pe_if), (-ifl, ifl), (-pe_if, pe_if)]
        g_pre, nf_pre = cascade(st)
        ga = lambda x: pga(x)
        st += [(float(pga([f_if])[0]), 0.5)]
        n_in = lambda x: KT0 * 10 ** (0.05 + 0 * x)               # PGA-103+ NF 0.5 dB
        h_post = lambda x: 0.0 * x
    else:
        st += [(-BALUN_IL, BALUN_IL), (MIX_G, interp_db(MIX_NF, f))]
        g_pre, nf_pre = cascade(st)
        ga = lambda x: np.interp(np.log(np.maximum(x, 20e6)),
                                 [math.log(a) for a, _ in IFA_G], [b for _, b in IFA_G])
        st += [(interp_db(IFA_G, f_if), interp_db(IFA_NF, f_if)),
               (-pe_if, pe_if), (-ifl, ifl), (-pe_if, pe_if)]
        # noise at the amplifier input: the mixer output noise (flat over
        # the TC4-1W-7ALN+ band) plus the amplifier noise
        fa = 10 ** (interp_db(IFA_NF, f_if) / 10)
        npre = 10 ** ((g_pre + nf_pre) / 10)
        n_in = lambda x: KT0 * (npre + fa - 1) + 0 * x
        h_post = lambda x: _if_filter_s21(designs, if_mhz, x) - 2 * pe_if
    g, nf_fe = cascade(st)
    p_fold = folded_noise(f_if, n_in, ga, h_post)
    nf_adc, snr = adc_nf(f_if, g)
    nf_adc_f, _ = adc_nf(f_if, g, p_fold)
    F = 10 ** (nf_fe / 10) + 10 ** (nf_adc_f / 10)
    amp_out = ADC_FS_DBM + (0 if old_if else 2 * pe_if + ifl)
    return {"f_MHz": round(f / M, 1), "if_MHz": if_mhz, "gain_dB": round(g, 1),
            "nf_frontend_dB": round(nf_fe, 2), "nf_total_dB": round(10 * math.log10(F), 2),
            "nf_no_fold_dB": round(10 * math.log10(10 ** (nf_fe / 10) + 10 ** (nf_adc / 10)), 2),
            "fold_dBm_in_40MHz": round(10 * math.log10(max(p_fold, 1e-30) / 1e-3), 1),
            "adc_snr_dBFS": round(snr, 1), "bank_il_dB": round(bank, 2),
            "adc_clip_input_dBm": round(ADC_FS_DBM - g, 1),
            "ifamp_out_at_fs_dBm": round(amp_out, 1), "lna2": bool(lna2), "lna1": bool(lna1),
            "wide": bool(wide)}


def mixer_in_max(arms, sw, port, designs, f, lna2, pad=None, lim=True, wide=False):
    """Highest power at the LTC5510 input (RF_WB_MIX_RF) for a strong
    in-band signal: the last amplifier saturated, then the lowest loss of
    the path to the mixer, the limiter and the pi pad.
    pad: attenuation of the pi pad (default MIX_PAD); pad=0 and lim=False
    give the level without protection. Bank: the loss of the loop-back
    select and of the bank / wide PE42420 pair is not counted
    (conservative). wide=True: wide filter in place of the bank; the wide
    filter has almost no loss, so there all PE42420 in the path count
    (typical loss, PE_IL): loop-back select and the pair (3 x pe)."""
    pad = MIX_PAD if pad is None else pad
    pe = interp_db(PE_IL, f)
    if wide:
        bank = float(wide_il(f)[0])
    else:
        m, l = bank_path(arms, sw, port, np.array([f]), designs)
        bank = float(-db(m + l)[0])
    if lna2:                 # TQL9092 output -> PE42420 (LNA2 out) -> bank
        psat = TQL_P1DB + PSAT_OVER_P1DB
        loss = pe
    else:                    # PGA-103+ out -> PE42420 (LNA1 out) -> 2 x PE42420 (LNA2 bypass)
        psat = interp_db([(a * 1e9, b) for a, b in PGA_P1DB], f) + PSAT_OVER_P1DB
        loss = 3 * pe
    if wide:
        loss += 3 * pe
    avail = psat - loss - bank
    lim_out = (float(np.interp(avail, [a for a, _ in LIMITER], [b for _, b in LIMITER]))
               if lim else avail)
    return {"f_MHz": round(f / M, 1), "psat_dBm": round(psat, 1),
            "loss_dB": round(loss + bank, 2), "at_limiter_dBm": round(avail, 1),
            "limiter": lim, "pad_dB": pad, "mix_in_max_dBm": round(lim_out - pad, 1)}


# ======================================================================
# RX spurious responses (LTC5510 m x LO +- n x RF = IF)
# ======================================================================
def rx_spurs(arms, sw, port, designs, f, side, f_if, mmax=3, nmax=3):
    """RF frequencies that also convert to f_if (|m| <= mmax, n <= nmax,
    other than the wanted 1x1 and the image), and the bank rejection there
    relative to the wanted signal. Returns the 5 least rejected."""
    lo = f - f_if if side == "low" else f + f_if
    ref = float(db(sum(bank_path(arms, sw, port, np.array([f]), designs)))[0])
    out = []
    for mm in range(0, mmax + 1):
        for n in range(1, nmax + 1):
            for sg in (-1, 1):
                fs = (mm * lo + sg * f_if) / n
                if fs <= 1e6 or mm == n:
                    continue          # m = n: in-band products, mixer data sheet only
                r = ref - float(db(sum(bank_path(arms, sw, port, np.array([fs]), designs)))[0])
                out.append({"m": mm, "n": n, "rf_MHz": round(fs / M, 1), "rej_dB": round(r, 1)})
    out.sort(key=lambda x: x["rej_dB"])
    return out[:5]


# ======================================================================
# TX IQ modulator (ADL5375-05): level, sideband and LO suppression
# ======================================================================
# ADL5375-05 Rev. D Table 1 (VIQ = 1 V p-p differential, LO 0 dBm):
#   LO MHz: (Pout dBm, carrier feed-through dBm, sideband suppression dBc)
ADL_TAB = [(450e6, 0.85, -47.5, -37.6), (900e6, 0.75, -45.1, -52.8),
           (1900e6, 0.53, -40.3, -50.2), (2150e6, 0.73, -39.7, -47.3),
           (2600e6, 0.61, -36.5, -48.3)]
PHA_G = [(50e6, 17.2), (800e6, 15.7), (2e9, 13.5), (3e9, 11.8)]   # PHA-1+ REV F
BB_VPP = 0.96            # 19.2 mA full scale into 50 || (100/2) per leg
SYS_SB_UNCAL = -35.0     # I/Q path mismatch: 1 % resistors, LPF parts, relay
SYS_LO_UNCAL = -40.0     # DC offset from 1 % bias resistor mismatch
CAL_SB, CAL_LO = -45.0, -50.0   # DECISIONS.md 14 (calibrated, worst case)
# Pi pad after the TX pre-driver (sheet 07): 3 dB (300 / 18 / 300 ohm, review
# round 3 m6; it was 6 dB, 150 / 36 / 150 ohm).
PRE_PAD = 3.05
# Review round 3 M4: a PE42420 pair after the PHA-1+ selects the 2 m
# harmonic LPF (mixer mode) or a through line (IQ modes): two PE42420
# losses between the driver and RF_WB_TX_OUT.
OUT_SW = 2


def adl(f):
    xs = [a for a, *_ in ADL_TAB]
    col = lambda k: float(np.interp(f, xs, [r[k] for r in ADL_TAB]))
    return col(1), col(2), col(3)


def tx_iq(arms, sw, port, designs, offsets=(0, 10e6, 20e6, 30e6, 40e6, 50e6)):
    lo_b, hi_b = arms[port]["band"]
    fs = np.linspace(lo_b, hi_b, 9)
    rows = []
    for fbb in offsets:
        worst_sb_u = worst_sb_c = worst_lo_u = worst_lo_c = -999.0
        lvl = []
        for f in fs:
            ref = float(db(sum(bank_path(arms, sw, port, np.array([f]), designs)))[0])
            best = None
            for sg in ((-1, 1) if fbb else (1,)):
                flo = f + sg * fbb               # LO on one side of the carrier
                fim = f + sg * 2 * fbb
                pout, cft, sb = adl(flo)
                pout += 20 * math.log10(BB_VPP / 1.0)
                a_im = ref - float(db(sum(bank_path(arms, sw, port, np.array([fim]), designs)))[0])
                a_lo = ref - float(db(sum(bank_path(arms, sw, port, np.array([flo]), designs)))[0])
                sb_u = 10 * math.log10(10 ** (sb / 10) + 10 ** (SYS_SB_UNCAL / 10)) - a_im
                lo_u = 10 * math.log10(10 ** ((cft - pout) / 10) + 10 ** (SYS_LO_UNCAL / 10)) - a_lo
                cand = (max(sb_u, lo_u), sb_u, CAL_SB - a_im, lo_u, CAL_LO - a_lo, pout)
                if best is None or cand[0] < best[0]:
                    best = cand
            _, sb_u, sb_c, lo_u, lo_c, pout = best
            worst_sb_u, worst_sb_c = max(worst_sb_u, sb_u), max(worst_sb_c, sb_c)
            worst_lo_u, worst_lo_c = max(worst_lo_u, lo_u), max(worst_lo_c, lo_c)
            g = interp_db(PHA_G, f)
            pe = interp_db(PE_IL, f)
            # LPF 0.3 dB, pre-driver PGA-103+ with 3 dB pad, PE42420, bank, PHA-1+,
            # output PE42420 pair (M4)
            pre = (float(pga([f])[0]) - PRE_PAD - 2 * pe if arms[port].get("pre", True)
                   else -2 * pe)                      # bypass: two PE42420
            lvl.append(pout - 0.3 + pre - pe + ref + g - OUT_SW * pe)
        rows.append({"f_bb_MHz": fbb / M, "sideband_uncal_dBc": round(worst_sb_u, 1),
                     "sideband_cal_dBc": round(worst_sb_c, 1),
                     "lo_uncal_dBc": round(worst_lo_u, 1), "lo_cal_dBc": round(worst_lo_c, 1),
                     "pout_dBm_min_max": (round(min(lvl), 1), round(max(lvl), 1))})
    return rows


# ======================================================================
# Main
# ======================================================================
# Candidate variants per design: (n resonators, resonator L, traps, design
# bandwidth factor). Each variant: (1) differential evolution over all
# values, (2) inductors snapped to stocked values, (3) capacitors optimised
# again around the result, (4) capacitors snapped to stocked values. Then a
# part-tolerance Monte Carlo judges the variants (soft score: worst-case
# image rejection minus penalties for worst-case loss above ilmax + 3 dB and
# 5 % return loss below 8 dB). All variants go to wb_filters_candidates.json.
CANDIDATES = {
    "lc_145": [(n, L, 0, bf) for n in (3, 4) for L in (68e-9, 100e-9) for bf in (1.0,)],
    "lc_435": [(4, 15e-9, 0, 1.0), (4, 22e-9, 0, 1.0)],
    # hplp: (number of traps, trap L, LPF order, -)
    "lc_1270": [(nt, L, nl, 1.0) for nt in (4, 5) for L in (5.6e-9,) for nl in (3, 5)],
    "lc_1580": [(nt, L, nl, 1.0) for nt in (4, 5) for L in (5.6e-9,) for nl in (3, 5)],
    "lc_1690": [(nt, L, nl, 1.0) for nt in (4, 5) for L in (5.6e-9,) for nl in (3, 5)],
    "if_rx_bpf140": [(n, L, t, 1.0) for n in (4, 5) for L in (68e-9, 100e-9) for t in (0, 1)],
}
WORKERS = 6        # machine limit (noise): at most 6 worker processes


def optimise_de_all(lad0, mask, env, ilmax, maxiter, span=0.6):
    """DE over all values (inductors continuous)."""
    from scipy.optimize import differential_evolution
    gp = np.linspace(mask["pass"][0], mask["pass"][1], 25)
    gs = [(np.linspace(a, b, 9), att) for a, b, att in mask["stop"]]

    def obj(x):
        lad = rebuild(lad0, list(np.exp(x)))
        s21, s11 = sparams(lad, gp, env)
        a = db(s21); r = db(s11)
        ref = a.max()
        short = max(att - (ref - db(sparams(lad, f, env)[0]).max()) for f, att in gs)
        return max(short, 0) + 10 * max(-a.min() - ilmax, 0) \
            + 3 * max(r.max() + mask["rl"], 0) + 0.5 * (a.max() - a.min())
    x0 = np.log(values(lad0))
    r = differential_evolution(obj, [(x - span, x + span) for x in x0], x0=x0, popsize=12,
                               maxiter=maxiter, tol=1e-7, seed=1, polish=True)
    return rebuild(lad0, list(np.exp(r.x)))


def snap_l(lad, ind):
    v = [min(ind.values, key=lambda y: abs(math.log(y / x))) if k == "L" else x
         for x, k in zip(values(lad), kinds(lad))]
    return rebuild(lad, v)


def design_one(args):
    name, cand, nmc = args
    d = LC_DESIGNS[name]
    n, L, traps, bwf = cand
    ind = IND[d["ind"]]
    env = Env(ind)
    L = min(ind.values, key=lambda x: abs(math.log(x / L)))
    if d.get("topology") == "hplp":
        lo_b, hi_b = d["mask"]["pass"]
        img = d["mask"]["stop"][0][:2]
        lad0 = hplp_start(lo_b, hi_b, img, n, traps, L)    # n = traps, traps = LPF order
        traps = 0
    else:
        lad0 = topc_start(d["f0"], d["bw"] * bwf, n, L)
    if traps:
        (a1, b1, _), (a2, b2, _) = d["mask"]["stop"][:2]
        if a2 < d["f0"] / 4:                      # one image band only
            a2, b2 = 2 * d["f0"] - b1, 2 * d["f0"] - a1
        Lt = min(ind.values, key=lambda x: abs(math.log(x / d.get("Lt", 10e-9))))
        lad0 = add_traps(lad0, 0.5 * (a1 + b1), 0.5 * (a2 + b2), Lt)
    for fz in d.get("trap_at", []):            # extra traps at fixed frequencies
        Lt = min(ind.values, key=lambda x: abs(math.log(x / d.get("Lt", 10e-9))))
        Ct = 1 / ((2 * math.pi * fz) ** 2 * (Lt + VIA_L))
        lad0 = lad0[:-1] + [("pLsC", Lt, Ct), lad0[-1]]
    it = 60 if QUICK else 200
    lad = optimise_de_all(lad0, d["mask"], env, d["ilmax"], it)
    lad = snap_l(lad, ind)
    lad = optimise_de(lad, d["mask"], env, d["ilmax"], maxiter=it // 2, span=0.3)
    lad = realise_de(lad, d["mask"], env, ind, d["ilmax"] + 0.3)
    rep = report(lad, d["mask"], ind, nmc)
    return name, cand, dict(ind=d["ind"], lad=lad, report=rep)


def score(rep, ilmax):
    img = min(s["att_mc"] for s in rep["stop"][:2])
    return img - 3 * max(rep["il_mc"] - (ilmax + 3), 0) - 2 * max(8 - rep["rl_mc"], 0)


def design_all(nmc, only=None):
    from concurrent.futures import ProcessPoolExecutor, as_completed
    names = [n for n in LC_DESIGNS if only is None or n in only]
    jobs = [(n, c, 80) for n in names for c in CANDIDATES[n]]
    best, allc = {}, []
    with ProcessPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(design_one, j) for j in jobs]
        for fu in as_completed(futs):
            name, cand, dd = fu.result()
            sc = score(dd["report"], LC_DESIGNS[name]["ilmax"])
            r = dd["report"]
            allc.append({"name": name, "cand": cand, "score": sc, "ladder": dd["lad"],
                         "report": r})
            json.dump(allc, open(os.path.join(HERE, "wb_filters_candidates%s.json"
                                              % ("_" + "_".join(sorted(names))
                                                 if only else "")), "w"),
                      indent=1, default=float)
            print(f"  cand {name} n{cand[0]} L{cand[1]*1e9:.1f} trap{cand[2]} bw{cand[3]}: "
                  f"score {sc:.1f} IL {r['il_nom']:.1f}/{r['il_mc']:.1f} RL {r['rl_nom']:.1f}/"
                  f"{r['rl_mc']:.1f} img {[round(x['att_nom'], 1) for x in r['stop'][:2]]}/"
                  f"{[round(x['att_mc'], 1) for x in r['stop'][:2]]}", flush=True)
            if name not in best or sc > best[name][0]:
                best[name] = (sc, cand, dd)
    out = {}
    for name in names:
        sc, cand, dd = best[name]
        ind = IND[dd["ind"]]
        dd["report"] = report(dd["lad"], LC_DESIGNS[name]["mask"], ind, nmc)
        dd["candidate"] = {"n": cand[0], "L_nH": round(cand[1] * 1e9, 2), "traps": cand[2],
                           "bw_factor": cand[3], "score": sc}
        out[name] = dd
        rep = dd["report"]
        print(f"{name}: n{cand[0]} L{cand[1]*1e9:.1f} trap{cand[2]}: IL nom {rep['il_nom']:.2f} "
              f"/ MC {rep['il_mc']:.2f} / sens {rep['il_sens']:.2f} dB, RL nom {rep['rl_nom']:.1f}"
              f" / MC(5%) {rep['rl_mc']:.1f} / sens {rep['rl_sens']:.1f} dB; stops "
              + ", ".join(f"{s['band_MHz'][0]:.0f}-{s['band_MHz'][1]:.0f}: "
                          f"{s['att_nom']:.1f}/{s['att_mc']:.1f}/{s['att_sens']:.1f}"
                          for s in rep["stop"]), flush=True)
    return out


def report(lad, mask, ind, nmc):
    rep = {"mc_runs": nmc}
    for tag, par in (("mc", False), ("sens", True)):
        envs = mc_envs(lad, ind, nmc if tag == "mc" else max(nmc // 3, 20), parasitics=par)
        gp = np.linspace(*mask["pass"], 41)
        res = []
        for e in envs:
            s21, s11 = sparams(lad, gp, e)
            res.append((db(s21), db(s11)))
        if tag == "mc":
            rep.update({"il_nom": float(-res[0][0].min()), "rl_nom": float(-res[0][1].max()),
                        "ripple_nom": float(res[0][0].max() - res[0][0].min()), "stop": []})
        rep[f"il_{tag}"] = float(max(-r[0].min() for r in res))
        rep[f"rl_{tag}"] = float(np.percentile([-r[1].max() for r in res], 5))
        for i, (a, b, att) in enumerate(mask["stop"]):
            f = np.linspace(a, b, 21)
            vals = []
            for e, r in zip(envs, res):
                s, _ = sparams(lad, f, e)
                vals.append(float(r[0].max() - db(s).max()))
            if tag == "mc":
                rep["stop"].append({"band_MHz": (a / M, b / M), "goal": att,
                                    "att_nom": vals[0], "att_mc": float(min(vals))})
            else:
                rep["stop"][i]["att_sens"] = float(min(vals))
    return rep


def cascade_only():
    """Compute only the RX cascade and the mixer input overdrive again, with
    the LC designs of wb_filters.json (no redesign, no new ladder values).
    Writes the 'cascade' and 'mix_in_max' entries of rx_bank."""
    path = os.path.join(HERE, "wb_filters.json")
    res = json.load(open(path))
    designs = {n: dict(ind=d["inductor_family"], lad=[tuple(a) for a in d["ladder"]],
                       report=d["report"]) for n, d in res["lc"].items()}
    sw = Switch()
    worst = None
    for port, a in ARMS_RX.items():
        if not a["band"]:
            continue
        lo, hi = a["band"]
        lna2 = lo > LNA2_MIN
        ent = res["rx_bank"][port]
        ifm = ent.get("if_MHz", a.get("if_mhz", 60))
        ent["cascade"] = [rx_cascade(ARMS_RX, sw, port, designs, ff, lna2, ifm)
                          for ff in (lo, 0.5 * (lo + hi), hi)]
        mx = [mixer_in_max(ARMS_RX, sw, port, designs, ff, lna2)
              for ff in np.linspace(lo, hi, 11)]
        ent["mix_in_max"] = max(mx, key=lambda r: r["mix_in_max_dBm"])
        nopad = mixer_in_max(ARMS_RX, sw, port, designs, ent["mix_in_max"]["f_MHz"] * M,
                             lna2, pad=0.0, lim=False)
        c = ent["cascade"][1]
        o = rx_cascade(ARMS_RX, sw, port, designs, 0.5 * (lo + hi), lo > 1e9, ifm, old_if=True)
        ent["cascade_before_review3"] = o
        print(f"rx {port} before review 3: NF {o['nf_total_dB']} dB (no folding "
              f"{o['nf_no_fold_dB']}), gain {o['gain_dB']} dB")
        print(f"rx {port} {lo/M:.0f}-{hi/M:.0f}: NF {c['nf_total_dB']} dB (no folding "
              f"{c['nf_no_fold_dB']}; front end "
              f"{c['nf_frontend_dB']}), gain {c['gain_dB']} dB, ADC clip "
              f"{c['adc_clip_input_dBm']} dBm; mixer input max "
              f"{ent['mix_in_max']['mix_in_max_dBm']:+.1f} dBm with limiter and pad "
              f"({nopad['mix_in_max_dBm']:+.1f} dBm without) at "
              f"{ent['mix_in_max']['f_MHz']} MHz")
        if lna2 and lo < 1e9:                 # 430-440 MHz: the three LNA settings
            ent["lna_modes"] = {}
            for tag, l1, l2 in (("lna1+lna2", True, True), ("lna2 only", False, True),
                                ("lna1 only", True, False)):
                r = rx_cascade(ARMS_RX, sw, port, designs, 0.5 * (lo + hi), l2, ifm, lna1=l1)
                ent["lna_modes"][tag] = r
                print(f"    {tag}: NF {r['nf_total_dB']} dB, gain {r['gain_dB']} dB, "
                      f"ADC clip {r['adc_clip_input_dBm']} dBm")
        v = ent["mix_in_max"]["mix_in_max_dBm"]
        worst = v if worst is None else max(worst, v)
    res["rx_wide"] = rx_wide(designs, sw)
    worst = max(worst, res["rx_wide"]["mix_in_max"]["mix_in_max_dBm"])
    json.dump(res, open(path, "w"), indent=1, default=float)
    print(f"worst mixer input {worst:+.1f} dBm (limit {MIX_IN_LIMIT:+.1f} dBm, abs max +15 dBm)")
    return 0 if worst < MIX_IN_LIMIT else 1


WIDE_FREQS = [50e6, 75e6, 100e6, 145e6, 300e6, 435e6, 1000e6, 1575e6, 2440e6, 3000e6, 4000e6]
WIDE_IF140_BELOW = 100e6     # planner rule (software/tuning/xqsdr_tuning.py)


def rx_wide(designs, sw):
    """Wide path: gain, noise figure, ADC clip level (calc/wb_wide.json
    filter). LNA settings as on the arms: LNA1 on, LNA2 from 430 MHz
    (its 330 MHz high-pass). IF: 140 MHz below 100 MHz, else 60 MHz (the
    planner rule). No image rejection: the image is in the pass band."""
    out = {"note": "wide path (PE42420 pair, wb_wide.json); LNA1 on, LNA2 above "
                   f"{LNA2_MIN / M:.0f} MHz; image rejection about 0 dB", "cascade": []}
    for f in WIDE_FREQS:
        ifm = 140 if f < WIDE_IF140_BELOW else 60
        c = rx_cascade(ARMS_RX, sw, "RF1", designs, f, f > LNA2_MIN, ifm, wide=True)
        out["cascade"].append(c)
        print(f"rx wide {f/M:6.0f} MHz IF {ifm}: NF {c['nf_total_dB']} dB (front end "
              f"{c['nf_frontend_dB']}), gain {c['gain_dB']} dB, ADC clip "
              f"{c['adc_clip_input_dBm']} dBm, filter IL {c['bank_il_dB']} dB")
    mx = [mixer_in_max(ARMS_RX, sw, "RF1", designs, f, f > LNA2_MIN, wide=True)
          for f in np.geomspace(50e6, 4000e6, 41)]
    out["mix_in_max"] = max(mx, key=lambda r: r["mix_in_max_dBm"])
    # LNA2 bypassed above 430 MHz (a register setting the planner does not
    # use): PGA-103+ is the last stage, information only (firmware rule
    # in firmware/NOTES.md 3.12 when it is above the design limit)
    mx2 = [mixer_in_max(ARMS_RX, sw, "RF1", designs, f, False, wide=True)
           for f in np.geomspace(430e6, 4000e6, 21)]
    out["mix_in_max_lna1_only_above_430MHz"] = max(mx2, key=lambda r: r["mix_in_max_dBm"])
    print(f"rx wide: mixer input max {out['mix_in_max']['mix_in_max_dBm']:+.1f} dBm at "
          f"{out['mix_in_max']['f_MHz']} MHz (limiter and pad); LNA1 only above 430 MHz: "
          f"{out['mix_in_max_lna1_only_above_430MHz']['mix_in_max_dBm']:+.1f} dBm at "
          f"{out['mix_in_max_lna1_only_above_430MHz']['f_MHz']} MHz")
    return out


def main():
    if "--cascade-only" in sys.argv:
        sys.exit(cascade_only())
    nmc = 60 if QUICK else 200
    only = None
    if "--only" in sys.argv:            # redesign only these, keep the others
        only = sys.argv[sys.argv.index("--only") + 1].split(",")
    designs = {}
    if "--bank-only" in sys.argv or only:       # keep the LC designs of wb_filters.json
        old = json.load(open(os.path.join(HERE, "wb_filters.json")))["lc"]
        designs = {n: dict(ind=d["inductor_family"], lad=[tuple(a) for a in d["ladder"]],
                           report=d["report"], candidate=d.get("candidate"))
                   for n, d in old.items() if n in LC_DESIGNS}
    if "--bank-only" not in sys.argv:
        designs.update(design_all(nmc, only))
    # Part merges of merge.py (PLAN.md S8, part_merges.json): values already
    # on the board, checked with the same Monte Carlo. With --bank-only the
    # reports are computed again: the part table (GJM, tolerances) can have
    # changed since the design run.
    import merge
    for name, d in designs.items():
        lad = merge.wb_ladder(name, d["lad"])
        if lad != [tuple(a) for a in d["lad"]] or "--bank-only" in sys.argv:
            d["lad"] = lad
            d["report"] = report(lad, LC_DESIGNS[name]["mask"], IND[d["ind"]], nmc)
            print(f"{name}: report computed again", flush=True)
    sw = Switch()
    result = {"generated_by": "calc/wb_filters.py", "if_MHz": IF0 / M,
              "lc": {}, "saw": {}, "rx_bank": {}, "tx_bank": {}}
    for name, d in designs.items():
        result["lc"][name] = {"inductor_family": d["ind"], "candidate": d.get("candidate"),
                              "ladder": [list(a) for a in d["lad"]],
                              "report": d["report"]}
    for name, d in SAW.items():
        result["saw"][name] = {k: v for k, v in d.items() if k not in ("stop", "skirt")}
    for bank, arms, lna2_ghz in (("rx_bank", ARMS_RX, True), ("tx_bank", ARMS_TX, False)):
        for port, a in arms.items():
            ent = {k: v for k, v in a.items() if k != "band"}
            if a["band"]:
                lo, hi = a["band"]
                ent["band_MHz"] = (lo / M, hi / M)
                fs = np.linspace(lo, hi, 21)
                m, l = bank_path(arms, sw, port, fs, designs)
                ent["bank_il_dB"] = (round(float(-db(m + l).max()), 2),
                                     round(float(-db(m + l).min()), 2))
                n_lna = (2 if lo > LNA2_MIN else 1) if lna2_ghz else 0
                if bank == "tx_bank" and a.get("src") == "iq":
                    ent["tx_iq"] = tx_iq(arms, sw, port, designs)
                    best = min(ent["tx_iq"], key=lambda r: max(r["sideband_cal_dBc"],
                                                               r["lo_cal_dBc"]))
                    ent["tx_iq_best_offset_MHz"] = best["f_bb_MHz"]
                    print(f"{bank} {port} {lo/M:.0f}-{hi/M:.0f} IQ: bank IL {ent['bank_il_dB']}"
                          + "".join(f"\n    f_bb {r['f_bb_MHz']:4.0f}: SB {r['sideband_uncal_dBc']}"
                                    f"/{r['sideband_cal_dBc']} LO {r['lo_uncal_dBc']}/"
                                    f"{r['lo_cal_dBc']} dBc (uncal/cal) Pout "
                                    f"{r['pout_dBm_min_max']} dBm" for r in ent["tx_iq"]))
                    result[bank][port] = ent
                    continue
                ifm = a.get("if_mhz", 60) if bank == "rx_bank" else 60
                ent["if_MHz"] = ifm
                ent["image"] = image_table(arms, sw, port, designs, n_lna=n_lna, ifs=IFS[ifm])
                print(f"{bank} {port} {lo/M:.0f}-{hi/M:.0f}: bank IL {ent['bank_il_dB']} dB, "
                      "image worst " + ", ".join(
                          f"IF{r['if_MHz']:.0f}: {r['worst_dB']} dB @{r['worst_at_MHz']}"
                          f" (LO {r['lo_rej_worst_dB']})"
                          for r in ent["image"]))
                if bank == "rx_bank":
                    lna2 = lo > LNA2_MIN
                    ent["cascade"] = [rx_cascade(arms, sw, port, designs, ff, lna2, ifm)
                                      for ff in (lo, 0.5 * (lo + hi), hi)]
                    ent["mix_in_max"] = max(
                        (mixer_in_max(arms, sw, port, designs, ff, lna2)
                         for ff in np.linspace(lo, hi, 11)),
                        key=lambda r: r["mix_in_max_dBm"])
                    fc = 0.5 * (lo + hi)
                    pf = ent["image"][1]["per_freq"]
                    side = min(pf, key=lambda x: abs(x[0] * M - fc))[1]
                    ent["lo_side_centre"] = side
                    ent["spurs"] = rx_spurs(arms, sw, port, designs, fc, side,
                                            IF1 if ifm == 140 else IF0)
                    c = ent["cascade"][1]
                    print(f"    NF {c['nf_total_dB']} dB (front end {c['nf_frontend_dB']}), "
                          f"gain {c['gain_dB']} dB, ADC clip {c['adc_clip_input_dBm']} dBm, "
                          f"SNR {c['adc_snr_dBFS']} dBFS; worst spur {ent['spurs'][0]}")
            result[bank][port] = ent
    result["rx_wide"] = rx_wide(designs, sw)
    json.dump(result, open(os.path.join(HERE, "wb_filters.json"), "w"), indent=1,
              default=float)
    print("wrote wb_filters.json")


if __name__ == "__main__":
    main()
