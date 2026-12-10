# xqsdr order cost (JLCPCB)

Status: estimate of 2026-12-10. The BOMs are a snapshot of the schematics at
20:01 (+03:00) on that day. Part prices and stock are from the JLCPCB parts
API on the same day. Prices and stock change every day: run the tools again
before the order.

All values are in USD.

## 1. How to make the numbers again

```
python3 tools/cost/bom_cost.py --qty 2 5 --out /tmp/xqsdr-cost
python3 tools/cost/order_total.py /tmp/xqsdr-cost/cost.json [--pcb low|mid|high]
```

| File | Function |
|---|---|
| `tools/cost/parts.py` | JLC part query (same endpoint as `jlc.py`) and LCSC lifecycle query, 24 h cache in `~/.cache/xqsdr-cost/` |
| `tools/cost/bom_cost.py` | BOM export with kicad-cli, part cost for N boards, Economic and Standard PCBA fees, joint and X-ray counts, stock risk |
| `tools/cost/order_total.py` | Order total: adds PCB fabrication, hand-fit parts, shipping and import charges from `assumptions.json` |
| `tools/cost/assumptions.json` | Inputs without an API: PCB price estimates, hand-fit parts, shipping, Turkish import |

Part cost model: order quantity = max(N x quantity per board + JLC attrition,
JLC minimum quantity). The unit price is the JLC price tier of that order
quantity. DNP parts are not counted.

## 2. Totals

First order: 5 PCBs of each design are made (JLC minimum). N boards of each
design are assembled. Economic PCBA, mid PCB estimate.

| Item | 2 + 2 | 5 + 5 |
|---|---:|---:|
| JLC parts, main | 923 | 2,050 |
| JLC assembly fees (Economic), main | 684 | 740 |
| PCB fabrication, main (5 pcs) | 75 | 75 |
| JLC parts, PA | 359 | 814 |
| JLC assembly fees (Economic), PA | 245 | 252 |
| PCB fabrication, PA (5 pcs) | 120 | 120 |
| Hand-fit parts (+ separate shipping) | 90 | 195 |
| Shipping to Turkey | 45 | 65 |
| **Ex-works + shipping** | **2,541** | **4,311** |
| Import: duty + VAT + clearance | 650 | 1,067 |
| **Landed total** | **3,191** | **5,379** |
| Landed per set (1 main + 1 PA) | 1,595 | 1,076 |

Range with the low and high PCB estimates: 3,135-3,265 (2 + 2) and
5,323-5,453 (5 + 5).

Board data used by the fee model:

| | Main | PA |
|---|---:|---:|
| Different LCSC codes (fitted) | 252 | 107 |
| Extended codes (fee in Economic) | 201 (197 not "preferred") | 75 (74 not "preferred") |
| SMT joints per board | 3,964 | 1,184 |
| THT joints per board | 71 | 21 |
| BGA / other leadless parts per board | 2 / 49 | 0 / 0 |
| Fitted parts per board | about 1,300 | about 460 |

### 2.1 Comparison with the earlier estimate

The earlier estimate was 1,650-1,750 for both boards. The budget is 350.

- The new ex-works total for 2 + 2 is 2,541 (+45 % to +54 %). The landed
  total is 3,191.
- The new parts cost per set is 641 at 2 + 2 and 573 at 5 + 5. The design
  target in DECISIONS.md section 11 was 260-300 per set. The main board parts
  alone are 410-461 per board.
- The budget of 350 is not possible with this design at JLCPCB. Even the
  parts of one set at 5 + 5 cost more than 350. With all the deferral options
  of section 5 (HF-only main board) the ex-works cost is still about 610 per
  set at 5 + 5.

Differences from the earlier estimate:

1. Part prices at the real order quantity (LCSC small-quantity tiers),
   attrition and minimum quantities (111 at 2 + 2).
2. The extended part fee is now 3.07 per code and per order (Economic). The
   two boards are two orders, so a code that is on both boards pays two fees.
   JLC moved parts from "basic" to "extended" (for example 0402 150 R, 270 R,
   4.99k and 0402CG102J500NT are now extended).
3. X-ray, per part (49-84 on the main board, see section 3).
4. Turkish import charges (about 650 at 2 + 2): since 2026-02-06 every
   import by a private person needs a regular customs declaration.

