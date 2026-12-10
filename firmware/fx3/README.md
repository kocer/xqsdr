# xqsdr FX3 firmware

Firmware for the Cypress / Infineon EZ-USB FX3 (CYUSB3014) on the xqsdr
main board (sheet 10). It implements the FX3 part of `PROTOCOL.md`:

- USB 3 device with one vendor interface: bulk IN RX stream (EP 0x81),
  bulk OUT TX stream (EP 0x01), interrupt IN events (EP 0x82), vendor
  requests on EP0.
- GPIF II 16-bit synchronous slave FIFO to the ECP5 (the FPGA is the
  master), stream data through AUTO DMA channels, register access through
  a command channel on GPIF threads 2 and 3.
- ECP5 configuration over slave SPI, from the boot flash or from the host.
- Boot flash access (W25Q128) with region protection.
- Transmit safety: arm, heartbeat and the TX PERMIT line (PROTOCOL.md 10).

Status: skeleton (2026-12-10). The structure and the safety logic are
complete. It was not built with the SDK and never ran on hardware. Lines
marked `CHECK` use SDK details that must be checked against the installed
SDK. Lines marked `TODO` need the GPIF II Designer output.

## 1. Files

| File | Content |
|---|---|
| `src/xqfw.h` | Common definitions, GPIO numbers, shared state, application events |
| `src/main.c` | Clocks, IO matrix, GPIO, PIB, GPIF II start, application thread, watchdog |
| `src/usb.c` | USB start, setup / event / LPM callbacks; vendor requests are deferred to the application thread |
| `src/usb_desc.c/.h` | SS / HS / FS descriptors, BOS (USB 2.0 extension, SuperSpeed, Microsoft OS 2.0), strings (serial = flash unique ID) |
| `src/vendor.c` | Request table of PROTOCOL.md 7.1: direction, length, FPGA and stream checks, STALL and last_error |
| `src/dma.c/.h` | RX / TX AUTO channels (4 x 16384 bytes each), command and response MANUAL channels, event channel |
| `src/fpga_cmd.c/.h` | Command channel (PROTOCOL.md 4.2): REG_READ, REG_WRITE, REG_LIST, REG_READ_BLOCK |
| `src/fpga_cfg.c/.h` | ECP5 slave SPI configuration from flash slot 1 / slot 0 or from the host, CRC-32 |
| `src/flash.c/.h` | W25Q128: read, page program, 4 KB erase, JEDEC and unique ID, protection, SPI bus lock |
| `src/ptt.c/.h` | Arm, heartbeat timer, TX PERMIT (GPIO27), PTT request, off reasons |
| `src/events.c/.h` | Event queue (8 entries) for EP 0x82, 10 ms poll of PTT_STATUS / SYS_ERROR / SYS_STATUS |
| `src/status.c/.h` | GET_INFO and status structures |
| `Makefile` | Build with the installed SDK (section 4) |

Shared constants and structures: `software/include/xqsdr_protocol.h`.

## 2. Licence of the FX3 SDK

### 2.1 Facts

The firmware needs the FX3 SDK: headers (`fw_lib/<ver>/inc`), binary
libraries (`libcyu3lpp.a`, `libcyfxapi.a`, `libcyu3threadx.a`; ThreadX
RTOS inside), the start-up code `cyfx_gcc_startup.S`, the memory map
`cyfxtx.c`, the linker script `fx3.ld`, and the GPIF II Designer tool. The
SDK is free of charge from Infineon (registration can be necessary) [2].

The SDK is under the "Cypress Software License Agreement" [1] (text of the
SDK 1.3.1 licence file `license/license.txt`; the SDK 1.3.4 release notes
also list a "Cypress Software License Agreement" as an SDK component). The
relevant clauses:

- 1.1 Source Code: licence "solely for Licensee's internal use to use,
  modify and create derivative works of the Source Code ... solely for use
  in a Licensee product that incorporates a Cypress integrated circuit".
  Cypress keeps ownership of the source code and of "all object code
  compiled from the Source Code". The licensee owns its derivative works,
  "subject to Cypress' ownership of the underlying Source Code".
