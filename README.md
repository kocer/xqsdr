# xqsdr

xqsdr is a software-defined radio transceiver with one receive input and one
transmit output.

- HF: direct sampling, 1.8–54 MHz receive and transmit. The ADC is 14 bit at
  80 MSPS. The DAC is 14 bit at 160 MSPS.
- VHF to 2.5 GHz: a built-in converter with separate receive and transmit local
  oscillators. Thus satellite full duplex is possible. Transmit level is about
  +10 dBm.
- A separate power amplifier board gives 15 W in class A on HF.
- USB 3 (FX3) connects the transceiver to the host. SoapySDR and SDRangel
  support it.

## Status

The architecture and the main parts are decided. The schematic is in progress.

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
