/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only */
#ifndef CRC_H
#define CRC_H
#include <stddef.h>
#include <stdint.h>

/* CRC-16/CCITT-FALSE (also CRC-16/IBM-3740): poly 0x1021, init 0xFFFF,
 * no reflection, no final XOR. Check value ("123456789"): 0x29B1.
 * Start with crc = CRC16_INIT. */
#define CRC16_INIT 0xFFFFu
uint16_t crc16_ccitt(uint16_t crc, const uint8_t *p, size_t n);

/* CRC-32 (IEEE 802.3, reflected, init and final XOR 0xFFFFFFFF).
 * Check value: 0xCBF43926. */
uint32_t crc32_ieee(const uint8_t *p, size_t n);

#endif
