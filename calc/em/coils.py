#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Air-core coil geometry and inductance by the Neumann integral.

Parts (PA low-pass filters, calc/pa_lpf_real.json):
  - Coilcraft 1812SMS "Midi Spring" (Document 184-1/184-2, rev. 12/02/21):
    round helix, outer diameter D = 3.56 +-0.25 mm, lead spacing
    E = 4.32 +-0.38 mm (the same for all values), body length A <= 4.95 mm,
    height C <= 4.20 mm (with the acrylic top). The leads leave the
    bottom of the coil tangentially to the two staggered pads (land
    pattern 184-2: pads 1.48 x 5.16 mm, 4.32 mm apart, offset 2.54 mm).
    So the number of turns is an integer and the axial span of the helix
    is fixed (E); the value sets the number of turns (stretched spring).
  - Coilcraft 2929SQ "square air core" (Document 720-1/720-2, rev.
    12/01/21): square helix, B = 7.49 mm wide, C = 7.24 mm high, length A
    and lead spacing D by value (331: A 10.29 / D 9.53 mm ... 501: A 14.00 /
    D 13.21 mm), flat bottom on the pads. XR2929SQ (JLC) is a copy with the
    same drawing.
  The data sheets give no turn count and no wire diameter. The model takes
  the wire diameter from the DCR (typical = 0.85 x DCR max, copper
  1.72e-8 ohm m) and the turn count and mean diameter from a fit to the
  nominal inductance (see calibrate()).

Method: each conductor is a polyline of short straight segments (centre
line of the wire). Mutual inductance between two different conductors:
    M = mu0/(4 pi) sum_i sum_j (dl_i . dl_j) / |r_i - r_j|
(midpoint rule; segments are shorter than 1/10 of the distance between the
coils). Self inductance: the same sum over one conductor with the thin-wire
kernel 1/sqrt(R^2 + a^2), a = wire radius (high-frequency limit: current on
the wire surface, no internal inductance). FastHenry (fasthenry.py in this
folder) checks this kernel for close-wound turns.

Ground plane: perfect conductor (PEC) image. At 1.8-54 MHz the copper
plane is thick against the eddy-current time constant mu0 sigma t l
(t = 15-35 um, l = 3 mm: omega tau = 19 at 1.8 MHz, 290 at 28 MHz), so the
normal B at the plane is near zero. Image of a segment: mirror the
position (z -> 2 z_p - z) and the current direction (dl_x, dl_y, -dl_z),
then reverse the current: image dl = (-dl_x, -dl_y, +dl_z).

