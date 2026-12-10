# Footprint audit and shield fences

Status: 2026-12-10. Netlists: `kicad-cli sch export netlist` of
`main/xqsdr_main.kicad_sch` and `pa/xqsdr_pa.kicad_sch` on this date.
All 96 footprints of the two boards are in the KiCad 10 library or in
`xqsdr.pretty`. This file lists the check of each IC, connector, RF part,
relay, transformer, inductor family and crystal/oscillator against the
manufacturer land pattern or package drawing.

Status values:

- OK: land, pitch, pad numbering, exposed pad, pin 1, body and courtyard
  agree with the source (differences <= 0.05 mm, or a land that is a
  little larger than the recommendation, with a note).
- FIX: a project footprint is changed, or a new project copy is necessary.
  Section 2 gives the copies, section 3 the generator lines.
- unverified: no access to the manufacturer drawing. Check by hand before
  the order.

"LCSC xxx p.N" is the data sheet PDF at `https://www.lcsc.com/datasheet/<LCSC>.pdf`.

## 1. Audit

### 1.1 Main board

| Part (LCSC) | Footprint | Status | Note | Source |
|---|---|---|---|---|
| LFE5U-25F-7BG256I (C1550762) | Package_BGA:BGA-256_14.0x14.0mm_..._Pad0.32mm_NSMD | FIX | Body 14.0 BSC, 16 x 16, 0.80 mm, ball 0.40/0.45/0.50, A1 top-left: OK. Land 0.32 mm is less than the Lattice NSMD land 0.36 mm (rev 5.7, Table 3.2; rev 4.1 gives 0.35). New copy with 0.36 mm, mask opening 0.46 mm. | FPGA-DS-02053 8.8 p.99; FPGA-TN-02024 Table 3.2 |
| CYUSB3014-BZXI (C57294) | xqsdr:BGA-121_..._Pad0.28mm_NSMD | OK | 10 x 10, 11 x 11, 0.8 mm, ball 0.30 +-0.05, A1 top-left. NSMD pad 0.28 is in the Infineon rule 0.8-1.0 x ball (0.24-0.30). AN70707 value (0.241 mm in a forum quote) not read in the original. | CYUSB3014 data sheet 001-52136 Rev *R Fig. 31 (drawing 001-54471); Infineon KBA233772 |
| AD9251BCPZ-80 (C653380) | xqsdr:QFN-64-1EP_9x9mm_P0.5mm_EP6.2x6.2mm_ThermalVias | FIX | CP-64-4: EP 6.05/6.20/6.35, L 0.30-0.50, pin 1 top-left: OK. 16 of the 25 via drills were under or at the edge of the paste squares (solder loss into the vias). Vias moved into the paste gaps (in place). Rev C outline (2021) not compared. | AD9251 Rev 0 Fig. 59 |
| LMK00105SQX/NOPB (C962537) | Package_DFN_QFN:WQFN-24-1EP_4x4mm_P0.5mm_EP2.6x2.6mm_ThermalVias | OK | RTW0024A, EP 2.6. Pads 0.275 mm longer than the TI land (KiCad IPC). Vias and paste as TI (TI puts the outer vias under the paste: POFV necessary). | TI SNAS579G p.25-27 |
| SiT9365AI-2E2-33E160.000000 (C17365744) | xqsdr:Oscillator_SiTime_PQFV-6-1EP_7.0x5.0mm_P2.54mm | OK | Code "E" = 7.0 x 5.0 with centre pad, "2" = LVDS. Pads 1.25 x 1.45 at 4.15 mm, centre pad 1.70 x 3.90 with 8 vias: as SiTime. | SiT9365 data sheet Rev 1.11 p.13-14 |
| MAX-M10S-00B (C4153167) | RF_GPS:ublox_MAX | OK | 18 pads, 1.1 mm, 1.8 x 0.8 (corners 0.7). Option: u-blox T-shaped paste 0.6 mm past the copper. | u-blox UBX-20053088 R01 Fig. 16/17 |
| Molex 105450-0101 (C134092) | Connector_USB:USB_C_Receptacle_Molex_105450-0101 | unverified | LCSC identity OK. Drawing SD-105450-001 not available. The Molex page gives 0.80 mm as recommended PCB thickness: check the shell tab length on a 1.6 mm board. | molex.com/pdm_docs/sd/1054500101_sd.pdf (read by hand) |
| HD3SS3220IRNHR (C701817) | xqsdr:Texas_RNH0030A_... | OK | All pads, EP, stencil as TI. Mask web 0.10 mm between pins (JLC limit). | TI 4221819/B |
| TPS63070RNMR (C109322) | xqsdr:Texas_RNM0015A_... | OK | Each pad checked, incl. the SMD-defined L1/L2/PGND and the VIN/VOUT shapes. | TI SLVSC58B p.39-40 |
| TVS1800DRVR (C2649846) | xqsdr:Texas_DRV0006A_... | OK | | TI 4222173/D |
| TPS2121RUXR (C485916) | Package_DFN_QFN:Texas_VQFN-HR-12_2x2.5mm_P0.5mm | OK | | TI SLVSEA3F p.39 |
| LT3045EMSE#TRPBF (C666577) | Package_SO:MSOP-12-1EP_3x4.039mm_P0.65mm_EP1.651x2.845mm_ThermalVias | OK | 2026-12-11 (5V0_IF, sheet 01 CHANGE 9). MSE12 05-08-1666 Rev G: 12 x 0.65 mm, EP 1.651 x 2.845 = KiCad. Land 0.42 x 0.889 recommended, KiCad 0.40 x 1.45 (longer, IPC). Pin 1 top-left; EP = pin 13 = GND. | ADI LT3045 Rev. B p.30 |
| NCP360SNT1G (C603707) | Package_SO:TSOP-5_1.65x3.05mm_P0.95mm | FIX | onsemi Case 483 land: 1.0 x 0.7 at +-1.2 mm. The KiCad TSOP-5 (Vishay) has 0.7 x 0.51 at +-1.16. Use Package_TO_SOT_SMD:SOT-23-5 (1.325 x 0.6 at +-1.1375, same pad numbering). | onsemi NCP360/D, 98ARB18753C p.12 |
| XL2EL89COI-111YLC-19.2M (C18213026) | Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm | OK | 1.4 x 1.2 pads, #1 bottom-left, crystal on 1/3. | LCSC C18213026 |
| X1G0054210307 TG2520SMN 40 MHz (C3007519) | Oscillator:Oscillator_SMD_SeikoEpson_TG2520SMN-... | OK | Pin 1 is N.C. (the schematic ties it to GND: permitted). | Epson spec ver.1.3 p.14 |
| LTC5510IUF (C688646) | Package_DFN_QFN:QFN-16-1EP_4x4mm_P0.65mm_EP2.15x2.15mm | OK | UF16 05-08-1692: pads 0.30 x 0.72, EP 2.15; KiCad pads 0.30 x 1.075 (longer). Pin table not compared (analog.com not reachable). | ADI 05-08-1692 Rev E |
| ADL5375-05ACPZ-R7 (C579150) | Package_CSP:LFCSP-24-1EP_4x4mm_P0.5mm_EP2.5x2.5mm | unverified | EP 2.5 fits CP-24-7 and CP-24-2. Data sheet not reachable: confirm the package code and the pin table. | ADI cp_24_7.pdf, cp_24_2.pdf |
| MAX2871ETJ+T (C7458627) | Package_DFN_QFN:TQFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm | OK | T3255+5, land 90-0013 (not read). Pin table agrees. An independent MAX2871 board uses EP 3.1 and 0.84 x 0.27 pads. | MAX2871 19-7106 Rev 4 |
| PE4312C-Z (C500480) | Package_DFN_QFN:TQFN-20-1EP_4x4mm_P0.5mm_EP2.1x2.1mm | OK | pSemi land 0.28 x 0.75, EP 2.20; KiCad 0.25 x 1.025, EP 2.1. Functional. | LCSC C500480 p.12 Fig. 27 |
| PE42420F-Z (C3303823) | xqsdr:pSemi_LGA-20-1EP_4x4mm_P0.5mm_EP2.05x2.05mm | FIX | Land 0.31 x 0.60 at +-1.80 (outer 4.20). Footprint had 0.31 x 0.50 at +-1.85. Fixed in place. Pin 1 / CCW: OK. | PE42420 data sheet Fig. 21 (DOC-01890), LCSC C3303823 p.12 |
| SKY13418-485LF (C150871) | xqsdr:Skyworks_QFN-14-1EP_2x2mm_P0.45mm_EP1x1mm | OK | | LCSC C150871 p.11-12 |
| TQL9092 (C415716) | Package_DFN_QFN:DFN-8-1EP_2x2mm_P0.5mm_EP0.8x1.6mm | OK | Qorvo land 0.30 x 0.67, EP 0.70 x 1.60, 3 vias in EP (add at layout). NC pins 3/4/5/8 to GND (Qorvo). | LCSC C415716 p.8 |
| PHA-13LN+, PGA-103+, PHA-1+ (main), PHA-13HLN+ (PA) | Package_TO_SOT_SMD:SOT-89-3 | FIX | DF782. Pad numbers agree (Mini-Circuits pin 4 = tab = KiCad pad 2). The KiCad land has no vias; Mini-Circuits PL-523 / PL-313 require vias under the tab. New copy with 6 vias. | minicircuits.com case_style/DF782.pdf, pcb/98-pl523.pdf, 98-pl313.pdf |
| TCM1-83X+ (C879838) | RF_Mini-Circuits:Mini-Circuits_DB1627 | OK | NC pins 1/6 to GND vias (PL-395). | DB1627.pdf, 98-pl395.pdf |
| ADT4-6T+ (C3304892) | RF_Mini-Circuits:Mini-Circuits_CD637_H5.23mm | OK | | CD637.pdf |
| ADT1-1WT+ (C6835853) | RF_Mini-Circuits:Mini-Circuits_CD542_H2.84mm | OK | | CD542/CD637 |
| RSFP2312E (C336170) | Filter:Filter_1109-5_1.1x0.9mm | OK | | LCSC C336170 p.6-7 |
| KH-SAWF244A (C7542075) | Filter:Filter_1411-5_1.4x1.1mm | OK | 1:1 land. | LCSC C7542075 p.3 |
| TA1661A (C2961690) | Filter:Filter_1411-5_1.4x1.1mm | OK (option) | TST recommends a larger land (pin 1 0.425 x 0.325 at -0.5875). The 1:1 KiCad land is usual for SAW CSPs. | LCSC C2961690 p.6 |
| BAT1504WH6327 (C5380972) | Package_TO_SOT_SMD:SOT-323_SC-70 | OK | | LCSC C5380972 p.8 |
| Amphenol 132289 SMA edge (6 pcs) | Connector_Coaxial:SMA_Amphenol_132289_EdgeMount | unverified | For 0.062 in (1.57 mm) boards: OK for 1.594 mm. Drawing (amphenolrf.com) blocked. Cut L2 (and L3) under the 1.5 mm centre pad. | DigiKey ACX1426-ND |
| RJ45 RCH RC01937 (C708652) | Connector_RJ:RJ45_RCH_RC01937 | OK | Front face 3.05 mm in front of the shield holes. | LCSC C708652 |
| XT30PW-M30.G.Y (C431092) | Connector_AMASS:AMASS_XT30PW-M_1x02_P2.50mm_Horizontal | OK | Real pitch 5.0 mm (the "P2.50mm" in the name is wrong, the pads are correct). | LCSC C431092 p.3 |
| G6K-2F-Y DC5 (C2982926) | Relay_SMD:Relay_DPDT_Omron_G6K-2F-Y | OK | Top view, rotation only, A1 = coil + (polarised): the symbol agrees. | LCSC C2982926 p.5 |
| HC-PM254-8.5H 2x20 / 2x8 | PinSocket_2x20 / 2x08_P2.54mm_Vertical | OK | Hole 1.0 (rec. 1.02), body 8.5 +-0.15. | LCSC C22373925 |
| SMD TVS, diodes, SOT-23/SOT-563/SOT-583/X2SON/USON/SOIC/TSSOP logic and LDOs | KiCad standard | OK | Package code of each MPN agrees with the footprint. | TI/Nexperia data sheets |

