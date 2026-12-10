#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP server (stdio) for live placement in KiCad 10 pcbnew.

Register (example):
    claude mcp add kicad-live -- VENV/bin/python PATH/mcp_server.py

pcbnew must be open with the board, and the KiCad API server enabled.
Lengths in mm, angles in degrees, board coordinates (y down).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mcp.server.mcpserver import MCPServer  # noqa: E402

import kicad_live as kl  # noqa: E402

mcp = MCPServer("kicad-live")


@mcp.tool()
def status() -> dict:
    """KiCad version, open board name, footprint count, copper layers."""
    return kl.status()


@mcp.tool()
def list_footprints(pattern: str = "", sheet: str = "", with_bbox: bool = False,
                    limit: int = 400) -> list:
    """List footprints: ref, value, x, y, rot, side, locked, sheet name.
    pattern: regex on the reference (e.g. '^R3'); sheet: regex on the
    schematic sheet name. with_bbox adds [x0, y0, x1, y1]."""
    return kl.list_footprints(pattern or None, sheet or None, with_bbox, limit)


@mcp.tool()
def place(items: list[dict]) -> dict:
    """Move footprints in one undo step. items: [{"ref": "U301", "x": 10.0,
    "y": 20.0, "rot": 90 (optional), "side": "F"|"B" (optional),
    "lock": true|false (optional)}]."""
    return kl.place(items)


@mcp.tool()
def move_by(refs: list[str], dx: float, dy: float) -> dict:
    """Move the given footprints by dx, dy (mm), one undo step."""
    return kl.move_by(refs, dx, dy)


@mcp.tool()
def arrange(refs: list[str], x0: float, y0: float, cols: int, pitch_x: float,
            pitch_y: float, rot: float | None = None, side: str = "") -> dict:
    """Put footprints on a grid that starts at x0, y0 (row by row)."""
    return kl.arrange(refs, x0, y0, cols, pitch_x, pitch_y, rot, side or None)


@mcp.tool()
def selection() -> list:
    """Footprints that the user selected in pcbnew."""
    return kl.selection()


@mcp.tool()
def select(refs: list[str]) -> dict:
    """Select (highlight) these footprints in pcbnew."""
    return kl.select(refs)


@mcp.tool()
def connections(ref: str) -> dict:
    """Per pad of a footprint: net name and the other footprints on that
    net (left empty for GND, rails and nets with many pins)."""
    return kl.connections(ref)


@mcp.tool()
def hpwl(pattern: str = "") -> dict:
    """Half-perimeter wire length of the signal nets of the matching
    footprints, with the 15 longest nets. A placement quality number."""
    return kl.hpwl(pattern or None)


@mcp.tool()
def overlaps(pattern: str = "", gap: float = 0.0) -> dict:
    """Pairs of footprints on the same side whose bounding boxes overlap
    (or are closer than gap mm)."""
    return kl.overlaps(pattern or None, gap)


@mcp.tool()
def render(x0: float, y0: float, x1: float, y1: float, out_png: str,
           layers: str = "F.Cu,F.Courtyard,F.Fab,F.Silkscreen,User.1,Edge.Cuts",
           px_per_mm: float = 12) -> dict:
    """Save the board and write a PNG of the window (board mm) to out_png."""
    return kl.render(x0, y0, x1, y1, out_png, layers, px_per_mm)


@mcp.tool()
def save() -> dict:
    """Save the board in pcbnew."""
    return kl.save()


@mcp.tool()
def refill_zones() -> dict:
    """Refill all copper zones."""
    return kl.refill_zones()


if __name__ == "__main__":
    mcp.run()
