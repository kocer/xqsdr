# xqsdr USB protocol

This file defines the interface between the host, the FX3 firmware and the
FPGA gateware. The host software (`software/`), the FX3 firmware
(`firmware/fx3/`) and the gateware (`gateware/rtl/`) follow it.

Status: draft 1 (2026-12-10). The protocol version is 1.0. The C header
`software/include/xqsdr_protocol.h` has the same numbers. If this file and
the header differ, correct both.

The FPGA register map (section 8) is a proposal. The gateware register file
in `gateware/rtl/` is written at the same time. When that register file
exists, it is correct: change this file and the header to agree with it.

---

## 1. Overview

```
host (libusb) --USB 3--> FX3 --GPIF II, 16 bit, 100 MHz--> ECP5 --> ADC, DAC, LOs, switches
                         |  \--SPI--> boot flash (FX3 firmware)
                         |   \-SPI--> ECP5 slave SPI port (fallback only, links DNP)
                         \--GPIO26/27--> FPGA (reset request, TX permit)
```

- The host does all the frequency planning (section 9). The FX3 firmware
  does not know the radio. It moves data, configures the FPGA and does the
  transmit safety checks that need USB state (section 10).
- The FPGA executes register operations. It also enforces the transmit
  safety rules of `firmware/NOTES.md` sections 2 and 5.
- One USB interface, three endpoints in addition to EP0.

## 2. USB descriptors

| Item | Value |
|---|---|
| USB version | 3.2 Gen 1 (bcdUSB 0x0320) at SuperSpeed, 0x0210 at High Speed |
| idVendor | 0x1209 (pid.codes) |
| idProduct | 0x0001, PLACEHOLDER (pid.codes test PID, see below) |
| bcdDevice | firmware version, BCD (0x0010 = 0.1.0) |
| bDeviceClass | 0x00 (class per interface) |
| iManufacturer | "xqsdr project" |
| iProduct | "xqsdr" |
| iSerialNumber | 16 hexadecimal characters (upper case): the 64-bit unique ID of the boot flash (W25Q128 command 4Bh), bytes in the order the flash sends them, first byte first |
| Configurations | 1, self-powered or bus-powered (bmAttributes 0xC0), bMaxPower 896 mA (SS) / 500 mA (HS) |
| Interface 0 | bInterfaceClass 0xFF (vendor), subclass 0x00, protocol 0x00, 3 endpoints |
| BOS | USB 2.0 extension (LPM), SuperSpeed device capability, Microsoft OS 2.0 platform capability |

VID/PID: 0x1209/0x0001 is a pid.codes test PID (range 0x0001-0x0010, see
<https://pid.codes/1209/>). Many test devices use it. Do not ship a device
with it. The project must request its own PID from pid.codes before the
first release. pid.codes requires an open-source licence for the project
(GPL-3.0 and CERN-OHL-S-2.0 are sufficient). The host software accepts the
PID as a parameter (`pid=` device argument), so the change needs no new
release of the host software.

Microsoft OS 2.0 descriptors: a compatible ID "WINUSB" for interface 0.
Windows then binds WinUSB without an INF file. Linux and macOS ignore it.

Speeds: the device must operate at SuperSpeed and at High Speed. At High
Speed the host limits the sample rate (section 6). Full Speed is not
supported (the device enumerates, but streaming is refused with
`XQ_ERR_USB_SPEED`).

## 3. Endpoints

| Endpoint | Type | SuperSpeed | High Speed | Use |
|---|---|---|---|---|
| EP0 | control | 512 bytes | 64 bytes | Vendor requests (section 7) |
| 0x81 | bulk IN | 1024 bytes, burst 16 | 512 bytes | RX stream (FPGA to host) |
| 0x01 | bulk OUT | 1024 bytes, burst 16 | 512 bytes | TX stream (host to FPGA) |
| 0x82 | interrupt IN | 64 bytes, bInterval 4 (1 ms) | 64 bytes, bInterval 4 (1 ms) | Events (section 12.3) |

The stream endpoints use FX3 AUTO DMA channels (no CPU per buffer). The
DMA buffer size is the stream packet size: 16384 bytes. RX has 4 buffers,
TX has 4 buffers (128 KB of the 512 KB FX3 RAM). The host must submit
transfers that are a multiple of 16384 bytes.

## 4. FX3 to FPGA interface

### 4.1 GPIF II slave FIFO

- 16-bit synchronous slave FIFO, 2-bit address (A1, A0). The FPGA is the
  master and drives PCLK at 100 MHz (CONNECTIONS.md 3, sheet 10).
- Bus capacity: 16 bit x 100 MHz = 200 MB/s. The bus is half duplex: RX
  and TX share it (section 6).
- Byte order: DQ[7:0] is the first byte in USB memory, DQ[15:8] the
  second (little endian 16-bit words).

| A1 A0 | Thread / PIB socket | Direction | FX3 DMA channel | Use |
|---|---|---|---|---|
| 00 | 0 | FPGA writes | AUTO, PIB socket 0 -> UIB consumer EP 0x81 | RX stream |
| 01 | 1 | FPGA reads | AUTO, UIB producer EP 0x01 -> PIB socket 1 | TX stream |
| 10 | 2 | FPGA reads | MANUAL_OUT, CPU -> PIB socket 2 | Command records (4.2) |
| 11 | 3 | FPGA writes | MANUAL_IN, PIB socket 3 -> CPU | Command responses (4.2) |

Flags (the GPIF II configuration must give these; gateware/rtl/xq_gpif.v
uses them so): one dedicated "DMA ready" flag per thread, active high.

| Flag | Meaning |
|---|---|
| FLAGA | thread 0 DMA ready (the FPGA can write RX data) |
| FLAGB | thread 1 DMA ready (TX data is available to read) |
| FLAGC | thread 2 DMA ready (a command buffer is available) |
| FLAGD | thread 3 DMA ready (the FPGA can write a response) |

Rules:
1. The FPGA writes RX data only in complete 16384-byte packets. It counts
   the words of each DMA buffer (no watermark flag) and ignores the flag of
   that thread for a guard time after each buffer end (FX3 flag latency).
   It does not use PKTEND on thread 0, except at stream stop, after the
   last complete packet (then a zero-length packet ends the transfer).
2. The FPGA reads TX data only in complete 16384-byte packets: the host
   pads the last TX transfer to whole packets.
3. The FX3 firmware starts the GPIF II state machine only after FPGA_DONE
   is high (firmware/NOTES.md 5.3).

### 4.2 Command channel (threads 2 and 3)

The FX3 sends register operations to the FPGA as a command buffer on
thread 2. The FPGA executes the records in order and writes one response
buffer on thread 3, terminated with PKTEND. All fields are little endian.

Command buffer (FX3 to FPGA, at most 1024 bytes):

| Offset | Size | Field |
|---|---|---|
| 0 | 2 | magic 0xC3A5 |
| 2 | 2 | number of records n (1-126) |
| 4 | 4 | sequence number (the FX3 increments it) |
| 8 | 8 x n | records |

Record (8 bytes, the same format as the USB request REG_LIST, 7.3):

| Offset | Size | Field |
|---|---|---|
| 0 | 2 | register address |
| 2 | 2 | operation: 0 WRITE, 1 READ, 2 DELAY_US (address ignored, data = microseconds, at most 100000), 3 WAIT_SET (wait until (register & data) == data, time-out 10 ms) |
| 4 | 4 | data |

Response buffer (FPGA to FX3):

| Offset | Size | Field |
|---|---|---|
| 0 | 2 | magic 0xC3A6 |
| 2 | 2 | number of read results m |
| 4 | 4 | sequence number of the command |
| 8 | 4 | status: 0 = all records done; else bits 15:0 = index of the failed record + 1, bits 23:16 = cause (1 bad address, 2 WAIT_SET time-out, 3 bad operation, 4 access refused) |
| 12 | 4 x m | read data, in record order |

The FPGA stops at the first failed record. The FX3 waits at most 200 ms for
the response (`XQ_ERR_FPGA_TIMEOUT`). A record that writes an LO or ADC
SPI register completes only after the SPI shift is done, so the next record
sees the new state.

### 4.3 Other FX3 to FPGA lines

| Net | FX3 | Meaning |
|---|---|---|
| FX3_FPGA_RESET_N | GPIO26 (CTL9) | Low = reset of the FPGA user logic (not a reconfiguration). Pulse at least 10 us. |
| FX3_FPGA_MODE | GPIO27 (CTL10) | TX PERMIT. High = the FX3 permits transmit (section 10). The FPGA must use an internal pull-down on this input (PULLMODE=DOWN), so that a floating line (FX3 in reset) means "no permit". |
| FPGA_PROGRAMN, FPGA_INITN, FPGA_DONE, FPGA_SN, SPI | GPIO50-52, 57, 53-56 | Configuration (section 11) |

## 5. Stream format

### 5.1 Packets

Each stream packet is 16384 bytes: a 16-byte header and 16368 bytes of
payload. The same format is used for RX and TX.

| Offset | Size | Field |
|---|---|---|
| 0 | 2 | magic 0x5158 ("XQ") |
| 2 | 1 | header version, 1 |
| 3 | 1 | sample format (5.2) |
| 4 | 2 | payload bytes that are valid (at most 16368) |
| 6 | 1 | flags (below) |
| 7 | 1 | packet sequence number, modulo 256 (RX: the FPGA counts; TX: the host counts) |
| 8 | 8 | time stamp of the first sample, in ticks of the 80 MHz sample clock (5.3) |

Flags:

| Bit | Name | RX packet | TX packet |
|---|---|---|---|
| 0 | TS_VALID | time stamp is valid | time stamp is valid |
| 1 | OVERFLOW | samples were lost before this packet (the time stamp shows the gap) | reserved |
| 2 | PPS | a GPS PPS edge occurred during this packet | reserved |
| 3 | ADC_OVR | the ADC was over range during this packet | reserved |
| 4 | TX_LATE | a timed TX packet arrived late since the last RX packet | reserved |
| 5 | TIMED | reserved | transmit the first sample at the time stamp |
| 6 | EOB | reserved | end of burst: the DUC outputs zeros after this packet |
| 7 | - | reserved | reserved |

TX packets without TIMED are transmitted as soon as possible. A TIMED
packet with a time stamp in the past is dropped, the FPGA sets TX_LATE in
the next RX header and increments TX_LATE_COUNT.

### 5.2 Sample formats

| Code | Name | Content | Samples per packet |
|---|---|---|---|
| 0 | CS16 | complex, interleaved I, Q, int16 little endian, I first | 4092 |
| 1 | RAW16 | real ADC samples, int16 little endian | 8184 |
| 2 | RAW14P | real ADC samples, 14 bit two's complement, packed: 8 samples in 7 words (sample k at bit 14k of the group, LSB first) | 9352 (1169 groups; payload 16366 bytes) |

Scaling:
- RX CS16: a full-scale ADC sine at the NCO frequency gives |I + jQ| =
  16384 x 2^RX_DDC_GAIN (the real-to-complex conversion halves the
  amplitude; gateware/rtl/xq_ddc.v). RX_DDC_GAIN = 1 gives 32768 (clips at
  full scale); the default is 0.
- RX RAW16: the 14-bit ADC word, two's complement, shifted left by 2. The
  two low bits are 0.
- TX CS16: amplitude 32767 is DAC full scale. The DUC uses the 14 most
  significant bits after rounding. The host keeps the peak below 32767 x
  0.9 (1 dB back-off) for the reconstruction filter and the IQ correction.
- The ADC output format is two's complement (AD9251 register 0x14 bits 1:0
  = 01, firmware/NOTES.md 1.4).

