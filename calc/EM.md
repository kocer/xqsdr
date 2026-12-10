# EM checks: PA air-core strings and GHz LC filter layout

Date: 2026-12-10. Scripts, results and plots: `calc/em/`. This file gives
the method, the numbers and the recommendations. The JSON files in
`calc/em/` have all values.

| File | Function |
|---|---|
| `em/coils.py` | Air-core coil geometry (1812SMS, 2929SQ), Neumann integral, PEC image plane, geometry calibration |
| `em/pa_strings.py` | Pair coupling, string inductance, PA LPF response with coupled inductors (nodal analysis), tank retune |
| `em/fasthenry.py` | FastHenry cross-check of the Neumann results |
| `em/wb_lc_layout.py` | Layout model of the GHz LC filters (pads, traces, vias) |
| `em/wb_lc_ems.py` | openEMS FDTD of the layout, every part as an internal lumped port |
| `em/wb_lc_cosim.py` | Port co-simulation: layout N-port + part models, parasitic fit, retune |

Tools: openEMS v0.37 (Python bindings built from the openEMS-Project
source into a venv: `pip install ./CSXCAD/python ./openEMS/python` with
`OPENEMS_INSTALL_PATH`), FastHenry 3.0.1 (FastFieldSolvers fork of the MIT
code, `github.com/ediloren/FastHenry2`, built with `make fasthenry`),
numpy/scipy.

## Not done / open

- openEMS variants with the L2 opening and with the L1 GND pour: stopped
  for run time (machine loaded, 8 min per port); quasi-static estimates
  in 2.4 instead. The scripts support them (`_void`, `_pour` suffix of the
  filter name in `wb_lc_ems.py` / `wb_lc_cosim.py`).
- Part-tolerance Monte Carlo on the EM network (GHz filters) and on the
  coupled PA ladders: not run.
- The routed PCB does not exist yet: all numbers are for the modelled
  placements. Re-run the scripts on the real placement.
- EM working data (port columns, not in the repository):
  /var/tmp/xqsdr-build/ems/<filter>/col_<k>.npz.

## 1. PA low-pass filters: air-core strings (1812SMS, 2929SQ)

### 1.1 Method

- Geometry (`em/coils.py`). Coilcraft data: 1812SMS (Document 184-1/184-2,
  rev. 12/02/21): coil OD 3.56 +-0.25 mm, lead spacing E 4.32 mm for every
  value, leads tangential from the bottom of the coil to the two staggered
  pads (so an integer number of turns over a fixed span). 2929SQ (Document
  720-1/720-2, rev. 12/01/21): square helix 7.49 x 7.24 mm, lead spacing D
  9.53-13.21 mm by value. The data sheets give no turn count or wire
  diameter. Wire diameter: from the DCR (typical = 0.85 x max). Turns and
  mean diameter: fit to the nominal inductance (integer turns, diameter
  free; the turn count with the diameter nearest to the drawing is used).
  Result (`em/coil_geometry.json`):

  | Part | Turns | Wire (mm) | Mean dia. / side (mm) | Pitch (mm) |
  |---|---|---|---|---|
  | 1812SMS-22N | 4 | 0.50 | 2.80 (OD 3.30) | 1.08 |
  | 1812SMS-47N | 6 | 0.52 | 2.92 (OD 3.44) | 0.72 |
  | 1812SMS-56N | 6 | 0.50 | 3.20 (OD 3.69) | 0.72 |
  | 1812SMS-68N | 7 | 0.47 | 3.02 (OD 3.48) | 0.62 |
  | 1812SMS-R10 | 8 | 0.41 | 3.20 (OD 3.61) | 0.54 |
  | 2929SQ-331 | 9 | 0.68 | 6.95 x 6.70 | 1.06 |
  | 2929SQ-361 | 10 | 0.69 | 6.78 x 6.53 | 1.05 |
  | 2929SQ-501 | 13 | 0.71 | 6.72 x 6.47 | 1.02 |

  These are model coils, not a teardown. Sensitivity: one turn more or
  less (diameter refitted, then outside the drawing tolerance) changes
  the in-line k by about 0.01; the OD tolerance (+-0.25 mm) alone by
  about +-0.007. The plane reduction stays at -5.4 to -7.0 %.
