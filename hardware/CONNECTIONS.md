# Connection specification

This file defines the sheets, the net names, the power tree, the FPGA bank
plan and the cable between the two boards. The schematic generators follow
this file. If a generator needs a change, change this file first.

Status: draft. Items marked OPEN wait for datasheet data from the symbol work.

## 1. Main board sheets

| Sheet | Content |
|---|---|
| 01_power | USB-C VBUS, DC input, protection, TPS2121, TPS63070, bucks, LDOs, power-good chain |
| 02_clock | SiT9365, LMK00105, TCXO and squarer, MAX-M10S GPS |
| 03_hf_rx | Protection, 6-band BPF with relays, PE4312, PHA-13LN+, 54 MHz anti-alias LPF, ADC driver transformer |
| 04_adc | AD9251, references, coupler-sample relay on channel B |
| 05_dac | AD9744, output transformer, reconstruction LPF, HF TX OUT, split to WB TX |
| 06_wb_rx | Bias-tee, LNA1 with bypass, 7 sub-band filters, LNA2 with bypass, LTC5510 RX, IF BPF, IF amplifier |
| 07_wb_tx | LTC5510 TX, 4 sub-band filters, PHA-1+ driver, WB TX OUT |
| 08_lo | 2x MAX2871 with loop filters and output networks |
| 09_fpga | ECP5 banks, VCC/VCCAUX decoupling, configuration straps, JTAG, spare IO header, LEDs |
| 10_usb | FX3, USB-C receptacle, 19.2 MHz crystal, boot SPI flash, PMODE straps |
| 11_pa_if | RJ45, RS-485 transceiver, PTT and interlock, coupler sample input |

## 2. Power tree (main board)

```
VBUS (USB-C, 5 V) --------------------+
DC_IN (XT30, 9-16 V) - fuse - reverse-polarity FET - TVS -+-> TPS2121 (IN1 = DC, priority; IN2 = VBUS)
                                                          |
                                                        VSYS (4.5-16 V)
                                                          |
                                                 TPS63070 buck-boost -> V5P6 (5.6 V, 2 A)
                                                          |
     +---------------+---------------+--------------------+----------------+------------------+
     |               |               |                    |                |                  |
 LDO 5V0_RX      LDO 5V0_TX      buck 3V3_D          buck 1V1_CORE     LDO 3V3_A          TPS2553
 (LNA1, LNA2,    (PHA-1+,        (FPGA VCCIO 3.3,     (ECP5 VCC)       (MAX2871 x2,       (bias-tee,
  IF amp,         LTC5510 TX)     FX3 VIO 3.3, GPS,                     LMK00105,          5.6 V on coax)
  LTC5510 RX,                     relays logic)                         SiT9365, TCXO,
  HF preamp)                          |                                 AD9744 analog,
                                      +-> LDO 2V5_AUX (ECP5 VCCAUX)     PE4312, PE42420)
                                      +-> LDO 1V2_FX3 (FX3 core and PHY)
                                      +-> LDO 1V8_D (FPGA VCCIO 1.8, FX3 VIO1, AD9251 DRVDD, LMK bank A)
                                   3V3_A -> LDO 1V8_A (AD9251 AVDD)
```

- The DC input range is 9–16 V. The TPS63070 input limit is 16 V. The TPS62130
  of the previous design was rated to 17 V, so an 18 V upper limit was never valid.
- In USB-only mode the FPGA keeps the WB TX chain and 5V0_TX off. The TPS2121
  status pin tells the FPGA which source is active.
- Relay coils (G6K-2F-Y, 5 V) operate from V5P6 through TPL7407L drivers.
  5.6 V is 112 % of the nominal coil voltage. OPEN: check the coil maximum.
- Power-good: each regulator PG or a voltage supervisor goes to the FPGA.
  The switch VDD rails come up before the FPGA drives the switch control pins.
- Part numbers for the LDOs and bucks: OPEN (low-noise LDO candidates in JLC
  stock: LP5907, TPS7A20, ADP151. Buck candidates: TPS62A01/A02, TPS62933).

## 3. FPGA bank plan (LFE5U-25F, caBGA256)

| Bank | IO | VCCIO | Connected to |
|---|---|---|---|
| 6 | 32 | 1.8 V | AD9251 data (14) + DCO + OR, AD9251 SPI (3), SKY13418 control (RX pair 3, TX pair 3), FPGA sample clock from LMK bank A (1, clock pin) |
| 7 | 32 | 1.8 V | FX3 GPIF II data D0–D31 |
| 0 | 24 | 1.8 V | FX3 GPIF II control (PCLK, SLCS, SLWR, SLRD, SLOE, PKTEND, A0, A1, FLAGA, FLAGB), FX3 GPIO to FPGA (reset, mode) |
| 2 | 32 | 3.3 V | AD9744 data (14) + SLEEP, MAX2871 x2 (CLK, DATA shared; LE, CE, RFOUT_EN, MUX, LD each), LTC5510 EN x2 |
| 3 | 32 | 3.3 V | PE4312 serial (3), PE42420 control (2), LNA and IF amplifier enables, WB TX driver enable, bias-tee EN and FAULT, HF preamp bypass, HF BPF relay drivers (7), ADC-B relay, RS-485 (TX, RX, DE), PTT_OUT, INTERLOCK_IN, GPS UART (2), PPS, GPS reset, TCXO clock (squared, clock pin) |
| 1 | 32 | 3.3 V | LEDs (3), TPS2121 status, power-good inputs, spare IO header (8), debug UART (2), I2C temperature sensor (2) |
| 8 | config | 3.3 V | Slave SPI configuration from FX3: CCLK, MOSI, MISO, CSSPIN, PROGRAMN, INITN, DONE, CFG straps |

