/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * USB descriptors (PROTOCOL.md 2 and 3).
 */
#ifndef XQFW_USB_DESC_H
#define XQFW_USB_DESC_H

#include "xqfw.h"

/* Give the descriptors to the USB driver (CyU3PUsbSetDesc). The serial
 * string uses xq.serial; call after flash_init. */
CyU3PReturnStatus_t usb_desc_register(void);

/* Microsoft OS 2.0 descriptor set (vendor request XQFW_MS_VENDOR_CODE,
 * wIndex 7). */
extern const uint8_t xq_ms_os20_set[];
extern const uint16_t xq_ms_os20_set_len;

#endif
