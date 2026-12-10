/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * DMA channels (PROTOCOL.md 3 and 4.1).
 *   RX    AUTO        PIB socket 0 -> UIB consumer (EP 0x81)
 *   TX    AUTO        UIB producer (EP 0x01) -> PIB socket 1
 *   CMD   MANUAL_OUT  CPU -> PIB socket 2
 *   RSP   MANUAL_IN   PIB socket 3 -> CPU
 *   EVT   MANUAL_OUT  CPU -> UIB consumer (EP 0x82)
 */
#ifndef XQFW_DMA_H
#define XQFW_DMA_H

#include "xqfw.h"

#define XQ_DMA_STREAM_BUFS      4
#define XQ_DMA_CMD_BYTES        1024
#define XQ_DMA_CMD_BUFS         2
#define XQ_DMA_EVT_BYTES        64      /* one 16-byte event per buffer */
#define XQ_DMA_EVT_BUFS         2

extern CyU3PDmaChannel dma_cmd;
extern CyU3PDmaChannel dma_rsp;
extern CyU3PDmaChannel dma_evt;

/* Command channels: create when the GPIF II starts, destroy when it
 * stops (FPGA reconfiguration). */
CyU3PReturnStatus_t dma_cmd_create(void);
void dma_cmd_destroy(void);

/* Stream and event channels and endpoints: create at SET_CONFIGURATION
 * (the burst length depends on the USB speed), destroy at reset. */
CyU3PReturnStatus_t dma_usb_create(CyU3PUSBSpeed_t speed);
void dma_usb_destroy(void);
CyBool_t dma_usb_ready(void);

/* Stream control: reset the channel and the endpoint, then start an
 * infinite transfer. */
CyU3PReturnStatus_t dma_stream_start(CyBool_t rx, CyBool_t tx);
void dma_stream_stop(CyBool_t rx, CyBool_t tx);

/* Clear-halt from the host on a stream endpoint. */
void dma_endpoint_clear_halt(uint8_t ep);

#endif
