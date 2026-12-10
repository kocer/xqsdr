#!/usr/bin/env python3
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""
xqsdr / clock and power symbols.

Parts: SiT9365 (7050, LVDS), LMK00105, TG2520SMN (40 MHz TCXO),
TPS2121, TPS2553, PD55015-E.

Each symbol cites the datasheet page and table for its pin numbers.
Each symbol names its footprint. The self-check (run this file) reads
the footprint file and compares its pad numbers with the symbol pin
numbers. A pin with no pad, or a pad with no pin, stops the check.

Stock KiCad symbols that we checked and use as they are (no symbol here):
  Regulator_Switching:TPS62130 / TPS62133   (TPS62133 = fixed 5.0 V)
  Regulator_Linear:LP5907MFX-x.x            (SOT-23-5)
  Regulator_Linear:TPS7A20xxxDBV / xxxDQN
  Interface_UART:THVD1450D                  (do NOT use THVD1450DR: DRB footprint)
  MCU_ST_STM32G0:STM32G031F8Px              (TSSOP-20)
  Analog_DAC:AD9744                         (TSSOP-28)
  RF_GPS:MAX-M10S                           (pin 15 is VIO_SEL, not reserved)
"""
import os
import re

from gen_symbols import pin, build


# ====================================================================
# SiT9365AI-2E2-33E160.000000 — LVDS MEMS XO, 160 MHz, 7.0x5.0 mm
# SiTime SiT9365 datasheet Rev 1.11 (1 Jan 2023).
#   Part code (p.2): A = rev, I = -40..85 C, 2 = LVDS,
#   E = 7.0x5.0 mm WITH CENTER PAD, 2 = +-25 ppm, 33 = 3.3 V,
#   E = pin 1 is Output Enable. No packing letter = bulk.
#   Pins: Table 7 p.7. Land pattern: p.14.
# ====================================================================
def sit9365_7050():
    """Electrical notes (datasheet Rev 1.11):
    - VDD 3.3 V +-10 %. Idd max 79 mA (LVDS, Table 5). OE low: 58 mA.
    - Decoupling (Table 7 note 6, p.14 note 13): 0.1 uF or more from VDD
      to GND is required. Add 10 uF from VDD to GND for best phase jitter.
    - OE (pin 1): high = output on, low = output Hi-Z. Internal pull-up
      typ. 100 kOhm. If no signal drives pin 1, add a pull-up of
      10 kOhm or less (Table 7 note 5). VIH min 70 % VDD.
    - Pin 2 NC: leave open or connect to GND (better heat flow).
    - Center pad (pad 7): no electrical function. Solder it to GND for
      heat flow (p.14 note 14). The footprint has the 8 vias of p.14.
    - LVDS output (Table 5): VOD 300..450 mV, VOS 1.125..1.375 V,
      tr/tf typ 400 ps (20-80 %). Terminate with 100 Ohm differential
      at the receiver (Fig. 14, single DC termination at the load).
    - Start-up 3.0 ms max.
    """
    P = [pin("1", "OE", "input", "L", 0, 1),
         pin("2", "NC", "passive", "L", 1, 1),
         pin("4", "OUT+", "output", "R", 0, 1),
         pin("5", "OUT-", "output", "R", 1, 1),
         pin("6", "VDD", "power_in", "T", 0, 1),
         pin("3", "GND", "power_in", "B", 0, 1),
         # Center pad. Not connected inside the part. Pad number "7".
         pin("7", "GND", "power_in", "B", 1, 1)]
    return build("SiT9365AI-2E2-33E160", "X",
        "xqsdr:Oscillator_SiTime_PQFV-6-1EP_7.0x5.0mm_P2.54mm",
        "MEMS XO 160 MHz LVDS 3.3V +-25ppm, 7050 with center pad, pin 1 OE",
        "SiT9365AI-2E2-33E160.000000", P)


# ====================================================================
# LMK00105SQX/NOPB — TI LVCMOS fanout buffer, WQFN-24 (RTW0024A)
# TI SNAS579G (Dec 2014), Pin Functions table p.4,
# package RTW0024A (4222815/A) p.25-27.
# ====================================================================
def lmk00105():
    """Electrical notes (SNAS579G):
    - Vdd 2.375..3.45 V. Vddo 1.425 V..Vdd (p.5). Vddo MUST NOT be
      higher than Vdd, also during power-up (7.3.1, ESD diodes conduct).
      Bank A 1.8 V and Vdd 3.3 V: make sure the 1.8 V rail does not
      come up before the 3.3 V rail.
    - Bank A = CLKout0/1, supply pins 2 and 6 (VDDO_A).
      Bank B = CLKout2/3/4, supply pins 14 and 18 (VDDO_B).
      The two pins of one bank are connected inside. Do not leave a
      Vddo pin open and do not ground it (7.3.1 NOTE).
    - Decoupling (9.3): a high-frequency capacitor (example 100 pF)
      very near each Vdd and Vddo pin, same layer as the part.
      Ferrite bead between board supply and chip supply is
      recommended, not required (9.1). Add 0.1 uF + bulk per rail.
    - SEL (pin 22): 0 = CLKin/CLKin*, 1 = OSCin (Table 1). Internal
      pull-down. Connect SEL to GND for the LVDS input.
      When CLKin is selected, the crystal circuit is off. The
      datasheet gives no rule for OSCin/OSCout in that mode. Leave them
      open (assumption, not in the datasheet).
    - OE (pin 24): high = outputs on. Internal pull-down: without a
      pull-up the outputs stay OFF. OE is synchronous to the input clock.
    - LVDS input from SiT9365: DC coupling is allowed. LVDS VOS
      1.125..1.375 V is inside VCM 0.5 V..(Vdd-1.1 V) = 2.2 V at
      VID 350 mV (p.6). VID 0.15..1.5 V (LVDS VOD 0.30..0.45 V).
      Put a 100 Ohm differential resistor near the CLKin pins (10.1.3).
      For best jitter the input slew rate must be 2 V/ns or more (8.1.1);
      LVDS gives about 1 V/ns, so the buffer adds more than 30 fs.
    - Outputs: driver Ro is about 50 Ohm (8.1.2). On a 50 Ohm line no
      series resistor is needed. For Zo > 50 Ohm: Rs = Zo - Ro near the
      pin. Put a 0 Ohm series footprint at each used output (tuning).
      Unused outputs: leave open, no trace (7.3.3.2, 10.1.4).
    - DAP (pad 25) must go to GND (pin table). Footprint has thermal vias
      in the DAP, same as the TI example board layout (d0.2 vias).
    """
    P = [pin("21", "CLKin", "input", "L", 0, 1),
         pin("20", "CLKin*", "input", "L", 1, 1),
         pin("22", "SEL", "input", "L", 3, 1),
         pin("24", "OE", "input", "L", 4, 1),
         pin("9", "OSCin", "input", "L", 6, 1),
         pin("10", "OSCout", "output", "L", 7, 1),
         pin("3", "CLKout0", "output", "R", 0, 1),
         pin("5", "CLKout1", "output", "R", 1, 1),
         pin("13", "CLKout2", "output", "R", 3, 1),
         pin("15", "CLKout3", "output", "R", 4, 1),
         pin("17", "CLKout4", "output", "R", 5, 1),
         pin("8", "VDD", "power_in", "T", 0, 1),
         pin("23", "VDD", "power_in", "T", 1, 1),
         pin("2", "VDDO_A", "power_in", "T", 2, 1),
         pin("6", "VDDO_A", "power_in", "T", 3, 1),
         pin("14", "VDDO_B", "power_in", "T", 4, 1),
         pin("18", "VDDO_B", "power_in", "T", 5, 1)]
    for i, n in enumerate(["1", "4", "7", "11", "12", "16", "19"]):
        P.append(pin(n, "GND", "power_in", "B", i, 1))
    P.append(pin("25", "GND", "power_in", "B", 7, 1))     # DAP
    return build("LMK00105", "U",
        # TI RTW0024A: EP 2.6x2.6 (pad 25), pin pads 0.25x0.6, row 3.8.
        # This stock footprint has EP 2.6x2.6 (exact) and longer pads.
        # Do NOT use Texas_RTW_..._EP2.7x2.7mm (EP from another drawing).
        "Package_DFN_QFN:WQFN-24-1EP_4x4mm_P0.5mm_EP2.6x2.6mm_ThermalVias",
        "Ultra-low jitter LVCMOS fanout buffer, 5 outputs, 2 Vddo banks, WQFN-24",
        "LMK00105SQX/NOPB", P)


# ====================================================================
# TG2520SMN 40 MHz TCXO — Epson X1G0054210307 (40 MHz, 2.66..3.465 V,
# suffix MCGNNM). Epson spec TG2016/2520SMN_EN ver.2.0:
#   ordering table p.3 (40 MHz, VCC 2.66..3.465 V = X1G005421030727;
#   last 2 digits = reel quantity), pins p.2 and p.13,
#   land pattern p.13 (pads 0.8x1.0, centers 2.1 x 1.4).
# ====================================================================
def tg2520smn():
    """Electrical notes (Epson ver.2.0):
    - VCC 3.0 or 3.3 V +-5 % for this code (p.5). Abs max 4.0 V.
      Icc max 1.8 mA (fo <= 40 MHz) or 2.0 mA (fo >= 40 MHz); 40 MHz is
      on the table boundary.
    - Bypass: 0.01..0.1 uF from VCC to GND, as near as possible (p.13).
      No trace between the pads (p.13).
    - Pin 1 is N.C. for the TCXO: leave open or connect to GND.
      It does not work as a ground pin (p.13).
    - Output is CLIPPED SINE, Vpp min 0.8 V, no internal DC block.
      A DC-cut capacitor of 0.01 uF or more on OUT is REQUIRED (p.5).
      Rated load 10 kOhm // 10 pF (9..11 kOhm, 9..11 pF, p.5).
      Frequency change with load +-0.1 ppm for +-10 % load.
      The FPGA cannot take this signal directly: after the DC-cut
      capacitor, bias it to the input threshold (for example an LVDS
      input with a resistor bias network) or use a single-gate
      squarer. Keep the total load near 10 kOhm // 10 pF.
    - Aging 40 MHz: +-0.5 ppm/1st year (24 < fo < 40) or +-1.5 ppm
      (40 < fo < 55). 40 MHz is on the boundary, the spec is unclear.
    """
    P = [pin("1", "NC", "passive", "L", 0, 1),
         pin("3", "OUT", "output", "R", 0, 1),
         pin("4", "VCC", "power_in", "T", 0, 1),
         pin("2", "GND", "power_in", "B", 0, 1)]
    return build("TG2520SMN-40M", "X",
        # Stock footprint checked: Epson land pattern turned 90 degrees,
        # not mirrored. Pin 1 top left, counter-clockwise.
        "Oscillator:Oscillator_SMD_SeikoEpson_TG2520SMN-xxx-xxxxxx-4Pin_2.5x2.0mm",
        "TCXO 40 MHz +-0.5ppm clipped sine 3.0-3.3V, 2.5x2.0mm",
        "X1G0054210307 (TG2520SMN 40.000000MHz MCGNNM)", P)


# ====================================================================
# TPS2121RUXR — TI 2.8..22 V priority power mux, VQFN-HR-12 (RUX0012A)
# TI SLVSEA3F (Aug 2020), Fig. 6-2 (BOTTOM view) + Pin Functions p.4-5,
# land pattern RUX0012A (4224010/A) p.39.
# ====================================================================
def tps2121():
    """Electrical notes (SLVSEA3F):
    - ABS MAX on IN1, IN2, OUT: 24 V (7.1). Operating: 2.8..22 V (7.3).
      OV1, OV2, PR1, CP2, ST: abs max 6 V, operating max 5.5 V.
    - Plan: IN1 = DC input (priority), IN2 = USB VBUS 5 V (fallback).
      Mode XCOMP (10.3, Fig. 10-9: the TI example is 12 V main, 5 V aux,
      the same case as ours). PR1 is a divider from IN1, CP2 is a
      divider from IN2. PR1 > CP2: IN1 drives OUT. PR1 < CP2: IN2.
      CP2 > VREF enables fast switchover (seamless).
        CP2 = IN2 x 5 k / (5 k + 10.2 k) = 1.64 V at 5.0 V (Eq. 12).
        PR1 = IN1 x 5 k / (5 k + 18.2 k): IN1 -> IN2 at 7.6 V (Eq. 13).
        PR1 at 18 V = 3.88 V, at 22 V = 4.74 V: below 5.5 V. OK.
      USB absent: CP2 = 0 V < VREF, PR1 > VREF: IN1 (mode VREF). OK.
      DC absent: PR1 = 0 V, CP2 = 1.64 V: IN2. OK.
      VREF = 1.01/1.06/1.10 V rising (min/typ/max).
    - OV1 (IN1 over-voltage): pin above VREF turns IN1 off at once.
      Set it by the LOWEST max input of the loads on OUT. TPS62130/3:
      VIN operating max 17 V, abs max 20 V (TI SLVSAG7F).
      Thus a 9..18 V DC input does NOT fit TPS62130: 17..18 V is
      outside its operating range. Choices: (a) DC input spec 9..16 V
      and OV1 at about 16.5 V: 10.0 k / 147 k gives 16.6 V typ,
      15.9..17.3 V with VREF tolerance; (b) a buck rated for 18 V
      plus margin. Decide before the schematic.
    - OV2 (USB): 5 k / 23.7 k = 6.08 V trip (Eq. 7 values, Fig. 10-9).
    - ILIM: ILM = 65.2 / RILM^0.861 (RILM in kOhm, 18..100 k; Eq. 2).
      44.2 k = 2.5 A typ (2..3 A, table 7.5). 80.6 k = 1.5 A typ.
      With USB as fallback the load can be 1 A or more at 5 V; use 44.2 k.
    - SS: 1 uF in Fig. 10-9. Slew 92 V/s at 12 V (Table 9-1).
      Inrush = Cout x slew.
    - ST: open drain. Pull-up 6..20 kOhm to 3.3 V (7.3). High = IN1 or
      Hi-Z, low = IN2. Connect to GND if not used.
    - Hot plug (10.7): a 12 V cable plug gave more than 30 V without
      a TVS; with TVS1800 it was 19.3 V. Put a TVS on IN1. The TVS clamp
      at the surge current must stay below 24 V.
    - Reverse polarity: IN1 abs min -0.3 V. The mux has no reverse
      polarity protection. Add it in front of IN1.
    - Caps: low-ESR X5R/X7R on IN1, IN2, OUT near the part (11).
    """
    P = [pin("7", "IN1", "power_in", "L", 0, 1),
         pin("2", "IN2", "power_in", "L", 1, 1),
         pin("6", "PR1", "input", "L", 3, 1),
         pin("3", "CP2", "input", "L", 4, 1),
         pin("5", "OV1", "input", "L", 5, 1),
         pin("4", "OV2", "input", "L", 6, 1),
         pin("1", "OUT", "power_out", "R", 0, 1),
         # Second OUT pin is passive: two power_out pins on one net
         # give an ERC error. Both pins are the same node.
         pin("8", "OUT", "passive", "R", 1, 1),
         pin("9", "ST", "open_collector", "R", 3, 1),
         pin("10", "ILIM", "passive", "R", 4, 1),
         pin("11", "SS", "passive", "R", 5, 1),
         pin("12", "GND", "power_in", "B", 0, 1)]
    return build("TPS2121", "U",
        # Stock footprint checked against RUX0012A land pattern p.39:
        # pad 1 (-0.675,-0.35) 1.05x0.4 ... pad 12 (-0.75,-1.15) 0.2x0.6.
        # All 12 positions and sizes are equal. Note: Fig. 6-2 is a
        # BOTTOM view, turned 90 degrees from the land pattern.
        "Package_DFN_QFN:Texas_VQFN-HR-12_2x2.5mm_P0.5mm",
        "2.8-22V priority power mux, 4.5A, seamless switchover, VQFN-HR-12",
        "TPS2121RUXR", P)


# ====================================================================
# TPS2553DBVR — TI current-limited power switch, SOT-23-6
# TI SLVS841G (Oct 2026), Fig. 5-1 + Table 5-1 p.4.
# ====================================================================
def tps2553():
    """Electrical notes (SLVS841G):
    - VIN 2.5..6.5 V, abs max 7 V on IN, OUT, EN, ILIM, FAULT.
      Feed it from the 5 V rail, NOT from the TPS2121 OUT (9..18 V).
    - EN active high, VIH 1.1 V, VIL 0.66 V: 1.8 V and 3.3 V logic OK.
      Bias-tee must be OFF at power-up: add a pull-down on EN
      (for example 100 kOhm).
    - Auto retry on over-current (TPS2553 without -1, Table 4-1).
      FAULT: open drain, active low, deglitch 7.5 ms typ. Pull-up
      (for example 10 kOhm) to the logic rail. Sink max 10 mA.
    - RILIM for about 300 mA (Eq. 1-3, RILIM in kOhm, 15..232 k):
        IOSmax = 22980 / R^0.94, IOSnom = 23950 / R^0.977,
        IOSmin = 25230 / R^1.016.
        86.6 k (E96 1 %): 271 / 306 / 347 mA (min / nom / max).
        82.5 k: 285 / 321 / 363 mA. 90.9 k: 258 / 292 / 331 mA.
      Keep the RILIM trace short (8.5.1).
    - IN: 0.1 uF ceramic or more, near the pin (Table 5-1, 9.2.1.2.4).
      OUT: the bias-tee choke and coax load are on OUT. Add bulk on OUT
      if load steps are large (9.2.1.2.4).
    - Reverse voltage: OUT > IN by 135 mV for 4 ms turns the switch off
      (8.3.2). A voltage fed back from the coax does not reach the 5 V rail.
    """
    P = [pin("1", "IN", "power_in", "L", 0, 1),
         pin("3", "EN", "input", "L", 2, 1),
         pin("6", "OUT", "power_out", "R", 0, 1),
         pin("4", "~{FAULT}", "open_collector", "R", 2, 1),
         pin("5", "ILIM", "passive", "R", 3, 1),
         pin("2", "GND", "power_in", "B", 0, 1)]
    return build("TPS2553DBV", "U", "Package_TO_SOT_SMD:SOT-23-6",
        "Current-limited power switch 75mA-1.7A, active high EN, auto retry, SOT-23-6",
        "TPS2553DBVR", P)


# ====================================================================
# PD55015-E — ST RF LDMOS, PowerSO-10RF formed lead
# ST Doc ID 12596 Rev 3 (Aug 2011): Fig. 1 pin connection p.1,
# Table 15 + Fig. 31 package p.20. Land pattern: AN1294 Doc ID 7604
# Rev 3 Fig. 8 p.15.
# ====================================================================
def pd55015():
    """Pin numbers are OURS: ST gives no numbers, only Gate, Drain and
    Source (slug). The package is symmetric; only the notch in the body
    tells gate from drain. Fig. 1 (taken as TOP view): gate left, drain
    right, notch on the lower edge. The footprint silkscreen shows the
    notch and the letters G and D.
    CHECK the notch side on a real part and on the JLC placement preview
    before the order. A swapped part does not work (gate gets the drain
    supply).

    Electrical notes: BVdss 40 V, Id 5 A, VGS +-20 V (Table 2).
    Rth j-slug 1.3 C/W max (AN1294 Table 3). The slug is the source.
    """
    P = [pin("1", "G", "input", "L", 0, 1),
         pin("2", "D", "passive", "R", 0, 1),
         pin("3", "S", "passive", "B", 0, 1)]
    return build("PD55015-E", "Q", "xqsdr:ST_PowerSO-10RF_Formed_Lead",
        "RF power LDMOS 15W 12.5V, PowerSO-10RF formed lead; slug = source",
        "PD55015-E", P)


SYMBOLS = [sit9365_7050, lmk00105, tg2520smn, tps2121, tps2553, pd55015]

# Expected pin count per symbol (datasheet pin count, plus exposed pad).
EXPECTED = {
    "SiT9365AI-2E2-33E160": 7,   # 6 pads + center pad
    "LMK00105": 25,              # 24 pins + DAP
    "TG2520SMN-40M": 4,
    "TPS2121": 12,
    "TPS2553DBV": 6,
    "PD55015-E": 3,              # gate, drain, slug
}


def _symbol_pins(text):
    """Return (name, footprint, [pin numbers]) from build() output."""
    name = re.search(r'\(symbol "([^"]+)"', text).group(1)
    fp = re.search(r'\(property "Footprint" "([^"]+)"', text).group(1)
    nums = re.findall(r'\(number "([^"]+)"', text)
    return name, fp, nums


def _footprint_pads(fp):
    """Return the set of numbered pads of a footprint (lib:name)."""
    lib, name = fp.split(":")
    here = os.path.dirname(os.path.abspath(__file__))
    if lib == "xqsdr":
        path = os.path.join(here, "xqsdr.pretty", name + ".kicad_mod")
    else:
        path = os.path.join("/usr/share/kicad/footprints", lib + ".pretty",
                            name + ".kicad_mod")
    s = open(path, encoding="utf-8").read()
    pads = set(re.findall(r'\(pad "([^"]*)"', s))
    pads.discard("")             # paste-only apertures have no number
    return pads


if __name__ == "__main__":
    ok = True
    for g in SYMBOLS:
        name, fp, nums = _symbol_pins(g())
        pads = _footprint_pads(fp)
        msg = []
        if len(nums) != len(set(nums)):
            msg.append("duplicate pin numbers")
        if len(nums) != EXPECTED[name]:
            msg.append(f"{len(nums)} pins, expected {EXPECTED[name]}")
        if set(nums) != pads:
            msg.append(f"pins without pad {sorted(set(nums) - pads)}, "
                       f"pads without pin {sorted(pads - set(nums))}")
        print(f"{'OK  ' if not msg else 'FAIL'} {name:22s} {len(nums):2d} pins"
              f"  {fp}" + ("" if not msg else "  -> " + "; ".join(msg)))
        ok = ok and not msg
    raise SystemExit(0 if ok else 1)
