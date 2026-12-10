/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * Events on the interrupt endpoint 0x82 (PROTOCOL.md 12.3).
 */
#ifndef XQFW_EVENTS_H
#define XQFW_EVENTS_H

#include "xqfw.h"

#define XQ_EVENT_QUEUE  8

void events_init(void);
void events_push(uint8_t type, uint8_t code, uint32_t value);
void events_poll(void);                 /* application thread, every 10 ms */
uint32_t events_lost(void);

#endif
