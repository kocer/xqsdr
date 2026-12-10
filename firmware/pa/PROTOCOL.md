# PA board RS-485 protocol (version 1)

This document specifies the link between the main board (master: FPGA
gateware or host software through it) and the PA board MCU (slave,
`firmware/pa`). The source of truth for the numbers is the code:
`src/app.h` (commands, results, warnings), `src/fault.h` (fault word),
`src/plimit.h` (limit reasons), `src/cal.h` (calibration parameters),
`src/pinmap.h` (expander pin bits). A change to one of them must change
this document.

## 1. Physical layer

- RJ45 pair 1-2 (`PA_RS485_A`, `PA_RS485_B`), half duplex, 120 ohm at
  both ends (CONNECTIONS.md 6). PA transceiver: THVD1450, DE and /RE
  together, driven by the USART2 hardware DE output.
- 115200 baud, 8 data bits, no parity, 1 stop bit, LSB first.
- The bus is idle high (fail-safe receivers). The master keeps its driver
  enabled only while it sends a request.

PTT and the interlock loop are hardware signals on pairs 3-6 and 7-8.
The protocol does not carry PTT. No command can turn on the transmitter.

## 2. Frame

```
SOF   ADDR  CMD   SEQ   LEN   DATA[LEN]   CRC_L  CRC_H
0xA5  1 B   1 B   1 B   1 B   0-64 B      CRC-16, low byte first
```

- `ADDR`: PA address, default 1 (calibration parameter `RS485_ADDR`).
  The reply carries the same address.
- `CMD`: command code (section 4). The reply has `CMD | 0x80`.
- `SEQ`: any value. The reply copies it. Use it to match replies.
- `LEN`: number of DATA bytes, 0 to 64. A frame with `LEN` above 64 is
  discarded.
- `CRC`: CRC-16/CCITT-FALSE (also called CRC-16/IBM-3740): polynomial
  0x1021, initial value 0xFFFF, no reflection, no final XOR. Check value
  for the ASCII string "123456789": 0x29B1. The CRC covers `ADDR` up to
  the last DATA byte (not `SOF`).
- Multi-byte fields are little endian. Signed fields are two's complement.

Reply DATA always starts with a result byte (section 3); the reply
payload follows it. So the reply `LEN` is 1 + payload length.

Example frames (also in `tests/test_main.c`):

| Frame | Bytes |
|---|---|
| PING, seq 0 | `A5 01 00 00 00 74 F2` |
| GET_STATUS, seq 0x17 | `A5 01 02 17 00 F0 06` |
| SET_BAND 4, seq 0x18 | `A5 01 10 18 01 04 8D 39` |
| SET_POWER_LIMIT 10000 mW, seq 0x19 | `A5 01 11 19 02 10 27 FD 34` |
| reply to PING: result OK | `A5 01 80 00 01 00 54 55` |

### 2.1 Timing

- Inside a frame, the gap between two bytes must be less than 1 ms. The
  PA discards a partial frame after a gap of more than 2-3 ms and looks
  for the next `SOF`. After an error, the master waits at least 5 ms
  before the next request.
- The master releases the bus (DE low) within 20 us after the stop bit of
  its last byte.
- The PA replies 0.05-5 ms after the last request byte. Exceptions:
  `CAL_SAVE` (flash page erase) up to 60 ms; `SET_BAND` up to 10 ms.
  Master time-out: 20 ms, 150 ms for `CAL_SAVE`.
- One request at a time. The master sends the next request only after
  the reply or after the time-out.
- No reply: wrong address, CRC error, `LEN` error, or a frame with bit 7
  of `CMD` set. A request with an unknown `CMD` gets a reply with
  `BAD_CMD`.

## 3. Result codes

| Code | Name | Meaning |
|---|---|---|
| 0 | OK | done |
| 1 | BAD_CMD | unknown command |
| 2 | BAD_LEN | wrong `LEN` for the command |
| 3 | BAD_ARG | value out of range |
| 4 | BUSY_TX | refused: PTT active or `PA_TX_EN` high (fresh read of the expander) |
| 5 | NOT_READY | refused: self-test not passed, over-temperature, or a soft fault still present |
| 6 | IO_ERR | I2C expander error |
| 7 | FLASH_ERR | flash erase or write failed |

