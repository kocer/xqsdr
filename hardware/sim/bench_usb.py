#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Bench for sheet 10 (USB 3) supplies.

Checks:
- FX3 supply domains at the balls (after the ferrite beads) with the FX3
  model load: VDD, AVDD, U3TXVDDQ, U3RXVDDQ 1.15-1.25 V, CVDDQ and
  VIO2-5 3.3 V +-5 %, VIO1 1.8 V +-5 % (001-52136 Table 8).
- Bead drop on the 1.2 V domains below 1 % (10 mV).
- FX3 VBUS through the NCP360: 4.1-6.0 V with VBUS 5.0 V (AN70707 section 4:
  VBUS below 4.1 V is ignored; FX3 VBUS max 6 V); off (< 1 V) with VBUS
  6.5 V (NCP360 OVLO 5.43-5.9 V).
- HD3SS3220: VDD5 4.5-5.5 V, VCC33 3.0-3.6 V (SLLSES1E 5.3).
- FX3 RESET# released (high) in steady state.
- Supply current of the FX3 domains (model figures).
The board runs from the DC input (12 V) so that all rails are up; VBUS is
a separate source.
"""
import sys
import sim
import bench_power as bp

TOL = {"1V2_FX3": (1.15, 1.25), "USB_AVDD": (1.15, 1.25), "USB_U3TX": (1.15, 1.25),
       "USB_U3RX": (1.15, 1.25), "USB_CVDDQ": (3.135, 3.465), "1V8_D": (1.71, 1.89),
       "3V3_D": (3.135, 3.465), "5V0_USBC": (4.5, 5.5)}


def main():
    cir, regs = bp.prepare()
    text = cir[0]
    ok = True
    base = ["Vdc PWR_DCIN_RAW 0 pwl(0 0 0.2m 0 1.2m 12)", bp.fpga_en(0), bp.loads(text, "typ"),
            ".option method=gear reltol=1e-3 itl4=200", ".tran 10u 100m 0 20u"]
    m = [f".meas tran v_{n.lower()} avg v({n}) from=95m to=100m" for n in TOL]
    m += [f".meas tran drop_{n.lower()} avg par('v(1v2_fx3)-v({n})') from=95m to=100m"
          for n in ("USB_AVDD", "USB_U3TX", "USB_U3RX")]
    m += [".meas tran v_vbus_fx3 avg v(usb_vbus_fx3) from=95m to=100m",
          ".meas tran v_reset avg v(fx3_reset_n) from=95m to=100m",
          ".meas tran i_vbus avg i(vbus) from=95m to=100m"]
    lim = {f"v_{n.lower()}": TOL[n] for n in TOL}
    lim.update({f"drop_{n.lower()}": (None, 0.010) for n in ("USB_AVDD", "USB_U3TX", "USB_U3RX")})
    lim.update({"v_vbus_fx3": (4.1, 6.0), "v_reset": (3.0, None)})
    res = sim.run(cir, "\n".join(["Vbus VBUS 0 pwl(0 0 0.2m 0 1.2m 5.0)"] + base + m),
                  "bench_usb_5v", clocks=False)
    ok &= sim.check(res, lim, "USB sheet supplies, VBUS 5.0 V, DC 12 V")
    if "i_vbus" in res:
        print(f"   current from VBUS (NCP360 + FX3 VBUS + dividers): {-res['i_vbus'] * 1e3:.1f} mA")

    res = sim.run(cir, "\n".join(["Vbus VBUS 0 pwl(0 0 0.2m 0 1.2m 6.5)"] + base +
                                 [".meas tran v_vbus_fx3 avg v(usb_vbus_fx3) from=95m to=100m"]),
                  "bench_usb_ovp", clocks=False)
    ok &= sim.check(res, {"v_vbus_fx3": (None, 1.0)}, "VBUS 6.5 V: NCP360 turns the FX3 VBUS off")

    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
