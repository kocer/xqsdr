# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Common setup for the PA board benches (bench_pa_*.py).

The netlist is the complete PA schematic (sim.netlist("pa")). These helpers
add the outside world:
  - DC input: PA_VIN_RAW (13.8 V default, a lead-acid supply level).
  - Main board: PTT pair (THVD1450 driver, Thevenin 1.65 V +- 1.45 V,
    12 ohm per output), interlock source (3.3 V through 470 ohm) and
    return (470 ohm + 10 kohm to GND), RX return input and coupler
    sample input (50 ohm each), HF TX drive (50 ohm source).
  - MCU pins: PA_MCU_EN, PA_BIAS_PWM (as its DC average: duty x 3.3 V; the
    15.6 kHz ripple is below 10 uV after the filter), band code on
    PA_BAND_A/B/C (TCA9534 outputs).
  - Antenna: a load from PA_ANT to PA_ANT_SH (the shell island: the
    current returns through the coupler shunt).
probe_devices() adds 0 V sources in series with the two drains, so a
bench can measure the drain current of each device.
"""
import math
import re

import sim

BANDS = ["160m", "80m", "60-40m", "30-20m", "17-15m", "12-10m", "6m"]
CENTRE = {"160m": 1.9e6, "80m": 3.75e6, "60-40m": 7.1e6, "30-20m": 14.2e6,
          "17-15m": 21.2e6, "12-10m": 28.5e6, "6m": 52e6}
EDGES = {"160m": (1.8e6, 2.0e6), "80m": (3.5e6, 4.0e6), "60-40m": (5.25e6, 7.3e6),
         "30-20m": (10.1e6, 14.35e6), "17-15m": (18.068e6, 21.45e6),
         "12-10m": (24.89e6, 29.7e6), "6m": (50e6, 54e6)}
VDD3 = 3.3
SET_PER_A = 0.4                 # V per A at PA_ISNS (20 mohm x 20 V/V)
PWM_DIV = 10.0 / 50.1           # PWM average to PA_BIAS_SET (sheet 04: 10k-30.1k-10k)
IDQ = 1.50                      # design Idq per device (DECISIONS 6.2), 91 % PWM


def pwm_for(idq):
    """DC average of the bias PWM pin for a quiescent current per device.
    Not above 100 % duty (3.3 V): the hardware limit is 1.647 A nominal
    (1.57-1.72 A, sheet 04). The design Idq 1.50 A is 91 % duty."""
    return min(idq * SET_PER_A / PWM_DIV, VDD3)


def netlist(probe=True):
    text, unmod = sim.netlist("pa")
    if unmod:
        raise SystemExit("parts without a model: " + " ".join(unmod))
    if probe:
        text = probe_devices(text)
    return text


def probe_devices(text):
    """0 V source in series with each PD55015 drain: I(Vmd1), I(Vmd2)."""
    out = []
    for line in text.splitlines():
        m = re.match(r"^(XQ\d+)\s+(PA_D_(\d))\s+(\S+)\s+(\S+)\s+PD55015(.*)$", line.strip(), re.I)
        if m:
            n = m.group(3)
            out.append(f"Vmd{n} {m.group(2)} int_dm{n} 0")
            out.append(f"{m.group(1)} int_dm{n} {m.group(4)} {m.group(5)} PD55015{m.group(6)}")
        else:
            out.append(line)
    return "\n".join(out) + "\n"


def set_dvt(text, dvt1=0.0, dvt2=0.0):
    """Threshold shift of each device (VGS(Q) spread, Table 4)."""
    def rep(m):
        n = m.group(2)[-1]
        d = dvt1 if n == "1" else dvt2
        return f"{m.group(1)} PD55015 DVT={d}"
    return re.sub(r"^(XQ\d+\s+\S*dm(\d)\s+\S+\s+\S+)\s+PD55015.*$", rep, text, flags=re.M | re.I)


def world(band="60-40m", vin=13.8, ptt=True, mcu_en=True, idq=IDQ, intlk_loop=True,
          ptt_pwl=None, mcu_pwl=None, ptt_open=False):
    """Bench lines for the supply, the main board side and the MCU pins."""
    code = BANDS.index(band) + 1 if band else 0
    bits = [(code >> k) & 1 for k in range(3)]
    L = [f"Vin_raw PA_VIN_RAW 0 dc {vin}"]
    # PTT pair: active = A low / B high (A < B)
    if ptt_pwl:
        L += [f"Vptt_s int_ptt 0 PWL({ptt_pwl})"]
    else:
        L += [f"Vptt_s int_ptt 0 dc {1 if ptt else 0}"]
    L += ["Bptt_a int_pa 0 V = 1.65 - 1.45*V(int_ptt)",
          "Bptt_b int_pb 0 V = 1.65 + 1.45*V(int_ptt)",
          "Rptt_a int_pa PA_PTT_A 12", "Rptt_b int_pb PA_PTT_B 12"]
    if ptt_open:                     # cable unplugged: 10 Mohm instead of the driver
        L = [l.replace(" 12", " 10meg") if l.startswith(("Rptt_a", "Rptt_b")) else l for l in L]
    # interlock: main board source and return
    L += ["Vil_s int_ils 0 dc 3.3", "Ril_s int_ils PA_INTLK_SRC 470",
          "Ril_r PA_INTLK_RET int_ilr 470", "Ril_g int_ilr 0 10k"]
    if not intlk_loop:
        L = [l for l in L if not l.startswith("Ril_s")]
    # MCU
    if mcu_pwl:
        L += [f"Vmcu_en int_mcu 0 PWL({mcu_pwl})"]
    else:
        L += [f"Vmcu_en int_mcu 0 dc {VDD3 if mcu_en else 0}"]
    L += ["Rmcu_en int_mcu PA_MCU_EN 50",
          f"Vpwm int_pwm 0 dc {pwm_for(idq):.4f}", "Rpwm int_pwm PA_BIAS_PWM 50"]
    for k, net in enumerate(("PA_BAND_A", "PA_BAND_B", "PA_BAND_C")):
        L += [f"Vband{k} int_band{k} 0 dc {VDD3 * bits[k]}", f"Rband{k} int_band{k} {net} 50"]
    # main board inputs on the RX return and the coupler sample
    L += ["Rrx_in RF_HF_RX_IN 0 50", "Rcpl_in RF_CPL_IN 0 50"]
    return "\n".join(L)


def drive(f, p_dbm, delay=0.0, src="sin"):
    """50 ohm source on RF_HF_TX_OUT with p_dbm available power."""
    a = 2 * math.sqrt(2 * 50 * 10 ** (p_dbm / 10) / 1000)
    return f"Vrf int_rf 0 dc 0 sin(0 {a:.6g} {f:.6g} {delay})\nRrf int_rf RF_HF_TX_OUT 50"


def load_r(r=50.0):
    return f"Rload PA_ANT PA_ANT_SH {r}"


def opts():
    return (".options method=gear reltol=1e-4 abstol=1e-9 vntol=1e-5 itl1=1000 itl4=200 "
            "gminsteps=40 srcsteps=60")


def nodeset(tx=True, vin=13.8, isns=0.60, vg=4.03, band="60-40m"):
    """Initial guesses for the DC operating point (Newton does not find the
    transmit state of the servo loops and the logic from zero). The
    operating point itself is exact; this only gives the start values."""
    if not tx:
        return f""".nodeset v(pa_vin)={vin - 0.05} v(pa_vin_f)={vin - 0.03} v(pa_vdrain)=0 v(pa_df_1)=0
