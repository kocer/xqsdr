# Filter designs

This file gives the realised LC filters of the main board and of the PA
board. The values, the part numbers and the check results are in
`calc/filters_final.json`. The schematic generators read that file. Do not
copy values from this file by hand.

Date of the calculation and of the JLC stock data: 2026-12-10.

## 1. Method

The tools are in `calc/`.

| File | Function |
|---|---|
| `parts.py` | Inductor and capacitor models from datasheet data. JLC part table. |
| `ladder.py` | ABCD analysis of LC ladders. ngspice netlist export. |
| `synth.py` | Prototypes, transforms, refinement, realisation, Monte Carlo. |
| `hf_filters.py` | Main board filters: masks and candidate topologies. |
| `pa_lpf.py` | PA low-pass filters with air-core inductor strings. Capacitor stress. |
| `spicecheck.py` | ngspice cross-check. |
| `final.py` | Capacitor part search, final Monte Carlo, ngspice check, `filters_final.json`. |

The steps for each filter are:

1. Exact prototype. Chebyshev g values come from the closed formula. The
   elliptic (Cauer) prototype comes from a Darlington synthesis: the
   Feldtkeller equation gives the reflection function, and zero shifting
   extracts the shunt capacitors and the series LC tanks. The self-test in
   `synth.py` compares each prototype with the `scipy.signal` response. The
   error is less than 1e-6 dB.
2. Transform. Low-pass (pi form), high-pass (dual T form, one inductor for
   each transmission zero), LP to BP, and Dishal coupled resonators (top-C
   coupling, series-C end coupling). The transforms are also checked against
   `scipy.signal` (error less than 1e-8 dB).
3. Refinement. `scipy.optimize.least_squares` (trust region, bounds) on the
   logarithm of each value. The residuals are soft-hinge violations of the
   mask with a design margin (0.4 dB insertion loss, 2.5 dB return loss,
   3 dB attenuation). The analysis uses the real part models (step 6). The
   bounds keep each inductor in the range of the part family. This replaces
   the Nelder-Mead search of the first version, which did not converge and
   gave values such as 0 pF and 1e17 pF.
4. Realisation. Each inductor gets one of the nearest values that JLC has
   in stock (two or three candidates). For each combination, a second
   refinement adjusts the capacitors. Then each capacitor goes to a value
   that JLC has in stock (Yageo C0G, best grade for each value, from the
   stock scan in `jlc_cache.json`). From 2.2 nF up, two equal parts in
   parallel are also allowed. A neighbour search (one value and pairs of
   values, one step) minimises the mask violation.
5. Monte Carlo. 1000 samples (PA board: 600). Inductors: tolerance of the
   stocked grade (F 1 %, G 2 %, J 5 %). Capacitors: tolerance of the
   selected JLC part (F 1 %, G 2 %, J 5 %; below 10 pF B grade, 0.1 pF).
   Inductor loss: factor 0.8 to 1.25 on each inductor. Uniform
   distributions. The worst sample is compared with the mask.
6. Selection. Each filter has several candidate topologies. The selected
   design meets the mask in the Monte Carlo worst case with the fewest
   inductors. Among equal designs, the design with the largest worst-case
   margin is selected.
7. ngspice. Each selected design is exported with `ladder.spice()` and
   simulated with ngspice 44.2 (AC analysis, 50 ohm source and load). The
   netlist contains the same part models: the inductor loss is a resistor
   with a value that is a function of the AC variable `hertz`.

## 2. Part models

The inductor model has the topology of the Coilcraft lumped model
(Document 158): Rs in series with ((Ra(f) + L) parallel (R1 + Cp)), with
Ra(f) = a f^alpha.

| Family | Source of the data | Model |
|---|---|---|
| Murata LQW2UAS (1008, ceramic core) | Reference specification JELF243A-0085J: Q min at the Q test frequency, DCR max, SRF min. Q curve of LQW2UAS4R7J00 (Q about 24 from 10 to 30 MHz). | Rs = DCR max. alpha = 1 (the curve shows Q almost constant from 10 to 30 MHz). a gives Q = 1.2 x Q min at the Q test frequency. Cp from 1.25 x SRF min. |
| Murata LQW18AN (0603, ceramic core) | Reference specification: Q min at 100-250 MHz, DCR max, SRF min. | As LQW2UAS, but alpha = 0.5 (no curve, conservative). Not used in the final designs. |
| Coilcraft 1812CS | Document 158-17 (R1, R2, C, L, k). | The Coilcraft model without change. Not used in the final designs (low JLC stock, Q not better at HF). |
| Air core, XR2929SQ and 1812SMS | JLC data: Q 180 at 50 MHz (XR2929SQ-361). The XR part is a copy of the Coilcraft 2929SQ and has no published measurement. | Q 120 at 50 MHz (derated), alpha = 0.5 (skin effect), Rs = DCR. |
| C0G capacitor | - | Constant Q (500 main board, 1000 PA board). ESL 0.5 nH (0402/0603) or 1 nH (1206). |

Unloaded Q of the model (typical, before the 0.8 to 1.25 Monte Carlo
loss factor):

| Part | 1.9 MHz | 3.75 MHz | 6.3 MHz | 12 MHz | 24 MHz | 52 MHz |
|---|---|---|---|---|---|---|
| LQW2UAS 220 nH | 3 | 6 | 9 | 16 | 26 | 41 |
| LQW2UAS 1 µH | 6 | 11 | 16 | 24 | 33 | 42 |
| LQW2UAS 2.2 µH | 8 | 13 | 17 | 23 | 29 | 31 |
| LQW2UAS 4.7 µH | 9 | 14 | 17 | 21 | 22 | 14 |
| LQW2UAS 5.6 µH | 10 | 15 | 18 | 21 | 22 | 11 |
| Air core 100 nH | 20 | 30 | 40 | 57 | 82 | 122 |
| Air core 500 nH | 22 | 32 | 42 | 58 | 83 | 121 |

Important result of the model: the unloaded Q of the ceramic-core chip
inductors is much lower at 160 m and 80 m than the value Q = 25 of
DECISIONS.md section 3.1. The DC resistance sets the limit there.

## 3. Masks and changes

The masks are in `calc/hf_filters.py` (`SPECS`) and `calc/pa_lpf.py`.

