# kicad_live

Live placement on a board that is open in KiCad 10 pcbnew, through the
KiCad IPC API (`kicad-python`, module `kipy`).

## Setup

1. KiCad: Preferences > Plugins > Enable KiCad API (or set
   `"api": {"enable_server": true}` in `kicad_common.json` while KiCad is
   closed).
2. Python environment:

       python3 -m venv VENV
       VENV/bin/pip install kicad-python==0.9.3 mcp

3. MCP client (example for Claude Code):

       claude mcp add kicad-live -- VENV/bin/python tools/kicad_live/mcp_server.py

## Use

Open the board in pcbnew first. Every `place`, `move_by` and `arrange`
call is one undo step in pcbnew, so Ctrl+Z reverts it.

Command line (same functions):

    VENV/bin/python tools/kicad_live/kicad_live.py status
    VENV/bin/python tools/kicad_live/kicad_live.py list '^U'
    VENV/bin/python tools/kicad_live/kicad_live.py place U301 40 30 90 F
    VENV/bin/python tools/kicad_live/kicad_live.py selection
    VENV/bin/python tools/kicad_live/kicad_live.py conn U301
    VENV/bin/python tools/kicad_live/kicad_live.py overlaps
    VENV/bin/python tools/kicad_live/kicad_live.py hpwl '^[RCLU]3'
    VENV/bin/python tools/kicad_live/kicad_live.py render 0 0 60 40 /tmp/view.png

Units: mm and degrees, board coordinates (y down).

## Work rule for two people on one board

- The person who moves a block selects nothing else during the move.
- Locked footprints (`lock: true`) are the agreed positions; the tool
  moves a locked footprint only when the call names it.
- Save often; the tool does not save unless `save` or `render` is called.