### 5.3 Time stamps

- The FPGA has one 64-bit counter at 80 MHz (one tick = 12.5 ns, the ADC
  sample clock, CLK_FPGA / 2). The RX and TX time stamps use this counter.
- RX: the time stamp is the counter value of the ADC sample that gave the
  first output sample of the packet (DDC delay subtracted, the gateware
  documents its fixed group delay in register DDC_DELAY).
- TX: the time stamp is the counter value at which the first sample of the
  packet leaves the DAC (DUC delay included).
- The host converts with the nominal rate (80 MHz). The actual XO error
  (register CLK_XO_PPB, GPS-disciplined, DECISIONS.md 4) lets the host
  correct the time if it needs absolute accuracy.
- PPS: at each rising edge of GPS_PPS the FPGA latches the counter into
  PPS_TIME and increments PPS_COUNT. The RX packet that contains the edge
  has the PPS flag. The host can also set the counter at the next PPS edge
  (TIME_CTRL), to align several devices to GPS time.

## 6. Throughput budget

Limits:
- GPIF II: 200 MB/s, half duplex, shared by RX and TX. Budget: 170 MB/s
  (85 %, for bus turn-around and flag latency).
- USB 3 bulk (FX3): forum measurements give about 290-350 MB/s IN and
  190-290 MB/s OUT, dependent on the host controller (Infineon community
  threads; AN86947 gives the tuning rules). Budget: 300 MB/s IN, 190 MB/s
  OUT. USB 3 is dual simplex: IN and OUT do not share bandwidth.
- USB 2 bulk: budget 35 MB/s for IN and OUT together.
- Packet header: 16 / 16384 = 0.1 % (ignored below).

Rates (DECISIONS.md 7; ADC 80 MSPS, DAC 160 MSPS):

| Mode | Sample rate | Bytes/s | GPIF (170) | USB 3 | USB 2 |
|---|---|---|---|---|---|
| RX RAW16, one ADC channel | 80 MSPS real | 160 MB/s | 94 % OK | OK | no |
| RX RAW14P, one ADC channel | 80 MSPS real | 140 MB/s | 82 % OK | OK | no |
| RX CS16, DDC /2 (not in gateware v1) | 40 MSPS complex | 160 MB/s | 94 % OK | OK | no |
| RX CS16, DDC /4 (not in gateware v1) | 20 MSPS complex | 80 MB/s | 47 % | OK | no |
| RX CS16, DDC /8 (gateware v1 maximum) | 10 MSPS complex | 40 MB/s | 24 % | OK | no |
| RX CS16, DDC /16 | 5 MSPS complex | 20 MB/s | 12 % | OK | OK (57 %) |
| TX CS16, DUC x8 (not in gateware v1) | 20 MSPS complex | 80 MB/s | 47 % | OK (42 % OUT) | no |
| Full duplex, 20 + 20 MSPS (not in gateware v1) | | 160 MB/s | 94 % OK | OK | no |
| Full duplex, 10 + 10 MSPS | | 80 MB/s | 47 % | OK | no |
| Full duplex, 2.5 + 2.5 MSPS | | 20 MB/s | 12 % | OK | OK (57 %) |
| TX at the DAC rate | 160 MSPS complex | 640 MB/s | not possible | | |

