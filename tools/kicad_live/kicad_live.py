#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Live placement helper for a board that is open in KiCad 10 pcbnew.

It uses the KiCad IPC API (package kicad-python, module kipy). Enable the
API server in KiCad: Preferences > Plugins > Enable KiCad API.

All lengths are in mm, angles in degrees, board coordinates (y down).
The functions are used by mcp_server.py and by the command line:

    kicad_live.py status
    kicad_live.py list [REGEX]
    kicad_live.py place R301 10 20 [ROT] [F|B]
    kicad_live.py selection
    kicad_live.py conn U301
    kicad_live.py overlaps [REGEX]
    kicad_live.py hpwl [REGEX]
    kicad_live.py render X0 Y0 X1 Y1 OUT.png
"""
import json
import os
import re
import subprocess
import sys
import tempfile

from kipy import KiCad
from kipy.board_types import BoardLayer, FootprintInstance
from kipy.geometry import Angle, Vector2

NM = 1e6
# Nets that connect to many parts; they do not help placement.
BIG_NET = re.compile(r'^(GND|AGND|DGND|/?(V|[0-9]V[0-9]|VSYS|VBUS).*)$')
BIG_NET_PINS = 25


def _kicad():
    return KiCad(timeout_ms=20000)


def _board():
    return _kicad().get_board()


def _ref(fp):
    return fp.reference_field.text.value


def _fps(board, pattern=None):
    rx = re.compile(pattern) if pattern else None
    out = {}
    for fp in board.get_footprints():
        r = _ref(fp)
        if rx is None or rx.search(r):
            out[r] = fp
    return out


def _side(fp):
    return "B" if fp.layer == BoardLayer.BL_B_Cu else "F"


def _info(fp, box=None):
    d = {
        "ref": _ref(fp),
        "value": fp.value_field.text.value,
        "x": round(fp.position.x / NM, 3),
        "y": round(fp.position.y / NM, 3),
        "rot": round(fp.orientation.degrees, 1),
        "side": _side(fp),
        "locked": bool(fp.locked),
        "sheet": fp.symbol_sheet_name,
    }
    if box is not None:
        d["bbox"] = [round(box.pos.x / NM, 2), round(box.pos.y / NM, 2),
                     round((box.pos.x + box.size.x) / NM, 2),
                     round((box.pos.y + box.size.y) / NM, 2)]
    return d


def status():
    k = _kicad()
    b = k.get_board()
    fps = b.get_footprints()
    placed = sum(1 for f in fps if f.position.x != 0 or f.position.y != 0)
    return {"kicad": str(k.get_version()), "board": b.name,
            "footprints": len(fps), "not_at_origin": placed,
            "copper_layers": b.get_copper_layer_count()}


def list_footprints(pattern=None, sheet=None, with_bbox=False, limit=400):
    b = _board()
    fps = list(_fps(b, pattern).values())
    if sheet:
        fps = [f for f in fps if re.search(sheet, f.symbol_sheet_name or "")]
    fps = fps[:limit]
    boxes = b.get_item_bounding_box(fps) if (with_bbox and fps) else [None] * len(fps)
    return [_info(f, bx) for f, bx in zip(fps, boxes)]


def place(items, message="kicad_live place"):
    """items: list of dicts {ref, x, y, rot (opt), side "F"/"B" (opt),
    lock (opt)}. One undo step in pcbnew."""
    b = _board()
    fps = _fps(b)
    missing = [it["ref"] for it in items if it["ref"] not in fps]
    todo, flip = [], []
    for it in items:
        fp = fps.get(it["ref"])
        if fp is None:
            continue
        if "side" in it and it["side"] in ("F", "B") and _side(fp) != it["side"]:
            flip.append(fp)
    commit = b.begin_commit()
    try:
        if flip:
            b.flip_items(flip)
            fps = _fps(b)
        for it in items:
            fp = fps.get(it["ref"])
            if fp is None:
                continue
            fp.position = Vector2.from_xy_mm(float(it["x"]), float(it["y"]))
            if it.get("rot") is not None:
                fp.orientation = Angle.from_degrees(float(it["rot"]))
            if it.get("lock") is not None:
                fp.locked = bool(it["lock"])
            todo.append(fp)
        if todo:
            b.update_items(todo)
        b.push_commit(commit, message)
    except Exception:
        b.drop_commit(commit)
        raise
    return {"placed": len(todo), "flipped": len(flip), "missing": missing}


def move_by(refs, dx, dy):
    fps = _fps(_board())
    items = [{"ref": r, "x": fps[r].position.x / NM + dx,
              "y": fps[r].position.y / NM + dy} for r in refs if r in fps]
    return place(items, "kicad_live move_by")


def arrange(refs, x0, y0, cols, pitch_x, pitch_y, rot=None, side=None):
    items = []
    for i, r in enumerate(refs):
        it = {"ref": r, "x": x0 + (i % cols) * pitch_x,
              "y": y0 + (i // cols) * pitch_y}
        if rot is not None:
            it["rot"] = rot
        if side:
            it["side"] = side
        items.append(it)
    return place(items, "kicad_live arrange")


def selection():
    b = _board()
    sel = b.get_selection()
    fps = [s for s in sel if isinstance(s, FootprintInstance)]
    return [_info(f) for f in fps]


def select(refs):
    b = _board()
    fps = _fps(b)
    b.clear_selection()
    items = [fps[r] for r in refs if r in fps]
    if items:
        b.add_to_selection(items)
    return {"selected": len(items)}


def _netmap(b):
    """ref -> {pad: net}, net -> set(ref)"""
    fps = b.get_footprints()
    by_id = {f.id.value: _ref(f) for f in fps}
    pads_of, refs_on = {}, {}
    for p in b.get_pads():
        par = p.parent
        r = by_id.get(par.value) if par is not None else None
        n = p.net.name if p.net else ""
        if not r or not n:
            continue
        pads_of.setdefault(r, {})[p.number] = n
        refs_on.setdefault(n, set()).add(r)
    return pads_of, refs_on, {_ref(f): f for f in fps}


def connections(ref):
    b = _board()
    pads_of, refs_on, _ = _netmap(b)
    out = {}
    for pad, net in sorted(pads_of.get(ref, {}).items()):
        others = sorted(refs_on.get(net, set()) - {ref})
        big = BIG_NET.match(net) or len(others) > BIG_NET_PINS
        out[pad] = {"net": net, "to": ([] if big else others),
                    "n": len(others)}
    return out


def hpwl(pattern=None):
    """Half-perimeter wire length (mm) of the signal nets that touch the
    selected parts; big nets (GND, rails) are left out."""
    b = _board()
    pads_of, refs_on, fps = _netmap(b)
    rx = re.compile(pattern) if pattern else None
    nets = set()
    for r, pads in pads_of.items():
        if rx is None or rx.search(r):
            nets.update(pads.values())
    total, worst = 0.0, []
    for n in nets:
        rs = refs_on.get(n, set())
        if BIG_NET.match(n) or len(rs) > BIG_NET_PINS or len(rs) < 2:
            continue
        xs = [fps[r].position.x / NM for r in rs]
        ys = [fps[r].position.y / NM for r in rs]
        L = (max(xs) - min(xs)) + (max(ys) - min(ys))
        total += L
        worst.append((round(L, 1), n))
    worst.sort(reverse=True)
    return {"nets": len(worst), "hpwl_mm": round(total, 1),
            "longest": worst[:15]}


def overlaps(pattern=None, gap=0.0):
    """Courtyard-like overlap check on KiCad bounding boxes (with text off)."""
    b = _board()
    fps = list(_fps(b, pattern).values())
    boxes = b.get_item_bounding_box(fps)
    R = []
    for f, bx in zip(fps, boxes):
        if bx is None:
            continue
        R.append((_ref(f), _side(f), bx.pos.x / NM, bx.pos.y / NM,
                  (bx.pos.x + bx.size.x) / NM, (bx.pos.y + bx.size.y) / NM))
    R.sort(key=lambda t: t[2])
    hits = []
    for i, a in enumerate(R):
        for c in R[i + 1:]:
            if c[2] > a[4] + gap:
                break
            if a[1] != c[1]:
                continue
            if c[3] < a[5] + gap and a[3] < c[5] + gap:
                hits.append((a[0], c[0]))
    return {"checked": len(R), "overlaps": hits[:200], "count": len(hits)}


def save():
    _board().save()
    return {"saved": True}


def refill_zones():
    _board().refill_zones()
    return {"refilled": True}


def _edge_box(b):
    xs, ys = [], []
    for sh in b.get_shapes():
        if sh.layer != BoardLayer.BL_Edge_Cuts:
            continue
        bx = b.get_item_bounding_box(sh)
        if bx is None:
            continue
        xs += [bx.pos.x / NM, (bx.pos.x + bx.size.x) / NM]
        ys += [bx.pos.y / NM, (bx.pos.y + bx.size.y) / NM]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def render(x0, y0, x1, y1, out_png,
           layers="F.Cu,F.Courtyard,F.Fab,F.Silkscreen,User.1,Edge.Cuts",
           px_per_mm=12):
    """Save the board, export an SVG of the window with kicad-cli and
    convert it to PNG. Returns the PNG path."""
    b = _board()
    b.save()
    doc = b.document
    path = doc.board_filename if hasattr(doc, "board_filename") else None
    proj = b.get_project()
    if not path:
        path = proj.name + ".kicad_pcb"
    if not os.path.isabs(path):
        # The API gives the file name only; the project path holds it.
        path = os.path.join(proj.path, path)
    tmp = tempfile.mkdtemp(prefix="kicad_live_")
    pdf = os.path.join(tmp, "view.pdf")
    # PDF at scale 1: page coordinates in mm are board coordinates, so the
    # window is a plain crop. (ImageMagick cannot draw the large SVG.)
    r = subprocess.run(["kicad-cli", "pcb", "export", "pdf", "--mode-single",
                        "--layers", layers, "--scale", "1",
                        "--bg-color", "#ffffff", "-o", pdf, path],
                       capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        raise RuntimeError("kicad-cli pdf export failed: "
                           + (r.stderr or r.stdout)[-500:])
    dpi = px_per_mm * 25.4
    x = int(min(x0, x1) * px_per_mm)
    y = int(min(y0, y1) * px_per_mm)
    w = int(abs(x1 - x0) * px_per_mm)
    h = int(abs(y1 - y0) * px_per_mm)
    base = os.path.splitext(out_png)[0]
    r = subprocess.run(["pdftoppm", "-png", "-singlefile", "-r", f"{dpi:.1f}",
                        "-x", str(x), "-y", str(y), "-W", str(w), "-H", str(h),
                        pdf, base], capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        raise RuntimeError("pdftoppm failed: " + r.stderr[-500:])
    ex = _edge_box(b)
    return {"png": out_png, "edge_box": ex}


def _main(argv):
    if not argv:
        print(__doc__)
        return
    cmd, a = argv[0], argv[1:]
    if cmd == "status":
        r = status()
    elif cmd == "list":
        r = list_footprints(a[0] if a else None)
    elif cmd == "place":
        it = {"ref": a[0], "x": float(a[1]), "y": float(a[2])}
        if len(a) > 3:
            it["rot"] = float(a[3])
        if len(a) > 4:
            it["side"] = a[4]
        r = place([it])
    elif cmd == "selection":
        r = selection()
    elif cmd == "conn":
        r = connections(a[0])
    elif cmd == "overlaps":
        r = overlaps(a[0] if a else None)
    elif cmd == "hpwl":
        r = hpwl(a[0] if a else None)
    elif cmd == "save":
        r = save()
    elif cmd == "render":
        r = render(*map(float, a[:4]), a[4])
    else:
        r = {"error": "unknown command " + cmd}
    print(json.dumps(r, indent=1))


if __name__ == "__main__":
    _main(sys.argv[1:])
