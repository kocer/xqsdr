/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only */
#include "band.h"
#include "pinmap.h"

uint8_t band_code_to_pins(uint8_t code)
{
    uint8_t p = 0;
    if (code & (1u << BANDCODE_BIT_BAND_A)) p |= 1u << TCA_BIT_BAND_A;
    if (code & (1u << BANDCODE_BIT_BAND_B)) p |= 1u << TCA_BIT_BAND_B;
    if (code & (1u << BANDCODE_BIT_BAND_C)) p |= 1u << TCA_BIT_BAND_C;
    return p;
}

uint8_t band_pins_to_code(uint8_t pins)
{
    uint8_t c = 0;
    if (pins & (1u << TCA_BIT_BAND_A)) c |= 1u << BANDCODE_BIT_BAND_A;
    if (pins & (1u << TCA_BIT_BAND_B)) c |= 1u << BANDCODE_BIT_BAND_B;
    if (pins & (1u << TCA_BIT_BAND_C)) c |= 1u << BANDCODE_BIT_BAND_C;
    return c;
}

bool band_pins_tx(uint8_t pins)
{
    return (pins & ((1u << TCA_BIT_PTT_ACT) | (1u << TCA_BIT_TX_EN))) != 0;
}

void band_init(struct band *b)
{
    /* power-up: expander pins are inputs, 100 k pull-downs = code 0 */
    b->code = 0;
    b->latched = 0;
    b->race = false;
    b->io_err = false;
    b->settling = false;
    b->tx_prev = false;
    b->changed_ms = 0;
}

static enum band_result write_code(struct band *b, const struct band_io *io, uint8_t code,
                                   uint32_t now)
{
    if (!io->write_out(io->ctx, band_code_to_pins(code))) {
        b->io_err = true;
        return BAND_IO_ERR;
    }
    uint8_t pins;
    if (!io->read_in(io->ctx, &pins)) {
        b->io_err = true;
        return BAND_IO_ERR;
    }
    if (b->code != code) {
        b->changed_ms = now;
        b->settling = true;
    }
    b->code = code;
    if (band_pins_tx(pins)) {
        /* PTT came on between the check and the write */
        b->race = true;
        b->latched = BAND_UNKNOWN;
        b->tx_prev = true;
        return BAND_BUSY_TX;
    }
    if (band_pins_to_code(pins) != code) {
        b->io_err = true;
        return BAND_IO_ERR;
    }
    b->io_err = false;
    b->latched = code;
    return BAND_OK;
}

enum band_result band_set(struct band *b, const struct band_io *io, uint8_t code, uint32_t now)
{
    if (code > 7)
        return BAND_BADARG;
    uint8_t pins;
    if (!io->read_in(io->ctx, &pins)) {
        b->io_err = true;
        return BAND_IO_ERR;
    }
    if (band_pins_tx(pins))
        return BAND_BUSY_TX;
    if (code == b->code && !b->io_err && band_pins_to_code(pins) == code)
        return BAND_OK;
    return write_code(b, io, code, now);
}

void band_tick(struct band *b, const struct band_io *io, bool valid, uint8_t pins, uint32_t now)
{
    if (b->settling && (uint32_t)(now - b->changed_ms) >= BAND_SETTLE_MS)
        b->settling = false;
    if (!valid)
        return;
    bool tx_en = (pins & (1u << TCA_BIT_TX_EN)) != 0;
    bool tx = band_pins_tx(pins);
    if (tx_en && !b->tx_prev && !b->race)
        b->latched = b->code;           /* the decoder latches at PA_TX_EN high */
    if (!tx_en) {
        b->latched = b->code;           /* transparent: the relays follow the code */
        b->race = false;
    }
    b->tx_prev = tx_en;
    /* expander lost its output state (reset): write again, only without PTT */
    if (!tx && band_pins_to_code(pins) != b->code)
        b->io_err = true;
    if (!tx && b->io_err)
        (void)write_code(b, io, b->code, now);
}
