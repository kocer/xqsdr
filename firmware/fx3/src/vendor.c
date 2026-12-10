/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * Vendor requests (PROTOCOL.md 7). Runs in the application thread
 * (usb.c defers the setup packet).
 *
 * Error handling: a request that fails before its data stage is STALLed
 * and last_error is set. An OUT request with a data stage that fails after
 * the data stage cannot be STALLed (the FX3 driver ends the status stage
 * after CyU3PUsbGetEP0Data; CHECK); last_error is set and the host reads
 * it with GET_STATUS or HEARTBEAT (README 8, open item).
 */
#include "xqfw.h"
#include "usb_desc.h"
#include "dma.h"
#include "flash.h"
#include "fpga_cmd.h"
#include "fpga_cfg.h"
#include "ptt.h"
#include "status.h"

#define F_IN        0x01    /* device to host */
#define F_FPGA      0x02    /* needs a configured FPGA */
#define F_NOSTREAM  0x04    /* refused while a stream runs */
#define F_NOLOAD    0x08    /* refused during FPGA_LOAD */

typedef struct {
    uint8_t  code;
    uint8_t  flags;
    uint16_t min_len;
    uint16_t max_len;
} req_def_t;

static const req_def_t reqs[] = {
    { XQ_REQ_GET_INFO,        F_IN,                    1, XQ_INFO_BYTES },
    { XQ_REQ_GET_STATUS,      F_IN,                    1, XQ_STATUS_BYTES },
    { XQ_REQ_CLEAR_ERRORS,    0,                       0, 0 },
    { XQ_REQ_RESET,           0,                       0, 0 },
    { XQ_REQ_REG_READ,        F_IN | F_FPGA | F_NOLOAD, 4, 4 },
    { XQ_REQ_REG_WRITE,       F_FPGA | F_NOLOAD,       4, 4 },
    { XQ_REQ_REG_LIST,        F_FPGA | F_NOLOAD,       8, 8 * XQ_REGLIST_MAX },
    { XQ_REQ_REG_READ_BLOCK,  F_IN | F_FPGA | F_NOLOAD, 4, 4 * XQ_REGLIST_MAX },
    { XQ_REQ_STREAM_START,    F_FPGA | F_NOLOAD,       0, 0 },
    { XQ_REQ_STREAM_STOP,     0,                       0, 0 },
    { XQ_REQ_PTT_ARM,         F_NOLOAD,                0, 0 },
    { XQ_REQ_HEARTBEAT,       F_IN,                    1, XQ_STATUS_BYTES },
    { XQ_REQ_PTT,             F_NOLOAD,                0, 0 },
    { XQ_REQ_FPGA_LOAD_BEGIN, F_NOSTREAM,              8, 8 },
    { XQ_REQ_FPGA_LOAD_DATA,  F_NOSTREAM,              1, XQ_EP0_DATA_MAX },
    { XQ_REQ_FPGA_LOAD_END,   F_IN | F_NOSTREAM,       4, 4 },
    { XQ_REQ_FPGA_BOOT_SLOT,  F_NOSTREAM | F_NOLOAD,   0, 0 },
    { XQ_REQ_FLASH_READ,      F_IN | F_NOSTREAM | F_NOLOAD, 1, XQ_EP0_DATA_MAX },
    { XQ_REQ_FLASH_WRITE,     F_NOSTREAM | F_NOLOAD,   1, XQ_EP0_DATA_MAX },
    { XQ_REQ_FLASH_ERASE,     F_NOSTREAM | F_NOLOAD,   0, 0 },
    { XQ_REQ_FLASH_UNLOCK,    0,                       0, 0 },
    { XQ_REQ_FLASH_INFO,      F_IN,                    1, 16 },
    { XQ_REQ_I2C_READ,        F_IN,                    1, 64 },
    { XQ_REQ_I2C_WRITE,       0,                       1, 64 },
};

static uint8_t *ep0buf;                 /* 4096 bytes, DMA buffer heap */

/* ------------------------------------------------------------ helpers */
static void stall(uint16_t err, uint8_t req)
{
    xq_set_error(err, req);
    CyU3PUsbStall(0, CyTrue, CyFalse);
}

static uint16_t get_data(uint16_t len)
{
    uint16_t rd = 0;
    if (CyU3PUsbGetEP0Data(len, ep0buf, &rd) != CY_U3P_SUCCESS || rd != len)
        return XQ_ERR_BAD_LENGTH;
    return XQ_ERR_OK;
}