### 1.2 PA board

| Part (LCSC) | Footprint | Status | Note | Source |
|---|---|---|---|---|
| BWSMA-KE-Z001 (C496549) | Connector_Coaxial:SMA_Amphenol_132134_Vertical | FIX | Legs 0.9 mm square (diagonal 1.27) on 5.08 mm. Data sheet: 1.4 mm holes. The 1.7 mm holes leave 0.43 mm. New copy with 1.5 mm leg holes. | LCSC C496549 p.6 |
| XT60PW-M (C98732) | Connector_AMASS:AMASS_XT60PW-M_1x02_P7.20mm_Horizontal | FIX | Pins 2.90 +0.10/-0, slots 0.80 x 1.90 +0.10/-0. KiCad: 2.7 and 0.6 x 1.7 (0.2 mm too small). New copy. | LCSC C98732 p.2 (AMASS 2025V0) |
| Keystone 3568 + Littelfuse 029707.5WXNV | Fuse:Fuseholder_Blade_Mini_Keystone_3568 | OK | Holes 1.78 for 1.57 x 0.41 pins. LCSC: holder C5249699, fuse C178942 (add to the BOM). | Keystone catalogue p.42 |
| G6S-2F DC5 (C16707) | Relay_SMD:Relay_DPDT_Omron_G6S-2F | OK | Pin 1 = coil +, 12 = coil -: the schematic agrees. | LCSC C16707 p.5 |
| PD55015-E (C2971463) | xqsdr:ST_PowerSO-10RF_Formed_Lead | OK | Lead pads 5.8, spans 14.8/11.2, slug 6.30 x 9.5, gate -x, drain +x. | ST PD55015-E Rev 3 p.20; ST AN1294 Fig. 8 |
| XR2929SQ-331/-361/-501 (C42418223/4/7) | KiCad L_Coilcraft_2929SQ-331/-361, xqsdr:L_Coilcraft_2929SQ-501 | OK | XR table = Coilcraft Doc 720. Centre spacing 9.53 / 10.541 / 13.21 (13.25 in the copy: 0.04 mm). | LCSC C42418223 |
| 1812SMS (5 values) | xqsdr:L_Coilcraft_1812SMS | OK | Staggered pads as Coilcraft Doc 184-2. | coilcraft.com/pdfs/midi.pdf |
| SRP1265A-150M (C189912) | Inductor_SMD:L_Bourns_SRP1245A | OK | Same land (3.1 x 5.0 at +-5.55). Body 6.2 mm high (the 3D model shows 4.5). | LCSC C189912 p.1 |
| LM317MDT, AO4407A (UMW clone), STM32G031F8P6, SN74LVC1G74DCU, ADA4891-2ARMZ, REF3325AIDBZ, LM339D, 74HC237D, TCA9534PW, INA240A1D | KiCad standard | OK | | data sheets |