Rules for the host:
1. RX alone: at most 40 MSPS CS16 or 80 MSPS RAW. Full duplex: RX + TX at
   most 170 MB/s together (20 + 20 MSPS is the maximum pair).
2. TX always uses the DUC (CONNECTIONS.md 3).
3. At High Speed: RX + TX at most 35 MB/s (for example 5 MSPS RX alone, or
   2.5 + 2.5 MSPS full duplex). The host refuses higher rates.
4. RAW mode and full duplex are exclusive (raw RX uses 160 MB/s).

Supported decimation and interpolation: the FPGA reports the set in
DECIM_CAPS and INTERP_CAPS (bit k = factor 2^k). The host uses these
registers. gateware/rtl v1 (xq_ddc.v, xq_duc.v):
- DDC: 8, 16, ..., 256 (10 MSPS to 312.5 kSPS), DECIM_CAPS 0x1F8.
- DUC: 16, 32, ..., 256 (rlog 3..7: 10 MSPS to 625 kSPS), INTERP_CAPS
  0x1F0. The xq_duc.v header also lists 0.3125 MSPS; rlog 3..7 gives
  five rates only (check with the gateware).
- RX and TX rates are the same values (160 MHz / I = 80 MHz / D for
  I = 2 D), except 312.5 kSPS (RX only).
- The full-duplex rows above 10 MSPS need a wider DDC / DUC in a later
  gateware; the GPIF and USB budget permits them.

## 7. Vendor requests (EP0)

bmRequestType: 0x40 (OUT, vendor, device) or 0xC0 (IN, vendor, device).
Multi-byte fields are little endian. A request that fails before its data
stage is STALLed; GET_STATUS then gives the cause in `last_error` (section
12). An OUT request with data (REG_WRITE, REG_LIST, FLASH_WRITE,
FPGA_LOAD_DATA, I2C_WRITE) can fail after the FX3 has received the data;
then the FX3 cannot STALL it. The host must read GET_STATUS after each of
these requests and check `last_error` (the host software does this).

Protected registers: REG_WRITE and REG_LIST refuse writes to STREAM_CTRL
and PTT_ARM, PTT_HEARTBEAT, PTT_CTRL (`XQ_ERR_BAD_VALUE`). Only the
STREAM and PTT requests change them, so the host cannot go around the FX3
arm and heartbeat logic.

Request 0x7F (`XQ_REQ_MS_OS20`, IN, wIndex 7) returns the Microsoft OS 2.0
descriptor set. It is the bMS_VendorCode of the BOS platform capability.

### 7.1 Request table

| Code | Name | Dir | wValue | wIndex | Data | Function |
|---|---|---|---|---|---|---|
| 0x01 | GET_INFO | IN | 0 | 0 | 64 bytes (7.2) | Versions, serial, capabilities |
| 0x02 | GET_STATUS | IN | 0 | 0 | 32 bytes (7.2) | Status and last error; does not refresh the heartbeat |
| 0x03 | CLEAR_ERRORS | OUT | 0 | 0 | none | Clears last_error and the latched FPGA errors (SYS_ERROR) |
| 0x04 | RESET | OUT | 1 = FPGA user logic, 2 = FX3 (re-enumerates) | 0 | none | Reset |
| 0x10 | REG_READ | IN | 0 | register address | 4 bytes | Read one FPGA register |
| 0x11 | REG_WRITE | OUT | 0 | register address | 4 bytes | Write one FPGA register |
| 0x12 | REG_LIST | OUT | 0 | 0 | 8 x n bytes, n 1-64 | Execute records (4.2 format: WRITE, DELAY_US, WAIT_SET) in order, as one command buffer |
| 0x13 | REG_READ_BLOCK | IN | 0 | first address | 4 x n bytes, n 1-64 | Read n consecutive registers |
| 0x20 | STREAM_START | OUT | bit 0 RX, bit 1 TX | 0 | none | Reset and start the DMA channels, then set STREAM_CTRL |
| 0x21 | STREAM_STOP | OUT | bit 0 RX, bit 1 TX | 0 | none | Clear STREAM_CTRL, flush the FIFOs, reset the DMA channels |
| 0x30 | PTT_ARM | OUT | 0xA55A = arm, 0x0000 = disarm | heartbeat time-out, ms (100-1000) | none | Section 10 |
| 0x31 | HEARTBEAT | IN | sequence number | 0 | 32 bytes (status) | Refreshes the heartbeat and returns the status |
| 0x32 | PTT | OUT | 1 = on, 0 = off | 0 | none | Section 10 |
| 0x40 | FPGA_LOAD_BEGIN | OUT | 0 | 0 | 8 bytes: u32 length, u32 CRC-32 | Start loading a bitstream sent by the host |
| 0x41 | FPGA_LOAD_DATA | OUT | 0 | 0 | 1-4096 bytes | Bitstream data, in order |
| 0x42 | FPGA_LOAD_END | IN | 0 | 0 | 4 bytes: result (XQ_ERR) | Finish, check CRC and DONE |
| 0x43 | FPGA_BOOT_SLOT | OUT | slot 0 or 1 | 0 | none | Load the bitstream from a flash slot |
| 0x50 | FLASH_READ | IN | address bits 15:0 | address bits 23:16 | 1-4096 bytes | Read the boot flash |
| 0x51 | FLASH_WRITE | OUT | address bits 15:0 | address bits 23:16 | 1-4096 bytes | Program (the sectors must be erased) |
| 0x52 | FLASH_ERASE | OUT | address bits 15:0 | address bits 23:16 | none | Erase one 4 KB sector |
| 0x53 | FLASH_UNLOCK | OUT | 0x5AFE | region mask (11.1) | none | Permit writes to protected regions until the next reset |
| 0x54 | FLASH_INFO | IN | 0 | 0 | 16 bytes: JEDEC ID (3), pad (5), unique ID (8) | Flash identification |
| 0x60 | I2C_READ | IN | 7-bit address | register | 1-64 bytes | FX3 I2C bus (HD3SS3220 at 0x47) |
| 0x61 | I2C_WRITE | OUT | 7-bit address | register | 1-64 bytes | FX3 I2C bus |

Requests other than GET_INFO, GET_STATUS, RESET, the FPGA_LOAD and FLASH
requests and I2C need a configured FPGA (`XQ_ERR_FPGA_NOT_CONFIGURED`).
FLASH and FPGA_LOAD requests are refused while a stream runs
(`XQ_ERR_BUSY`).

### 7.2 Data structures

GET_INFO (64 bytes):