| Filter | Pass band | Stop bands | Change against the first version |
|---|---|---|---|
| bpf_160m | 1.8-2.0 MHz, IL ≤ 4.0 dB, RL ≥ 10 dB | ≤ 1.0 MHz: 30 dB; 4-60 MHz: 30 dB | None (design margin for the stop bands 4.5 dB, note 3) |
| bpf_80m | 3.5-4.0 MHz, IL ≤ 3.5 dB, RL ≥ 10 dB | ≤ 1.8 MHz: 30 dB; 7.5-60 MHz: 30 dB | None |
| bpf_60_40m | 5.25-7.3 MHz, IL ≤ 2.5 dB, RL ≥ 12 dB | ≤ 2.6 MHz: 30 dB; 14.6-60 MHz: 30 dB | None |
| bpf_30_20m | 10.1-14.35 MHz, IL ≤ 2.5 dB, RL ≥ 12 dB | ≤ 5.0 MHz: 30 dB; 28.7-60 MHz: 30 dB | None |
| bpf_17_10m | 18-29.7 MHz, IL ≤ 2.5 dB, RL ≥ 12 dB | ≤ 9.0 MHz: 30 dB; 59-120 MHz: 30 dB | None |
| bpf_6m | 50-54 MHz, IL ≤ 3.0 dB, RL ≥ 10 dB | ≤ 30 MHz: 45 dB; 106-110 MHz: 45 dB; 80-400 MHz: 30 dB | Was 80-200 MHz: 45 dB. See note 1. |
| aaf_54m | 1-54 MHz, IL ≤ 1.5 dB, RL ≥ 15 dB | 80-400 MHz: 50 dB | IL was 1.2 dB. Only 1-2 % inductors. See note 2. |
| dac_lpf_54m | 1-54 MHz, IL ≤ 1.2 dB, RL ≥ 15 dB | 106-400 MHz: 50 dB | None |
| if_rx_bpf | 45-75 MHz, IL ≤ 3.0 dB, RL ≥ 12 dB | ≤ 33 MHz: 25 dB; 88-400 MHz: 25 dB | None |
| if_tx_bpf | 50-70 MHz, IL ≤ 3.0 dB, RL ≥ 12 dB | ≤ 30 MHz: 30 dB; 90-400 MHz: 40 dB | None |

Note 1 (6 m). The signals at 26-30 MHz and at 106-110 MHz alias onto
50-54 MHz at 80 MSPS. The mask keeps 45 dB in these two bands. In the rest
of 80-400 MHz, the anti-alias LPF after the preamplifier gives at least
50 dB before the ADC. There the band-pass filter only protects the
preamplifier from FM broadcast and VHF signals, so 30 dB is sufficient.

Note 2 (anti-alias LPF). With the J-grade (5 %) LQW2UAS parts, the Monte
Carlo return loss was 14.4-14.9 dB (limit 15 dB). The design now uses only
the G and F grades (2 % and 1 %). Then the worst-case insertion loss at the
54 MHz band edge is 1.2 dB, with no margin. The limit is now 1.5 dB at the
band edge. Effect: in the worst case, 0.3 dB less sensitivity at the upper
edge of the 6 m band only. The loss at 1-30 MHz is less than 0.4 dB
(nominal). More inductors (order 9) did not give a better result.

Note 3 (160 m). With the unloaded Q of the inductors at 1.9 MHz (about 9,
section 2), the three-inductor designs had a worst-case stop-band
attenuation of 29.9 dB. A four-inductor design (elliptic HP 5 + elliptic
LP 5) meets the original mask with 0.5 dB margin and has a lower loss
(2.7 dB nominal).

## 4. Main board filters

All main-board filters use Murata LQW2UAS (1008, ceramic core) inductors and
Yageo C0G capacitors (50 V; 0402, 0603 or 0805; best grade in JLC stock for
each value). The HF band-pass filters are a cascade of an elliptic high-pass
filter (dual T form: series C, shunt series-LC) and an elliptic low-pass
filter (pi form: shunt C, series parallel-LC tank). In the candidate search,
no Dishal coupled-resonator design (160 m, 80 m, 6 m; 2 to 4 resonators)
met its mask in the Monte Carlo worst case, and the Chebyshev LP-to-BP
designs that passed (30-20 m, 17-10 m) needed 5 inductors. With Q of 9 to
25, a low loaded Q is necessary, and the HP + LP cascade gives it. The anti-alias and DAC filters are elliptic low-pass filters
of order 7. The IF filters are elliptic HP + elliptic LP cascades.

The info column of `filters_final.json` (`info_attenuation_dB`) gives the
attenuation at 88-108 MHz (FM broadcast at the preamplifier input) and the
minimum from 60 to 400 MHz.

### 4.1 Results (Monte Carlo 1000 samples)

| Filter | Topology | Inductors | IL nom / MC worst (limit) | RL nom / MC worst (limit) | Attenuation nom / MC worst (limit) | MC | ngspice max ΔS21, pass band |
|---|---|---|---|---|---|---|---|
| bpf_160m | HP5e+LP5e rs40 x0.85 | 4 | 2.74 / 3.46 dB (≤ 4) | 17.1 / 13.6 dB (≥ 10) | 0.1-1 MHz: 35.4 / 30.5 dB (≥ 30)<br>4-60 MHz: 35.7 / 30.9 dB (≥ 30) | PASS | 0.0000 dB |
| bpf_80m | HP3e+LP5e rs40 x0.92 | 3 | 2.35 / 2.96 dB (≤ 3.5) | 14.4 / 11.1 dB (≥ 10) | 0.1-1.8 MHz: 33.8 / 31.5 dB (≥ 30)<br>7.5-60 MHz: 34.1 / 30.9 dB (≥ 30) | PASS | 0.0000 dB |
| bpf_60_40m | HP5e+LP3e rs30 x0.85 | 3 | 1.62 / 2.0 dB (≤ 2.5) | 15.7 / 13.4 dB (≥ 12) | 0.1-2.6 MHz: 34.4 / 30.1 dB (≥ 30)<br>14.6-60 MHz: 33.2 / 31.1 dB (≥ 30) | PASS | 0.0000 dB |
| bpf_30_20m | HP5e+LP3e rs30 x0.85 | 3 | 1.42 / 1.74 dB (≤ 2.5) | 15.9 / 12.5 dB (≥ 12) | 0.1-5 MHz: 34.2 / 32.5 dB (≥ 30)<br>28.7-60 MHz: 34.3 / 33.2 dB (≥ 30) | PASS | 0.0000 dB |
| bpf_17_10m | HP3e+LP5e rs30 x0.92 | 3 | 1.17 / 1.45 dB (≤ 2.5) | 15.7 / 13.0 dB (≥ 12) | 0.1-9 MHz: 33.4 / 32.9 dB (≥ 30)<br>59-120 MHz: 35.4 / 35.1 dB (≥ 30) | PASS | 0.0000 dB |
| bpf_6m | HP5e+LP3e rs30 x0.85 | 3 | 1.59 / 1.97 dB (≤ 3) | 17.9 / 13.8 dB (≥ 10) | 0.1-30 MHz: 49.3 / 47.4 dB (≥ 45)<br>106-110 MHz: 51.6 / 50.1 dB (≥ 45)<br>80-400 MHz: 33.9 / 32.5 dB (≥ 30) | PASS | 0.0000 dB |
| aaf_54m | LP7e rp0.02 rs70 x1.02 | 3 | 1.0 / 1.21 dB (≤ 1.5) | 21.0 / 18.6 dB (≥ 15) | 80-400 MHz: 53.7 / 51.6 dB (≥ 50) | PASS | 0.0000 dB |
| dac_lpf_54m | LP7e rp0.02 rs50 x1.06 | 3 | 0.43 / 0.53 dB (≤ 1.2) | 26.0 / 23.3 dB (≥ 15) | 106-400 MHz: 53.8 / 50.2 dB (≥ 50) | PASS | 0.0000 dB |
| if_rx_bpf | HP5e+LP5e rs35 x0.9 | 4 | 1.67 / 2.34 dB (≤ 3) | 16.8 / 13.1 dB (≥ 12) | 1-33 MHz: 29.6 / 25.6 dB (≥ 25)<br>88-400 MHz: 29.6 / 28.1 dB (≥ 25) | PASS | 0.0000 dB |
| if_tx_bpf | HP5e+LP5e rs45 x0.9 | 4 | 1.78 / 2.33 dB (≤ 3) | 16.5 / 13.1 dB (≥ 12) | 1-30 MHz: 34.6 / 33.2 dB (≥ 30)<br>90-400 MHz: 44.7 / 40.9 dB (≥ 40) | PASS | 0.0000 dB |