## 4. Commands

| CMD | Name | Request DATA | Reply payload (after the result byte) |
|---|---|---|---|
| 0x00 | PING | - | - |
| 0x01 | GET_VERSION | - | 22 bytes, 4.1 |
| 0x02 | GET_STATUS | - | 19 bytes, 4.2 |
| 0x03 | GET_TELEMETRY | - | 47 bytes, 4.3 |
| 0x10 | SET_BAND | u8 band code 0-7 | u8 code in the expander, u8 code at the relays (0xFF = not known) |
| 0x11 | SET_POWER_LIMIT | u16 mW (host limit; 65535 = no host limit) | - |
| 0x12 | SET_IDQ | u16 mA per device, 0-1550 | - |
| 0x13 | FAULT_RESET | - | - |
| 0x14 | CLEAR_WARNINGS | - | - |
| 0x15 | SET_FAN | u16 mV mean fan voltage, 0 = automatic (test) | - |
| 0x20 | CAL_GET | u8 parameter ID | u8 ID, i32 value |
| 0x21 | CAL_SET | u8 ID, i32 value | - |
| 0x22 | CAL_SAVE | - | - |
| 0x23 | CAL_DEFAULTS | - | - |
| 0x30 | REBOOT | - | - (the PA resets after the reply) |

Rules:
- `SET_BAND`: accepted only with PTT off and `PA_TX_EN` low, else
  `BUSY_TX` and no change. Band codes (74HC237 output, `pinmap.h`
  `BAND_NAMES`): 0 = no filter (the hardware holds the bias off),
  1 = 160 m, 2 = 80 m, 3 = 60-40 m, 4 = 30-20 m, 5 = 17-15 m,
  6 = 12-10 m, 7 = 6 m. The relays need 10 ms after a change (status flag
  `band settling`). If PTT comes on during the write, the reply is
  `BUSY_TX` and the relay code is "not known" (0xFF) until PTT off: the
  power limit is 0 in this state. The master must drop PTT then.
  Rule for the master: send `SET_BAND`, wait for `OK`, wait 10 ms, then
  PTT. The 74HC237 latches the code while `PA_TX_EN` is high, so a band
  change during transmit cannot move a relay (hardware).
- `SET_IDQ`: the setpoint per device. The design value is 1.50 A; 1.55 A
  is the firmware maximum (hardware limit low corner 1.57 A). The
  firmware lowers it above 46 C (derating). It is RAM only; the start
  value comes from parameter `IDQ_MA`.
- `FAULT_RESET`: PTT must be off (`BUSY_TX`), the heat sink below
  `T_REARM` and no soft fault present (`NOT_READY`). It clears the trip
  history, the trip penalty and a lockout, then re-arms (`PA_MCU_EN` low
  5 ms, then high).
- `CAL_SET`, `CAL_SAVE`, `CAL_DEFAULTS`, `REBOOT`: only with PTT off
  (`BUSY_TX`). `CAL_SET` takes effect at once (RAM). `CAL_SAVE` writes all
  parameters to the last flash page. A `CAL_SET` that breaks a table order
  (section 6) gets `BAD_ARG`: change table points in an order that keeps
  each table ascending (for an increase: last point first).

### 4.1 GET_VERSION payload

| Offset | Type | Field |
|---|---|---|
| 0 | u8 | firmware major |
| 1 | u8 | firmware minor |
| 2 | u8 | firmware patch |
| 3 | u8 | protocol version (1) |
| 4 | u32 | build ID (git commit, first 8 hex digits) |
| 8 | u8[12] | STM32 unique ID |
| 20 | u8 | calibration source: 0 defaults, 1 flash |
| 21 | u8 | number of calibration parameters |

### 4.2 GET_STATUS payload (poll it during transmit, every 20 ms or less)

| Offset | Type | Field |
|---|---|---|
| 0 | u8 | PA state (4.4) |
| 1 | u8 | expander pins (4.5) |
| 2 | u8 | flags: bit 0 `PA_MCU_EN`, bit 1 pins valid, bit 2 band settling, bit 3 band known, bit 4 self-test passed |
| 3 | u8 | band code in the expander |
| 4 | u8 | band code at the relays (0xFF = not known) |
| 5 | u16 | forward power limit, mW (4.6) |
| 7 | u16 | limit reasons (4.6) |
| 9 | u16 | forward power, mW |
| 11 | u16 | reflected power, mW |
| 13 | u16 | reflection coefficient x 1000 (last valid value of the band when the forward power is below `FWD_MIN_MW`) |
| 15 | u16 | fault word (4.7) |
| 17 | u16 | warnings (4.8) |

