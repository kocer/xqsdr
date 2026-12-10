/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * Band select through the TCA9534 (sheets 05 and 07). Pure logic; the
 * expander access is through the callbacks in struct band_io.
 *
 * Hardware: TCA9534 P0-P2 -> 74HC237 A0-A2 (latched while PA_TX_EN is
 * high) -> TPL7407LA -> G6S relays. Code 0 = no filter (bias held off).
 *
 * Rules:
 *  1. A change is accepted only with PA_PTT_ACT and PA_TX_EN low (fresh
 *     read of the expander). Otherwise BAND_BUSY_TX, no write.
 *  2. After the write the inputs are read again. If PTT came on in the
 *     meantime, the code that the 74HC237 latched is not known (old or
 *     new): BAND_RACE, the band is "not known" until PTT off (power
 *     limit 0), and the reply is BAND_BUSY_TX.
 *  3. The pins P0-P2 must read back the written code; otherwise
 *     BAND_IO_ERR (expander reset or fault). band_tick() writes the code
 *     again when PTT is off.
 *  4. The relays need BAND_SETTLE_MS after a change (G6S operate 4 ms).
 *     The hardware bias delay (5.8 ms after PA_TX_EN) covers a PTT within
 *     this time; the settle flag is for the status only.
 */
#ifndef BAND_H
#define BAND_H
#include <stdbool.h>
#include <stdint.h>

#define BAND_SETTLE_MS 10u
#define BAND_UNKNOWN   0xFFu

enum band_result {
    BAND_OK = 0,
    BAND_BADARG,
    BAND_BUSY_TX,
    BAND_IO_ERR,
};

struct band_io {
    /* read the input port register (all 8 pins) */
    bool (*read_in)(void *ctx, uint8_t *pins);
    /* write the output register and the configuration register */
    bool (*write_out)(void *ctx, uint8_t out);
    void *ctx;
};

struct band {
    uint8_t code;          /* code in the expander output register (wanted) */
    uint8_t latched;       /* code at the relays (BAND_UNKNOWN after a race) */
    bool race;
    bool io_err;
    bool settling;
    bool tx_prev;
    uint32_t changed_ms;
};

/* Bit helpers (TCA9534 port bits from pinmap.h) */
uint8_t band_code_to_pins(uint8_t code);
uint8_t band_pins_to_code(uint8_t pins);
bool band_pins_tx(uint8_t pins);      /* PA_PTT_ACT or PA_TX_EN high */

void band_init(struct band *b);
enum band_result band_set(struct band *b, const struct band_io *io, uint8_t code, uint32_t now);
/* Call with each fresh input read (pins_valid false when the read failed). */
void band_tick(struct band *b, const struct band_io *io, bool pins_valid, uint8_t pins, uint32_t now);

#endif
