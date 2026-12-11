#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Sheet 01: PA power. DC input, protection, drain supply switch, logic rails.

  XT60 - blade fuse 7.5 A - reverse P-FET - SMBJ24A - PA_VIN (11-15 V, 13.6 V nominal)
    PA_VIN - drain switch AO4485 (gate from PA_TX_EN, the hardware gate) - PA_VDRAIN
    PA_VIN - LM317M 8.25 V - PA_V8 (servo op-amps, KILL pull-up)
                PA_V8 - AO3401A (PA_TX_EN) - PA_V8_DRV (driver PHA-13HLN+)
    PA_VIN - LM317M 5.0 V - PA_5V (relays, INA240, comparators, coupler amps)
                PA_5V - TPS7A2033 - PA_3V3 (MCU, logic, RS-485, I2C)

Current budget (PA_VIN): drain 2 x 1.50 A = 3.0 A (bias on, Idq; 3.3 A
at the 1.647 A hardware limit), PHA-13HLN+
0.234 A typ / 0.251 A max (data sheet p.2), relays 4 x 28.1 mA (G6S),
fan up to 0.3 A, logic about 0.1 A: about 4.0 A in transmit, 0.25 A in
receive (driver and drain off).

Fuse: mini blade fuse 7.5 A, 32 VDC, 1000 A interrupting rating
(Littelfuse 297 MINI series, 029707.5WXNV) in a Keystone 3568 PCB
holder, both fitted by hand (JLC has no stock of the holder). The fuse
symbol carries the holder pads; the holder has its own BOM line (a
board-less symbol, XF), so a hand-fit order list from the BOM has both
parts. 4.0 A is 53 % of the rating. The drain switch has a slow
turn-on (below), so the inrush does not blow it.
Breaking capacity: the supply is a battery (lead-acid or LiFePO4). Its
short-circuit current is several hundred amperes to more than 1 kA. The
first design had a 1206 fuse (AEM F1206FA: 45 A breaking capacity at
24 VDC): a short after the fuse could make an arc that the fuse does not
stop. ISO 8820 mini blade fuses break 1000 A at 32 VDC (Littelfuse 297
series data).
EXTERNAL WIRING RULE (CONNECTIONS.md 6): the battery lead has its own
fuse at the battery terminal (less than 20 cm from the terminal), 10 A,
with a breaking capacity above the short-circuit current of the battery
(battery data sheet). A blade fuse breaks 1 kA at 32 VDC; for a battery
that can give more (large LiFePO4 packs) use a MIDI, ANL or class T fuse
of the necessary breaking capacity. Wire 1.5 mm2 or more. The board fuse
protects the board; the battery fuse protects the wire.

Reverse protection (same circuit as the main board sheet 01): P-FET drain
at the input, source on PA_VIN; BZT52C12 keeps VGS at -12 V or less.
P-FETs (reverse FET and drain switch): AO4485, -40 V (was AO4407A,
-30 V; same SOIC-8 pin order: 1-3 S, 4 G, 5-8 D), VGS max +-20 V,
RDS(on) about 15 mohm at -10 V (AOS AO4485 data sheet; CHECK the
values; the simulation uses the AO4407A model).

INPUT WINDOW (system review P3 and user request, 2026-12-11): a 24 V
supply connected by mistake must not damage the PA, and the TVS must not
conduct for a slow over-voltage. TVS SMBJ24A: VRWM 24 V (no conduction
at 24 V), VBR 26.7 V min, VC 38.9 V at 15.4 A. Everything on PA_VIN is
rated 40 V or more for the clamp voltage: AO4485 -40 V, LM317M 40 V
input-output, 50 V ceramic capacitors, 220 uF 35 V electrolytic (surge
rating, CHECK), BZT52C12 + 47 kohm (12 V / 47 k at 24 V). The PA_VIN_MON
ADC divider gives 2.57 V at 24 V (below 3.3 V). Under-voltage lockout
(about 10.4 V) and over-voltage cutoff (about 16.4 V) on sheet 04
(LM339 U3) set the fault latch: bias killed in microseconds, PA_TX_EN
low, drain switch open, interlock open. So above 16.4 V the drain stage
has no bias and its supply is switched off; up to 24 V nothing
conducts. Above 24 V (a 24 V system on charge, 27-29 V) the SMBJ24A
conducts and the fuse opens.