Total inductors on the main board: 33.

### 4.2 Components (from the input port to the output port)

Notation: pC shunt C; sC series C; sL series L; sLC series arm L parallel C;
pLC shunt arm L in series with C; pLpC shunt arm L parallel C.

**bpf_160m** (LQW2UAS):

| Arm | Position | Part | Value | MPN | JLC |
|---|---|---|---|---|---|
| 0 | sC | C | 2.7 nF | CC0603JRNPO9BN272 | C326759 |
| 1 | pLC | L | 5.6 µH | LQW2UAS5R6J0CL | C3224634 |
| 1 | pLC | C | 5.4 nF (2 x 2700 pF) | CC0603JRNPO9BN272 | C326759 |
| 2 | sC | C | 1.5 nF | CC0805FRNPO9BN152 | C541572 |
| 3 | pLC | L | 5.6 µH | LQW2UAS5R6J0CL | C3224634 |
| 3 | pLC | C | 6.8 nF | CC0603JRNPO9BN682 | C513559 |
| 4 | sC | C | 2.7 nF | CC0603JRNPO9BN272 | C326759 |
| 5 | pC | C | 560 pF | CC0402FRNPO9BN561 | C5182456 |
| 6 | sLC | L | 2.2 µH | LQW2UAS2R2J00L | C703712 |
| 6 | sLC | C | 680 pF | CC0402FRNPO9BN681 | C5182457 |
| 7 | pC | C | 1.5 nF | CC0805FRNPO9BN152 | C541572 |
| 8 | sLC | L | 3.3 µH | LQW2UAS3R3J0CL | C5788453 |
| 8 | sLC | C | 220 pF | CC0402FRNPO9BN221 | C326765 |
| 9 | pC | C | 1.2 nF | CC0603GRNPO9BN122 | C576796 |

**bpf_80m** (LQW2UAS):

| Arm | Position | Part | Value | MPN | JLC |
|---|---|---|---|---|---|
| 0 | sC | C | 430 pF | CC0603JRNPO9BN431 | C309472 |
| 1 | pLC | L | 4.7 µH | LQW2UAS4R7J00L | C703710 |
| 1 | pLC | C | 2.2 nF | CC0603FRNPO9BN222 | C576780 |
| 2 | sC | C | 240 pF | CC0603GRNPO9BN241 | C7500404 |
| 3 | pC | C | 200 pF | CC0603FRNPO9BN201 | C519569 |
| 4 | sLC | L | 1.5 µH | LQW2UAS1R5G0CL | C2044316 |
| 4 | sLC | C | 300 pF | CC0402JRNPO9BN301 | C5182429 |
| 5 | pC | C | 330 pF | CC0402FRNPO9BN331 | C541473 |
| 6 | sLC | L | 2.2 µH | LQW2UAS2R2J00L | C703712 |
| 6 | sLC | C | 91 pF | CC0402FRNPO9BN910 | C541440 |
| 7 | pC | C | 620 pF | CC0603FRNPO9BN621 | C5185462 |

**bpf_60_40m** (LQW2UAS):

| Arm | Position | Part | Value | MPN | JLC |
|---|---|---|---|---|---|
| 0 | sC | C | 820 pF | CC0805FRNPO9BN821 | C527190 |
| 1 | pLC | L | 2.2 µH | LQW2UAS2R2J00L | C703712 |
| 1 | pLC | C | 1.8 nF | CC0603FRNPO9BN182 | C5182459 |
| 2 | sC | C | 1 nF | CC0402FRNPO9BN102 | C5182455 |
| 3 | pLC | L | 1.5 µH | LQW2UAS1R5G0CL | C2044316 |
| 3 | pLC | C | 5.4 nF (2 x 2700 pF) | CC0603JRNPO9BN272 | C326759 |
| 4 | sC | C | 1.8 nF | CC0603FRNPO9BN182 | C5182459 |
| 5 | pC | C | 1 nF | CC0402FRNPO9BN102 | C5182455 |
| 6 | sLC | L | 820 nH | LQW2UASR82G00L | C1333055 |
| 6 | sLC | C | 110 pF | CC0603JRNPO9BN111 | C327208 |
| 7 | pC | C | 680 pF | CC0402FRNPO9BN681 | C5182457 |

**bpf_30_20m** (LQW2UAS):

| Arm | Position | Part | Value | MPN | JLC |
|---|---|---|---|---|---|
| 0 | sC | C | 750 pF | CC0603JRNPO9BN751 | C113798 |
| 1 | pLC | L | 1.5 µH | LQW2UAS1R5G0CL | C2044316 |
| 1 | pLC | C | 680 pF | CC0402FRNPO9BN681 | C5182457 |
| 2 | sC | C | 680 pF | CC0402FRNPO9BN681 | C5182457 |
| 3 | pLC | L | 560 nH | LQW2UASR56G00L | C1333056 |
| 3 | pLC | C | 4.4 nF (2 x 2200 pF) | CC0603FRNPO9BN222 | C576780 |
| 4 | sC | C | 750 pF | CC0603JRNPO9BN751 | C113798 |
| 5 | pC | C | 560 pF | CC0402FRNPO9BN561 | C5182456 |
| 6 | sLC | L | 330 nH | LQW2UASR33G0CL | C6584871 |
| 6 | sLC | C | 75 pF | CC0402FRNPO9BN750 | C541439 |
| 7 | pC | C | 430 pF | CC0603JRNPO9BN431 | C309472 |

