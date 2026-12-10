#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Layout model of one GHz LC sub-band filter (calc/wb_filters.json) for the
openEMS port co-simulation (wb_lc_ems.py).

Board: JLC06161H-2116, L1 copper over the L2 GND plane, dielectric 2116 +
3313 = 0.2234 mm, Er 4.13 (thickness-weighted 4.16 / 4.10), tan d 0.02
(calc/pcb_impedance.py). Solder mask is not modelled.

Layout (one realistic placement, the rules of FLOORPLAN.md RF50):
  - Series chain on one line (y = 0). Series capacitors 0402
    (C_0402_1005Metric: pads 0.56 x 0.62 mm at +-0.48 mm), series inductors
    0603 (L_0603_1608Metric: pads 0.875 x 0.95 mm at +-0.7875 mm), both
    along the chain. Between two series parts a node bridge 0.30 mm long,
    0.40 mm wide.
  - Shunt branches leave the node bridge with a 0.30 mm wide stub of 0.25
    mm, perpendicular to the chain, alternately to -y and +y. Series LC
    trap: 0603 inductor (axis along the branch), 0.25 mm trace, 0402
    capacitor, then a GND patch with two vias (drill 0.3 mm, pad 0.5 mm,
    0.6 mm apart) to L2.
  - Feed: 50 ohm microstrip (0.406 mm, calc/pcb_impedance.json), 1.0 mm
    long at each end; lumped 50 ohm ports from L2 to the line end.
Every part is a lumped port across the gap between its two pads (the
co-simulation connects the part model later). Units: mm.
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
H_SUB, ER, TAND = 0.2234, 4.13, 0.02
W50 = 0.406
C0402 = dict(pw=0.56, ph=0.62, pc=0.48, name="0402")     # pad length along the part, width, centre
L0603 = dict(pw=0.875, ph=0.95, pc=0.7875, name="0603")
# "_small" variant: reduced pads (gap unchanged), node bridge 0.30 mm wide
C0402_S = dict(pw=0.45, ph=0.50, pc=0.425, name="0402")
L0603_S = dict(pw=0.70, ph=0.80, pc=0.70, name="0603")
H_L2L3, ER_CORE, CU_IN = 0.30, 4.41, 0.0152          # "_void" variant: L3 GND below L2
BRIDGE, BRIDGE_W = 0.30, 0.40
STUB, STUB_W, LINK = 0.25, 0.30, 0.25
VIA_DRILL, VIA_PAD, VIA_SEP = 0.30, 0.50, 0.60
FEED = 1.0


class Layout:
    def __init__(self):
        self.rects = []        # (x0, y0, x1, y1) copper on L1
        self.vias = []         # (x, y)
        self.ports = []        # dict(kind, value, ladder arm, part index, box, dir)
        self.pour = []         # L1 GND pour rectangles (variant)
        self.l2 = None         # L2 sheet rectangles ("_void" variant); None = solid L2
        self.gnd_rects, self.feed_rects = [], []

    def rect(self, x0, y0, x1, y1):
        self.rects.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))

    def part(self, kind, value, arm, x, y, axis, fp):
        """Two pads centred at (x, y), along axis 'x' or 'y'; port in the gap."""
        pw, ph, pc = fp["pw"], fp["ph"], fp["pc"]
        g0, g1 = pc - pw / 2, pc + pw / 2
        if axis == "x":
            self.rect(x - g1, y - ph / 2, x - g0, y + ph / 2)
            self.rect(x + g0, y - ph / 2, x + g1, y + ph / 2)
            box = (x - g0, y - ph / 2, x + g0, y + ph / 2)
        else:
            self.rect(x - ph / 2, y - g1, x + ph / 2, y - g0)
            self.rect(x - ph / 2, y + g0, x + ph / 2, y + g1)
            box = (x - ph / 2, y - g0, x + ph / 2, y + g0)
        self.ports.append({"kind": kind, "value": value, "arm": arm, "box": box, "dir": axis,
                           "fp": fp["name"]})
        return pc + pw / 2           # half extent

    def gnd(self, x, yedge, s):
        """GND patch below/above (s = -1 / +1) the edge yedge, two vias."""
        yc = yedge + s * (VIA_PAD / 2 + 0.05)
        self.rect(x - VIA_SEP / 2 - VIA_PAD / 2, yedge, x + VIA_SEP / 2 + VIA_PAD / 2,
                  yc + s * VIA_PAD / 2)
        self.gnd_rects.append(self.rects[-1])
        self.vias += [(x - VIA_SEP / 2, yc), (x + VIA_SEP / 2, yc)]


def build(ladder, small=False):
    """ladder: list of (kind, values...) as in wb_filters.json."""
    global C0402, L0603, BRIDGE_W
    saved = (C0402, L0603, BRIDGE_W)
    if small:
        C0402, L0603, BRIDGE_W = C0402_S, L0603_S, 0.30
    try:
        return _build(ladder)
    finally:
        C0402, L0603, BRIDGE_W = saved


