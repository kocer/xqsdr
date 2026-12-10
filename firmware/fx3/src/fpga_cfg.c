/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * ECP5 slave SPI configuration (PROTOCOL.md 11.2).
 *
 * Timing: FPGA-DS-02012 v3.4 table 3.42 (tPRGM >= 110 ns, slave SPI CCLK
 * <= 60 MHz, CS high >= 25 ns). Command bytes ISC_ENABLE C6h,
 * LSC_BITSTREAM_BURST 7Ah, ISC_DISABLE 26h: FPGA-TN-02039, CHECK before
 * the first power-up (PROTOCOL.md 13.3).
 *
 * Shared bus (README 6.1): SCK and MOSI go to the flash and to the ECP5.
 * While the ECP5 CS is low, each SCK edge clocks MOSI into the
 * configuration engine. A flash read during a burst would therefore send
 * flash commands into the bitstream. The flash-slot path thus copies the
 * bitstream into RAM (up to XQFW_CFG_STAGE_MAX) and sends it in one burst.
 * A larger bitstream uses one burst per 4 KB chunk with CS high between
 * the chunks: UNVERIFIED, it works only if the ECP5 continues a bitstream
 * burst over CS high periods (TN-02039).
 */
#include "fpga_cfg.h"
#include "flash.h"
#include "ptt.h"
#include "dma.h"

#define CFG_INITN_TIMEOUT_MS   50
#define CFG_DONE_TIMEOUT_MS    100
#define CFG_CHUNK              4096u

static const uint8_t ISC_ENABLE[4]          = { 0xC6, 0x00, 0x00, 0x00 };
static const uint8_t LSC_BITSTREAM_BURST[4] = { 0x7A, 0x00, 0x00, 0x00 };
static const uint8_t ISC_DISABLE[4]         = { 0x26, 0x00, 0x00, 0x00 };

/* Host load state. */
static struct {
    CyBool_t active;
    uint32_t length, crc_expect, count, crc;
} host;

/* ---------------------------------------------------------- CRC-32 */
/* IEEE 802.3, reflected polynomial EDB88320h, 4-bit table. */
uint32_t xq_crc32_update(uint32_t crc, const uint8_t *p, uint32_t n)
{
    static const uint32_t t[16] = {
        0x00000000, 0x1DB71064, 0x3B6E20C8, 0x26D930AC,
        0x76DC4190, 0x6B6B51F4, 0x4DB26158, 0x5005713C,
        0xEDB88320, 0xF00F9344, 0xD6D6A3E8, 0xCB61B38C,
        0x9B64C2B0, 0x86D3D2D4, 0xA00AE278, 0xBDBDF21C
    };
    crc = ~crc;
    while (n--) {
        crc ^= *p++;
        crc = (crc >> 4) ^ t[crc & 0x0F];
        crc = (crc >> 4) ^ t[crc & 0x0F];
    }
    return ~crc;
}

/* ------------------------------------------------------ primitives */
static CyBool_t gpio_wait(uint8_t gpio, CyBool_t level, uint32_t timeout_ms)
{
    CyBool_t v = !level;
    uint32_t t0 = CyU3PGetTime();
    for (;;) {
        CyU3PGpioGetValue(gpio, &v);
        if (v == level)
            return CyTrue;
        if (CyU3PGetTime() - t0 > timeout_ms)
            return CyFalse;
        CyU3PThreadSleep(1);
    }
}

static void fpga_send(const uint8_t *p, uint32_t n)
{
    CyU3PSpiTransmitWords((uint8_t *)p, n);
}

static void fpga_command(const uint8_t cmd[4])
{
    spi_select_fpga(CyTrue);
    fpga_send(cmd, 4);
    spi_select_fpga(CyFalse);
}

/* Stop everything that uses the FPGA before a new configuration. */
static void fpga_prepare(void)
{
    ptt_force_off(XQ_PTTR_DISARM);      /* TX PERMIT low first */
    dma_stream_stop(CyTrue, CyTrue);
    xq_gpif_stop();
    CyU3PGpioSetValue(XQ_GPIO_FPGA_RESET_N, CyFalse);
    xq.fpga_source = 0;
}