- Inductance: Neumann integral over the wire centre lines, thin-wire
  kernel 1/sqrt(R^2 + a^2) for the self terms (high-frequency limit).
  Pad copper between the parts of a string is a filament with the GMD of
  the pad width.
- Ground plane: perfect-conductor image. At 1.8-54 MHz the 15-35 um plane
  is thick against the eddy-current time constant (omega mu0 sigma t l =
  19 at 1.8 MHz, 290 at 28 MHz). Image: mirrored position, horizontal
  current reversed, vertical current kept.
- Cross-check: FastHenry (3 x 3 filaments per wire, 35 um copper plane,
  0.25 mm cells, closed loop through the plane; `em/fasthenry_check.json`):

  | Case | FastHenry free / plane (nH) | Neumann free / plane (nH) |
  |---|---|---|
  | 22N single | 22.52 / 21.30 (-5.4 %) | 22.00 / 20.47 (-7.0 %) |
  | 56N single | 56.81 / 53.73 (-5.4 %) | 56.00 / 52.79 (-5.7 %) |
  | 47N single | 47.85 / 45.46 (-5.0 %) | 47.00 / 44.29 (-5.8 %) |
  | 56N pair, pitch 5.8 mm: M | 3.95 / 3.74 (k 0.070 / 0.070) | 3.69 / 3.65 (k 0.066 / 0.069) |
  | string 56+22+22 | 109.6 / 102.3 | 107.8 / 99.8 |
  | string 22+22 | 47.85 / 44.44 | 46.77 / 42.85 |
  | string 47+47 | 101.1 / 96.2 | 99.2 / 93.7 |

  FastHenry (finite wire section, proximity effect) gives 1.4-2.4 % more
  for a single part in free space. Normalised to its own single parts,
  it agrees with the Neumann string increase within 0.3 %, and with the
  plane reduction within 1.6 % (FastHenry: smaller reduction). With the
  geometry uncertainty above: +-2 % for a single part, +-3 % for a
  string.
- Filter response (`em/pa_strings.py`): nodal analysis of the ladder with
  the full arm inductance matrix (coupling in a string and between arms)
  and the same part models as `ladder.py` (AIR loss/SRF model, C0G with
  1 nH ESL, 4.5 ohm source, 50 ohm load). Without coupling it gives the
  `ladder.py` result within 0.0003 dB.

### 1.2 Pair coupling (`em/pa_coupling_pairs.png`, `em/pa_strings.json`)

Plane = L2 GND 0.2 mm below the top copper (4-layer 0.8 mm PA board).
Gap = edge to edge of the coil bodies.

| Configuration | 22N | 56N | R10 | 2929SQ-501 |
|---|---|---|---|---|
| In line, pads end to end (5.8 mm; 501: 15.5 mm), no plane | +0.061 | +0.066 | +0.062 | +0.063 |
| same, plane | +0.052 | +0.069 | +0.069 | +0.081 |
| In line, 2 mm more pitch, plane | +0.021 | +0.030 | +0.030 | +0.054 |
| In line, 4 mm more pitch, plane | +0.011 | +0.016 | +0.016 | +0.038 |
| Parallel axes, side by side, 3 mm gap, plane | -0.013 | -0.019 | -0.020 | -0.048 |
| same, 7 mm gap | -0.004 | -0.006 | -0.006 | -0.025 |
| Neighbour turned 90 deg, 3 mm gap, plane | 0.008 | 0.007 | 0.005 | 0.008 |
| same, 7 mm gap | 0.003 | 0.002 | 0.002 | 0.004 |

Coaxial neighbours aid (all parts of one family have the same winding
sense, and the current runs in the same direction through a string).
Side-by-side parallel coils oppose. A 90 deg turn removes the dipole
term; the rest (lead and axial current) is 3-6 times smaller than the
parallel case at the same gap.

### 1.3 Ground plane and lid

A solid GND plane under the coil lowers its inductance (image currents):
1812SMS -5.0 to -7.0 % (FastHenry / Neumann), 2929SQ-501 -6.0 % with L2
at 0.2 mm; -3.0 to -4.5 % with the plane on the bottom layer (0.8 mm). The
model takes the data sheet value (Coilcraft fixture) as the value without
a plane. A
shield lid adds (Neumann, lid as a second image): 1812SMS -1.3 / -0.6 /
-0.3 % with the lid 6 / 10 / 15 mm above the board, 2929SQ-501 -2.1 / -0.6 %
at 10 / 15 mm.

