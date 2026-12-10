#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""
Small KiCad schematic generator.

It does only these steps: place a symbol, draw a wire, put a global
label, put a power symbol. You can edit the schematic in KiCad after
it is generated. This module makes only the first fill.

Usage:
    schlib.configure("xqsdr_main", board_dir)
    s = Sheet("01_power", "Power tree", sheet_uuid)
    s.sym("Device:R", "R1", "10k", 100, 100, rot=90,
          fp="Resistor_SMD:R_0603_1608Metric")
    s.wire(100, 100, 120, 100)
    s.glabel("+3V3", 120, 100, "output")
    s.power("GND", 100, 120)
    s.write(path)
"""
import os, re, uuid, sys
# The copyright text comes from one source: copyright.py in this
# directory. The generator writes the schematic files again on each
# run, so the text goes into the generator output, not into the file.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from copyright import SCH_COPYRIGHT, SCH_LICENSE  # noqa: E402


VER = 20260306          # file version that KiCad 10.0.5 writes
LIBDIRS = ["/usr/share/kicad/symbols",
           os.path.join(_HERE, "..", "lib")]

# Project name. It goes into each symbol instance path and into the
# title block. Each board sets its own name: configure() or
# Sheet(project=...).
PROJ = None
# JSON file that mkproject.py writes. Sheet() reads the root UUID from
# it when the caller gives no root_uuid.
UUID_FILE = os.path.join(_HERE, "sheet_uuids.json")
# JSON file with the FPGA ball map (see ball_map()).
BALL_MAP_PATH = os.path.join(os.path.dirname(_HERE), "ball_map.json")


def configure(project, board_dir=None):
    """Set the project name for this board.

    board_dir: directory of the board project. If given, the sheet UUID
    file and the ball map are read from this directory."""
    global PROJ, UUID_FILE, BALL_MAP_PATH, _BALL_MAP
    PROJ = project
    if board_dir is not None:
        UUID_FILE = os.path.join(board_dir, "sheet_uuids.json")
        BALL_MAP_PATH = os.path.join(board_dir, "ball_map.json")
        _BALL_MAP = None

GRID = 1.27

def g(v):
    """Snap to the 1.27 mm grid. KiCad needs this for a connection.
    An off-grid end gives 'endpoint_off_grid' and the wire does not
    touch the pin."""
    return round(round(float(v) / GRID) * GRID, 4)

_cache = {}

def _lib_path(libname):
    for d in LIBDIRS:
        p = os.path.join(d, libname + ".kicad_sym")
        if os.path.exists(p):
            return p
    raise FileNotFoundError(f"library not found: {libname}")

def sym_def(lib_id):
    """Read the symbol definition from the library. Prepare it for
    lib_symbols."""
    if lib_id in _cache:
        return _cache[lib_id]
    libname, symname = lib_id.split(":", 1)
    s = open(_lib_path(libname), encoding="utf-8").read()
    # Find the symbol block: indent is one tab, the close has the same indent.
    i = s.find(f'(symbol "{symname}"')
    if i < 0:
        raise KeyError(f"symbol not found: {lib_id}")
    depth, j = 0, i
    while j < len(s):
        if s[j] == "(":
            depth += 1
        elif s[j] == ")":
            depth -= 1
            if depth == 0:
                j += 1
                break
        j += 1
    blk = s[i:j]
    # Only the outer name becomes lib_id. Sub-symbols (for example
    # SymName_0_1) do not get the library prefix. If they get it,
    # KiCad rejects the full file.
    blk = blk.replace(f'(symbol "{symname}"', f'(symbol "{lib_id}"', 1)
    # Some tokens are valid only in a library file. KiCad rejects a
    # schematic that embeds them. Remove only these tokens.
    # Keep show_name and do_not_autoplace: if you remove them, KiCad
    # gives 'lib_symbol_mismatch'. The embedded copy must agree with
    # the library.
    for tok in ("in_pos_files", "duplicate_pin_numbers_are_jumpers",
                "embedded_fonts"):
        blk = re.sub(r"[ \t]*\(" + tok + r"\s+(?:yes|no)\s*\)\s*\n?", "", blk)
    _cache[lib_id] = blk
    return blk


def _extends(lib_id):
    """If the symbol extends another symbol, return the parent lib_id."""
    m = re.search(r'\(extends "([^"]+)"\)', sym_def(lib_id))
    if not m:
        return None
    return lib_id.split(":", 1)[0] + ":" + m.group(1)


def _flatten(lib_id):
    """Merge a derived symbol with its parent into one block.

    Some KiCad library symbols use extends (for example W25Q128JVS
    extends "W25Q32JVSS"). The drawing and the pins are in the parent.
    KiCad does not resolve extends in an embedded copy, so the symbol
    has no pins: it is in the netlist but on no net.
    Rule: take the parent body, apply the child properties, remove
    extends."""
    par = _extends(lib_id)
    if not par:
        return sym_def(lib_id)
    child, parent = sym_def(lib_id), _flatten(par)
    cname = lib_id.split(":", 1)[1]
    pname = par.split(":", 1)[1]
    blk = parent.replace(f'(symbol "{par}"', f'(symbol "{lib_id}"', 1)
    blk = blk.replace(f'(symbol "{pname}_', f'(symbol "{cname}_')
    # Child properties (Value, Datasheet, Description) replace the parent ones.
    for prop in re.findall(r'\(property "([^"]+)"', child):
        cm = _prop(child, prop)
        if cm is None:
            continue
        if _prop(blk, prop) is None:
            blk = blk.replace(f'(symbol "{lib_id}"',
                              f'(symbol "{lib_id}"\n\t\t' + cm, 1)
        else:
            blk = blk[:_prop_span(blk, prop)[0]] + cm + blk[_prop_span(blk, prop)[1]:]
    return blk


def _prop_span(blk, name):
    i = blk.find(f'(property "{name}"')
    if i < 0:
        return None
    depth, j = 0, i
    while j < len(blk):
        if blk[j] == "(":
            depth += 1
        elif blk[j] == ")":
            depth -= 1
            if depth == 0:
                return (i, j + 1)
        j += 1
    return None


def _prop(blk, name):
    sp = _prop_span(blk, name)
    return None if sp is None else blk[sp[0]:sp[1]]


def sym_defs(lib_id):
    """Block(s) to embed in lib_symbols. Derived symbols are flattened."""
    return [_flatten(lib_id)]


def pins(lib_id):
    """{pin_no: (dx, dy, rot, name)}: pin positions relative to the
    symbol origin. For a derived symbol the pins are in the parent;
    the function follows the chain."""
    blk = sym_def(lib_id)
    par = _extends(lib_id)
    if par and "(pin " not in blk:
        return pins(par)
    out = {}
    for m in re.finditer(
        r'\(pin\s+\w+\s+\w+\s*\(at\s+([-\d.]+)\s+([-\d.]+)\s+(\d+)\)'
        r'.*?\(name "([^"]*)".*?\(number "([^"]*)"', blk, re.S):
        dx, dy, rot, name, num = m.groups()
        out[num] = (float(dx), float(dy), int(rot), name)
    return out


def unit_pins(lib_id, unit):
    """Pins of one unit of a multi-unit symbol: {number: name}.
    pins() gives all units. Use this function to draw one unit (for
    example one FPGA bank) on one sheet."""
    blk = sym_def(lib_id)
    name = lib_id.split(":", 1)[1]

    def sub_block(tag):
        m = re.search(re.escape(f'(symbol "{name}_{tag}"'), blk)
        if not m:
            return None
        nxt = re.search(re.escape(f'(symbol "{name}_'), blk[m.end():])
        return blk[m.start(): m.end() + nxt.start()] if nxt else blk[m.start():]

    sub = sub_block(f"{unit}_1")
    if sub is None:
        raise KeyError(f"{lib_id} has no unit {unit}")
    # Unit 0 ("<name>_0_1") holds the pins that are common to all units
    # (for example TPS7A20xxxDQN: pins 1-4 in unit 0, pad 5 in unit 1).
    common = sub_block("0_1") or ""
    return {num: nm for nm, num in re.findall(
        r'\(name "([^"]*)".*?\(number "([^"]*)"', common + sub, re.S)}


def default_fp(lib_id):
    """Footprint property of the library symbol ("" if it has none)."""
    pr = _prop(sym_def(lib_id), "Footprint")
    mm = re.search(r'"Footprint"\s+"([^"]*)"', pr or "")
    return mm.group(1) if mm else ""


# Placeholder for a reference that the reference lock gives at write()
# (blocks.Board.ref()). Format: @@REF<n>@@.
REF_TOKEN = re.compile(r"@@REF\d+@@")


def pin_xy(lib_id, num, x, y, rot=0):
    """Absolute position of one pin of a placed symbol.
    The schematic Y axis points down. The symbol Y axis points up.
    Thus the sign of dy changes.

    The origin snaps to the grid first. Sheet.sym() does the same.
    Both must use the same rounding. If not, the point is next to the
    pin and the wire end is open ('unconnected_wire_endpoint').
    Example: 340 mm is not a multiple of 1.27 mm."""
    x, y = g(x), g(y)
    dx, dy, _, _ = pins(lib_id)[str(num)]
    dy = -dy
    if rot == 90:
        dx, dy = dy, -dx
    elif rot == 180:
        dx, dy = -dx, -dy
    elif rot == 270:
        dx, dy = -dy, dx
    return (g(x + dx), g(y + dy))


class Sheet:
    def __init__(self, name, title, sheet_uuid, comment="", root_uuid=None,
                 paper="A3", project=None, comment2=""):
        """sheet_uuid: UUID of the sheet object in the root schematic.
        root_uuid: UUID of the root schematic. It is the prefix of the
        symbol instance path. The path must be '/root/sheet'. If it is
        only '/sheet', KiCad repairs the file when it opens it.
        project: project name. Default: module PROJ (see configure()).
        comment2: text for title block comment 2."""
        self.name, self.title = name, title
        self.suuid = sheet_uuid
        self.project = project if project is not None else PROJ
        if not self.project:
            raise ValueError("no project name: call schlib.configure() "
                             "or give Sheet(project=...)")
        if root_uuid is None:
            import json as _j
            root_uuid = _j.load(open(UUID_FILE))["__root__"]
        self.path = f"/{root_uuid}/{sheet_uuid}"
        self.comment = comment
        self.comment2 = comment2
        self.items, self.used = [], []
        # Functions that write() calls first. Each returns {placeholder:
        # reference} (blocks.Board: the reference lock, see reflock.py).
        self.resolvers = []
        self.paper = paper
        self._rots = {}
        # Power symbol counter. It has an offset from the sheet number.
        # If each sheet starts at 1, two sheets both get #PWR001 and
        # KiCad reports "annotation errors". The first two digits of the
        # sheet name give the block (01_power -> 1).
        #
        # The block size is 1000, not 100. With 100, a sheet with more
        # than 99 power symbols goes into the block of the next sheet
        # without an error, and ERC does not find the duplicate.
        try:
            self._pwr = int(name[:2]) * 1000
        except ValueError:
            self._pwr = 0

    # UUID placeholder. write() replaces it with a deterministic UUID:
    # a symbol gets uuid5(project, sheet, reference, unit), so the PCB
    # link (/root/sheet/symbol) stays the same while the reference stays
    # the same; any other item gets uuid5 of its own text. Thus two
    # builds of the same generator give the same file.
    UUID_MARK = "@@UUID@@"

    def _u(self):
        return self.UUID_MARK

    @staticmethod
    def _pin_uuids(lib_id):
        """One (pin "n" (uuid)) entry per pin of the symbol (all units:
        KiCad writes all of them in each unit). Without them KiCad adds
        them with random UUIDs at the next save."""
        return "".join(f'\n    (pin "{n}" (uuid "@@PIN:{n}@@"))'
                       for n in pins(lib_id))

    def sym(self, lib_id, ref, val, x, y, rot=0, fp="", unit=1, mirror=None,
            dnp=False, fields=None, sim=True, in_bom=True, on_board=True):
        """dnp=True: the board gets the pads, but the part is not
        assembled.

        on_board=False: a BOM-only item (no footprint on the board), for
        example a fuse holder whose pads belong to the fuse symbol.

        Use it as insurance against a risk that is not measured yet.
        Pads cost nothing before fabrication. You cannot add them
        after fabrication. Example: a series RC snubber footprint for
        an amplifier that can oscillate.
        """
        # Do not use the same reference for two different symbols.
        # The netlist keeps only one of them and the other part is lost
        # without an error. A checker of the output file cannot find
        # this, because the file has only one copy. Only the generator
        # can find it.
        if not hasattr(self, "_used_refs"):
            self._used_refs = {}
        previous = self._used_refs.get(ref)
        if previous is not None and previous != lib_id:
            raise SystemExit(
                "REFERENCE CONFLICT: %s is already used for %s, "
                "now %s requests it. Select a free number."
                % (ref, previous, lib_id))
        self._used_refs[ref] = lib_id
        x, y = g(x), g(y)      # same rounding as pin_xy (see pin_xy)
        # Record the placement angle. If pin_label/pin_power get a
        # different angle, the pin positions are wrong and the wire
        # ends are open. The schematic looks correct but ERC reports
        # "unconnected wire endpoint".
        self._rots[(g(x), g(y), lib_id)] = rot
        x, y = g(x), g(y)
        if lib_id not in self.used:
            self.used.append(lib_id)
        # No footprint given: use the default footprint of the library
        # symbol. An empty Footprint property gives a part without pads
        # (Q1001/Q1002 on the PA board had this error). ERC does not
        # find it; fp_pin_check.py does.
        if not fp:
            fp = default_fp(lib_id)
        m = f" (mirror {mirror})" if mirror else ""
        # Extra hidden properties: MPN, LCSC code and the KiCad simulator
        # fields (Sim.Device, Sim.Library, Sim.Name, Sim.Pins, Sim.Params).
        # The SPICE netlist export reads the Sim fields directly.
        extra = "".join(
            f'\n    (property "{k}" "{v}" (at {x} {y} 0)\n'
            f'      (effects (font (size 1.27 1.27)) (hide yes)))'
            for k, v in (fields or {}).items())
        self.items.append(f'''  (symbol (lib_id "{lib_id}") (at {x} {y} {rot}){m} (unit {unit})
    (exclude_from_sim {"no" if (sim and not dnp) else "yes"}) (in_bom {"yes" if in_bom else "no"}) (on_board {"yes" if on_board else "no"}) (dnp {"yes" if dnp else "no"})
    (uuid "{self._u()}")
    (property "Reference" "{ref}" (at {x} {y-5.08} 0)
      (effects (font (size 1.27 1.27))))
    (property "Value" "{val}" (at {x} {y-2.54} 0)
      (effects (font (size 1.27 1.27))))
    (property "Footprint" "{fp}" (at {x} {y} 0)
      (effects (font (size 1.27 1.27)) (hide yes))){extra}{self._pin_uuids(lib_id)}
    (instances (project "{self.project}"
      (path "{self.path}" (reference "{ref}") (unit {unit}))))
  )''')
        return self

    def power(self, kind, x, y, rot=0):
        """Power or ground symbol. The reference must have a number.
        With '#PWR?' KiCad reports 'annotation errors' when it opens
        the file and annotates it again."""
        x, y = g(x), g(y)
        self._pwr += 1
        ref = f"#PWR{self._pwr:03d}"
        lib_id = f"power:{kind}"
        if lib_id not in self.used:
            self.used.append(lib_id)
        self.items.append(f'''  (symbol (lib_id "{lib_id}") (at {x} {y} {rot}) (unit 1)
    (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)
    (uuid "{self._u()}")
    (property "Reference" "{ref}" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))
    (property "Value" "{kind}" (at {x} {y+(3.81 if rot==180 else -3.81)} 0)
      (effects (font (size 1.27 1.27)))){self._pin_uuids(lib_id)}
    (instances (project "{self.project}"
      (path "{self.path}" (reference "{ref}") (unit 1))))
  )''')
        return self

    def wire(self, x1, y1, x2, y2):
        x1, y1, x2, y2 = g(x1), g(y1), g(x2), g(y2)
        self.items.append(f'''  (wire (pts (xy {x1} {y1}) (xy {x2} {y2}))
    (stroke (width 0) (type default)) (uuid "{self._u()}"))''')
        return self

    SHAPES = ("input", "output", "bidirectional", "tri_state", "passive")

    def glabel(self, text, x, y, shape="bidirectional", rot=0):
        # An invalid shape (for example "power_in", which is a pin type)
        # makes KiCad skip the full sheet without an error message.
        # ERC still runs and the netlist does not have the parts of that
        # sheet. Thus stop here.
        if shape not in self.SHAPES:
            raise ValueError(f"invalid label shape {shape!r}; "
                             f"valid shapes: {', '.join(self.SHAPES)}")
        x, y = g(x), g(y)
        self.items.append(f'''  (global_label "{text}" (shape {shape}) (at {x} {y} {rot})
    (fields_autoplaced yes) (effects (font (size 1.27 1.27)) (justify left))
    (uuid "{self._u()}"))''')
        return self

    def label(self, text, x, y, rot=0):
        self.items.append(f'''  (label "{text}" (at {x} {y} {rot})
    (effects (font (size 1.27 1.27)) (justify left bottom)) (uuid "{self._u()}"))''')
        return self

    def text(self, s, x, y, size=1.6):
        esc = s.replace('"', "'").replace("\n", "\\n")
        self.items.append(f'''  (text "{esc}" (at {x} {y} 0)
    (effects (font (size {size} {size})) (justify left top)) (uuid "{self._u()}"))''')
        return self

    def nc(self, x, y):
        x, y = g(x), g(y)
        self.items.append(f'  (no_connect (at {x} {y}) (uuid "{self._u()}"))')
        return self

    def junction(self, x, y):
        self.items.append(f'''  (junction (at {x} {y}) (diameter 0) (color 0 0 0 0)
    (uuid "{self._u()}"))''')
        return self

    def _chk_rot(self, lib_id, x, y, rot):
        placed = self._rots.get((g(x), g(y), lib_id))
        if placed is not None and placed != rot:
            raise ValueError(
                f"{lib_id} @({x},{y}) is placed at {placed} degrees but "
                f"the pin is requested at {rot} degrees; the wires will "
                f"not touch the pins")

    def pin_label(self, lib_id, num, x, y, rot, text, shape="bidirectional", d=5.08):
        self._chk_rot(lib_id, x, y, rot)
        """Draw a short wire from the pin and put a global label at its
        end. The direction follows the pin direction."""
        px, py = pin_xy(lib_id, num, x, y, rot)
        _, _, prot, _ = pins(lib_id)[str(num)]
        ang = (prot + rot) % 360
        dxy = {0: (-d, 0), 180: (d, 0), 90: (0, d), 270: (0, -d)}[ang]
        ex, ey = g(px + dxy[0]), g(py + dxy[1])
        self.wire(px, py, ex, ey)
        lrot = {0: 180, 180: 0, 90: 270, 270: 90}[ang]
        self.glabel(text, ex, ey, shape, lrot)
        return self

    def pin_power(self, lib_id, num, x, y, rot, kind, d=3.81):
        self._chk_rot(lib_id, x, y, rot)
        px, py = pin_xy(lib_id, num, x, y, rot)
        _, _, prot, _ = pins(lib_id)[str(num)]
        ang = (prot + rot) % 360
        dxy = {0: (-d, 0), 180: (d, 0), 90: (0, d), 270: (0, -d)}[ang]
        ex, ey = g(px + dxy[0]), g(py + dxy[1])
        self.wire(px, py, ex, ey)
        self.power(kind, ex, ey, 180 if ang == 90 else 0)
        return self

    def link(self, a, b, mid=None):
        """Connect two points with orthogonal wires. a, b = (x, y).
        mid=None: horizontal first, then vertical. mid='v': vertical
        first."""
        (x1, y1), (x2, y2) = a, b
        if abs(y1 - y2) < 0.01:
            self.wire(x1, y1, x2, y2)
        elif abs(x1 - x2) < 0.01:
            self.wire(x1, y1, x2, y2)
        elif mid == "v":
            self.wire(x1, y1, x1, y2); self.wire(x1, y2, x2, y2)
        else:
            self.wire(x1, y1, x2, y1); self.wire(x2, y1, x2, y2)
        return self

    def P(self, lib_id, num, x, y, rot=0):
        """Pin position of a placed symbol (shortcut for pin_xy)."""
        return pin_xy(lib_id, num, x, y, rot)

    def pwr_flag(self, x, y):
        """Mark a net as driven, so ERC does not report
        'power pin not driven' for it."""
        self.power("PWR_FLAG", x, y)
        return self

    def decaps(self, rail, n, val, x, y, ref0, per_row=8, pitch=17.78,
               vgap=22.86, fp=None):
        """Place the decoupling capacitors of one rail as an array.

        fp: package. The default 0402 is correct for decoupling: a small
        package has a low inductance. It is not correct for bulk
        capacitors. The effective capacitance of a ceramic capacitor
        decreases with DC voltage, and more in a small package. A
        10 uF / 6.3 V 0402 part gives approximately 20 % of its nominal
        value at 3.3 V. Thus give fp for bulk capacitors.

        On the schematic their position is not important: all connect
        between the rail and ground. On the layout each one must be
        near its supply pin. The array keeps the BOM count correct and
        the drawing clear.
        """
        # Pitch 17.78 mm (14 x 1.27 mm). The minimum is 15.24 mm (7.62 mm
        # rail stub + 6.35 mm ground stub + body). With less, the stubs
        # of adjacent capacitors overlap and all capacitors join one net.
        C = "Device:C"
        FC = "Capacitor_SMD:C_0402_1005Metric"
        for i in range(n):
            cx = x + (i % per_row) * pitch
            cy = y + (i // per_row) * vgap
            ref = f"C{ref0 + i}"
            self.sym(C, ref, val, cx, cy, rot=90, fp=fp or FC)
            self.pin_label(C, "1", cx, cy, 90, rail, "input")
            self.pin_power(C, "2", cx, cy, 90, "GND")
        return n

    def overlaps(self):
        """Find wire segments that overlap on the same line.

        If the stubs of two symbols are on the same horizontal or
        vertical line, KiCad connects them and two nets join without an
        error. The schematic looks correct. Only the netlist shows it.
        Thus report it at generation time."""
        segs = []
        for it in self.items:
            m = re.match(r'\s*\(wire \(pts \(xy ([-\d.]+) ([-\d.]+)\) '
                         r'\(xy ([-\d.]+) ([-\d.]+)\)\)', it)
            if m:
                segs.append(tuple(float(v) for v in m.groups()))
        bad = []
        for i, (x1, y1, x2, y2) in enumerate(segs):
            for x3, y3, x4, y4 in segs[i + 1:]:
                if abs(y1 - y2) < .01 and abs(y3 - y4) < .01 and abs(y1 - y3) < .01:
                    lo, hi = min(x1, x2), max(x1, x2)
                    lo2, hi2 = min(x3, x4), max(x3, x4)
                    ov = min(hi, hi2) - max(lo, lo2)
                elif abs(x1 - x2) < .01 and abs(x3 - x4) < .01 and abs(x1 - x3) < .01:
                    lo, hi = min(y1, y2), max(y1, y2)
                    lo2, hi2 = min(y3, y4), max(y3, y4)
                    ov = min(hi, hi2) - max(lo, lo2)
                else:
                    continue
                # Segments with a shared end are an intended T junction.
                # Do not report them. Examine the others in the netlist.
                if ov > 0.01 and not ({(x1, y1), (x2, y2)} & {(x3, y3), (x4, y4)}):
                    bad.append(((x1, y1, x2, y2), (x3, y3, x4, y4)))
        return bad

    def _uuid(self, name):
        return str(uuid.uuid5(uuid.NAMESPACE_URL,
                              f"xqsdr/{self.project}/{self.name}/{name}"))

    def _finalize(self):
        """Resolve reference placeholders and UUID placeholders."""
        refs = {}
        for f in self.resolvers:
            refs.update(f(self) or {})
        if refs:
            rx = re.compile("|".join(re.escape(t) for t in
                                     sorted(refs, key=len, reverse=True)))
            self.items = [rx.sub(lambda m: refs[m.group(0)], it) for it in self.items]
        left = sorted({m for it in self.items for m in REF_TOKEN.findall(it)})
        if left:
            raise SystemExit(f"{self.name}: unresolved reference placeholders {left}")
        seen, out = {}, []
        for it in self.items:
            if it.lstrip().startswith("(symbol "):
                ref = re.search(r'\(property "Reference" "([^"]*)"', it).group(1)
                unit = re.search(r'\(unit (\S+?)\)', it).group(1)
                name = f"sym/{ref}/{unit}"
            else:
                name = "item/" + it
            n = seen.get(name, 0)          # equal items: count them
            seen[name] = n + 1
            name = name if n == 0 else f"{name}#{n}"
            it = it.replace(self.UUID_MARK, self._uuid(name), 1)
            it = re.sub(r"@@PIN:(.*?)@@", lambda m: self._uuid(f"{name}/pin/{m.group(1)}"), it)
            out.append(it)
        self.items = out

    def write(self, path):
        self._finalize()
        for a, b in self.overlaps():
            print(f"  ** OVERLAPPING WIRES: {a} and {b} - {self.name}")
        seen, blocks = set(), []
        for l in self.used:
            for b in sym_defs(l):
                key = b[:80]
                if key not in seen:
                    seen.add(key); blocks.append(b)
        libs = "\n".join(blocks)
        out = f'''(kicad_sch (version {VER}) (generator "schlib") (uuid "{self._uuid('file')}")
  (paper "{self.paper}")
  (title_block
    (title "{self.title}")
    (rev "A")
    (company "{self.project}")
    (comment 1 "{self.comment}")
    (comment 2 "{self.comment2}")
    (comment 3 "{SCH_COPYRIGHT}")
    (comment 4 "{SCH_LICENSE}")
  )
  (lib_symbols
{libs}
  )
{chr(10).join(self.items)}
)
'''
        open(path, "w", encoding="utf-8").write(out)
        return path


_BALL_MAP = None


def ball_map(group):
    """Net -> FPGA ball map of one group, from BALL_MAP_PATH. None if
    there is no entry.

    Without a map, the generators assign bank pins in alphabetical order
    ("A10, A11, B2 ..."). This order has no relation to the physical
    ball positions. A bus can then cross the full board.

    The user I/O pins in one FPGA bank are interchangeable, so the
    assignment is a design choice. An external tool can make the map
    from the placed board: it projects both ends of each net onto the
    routing channel and matches them in order.

    Two passes: generate without the map, place the parts, make the
    map, then generate again. The placement comes from the floor plan,
    so one pass is sufficient.
    """
    global _BALL_MAP
    if _BALL_MAP is None:
        import json
        try:
            _BALL_MAP = json.load(open(BALL_MAP_PATH))
        except Exception:
            _BALL_MAP = {}
    return _BALL_MAP.get(group)


def map_pins(pins, nets, *groups):
    """Return (ball, net) pairs. Use the ball map if there is one, else
    the alphabetical order.

    It accepts more than one group. One bank unit often carries the
    buses of two peripherals (two ADCs, two DAC ports, two PHYs). If
    you give only one group, the second bus gets random balls from the
    alphabetical pool. The pools are disjoint.
    """
    # Always add the CLOCK group. Clocks do not belong to one bus and
    # are on different sheets. The filters below remove the entries
    # that are not on this sheet.
    m = dict(ball_map("CLOCK") or {})
    for group in groups:
        m.update(ball_map(group) or {})
    if not m:
        return list(zip(pins, nets))
    # Keep only entries where the ball AND the net belong to this unit.
    # If the ball is from another bank, one net gets two names and a
    # pin stays open (ERC: multiple_net_names + pin_not_connected).
    # If the net is not on this sheet, its ball is removed from the
    # free pool but nobody uses it, and the pool can become empty
    # (IndexError).
    pool, net_set = set(pins), set(nets)
    m = {n: p for n, p in m.items() if p in pool and n in net_set}
    free = [p for p in pins if p not in set(m.values())]
    out, i = [], 0
    for net in nets:
        if net in m:
            out.append((m[net], net))
        else:
            out.append((free[i], net))
            i += 1
    return out
