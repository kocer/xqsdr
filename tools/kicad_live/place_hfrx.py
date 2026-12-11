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
        w_, h_ = r[2] - r[0], r[3] - r[1]
        q90 = round(f.orientation.degrees) % 180 == 90
        info[kl._ref(f)] = dict(w=w_, h=h_,
                                w0=h_ if q90 else w_, h0=w_ if q90 else h_,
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
    GAP = float(os.environ.get("HF_GAP", "0.4"))
    ONE_SIDE = os.environ.get("HF_ONE_SIDE", "1") == "1"   # all shunts on the GND side below the line
    VIA = 0.6                # room for the GND via at a shunt end
    VMAX = 4.2               # longer shunt stacks lie along the row
    ROWGAP = 0.4             # extra space between rows
    SEP = 2.0                # min gap between input-port and output-port parts

    def ind_rot(stg):
        """Alternate 0/90 deg over all inductors of a module in signal order,
        so neighbouring inductors are crossed (less magnetic coupling)."""
        r, k = {}, 0
        for kind, parts in stg:
            for e in parts:
                for p in (e if isinstance(e, tuple) else (e,)):
                    if p.startswith('L'):
                        r[p] = 90 if k % 2 else 0
                        k += 1
        return r

    def sz(p, rot):
        """(x size, y size) of a part at rot."""
        return (info[p]['w0'], info[p]['h0']) if rot % 180 == 0 else (info[p]['h0'], info[p]['w0'])

    def prot(p, lr, base):
        return lr.get(p, base)

    def el_lying(e, lr):
        """Lying element (base 0 deg): (length along x, height in y)."""
        grp = e if isinstance(e, tuple) else (e,)
        xs = [sz(p, prot(p, lr, 0)) for p in grp]
        return max(a for a, _ in xs), sum(b for _, b in xs) + GAP * (len(xs) - 1)

    def el_vert(e, lr):
        """Upright element (base 90 deg): (width in x, length in y)."""
        grp = e if isinstance(e, tuple) else (e,)
        xs = [sz(p, prot(p, lr, 90)) for p in grp]
        return sum(a for a, _ in xs) + GAP * (len(xs) - 1), max(b for _, b in xs)

    def vstack_len(parts, lr):
        return sum(el_vert(e, lr)[1] + GAP for e in parts) - GAP

    def layout(stg, x0, y0, width, commit=False, end_x=None, rowgap=ROWGAP):
        """Rows of the ladder in a column x0..x0+width from y0 down; every
        row left to right, the last row ends under the output pin (end_x).
        Series parts lie along the row, short shunt stacks stand upright at
        their node on alternating sides (GND end away from the line, room
        for a via), long stacks lie under the line. Returns the height."""
        lr = ind_rot(stg)
        items = []
        for kind, parts in stg:
            if kind == 'series':
                ln = max(sz(p, prot(p, lr, 0))[0] for p in parts)
                items.append(('series', parts, ln))
            elif vstack_len(parts, lr) <= VMAX:
                ln = max(el_vert(e, lr)[0] for e in parts)
                items.append(('vert', parts, ln))
            else:
                ln = sum(el_lying(e, lr)[0] + GAP for e in parts) - GAP + VIA
                items.append(('lying', parts, ln))
        rows, row, length = [], [], 0.0
        for it in items:
            if row and length + it[2] > width:
                rows.append(row); row, length = [], 0.0
            row.append(it); length += it[2] + GAP
        if row:
            rows.append(row)
        y = y0
        for i, row in enumerate(rows):
            ser_h = max([sum(sz(p, prot(p, lr, 0))[1] for p in parts) + GAP * (len(parts) - 1)
                         for kind, parts, _ in row if kind == 'series'] + [1.0])
            side, below, above, k = {}, ser_h / 2, ser_h / 2, 0
            for kind, parts, _ in row:
                if kind == 'lying':
                    below = max(below, ser_h / 2 + GAP + max(el_lying(e, lr)[1] for e in parts) + GAP)
                elif kind == 'vert':
                    ln = vstack_len(parts, lr) + VIA
                    side[id(parts)] = 1 if (ONE_SIDE or k % 2 == 0) else -1
                    if side[id(parts)] > 0:
                        below = max(below, ln)
                    else:
                        above = max(above, ln)
                    k += 1
            yc = y + above
            tot = sum(ln + GAP for _, _, ln in row) - GAP
            if i < len(rows) - 1:
                x = x0
            else:
                ex = x0 + width if end_x is None else end_x
                x = min(max(ex - tot, x0), x0 + width - tot)
            for kind, parts, ln in row:
                if commit:
                    if kind == 'series':
                        hs = [sz(p, prot(p, lr, 0))[1] for p in parts]
                        yy = yc - (sum(hs) + GAP * (len(parts) - 1)) / 2
                        for p, h in zip(parts, hs):
                            moves[p] = (x + ln / 2, yy + h / 2)
                            rots[p] = prot(p, lr, 0)
                            yy += h + GAP
                    elif kind == 'lying':
                        gx, yy = x, yc + ser_h / 2 + GAP
                        for e in parts:
                            grp = e if isinstance(e, tuple) else (e,)
                            gy = yy
                            for p in grp:
                                ro = prot(p, lr, 0)
                                w, h = sz(p, ro)
                                moves[p] = (gx + w / 2, gy + h / 2)
                                rots[p] = ro
                                gy += h + GAP
                            gx += el_lying(e, lr)[0] + GAP
                    else:
                        sgn = side[id(parts)]
                        yy = yc + sgn * (ser_h / 2 if False else 0.0)
                        for e in parts:
                            grp = e if isinstance(e, tuple) else (e,)
                            ew, el = el_vert(e, lr)
                            gx = x + ln / 2 - ew / 2
                            for p in grp:
                                ro = prot(p, lr, 90)
                                w, h = sz(p, ro)
                                moves[p] = (gx + w / 2, yy + sgn * el / 2)
                                rots[p] = ro
                                gx += w + GAP
                            yy += sgn * (el + GAP)
                x += ln + GAP
            y = yc + below + GAP + (rowgap if i < len(rows) - 1 else 0.0)
        return y - y0

    def u_items(stg):
        """Along-lane size of each stage in a U lane."""
        its = []
        for kind, parts in stg:
            if kind == 'series':
                along = max(info[p]['w'] for p in parts)           # rot 90: long side along y
                across = sum(info[p]['h'] for p in parts) + GAP * (len(parts) - 1)
                its.append(('series', parts, along, across))
            else:
                # stack lies outward (rot 0); parallel parts stacked along the lane
                thick = max(sum(info[q]['h'] for q in (e if isinstance(e, tuple) else (e,)))
                            + GAP * (len(e if isinstance(e, tuple) else (e,)) - 1) for e in parts)
                length = sum(max(info[q]['w'] for q in (e if isinstance(e, tuple) else (e,)))
                             + GAP for e in parts) - GAP + VIA
                its.append(('shunt', parts, thick, length))
        return its

    def layout_u(stg, ax, bx, ytop, commit=False):
        """U layout: lane A on axis ax goes down, lane B on axis bx comes up.
        Returns (left extent from ax, right extent from bx, height)."""
        its = u_items(stg)
        ser_idx = [i for i, it in enumerate(its) if it[0] == 'series']
        total = sum(it[2] + GAP for it in its)
        # bridge = the series stage nearest the middle of the path
        acc, best = 0.0, None
        for i, it in enumerate(its):
            mid = acc + it[2] / 2
            if it[0] == 'series' and (best is None or abs(mid - total / 2) < best[0]):
                best = (abs(mid - total / 2), i)
            acc += it[2] + GAP
        bi = best[1] if best else len(its) // 2
        lane_a, bridge, lane_b = its[:bi], its[bi], its[bi + 1:]
        ser_half = max([it[3] / 2 for it in its if it[0] == 'series'] + [0.6])
        left = ser_half
        right = ser_half

        def lane(items, axis, sgn, y):
            nonlocal left, right
            for kind, parts, along, other in items:
                if kind == 'series':
                    if commit:
                        xx = axis - other / 2
                        for p in parts:
                            moves[p] = (xx + info[p]['h'] / 2, y + along / 2)
                            rots[p] = 90
                            xx += info[p]['h'] + GAP
                else:
                    ext = ser_half + GAP + other
                    if sgn < 0:
                        left = max(left, ext)
                    else:
                        right = max(right, ext)
                    if commit:
                        gx = axis + sgn * (ser_half + GAP)
                        for e in parts:
                            grp = e if isinstance(e, tuple) else (e,)
                            L = max(info[q]['w'] for q in grp)
                            gy = y
                            for q in grp:
                                moves[q] = (gx + sgn * L / 2, gy + info[q]['h'] / 2)
                                rots[q] = 0
                                gy += info[q]['h'] + GAP
                            gx += sgn * (L + GAP)
                y += along + GAP
            return y

        ya = lane(lane_a, ax, -1, ytop)
        yb = lane(list(reversed(lane_b)), bx, +1, ytop)
        yb_ = max(ya, yb)
        kind, parts, along, across = bridge
        if commit:                                   # bridge lies across, between the lanes
            yy = yb_
            for p in parts:
                moves[p] = ((ax + bx) / 2, yy + info[p]['h'] / 2)
                rots[p] = 0
                yy += info[p]['h'] + GAP
        h = yb_ + across + GAP - ytop
        return left, right, h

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
    CS = 2.4                                       # coil resistor strip above the relays
    ytop_f = top + CS + rel_h + 0.8
    fh = ybot - ytop_f                             # filter height
    mods = [(['K309', 'K310'], 'HFRX_B5_I', 'HFRX_B5_O', r'^HFRX_B5_'),
            (['K311'], 'HFRX_BL_I', 'HFRX_BL_O', r'^HFRX_BL_'),
            (['K301'], 'HFRX_B1_I', 'HFRX_B1_O', r'^HFRX_B1_'),
            (['K302'], 'HFRX_B2_I', 'HFRX_B2_O', r'^HFRX_B2_'),
            (['K303'], 'HFRX_B3_I', 'HFRX_B3_O', r'^HFRX_B3_'),
            (['K304'], 'HFRX_B4_I', 'HFRX_B4_O', r'^HFRX_B4_'),
            (['K306'], 'HFRX_B6_I', 'HFRX_B6_O', r'^HFRX_B6_')]
    ROWS_ONLY = True                               # U layout needs ~154 mm: no room

    def pbox(q):
        cx, cy = moves[q]
        w_, h_ = sz(q, rots.get(q, 0))
        return (cx - w_ / 2, cy - h_ / 2, cx + w_ / 2, cy + h_ / 2)

    def pgap(q1, q2):
        A, C = pbox(q1), pbox(q2)
        return max(max(A[0], C[0]) - min(A[2], C[2]), max(A[1], C[1]) - min(A[3], C[3]), 0)

    used = set()
    relays = [k for rel, *_ in mods for k in rel]
    rw = max(info[k]['w'] for k in relays)
    pin = {k: padpos[k] for k in relays}
    plan = []
    for rel, a_in, a_out, rx in mods:
        pool = {r for r in passives if any(re.match(rx, x) for x in netset(r))
                and not r.startswith('D')}
        stg, u = stages(a_in, a_out, pool)
        used |= u
        if ROWS_ONLY or rel == ['K311']:
            wmin = (rw + 1.0) * (len(rel) - 1) + rw
            w = wmin
            pre = rx.strip('^')
            pm = {q for _, ps in stg for e in ps for q in (e if isinstance(e, tuple) else (e,))}
            nodes = sorted({n for q in pm for n in netset(q) if re.match(pre + r'N\d+$', n)})
            n_in = {a_in}                          # input port net only
            n_out = {a_out}                        # output port net only
            a_side = {q for q in pm if netset(q) & n_in}
            z_side = {q for q in pm if netset(q) & n_out}
            while w < 40:
                h = layout(stg, 0.0, 0.0, w, commit=True)
                sep = min((pgap(q1, q2) for q1 in a_side for q2 in z_side if q1 != q2), default=99)
                if h <= fh and sep >= SEP:
                    break
                w += 0.5
            plan.append((rel, stg, 'rows', w, 0.0, 0.0))
            continue
        p_in = pin[rel[0]]['14'][0]
        p_out = pin[rel[-1]]['14' if len(rel) > 1 else '24'][0]
        dist = (rw + 1.0 if len(rel) > 1 else 0.0) + p_out - p_in   # axis distance
        left, right, h = layout_u(stg, 0.0, dist, 0.0)
        lead = max(left - p_in, rw / 2)                 # module edge to first relay centre
        c_last = (rw + 1.0) * (len(rel) - 1)
        tail = max(c_last + p_out + right, c_last + rw / 2)
        plan.append((rel, stg, 'u', lead + tail, lead, h))
    right_end = 25.6                               # K307/K308, PE4312, preamp, AAF
    avail = (X1 - m - right_end) - xr
    MG = 1.0
    need = sum(w for *_, w, _, _ in plan) + MG * (len(plan) - 1)
    extra = 0.0                                    # no stretching: compact bank
    x = xr
    col, col_bottom = {}, {}
    u = 'U303'
    ru = 0 if info[u]['w0'] <= info[u]['h0'] else 90      # narrow side along x
    wu, hu = sz(u, ru)
    wc369 = sz('C369', 90)[0] if 'C369' in info else 0.0
    slot_w = wu + 0.3 + wc369 + 0.6
    half, acc, slot_after = need / 2, 0.0, None
    for i, pl in enumerate(plan):
        acc += pl[3] + MG
        if slot_after is None and acc >= half:
            slot_after = i
    slot_x = None
    for idx, (rel, stg, mode, w, lead, h) in enumerate(plan):
        w2 = w + extra
        if mode == 'rows':
            wrel = (rw + 1.0) * (len(rel) - 1) + rw
            c0 = x + (w2 - wrel) / 2 + rw / 2
            for i, k in enumerate(rel):
                put(k, 0, top + CS)
                moves[k] = (c0 + i * (rw + 1.0), moves[k][1])
            kout, pout = (rel[-1], '14') if len(rel) > 1 else \
                (('K312', '14') if rel[0] == 'K311' else (rel[0], '24'))
            ex = (c0 + (rw + 1.0) * (len(rel) - 1) + pin[rel[-1]][pout][0] + 1.0) \
                if kout in rel else None
            hmod = layout(stg, x, ytop_f, w2, commit=True, end_x=ex)
        else:
            c0 = x + extra / 2 + lead                   # first relay centre
            for i, k in enumerate(rel):
                ck = c0 + i * (rw + 1.0)
                put(k, ck - info[k]['offx'] + (info[k]['offx'] - info[k]['w'] / 2) * 0
                    - info[k]['w'] / 2 + info[k]['offx'] - info[k]['offx'], top)
                moves[k] = (ck, moves[k][1])          # footprint origin = relay centre
            ax = c0 + pin[rel[0]]['14'][0]
            bx = c0 + (rw + 1.0) * (len(rel) - 1) + pin[rel[-1]]['14' if len(rel) > 1 else '24'][0]
            _, _, hmod = layout_u(stg, ax, bx, ytop_f, commit=True)
        if ytop_f + hmod > ybot:
            print(json.dumps({"warning": "module taller than the region", "relay": rel[0],
                              "height": round(hmod, 1), "room": round(ybot - ytop_f, 1)}))
        for k in rel:
            col[k] = (x, x + w2)
            col_bottom[k] = ytop_f + hmod
        x += w2 + MG
    print(json.dumps({"bank_need_mm": round(need, 1), "bank_avail_mm": round(avail, 1),
                      "fh": round(fh, 1),
                      "widths": {"+".join(r): round(w, 1) for r, _, _, w, _, _ in plan}}))
    # ---- input protection between J301 and K309
    prot_parts = [r for r in ('E301', 'D301', 'R301', 'C374') if r in info]
    used |= set(prot_parts)
    # kept as arranged by hand (2026-12-11): not moved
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
    # driver top-left (right of the mounting hole, above the protection parts):
    # coil lines run along the coil strip above the relays
    # driver at the right end of the band relays (between K306 and the preamp
    # relays): its inputs come from the FPGA side, the coil lines go left
    dx0, dy0 = col['K306'][1] + 1.0, top
    moves[u] = (dx0 + wu / 2, dy0 + hu / 2)
    rots[u] = ru
    if 'C369' in info:                              # 100 nF upright right of the driver
        wc, hc = sz('C369', 90)
        moves['C369'] = (dx0 + wu + 0.3 + wc / 2, dy0 + hu / 2)
        rots['C369'] = 90
    if 'C370' in info:                              # 10 uF bulk under the driver
        wc, hc = sz('C370', 90)
        moves['C370'] = (dx0 + wc / 2, dy0 + hu + 0.5 + hc / 2)
        rots['C370'] = 90
    # ---- right end: post-bank chain
    xs = col['K306'][1] + 1.0 + slot_w + 1.0          # after the driver slot
    X1 = xs + right_end + m                          # the right end follows the bank
    rest = [r for r in hf if r not in used and r not in relays and r != 'J301']
    post_rel = [k for k in ('K307', 'K308', 'K312') if k in info]
    y = top + CS
    x = xs
    for k in post_rel[:2]:
        x, _ = put(k, x, y)
        x += 0.8
    y = top + CS + max(info[k]['h'] for k in post_rel[:2]) + 0.8
    kx0 = xs                                          # K312 at the left, under row1
    ax0 = xs + info['K312']['w'] + 0.6                # AAF/preamp column right of K312
    row1 = [r for r in ('D302', 'D303', 'U301', 'R308', 'R309', 'R310', 'R311', 'R312',
                        'C355', 'C356') if r in rest]
    y2 = snake(row1, xs, y, X1 - m, y + 6.0, gap=0.3)
    row2 = [r for r in ('D304', 'R317', 'U302', 'C357', 'C358', 'C360') if r in rest]
    y3 = snake(row2, ax0, y2, X1 - m, y2 + 5.0, gap=0.3)
    sup = [r for r in ('C359', 'C361', 'L320') if r in rest]   # preamp supply; small caps over the A1 pin
    snake(sup, kx0, y2, ax0 - 0.6, ybot - info['K312']['h'] - 1.6, gap=0.3)   # room for R321
    put('K312', kx0, ybot - info['K312']['h'])
    rots['K312'] = 180                 # pole 1 (pin 11, AAF input) at the right side, towards the AAF
    aafpool = {r for r in rest if any(n in ('RF_HF_AAF_IN', 'RF_HF_AAF_OUT') or
                                      n.startswith('HFRX_AAF_') for n in netset(r))
               and re.match(r'^[CL]', r)}
    stg_aaf, _ = stages('RF_HF_AAF_IN', 'RF_HF_AAF_OUT', aafpool)
    aaf_w = X1 - m - ax0 - 1.6                       # room for R420 + the ADC fence wall
    # left to right from K312 pin 11; the output ends at the right, above the
    # ADC input transformer T403 and the ADC channel A pins
    layout(stg_aaf, ax0, y3, aaf_w, commit=True)      # may use the extension to YEXT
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
        rtop = ky - info[k]['offy']
        if dy < 0:                                   # upper pin: coil strip above
            put(r, px - info[r]['w'] / 2, rtop - info[r]['h'] - 0.3)
        elif bottom + 0.3 + info[r]['h'] > ybot:        # relay at the bottom edge:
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
    if os.environ.get('PLAN_OUT'):
        json.dump(out, open(os.environ['PLAN_OUT'], 'w'))
    if not dry:
        print(kl.place(out, "HF RX structured placement"))


if __name__ == '__main__':
    main('--dry-run' in sys.argv)