### 1.4 String inductance (parts end to end, pads touching)

Sum of the part values against the string value (Neumann; FastHenry
within the uncertainty above):

| String | Parts (nH) | Sum | No plane | L2 plane 0.2 mm | Plane on bottom 0.8 mm |
|---|---|---|---|---|---|
| 160 m arm 5 | 500+500+360+330 | 1690 | 1876 (+11.0 %) | 1810 (+7.1 %) | 1824 (+7.9 %) |
| 80 m arm 1 | 4 x 56 | 224 | 247.3 (+10.4 %) | 234.2 (+4.6 %) | 237.9 (+6.2 %) |
| 80 m arm 3 | 68+68 | 136 | 143.4 (+5.4 %) | 136.4 (+0.3 %) | 138.9 (+2.1 %) |
| 80 m arm 5 | 330+330 | 660 | 713.3 (+8.1 %) | 676.1 (+2.4 %) | 685.0 (+3.8 %) |
| 60-40 m arm 1 | 56+47+47 | 150 | 162.3 (+8.2 %) | 153.2 (+2.1 %) | 156.0 (+4.0 %) |
| 60-40 m arm 3 | 56+56 | 112 | 118.7 (+6.0 %) | 112.5 (+0.4 %) | 114.6 (+2.3 %) |
| 60-40 m arm 5 | 68+68+56+56 | 248 | 272.3 (+9.8 %) | 258.7 (+4.3 %) | 262.7 (+5.9 %) |
| 30-20 m arms 5, 7 | 56+22 | 78 | 82.0 (+5.1 %) | 76.8 (-1.5 %) | 78.6 (+0.8 %) |
| 30-20 m arm 9 | 100+100+68 | 268 | 289.8 (+8.1 %) | 277.7 (+3.6 %) | 281.7 (+5.1 %) |
| 17-15 m arm 5 | 100+100 | 200 | 211.2 (+5.6 %) | 202.0 (+1.0 %) | 205.4 (+2.7 %) |
| **12-10 m arm 7** | 56+22+22 | 100 | 107.8 (+7.8 %) | **99.8 (-0.2 %)** | 102.1 (+2.1 %) |
| **6 m arm 5** | 22+22 | 44 | 46.8 (+6.4 %) | **42.8 (-2.7 %)** | 44.1 (+0.2 %) |
| **6 m arm 7** | 47+47 | 94 | 99.2 (+5.5 %) | **93.7 (-0.3 %)** | 95.5 (+1.6 %) |

The review estimate (+5 to +10 %) is correct without a plane (+5.1 to
+11.0 %). With the L2 plane under the strings the coupling gain and the
plane loss nearly cancel (-2.7 to +7.1 %), and the single-part arms are
5-7 % low. All arms of 12-10 m and 6 m with the L2 plane (nominal):
12-10 m 20.5 / 20.5 / 64.3 / 99.8 nH (22 / 22 / 68 / 100), 6 m 20.5 /
20.5 / 42.8 / 93.7 nH (22 / 22 / 44 / 94). FastHenry gives about 1.5 %
more.

### 1.5 Effect on the 12-10 m and 6 m filters (`em/pa_lpf_12-10m.png`, `em/pa_lpf_6m.png`)

Arm layouts modelled: "inline" (all arms on one axis, 3 or 8 mm between
the pad ends of neighbour arms), "meander" (arms parallel, 4 or 8 mm
gap, current direction alternates), "rot90" (arms on one line, every
second arm turned 90 deg, 4 or 8 mm gap). Nominal values (no coupling):
12-10 m IL 0.27 dB, RL 23.4 dB, A2 49.1 dB, A3 57.0 dB; 6 m 0.21 / 24.1 /
54.6 / 57.0 dB. Targets: A2 >= 40 dB (6 m: 45 dB), A3 >= 45 dB, RL >= 20
dB.

