# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Reference lock: stable references for the PCB.

KiCad links a PCB footprint to its symbol by the symbol path
(/root_uuid/sheet_uuid/symbol_uuid) and by the reference. Before this
module, each build numbered the parts of a sheet in placement order and
gave each symbol a random UUID. One part added in the middle of a sheet
then changed the references of all later parts of the same prefix, and
"Update PCB from schematic" moved the placed footprints to other parts
without an error.

Each board has one lock file (<board>/ref_lock.json). It maps the
identity key of each part to its reference:

    key = (sheet, prefix, footprint, sorted net names of the pins, unit)
          + an occurrence index for equal keys (placement order)

A multi-unit part (one reference, more than one unit) is one item; its
key is the list of the keys of its units.

The value is not in the key: a value change keeps the reference. A
footprint change changes the key: the part gets a new reference and the
old reference is retired (the PCB footprint must change anyway).

Resolution of one sheet, at Sheet.write():
  1. ref="..." given by the generator (a text, not a b.ref() token):
     that reference wins and is recorded.
  2. Exact key match: the locked reference. For equal keys, an old entry
     with the same value is used first, then the occurrence order.
  3. Fuzzy rematch (a net was renamed): an unmatched old item on the
     sheet with the same prefix, footprints and units that shares at
     least half of the nets of the new item. With one candidate and one
     claimant the pair is clear; with more, the pair must be the unique
     best for each other (most shared nets, then same value). The old
     reference is used ("rematched").
  4. Else a new reference: the next number of the sheet numbering that
     is not in the lock (parts or retired) of any sheet ("new part").
  5. Old items without a match: the reference goes to "retired" and is
     never given again ("removed part").