### 1.3 Inductors and fuses (both boards)

| Part | Footprint | Status | Note | Source |
|---|---|---|---|---|
| 4310LC-132KEC (C19191634) | xqsdr:L_Coilcraft_4310LC | FIX | Land: 1.27 x 3.30 pads, 10.67 mm between pad centres, staggered 2.79 mm. The footprint had 11.94 mm between centres and no stagger. Fixed in place. | Coilcraft Doc 878-1 (12/02/21) |
| LQW2UAS (19 values, 1008) | Inductor_SMD:L_1008_2520Metric | FIX | Pads OK for the part. Body 2.45 +-0.2 wide (2.65 max): courtyard 2.7 mm high has 0.025 mm margin, the Fab body is 2.0 wide. New copy (same pads, so the filter models stay valid). | Murata JELF243A_0085L (LCSC C703715) |
| XAL4020-102MEC | Inductor_SMD:L_Coilcraft_XAL4020-XXX | OK | | Coilcraft Doc 806-4 |
| IHLP2525CZER1R5/6R8M01 | Inductor_SMD:L_Vishay_IHLP-2525 | OK | Fab body 6.47 (real 6.86): cosmetic. | LCSC C845020 |
| LQW18AN, LQW15AN, LQH32DN, MPZ2012, BLM15PX, BLM18PG | KiCad 0402/0603/0805/1210 | OK | KiCad lands are a little longer than the Murata lands; acceptable. BLM18PG land not in the PDF. | LCSC C668467, C908004, C341771, C21519, C160977 |
| 0466003.NRHF, SMD1812P050TF/30 | Fuse_1206 / Fuse_1812 | OK | | LCSC C14165, C12559 |