| Offset | Size | Field |
|---|---|---|
| 0 | 2 | protocol version (0x0100 = 1.0) |
| 2 | 2 | FX3 firmware version (major.minor.patch, 4 bits . 4 bits . 8 bits) |
| 4 | 4 | FX3 firmware build ID (first 8 hex digits of the git commit) |
| 8 | 4 | FPGA SYS_ID (0 if the FPGA is not configured) |
| 12 | 4 | FPGA SYS_VERSION |
| 16 | 4 | FPGA SYS_BUILD |
| 20 | 1 | USB speed: 1 Full, 2 High, 3 Super |
| 21 | 1 | FPGA source: 0 none, 1 flash slot 0, 2 flash slot 1, 3 host |
| 22 | 2 | stream packet bytes (16384) |
| 24 | 4 | FPGA SYS_CAPS |
| 28 | 4 | DECIM_CAPS |
| 32 | 4 | INTERP_CAPS |
| 36 | 16 | serial number, ASCII, not terminated |
| 52 | 1 | hardware revision (flash device-info sector, 0xFF = unknown) |
| 53 | 11 | reserved, 0 |

Status (32 bytes, GET_STATUS and HEARTBEAT):

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | FX3 flags: bit 0 FPGA DONE, 1 GPIF running, 2 RX stream, 3 TX stream, 4 armed, 5 TX permit line high, 6 PTT requested, 7 SuperSpeed, 8 flash OK |
| 4 | 4 | FPGA SYS_STATUS (0 if not configured) |
| 8 | 4 | FPGA SYS_ERROR (latched) |
| 12 | 2 | last_error (XQ_ERR code, section 12.1) |
| 14 | 1 | request code that caused last_error |
| 15 | 1 | last PTT-off reason (section 10.3) |
| 16 | 4 | FPGA PTT_STATUS |
| 20 | 4 | time since the last heartbeat, ms (0xFFFFFFFF = none) |
| 24 | 4 | FX3 up time, ms |
| 28 | 4 | events lost (interrupt endpoint not read) |

## 8. FPGA register map (proposal)

32-bit registers, 16-bit address (word address; wIndex of REG_READ and
REG_WRITE). RO = read only, RW = read and write, W1C = write 1 to clear,
WO = write only (reads 0).

### 8.1 System (0x0000)

| Addr | Name | Access | Content |
|---|---|---|---|
| 0x0000 | SYS_ID | RO | 0x58515344 ("XQSD") |
| 0x0001 | SYS_VERSION | RO | gateware version: bits 31:24 major, 23:16 minor, 15:0 patch |
| 0x0002 | SYS_BUILD | RO | build ID (git commit, 32 bits) |
| 0x0003 | SYS_CAPS | RO | bit 0 DDC, 1 DUC, 2 RAW16, 3 RAW14P, 4 time stamps, 5 GPS, 6 IQ TX path, 7 PA link |
| 0x0004 | SYS_SCRATCH | RW | test register |
| 0x0005 | SYS_RESET | WO | bit 0 DSP, 1 stream FIFOs, 2 RF control to power-up state |
| 0x0006 | SYS_STATUS | RO | bit 0 PLL lock, 1 ADC capture aligned, 2 CLK_BUF_OE, 3 PG_V5P6, 4 PG_3V3_A, 5 PWR_ST_DC (DC input present), 6 LO1 lock (LD), 7 LO2 lock, 8 bias-tee fault, 9 TEMP_ALERT, 10 GPS PPS present (edge in the last 1.5 s), 11 GPS disciplined, 12 PA interlock closed, 13 USB-C 1.5 A or more (from HD3SS3220, if the gateware reads it) |
| 0x0007 | SYS_ERROR | W1C | latched: bit 0 RX overflow, 1 TX underrun, 2 heartbeat lost, 3 PTT refused, 4 DC lost during TX, 5 LO2 unlock during TX, 6 bias-tee fault, 7 ADC over range, 8 command channel error, 9 PA fault, 10 interlock open during TX, 11 TX time-out (TOT), 12 TX late |
| 0x0008 | PWR_EN | RW | bit 0 EN_5V0_LNA, 1 EN_5V0_IF, 2 EN_5V0_HF. The TX rails (EN_5V0_TX, TXMIX, IQ) are not here: the PTT sequencer controls them (section 10). |
| 0x0009 | LED | RW | bits 2:0 FPGA_LED0-2 (bit 3 = 1: host controls, else status display) |
| 0x000A | TEMP | RO | TMP102 temperature, signed, 1/16 degC (bits 15:0); bit 31 = valid |
| 0x000B | CLK_XO_PPB | RO | 160 MHz XO error against the TCXO / GPS, signed ppb |
| 0x000C | CLK_STATUS | RO | bit 0 TCXO calibrated by GPS, bit 1 holdover, bits 31:16 seconds since the last PPS calibration |
| 0x000D | DDC_DELAY | RO | DDC group delay in 80 MHz ticks, for the current decimation |
| 0x000E | DUC_DELAY | RO | DUC delay in 80 MHz ticks, for the current interpolation |

### 8.2 Time (0x0010)

| Addr | Name | Access | Content |
|---|---|---|---|
| 0x0010 | TIME_NOW_LO | RO | counter bits 31:0; a read latches bits 63:32 into TIME_NOW_HI |
| 0x0011 | TIME_NOW_HI | RO | counter bits 63:32 (latched) |
| 0x0012 | TIME_SET_LO | RW | value to load, bits 31:0 |
| 0x0013 | TIME_SET_HI | RW | value to load, bits 63:32 |
| 0x0014 | TIME_CTRL | WO | 1 = load now, 2 = load at the next PPS edge |
| 0x0015 | PPS_TIME_LO | RO | counter at the last PPS edge, bits 31:0 (a read latches HI) |
| 0x0016 | PPS_TIME_HI | RO | bits 63:32 |
| 0x0017 | PPS_COUNT | RO | number of PPS edges |

### 8.3 Stream (0x0020)

| Addr | Name | Access | Content |
|---|---|---|---|
| 0x0020 | STREAM_CTRL | RW | bit 0 RX enable, bit 1 TX enable, bit 2 RX start at RX_START_TIME. The FX3 writes bits 1:0 (STREAM_START, STREAM_STOP) and keeps bit 2. Protocol 1.0 hosts do not use bit 2: they drop the samples before the start time themselves. |
| 0x0021 | RX_FORMAT | RW | bits 1:0 format (5.2); bit 4 RAW source: 0 ADC channel A, 1 channel B |
| 0x0022 | RX_DECIM | RW | decimation factor D |
| 0x0023 | TX_INTERP | RW | interpolation factor |
| 0x0024 | PKT_BYTES | RO | 16384 |
| 0x0025 | RX_START_TIME_LO | RW | |
| 0x0026 | RX_START_TIME_HI | RW | |
| 0x0027 | RX_OVERFLOW_COUNT | RO | |
| 0x0028 | TX_UNDERRUN_COUNT | RO | |
| 0x0029 | DECIM_CAPS | RO | bit k: factor 2^k supported |
| 0x002A | INTERP_CAPS | RO | bit k: factor 2^k supported |
| 0x002B | TX_LATE_COUNT | RO | |

### 8.4 DDC and DUC (0x0030)

