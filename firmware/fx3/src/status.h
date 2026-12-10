/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * GET_INFO and status structures (PROTOCOL.md 7.2).
 */
#ifndef XQFW_STATUS_H
#define XQFW_STATUS_H

#include "xqfw.h"

void status_fill_info(xq_info_t *info);
void status_fill(xq_status_t *st);

#endif
