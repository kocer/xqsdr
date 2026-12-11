#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generic structured placement of one schematic block into its region.

  place_block.py SHEET_PREFIX REGION_ID ANCHORS_JSON [--match RE] [--exclude RE] [--dry-run]

--match RE: only the parts of the sheet with a net matching RE (and the
anchors); --exclude RE: not the parts with a net matching RE. Use them when
one sheet is split over two regions.

ANCHORS_JSON: {"U801": [x, y], "U802": [x, y, rot], ...} in pcbnew mm (centre).
ICs without a fixed rot take the rotation (0/90/180/270) with the shortest
connections to the other anchors and to the parts outside the block. Then
every other part of the block goes to the nearest free place (inside the
region) at its connected pins; supply decoupling goes to the supply pins of
the block ICs, spread over the pins. Parts of other blocks inside the region
are parked off the board. One commit (one undo step).
"""
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kicad_live as kl  # noqa: E402
import wbctx  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FLOOR = os.path.join(HERE, '..', '..', 'hardware', 'main', 'floorplan.json')
GND = re.compile(r'^(GND|AGND|DGND)$')
RAIL = re.compile(r'^(\dV\d(_\w+)?|V\dP\d\w*|VSYS\w*|VBUS\w*|1V1\w*|1V2\w*|2V5\w*)$')
STEP = 0.25
CLR = 0.25
M = 1.0


def rotp(dx, dy, r_from, r_to):
    t = math.radians(r_to - r_from)
    c, s = round(math.cos(t)), round(math.sin(t))
    return (dx * c + dy * s, -dx * s + dy * c)


def main():
    sheet, rid, anchors = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
    dry = '--dry-run' in sys.argv
    d = json.load(open(FLOOR))
    ox, oy = d['board']['origin_in_pcbnew']
    W = ox + d['board']['width']
    reg = {r['id']: r for r in d['regions']}
    rects = [(ox + a + M, oy + b + M, ox + c - M, oy + e - M) for a, b, c, e in reg[rid]['rects']]
    b, info, nets, padpos = wbctx.load()
    args = sys.argv[4:]
    mre = re.compile(args[args.index('--match') + 1]) if '--match' in args else None
    xre = re.compile(args[args.index('--exclude') + 1]) if '--exclude' in args else None

    def wanted(r):
        ns = [n for n in nets.get(r, {}).values() if n]
        if r in anchors:
            return True
        if xre and any(xre.search(n) for n in ns):
            return False
        return mre is None or any(mre.search(n) for n in ns)
    blk = sorted(r for r in info if info[r]['sheet'].startswith(sheet) and not info[r]['locked']
                 and wanted(r))
    moves, rots, boxes = {}, {}, {}

    def size(ref, rot):
        return (info[ref]['w0'], info[ref]['h0']) if rot % 180 == 0 else (info[ref]['h0'], info[ref]['w0'])

    def put_c(ref, cx, cy, rot):
        w, h = size(ref, rot)
        odx, ody = rotp(info[ref]['ocx'], info[ref]['ocy'], info[ref]['rot'], rot)
        moves[ref] = (cx + odx, cy + ody)
        rots[ref] = rot
        boxes[ref] = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
        return boxes[ref]

    def pad_at(ref, num):
        if ref in moves:
            dx, dy = rotp(*padpos[ref][num], info[ref]['rot'], rots[ref])
            return moves[ref][0] + dx, moves[ref][1] + dy
        x, y = info[ref]['pos']
        return x + padpos[ref][num][0], y + padpos[ref][num][1]

    on_net = {}
    for r, ps in nets.items():
        for num, n in ps.items():
            if n and not GND.match(n) and not n.startswith('unconnected'):
                on_net.setdefault(n, []).append((r, num))
    outside = {r for r in info if r not in blk and info[r]['box'][0] < W + 5}

    # anchors and their rotation
    fixed_rot = {r: v[2] for r, v in anchors.items() if len(v) > 2}
    for r, v in anchors.items():
        put_c(r, v[0], v[1], v[2] if len(v) > 2 else 0)
    known = set(anchors) | outside

    def cost(ref):
        c = 0.0
        for num, n in nets[ref].items():
            ons = on_net.get(n, [])
            if not ons or len(ons) > 10 or RAIL.match(n):
                continue
            px, py = pad_at(ref, num)
            for r, k in ons:
                if r != ref and r in known:
                    qx, qy = pad_at(r, k)
                    c += math.hypot(px - qx, py - qy)
        return c
    for _ in range(3):
        for r, v in anchors.items():
            if r in fixed_rot:
                continue
            best = None
            for rot in (0, 90, 180, 270):
                put_c(r, v[0], v[1], rot)
                c = cost(r)
                if best is None or c < best[0] - 1e-6:
                    best = (c, rot)
            put_c(r, v[0], v[1], best[1])

    # occupancy; park foreign parts inside the region
    occ, park = list(boxes.values()), []
    for r in outside:
        bx = info[r]['box']
        inside_reg = any(bx[0] < q[2] and q[0] < bx[2] and bx[1] < q[3] and q[1] < bx[3] for q in rects)
        if inside_reg and not info[r]['locked'] and r not in anchors:
            park.append(r)
            continue
        occ.append(bx)

    def free(rr):
        return all(not (rr[0] < o[2] + CLR and o[0] - CLR < rr[2] and rr[1] < o[3] + CLR and
                        o[1] - CLR < rr[3]) for o in occ)

    def inside(rr):
        return any(rr[0] >= q[0] and rr[1] >= q[1] and rr[2] <= q[2] and rr[3] <= q[3] for q in rects)

    def nearest(w, h, tx, ty):
        for ring in range(400):
            found = None
            for i in range(-ring, ring + 1):
                for j in ((-ring, ring) if abs(i) != ring else range(-ring, ring + 1)):
                    cx, cy = tx + i * STEP, ty + j * STEP
                    rr = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                    if inside(rr) and free(rr):
                        dd = (cx - tx) ** 2 + (cy - ty) ** 2
                        if found is None or dd < found[0]:
                            found = (dd, cx, cy)
            if found:
                return found
        return None

    ics = [r for r in blk if r in moves and re.match(r'^U', r)]
    pin_use = {}

    def targets(ref):
        nn = {n for n in nets[ref].values() if n and not GND.match(n) and not n.startswith('unconnected')}
        if nn and all(RAIL.match(n) for n in nn):
            cand = sorted((pin_use.get((u, k), 0), u, k) for u in ics for k, n in nets[u].items()
                          if n in nn)
            if cand:
                _, u, k = cand[0]
                pin_use[(u, k)] = cand[0][0] + 1
                return [pad_at(u, k)]
        pts = []
        for n in nn:
            ons = on_net.get(n, [])
            if len(ons) > 14:
                continue
            for r, k in ons:
                if r != ref and (r in moves or r in outside):
                    pts.append(pad_at(r, k))
        return pts
    rest = [r for r in blk if r not in moves]
    unplaced = []
    for _ in range(3):
        rest.sort(key=lambda r: (-len(targets(r)) if False else 0, -info[r]['w0'] * info[r]['h0']))
        left = []
        for ref in rest:
            pts = targets(ref)
            if not pts:
                left.append(ref)
                continue
            tx = sum(p[0] for p in pts) / len(pts)
            ty = sum(p[1] for p in pts) / len(pts)
            # target outside the region (e.g. the regulator of a rail): the
            # nearest point of the region, where the line enters the block
            q = min(rects, key=lambda q: (max(q[0] - tx, 0, tx - q[2]) ** 2 +
                                          max(q[1] - ty, 0, ty - q[3]) ** 2))
            tx, ty = min(max(tx, q[0]), q[2]), min(max(ty, q[1]), q[3])
            best = None
            for rot in (0, 90):
                w, h = size(ref, rot)
                f = nearest(w, h, tx, ty)
                if f and (best is None or f[0] < best[0] - 0.01):
                    best = (f[0], f[1], f[2], rot)
            if not best:
                if os.environ.get('PB_DEBUG'):
                    print('DEBUG', ref, 'target', round(tx, 2), round(ty, 2), 'pts', pts[:3])
                unplaced.append(ref)
                continue
            occ.append(put_c(ref, best[1], best[2], best[3]))
        if len(left) == len(rest):
            break
        rest = left
    for ref in rest:                              # no connection at all: region centre
        q = rects[0]
        w, h = size(ref, 0)
        f = nearest(w, h, (q[0] + q[2]) / 2, (q[1] + q[3]) / 2)
        if f:
            occ.append(put_c(ref, f[1], f[2], 0))
        else:
            unplaced.append(ref)
    out = [{"ref": r, "x": round(x, 3), "y": round(y, 3), "rot": rots[r]} for r, (x, y) in moves.items()]
    out += [{"ref": r, "x": W + 15 + (i % 10) * 4, "y": oy + 175 + (i // 10) * 4}
            for i, r in enumerate(park)]
    print(json.dumps({"block": sheet, "placed": len(moves), "parked": park, "unplaced": unplaced,
                      "rot": {r: rots[r] for r in anchors}}))
    if not dry:
        print(kl.place(out, f"{sheet} structured placement"))


if __name__ == '__main__':
    main()
