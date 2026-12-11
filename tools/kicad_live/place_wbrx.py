#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Structured placement of the wideband receive block (sheet 06), first pass.

Zones (region 06, floorplan.json):
  top row      J6001 -> input protection -> LNA1 -> LNA2 -> loop select
  bank         U6022 (bank / wide select) -> U6010 -> 8 arms -> U6011 ->
               U6023; the wide filter next to the bank
  right column limiter + pad -> balun -> LTC5510 (LO from region 08 below)
               -> TC4 -> IF amplifier -> IF 60 / 140 band-pass -> IF_RX_AMP,
               up into the extension next to the ADC (K401)
ICs go to their zone position; each takes the rotation (0/90/180/270) with
the shortest connections to its neighbours. Ladder filters are laid out as
modules (ladder.py). The other parts go to the nearest free place at their
connected pins. --dry-run prints the plan only.
"""
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kicad_live as kl  # noqa: E402
import ladder  # noqa: E402
import wbctx  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FLOOR = os.path.join(HERE, '..', '..', 'hardware', 'main', 'floorplan.json')
GND = re.compile(r'^(GND|AGND|DGND)$')
STEP = 0.25
CLR = 0.25
M = 1.2                     # margin to the region edge (fence)
BANK_BOX = (64.5, 82.0, 128.8, 125.0)   # filter bank, wide filter, top-row ladders

# IC zone positions (pcbnew mm, centre)
ANCHORS = {
    'U6001': (66.5, 80.5),
    'U6002': (71.5, 74.5), 'U6005': (79.5, 74.5), 'U6003': (87.5, 74.5), 'U6004': (83.5, 80.0),
    'U6006': (95.0, 74.5), 'U6009': (105.0, 74.5), 'U6007': (114.0, 74.5), 'U6008': (110.5, 80.0),
    'U6019': (121.5, 74.5), 'U6020': (126.0, 80.0),
    'U6022': (124.5, 86.5), 'U6024': (119.0, 83.0),
    'U6010': (104.0, 97.5), 'U6011': (104.0, 102.5), 'U6023': (124.5, 109.0),
    'U6012': (109.0, 120.5), 'U6013': (116.5, 120.0), 'U6021': (124.0, 120.5),
    'U6018': (133.0, 120.0), 'U6015': (139.0, 112.0), 'U6017': (146.0, 115.0),
    'U6016': (139.0, 78.0),
}
# ladder modules: name -> (input net, output net, net prefix of the pool, target zone box)
MODULES = {
    'SB1': ('WBRX_SB1_I', 'WBRX_SB1_O', 'WBRX_SB1'), 'SB2': ('WBRX_SB2_I', 'WBRX_SB2_O', 'WBRX_SB2'),
    'SB3': ('WBRX_SB3_I', 'WBRX_SB3_O', 'WBRX_SB3'), 'SB4': ('WBRX_SB4_I', 'WBRX_SB4_O', 'WBRX_SB4'),
    'SB5': ('WBRX_SB5_I', 'WBRX_SB5_O', 'WBRX_SB5'), 'SB6': ('WBRX_SB6_I', 'WBRX_SB6_O', 'WBRX_SB6'),
    'SB7': ('WBRX_SB7_I', 'WBRX_SB7_O', 'WBRX_SB7'), 'SB8': ('WBRX_SB8_I', 'WBRX_SB8_O', 'WBRX_SB8'),
    'WIDE': ('WBRX_WIDE_I', 'WBRX_WIDE_O', 'WBRX_WF'),
    'HPF': ('WBRX_L2_IN', 'WBRX_L2_G', 'WBRX_L2_HP'),
}
# IF arms (<= 155 MHz): signal order, row by row in their own box
ZONES = {
    'IF60': ('WBRX_IF60_I', 'WBRX_IF60_O', 'WBRX_IFB', (129.4, 82.5, 137.8, 107.8)),
    'IF140': ('WBRX_IF140_I', 'WBRX_IF140_O', 'WBRX_IFC', (138.2, 82.5, 148.5, 107.8)),
}
MOD_W = {'SB3': 22, 'SB4': 18, 'SB5': 18, 'SB8': 18, 'SB7': 14, 'WIDE': 7, 'HPF': 9}


def rotp(dx, dy, r_from, r_to):
    t = math.radians(r_to - r_from)
    c, s = round(math.cos(t)), round(math.sin(t))
    return (dx * c + dy * s, -dx * s + dy * c)


def main():
    dry = '--dry-run' in sys.argv
    d = json.load(open(FLOOR))
    ox, oy = d['board']['origin_in_pcbnew']
    W = ox + d['board']['width']
    reg = {r['id']: r for r in d['regions']}
    rects = [(ox + a + M, oy + b + M, ox + c - M, oy + e - M) for a, b, c, e in reg['06']['rects']]
    b, info, nets, padpos = wbctx.load()
    wb = sorted(r for r in info if info[r]['sheet'].startswith('06_') and r != 'J6001')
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
        if ref in pending:
            return pending[ref]
        x, y = info[ref]['pos']
        return x + padpos[ref][num][0], y + padpos[ref][num][1]

    on_net = {}
    for r, ps in nets.items():
        for num, n in ps.items():
            if n and not GND.match(n):
                on_net.setdefault(n, []).append((r, num))
    pending = {}                       # module refs -> module target point

    # ---- anchors at their zone position, rotation by neighbour distance ----
    if os.environ.get('WB_SW'):                      # experiment: switch positions
        v = [float(t) for t in os.environ['WB_SW'].split(',')]
        ANCHORS['U6010'], ANCHORS['U6011'] = (v[0], v[1]), (v[2], v[3])
    for ref, (x, y) in ANCHORS.items():
        put_c(ref, x, y, 0)
    known = set(ANCHORS) | {'J6001'}
    moves['J6001'] = info['J6001']['pos']
    rots['J6001'] = info['J6001']['rot']
    # module targets: midpoint of the anchor pins on the module end nets
    mod_pool = {}
    for name, (a_in, a_out, pre) in MODULES.items():
        pool = {r for r in wb if not r.startswith('U') and
                any(n.startswith(pre) or n in (a_in, a_out) for n in nets[r].values())}
        # only parts whose signal nets are all inside the module
        mod_pool[name] = pool

    def mod_target(name):
        a_in, a_out, _ = MODULES[name]
        pts = [pad_at(r, num) for n in (a_in, a_out) for r, num in on_net.get(n, [])
               if r in known]
        if not pts:
            return None
        return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))

    def cost(ref):
        c = 0.0
        for num, n in nets[ref].items():
            if not n or GND.match(n) or n.startswith('unconnected'):
                continue
            others = [(r, k) for r, k in on_net.get(n, []) if r != ref and r in known]
            if not others or len(on_net.get(n, [])) > 8:
                continue
            px, py = pad_at(ref, num)
            for r, k in others:
                qx, qy = pad_at(r, k)
                c += math.hypot(px - qx, py - qy)
        return c
    for _ in range(3):
        for ref in ANCHORS:
            x, y = ANCHORS[ref]
            best = None
            for rot in (0, 90, 180, 270):
                put_c(ref, x, y, rot)
                c = cost(ref)
                if best is None or c < best[0] - 1e-6:
                    best = (c, rot)
            put_c(ref, x, y, best[1])

    # ---- occupancy ----------------------------------------------------------
    occ = []
    park = []
    for r, v in info.items():
        if r in wb or r in moves:
            continue
        bx = v['box']
        if bx[0] > W + 5:
            continue
        inside = any(bx[0] < q[2] + M and q[0] - M < bx[2] and bx[1] < q[3] + M and q[1] - M < bx[3]
                     for q in rects)
        if inside and not v['locked']:
            park.append(r)
            continue
        occ.append(bx)
    occ += list(boxes.values())
    occ.append(info['J6001']['box'])          # the edge connector is an obstacle too

    def free(rr):
        return all(not (rr[0] < o[2] + CLR and o[0] - CLR < rr[2] and rr[1] < o[3] + CLR and
                        o[1] - CLR < rr[3]) for o in occ)

    def inside(rr):
        return any(rr[0] >= q[0] and rr[1] >= q[1] and rr[2] <= q[2] and rr[3] <= q[3] for q in rects)

    def nearest(w, h, tx, ty, maxring=240, box=None):
        for ring in range(maxring):
            found = None
            for i in range(-ring, ring + 1):
                for j in ((-ring, ring) if abs(i) != ring else range(-ring, ring + 1)):
                    cx, cy = tx + i * STEP, ty + j * STEP
                    rr = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                    if inside(rr) and free(rr) and (box is None or (
                            rr[0] >= box[0] and rr[1] >= box[1] and rr[2] <= box[2] and
                            rr[3] <= box[3])):
                        dd = (cx - tx) ** 2 + (cy - ty) ** 2
                        if found is None or dd < found[0]:
                            found = (dd, cx, cy)
            if found:
                return found
        return None

    K = ladder.kit(info, nets, moves, rots)
    mod_info = {}
    unplaced = []
    for _, (_, _, _, zb) in ZONES.items():
        occ.append(zb)
    # ---- ladder modules -------------------------------------------------------
    # ---- filter bank: switch rotations, then each arm at the free place with the
    # shortest in + out connection (4 mirror variants) ------------------------
    BANK = ['SB3', 'SB8', 'SB4', 'SB5', 'SB7', 'WIDE', 'SB2', 'SB1', 'SB6']
    arm_net = {n: (MODULES[n][0], MODULES[n][1]) for n in BANK}

    def pin_of(net, among):
        for r, k in on_net.get(net, []):
            if r in among:
                return pad_at(r, k)
        return None
    best = None
    for r1 in (0, 90, 180, 270):
        for r2 in (0, 90, 180, 270):
            put_c('U6010', *ANCHORS['U6010'], r1)
            put_c('U6011', *ANCHORS['U6011'], r2)
            c = 0.0
            for n in BANK:
                a_in, a_out = arm_net[n]
                pi = pin_of(a_in, ('U6010', 'U6022'))
                po = pin_of(a_out, ('U6011', 'U6023'))
                if pi and po:
                    c += math.hypot(pi[0] - po[0], pi[1] - po[1])
            for na, sw, other in (('WBRX_BANK_I', 'U6010', 'U6022'), ('WBRX_BANK_O', 'U6011', 'U6023')):
                pa, pb = pin_of(na, (sw,)), pin_of(na, (other,))
                c += 3 * math.hypot(pa[0] - pb[0], pa[1] - pb[1])
            if best is None or c < best[0]:
                best = (c, r1, r2)
    put_c('U6010', *ANCHORS['U6010'], best[1])
    put_c('U6011', *ANCHORS['U6011'], best[2])
    for q in ('U6010', 'U6011'):
        occ.append(boxes[q])
    import random
    prep = {}
    for name in BANK:
        a_in, a_out, _ = MODULES[name]
        stg, used = K.stages(a_in, a_out, mod_pool[name])
        tmp_m, tmp_r = {}, {}
        K2 = ladder.kit(info, nets, tmp_m, tmp_r)
        # U-shaped module: two rows, the second runs back, so the input (top
        # left) and the output (bottom left) both face the switches
        K2.layout(stg, 0.0, 0.0, 1000.0)
        wu = K2.last['len'] / 2
        while True:
            K2.layout(stg, 0.0, 0.0, wu)
            if K2.last['rows'] <= 2:
                break
            wu += 0.5
        K2.layout(stg, 0.0, 0.0, wu, commit=True, snake=True)
        bx = {}
        for q in tmp_m:
            pw, ph = size(q, tmp_r.get(q, 0))
            bx[q] = (tmp_m[q][0] - pw / 2, tmp_m[q][1] - ph / 2, tmp_m[q][0] + pw / 2, tmp_m[q][1] + ph / 2)
        X0 = min(v[0] for v in bx.values()); X1 = max(v[2] for v in bx.values())
        Y0 = min(v[1] for v in bx.values()); Y1 = max(v[3] for v in bx.values())
        mcx, mcy = (X0 + X1) / 2, (Y0 + Y1) / 2

        def end_rel(net):
            for q in tmp_m:
                for k, n in nets[q].items():
                    if n == net:
                        dx, dy = rotp(*padpos[q][k], info[q]['rot'], tmp_r.get(q, 0))
                        return tmp_m[q][0] + dx - mcx, tmp_m[q][1] + dy - mcy
            return 0.0, 0.0
        pi = pin_of(a_in, ('U6010', 'U6022'))
        po = pin_of(a_out, ('U6011', 'U6023'))
        cands = []
        mw, mh = X1 - X0, Y1 - Y0
        ei, eo = end_rel(a_in), end_rel(a_out)
        bxx = BANK_BOX
        for sx in (1, -1):
            for sy in (1, -1):
                x = bxx[0] + mw / 2 + 0.3
                while x <= bxx[2] - mw / 2 - 0.3:
                    y = bxx[1] + mh / 2 + 0.3
                    while y <= bxx[3] - mh / 2 - 0.3:
                        c = (math.hypot(pi[0] - (x + sx * ei[0]), pi[1] - (y + sy * ei[1])) +
                             math.hypot(po[0] - (x + sx * eo[0]), po[1] - (y + sy * eo[1])))
                        cands.append((c, x, y, sx, sy))
                        y += 0.5
                    x += 0.5
        cands.sort()
        prep[name] = dict(m=tmp_m, r=tmp_r, c=(mcx, mcy), wh=(mw, mh), cands=cands[:6000],
                          cost=lambda x, y, sx, sy, pi=pi, po=po, ei=ei, eo=eo: (
                              math.hypot(pi[0] - (x + sx * ei[0]), pi[1] - (y + sy * ei[1])) +
                              math.hypot(po[0] - (x + sx * eo[0]), po[1] - (y + sy * eo[1]))))

    def try_order(order):
        extra, res, tot = [], {}, 0.0

        def ok(rr):
            if not (inside(rr) and free(rr)):
                return False
            return all(not (rr[0] < o[2] + CLR and o[0] - CLR < rr[2] and rr[1] < o[3] + CLR and
                            o[1] - CLR < rr[3]) for o in extra)
        for name in order:
            P = prep[name]
            mw, mh = P['wh']
            for c, x, y, sx, sy in P['cands']:
                rr = (x - mw / 2, y - mh / 2, x + mw / 2, y + mh / 2)
                if ok(rr):
                    extra.append(rr); res[name] = (c, x, y, sx, sy); tot += c
                    break
            else:
                # fallback: full scan on a 1 mm grid
                found = None
                for sx in (1, -1):
                    for sy in (1, -1):
                        x = BANK_BOX[0] + mw / 2 + 0.3
                        while x <= BANK_BOX[2] - mw / 2 - 0.3:
                            y = BANK_BOX[1] + mh / 2 + 0.3
                            while y <= BANK_BOX[3] - mh / 2 - 0.3:
                                rr = (x - mw / 2, y - mh / 2, x + mw / 2, y + mh / 2)
                                if ok(rr):
                                    c = P['cost'](x, y, sx, sy)
                                    if found is None or c < found[0]:
                                        found = (c, x, y, sx, sy, rr)
                                y += 1.0
                            x += 1.0
                if found:
                    extra.append(found[5]); res[name] = found[:5]; tot += found[0]
                else:
                    tot += 500.0
        return tot, res
    rnd = random.Random(1)
    rest_b = [n for n in BANK if n != 'WIDE']
    orders = [['WIDE'] + rest_b, ['WIDE'] + rest_b[::-1]]
    for _ in range(int(os.environ.get('WB_ORDERS', '80'))):
        o = rest_b[:]
        rnd.shuffle(o)
        orders.append(['WIDE'] + o)
    def score(t):                     # total plus the worst arm (no single long arm)
        tot, res = t[0], t[1]
        worst = max((v[0] for v in res.values()), default=0.0)
        return tot + 2.0 * worst
    best_o = min((try_order(o) + (o,) for o in orders), key=score)
    tot, res, order = best_o
    bank_cost = {}
    for name in order:
        if name not in res:
            unplaced.append(name)
            continue
        c, x, y, sx, sy = res[name]
        P = prep[name]
        mcx, mcy = P['c']
        for q in P['m']:
            rq = P['r'].get(q, 0)
            if sx < 0 and rq % 180 == 0:
                rq += 180
            if sy < 0 and rq % 180 == 90:
                rq += 180
            put_c(q, x + sx * (P['m'][q][0] - mcx), y + sy * (P['m'][q][1] - mcy), rq % 360)
            occ.append(boxes[q])
        known |= set(P['m'])
        bank_cost[name] = round(c, 1)
        mod_info[name] = dict(size=[round(v, 1) for v in P['wh']], at=[round(x, 1), round(y, 1)],
                              io_mm=round(c, 1))
    mod_info['_bank_total_io_mm'] = round(tot, 1)
    mod_info['_switch_rot'] = [best[1], best[2]]

    for name in sorted(MODULES, key=lambda n: (n not in ('WIDE', 'HPF'), -len(mod_pool[n]))):
        if name in BANK:
            continue
        a_in, a_out, _ = MODULES[name]
        stg, used = K.stages(a_in, a_out, mod_pool[name])
        if not stg:
            continue
        w = MOD_W.get(name, 10)
        tmp_m, tmp_r = {}, {}
        K2 = ladder.kit(info, nets, tmp_m, tmp_r)
        h = K2.layout(stg, 0.0, 0.0, w, commit=True)
        xs = [tmp_m[p][0] for p in tmp_m]
        bx = []
        for p in tmp_m:
            pw, ph = size(p, tmp_r.get(p, 0))
            bx.append((tmp_m[p][0] - pw / 2, tmp_m[p][1] - ph / 2, tmp_m[p][0] + pw / 2,
                       tmp_m[p][1] + ph / 2))
        x0 = min(q[0] for q in bx); y0 = min(q[1] for q in bx)
        mw = max(q[2] for q in bx) - x0; mh = max(q[3] for q in bx) - y0
        t = mod_target(name) or (ANCHORS['U6010'][0] - 20, ANCHORS['U6010'][1] + 10)
        f = nearest(mw + 0.6, mh + 0.6, t[0], t[1],
                    box=None if name == 'HPF' else BANK_BOX)
        if not f:
            unplaced.append(name)
            continue
        _, cx, cy = f
        # orientation: input end towards the in-pin side
        pin_in = [pad_at(r, k) for r, k in on_net.get(a_in, []) if r in known]
        mir_x = bool(pin_in) and pin_in[0][0] > cx
        for p in tmp_m:
            px, py = tmp_m[p][0] - x0 - mw / 2, tmp_m[p][1] - y0 - mh / 2
            if mir_x:
                px = -px
            put_c(p, cx + px, cy + py, tmp_r.get(p, 0))
            occ.append(boxes[p])
        known |= set(tmp_m)
        mod_info[name] = dict(size=[round(mw, 1), round(mh, 1)], at=[round(cx, 1), round(cy, 1)],
                              parts=len(tmp_m), missing=sorted(mod_pool[name] - set(tmp_m))[:8])

    # ---- IF arms: signal order, rows alternating direction, inside their box --
    for name, (a_in, a_out, pre, zb) in ZONES.items():
        occ.remove(zb)
        pool = {r for r in wb if not r.startswith('U') and r not in moves and
                any(n.startswith(pre) or n in (a_in, a_out) for n in nets[r].values())}
        stg, used = K.stages(a_in, a_out, pool)
        seq = [p for _, ps in stg for e in ps for p in (e if isinstance(e, tuple) else (e,))]
        seq += sorted(pool - set(seq))
        x, y, row_h, ltr = zb[0], zb[1], 0.0, True
        rowparts = []

        def flush(rowparts, y, ltr):
            h = max(size(p, 0)[1] for p in rowparts)
            tot = sum(size(p, 0)[0] for p in rowparts) + 0.4 * (len(rowparts) - 1)
            xx = zb[0] if ltr else zb[2] - tot
            for p in (rowparts if ltr else list(reversed(rowparts))):
                pw, ph = size(p, 0)
                put_c(p, xx + pw / 2, y + h / 2, 0)
                occ.append(boxes[p])
                xx += pw + 0.4
            return y + h + 0.5
        cur = 0.0
        for p in seq:
            pw, _ = size(p, 0)
            if rowparts and cur + pw > zb[2] - zb[0]:
                y = flush(rowparts, y, ltr); ltr = not ltr; rowparts, cur = [], 0.0
            rowparts.append(p); cur += pw + 0.4
        if rowparts:
            y = flush(rowparts, y, ltr)
        known |= set(seq)
        mod_info[name] = dict(box=list(zb), bottom=round(y, 1), parts=len(seq),
                              over=round(y - zb[3], 1))

    # ---- the other parts: nearest free place at their connected pins --------
    rest = [r for r in wb if r not in moves]

    def targets(ref):
        pts = []
        for num, n in nets[ref].items():
            if not n or GND.match(n) or n.startswith('unconnected'):
                continue
            ons = on_net.get(n, [])
            if len(ons) > 14:
                continue
            for r, k in ons:
                if r != ref and r in moves:
                    pts.append(pad_at(r, k))
        return pts
    rails = re.compile(r'^(\dV\d(_\w+)?|V\dP\d\w*)$')
    for _ in range(2):
        rest.sort(key=lambda r: -len(targets(r)))
        left = []
        for ref in rest:
            pts = targets(ref)
            ns = {n for n in nets[ref].values() if n and not GND.match(n)}
            if ns and all(rails.match(n) for n in ns):
                # decoupling: nearest IC supply pin of this block
                cand = [pad_at(r, k) for n in ns for r, k in on_net.get(n, [])
                        if r in moves and r.startswith('U') and r in wb]
                if not cand:      # rail entry: the block IC nearest to the rail's other parts
                    cand = [pad_at(r, k) for n in ns for r, k in on_net.get(n, []) if r in moves and r in wb]
                if cand:
                    pts = [min(cand, key=lambda p: (p[0] - (pts[0][0] if pts else p[0])) ** 2)]
            if not pts:
                left.append(ref)
                continue
            tx = sum(p[0] for p in pts) / len(pts)
            ty = sum(p[1] for p in pts) / len(pts)
            best = None
            for rot in (0, 90):
                w, h = size(ref, rot)
                f = nearest(w, h, tx, ty)
                if f and (best is None or f[0] < best[0] - 0.01):
                    best = (f[0], f[1], f[2], rot)
            if not best:
                unplaced.append(ref)
                continue
            occ.append(put_c(ref, best[1], best[2], best[3]))
        rest = left
    unplaced += rest

    out = [{"ref": r, "x": round(x, 3), "y": round(y, 3), "rot": rots[r]}
           for r, (x, y) in moves.items() if r != 'J6001']
    out += [{"ref": r, "x": W + 15 + (i % 10) * 4, "y": oy + 150 + (i // 10) * 4}
            for i, r in enumerate(park)]
    print(json.dumps({"placed": len(out) - len(park), "parked": park, "unplaced": unplaced,
                      "rot": {r: rots[r] for r in ANCHORS}, "modules": mod_info}, indent=None))
    if not dry:
        print(kl.place(out, "WB RX structured placement (first pass)"))


if __name__ == '__main__':
    main()