**bpf_17_10m** (LQW2UAS):

| Arm | Position | Part | Value | MPN | JLC |
|---|---|---|---|---|---|
| 0 | sC | C | 130 pF | CC0402JRNPO9BN131 | C576705 |
| 1 | pLC | L | 560 nH | LQW2UASR56G00L | C1333056 |
| 1 | pLC | C | 680 pF | CC0402FRNPO9BN681 | C5182457 |
| 2 | sC | C | 68 pF | CC0402FRNPO9BN680 | C389103 |
| 3 | pC | C | 3.6 pF | CC0402BRNPO9BN3R6 | C541336 |
| 4 | sLC | L | 330 nH | LQW2UASR33G0CL | C6584871 |
| 4 | sLC | C | 20 pF | CC0402FRNPO9BN200 | C327010 |
| 5 | pC | C | 68 pF | CC0402FRNPO9BN680 | C389103 |
| 6 | sLC | L | 330 nH | LQW2UASR33G0CL | C6584871 |
| 6 | sLC | C | 12 pF | CC0402FRNPO9BN120 | C326662 |
| 7 | pC | C | 82 pF | CC0402FRNPO9BN820 | C526982 |

**bpf_6m** (LQW2UAS):

| Arm | Position | Part | Value | MPN | JLC |
|---|---|---|---|---|---|
| 0 | sC | C | 22 pF | CC0402FRNPO9BN220 | C277482 |
| 1 | pLC | L | 560 nH | LQW2UASR56G00L | C1333056 |
| 1 | pLC | C | 62 pF | CC0402FRNPO9BN620 | C541438 |
| 2 | sC | C | 9.1 pF | CC0402BRNPO9BN9R1 | C526972 |
| 3 | pLC | L | 330 nH | LQW2UASR33G0CL | C6584871 |
| 3 | pLC | C | 470 pF | CC0402FRNPO9BN471 | C513551 |
| 4 | sC | C | 33 pF | CC0402FRNPO9BN330 | C327064 |
| 5 | pC | C | 180 pF | CC0402FRNPO9BN181 | C541470 |
| 6 | sLC | L | 82 nH | LQW2UAS82NG00L | C703708 |
| 6 | sLC | C | 30 pF | CC0402FRNPO9BN300 | C526980 |
| 7 | pC | C | 130 pF | CC0402JRNPO9BN131 | C576705 |

**aaf_54m** (LQW2UAS):

| Arm | Position | Part | Value | MPN | JLC |
|---|---|---|---|---|---|
| 0 | pC | C | 22 pF | CC0402FRNPO9BN220 | C277482 |
| 1 | sLC | L | 100 nH | LQW2UASR10G0CL | C1330579 |
| 1 | sLC | C | 39 pF | CC0402FRNPO9BN390 | C327068 |
| 2 | pC | C | 82 pF | CC0402FRNPO9BN820 | C526982 |
| 3 | sLC | L | 220 nH | LQW2UASR22F0CL | C3223998 |
| 3 | sLC | C | 4.7 pF | CC0402BRNPO9BN4R7 | C325453 |
| 4 | pC | C | 82 pF | CC0402FRNPO9BN820 | C526982 |
| 5 | sLC | L | 120 nH | LQW2UASR12G00L | C703706 |
| 5 | sLC | C | 24 pF | CC0402FRNPO9BN240 | C541435 |
| 6 | pC | C | 24 pF | CC0402FRNPO9BN240 | C541435 |

**dac_lpf_54m** (LQW2UAS):

| Arm | Position | Part | Value | MPN | JLC |
|---|---|---|---|---|---|
| 0 | pC | C | 16 pF | CC0402FRNPO9BN160 | C541434 |
| 1 | sLC | L | 82 nH | LQW2UAS82NG00L | C703708 |
| 1 | sLC | C | 27 pF | CC0402FRNPO9BN270 | C277506 |
| 2 | pC | C | 43 pF | CC0603FRNPO9BN430 | C519493 |
| 3 | sLC | L | 100 nH | LQW2UASR10G0CL | C1330579 |
| 3 | sLC | C | 16 pF | CC0402FRNPO9BN160 | C541434 |
| 4 | pC | C | 62 pF | CC0402FRNPO9BN620 | C541438 |
| 5 | sLC | L | 150 nH | LQW2UASR15J0CL | C2043109 |
| 5 | sLC | C | 4.3 pF | CC0402BRNPO9BN4R3 | C541338 |
| 6 | pC | C | 36 pF | CC0402FRNPO9BN360 | C541436 |

**if_rx_bpf** (LQW2UAS):

| Arm | Position | Part | Value | MPN | JLC |
|---|---|---|---|---|---|
| 0 | sC | C | 75 pF | CC0402FRNPO9BN750 | C541439 |
| 1 | pLC | L | 270 nH | LQW2UASR27J00L | C703705 |
| 1 | pLC | C | 110 pF | CC0603JRNPO9BN111 | C327208 |
| 2 | sC | C | 36 pF | CC0402FRNPO9BN360 | C541436 |
| 3 | pLC | L | 220 nH | LQW2UASR22F0CL | C3223998 |
| 3 | pLC | C | 180 pF | CC0402FRNPO9BN181 | C541470 |
| 4 | sC | C | 56 pF | CC0402FRNPO9BN560 | C526981 |
| 5 | pC | C | 24 pF | CC0402FRNPO9BN240 | C541435 |
| 6 | sLC | L | 68 nH | LQW2UAS68NG00L | C703709 |
| 6 | sLC | C | 47 pF | CC0402FRNPO9BN470 | C277503 |
| 7 | pC | C | 62 pF | CC0402FRNPO9BN620 | C541438 |
| 8 | sLC | L | 100 nH | LQW2UASR10G0CL | C1330579 |
| 8 | sLC | C | 16 pF | CC0402FRNPO9BN160 | C541434 |
| 9 | pC | C | 47 pF | CC0402FRNPO9BN470 | C277503 |

**if_tx_bpf** (LQW2UAS):