## 2. New and changed footprints in xqsdr.pretty

Copies of KiCad 10 library footprints are CC-BY-SA 4.0 with the KiCad
library exception. Each description gives the source footprint and the
changes.

| Footprint | Kind | Change |
|---|---|---|
| `Lattice_caBGA-256_14.0x14.0mm_Layout16x16_P0.8mm_Ball0.45mm_Pad0.36mm_NSMD` | new copy | pad 0.32 to 0.36 mm, mask margin 0.075 to 0.05 mm (opening 0.46 mm) |
| `SOT-89-3_MiniCircuits_DF782_ThermalVias` | new copy | 6 vias 0.3/0.5 mm in the tab land (pad 2) |
| `L_1008_2520Metric_Murata_LQW2UA` | new copy | courtyard 3.9 x 3.2 mm, Fab body 2.62 x 2.45 mm, silkscreen outside the body |
| `AMASS_XT60PW-M_1x02_P7.20mm_Horizontal_Drill2.9` | new copy | pin drill 2.9 (pad 4.4), slot 0.8 x 1.9 (pad 1.3 x 2.4) |
| `SMA_Amphenol_132134_Vertical_BWSMA-KE-Z001` | new copy | leg drill 1.7 to 1.5 mm |
| `Transformer_MiniCircuits_AT224-1A` | new (review round 3) | TC4-1W-7ALN+ (C7498649) land pattern of the data sheet REV. D: pads 0.76 x 1.65 mm, pitch 1.27 mm, 4.83 mm over the outer pad edges; pads 1 2 3 (top row), 6 and 4 below 1 and 3, no pad 5; courtyard 4.4 x 5.4 mm |
| `L_Coilcraft_4310LC` | fixed in place | pad centres +-5.335, stagger +-1.395 (pad 2 at -y), courtyard 12.2 x 6.6 |
| `pSemi_LGA-20-1EP_4x4mm_P0.5mm_EP2.05x2.05mm` | fixed in place | pads 0.31 x 0.60 at +-1.80 |
| `QFN-64-1EP_9x9mm_P0.5mm_EP6.2x6.2mm_ThermalVias` | fixed in place | 25 vias moved out of the paste squares |
| `ShieldFence_Region{03,06,04,08,02a,05a,07b}_*` | new | shield fences, section 4 |
| `ShieldFence_Wall_L24.18mm`, `_L28.55mm`, `_L25.68mm` | new | inner walls, section 4 |
| `ShieldClip_Innochips_ICSRC6508SFR` | new | placement-only clip (no pads), LCSC C238199 |