| Layout, L2 plane | 12-10 m A2 / A3 / RL (dB) as designed | tank C retuned | all C refitted | 6 m A2 / A3 / RL as designed | tank C retuned | all C refitted |
|---|---|---|---|---|---|---|
| inline 3 mm | 31.1 / 56.3 / 20.8 | 37.8 / 51.8 / 21.6 | 50.0 / 55.1 / 23.2 | 34.7 / 57.6 / 26.0 | 41.0 / 56.4 / 25.0 | 55.3 / 58.1 / 24.1 |
| inline 8 mm | 39.4 / 56.4 / 19.1 | 47.0 / 51.9 / 19.7 | | 40.2 / 57.0 / 27.6 | 50.5 / 55.9 / 26.5 | |
| meander 4 mm | 30.5 / 56.4 / 19.6 | 35.2 / 51.9 / 20.2 | | 32.4 / 54.6 / 27.3 | 36.7 / 53.8 / 26.2 | |
| meander 8 mm | 37.4 / 56.4 / 18.8 | 43.2 / 51.9 / 19.4 | | 38.1 / 56.2 / 27.9 | 45.4 / 55.2 / 26.7 | |
| **rot90 4 mm** | 38.8 / 56.5 / 19.2 | 44.0 / 51.9 / 19.8 | **50.0 / 56.8 / 23.0** | 40.3 / 57.4 / 27.4 | 51.4 / 56.2 / 26.2 | **55.0 / 55.2 / 28.4** |
| rot90 8 mm | 41.6 / 56.4 / 18.7 | 47.1 / 51.9 / 19.3 | 50.0 / 56.1 / 23.0 | 42.0 / 57.0 / 28.1 | 53.4 / 55.9 / 26.9 | 55.0 / 54.5 / 28.7 |

(Without a plane, for comparison: inline 3 mm 12-10 m A2 38.3 dB, 6 m
44.6 dB; meander 4 mm 30.8 / 33.7 dB.)

- With the values of `pa_lpf_real.json` on a real board, every layout
  misses A2 or RL: A2 12-10 m 30-42 dB (target 40), 6 m 32-42 dB (target
  45); the one 12-10 m layout with A2 >= 40 dB (rot90 8 mm) has RL
  18.7 dB. Cause: the notch of the last tank (12-10 m: 50.3 MHz, at the
  2 f_low edge 49.8 MHz) and the input arms move with the 5-7 % lower
  single-part inductance. A2 is the sensitive number; IL, RL and A3
  change little.
- "Tank C retuned" = each tank capacitor x L_nominal / L_arm (notch back
  at its design frequency): partial recovery; the 22 nH plain input
  arms are still 7 % low, so RL and A2 stay below the nominal.
- "All C refitted" = every capacitor (not the DC block) refitted with
  the coupled inductance matrix (least squares on the mask, A2 >=
  target + 10 dB, RL >= 23 dB; `em/pa_refit_max.json`). Every layout
  reaches the nominal performance again with changes of -8 to +18 %.
  So the coupling is not a problem if the capacitor values are
  computed for the real layout; it is a problem if they are not.
- Inter-arm coupling: meander (parallel arms) is the worst layout; at 4
  mm its residual (after the tank retune) costs 9-15 dB of A2 against
  rot90.

Recommended values (rot90 4 mm, L2 plane; pF, old -> new):
12-10 m pC 480 -> 472, tank arm 3 390 -> 398.5, pC 400 -> 411.5, tank
arm 5 62 -> 71.8, pC 220 -> 237, tank arm 7 100 -> 102.9, pC 108 ->
111.2. 6 m: pC 272 -> 274.7, tank arm 3 108 -> 118.7, pC 124 -> 127.9,
tank arm 5 47 -> 46.7, pC 81 -> 82.0, pC 54 -> 54.4. These are
continuous values for one modelled layout: run `calc/pa_lpf.py` again
with the arm inductance matrix of the real placement (positions from the
PCB into `pa_strings.layout()`) to get stocked parts; the DNP trim
positions remain for the measured correction.

### 1.6 Layout rules, PA LPF

1. Keep L2 GND solid under the whole filter bank (no cut-out under the
   coils). The values above include the plane; a cut-out raises the
   single parts by 5-7 % and makes the value depend on the cut-out shape.
2. String parts end to end on one axis, pads touching (1812SMS pitch
   5.80 mm). The +5 to +8 % coupling inside a string is then the same on
   every board and is in the values above.