static void send(const void *p, uint16_t n, uint16_t wLength)
{
    if (n > wLength)
        n = wLength;
    if ((const uint8_t *)p != ep0buf)
        CyU3PMemCopy(ep0buf, (uint8_t *)p, n);
    CyU3PUsbSendEP0Data(n, ep0buf);
}

static uint32_t get32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void put32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24);
}

/* The FX3 owns these registers: the host uses the PTT and STREAM requests,
 * so that the FX3 state and TX PERMIT stay consistent. */
static CyBool_t reg_host_writable(uint16_t addr)
{
    if (addr == XQ_REG_STREAM_CTRL)
        return CyFalse;
    if (addr >= XQ_REG_PTT_ARM && addr <= XQ_REG_PTT_CTRL)
        return CyFalse;
    return CyTrue;
}

static uint16_t stream_ctrl(uint16_t bits, CyBool_t start)
{
    uint32_t v = 0;
    uint16_t err;

    bits &= (XQ_STREAM_RX | XQ_STREAM_TX);
    if (bits == 0)
        return XQ_ERR_BAD_VALUE;
    if (start) {
        if (CyU3PUsbGetSpeed() == CY_U3P_FULL_SPEED)
            return XQ_ERR_USB_SPEED;
        if (!xq.configured)
            return XQ_ERR_DMA;
        if (dma_stream_start((bits & XQ_STREAM_RX) != 0, (bits & XQ_STREAM_TX) != 0)
            != CY_U3P_SUCCESS)
            return XQ_ERR_DMA;
    }
    if (xq.fpga_done) {
        err = fpga_reg_read(XQ_REG_STREAM_CTRL, &v);
        if (err != XQ_ERR_OK)
            return err;
        v = start ? (v | bits) : (v & ~(uint32_t)bits);
        err = fpga_reg_write(XQ_REG_STREAM_CTRL, v);
        if (err != XQ_ERR_OK)
            return err;
    }
    if (!start) {
        CyU3PThreadSleep(1);            /* FPGA ends its last packet */
        dma_stream_stop((bits & XQ_STREAM_RX) != 0, (bits & XQ_STREAM_TX) != 0);
    }
    return XQ_ERR_OK;
}

static uint16_t i2c_xfer(CyBool_t rd, uint16_t addr7, uint16_t reg, uint16_t n)
{
    CyU3PI2cPreamble_t pre;
    CyU3PReturnStatus_t st;

    if (addr7 > 0x7F || reg > 0xFF)
        return XQ_ERR_BAD_VALUE;
    CyU3PMemSet((uint8_t *)&pre, 0, sizeof(pre));
    pre.buffer[0] = (uint8_t)(addr7 << 1);
    pre.buffer[1] = (uint8_t)reg;
    if (rd) {
        pre.buffer[2] = (uint8_t)((addr7 << 1) | 1);
        pre.length = 3;
        pre.ctrlMask = 0x0002;          /* repeated start after byte 1 */
        st = CyU3PI2cReceiveBytes(&pre, ep0buf, n, 0);
    } else {
        pre.length = 2;
        pre.ctrlMask = 0x0000;
        st = CyU3PI2cTransmitBytes(&pre, ep0buf, n, 0);
    }
    return st == CY_U3P_SUCCESS ? XQ_ERR_OK : XQ_ERR_I2C;
}

