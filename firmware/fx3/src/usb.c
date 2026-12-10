/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * USB start and callbacks.
 *
 * The setup callback runs in the USB driver thread. Vendor requests can
 * take long (command channel up to 200 ms, flash erase up to 400 ms), so
 * the callback stores the setup packet and the application thread handles
 * it (usb_run_pending_setup). Standard requests go to the SDK (fast
 * enumeration), except CLEAR_FEATURE(ENDPOINT_HALT) on the stream
 * endpoints.
 */
#include "xqfw.h"
#include "usb_desc.h"
#include "dma.h"
#include "ptt.h"
#include "fpga_cmd.h"

static volatile uint32_t pend0, pend1;
static volatile CyBool_t lost_deconfig;   /* reset / disconnect: channels go */
static volatile CyBool_t pending;

/* ---------------------------------------------------------- callbacks */
static CyBool_t setup_cb(uint32_t setupdat0, uint32_t setupdat1)
{
    uint8_t  bmRequestType = (uint8_t)(setupdat0 & 0xFF);
    uint8_t  bRequest      = (uint8_t)((setupdat0 >> 8) & 0xFF);
    uint16_t wValue        = (uint16_t)(setupdat0 >> 16);
    uint16_t wIndex        = (uint16_t)(setupdat1 & 0xFFFF);
    uint8_t  type          = bmRequestType & 0x60;

    if (type == 0x40) {                 /* vendor */
        if (pending)                    /* host broke EP0 order */
            return CyFalse;
        pend0 = setupdat0;
        pend1 = setupdat1;
        pending = CyTrue;
        CyU3PEventSet(&xq_app_event, XQ_EVT_SETUP, CYU3P_EVENT_OR);
        return CyTrue;
    }
    if (type == 0x00 && bmRequestType == 0x02 && bRequest == CY_U3P_USB_SC_CLEAR_FEATURE &&
        wValue == CY_U3P_USBX_FS_EP_HALT &&
        (wIndex == XQ_EP_RX || wIndex == XQ_EP_TX)) {
        /* CHECK: DMA reset from the USB driver thread; the SDK examples do
         * it here. */
        dma_endpoint_clear_halt((uint8_t)wIndex);
        CyU3PUsbAckSetup();
        return CyTrue;
    }
    return CyFalse;                     /* SDK handles the rest */
}

static void event_cb(CyU3PUsbEventType_t ev, uint16_t data)
{
    switch (ev) {
    case CY_U3P_USB_EVENT_SETCONF:
        if (data == 0) {                /* configuration 0: deconfigured */
            lost_deconfig = CyTrue;
            ptt_usb_lost();
        } else {
            CyU3PEventSet(&xq_app_event, XQ_EVT_SETCONF, CYU3P_EVENT_OR);
        }
        break;
    case CY_U3P_USB_EVENT_RESET:
    case CY_U3P_USB_EVENT_DISCONNECT:
    case CY_U3P_USB_EVENT_USB3_LNKFAIL:
        lost_deconfig = CyTrue;
        ptt_usb_lost();                 /* TX PERMIT low here, at once */
        break;
    case CY_U3P_USB_EVENT_SUSPEND:
        ptt_usb_lost();                 /* transmit off; channels stay */
        break;
    default:
        break;
    }
}

/* U1/U2 entry: refused while a stream runs (AN86947: link power states
 * cost throughput). */
static CyBool_t lpm_cb(CyU3PUsbLinkPowerMode mode)
{
    (void)mode;
    return (xq.rx_streaming || xq.tx_streaming) ? CyFalse : CyTrue;
}

/* ------------------------------------------------------------- start */
void xq_usb_init(void)
{
    CyU3PReturnStatus_t st;

    st = CyU3PUsbStart();
    if (st != CY_U3P_SUCCESS)
        xq_fatal("usb start", st);
    CyU3PUsbRegisterSetupCallback(setup_cb, CyTrue);   /* fast enumeration */
    CyU3PUsbRegisterEventCallback(event_cb);
    CyU3PUsbRegisterLPMRequestCallback(lpm_cb);
    st = usb_desc_register();
    if (st != CY_U3P_SUCCESS)
        xq_fatal("usb desc", st);
    st = CyU3PConnectState(CyTrue, CyTrue);            /* USB 3 enabled */
    if (st != CY_U3P_SUCCESS)
        xq_fatal("connect", st);
}

/* Application thread. */
void xq_usb_handle_setconf(void)
{
    if (dma_usb_create(CyU3PUsbGetSpeed()) == CY_U3P_SUCCESS)
        xq.configured = CyTrue;
}

/* Application thread: finish the work of ptt_usb_lost. */
void xq_usb_handle_lost(void)
{
    ptt_force_off(XQ_PTTR_USB);
    if (!lost_deconfig)
        return;                         /* suspend: keep the configuration */
    lost_deconfig = CyFalse;
    if (xq.fpga_done && (xq.rx_streaming || xq.tx_streaming))
        (void)fpga_reg_write(XQ_REG_STREAM_CTRL, 0);    /* stop the FPGA side */
    dma_usb_destroy();
    xq.configured = CyFalse;
    pending = CyFalse;                  /* a request in flight is void */
}

void usb_run_pending_setup(void)
{
    uint32_t s0, s1;
    if (!pending)
        return;
    s0 = pend0;
    s1 = pend1;
    xq_vendor_handle(s0, s1);
    pending = CyFalse;
}