### 4.3 GET_TELEMETRY payload

| Offset | Type | Field |
|---|---|---|
| 0 | u16 | PA_VIN, mV |
| 2 | u16 | drain current device 1, mA |
| 4 | u16 | drain current device 2, mA |
| 6 | i16 | heat-sink temperature (NTC), 0.1 C |
| 8 | i16 | board temperature (TMP102), 0.1 C; -32768 = no reading |
| 10 | i16 | MCU temperature, 0.1 C |
| 12 | u16 | VDDA (PA_3V3), mV |
| 14 | u16 | forward power, mW |
| 16 | u16 | reflected power, mW |
| 18 | u16 | reflection coefficient x 1000 |
| 20 | u16 | forward detector above zero, mV |
| 22 | u16 | reflected detector above zero, mV |
| 24 | u16 | bias PWM compare value (of 4096) |
| 26 | u16 | Idq setpoint in use (after derating), mA |
| 28 | u32 | bias trim, 1e-6 (1000000 = none) |
| 32 | u16 | fan PWM duty, 1/1000 |
| 34 | u16 | hardware trips since reset |
| 36 | u16 | cause bits of the last trip (4.7) |
| 38 | u16 | self-test failure bits (4.9) |
| 40 | u8 | reset cause: bit 0 power, 1 pin, 2 software, 3 watchdog, 4 other |
| 41 | u32 | time since reset, s |
| 45 | u16 | frames with a CRC error |

### 4.4 PA state

| Value | State | `PA_MCU_EN` | Meaning |
|---|---|---|---|
| 0 | SELFTEST | low | after reset, until the self-test passes |
| 1 | ARMED | high | ready to transmit |
| 2 | TRIPPED | high | hardware fault latch set; waiting for the re-arm rule (4.7) |
| 3 | REARM_LOW | low | 5 ms pulse that clears the latch |
| 4 | REARM_CHECK | high | 20 ms check that the latch stays clear |
| 5 | SOFT_OFF | low | soft fault (firmware condition) |
| 6 | LOCKOUT | low | needs `FAULT_RESET` |

With `PA_MCU_EN` low, the interlock loop 7-8 is open: the main board PTT
driver is off (hardware). In TRIPPED the loop is also open (fault latch).

### 4.5 Expander pins (TCA9534 input port)

| Bit | Net | Meaning |
|---|---|---|
| 0-2 | PA_BAND_A/B/C | band code bits 0-2 (outputs, read back) |
| 3 | PA_PTT_ACT | PTT active |
| 4 | PA_INTLK_OK | interlock relay closed |
| 5 | PA_FAULT | fault latch set (with `PA_MCU_EN` low: a trip comparator is active now) |
| 6 | PA_BIAS_EN | bias enabled (5.8 ms after `PA_TX_EN`, drain power good, band not 0) |
| 7 | PA_TX_EN | hardware transmit enable |

### 4.6 Power limit and limit reasons

The PA board has no drive control. The main board must keep the forward
power at or below the limit in the latest STATUS. The PA computes the
limit every 10 ms:

- band maximum `PMAX_Bn` (15 W default), reduced by the sum of
  - PA_VIN table: 0 dB at 14.0 V, -1 dB at 15 V, -2 dB at 16 V
    (DECISIONS.md 6.2, start values; the drain over-voltage trip is at
    29.2 V and the drain peak is PA_VIN plus the RF swing),
  - reflection table: 0 / -0.5 / -1.6 / -3.0 / -4.4 / -10 dB at
    |G| = 0 / 0.1 / 0.2 / 0.333 (VSWR 2) / 0.5 (VSWR 3) / 1,
  - trip penalty: -3 dB for 60 s after a reflected-power or drain
    over-voltage trip;
- then the minimum with the class A limit PMAX x (Idq / 1.35 A)^2, and
  the host limit;
- 0 when the PA is not ARMED, for band code 0 or a band not known, and
  at or above 51.5 C on the heat sink.