## 3. JLCPCB fee rules used

Source: https://jlcpcb.com/help/article/pcb-assembly-price ("Last updated on
Oct 22, 2026") and https://jlcpcb.com/capabilities/pcb-assembly-capabilities,
read 2026-12-10.

| Fee | Economic | Standard |
|---|---|---|
| Setup | 8.18 | 25.56 single side, 51.12 double side |
| Stencil | 1.53 | 8.21 single side, 16.42 double side |
| Feeder loading | 3.07 per extended code ("preferred" extended: no fee) | 1.53 per code, basic and extended |
| SMT joints | 0.0016 per joint | 0.0016 per joint (lower above 50,000) |
| Manual (THT) joints | 0.0164 per joint + 3.58 per order | same |
| X-ray (per part, "BGA, QFN and other leadless") | 1.64 (1-10), 0.82 (11-50), 0.49 (51-200), 0.33 (201-500) | same |
| Fixtures | none | 16.42 (1-29 boards) |
| Handling | none | Standard must cost at least 14.93 more than Economic; the difference is charged |
| Limits | 2, 4, 6 layers; 0.8-1.6 mm; one side only; BGA pitch >= 0.5 mm; IC pitch >= 0.4 mm; 2-50 boards | 1-32 layers, both sides |

Result:

- Economic is the less expensive option for both boards. Standard has a
  lower feeder fee (1.53 for each of 252 codes = 386 on the main board), but
  the handling rule makes Standard at least 14.93 more than Economic.
- Economic is possible only if all parts are on one side. The main board
  needs about 10,100 mm2 of courtyard on 19,800 mm2 (51 %), so one side is
  possible. Do not put parts on the bottom side, or the order becomes
  Standard (setup 51.12, stencil 16.42).
- Both BGAs have 0.8 mm pitch. The finest IC pitch is 0.4 mm (HD3SS3220).
  Both are in the Economic limits. Some parts are "Standard only" in the JLC
  library; the cart shows this. If one part is "Standard only", the board is
  Standard.
- X-ray: the fee table charges per part. The model counts all BGA, QFN, DFN,
  SON, LGA and LFCSP parts (51 per main board): 50 (2 boards) and 84
  (5 boards). If JLC X-rays only the BGAs, the fee is 7 and 16.

### 3.1 PCB fabrication (no public price API: estimate)