| Arm | Position | Part | Value | MPN | JLC |
|---|---|---|---|---|---|
| 0 | sC | C | 43 pF | CC0603FRNPO9BN430 | C519493 |
| 1 | pLC | L | 220 nH | LQW2UASR22F0CL | C3223998 |
| 1 | pLC | C | 200 pF | CC0603FRNPO9BN201 | C519569 |
| 2 | sC | C | 27 pF | CC0402FRNPO9BN270 | C277506 |
| 3 | pLC | L | 150 nH | LQW2UASR15J0CL | C2043109 |
| 3 | pLC | C | 750 pF | CC0603JRNPO9BN751 | C113798 |
| 4 | sC | C | 82 pF | CC0402FRNPO9BN820 | C526982 |
| 5 | pC | C | 82 pF | CC0402FRNPO9BN820 | C526982 |
| 6 | sLC | L | 68 nH | LQW2UAS68NG00L | C703709 |
| 6 | sLC | C | 43 pF | CC0603FRNPO9BN430 | C519493 |
| 7 | pC | C | 100 pF | CC0402FRNPO9BN101 | C327198 |
| 8 | sLC | L | 100 nH | LQW2UASR10G0CL | C1330579 |
| 8 | sLC | C | 15 pF | CC0402FRNPO9BN150 | C326803 |
| 9 | pC | C | 62 pF | CC0402FRNPO9BN620 | C541438 |

## 5. PA board low-pass filters

### 5.1 Design basis (decision of 2026-12-10)

This design replaces the first version (push-pull PA, 50 ohm to 50 ohm,
A2 >= 30 dB). In that version, 30-20 m and 12-10 m missed A2 nominally
(27-29 dB) because the Nelder-Mead search did not converge.

- The PA is single-ended: 2x PD55015-E in parallel, class A, no wound
  magnetics. Each LPF transforms the PA load R_PA to the 50 ohm antenna port.
  R_PA is a parameter (`--rpa`, default 4.5 ohm). The PA design can move it
  in the range 4-5 ohm. Then run `pa_lpf.py --rpa <value>` and `final.py`
  again.
- The receive path does not go through these filters (the T/R relay is on
  the antenna side). Only the forward direction is designed.
- A DC block (4 x 100 nF C0G 100 V, C1206N104J101T, C2940749, in parallel)
  is the first element. It is part of the filter model. One DC block before
  the filter-select relays is sufficient for all 7 filters (the tables list
  it in each filter, because each model contains it). The drain DC current
  (about 3.3 A) does not flow through the filter.
- Even harmonics are not cancelled (single-ended stage). Targets: return
  loss at the PA port >= 20 dB in the pass band; attenuation >= 40 dB from
  2 x f_low to 3 x f_low (6 m: >= 45 dB, because the spurious limit there is
  -60 dBc); >= 45 dB from 3 x f_low to 12 x f_high. Attenuation is the
  transducer loss from an R_PA source into 50 ohm.
- Monte Carlo pass criterion: A2 and A3 at or above the target, return loss
  >= 17 dB (3 dB below the design target).

### 5.2 Topology

From the PA side: DC block, then k sections (k = 3, 4 or 5) of a series arm
and a shunt capacitor. A series arm is a parallel LC tank (one transmission
zero) or a plain inductor. The start values come from a cascade of k
low-pass L sections with equal resistance ratios (R_PA to 50 ohm). The
series inductors become tanks with notches at about 2.1 to 3.5 x f_low.
Variants with a plain inductor at the PA end and/or at the antenna end give
better attenuation at VHF/UHF, where the tank capacitors bypass the
inductors. The refinement, realisation and Monte Carlo steps are the same as
for the main board. Each string part is a random sample of its own in the
Monte Carlo.

### 5.3 Stress model

- Source: R_PA with 15 W available into a matched R_PA load. A stiff
  (voltage) source is not used: a class A stage cannot swing more RF drain
  current than its bias current, so it is closer to a current source.
- Load: VSWR 3, all phases (37 steps), 9 frequencies in the band.
- Capacitor voltage rating: at least 2 x the peak voltage at 15 W into a
  matched load (GENERATORS.md rule), and at least 1.25 x the peak voltage at
  VSWR 3 (fault case; the reflected-power foldback limits its duration).
- Capacitor dissipation estimate: I_rms^2 x ESR, with ESR = X/1000 + 30 mohm
  (C0G at HF, estimate). A position may use 2 to 4 equal parts in parallel.
  Limit: 0.1 W per 0805/1206 part.
- Inductor current: the Irms rating (15 degC rise) of each string part must
  be at least the worst-case RMS current.

### 5.4 Status

The targets are at the limit of what the stocked parts give. Most PA
capacitors are 5 % parts (100 V and 200 V C0G with 1 % grade are rare in JLC
stock), and the tank capacitors set the notch frequencies. The worst-case
A2 in the Monte Carlo is 6-8 dB below the nominal A2. With 1000 samples
(`final.py`), 160 m, 60-40 m, 17-15 m and 12-10 m meet all targets. 80 m
and 30-20 m miss A2 by 0.5-0.9 dB. 6 m misses A2 by 1 dB and the return-loss
limit by 1.1 dB. The worst case of a 600-sample and a 1000-sample run differ
by up to 1 dB, so the margins are not statistically firm. Tried without
success: larger design margins (attenuation 7-9 dB) and more random starts.

Proposed fixes (not done):

1. 100 V positions: two equal 50 V 1 % C0G parts in series (each part sees
   half the voltage; many 50 V 1 % values are in stock). This removes most
   of the 5 % parts.
2. Tune each notch on the assembled board with the trim positions of the
   strings (DECISIONS.md section 6 already plans a measurement-based
   adjustment).


### 5.5 Results (Monte Carlo: final.py check, 1000 samples)

| Band | k | Air-core parts | Strings (nH, PA side first) | IL nom / MC | RL nom / MC | A2 nom / MC (limit) | A3 nom / MC (limit) | MC | ngspice max ΔS21, pass band |
|---|---|---|---|---|---|---|---|---|---|
| 160m | 3 | 6 | 500 / 500 / 500+500+360+330 | 0.88 / 1.12 dB | 29.7 / 21.01 dB (≥ 17) | 49.65 / 40.66 dB (≥ 40) | 51.37 / 50.12 dB (≥ 45) | PASS | 0.0000 dB |
| 80m | 4 | 9 | 56+56+56+56 / 68+68 / 330+330 / 500 | 0.62 / 0.74 dB | 24.55 / 19.96 dB (≥ 17) | 47.69 / 39.45 dB (≥ 40) | 52.26 / 51.54 dB (≥ 45) | FAIL | 0.0000 dB |
| 60-40m | 4 | 10 | 56+47+47 / 56+56 / 68+68+56+56 / 500 | 0.7 / 0.87 dB | 22.04 / 18.48 dB (≥ 17) | 46.44 / 41.96 dB (≥ 40) | 51.17 / 50.4 dB (≥ 45) | PASS | 0.0000 dB |
| 30-20m | 5 | 9 | 56 / 56 / 56+22 / 56+22 / 100+100+68 | 0.56 / 0.68 dB | 22.44 / 17.65 dB (≥ 17) | 46.12 / 39.17 dB (≥ 40) | 55.65 / 53.67 dB (≥ 45) | FAIL | 0.0000 dB |
| 17-15m | 3 | 4 | 47 / 68 / 100+100 | 0.32 / 0.39 dB | 28.03 / 21.63 dB (≥ 17) | 47.36 / 44.78 dB (≥ 40) | 53.61 / 49.78 dB (≥ 45) | PASS | 0.0000 dB |
| 12-10m | 4 | 4 | 22 / 22 / 68 / 100 | 0.26 / 0.33 dB | 26.9 / 20.16 dB (≥ 17) | 49.69 / 40.72 dB (≥ 40) | 57.41 / 46.46 dB (≥ 45) | PASS | 0.0000 dB |
| 6m | 4 | 6 | 22 / 22 / 22+22 / 47+47 | 0.21 / 0.32 dB | 23.93 / 15.9 dB (≥ 17) | 54.46 / 44.05 dB (≥ 45) | 56.93 / 51.7 dB (≥ 45) | FAIL | 0.0000 dB |