- Configuration: the FX3 loads the FPGA bitstream through slave SPI at each
  start. The FX3 boot flash holds both the FX3 firmware and the bitstream. A
  W25Q128 footprint on bank 8 (not populated) and 0 Ω CFG strap options allow
  master SPI configuration as a fallback.
- The SKY13418 control pins have a +3.0 V absolute maximum. They are on a 1.8 V
  bank for this reason.
- OPEN: the exact ball assignment is generated from the symbol pin data and
  checked by a script (`hardware/common/`), with clock-capable pins for DCO, the
  LMK clock and the TCXO clock.

## 4. Clock distribution

| LMK00105 output | Bank (VDDO) | Load |
|---|---|---|
| Q0 | A (1.8 V) | AD9251 CLK+ (CLK− to GND through 0.1 µF ∥ 39 kΩ). ADC divider /2. |
| Q1 | A (1.8 V) | FPGA bank 6 clock pin. ADC domain and DAC domain both use this 160 MHz clock. |
| Q2 | B (3.3 V) | AD9744 CLOCK. |
| Q3 | B (3.3 V) | MAX2871 #1 REF_IN (LO1, receive), AC coupled. |
| Q4 | B (3.3 V) | MAX2871 #2 REF_IN (LO2, transmit), AC coupled. |

- All five outputs are in use. The DAC data leaves the FPGA in the Q1 domain.
  The FPGA PLL phase setting aligns the data to the DAC CLOCK (setup and hold
  from the AD9744 datasheet).
- TCXO 40 MHz clipped sine: DC block, 74LVC1G14-class squarer on 3V3_A, then the
  FPGA bank 3 clock pin.
- GPS: MAX-M10S on 3V3_D, UART and TIMEPULSE to bank 3, active antenna supply
  through the module VCC_RF output. OPEN: confirm from the integration manual.

## 5. Signal paths and net names

Net names use upper case and underscores. RF nets start with `RF_`, clock nets
with `CLK_`, control nets with the block name.

| Path | Nets |
|---|---|
| HF receive | `RF_HF_RX_IN` → `RF_HF_PROT` → `RF_HF_BPF_IN` / `RF_HF_BPF_OUT` → `RF_HF_ATT_OUT` → `RF_HF_PRE_OUT` → `RF_HF_AAF_OUT` → `ADC_VINA_P`, `ADC_VINA_N` |
| WB receive | `RF_WB_RX_IN` → `RF_WB_LNA1_OUT` → `RF_WB_SB_IN` / `RF_WB_SB_OUT` → `RF_WB_LNA2_OUT` → `RF_WB_MIX_RF` → `IF_RX` → `IF_RX_BPF` → `IF_RX_AMP` → `ADC_VINB_P`, `ADC_VINB_N` |
| Coupler sample | `RF_CPL_IN` → relay → `ADC_VINB_*` (during HF TX) |
| DAC | `DAC_IOUTA`, `DAC_IOUTB` → `RF_DAC_OUT` → `RF_DAC_LPF` → split: `RF_HF_TX_OUT`, `IF_TX` |
| WB transmit | `IF_TX` → `RF_WB_TX_MIX` → `RF_WB_TX_SB_IN` / `RF_WB_TX_SB_OUT` → `RF_WB_TX_OUT` |
| LO | `RF_LO1` (to RX mixer), `RF_LO2` (to TX mixer) |
| Clocks | `CLK_160_LVDS_P/N`, `CLK_ADC`, `CLK_FPGA`, `CLK_DAC`, `CLK_REF_LO1`, `CLK_REF_LO2`, `CLK_TCXO`, `CLK_TCXO_SQ`, `GPS_PPS` |

## 6. Cable between the main board and the PA board

| Connection | Type | Direction | Signal |
|---|---|---|---|
| HF TX drive | SMA coax | main → PA | `RF_HF_TX_OUT`, about 0 dBm |
| HF RX return | SMA coax | PA → main | Receive signal through the PA LPF in single-antenna mode |
| Coupler sample | SMA coax | PA → main | `RF_CPL_IN`, forward sample for DPD |
| Control | RJ45, CAT5e or better | both | Pair 1: RS-485 A/B. Pair 2: PTT (differential, main → PA). Pair 3: interlock loop (PA closes it when ready; open = no transmit). Pair 4: GND |

- PTT is a hardware signal. The PA bias turns on only if PTT is active AND the
  interlock is closed AND the PA MCU enables it. A logic gate on the PA board
  combines the three signals. Software cannot override it.
- OPEN: RJ45 pin numbers, PTT line driver (RS-485 driver as a dedicated
  transmitter is a candidate).

## 7. PA board sheets (draft)

| Sheet | Content |
|---|---|
| 01_power | DC input (XT60), fuse, reverse polarity, TVS, 13.6 V drain supply switch, 5 V and 3.3 V for logic |
| 02_driver | Driver stage from about 0 dBm to about +17 dBm, class A |
| 03_final | 2x PD55015-E push-pull, gate swamping, feedback, drain choke, 1:4 output transformer, drain TVS |
| 04_bias | Per-device current sense (shunt + INA240), integrator servo, setpoint from MCU, hardware enable gate |
| 05_lpf | 7 LPF filters with relays, air-core strings, toroid fallback footprints |
| 06_tr_cpl | T/R relay, directional coupler, forward and reflected detectors, coupler sample output |
| 07_mcu | MCU, RS-485, temperature sensors, fan control, RJ45 |
