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
- Power-up sequence at the FPGA pins (sheet 01 CHANGE 7), board powered
  from DC 12 V with the real regulators: VCC above VPORUP max (1.00 V) and
  VCCAUX above VPORUP max (2.20 V) before any VCCIO port passes 0.5 V
  (FPGA-DS-02012 v3.4 section 3.6, Table 3.5 note 5: A/B and C/D pairs
  of banks 2, 3, 6, 7 are a low-impedance path while VCCIO is present and
  VCC is below POR). Ramp of each port 0.01-10 V/ms (Table 3.3, 10-90 %).
  INITN (MSPI start) stays below 0.8 V until 3V3_D is at 95 % and rises
  only after it (INITN hold Q901/Q902, sheet 09).
  The model POR (VCC, VCCAUX, VCCIO8) releases only after VCCIO8 passes
  0.90 V (it is the last of the three; VPORUP VCCIO8 0.95-1.06 V).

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

IO_PORTS = ["VCCIO0", "VCCIO1", "VCCIO2", "VCCIO3", "VCCIO6", "VCCIO7", "VCCIO8"]
FINAL = {"VCC": 1.107, "VCCAUX": 2.5, "VCCIO0": 3.32, "VCCIO1": 3.32, "VCCIO2": 3.32,
         "VCCIO3": 3.32, "VCCIO6": 1.8, "VCCIO7": 1.8, "VCCIO8": 3.32}


def seq_bench(text):
    import bench_power
    lines = ["Vdc PWR_DCIN_RAW 0 pwl(0 0 0.5m 0 2.5m 12)", "Rvbusoff VBUS 0 1k",
             "Rfpga_off int_fpga 0 1meg", bench_power.loads(text, "typ"),
             ".option method=gear reltol=1e-3 itl4=200", ".tran 10u 45m 0 20u",
             ".meas tran t_vcc_por when v(int_am_vcc)=1.00 rise=1",
             ".meas tran t_aux_por when v(int_am_vccaux)=2.20 rise=1",
             ".meas tran t_por when v(xu901.int_por)=0.5 rise=1",
             # model POR: VCCIO8 trip 0.95 V (VPORUP min); 0.90 V = just below it
             ".meas tran t_io8_up when v(int_am_vccio8)=0.90 rise=1"]
    lim = {}
    for p in IO_PORTS:
        q = p.lower()
        lines.append(f".meas tran t_{q}_05 when v(int_am_{q})=0.5 rise=1")
        lines.append(f".meas tran {q}_after_vcc param='t_{q}_05-t_vcc_por'")
        lines.append(f".meas tran {q}_after_aux param='t_{q}_05-t_aux_por'")
        lim[f"{q}_after_vcc"] = (0.0, None)
        lim[f"{q}_after_aux"] = (0.0, None)
    for p, v in FINAL.items():
        q = p.lower()
        lines.append(f".meas tran t_{q}_r10 when v(int_am_{q})={0.1 * v:.4f} rise=1")
        lines.append(f".meas tran t_{q}_r90 when v(int_am_{q})={0.9 * v:.4f} rise=1")
        lines.append(f".meas tran ramp_{q} param='{0.8 * v:.4f}/(t_{q}_r90-t_{q}_r10)/1000'")
        lim[f"ramp_{q}"] = (0.01, 10.0)
    lines.append(".meas tran por_after_io8 param='t_por-t_io8_up'")
    lim["por_after_io8"] = (0.0, None)
    # MSPI configuration (sheet 09): INITN held low by Q903 until PG_DIG
    # (3V3_D and 1V2_FX3 good); the FPGA reads its flash only after 3V3_D
    # (VCCIO8, flash VCC) is at 95 % (FPGA-DS-02012 3.5).
    lines.append(".meas tran t_3v3d_95 when v(3v3_d)=3.13 rise=1")
    lines.append(".meas tran t_initn when v(fpga_initn)=2.0 rise=1")
    lines.append(".meas tran initn_low_early find v(fpga_initn) when v(3v3_d)=3.13 rise=1")
    lines.append(".meas tran initn_after_3v3 param='t_initn-t_3v3d_95'")
    lim["initn_after_3v3"] = (0.0, None)
    lim["initn_low_early"] = (None, 0.8)
    return "\n".join(lines), lim


if __name__ == "__main__":
    cir = with_ammeters(sim.netlist("main"))
    r = sim.run(cir, MEAS, "bench_fpga_power", rails=RAILS)
    ok = sim.check(r, LIMITS, "FPGA supplies (configured)")
    rails = dict(RAILS, **{"2V5_AUX": 0.0})
    r2 = sim.run(cir, MEAS, "bench_fpga_power_noaux", rails=rails)
    ok &= sim.check(r2, LIMITS_NOAUX, "FPGA supplies (no VCCAUX: power-on reset held)")
    bench, lim = seq_bench(cir[0])
    r3 = sim.run(cir, bench, "bench_fpga_power_seq", clocks=False)
    ok &= sim.check(r3, lim, "ECP5 power-up order at the FPGA pins (DC 12 V)")
    for k in ("t_vcc_por", "t_aux_por", "t_vccio8_05", "t_vccio6_05", "t_por", "t_3v3d_95", "t_initn"):
        v = r3.get(k)
        print(f"         {k:12s} = {v * 1e3 if v is not None else None} ms")
    sys.exit(0 if ok else 1)