| Addr | Name | Access | Content |
|---|---|---|---|
| 0x0030 | RX_NCO_FTW | RW | signed 32-bit: f = FTW x 80 MHz / 2^32. The DDC multiplies by exp(-j 2 pi f t). |
| 0x0031 | RX_ADC_SEL | RW | 0 = ADC channel A (HF), 1 = channel B (WB IF or coupler) |
| 0x0032 | RX_DDC_GAIN | RW | additional gain, 6 dB steps (0-7) |
| 0x0033 | RX_ADC_SPI | RW | AD9251 SPI: write bits 23 = read, 20:8 address, 7:0 data; read bits 7:0 = read data, bit 31 = busy |
| 0x0038 | TX_NCO_FTW | RW | signed 32-bit: f = FTW x 160 MHz / 2^32 |
| 0x0039 | TX_OUT_MODE | RW | 0 zeros, 1 real (Re of the DUC output on DAC 1), 2 complex (I on DAC 1, Q on DAC 2) |
| 0x003A | TX_SCALE | RW | digital gain, unsigned Q1.15 (0x8000 = 1.0) |
| 0x003B | TX_IQ_GAIN_PHASE | RW | Q-channel correction: bits 15:0 gain (Q1.15 signed offset from 1.0), 31:16 phase (Q1.15, sine of the angle) |
| 0x003C | TX_DC_OFFSET | RW | bits 15:0 I offset, 31:16 Q offset (DAC LSB, signed) |

### 8.5 RF control, receive (0x0040)

| Addr | Name | Access | Content |
|---|---|---|---|
| 0x0040 | RX_PATH | RW | 0 HF direct (ADC channel A), 1 wideband converter (ADC channel B) |
| 0x0041 | HF_BPF | RW | 0 bypass, 1-6 = relay K301-K306 (160, 80, 60-40, 30-20, 17-10, 6 m), 7 = LW/MW arm 40 kHz-1.71 MHz (LW/MW input and output relays, HFRX_LF_ON; the PE4312 and the preamp are out of this path: HF_ATT has no effect, keep HF_PRE = 0, firmware/NOTES.md 3.11) |
| 0x0042 | HF_ATT | RW | PE4312 attenuation, 0-63 (0.5 dB steps) |
| 0x0043 | HF_PRE | RW | bit 0 = HF preamp in the path (HFRX_PRE_ON) |
| 0x0044 | WBRX_ARM | RW | RX sub-band arm 1-8 (SKY13418 port RF1-RF8), 0 = none |
| 0x0045 | WBRX_LNA | RW | bit 0 LNA1 in the path, bit 1 LNA2 in the path (else bypass) |
| 0x0046 | WBRX_IF | RW | 0 = IF 60 MHz path, 1 = IF 140 MHz path (WBRX_IF_SEL low) |
| 0x0047 | WBRX_BIAS_TEE | RW | bit 0 = bias-tee on (the FPGA turns it off during WB TX and at a fault) |
| 0x0048 | ADCB_SRC | RW | 0 = wideband IF, 1 = coupler sample (K401) |
| 0x0049 | WBRX_LOOP | RW | bit 0 = TX -> RX loop-back (WBRX_LOOP_SEL high: the RF_WB_TX_OUT tap into the RX sub-band bank, for the IQ and DAC calibration; review round 3, firmware/NOTES.md 3.9). Default 0 |
| 0x004A | WBRX_WIDE | RW | bit 0 = wide path (WBRX_WIDE_SEL high: the PE42420 pair selects the 50 MHz-4 GHz wide filter in place of the sub-band bank; no image filter, firmware/NOTES.md 3.12). Default 0 = bank. WBRX_ARM is ignored while bit 0 is 1 |

The gateware converts the arm number into the SKY13418 V1-V3 code (data
sheet truth table) and drives both switches of the pair.

### 8.6 RF control, transmit (0x0050)

| Addr | Name | Access | Content |
|---|---|---|---|
| 0x0050 | TX_PATH | RW | 0 none, 1 HF (K501 released, HF TX OUT), 2 WB mixer (K501 energised, IF_TX to the LTC5510, 144-146 MHz; WBTX_MOD_SEL low also selects the 2 m harmonic low-pass after the driver), 3 WB IQ (K502, ADL5375; output switch on the through path) |
| 0x0051 | WBTX_ARM | RW | TX sub-band arm 1-8, 0 = none |
| 0x0052 | WBTX_PRE | RW | bit 0 = TX pre-driver in the path (else bypass) |
| 0x0053 | PA_BAND | RW | PA filter code 0-7 (0 = no filter: the PA keeps the bias off) |

The FPGA latches TX_PATH, WBTX_ARM, WBTX_PRE and PA_BAND at PTT on. A
write during transmit takes effect at the next PTT on (the same rule as
the PA board band latch).

### 8.7 Local oscillators (LO1 0x0060, LO2 0x0070)

| Offset | Name | Access | Content |
|---|---|---|---|
| +0 | LOx_CTRL | RW | bit 0 CE, bit 1 RFOUT_EN |
| +1 | LOx_STATUS | RO | bit 0 LD pin, bit 1 MUX pin, bit 2 SPI busy |
| +2 | LOx_WRITE | WO | 32-bit MAX2871 register word (address bits 2:0 included). The FPGA shifts it out MSB first on LO_SPI_CLK / LO_SPI_DATA (at most 20 MHz) and pulses LEx. |
| +3 | LOx_READ | RO | last register-6 read-back word (MUX = 1100) |

### 8.8 Transmit control (0x0080)

| Addr | Name | Access | Content |
|---|---|---|---|
| 0x0080 | PTT_ARM | WO | 0xA55A0000 + time-out in ms (100-1000): arm. 0: disarm. |
| 0x0081 | PTT_HEARTBEAT | WO | any value: restarts the FPGA heartbeat timer |
| 0x0082 | PTT_CTRL | RW | bit 0 PTT request |
| 0x0083 | PTT_STATUS | RO | bit 0 armed, 1 transmit on, 2 RF drive on, 3 TX permit line, 4 DC present, 5 interlock closed, 6 heartbeat fresh, 7 TX plan valid; bits 15:8 last PTT-off reason (10.3); bits 23:16 last refusal reason (10.3) |
| 0x0084 | PTT_RF_DELAY | RW | ms from PA_PTT_N active to RF drive on; the FPGA uses at least 10 |
| 0x0085 | TX_TOT | RW | transmit time-out, s (0 = off; default 300) |

### 8.9 GPS and PA link (0x0090)

| Addr | Name | Access | Content |
|---|---|---|---|
| 0x0090 | GPS_RX | RO | bits 7:0 next byte from the GPS UART FIFO, bit 8 valid (a read takes the byte) |
| 0x0091 | GPS_TX | WO | byte to the GPS UART |
| 0x0092 | GPS_CTRL | RW | bit 0 = GPS_RESET_N low (open drain), bits 31:8 baud rate |
| 0x0093 | GPS_STATUS | RO | bit 0 PPS present, bits 15:8 FIFO level |
| 0x00A0 | PA_TX | WO | byte to the RS-485 PA link |
| 0x00A1 | PA_RX | RO | bits 7:0 byte, bit 8 valid |
| 0x00A2 | PA_STATUS | RO | bit 0 link up, bit 1 PA fault reported |

The PA link protocol (RS-485 to the PA MCU) is not defined here (open
item 13.4).

## 9. Tuning

