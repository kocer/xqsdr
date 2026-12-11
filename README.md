# xqsdr

xqsdr is a software-defined radio transceiver with one receive input and one
transmit output.

- HF: direct sampling, 1.8–54 MHz receive and transmit, plus a LW/MW receive
  arm (40 kHz–1.71 MHz, DCF77). The ADC is 14 bit at 80 MSPS. The DAC is
  14 bit at 160 MSPS.
- Wideband receive 50 MHz–4 GHz: a built-in converter with an 8-arm sub-band
  filter bank and a wide arm. Wideband transmit in sub-bands (144–146 MHz
  through a mixer; 430–440, 1240–1300 and 2300–2450 MHz through an IQ
  modulator), about +10 dBm. Separate receive and transmit local
  oscillators: satellite full duplex is possible.
- A separate power amplifier board gives 15 W in class A on HF.
- USB 3 (FX3) connects the transceiver to the host. SoapySDR and SDRangel
  support it. Expansion headers for add-on boards.

## Status

The schematic is complete (ERC clean, simulated). PCB layout is in progress:
main board 200 x 180 mm, 6 layers. The gateware meets timing.

| File | Content |
|---|---|
| `DECISIONS.md` | Design decisions, part selection, open items |
| `PLAN.md` | Schematic and simulation work order |
| `calc/` | Calculations (receive chain budget) |
| `hardware/` | Schematic generators, symbol library, simulation models |
| `jlc.py` | JLCPCB part stock and price query |

## Licences

Hardware and its documentation: CERN-OHL-S-2.0. HDL and software:
GPL-3.0-only. See `COPYRIGHT`.