/* PROGRAMN pulse, INITN wait, ISC_ENABLE. Caller holds the SPI lock. */
static uint16_t fpga_start_config(void)
{
    spi_select_flash(CyFalse);
    spi_select_fpga(CyFalse);
    CyU3PGpioSetValue(XQ_GPIO_FPGA_PROGRAMN, CyFalse);
    CyU3PThreadSleep(1);                /* >= 1 ms (tPRGM 110 ns) */
    CyU3PGpioSetValue(XQ_GPIO_FPGA_PROGRAMN, CyTrue);
    if (!gpio_wait(XQ_GPIO_FPGA_INITN, CyTrue, CFG_INITN_TIMEOUT_MS))
        return XQ_ERR_FPGA_CFG;
    fpga_command(ISC_ENABLE);
    return XQ_ERR_OK;
}

/* ISC_DISABLE, extra clocks, DONE wait. Caller holds the SPI lock. */
static uint16_t fpga_finish_config(void)
{
    static const uint8_t ff[13] = { 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
                                    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF };
    fpga_command(ISC_DISABLE);
    fpga_send(ff, sizeof(ff));          /* 104 clocks, CS high. CHECK TN-02039 */
    if (!gpio_wait(XQ_GPIO_FPGA_DONE, CyTrue, CFG_DONE_TIMEOUT_MS))
        return XQ_ERR_FPGA_CFG;
    return XQ_ERR_OK;
}

/* ------------------------------------------------------- flash slot */
static uint16_t slot_header(uint8_t slot, xq_slot_hdr_t *h, uint32_t *base)
{
    uint16_t err;
    *base = slot ? XQ_FLASH_FPGA_SLOT1 : XQ_FLASH_FPGA_SLOT0;
    err = flash_read(*base, (uint8_t *)h, sizeof(*h));
    if (err != XQ_ERR_OK)
        return err;
    if (h->magic != XQ_FLASH_SLOT_MAGIC || h->version != 1 || h->length == 0 ||
        h->length > XQ_FLASH_FPGA_SLOT_SIZE - XQ_FLASH_SLOT_HDR_BYTES)
        return XQ_ERR_CRC;
    return XQ_ERR_OK;
}

uint16_t fpga_cfg_from_slot(uint8_t slot)
{
    static uint8_t chunk[CFG_CHUNK] __attribute__((aligned(32)));
    xq_slot_hdr_t h;
    uint32_t base, off, crc = 0, n;
    uint8_t *stage = NULL;
    CyBool_t usb_was_ready = CyFalse;
    uint16_t err;

    if (slot > 1)
        return XQ_ERR_BAD_VALUE;
    err = slot_header(slot, &h, &base);
    if (err != XQ_ERR_OK)
        return err;
    base += XQ_FLASH_SLOT_HDR_BYTES;

    /* Pass 1: CRC (and staging copy) before the FPGA is touched. The
     * staging buffer comes from the DMA buffer heap (cyfxtx.c sizes it,
     * README 4). If the stream channels hold it, free them first. */
    if (h.length <= XQFW_CFG_STAGE_MAX) {
        stage = (uint8_t *)CyU3PDmaBufferAlloc(h.length);
        if (stage == NULL && dma_usb_ready()) {
            dma_usb_destroy();
            usb_was_ready = CyTrue;
            stage = (uint8_t *)CyU3PDmaBufferAlloc(h.length);
        }
    }
    for (off = 0; off < h.length; off += n) {
        n = h.length - off;
        if (n > CFG_CHUNK)
            n = CFG_CHUNK;
        err = flash_read(base + off, stage ? stage + off : chunk, n);
        if (err != XQ_ERR_OK)
            goto out;
        crc = xq_crc32_update(crc, stage ? stage + off : chunk, n);
    }
    if (crc != h.crc32) {
        err = XQ_ERR_CRC;
        goto out;
    }

    /* Pass 2: configure. */
    fpga_prepare();
    spi_lock();
    err = fpga_start_config();
    if (err == XQ_ERR_OK) {
        if (stage) {
            spi_select_fpga(CyTrue);
            fpga_send(LSC_BITSTREAM_BURST, 4);
            fpga_send(stage, h.length);
            spi_select_fpga(CyFalse);
        } else {
            /* UNVERIFIED chunked burst (file header). */
            for (off = 0; off < h.length; off += n) {
                n = h.length - off;
                if (n > CFG_CHUNK)
                    n = CFG_CHUNK;
                spi_unlock();
                err = flash_read(base + off, chunk, n);
                spi_lock();
                if (err != XQ_ERR_OK)
                    break;
                spi_select_fpga(CyTrue);
                if (off == 0)
                    fpga_send(LSC_BITSTREAM_BURST, 4);
                fpga_send(chunk, n);
                spi_select_fpga(CyFalse);
            }
        }
        if (err == XQ_ERR_OK)
            err = fpga_finish_config();
    }
    spi_unlock();
    if (err == XQ_ERR_OK) {
        xq.fpga_source = (uint8_t)(slot + 1);
        xq_gpif_start();
    }
out:
    if (stage)
        CyU3PDmaBufferFree(stage);
    if (usb_was_ready)
        dma_usb_create(CyU3PUsbGetSpeed());
    return err;
}