The host computes the tuning plan (`software/tuning/xqsdr_tuning.py` is
the reference, `software/soapy-xqsdr/src/TuningPlan.cpp` is the same
algorithm in C++). This section gives the rules and the register
sequence.

### 9.1 Receive plan

| Frequency | Path | Selection |
|---|---|---|
| 0.04-1.71 MHz | HF direct, LW/MW arm (HF_BPF 7), ADC channel A | HF_PRE = 0; HF_ATT has no effect (PE4312 not in the path) |
| 1.71-54 MHz | HF direct, ADC channel A at 80 MSPS | HF_BPF: the band filter whose pass band contains the frequency, else bypass. Above 40 MHz the signal is in the second Nyquist zone (spectrum inverted). |
| 135-148, 430-440, 1240-1300, 1525-1635, 1670-1710, 2300-2483.5 MHz | Wideband converter, LO1, ADC channel B | Arm and LO side per table 9.3, IF window per arm, LO1 integer-N (9.4); WBRX_WIDE = 0 |
| 54-4000 MHz outside the arms | Wideband converter, wide path (WBRX_WIDE = 1, WBRX_ARM = 0) | Below 100 MHz IF 140 with high-side LO, from 100 MHz IF 60 with low-side LO; in integer-N grid gaps the other side, then the other IF. No image rejection: dual-LO scan in the host software (firmware/NOTES.md 3.12) |

Rules (calc/wb_filters.py, calc/lo_loop.py, firmware/NOTES.md 3):
1. The arm table comes from `calc/wb_filters.json` (ARMS_RX). Where two
   arms cover a frequency, the planner uses the arm with more image
   rejection (GNSS 1559.1-1605.9 MHz: the SAW arm RF6).
2. IF window: 50-70 MHz for the IF 60 arms. IF 140 arms (review round 3,
   firmware/NOTES.md 3.2 and calc/lo_loop.py aligned): 140-150 MHz for
   1525-1635 MHz (calc/wb_filters.py rule), 130-150 MHz for 1240-1300 and
   1670-1710 MHz (5 MHz inside the 125-155 MHz band-pass for a 10 MHz
   channel). Coverage 100 % with R = 2-5 and N <= 150; the image rejection
   at IF 130 MHz is still above 54 dB (calc/wb_filters.json).
3. High-side LO for 135-148 MHz. Low-side LO for 430-440 MHz and for the
   three IF 140 arms. The SAW arms (RF1, RF2, RF6) use a side map: for each
   frequency segment the LO side and the lowest IF with the largest
   worst-case image rejection in the bank model (calc/wb_filters.py, leak
   paths through the other arms included; table in xqsdr_tuning.py). The
   simple rule "image farther outside the arm" is wrong for RF2 and RF6:
   their images fall into neighbour arms, which leak through the switch
   isolation. Replace the map with measured data after the first board.
4. The NCO frequency is the signed alias of the IF (positive spectrum
   orientation): `nco = fold(s x IF)`, s = +1 for low-side LO, -1 for
   high-side LO, `fold(x) = x - round(x / 80 MHz) x 80 MHz`. The same
   formula with IF = RF gives the HF direct NCO.
5. XO correction: the planner plans for f / (1 + e), e = CLK_XO_PPB x
   1e-9. All LOs and NCOs use the same clock, so this corrects all of them.

### 9.2 Transmit plan

| Frequency | Path | Selection |
|---|---|---|
| 1.8-54 MHz | HF, DAC 1 real at 160 MSPS (TX_PATH 1) | PA_BAND: the PA filter whose pass band contains the frequency, else 0 (main board output only, the PA does not transmit) |
| 144-146 MHz | LTC5510 mixer, LO2 output A (TX_PATH 2) | IF_TX 50-70 MHz from DAC 1 (real), low-side LO |
| 430-440, 1240-1300, 2300-2400.5, 2401-2450 MHz | ADL5375 IQ modulator, LO2 output B (TX_PATH 3) | baseband offset 5-50 MHz (complex DUC; the baseband goes through dac_lpf_54m), as large as the LO grid permits. LO side: RF1 and RF5 put the sideband image farther outside the arm pass band (QO-100 uplink at 2400.0-2400.5 MHz: LO above the carrier, firmware/NOTES.md 3.4); RF2 and RF7 use the low-side LO (more sideband rejection in the bank model) |

### 9.3 Arms

| Arm | RX band, MHz | RX IF | RX LO side | TX band, MHz | TX source |
|---|---|---|---|---|---|
| RF1 | 2300-2400 (B40 SAW pair) | 60 | side map | 2300-2400.5 (B40 SAW) | IQ |
| RF2 | 2400-2483.5 (WLAN SAW pair) | 60 | side map | 2401-2450 (WLAN SAW) | IQ |
| RF3 | 1525-1635 (LC) | 140 (140-155) | low | spare | |
| RF4 | 1670-1710 (LC) | 140 (130-155) | low | spare | |
| RF5 | 1240-1300 (LC) | 140 (130-155) | low | 1240-1300 (LC) | IQ |
| RF6 | 1559.1-1605.9 (GNSS SAW pair) | 60 | side map | spare | |
| RF7 | 430-440 (LC) | 60 | low | 430-440 (LC) | IQ, pre-driver bypassed |
| RF8 | 135-148 (LC, 262 MHz trap) | 60 | high | 144-146 (LC) | mixer |

### 9.4 MAX2871 plan (integer-N)

- Reference 160 MHz, R = 2-5 (PFD 80-32 MHz), integer mode, fundamental
  feedback (FB = 1): f_VCO = N x f_PFD, 3000 MHz <= f_VCO <= 6000 MHz,
  f_LO = f_VCO / DIVA, DIVA = 1, 2, 4, ..., 128. N <= 150 (loop filter
  phase margin >= 40 deg, calc/lo_loop.py N_LOOP_MAX; review round 3).
- Selection: LO grid points with the IF in its window. Preference: lowest R
  (highest PFD, lowest in-band phase noise), then the IF nearest to the
  window centre. TX IQ path: the offset nearest to 50 MHz first (1 MHz
  resolution), then the lowest R: the offset sets the filter rejection of
  the sideband and of the LO.
- Registers (data sheet 19-7106 rev 4, tables 3-8): INT = 1, FRAC = 0,
  CPL = 0, LDF = 1, LDP = 1, PDP = 1, LDS = 1 if f_PFD > 32 MHz,
  CP = round(16 N / 60) - 1 limited to 0-15 (calc/lo_loop.py), MUX =
  digital lock detect, BS = f_PFD / 50 kHz limited to 1023, VAS_TEMP = 1
  with VAS_DLY = 11, MTLD = 1, LD pin = digital lock detect, output A
  +5 dBm (LO1, LO2 mixer path) or output B +5 dBm (LO2, IQ path).
- Write order R5, R4, R3, R2, R1, R0 (R0 starts the VCO selection). After
  power-up, write all registers twice, 20 ms apart (data sheet p.13).

### 9.5 ADC start-up

The host initialises the AD9251 after each FPGA configuration, through
RX_ADC_SPI, with the sequence of firmware/NOTES.md 1 (clock divider,
output mode, port B off, test pattern check), then waits for SYS_STATUS
bit 1 (ADC capture aligned). The FX3 does not access the ADC.