3. Neighbour arms: turn every second arm by 90 deg, at least 4 mm between
   the coil bodies (|k| <= 0.006 for 1812SMS, 0.008 for 2929SQ).
   Parallel arms (meander): at least 8 mm (k <= 0.004 for 1812SMS); for
   2929SQ parallel arms need more than 10 mm (k 0.016 at 10 mm), so turn
   them. Arms on one common axis: at least 8 mm between the pad ends
   (k 0.004), not 3 mm (k 0.015-0.017).
4. Keep the first arm (4.5 ohm side, highest current) and the last arm
   (50 ohm side) apart: k below 0.001 (all modelled layouts: <= 0.0008).
   A coupling from the input arm into the output arm bypasses the
   filter: 12-10 m with only this coupling, A2 49.1 / 47.4 / 44.4 / 35.6
   dB for k = 0 / 0.001 / 0.003 / 0.01.
5. Shield lid at least 6 mm above the top of the coils (effect <= 1.3 %
   for 1812SMS; 2929SQ: 10 mm, 2 %). Include the lid height in the final
   calculation.
6. Freeze the placement before the final capacitor values: compute the
   arm matrix of the real placement with `em/pa_strings.py`, then the
   capacitors.


## 2. Main board GHz LC filters (openEMS)

### 2.1 Scope

The 2.3-2.48 GHz receive arms are SAW pairs (RSFP2312E, KH-SAWF244A;
`wb_filters.py` ARMS_RX RF1/RF2, DECISIONS 14), not LC filters: there is
no 2.3-2.48 GHz LC ladder to model. Modelled instead: `lc_1580`
(1525-1635 MHz, the arm with the smallest image margin) and `lc_1690`
(1670-1710 MHz, the highest-frequency LC arm). The SAW matching parts
(0402 shunt L) get a note in 2.6 from the fitted parasitics.

### 2.2 Method

- Layout (`em/wb_lc_layout.py`, `em/wb_lc_1580_layout.png`,
  `em/wb_lc_1690_layout.png`): series chain on one line, 0402 capacitors
  (KiCad C_0402_1005Metric pads 0.56 x 0.62 mm), 0603 inductors
  (L_0603_1608Metric 0.875 x 0.95 mm), 0.30 x 0.40 mm node bridges,
  shunt branches alternately up and down with a 0.25 mm stub, trap =
  L + 0.25 mm trace + C + GND patch with two 0.3 mm vias to L2, 50 ohm
  microstrip feeds 1 mm long. Stack-up JLC06161H-2116: L1 over L2 GND,
  0.2234 mm, Er 4.13, tan d 0.02. No solder mask.
- FDTD (`em/wb_lc_ems.py`): openEMS, L2 = PEC boundary, PML on the other
  sides, mesh 0.1 mm near the copper (0.07 mm minimum), 4 cells in the
  dielectric, 0.4-0.5 M cells. Every part is an internal 50 ohm lumped
  port across its pad gap; one run per port (23 ports for lc_1580, 20
  for lc_1690), 24000 time steps each.
- Co-simulation (`em/wb_lc_cosim.py`): N-port S-matrix of the layout,
  each internal port terminated with the part model of `wb_filters.py`
  (LQW18AN_80 wire-wound model with SRF, GJM1555 C0G with 0.15 ohm ESR
  and 0.35 nH ESL). Exact network reduction
  S_red = S_ee + S_ei G (I - S_ii G)^-1 S_ie, G = diag((Z_k - 50)/(Z_k + 50)).
  Value changes need no new FDTD run.
- Excitation trap found on the way: a Gaussian pulse that reaches DC
  (f0 = fc) leaves a constant DC state at all ports after the pulse (20 %
  of the peak; the energy stays at -12 dB, the run never ends). Fix:
  f0 3 GHz, fc 2 GHz (2 % DC state) and subtraction of the late-time
  constant before the DFT. Below 0.3 GHz the excitation is weak; there
  the co-simulation uses the circuit model with the fitted parasitics
  (layout parasitics do not matter at 100-200 MHz).
- Multiport extraction: S = B A^-1 from the incident and outgoing waves
  of all ports in all runs. The simple b_j / a_k is wrong here: the
  non-excited flat part ports show incident waves up to the size of the
  excited one (column power up to 1.9, non-reciprocal).
