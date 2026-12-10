#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""
Generate the KiCad project skeleton of one board: root schematic,
hierarchical sheets and library tables.

A board build script calls main() with its own sheet list:

    import mkproject
    SHEETS = [("01_power", "Power", "USB-C, DC input, regulators"), ...]
    mkproject.main(board_dir, "xqsdr_main", SHEETS)

Command line (sheet list in a JSON file: [[name, title, desc], ...]):

    python3 mkproject.py BOARD_DIR PROJECT SHEETS.json

Check:  kicad-cli sch erc BOARD_DIR/PROJECT.kicad_sch -o erc.rpt
Open:   kicad BOARD_DIR/PROJECT.kicad_pro
"""
import json, os, uuid, sys
# The copyright text comes from one source: copyright.py in this
# directory. The generator writes the schematic files again on each
# run, so the text goes into the generator output, not into the file.
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from copyright import SCH_COPYRIGHT, SCH_LICENSE  # noqa: E402


VER = 20260306          # file version that KiCad 10.0.5 writes
LIB_NAME = "xqsdr"      # project symbol and footprint library (hardware/lib)

SHEET_UUIDS = {}
ROOT_UUID = ""


def u():
    return str(uuid.uuid4())


def root(project, sheets, title=None):
    global ROOT_UUID
    # Deterministic UUIDs: the same project gives the same root and sheet
    # UUIDs on each build, so parallel or repeated builds agree.
    ROOT_UUID = str(uuid.uuid5(uuid.NAMESPACE_URL, 'xqsdr/' + project))
    parts = [
        f'(kicad_sch (version {VER}) (generator "mkproject") (uuid "{ROOT_UUID}")',
        '  (paper "A3")',
        '  (title_block',
        f'    (title "{title or project}")',
        '    (rev "A")',
        f'    (company "{project}")',
        f'    (comment 3 "{SCH_COPYRIGHT}")',
        f'    (comment 4 "{SCH_LICENSE}")',
        '  )',
        '  (lib_symbols)',
    ]
    # Hierarchical sheet boxes in 2 columns. The UUIDs go into
    # sheet_uuids.json; the sheet generators use them in the symbol
    # instance path.
    for i, (name, stitle, desc) in enumerate(sheets):
        su = str(uuid.uuid5(uuid.NAMESPACE_URL, f'xqsdr/{project}/{name}')); SHEET_UUIDS[name] = su
        col, row = i % 2, i // 2
        x = 30.0 + col * 120.0
        y = 30.0 + row * 40.0
        parts += [
            f'  (sheet (at {x} {y}) (size 90 26)',
            '    (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)',
            '    (fields_autoplaced yes)',
            '    (stroke (width 0.1524) (type solid))',
            '    (fill (color 0 0 0 0))',
            f'    (uuid "{su}")',
            f'    (property "Sheetname" "{stitle}" (at {x} {y-0.7} 0)',
            '      (show_name no) (do_not_autoplace no)',
            '      (effects (font (size 1.27 1.27)) (justify left bottom)))',
            f'    (property "Sheetfile" "{name}.kicad_sch" (at {x} {y+26.9} 0)',
            '      (show_name no) (do_not_autoplace no)',
            '      (effects (font (size 1.27 1.27)) (justify left top)))',
            # Path: the root UUID is the prefix, and each sheet has its
            # own page number. With "/" or with one page number for all
            # sheets, KiCad repairs the file when it opens it.
            '    (instances (project "' + project + '"',
            f'      (path "/{ROOT_UUID}" (page "{i + 2}"))))',
            '  )',
        ]
    parts += [
        '  (sheet_instances',
        '    (path "/" (page "1"))',
        '  )',
        ')',
    ]
    return "\n".join(parts) + "\n"


def blank(project, name, title, desc, page):
    return f'''(kicad_sch (version {VER}) (generator "mkproject") (uuid "{u()}")
  (paper "A3")
  (title_block
    (title "{title}")
    (rev "A")
    (company "{project}")
    (comment 1 "{desc}")
    (comment 3 "{SCH_COPYRIGHT}")
    (comment 4 "{SCH_LICENSE}")
  )
  (lib_symbols)
  (text "{title}\\n\\n{desc}" (at 30 40 0)
    (effects (font (size 2 2)) (justify left top)))
)
'''


def main(out_dir, project, sheets, title=None, lib_name=LIB_NAME):
    """Write the project files of one board into out_dir.

    project: project name, for example "xqsdr_main".
    sheets:  list of (file_name, title, description).
    lib_name: name of the library in hardware/lib (relative to out_dir:
              ../lib/<lib_name>.kicad_sym and ../lib/<lib_name>.pretty).
    A sheet that a generator has filled (its file contains "schlib" in
    the first 200 characters) is not replaced."""
    global SHEET_UUIDS
    SHEET_UUIDS = {}
    open(os.path.join(out_dir, f"{project}.kicad_sch"), "w").write(
        root(project, sheets, title))
    SHEET_UUIDS["__root__"] = ROOT_UUID
    json.dump(SHEET_UUIDS, open(os.path.join(out_dir, "sheet_uuids.json"), "w"),
              indent=1)
    for i, (name, stitle, desc) in enumerate(sheets):
        fn = os.path.join(out_dir, f"{name}.kicad_sch")
        # Replace only a missing sheet or a blank one. Do not test for the
        # "schlib" generator tag: build.sh runs "kicad-cli sch upgrade", which
        # changes the tag of a filled sheet to "eeschema". The next build then
        # replaced the filled sheet with a blank one (found 2026-12-10).
        if os.path.exists(fn) and 'generator "mkproject"' not in \
                open(fn, encoding="utf-8").read()[:300]:
            continue     # do not replace a filled sheet
        open(fn, "w").write(blank(project, name, stitle, desc, i + 2))

    pro = {
        "meta": {"filename": f"{project}.kicad_pro", "version": 1},
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
        "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
        "sheets": [], "text_variables": {},
    }
    # Write the project file only when it is missing. It holds the board
    # design rules, net classes and stackup settings after the PCB work
    # starts; a rewrite on each build deletes them.
    pro_fn = os.path.join(out_dir, f"{project}.kicad_pro")
    if not os.path.exists(pro_fn):
        open(pro_fn, "w").write(json.dumps(pro, indent=2))

    open(os.path.join(out_dir, "sym-lib-table"), "w").write(
        '(sym_lib_table\n  (version 7)\n'
        f'  (lib (name "{lib_name}")(type "KiCad")'
        f'(uri "${{KIPRJMOD}}/../lib/{lib_name}.kicad_sym")(options "")'
        '(descr "project symbols"))\n)\n')
    open(os.path.join(out_dir, "fp-lib-table"), "w").write(
        '(fp_lib_table\n  (version 7)\n'
        f'  (lib (name "{lib_name}")(type "KiCad")'
        f'(uri "${{KIPRJMOD}}/../lib/{lib_name}.pretty")(options "")'
        '(descr "project footprints"))\n)\n')
    print(f"{len(sheets)} sheets + root + library tables written")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2],
         [tuple(s) for s in json.load(open(sys.argv[3], encoding="utf-8"))])
