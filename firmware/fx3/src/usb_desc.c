/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * USB descriptors (PROTOCOL.md 2 and 3). Written from the USB 3.2
 * specification (chapter 9) and the Microsoft OS 2.0 descriptor
 * specification. All buffers are 32-byte aligned (FX3 DMA and cache).
 */
#include "usb_desc.h"

#define LO(x)   ((uint8_t)((x) & 0xFF))
#define HI(x)   ((uint8_t)(((x) >> 8) & 0xFF))
#define ALIGN32 __attribute__((aligned(32)))

/* ------------------------------------------------------------ device */
static uint8_t dev_ss[] ALIGN32 = {
    18, CY_U3P_USB_DEVICE_DESCR,
    0x20, 0x03,                         /* bcdUSB 3.2 */
    0x00, 0x00, 0x00,                   /* class per interface */
    0x09,                               /* EP0 512 bytes (2^9) */
    LO(XQ_USB_VID), HI(XQ_USB_VID),
    LO(XQ_USB_PID), HI(XQ_USB_PID),     /* PLACEHOLDER test PID */
    LO(XQFW_BCD_DEVICE), HI(XQFW_BCD_DEVICE),
    1, 2, 3,                            /* manufacturer, product, serial */
    1                                   /* configurations */
};

static uint8_t dev_hs[] ALIGN32 = {
    18, CY_U3P_USB_DEVICE_DESCR,
    0x10, 0x02,                         /* bcdUSB 2.1 (BOS present) */
    0x00, 0x00, 0x00,
    64,
    LO(XQ_USB_VID), HI(XQ_USB_VID),
    LO(XQ_USB_PID), HI(XQ_USB_PID),
    LO(XQFW_BCD_DEVICE), HI(XQFW_BCD_DEVICE),
    1, 2, 3,
    1
};

static uint8_t dev_qual[] ALIGN32 = {
    10, CY_U3P_USB_DEVQUAL_DESCR,
    0x00, 0x02,
    0x00, 0x00, 0x00,
    64,
    1,
    0
};

/* -------------------------------------------------------------- BOS */
#define BOS_LEN (5 + 7 + 10 + 28)
#define MS_SET_LEN 30

static uint8_t bos[] ALIGN32 = {
    5, CY_U3P_BOS_DESCR, LO(BOS_LEN), HI(BOS_LEN), 3,
    /* USB 2.0 extension: LPM supported */
    7, CY_U3P_DEVICE_CAPB_DESCR, CY_U3P_USB2_EXTN_CAPB_TYPE,
    0x02, 0x00, 0x00, 0x00,
    /* SuperSpeed device capability */
    10, CY_U3P_DEVICE_CAPB_DESCR, CY_U3P_SS_USB_CAPB_TYPE,
    0x00,                               /* no LTM */
    0x0E, 0x00,                         /* FS, HS, SS */
    0x01,                               /* full function from FS */
    0x0A,                               /* U1 exit latency, us */
    0xFF, 0x07,                         /* U2 exit latency, us */
    /* Microsoft OS 2.0 platform capability */
    28, CY_U3P_DEVICE_CAPB_DESCR, 0x05, 0x00,
    0xDF, 0x60, 0xDD, 0xD8, 0x89, 0x45, 0xC7, 0x4C,   /* {D8DD60DF-4589-4CC7- */
    0x9C, 0xD2, 0x65, 0x9D, 0x9E, 0x64, 0x8A, 0x9F,   /*  9CD2-659D9E648A9F}  */
    0x00, 0x00, 0x03, 0x06,             /* Windows 8.1 or later */
    LO(MS_SET_LEN), HI(MS_SET_LEN),
    XQFW_MS_VENDOR_CODE,
    0x00                                /* no alternate enumeration */
};

/* Microsoft OS 2.0 descriptor set: compatible ID WINUSB for the whole
 * (single-interface) device. */
const uint8_t xq_ms_os20_set[] ALIGN32 = {
    10, 0x00, 0x00, 0x00,               /* set header */
    0x00, 0x00, 0x03, 0x06,
    LO(MS_SET_LEN), HI(MS_SET_LEN),
    20, 0x00, 0x03, 0x00,               /* compatible ID */
    'W', 'I', 'N', 'U', 'S', 'B', 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0
};
const uint16_t xq_ms_os20_set_len = MS_SET_LEN;

/* ---------------------------------------------------- configurations */
#define CFG_SS_LEN (9 + 9 + 3 * 7 + 3 * 6)
#define CFG_HS_LEN (9 + 9 + 3 * 7)

