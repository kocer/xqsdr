/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * DMA channels and endpoint configuration (PROTOCOL.md 3, 4.1).
 * Stream buffers: 16384 bytes = one stream packet. 4 RX + 4 TX buffers
 * use 128 KB of the 512 KB FX3 RAM.
 */
#include "dma.h"

CyU3PDmaChannel dma_cmd;
CyU3PDmaChannel dma_rsp;
CyU3PDmaChannel dma_evt;
static CyU3PDmaChannel dma_rx;
static CyU3PDmaChannel dma_tx;
static CyBool_t cmd_ok, usb_ok;

static CyU3PReturnStatus_t make(CyU3PDmaChannel *h, CyU3PDmaType_t type,
                                uint16_t size, uint16_t count,
                                CyU3PDmaSocketId_t prod, CyU3PDmaSocketId_t cons)
{
    CyU3PDmaChannelConfig_t c;
    CyU3PMemSet((uint8_t *)&c, 0, sizeof(c));
    c.size           = size;
    c.count          = count;
    c.prodSckId      = prod;
    c.consSckId      = cons;
    c.dmaMode        = CY_U3P_DMA_MODE_BYTE;
    c.notification   = 0;
    c.cb             = NULL;
    c.prodHeader     = 0;
    c.prodFooter     = 0;
    c.consHeader     = 0;
    c.prodAvailCount = 0;
    return CyU3PDmaChannelCreate(h, type, &c);
}

/* ------------------------------------------------------------ command */
CyU3PReturnStatus_t dma_cmd_create(void)
{
    CyU3PReturnStatus_t st;
    if (cmd_ok)
        return CY_U3P_SUCCESS;
    st = make(&dma_cmd, CY_U3P_DMA_TYPE_MANUAL_OUT, XQ_DMA_CMD_BYTES, XQ_DMA_CMD_BUFS,
              CY_U3P_CPU_SOCKET_PROD, CY_U3P_PIB_SOCKET_2);
    if (st != CY_U3P_SUCCESS)
        return st;
    st = make(&dma_rsp, CY_U3P_DMA_TYPE_MANUAL_IN, XQ_DMA_CMD_BYTES, XQ_DMA_CMD_BUFS,
              CY_U3P_PIB_SOCKET_3, CY_U3P_CPU_SOCKET_CONS);
    if (st != CY_U3P_SUCCESS) {
        CyU3PDmaChannelDestroy(&dma_cmd);
        return st;
    }
    CyU3PDmaChannelSetXfer(&dma_cmd, 0);
    CyU3PDmaChannelSetXfer(&dma_rsp, 0);
    cmd_ok = CyTrue;
    return CY_U3P_SUCCESS;
}

void dma_cmd_destroy(void)
{
    if (!cmd_ok)
        return;
    CyU3PDmaChannelDestroy(&dma_cmd);
    CyU3PDmaChannelDestroy(&dma_rsp);
    cmd_ok = CyFalse;
}

/* ---------------------------------------------------- USB endpoints */
static CyU3PReturnStatus_t ep_config(uint8_t ep, CyU3PUsbEpType_t type,
                                     uint16_t pkt, uint8_t burst)
{
    CyU3PEpConfig_t e;
    CyU3PMemSet((uint8_t *)&e, 0, sizeof(e));
    e.enable   = CyTrue;
    e.epType   = type;
    e.burstLen = burst;
    e.streams  = 0;
    e.pcktSize = pkt;
    return CyU3PSetEpConfig(ep, &e);
}

