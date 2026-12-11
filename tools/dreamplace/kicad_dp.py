#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bridge between the live KiCad board and DREAMPlace (LEF/DEF).

  kicad_dp.py export OUTDIR --regions 01,09,10,12 [--fixed-re RE]
  kicad_dp.py import DEF_FILE OUTDIR [--dry-run]

export: writes OUTDIR/xqsdr.lef, xqsdr.def and xqsdr.json (DREAMPlace
configuration) plus OUTDIR/map.json (instance data for the import).
  - Movable: the parts of the blocks that own the given regions
    (floorplan.json region -> sheet), except big parts (connectors, ICs
    matching --fixed-re, relays, transformers, mounting holes) and locked
    parts. Each movable part gets a fence region (DEF REGIONS + GROUPS)
    equal to its block region.
  - Fixed: every other part on the board (obstacles), with their pins.
  - Nets: signal nets only. GND is left out; supply rails get a low
    weight so the decoupling stays at the IC pins without pulling blocks.
  - Rotations stay as they are on the board (DREAMPlace does not rotate):
    one LEF macro per footprint size, pin set and rotation.
import: reads the placed DEF and moves the movable parts on the live board
in one commit (one undo step).
Units: 1 DEF unit = 1 um (LEF DATABASE MICRONS 1000).
"""
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'kicad_live'))
import kicad_live as kl  # noqa: E402
import wbctx  # noqa: E402

FLOOR = os.path.join(HERE, '..', '..', 'hardware', 'main', 'floorplan.json')
GND = re.compile(r'^(GND|AGND|DGND|PAIF_SHIELD)$')
RAIL = re.compile(r'^(\dV\d(_\w+)?|V\dP\d\w*|VSYS\w*|VBUS\w*|1V1\w*|1V2\w*|2V5\w*|\w+_AVDD|\w+_VCC\w*)$')
BIG = re.compile(r'^(J|P|K|T|Y|H|SW|BT|MH)\d')
SITE_W = 50          # um
ROW_H = 1100         # um: 0402/0603 parts (1.03 mm courtyard height) are single row
U = 1000.0           # um per mm


def sheet_of_region(d):
    out = {}
    for r in d['regions']:
        out[r['id']] = r.get('sheet', '')
    return out


def export(outdir, regions, fixed_re):
    os.makedirs(outdir, exist_ok=True)
    d = json.load(open(FLOOR))
    ox, oy = d['board']['origin_in_pcbnew']
    W, H = d['board']['width'], d['board']['height']
    reg = {r['id']: r for r in d['regions']}
    b, info, nets, padpos = wbctx.load()
    fre = re.compile(fixed_re) if fixed_re else None
    # block of a part: the region of its sheet (first region listed for the sheet)
    sheet_regions = {}
    for r in d['regions']:
        sh = (r.get('sheet') or '').split('.')[0]
        if sh:
            sheet_regions.setdefault(sh, []).append(r['id'])
    move_regions = set(regions)

    def part_region(ref):
        sh = info[ref]['sheet'].split('.')[0]
        # the region (of those requested) whose rects contain the part now, else the first
        cand = [rid for rid in sheet_regions.get(sh, []) if rid in move_regions]
        if not cand:
            return None
        x, y = info[ref]['pos']
        for rid in cand:
            for a, b_, c, e in reg[rid]['rects']:
                if ox + a <= x <= ox + c and oy + b_ <= y <= oy + e:
                    return rid
        return cand[0]
    parts = [r for r in info if info[r]['box'][0] < ox + W + 5 and info[r]['box'][2] > ox - 5]
    zone = [(ox + a - 3, oy + b_ - 3, ox + c + 3, oy + e + 3) for rid in regions for a, b_, c, e in reg[rid]['rects']]

    def in_zone(bx):
        return any(bx[0] < q[2] and q[0] < bx[2] and bx[1] < q[3] and q[1] < bx[3] for q in zone)
    inst, macros, ext = {}, {}, []
    for r in parts:
        v = info[r]
        rid = part_region(r)
        if rid is None and not in_zone(v['box']):
            # outside the zone: only its pins on signal nets, as 0.2 mm terminals
            for k, (dx, dy) in padpos.get(r, {}).items():
                n = nets[r].get(k, '')
                if n and not GND.match(n) and not n.startswith('unconnected'):
                    ext.append((r, k, n, v['pos'][0] + dx, v['pos'][1] + dy))
            continue
        movable = (rid is not None and not v['locked'] and not BIG.match(r) and
                   not (fre and fre.match(r)))
        rot = round(v['rot']) % 360
        w = round(v['w'] * U / SITE_W) * SITE_W if movable else round(v['w'] * U)
        h = round(v['h'] * U)
        if movable and h <= ROW_H:
            h = ROW_H
        w = max(w, SITE_W)
        # pins relative to the box lower-left (DEF y axis up: flip)
        bx = v['box']
        pins = {}
        for k, (dx, dy) in padpos.get(r, {}).items():
            n = nets[r].get(k, '')
            if not n or GND.match(n) or n.startswith('unconnected'):
                continue
            px = (v['pos'][0] + dx - bx[0]) * U
            py = (bx[3] - (v['pos'][1] + dy)) * U
            pins[k] = (round(px), round(py), n)
        key = (w, h, tuple(sorted((k, p[0], p[1]) for k, p in pins.items())))
        mname = macros.get(key)
        if not mname:
            mname = f"M{len(macros)}"
            macros[key] = mname
        llx, lly = round((bx[0] - ox) * U), round((oy + H - bx[3]) * U)
        if not movable:
            # clip fixed parts to the die (edge connectors stick out of the board)
            DWc, DHc = round(W * U), round(H * U)
            x0, y0 = max(llx, 0), max(lly, 0)
            x1, y1 = min(llx + w, DWc), min(lly + h, DHc)
            if x1 - x0 < SITE_W or y1 - y0 < SITE_W:
                continue
            pins = {k: (min(max(px + llx, x0), x1) - x0, min(max(py + lly, y0), y1) - y0, n)
                    for k, (px, py, n) in pins.items()}
            llx, lly, w, h = x0, y0, x1 - x0, y1 - y0
            key = (w, h, tuple(sorted((k, p[0], p[1]) for k, p in pins.items())))
            mname = macros.get(key)
            if not mname:
                mname = f"M{len(macros)}"
                macros[key] = mname
        inst[r] = dict(macro=mname, movable=movable, region=rid, w=w, h=h,
                       llx=llx, lly=lly, pins=pins, ocx=v['ocx'], ocy=v['ocy'], rot=rot)
    # external pins (parts outside the zone): tiny fixed terminals, only when
    # their net reaches a movable part
    mov_nets = {n for it in inst.values() if it['movable'] for (_, _, n) in it['pins'].values()}
    tkey = (200, 200, (('1', 100, 100),))
    macros.setdefault(tkey, f"M{len(macros)}")
    for r, k, n, x, y in ext:
        if n not in mov_nets or RAIL.match(n):
            continue
        llx = min(max(round((x - ox) * U) - 100, 0), round(W * U) - 200)
        lly = min(max(round((oy + H - y) * U) - 100, 0), round(H * U) - 200)
        inst[f"X_{r}_{k}"] = dict(macro=macros[tkey], movable=False, region=None, w=200, h=200,
                                  llx=llx, lly=lly, pins={'1': (100, 100, n)}, ocx=0, ocy=0, rot=0)
    # LEF
    with open(os.path.join(outdir, 'xqsdr.lef'), 'w') as f:
        f.write('VERSION 5.8 ;\nBUSBITCHARS "[]" ;\nDIVIDERCHAR "/" ;\n'
                'UNITS\n  DATABASE MICRONS 1000 ;\nEND UNITS\n\n'
                f'SITE core\n  CLASS CORE ;\n  SIZE {SITE_W / 1000:.3f} BY {ROW_H / 1000:.3f} ;\nEND core\n\n')
        for (w, h, pinkey), m in macros.items():
            cls = 'CORE' if h <= ROW_H else 'BLOCK'
            f.write(f'MACRO {m}\n  CLASS {cls} ;\n  ORIGIN 0 0 ;\n  SIZE {w / 1000:.3f} BY {h / 1000:.3f} ;\n')
            if cls == 'CORE':
                f.write('  SITE core ;\n')
            for k, px, py in pinkey:
                x0, y0 = max(px - 50, 0) / 1000, max(py - 50, 0) / 1000
                f.write(f'  PIN P{k}\n    DIRECTION INOUT ;\n    PORT\n      LAYER L1 ;\n'
                        f'        RECT {x0:.3f} {y0:.3f} {x0 + 0.1:.3f} {y0 + 0.1:.3f} ;\n    END\n  END P{k}\n')
            f.write(f'END {m}\n\n')
        f.write('END LIBRARY\n')
    # DEF
    net_pins = {}
    for r, it in inst.items():
        for k, (_, _, n) in it['pins'].items():
            net_pins.setdefault(n, []).append((r, k))
    # supply rails are left out (they reach hundreds of pins); instead each
    # decoupling capacitor gets a 2-pin virtual net to one supply pin of an
    # IC of its block (spread over the pins), with a high weight
    big_rail = {n for n, ps in net_pins.items() if RAIL.match(n) or len(ps) > 12}
    sig = {n: ps for n, ps in net_pins.items() if len(ps) >= 2 and n not in big_rail
           and any(inst[r]['movable'] for r, _ in ps)}
    pin_use, dcp = {}, {}
    for r, it in inst.items():
        if not it['movable'] or not r.startswith('C'):
            continue
        rails = {n for (_, _, n) in it['pins'].values() if n in big_rail}
        if len(rails) != 1:
            continue
        n = rails.pop()
        sh = info[r]['sheet']
        cand = sorted((pin_use.get((u, k), 0), u, k) for u, k in net_pins.get(n, [])
                      if u in inst and u.startswith('U') and info.get(u, {}).get('sheet') == sh)
        if not cand:
            continue
        _, u, k = cand[0]
        pin_use[(u, k)] = cand[0][0] + 1
        ck = [k2 for k2, (_, _, n2) in it['pins'].items() if n2 == n][0]
        dcp[f"DCP_{r}"] = [(r, ck), (u, k)]
    DW, DH = round(W * U), round(H * U)
    rows = DH // ROW_H
    with open(os.path.join(outdir, 'xqsdr.def'), 'w') as f:
        f.write('VERSION 5.8 ;\nDIVIDERCHAR "/" ;\nBUSBITCHARS "[]" ;\nDESIGN xqsdr ;\n'
                f'UNITS DISTANCE MICRONS 1000 ;\nDIEAREA ( 0 0 ) ( {DW} {DH} ) ;\n')
        for i in range(rows):
            f.write(f'ROW row{i} core 0 {i * ROW_H} N DO {DW // SITE_W} BY 1 STEP {SITE_W} 0 ;\n')
        f.write(f'COMPONENTS {len(inst)} ;\n')
        for r, it in inst.items():
            st = 'PLACED' if it['movable'] else 'FIXED'
            f.write(f'- {r} {it["macro"]} + {st} ( {it["llx"]} {it["lly"]} ) N ;\n')
        f.write('END COMPONENTS\n')
        allnets = dict(sig)
        allnets.update(dcp)
        f.write(f'NETS {len(allnets)} ;\n')
        for n, ps in allnets.items():
            wgt = 8 if n.startswith('DCP_') else 4
            body = ' '.join(f'( {r} P{k} )' for r, k in ps)
            f.write(f'- {re.sub(r"[^A-Za-z0-9_]", "_", n)} {body} + WEIGHT {wgt} ;\n')
        f.write('END NETS\n')
        used = sorted({it['region'] for it in inst.values() if it['movable']})
        f.write(f'REGIONS {len(used)} ;\n')
        for rid in used:
            rr = ' '.join(f'( {round(a * U)} {round((H - e) * U)} ) ( {round(c * U)} {round((H - b_) * U)} )'
                          for a, b_, c, e in reg[rid]['rects'])
            f.write(f'- R{rid} {rr} + TYPE FENCE ;\n')
        f.write('END REGIONS\n')
        f.write(f'GROUPS {len(used)} ;\n')
        for rid in used:
            mem = ' '.join(r for r, it in inst.items() if it['movable'] and it['region'] == rid)
            f.write(f'- G{rid} {mem} + REGION R{rid} ;\n')
        f.write('END GROUPS\nEND DESIGN\n')
    cfg = {
        "lef_input": [os.path.abspath(os.path.join(outdir, 'xqsdr.lef'))],
        "def_input": os.path.abspath(os.path.join(outdir, 'xqsdr.def')),
        "gpu": 1, "num_bins_x": 256, "num_bins_y": 256,
        "global_place_stages": [{"num_bins_x": 256, "num_bins_y": 256, "iteration": 2000,
                                 "learning_rate": 0.01, "wirelength": "weighted_average",
                                 "optimizer": "nesterov"}],
        "target_density": 0.55, "density_weight": 8e-5, "gamma": 4.0,
        "random_seed": 1000, "ignore_net_degree": 100, "enable_fillers": 1,
        "gp_noise_ratio": 0.025, "global_place_flag": 1, "legalize_flag": 0,
        "detailed_place_flag": 0, "macro_place_flag": 0, "use_bb": 0, "stop_overflow": 0.07, "dtype": "float32",
        "plot_flag": 0, "random_center_init_flag": 0, "sort_nets_by_degree": 0,
        "num_threads": 16, "deterministic_flag": 1, "result_dir": os.path.abspath(os.path.join(outdir, 'results')),
    }
    json.dump(cfg, open(os.path.join(outdir, 'xqsdr.json'), 'w'), indent=1)
    json.dump({r: {k: v for k, v in it.items() if k != 'pins'} for r, it in inst.items()},
              open(os.path.join(outdir, 'map.json'), 'w'))
    print(json.dumps({"instances": len(inst), "movable": sum(it['movable'] for it in inst.values()),
                      "macros": len(macros), "nets": len(sig), "decap_nets": len(dcp),
                      "regions": used, "rows": rows}))


def legalize(targets, regions_of, rects_of, clr=0.25, step=0.25):
    """Our own legalization on the real courtyards: big parts first, each to
    the free place (inside its region) nearest to its global-placement
    centre. targets: {ref: (cx, cy)} in pcbnew mm."""
    b, info, nets, padpos = wbctx.load()
    W = json.load(open(FLOOR))['board']['width'] + json.load(open(FLOOR))['board']['origin_in_pcbnew'][0]
    occ = [v['box'] for r, v in info.items() if r not in targets and v['box'][0] < W + 5]

    def free(rr):
        return all(not (rr[0] < o[2] + clr and o[0] - clr < rr[2] and rr[1] < o[3] + clr and
                        o[1] - clr < rr[3]) for o in occ)
    out, fail = {}, []
    for r in sorted(targets, key=lambda r: -info[r]['w'] * info[r]['h']):
        w, h = info[r]['w'], info[r]['h']
        tx, ty = targets[r]
        rects = rects_of[regions_of[r]]
        q = min(rects, key=lambda q: max(q[0] - tx, 0, tx - q[2]) ** 2 + max(q[1] - ty, 0, ty - q[3]) ** 2)
        tx, ty = min(max(tx, q[0] + w / 2), q[2] - w / 2), min(max(ty, q[1] + h / 2), q[3] - h / 2)
        best = None
        for ring in range(600):
            for i in range(-ring, ring + 1):
                for j in ((-ring, ring) if abs(i) != ring else range(-ring, ring + 1)):
                    cx, cy = tx + i * step, ty + j * step
                    rr = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                    if any(rr[0] >= q[0] and rr[1] >= q[1] and rr[2] <= q[2] and rr[3] <= q[3]
                           for q in rects) and free(rr):
                        dd = (cx - tx) ** 2 + (cy - ty) ** 2
                        if best is None or dd < best[0]:
                            best = (dd, cx, cy, rr)
            if best:
                break
        if not best:
            fail.append(r)
            continue
        occ.append(best[3])
        out[r] = (best[1] + info[r]['ocx'], best[2] + info[r]['ocy'], best[0] ** 0.5)
    return out, fail


def do_import(def_file, outdir, dry, legal=True):
    d = json.load(open(FLOOR))
    ox, oy = d['board']['origin_in_pcbnew']
    H = d['board']['height']
    mp = json.load(open(os.path.join(outdir, 'map.json')))
    txt = open(def_file).read()
    comp = txt[txt.index('COMPONENTS'):txt.index('END COMPONENTS')]
    out = []
    tg, reg_of = {}, {}
    for m in re.finditer(r'-\s+(\S+)\s+\S+\s+\+\s+(PLACED|FIXED)\s+\(\s*(-?\d+)\s+(-?\d+)\s*\)\s+(\S+)', comp):
        r, st, x, y, orient = m.group(1), m.group(2), int(m.group(3)), int(m.group(4)), m.group(5)
        it = mp.get(r)
        if not it or not it['movable']:
            continue
        # lower-left (um, y up) -> box centre (mm, pcbnew) -> origin
        cx = ox + (x + it['w'] / 2) / U
        cy = oy + H - (y + it['h'] / 2) / U
        out.append({"ref": r, "x": round(cx + it['ocx'], 3), "y": round(cy + it['ocy'], 3), "rot": it['rot']})
        tg[r], reg_of[r] = (cx, cy), it['region']
    if legal:
        rects_of = {rid: [(ox + a + 1.0, oy + b_ + 1.0, ox + c - 1.0, oy + e - 1.0)
                          for a, b_, c, e in {x['id']: x for x in d['regions']}[rid]['rects']]
                    for rid in set(reg_of.values())}
        lg, fail = legalize(tg, reg_of, rects_of)
        disp = sorted(v[2] for v in lg.values())
        out = [{"ref": r, "x": round(x, 3), "y": round(y, 3), "rot": mp[r]['rot']} for r, (x, y, _) in lg.items()]
        print(json.dumps({"legalized": len(lg), "failed": fail,
                          "displacement_mm": {"median": round(disp[len(disp) // 2], 2) if disp else 0,
                                              "p90": round(disp[int(len(disp) * 0.9)], 2) if disp else 0,
                                              "max": round(disp[-1], 2) if disp else 0}}))
    print(json.dumps({"moved": len(out)}))
    if not dry:
        print(kl.place(out, "DREAMPlace placement"))


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == 'export':
        regs = a[a.index('--regions') + 1].split(',') if '--regions' in a else []
        fre = a[a.index('--fixed-re') + 1] if '--fixed-re' in a else None
        export(a[1], regs, fre)
    elif a[0] == 'import':
        do_import(a[1], a[2], '--dry-run' in a)
