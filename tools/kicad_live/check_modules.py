#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the HF RX band modules on the live board.

Per module: distance from the relay input pin to the nearest part on the
input net, from the last part on the output net to the relay output pin,
the smallest distance between a part on the input port net and a part
on the output port net,
and the inductor pairs closer than 3 mm with the same orientation.
"""
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kicad_live as kl  # noqa: E402

NM = 1e6
MODS = [('K309', 'K310', '14', '14', 'HFRX_B5_'), ('K311', 'K312', '14', '14', 'HFRX_BL_'),
        ('K301', 'K301', '14', '24', 'HFRX_B1_'), ('K302', 'K302', '14', '24', 'HFRX_B2_'),
        ('K303', 'K303', '14', '24', 'HFRX_B3_'), ('K304', 'K304', '14', '24', 'HFRX_B4_'),
        ('K306', 'K306', '14', '24', 'HFRX_B6_')]


def main():
    b = kl._board()
    fps = b.get_footprints()
    byid = {f.id.value: f for f in fps}
    boxes = dict(zip([kl._ref(f) for f in fps], b.get_item_bounding_box(fps)))
    rot = {kl._ref(f): round(f.orientation.degrees) % 180 for f in fps}
    pads, net_refs = {}, {}
    for p in b.get_pads():
        f = byid.get(p.parent.value) if p.parent is not None else None
        if f is None:
            continue
        r = kl._ref(f)
        n = p.net.name if p.net else ''
        pads.setdefault(r, {})[p.number] = (n, p.position.x / NM, p.position.y / NM)
        net_refs.setdefault(n, set()).add(r)

    def box(r):
        bx = boxes[r]
        return (bx.pos.x / NM, bx.pos.y / NM, (bx.pos.x + bx.size.x) / NM,
                (bx.pos.y + bx.size.y) / NM)

    def bdist(a, c):
        A, C = box(a), box(c)
        dx = max(0, max(A[0], C[0]) - min(A[2], C[2]))
        dy = max(0, max(A[1], C[1]) - min(A[3], C[3]))
        return math.hypot(dx, dy)

    ok = True
    for kin, kout, pin_i, pin_o, pre in MODS:
        ni, xi, yi = pads[kin][pin_i]
        no, xo, yo = pads[kout][pin_o]
        mods = {r for n, rs in net_refs.items() if n.startswith(pre) for r in rs} - {kin, kout}
        ins = {r for r in net_refs.get(ni, ()) if r in mods}
        outs = {r for r in net_refs.get(no, ()) if r in mods}
        di = min(math.dist((xi, yi), (pads[r][q][1], pads[r][q][2]))
                 for r in ins for q in pads[r] if pads[r][q][0] == ni)
        do = min(math.dist((xo, yo), (pads[r][q][1], pads[r][q][2]))
                 for r in outs for q in pads[r] if pads[r][q][0] == no)
        # input side = input net + first node; output side = output net + last node
        nodes = sorted({n for r in mods for n, _, _ in pads[r].values() if re.match(pre + r'N\d+$', n)})
        first = nodes[0] if nodes else ni
        last = nodes[-1] if nodes else no
        a_side = {r for r in mods if ni in {n for n, _, _ in pads[r].values()}}
        z_side = {r for r in mods if no in {n for n, _, _ in pads[r].values()}}
        sep = min((bdist(a, z) for a in a_side for z in z_side if a != z), default=99)
        ls = sorted(r for r in mods if r.startswith('L'))
        par = [(a, c, round(bdist(a, c), 1)) for i, a in enumerate(ls) for c in ls[i + 1:]
               if bdist(a, c) < 3.0 and rot[a] == rot[c]]
        flag = '' if sep >= 3.0 else '  <-- input/output parts closer than 3 mm'
        ok &= sep >= 3.0
        print(f"{kin}: in->first {di:4.1f} mm  last->out {do:4.1f} mm  "
              f"in/out side gap {sep:4.1f} mm  parallel L pairs <3 mm: {par}{flag}")
    ov = [p for p in kl.overlaps(None)['overlaps'] if any(re.match(r'^[A-Z]+3\d\d$', x) for x in p)]
    print("HF RX overlaps:", ov)
    sys.exit(0 if ok and not ov else 1)


if __name__ == '__main__':
    main()