Drain switch soft start: gate divider 10 k / 10 k (VGS = -VIN/2 = -6.8 V
at 13.6 V, -8.2 V at the 16.4 V cutoff) and 10 nF gate-drain
(Miller) capacitor: dV/dt = (VIN/2 - 3 V) / 5 kohm / 10 nF, about
75 V/ms: the 22 uF on PA_VDRAIN takes 1.7 A of inrush (bench_pa_power).
PA_TX_EN low: the gate goes to the source through 10 kohm, the switch
opens in about 1 ms. The bias is already off at this time (the KILL
switches act in microseconds, sheet 04).

Drain power-good for the bias sequence (comparator on sheet 04):
PA_VD_SNS = PA_VDRAIN x 12/112, filtered 10.7 kohm x 470 nF;
PA_VIN_REF = PA_VIN x 10/110. PG when PA_VDRAIN > 0.86 x PA_VIN (with
the hysteresis of sheet 04: off below 0.83 x PA_VIN). The PG is only
"the drain switch is on". It is NOT the relay delay: after a short PTT
gap PA_VDRAIN is still charged (the bias is off, so only the dividers
and the INA240 inputs discharge it, tau 0.3-0.6 s), and a PG delay from
this node would be zero. The relay delay comes from PA_TX_EN itself
(sheet 04, PA_TX_DLY, reset at each PTT off).

LM317M: VOUT = 1.25 V x (1 + R2/R1) + 50 uA x R2 (ST LM317M data sheet):
  PA_V8: R1 220, R2 1 k + 220 -> 8.18 + 0.06 = 8.24 V. The PHA-13HLN+ gets
    8.24 V - 0.234 A x 0.97 ohm (LQH32DN150K53L DCR) = 8.0 V, the data
    sheet operating voltage.
  PA_5V: R1 220, R2 470 + 200 -> 5.06 + 0.03 = 5.09 V (TPS7A20, INA240,
    ADA4891 maximum 5.5-6 V; G6S coil 102 %).
  R1 = 220 ohm gives 5.7 mA minimum load (LM317M needs 3.5 mA). The
  resistors are JLC basic parts (two in series instead of one E96 value).
Dissipation: PA_V8 (13.6 - 8.25) x 0.25 A = 1.3 W in transmit;
PA_5V (13.6 - 5) x 0.19 A = 1.6 W worst case. TO-252 on a copper area
with vias to the bottom copper (heat sink side): LAYOUT NOTE, about
15 C/W, so +25 C.

TPS7A2033 (from PA_5V): 300 mA rating, load about 60 mA (MCU 5 mA,
THVD1450 driver 35 mA into 60 ohm, logic, I2C parts).

AO4485 footprint: SOIC-8, pads 1-3 source, 4 gate, 5-8 drain (AOS
SOIC-8 P-FET pin order, the same as AO4407A; xqsdr:AO4407A symbol).

Driver supply soft start (system review P1, 2026-12-11): Q1004 switched
C2004 (10 uF, PA_V8_DRV) onto PA_V8 at once: charge sharing pulled
PA_V8 from 8.2 V to 4.25 V for about 0.1 ms at each PTT (PA_V8 also
feeds the servos and the PA_KILL pull-up). Now 47 nF gate-drain
(Miller) on Q1004, like the drain switch: gate current about
(4.1 V - 1 V) / 5 kohm = 0.6 mA, dV/dt = 0.6 mA / 47 nF = 13 V/ms, so
PA_V8_DRV rises in about 0.6 ms (inrush 10 uF x 13 V/ms = 0.13 A),
long before the 5.8 ms bias delay. Turn-off is also slower (about
2 ms), but the drive is muted at PTT off and at a fault by the PA_KILL
FET at the driver input (sheet 02).