- 1.2 Object Code: use "for the sole purpose of supporting a Licensee
  Product"; no right "to modify or create derivative works of the Object
  Code"; no reverse engineering.
- 1.3 Distribution: "reproduce, sublicense and distribute the Firmware ...
  and derivative works thereof, in object code form only, with the
  applicable Licensee Product".
- 1.4 and 5: the Source Code is confidential; the licensee must not
  disclose it to third parties.

Infineon confirms in its forum that ThreadX in the SDK is available only in
binary form and cannot be released as source [5].

### 2.2 Consequences for this project (GPL-3.0-only, COPYRIGHT)

1. Our own source files are not Cypress source code. They only include
   SDK headers and call the SDK API. We can publish them under
   GPL-3.0-only. Condition: no SDK source is copied into the repository.
   Not allowed in the repository: SDK example code, `cyfxtx.c`,
   `cyfx_gcc_startup.S`, the SDK makefiles, the SDK headers, and the
   GPIF II Designer output `cyfxgpif2config.h` (generated from Cypress
   templates; treat it as SDK material until its licence is clear). The
   Makefile copies `cyfxtx.c` and `cyfx_gcc_startup.S` from the user's SDK
   into `build/` at build time; `.gitignore` excludes them.
2. The firmware binary links the SDK libraries statically. GPL-3.0 section
   6 requires the "Corresponding Source" of the whole binary, which
   includes the linked libraries. The SDK licence forbids the release of
   that source (1.4, 5) and allows the libraries only in object form
   (1.3). The "System Libraries" exception of GPL-3.0 section 1 does not
   clearly apply: the libraries are not part of an operating system on
   which the firmware runs, they are linked into the same image. A third
   party analysis of a similar FX3 project comes to the same conclusion
   [3].
3. Result: without an additional permission, nobody can distribute the
   firmware binary (image file or pre-programmed boards) in agreement with
   both licences. Publishing the source is possible.
4. Only the copyright holder can solve this, with an additional permission
   under GPL-3.0 section 7 (a "linking exception"). The copyright holder
   added it on 2026-12-10 (section 2.3, `COPYRIGHT`). The permission is
   valid only while all firmware code has copyright holders that agree:
   do not take GPL code from other projects into `firmware/fx3/` unless
   its authors give the same permission.
5. Precedent: the bladeRF project publishes its FX3 firmware source and
   links the SDK libraries and ThreadX in the same way [4].
6. Builders of the firmware must accept the SDK licence themselves.

### 2.3 Additional permission (in effect)

IN EFFECT since 2026-12-10 (decision of the copyright holder). The text is
in `COPYRIGHT`; the firmware files refer to it in their licence header.

> Additional permission under GNU GPL version 3 section 7
>
> If you modify this Program, or any covered work, by linking or combining
> it with the Cypress / Infineon EZ-USB FX3 SDK firmware libraries
> (libcyu3lpp, libcyfxapi, libcyu3threadx, including the ThreadX RTOS
> supplied with them) and the SDK start-up and memory-map files
> (cyfx_gcc_startup.S, cyfxtx.c), or modified versions of them, and the
> code generated by the GPIF II Designer tool (containing parts covered by
> the terms of the Cypress Software License Agreement), the licensors of
> this Program grant you additional permission to convey the resulting
> work. Corresponding Source for a non-source form of such a combination
> need not include the source code of the parts of the SDK used; it shall
> include the source code of the covered work.

### 2.4 Sources

1. Cypress Software License Agreement, FX3 SDK 1.3.1, `license/license.txt`
   (third-party mirror):
   <https://github.com/nickdademo/cypress-fx3-sdk-linux/blob/master/license/license.txt>
   Check the licence file of the SDK version that you install.
2. Infineon, EZ-USB FX3 Software Development Kit:
   <https://www.infineon.com/cms/en/design-support/tools/sdk/usb-controllers-sdk/ez-usb-fx3-software-development-kit/>
3. rx888-firmware, licence analysis (third party, not legal advice):
   <https://ringof.github.io/rx888-firmware/LICENSE_ANALYSIS/>
