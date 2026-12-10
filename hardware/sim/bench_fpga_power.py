#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench for sheet 09 (FPGA supplies).

The bench puts a 0 V ammeter in series with each supply port of the ECP5
model (XU901), so it measures the FPGA current of each rail even when other
sheets load the same rail.

Checks (Lattice FPGA-TN-02038 v2.1, FPGA-DS-02012 v3.4):
- VCCAUX at the FPGA after the ferrite bead: 2.5 V +-5 % (checklist 1.3)
  and the bead drop (ESR x I) below 1 % of the rail (checklist 3.2).
- Core and VCCAUX current: at least the static figure of Table 3.8,
  at most the estimate in digital.lib + margin.
- VCCIO currents per bank (model estimates, see digital.lib).
- FPGA power: below 1.0 W (DECISIONS 5: 3-3.5 W for the complete board).
- Power-on reset: without VCCAUX the device stays unconfigured, only the
  static core current flows (TN-02038 section 2).

The dynamic figures are estimates until a Lattice Power Calculator run
replaces them (digital.lib header).
"""
import re
import sys
import sim

RAILS = {"1V1_CORE": 1.1, "2V5_AUX": 2.5, "3V3_D": 3.3, "1V8_D": 1.8}
PORTS = ["VCC", "VCCAUX", "VCCIO0", "VCCIO1", "VCCIO2", "VCCIO3", "VCCIO6",
         "VCCIO7", "VCCIO8"]


def with_ammeters(cir):
    """Insert 'Vam_<port> <rail> int_am_<port> 0' at each supply port of XU901."""
    text, unmod = cir
    out, extra = [], []
    for line in text.splitlines():
        if line.startswith("XU901 "):
            toks = line.split()
            nodes = toks[1:-1]
            if len(nodes) != len(PORTS) + 1:
                raise SystemExit(f"XU901 has {len(nodes)} nodes, expected {len(PORTS) + 1}")
            new = []
            for port, node in zip(PORTS, nodes):
                new.append(f"int_am_{port}")
                extra.append(f"Vam_{port} {node} int_am_{port} 0")
            line = " ".join([toks[0]] + new + [nodes[-1], toks[-1]])
        out.append(line)
    if not extra:
        raise SystemExit("XU901 (ECP5 model) not found in the netlist")
    return "\n".join(out + extra) + "\n", unmod


MEAS = "\n".join(
    [".tran 1n 2u 1u"]
    + [f".meas tran i_{p.lower()} avg i(vam_{p.lower()}) from=1u to=2u" for p in PORTS]
    + [".meas tran v_aux avg v(fpga_vccaux) from=1u to=2u",
       ".meas tran v_aux_rail avg v(2v5_aux) from=1u to=2u",
       ".meas tran aux_drop param='v_aux_rail - v_aux'",
       ".meas tran p_fpga param='1.1*i_vcc + v_aux*i_vccaux + 3.3*(i_vccio0+i_vccio1+i_vccio2"
       "+i_vccio3+i_vccio8) + 1.8*(i_vccio6+i_vccio7)'"])

LIMITS = {
    "v_aux": (2.375, 2.625),
    "aux_drop": (0.0, 0.025),
    "i_vcc": (0.077, 0.40),
    "i_vccaux": (0.016, 0.040),
    "i_vccio0": (0.0005, 0.010), "i_vccio1": (0.0005, 0.010),
    "i_vccio2": (0.0005, 0.045), "i_vccio3": (0.0005, 0.010),
    "i_vccio6": (0.0005, 0.010), "i_vccio7": (0.0005, 0.020),
    "i_vccio8": (0.0005, 0.005),
    "p_fpga": (0.10, 1.0),
}

# Without VCCAUX: no POR, no configuration: static core current only.
LIMITS_NOAUX = {"i_vcc": (0.070, 0.085), "i_vccaux": (-0.001, 0.001)}

if __name__ == "__main__":
    cir = with_ammeters(sim.netlist("main"))
    r = sim.run(cir, MEAS, "bench_fpga_power", rails=RAILS)
    ok = sim.check(r, LIMITS, "FPGA supplies (configured)")
    rails = dict(RAILS, **{"2V5_AUX": 0.0})
    r2 = sim.run(cir, MEAS, "bench_fpga_power_noaux", rails=rails)
    ok &= sim.check(r2, LIMITS_NOAUX, "FPGA supplies (no VCCAUX: power-on reset held)")
    sys.exit(0 if ok else 1)