JLC gives exact prices only in the quote page. The values are estimates from
the published price points (6 layers, 100 x 100 mm, 5 pcs from 35.1;
https://jlcpcb.com/6-layer-pcb) and area scaling. Enter these settings in
https://cart.jlcpcb.com/quote before the order:

| Setting | Main | PA |
|---|---|---|
| Layers | 6 | 4 |
| Size | 165 x 120 mm | about 160 x 115 mm (no layout yet: courtyard sum 11,000 mm2 at 60 % fill) |
| Thickness | 1.6 mm | 0.8 mm |
| Stack-up / impedance | JLC06161H-2116, impedance control | none |
| Copper | 1 oz outer | 2 oz outer |
| Surface | ENIG (free at 6 layers) | ENIG |
| Via | POFV (via-in-pad, free at 6-20 layers) | POFV (charged at 4 layers) |
| Min track / space | 0.09 mm (BGA fan-out) | 0.15 mm |
| Quantity | 5 | 5 |
| Estimate | 60-95 (75) | 90-160 (120) |

Traps:

- The BGA fan-out uses 0.09 mm track and space (3.5 mil). JLC adds 20 % of
  the PCB price for "multilayer trace or spacing of 3.0-3.5 mil" at 4-8 layers
  (https://jlcpcb.com/help/article/In-what-cases-will-there-be-charged-extra).
  Cost: about 15. Use 0.10 mm where the fan-out allows it.
- Via hole 0.25 mm with 0.45 mm pad: JLC charges for holes below 0.3 mm with
  pads below 0.45 mm. Do not decrease the pad below 0.45 mm.
- 6-layer lead time is about 5 days longer since August 2026
  (https://jlcpcb.com/news/pcb-lead-time-and-price-adjustment-august2026).
- The MCPCB thermal fallback (DECISIONS.md section 0) has no design and is
  not in the totals. A 1-layer aluminium board, 5 pcs, is about 10-20.

### 3.2 Hand-fit parts

| Board | Refs | Part | Per board | Unit | Source |
|---|---|---|---:|---:|---|
| Main | J201, J301, J501, J1102, J6001, J7001 | Amphenol 132289 edge SMA | 6 | 5.53 | LCSC C3172723 (447 in stock) |
| Main | J901 | Würth 61300611121 (1x6) | 1 | 0.25 | LCSC C5444523 |
| Main | J902 | Würth 61300311121 (1x3) | 1 | 0.11 | LCSC C2915006 |
| PA | XF1001 | Keystone 3568 mini blade fuse holder | 1 | about 1.00 | DigiKey or Mouser (LCSC C5249699: 0 in stock) |
| PA | F1001 | 7.5 A mini blade fuse (Littelfuse 0297007.5WXNV or equivalent) | 1 | about 0.40 | local automotive shop |

Per set: 34.6. A separate LCSC order adds about 20 of shipping. C3172723 is
in the JLC library: JLC can also fit the SMAs (one more extended code, 3.07,
and no hand work).

Off-board items are not in the totals: PA heat sink (Rsa <= 0.4 K/W) and
12 V fan, coax and RJ45 cables, DC leads and XT30/XT60 plugs, USB 3 cable,
enclosure. DNP fallback parts (T50-2 toroids, SWD and NTC headers, trim
capacitors) are not in the totals.

### 3.3 Shipping and import (Turkey)

Assumptions:

- JLC express (DHL or FedEx), both designs in one parcel, 5 PCBs of each
  design: 45 (2 + 2), 65 (5 + 5).
- Presidential Decree 10813 (Official Gazette 2026-01-07, in force
  2026-02-06) removed the simplified EUR 30 courier route. Each import by a
  private person needs a regular customs declaration
  (https://taxnews.ey.com/news/2026-0158-turkiye-removes-simplified-entries-for-b2c-e-commerce-imports).
- Charges: customs duty 3 % (assumption for assembled boards, by GTIP code),
  VAT (KDV) 20 % on goods + shipping + duty, clearance fee 50. An additional
  duty (IGV) on China-origin goods is not included; if it applies, the
  import charge increases.
- WARNING: both orders are above EUR 1,500. The non-commercial limit for a
  private person is EUR 1,500 per shipment. Above it, the import needs the
  full procedure. Ask a customs broker before the order.

## 4. Top cost drivers

At 2 + 2 (ex-works 2,541):

| Driver | Cost | Share |
|---|---:|---:|
| Extended part fees (271 codes x 3.07, both orders) | 832 | 33 % |
| TCM1-83X+ (4 per main board, 13.62 each) | 109 | 4 % |
| PD55015-E (2 per PA, 21.26) | 85 | 3 % |
| AD9251BCPZ-80 | 75 | 3 % |
| AD9744ARUZRL7 (2 per main) | 69 | 3 % |
| LTC5510 (2 per main) | 51 | 2 % |
| X-ray, main (all leadless parts) | 50 | 2 % |
| LFE5U-25F-7BG256I | 48 | 2 % |
| PE42420F-Z (9 per main) | 38 | 2 % |
| MAX2871 (2 per main) | 38 | 1 % |
| G6S-2F relays (16 per PA) | 35 | 1 % |
| CYUSB3014, ADL5375 | 33 + 32 | 3 % |
| 312 lines below 5 each | 222 | 9 % |
| Attrition and minimum quantities | 111 | 4 % |

At 5 + 5 the part cost is larger (2,864) and the fees are a smaller share
(992, 23 %). Cost per main board sheet (parts, per board, 5 + 5): WB TX 93,
WB RX 77, ADC 48, HF RX 29, DAC 28, FPGA 28, power 23, clock 23, USB 23,
LO 19, PA interface 4. PA board: LPF bank 58, final 44, driver 20, bias 16,
T/R and coupler 13, MCU 8, power 2.

## 5. Stock risk

Rule: JLC stock < 5 x the need of 5 sets (both boards added), or LCSC
lifecycle not "normal". Need of 5 sets without attrition.

| Part (LCSC) | Board | Need 5 sets | JLC stock | Problem | Proposed action / alternate |
|---|---|---:|---:|---|---|
| LQW18AN4N3G80D 4.3 nH 0603 (C7216857) | main (L6020, L6021, L6027, L6028, L7024, L7025) | 30 | 3 | **Resolved (review round 3)** | Changed to LQW15AN4N3G80D (C412333, 0402, +-2 %, already on the board; new references L6059-L6062, L7041, L7042). Monte Carlo (calc/wb_filters.py): image band worst case lc_1270 53.3 -> 52.7 dB, lc_1690 56.6 -> 56.3 dB. LQW18AN4N3C00D (+-0.2 nH) was checked and rejected: 47.0 / 45.0 dB (the 4.3 nH are the image traps). |
| GJM1555C1H2R0WB01D 2 pF 0402 (C88885) | main (C6044, C6086, C6087, C7102, C7103) | 25 | 3 | **Resolved (review round 3)** | Changed to GJM1555C1H2R0BB01D (C161316, +-0.1 pF). Monte Carlo: lc_145 image 56.6 -> 55.7 dB (255-268 MHz), lc_1580 38.8 -> 38.7 dB. Note: the same run now uses the real LQW2UAS grade per value (J = +-5 % for some values; it was +-2 % for all). |
| ADT4-6T+ (C3304892) | main T501, PA T2001 | 10 | 12 | 5 + 5 takes all stock | Buy 12 into the JLC private parts library now. ADT4-6WT+ (8 in stock) has another case (not pin-compatible). H3-ADT4-6T+ (C55549385, 23 in stock) is a copy with other body dimensions and no verified data: do not use. Fallback: Mini-Circuits direct, hand-fit (CD637 gull-wing, easy to solder). |
| LTC5510IUF#TRPBF (C688646) | main | 10 | 15 | Tight | Same part in tubes: LTC5510IUF#PBF (C459909, 19 in stock, 18.68). No pin-compatible other mixer. Buy into the private library now. |
| 1812SMS-56NGLC (C20417004) | PA LPF | 70 | 100 | Tight | Buy now. Coilcraft genuine. The ±5 % version 1812SMS-56NJLC has 0 in stock. |
| 1812SMS-22NJLC (C19191646) | PA LPF | 50 | 112 | Tight | Buy now. 1812SMS-22NGLC (±2 %, 21 in stock). |
| 1812SMS-68NGLC (C20417023) | PA LPF | 35 | 93 | Tight | Buy now. 1812SMS-68NJLC (±5 %, 78 in stock) only after the PA LPF Monte Carlo. |
| PE42420F-Z (C3303823) | main (12 per board since review round 3: loop-back switch, 2 m output filter pair) | 60 | 86 | Tight | Buy now. PE42420E-Z (C500476) has 0 in stock. |
| CC0603FRNPO9BN430 43 pF 0603 (C519493) | main (9 per board since review round 3: bpf_17_10m now uses two) | 45 | 184 | Below the 5 x rule (225) | Option: GJM1555C1H430FB01D (C415393, 1 %, 0402, 3578 in stock) in all filters; changes the 0603 footprints in dac_lpf_54m and if_tx_bpf (new references on sheets 05 and 07). Not done. |
| TC4-1W-7ALN+ (C7498649) | main (2 per board, review round 3) | 10 | 2990 | OK | Replaces two of the four TCM1-83X+ (13.0-13.6 each) per board. |
| G6K-2F-Y DC5 (C2982926) | main | 55 | 17,193 | LCSC lifecycle "sold_out" | No action for this order. |
| RSFP2312E (C336170) | main | 15 | 4,625 | LCSC lifecycle "sold_out" | No action for this order. |
| IHLP2525CZER6R8M01 (C506575), IHLP2525CZER1R5M01 (C845020) | main | 10, 5 | 7,679, 5,783 | LCSC lifecycle "stop_product" (Vishay EOL) | No action for this order. Successor series IHLP2525CZER...M11 (same footprint, C845028: 0 in stock at JLC) for later builds. |

No fitted part is missing from the JLC library. The LFE5U-25F-7BG256I has
780 in stock (the -8BG381C has only 5: do not change to it).

"Buy now": JLC can buy parts into the private parts library of the account
before the PCBA order. The parts then wait for the order. This removes the
risk that the stock goes below the need between now and the order.

## 6. Cost reduction, ranked by saving against risk

Saving at 2 + 2 / 5 + 5, ex-works. "No loss" means no performance loss.

| # | Change | Saving | Loss |
|---|---|---:|---|
| 1 | Order 5 + 5 in place of 2 + 2: fees and PCB are shared | per set 1,595 -> 1,076 landed | No loss. Total cash is higher. |
| 2 | 150 R FRC0402F1500TS (7 parts) -> 0402WGF1500TCE (C25082, "preferred" extended, 1 % 0402, no fee in Economic) | 3 / 3 | No loss. |
| 3 | Power-path threshold and regulator divider resistors (R103-R127: 76.8k, 10.2k, 30.1k, 390k, 118k, 51.1k, 37.4k, 453k, 84.5k, 4.99k) and R1051 887k (VBUS detect): change to values already on the board or to basic or "preferred" values (10k basic; 24k, 49.9k, 300k preferred). Keep R1033 6.04k (FX3 USB reference resistor). | up to 34 / 34 | No loss if each rail and threshold stays in its tolerance. Calculate each again with the resistor tolerance. |
| 4 | More value merges with `calc/merge.py` for extended passives used once or twice (main: 45 capacitors, 19 inductors, 16 resistors; PA: 17). Estimate: 25-40 codes removed | 77-123 / same | No loss if the merge.py Monte Carlo gate passes (the gate keeps each mask segment). |
| 5 | Basic substitution of the remaining extended passives | about 0 | Checked: of 128 extended R and C codes, 14 have a basic part of the same value and size, but all have a wider tolerance, X7R in place of C0G, or a lower voltage rating. Not recommended. |
| 6 | GPS module U207 MAX-M10S DNP, fit later by hand | 26 / 59 | GPS discipline absent until it is fitted. The TCXO stays. LGA module: hot air necessary. |
| 7 | TCM1-83X+ (2 per main board since review round 3, was 4; 13.0-13.6 at LCSC): buy elsewhere and hand-fit | JLC side about half of 112 / 263; net saving = this minus source price, shipping and import | No loss with genuine parts. DB1627 has pads under the body: paste and hot air. Copies (H2TCM1-83X+ 5.25, HT-TCM1-83X+ 5.52) have no verified RF data: not for the one-run order. |
| 8 | WB TX path (sheet 07) DNP, fit later | 216 / 490 | No wideband transmit (no satellite uplink) until the rework. The rework has QFN, LFCSP, TQFN and LGA parts (LTC5510, ADL5375, MAX2871, PE42420): hot air and stencil necessary, high risk. Against DECISIONS.md section 0 (the first order has all features). |
| 9 | HF-only main board: WB RX, WB TX and LO (sheets 06, 07, 08) DNP | 709 / 1,244 | All of the wideband converter is absent. Against DECISIONS.md section 0. Only if the budget is the hard limit. |
| 10 | Standard PCBA in place of Economic | negative | Standard is always at least 14.93 more (handling rule). Use Standard only if the cart sets a part as "Standard only". |
| 11 | BGA fan-out at 0.10 mm in place of 0.09 mm | about 15 (avoids the 20 % PCB surcharge) | No loss if the fan-out still routes. |

Not recommended: a lower-cost ECP5 (LFE5U-25F-6BG256C: 0 in stock; -6BG256I:
7 in stock and 38.95), AD9744ARUZ tubes (0 in stock), copy parts of
Mini-Circuits baluns and transformers (no verified data above 1 GHz).

Realistic order after the no-loss items 2-4 (about 115-160 less): 2 + 2
about 2,400 ex-works and 3,000 landed; 5 + 5 about 4,170 ex-works and
5,200 landed (about 1,040 per set).

## 7. Open items before the order

1. Done (review round 3): the two blocking parts are changed and the WB
   filter Monte Carlo is run again (section 5).
2. Buy the tight-stock parts into the JLC private parts library.
3. Get the real PCB quotes with the settings of section 3.1. Replace the
   estimates in `tools/cost/assumptions.json`.
4. Confirm one-sided placement on both boards (Economic PCBA).
5. Ask a customs broker about the EUR 1,500 limit and the duty rate.
6. Run `bom_cost.py` again on the final schematics (the schematics change
   now).