Reason bits: 0 host, 1 band maximum below 15 W, 2 PA_VIN, 3 reflection,
4 trip penalty, 5 class A limit (Idq), 6 temperature stop, 7 no band,
8 PA not armed.

Backstop: if the forward power stays more than 1 dB above the limit
(and above `FWD_MIN_MW`) for 100 ms during transmit, the PA sets the soft
fault OVERDRIVE (`PA_MCU_EN` low: transmit stops). The master has 100 ms
to follow a lower limit.

The reflection coefficient comes from the two detectors during transmit
(forward power above `FWD_MIN_MW`, 0.3 W). The PA holds the highest value
per band and lets it fall slowly (time constant about 200 ms), so a start
at low drive gives a valid value before full power.

### 4.7 Fault word

| Bit | Name | Meaning |
|---|---|---|
| 0 | HW_TRIP | hardware latch was set (TRIPPED, re-arm, or lockout after a trip) |
| 1 | C_REFL | cause: reflected power (detector peak at the trip level) |
| 2 | C_OC1 | cause: device 1 over-current (lockout) |
| 3 | C_OC2 | cause: device 2 over-current (lockout) |
| 4 | C_OT | cause: heat sink at 52.5 C |
| 5 | C_NTC_OPEN | cause: open heat-sink NTC (lockout) |
| 6 | C_OVP_OR_UNKNOWN | no measured value explains the trip: drain over-voltage (no ADC input) or other |
| 7 | LOCKOUT | `FAULT_RESET` needed |
| 8 | S_VIN_HIGH | PA_VIN above `VIN_MAX_MV` (15.5 V) for 20 ms |
| 9 | S_VIN_LOW | PA_VIN below `VIN_MIN_MV` (10.5 V) for 20 ms |
| 10 | S_IO | expander not readable (3 reads) |
| 11 | S_OVERDRIVE | forward power above the limit (4.6) |
| 12 | S_IDLE_CURRENT | drain current above 0.2 A without `PA_TX_EN` for 50 ms (lockout) |
| 13 | S_SELFTEST | self-test not passed |
| 14 | S_WDG_REPEAT | three watchdog resets in a row (lockout) |

The cause bits are a best estimate: the MCU sees only `PA_FAULT`, not
the comparator that tripped. It uses the ADC peaks of the last 16 ms
before it saw the latch.

Re-arm rule after a hardware trip:
- reflected power, over-voltage or unknown: automatic, when PTT has been
  off for 200 ms. Three trips within 60 s give LOCKOUT.
- over-temperature: automatic, when PTT is off and the heat sink is below
  45 C.
- over-current, open NTC: LOCKOUT.
- The re-arm never happens while PTT is active.

Soft faults (bits 8-11) set `PA_MCU_EN` low while present; the PA re-arms
500 ms after the condition with PTT off for 200 ms.

### 4.8 Warnings (sticky until CLEAR_WARNINGS)

Bit 0 interlock relay did not close, 1 bias needs more than 97 % PWM,
2 bias trim at its +-10 % limit, 3 bias servo not in regulation (mean
current more than 30 % off), 4 device currents differ by more than 25 %,
5 band race (4, SET_BAND), 6 band pins did not read back, 7 TMP102 no
answer, 8 calibration defaults in use (no valid flash record), 9 last
reset by the watchdog, 10 over-temperature derating active, 11 PTT active
at the self-test, 12 fan override active, 13 VDDA outside 3.135-3.465 V.

### 4.9 Self-test bits

Bit 0 expander, 1 `PA_TX_EN` or `PA_BIAS_EN` high with `PA_MCU_EN` low,
2 a trip comparator active, 3 PA_VIN out of range, 4 heat sink open or
above 45 C, 5 drain current without bias, 6 VDDA, 7 interlock contact
closed with the coil off, 8 PTT active (wait, not a failure), 9 no
detector zero reading yet. The PA repeats the self-test every 100 ms
until it passes.

## 5. Master sequence for a transmission

1. `GET_STATUS`: state ARMED, flag "band known", band as wanted.
   Otherwise `SET_BAND` (PTT off), then wait 10 ms.
2. PTT on (hardware, pair 3-6). Apply RF drive not earlier than 10 ms
   after PTT (firmware/NOTES.md 2.4).
