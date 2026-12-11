#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Inductor and capacitor models from datasheet data, and the JLC part table.

Inductor model (same topology as the Coilcraft lumped model, Document 158):

    o--[Rs]--+--[Ra(f)]--[L]--+--o        Ra(f) = a * f**alpha
             |                |
             +--[R1]--[Cp]----+

Sources:
  - Coilcraft 1812CS: Document 158-17 (R1, R2 = Rs, C = Cp, L, k = a, alpha 0.5).
  - Murata LQW2UAS: reference specification JELF243A-0085J (Q min at the Q test
    frequency, DCR max, SRF min) and the measured Q curve of LQW2UAS4R7J00
    (Q about 24 from 10 to 30 MHz, so Ra rises about linearly with f: alpha 1).
  - Murata LQW18AN: reference specification (Q min at 100-250 MHz, DCR max,
    SRF min). No curve is available; alpha 0.5 (skin effect) is conservative.
  - XR2929SQ (copy of Coilcraft 2929SQ air core): JLC data "Q 180 at 50 MHz".
    The copy is not measured, so the model uses Q 120 at 50 MHz, alpha 0.5.
  - Coilcraft 1812SMS air core (PA LPF trims): same air-core model.

For the Murata parts: Rs = DCR max. The constant a makes Q at the Q test
frequency equal to TYP_OVER_MIN * Q min (the LQW2UAS4R7 curve shows about
1.2 x Q min). Cp comes from 1.25 x SRF min (the curve of LQW2UAS4R7 shows the
SRF near 1.8 x SRF min; 1.25 is a conservative middle value).

