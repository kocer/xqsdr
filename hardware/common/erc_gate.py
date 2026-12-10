#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Use ERC as a gate, not as a report that nobody reads.

    python3 erc_gate.py BOARD.kicad_sch [BOARD2.kicad_sch ...]

A build script that prints the ERC result but ignores it lets errors
stay in the repository. This script runs `kicad-cli sch erc` on each
root schematic and counts each violation by rule. One violation that
is not a known exception closes the gate (exit code 1).

Keep the exception list empty. If you add an exception, write the
reason and the tool that measures that risk.
"""
import os
import re
import subprocess
import sys
import tempfile

# (project, rule) -> reason. project = schematic file name without
# extension. An empty list is good news.
EXCEPTIONS = {}


def check_board(sch):
    proj = os.path.splitext(os.path.basename(sch))[0]
    rpt = os.path.join(tempfile.gettempdir(), "erc_gate_%s.rpt" % proj)
    if os.path.exists(rpt):
        os.remove(rpt)                     # do not read an old report
    r = subprocess.run(["kicad-cli", "sch", "erc", sch, "-o", rpt],
                       capture_output=True, text=True)
    print("=" * 70)
    print("BOARD %s - ERC" % proj)
    if not os.path.exists(rpt):
        print("  !! CHECK FAILED: no report")
        print("     %s" % (r.stderr or r.stdout).strip()[:300])
        return 1
    t = open(rpt, encoding="utf-8", errors="replace").read()
    # "[rule]: description\n    ; severity"
    violations = re.findall(r"^\[([a-z_]+)\]:([^\n]*)\n\s*;\s*(\w+)", t, re.M)
    if not violations:
        # If the report format changed, do not report "clean".
        if re.search(r"^\[", t, re.M):
            print("  !! CHECK FAILED: the report has '[rule]' lines "
                  "but they cannot be parsed")
            return 1
        print("  no violations")
        return 0
    count = {}
    for rule, _desc, sev in violations:
        count[(rule, sev)] = count.get((rule, sev), 0) + 1
    bad = 0
    for (rule, sev), n in sorted(count.items()):
        reason = EXCEPTIONS.get((proj, rule))
        mark = "   " if reason else " !!"
        print("%s %-28s %-8s %d%s"
              % (mark, rule, sev, n,
                 "  EXCEPTION: " + reason if reason else ""))
        if not reason:
            bad += n
    if bad:
        print("  details: %s" % rpt)
    return bad


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    n = sum(check_board(x) for x in sys.argv[1:])
    print("\n" + "=" * 70)
    if n:
        print("RESULT: %d ERC violations without a reason" % n)
        sys.exit(1)
    print("RESULT: ERC clean on all boards")