- Accuracy checks: largest singular value of S 1.004 at 1-4 GHz, 1.05-1.06
  at 0.03-0.3 GHz; |S - S^T| < 0.01 above 1 GHz (0.045 at the low end).
  So the EM result is good to a few 0.1 dB in and near the pass band and
  to a few dB at -60 dB; stop-band values below -55 dB from the EM
  network are approximate.
  Mesh check (`em/wb_mesh_check.py`, lc_1690 with 0.15 mm instead of
  0.10 mm near the copper): IL within 0.2 dB, RL within 1.1 dB, image
  rejection within 0.8 dB, upper stop band within 0.2 dB.
- Quasi-static check (`em/pad_cap.py`, 3D finite differences, grid
  0.025 mm; box and grid checks within 1.6 %): capacitance of one pad to
  GND, solid L2 at 0.2234 mm / L2 opened (L3 GND at 0.54 mm):

  | Pad | Solid L2 (fF) | L2 opened (fF) | Parallel plate only (fF) |
  |---|---|---|---|
  | 0402 KiCad 0.56 x 0.62 mm | 113.8 | 82.2 | 56.8 |
  | 0402 reduced 0.45 x 0.50 mm | 86.5 | 65.2 | 36.8 |
  | 0603 KiCad 0.875 x 0.95 mm | 230.6 | 149.9 | 136.1 |
  | 0603 reduced 0.70 x 0.80 mm | 169.3 | 115.1 | 91.7 |
  | node bridge 0.30 x 0.40 mm | 56.9 | 45.6 | 19.6 |

  Half of the pad capacitance is fringe field, so it scales with the pad
  size more than with the area, and opening L2 removes only 28-35 %.
  A series node of the filter (two 0402 pads, bridge, stub, top pad of a
  0603 shunt inductor) has about 0.4-0.5 pF, 7-8 times the 0.06 pF of the
  design model (`wb_filters.py` PAD_C).

### 2.3 Results, base layout (KiCad pads, solid L2, no L1 GND pour)

`em/wb_lc_1580_cosim.png`, `em/wb_lc_1690_cosim.png`,
`em/wb_lc_*_cosim.json`. Attenuation relative to the pass-band maximum
(as in `wb_filters.py`). "Floor" = 0.3 GHz to the image band, 50 dB: added
to the retune mask, because without it the retune opened a -38 dB
response at 0.84 GHz (LTE 800 / GSM 850). Retune A: mask of
`wb_filters.py` + floor. Retune B: the same with the image goal +6 dB
(trades some pass-band match for image rejection, the balance of the
original design).

| lc_1580 (1525-1635 MHz), KiCad pads | IL dB | RL dB | image 1215-1385 (goal 60) | 100-200 MHz (65) | 2085-3000 (30) | floor 0.3-1.215 GHz (50) |
|---|---|---|---|---|---|---|
| parts only | 4.54 | 9.8 | 64.1 | 62.2 | 19.0 | 53.2 |
| design model (0.06 pF, 0.2 nH) | 3.16 | 14.0 | 54.8 | 62.7 | 23.3 | 53.6 |
| openEMS, values as designed | 10.84 | 1.7 | 0.3 | 61.8 | 32.5 | 55.1 |
| openEMS, retune A (mask) | 3.33 | 21.6 | 48.9 | 65.6 | 22.7 | 41.5 |
| openEMS, retune B (image +6 dB) | 3.70 | 16.5 | 52.9 | 66.2 | 23.3 | 46.3 |

| lc_1690 (1670-1710 MHz), KiCad pads | IL dB | RL dB | image 1360-1460 (goal 60) | 100-200 MHz (65) | 2160-3000 (30) | floor 0.3-1.36 GHz (50) |
|---|---|---|---|---|---|---|
| parts only | 4.94 | 17.3 | 60.7 | 66.2 | 24.0 | 62.9 |
| design model (0.06 pF, 0.2 nH) | 3.57 | 16.2 | 60.9 | 66.6 | 30.5 | 63.4 |
| openEMS, values as designed | 20.88 | 1.9 | -12.6 | 52.7 | 27.3 | 17.9 |
| openEMS, retune A (mask) | 3.03 | 19.5 | 60.5 | 63.7 | 26.5 | 54.6 |
| openEMS, retune B (image +6 dB) | 3.46 | 24.2 | 68.3 | 66.8 | 30.7 | 55.8 |

