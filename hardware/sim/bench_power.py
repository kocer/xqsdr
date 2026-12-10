#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench for sheet 01 (power).

Cases:
  dc_nom    DC 12 V, typical loads, all RF chains on.
  dc_min    DC 9 V, maximum loads (budget max added to every rail): rail
            tolerance, regulator currents, dissipation, input current.
  dc_max    DC 16 V, maximum loads: OV1 must not trip, dissipation.
  usb_base  VBUS 5.0 V, no DC, RF chains off: input power <= 4.5 W
            (USB 3 default 900 mA; DECISIONS.md section 5).
  usb_low   VBUS 4.45 V (USB minimum at the device), no DC, typical loads,
            HF chain on: all rails in tolerance (low-input headroom).
  usb_hf, usb_wb
            VBUS 5.0 V: input power with the HF or the WB receive chain on
            (limits: Type-C 1.5 A = 7.5 W, 3 A = 15 W).
  seq       DC 0 -> 12 V at t = 0.5 ms (2 ms ramp), RF enables at 80 ms:
            order and timing of all rails (GENERATORS rules, sheet 01
            docstring, CONNECTIONS.md 3.2, HD3SS3220 tVDD5V_PG, FX3
            Table 23, LTC5510 p.22). ECP5 (sheet 01 CHANGE 7,
            FPGA-DS-02012 v3.4 3.4-3.6): VCC above VPORUP max (1.00 V) and
            VCCAUX above VPORUP max (2.20 V, at the FPGA after the bead)
            before any VCCIO rail (3V3_D, 1V8_D) passes 0.5 V; ramp of
            every ECP5 supply 0.01-10 V/ms (Table 3.3, 10-90 %).
  pdown     DC 12 V, no USB, all RF and TX chains on; DC removed at 40 ms.
            Reverse current of each LDO (TPS7A20, TLV757P, LP5907: body
            diode; SBVS338H 6.3.7: <= 5 % of the rating, 15 mA for the
            TPS7A20) and VOUT - VIN; the ECP5 window with VCC below
            VPORDN (0.77 V) and a VCCIO rail above 0.5 V (reported).
  txoff     DC 12 V, TX chains on; end of transmit in the firmware order
            (EN_5V0_TXMIX and EN_5V0_IQ low at 30 ms, EN_5V0_TX 1 ms later):
            no LDO reverse current, VOUT - VIN <= 0.3 V (FAIL above).
            In the opposite order (V5P6_TX first) the 314 uF of the TX
            mixer supply feed the IQ loads through the 1N5819WS at about
            0.4 V: no damage to the LDO (its body diode carries microamps),
            but above the 0.3 V absolute maximum.
  dc_drop   DC 12 V and VBUS 5 V; DC falls to 0 V at 35-36 ms: the TPS2121
            switches to VBUS and every rail stays in regulation.

Netlist changes (bench only): the 160 MHz XO and the 40 MHz TCXO models
of sheet 02 are replaced by resistors with the same supply current (a
running oscillator forces a 1 ns time step; the power bench runs 100 ms).
0 V ammeters are put in series with the input and output pins of each
regulator model.

Loads: rails with a consumer model on another sheet (ECP5, FX3, clock,
HD3SS3220, flash, RS-485, RF amplifiers) use that model. A consumer model
counts also when it is behind 0 ohm links, inductors (chokes) or ferrite
beads (the RF amplifiers get their supply that way). Rails without a
consumer model yet get a resistor for the typical load from the budget in
gen_01_power.py. The "max" cases add the budget maximum to rails without a
model, and the difference (max - typ) on top of the model on the other
rails.

Regulators: every instance of a regulator model (PORTS) on any sheet gets
ammeters and a line in the regulator table (sheet 07 has the 5V0_IQ and
5V0_IQ2 LDOs).