### 9.6 Register sequence for a receive retune (one REG_LIST)

1. RX_PATH, HF_BPF (HF_PRE = 0 with HF_BPF 7) or WBRX_WIDE, WBRX_ARM,
   WBRX_IF, WBRX_LNA.
2. LO1: LO1_CTRL = CE | RFOUT_EN; six LO1_WRITE records (R5 to R0).
3. WAIT_SET LO1_STATUS bit 0 (lock).
4. RX_ADC_SEL, RX_NCO_FTW.

For a frequency change inside the same LO step only RX_NCO_FTW changes.

## 10. Transmit safety

### 10.1 Rules

1. No transmit without an explicit arm. PTT_ARM needs the key 0xA55A and a
   heartbeat time-out of 100-1000 ms.
2. While armed, the host sends HEARTBEAT at least every time-out / 3. The
   Soapy module sends it every 100 ms from its own thread.
3. Heartbeat loss (no HEARTBEAT within the time-out): the FX3 sets TX
   PERMIT low, writes PTT_CTRL = 0 and disarms. The FPGA has its own timer
   (PTT_HEARTBEAT, written by the FX3 at each HEARTBEAT): at expiry it turns
   the transmitter off and disarms. Both latch "heartbeat lost". The host
   must arm again.
4. The FX3 also sets TX PERMIT low and disarms at USB reset, suspend,
   disconnect, SET_CONFIGURATION 0, and at each FX3 reset (the GPIO goes to
   high impedance, the FPGA pull-down gives "no permit"). The FX3 watchdog
   resets a firmware that stops.
5. The FPGA turns on the transmitter only if all are true: armed, its
   heartbeat is fresh, TX PERMIT is high, PWR_ST_DC is high (DC input,
   firmware/NOTES.md 2.1), TX_PATH is not 0, no latched TX fault, for the
   WB paths LO2 is locked, for TX_PATH 1 with PA_BAND not 0 the PA
   interlock is closed.
6. Transmit time-out (TX_TOT, default 300 s) turns the transmitter off.
7. TX samples without PTT go to no output (the DUC output stays zero).

### 10.2 Sequence (FPGA)

PTT on:
1. WB paths: bias-tee off (WBRX_BIAS_TEE forced off).
2. EN_5V0_TX on; EN_5V0_TXMIX (mixer path) or EN_5V0_IQ (IQ path) on.
3. Relays: K501 / K502 per TX_PATH; PA_BAND to the PA link.
4. PA_PTT_N active.
5. Wait PTT_RF_DELAY (at least 10 ms: relays, PA band relays 4 ms, PA bias
   delay 5.8 ms, firmware/NOTES.md 2.4).
6. RF drive on (DUC output enabled, TX_OUT_MODE).

PTT off (normal):
1. RF drive off (DUC output to zero).
2. Wait 1 ms.
3. PA_PTT_N inactive.
4. Wait 10 ms (relay release). EN_5V0_TXMIX / EN_5V0_IQ / EN_5V0_TX off,
   relays to the receive state, bias-tee to its RX setting.

Emergency off (heartbeat lost, TX PERMIT low, DC lost, fault): RF drive
off at once, PA_PTT_N inactive 100 us later, then the normal steps 4. DC
lost: EN_5V0_TX, EN_5V0_TXMIX, EN_5V0_IQ low within 1 ms
(firmware/NOTES.md 2.2).

The host does the IQ calibration (sideband and LO leakage) before each
transmission on the IQ path (firmware/NOTES.md 2.5).

### 10.3 Reason codes (PTT-off and refusal)

| Code | Reason |
|---|---|
| 0 | none |
| 1 | host request (PTT off) |
| 2 | heartbeat lost |
| 3 | USB reset, suspend or disconnect |
| 4 | not armed |
| 5 | no DC input (PWR_ST_DC low) |
| 6 | PA interlock open |
| 7 | PA fault |
| 8 | transmit time-out (TOT) |
| 9 | LO2 not locked |
| 10 | TX PERMIT line low |
| 11 | TX plan not valid (TX_PATH 0 or arm 0) |
| 12 | disarm request |
| 13 | latched fault (SYS_ERROR TX bits) |

## 11. Configuration and update

### 11.1 Boot flash (W25Q128, 16 MB)

| Address | Size | Content | Protection region (FLASH_UNLOCK bit) |
|---|---|---|---|
| 0x000000 | 512 KB | FX3 firmware image (FX3 boot format) | bit 0 |
| 0x080000 | 4 KB | device information: byte 0 hardware revision (0xFF = unknown), other bytes reserved | bit 1 |
| 0x081000 | 444 KB | calibration data (host format) | none |
| 0x0F0000 | 64 KB | reserved | |
| 0x100000 | 1 MB | FPGA slot 0 ("golden", factory bitstream) | bit 2 |
| 0x200000 | 1 MB | FPGA slot 1 (update) | none |
| 0x300000 | 13 MB | free | |

FPGA slot format: a 256-byte header, then the bitstream.

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | magic "XQBS" |
| 4 | 4 | header version, 1 |
| 8 | 4 | bitstream length in bytes |
| 12 | 4 | CRC-32 (IEEE 802.3) of the bitstream |
| 16 | 4 | gateware SYS_VERSION |
| 20 | 4 | gateware SYS_BUILD |
| 24 | 232 | reserved, 0xFF |

The LFE5U-25F bitstream is about 582 KB (gateware/top/build/top.bit). A
compressed bitstream (ecppack --compress) is smaller. 1 MB per slot is
sufficient.

### 11.2 FPGA configuration

CHANGE 2026-12-10 (user decision, DECISIONS.md 15): the FPGA configures
itself in master SPI mode from its own flash (U902, sheet 09) at every
power-up; the FX3 does not load it. Reason: the slave SPI path below needs
the bitstream in FX3 RAM (192 KB) but the bitstream is about 582 KB, and
the shared SPI bus forbids chunked loading. The FX3 only watches
FPGA_DONE (and can pulse FPGA_PROGRAMN to restart the configuration).
FPGA flash layout and dual boot: a primary image and a golden image at a
fixed flash address per Lattice FPGA-TN-02039 (MSPI multi-boot / dual
boot; CHECK the exact jump-table format there before the first image is
written). Flash update: host -> FX3 (vendor requests) -> GPIF command
thread -> gateware -> MSPI pins (the gateware drives MCLK through
USRMCLK). Recovery: JTAG J901. The FX3 boot flash keeps only the FX3
firmware, the device information and the calibration data; the FPGA
slots of section 11.1 move to the FPGA flash.

The rest of this section is the FALLBACK (slave SPI, the FX3 links on
sheet 09 fitted, CFG = 001). The requests FPGA_LOAD_BEGIN/DATA/END and
FPGA_BOOT_SLOT (0x40-0x43) are for this fallback only.

At start the FX3 loads slot 1 if its header and CRC are valid, else slot 0.
If DONE does not go high within 100 ms, the FX3 tries slot 0. If slot 0 also
fails, the FX3 stays without FPGA; the host can send a bitstream
(FPGA_LOAD).

Sequence (FPGA-DS-02012 table 3.42; command bytes from the ECP5 sysCONFIG
guide FPGA-TN-02039: CHECK them before the first power-up):
1. FPGA_SN high. FPGA_PROGRAMN low for at least 1 ms (tPRGM min 110 ns),
   then high.