Total air-core parts on the PA board: 48 (R_PA = 4.5 ohm).

### 5.6 Capacitors: values, stress and parts

| Band | Arm | C | Vpk matched / VSWR 3 | Irms | P est. (per part) | Rating | Parts | Tol. |
|---|---|---|---|---|---|---|---|---|
| 160m | 0 sC | 400000 pF | 0.6 / 0.8 V | 2.63 A | 0.21 W (0.052 W) | 100 V | 4 x C1206N104J101T (C2940749) | 5 % |
| 160m | 1 sLC | 620 pF | 16.9 / 24.0 V | 0.13 A | 0.003 W (0.003 W) | 50 V | 1 x CC0805FRNPO9BN621 (C541568) | 1 % |
| 160m | 2 pC | 8800 pF | 19.4 / 28.0 V | 2.19 A | 0.19 W (0.048 W) | 50 V | 4 x CC1206FRNPO9BN222 (C541594) | 1 % |
| 160m | 3 sLC | 3900 pF | 13.1 / 18.8 V | 0.65 A | 0.022 W (0.022 W) | 50 V | 1 x CC1206JRNPO9BN392 (C541503) | 5 % |
| 160m | 4 pC | 3600 pF | 23.5 / 33.4 V | 1.04 A | 0.058 W (0.029 W) | 50 V | 2 x CC0805FRNPO9BN182 (C541573) | 1 % |
| 160m | 5 sLC | 780 pF | 32.5 / 48.0 V | 0.33 A | 0.015 W (0.008 W) | 100 V | 2 x CC0805FRNPO0BN391 (C576898) | 1 % |
| 160m | 6 pC | 2240 pF | 35.4 / 51.8 V | 1.03 A | 0.071 W (0.018 W) | 100 V | 4 x CC0805FRNPO0BN561 (C576903) | 1 % |
| 80m | 0 sC | 400000 pF | 0.2 / 0.3 V | 2.67 A | 0.214 W (0.053 W) | 100 V | 4 x C1206N104J101T (C2940749) | 5 % |
| 80m | 2 pC | 3600 pF | 17.7 / 26.0 V | 1.67 A | 0.116 W (0.058 W) | 50 V | 2 x CC0805FRNPO9BN182 (C541573) | 1 % |
| 80m | 3 sLC | 3600 pF | 8.1 / 11.7 V | 0.75 A | 0.024 W (0.012 W) | 50 V | 2 x CC0805FRNPO9BN182 (C541573) | 1 % |
| 80m | 4 pC | 2200 pF | 20.6 / 30.0 V | 1.17 A | 0.068 W (0.068 W) | 50 V | 1 x CC1206FRNPO9BN222 (C541594) | 1 % |
| 80m | 5 sLC | 390 pF | 28.4 / 40.7 V | 0.28 A | 0.011 W (0.011 W) | 100 V | 1 x CC0805FRNPO0BN391 (C576898) | 1 % |
| 80m | 6 pC | 1320 pF | 32.4 / 47.1 V | 1.06 A | 0.07 W (0.017 W) | 100 V | 4 x CC0805FRNPO0BN331 (C527075) | 1 % |
| 80m | 7 sLC | 1020 pF | 16.2 / 24.4 V | 0.44 A | 0.014 W (0.007 W) | 50 V | 2 x CC0805JRNPO9BN511 (C309486) | 5 % |
| 80m | 8 pC | 540 pF | 36.4 / 53.8 V | 0.5 A | 0.027 W (0.014 W) | 100 V | 2 x CC0805JRNPO0BN271 (C107106) | 5 % |
| 60-40m | 0 sC | 400000 pF | 0.1 / 0.2 V | 2.73 A | 0.224 W (0.056 W) | 100 V | 4 x C1206N104J101T (C2940749) | 5 % |
| 60-40m | 2 pC | 2460 pF | 21.2 / 30.1 V | 2.41 A | 0.235 W (0.078 W) | 50 V | 3 x CC0805FRNPO9BN821 (C527190) | 1 % |
| 60-40m | 3 sLC | 2040 pF | 13.4 / 19.9 V | 1.32 A | 0.074 W (0.025 W) | 50 V | 3 x CC1206FRNPO9BN681 (C541589) | 1 % |
| 60-40m | 4 pC | 1120 pF | 24.5 / 34.3 V | 1.25 A | 0.082 W (0.041 W) | 50 V | 2 x CC0805FRNPO9BN561 (C527188) | 1 % |
| 60-40m | 5 sLC | 820 pF | 24.9 / 37.5 V | 1.0 A | 0.061 W (0.061 W) | 50 V | 1 x CC0805FRNPO9BN821 (C527190) | 1 % |
| 60-40m | 6 pC | 780 pF | 30.0 / 43.0 V | 0.99 A | 0.061 W (0.031 W) | 100 V | 2 x CC0805FRNPO0BN391 (C576898) | 1 % |
| 60-40m | 7 sLC | 220 pF | 31.4 / 45.2 V | 0.32 A | 0.015 W (0.015 W) | 100 V | 1 x CC0805GRNPO0BN221 (C576920) | 2 % |
| 60-40m | 8 pC | 470 pF | 36.8 / 54.9 V | 0.83 A | 0.058 W (0.058 W) | 100 V | 1 x CC0805FRNPO0BN471 (C576900) | 1 % |
| 30-20m | 0 sC | 400000 pF | 0.2 / 0.2 V | 2.76 A | 0.228 W (0.057 W) | 100 V | 4 x C1206N104J101T (C2940749) | 5 % |
| 30-20m | 2 pC | 1120 pF | 16.8 / 24.6 V | 1.76 A | 0.129 W (0.065 W) | 50 V | 2 x CC0805FRNPO9BN561 (C527188) | 1 % |
| 30-20m | 3 sLC | 390 pF | 11.1 / 15.7 V | 0.39 A | 0.01 W (0.01 W) | 50 V | 1 x CC0805FRNPO9BN391 (C527186) | 1 % |
| 30-20m | 4 pC | 660 pF | 21.4 / 30.6 V | 1.29 A | 0.084 W (0.042 W) | 50 V | 2 x CC0805FRNPO9BN331 (C541564) | 1 % |
| 30-20m | 5 sLC | 720 pF | 17.5 / 26.3 V | 1.21 A | 0.071 W (0.036 W) | 50 V | 2 x CC0805JRNPO9BN361 (C327150) | 5 % |
| 30-20m | 6 pC | 400 pF | 26.5 / 37.5 V | 0.96 A | 0.058 W (0.014 W) | 100 V | 4 x CC0805FRNPO0BN101 (C1853576) | 1 % |
| 30-20m | 7 sLC | 800 pF | 15.3 / 23.4 V | 1.2 A | 0.067 W (0.017 W) | 50 V | 4 x CC0805FRNPO9BN201 (C541566) | 1 % |
| 30-20m | 8 pC | 360 pF | 30.3 / 43.6 V | 0.97 A | 0.063 W (0.031 W) | 100 V | 2 x CC0805JRNPO0BN181 (C527205) | 5 % |
| 30-20m | 9 sLC | 156 pF | 39.3 / 56.9 V | 0.57 A | 0.037 W (0.009 W) | 100 V | 4 x CC0805FRNPO0BN390 (C576897) | 1 % |
| 30-20m | 10 pC | 240 pF | 37.3 / 55.9 V | 0.86 A | 0.062 W (0.031 W) | 100 V | 2 x CC0805GRNPO0BN121 (C1853375) | 2 % |
| 17-15m | 0 sC | 400000 pF | 0.3 / 0.4 V | 2.73 A | 0.223 W (0.056 W) | 100 V | 4 x C1206N104J101T (C2940749) | 5 % |
| 17-15m | 2 pC | 880 pF | 20.7 / 30.0 V | 2.56 A | 0.256 W (0.064 W) | 50 V | 4 x CC0805FRNPO9BN221 (C541563) | 1 % |
| 17-15m | 3 sLC | 272 pF | 19.9 / 30.0 V | 0.78 A | 0.036 W (0.009 W) | 50 V | 4 x CC0805FRNPO9BN680 (C541517) | 1 % |
| 17-15m | 4 pC | 400 pF | 26.2 / 38.4 V | 1.46 A | 0.108 W (0.027 W) | 100 V | 4 x CC0805FRNPO0BN101 (C1853576) | 1 % |
| 17-15m | 5 sLC | 51 pF | 40.0 / 59.5 V | 0.29 A | 0.016 W (0.016 W) | 100 V | 1 x CC0805JRNPO0BN510 (C2173926) | 5 % |
| 17-15m | 6 pC | 188 pF | 37.6 / 57.0 V | 1.02 A | 0.077 W (0.019 W) | 100 V | 4 x CC0805FRNPO0BN470 (C576899) | 1 % |
| 12-10m | 0 sC | 400000 pF | 0.4 / 0.7 V | 2.76 A | 0.228 W (0.057 W) | 100 V | 4 x C1206N104J101T (C2940749) | 5 % |
| 12-10m | 2 pC | 480 pF | 15.9 / 23.4 V | 1.51 A | 0.096 W (0.048 W) | 50 V | 2 x CC0805JRNPO9BN241 (C520005) | 5 % |
| 12-10m | 3 sLC | 390 pF | 11.2 / 16.5 V | 0.86 A | 0.033 W (0.033 W) | 50 V | 1 x CC0805FRNPO9BN391 (C527186) | 1 % |
| 12-10m | 4 pC | 390 pF | 20.8 / 30.7 V | 1.6 A | 0.116 W (0.039 W) | 50 V | 3 x CC0805JRNPO9BN131 (C520003) | 5 % |
| 12-10m | 5 sLC | 64 pF | 21.4 / 31.9 V | 0.27 A | 0.009 W (0.002 W) | 50 V | 4 x CC0805JRNPO9BN160 (C519920) | 5 % |
| 12-10m | 6 pC | 220 pF | 29.0 / 42.3 V | 1.16 A | 0.076 W (0.076 W) | 100 V | 1 x CC0805GRNPO0BN221 (C576920) | 2 % |
| 12-10m | 7 sLC | 100 pF | 31.3 / 46.8 V | 0.62 A | 0.034 W (0.034 W) | 100 V | 1 x CC0805FRNPO0BN101 (C1853576) | 1 % |
| 12-10m | 8 pC | 112 pF | 37.8 / 56.6 V | 0.84 A | 0.058 W (0.029 W) | 100 V | 2 x CC0805JRNPO0BN560 (C113822) | 5 % |
| 6m | 0 sC | 400000 pF | 0.9 / 1.3 V | 2.71 A | 0.22 W (0.055 W) | 100 V | 4 x C1206N104J101T (C2940749) | 5 % |
| 6m | 2 pC | 272 pF | 22.0 / 33.3 V | 2.24 A | 0.208 W (0.052 W) | 50 V | 4 x CC0805FRNPO9BN680 (C541517) | 1 % |
| 6m | 3 sLC | 108 pF | 13.9 / 20.2 V | 0.53 A | 0.016 W (0.005 W) | 50 V | 3 x CC0805FRNPO9BN360 (C541518) | 1 % |
| 6m | 4 pC | 124 pF | 27.1 / 39.9 V | 1.2 A | 0.079 W (0.04 W) | 100 V | 2 x CC0805JRNPO0BN620 (C1853085) | 5 % |
| 6m | 5 sLC | 47 pF | 22.2 / 34.1 V | 0.39 A | 0.014 W (0.014 W) | 50 V | 1 x CC0805FRNPO9BN470 (C326999) | 1 % |
| 6m | 6 pC | 80 pF | 29.5 / 44.3 V | 0.82 A | 0.046 W (0.011 W) | 100 V | 4 x CC0805JRNPO0BN200 (C326845) | 5 % |
| 6m | 8 pC | 54 pF | 37.9 / 58.0 V | 0.76 A | 0.05 W (0.025 W) | 100 V | 2 x CC1206JRNPOBBN270 (C326944) | 5 % |

