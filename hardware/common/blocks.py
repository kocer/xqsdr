# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Netlist-driven drawing helpers on top of schlib.Sheet.

Each connection is a global label with the net name. The net names come from
hardware/CONNECTIONS.md. A generator states the circuit as nets and parts.
These helpers place the parts on a grid and draw the labels.

Rules:
- Each IC pin must have a net, "NC" (no-connect flag) or "GND".
- An unknown pin number or a missing pin raises an error. Thus a generator
  cannot forget a pin.
- References are numbered per sheet: sheet 02 gives R201, C201, U201 ...
"""
import schlib
from schlib import pins

GROUND_NETS = {"GND"}

FP_R = "Resistor_SMD:R_0402_1005Metric"
FP_C = "Capacitor_SMD:C_0402_1005Metric"
FP_C0603 = "Capacitor_SMD:C_0603_1608Metric"
FP_C0805 = "Capacitor_SMD:C_0805_2012Metric"
FP_C1206 = "Capacitor_SMD:C_1206_3216Metric"
FP_L0603 = "Inductor_SMD:L_0603_1608Metric"
FP_L0805 = "Inductor_SMD:L_0805_2012Metric"
FP_L1008 = "xqsdr:L_1008_2520Metric_Murata_LQW2UA"

# Connectors that are fitted by hand after JLC assembly (no LCSC code):
# footprint regex -> MPN. Board.ic() adds "Assembly" = "hand" and the MPN
# when the part has no LCSC code (only with Board.auto_parts).
HAND_FIT = {
    r"^Connector_Coaxial:SMA_Amphenol_132289_EdgeMount$": "132289",   # Amphenol RF
    r"^Connector_PinHeader_2\.54mm:PinHeader_1x(\d\d)_P2\.54mm_Vertical$":
        "613{0}11121",                 # Wuerth WR-PHD, {0} = pins (61300611121 = 1x6)
}


class Board:
    """Reference counter and placement cursor for one sheet."""

    def __init__(self, sheet, number):
        self.s = sheet
        self.n = number
        self.count = {}
        self.x, self.y = 25.4, 38.1
        self.col_w = 0.0
        self.parts = []          # (ref, lib_id, value, fields) for the BOM check
        # True: two() fills a missing LCSC/MPN of R, C, L and FB from
        # passives.py (value, package, voltage of the nets). A board sets
        # it in its sheet() function.
        self.auto_parts = False

    def ref(self, prefix):
        k = self.count.get(prefix, 0) + 1
        self.count[prefix] = k
        return f"{prefix}{self.n * 100 + k}"

    # ------------------------------------------------------------------
    def _next(self, w, h):
        """Return a free position for a part of size w x h (mm)."""
        if self.y + h > 260:
            self.x += self.col_w + 20.32
            self.y = 38.1
            self.col_w = 0.0
        x, y = self.x + w / 2, self.y + h / 2
        self.y += h + 7.62
        self.col_w = max(self.col_w, w)
        return x, y

    def ic(self, lib_id, value, netmap, fp="", prefix="U", unit=1, fields=None,
           ref=None, dnp=False, sim=True):
        """Place one unit of a symbol and label every pin of that unit."""
        allp = pins(lib_id)
        if unit is not None:
            try:
                unit_set = set(schlib.unit_pins(lib_id, unit))
            except KeyError:
                unit_set = set(allp)
        else:
            unit_set = set(allp)
        missing = sorted(unit_set - set(netmap), key=lambda v: (len(v), v))
        extra = sorted(set(netmap) - set(allp))
        if missing or extra:
            raise SystemExit(f"{lib_id} unit {unit}: pins without net {missing}, "
                             f"unknown pins {extra}")
        xs = [p[0] for k, p in allp.items() if k in unit_set]
        ys = [p[1] for k, p in allp.items() if k in unit_set]
        w = max(xs) - min(xs) + 30.48
        h = max(ys) - min(ys) + 15.24
        x, y = self._next(w, h)
        r = ref or self.ref(prefix)
        # A test point is a copper pad, not a part: not in the BOM.
        in_bom = not (self.auto_parts and lib_id.startswith("Connector:TestPoint"))
        if self.auto_parts and not (fields or {}).get("LCSC"):
            import re
            for rx, mpn in HAND_FIT.items():
                m = re.match(rx, fp or "")
                if m:
                    n = f"{int(m.group(1)):03d}" if m.groups() else ""
                    fields = {**(fields or {}), "MPN": mpn.format(n), "Assembly": "hand"}
        self.s.sym(lib_id, r, value, x, y, fp=fp, unit=unit, fields=fields,
                   dnp=dnp, sim=sim, in_bom=in_bom)
        for num in sorted(unit_set):
            net = netmap[num]
            if net == "NC":
                px, py = schlib.pin_xy(lib_id, num, x, y)
                self.s.nc(px, py)
            elif net in GROUND_NETS:
                self.s.pin_power(lib_id, num, x, y, 0, "GND")
            else:
                self.s.pin_label(lib_id, num, x, y, 0, net)
        self.parts.append((r, lib_id, value, fields or {}))
        return r

    def two(self, kind, value, n1, n2, fp=None, fields=None, ref=None, dnp=False,
            lib_id=None):
        """Place a two-terminal part (R, C, L, D, FB) between n1 and n2."""
        lib = lib_id or {"R": "Device:R", "C": "Device:C", "L": "Device:L",
                         "FB": "Device:FerriteBead", "D": "Device:D"}[kind]
        prefix = {"FB": "FB"}.get(kind, kind)
        fpd = fp or {"R": FP_R, "C": FP_C, "L": FP_L0603, "FB": "Inductor_SMD:L_0402_1005Metric",
                     "D": "Diode_SMD:D_SOD-323"}[kind]
        if (self.auto_parts and kind in ("R", "C", "L", "FB") and lib_id is None
                and not (fields or {}).get("LCSC")):
            import passives
            got = passives.pick(kind, value, fpd, nets=(n1, n2))
            if got:
                # the code first, then the other fields (for example Sim.*)
                fields = {**got, **{k: v for k, v in (fields or {}).items()
                                    if k not in ("LCSC", "MPN")}}
        x, y = self._next(7.62, 15.24)
        r = ref or self.ref(prefix)
        self.s.sym(lib, r, value, x, y, rot=0, fp=fpd, fields=fields, dnp=dnp)
        p = pins(lib)
        nums = sorted(p, key=lambda v: (len(v), v))
        for num, net in zip(nums, (n1, n2)):
            if net in GROUND_NETS:
                self.s.pin_power(lib, num, x, y, 0, "GND")
            elif net == "NC":
                px, py = schlib.pin_xy(lib, num, x, y)
                self.s.nc(px, py)
            else:
                self.s.pin_label(lib, num, x, y, 0, net)
        self.parts.append((r, lib, value, fields or {}))
        return r

    def decouple(self, rail, values):
        """One capacitor per value between rail and GND."""
        refs = []
        for v in values:
            fp = FP_C0805 if v.endswith("u") and float(v[:-1]) >= 10 else (
                FP_C0603 if v.endswith("u") and float(v[:-1]) >= 1 else FP_C)
            refs.append(self.two("C", v + ("F" if v[-1] in "unp" else ""), rail, "GND", fp=fp))
        return refs

    def note(self, text):
        x, y = self._next(60, 10)
        self.s.text(text, x - 30, y - 5, size=1.27)
