/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * RS-485 frame layer (PROTOCOL.md). Pure logic, no hardware access.
 *
 *   SOF 0xA5 | ADDR | CMD | SEQ | LEN | DATA[LEN] | CRC16 (low byte first)
 *
 * The CRC (CRC-16/CCITT-FALSE) covers ADDR to the last DATA byte. A gap
 * longer than PROTO_GAP_MS between two bytes of one frame resets the
 * receiver (resynchronisation on the next SOF).
 */
#ifndef PROTO_H
#define PROTO_H
#include <stdbool.h>
#include <stdint.h>

#define PROTO_SOF          0xA5u
#define PROTO_MAX_DATA     64u
#define PROTO_OVERHEAD     7u                    /* SOF ADDR CMD SEQ LEN CRC CRC */
#define PROTO_MAX_FRAME    (PROTO_MAX_DATA + PROTO_OVERHEAD)
#define PROTO_GAP_MS       3u                    /* > 2 ms (1 ms timer resolution) */
#define PROTO_RESP_FLAG    0x80u

struct proto_frame {
    uint8_t addr;
    uint8_t cmd;
    uint8_t seq;
    uint8_t len;
    uint8_t data[PROTO_MAX_DATA];
};

enum proto_rx_result {
    PROTO_RX_NONE = 0,      /* byte taken, no frame yet */
    PROTO_RX_FRAME,         /* complete frame with a correct CRC in rx->frame */
    PROTO_RX_ERR_CRC,       /* complete frame, CRC wrong: discarded */
    PROTO_RX_ERR_LEN,       /* LEN above PROTO_MAX_DATA: discarded */
};

struct proto_rx {
    uint8_t state;
    uint8_t idx;
    uint16_t crc;
    uint16_t rx_crc;
    uint32_t last_ms;
    struct proto_frame frame;
    /* counters (telemetry) */
    uint16_t n_ok;
    uint16_t n_crc;
    uint16_t n_len;
    uint16_t n_gap;
};

void proto_rx_init(struct proto_rx *rx);
enum proto_rx_result proto_rx_byte(struct proto_rx *rx, uint8_t b, uint32_t now_ms);

/* Encode a frame into out (at least PROTO_MAX_FRAME bytes). Returns the
 * frame length, 0 when len > PROTO_MAX_DATA. */
unsigned proto_build(uint8_t *out, uint8_t addr, uint8_t cmd, uint8_t seq,
                     const uint8_t *data, uint8_t len);

/* Little-endian helpers for payloads. */
static inline void put_u16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static inline void put_u32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24);
}
static inline uint16_t get_u16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static inline uint32_t get_u32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

#endif
