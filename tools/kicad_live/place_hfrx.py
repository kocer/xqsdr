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
    rr = [r for r in fpj['regions'] if r['id'] == '03'][0]['rects']
    YEXT = oy + rr[1][3] if len(rr) > 1 else Y1      # extension above the ADC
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

    def stages(start, end, pool):
        """Ladder as a list of ('series', [parallel parts]) and
        ('shunt', [stacked parts]) in signal order."""
        out, node, used_l, guard = [], start, set(), 0
        while guard < 40:
            guard += 1
            for r in sorted(pool - used_l):         # shunts on this node
                ns = netset(r)
                if node in ns and len(ns) == 2:
                    other = (ns - {node}).pop()
                    if GND.match(other):
                        out.append(('shunt', [r])); used_l.add(r)
                    elif re.search(r'_M\d+$', other):
                        stack = [r]; used_l.add(r)
                        grp = []
                        for r2 in sorted(pool - used_l):
                            if other in netset(r2):
                                grp.append(r2); used_l.add(r2)
                        if grp:
                            stack.append(tuple(grp))     # parallel: side by side
                        out.append(('shunt', stack))
            if node == end:
                break
            nxt = None
            for r in sorted(pool - used_l):
                ns = netset(r)
                if node in ns and len(ns) == 2:
                    other = (ns - {node}).pop()
                    if not GND.match(other) and not re.search(r'_M\d+$', other):
                        nxt = (r, other); break
            if not nxt:
                break
            par = [nxt[0]]; used_l.add(nxt[0])
            for r in sorted(pool - used_l):
                if netset(r) == {node, nxt[1]}:
                    par.append(r); used_l.add(r)
            out.append(('series', par))
            node = nxt[1]
        return out, used_l

    rots = {}
    GAP = 0.35

    def el_len(e):          # length of a stack element along the stack (rotated 90)
        return max(info[p]['w'] for p in e) if isinstance(e, tuple) else info[e]['w']

    VMAX = 4.2              # longer shunt stacks lie along the row

    def stack_len(parts):
        return sum(el_len(e) + GAP for e in parts) - GAP

    def el_wid(e):          # width across the stack
        return (sum(info[p]['h'] + GAP for p in e) - GAP) if isinstance(e, tuple) \
            else info[e]['h']

    def layout(stg, x0, y0, width, commit=False):
        """Rows of the ladder in a column x0..x0+width from y0 down.
        Series parts lie along the row (0 deg), shunt parts hang below
        their node (90 deg, GND end down). Returns the used height."""
        rows, row, length = [], [], 0.0
        for kind, parts in stg:
            if kind == 'series':
                ln = max(info[p]['w'] for p in parts)
            elif stack_len(parts) <= VMAX:
                ln = max(el_wid(e) for e in parts)          # vertical stack
            else:
                ln = sum(el_len(e) + GAP for e in parts) - GAP   # lying along the row
            if row and length + ln > width:
                rows.append(row); row, length = [], 0.0
            row.append((kind, parts, ln)); length += ln + GAP
        if row:
            rows.append(row)
        y = y0
        for i, row in enumerate(rows):
            ser_h = max([sum(info[p]['h'] for p in parts) + GAP * (len(parts) - 1)
                         for kind, parts, _ in row if kind == 'series'] + [1.0])
            # shunt stacks alternate: below, above, below, ... the signal line
            side, below, above = {}, 0.0, 0.0
            k = 0
            for kind, parts, _ in row:
                if kind == 'shunt' and stack_len(parts) > VMAX:
                    side[id(parts)] = 1
                    below = max(below, ser_h / 2 + GAP + max(el_wid(e) for e in parts) + GAP)
                    continue
                if kind == 'shunt':
                    ln = sum(el_len(e) + GAP for e in parts)
                    side[id(parts)] = 1 if k % 2 == 0 else -1
                    if k % 2 == 0:
                        below = max(below, ln)
                    else:
                        above = max(above, ln)
                    k += 1
            yc = y + above + ser_h / 2           # signal line of this row
            seq = row if i % 2 == 0 else list(reversed(row))
            tot = sum(ln + GAP for _, _, ln in row) - GAP
            x = x0 if i % 2 == 0 else x0 + width - tot
            for kind, parts, ln in seq:
                if commit:
                    if kind == 'series':
                        yy = yc - (sum(info[p]['h'] for p in parts) +
                                   GAP * (len(parts) - 1)) / 2
                        for p in parts:
                            moves[p] = (x + ln / 2, yy + info[p]['h'] / 2)
                            rots[p] = 0
                            yy += info[p]['h'] + GAP
                    elif stack_len(parts) > VMAX:
                        # lying stack under the line: first part at the node
                        gx = x
                        yy = yc + ser_h / 2 + GAP
                        for e in parts:
                            grp = e if isinstance(e, tuple) else (e,)
                            gy = yy
                            for p in grp:
                                moves[p] = (gx + info[p]['w'] / 2, gy + info[p]['h'] / 2)
                                rots[p] = 0
                                gy += info[p]['h'] + GAP
                            gx += el_len(e) + GAP
                    else:
                        sgn = side[id(parts)]
                        yy = yc + sgn * (ser_h / 2 * 0.0 + 0.0)
                        for e in parts:            # GND end away from the line
                            L = el_len(e)
                            grp = e if isinstance(e, tuple) else (e,)
                            gx = x + ln / 2 - el_wid(e) / 2
                            for p in grp:
                                moves[p] = (gx + info[p]['h'] / 2, yy + sgn * L / 2)
                                rots[p] = 90
                                gx += info[p]['h'] + GAP
                            yy += sgn * (L + GAP)
                x += ln + GAP
            y = yc + max(ser_h / 2, below) + GAP
        return y - y0

    def need_width(stg, height, wmin):
        w = wmin
        while w < 60 and layout(stg, 0, 0, w) > height:
            w += 0.5
        return w

    # ---- modules: relay(s) + ladder
    m = 1.5                                        # fence clearance
    xr = X0 + 14.0                                 # after hole/J301/protection
    top = Y0 + m
    ybot = Y1 - m
    rel_h = max(info[k]['h'] for k in ('K301', 'K309'))
    ytop_f = top + rel_h + 2.6                     # coil resistor strip
    fh = ybot - ytop_f                             # filter height
    mods = [(['K309', 'K310'], 'HFRX_B5_I', 'HFRX_B5_O', r'^HFRX_B5_'),
            (['K311'], 'HFRX_BL_I', 'HFRX_BL_O', r'^HFRX_BL_'),
            (['K301'], 'HFRX_B1_I', 'HFRX_B1_O', r'^HFRX_B1_'),
            (['K302'], 'HFRX_B2_I', 'HFRX_B2_O', r'^HFRX_B2_'),
            (['K303'], 'HFRX_B3_I', 'HFRX_B3_O', r'^HFRX_B3_'),
            (['K304'], 'HFRX_B4_I', 'HFRX_B4_O', r'^HFRX_B4_'),
            (['K306'], 'HFRX_B6_I', 'HFRX_B6_O', r'^HFRX_B6_')]
    used = set()
    plan = []
    relays = [k for rel, *_ in mods for k in rel]
    for rel, a_in, a_out, rx in mods:
        pool = {r for r in passives if any(re.match(rx, x) for x in netset(r))
                and not r.startswith('D')}
        stg, u = stages(a_in, a_out, pool)
        used |= u
        wrel = sum(info[k]['w'] for k in rel) + 1.0 * (len(rel) - 1)
        plan.append((rel, stg, max(wrel, need_width(stg, fh, wrel))))
    right_end = 26.0                               # K307/K308, PE4312, preamp, AAF
    avail = (X1 - m - right_end) - xr
    MG = 0.6                                       # gap between modules
    need = sum(w for _, _, w in plan) + MG * (len(plan) - 1)
    extra = max(0.0, (avail - need) / len(plan))
    x = xr
    col = {}
    col_bottom = {}
    for rel, stg, w in plan:
        w += extra
        # relays centred in the column, side by side
        wrel = sum(info[k]['w'] for k in rel) + 1.0 * (len(rel) - 1)
        rx0 = x + (w - wrel) / 2
        for k in rel:
            put(k, rx0, top)
            col[k] = (x, x + w)
            rx0 += info[k]['w'] + 1.0
        hmod = layout(stg, x, ytop_f, w, commit=True)
        for k in rel:
            col_bottom[k] = ytop_f + hmod
        x += w + MG
    print(json.dumps({"bank_need_mm": round(need, 1), "bank_avail_mm": round(avail, 1),
                      "fh": round(fh, 1),
                      "widths": {"+".join(r): round(w, 1) for r, _, w in plan}}))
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
    snake(drv, X0 + 7.0, ybot - 9.0, xr - 0.6, ybot)        # under J301, clear of J6001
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
    kx0 = X1 - m - info['K312']['w']
    row1 = [r for r in ('D302', 'D303', 'U301', 'R308', 'R309', 'R310', 'R311', 'R312',
                        'C355', 'C356') if r in rest]
    y2 = snake(row1, xs, y, X1 - m, y + 6.0, gap=0.3)
    row2 = [r for r in ('D304', 'R317', 'U302', 'C357', 'C358') if r in rest]
    y3 = snake(row2, xs, y2, kx0 - 0.4, y2 + 5.0, gap=0.3)
    sup = [r for r in ('L320', 'C359', 'C361') if r in rest]   # preamp supply
    snake(sup, kx0, y2, X1 - m, ybot - info['K312']['h'] - 0.4, gap=0.3)
    put('K312', kx0, ybot - info['K312']['h'])
    if 'C360' in rest:                     # 10 uF upright at the left side of K312
        moves['C360'] = (kx0 - 0.3 - info['C360']['h'] / 2,
                         ybot - info['K312']['h'] / 2 - 1.0)
        rots['C360'] = 90
    aafpool = {r for r in rest if any(n in ('RF_HF_AAF_IN', 'RF_HF_AAF_OUT') or
                                      n.startswith('HFRX_AAF_') for n in netset(r))
               and re.match(r'^[CL]', r)}
    stg_aaf, _ = stages('RF_HF_AAF_IN', 'RF_HF_AAF_OUT', aafpool)
    aaf_w = kx0 - 0.7 - info['C360']['h'] - 0.4 - xs
    layout(stg_aaf, xs, y3, aaf_w, commit=True)       # may use the extension to YEXT
    print(json.dumps({"col_bottom": {k: round(v, 1) for k, v in col_bottom.items()},
                      "cols": {k: [round(a, 1), round(b, 1)] for k, (a, b) in col.items()},
                      "y3": round(y3, 1), "ybot": round(ybot, 1)}))
    lim = [r for r in ('D305', 'D306') if r in rest]          # LW output limiter
    snake(lim, col['K311'][0], col_bottom['K311'] + 0.3, col['K311'][1], ybot)
    for r, (k, pin) in coil.items():
        if k not in moves:
            continue
        kx, ky = moves[k]
        dx, dy = padpos[k][pin]
        px, py = kx + dx, ky + dy
        bottom = ky - info[k]['offy'] + info[k]['h']
        if bottom + 0.3 + info[r]['h'] > ybot:          # relay at the bottom edge:
            left_x = kx - info[k]['offx']                # put it at the left side
            put(r, left_x - info[r]['w'] - 0.3, ky - info[k]['offy'] + info[k]['h'] - info[r]['h'])
        else:
            put(r, px - info[r]['w'] / 2, bottom + 0.3)
    left = [r for r in rest if r not in moves and r not in post_rel and r not in coil]
    out = []
    for r, (x, y) in moves.items():
        it = {"ref": r, "x": round(x, 3), "y": round(y, 3)}
        if r in rots:
            it["rot"] = rots[r]
        out.append(it)
    print(json.dumps({"moved": len(out), "not_moved": sorted(left),
                      "region": [X0, Y0, X1, Y1]}))
    if not dry:
        print(kl.place(out, "HF RX structured placement"))


if __name__ == '__main__':
    main('--dry-run' in sys.argv)