A sheet without an entry in the lock is seeded: all parts get the
numbers of the sheet numbering in placement order (the same numbers as
before the lock existed).
"""
import fcntl, json, os, re

VERSION = 1


def _natural(ref):
    m = re.match(r"^(.*?)(\d+)$", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, -1)


def prefix_of(ref):
    return _natural(ref)[0]


class Item:
    """One reference: one part, or all units of a multi-unit part."""

    def __init__(self, token, prefix, seq, explicit=None):
        self.token = token          # placeholder text in the sheet items
        self.prefix = prefix
        self.seq = seq              # creation order (= old numbering order)
        self.explicit = explicit    # ref="..." text of the generator
        self.units = []             # [(unit, fp, nets tuple, value, lib_id)]

    def key(self):
        return tuple(sorted(((u, fp, nets) for u, fp, nets, _, _ in self.units),
                            key=lambda k: (str(k[0]), k[1], k[2])))

    def nets(self):
        return set(n for _, _, nets, _, _ in self.units for n in nets)

    def shape(self):
        """Prefix, units and footprints: what must be equal for a rematch."""
        return (self.prefix, tuple(sorted((str(u), fp) for u, fp, _, _, _ in self.units)))

    def value(self):
        return self.units[0][3] if self.units else ""


class Old:
    """One reference as stored in the lock file."""

    def __init__(self, ref):
        self.ref = ref
        self.entries = []           # dicts of the lock file
        self.occ = 0

    def key(self):
        return tuple(sorted(((e["unit"], e["fp"], tuple(e["nets"])) for e in self.entries),
                            key=lambda k: (str(k[0]), k[1], k[2])))

    def nets(self):
        return set(n for e in self.entries for n in e["nets"])

    def shape(self):
        return (prefix_of(self.ref),
                tuple(sorted((str(e["unit"]), e["fp"]) for e in self.entries)))

    def value(self):
        return self.entries[0].get("value", "") if self.entries else ""


def load(path):
    if not os.path.exists(path):
        return {"version": VERSION, "sheets": {}}
    data = json.load(open(path, encoding="utf-8"))
    if data.get("version") != VERSION:
        raise SystemExit(f"{path}: lock file version {data.get('version')}, "
                         f"this tool reads version {VERSION}")
    return data


def dump(data):
    """Deterministic, one part per line (a change is a one-line diff)."""
    out = ['{', f' "version": {VERSION},', ' "sheets": {']
    names = sorted(data["sheets"])
    for i, name in enumerate(names):
        sh = data["sheets"][name]
        parts = sorted(sh["parts"], key=lambda e: (_natural(e["ref"]), str(e["unit"])))
        retired = sorted(set(sh.get("retired", [])), key=_natural)
        out.append(f'  {json.dumps(name)}: {{')
        out.append('   "parts": [')
        for j, e in enumerate(parts):
            row = {"ref": e["ref"], "unit": e["unit"], "occ": e["occ"],
                   "fp": e["fp"], "nets": list(e["nets"]), "value": e.get("value", "")}
            out.append('    ' + json.dumps(row, ensure_ascii=False)
                       + (',' if j < len(parts) - 1 else ''))
        out.append('   ],')
        out.append('   "retired": [' + ', '.join(json.dumps(r) for r in retired) + ']')
        out.append('  }' + (',' if i < len(names) - 1 else ''))
    out += [' }', '}']
    return "\n".join(out) + "\n"


def _check_lock(data, path):
    """A reference may belong to one sheet only, and one unit only once.
    A textual merge of two branches can break this: stop, do not guess."""
    owner = {}
    for name, sh in data["sheets"].items():
        seen = set()
        for e in sh["parts"]:
            if (e["ref"], str(e["unit"])) in seen:
                raise SystemExit(f"{path}: {e['ref']} unit {e['unit']} is twice in "
                                 f"sheet {name}. Remove one line (that part then "
                                 f"gets a new number) and build again.")
            seen.add((e["ref"], str(e["unit"])))
        for r in {e["ref"] for e in sh["parts"]} | set(sh.get("retired", [])):
            if r in owner and owner[r] != name:
                raise SystemExit(f"{path}: {r} is in sheet {owner[r]} and in sheet "
                                 f"{name}. Remove one of them and build again.")
            owner[r] = name


def resolve(path, sheet_name, items, numberer, literal_refs=()):
    """Give each item a reference. Return {token: ref}.

    items: Item list in creation order.
    numberer(prefix): next reference of the sheet numbering (it advances).
    literal_refs: references written on the sheet without the lock
    (Sheet.sym called directly); new numbers do not use them."""
    lck = open(path + ".lck", "a")
    fcntl.flock(lck, fcntl.LOCK_EX)     # generators of one board can run in parallel
    try:
        data = load(path)
        _check_lock(data, path)
        out, msgs = _resolve(data, sheet_name, [i for i in items if i.units],
                             numberer, set(literal_refs), path)
        _check_lock(data, path)
        text = dump(data)
        old = open(path, encoding="utf-8").read() if os.path.exists(path) else None
        if text != old:
            tmp = path + ".tmp"
            open(tmp, "w", encoding="utf-8").write(text)
            os.replace(tmp, path)
    finally:
        fcntl.flock(lck, fcntl.LOCK_UN)
        lck.close()
    for m in msgs:
        print(f"  ref-lock {sheet_name}: {m}")
    return out


def _resolve(data, sheet_name, items, numberer, literal, path):
    sheets = data["sheets"]
    seeding = sheet_name not in sheets
    sh = sheets.setdefault(sheet_name, {"parts": [], "retired": []})
    retired = set(sh.get("retired", []))
    msgs = []

    olds = {}
    for e in sh["parts"]:
        olds.setdefault(e["ref"], Old(e["ref"])).entries.append(e)
    for o in olds.values():
        o.occ = min(e.get("occ", 0) for e in o.entries)

    # References of the other sheets: never give them here.
    elsewhere = set()
    for name, other in sheets.items():
        if name != sheet_name:
            elsewhere |= {e["ref"] for e in other["parts"]} | set(other.get("retired", []))

    got = {}                       # id(item) -> ref
    free = dict(olds)              # old items not used yet

    # 1. ref="..." of the generator wins.
    for it in items:
        if it.explicit is None:
            continue
        r = it.explicit
        if r in elsewhere:
            raise SystemExit(f"{sheet_name}: ref={r} is locked or retired on another "
                             f"sheet in {path}.")
        got[id(it)] = r
        if r in free:
            if free[r].key() != it.key():
                msgs.append(f"explicit {r} replaces its old lock entry")
            del free[r]
        if r in retired:
            retired.discard(r)
            msgs.append(f"explicit {r} was retired; it is used again")
    taken = set(got.values())

    # 2. Exact key, same value first, then occurrence order.
    by_key = {}
    for o in sorted(free.values(), key=lambda o: o.occ):
        by_key.setdefault(o.key(), []).append(o)
    pending = [it for it in items if id(it) not in got]
    for same_value in (True, False):
        for it in pending:
            if id(it) in got:
                continue
            cands = by_key.get(it.key(), [])
            for o in cands:
                if o.ref in free and o.ref not in taken and \
                        (not same_value or o.value() == it.value()):
                    got[id(it)] = o.ref
                    taken.add(o.ref)
                    del free[o.ref]
                    break

    # 3. Fuzzy rematch after a net rename. A candidate is an unmatched
    # old item with the same prefix, units and footprints that shares at
    # least half of the nets of the new item. With more than one
    # candidate (GND, NC and a supply are on most parts), the pair must be
    # the unique best for each other: score = (shared nets, same value).
    # Repeat until no pair is found: a match can make the next one unique.
    def score(it, o):
        return (len(it.nets() & o.nets()), it.value() == o.value())

    def unique_best(scored):
        if not scored:
            return None
        scored = sorted(scored, key=lambda p: p[0], reverse=True)
        if len(scored) > 1 and scored[1][0] == scored[0][0]:
            return None
        return scored[0][1]

    while True:
        pending = [it for it in items if id(it) not in got]
        cand = {}
        for it in pending:
            nets = it.nets()
            cand[id(it)] = [o for o in free.values() if o.shape() == it.shape()
                            and 2 * len(nets & o.nets()) >= len(nets)]
        claims = {}
        for it in pending:
            for o in cand[id(it)]:
                claims.setdefault(o.ref, []).append(it)
        pairs = []
        for it in pending:
            o = unique_best([(score(it, o), o) for o in cand[id(it)]])
            if o is not None and unique_best(
                    [(score(c, o), c) for c in claims[o.ref]]) is it:
                pairs.append((it, o))
        if not pairs:
            break
        for it, o in pairs:
            got[id(it)] = o.ref
            taken.add(o.ref)
            del free[o.ref]
            gone, new = sorted(o.nets() - it.nets()), sorted(it.nets() - o.nets())
            msgs.append(f"rematched {o.ref} ({it.units[0][4]} {it.value()}; "
                        f"nets {' '.join(gone)} -> {' '.join(new)})")

    # 4. New references: the sheet numbering, skip every number that was used.
    used = taken | set(olds) | retired | elsewhere | literal
    n_new = 0
    for it in sorted(items, key=lambda i: i.seq):
        if id(it) in got:
            continue
        while True:
            r = numberer(it.prefix)
            if r not in used:
                break
        used.add(r)
        got[id(it)] = r
        n_new += 1
        if not seeding:
            msgs.append(f"new part {r} ({it.units[0][4]} {it.value()}, "
                        f"{it.units[0][1]}, nets {' '.join(sorted(it.nets()))})")

    # 5. Old items without a part: retire the reference.
    explicit_keys = {it.key(): it.explicit for it in items if it.explicit}
    for r in sorted(free, key=_natural):
        retired.add(r)
        if free[r].key() in explicit_keys:
            msgs.append(f"renumbered {r} -> {explicit_keys[free[r].key()]} "
                        f"(explicit ref; {r} retired)")
        else:
            msgs.append(f"removed part {r} (reference retired)")

    # Duplicates on this sheet (two items with one reference).
    seen = {}
    for it in items:
        r = got[id(it)]
        if r in seen:
            raise SystemExit(f"{sheet_name}: reference {r} is given to two parts "
                             f"({seen[r]} and {it.units[0][4]})")
        seen[r] = it.units[0][4]
        if r in literal:
            raise SystemExit(f"{sheet_name}: reference {r} is also written directly "
                             f"with Sheet.sym()")

    # Write the sheet entry: occurrence index = placement order of equal keys.
    occ, parts = {}, []
    for it in sorted(items, key=lambda i: i.seq):
        k = it.key()
        n = occ.get(k, 0)
        occ[k] = n + 1
        for u, fp, nets, value, _ in it.units:
            parts.append({"ref": got[id(it)], "unit": u, "occ": n, "fp": fp,
                          "nets": list(nets), "value": value})
    sh["parts"] = parts
    sh["retired"] = sorted(retired, key=_natural)
    if seeding:
        msgs.append(f"seeded {n_new} references (new sheet in the lock)")
    return {it.token: got[id(it)] for it in items}, msgs