### 5.7 Inductor strings and current

| Band | Arm | L | String (nH) | Parts (JLC) | Irms worst | Lowest part rating | OK |
|---|---|---|---|---|---|---|---|
| 160m | 1 | 500 nH | 500 | C42418227 | 2.74 A | 4.3 A | yes |
| 160m | 3 | 500 nH | 500 | C42418227 | 2.11 A | 4.3 A | yes |
| 160m | 5 | 1690 nH | 500+500+360+330 | C42418227, C42418227, C42418224, C42418223 | 1.6 A | 4.3 A | yes |
| 80m | 1 | 224 nH | 56+56+56+56 | C20417004, C20417004, C20417004, C20417004 | 2.67 A | 3.0 A | yes |
| 80m | 3 | 136 nH | 68+68 | C20417023, C20417023 | 2.44 A | 2.5 A | yes |
| 80m | 5 | 660 nH | 330+330 | C42418223, C42418223 | 1.73 A | 4.5 A | yes |
| 80m | 7 | 500 nH | 500 | C42418227 | 1.37 A | 4.3 A | yes |
| 60-40m | 1 | 150 nH | 56+47+47 | C20417004, C19191656, C19191656 | 2.73 A | 3.0 A | yes |
| 60-40m | 3 | 112 nH | 56+56 | C20417004, C20417004 | 2.74 A | 3.0 A | yes |
| 60-40m | 5 | 248 nH | 68+68+56+56 | C20417023, C20417023, C20417004, C20417004 | 2.33 A | 2.5 A | yes |
| 60-40m | 7 | 500 nH | 500 | C42418227 | 1.39 A | 4.3 A | yes |
| 30-20m | 1 | 56 nH | 56 | C20417004 | 2.76 A | 3.0 A | yes |
| 30-20m | 3 | 56 nH | 56 | C20417004 | 2.39 A | 3.0 A | yes |
| 30-20m | 5 | 78 nH | 56+22 | C20417004, C19191646 | 2.64 A | 3.0 A | yes |
| 30-20m | 7 | 78 nH | 56+22 | C20417004, C19191646 | 2.35 A | 3.0 A | yes |
| 30-20m | 9 | 268 nH | 100+100+68 | C19191687, C19191687, C20417023 | 1.66 A | 1.7 A | yes |
| 17-15m | 1 | 47 nH | 47 | C19191656 | 2.73 A | 3.0 A | yes |
| 17-15m | 3 | 68 nH | 68 | C20417023 | 2.31 A | 2.5 A | yes |
| 17-15m | 5 | 200 nH | 100+100 | C19191687, C19191687 | 1.56 A | 1.7 A | yes |
| 12-10m | 1 | 22 nH | 22 | C19191646 | 2.76 A | 3.0 A | yes |
| 12-10m | 3 | 22 nH | 22 | C19191646 | 2.84 A | 3.0 A | yes |
| 12-10m | 5 | 68 nH | 68 | C20417023 | 1.81 A | 2.5 A | yes |
| 12-10m | 7 | 100 nH | 100 | C19191687 | 1.77 A | 1.7 A | NO |
| 6m | 1 | 22 nH | 22 | C19191646 | 2.71 A | 3.0 A | yes |
| 6m | 3 | 22 nH | 22 | C19191646 | 1.91 A | 3.0 A | yes |
| 6m | 5 | 44 nH | 22+22 | C19191646, C19191646 | 1.62 A | 3.0 A | yes |
| 6m | 7 | 94 nH | 47+47 | C19191656, C19191656 | 1.11 A | 3.0 A | yes |

