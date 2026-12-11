#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Structured placement of the ADC block (sheet /ADC/) on the live board.

Flow (left to right, top to bottom):
  - channel A: the HF anti-alias filter ends at the right end of the HF RX
    region; T403 sits right of it (primary at the left), U401 below with
    the VINA pins under the T403 secondary.
  - channel B: K401 (source select) -> T402 -> VINB pins, left of U401.
  - data: the bottom and right sides of U401, down to the FPGA.
  - the remaining parts go to the nearest free spot at their connected
    pads (decoupling: at the supply pins of U401, spread over the pins).

Parts of other blocks in the way are parked off the board (they are placed
with their own block). Run with --dry-run to print the plan only.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kicad_live as kl  # noqa: E402

NM = 1e6
HERE = os.path.dirname(os.path.abspath(__file__))
FLOOR = os.path.join(HERE, '..', '..', 'hardware', 'main', 'floorplan.json')
GND = re.compile(r'^(GND|AGND|DGND)$')
STEP = 0.25
WALL_DY = 1.0
CLR = 0.2


def main():
    dry = '--dry-run' in sys.argv
    d = json.load(open(FLOOR))
    ox, oy = d['board']['origin_in_pcbnew']
    reg = {r['id']: r for r in d['regions']}
    rects = [(ox + a, oy + b, ox + c, oy + e) for a, b, c, e in reg['04']['rects']]
    hf_x1 = ox + reg['03']['rects'][0][2]

    b = kl._board()
    fps = b.get_footprints()
    boxes = b.get_item_bounding_box(fps)
    by_id = {f.id.value: f for f in fps}
    info = {}
    for f, bx in zip(fps, boxes):
        r = (bx.pos.x / NM, bx.pos.y / NM, (bx.pos.x + bx.size.x) / NM,
             (bx.pos.y + bx.size.y) / NM)
        q90 = round(f.orientation.degrees) % 180 == 90
        w_, h_ = r[2] - r[0], r[3] - r[1]
        info[kl._ref(f)] = dict(box=r, w0=h_ if q90 else w_, h0=w_ if q90 else h_,
                                pos=(f.position.x / NM, f.position.y / NM),
                                rot=round(f.orientation.degrees),
                                sheet=f.symbol_sheet_filename or '',
                                path=str(f.symbol_sheet_name or ''),
                                locked=bool(getattr(f, 'locked', False)))
    pads = {}          # ref -> [(pad, net, dx, dy)] relative to the origin, at rot 0 of now
    for p in b.get_pads():
        f = by_id.get(p.parent.value) if p.parent is not None else None
        if f is None:
            continue
        ref = kl._ref(f)
        px, py = info[ref]['pos']
        pads.setdefault(ref, []).append((p.number, p.net.name if p.net else '',
                                         p.position.x / NM - px, p.position.y / NM - py))
    adc_refs = sorted(r for r in info if re.match(r'^[A-Z]+4\d\d$', r))

    def size(ref, rot):
        w, h = info[ref]['w0'], info[ref]['h0']
        return (w, h) if rot % 180 == 0 else (h, w)

    def rotp(dx, dy, rot_from, rot_to):
        """Pad offset at rot_to from the offset at rot_from (KiCad: +deg = CCW)."""
        import math
        t = math.radians(rot_to - rot_from)
        c, s = round(math.cos(t)), round(math.sin(t))
        return (dx * c + dy * s, -dx * s + dy * c)

    def padxy(ref, num, at=None, rot=None):
        x, y = at if at else info[ref]['pos']
        rot = info[ref]['rot'] if rot is None else rot
        for n, _, dx, dy in pads[ref]:
            if n == num:
                ddx, ddy = rotp(dx, dy, info[ref]['rot'], rot)
                return (x + ddx, y + ddy)
        raise KeyError((ref, num))

    moves, rots, boxes_new = {}, {}, {}

    def put_c(ref, cx, cy, rot):
        """Place by the box centre."""
        w, h = size(ref, rot)
        # origin offset from box centre at this rotation
        b0 = info[ref]['box']
        ocx, ocy = (b0[0] + b0[2]) / 2, (b0[1] + b0[3]) / 2
        odx, ody = rotp(info[ref]['pos'][0] - ocx, info[ref]['pos'][1] - ocy,
                        info[ref]['rot'], rot)
        moves[ref] = (cx + odx, cy + ody)
        rots[ref] = rot
        boxes_new[ref] = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
        return boxes_new[ref]

    def ser_rot(ref):
        """90 or 270: the pad on the ADC_VIN* net at the bottom (to the pins)."""
        for rot in (90, 270):
            ys = {net: rotp(dx, dy, info[ref]['rot'], rot)[1]
                  for _, net, dx, dy in pads[ref]}
            vin = [y for n, y in ys.items() if n.startswith('ADC_VIN')]
            oth = [y for n, y in ys.items() if not n.startswith('ADC_VIN')]
            if vin and oth and vin[0] > oth[0]:
                return rot
        return 90

    # ---- anchors -------------------------------------------------------
    aaf_out = [r for r in ('L323', 'C368', 'C367') if r in info]
    ax1 = max(info[r]['box'][2] for r in aaf_out)
    top = rects[0][1]                                   # ADC main rect top
    # T403 right of the AAF output, primary at the left, bottom at the ADC top
    wT, hT = size('T403', 0)
    t403 = put_c('T403', max(ax1, hf_x1) + 0.6 + wT / 2, top - hT / 2, 0)
    # the lower block starts 1.0 mm under the region top: room for the
    # shield wall between the HF anti-alias filter and the ADC
    t2 = top + WALL_DY
    sec_x = max(padxy('T403', n, at=moves['T403'], rot=0)[0] for n in ('4', '6'))
    # U401 rot 0: VINA pins (51/52) under the T403 secondary
    vina_dx = sum(padxy('U401', n, at=(0, 0), rot=0)[0] for n in ('51', '52')) / 2
    wU, hU = size('U401', 0)
    band = 2.4                                           # input band above U401
    ux = sec_x - vina_dx
    uy = t2 + band + hU / 2
    put_c('U401', ux, uy, 0)
    uy = moves['U401'][1]
    ub = boxes_new['U401']
    # series resistors of channel A under the secondary, upright
    for ref, pin in (('R421', '51'), ('R422', '52')):
        px = padxy('U401', pin, at=moves['U401'], rot=0)[0]
        w, h = size(ref, 90)
        put_c(ref, px + (0.55 if pin == '51' else -0.55), t2 + 0.2 + h / 2, ser_rot(ref))
    w, h = size('C420', 90)
    put_c('C420', boxes_new['R421'][2] + 0.25 + w / 2, t2 + 0.2 + h / 2, 90)
    # channel B: T402 left of U401 at the top, secondary at the right
    wB, hB = size('T402', 0)
    put_c('T402', ub[0] - 6.0 - wB / 2, t2 + 0.3 + hB / 2, 0)
    tb = boxes_new['T402']
    for ref, pin in (('R426', '62'), ('R427', '61')):
        px = padxy('U401', pin, at=moves['U401'], rot=0)[0]
        w, h = size(ref, 90)
        put_c(ref, px + (-0.55 if pin == '62' else 0.55), t2 + 0.2 + h / 2, ser_rot(ref))
    # K401 left of T402, rot 180: pole 1 (common ADCB_SRC) faces T402
    wK, hK = size('K401', 180)
    put_c('K401', tb[0] - 0.8 - wK / 2, t2 + 0.3 + hK / 2, 180)
    kb = boxes_new['K401']
    # U402 under K401 (coil pins at the bottom at rot 180)
    wD, hD = size('U402', 0)
    put_c('U402', (kb[0] + kb[2]) / 2, kb[3] + 0.6 + hD / 2, 0)

    # clamps: channel A right of C420 in the input band, channel B under T402
    x = boxes_new['C420'][2] + 0.3
    for ref in ('D401', 'D402'):                    # channel A: right of C420
        w, h = size(ref, 90)
        put_c(ref, x + w / 2, t2 + 0.1 + h / 2, 90)
        x += w + 0.3
    x = ub[0] - 0.3
    for ref in ('D404', 'D403'):                    # channel B: in the channel left of U401
        w, h = size(ref, 90)
        put_c(ref, x - w / 2, t2 + 0.1 + h / 2, 90)
        x -= w + 0.3
    # VREF and VCM decoupling in the free middle of the input band, at their pins
    for ref, pin, row in (('C403', '55', 0), ('C404', '57', 1)):
        px = padxy('U401', pin, at=moves['U401'], rot=0)[0]
        w, h = size(ref, 0)
        put_c(ref, ux, ub[1] - 0.15 - h / 2 - row * (h + 0.2), 0)   # middle of the band
    # data series resistors at their pins: right side (2 staggered columns),
    # bottom side (2 staggered rows); the data lines then run down to the FPGA
    dres = {}
    for r in adc_refs:
        if r.startswith('R'):
            for num, net, _, _ in pads[r]:
                if re.match(r'^ADC_(D\d+|DCO|OR)_S$', net):
                    upin = [n2 for n2, nn, _, _ in pads['U401'] if nn == net]
                    if upin:
                        dres[r] = upin[0]
    upads = {n2: padxy('U401', n2, at=moves['U401'], rot=0) for n2 in dres.values()}
    right = sorted((r for r, n in dres.items() if upads[n][0] > ub[2] - 1.0),
                   key=lambda r: upads[dres[r]][1])
    bottom = sorted((r for r, n in dres.items() if r not in right),
                    key=lambda r: upads[dres[r]][0])
    w, h = size('R403', 0)
    last = [-1e9, -1e9]
    for r in right:
        py = upads[dres[r]][1]
        col = 0 if py - last[0] >= h + 0.1 else 1
        if py - last[col] < h + 0.1:
            py = last[col] + h + 0.1
        put_c(r, ub[2] + 0.3 + w / 2 + col * (w + 0.3), py, 0)
        last[col] = py
    w, h = size('R403', 90)
    last = [-1e9, -1e9]
    for r in bottom:
        px = upads[dres[r]][0]
        row = 0 if px - last[0] >= w + 0.1 else 1
        if px - last[row] < w + 0.1:
            px = last[row] + w + 0.1
        put_c(r, px, ub[3] + 0.3 + h / 2 + row * (h + 0.3), 90)
        last[row] = px

    # K401 coil resistor at the A1 pin (at the bottom for rot 180), upright
    a1 = padxy('K401', 'A1', at=moves['K401'], rot=180)
    w, h = size('R423', 90)
    put_c('R423', kb[2] - w / 2, kb[3] + 0.3 + h / 2, 90)          # under A1 (right)
    ubx = boxes_new['U402']                                        # driver: under A2 (left)
    put_c('U402', kb[0] + (ubx[2] - ubx[0]) / 2, (ubx[1] + ubx[3]) / 2, 0)
    # AAF output termination at the T403 primary (pin 3), left of T403
    p3 = padxy('T403', '3', at=moves['T403'], rot=0)
    w, h = size('R420', 90)
    put_c('R420', t403[0] - 0.3 - w / 2, min(p3[1], top - 0.2 - h / 2), 90)

    # ---- occupancy: everything else on the board -------------------------
    region_union = rects + [t403]
    park = []
    occ = []
    for r, v in info.items():
        if r in moves or r in adc_refs:
            continue
        bx = v['box']
        if bx[0] > ox + d['board']['width'] + 5:        # parked already
            continue
        hit = any(bx[0] < q[2] and q[0] < bx[2] and bx[1] < q[3] and q[1] < bx[3]
                  for q in boxes_new.values())
        in_reg = any(bx[0] < q[2] and q[0] < bx[2] and bx[1] < q[3] and q[1] < bx[3]
                     for q in rects)
        if (hit or in_reg) and not v['locked'] and not re.match(r'^[A-Z]+3\d\d$', r):
            park.append(r)
            continue
        occ.append(bx)
    occ += list(boxes_new.values())

    lower = [(q[0], max(q[1], t2 - 0.2), q[2], q[3]) if q[1] >= top - 0.01 else q for q in rects]

    def free(r):
        return all(not (r[0] < o[2] + CLR and o[0] - CLR < r[2] and
                        r[1] < o[3] + CLR and o[1] - CLR < r[3]) for o in occ)

    def inside(r):
        return any(r[0] >= q[0] + 0.2 and r[1] >= q[1] + 0.2 and r[2] <= q[2] - 0.2
                   and r[3] <= q[3] - 0.2 for q in lower + [(t403[2], t403[1], rects[0][2], top + 0.01)])

    def cur_pad(ref, num):
        if ref in moves:
            return padxy(ref, num, at=moves[ref], rot=rots[ref])
        return padxy(ref, num)

    def targets(ref):
        pts = []
        for num, net, _, _ in pads[ref]:
            if not net or GND.match(net) or net.startswith('unconnected'):
                continue
            for o in info:
                if o == ref or o not in pads:
                    continue
                if o not in moves and (o in adc_refs or info[o]['box'][0] > ox + d['board']['width'] + 5):
                    continue
                for n2, nn, _, _ in pads[o]:
                    if nn == net:
                        pts.append(cur_pad(o, n2))
        return pts

    rails = ('1V8_A', '1V8_D', 'ADC_VREF', 'ADC_VCM', 'V5P6')
    pin_use = {}
    rest = [r for r in adc_refs if r not in moves]
    # data series resistors first (in pin order), then the others by fan-in
    def order(r):
        nets = [n for _, n, _, _ in pads[r]]
        if any(re.match(r'ADC_(D\d+|DCO|OR)$', n) for n in nets):
            return (0, r)
        if any(n in rails for n in nets) and r.startswith('C'):
            return (2, r)
        return (1, r)
    rest.sort(key=order)
    unplaced = []
    for ref in rest:
        nets = [n for _, n, _, _ in pads[ref]]
        rail = [n for n in nets if n in rails]
        if ref.startswith('C') and rail and len(set(nets) - {'GND'}) == 1:
            cand = sorted((pin_use.get((u, n2), 0), u, n2) for u in ('U401', 'U402', 'T402', 'T403')
                          for n2, nn, _, _ in pads[u] if nn == rail[0])
            if cand:
                _, u, n2 = cand[0]
                pin_use[(u, n2)] = cand[0][0] + 1
                pts = [cur_pad(u, n2)]
            else:
                pts = targets(ref)
        else:
            unets = {nn for _, nn, _, _ in pads['U401']} - {'GND', ''}
            mine = [n for n in nets if n in unets]
            if mine:
                pts = [cur_pad('U401', n2) for n2, nn, _, _ in pads['U401'] if nn in mine]
            else:
                pts = targets(ref)
        if pts:
            tx = sum(p[0] for p in pts) / len(pts)
            ty = sum(p[1] for p in pts) / len(pts)
        else:
            tx, ty = ux, uy
        best = None
        for rot in (0, 90):
            w, h = size(ref, rot)
            for ring in range(0, 160):
                found = None
                for i in range(-ring, ring + 1):
                    for j in ((-ring, ring) if abs(i) != ring else range(-ring, ring + 1)):
                        cx, cy = tx + i * STEP, ty + j * STEP
                        r = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                        if inside(r) and free(r):
                            dd = (cx - tx) ** 2 + (cy - ty) ** 2
                            if found is None or dd < found[0]:
                                found = (dd, cx, cy, rot)
                if found:
                    break
            if found and (best is None or found[0] < best[0] - 0.01):
                best = found
        if not best:
            unplaced.append(ref)
            continue
        _, cx, cy, rot = best
        occ.append(put_c(ref, cx, cy, rot))

    out = [{"ref": r, "x": round(x, 3), "y": round(y, 3), "rot": rots[r]}
           for r, (x, y) in moves.items()]
    W = ox + d['board']['width']
    out += [{"ref": r, "x": W + 15 + (i % 10) * 4, "y": oy + 120 + (i // 10) * 4}
            for i, r in enumerate(park)]
    print(json.dumps({"placed": len(moves), "parked": park, "unplaced": unplaced,
                      "U401": [round(ux, 2), round(uy, 2)],
                      "T403": [round(v, 2) for v in t403]}))
    if not dry:
        print(kl.place(out, "ADC structured placement"))


if __name__ == '__main__':
    main()