- With the values of `wb_filters.json` and this layout both filters fail:
  the pass band moves down by about 220 MHz (lc_1690 to about 1.47 GHz,
  lc_1580 to about 1.33-1.5 GHz) and the image band falls into it.
  Cause: the node capacitance (0.4-0.5 pF per node against 1.0-1.4 pF
  coupling capacitors) and the inductance of the trap branches (pads,
  stubs, two vias: the traps move down).
- The pad C / via L model of `wb_filters.py` does not describe the
  layout: a least-squares fit of its two parameters to the EM result
  leaves 10.7-10.9 dB rms error (0.16-0.64 pF, 0.57-0.84 nH). A corrected
  PAD_C / VIA_L is not enough; the final values must come from the EM
  network of the final layout (`em/wb_lc_cosim.py`).
- Retune on the EM network (all values, stocked GJM1555 / LQW18AN_80):
  lc_1690 retune B is better than the original design model in every
  band (image 68.3 dB, RL 24.2 dB, IL 3.46 dB). lc_1580 with KiCad pads:
  retune B gives image 52.9 dB (DECISIONS 14 goal 50 dB met, mask 60 dB
  not met, design model 54.8 dB) at RL 16.5 dB, and the floor stays at
  46.3 dB.

### 2.4 Pad size, L2 opening, L1 GND pour

Reduced pads (`lc_1580_small`: 0402 0.45 x 0.50 mm, 0603 0.70 x 0.80 mm,
same pad gaps, 0.30 mm node bridges; full openEMS run):

| lc_1580, reduced pads (2.4) | IL dB | RL dB | image (60) | 100-200 MHz (65) | 2085-3000 (30) | floor (50) |
|---|---|---|---|---|---|---|
| openEMS, values as designed | 8.06 | 2.6 | 1.4 | 62.2 | 29.7 | 56.0 |
| openEMS, retune A (mask) | 3.09 | 21.0 | 46.4 | 65.6 | 23.7 | 45.8 |
| openEMS, retune B (image +6 dB) | 3.50 | 18.3 | 56.3 | 62.3 | 25.9 | 56.8 |

- Reduced pads: the response as designed is less far off (IL 8.1 against
  10.8 dB), and retune B reaches image 56.3 dB, floor 56.8 dB, upper stop
  25.9 dB, RL 18.3 dB: better than the design model in every band
  except 100-200 MHz (62.3 against 62.7 dB; the 65 dB goal is missed by
  the design model too). This is the recommended layout for lc_1580.
- L2 opening under the signal pads (L3 GND at 0.54 mm): quasi-static only
  (the openEMS run took 8 min per port on the loaded machine and was
  stopped). It removes 28-35 % of the pad capacitance (fringe field
  stays), about the same as the reduced pads, but it needs a GND fill on
  L3 under the filter and makes the trap return path longer. Not
  recommended as a first step; reduced pads give the same gain without
  a plane change.
- L1 GND pour (quasi-static, 0402 pad over solid L2): 113.8 fF without
  pour, 113.8 / 113.9 / 114.6 / 116.3 fF with the pour at 0.75 / 0.5 /
  0.3 / 0.2 mm. With L2 at 0.22 mm the pour adds at most 2 % at the
  RF50 clearance of 0.20 mm. The pour is not modelled in the openEMS
  runs; its effect is below the mesh-check difference.

### 2.5 Recommended values

Use retune B on the EM network of the final layout. For the modelled
layouts (ladder notation of `wb_filters.json`, values in nH / pF):