/* --------------------------------------------------------------- main */
void xq_vendor_handle(uint32_t setupdat0, uint32_t setupdat1)
{
    uint8_t  bmRequestType = (uint8_t)(setupdat0 & 0xFF);
    uint8_t  bRequest      = (uint8_t)((setupdat0 >> 8) & 0xFF);
    uint16_t wValue        = (uint16_t)(setupdat0 >> 16);
    uint16_t wIndex        = (uint16_t)(setupdat1 & 0xFFFF);
    uint16_t wLength       = (uint16_t)(setupdat1 >> 16);
    CyBool_t in            = (bmRequestType & 0x80) ? CyTrue : CyFalse;
    const req_def_t *d = NULL;
    uint16_t err = XQ_ERR_OK, i, n;
    uint32_t addr;

    if (ep0buf == NULL) {
        ep0buf = (uint8_t *)CyU3PDmaBufferAlloc(XQ_EP0_DATA_MAX);
        if (ep0buf == NULL) {
            stall(XQ_ERR_DMA, bRequest);
            return;
        }
    }

    /* Microsoft OS 2.0 descriptor set (BOS platform capability). */
    if (bRequest == XQFW_MS_VENDOR_CODE) {
        if (in && wIndex == 7)
            send(xq_ms_os20_set, xq_ms_os20_set_len, wLength);
        else
            CyU3PUsbStall(0, CyTrue, CyFalse);
        return;
    }

    for (i = 0; i < sizeof(reqs) / sizeof(reqs[0]); i++)
        if (reqs[i].code == bRequest)
            d = &reqs[i];
    if (d == NULL || (bmRequestType & 0x1F) != 0 ||
        in != ((d->flags & F_IN) ? CyTrue : CyFalse)) {
        stall(XQ_ERR_BAD_REQUEST, bRequest);
        return;
    }
    if (wLength < d->min_len || wLength > d->max_len) {
        stall(XQ_ERR_BAD_LENGTH, bRequest);
        return;
    }
    if ((d->flags & F_FPGA) && !xq.fpga_done) {
        stall(XQ_ERR_FPGA_NOT_CONFIGURED, bRequest);
        return;
    }
    if ((d->flags & F_NOSTREAM) && (xq.rx_streaming || xq.tx_streaming)) {
        stall(XQ_ERR_BUSY, bRequest);
        return;
    }
    if ((d->flags & F_NOLOAD) && xq.loading) {
        stall(XQ_ERR_BUSY, bRequest);
        return;
    }

    switch (bRequest) {
    case XQ_REQ_GET_INFO:
        status_fill_info((xq_info_t *)ep0buf);
        send(ep0buf, XQ_INFO_BYTES, wLength);
        return;

    case XQ_REQ_GET_STATUS:
        status_fill((xq_status_t *)ep0buf);
        send(ep0buf, XQ_STATUS_BYTES, wLength);
        return;

    case XQ_REQ_CLEAR_ERRORS:
        xq_set_error(XQ_ERR_OK, 0);
        if (xq.fpga_done && !xq.loading)
            err = fpga_reg_write(XQ_REG_SYS_ERROR, 0xFFFFFFFFu);
        break;

    case XQ_REQ_RESET:
        if (wValue == XQ_RESET_FPGA_LOGIC) {
            ptt_force_off(XQ_PTTR_DISARM);
            xq_fpga_logic_reset();
        } else if (wValue == XQ_RESET_FX3) {
            ptt_force_off(XQ_PTTR_DISARM);
            CyU3PUsbAckSetup();
            CyU3PThreadSleep(10);
            CyU3PDeviceReset(CyFalse);  /* warm reset, does not return */
            return;
        } else {
            err = XQ_ERR_BAD_VALUE;
        }
        break;

    case XQ_REQ_REG_READ: {
        uint32_t v = 0;
        err = fpga_reg_read(wIndex, &v);
        if (err == XQ_ERR_OK) {
            put32(ep0buf, v);
            send(ep0buf, 4, wLength);
            return;
        }
        break;
    }

    case XQ_REQ_REG_WRITE:
        if (!reg_host_writable(wIndex)) {
            err = XQ_ERR_BAD_VALUE;
            break;
        }
        err = get_data(wLength);
        if (err == XQ_ERR_OK)
            err = fpga_reg_write(wIndex, get32(ep0buf));
        if (err != XQ_ERR_OK)
            xq_set_error(err, bRequest);
        return;                         /* data stage done: no STALL */

    case XQ_REQ_REG_LIST: {
        xq_record_t rec[XQ_REGLIST_MAX];
        if (wLength % 8) {
            err = XQ_ERR_BAD_LENGTH;
            break;
        }
        err = get_data(wLength);
        n = (uint16_t)(wLength / 8);
        for (i = 0; err == XQ_ERR_OK && i < n; i++) {
            const uint8_t *r = ep0buf + 8 * i;
            rec[i].addr = (uint16_t)(r[0] | (r[1] << 8));
            rec[i].op   = (uint16_t)(r[2] | (r[3] << 8));
            rec[i].data = get32(r + 4);
            if (rec[i].op == XQ_OP_READ || rec[i].op > XQ_OP_WAIT_SET)
                err = XQ_ERR_BAD_VALUE;
            else if (rec[i].op == XQ_OP_WRITE && !reg_host_writable(rec[i].addr))
                err = XQ_ERR_BAD_VALUE;
            else if (rec[i].op == XQ_OP_DELAY_US && rec[i].data > 100000u)
                err = XQ_ERR_BAD_VALUE;
        }
        if (err == XQ_ERR_OK)
            err = fpga_cmd_exec(rec, n, NULL, 0, NULL);
        if (err != XQ_ERR_OK)
            xq_set_error(err, bRequest);
        return;
    }

    case XQ_REQ_REG_READ_BLOCK: {
        uint32_t v[XQ_REGLIST_MAX];
        if (wLength % 4) {
            err = XQ_ERR_BAD_LENGTH;
            break;
        }
        n = (uint16_t)(wLength / 4);
        err = fpga_reg_read_block(wIndex, n, v);
        if (err == XQ_ERR_OK) {
            for (i = 0; i < n; i++)
                put32(ep0buf + 4 * i, v[i]);
            send(ep0buf, wLength, wLength);
            return;
        }
        break;
    }

    case XQ_REQ_STREAM_START:
        err = stream_ctrl(wValue, CyTrue);
        break;

    case XQ_REQ_STREAM_STOP:
        err = stream_ctrl(wValue, CyFalse);
        break;

    case XQ_REQ_PTT_ARM:
        if (wValue != 0 && wValue != XQ_PTT_ARM_KEY)
            err = XQ_ERR_BAD_VALUE;
        else
            err = ptt_arm(wValue, wIndex);
        break;

    case XQ_REQ_HEARTBEAT:
        err = ptt_heartbeat(wValue);
        if (err != XQ_ERR_OK)
            xq_set_error(err, bRequest);
        status_fill((xq_status_t *)ep0buf);
        send(ep0buf, XQ_STATUS_BYTES, wLength);
        return;

    case XQ_REQ_PTT:
        if (wValue > 1)
            err = XQ_ERR_BAD_VALUE;
        else
            err = ptt_request(wValue == 1 ? CyTrue : CyFalse);
        break;

    case XQ_REQ_FPGA_LOAD_BEGIN:
        err = get_data(wLength);
        if (err == XQ_ERR_OK)
            err = fpga_cfg_host_begin(get32(ep0buf), get32(ep0buf + 4));
        if (err != XQ_ERR_OK)
            xq_set_error(err, bRequest);
        return;

    case XQ_REQ_FPGA_LOAD_DATA:
        err = get_data(wLength);
        if (err == XQ_ERR_OK)
            err = fpga_cfg_host_data(ep0buf, wLength);
        if (err != XQ_ERR_OK)
            xq_set_error(err, bRequest);
        return;

    case XQ_REQ_FPGA_LOAD_END:
        err = fpga_cfg_host_end();
        if (err != XQ_ERR_OK)
            xq_set_error(err, bRequest);
        put32(ep0buf, err);
        send(ep0buf, 4, wLength);
        return;

    case XQ_REQ_FPGA_BOOT_SLOT:
        err = fpga_cfg_from_slot((uint8_t)wValue);
        break;

    case XQ_REQ_FLASH_READ:
        addr = (uint32_t)wValue | ((uint32_t)(wIndex & 0xFF) << 16);
        err = flash_read(addr, ep0buf, wLength);
        if (err == XQ_ERR_OK) {
            send(ep0buf, wLength, wLength);
            return;
        }
        break;

    case XQ_REQ_FLASH_WRITE:
        addr = (uint32_t)wValue | ((uint32_t)(wIndex & 0xFF) << 16);
        err = flash_check_write(addr, wLength);   /* before the data stage */
        if (err != XQ_ERR_OK)
            break;
        err = get_data(wLength);
        if (err == XQ_ERR_OK)
            err = flash_write(addr, ep0buf, wLength);
        if (err != XQ_ERR_OK)
            xq_set_error(err, bRequest);
        return;

    case XQ_REQ_FLASH_ERASE:
        addr = (uint32_t)wValue | ((uint32_t)(wIndex & 0xFF) << 16);
        err = flash_erase_sector(addr);
        break;

    case XQ_REQ_FLASH_UNLOCK:
        err = flash_unlock(wValue, wIndex);
        break;

    case XQ_REQ_FLASH_INFO:
        flash_info(ep0buf);
        send(ep0buf, 16, wLength);
        return;

    case XQ_REQ_I2C_READ:
        err = i2c_xfer(CyTrue, wValue, wIndex, wLength);
        if (err == XQ_ERR_OK) {
            send(ep0buf, wLength, wLength);
            return;
        }
        break;

    case XQ_REQ_I2C_WRITE:
        if (wValue > 0x7F || wIndex > 0xFF) {
            err = XQ_ERR_BAD_VALUE;
            break;
        }
        err = get_data(wLength);
        if (err == XQ_ERR_OK)
            err = i2c_xfer(CyFalse, wValue, wIndex, wLength);
        if (err != XQ_ERR_OK)
            xq_set_error(err, bRequest);
        return;

    default:
        err = XQ_ERR_BAD_REQUEST;
        break;
    }

    /* Requests without a data stage (and failed IN requests). */
    if (err == XQ_ERR_OK)
        CyU3PUsbAckSetup();
    else
        stall(err, bRequest);
}