Transmit rails (V5P6_TX, 5V0_TX, 5V0_TXMIX, 5V0_IQ, 5V0_IQ2): DC input
only. The USB cases keep EN_5V0_TX, EN_5V0_TXMIX and EN_5V0_IQ low; in
dc_drop the FPGA turns them off 1 ms after the DC input is removed
(PWR_ST_DC goes low).
"""
import re
import sys
import sim

# rail: (volts, typ A, max A) -- gen_01_power.py budget table
BUDGET = {
    "5V0_LNA": (5.0, 0.162, 0.205), "5V0_IF": (5.0, 0.244, 0.275),
    "5V0_HF": (5.0, 0.139, 0.162), "5V0_TX": (5.0, 0.146, 0.180),
    "5V0_TXMIX": (5.0, 0.105, 0.113),
    "5V0_IQ": (5.0, 0.194, 0.203), "5V0_IQ2": (5.0, 0.097, 0.120),
    "3V3_LO1": (3.3, 0.165, 0.200), "3V3_LO2": (3.3, 0.165, 0.200),
    "3V3_CLK": (3.3, 0.140, 0.162), "3V3_A": (3.3, 0.044, 0.061),
    "1V8_A": (1.8, 0.081, 0.086), "3V3_D": (3.3, 0.150, 0.245),
    "1V8_D": (1.8, 0.080, 0.120), "2V5_AUX": (2.5, 0.026, 0.060),
    "1V1_CORE": (1.107, 0.600, 1.000), "1V2_FX3": (1.2, 0.200, 0.280),
    "V5P6": (5.61, 0.024, 0.494), "5V0_USBC": (5.0, 0.001, 0.001),
}
# rail: (low, high) tolerance at the load
TOL = {
    "VSYS": (4.0, 16.5), "V5P6": (5.45, 5.77), "V5P6_TX": (5.45, 5.77),
    "V3P8": (3.68, 3.90),
    "3V3_D": (3.20, 3.40), "1V1_CORE": (1.045, 1.155), "1V2_FX3": (1.15, 1.25),
    "1V8_D": (1.71, 1.89), "2V5_AUX": (2.375, 2.625), "3V3_A": (3.20, 3.40),
    "3V3_CLK": (3.135, 3.465), "3V3_LO1": (3.0, 3.6), "3V3_LO2": (3.0, 3.6),
    "1V8_A": (1.70, 1.90), "5V0_LNA": (4.75, 5.25), "5V0_IF": (4.75, 5.25),
    "5V0_HF": (4.75, 5.25), "5V0_TX": (4.75, 5.25), "5V0_TXMIX": (4.75, 5.25), "5V0_IQ": (4.75, 5.25),
    "5V0_IQ2": (4.75, 5.25), "5V0_USBC": (4.5, 5.5),
}
# Rails that are on only with the DC input (transmit).
TX_RAILS = ("V5P6_TX", "5V0_TX", "5V0_TXMIX", "5V0_IQ", "5V0_IQ2")
# Sources: ECP5 VCC 1.1 V +-5 % (FPGA-DS-02012 Table 3.3), VCCAUX 2.5 V +-5 %,
# FX3 VDD 1.15-1.25 V (001-52136 Table 8), MAX2871 3.0-3.6 V, LMK00105/SiT9365
# 3.3 V +-5 %, AD9251 1.7-1.9 V, HD3SS3220 VDD5 4.5-5.5 V, RF MMIC 5 V +-5 %.

# Regulator model instances of sheet 01: model -> (input port index, output
# port index). Port order = .subckt order in power.lib / clock.lib.
PORTS = {"TPS7A20": (0, 2), "LT3045": (0, 2), "TLV757P": (0, 2), "LP5907": (0, 3), "TPS62A02": (0, 1),
         "TPS62933": (0, 3), "TPS63070": (0, 3), "TPS2121": (None, 2)}
RATING = {"TPS7A20": 0.300, "LT3045": 0.500, "TLV757P": 1.0, "LP5907": 0.250, "TPS62A02": 2.0, "TPS62933": 3.0,
          "TPS63070": 2.0, "TPS2121": 3.0}
EN_NETS = ("EN_5V0_LNA", "EN_5V0_IF", "EN_5V0_HF", "EN_5V0_TX", "EN_5V0_TXMIX",
           "EN_5V0_IQ")
EN_TX = ("EN_5V0_TX", "EN_5V0_TXMIX", "EN_5V0_IQ")


def prepare():
    """Netlist with oscillators replaced and ammeters inserted.
    Returns (text, regs) with regs = {ref: (model, in_node, out_node)}."""
    text, unmod = sim.netlist("main")
    out, extra, regs = [], [], {}
    for line in text.splitlines():
        toks = line.split()
        if line.startswith("X") and toks:
            plain = [t for t in toks if "=" not in t]
            model = plain[-1].upper()
            nodes = plain[1:-1]
            if model == "SIT9365_160":       # OE OUTP OUTN VDD GND, 60 mA
                out.append(f"R{toks[0]}_osc {nodes[3]} 0 55")
                continue
            if model == "TG2520_40M":        # VCC OUT GND, 1.8 mA
                out.append(f"R{toks[0]}_osc {nodes[0]} 0 1.8k")
                continue
            ref = toks[0][1:]
            if model in PORTS:
                pi, po = PORTS[model]
                params = [t for t in toks if "=" in t]
                new = list(nodes)
                vin = nodes[pi] if pi is not None else None
                if pi is not None:
                    new[pi] = f"int_ami_{ref}"
                    extra.append(f"Vami_{ref} {nodes[pi]} int_ami_{ref} 0")
                new[po] = f"int_amo_{ref}"
                extra.append(f"Vamo_{ref} int_amo_{ref} {nodes[po]} 0")
                regs[ref] = (model, vin, nodes[po], params)
                line = " ".join([toks[0]] + new + [plain[-1]] + params)
        out.append(line)
    return ("\n".join(out + extra) + "\n", unmod), regs


def _value(tok):
    """Numeric value of a SPICE value token (None if it is not a number)."""
    m = re.match(r"^([0-9.]+(?:e[-+]?\d+)?)(meg|[fpnumk])?", tok, re.I)
    if not m:
        return None
    mult = {None: 1, "f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3,
            "k": 1e3, "meg": 1e6}[(m.group(2) or "").lower() or None]
    return float(m.group(1)) * mult


def modelled_rails(text):
    """Rails that have a consumer model (an X instance that is not a
    regulator model) on the rail itself or behind 0 ohm links (1 mohm after
    sim.fix), inductors or ferrite bead models (FB*)."""
    parent = {}

    def find(a):
        while parent.get(a, a) != a:
            parent[a] = parent.get(parent[a], parent[a])
            a = parent[a]
        return a

    def join(a, b):
        parent[find(a)] = find(b)

    consumers = []
    for line in text.splitlines():
        toks = line.split()
        if not toks or toks[0][0] in "*.":
            continue
        kind = toks[0][0].upper()
        if kind == "R" and len(toks) >= 4:
            v = _value(toks[3])
            if v is not None and v <= 1.0:
                join(toks[1].upper(), toks[2].upper())
        elif kind == "L" and len(toks) >= 4:
            join(toks[1].upper(), toks[2].upper())
        elif kind == "X":
            plain = [t.upper() for t in toks if "=" not in t]
            model = plain[-1]
            if model.startswith("FB") and len(plain) == 4:
                join(plain[1], plain[2])
            elif model not in PORTS:
                consumers.append(plain[1:-1])
    have = {find(n) for nodes in consumers for n in nodes}
    return {r for r in BUDGET if find(r.upper()) in have}


def loads(text, mode):
    """Resistor loads. mode 'typ': typical load on rails without a model;
    'max': budget maximum on every rail."""
    lines = []
    mod = modelled_rails(text)
    for rail, (v, typ, mx) in BUDGET.items():
        if mode == "typ" and rail in mod:
            continue
        # max: rails with a consumer model get (max - typ) on top of the
        # model (the model stands for the typical load).
        i = typ if mode == "typ" else (mx - typ if rail in mod else mx)
        if i <= 0:
            continue
        lines.append(f"Rload_{rail} {rail} 0 {v / i:.4g}")
    return "\n".join(lines)


def meas_rails(t0, t1):
    return "\n".join(f".meas tran v_{r.lower()} avg v({r}) from={t0} to={t1}" for r in TOL)


def meas_regs(regs, t0, t1):
    """Output current, input current and dissipation of each regulator."""
    m = []
    for ref, (model, vin, vout, params) in sorted(regs.items()):
        r = ref.lower()
        m.append(f".meas tran io_{r} avg i(vamo_{r}) from={t0} to={t1}")
        if vin is None:
            continue
        m.append(f".meas tran ii_{r} avg i(vami_{r}) from={t0} to={t1}")
        m.append(f".meas tran pin_{r} avg par('v({vin})*i(vami_{r})') from={t0} to={t1}")
        if model in ("TPS62A02", "TPS62933"):
            # buck: the output power is SW voltage x SW current (lossless inductor)
            m.append(f".meas tran pout_{r} avg par('v(int_amo_{r})*i(vamo_{r})') from={t0} to={t1}")
        else:
            m.append(f".meas tran pout_{r} avg par('v({vout})*i(vamo_{r})') from={t0} to={t1}")
    return "\n".join(m)


def fpga_en(level, t_on=None, tx_off=None):
    """The FPGA drives the RF enables through 1 kohm (3.3 V bank).
    tx_off: time at which the FPGA sets the transmit enables low."""
    if t_on is None:
        src = f"Vfpga int_fpga 0 dc {level}"
    else:
        src = f"Vfpga int_fpga 0 pwl(0 0 {t_on} 0 {t_on + 1e-6} 3.3)"
    lines = [src]
    if tx_off is not None:
        # 50 us edge: a 1 us step of 600 mA load stops the solver
        # (timestep too small in the V3P8 buck model).
        lines.append(f"Vfpga_tx int_fpga_tx 0 pwl(0 {level} {tx_off} {level} {tx_off + 50e-6} 0)")
    for n in EN_NETS:
        node = "int_fpga_tx" if (tx_off is not None and n in EN_TX) else "int_fpga"
        lines.append(f"Rfpga_{n} {node} {n} 1k")
    return "\n".join(lines)


def steady(dc, vbus, en, mode):
    lines = []
    # Sources ramp up from 0 V (0.2-1.2 ms): the operating point at t = 0 is
    # then the unpowered board, which the solver finds without trouble.
    lines.append(f"Vdc PWR_DCIN_RAW 0 pwl(0 0 0.2m 0 1.2m {dc})" if dc is not None
                 else "Rdcoff PWR_DCIN_RAW 0 1k")
    lines.append(f"Vbus VBUS 0 pwl(0 0 0.2m 0 1.2m {vbus})" if vbus is not None
                 else "Rvbusoff VBUS 0 1k")
    if isinstance(en, dict):
        lines.append("Vfpga_hi int_fpga 0 dc 3.3")
        for n in EN_NETS:
            if en.get(n):
                lines.append(f"Rfpga_{n} int_fpga {n} 1k")
    else:
        lines.append(fpga_en(3.3 if en else 0))
    return lines


def report_regs(res, regs, title):
    """Print current, rating use and dissipation; return False on overload."""
    ok = True
    print(f"   regulator table ({title}):")
    for ref, (model, vin, vout, params) in sorted(regs.items()):
        r = ref.lower()
        io = res.get(f"io_{r}")
        if io is None:
            continue
        pin, pout = res.get(f"pin_{r}"), res.get(f"pout_{r}")
        pd = (pin - pout) if (pin is not None and pout is not None) else None
        use = abs(io) / RATING[model]
        bad = use > 1.0
        ok &= not bad
        print(f"   {'FAIL' if bad else '    '}  {ref:5s} {model:9s} -> {vout:9s} "
              f"Iout {io * 1e3:8.1f} mA ({use * 100:5.1f} % of {RATING[model]} A)"
              + (f"  Pd {pd * 1e3:7.1f} mW" if pd is not None else ""))
    return ok


def main():
    cir, regs = prepare()
    text = cir[0]
    ok = True
    common = ".option method=gear reltol=1e-3 itl4=200\n"

    def case(name, src, mode, limits, t_end=40e-3, title="", show_regs=False, extra=""):
        nonlocal ok
        bench = "\n".join(src) + "\n" + loads(text, mode) + "\n" + common + extra + \
            f"\n.tran 10u {t_end} 0 20u\n" + meas_rails(t_end * 0.85, t_end) + "\n" + \
            meas_regs(regs, t_end * 0.85, t_end) + \
            f"\n.meas tran i_dc avg i(vdc) from={t_end * 0.85} to={t_end}" * ("Vdc " in src[0]) + \
            f"\n.meas tran i_vbus avg i(vbus) from={t_end * 0.85} to={t_end}" * ("Vbus " in src[1])
        res = sim.run(cir, bench, f"bench_power_{name}", clocks=False)
        ok &= sim.check(res, limits, title or name)
        if "i_dc" in res:
            v = float(src[0].split()[-1].rstrip(")"))
            print(f"   DC input: {-res['i_dc'] * 1e3:.0f} mA, {-res['i_dc'] * v:.2f} W")
        if "i_vbus" in res:
            v = float(src[1].split()[-1].rstrip(")"))
            print(f"   VBUS input: {-res['i_vbus'] * 1e3:.0f} mA, {-res['i_vbus'] * v:.2f} W")
        if show_regs:
            ok &= report_regs(res, regs, name)
        return res

    rails_all = {f"v_{r.lower()}": TOL[r] for r in TOL}
    rails_all["v_vsys"] = (11.5, 12.1)

    # ---- dc_nom
    case("dc_nom", steady(12, None, True, "typ"), "typ", rails_all,
         title="DC 12 V, typical load, all chains on", show_regs=True)

    # ---- dc_min: 9 V, maximum loads
    lim = dict(rails_all)
    lim["v_vsys"] = (8.5, 9.0)
    r = case("dc_min", steady(9, None, True, "max"), "max", lim,
             title="DC 9 V, maximum load", show_regs=True)
    if "i_dc" in r:
        ok &= sim.check({"i_dc_a": -r["i_dc"]}, {"i_dc_a": (None, 2.25)},
                        "DC input current at 9 V <= 75 % of the 3 A fuse")

    # ---- dc_max: 16 V, maximum loads
    lim = dict(rails_all)
    lim["v_vsys"] = (15.5, 16.0)
    case("dc_max", steady(16, None, True, "max"), "max", lim,
         title="DC 16 V, maximum load (OV1 must not trip)", show_regs=True)

    # ---- USB only
    no_rf = {f"v_{r.lower()}": TOL[r] for r in TOL
             if (not r.startswith("5V0_") or r == "5V0_USBC") and r not in TX_RAILS}
    no_rf["v_vsys"] = (4.6, 5.0)
    r = case("usb_base", steady(None, 5.0, False, "typ"), "typ", no_rf,
             title="USB 5.0 V only, RF chains off (digital base)")
    if "i_vbus" in r:
        ok &= sim.check({"p_vbus_w": -r["i_vbus"] * 5.0}, {"p_vbus_w": (None, 4.5)},
                        "USB-only base power <= 4.5 W (900 mA)")
    lim = dict(no_rf)
    lim["v_5v0_hf"] = TOL["5V0_HF"]
    lim["v_vsys"] = (4.1, 4.45)
    case("usb_low", steady(None, 4.45, {"EN_5V0_HF": 1}, "typ"), "typ", lim,
         title="USB 4.45 V (minimum), HF chain on: headroom")
    r = case("usb_hf", steady(None, 5.0, {"EN_5V0_HF": 1}, "typ"), "typ", {},
             title="USB 5.0 V, HF receive chain on")
    if "i_vbus" in r:
        sim.check({"p_vbus_hf_w": -r["i_vbus"] * 5.0}, {"p_vbus_hf_w": (None, 7.5)},
                  "HF receive on USB: <= 7.5 W (Type-C 1.5 A source)")
    r = case("usb_wb", steady(None, 5.0, {"EN_5V0_LNA": 1, "EN_5V0_IF": 1}, "typ"), "typ", {},
             title="USB 5.0 V, WB receive chain on")
    if "i_vbus" in r:
        sim.check({"p_vbus_wb_w": -r["i_vbus"] * 5.0}, {"p_vbus_wb_w": (None, 15.0)},
                  "WB receive on USB: <= 15 W (Type-C 3 A source)")

    # ---- seq: power-up from 0 V
    seq = [
        "Vdc PWR_DCIN_RAW 0 pwl(0 0 0.5m 0 2.5m 12)",
        "Rvbusoff VBUS 0 1k",
        fpga_en(None, t_on=80e-3),
        loads(text, "typ"),
        common,
        ".tran 10u 100m 0 20u",
    ]
    m = []

    def cross(name, node, val, edge="rise"):
        m.append(f".meas tran {name} when v({node})={val} {edge}=1")

    cross("t_vsys_4", "VSYS", 4.0)
    cross("t_v5p6_90", "V5P6", 0.9 * 5.61)
    cross("t_usbc_95", "5V0_USBC", 0.95 * 5.0)
    cross("t_v3p8_90", "V3P8", 0.9 * 3.79)
    cross("t_3v3d_10", "3V3_D", 0.33)
    cross("t_3v3d_90", "3V3_D", 2.97)
    cross("t_3v3d_95", "3V3_D", 3.13)
    cross("t_3v3a_vit", "3V3_A", 3.07)
    cross("t_1v8d_10", "1V8_D", 0.18)
    cross("t_1v8d_90", "1V8_D", 1.62)
    cross("t_1v8d_95", "1V8_D", 1.71)
    cross("t_1v1_10", "1V1_CORE", 0.11)
    cross("t_1v1_90", "1V1_CORE", 0.996)
    cross("t_2v5_10", "2V5_AUX", 0.25)
    cross("t_2v5_90", "2V5_AUX", 2.25)
    # ECP5 POR (FPGA-DS-02012 Table 3.4, VPORUP max) and the VCCIO limit
    cross("t_vcc_por", "1V1_CORE", 1.00)
    cross("t_aux_por", "FPGA_VCCAUX", 2.20)
    cross("t_3v3d_05", "3V3_D", 0.5)
    cross("t_1v8d_05", "1V8_D", 0.5)
    cross("t_1v2_10", "1V2_FX3", 0.12)
    cross("t_1v2_90", "1V2_FX3", 1.08)
    cross("t_1v2_95", "1V2_FX3", 1.14)
    cross("t_rst", "FX3_RESET_N", 2.06)
    # LTC5510 VCC pins: after the Figure 17 network (1 ohm + 220 uF) on
    # sheets 06 and 07; about 4.9 V at 105 mA: 10-90 % = 0.49-4.41 V.
    cross("t_if_10", "WBRX_MIX_VCC", 0.49)
    cross("t_if_90", "WBRX_MIX_VCC", 4.41)
    cross("t_tx_10", "5V0_TX", 0.5)
    cross("t_tx_90", "5V0_TX", 4.5)
    cross("t_txmix_10", "WBTX_MIX_VCC", 0.49)
    cross("t_txmix_90", "WBTX_MIX_VCC", 4.41)
    m.append(".meas tran lmk_vddo_minus_vdd max par('v(1v8_clk)-v(3v3_clk)') from=0 to=100m")
    m.append(".meas tran v1v1_end find v(1v1_core) at=99m")
    m.append(".meas tran v5p6_end find v(v5p6) at=99m")
    m.append(".meas tran v5p6tx_end find v(v5p6_tx) at=99m")
    m.append(".meas tran v5p6tx_before max v(v5p6_tx) from=0 to=79m")
    m.append(".meas tran iq_end find v(5v0_iq) at=99m")
    m.append(".meas tran tx_end find v(5v0_tx) at=99m")
    m.append(".meas tran txmix_end find v(5v0_txmix) at=99m")
    m.append(".meas tran rxmixvcc_end find v(wbrx_mix_vcc) at=99m")
    m.append(".meas tran txmixvcc_end find v(wbtx_mix_vcc) at=99m")
    for p in ("vhd_gap", "core_after_io", "aux_after_io", "rst_margin", "sw_before_1v8",
              "fx3_ramp_1v2", "fx3_ramp_3v3", "fx3_ramp_1v8", "ecp5_ramp_1v1",
              "if_ramp", "tx_ramp"):
        pass
    m.append(".meas tran vhd_gap param='t_3v3d_10-t_usbc_95'")
    m.append(".meas tran sw_before_1v8 param='t_1v8d_10-t_3v3a_vit'")
    # ECP5: VCC and VCCAUX at POR before any VCCIO passes 0.5 V (CHANGE 7)
    m.append(".meas tran io33_after_vcc param='t_3v3d_05-t_vcc_por'")
    m.append(".meas tran io18_after_vcc param='t_1v8d_05-t_vcc_por'")
    m.append(".meas tran io33_after_aux param='t_3v3d_05-t_aux_por'")
    m.append(".meas tran io18_after_aux param='t_1v8d_05-t_aux_por'")
    m.append(".meas tran ecp5_ramp_aux param='2.0/(t_2v5_90-t_2v5_10)/1000'")
    m.append(".meas tran rst_margin param='t_rst-max(max(t_1v2_95,t_3v3d_95),t_1v8d_95)'")
    m.append(".meas tran fx3_ramp_1v2 param='0.96/(t_1v2_90-t_1v2_10)/1000'")
    m.append(".meas tran fx3_ramp_3v3 param='2.64/(t_3v3d_90-t_3v3d_10)/1000'")
    m.append(".meas tran fx3_ramp_1v8 param='1.44/(t_1v8d_90-t_1v8d_10)/1000'")
    m.append(".meas tran ecp5_ramp_1v1 param='0.886/(t_1v1_90-t_1v1_10)/1000'")
    m.append(".meas tran ecp5_ramp_3v3 param='2.64/(t_3v3d_90-t_3v3d_10)/1000'")
    m.append(".meas tran ecp5_ramp_1v8 param='1.44/(t_1v8d_90-t_1v8d_10)/1000'")
    m.append(".meas tran if_ramp_vms param='3.92/(t_if_90-t_if_10)/1000'")
    m.append(".meas tran tx_ramp_vms param='4.0/(t_tx_90-t_tx_10)/1000'")
    m.append(".meas tran txmix_ramp_vms param='3.92/(t_txmix_90-t_txmix_10)/1000'")
    m.append(".meas tran if_ramp_ms param='(t_if_90-t_if_10)*1000'")
    m.append(".meas tran tx_ramp_ms param='(t_tx_90-t_tx_10)*1000'")
    m.append(".meas tran txmix_ramp_ms param='(t_txmix_90-t_txmix_10)*1000'")
    res = sim.run(cir, "\n".join(seq + m), "bench_power_seq", clocks=False)
    ok &= sim.check(res, {
        "vhd_gap": (2e-3, None),            # HD3SS3220 tVDD5V_PG >= 2 ms
        "sw_before_1v8": (0.0, None),       # 3V3_A (switch VDD) before 1V8_D
        "io33_after_vcc": (0.0, None),      # FPGA-DS-02012 3.6 / T3.5 note 5
        "io18_after_vcc": (0.0, None),
        "io33_after_aux": (0.0, None),
        "io18_after_aux": (0.0, None),
        "ecp5_ramp_aux": (0.01, 10.0),      # ECP5 0.01-10 V/ms (Table 3.3)
        "ecp5_ramp_3v3": (0.01, 10.0),
        "ecp5_ramp_1v8": (0.01, 10.0),
        "rst_margin": (1e-3, None),         # FX3: RESET# >= 1 ms after supplies
        "fx3_ramp_1v2": (0.2, None),        # FX3 VRAMP >= 0.2 V/ms (Table 8)
        "fx3_ramp_3v3": (0.2, None),
        "fx3_ramp_1v8": (0.2, None),
        "ecp5_ramp_1v1": (0.01, 10.0),      # ECP5 0.01-10 V/ms (Table 3.3)
        "if_ramp_vms": (None, 20.0),        # LTC5510 <= 20 V/ms (5510fa p.23)
        "txmix_ramp_vms": (None, 20.0),     # TX mixer (WBTX_MIX_VCC, sheet 07)
        "if_ramp_ms": (1.0, None),          # LTC5510 ramp > 1 ms recommended (5510fa p.23)
        "txmix_ramp_ms": (1.0, None),
        "rxmixvcc_end": (4.5, 5.3),         # LTC5510 5 V mode supply range (5510fa p.2)
        "txmixvcc_end": (4.5, 5.3),
        "lmk_vddo_minus_vdd": (None, 0.3),  # LMK00105 VDDO <= VDD (sheet 02)
        "v1v1_end": TOL["1V1_CORE"], "v5p6_end": TOL["V5P6"],
        "v5p6tx_end": TOL["V5P6_TX"], "iq_end": TOL["5V0_IQ"],
        "tx_end": TOL["5V0_TX"], "txmix_end": TOL["5V0_TXMIX"],
        "v5p6tx_before": (None, 0.5),       # transmit converter off before EN_5V0_TX
    }, "power-up sequence from 0 V (DC 12 V)")
    for k in ("t_vsys_4", "t_v5p6_90", "t_usbc_95", "t_v3p8_90", "t_3v3a_vit", "t_1v1_10",
              "t_vcc_por", "t_2v5_10", "t_aux_por", "t_3v3d_05", "t_3v3d_95", "t_1v8d_05",
              "t_1v8d_95", "t_1v2_95", "t_rst", "ecp5_ramp_1v1", "ecp5_ramp_aux",
              "if_ramp_ms", "tx_ramp_ms", "txmix_ramp_ms"):
        v = res.get(k)
        print(f"         {k:12s} = {v * 1e3 if v is not None and k.startswith('t_') else v}"
              + (" ms" if k.startswith("t_") else ""))
    print("   note: if/txmix ramps are measured at the LTC5510 VCC pins "
          "(WBRX_MIX_VCC, WBTX_MIX_VCC).")

    # ---- pdown / txoff: LDO reverse current (sheet 01 CHANGE 8)
    # every LDO (TPS7A20, TLV757P, LP5907; LT3045 for 5V0_IF has no body
    # diode, reverse-current protection, same limit): reverse current through the
    # body diode, limit 5 % of the rating (TPS7A20 SBVS338H 6.3.7; the same
    # rule is used for the TLV757P and the LP5907, whose data sheets give
    # only the VOUT <= VIN + 0.3 V absolute maximum)
    ldo5 = {ref: (vin, vout, RATING[model]) for ref, (model, vin, vout, params) in regs.items()
            if model in ("TPS7A20", "LT3045", "TLV757P", "LP5907") and vin is not None}

    def reverse_meas(t0, t1):
        out = []
        for ref, (vin, vout, rating) in sorted(ldo5.items()):
            r = ref.lower()
            out.append(f".meas tran irev_{r} min i(vami_{r}) from={t0} to={t1}")
            out.append(f".meas tran dvo_{r} max par('v({vout})-v({vin})') from={t0} to={t1}")
        return out

    def reverse_check(res, title, dv_max=None):
        """dv_max: also FAIL when VOUT - VIN of an LDO exceeds it (the
        TPS7A20 / TLV757P / LP5907 absolute maximum VIN + 0.3 V)."""
        nonlocal ok
        lim = {}
        for ref, (vin, vout, rating) in sorted(ldo5.items()):
            lim[f"irev_{ref.lower()}"] = (-0.05 * rating, None)
            if dv_max is not None:
                lim[f"dvo_{ref.lower()}"] = (None, dv_max)
        good = sim.check(res, lim, title)
        ok &= good
        for ref, (vin, vout, rating) in sorted(ldo5.items()):
            r = ref.lower()
            dv = res.get(f"dvo_{r}")
            print(f"         {ref:6s} {vin:8s} -> {vout:10s} max VOUT-VIN = "
                  f"{dv if dv is None else round(dv, 3)} V"
                  + ("   (above the 0.3 V absolute maximum)" if dv is not None and dv > 0.3
                     else ""))

    pdown = [
        "Vdc PWR_DCIN_RAW 0 pwl(0 0 0.2m 0 1.2m 12 40m 12 40.1m 0)",
        "Rvbusoff VBUS 0 1k",
        fpga_en(3.3),
        loads(text, "typ"),
        # reltol 2e-3 / itl4 500 for this case only: at the collapse of all
        # rails (below about 2 V) the regulator models switch off within
        # microseconds and the solver needs the looser tolerance (with 1e-3
        # it stops at the buck SW diodes or the TPS2121 output, depending on
        # the netlist); 0.2 % is far below the reported margins.
        ".option method=gear reltol=2e-3 itl4=500\n",
        # 2.4 ms after the removal: the reverse currents peak in the first
        # 1.5 ms. Later, with every rail below about 1.5 V, the solver gets
        # very slow (> 10 min), so the bench stops here and reports the
        # VCCIO levels at fixed times. Maximum step 5 us (was 20 us): with
        # 20 us the solver stopped at 40.55 ms at the V3P8 buck low-side
        # diode after the 2026-12-11 netlist change (LT3045 on 5V0_IF);
        # the same deck with the old TPS7A20 model there also stopped.
        ".tran 10u 42.5m 0 5u",
        ".meas tran t_vcc_dn when v(1v1_core)=0.77 fall=1",
        ".meas tran v3v3d_at_vccdn find v(3v3_d) when v(1v1_core)=0.77 fall=1",
        ".meas tran v1v8d_at_vccdn find v(1v8_d) when v(1v1_core)=0.77 fall=1",
        ".meas tran v3v3d_42m find v(3v3_d) at=42m",
        ".meas tran v1v8d_42m find v(1v8_d) at=42m",
        ".meas tran vcc_42m find v(1v1_core) at=42m",
        ".meas tran v3v3d_end find v(3v3_d) at=42.5m",
        ".meas tran v1v8d_end find v(1v8_d) at=42.5m",
    ] + reverse_meas(40e-3, 42.5e-3)
    res = sim.run(cir, "\n".join(pdown), "bench_power_pdown", clocks=False)
    reverse_check(res, "power-down: DC removed at 40 ms, no USB, all chains on")
    for k in ("t_vcc_dn", "v3v3d_at_vccdn", "v1v8d_at_vccdn",
              "vcc_42m", "v3v3d_42m", "v1v8d_42m", "v3v3d_end", "v1v8d_end"):
        print(f"         {k:16s} = {res.get(k)}")
    print("   note: after t_vcc_dn (ECP5 VCC below VPORDN 0.77 V) the VCCIO rails are "
          "still up: 3V3_D and 1V8_D at that time, at 42 ms and at 42.5 ms (power-down "
          "window, sheet 01 docstring; reported, not a limit).")

    txoff = [
        "Vdc PWR_DCIN_RAW 0 pwl(0 0 0.2m 0 1.2m 12)",
        "Rvbusoff VBUS 0 1k",
        "Vfpga int_fpga 0 dc 3.3",
        # FIRMWARE RULE (firmware/NOTES.md 2.6): EN_5V0_TXMIX and EN_5V0_IQ
        # go low first, EN_5V0_TX (the V5P6_TX converter) 1 ms later.
        "Vfpga_tx int_fpga_tx 0 pwl(0 3.3 31m 3.3 31.05m 0)",
        "Vfpga_txl int_fpga_txl 0 pwl(0 3.3 30m 3.3 30.05m 0)",
        loads(text, "typ"),
        common,
        ".tran 10u 35m 0 20u",
    ] + [f"Rfpga_{n} {'int_fpga_tx' if n == 'EN_5V0_TX' else ('int_fpga_txl' if n in EN_TX else 'int_fpga')} {n} 1k"
         for n in EN_NETS] + reverse_meas(30e-3, 35e-3)
    res = sim.run(cir, "\n".join(txoff), "bench_power_txoff", clocks=False)
    reverse_check(res, "end of transmit (firmware order): TXMIX and IQ enables low at 30 ms, "
                       "EN_5V0_TX at 31 ms; VOUT - VIN <= 0.3 V", dv_max=0.3)

    # ---- dc_drop: DC removed, USB remains
    drop = [
        "Vdc PWR_DCIN_RAW 0 pwl(0 0 0.2m 0 1.2m 12 35m 12 36m 0)",
        "Vbus VBUS 0 pwl(0 0 0.2m 0 1.2m 5.0)",
        fpga_en(3.3, tx_off=36e-3),
        loads(text, "typ"),
        common,
        ".tran 10u 55m 0 20u",
        ".meas tran st_before find v(pwr_st_dc) at=34m",
        ".meas tran st_after find v(pwr_st_dc) at=54m",
        ".meas tran vsys_min min v(vsys) from=34m to=55m",
        ".meas tran vsys_end find v(vsys) at=54m",
    ] + [f".meas tran min_{r.lower()} min v({r}) from=34m to=55m" for r in TOL
         if r != "VSYS" and r not in TX_RAILS]
    res = sim.run(cir, "\n".join(drop), "bench_power_dcdrop", clocks=False)
    lim = {"st_before": (3.0, None), "st_after": (None, 0.4), "vsys_min": (4.3, None),
           "vsys_end": (4.6, 5.0)}
    for r in TOL:
        if r != "VSYS" and r not in TX_RAILS:
            lim[f"min_{r.lower()}"] = (TOL[r][0], None)
    ok &= sim.check(res, lim, "DC removed at 35 ms, USB 5 V remains (TX enables off at 36 ms)")

    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
