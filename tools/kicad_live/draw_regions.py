#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Redraw the floor-plan regions on User.1 of the live board.

Removes the old region drawings (rectangles, outline segments, region
titles, fill notes and '+Uxxx' anchor marks) and draws the outline of each
region of hardware/main/floorplan.json with its title. A region with a
fitted shield fence in tools/fences/regions.py is drawn with the fence wall
centre lines instead ('[can] fence'). Fixed parts of floorplan.json
(connectors) get a 3 mm cross and their reference. One commit (one undo
step).
"""
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kicad_live as kl  # noqa: E402
from kipy.board_types import BoardLayer, BoardSegment  # noqa: E402
from kipy.geometry import Vector2  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FLOOR = os.path.join(HERE, '..', '..', 'hardware', 'main', 'floorplan.json')
sys.path.insert(0, os.path.join(HERE, '..', 'fences'))
from regions import REG  # noqa: E402

NM = 1e6
FITTED = {rid for rid, r in REG.items() if 'fitted' in r.get('note', '')}


def outline(rects):
    """Boundary segments of a union of axis-aligned rectangles."""
    xs = sorted({v for r in rects for v in (r[0], r[2])})
    ys = sorted({v for r in rects for v in (r[1], r[3])})

    def cov(i, j):
        if i < 0 or j < 0 or i >= len(xs) - 1 or j >= len(ys) - 1:
            return False
        cx, cy = (xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2
        return any(r[0] <= cx <= r[2] and r[1] <= cy <= r[3] for r in rects)
    hseg, vseg = [], []
    for i in range(len(xs) - 1):
        for j in range(len(ys)):
            if cov(i, j - 1) != cov(i, j):
                hseg.append((ys[j], xs[i], xs[i + 1]))
    for j in range(len(ys) - 1):
        for i in range(len(xs)):
            if cov(i - 1, j) != cov(i, j):
                vseg.append((xs[i], ys[j], ys[j + 1]))

    def merge(segs):
        out = []
        for k, a, b in sorted(segs):
            if out and out[-1][0] == k and abs(out[-1][2] - a) < 1e-6:
                out[-1] = (k, out[-1][1], b)
            else:
                out.append((k, a, b))
        return out
    return ([((a, k), (b, k)) for k, a, b in merge(hseg)] +
            [((k, a), (k, b)) for k, a, b in merge(vseg)])


def main():
    d = json.load(open(FLOOR))
    ox, oy = d['board']['origin_in_pcbnew']
    titles = {r['title'] for r in d['regions']}
    b = kl._board()
    old = []
    for sh in b.get_shapes():
        if sh.layer != BoardLayer.BL_User_1:
            continue
        name = type(sh).__name__
        if name == 'BoardRectangle':
            old.append(sh)
        elif name == 'BoardSegment':
            old.append(sh)
    tpl = None
    for t in b.get_text():
        if t.layer != BoardLayer.BL_User_1:
            continue
        v = t.value
        if (re.match(r'^\d\d[ab]? ', v) and any(x in v for x in titles)) or \
                re.search(r'mm2 = ', v) or re.match(r'^\+?[A-Z]+\d+$', v):
            if tpl is None and re.match(r'^\d\d[ab]? ', v):
                tpl = t
            old.append(t)
    new, texts = [], []
    for r in d['regions']:
        rid = r['id']
        if rid in FITTED:
            segs = [((a[0] + ox, a[1] + oy), (c[0] + ox, c[1] + oy)) for a, c in REG[rid]['walls']]
            label = f"{rid} {r['title']} [can] fence"
        else:
            rects = [(a + ox, b_ + oy, c + ox, e + oy) for a, b_, c, e in r['rects']]
            segs = outline(rects)
            label = f"{rid} {r['title']}" + (' [can]' if r.get('shield_frame') else '')
        for p, q in segs:
            s = BoardSegment()
            s.layer = BoardLayer.BL_User_1
            s.start = Vector2.from_xy(int(p[0] * NM), int(p[1] * NM))
            s.end = Vector2.from_xy(int(q[0] * NM), int(q[1] * NM))
            new.append(s)
        # title: inside the top-left corner of the first rect / lowest-left wall point
        if rid in FITTED:
            xs = [p[0] for s_ in segs for p in s_]
            ys = [p[1] for s_ in segs for p in s_]
            tx, ty = min(xs) + 0.6, max(ys) - 0.8
        else:
            r0 = r['rects'][0]
            tx, ty = r0[0] + ox + 0.6, r0[1] + oy + 1.4
        texts.append((label, tx, ty))
    # fixed parts (connectors, mounting holes): 3 mm cross + reference
    for q in d['parts']:
        if not q.get('fixed') or not q.get('ref'):
            continue
        x, y = q['x'] + ox, q['y'] + oy
        for p, r_ in (((x - 1.5, y), (x + 1.5, y)), ((x, y - 1.5), (x, y + 1.5))):
            s = BoardSegment()
            s.layer = BoardLayer.BL_User_1
            s.start = Vector2.from_xy(int(p[0] * NM), int(p[1] * NM))
            s.end = Vector2.from_xy(int(r_[0] * NM), int(r_[1] * NM))
            new.append(s)
        texts.append((q['ref'], x + 2.0, y - 0.6))
    c = b.begin_commit()
    try:
        b.remove_items(old)
        b.create_items(new)
        if tpl is not None:
            made = []
            for label, tx, ty in texts:
                t = type(tpl)()
                t.layer = BoardLayer.BL_User_1
                t.value = label
                t.position = Vector2.from_xy(int(tx * NM), int(ty * NM))
                t.attributes.size = tpl.attributes.size
                t.attributes.stroke_width = tpl.attributes.stroke_width
                t.attributes.horizontal_alignment = tpl.attributes.horizontal_alignment
                made.append(t)
            b.create_items(made)
        b.push_commit(c, "floor-plan regions redrawn on User.1")
    except Exception:
        b.drop_commit(c)
        raise
    print(json.dumps({"removed": len(old), "segments": len(new), "titles": len(texts),
                      "fence_regions": sorted(FITTED)}))


if __name__ == '__main__':
    main()