Sources: AO4485 and AO4407A (AOS), AO3401A (AOS), LM317M (ST), TPS7A20 SBVS338H,
SMBJ24A/28A (Littelfuse SMBJ series), Littelfuse 297 MINI blade fuse,
Keystone 3568, XT60PW-M (Amass).
"""
from board import sheet, write
import pa_common as P

s, b = sheet("01_power")

# ====================================================================== DC input
# XT60PW-M: same pad numbering as the XT30PW-M footprint on the main board
# (pad 2 "+", pad 1 "-"). CHECK the polarity marks on the JLC 3D preview.
b.ic("Connector_Generic:Conn_01x02", "XT60PW-M", {"1": "GND", "2": "PA_VIN_RAW"},
     prefix="J", fp="xqsdr:AMASS_XT60PW-M_1x02_P7.20mm_Horizontal_Drill2.9",   # FOOTPRINTS.md: KiCad holes 0.2 mm small
     fields=P.fields("XT60PW-M", {"Sim.Device": "R", "Sim.Params": "r=10meg"}))
b.two("F", "7.5A blade", "PA_VIN_RAW", "PA_VIN_F", lib_id="Device:Fuse",
      fp="Fuse:Fuseholder_Blade_Mini_Keystone_3568",
      fields=P.hand("029707.5WXNV", {"Holder": "Keystone 3568", "LCSC_buy": "C178942",
                                     "Sim.Device": "R", "Sim.Params": "r=0.01"}))
# Fuse holder: own BOM line, no pads of its own (the pads are on the fuse).
P.bom_only(b, "Fuse holder", "Keystone 3568", "Fuse:Fuseholder_Blade_Mini_Keystone_3568",
           extra={"Note": "PCB clips for the fuse symbol pads", "LCSC_buy": "C5249699"})
# LCSC_buy: order code for the hand-fit kit, not an assembly code. JLC
# cannot assemble them: the holder has no stock (C5249699, 0 on
# 2026-12-10) and the blade fuse is plugged into it after soldering.
b.ic("xqsdr:AO4407A", "AO4485",
     {"5": "PA_VIN_F", "6": "PA_VIN_F", "7": "PA_VIN_F", "8": "PA_VIN_F",
      "4": "PA_REV_G", "1": "PA_VIN", "2": "PA_VIN", "3": "PA_VIN"},
     prefix="Q", fp="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
     fields=P.fields("AO4485", P.sim("AO4407A", "5=D 4=G 1=S")))
P.r(b, "47k", "PA_REV_G", "GND")
b.two("D", "BZT52C12", "PA_VIN", "PA_REV_G", lib_id="Device:D_Zener",
      fp="Diode_SMD:D_SOD-123",
      fields=P.fields("BZT52C12", P.sim("BZT52C12", "1=K 2=A", lib=P.POWER)))
b.two("D", "SMBJ24A", "PA_VIN", "GND", lib_id="Device:D_Zener", fp="Diode_SMD:D_SMB",
      fields=P.fields("SMBJ24A", P.sim("SMBJ24A", "1=K 2=A")))
P.gnd_flag(b)
P.c(b, "220uF/35V", "PA_VIN")
P.dec(b, "PA_VIN", ["10uF/50V", "10uF/50V", "100nF"])
P.pwr_flag(b, "PA_VIN")
P.tp(b, "PA_VIN")
P.tp(b, "GND")          # bring-up: GND near the DC input
P.tp(b, "GND")

# Input voltage for the MCU ADC: 100k/12k -> 1.46 V at 13.6 V, 2.79 V at 26 V.
P.r(b, "100k", "PA_VIN", "PA_VIN_MON")
P.r(b, "12k", "PA_VIN_MON", "GND")
P.c(b, "100nF", "PA_VIN_MON")

# ====================================================================== drain switch
b.ic("xqsdr:AO4407A", "AO4485",
     {"5": "PA_VDRAIN", "6": "PA_VDRAIN", "7": "PA_VDRAIN", "8": "PA_VDRAIN",
      "4": "PA_DSW_G", "1": "PA_VIN", "2": "PA_VIN", "3": "PA_VIN"},
     prefix="Q", fp="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
     fields=P.fields("AO4485", P.sim("AO4407A", "5=D 4=G 1=S")))
P.r(b, "10k", "PA_DSW_G", "PA_VIN")
P.r(b, "10k", "PA_DSW_G", "PA_DSW_PD")
P.c(b, "10nF", "PA_DSW_G", "PA_VDRAIN")          # Miller capacitor: soft start
P.n7002(b, "PA_TX_EN", "GND", "PA_DSW_PD")
P.dec(b, "PA_VDRAIN", ["10uF/50V", "10uF/50V", "100nF"])
P.pwr_flag(b, "PA_VDRAIN")
P.tp(b, "PA_VDRAIN")
# Drain power-good inputs (comparator on sheet 04)
P.r(b, "100k", "PA_VDRAIN", "PA_VD_SNS")
P.r(b, "12k", "PA_VD_SNS", "GND")
P.c(b, "470nF", "PA_VD_SNS")
P.r(b, "100k", "PA_VIN", "PA_VIN_REF")
P.r(b, "10k", "PA_VIN_REF", "GND")
P.c(b, "100nF", "PA_VIN_REF")

# ====================================================================== regulators
def lm317(out, adj, r2a, r2b):
    b.ic("Regulator_Linear:LM317_TO-252", "LM317MDT-TR",
         {"3": "PA_VIN", "2": out, "1": adj}, fp="Package_TO_SOT_SMD:TO-252-2",
         fields=P.fields("LM317MDT-TR", P.sim("LM317", "3=IN 1=ADJ 2=OUT")))
    P.r(b, "220", out, adj)
    P.r(b, r2a, adj, adj + "2")
    P.r(b, r2b, adj + "2", "GND")
    P.c(b, "100nF", "PA_VIN")
    P.dec(b, out, ["10uF/25V", "100nF"])
    P.tp(b, out)


lm317("PA_V8", "PA_V8_ADJ", "1k", "220")
lm317("PA_5V", "PA_5V_ADJ", "470", "200")

b.ic("Regulator_Linear:TPS7A20xxxDBV", "TPS7A2033PDBVR",
     {"1": "PA_5V", "3": "PA_5V", "5": "PA_3V3", "2": "GND", "4": "NC"},
     fp="Package_TO_SOT_SMD:SOT-23-5",
     fields=P.fields("TPS7A2033PDBVR", P.sim("TPS7A20", "1=IN 3=EN 5=OUT 2=GND", "VOUT=3.3",
                                             lib=P.POWER)))
P.dec(b, "PA_5V", ["1uF"])
P.dec(b, "PA_3V3", ["1uF", "100nF"])
P.tp(b, "PA_3V3")

# Driver supply switch (receive: driver off, saves 3.3 W).
b.ic("Transistor_FET:AO3401A", "AO3401A",
     {"1": "PA_V8SW_G", "2": "PA_V8", "3": "PA_V8_DRV"}, prefix="Q",
     fp="Package_TO_SOT_SMD:SOT-23",
     fields=P.fields("AO3401A", P.sim("AO3401A", "1=G 2=S 3=D")))
P.r(b, "10k", "PA_V8SW_G", "PA_V8")
P.r(b, "10k", "PA_V8SW_G", "PA_V8SW_PD")
P.c(b, "47nF", "PA_V8SW_G", "PA_V8_DRV")          # Miller soft start (docstring, P1)
P.n7002(b, "PA_TX_EN", "GND", "PA_V8SW_PD")
P.pwr_flag(b, "PA_V8_DRV")

P.check_missing()
write(s)
print("01_power:", len(b.parts), "parts")