4. bladeRF FX3 firmware: <https://github.com/Nuand/bladeRF/tree/master/fx3_firmware>
5. Infineon community, "ThreadX Adding NetX TCP/IP stack" (ThreadX source
   not released): <https://community.infineon.com/t5/USB-superspeed-peripherals/ThreadX-Adding-NetX-TCP-IP-stack/m-p/76830>

This is a technical reading of the licence texts, not legal advice.

## 3. Design

### 3.1 Threads and contexts

- USB driver thread (SDK): setup callback, event callback, LPM callback.
  The setup callback stores a vendor request and wakes the application
  thread. The event callback sets TX PERMIT low at once on reset, suspend,
  disconnect, link failure and SET_CONFIGURATION 0.
- Timer thread (SDK): heartbeat timer. At expiry it sets TX PERMIT low at
  once and wakes the application thread.
- Application thread: all vendor requests, all FPGA and flash access,
  event poll every 10 ms, watchdog clear. One thread owns the command
  channel and the SPI bus, so there is no lock order problem.

### 3.2 Transmit safety (PROTOCOL.md 10)

- TX PERMIT (GPIO27, net FX3_FPGA_MODE) is high only while armed and the
  heartbeat is fresh. All "off" paths set the GPIO low first, then access
  the FPGA.
- Heartbeat: one-shot timer, restarted by each HEARTBEAT request. Expiry:
  PERMIT low, then PTT_CTRL = 0 and PTT_ARM = 0 in the FPGA, reason 2.
- FX3 failure: the watchdog (1 s) resets the FX3; the GPIO is then high
  impedance and the FPGA pull-down (PROTOCOL.md 4.3) gives "no permit".
- The host cannot write STREAM_CTRL and PTT_ARM / PTT_HEARTBEAT /
  PTT_CTRL with REG_WRITE or REG_LIST (BAD_VALUE). Only the PTT and STREAM
  requests change them, so the FX3 state and the FPGA state agree.
- When the FPGA turns transmit off on its own (TOT, DC lost, interlock,
  LO unlock), the 10 ms poll sees it. The FX3 disarms too only if the FPGA
  disarmed (heartbeat, disarm).

### 3.3 FPGA configuration

PROTOCOL.md 11.2. Flash slot 1, then slot 0, at start; the CRC is checked
before the FPGA is touched. The GPIF II starts only after DONE.

## 4. Build

Requirements: FX3 SDK 1.3.x for Linux (Infineon), `arm-none-eabi-gcc`
(the SDK names a tested version; a newer one usually works), GNU make.

```
make FX3_INSTALL_PATH=/path/to/cyfx3sdk FX3_FW_LIB=1_3_4
make img FX3_INSTALL_PATH=/path/to/cyfx3sdk
```

- `gpif/cyfxgpif2config.h`: export it from the GPIF II Designer project
  (section 5) into `gpif/`. Without it the build defines no
  `XQFW_HAVE_GPIF_CONFIG`, and the firmware cannot use the GPIF II.
- Memory: 4 RX + 4 TX stream buffers of 16384 bytes, 2 + 2 command
  buffers of 1024 bytes, 2 event buffers, 4096-byte EP0 buffer, and a
  bitstream staging buffer of up to 192 KB (section 6.1) come from the DMA
  buffer heap. CHECK the heap sizes in the SDK `cyfxtx.c`; the staging
  buffer can need a larger buffer heap (the firmware frees the stream
  channels before it stages).
- Flash: write `build/xqsdr_fx3.img` to flash address 0 with the host tool
  (`software/tools/`, requests FLASH_UNLOCK bit 0, FLASH_ERASE,
  FLASH_WRITE, then RESET 2), or with the Infineon Control Center /
  `cyusb_linux` when the FX3 is in USB boot mode.
- First programming and recovery: with an empty or bad flash the FX3 boot
  ROM starts in USB boot mode (PMODE = 0Z1). Load the image into RAM with
  an FX3 loader, then write the flash. If a valid image does not work,
  remove the 0 ohm link in series with the flash CS# (sheet 10) to force
  USB boot.

