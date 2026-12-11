#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Complete-system netlist (PLAN.md S5): main board + PA board + cables.

The circuit is the two KiCad schematics, not a copy:
  1. kicad-cli exports the SPICE netlist of each board into WORK
     (XQSDR_SYS_WORK, default hardware/sim/system/out).
  2. sim.fix() prepares each netlist (0 ohm links, unmodelled parts).
     The DNP parts are commented out (kicad-cli writes them into the
     SPICE netlist; they are not on the assembled board).
  3. The PA netlist is renamed: every net gets the prefix PB_ and every
     element name gets "pb" after its type letter (R2001 -> Rpb2001).
     GND stays GND (ngspice global ground). Thus the same net names on
     the two boards (RF_HF_TX_OUT, PA_PTT_A, ...) do not short together.
  4. cables(): the interconnect of CONNECTIONS.md section 6:
       coax  J501  RF_HF_TX_OUT  -> J2001 PB_RF_HF_TX_OUT  (TX drive)
       coax  J6001 PB_RF_HF_RX_IN -> J301 RF_HF_RX_IN      (RX return)
       coax  J6003 PB_RF_CPL_IN  -> J1102 RF_PAIF_CPL_J    (coupler sample)
       RJ45  pins 1/2, 3/6, 7/8 (8 conductors of a CAT5e cable), shield
     Each conductor is a lumped lossy line (series R, L; shunt C to the
     reference). The PA end of each conductor has a VCVS in series with
     the value V(int_gpa): the ground of the PA board relative to the
     ground of the main board (scenario e). int_gpa = 0 V in the other
     scenarios. Both boards share ngspice node 0 inside (the models use
     node 0 internally, so a separate PA ground node is not possible);
     a ground offset acts on the receivers only through the cable
     conductors, and this is what the VCVS does.

Model limits that the scenario reports state:
  - AD9744: continuous-time model. The zero-order-hold (sinc) loss is put
    on the drive amplitude; the image at 160 MHz - f is not in a
    transient (bench_dac.py has it).
  - FPGA: outputs are a weak pull-down (150 uA, FPGA-DS-02012 Table 3.7)
    before configuration and a 30 ohm driver to VCCIO after it.
  - PA MCU (STM32G031): not modelled; its pins are 50 ohm sources that
    are high-impedance before the MCU starts.
  - Main board ESD parts on sheet 11 (PSM712, PESD5V0S2BT) are sim=False
    in the generator: not in the netlist.