static uint8_t cfg_ss[] ALIGN32 = {
    9, CY_U3P_USB_CONFIG_DESCR, LO(CFG_SS_LEN), HI(CFG_SS_LEN),
    1, 1, 0, 0xC0, 112,                 /* 896 mA (8 mA units) */
    9, CY_U3P_USB_INTRFC_DESCR, 0, 0, 3, 0xFF, 0x00, 0x00, 0,
    /* EP 0x81 bulk IN, RX stream */
    7, CY_U3P_USB_ENDPNT_DESCR, XQ_EP_RX, CY_U3P_USB_EP_BULK, 0x00, 0x04, 0,
    6, CY_U3P_SS_EP_COMPN_DESCR, 15, 0, 0, 0,          /* burst 16 */
    /* EP 0x01 bulk OUT, TX stream */
    7, CY_U3P_USB_ENDPNT_DESCR, XQ_EP_TX, CY_U3P_USB_EP_BULK, 0x00, 0x04, 0,
    6, CY_U3P_SS_EP_COMPN_DESCR, 15, 0, 0, 0,
    /* EP 0x82 interrupt IN, events, 1 ms */
    7, CY_U3P_USB_ENDPNT_DESCR, XQ_EP_EVENT, CY_U3P_USB_EP_INTR, 64, 0, 4,
    6, CY_U3P_SS_EP_COMPN_DESCR, 0, 0, 64, 0
};

static uint8_t cfg_hs[] ALIGN32 = {
    9, CY_U3P_USB_CONFIG_DESCR, LO(CFG_HS_LEN), HI(CFG_HS_LEN),
    1, 1, 0, 0xC0, 250,                 /* 500 mA (2 mA units) */
    9, CY_U3P_USB_INTRFC_DESCR, 0, 0, 3, 0xFF, 0x00, 0x00, 0,
    7, CY_U3P_USB_ENDPNT_DESCR, XQ_EP_RX, CY_U3P_USB_EP_BULK, 0x00, 0x02, 0,
    7, CY_U3P_USB_ENDPNT_DESCR, XQ_EP_TX, CY_U3P_USB_EP_BULK, 0x00, 0x02, 0,
    7, CY_U3P_USB_ENDPNT_DESCR, XQ_EP_EVENT, CY_U3P_USB_EP_INTR, 64, 0, 4  /* 2^(4-1) x 125 us */
};

/* Full speed: enumeration only (streaming refused, PROTOCOL.md 2). */
static uint8_t cfg_fs[] ALIGN32 = {
    9, CY_U3P_USB_CONFIG_DESCR, LO(CFG_HS_LEN), HI(CFG_HS_LEN),
    1, 1, 0, 0xC0, 250,
    9, CY_U3P_USB_INTRFC_DESCR, 0, 0, 3, 0xFF, 0x00, 0x00, 0,
    7, CY_U3P_USB_ENDPNT_DESCR, XQ_EP_RX, CY_U3P_USB_EP_BULK, 64, 0, 0,
    7, CY_U3P_USB_ENDPNT_DESCR, XQ_EP_TX, CY_U3P_USB_EP_BULK, 64, 0, 0,
    7, CY_U3P_USB_ENDPNT_DESCR, XQ_EP_EVENT, CY_U3P_USB_EP_INTR, 64, 0, 1
};

/* ----------------------------------------------------------- strings */
static uint8_t str0[] ALIGN32 = { 4, CY_U3P_USB_STRING_DESCR, 0x09, 0x04 };
static uint8_t str_manuf[64] ALIGN32;
static uint8_t str_prod[64] ALIGN32;
static uint8_t str_serial[64] ALIGN32;

static void make_string(uint8_t *d, const char *s, uint32_t n)
{
    uint32_t i;
    for (i = 0; i < n && s[i] != 0; i++) {
        d[2 + 2 * i] = (uint8_t)s[i];
        d[3 + 2 * i] = 0;
    }
    d[0] = (uint8_t)(2 + 2 * i);
    d[1] = CY_U3P_USB_STRING_DESCR;
}

CyU3PReturnStatus_t usb_desc_register(void)
{
    CyU3PReturnStatus_t st = CY_U3P_SUCCESS;

    make_string(str_manuf, "xqsdr project", 30);
    make_string(str_prod, "xqsdr", 30);
    make_string(str_serial, xq.serial, sizeof(xq.serial));

    st |= CyU3PUsbSetDesc(CY_U3P_USB_SET_SS_DEVICE_DESCR, 0, dev_ss);
    st |= CyU3PUsbSetDesc(CY_U3P_USB_SET_HS_DEVICE_DESCR, 0, dev_hs);
    st |= CyU3PUsbSetDesc(CY_U3P_USB_SET_DEVQUAL_DESCR, 0, dev_qual);
    /* CHECK: the SDK serves this BOS also at High Speed (bcdUSB 2.1). */
    st |= CyU3PUsbSetDesc(CY_U3P_USB_SET_SS_BOS_DESCR, 0, bos);
    st |= CyU3PUsbSetDesc(CY_U3P_USB_SET_SS_CONFIG_DESCR, 0, cfg_ss);
    st |= CyU3PUsbSetDesc(CY_U3P_USB_SET_HS_CONFIG_DESCR, 0, cfg_hs);
    st |= CyU3PUsbSetDesc(CY_U3P_USB_SET_FS_CONFIG_DESCR, 0, cfg_fs);
    st |= CyU3PUsbSetDesc(CY_U3P_USB_SET_STRING_DESCR, 0, str0);
    st |= CyU3PUsbSetDesc(CY_U3P_USB_SET_STRING_DESCR, 1, str_manuf);
    st |= CyU3PUsbSetDesc(CY_U3P_USB_SET_STRING_DESCR, 2, str_prod);
    st |= CyU3PUsbSetDesc(CY_U3P_USB_SET_STRING_DESCR, 3, str_serial);
    return st;
}