## 6. ngspice cross-check

`spicecheck.py` exports each selected ladder with `ladder.spice()` and runs
an AC analysis in ngspice 44.2 (source and load as in the Python analysis).
The netlist contains the same part models, so the two results must agree.
The acceptance criterion is 0.2 dB in the pass band. The tables in sections
4 and 5 give the largest difference. `filters_final.json` contains the
netlist and the values at each check frequency.

A second netlist uses a fixed inductor ESR (Q at the band centre) and ideal
capacitors, as in a simple hand netlist. Its difference to the full model is
also in `filters_final.json` (`fixed_esr_variant`). For narrow filters it is
small. For the wide low-pass filters it is larger, because the real loss
changes with frequency.

## 7. Limits of the models and open points

1. Inductor Q. The Murata models come from minimum values in the reference
   specifications and from one measured curve (LQW2UAS4R7J00). Below 10 MHz
   no measured data was available. The model gives Q of about 9-10 at
   1.9 MHz and 14 at 3.75 MHz for 4.7-5.6 uH. A measurement of one sample
   of each value on a VNA before the order is recommended.
2. XR2929SQ. The part is a copy of the Coilcraft 2929SQ. There is no
   published measurement. The model uses Q 120 at 50 MHz (JLC data:
   180). The string mutual inductance (parts end to end on one axis) is not
   in the model. It increases the string inductance. FastHenry or a
   measurement must give the correction before the capacitor values are
   final. The trim positions of each string can absorb it.
3. 1812SMS current ratings: checked on the official Coilcraft data sheet
   (Document 184-2, revised 12/02/21): 22-56 nH 3.0 A, 68-82 nH 2.5 A,
   100 nH 1.7 A, the values used here. The same document gives the land
   pattern: staggered pads, not a standard 1812 footprint (PA board:
   xqsdr:L_Coilcraft_1812SMS).
4. Parasitics of the board (pad capacitance, via inductance, coupling
   between the inductors of one filter) are not in the model. (The
   wideband filters in `wb_filters.py` add 0.06 pF per node and 0.2 nH per
   shunt via; at HF these values are small, but above 100 MHz they change
   the stop band.) The capacitor
   ESL (0.5 nH or 1 nH) includes the pads only. At VHF/UHF, the HF band-pass
   filters have spurious pass bands (minimum attenuation from 60 MHz to
   1 GHz: 160 m 13 dB at 343 MHz, 60-40 m 2 dB at 442 MHz, 30-20 m 2 dB at
   543 MHz). The model is not accurate there.
   The anti-alias LPF after the preamplifier protects the ADC there. The
   preamplifier input sees these frequencies.
5. Capacitor ESR at HF for the PA dissipation estimate is an estimate
   (X/1000 + 30 mohm).
6. JLC stock changes. `final.py --refresh` checks the stock of each part
   (`stock_check` in `filters_final.json`). Low stock on 2026-12-10 (parts
   for one board / stock): 1812SMS-56NGLC 13 / 100, 1812SMS-68NGLC 7 / 93,
   1812SMS-22NJLC 8 / 112, XR2929SQ-331JLC 3 / 75, XR2929SQ-501JLC 6 / 170,
   LQW2UAS3R3J0CL 1 / 65. Two boards are possible, but reserve the parts
   early.
8. 12-10 m PA filter: the 100 nH string part (1812SMS-R10, rating 1.7 A,
   estimate) has a worst-case current of 1.77 A at VSWR 3.
7. Number of different part numbers. The designs use the best stocked
   value for each position. The result has many different values: about 61
   part numbers in the main-board filters and about 44 in the PA filters,
   all JLC "extended" parts (about 3 USD each per order, DECISIONS.md 3.1).
   A value-reduction pass is the next step: limit the capacitor set to E6
   values plus two parts in parallel, share values between filters, run
   `hf_filters.py`, `pa_lpf.py` and `final.py` again.