CyU3PReturnStatus_t dma_usb_create(CyU3PUSBSpeed_t speed)
{
    CyU3PReturnStatus_t st = CY_U3P_SUCCESS;
    uint16_t pkt;
    uint8_t burst;

    if (usb_ok)
        dma_usb_destroy();

    switch (speed) {
    case CY_U3P_SUPER_SPEED: pkt = 1024; burst = 16; break;
    case CY_U3P_HIGH_SPEED:  pkt = 512;  burst = 1;  break;
    default:                 pkt = 64;   burst = 1;  break;
    }

    st |= ep_config(XQ_EP_RX, CY_U3P_USB_EP_BULK, pkt, burst);
    st |= ep_config(XQ_EP_TX, CY_U3P_USB_EP_BULK, pkt, burst);
    st |= ep_config(XQ_EP_EVENT, CY_U3P_USB_EP_INTR, 64, 1);
    if (st != CY_U3P_SUCCESS)
        return st;

    /* The stream packet (16384 bytes) is the DMA buffer at every speed:
     * at High Speed one buffer is 32 USB packets. */
    st = make(&dma_rx, CY_U3P_DMA_TYPE_AUTO, XQ_PKT_BYTES, XQ_DMA_STREAM_BUFS,
              CY_U3P_PIB_SOCKET_0, CY_U3P_UIB_SOCKET_CONS_1);
    if (st != CY_U3P_SUCCESS)
        return st;
    st = make(&dma_tx, CY_U3P_DMA_TYPE_AUTO, XQ_PKT_BYTES, XQ_DMA_STREAM_BUFS,
              CY_U3P_UIB_SOCKET_PROD_1, CY_U3P_PIB_SOCKET_1);
    if (st != CY_U3P_SUCCESS) {
        CyU3PDmaChannelDestroy(&dma_rx);
        return st;
    }
    st = make(&dma_evt, CY_U3P_DMA_TYPE_MANUAL_OUT, XQ_DMA_EVT_BYTES, XQ_DMA_EVT_BUFS,
              CY_U3P_CPU_SOCKET_PROD, CY_U3P_UIB_SOCKET_CONS_2);
    if (st != CY_U3P_SUCCESS) {
        CyU3PDmaChannelDestroy(&dma_rx);
        CyU3PDmaChannelDestroy(&dma_tx);
        return st;
    }
    CyU3PDmaChannelSetXfer(&dma_evt, 0);
    /* The stream channels start only with STREAM_START. */
    usb_ok = CyTrue;
    return CY_U3P_SUCCESS;
}

void dma_usb_destroy(void)
{
    if (!usb_ok)
        return;
    CyU3PDmaChannelDestroy(&dma_rx);
    CyU3PDmaChannelDestroy(&dma_tx);
    CyU3PDmaChannelDestroy(&dma_evt);
    CyU3PUsbFlushEp(XQ_EP_RX);
    CyU3PUsbFlushEp(XQ_EP_TX);
    CyU3PUsbFlushEp(XQ_EP_EVENT);
    usb_ok = CyFalse;
    xq.rx_streaming = CyFalse;
    xq.tx_streaming = CyFalse;
}

CyBool_t dma_usb_ready(void)
{
    return usb_ok;
}

/* ------------------------------------------------------------ stream */
CyU3PReturnStatus_t dma_stream_start(CyBool_t rx, CyBool_t tx)
{
    CyU3PReturnStatus_t st = CY_U3P_SUCCESS;
    if (!usb_ok)
        return CY_U3P_ERROR_NOT_CONFIGURED;
    if (rx && !xq.rx_streaming) {
        CyU3PDmaChannelReset(&dma_rx);
        CyU3PUsbFlushEp(XQ_EP_RX);
        st |= CyU3PDmaChannelSetXfer(&dma_rx, 0);    /* 0 = infinite */
        if (st == CY_U3P_SUCCESS)
            xq.rx_streaming = CyTrue;
    }
    if (tx && !xq.tx_streaming) {
        CyU3PDmaChannelReset(&dma_tx);
        CyU3PUsbFlushEp(XQ_EP_TX);
        st |= CyU3PDmaChannelSetXfer(&dma_tx, 0);
        if (st == CY_U3P_SUCCESS)
            xq.tx_streaming = CyTrue;
    }
    return st;
}

void dma_stream_stop(CyBool_t rx, CyBool_t tx)
{
    if (!usb_ok)
        return;
    if (rx && xq.rx_streaming) {
        CyU3PDmaChannelReset(&dma_rx);
        CyU3PUsbFlushEp(XQ_EP_RX);
        xq.rx_streaming = CyFalse;
    }
    if (tx && xq.tx_streaming) {
        CyU3PDmaChannelReset(&dma_tx);
        CyU3PUsbFlushEp(XQ_EP_TX);
        xq.tx_streaming = CyFalse;
    }
}

void dma_endpoint_clear_halt(uint8_t ep)
{
    if (!usb_ok)
        return;
    /* CHECK: SDK order for clear-halt on an AUTO channel endpoint:
     * reset channel, flush, reset EP, clear stall, restart transfer. */
    if (ep == XQ_EP_RX) {
        CyU3PDmaChannelReset(&dma_rx);
        CyU3PUsbFlushEp(ep);
        CyU3PUsbResetEp(ep);
        if (xq.rx_streaming)
            CyU3PDmaChannelSetXfer(&dma_rx, 0);
    } else if (ep == XQ_EP_TX) {
        CyU3PDmaChannelReset(&dma_tx);
        CyU3PUsbFlushEp(ep);
        CyU3PUsbResetEp(ep);
        if (xq.tx_streaming)
            CyU3PDmaChannelSetXfer(&dma_tx, 0);
    }
    CyU3PUsbStall(ep, CyFalse, CyTrue);
}
