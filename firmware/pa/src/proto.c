/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only */
#include "proto.h"
#include "crc.h"
#include <string.h>

enum { S_SOF, S_ADDR, S_CMD, S_SEQ, S_LEN, S_DATA, S_CRC_LO, S_CRC_HI };

void proto_rx_init(struct proto_rx *rx)
{
    memset(rx, 0, sizeof *rx);
    rx->state = S_SOF;
}

enum proto_rx_result proto_rx_byte(struct proto_rx *rx, uint8_t b, uint32_t now_ms)
{
    if (rx->state != S_SOF && (uint32_t)(now_ms - rx->last_ms) > PROTO_GAP_MS) {
        rx->state = S_SOF;          /* gap inside a frame: start again */
        rx->n_gap++;
    }
    rx->last_ms = now_ms;

    switch (rx->state) {
    case S_SOF:
        if (b == PROTO_SOF) {
            rx->crc = CRC16_INIT;
            rx->state = S_ADDR;
        }
        return PROTO_RX_NONE;
    case S_ADDR:
        rx->frame.addr = b;
        break;
    case S_CMD:
        rx->frame.cmd = b;
        break;
    case S_SEQ:
        rx->frame.seq = b;
        break;
    case S_LEN:
        if (b > PROTO_MAX_DATA) {
            rx->state = S_SOF;
            rx->n_len++;
            return PROTO_RX_ERR_LEN;
        }
        rx->frame.len = b;
        rx->idx = 0;
        rx->crc = crc16_ccitt(rx->crc, &b, 1);
        rx->state = b ? S_DATA : S_CRC_LO;
        return PROTO_RX_NONE;
    case S_DATA:
        rx->frame.data[rx->idx++] = b;
        rx->crc = crc16_ccitt(rx->crc, &b, 1);
        if (rx->idx >= rx->frame.len)
            rx->state = S_CRC_LO;
        return PROTO_RX_NONE;
    case S_CRC_LO:
        rx->rx_crc = b;
        rx->state = S_CRC_HI;
        return PROTO_RX_NONE;
    case S_CRC_HI:
        rx->rx_crc |= (uint16_t)(b << 8);
        rx->state = S_SOF;
        if (rx->rx_crc != rx->crc) {
            rx->n_crc++;
            return PROTO_RX_ERR_CRC;
        }
        rx->n_ok++;
        return PROTO_RX_FRAME;
    default:
        rx->state = S_SOF;
        return PROTO_RX_NONE;
    }
    /* ADDR, CMD, SEQ */
    rx->crc = crc16_ccitt(rx->crc, &b, 1);
    rx->state++;
    return PROTO_RX_NONE;
}

unsigned proto_build(uint8_t *out, uint8_t addr, uint8_t cmd, uint8_t seq,
                     const uint8_t *data, uint8_t len)
{
    if (len > PROTO_MAX_DATA)
        return 0;
    out[0] = PROTO_SOF;
    out[1] = addr;
    out[2] = cmd;
    out[3] = seq;
    out[4] = len;
    if (len)
        memcpy(&out[5], data, len);
    uint16_t c = crc16_ccitt(CRC16_INIT, &out[1], 4u + len);
    out[5 + len] = (uint8_t)c;
    out[6 + len] = (uint8_t)(c >> 8);
    return PROTO_OVERHEAD + len;
}