## 5. GPIF II Designer project (requirements)

Make the project with GPIF II Designer (Windows tool, part of the SDK). The
project file is our design; the exported header is not committed (2.2).

- Interface: slave, synchronous, 16-bit data bus, 2-bit address (A1:A0,
  4 threads), external clock: PCLK from the FPGA, 100 MHz.
- Signals: CTL0 SLCS#, CTL1 SLWR#, CTL2 SLOE#, CTL3 SLRD#, CTL7 PKTEND#,
  CTL11 A1, CTL12 A0 (inputs, active low except the address); CTL4 FLAGA,
  CTL5 FLAGB, CTL6 FLAGC, CTL8 FLAGD (outputs). Do not use CTL9 and CTL10:
  they are GPIO26 (FPGA reset) and GPIO27 (TX PERMIT).
- Flags (PROTOCOL.md 4.1, gateware/rtl/xq_gpif.v): one dedicated
  "DMA ready" flag per thread, active high, no watermark flag (the FPGA
  counts the words of each buffer):
  - FLAGA: thread 0 DMA ready.
  - FLAGB: thread 1 DMA ready.
  - FLAGC: thread 2 DMA ready.
  - FLAGD: thread 3 DMA ready.
- Threads: 0 RX (FPGA writes), 1 TX (FPGA reads), 2 command (FPGA reads),
  3 response (FPGA writes, PKTEND ends the response).
- Endianness: little endian (DQ[7:0] = first byte).

## 6. Known problems and open items

1. Shared SPI bus and bitstream from flash: SCK and MOSI go to both the
   flash and the ECP5 slave SPI port. While the ECP5 CS (GPIO57) is low,
   every SCK edge clocks MOSI into the configuration engine, so the FX3
   cannot read the flash in the middle of one bitstream burst. The
   firmware stages bitstreams up to 192 KB in RAM and sends them in one
   burst. The LFE5U-25F bitstream is about 582 KB uncompressed
   (gateware/top/build/top.bit) and does not fit into the 512 KB FX3 RAM.
   A larger bitstream uses one burst per 4 KB chunk with CS high between
   them: UNVERIFIED, it works only if the ECP5 continues a bitstream over
   CS high periods (FPGA-TN-02039). Options: (a) always use a compressed
   bitstream (`ecppack --compress`) and check its size in the gateware
   build; (b) confirm chunked bursts in TN-02039 or on the board; (c) the
   master SPI fallback (U902 W25Q128 on bank 8, CFG = 010, CONNECTIONS.md
   3). The host load path (FPGA_LOAD) has no such problem: the flash is
   not used during a host load.
2. ECP5 slave SPI command bytes (C6h, 7Ah, 26h) and the clock cycles after
   ISC_DISABLE: check against FPGA-TN-02039 (PROTOCOL.md 13.3).
3. OUT requests with a data stage (REG_WRITE, REG_LIST, FLASH_WRITE,
   FPGA_LOAD_BEGIN / DATA, I2C_WRITE) cannot be STALLed after the data
   stage (CHECK SDK behaviour). The firmware sets last_error; the host
   must read GET_STATUS (or the status returned by HEARTBEAT) after these
   requests. PROTOCOL.md 7 says "a request that fails is STALLed" without
   this exception.
4. The Microsoft OS 2.0 vendor code (0x7F) is not in PROTOCOL.md or
   `xqsdr_protocol.h`.
5. The protection of STREAM_CTRL and the PTT registers against REG_WRITE
   (3.2) is not in PROTOCOL.md.
6. Device-information sector format (0x080000): the firmware reads byte 0
   as the hardware revision. Not defined in PROTOCOL.md.
7. SPI clock 25 MHz in register mode (CPU copies each byte): a 582 KB host
   load takes about 0.3-0.5 s. DMA mode SPI is faster; change it after the
   first bring-up.
8. VID/PID placeholder 0x1209/0x0001 (PROTOCOL.md 2).
9. Licence decision (2.3).
