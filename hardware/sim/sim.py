#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Simulation harness: the KiCad schematic itself is the circuit.

Flow:
  1. kicad-cli exports the SPICE netlist of the complete board.
  2. fix(): small corrections that ngspice needs (0 ohm parts, unmodelled
     parts are reported, not silently removed).
  3. A test bench adds sources, loads and analysis commands. A bench refers
     to nets by their schematic names.
  4. ngspice runs in batch mode. Lines of the form "name = value" from .meas
     statements are parsed into a dict.
  5. check() compares the results with limits and returns PASS/FAIL lines.

A block simulation and the complete-board simulation use the same netlist.
A block bench only drives and probes the nets of its block. Parts of other
blocks stay in the circuit, so loading between blocks is included.

Usage from a bench script:
    import sim
    cir = sim.netlist("main")                      # hardware/main
    res = sim.run(cir, BENCH, "clock_ldo")
    sim.check(res, {"v_1v8": (1.75, 1.85)})
"""
import os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(HERE)
OUT = os.path.join(HERE, "out")

BOARDS = {"main": ("main", "xqsdr_main"), "pa": ("pa", "xqsdr_pa")}



def netlist(board):
    """Export the SPICE netlist of one board and return its text."""
    d, proj = BOARDS[board]
    os.makedirs(OUT, exist_ok=True)
    # One file per process: benches run in parallel (up to 4 workers), and
    # a shared path lets one bench read a file that another one is writing.
    tmp = os.path.join(OUT, f"{proj}.{os.getpid()}.cir")
    r = subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "spice",
                        os.path.join(HW, d, f"{proj}.kicad_sch"), "-o", tmp],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise SystemExit(r.stdout + r.stderr)
    text = open(tmp).read()
    os.replace(tmp, os.path.join(OUT, f"{proj}.cir"))     # last export, for reading
    return fix(text, board)


def fix(text, board=""):
    """Prepare the exported netlist for ngspice."""
    out, unmodelled = [], []
    for line in text.splitlines():
        t = line.strip()
        # Placeholder line of a part without a simulation model: "U201 __U201".
        m = re.match(r"^([A-Z]+\d+)\s+__\1$", t)
        if m:
            unmodelled.append(m.group(1))
            out.append("* no model: " + t)
            continue
        # 0 ohm links: ngspice needs a non-zero resistance.
        m = re.match(r"^(R\S+)\s+(\S+)\s+(\S+)\s+0$", t)
        if m:
            out.append(f"{m.group(1)} {m.group(2)} {m.group(3)} 1m")
            continue
        if t.startswith(".end") and not t.startswith(".ends"):
            continue
        out.append(line)
    if unmodelled:
        out.insert(1, "* parts without a simulation model: " + " ".join(sorted(unmodelled)))
    return "\n".join(out) + "\n", sorted(unmodelled)


def driven_nets(text):
    """Nets driven by a regulator model: the node on the pin named OUT.

    Rule for model authors: the output pin of a regulator subcircuit is
    called OUT (see GENERATORS.md)."""
    import glob
    pins = {}
    for lib in glob.glob(os.path.join(HERE, "models", "*.lib")):
        for m in re.finditer(r"^\.subckt\s+(\S+)\s+([^\n]*)", open(lib).read(), re.M | re.I):
            names = [t for t in m.group(2).split() if "=" not in t and t.upper() != "PARAMS:"]
            pins[m.group(1).upper()] = [n.upper() for n in names]
    out, sw = set(), set()
    for line in text.splitlines():
        if not line.startswith("X"):
            continue
        toks = [t for t in line.split() if "=" not in t]
        model = toks[-1].upper()
        nodes = toks[1:-1]
        for pn, node in zip(pins.get(model, []), nodes):
            if pn == "OUT":
                out.add(node.upper())
            elif pn == "SW":
                sw.add(node.upper())
    # A buck model drives its rail through the external inductor: the net
    # on the other side of an inductor at a SW pin is also driven.
    for line in text.splitlines():
        toks = line.split()
        if len(toks) >= 4 and toks[0][:1].upper() == "L":
            a, b = toks[1].upper(), toks[2].upper()
            if a in sw:
                out.add(b)
            elif b in sw:
                out.add(a)
    return out


def stub_rails(text, rails, powered=True):
    """Ideal sources for rails that no regulator model drives yet.

    powered=False: the bench does not supply the board input (PWR_DCIN_RAW
    or VBUS, sheet 01). Then every regulator model is off (no input) and
    each requested rail gets a stub, also a rail that a regulator drives.
    A short bench (microseconds) cannot wait for the power-up sequence."""
    drv = driven_nets(text) if powered else set()
    lines = []
    for net, v in rails.items():
        if net.upper() not in drv:
            lines.append(f"Vstub_{net} {net} 0 dc {v}")
    return "\n".join(lines)


BODY_MODELS = ("TPS7A20", "TLV757P", "LP5907")
BUCK_MODELS = ("TPS62A02", "TPS62933")
BYPASS_DIODES = ("D1N5819WS",)


def body_off(text, stubbed):
    """BODY=0 on each LDO instance (BODY_MODELS) whose OUT net is replaced by
    an ideal stub source: the body diode of the model would otherwise feed
    the unpowered input from the stub (models/power.lib, TPS7A20 header).
    The OUT-to-IN bypass Schottky of such an LDO (BYPASS_DIODES) is opened
    for the same reason. A bench with a powered board input has no stubs on
    regulator outputs, so nothing changes there."""
    if not stubbed:
        return text
    pins = {}
    import glob
    for lib in glob.glob(os.path.join(HERE, "models", "*.lib")):
        for m in re.finditer(r"^\.subckt\s+(\S+)\s+([^\n]*)", open(lib).read(), re.M | re.I):
            names = [t for t in m.group(2).split() if "=" not in t and t.upper() != "PARAMS:"]
            pins[m.group(1).upper()] = [n.upper() for n in names]
    # buck rails: the nets behind the inductor at a SW pin, also through
    # 0 ohm links (1 mohm after fix(); BRINGUP.md M8 links at the bucks)
    adj = {}
    for line in text.splitlines():
        t = line.split()
        if len(t) < 4:
            continue
        k = t[0][:1].upper()
        link = k == "R" and re.match(r"^(0|1m|0\.001)$", t[3], re.I)
        if k == "L" or link:
            adj.setdefault(t[1].upper(), set()).add(t[2].upper())
            adj.setdefault(t[2].upper(), set()).add(t[1].upper())

    lpair = {}
    for sw in adj:
        seen, todo = set(), [sw]
        while todo:
            n = todo.pop()
            for m in adj.get(n, ()):
                if m not in seen and m != sw:
                    seen.add(m)
                    todo.append(m)
        lpair[sw] = seen
    out = []
    for line in text.splitlines():
        if line.startswith("X"):
            toks = line.split()
            plain = [t for t in toks if "=" not in t]
            model = plain[-1].upper()
            nodes = [n.upper() for n in plain[1:-1]]
            port = dict(zip(pins.get(model, []), nodes))
            if model in BUCK_MODELS and lpair.get(port.get("SW"), set()) & stubbed:
                line = " ".join(t for t in toks if not t.upper().startswith("BODY=")) + " BODY=0"
            elif model in BODY_MODELS and port.get("OUT") in stubbed:
                line = " ".join(t for t in toks if not t.upper().startswith("BODY=")) + " BODY=0"
            # the reverse-current bypass Schottky of such an LDO (anode at
            # the stubbed output, cathode at the unpowered input): open
            elif model in BYPASS_DIODES and port.get("A") in stubbed \
                    and port.get("K") not in stubbed:
                line = "* stubbed output, bypass diode open: " + line
        out.append(line)
    return "\n".join(out) + "\n"


def run(cir, bench, name, timeout=600, rails=None, clocks=True):
    """Run ngspice on the netlist plus bench lines. Return {meas: value}.

    rails: {net: volts}. Each rail without a regulator model gets an ideal
    source (block benches before the power sheet exists)."""
    text, _ = cir if isinstance(cir, tuple) else (cir, [])
    if rails:
        powered = bool(re.search(r"^\s*V\S*\s+(PWR_DCIN_RAW|VBUS)\s", bench, re.I | re.M))
        stubs = stub_rails(text, rails, powered)
        bench = stubs + "\n" + bench
        text = body_off(text, {m.group(1).upper() for m in
                               re.finditer(r"^Vstub_\S+\s+(\S+)\s", stubs, re.M)})
    os.makedirs(OUT, exist_ok=True)
    deck = os.path.join(OUT, f"{name}.cir")
    with open(deck, "w") as f:
        f.write(text)
        f.write("\n* ---- bench: " + name + "\n")
        # Floating nodes of unmodelled parts would make the matrix singular.
        # 1e12 ohm to ground on each node has no effect on the results.
        f.write(".option rshunt=1e12\n")
        # Free-running oscillator models (clock.lib) multiply their AC part by
        # clk_en. A bench that does not need the clocks sets clocks=False:
        # the 160 MHz source otherwise forces sub-ns steps in every transient.
        f.write(f".param clk_en={1 if clocks else 0}\n")
        f.write(bench.strip() + "\n.end\n")
    log = os.path.join(OUT, f"{name}.log")
    r = subprocess.run(["ngspice", "-b", deck, "-o", log], capture_output=True,
                       text=True, timeout=timeout)
    res = {}
    for line in open(log, errors="replace"):
        m = re.match(r"^\s*([A-Za-z_][\w]*)\s*=\s*([-+0-9.eE]+)", line)
        if m:
            try:
                res[m.group(1).lower()] = float(m.group(2))
            except ValueError:
                pass
    lines = list(open(log, errors="replace"))
    errs = [l.strip() for l in lines
            if re.search(r"error|fatal|timestep too small|source stepping failed", l, re.I)]
    # "source stepping failed" comes after "gmin stepping failed": the DC
    # operating point did not converge and the printed values are not a
    # solution (seen in bench_pa_power, reverse polarity, 2026-12-10).
    # In a .tran, ngspice then runs the transient operating point; when the
    # log says it finished successfully, the initial solution is valid and
    # the stepping warning is not an error (bench_wb_rx bt_load, review
    # round 3, 2026-12-10).
    if any("Transient op finished successfully" in l for l in lines):
        errs = [e for e in errs if "stepping failed" not in e]
    res["_errors"] = errs
    res["_log"] = log
    return res


def check(res, limits, title=""):
    """limits: {meas: (low, high)}. Print one line per item. Return True if all pass."""
    ok = True
    if title:
        print(f"== {title}")
    if res.get("_errors"):
        print("   ngspice errors:", *res["_errors"][:5], sep="\n     ")
        ok = False
    for k, (lo, hi) in limits.items():
        v = res.get(k.lower())
        good = v is not None and (lo is None or v >= lo) and (hi is None or v <= hi)
        ok &= good
        print(f"   {'PASS' if good else 'FAIL'}  {k:28s} = {v!s:>14}   limits [{lo}, {hi}]")
    return ok


if __name__ == "__main__":
    board = sys.argv[1] if len(sys.argv) > 1 else "main"
    text, unmod = netlist(board)
    print(f"{board}: {len(text.splitlines())} lines, {len(unmod)} parts without model")
    if unmod:
        print("  ", " ".join(unmod))