Units: m, H.
"""
import math
import numpy as np

MU0_4PI = 1e-7
RHO_CU = 1.72e-8
DCR_TYP = 0.85          # typical DCR / data sheet maximum

# Coilcraft data sheet values: L nH -> (DCR max ohm, SRF min Hz)
SMS = {22: (0.0042, 3.2e9), 27: (0.0040, 2.7e9), 33: (0.0048, 2.5e9),
       39: (0.0044, 2.1e9), 47: (0.0056, 2.1e9), 56: (0.0062, 1.5e9),
       68: (0.0082, 1.5e9), 82: (0.0094, 1.3e9), 100: (0.0123, 1.2e9),
       120: (0.0173, 1.1e9), 150: (0.0330, 0.75e9)}
SMS_OD, SMS_SPAN, SMS_PAD_X, SMS_PAD_Y = 3.56e-3, 4.32e-3, 2.16e-3, 1.27e-3
# 2929SQ: L nH -> (A length, D lead spacing, DCR max)
SQ = {330: (10.29e-3, 9.53e-3, 0.0125), 360: (11.30e-3, 10.541e-3, 0.0135),
      390: (12.32e-3, 11.56e-3, 0.0145), 430: (13.21e-3, 12.45e-3, 0.0155),
      500: (14.00e-3, 13.21e-3, 0.0165)}
SQ_W, SQ_H, SQ_RC = 7.49e-3, 7.24e-3, 1.0e-3     # outer width, height, corner radius (est.)


# ----------------------------------------------------------------- geometry
class Conductor:
    """Polyline of a wire: points (N, 3), wire radius a (m)."""

    def __init__(self, pts, a, name=""):
        self.p = np.asarray(pts, float)
        self.a = a
        self.name = name

    def segs(self):
        d = np.diff(self.p, axis=0)
        m = 0.5 * (self.p[1:] + self.p[:-1])
        return m, d

    def shifted(self, dx=0.0, dy=0.0, dz=0.0):
        return Conductor(self.p + np.array([dx, dy, dz]), self.a, self.name)

    def rotated_z90(self, x0, y0):
        """Rotate by 90 degrees about the vertical line through (x0, y0)."""
        q = self.p.copy()
        x, y = q[:, 0] - x0, q[:, 1] - y0
        q[:, 0], q[:, 1] = x0 - y, y0 + x
        return Conductor(q, self.a, self.name)

    def length(self):
        return float(np.linalg.norm(np.diff(self.p, axis=0), axis=1).sum())


def _resample(pts, ds):
    """Subdivide a polyline so that no segment is longer than ds."""
    out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(1, int(math.ceil(np.linalg.norm(b - a) / ds)))
        for k in range(1, n + 1):
            out.append(a + (b - a) * k / n)
    return np.array(out)


def sms_coil(n, d, dm=None, x0=0.0, y0=0.0, gap=0.1e-3, seg_per_turn=72, span=SMS_SPAN,
             leads=True):
    """1812SMS: round helix, axis along x, centred at (x0, y0). n integer
    turns between the two bottom points; leads along +y (start, pad 1) and
    -y (end, pad 2) at the bottom of the coil. gap: coil bottom above the
    pad surface (z = 0 is the top copper surface)."""
    dm = SMS_OD - d if dm is None else dm
    r = dm / 2
    zc = gap + d / 2 + r
    th = np.linspace(0, 2 * math.pi * n, int(seg_per_turn * n) + 1)
    x = x0 - span / 2 + span * th / th[-1]
    y = y0 - r * np.sin(th)
    z = zc - r * np.cos(th)
    pts = np.column_stack([x, y, z])
    if leads:
        zb = zc - r
        # The leads lie on the pads, which extend under the coil (land
        # pattern 184-2: each pad covers y = 0). The current enters the
        # pad next to the coil: short tangential lead only.
        lead = 0.6e-3
        p0 = np.array([[x[0], y0 + lead, zb]])
        p1 = np.array([[x[-1], y0 - lead, zb]])
        pts = np.vstack([_resample(np.vstack([p0, pts[:1]]), 0.2e-3)[:-1], pts,
                         _resample(np.vstack([pts[-1:], p1]), 0.2e-3)[1:]])
    return Conductor(pts, d / 2, f"1812SMS n={n}")


def _rounded_square(w, h, rc, npts):
    """Closed path in the (y, z) plane, start at the bottom centre, moving
    -y first (same sense as sms_coil). Returns (s, y, z) with arc length s."""
    # build a dense polygon, then resample uniformly in arc length
    pts = []
    hw, hh = w / 2, h / 2
    corners = [(-hw + rc, -hh + rc, -math.pi / 2, -math.pi),     # bottom-left
               (-hw + rc, hh - rc, math.pi, math.pi / 2),        # top-left
               (hw - rc, hh - rc, math.pi / 2, 0.0),             # top-right
               (hw - rc, -hh + rc, 0.0, -math.pi / 2)]           # bottom-right
    pts.append((0.0, -hh))
    for cy, cz, a0, a1 in corners:
        for t in np.linspace(a0, a1, 24):
            pts.append((cy + rc * math.cos(t), cz + rc * math.sin(t)))
    pts.append((0.0, -hh))
    pts = np.array(pts)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    su = np.linspace(0, s[-1], npts + 1)
    return su / s[-1], np.interp(su, s, pts[:, 0]), np.interp(su, s, pts[:, 1])


def sq_coil(n, d, span, w=None, h=None, rc=SQ_RC, x0=0.0, y0=0.0, gap=0.05e-3,
            seg_per_turn=96, leads=True):
    """2929SQ: square helix, axis along x, flat bottom on the pads."""
    w = SQ_W - d if w is None else w
    h = SQ_H - d if h is None else h
    u, yy, zz = _rounded_square(w, h, rc, seg_per_turn)
    zc = gap + d / 2 + h / 2
    xs, ys, zs = [], [], []
    for k in range(n):
        uu = u if k == 0 else u[1:]
        xs.append(x0 - span / 2 + span * (k + uu) / n)
        ys.append(y0 + (yy if k == 0 else yy[1:]))
        zs.append(zc + (zz if k == 0 else zz[1:]))
    pts = np.column_stack([np.concatenate(xs), np.concatenate(ys), np.concatenate(zs)])
    if leads:
        zb = zc - h / 2
        lead = 0.6e-3            # flat bottom side on the pad: short lead
        p0 = np.array([[pts[0, 0], y0 + lead, zb]])
        p1 = np.array([[pts[-1, 0], y0 - lead, zb]])
        pts = np.vstack([_resample(np.vstack([p0, pts[:1]]), 0.25e-3)[:-1], pts,
                         _resample(np.vstack([pts[-1:], p1]), 0.25e-3)[1:]])
    return Conductor(pts, d / 2, f"2929SQ n={n}")


def link(c1, c2, w, z=0.0175e-3, ds=0.2e-3):
    """Pad copper from the end of coil c1 to the start of coil c2: down
    from the lead end to the copper, along the copper, up to the next lead.
    Radius = geometric mean distance of a thin strip of width w (0.2235 w)."""
    a, b = c1.p[-1], c2.p[0]
    pts = np.array([a, [a[0], a[1], z], [b[0], b[1], z], b])
    return Conductor(_resample(pts, ds), 0.2235 * w, "link")


# ----------------------------------------------------------------- Neumann
def _mutual_sum(m1, d1, m2, d2, a2=0.0, chunk=1500):
    tot = 0.0
    for i in range(0, len(m1), chunk):
        mi, di = m1[i:i + chunk], d1[i:i + chunk]
        r2 = ((mi[:, None, :] - m2[None, :, :]) ** 2).sum(-1) + a2
        tot += float(((di @ d2.T) / np.sqrt(r2)).sum())
    return MU0_4PI * tot


def image(c, zp):
    """PEC image of conductor c in the plane z = zp (current reversed)."""
    q = c.p.copy()
    q[:, 2] = 2 * zp - q[:, 2]
    return Conductor(q[::-1], c.a, c.name + " image")   # reversed point order = reversed current


def mutual(c1, c2):
    m1, d1 = c1.segs()
    m2, d2 = c2.segs()
    return _mutual_sum(m1, d1, m2, d2)


def self_l(c):
    m, d = c.segs()
    return _mutual_sum(m, d, m, d, a2=c.a ** 2)


def l_matrix(conds, zplane=None):
    """Inductance matrix of the conductors, with an optional PEC plane at
    z = zplane (below all conductors)."""
    n = len(conds)
    Lm = np.zeros((n, n))
    imgs = [image(c, zplane) for c in conds] if zplane is not None else None
    for i in range(n):
        for j in range(i, n):
            v = self_l(conds[i]) if i == j else mutual(conds[i], conds[j])
            if imgs is not None:
                v += mutual(conds[i], imgs[j])
            Lm[i, j] = Lm[j, i] = v
    return Lm


# ----------------------------------------------------------------- calibration
def wire_d(length, dcr_max):
    """Wire diameter from the typical DCR."""
    A = RHO_CU * length / (DCR_TYP * dcr_max)
    return math.sqrt(4 * A / math.pi)


def calibrate_sms(L_nH, d0=0.5e-3):
    """Integer turns n and mean diameter dm (within the OD tolerance) that
    give the nominal inductance in free space. Returns dict."""
    dcr = SMS[L_nH][0]
    best = None
    for n in range(2, 12):
        d = d0
        for _ in range(4):                       # wire diameter from the DCR
            c = sms_coil(n, d)
            d = min(wire_d(c.length(), dcr), 0.9 * SMS_SPAN / n)
        # inductance against mean diameter: bisection on dm
        lo, hi = 0.6 * SMS_OD - d, 1.5 * SMS_OD - d
        f = lambda dm: self_l(sms_coil(n, d, dm=dm)) * 1e9 - L_nH
        flo, fhi = f(lo), f(hi)
        if flo > 0 or fhi < 0:
            continue
        for _ in range(30):
            mid = 0.5 * (lo + hi)
            if f(mid) > 0:
                hi = mid
            else:
                lo = mid
        dm = 0.5 * (lo + hi)
        dev = abs(dm + d - SMS_OD)
        if best is None or dev < best["od_dev"]:
            best = {"n": n, "d": d, "dm": dm, "od": dm + d, "od_dev": dev,
                    "pitch": SMS_SPAN / n}
    return best


def calibrate_sq(L_nH, d0=0.8e-3):
    A, D, dcr = SQ[L_nH]
    best = None
    for n in range(6, 22):
        d = d0
        for _ in range(4):
            c = sq_coil(n, d, D)
            d = min(wire_d(c.length(), dcr), 0.95 * D / n)
        # scale the cross-section (w, h together) within the B/C tolerance
        f = lambda s: self_l(sq_coil(n, d, D, w=(SQ_W - d) * s, h=(SQ_H - d) * s)) * 1e9 - L_nH
        lo, hi = 0.6, 1.5
        if f(lo) > 0 or f(hi) < 0:
            continue
        for _ in range(25):
            mid = 0.5 * (lo + hi)
            if f(mid) > 0:
                hi = mid
            else:
                lo = mid
        s = 0.5 * (lo + hi)
        dev = abs(s - 1)
        if best is None or dev < best["scale_dev"]:
            best = {"n": n, "d": d, "scale": s, "scale_dev": dev, "pitch": D / n,
                    "w": (SQ_W - d) * s, "h": (SQ_H - d) * s}
    return best