Unused footprints in the library (no change): GDT_Disc_D12mm,
L_Toroid_T68/T94/T130, Oscillator_Abracon_ABLNO, RJ45_Hanrun_HR911130A,
XFMR_Toroid_4P/5P.

## 3. Generator changes (for the generator owners)

| File:line (2026-12-10) | Now | Change to |
|---|---|---|
| `main/gen_09_fpga.py:174` | `FP_ECP5 = "Package_BGA:BGA-256_..._Pad0.32mm_NSMD"` | `"xqsdr:Lattice_caBGA-256_14.0x14.0mm_Layout16x16_P0.8mm_Ball0.45mm_Pad0.36mm_NSMD"` |
| `main/gen_10_usb.py:363` (NCP360) | `"Package_SO:TSOP-5_1.65x3.05mm_P0.95mm"` | `"Package_TO_SOT_SMD:SOT-23-5"` |
| `main/wb_common.py:23` | `FP_SOT89 = "Package_TO_SOT_SMD:SOT-89-3"` | `"xqsdr:SOT-89-3_MiniCircuits_DF782_ThermalVias"` |
| `main/gen_03_hf_rx.py:203` (PHA-13LN+) | `"Package_TO_SOT_SMD:SOT-89-3"` | same as above |
| `pa/gen_02_driver.py:55` (PHA-13HLN+) | `"Package_TO_SOT_SMD:SOT-89-3"` | same as above |
| `common/blocks.py:27`, `main/wb_common.py:21` | `FP_L1008 = "Inductor_SMD:L_1008_2520Metric"` | `"xqsdr:L_1008_2520Metric_Murata_LQW2UA"` |
| `pa/gen_03_final.py:143` | `fp="Inductor_SMD:L_1008_2520Metric"` | `fp="xqsdr:L_1008_2520Metric_Murata_LQW2UA"` |
| `pa/gen_01_power.py:100` | `"Connector_AMASS:AMASS_XT60PW-M_1x02_P7.20mm_Horizontal"` | `"xqsdr:AMASS_XT60PW-M_1x02_P7.20mm_Horizontal_Drill2.9"` |
| `pa/pa_common.py:30` | `FP_SMA = "Connector_Coaxial:SMA_Amphenol_132134_Vertical"` | `"xqsdr:SMA_Amphenol_132134_Vertical_BWSMA-KE-Z001"` |
| `pa/gen_01_power.py:103-107` | holder and fuse without LCSC | holder Keystone 3568 LCSC C5249699; fuse 029707.5WXNV LCSC C178942 |

