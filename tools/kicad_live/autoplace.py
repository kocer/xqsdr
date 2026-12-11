#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rough first placement on a live pcbnew board, tier by tier.

Each part goes into the floor-plan region of its schematic sheet
(hardware/main/floorplan.json), at the free spot nearest to the parts it
connects to that are already on the board. Parts already inside the board
outline are kept (they count as obstacles). Each tier is one undo step.

Tiers:
  1  large and important parts: ICs, relays, transformers, crystals and
     oscillators, filters, power inductors
  2  medium parts: other inductors, ferrite beads, diodes, transistors,
     passives 0805 and larger
  3  small signal passives (0402/0603 R and C that are not decoupling)
  4  decoupling capacitors (one pad on GND, the other on a supply rail),
     next to the supply pin of the part they serve

Usage:
  autoplace.py TIER [--dry-run] [--floorplan PATH]
"""
import argparse
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kicad_live as kl  # noqa: E402
from kipy.geometry import Vector2  # noqa: E402

NM = 1e6
GND = re.compile(r'^(GND|AGND|DGND|GNDA|GNDD)$')
RAIL = re.compile(r'^/?(V[A-Z0-9_]*|[0-9]+V[0-9]+[A-Z0-9_]*|.*_(VCC|VDD|VIN|VDDA|VDDIO)[A-Z0-9_]*|'
                  r'.*V[0-9]P[0-9].*|VBUS.*|VSYS.*|FPGA_VCC.*|PA_V.*)$')
BIG_NET_PINS = 40
STEP = 0.5          # search grid, mm


def fp_class(ref, area):
    """Return the tier of a footprint by its reference prefix and size."""
    m = re.match(r'^([A-Z]+)', ref)
    p = m.group(1) if m else ''
    if p in ('U', 'K', 'T', 'Y', 'X', 'FL', 'SW', 'RL'):
        return 1
    if p == 'L' and area >= 12.0:
        return 1
    if p in ('L', 'FB', 'D', 'Q', 'F', 'LED'):
        return 2
    if p in ('R', 'C', 'RN', 'CN'):
        return 2 if area >= 5.0 else 3
    if p in ('TP',):
        return 3
    return 2


def load_regions(path):
    d = json.load(open(path))
    ox, oy = d['board']['origin_in_pcbnew']
    regions = {}
    for r in d['regions']:
        sheet = r['sheet']
        rects = [(ox + a, oy + b, ox + c, oy + e) for (a, b, c, e) in r['rects']]
        regions.setdefault(sheet, []).extend(rects)
    W, H = d['board']['width'], d['board']['height']
    board = (ox, oy, ox + W, oy + H)
    return regions, board


class Occ:
    """Occupied rectangles with a coarse spatial hash."""

    def __init__(self, cell=5.0):
        self.cell = cell
        self.grid = {}

    def _cells(self, r):
        c = self.cell
        for i in range(int(r[0] // c), int(r[2] // c) + 1):
            for j in range(int(r[1] // c), int(r[3] // c) + 1):
                yield (i, j)

    def add(self, r):
        for k in self._cells(r):
            self.grid.setdefault(k, []).append(r)

    def free(self, r):
        for k in self._cells(r):
            for o in self.grid.get(k, ()):
                if r[0] < o[2] and o[0] < r[2] and r[1] < o[3] and o[1] < r[3]:
                    return False
        return True


def inside(r, rect, margin=0.2):
    return (r[0] >= rect[0] + margin and r[1] >= rect[1] + margin and
            r[2] <= rect[2] - margin and r[3] <= rect[3] - margin)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('tier', type=int, choices=(1, 2, 3, 4))
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--floorplan', default=os.path.join(
        os.path.dirname(__file__), '..', '..', 'hardware', 'main', 'floorplan.json'))
    a = ap.parse_args()

    regions, board = load_regions(a.floorplan)
    b = kl._board()
    fps = b.get_footprints()
    boxes = b.get_item_bounding_box(fps)
    by_id = {f.id.value: f for f in fps}
    info = {}
    for f, bx in zip(fps, boxes):
        if bx is None:
            continue
        r = (bx.pos.x / NM, bx.pos.y / NM, (bx.pos.x + bx.size.x) / NM,
             (bx.pos.y + bx.size.y) / NM)
        pos = (f.position.x / NM, f.position.y / NM)
        sheet = os.path.splitext(f.symbol_sheet_filename or '')[0]
        info[kl._ref(f)] = dict(fp=f, box=r, pos=pos, sheet=sheet,
                                area=(r[2] - r[0]) * (r[3] - r[1]))

    # nets: ref -> {pad: (net, x, y)}
    pads_of, refs_on = {}, {}
    for p in b.get_pads():
        f = by_id.get(p.parent.value) if p.parent is not None else None
        if f is None or not p.net or not p.net.name:
            continue
        ref = kl._ref(f)
        pads_of.setdefault(ref, []).append((p.net.name, p.position.x / NM, p.position.y / NM))
        refs_on.setdefault(p.net.name, set()).add(ref)

    def on_board(ref):
        r = info[ref]['box']
        return inside(r, board, -0.01) or (r[0] < board[2] and r[2] > board[0]
                                          and r[1] < board[3] and r[3] > board[1])

    occ = Occ()
    placed = set()
    for ref, d in info.items():
        if on_board(ref):
            occ.add(d['box'])
            placed.add(ref)

    def is_decoupling(ref):
        nets = {n for n, _, _ in pads_of.get(ref, [])}
        if not ref.startswith('C') or len(nets) != 2:
            return False
        g = [n for n in nets if GND.match(n)]
        o = [n for n in nets if not GND.match(n)]
        return len(g) == 1 and (RAIL.match(o[0]) is not None or len(refs_on.get(o[0], ())) > 6)

    todo = []
    for ref, d in info.items():
        if ref in placed:
            continue
        t = 4 if is_decoupling(ref) else fp_class(ref, d['area'])
        if t == 4 and a.tier != 4:
            continue
        if t != a.tier:
            continue
        todo.append(ref)

    def targets(ref):
        """Weighted target point from connected parts already placed."""
        pts = []
        for net, _, _ in pads_of.get(ref, []):
            if GND.match(net):
                continue
            others = refs_on.get(net, set()) - {ref}
            if len(others) > BIG_NET_PINS:
                continue
            for o in others:
                if o in placed:
                    for n2, x, y in pads_of.get(o, []):
                        if n2 == net:
                            pts.append((x, y, 3.0 if a.tier == 4 else 1.0))
        return pts

    def score_order(ref):
        return (-len(targets(ref)), -info[ref]['area'])

    todo.sort(key=score_order)
    moves, unplaced = [], []
    pin_use = {}
    for ref in todo:
        d = info[ref]
        rects = regions.get(d['sheet']) or [board]
        pts = targets(ref)
        if a.tier == 4:
            # Decoupling: go to one supply pin of an IC on the same rail and
            # sheet; spread the capacitors over the pins (fewest first).
            rail = [n for n, _, _ in pads_of.get(ref, []) if not GND.match(n)]
            cand = []
            for o in refs_on.get(rail[0], set()) if rail else ():
                if o in placed and o.startswith('U'):
                    for n2, x, y in pads_of.get(o, []):
                        if n2 == rail[0]:
                            same = info[o]['sheet'] == d['sheet']
                            cand.append(((0 if same else 1), pin_use.get((o, x, y), 0), o, x, y))
            if cand:
                cand.sort(key=lambda c: (c[0], c[1]))
                _, _, o, px, py = cand[0]
                pin_use[(o, px, py)] = pin_use.get((o, px, py), 0) + 1
                pts = [(px, py, 1.0)]
        if pts:
            wsum = sum(w for _, _, w in pts)
            tx = sum(x * w for x, _, w in pts) / wsum
            ty = sum(y * w for _, y, w in pts) / wsum
        else:
            r0 = rects[0]
            tx, ty = (r0[0] + r0[2]) / 2, (r0[1] + r0[3]) / 2
        # pick the region rect nearest to the target
        rects = sorted(rects, key=lambda r: (max(r[0] - tx, 0, tx - r[2]) ** 2 +
                                             max(r[1] - ty, 0, ty - r[3]) ** 2))
        bx = d['box']
        w, h = bx[2] - bx[0], bx[3] - bx[1]
        offx, offy = d['pos'][0] - bx[0], d['pos'][1] - bx[1]
        clr = 0.25 if a.tier >= 3 else 0.5
        best = None
        for rect in rects[:2]:
            # clamp the start point into the rect
            cx = min(max(tx - w / 2, rect[0]), rect[2] - w)
            cy = min(max(ty - h / 2, rect[1]), rect[3] - h)
            maxr = int(max(rect[2] - rect[0], rect[3] - rect[1]) / STEP) + 2
            for ring in range(0, maxr):
                found = None
                for i in range(-ring, ring + 1):
                    for j in (-ring, ring) if abs(i) != ring else range(-ring, ring + 1):
                        x0, y0 = cx + i * STEP, cy + j * STEP
                        r = (x0 - clr, y0 - clr, x0 + w + clr, y0 + h + clr)
                        if not inside((x0, y0, x0 + w, y0 + h), rect):
                            continue
                        if occ.free(r):
                            dd = (x0 + w / 2 - tx) ** 2 + (y0 + h / 2 - ty) ** 2
                            if found is None or dd < found[0]:
                                found = (dd, x0, y0, r)
                if found:
                    best = found
                    break
            if best:
                break
        if not best:
            unplaced.append(ref)
            continue
        _, x0, y0, r = best
        occ.add(r)
        placed.add(ref)
        nx, ny = x0 + offx, y0 + offy
        info[ref]['pos'] = (nx, ny)
        # move the pads of this part for later targets
        dx, dy = nx - d['pos'][0], ny - d['pos'][1]
        pads_of[ref] = [(n, x + dx, y + dy) for n, x, y in pads_of.get(ref, [])]
        moves.append({"ref": ref, "x": round(nx, 3), "y": round(ny, 3)})

    print(json.dumps({"tier": a.tier, "candidates": len(todo), "placed": len(moves),
                      "unplaced": unplaced[:60], "unplaced_count": len(unplaced)}))
    if moves and not a.dry_run:
        print(kl.place(moves, f"autoplace tier {a.tier}"))


if __name__ == '__main__':
    main()