3. During transmit: `GET_STATUS` every 20 ms or less. Keep the forward
   power at or below the limit. A state other than ARMED or an open
   interlock loop: remove the drive and PTT.
4. Remove the RF drive, then PTT off.

The PA works without RS-485 traffic: the hardware gate and the trips do
not need the master. Only the power limit needs the master.

## 6. Calibration parameters

`CAL_GET` / `CAL_SET` with the ID below; units in the name: `_MA` mA,
`_MV` mV, `_PPM` 1e-6, `_C10` 0.1 C, `_DB10` 0.1 dB, `_PM` 1/1000, `_MW`
mW, `_S` s. Ranges and defaults: `src/cal.h` (`CAL_LIST`). IDs are stable;
new parameters come only at the end.

| ID | Name | Default | Note |
|---|---|---|---|
| 0-3 | ISNS1_OFS_MA, ISNS1_GAIN_PPM, ISNS2_OFS_MA, ISNS2_GAIN_PPM | 0, 1000000 | INA240A1, 0.4 V/A |
| 4-5 | VIN_OFS_MV, VIN_GAIN_PPM | 0, 1000000 | divider 100 k / 12 k |
| 6-9 | NTC_BETA, NTC_R25_OHM, NTC_RLOW_OHM, NTC_OFS_C10 | 4250, 100000, 15000, 0 | heat-sink NTC |
| 10-17 | DET_X0..X7 | 0 20 80 200 400 800 1600 3200 | detector mV above zero, ascending |
| 18-25 | DET_Y0..Y7 | 0 150 250 380 500 700 1100 1900 | coupler amplifier peak mV (ESTIMATE) |
| 26-32 | FWD_SCALE_B1..B7 | 62500 | V+ per amplifier mV x 1000 |
| 33-39 | REFL_SCALE_B1..B7 | 31250 (B7 38000) | V- per amplifier mV x 1000 |
| 40-46 | PMAX_B1_MW..PMAX_B7_MW | 15000 | band maximum |
| 47-50 | VIN_DR_X0..X3_MV | 14000 15000 16000 17000 | ascending |
| 51-54 | VIN_DR_Y0..Y3_DB10 | 0 -10 -20 -30 | <= 0, not increasing |
| 55-60 | VSWR_DR_X0..X5_PM | 0 100 200 333 500 1000 | ascending |
| 61-66 | VSWR_DR_Y0..Y5_DB10 | 0 -5 -16 -30 -44 -100 | <= 0, not increasing |
| 67 | IDQ_MA | 1500 | max 1550 |
| 68 | IDQ_FULL_MA | 1350 | class A full-power Idq |
| 69 | IDQ_DERATE_MIN_MA | 900 | Idq at T_DERATE_END |
| 70-73 | T_DERATE_START_C10, T_DERATE_END_C10, T_STOP_C10, T_REARM_C10 | 460, 510, 515, 450 | hardware trip 525 |
| 74-78 | FAN_T_ON_C10, FAN_T_FULL_C10, FAN_MIN_MV, FAN_MAX_MV, FAN_TX_MIN_MV | 350, 450, 6000, 12000, 9000 | FAN_MAX_MV max 12000 (15 V rule) |
| 79-80 | BIAS_DIV_PPM, BIAS_TRIM_PPM | 199601, 1000000 | setpoint divider, start trim |
| 81-82 | VIN_MIN_MV, VIN_MAX_MV | 10500, 15500 | soft fault window |
| 83-84 | OVERDRIVE_DB10, OVERDRIVE_MS | 10, 100 | backstop |
| 85-88 | TRIP_PENALTY_DB10, TRIP_PENALTY_S, TRIP_MAX_COUNT, TRIP_WINDOW_S | 30, 60, 3, 60 | |
| 89 | REFL_TRIP_MV | 302 | reflected detector at the hardware trip (cause estimate) |
| 90 | RS485_ADDR | 1 | |
| 91 | FWD_MIN_MW | 300 | minimum forward power for the reflection value |

Flash record (last 2 KB page, 0x0800F800): word 0 magic 0x31415058, word
1 layout (1) | parameter count << 16, then the parameters, then CRC-32
(IEEE) over the words before it. A record with fewer parameters (older
firmware) loads them; the others keep their defaults.