- lc_1580 as designed: sC 2.2p, pLsC 5.6n/3.3p, sC 1.4p, pLsC 5.6n/2.6p, sC 2.6p, pLsC 8.4n/6.2p, sC 3.7p, pLsC 8.4n/1.4p, sC 1.2p, pLsC 5.6n/3.3p, sC 2.7p, pC 3p, sL 8.4n, pC 2p, sL 8.4n, pC 1.9p
- lc_1580, reduced pads, retune B: sC 1.8p, pLsC 5.6n/2.4p, sC 1.4p, pLsC 5.6n/1.7p, sC 2.7p, pLsC 5.6n/6.8p, sC 3.5p, pLsC 8.4n/1.1p, sC 1p, pLsC 5.6n/3.1p, sC 2.1p, pC 2.4p, sL 8.4n, pC 1.8p, sL 8.4n, pC 1.5p
- lc_1580, KiCad pads, retune B: sC 1.8p, pLsC 5.6n/2.5p, sC 1p, pLsC 5.6n/2p, sC 2p, pLsC 10n/6p, sC 2.7p, pLsC 8.4n/1p, sC 0.9p, pLsC 5.6n/2.6p, sC 2p, pC 2.4p, sL 8.4n, pC 1.6p, sL 8.4n, pC 1.5p
- lc_1690 as designed: sC 1.4p, pLsC 5.6n/3p, sC 1p, pLsC 4.3n/3.3p, sC 1.7p, pLsC 4.3n/2.4p, sC 1.2p, pLsC 5.6n/4.3p, sC 1p, pC 1.4p, sL 10n, pC 3.3p, sL 4.7n, pC 3.4p
- lc_1690, KiCad pads, retune B: sC 1.7p, pLsC 5.6n/2.7p, sC 0.8p, pLsC 4.3n/2.5p, sC 1.6p, pLsC 4.3n/1.7p, sC 0.8p, pLsC 5.6n/3.3p, sC 0.7p, pC 1p, sL 8.4n, pC 2.6p, sL 4.3n, pC 2.4p

Most coupling capacitors go down by 0.2-0.5 pF (the pads add the
difference to ground), some trap parts move by one or two E-steps. At
0.7-1.0 pF the GJM W tolerance (+-0.05 pF) is 5-7 %: run the part
Monte Carlo of `wb_filters.py` again on the EM network before the order
(not done here). The values are valid only for the modelled placement:
when the routed layout differs, run `wb_lc_ems.py` on it (about 25 min
per filter on an idle machine) and `wb_lc_cosim.py`.

### 2.6 Layout rules, GHz LC filters

1. Do not use the KiCad default pads: 0402 pads 0.45 x 0.50 mm, 0603
   pads 0.70 x 0.80 mm (gap unchanged), node bridges <= 0.30 mm wide and
   as short as the parts allow. Each 0402 pad is about 0.09-0.11 pF and
   each 0603 pad 0.17-0.23 pF to L2: at 1.5-1.7 GHz a node of 0.4 pF moves
   these filters by 200 MHz.
2. Keep the order and the orientation of the modelled layout (series
   chain on one line, shunt branches alternately up and down); compute
   the final values on the EM model of the routed copper.
3. Trap branches: inductor, capacitor and GND vias in one straight line,
   0.25 mm or less between pads, two 0.3 mm vias at the capacitor GND
   end, within 0.3 mm of the pad (modelled). Via-in-pad (POFV) on the
   GND pad shortens the trap loop further (not modelled; it moves the
   traps up, so recompute).
4. L1 GND pour at the RF50 clearance (0.20 mm) is acceptable (+2 % pad
   capacitance); 0.3 mm makes it negligible. Keep stitching vias at the
   pour edge (not modelled in the FDTD).
5. Neighbour 0603 inductors: no special rule. ESTIMATE (one Neumann
   calculation with a 5-turn, 0.5 mm model winding and the L2 image, not
   a script in `em/`): |k| <= 0.004 at 1.5 mm or more, any orientation.
6. Solid L2 under the filter (no opening unless the pad reduction is
   not enough).

### 2.6.1 Note on the 2.3-2.48 GHz SAW arms

The SAW matching parts (RSFP2312E 4.3 nH, KH-SAWF244A 9.1 nH shunt,
0402) see the same pad capacitance: a 0.2-0.3 pF node at 2.35-2.45 GHz is
a susceptance of 3-4.6 mS against 15.7 mS of the 4.3 nH inductor (an
effective 25-30 % change of the shunt L). The vendor values include the
pads of the vendor test board, which are not known here. Use the reduced
0402 pads, put the shunt L next to the SAW pad, and keep a DNP 0402
position in parallel for the measured correction.