"""
import csv
import io
import math
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
sys.path.insert(0, SIM)
import sim          # noqa: E402  (read-only use: fix, stub_rails, body_off)
import pa_bench as PB   # noqa: E402  (nodeset, pwm_for, probe_devices)

WORK = os.environ.get("XQSDR_SYS_WORK", os.path.join(HERE, "out"))
OUT = os.path.join(HERE, "out")
PFX = "PB_"

# Main board rails for the benches that do not power the board input
# (same set as conv_bench.RAILS, plus the FPGA core rails).
MAIN_RAILS = {"V5P6": 5.6, "5V0_HF": 5.0, "3V3_A": 3.3, "1V8_A": 1.8, "1V8_D": 1.8,
              "3V3_D": 3.3, "3V3_CLK": 3.3, "1V8_CLK": 1.8, "1V1_CORE": 1.1,
              "2V5_AUX": 2.5}

# ---------------------------------------------------------------- cable data
# ASSUMPTIONS (no cable is specified in CONNECTIONS.md 6; stated in README):
#   coax: RG316-class PTFE pigtail, 1.0 m, Z0 50 ohm, velocity 0.695,
#         loss 0.5 dB/m at 100 MHz scaled with sqrt(f) (conservative: about
#         2 x the usual RG316/RG174 data). The ladder has a constant R, set
#         for the frequency of the scenario.
#   RJ45: CAT5e U/UTP, 2.0 m, 24 AWG (0.084 ohm/m per conductor), 100 ohm
#         per pair (50 ohm per conductor to the reference), velocity 0.64.
COAX_LEN = 1.0
COAX_VF = 0.695
COAX_DB_100M = 0.5
RJ_LEN = 2.0
RJ_R = 0.084
RJ_VF = 0.64


def coax_r_per_m(f):
    """Series resistance per metre that gives the assumed loss at f."""
    db = COAX_DB_100M * math.sqrt(max(f, 1e5) / 100e6)
    return 2 * 50.0 * db / 8.686


# ---------------------------------------------------------------- netlists
def dnp_refs(sch):
    def refs(extra):
        out = subprocess.run(["kicad-cli", "sch", "export", "bom", sch, "-o", "/dev/stdout",
                              "--fields", "Reference", "--group-by", ""] + extra,
                             capture_output=True, text=True, timeout=120).stdout
        s = set()
        for row in list(csv.reader(io.StringIO(out)))[1:]:
            for r in row[0].split(","):
                s.add(r.strip())
        return s
    return refs([]) - refs(["--exclude-dnp"])


def export(board):
    """Export one board, return (body lines, include set, unmodelled, dnp)."""
    d, proj = sim.BOARDS[board]
    sch = os.path.join(sim.HW, d, proj + ".kicad_sch")
    os.makedirs(WORK, exist_ok=True)
    keep = os.path.join(WORK, proj + ".cir")
    if os.environ.get("XQSDR_SYS_REUSE") and os.path.exists(keep):
        # one export for a set of runs (the schematics change while they run)
        raw = open(keep).read()
    else:
        tmp = os.path.join(WORK, f"{proj}.{os.getpid()}.cir")
        r = subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "spice", sch,
                            "-o", tmp], capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise SystemExit(r.stdout + r.stderr)
        raw = open(tmp).read()
        os.replace(tmp, keep)
    text, unmod = sim.fix(raw, board)
    dnp = dnp_refs(sch)
    body, inc, removed = [], [], []
    for line in text.splitlines():
        t = line.split()
        if not t:
            continue
        if t[0].lower() == ".title":
            continue
        if t[0].lower() == ".include":
            inc.append(line.strip())
            continue
        ref = t[0][1:] if t[0][:1] in "Xx" else t[0]
        if ref in dnp:
            removed.append(ref)
            body.append("* DNP: " + line)
            continue
        body.append(line)
    return body, inc, unmod, removed


def _nodes_idx(toks):
    """Indices of the node tokens of an element line."""
    k = toks[0][0].upper()
    if k in "RCLVIDEBGFH":
        return [1, 2] if k not in "EG" else [1, 2, 3, 4]
    if k == "X":
        plain = [i for i, t in enumerate(toks) if "=" not in t]
        return plain[1:-1]
    raise ValueError("element type not handled: " + toks[0])


def rename(lines, pfx=PFX):
    """Prefix nets and element names; also the names of .model lines that
    the netlist itself defines (KiCad writes them for parts with inline
    model parameters, for example '.model __D4005 D' + continuation)."""
    models = {}
    for line in lines:
        t = line.split()
        if len(t) >= 2 and t[0].lower() == ".model":
            models[t[1].upper()] = "__pb" + t[1].lstrip("_")
    out = []
    for line in lines:
        s = line.strip()
        if s.lower().startswith(".model"):
            t = s.split()
            t[1] = models[t[1].upper()]
            out.append(" ".join(t))
            continue
        if not s or s[0] in "*.+":
            out.append(line)
            continue
        toks = s.split()
        for i in _nodes_idx(toks):
            if toks[i].upper() not in ("GND", "0"):
                toks[i] = pfx + toks[i]
        toks = [models.get(x.upper(), x) for x in toks]
        toks[0] = toks[0][0] + "pb" + toks[0][1:]
        out.append(" ".join(toks))
    return out


def led_polarity(lines):
    """WORKAROUND (README M4): the PA LEDs (D4003-D4005, Device:LED, pin 1 =
    K) are exported with the cathode net first, so the SPICE diode is
    reversed and the 2N7002 drain nodes float (singular matrix in the
    transmit operating point). A D line whose first node ends in _K and
    second in _A, or whose first node is GND and second ends in _A, is
    swapped to anode-first. Remove this when the generator sets Sim.Pins.
    Off by default (XQSDR_SYS_LEDFIX=1 turns it on): with the LEDs forward
    the transmit .op from the settle .nodeset did not converge (2026-12-11
    snapshot, 20 m and 6 m); with them reversed it converged on 20 m."""
    out, fixed = [], []
    for line in lines:
        t = line.split()
        if t and t[0][:1] in "Dd" and len(t) >= 4 and t[2].upper().endswith("_A") and \
                (t[1].upper().endswith("_K") or t[1].upper() in ("GND", "0")):
            t[1], t[2] = t[2], t[1]
            fixed.append(t[0])
            line = " ".join(t)
        out.append(line)
    return out, fixed


_CACHE = {}


def boards(probe=True):
    """(main lines, PA lines (renamed), includes, info). Cached per process."""
    if "b" not in _CACHE:
        t0 = time.time()
        mb, mi, mu, md = export("main")
        pb, pi, pu, pd = export("pa")
        fixed = []
        if os.environ.get("XQSDR_SYS_LEDFIX"):
            pb, fixed = led_polarity(pb)
        if probe:
            pb = PB.probe_devices("\n".join(pb)).splitlines()
        pb = rename(pb)
        inc = []
        for x in mi + pi:
            if x not in inc:
                inc.append(x)
        info = {"led_polarity_fixed": fixed,
                "main_unmodelled": mu, "pa_unmodelled": pu, "main_dnp": len(md),
                "pa_dnp": len(pd), "export_s": round(time.time() - t0, 1),
                "main_lines": len(mb), "pa_lines": len(pb)}
        _CACHE["b"] = (mb, pb, inc, info)
    return _CACHE["b"]


# ---------------------------------------------------------------- cables
def line(name, a, b, length, z0, vf, r_per_m, n_per_m, gpa=True, plug=None):
    """Lumped lossy line from node a (main board) to node b (PA board).
    plug: node of a 0..1 control voltage; the PA end opens at 0 (unplug)."""
    n = max(2, int(round(n_per_m * length)))
    td = length / (vf * 3e8)
    L, C, R = z0 * td / n, td / (z0 * n), r_per_m * length / n
    out = [f"* line {name}: {length} m, Z0 {z0}, td {td * 1e9:.2f} ns, R {r_per_m * length:.3f} ohm"]
    prev = a
    for k in range(n):
        m, nx = f"int_{name}_m{k}", f"int_{name}_n{k + 1}"
        out += [f"R{name}_{k} {prev} {m} {R:.5g}", f"L{name}_{k} {m} {nx} {L:.5g}",
                f"C{name}_{k} {nx} 0 {C:.5g}"]
        prev = nx
    end = prev
    if plug:
        out.append(f"B{name}_plug {end} int_{name}_p I = V({end},int_{name}_p)*"
                   f"(1e3*V({plug}) + 1e-9)")
        end = f"int_{name}_p"
    if gpa:
        out.append(f"E{name}_g {end} {b} int_gpa 0 1")
    else:
        out.append(f"V{name}_g {end} {b} 0")
    return out


def cables(f_rf=14.2e6, plug=None, gpa_src="Vgpa int_gpa 0 dc 0"):
    """All interconnect lines. f_rf sets the coax loss. plug: control node
    for the RJ45 connector (1 = plugged). gpa_src: the PA ground offset."""
    rc = coax_r_per_m(f_rf)
    L = [f"* ---- interconnect (system.py cables, f_rf {f_rf / 1e6:.2f} MHz, coax R {rc:.2f} ohm/m)",
         gpa_src]
    L += line("cxtx", "RF_HF_TX_OUT", PFX + "RF_HF_TX_OUT", COAX_LEN, 50, COAX_VF, rc, 10)
    L += line("cxrx", "RF_HF_RX_IN", PFX + "RF_HF_RX_IN", COAX_LEN, 50, COAX_VF, rc, 10)
    L += line("cxcp", "RF_PAIF_CPL_J", PFX + "RF_CPL_IN", COAX_LEN, 50, COAX_VF, rc, 10)
    for net in ("PA_RS485_A", "PA_RS485_B", "PA_PTT_A", "PA_PTT_B", "PA_INTLK_SRC",
                "PA_INTLK_RET"):
        L += line("rj_" + net.lower()[3:], net, PFX + net, RJ_LEN, 50, RJ_VF, RJ_R, 2,
                  plug=plug)
    # cable shield (main end 0 ohm to GND, PA end 1 nF to GND): 2 m braid
    L += [f"Rrj_sh PAIF_SHIELD int_rj_sh 0.05", f"Lrj_sh int_rj_sh int_rj_sh2 1u"]
    if plug:
        L.append(f"Brj_sh_plug int_rj_sh2 {PFX}PAIF_SHIELD I = V(int_rj_sh2,{PFX}PAIF_SHIELD)*"
                 f"(1e3*V({plug}) + 1e-9)")
    else:
        L.append(f"Vrj_sh int_rj_sh2 {PFX}PAIF_SHIELD 0")
    return L


# ---------------------------------------------------------------- outside world
def fpga(pins, cfg="int_cfg", vccio="3V3_D"):
    """FPGA outputs. pins: {net: PWL text of the logic level (0/1)}.
    Before configuration (V(cfg) = 0) each pin has only the weak
    pull-down (150 uA max, FPGA-DS-02012 v3.4 Table 3.7); after it a
    30 ohm driver to the level x VCCIO."""
    # VCCIO through a VCVS copy of the rail (one node for all pin drivers)
    vio = "int_vio_" + vccio.lower()
    L = [f"Evio_{vccio.lower()} {vio} 0 {vccio} 0 1"]
    for net, pwl in pins.items():
        n = net.lower()
        L += [f"Vlv_{n} int_lv_{n} 0 PWL({pwl})" if not pwl.startswith("dc") else
              f"Vlv_{n} int_lv_{n} 0 {pwl}",
              f"Cfp_{n} {net} 0 5p",
              f"Bfpd_{n} {net} 0 I = 150u*tanh(V({net})/0.05)",
              f"Bfdr_{n} 0 {net} I = V({cfg})*(V(int_lv_{n})*V({vio}) - V({net}))/30"]
    return L


def mcu(pins, on="int_mcu_on", vdd=PFX + "PA_3V3"):
    """PA MCU outputs (STM32G031 not modelled). pins: {PA net (no prefix):
    PWL text of the level 0..1 (fraction of VDD)}. High impedance (1 nS)
    while V(on) = 0 (reset, no supply)."""
    L = []
    for net, pwl in pins.items():
        n, node = net.lower(), PFX + net
        L += [f"Vmv_{n} int_mv_{n} 0 PWL({pwl})" if not pwl.startswith("dc") else
              f"Vmv_{n} int_mv_{n} 0 {pwl}",
              f"Bmdr_{n} 0 {node} I = (V({on})/50 + 1e-9)*(V(int_mv_{n})*V({vdd}) - V({node}))"]
    return L


def band_bits(band):
    code = PB.BANDS.index(band) + 1 if band else 0
    return [(code >> k) & 1 for k in range(3)]


def mcu_tx(band, idq=PB.IDQ, en="dc 1"):
    """MCU pin set for transmit on a band: MCU_EN, bias PWM (DC average),
    band code, RS-485 receive (DE low, TX idle high)."""
    bits = band_bits(band)
    duty = PB.pwm_for(idq) / PB.VDD3
    p = {"PA_MCU_EN": en, "PA_BIAS_PWM": f"dc {duty:.4f}",
         "PA_BAND_A": f"dc {bits[0]}", "PA_BAND_B": f"dc {bits[1]}",
         "PA_BAND_C": f"dc {bits[2]}", "PA_RS485_DE": "dc 0", "PA_RS485_TX": "dc 1"}
    return p


def dac_drive(f, dbfs, sinc=True, delay=0.0):
    """AD9744 data pins: mid code on D0..D12, a sine on D13 (conv.lib
    AD9744: 3.3 V on D13 = full-scale sine). dbfs: digital amplitude.
    sinc: multiply by the zero-order-hold loss at f (160 MSPS)."""
    a = 3.3 * 10 ** (dbfs / 20.0)
    if sinc:
        x = math.pi * f / 160e6
        a *= math.sin(x) / x
    L = [f"Vdac{i} DAC_D{i} 0 dc 1.65" for i in range(13)]
    L.append(f"Vdac13 DAC_D13 0 dc 1.65 sin(1.65 {a:.6g} {f:.6g} {delay})")
    return L


def world(band="30-20m", t_on=1.2e-3, t_cfg=2e-3, t_mcu=3e-3, ptt="dc 1", adcb="dc 0",
          vin="13.8", ant="Rant PB_PA_ANT PB_PA_ANT_SH 50", plug=None, f_rf=14.2e6,
          gpa_src="Vgpa int_gpa 0 dc 0", mcu_en=None, dac_mid=True):
    """Both boards in their operating state for the control scenarios.
    Main rails are stubs that ramp 0.2 -> t_on (deck ramp=(0.2m, t_on));
    the PA supply ramps in the same time (vin: a number or a full source
    line). FPGA configured at t_cfg (interlock source high, PTT from the
    'ptt' level, ADCB_SEL from 'adcb'); PA MCU running at t_mcu
    (PA_MCU_EN high, band code, bias PWM)."""
    L = [f"Vcfg int_cfg 0 pwl(0 0 {t_cfg} 0 {t_cfg + 1e-6} 1)",
         f"Vmcu int_mcu_on 0 pwl(0 0 {t_mcu} 0 {t_mcu + 1e-6} 1)"]
    if vin.startswith("V"):
        L.append(vin)
    else:
        L.append(f"Vin_raw PB_PA_VIN_RAW 0 pwl(0 0 0.2m 0 {t_on} {vin})")
    L.append(ant)
    L += cables(f_rf=f_rf, plug=plug, gpa_src=gpa_src)
    L += fpga({"PA_PTT_N": ptt, "PA_INTLK_DRV": "dc 1", "PA_RS485_DE": "dc 0",
               "PA_RS485_TX": "dc 1", "ADCB_SEL": adcb, "DAC_IF_SEL": "dc 0",
               "DAC_IQ_SEL": "dc 0", "DAC_SLEEP": "dc 0"})
    p = mcu_tx(band)
    if mcu_en:
        p["PA_MCU_EN"] = mcu_en
    L += mcu(p)
    if dac_mid:
        L += [f"Bdacm{i} DAC_D{i} 0 V = 0.5*V(int_vio_3v3_a)" for i in range(14)]
        L.append("Evio_3v3_a int_vio_3v3_a 0 3V3_A 0 1")
    return L


def nodeset_pa(tx=True, band="60-40m", vin=13.8):
    """pa_bench.nodeset() with the PB_ prefix."""
    ns = PB.nodeset(tx=tx, vin=vin, band=band)
    return re.sub(r"v\((\w+)\)", lambda m: f"v({PFX.lower()}{m.group(1)})", ns)


# ---------------------------------------------------------------- run
def deck(name, bench, rails=None, clk=0, probe=True, ramp=None):
    """Full deck text: includes, both boards, bench lines.
    rails: ideal stub sources on main-board rails (sim.stub_rails, board
    input not powered). ramp=(t0, t1): the stubs ramp from 0 V (the
    operating point at t = 0 is then the unpowered system)."""
    mb, pb, inc, info = boards(probe)
    main = "\n".join(mb) + "\n"
    stubs = ""
    if rails:
        stubs = sim.stub_rails(main, rails, powered=False)
        if ramp:
            stubs = re.sub(r" dc (\S+)$", lambda m: f" pwl(0 0 {ramp[0]} 0 {ramp[1]} {m.group(1)})",
                           stubs, flags=re.M)
        main = sim.body_off(main, {m.group(1).upper() for m in
                                   re.finditer(r"^Vstub_\S+\s+(\S+)\s", stubs, re.M)})
    parts = [f"* xqsdr complete system: {name}", *inc,
             "* ======== main board", main,
             "* ======== PA board (nets PB_*)", "\n".join(pb),
             "* ======== bench", ".option rshunt=1e12", f".param clk_en={clk}",
             stubs, bench.strip(), ".end"]
    return "\n".join(parts) + "\n"


def run(name, bench, rails=None, timeout=3600, clk=0, ramp=None):
    """Write the deck into OUT, run ngspice, parse 'name = value' lines."""
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name + ".cir")
    open(path, "w").write(deck(name, bench, rails, clk, ramp=ramp))
    log = os.path.join(OUT, name + ".log")
    t0 = time.time()
    subprocess.run(["ngspice", "-b", path, "-o", log], capture_output=True, text=True,
                   timeout=timeout)
    dt = time.time() - t0
    res = {}
    txt = open(log, errors="replace").read()
    for ln in txt.splitlines():
        m = re.match(r"^\s*([A-Za-z_][\w]*)\s*=\s*([-+0-9.eE]+)", ln)
        if m:
            try:
                res[m.group(1).lower()] = float(m.group(2))
            except ValueError:
                pass
    errs = [ln.strip() for ln in txt.splitlines()
            if re.search(r"error|fatal|timestep too small|source stepping failed", ln, re.I)
            and "failed:" not in ln.lower()[:0]]
    res["_errors"] = errs
    res["_log"] = log
    res["_runtime_s"] = round(dt, 1)
    return res


def check(res, limits, title=""):
    """sim.check plus the run time."""
    ok = sim.check(res, limits, title)
    print(f"   run time {res.get('_runtime_s')} s, log {os.path.relpath(res['_log'], SIM)}")
    return ok


def fourier(out, name):
    """{harmonic: magnitude} from an ngspice fourier table."""
    i = out.find(f"Fourier analysis for {name}")
    if i < 0:
        return {}
    seg = out[i + 10:]
    j = seg.find("Fourier analysis for")
    seg = seg[:j] if j >= 0 else seg
    rows = re.findall(r"^\s*(\d)\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)\s", seg, re.M)
    return {int(k): float(m) for k, _, m in rows}


if __name__ == "__main__":
    mb, pb, inc, info = boards()
    print(info)


# ---------------------------------------------------------------- waveforms
def wr(path, vecs):
    """Control lines that write the vectors to a text table (one time column)."""
    return ["set wr_singlescale", "set wr_vecnames", "option numdgt=7",
            f"wrdata {path} " + " ".join(vecs)]


def load_wr(path):
    """{name: list} from a wrdata file (header line with the vector names)."""
    import numpy as np
    with open(path) as f:
        head = f.readline().split()
    data = np.loadtxt(path, skiprows=1)
    return {h.lower(): data[:, i] for i, h in enumerate(head)}


def t_cross(t, y, level, rise=True, after=0.0):
    """First time after 'after' at which y crosses level (linear interp.)."""
    import numpy as np
    i0 = int(np.searchsorted(t, after))
    for i in range(max(i0, 1), len(t)):
        a, b = y[i - 1], y[i]
        if (rise and a < level <= b) or (not rise and a > level >= b):
            return t[i - 1] + (level - a) * (t[i] - t[i - 1]) / (b - a)
    return None


def win(t, y, t0, t1, fn="max"):
    import numpy as np
    m = (t >= t0) & (t <= t1)
    if not m.any():
        return None
    return float(getattr(np, fn)(y[m]))


def report(rows, title):
    """rows: [(item, value, lo, hi, unit)]. Print PASS/FAIL/info lines,
    return (ok, list of dicts)."""
    ok, out = True, []
    print(f"== {title}")
    for item, v, lo, hi, unit in rows:
        if lo is None and hi is None:
            st = "info"
        else:
            good = v is not None and (lo is None or v >= lo) and (hi is None or v <= hi)
            st = "PASS" if good else "FAIL"
            ok &= good
        vs = "None" if v is None else (f"{v:.4g}")
        print(f"   {st:4s}  {item:44s} = {vs:>11} {unit:5s} limits [{lo}, {hi}]")
        out.append({"item": item, "value": v, "lo": lo, "hi": hi, "unit": unit, "status": st})
    return ok, out


# ---------------------------------------------------------------- TX state cache
def read_raw_last(path):
    """Last point of each node voltage in an ascii raw file:
    {node name (lower case): volts}. Branch currents are skipped."""
    names, vals = [], []
    with open(path, errors="replace") as f:
        lines = f.read().splitlines()
    i = 0
    nvar = npts = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("No. Variables:"):
            nvar = int(ln.split()[-1])
        elif ln.startswith("No. Points:"):
            npts = int(ln.split()[-1])
        elif ln.startswith("Variables:"):
            names = [lines[i + 1 + k].split()[1] for k in range(nvar)]
            i += nvar
        elif ln.startswith("Values:"):
            data = " ".join(lines[i + 1:]).split()
            # each point: index then nvar values
            step = nvar + 1
            last = data[(npts - 1) * step:(npts) * step]
            vals = [float(x) for x in last[1:]]
            break
        i += 1
    out = {}
    for n, v in zip(names, vals):
        if n.lower() == "time" or "#branch" in n.lower() or n.lower().startswith("i("):
            continue
        n = n[2:-1] if n.lower().startswith("v(") else n
        out[n.lower()] = v
    return out


def settle(band, f_rf, name=None, t_end=60e-3, ptt_on=10e-3):
    """Run the system from power-up to the steady transmit state (PTT at
    10 ms, bias servo settled), no RF. Return the path of a .nodeset file
    with every node voltage at t_end. The RF benches start from this
    operating point (.nodeset, then .op)."""
    name = name or f"settle_{band.replace('-', '')}"
    raw = os.path.join(OUT, name + ".raw")
    ptt = f"0 1 {ptt_on} 1 {ptt_on + 1e-6} 0"
    adcb = f"0 0 {ptt_on} 0 {ptt_on + 1e-6} 1"
    L = world(band=band, ptt=ptt, adcb=adcb, f_rf=f_rf)
    L += [".options method=gear reltol=1e-3 abstol=1e-9 itl4=200",
          ".control", f"tran 10u {t_end} {t_end - 30e-6} 10u",
          "set filetype=ascii", f"write {raw}", ".endc"]
    res = run(name, "\n".join(L), rails=MAIN_RAILS, ramp=(0.2e-3, 1.2e-3))
    vals = read_raw_last(raw)
    ns = os.path.join(OUT, name + ".nodeset")
    with open(ns, "w") as f:
        items = [f"v({k})={v:.9g}" for k, v in sorted(vals.items())]
        f.write(f"* {name}: operating point at {t_end * 1e3:.0f} ms ({len(items)} nodes)\n")
        for k in range(0, len(items), 6):
            f.write(".nodeset " + " ".join(items[k:k + 6]) + "\n")
    return ns, res


def tx_static(band, f_rf, ant="Rant PB_PA_ANT PB_PA_ANT_SH 50", gpa_src="Vgpa int_gpa 0 dc 0"):
    """Bench lines of the transmit state with DC sources (the state that
    settle() reached): stubs are DC (deck without ramp), configured FPGA
    with PTT on and ADCB_SEL high, MCU running."""
    L = world(band=band, ptt="dc 0", adcb="dc 1", vin="Vin_raw PB_PA_VIN_RAW 0 dc 13.8",
              ant=ant, f_rf=f_rf, gpa_src=gpa_src, dac_mid=False)
    L = [x.replace("pwl(0 0 2e-3 0 2.001e-3 1)", "dc 1") for x in L]
    L = [("Vcfg int_cfg 0 dc 1" if x.startswith("Vcfg ") else
          "Vmcu int_mcu_on 0 dc 1" if x.startswith("Vmcu ") else x) for x in L]
    # node of settle() (DAC mid-code helper), kept so that the .nodeset matches
    L.append("Evio_3v3_a int_vio_3v3_a 0 3V3_A 0 1")
    return L
