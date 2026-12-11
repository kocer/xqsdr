#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ladder-filter layout kit (extracted from place_hfrx.py, 2026-12-11).

kit(info, nets, moves, rots) returns the functions stages(start, end, pool)
and layout(stg, x0, y0, width, commit=False, end_x=None) that place a
ladder in rows: series parts on the line, shunt stacks below the line
(GND end down, room for a via), long stacks lying along the row,
inductors crossed 0/90 deg. info[ref] needs w0/h0 (size at 0 deg); nets
is {ref: {pad: net}}; moves/rots are filled with centre positions and
rotations.
"""
import os
import re
from types import SimpleNamespace

GND = re.compile(r'^(GND|AGND|DGND)$')


def kit(info, nets, moves, rots, gap=0.4, one_side=True, via=0.6, vmax=4.2, rowgap=0.4):
    def netset(ref):
        return set(nets.get(ref, {}).values()) - {''}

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
                ns = {n for n in netset(r) if not GND.match(n)}    # SAW/multi-pad: signal nets
                if node in ns and len(ns) == 2:
                    other = (ns - {node}).pop()
                    if not re.search(r'_M\d+$', other) or other.endswith('_M') or \
                            len(netset(r)) > 2:
                        nxt = (r, other); break
            if not nxt:
                break
            par = [nxt[0]]; used_l.add(nxt[0])
            for r in sorted(pool - used_l):
                if {n for n in netset(r) if not GND.match(n)} == {node, nxt[1]}:
                    par.append(r); used_l.add(r)
            out.append(('series', par))
            node = nxt[1]
        return out, used_l

    GAP = gap
    ONE_SIDE = one_side
    VIA = via
    VMAX = vmax
    ROWGAP = rowgap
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

    last = {}

    def layout(stg, x0, y0, width, commit=False, end_x=None, rowgap=ROWGAP, snake=False):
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
        last['rows'] = len(rows)
        last['len'] = sum(ln + GAP for _, _, ln in items) - GAP
        for i, row in enumerate(rows):
            before = set(moves) if commit else set()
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
            if commit and snake and i % 2 == 1:
                # odd rows run right to left: the module turns at the right edge
                for p in set(moves) - before:
                    px, py = moves[p]
                    moves[p] = (2 * x0 + width - px, py)
                    if rots.get(p, 0) % 180 == 0:
                        rots[p] = (rots.get(p, 0) + 180) % 360
            y = yc + below + GAP + (rowgap if i < len(rows) - 1 else 0.0)
        return y - y0


    return SimpleNamespace(stages=stages, layout=layout, sz=sz, ind_rot=ind_rot, netset=netset,
                           last=last)
