#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fit the shield fence of a region to its placed parts.

Wall centre lines 1.1 mm outside the part courtyards (ring half width 0.5
+ keepout 0.3 + 0.3). Parts with their centre above the top of the main
region rect form a tab. Checks that no other part is within 0.8 mm of a
wall, writes the walls to tools/fences/regions.py, regenerates the fence
footprints (mkfences.py) and redraws User.1 (draw_regions.py).

Usage: fit_fence.py REGION [--dry-run]     (REGION: 04)
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kicad_live as kl  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FLOOR = os.path.join(HERE, '..', '..', 'hardware', 'main', 'floorplan.json')
FENCES = os.path.join(HERE, '..', 'fences')
PARTS = {'04': r'^[A-Z]+4\d\d$'}
TITLE = {'04': 'ADC'}
C = 1.1
KEEP = 0.8


def main():
    rid = sys.argv[1]
    dry = '--dry-run' in sys.argv
    d = json.load(open(FLOOR))
    ox, oy = d['board']['origin_in_pcbnew']
    reg = {r['id']: r for r in d['regions']}[rid]
    split = oy + reg['rects'][0][1]
    W = ox + d['board']['width']
    fl = kl.list_footprints(limit=5000, with_bbox=True)
    mine = [f for f in fl if re.match(PARTS[rid], f['ref']) and f['bbox'][0] < W]
    up = [f for f in mine if (f['bbox'][1] + f['bbox'][3]) / 2 < split]
    lo = [f for f in mine if f not in up]

    def bb(L):
        return [min(f['bbox'][0] for f in L), min(f['bbox'][1] for f in L),
                max(f['bbox'][2] for f in L), max(f['bbox'][3] for f in L)]
    r2 = lambda v: round(v, 2)  # noqa: E731
    L = bb(lo)
    x0, yt, x1, yb = r2(L[0] - C), r2(L[1] - C), r2(L[2] + C), r2(L[3] + C)
    if up:
        U = bb(up)
        ux0, uyt, ux1 = r2(U[0] - C), r2(U[1] - C), r2(U[2] + C)
        if ux1 > x1 - 1.5:                      # tab flush with the right wall
            x1 = max(x1, ux1)
            poly = [(x0, yt), (ux0, yt), (ux0, uyt), (x1, uyt), (x1, yb), (x0, yb)]
        else:
            poly = [(x0, yt), (ux0, yt), (ux0, uyt), (ux1, uyt), (ux1, yt), (x1, yt),
                    (x1, yb), (x0, yb)]
    else:
        poly = [(x0, yt), (x1, yt), (x1, yb), (x0, yb)]
    segs = list(zip(poly, poly[1:] + poly[:1]))
    conflicts = []
    for f in fl:
        if f in mine or f['bbox'][0] > W:
            continue
        a, b_, c, e = f['bbox']
        for p, q in segs:
            sx0, sx1 = sorted((p[0], q[0]))
            sy0, sy1 = sorted((p[1], q[1]))
            if a < sx1 + KEEP and c > sx0 - KEEP and b_ < sy1 + KEEP and e > sy0 - KEEP:
                conflicts.append(f['ref'])
                break
    print(json.dumps({"region": rid, "poly": poly, "conflicts": conflicts}))
    if dry or conflicts:
        sys.exit(1 if conflicts else 0)
    loc = [(r2(x - ox), r2(y - oy)) for x, y in poly]
    walls = ", ".join(f"(({a[0]},{a[1]}),({b[0]},{b[1]}))"
                      for a, b in zip(loc, loc[1:] + loc[:1]))
    path = os.path.join(FENCES, 'regions.py')
    s = open(path).read()
    old = re.search(rf" '{rid}': dict\(title='{TITLE[rid]}', walls=\[.*?\],\n.*?\),\n", s, re.S)
    new = (f" '{rid}': dict(title='{TITLE[rid]}', walls=[{walls}],\n"
           f"        note='fitted to the placed parts (tools/kicad_live/fit_fence.py); "
           f"signal lines cross the walls on L3/L4'),\n")
    s = s[:old.start()] + new + s[old.end():]
    open(path, 'w').write(s)
    subprocess.run([sys.executable, os.path.join(FENCES, 'mkfences.py')], check=True,
                   stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable, os.path.join(HERE, 'draw_regions.py')], check=True)


if __name__ == '__main__':
    main()