def _build(ladder):
    lay = Layout()
    x = 0.0
    lay.rect(0.0, -W50 / 2, FEED, W50 / 2)
    lay.feed_rects.append(lay.rects[-1])
    lay.ext = [(0.0, "in")]
    x = FEED
    side = -1
    prev_series = False
    for i, arm in enumerate(ladder):
        k = arm[0]
        if k in ("sC", "sL"):
            if prev_series:                      # node bridge between two series parts
                lay.rect(x, -BRIDGE_W / 2, x + BRIDGE, BRIDGE_W / 2)
                lay.node_x = x + BRIDGE / 2
                x += BRIDGE
            fp = C0402 if k == "sC" else L0603
            hx = fp["pc"] + fp["pw"] / 2
            lay.part(k[1], arm[1], i, x + hx, 0.0, "x", fp)
            x += 2 * hx
            prev_series = True
            continue
        # shunt arm: attach to a node bridge after the last series part
        lay.rect(x, -BRIDGE_W / 2, x + BRIDGE, BRIDGE_W / 2)
        xn = x + BRIDGE / 2
        x += BRIDGE
        prev_series = False
        s = side
        side = -side
        y = s * BRIDGE_W / 2
        lay.rect(xn - STUB_W / 2, y, xn + STUB_W / 2, y + s * STUB)
        y += s * STUB
        parts = []
        if k == "pLsC":
            parts = [("L", arm[1], L0603), ("C", arm[2], C0402)]
        elif k == "pC":
            parts = [("C", arm[1], C0402)]
        elif k == "pL":
            parts = [("L", arm[1], L0603)]
        else:
            raise ValueError(k)
        for j, (kk, v, fp) in enumerate(parts):
            if j:
                lay.rect(xn - STUB_W / 2, y, xn + STUB_W / 2, y + s * LINK)
                y += s * LINK
            hx = fp["pc"] + fp["pw"] / 2
            lay.part(kk, v, i, xn, y + s * hx, "y", fp)
            y += s * 2 * hx
        lay.gnd(xn, y, s)
    # output feed
    lay.rect(x, -W50 / 2, x + FEED, W50 / 2)
    lay.feed_rects.append(lay.rects[-1])
    lay.ext.append((x + FEED, "out"))
    lay.length = x + FEED
    return lay


def add_pour(lay, clear=0.2, margin=2.0, cell=0.05, stitch=1.5):
    """L1 GND pour around the filter with `clear` mm clearance to the filter
    copper (FLOORPLAN.md RF50: CPWG gap 0.20 mm), rasterised into
    rectangles, stitched to L2 with 0.3 mm vias on a `stitch` mm grid.
    The feed lines keep their CPWG gap."""
    import numpy as np
    xs = [r[0] for r in lay.rects] + [r[2] for r in lay.rects]
    ys = [r[1] for r in lay.rects] + [r[3] for r in lay.rects]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys) - margin, max(ys) + margin
    gx = np.arange(x0, x1, cell) + cell / 2
    gy = np.arange(y0, y1, cell) + cell / 2
    X, Y = np.meshgrid(gx, gy, indexing="ij")
    free = np.ones(X.shape, bool)
    keep_out = list(lay.rects) + [p["box"] for p in lay.ports]   # part bodies too
    for r in keep_out:
        free &= ~((X > r[0] - clear) & (X < r[2] + clear) & (Y > r[1] - clear) & (Y < r[3] + clear))
    # stitching vias where a 0.5 mm pad fits 0.15 mm inside the pour
    need = 0.25 + 0.15
    stitch_v = []
    for vx in np.arange(x0 + 0.5, x1 - 0.3, stitch):
        for vy in np.arange(y0 + 0.5, y1 - 0.3, stitch):
            if all(not (vx > r[0] - clear - need and vx < r[2] + clear + need and
                        vy > r[1] - clear - need and vy < r[3] + clear + need) for r in keep_out):
                stitch_v.append((float(vx), float(vy)))
    # remove pour islands without a stitching via (as the KiCad zone fill)
    from scipy.ndimage import label
    lab, _ = label(free)
    good = {lab[int((vx - x0) / cell), int((vy - y0) / cell)] for vx, vy in stitch_v}
    free &= np.isin(lab, list(good - {0}))
    rects = []
    for i in range(len(gx)):                                 # column runs, merged later
        j = 0
        while j < len(gy):
            if free[i, j]:
                k = j
                while k + 1 < len(gy) and free[i, k + 1]:
                    k += 1
                rects.append([gx[i] - cell / 2, gy[j] - cell / 2, gx[i] + cell / 2, gy[k] + cell / 2])
                j = k + 1
            else:
                j += 1
    merged = []
    for r in rects:                                          # merge equal neighbour columns
        if merged and abs(merged[-1][2] - r[0]) < 1e-9 and abs(merged[-1][1] - r[1]) < 1e-9 \
                and abs(merged[-1][3] - r[3]) < 1e-9:
            merged[-1][2] = r[2]
        else:
            merged.append(r)
    lay.pour = [tuple(r) for r in merged]
    lay.vias += stitch_v
    return lay