Capacitor model: C0G, constant Q = QC, series ESL.
"""
import math
import numpy as np

TYP_OVER_MIN = 1.2
SRF_FACTOR = 1.25

# --- Murata LQW2UAS (1008, ceramic core): L nH, Q min, Q test MHz, DCR max, SRF min MHz
LQW2UAS_DS = [
    (22, 55, 350, 0.12, 2400), (33, 60, 350, 0.14, 1600), (39, 60, 350, 0.15, 1500),
    (47, 65, 350, 0.16, 1500), (56, 65, 350, 0.18, 1300), (68, 65, 350, 0.20, 1300),
    (82, 60, 350, 0.22, 1000), (100, 60, 350, 0.56, 1000), (120, 60, 350, 0.63, 950),
    (150, 45, 100, 0.70, 850), (180, 45, 100, 0.77, 750), (220, 45, 100, 0.84, 700),
    (270, 45, 100, 0.91, 600), (330, 45, 100, 1.05, 570), (390, 45, 100, 1.12, 500),
    (470, 45, 100, 1.19, 450), (560, 45, 100, 1.33, 415), (620, 45, 100, 1.40, 375),
    (680, 45, 100, 1.47, 375), (750, 45, 100, 1.54, 360), (820, 45, 100, 1.61, 350),
    (910, 35, 50, 1.68, 320), (1000, 35, 50, 1.75, 290), (1200, 35, 50, 2.0, 210),
    (1500, 28, 50, 2.3, 120), (1800, 28, 50, 2.6, 140), (2200, 28, 50, 2.8, 130),
    (2700, 22, 25, 3.2, 110), (3300, 22, 25, 3.4, 90), (3900, 20, 25, 3.6, 70),
    (4700, 20, 25, 4.0, 60),
    # 5.6 uH: newer part (LQW2UAS5R6J0CL), not in JELF243A-0085J. DCR 4 ohm from
    # JLC. Q and SRF are estimates (same as 4.7 uH, SRF scaled by sqrt(L)).
    (5600, 20, 25, 4.0, 55),
]

# --- Murata LQW18AN (0603, ceramic core)
LQW18AN_DS = [
    (22, 40, 250, 0.17, 4600), (27, 40, 250, 0.21, 3700), (33, 40, 250, 0.23, 3200),
    (39, 40, 250, 0.26, 2800), (47, 38, 200, 0.29, 2600), (56, 38, 200, 0.35, 2400),
    (68, 38, 200, 0.38, 2200), (82, 34, 150, 0.60, 2000), (100, 34, 150, 0.68, 1800),
    (120, 32, 150, 1.3, 1600), (150, 32, 150, 1.5, 1400), (180, 25, 100, 2.2, 1300),
    (220, 25, 100, 2.5, 1200), (270, 25, 100, 3.4, 960), (330, 30, 100, 5.5, 800),
    (390, 30, 100, 6.2, 750), (470, 30, 100, 7.0, 700),
]

# --- Coilcraft 1812CS, Document 158-17: part, R1, R2, C pF, L uH, k
CC1812CS = [
    ("102", 58, 1.2, 0.143, 1.005, 4.23e-4), ("122", 63, 1.2, 0.148, 1.220, 5.28e-4),
    ("152", 72, 1.6, 0.135, 1.520, 5.76e-4), ("182", 72, 2.0, 0.127, 1.820, 6.21e-4),
    ("222", 80, 2.2, 0.150, 2.250, 8.60e-4), ("272", 68, 3.2, 0.123, 2.700, 9.80e-4),
    ("332", 81, 3.8, 0.120, 3.330, 1.12e-3), ("392", 121, 5.0, 0.118, 3.950, 1.12e-3),
    ("472", 85, 5.4, 0.122, 4.775, 1.80e-3), ("562", 198, 5.7, 0.165, 5.700, 2.01e-3),
    ("682", 203, 6.6, 0.166, 6.800, 2.58e-3), ("822", 212, 7.0, 0.202, 8.200, 3.30e-3),
    ("103", 244, 7.7, 0.210, 10.00, 4.98e-3),
]

# --- TDK NLV32T-xxxJ-PF (1210, ferrite core wirewound, +-5 %): L nH, Q min,
# Q test MHz, DCR max, SRF min MHz. Source: TDK catalogue
# "inductor_commercial_standard_nlv32-pf_en" (20170920), electrical
# characteristics table and Q frequency characteristics graph (page 9).
# The graph shows Q 25-35 at 1-2 MHz and the peak (about 40) at 3-5 MHz for
# 1.5-6.8 uH. Model: Rs = DCR max, Q = 1.2 x Q min at the test frequency,
# alpha 1.5 (core loss); the model stays below the typical graph at
# 0.5-1.7 MHz (Q 9-25 for 4.7 uH), so it is conservative. Only the values in
# JLC stock (JLC_L) are listed. Note: the catalogue page carries the TDK
# banner "will be or have been stopped production"; JLC stock on
# 2026-12-11 is 2000-88000 per value.
NLV32_DS = [
    (1500, 30, 7.96, 0.85, 85), (1800, 30, 7.96, 0.90, 80), (2200, 30, 7.96, 1.0, 75),
    (4700, 30, 7.96, 1.5, 50), (5600, 30, 7.96, 1.6, 45), (6800, 30, 7.96, 1.8, 40),
    (10000, 30, 2.52, 2.1, 30), (15000, 30, 2.52, 2.8, 20), (18000, 30, 2.52, 3.3, 20),
]

# --- Air core: L nH, DCR ohm, SRF MHz (XR2929SQ from JLC data; 1812SMS typical)
AIR_DS = [
    (22, 0.004, 3000), (33, 0.005, 2500), (47, 0.006, 2000), (56, 0.007, 1800),
    (68, 0.008, 1600), (82, 0.009, 1500), (100, 0.010, 1300), (120, 0.011, 1200),
    (330, 0.012, 700), (360, 0.0135, 620), (390, 0.014, 600), (430, 0.015, 560),
    (500, 0.0165, 520),
]
AIR_Q50 = 120.0

# JLC parts in stock on 2026-12-10 (code, stock). Only values with stock >= 50.
# Key: (family, L nH)
JLC_L = {
    ("LQW2UAS", 33): ("LQW2UAS33NG0CL", "C2043161", 1908),
    ("LQW2UAS", 47): ("LQW2UAS47NG0CL", "C2043907", 1482),
    ("LQW2UAS", 56): ("LQW2UAS56NJ00L", "C701162", 210),
    ("LQW2UAS", 68): ("LQW2UAS68NG00L", "C703709", 3222),
    ("LQW2UAS", 82): ("LQW2UAS82NG00L", "C703708", 1522),
    ("LQW2UAS", 100): ("LQW2UASR10G0CL", "C1330579", 1619),
    ("LQW2UAS", 120): ("LQW2UASR12G00L", "C703706", 1993),
    ("LQW2UAS", 150): ("LQW2UASR15J0CL", "C2043109", 1769),
    ("LQW2UAS", 180): ("LQW2UASR18J00L", "C162664", 981),
    ("LQW2UAS", 220): ("LQW2UASR22F0CL", "C3223998", 1694),
    ("LQW2UAS", 270): ("LQW2UASR27J00L", "C703705", 1310),
    ("LQW2UAS", 330): ("LQW2UASR33G0CL", "C6584871", 1945),
    ("LQW2UAS", 560): ("LQW2UASR56G00L", "C1333056", 2406),
    ("LQW2UAS", 750): ("LQW2UASR75F0CL", "C1330283", 1772),
    ("LQW2UAS", 820): ("LQW2UASR82G00L", "C1333055", 773),
    ("LQW2UAS", 910): ("LQW2UASR91J00L", "C1330716", 207),
    ("LQW2UAS", 1000): ("LQW2UAS1R0J00L", "C703715", 1640),
    ("LQW2UAS", 1500): ("LQW2UAS1R5G0CL", "C2044316", 1005),
    ("LQW2UAS", 2200): ("LQW2UAS2R2J00L", "C703712", 471),
    ("LQW2UAS", 3300): ("LQW2UAS3R3J0CL", "C5788453", 65),
    ("LQW2UAS", 4700): ("LQW2UAS4R7J00L", "C703710", 1312),
    ("LQW2UAS", 5600): ("LQW2UAS5R6J0CL", "C3224634", 1415),
    ("LQW18AN", 22): ("LQW18AN22NG00D", "C84341", 6260),
    ("LQW18AN", 27): ("LQW18AN27NG00D", "C148128", 9769),
    ("LQW18AN", 33): ("LQW18AN33NG00D", "C98073", 29991),
    ("LQW18AN", 39): ("LQW18AN39NG00D", "C86134", 7924),
    ("LQW18AN", 47): ("LQW18AN47NG00D", "C98076", 33604),
    ("LQW18AN", 56): ("LQW18AN56NG00D", "C98079", 11955),
    ("LQW18AN", 68): ("LQW18AN68NG00D", "C86135", 34227),
    ("LQW18AN", 82): ("LQW18AN82NG00D", "C98085", 12493),
    ("LQW18AN", 100): ("LQW18ANR10G00D", "C98088", 21357),
    ("LQW18AN", 120): ("LQW18ANR12G00D", "C86138", 8801),
    ("LQW18AN", 150): ("LQW18ANR15G00D", "C113131", 19002),
    ("LQW18AN", 180): ("LQW18ANR18G00D", "C98091", 9629),
    ("LQW18AN", 220): ("LQW18ANR22G00D", "C86139", 32507),
    ("LQW18AN", 270): ("LQW18ANR27G00D", "C98092", 8255),
    ("LQW18AN", 330): ("LQW18ANR33G00D", "C162651", 17228),
    ("LQW18AN", 390): ("LQW18ANR39G00D", "C98095", 20049),
    ("LQW18AN", 470): ("LQW18ANR47G00D", "C113132", 7769),
    ("1812CS", 1500): ("1812CS-152XJBC", "C49201019", 341),
    ("1812CS", 3300): ("1812CS-332XJLC", "C38021502", 302),
    ("1812CS", 10000): ("1812CS-103XJLC", "C22416456", 173),
    ("NLV32", 1500): ("NLV32T-1R5J-PF", "C76837", 574),
    ("NLV32", 1800): ("NLV32T-1R8J-PF", "C41039", 33581),
    ("NLV32", 2200): ("NLV32T-2R2J-PF", "C89016", 5810),
    ("NLV32", 4700): ("NLV32T-4R7J-PF", "C76842", 28259),
    ("NLV32", 5600): ("NLV32T-5R6J-PF", "C87563", 2215),
    ("NLV32", 6800): ("NLV32T-6R8J-PF", "C89023", 1932),
    ("NLV32", 10000): ("NLV32T-100J-PF", "C76835", 88049),
    ("NLV32", 15000): ("NLV32T-150J-PF", "C89013", 2231),
    ("NLV32", 18000): ("NLV32T-180J-PF", "C250177", 2211),
    ("AIR", 360): ("XR2929SQ-361JLC", "C42418224", 543),
    ("AIR", 390): ("XR2929SQ-391JLC", "C42418225", 2183),
    ("AIR", 430): ("XR2929SQ-431JLC", "C42418226", 356),
    ("AIR", 500): ("XR2929SQ-501JLC", "C42418227", 170),
}

def l_tol(family, L_nH):
    """Tolerance (fraction) of the stocked grade: F 1 %, G 2 %, J 5 %."""
    key = (family, int(round(L_nH)))
    if key not in JLC_L or family not in ("LQW2UAS", "LQW18AN"):
        return 0.05
    return {"F": 0.01, "G": 0.02, "J": 0.05}.get(JLC_L[key][0][10], 0.05)


def stock_values(family):
    """Sorted L values (H) with JLC stock for the family."""
    return sorted(k[1] * 1e-9 for k in JLC_L if k[0] == family)


class Family:
    """Interpolated inductor model of one part family."""

    def __init__(self, name):
        self.name = name
        rows = []
        if name in ("LQW2UAS", "LQW18AN"):
            alpha = 1.0 if name == "LQW2UAS" else 0.5
            ds = LQW2UAS_DS if name == "LQW2UAS" else LQW18AN_DS
            for Ln, qmin, fq, dcr, srf in ds:
                L = Ln * 1e-9
                fq *= 1e6
                rt = 2 * math.pi * fq * L / (TYP_OVER_MIN * qmin)
                a = max(rt - dcr, 0.0) / fq ** alpha
                cp = 1 / ((2 * math.pi * SRF_FACTOR * srf * 1e6) ** 2 * L)
                rows.append((L, dcr, a, alpha, 0.0, cp))
        elif name == "NLV32":
            for Ln, qmin, fq, dcr, srf in NLV32_DS:
                L = Ln * 1e-9
                fq *= 1e6
                rt = 2 * math.pi * fq * L / (TYP_OVER_MIN * qmin)
                a = max(rt - dcr, 0.0) / fq ** 1.5
                cp = 1 / ((2 * math.pi * SRF_FACTOR * srf * 1e6) ** 2 * L)
                rows.append((L, dcr, a, 1.5, 0.0, cp))
        elif name == "1812CS":
            for _, r1, r2, c, l, k in CC1812CS:
                rows.append((l * 1e-6, r2, k, 0.5, float(r1), c * 1e-12))
        elif name == "AIR":
            for Ln, dcr, srf in AIR_DS:
                L = Ln * 1e-9
                rt = 2 * math.pi * 50e6 * L / AIR_Q50
                a = max(rt - dcr, 0.0) / 50e6 ** 0.5
                cp = 1 / ((2 * math.pi * srf * 1e6) ** 2 * L)
                rows.append((L, dcr, a, 0.5, 0.0, cp))
        else:
            raise ValueError(name)
        rows.sort()
        self.rows = rows
        self.logL = np.log([r[0] for r in rows])

    def params(self, L):
        """(Rs, a, alpha, R1, Cp) for inductance L, log-log interpolation.
        Rs and a scale with L outside the table range (same Q)."""
        x = math.log(L)
        r = self.rows
        if x <= self.logL[0]:
            s = L / r[0][0]
            return r[0][1] * s, r[0][2] * s, r[0][3], r[0][4], r[0][5]
        if x >= self.logL[-1]:
            s = L / r[-1][0]
            return r[-1][1] * s, r[-1][2] * s, r[-1][3], r[-1][4], r[-1][5]
        i = int(np.searchsorted(self.logL, x)) - 1
        t = (x - self.logL[i]) / (self.logL[i + 1] - self.logL[i])

        def li(u, v):
            if u <= 0 or v <= 0:
                return u + (v - u) * t
            return math.exp(math.log(u) + (math.log(v) - math.log(u)) * t)
        a, b = r[i], r[i + 1]
        return (li(a[1], b[1]), li(a[2], b[2]), a[3], li(a[4], b[4]) if a[4] else 0.0,
                li(a[5], b[5]))

    def z(self, L, w, rscale=1.0):
        Rs, a, al, R1, Cp = self.params(L)
        f = w / (2 * math.pi)
        zl = rscale * a * f ** al + 1j * w * L
        zc = R1 + 1 / (1j * w * Cp)
        return rscale * Rs + zl * zc / (zl + zc)

    def q(self, L, f):
        w = 2 * math.pi * np.asarray(f, dtype=float)
        z = self.z(L, w)
        return z.imag / z.real

    def spice(self, name, n1, n2, L, rscale=1.0):
        """ngspice lines of the model. Ra uses the AC variable 'hertz'."""
        Rs, a, al, R1, Cp = self.params(L)
        m = f"{name}_m"
        lines = [f"R{name}s {n1} {m}a {rscale * Rs:.6e}",
                 f"R{name}a {m}a {m}b R='{rscale * a:.6e}*pow(max(hertz,1),{al})'",
                 f"L{name} {m}b {n2} {L:.6e}"]
        if R1 > 0:
            lines += [f"R{name}1 {m}a {m}c {R1:.6e}", f"C{name}p {m}c {n2} {Cp:.6e}"]
        else:
            lines += [f"C{name}p {m}a {n2} {Cp:.6e}"]
        return lines


class ConstQ:
    """Constant-Q inductor without parasitic capacitance (old model)."""

    def __init__(self, q):
        self.q0 = q
        self.name = f"constQ{q}"

    def z(self, L, w, rscale=1.0):
        return 1j * w * L + rscale * w * L / self.q0


class Cap:
    """C0G capacitor: constant Q and series ESL."""

    def __init__(self, qc=500.0, esl=0.5e-9):
        self.qc, self.esl = qc, esl

    def z(self, C, w, rscale=1.0):
        xc = 1 / (w * C)
        return -1j * xc + rscale * xc / self.qc + 1j * w * self.esl

    def spice(self, name, n1, n2, C):
        m = f"{name}_m"
        lines = [f"C{name} {n1} {m}a {C:.6e}",
                 f"R{name}q {m}a {m}b R='1/(6.283185307*max(hertz,1)*{C:.6e}*{self.qc})'"]
        if self.esl > 0:
            lines.append(f"L{name}e {m}b {n2} {self.esl:.6e}")
        else:
            lines.append(f"V{name}e {m}b {n2} 0")
        return lines


FAMILIES = {n: Family(n) for n in ("LQW2UAS", "LQW18AN", "1812CS", "AIR", "NLV32")}

if __name__ == "__main__":
    for fam in ("LQW2UAS", "1812CS", "LQW18AN", "AIR"):
        F = FAMILIES[fam]
        print(fam)
        for Ln in (100, 220, 470, 1000, 2200, 4700, 5600):
            qs = F.q(Ln * 1e-9, [1.9e6, 3.75e6, 7e6, 14e6, 25e6, 52e6, 60e6])
            print(f"  {Ln:5d} nH  Q at 1.9/3.75/7/14/25/52/60 MHz: "
                  + " ".join(f"{q:6.1f}" for q in qs))


# ---------------------------------------------------------------------------
# Capacitors in JLC stock (Yageo CC series, C0G/NP0). Source: jlc_cache.json,
# written by final.py and the stock scans (JLC API, 2026-12-10).
# ---------------------------------------------------------------------------
_TOL = {"F": 0.01, "G": 0.02, "J": 0.05, "K": 0.10, "B": 0.1e-12, "C": 0.25e-12}
_VOLT = {"9": 50, "0": 100, "A": 200, "B": 500, "C": 1000}


def _decode(code):
    if "R" in code:
        return float(code.replace("R", "."))
    return int(code[:2]) * 10 ** int(code[2])


def load_caps(min_stock=300):
    """List of stocked capacitors: dict(pf, mpn, jlc, stock, pkg, volt, tol,
    tol_abs)."""
    import json, os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jlc_cache.json")
    if not os.path.exists(path):
        return []
    out = []
    for mpn, v in json.load(open(path)).items():
        if not v or not mpn.startswith("CC") or "NPO" not in mpn or v["stock"] < min_stock:
            continue
        try:
            pkg, tc = mpn[2:6], mpn[6]
            volt = _VOLT[mpn[mpn.index("NPO") + 3]]
            pf = _decode(mpn[-3:])
        except (KeyError, ValueError):
            continue
        out.append({"pf": pf, "mpn": mpn, "jlc": v["code"], "stock": v["stock"], "pkg": pkg,
                    "volt": volt, "tol": _TOL[tc], "tol_abs": tc in "BC"})
    return out


def cap_table(min_volt=50, pkgs=("0402", "0603", "0805"), min_stock=300):
    """dict pf -> best part (smallest relative tolerance, then package order)."""
    best = {}
    for c in load_caps(min_stock):
        if c["volt"] < min_volt or c["pkg"] not in pkgs:
            continue
        rel = c["tol"] / (c["pf"] * 1e-12) if c["tol_abs"] else c["tol"]
        key = (rel, pkgs.index(c["pkg"]), -c["stock"])
        if c["pf"] not in best or key < best[c["pf"]][0]:
            best[c["pf"]] = (key, {**c, "tol_rel": rel})
    return {pf: v[1] for pf, v in best.items()}