2. Wait for FPGA_INITN high (time-out 50 ms).
3. CS low, send ISC_ENABLE (C6 00 00 00), CS high.
4. CS low, send LSC_BITSTREAM_BURST (7A 00 00 00), then the bitstream
   bytes, MSB first, SPI mode 0, at most 33 MHz (FX3 SPI limit; the ECP5
   slave SPI accepts 60 MHz). CS high.
5. CS low, send ISC_DISABLE (26 00 00 00), CS high. Send at least 100
   extra clock cycles.
6. Check FPGA_DONE high (time-out 100 ms). Then hold FX3_FPGA_RESET_N low
   for 10 us, release it, start the GPIF II state machine.

The SPI bus is shared with the boot flash (flash CS = SSN, GPIO54; FPGA CS
= GPIO57). Only one CS is low at a time. Consequence: the FX3 cannot read
the flash during the bitstream burst (each SCK edge with the FPGA CS low
clocks MOSI into the configuration engine). The FX3 therefore copies the
slot into RAM first and sends it in one burst. The RAM limit for this copy
is 192 KB (FX3 RAM 512 KB, minus code and the 128 KB stream buffers).
Rule: build the flash bitstreams compressed (`ecppack --compress`) and
keep them at or below 192 KB; the slot writer refuses larger ones. The
uncompressed LFE5U-25F bitstream (about 582 KB) does not fit. A larger
bitstream is sent in 4 KB bursts with CS high between them; this works
only if the ECP5 continues a burst over CS high (open item 13.3). The
host load path (FPGA_LOAD) has no flash access, so it keeps CS low for
the whole bitstream and has no size limit.

### 11.3 Updates

- FPGA: write slot 1 with FLASH_ERASE and FLASH_WRITE, then
  FPGA_BOOT_SLOT 1 (test), then RESET 2. Slot 0 needs FLASH_UNLOCK bit 2.
- FPGA test without flash: FPGA_LOAD_BEGIN, FPGA_LOAD_DATA (4096-byte
  blocks), FPGA_LOAD_END.
- FX3 firmware: FLASH_UNLOCK bit 0, erase and write 0x000000-0x07FFFF,
  read back and compare, RESET 2.
- Recovery: an FX3 image with a bad checksum makes the FX3 boot ROM fall
  back to USB boot (PMODE = 0Z1). The host then loads a firmware into RAM
  (for example with `fx3load` or `cyusb_linux`) and rewrites the flash. A
  valid image that does not work: fit the jumper J1002 (flash CS# to
  3V3_D, sheet 10) to force USB boot.

## 12. Error reporting

### 12.1 Error codes (last_error, FPGA_LOAD_END result)

| Code | Name | Meaning |
|---|---|---|
| 0 | XQ_ERR_OK | no error |
| 1 | XQ_ERR_BAD_REQUEST | unknown request code or direction |
| 2 | XQ_ERR_BAD_LENGTH | wLength not valid for the request |
| 3 | XQ_ERR_BAD_VALUE | wValue, wIndex or data not valid |
| 4 | XQ_ERR_FPGA_NOT_CONFIGURED | FPGA DONE is low |
| 5 | XQ_ERR_FPGA_TIMEOUT | no command response within 200 ms |
| 6 | XQ_ERR_FPGA_CMD | the FPGA reported a failed record (status in REG_LIST response) |
| 7 | XQ_ERR_FPGA_CFG | DONE did not go high, or INITN did not go high |
| 8 | XQ_ERR_CRC | bitstream or slot CRC is not correct |
| 9 | XQ_ERR_FLASH_PROTECTED | write or erase in a locked region |
| 10 | XQ_ERR_FLASH | flash operation failed (busy time-out, read-back error) |
| 11 | XQ_ERR_BUSY | refused while a stream runs or a load is in progress |
| 12 | XQ_ERR_PTT_REFUSED | PTT refused, the reason is in PTT_STATUS bits 23:16 |
| 13 | XQ_ERR_DMA | DMA channel error |
| 14 | XQ_ERR_USB_SPEED | the request needs High Speed or SuperSpeed |
| 15 | XQ_ERR_I2C | no acknowledge on the I2C bus |

### 12.2 Stream errors

- RX overflow: the FPGA drops samples when FLAGA is low. The next packet
  has OVERFLOW set and the time stamp shows the gap. SYS_ERROR bit 0 and
  RX_OVERFLOW_COUNT record it.
- TX underrun: the DUC has no data while transmit is on. It outputs zeros,
  sets SYS_ERROR bit 1, counts TX_UNDERRUN_COUNT. With EOB the stop is
  normal and not an underrun.
- Sequence numbers: the host detects lost RX packets by the sequence
  number and the time stamp.

### 12.3 Events (interrupt endpoint 0x82)

The FX3 sends a 16-byte event when it sees a change. It reads PTT_STATUS
and SYS_ERROR every 10 ms while the FPGA is configured.

| Offset | Size | Field |
|---|---|---|
| 0 | 1 | type: 1 PTT off, 2 error, 3 FPGA state, 4 GPS state, 5 PA state |
| 1 | 1 | code: PTT-off reason (10.3), XQ_ERR code, or 0 |
| 2 | 2 | event sequence number |
| 4 | 4 | value: new SYS_ERROR bits, FX3 flags, or SYS_STATUS |
| 8 | 8 | FPGA time counter (0 if not available) |

If the host does not read the endpoint, the FX3 keeps the last 8 events
and counts the lost ones (status offset 28).

## 13. Open items

1. VID/PID: request a PID from pid.codes (2).
2. FX3 SDK licence: the Cypress SDK licence and GPL-3.0-only are not
   compatible for the firmware binary without an additional permission
   (firmware/fx3/README.md). The copyright holder must decide.
3. ECP5 slave SPI (11.2): check the command bytes against FPGA-TN-02039,
   and whether a bitstream burst can continue after CS goes high (needed
   only for flash bitstreams above 192 KB). Measure the compressed size of
   the real gateware.
4. PA link protocol on RS-485 (PA_BAND, telemetry, faults).
5. GPIF II configuration: the flag assignment of 4.1 (one DMA-ready flag per
   thread, as gateware/rtl/xq_gpif.v uses) must be made in the
   GPIF II Designer project. The gateware must agree.
6. Register map (8): align with the gateware register file.
7. FX3_FPGA_MODE as TX PERMIT (4.3): the gateware must use it with an
   internal pull-down.
8. TX arm gap: no TX arm covers 2400.5-2401 MHz (calc/wb_filters.py
   ARMS_TX). The planner refuses this range.
9. Image rejection below the DECISIONS.md targets in the bank model
   (software/tuning/test_tuning.py): RX RF1 48.6 dB at the lower band edge
   (target 50 dB; B40 SAW guarantee). TX RF5 sideband 50.9 dB total
   (target 60 dB). TX LO leakage 50 dB (calibration only) where the LO is
   inside the arm: RF1, RF2, RF5.
10. Resolved (review round 3): firmware/NOTES.md 3.2, the planner and
   calc/lo_loop.py use the same IF 140 windows (9.1 rule 2).
