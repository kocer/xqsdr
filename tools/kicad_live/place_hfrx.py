#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Structured placement of the HF RX block (sheet 03) on the live board.

Layout inside region 03 (board mm, see hardware/main/floorplan.json):
  - left end: J301, input protection (GDT, ESD, bleed, DC block)
  - top row: relay cascade K309 K310 K311 K301 K302 K303 K304 K306
  - under each relay: its band filter, parts in signal order (snake),
    shunt parts next to their node
  - bottom row: relay driver U303 and coil resistors
  - right end: limiter, PE4312, preamp and its bypass relays, LW output
    relay K312, anti-alias filter (to the ADC region below)
One undo step. Usage: place_hfrx.py [--dry-run]
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kicad_live as kl  # noqa: E402

NM = 1e6
GND = re.compile(r'^GND$')


def main(dry=False):
    fpj = json.load(open(os.path.join(os.path.dirname(__file__), '..', '..',
                                      'hardware', 'main', 'floorplan.json')))
    ox, oy = fpj['board']['origin_in_pcbnew']
    reg = [r for r in fpj['regions'] if r['id'] == '03'][0]['rects'][0]
    X0, Y0, X1, Y1 = ox + reg[0], oy + reg[1], ox + reg[2], oy + reg[3]
    b = kl._board()
    fps = b.get_footprints()
    boxes = b.get_item_bounding_box(fps)
    by_id = {f.id.value: f for f in fps}
    info = {}
    for f, bx in zip(fps, boxes):
        r = (bx.pos.x / NM, bx.pos.y / NM, (bx.pos.x + bx.size.x) / NM,
             (bx.pos.y + bx.size.y) / NM)
        info[kl._ref(f)] = dict(w=r[2] - r[0], h=r[3] - r[1],
                                offx=f.position.x / NM - r[0],
                                offy=f.position.y / NM - r[1],
                                sheet=f.symbol_sheet_filename or '')
    nets, padpos = {}, {}
    for p in b.get_pads():
        f = by_id.get(p.parent.value) if p.parent is not None else None
        if f is None:
            continue
        nets.setdefault(kl._ref(f), {})[p.number] = p.net.name if p.net else ''
        padpos.setdefault(kl._ref(f), {})[p.number] = (p.position.x / NM - f.position.x / NM,
                                                      p.position.y / NM - f.position.y / NM)
    hf = {r for r, d in info.items() if d['sheet'].startswith('03_')}
    moves = {}

    def put(ref, x, y):
        """Put the bounding box top-left corner of ref at x, y."""
        d = info[ref]
        moves[ref] = (x + d['offx'], y + d['offy'])
        return x + d['w'], y + d['h']

    def netset(ref):
        return set(nets.get(ref, {}).values()) - {''}

    def chain(start, end, pool):
        """Signal-order list of a ladder from net start to net end."""
        order, node, used, guard = [], start, set(), 0
        while node != end and guard < 40:
            guard += 1
            # shunt parts on this node (to GND or to a side node M*)
            for r in sorted(pool - used):
                ns = netset(r)
                if node in ns and len(ns) == 2:
                    other = (ns - {node}).pop()
                    if GND.match(other):
                        order.append(r); used.add(r)
                    elif re.search(r'_M\d+$', other):
                        order.append(r); used.add(r)
                        for r2 in sorted(pool - used):
                            if other in netset(r2):
                                order.append(r2); used.add(r2)
            # series part to the next main node
            nxt = None
            for r in sorted(pool - used):
                ns = netset(r)
                if node in ns and len(ns) == 2:
                    other = (ns - {node}).pop()
                    if not GND.match(other) and not re.search(r'_M\d+$', other):
                        nxt = (r, other)
                        break
            if not nxt:
                break
            order.append(nxt[0]); used.add(nxt[0])
            # parts in parallel with the series part (series LC tanks)
            for r in sorted(pool - used):
                if netset(r) == {node, nxt[1]}:
                    order.append(r); used.add(r)
            node = nxt[1]
        for r in sorted(pool - used):           # shunts on the end node
            if end in netset(r):
                order.append(r); used.add(r)
        return order

    def snake(refs, x0, y0, x1, y1, gap=0.4):
        """Fill a box row by row, alternating direction."""
        x, y, row_h, ltr, row = x0, y0, 0.0, True, []
        rows = []
        for r in refs:
            w, h = info[r]['w'], info[r]['h']
            if row and sum(info[q]['w'] + gap for q in row) + w > (x1 - x0):
                rows.append(row); row = []
            row.append(r)
        if row:
            rows.append(row)
        for i, row in enumerate(rows):
            row_h = max(info[q]['h'] for q in row)
            seq = row if i % 2 == 0 else list(reversed(row))
            x = x0
            if i % 2 == 1:
                x = x1 - sum(info[q]['w'] + gap for q in row) + gap
            for q in seq:
                put(q, x, y + (row_h - info[q]['h']) / 2)
                x += info[q]['w'] + gap
            y += row_h + gap
        return y

    passives = {r for r in hf if re.match(r'^(C|L|R|D)\d', r)}
    # ---- relay row
    relays = ['K309', 'K310', 'K311', 'K301', 'K302', 'K303', 'K304', 'K306']
    m = 1.5                                        # fence clearance
    xr = X0 + 14.0                                 # after hole/J301/protection
    top = Y0 + m
    pitch = max(info[k]['w'] for k in relays) + 1.0
    col = {}
    for i, k in enumerate(relays):
        put(k, xr + i * pitch, top)
        col[k] = (xr + i * pitch, xr + i * pitch + pitch - 1.0)
    ytop_f = top + max(info[k]['h'] for k in relays) + 2.6   # coil resistor strip
    ybot = Y1 - m
    # ---- band filters under their relay
    bands = {'K301': '1', 'K302': '2', 'K303': '3', 'K304': '4', 'K306': '6'}
    used = set()
    for k, n in bands.items():
        pool = {r for r in passives if any(re.match(fr'^HFRX_B{n}_', x) for x in netset(r))}
        seq = chain(f'HFRX_B{n}_I', f'HFRX_B{n}_O', pool)
        used |= set(seq)
        snake(seq, col[k][0], ytop_f, col[k][1], ybot - 6.0)
    # band 5 (17-10 m) between K309 and K310: box under both
    pool = {r for r in passives if any(x.startswith('HFRX_B5_') for x in netset(r))}
    seq = chain('HFRX_B5_I', 'HFRX_B5_O', pool)
    used |= set(seq)
    snake(seq, col['K309'][0], ytop_f, col['K310'][1], ybot - 6.0)
    # LW/MW filter under K311
    pool = {r for r in passives if any(x.startswith('HFRX_BL_') for x in netset(r))
            and not r.startswith('D')}
    seq = chain('HFRX_BL_I', 'HFRX_BL_O', pool)
    used |= set(seq)
    snake(seq, col['K311'][0], ytop_f, col['K311'][1], ybot - 6.0)
    # ---- input protection between J301 and K309
    prot = [r for r in ('E301', 'D301', 'R301', 'C374') if r in info]
    used |= set(prot)
    snake(prot, X0 + 7.5, Y0 + 13.0, xr - 0.6, Y0 + 28.0)
    # ---- bottom row: driver and coil resistors
    coil = {}
    for r in hf:
        if re.match(r'^R3(0[2-7]|1[3-9]|2[0-9])$', r):
            for k in [k for k in hf if k.startswith('K')]:
                a1 = nets.get(k, {}).get('A1')
                if a1 and a1 in netset(r):
                    coil[r] = (k, 'A1')
    for r in ('R314', 'R316'):
        for k in ('K307', 'K308'):
            for pn, nn in nets.get(k, {}).items():
                if r in info and nn in netset(r) and nn not in ('GND', ''):
                    coil[r] = (k, pn)
    used |= set(coil)
    drv = ['U303'] + \
        sorted(r for r in hf if r in ('C369', 'C370'))
    used |= set(drv)
    snake(drv, col['K302'][0], ybot - 5.6, col['K304'][1], ybot)
    # ---- right end: post-bank chain
    xs = col['K306'][1] + 1.5
    rest = [r for r in hf if r not in used and r not in relays and r != 'J301']
    post_rel = [k for k in ('K307', 'K308', 'K312') if k in info]
    y = top
    x = xs
    for k in post_rel[:2]:
        x, _ = put(k, x, y)
        x += 0.8
    y = top + max(info[k]['h'] for k in post_rel[:2]) + 2.6     # coil/termination strip
    order = ['D302', 'D303', 'U301', 'R308', 'R309', 'R310', 'R311', 'R312', 'C355',
             'C356', 'C357', 'C358', 'U302', 'R317', 'D304', 'L320', 'C359', 'C360', 'C361']
    mid = [r for r in order if r in rest]
    y = snake(mid, xs, y, X1 - m, ybot - 11.0, gap=0.25)
    put('K312', xs, ybot - info['K312']['h'])
    aaf = [r for r in ('C362', 'L321', 'C363', 'C364', 'L322', 'C365', 'C366', 'L323',
                       'C367', 'C368', 'D305', 'D306') if r in rest]
    snake(aaf, xs + info['K312']['w'] + 0.8, ybot - 10.5, X1 - m, ybot)
    for r, (k, pin) in coil.items():
        if k not in moves:
            continue
        kx, ky = moves[k]
        dx, dy = padpos[k][pin]
        px, py = kx + dx, ky + dy
        bottom = ky - info[k]['offy'] + info[k]['h']
        if bottom + 0.3 + info[r]['h'] > ybot:          # relay at the bottom edge:
            left_x = kx - info[k]['offx']                # put it at the left side
            put(r, left_x - info[r]['w'] - 0.3, py - info[r]['h'] / 2)
        else:
            put(r, px - info[r]['w'] / 2, bottom + 0.3)
    left = [r for r in rest if r not in moves and r not in post_rel and r not in coil]
    out = [{"ref": r, "x": round(x, 3), "y": round(y, 3)}
           for r, (x, y) in moves.items()]
    print(json.dumps({"moved": len(out), "not_moved": sorted(left),
                      "region": [X0, Y0, X1, Y1]}))
    if not dry:
        print(kl.place(out, "HF RX structured placement"))


if __name__ == '__main__':
    main('--dry-run' in sys.argv)
