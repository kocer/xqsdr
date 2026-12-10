# Firmware and gateware rules from the hardware

These rules come from the main board design and its review (2026-12-10).
The hardware does not enforce them. The FPGA gateware and the FX3 / host
software must obey them. Each rule gives its source.

## 1. AD9251 ADC (sheet 04, AD9251 data sheet Rev. B)

The ADC clock input gets 160 MHz (LMK00105 bank A). The board uses port A
only, with channel A and channel B interleaved, 1.8 V CMOS (DRVDD = 1V8_D).

Register traps (Table 16, "Transfer Register Map", page 30):

1. Registers 0x08 to 0x18 are shadow registers. A write to them has no
   effect until you write 0x01 to register 0xFF (transfer). Write 0xFF =
   0x01 after each group of writes to 0x08-0x18.
2. Register 0x05 (channel index) selects the channel that gets the next
   write to a local register: 0x01 = channel A, 0x02 = channel B, 0x03 =
   both (default). Set 0x05 before each local write. Set it back to 0x03
   for global writes.
3. Clock divider: write 0x0B = 0x01 (divide by 2) first, then 0xFF = 0x01.
   Until this write the ADC runs at 160 MSPS, which is above the 80 MSPS
   rating of the AD9251-80 (the input clock limit is 625 MHz, so the part
   is not damaged, but the data is not valid).
4. Register 0x14 (output mode), with 0x05 = 0x03:
   - bits 7:6 = 10: 1.8 V CMOS. The default 00 is 3.3 V CMOS, which is
     not correct for DRVDD = 1.8 V.
   - bit 5 = 1: output mux enable (interleaved). Channel A and channel B
     data are on the port A pins, clocked by DCOA (Figure 3).
   - bits 1:0: data format (00 offset binary, 01 twos complement). Use the
     format that the gateware expects.
   Then write 0xFF = 0x01.
5. Port B (D0B-D13B, ORB, DCOB) is not connected on the board. Turn its
   outputs off: 0x05 = 0x02, 0x14 bit 4 = 1 (output disable, local), 0xFF
   = 0x01. This removes switching current. Then make sure with a test
   pattern (register 0x0D) that the channel B data is still on port A in
   interleaved mode. If it is not, keep the port B outputs on.
6. After the SPI writes, align the DCO and data capture in the FPGA (DDR
   on DCOA, 80 MHz). Registers 0x16 and 0x17 (output phase and delay) can
   move DCO if the fixed FPGA input delay is not sufficient.

CSB has a 10 kohm pull-up to 1V8_D. The SPI is 3-wire (SDIO), SCLK period
40 ns or more.

## 2. Transmit power rules (sheet 01, sheet 07, sheet 11)

1. Transmit only with the DC input. PWR_ST_DC (bank 0) high = DC input
   present. Keep EN_5V0_TX, EN_5V0_IQ and EN_5V0_TXMIX low when PWR_ST_DC
   is low. USB power alone cannot supply the transmit rails.
2. When PWR_ST_DC goes low (DC input removed), set EN_5V0_TX, EN_5V0_IQ
   and EN_5V0_TXMIX low within 1 ms.
3. Set the bias-tee off (WBRX_BT_EN low) during each wideband transmit
   (DECISIONS.md section 5). Set it on again only after the transmit ends.
4. Apply RF drive (DAC output, mixer or modulator) not earlier than 10 ms
   after PA_PTT_N goes active. The relays on the main board (G6K, sheets
   03-05) and on the PA board (band relays 4 ms, bias delay 5.8 ms, PA
   sheets 04 and 05) need this time to settle. Remove the RF drive before
   PA_PTT_N goes inactive.
5. Do the IQ calibration (sideband and LO leakage, ADL5375 path) before
   each transmission. The uncalibrated suppression is about 35-40 dBc;
   the target after calibration is 45 dBc (sideband) and 50 dBc (LO),
   calc/wb_filters.py tx_iq.

## 3. Frequency plan (calc/lo_loop.py, calc/wb_filters.py, DECISIONS.md 14)

1. MAX2871 reference 160 MHz. Select the R divider for each frequency in
   the range 2 to 5 (fPFD 80 to 32 MHz) so that the IF is in its window.
   With R = 2 only, some GNSS frequencies have no valid IF.
2. IF window: 50-70 MHz (IF 60 path) for 135-148 MHz, 430-440 MHz,
   1559-1606 MHz (SAW arm) and 2300-2483.5 MHz. IF 140-155 MHz (IF 140
   path, WBRX_IF_SEL low) for the 1240-1300, 1525-1635 and 1670-1710 MHz
   bands.
3. Use the high-side LO for 135-148 MHz (sub-band RF8). The 3LO-2RF
   response then moves out of the marine VHF and pager bands, and the
   image falls on the 262 MHz trap.
4. Use the high-side LO at the top of the 2300-2400 MHz TX arm for the
   QO-100 uplink (2400.0-2400.5 MHz).

## 4. Placeholder gateware

The current gateware (`gateware/top/xqsdr_top.v`) is a placeholder for
resource and timing checks. It drives every output from a pseudo-random
generator, PA_PTT_N included (`r_PA_PTT_N <= lfsr[...]`). PA_PTT_N low is
"transmit" for the PA board.

Never connect the PA board to a main board that runs the placeholder
gateware. Never connect an antenna or a load to the transmit outputs
while it runs: the relay and enable outputs also toggle at random.
