#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""
Single source of the copyright and licence text.

The generators write every schematic file again on each run. A line
that you add by hand to a generated .kicad_sch file is lost on the next
run. Thus the generators read the text from this file and write it into
their output.

To change the holder or a licence, change this file only.
"""

YEAR = "2026"
HOLDER = "kocer (github.com/kocer)"

COPYRIGHT = f"Copyright (c) {YEAR} {HOLDER}"

# Hardware: schematics, layouts and the scripts that generate them.
LICENSE_HW = "CERN-OHL-S-2.0"
# HDL and tool software.
LICENSE_SW = "GPL-3.0-only"
# Documentation.
LICENSE_DOC = "CERN-OHL-S-2.0"

# The two lines that go into the schematic title_block.
SCH_COPYRIGHT = f"{COPYRIGHT} - licence {LICENSE_HW}"
SCH_LICENSE = (f"Hardware {LICENSE_HW} | HDL and software {LICENSE_SW} | "
               f"documentation {LICENSE_DOC}")


def spdx(license_id, comment="//"):
    """Return the two-line SPDX header for a source file."""
    return (f"{comment} SPDX-FileCopyrightText: {COPYRIGHT}\n"
            f"{comment} SPDX-License-Identifier: {license_id}\n")
