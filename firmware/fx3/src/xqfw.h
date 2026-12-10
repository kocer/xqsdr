/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * xqsdr FX3 firmware: common definitions.
 * Protocol: PROTOCOL.md (repository root), constants in
 * software/include/xqsdr_protocol.h.
 */
#ifndef XQFW_H
#define XQFW_H

#include "cyu3types.h"
#include "cyu3system.h"
#include "cyu3os.h"
#include "cyu3error.h"
#include "cyu3dma.h"
#include "cyu3usb.h"
#include "cyu3usbconst.h"
#include "cyu3gpio.h"
#include "cyu3spi.h"
#include "cyu3i2c.h"
#include "cyu3pib.h"
#include "cyu3gpif.h"

#include "xqsdr_protocol.h"

/* ------------------------------------------------------------ version */
/* GET_INFO fw_version: major 4 bits, minor 4 bits, patch 8 bits. */
#define XQFW_VERSION        0x0100      /* 0.1.0 */
#define XQFW_BCD_DEVICE     0x0010      /* bcdDevice for 0.1.0 */
#ifndef XQFW_BUILD
#define XQFW_BUILD          0x00000000  /* the Makefile sets the git commit */
#endif

/* Microsoft OS 2.0 vendor code. It must not be a request code of
 * PROTOCOL.md 7.1. Not yet in xqsdr_protocol.h (open item, README). */
#define XQFW_MS_VENDOR_CODE XQ_REQ_MS_OS20

/* --------------------------------------------- FX3 GPIO (sheet 10) */
#define XQ_GPIO_FPGA_RESET_N    26  /* CTL9, out, low = FPGA user logic reset */
#define XQ_GPIO_TX_PERMIT       27  /* CTL10 (FX3_FPGA_MODE), out, high = TX permitted */
#define XQ_GPIO_FPGA_PROGRAMN   50  /* out, drive low only (pull-up on sheet 09) */
#define XQ_GPIO_FPGA_INITN      51  /* in */
#define XQ_GPIO_FPGA_DONE       52  /* in */
#define XQ_GPIO_FPGA_SN         57  /* out, slave SPI chip select, idle high */

/* ------------------------------------------------- application events */
#define XQ_EVT_SETUP        (1u << 0)   /* vendor request waiting */
#define XQ_EVT_SETCONF      (1u << 1)   /* SET_CONFIGURATION 1 */
#define XQ_EVT_USB_LOST     (1u << 2)   /* reset, suspend, disconnect, SETCONF 0 */
#define XQ_EVT_HB_EXPIRED   (1u << 3)   /* heartbeat timer expired */
#define XQ_EVT_ALL          0x0F

extern CyU3PEvent xq_app_event;

/* ------------------------------------------------------ shared state */
typedef struct {
    CyBool_t fpga_done;         /* FPGA configured, GPIF running */
    uint8_t  fpga_source;       /* 0 none, 1 slot 0, 2 slot 1, 3 host */
    CyBool_t gpif_running;
    CyBool_t rx_streaming;
    CyBool_t tx_streaming;
    CyBool_t configured;        /* USB configuration 1 set */
    CyBool_t flash_ok;
    CyBool_t loading;           /* FPGA_LOAD in progress */
    uint16_t last_error;
    uint8_t  last_request;
    char     serial[16];        /* hex of the flash unique ID */
} xq_state_t;

extern xq_state_t xq;

/* Set last_error and the request code (PROTOCOL.md 12.1). */
static inline void xq_set_error(uint16_t err, uint8_t req)
{
    xq.last_error = err;
    xq.last_request = req;
}

/* main.c */
void xq_gpif_start(void);
void xq_gpif_stop(void);
void xq_fpga_logic_reset(void);
void xq_fatal(const char *where, CyU3PReturnStatus_t st);

/* usb.c */
void xq_usb_init(void);
void xq_usb_handle_setconf(void);
void xq_usb_handle_lost(void);
void usb_run_pending_setup(void);      /* deferred vendor request */

/* vendor.c: runs in the application thread */
void xq_vendor_handle(uint32_t setupdat0, uint32_t setupdat1);


/* crc32 (fpga_cfg.c) */
uint32_t xq_crc32_update(uint32_t crc, const uint8_t *p, uint32_t n);

#endif /* XQFW_H */