void fpga_cfg_boot(void)
{
    if (!xq.flash_ok)
        return;
    if (fpga_cfg_from_slot(1) == XQ_ERR_OK)
        return;
    (void)fpga_cfg_from_slot(0);        /* golden; failure: no FPGA */
}

/* ------------------------------------------------------- host load */
uint16_t fpga_cfg_host_begin(uint32_t length, uint32_t crc32)
{
    uint16_t err;
    if (length == 0 || length > XQ_FLASH_FPGA_SLOT_SIZE)
        return XQ_ERR_BAD_VALUE;
    fpga_prepare();
    /* The SPI lock stays with the application thread until host_end:
     * all EP0 requests run in that thread, and flash requests are refused
     * while xq.loading is set (vendor.c). */
    spi_lock();
    err = fpga_start_config();
    if (err != XQ_ERR_OK) {
        spi_unlock();
        return err;
    }
    spi_select_fpga(CyTrue);            /* one burst for the whole load */
    fpga_send(LSC_BITSTREAM_BURST, 4);
    host.active = CyTrue;
    host.length = length;
    host.crc_expect = crc32;
    host.count = 0;
    host.crc = 0;
    xq.loading = CyTrue;
    return XQ_ERR_OK;
}

uint16_t fpga_cfg_host_data(const uint8_t *p, uint32_t n)
{
    if (!host.active)
        return XQ_ERR_BAD_REQUEST;
    if (n == 0 || n > host.length - host.count)
        return XQ_ERR_BAD_LENGTH;
    fpga_send(p, n);
    host.crc = xq_crc32_update(host.crc, p, n);
    host.count += n;
    return XQ_ERR_OK;
}

uint16_t fpga_cfg_host_end(void)
{
    uint16_t err;
    if (!host.active)
        return XQ_ERR_BAD_REQUEST;
    spi_select_fpga(CyFalse);
    host.active = CyFalse;
    xq.loading = CyFalse;
    if (host.count != host.length || host.crc != host.crc_expect) {
        /* Leave the FPGA unconfigured: a PROGRAMN pulse clears it. */
        CyU3PGpioSetValue(XQ_GPIO_FPGA_PROGRAMN, CyFalse);
        CyU3PThreadSleep(1);
        CyU3PGpioSetValue(XQ_GPIO_FPGA_PROGRAMN, CyTrue);
        spi_unlock();
        return XQ_ERR_CRC;
    }
    err = fpga_finish_config();
    spi_unlock();
    if (err == XQ_ERR_OK) {
        xq.fpga_source = 3;
        xq_gpif_start();
    }
    return err;
}