def load(name):
    d = json.load(open(os.path.join(HERE, "..", "wb_filters.json")))
    return [tuple(a) for a in d["lc"][base_name(name)]["ladder"]]


def base_name(name):
    for v in ("_pour", "_small", "_void"):
        name = name.replace(v, "")
    return name


def add_void(lay, grow=0.10, margin=2.0, cell=0.05):
    """L2 opening under the filter copper of the signal nodes (pads,
    bridges, stubs; not the GND patches and not the feed lines), `grow` mm
    larger than the copper. L2 is then a sheet with openings, and a GND
    fill on L3 (0.54 mm below L1) is the next reference."""
    import numpy as np
    from scipy.ndimage import label
    sig = [r for r in lay.rects if r not in lay.gnd_rects and r not in lay.feed_rects]
    xs = [r[0] for r in lay.rects] + [r[2] for r in lay.rects]
    ys = [r[1] for r in lay.rects] + [r[3] for r in lay.rects]
    x0, x1 = min(xs) - 2.5, max(xs) + 2.5
    y0, y1 = min(ys) - 2.5, max(ys) + 2.5
    gx = np.arange(x0, x1, cell) + cell / 2
    gy = np.arange(y0, y1, cell) + cell / 2
    X, Y = np.meshgrid(gx, gy, indexing="ij")
    hole = np.zeros(X.shape, bool)
    for r in sig + [p["box"] for p in lay.ports]:
        hole |= (X > r[0] - grow) & (X < r[2] + grow) & (Y > r[1] - grow) & (Y < r[3] + grow)
    metal = ~hole
    rects = []
    for i in range(len(gx)):
        j = 0
        while j < len(gy):
            if metal[i, j]:
                k = j
                while k + 1 < len(gy) and metal[i, k + 1]:
                    k += 1
                rects.append([gx[i] - cell / 2, gy[j] - cell / 2, gx[i] + cell / 2, gy[k] + cell / 2])
                j = k + 1
            else:
                j += 1
    merged = []
    for r in rects:
        if merged and abs(merged[-1][2] - r[0]) < 1e-9 and abs(merged[-1][1] - r[1]) < 1e-9 \
                and abs(merged[-1][3] - r[3]) < 1e-9:
            merged[-1][2] = r[2]
        else:
            merged.append(r)
    lay.l2 = [tuple(r) for r in merged]
    lay.l2_bounds = (x0, x1, y0, y1)
    return lay


def build_variant(name):
    lay = build(load(name), small="_small" in name)
    if "_pour" in name:
        add_pour(lay)
    if "_void" in name:
        add_void(lay)
    return lay


if __name__ == "__main__":
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Circle
    for name in ("lc_1580", "lc_1690", "lc_1580_pour", "lc_1580_small", "lc_1580_void"):
        lay = build_variant(name)
        fig, ax = plt.subplots(figsize=(12, 4))
        for r in lay.rects:
            ax.add_patch(Rectangle((r[0], r[1]), r[2] - r[0], r[3] - r[1], color="#c87533"))
        for r in lay.pour:
            ax.add_patch(Rectangle((r[0], r[1]), r[2] - r[0], r[3] - r[1], color="#d9a066", lw=0))
        if lay.l2 is not None:
            for r in lay.l2:
                ax.add_patch(Rectangle((r[0], r[1]), r[2] - r[0], r[3] - r[1], color="#88aa88",
                                       lw=0, alpha=0.35, zorder=-1))
        for p in lay.ports:
            b = p["box"]
            ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fill=False,
                                   ec="b", lw=0.8))
            v = p["value"] * (1e12 if p["kind"] == "C" else 1e9)
            ax.text((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, f"{v:.1f}", fontsize=6, ha="center",
                    va="center", color="b")
        for v in lay.vias:
            ax.add_patch(Circle(v, VIA_DRILL / 2, color="k"))
        ax.set_aspect("equal"); ax.autoscale_view(); ax.set_xlabel("mm"); ax.set_ylabel("mm")
        ax.set_title(f"{name}: modelled L1 layout (blue boxes = part ports, values pF / nH)")
        fig.tight_layout(); fig.savefig(os.path.join(HERE, f"wb_{name}_layout.png"), dpi=130)
        print(name, "length", round(lay.length, 2), "ports", len(lay.ports) + 2,
              "vias", len(lay.vias))