The in-place fixes (4310LC, PE42420, AD9251) need no generator change:
run "Update PCB from Schematic" again.

## 4. Shield fences (main board)

### 4.1 Choice

LCSC / JLC stock on 2026-12-10 (JLC parts API): no two-piece frame and
cover fits the regions. Laird BMI-S-205-F (C7429170, 38.1 x 25.4 x 6.13,
31 pcs, cover not stocked), Wurth 36103205S (C7386558, 20 x 20 x 3, 55
pcs, cover not stocked) and Masach MS333-10S (C4365637, 33.3 x 13.3 x 6,
59 pcs) do not fit and have one batch of stock only. Thus: a custom fence
on each region, SMD clips placed by JLC, and a can of 0.20 mm sheet that
is pushed into the clips (removable for tuning).

- Clip: Innochips ICSRC6508SFR, LCSC C238199 (extended part), about 1 000 000
  in stock, 0.022 USD. 6.5 x 0.8 x 1.21 mm, SUS301 tin plated, wall
  0.20 +0.02/-0 mm, insertion <= 1.0 kg, retention >= 0.3 kg. Land 6.7 x
  0.9 mm; stencil 1.1 / 1.0 / 1.1 x 0.8 mm over 6.4 mm, 0.12 mm.
  Source: Innochips drawing ICSRC6508SFR rev C (LCSC C238199).
  Second source for thicker walls: Harwin S1711-46R (C3308752, wall
  0.17-0.30 mm, 8.79 x 2.28 x 3.55 mm, land 9.40 x 2.28): not used here.
- Can: 0.20 mm tinplate (steel: good also for the HF magnetic near field),
  folded box. In the can wall: a notch 7.0 x 0.2 mm at each clip (so the
  wall touches the pad ring between the clips: no slot), a mousehole
  2.0 mm wide x 1.0 mm high at each SMA entry. JLCCNC sheet metal starts
  at 0.5 mm (too thick for the clip). Option: a JLC 0.20 mm stainless
  stencil as a laser-cut blank with perforated fold lines (not tested;
  304 stainless is weak at HF, use it only for the VHF/UHF cans).
- Inner walls: a separate 0.20 mm strip in the clips of a
  `ShieldFence_Wall_*` footprint, height = can height - 0.2 mm. The can
  lid presses on its top edge.

### 4.2 Footprint rules

- Pad ring 1.0 mm on F.Cu, solder mask open, no paste: the wall sits on
  bare ENIG. Clip lands with paste on the ring.
- Via fence 0.5/0.3 mm on the wall centre line. lambda/20 at 2.5 GHz in
  FR4 (Er 4.4): 299.8 / 2.5 / sqrt(4.4) / 20 = 2.86 mm. Pitch 2.0 mm
  (also lambda/20 at 3.5 GHz). LO region and LO wall: 1.5 mm, because the
  MAX2871 VCO runs at 3-6 GHz. JLC POFV fills the vias.
- F.Cu keepout (rule area in the footprint) 0.3 mm around the ring: no
  tracks, no footprints. All lines cross a wall on L3/L4 (stripline under
  L2 GND). No wall gaps except the SMA entries (2.0 mm gap for the CPWG).
- Clips: 5 mm from each corner, wall end or gap edge, pitch <= 15 mm.
  No clip on wall segments shorter than 8 mm.
- Board-only footprints, excluded from BOM and position files. Set net
  GND on all pads after placement (as for H1-H4). Tested: a DRC run with
  all fences, the edge SMAs and the M3 holes at the floorplan positions
  gives no clearance, edge or keepout error from the fences.