+ v(pa_df_2)=0 v(int_dm1)=0 v(int_dm2)=0 v(pa_tx_en)=0 v(pa_bias_en)=0 v(pa_kill)=8.2
+ v(pa_v8)=8.24 v(pa_5v)=5.09 v(pa_3v3)=3.3 v(pa_v8_drv)=0 v(pa_drv_out)=0 v(pa_bias_1)=0.02
+ v(pa_bias_2)=0.02 v(pa_g_1)=0.02 v(pa_g_2)=0.02 v(pa_srv_o_1)=0.66 v(pa_srv_o_2)=0.66
+ v(pa_srv_n_1)=0.66 v(pa_srv_n_2)=0.66 v(pa_isns_1)=0 v(pa_isns_2)=0 v(pa_dsw_g)={vin - 0.05}
+ v(pa_dsw_pd)={vin / 2} v(pa_tr_coil)=5.08 v(pa_clamp)=0 v(pa_ptt_act)=0 v(pa_ptt_rx_n)=3.3
+ v(pa_ptt_a)=1.0 v(pa_ptt_b)=1.0 v(pa_tx_dly)=0.1
+ v(pa_clamp_sns)=0 v(pa_refl_th)=0.33 v(pa_refl_ref)=1.0 v(pa_ntc_open_th)=0.033
{coils(band)}"""
    v = vin - 0.1
    return f""".nodeset v(pa_vin)={vin - 0.05} v(pa_vin_f)={vin - 0.03} v(pa_vdrain)={v} v(pa_df_1)={v - 0.05}
+ v(pa_df_2)={v - 0.05} v(int_dm1)={v - 0.1} v(int_dm2)={v - 0.1}
+ v(pa_bias_1)={vg} v(pa_bias_2)={vg} v(pa_srv_o_1)={vg} v(pa_srv_o_2)={vg} v(pa_g_1)={vg} v(pa_g_2)={vg}
+ v(pa_tx_en)=3.3 v(pa_bias_en)=3.3 v(pa_kill)=0 v(pa_intlk_ok)=3.3 v(pa_intlk_drv)=3.3 v(pa_fault_n)=3.3
+ v(pa_fault)=0 v(pa_intlk_coil)=0 v(pa_tr_coil)=0 v(pa_v8)=8.24 v(pa_5v)=5.09 v(pa_3v3)=3.3
+ v(pa_v8_drv)=8.24 v(pa_isns_1)={isns} v(pa_isns_2)={isns} v(pa_dsw_g)={v / 2} v(pa_dsw_pd)=0
+ v(pa_clamp)={v} v(pa_ptt_act)=3.3 v(pa_ptt_rx_n)=0 v(pa_tx_dly)=3.3
+ v(pa_clamp_sns)={v * 0.08551:.3f} v(pa_refl_th)=0.33 v(pa_refl_ref)=1.0 v(pa_ntc_open_th)=0.033
{coils(band)}"""


TAGS = {"160m": "160", "80m": "80", "60-40m": "6040", "30-20m": "3020", "17-15m": "1715",
        "12-10m": "1210", "6m": "6"}


def coils(band):
    """Nodeset line for the band relay coils and decoder outputs."""
    parts = [f"v(pa_band_y0)={0 if band else 3.3}"]
    for i, b in enumerate(BANDS):
        on = b == band
        parts.append(f"v(pa_lpf_coil_{TAGS[b]})={0.1 if on else 5.08}")
        parts.append(f"v(pa_band_y{i + 1})={3.3 if on else 0}")
    return "+ " + " ".join(parts)
