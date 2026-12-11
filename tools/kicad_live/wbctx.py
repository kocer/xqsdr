# SPDX-License-Identifier: GPL-3.0-or-later
"""Board context for the block placers: part sizes at 0 deg, pad nets, pad offsets."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kicad_live as kl  # noqa: E402

NM = 1e6


def load():
    b = kl._board()
    fps = b.get_footprints()
    boxes = b.get_item_bounding_box(fps)
    by_id = {f.id.value: f for f in fps}
    info, nets, padpos = {}, {}, {}
    for f, bx in zip(fps, boxes):
        r = (bx.pos.x / NM, bx.pos.y / NM, (bx.pos.x + bx.size.x) / NM, (bx.pos.y + bx.size.y) / NM)
        w_, h_ = r[2] - r[0], r[3] - r[1]
        rot = round(f.orientation.degrees)
        q90 = rot % 180 == 90
        ref = kl._ref(f)
        info[ref] = dict(w=w_, h=h_, w0=h_ if q90 else w_, h0=w_ if q90 else h_, rot=rot,
                         pos=(f.position.x / NM, f.position.y / NM), box=r,
                         ocx=f.position.x / NM - (r[0] + r[2]) / 2,
                         ocy=f.position.y / NM - (r[1] + r[3]) / 2,
                         sheet=f.symbol_sheet_filename or '', locked=bool(f.locked))
    for p in b.get_pads():
        f = by_id.get(p.parent.value) if p.parent is not None else None
        if f is None:
            continue
        ref = kl._ref(f)
        nets.setdefault(ref, {})[p.number] = p.net.name if p.net else ''
        padpos.setdefault(ref, {})[p.number] = (p.position.x / NM - f.position.x / NM,
                                                p.position.y / NM - f.position.y / NM)
    return b, info, nets, padpos