- For JLC assembly: place one `ShieldClip_Innochips_ICSRC6508SFR` on each
  clip land (6.7 x 0.9 mm pad of a fence), same centre, rotation 0 for a
  land along x, 90 along y. It has no pads; it gives the BOM/CPL line
  (LCSC C238199). `mkpcb.py --place` can find the lands by their size.

### 4.3 Regions

Origin of each fence = top-left of its pad ring, rotation 0. Board-local
mm (floorplan.json, board 165 x 120). Height: the add-on board on the
8.5 mm sockets is 8.5 mm above L1.

| Region | Footprint | Place at | Wall centre lines | Can height | Tallest part | Vias | Clips |
|---|---|---|---|---|---|---|---|
| 03 HF RX | ShieldFence_Region03_HF_RX | (6.5, 0.5) | 109.1 x 24.18; corner step around H1; J301 gap at y 15.27 | 6.0 | G6K-2F-Y 5.2 | 136 | 19 |
| 06 WB RX | ShieldFence_Region06_WB_RX | (6.5, 26.68) | L shape 83.55 x 28.55; J6001 gap at y 32.73 | 4.5 | 4310LC 3.30 (3.56 max) | 116 | 17 |
| 04 ADC | ShieldFence_Region04_ADC | (92.05, 26.68) | 34.19 x 26.37 (full region) | 6.0 | G6K-2F-Y (K401) | 64 | 12 |
| 08 LO | ShieldFence_Region08_LO | (38.82, 57.23) | 25.68 x 22.0 | 3.5 | QFN | 66 | 10 |
| 02a Clock | ShieldFence_Region02a_Clock | (66.5, 57.23) | 23.55 x 15.45 | 3.5 | SiT9365 7050 | 40 | 8 |
| 05a DAC | ShieldFence_Region05a_DAC | (66.5, 92.14) | 44.84 x 26.36 (strip 112.84-127.74 not shielded) | 6.0 | ADT4-6T+ 5.23, G6K 5.2 | 74 | 14 |
| 07b WB TX | ShieldFence_Region07b_WB_TX | (6.5, 81.23) | L shape 58.0 x 37.27; J7001 gap at y 88.36 | 4.0 | 1008 inductors 1.83, SOT-89 | 97 | 15 |

Inner walls (the x or y position comes from the layout; the ends overlap
the outer ring):

| Wall | Use | Orientation | Clips |
|---|---|---|---|
| ShieldFence_Wall_L24.18mm | region 03: BPF relay bank / attenuator + preamp + AAF | vertical (rot 90), centre y 13.09 | 2 |
| ShieldFence_Wall_L28.55mm (2 pcs) | region 06: LNAs / filter bank / mixer + IF | vertical (rot 90), centre y 41.455 | 3 each |
| ShieldFence_Wall_L25.68mm | region 08: LO1 / LO2, via pitch 1.5 | horizontal, centre (52.16, 70.3) for the start positions of U801/U802 | 3 |

Total: 106 clips (about 2.3 USD), 658 fence vias.

## 5. Open items

1. Can height 6.0 mm on regions 03, 04, 05a (relays 5.2 mm, ADT4-6T+
   5.23 mm) leaves 2.5 mm under an add-on board on the 8.5 mm sockets.
   CONNECTIONS.md 3.3 says "clears shield cans of about 5 mm": correct the
   text, or keep add-on bottom parts away from these regions.
2. Read by hand: Amphenol 132289 PCB layout, Molex SD-105450-001 (shell
   tabs on 1.6 mm), ADL5375 package code and pin table, LTC5510 pin
   table, MAX2871 land 90-0013, AD9251 Rev C outline, Lattice
   FPGA-TN-02024 rev 5.x Table 3.2 (0.35 or 0.36 mm).
3. JLC POFV must also fill the thermal-via holes inside footprints
   (SiT9365, LMK00105, SOT-89 copy, FX3/ECP5 dog-bones are board vias).
   Ask JLC at the order whether footprint PTH holes of 0.2-0.3 mm are
   filled; if not, the vias under paste in LMK00105 and the SOT-89 copy
   lose solder.
4. Footprints to add at layout: 3 vias in the TQL9092 EP, GND vias at the
   NC pins of TQL9092 and TCM1-83X+, vias in the ADL5375 EP.
5. PA board: DECISIONS.md section 6 puts the driver under a shield frame.
   The same fence generator applies; the PA regions are not in a
   floorplan file yet.
