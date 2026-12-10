/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * Transmit safety in the FX3 (PROTOCOL.md 10). The FPGA has its own copy
 * of these rules; this module gives the second, independent path:
 * TX PERMIT (GPIO27) is high only while the host is armed and its
 * heartbeat is fresh, and goes low at once on any USB loss.
 */
#ifndef XQFW_PTT_H
#define XQFW_PTT_H

#include "xqfw.h"

void ptt_init(void);

/* Vendor requests (application thread). Return XQ_ERR_* codes. */
uint16_t ptt_arm(uint16_t key, uint16_t timeout_ms);   /* key 0 = disarm */
uint16_t ptt_heartbeat(uint16_t seq);
uint16_t ptt_request(CyBool_t on);

/* Transmitter off and disarmed, for any reason (application thread). */
void ptt_force_off(uint8_t reason);

/* Callback contexts (USB driver thread, timer thread): drop TX PERMIT now,
 * the application thread then finishes the off sequence. */
void ptt_usb_lost(void);

/* Application thread: finish after the heartbeat timer expired. */
void ptt_handle_heartbeat_expired(void);

/* events.c saw TX_ON fall in PTT_STATUS without a host request. */
void ptt_fpga_dropped(uint8_t reason, uint32_t ptt_status);

CyBool_t ptt_armed(void);
CyBool_t ptt_requested(void);
uint8_t ptt_last_reason(void);
uint32_t ptt_heartbeat_age_ms(void);

#endif
