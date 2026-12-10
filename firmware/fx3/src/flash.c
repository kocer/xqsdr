/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * W25Q128JV boot flash (Winbond data sheet: 03h read, 02h page program,
 * 20h 4 KB sector erase, 05h status register 1 (bit 0 BUSY), 06h write
 * enable, 9Fh JEDEC ID, 4Bh unique ID with 4 dummy bytes).
 */
#include "flash.h"

static CyU3PMutex spi_mutex;
static uint16_t unlocked;               /* XQ_FLASH_REGION_* bits */
static uint8_t flash_uid[8];
static uint8_t flash_jedec[3];

#define CMD_READ        0x03
#define CMD_PP          0x02
#define CMD_SE4K        0x20
#define CMD_RDSR1       0x05
#define CMD_WREN        0x06
#define CMD_JEDEC       0x9F
#define CMD_UID         0x4B

#define PP_TIMEOUT_MS   5               /* tPP max 3 ms */
#define SE_TIMEOUT_MS   500             /* tSE max 400 ms */

/* ---------------------------------------------------------- SPI bus */
void spi_lock(void)   { CyU3PMutexGet(&spi_mutex, CYU3P_WAIT_FOREVER); }
void spi_unlock(void) { CyU3PMutexPut(&spi_mutex); }

void spi_select_flash(CyBool_t on)
{
    CyU3PSpiSetSsnLine(on ? CyFalse : CyTrue);      /* SSN active low */
}

void spi_select_fpga(CyBool_t on)
{
    CyU3PGpioSetValue(XQ_GPIO_FPGA_SN, on ? CyFalse : CyTrue);
}

static void spi_config(void)
{
    CyU3PSpiConfig_t c;
    CyU3PMemSet((uint8_t *)&c, 0, sizeof(c));
    c.isLsbFirst = CyFalse;             /* MSB first: flash and ECP5 */
    c.cpol       = CyFalse;             /* SPI mode 0 */
    c.cpha       = CyFalse;
    c.ssnPol     = CyFalse;             /* SSN active low */
    c.leadTime   = CY_U3P_SPI_SSN_LAG_LEAD_HALF_CLK;
    c.lagTime    = CY_U3P_SPI_SSN_LAG_LEAD_HALF_CLK;
    c.ssnCtrl    = CY_U3P_SPI_SSN_CTRL_FW;   /* firmware drives SSN */
    c.clock      = XQ_SPI_HZ;
    c.wordLen    = 8;
    if (CyU3PSpiSetConfig(&c, NULL) != CY_U3P_SUCCESS)
        xq_fatal("spi config", 0);
    spi_select_flash(CyFalse);
}

/* --------------------------------------------------------- low level */
static CyU3PReturnStatus_t tx(const uint8_t *p, uint32_t n)
{
    return CyU3PSpiTransmitWords((uint8_t *)p, n);
}

static CyU3PReturnStatus_t rx(uint8_t *p, uint32_t n)
{
    return CyU3PSpiReceiveWords(p, n);
}

static CyU3PReturnStatus_t cmd_addr(uint8_t cmd, uint32_t addr)
{
    uint8_t b[4] = { cmd, (uint8_t)(addr >> 16), (uint8_t)(addr >> 8), (uint8_t)addr };
    return tx(b, 4);
}

static void write_enable(void)
{
    uint8_t c = CMD_WREN;
    spi_select_flash(CyTrue);
    tx(&c, 1);
    spi_select_flash(CyFalse);
}

static uint16_t wait_ready(uint32_t timeout_ms)
{
    uint8_t c = CMD_RDSR1, sr = 1;
    uint32_t t0 = CyU3PGetTime();
    for (;;) {
        spi_select_flash(CyTrue);
        tx(&c, 1);
        rx(&sr, 1);
        spi_select_flash(CyFalse);
        if ((sr & 0x01) == 0)
            return XQ_ERR_OK;
        if (CyU3PGetTime() - t0 > timeout_ms)
            return XQ_ERR_FLASH;
        if (timeout_ms > 10)
            CyU3PThreadSleep(1);
    }
}

/* ------------------------------------------------------------- init */
void flash_init(void)
{
    static const char hex[] = "0123456789ABCDEF";
    uint8_t c[5];
    uint32_t i;

    CyU3PMutexCreate(&spi_mutex, CYU3P_NO_INHERIT);
    spi_config();

    spi_lock();
    c[0] = CMD_JEDEC;
    spi_select_flash(CyTrue);
    tx(c, 1);
    rx(flash_jedec, 3);
    spi_select_flash(CyFalse);

    c[0] = CMD_UID; c[1] = c[2] = c[3] = c[4] = 0;   /* 4 dummy bytes */
    spi_select_flash(CyTrue);
    tx(c, 5);
    rx(flash_uid, 8);
    spi_select_flash(CyFalse);
    spi_unlock();

    /* W25Q128JV: manufacturer EFh, memory type 40h or 70h, capacity 18h. */
    xq.flash_ok = (flash_jedec[0] == 0xEF && flash_jedec[2] == 0x18) ? CyTrue : CyFalse;
    for (i = 0; i < 8; i++) {
        xq.serial[2 * i]     = hex[flash_uid[i] >> 4];
        xq.serial[2 * i + 1] = hex[flash_uid[i] & 0x0F];
    }
    unlocked = 0;
}

/* --------------------------------------------------------- protection */
static CyBool_t overlaps(uint32_t a, uint32_t n, uint32_t base, uint32_t size)
{
    return (a < base + size) && (base < a + n);
}

uint16_t flash_check_write(uint32_t addr, uint32_t n)
{
    if (n == 0 || addr >= XQ_FLASH_SIZE || n > XQ_FLASH_SIZE - addr)
        return XQ_ERR_BAD_VALUE;
    if (overlaps(addr, n, XQ_FLASH_FX3_IMAGE, XQ_FLASH_FX3_IMAGE_SIZE) &&
        !(unlocked & XQ_FLASH_REGION_FX3))
        return XQ_ERR_FLASH_PROTECTED;
    if (overlaps(addr, n, XQ_FLASH_DEVINFO, XQ_FLASH_SECTOR) &&
        !(unlocked & XQ_FLASH_REGION_DEVINFO))
        return XQ_ERR_FLASH_PROTECTED;
    if (overlaps(addr, n, XQ_FLASH_FPGA_SLOT0, XQ_FLASH_FPGA_SLOT_SIZE) &&
        !(unlocked & XQ_FLASH_REGION_SLOT0))
        return XQ_ERR_FLASH_PROTECTED;
    return XQ_ERR_OK;
}

uint16_t flash_unlock(uint16_t key, uint16_t regions)
{
    if (key != XQ_FLASH_UNLOCK_KEY)
        return XQ_ERR_BAD_VALUE;
    if (regions & ~(XQ_FLASH_REGION_FX3 | XQ_FLASH_REGION_DEVINFO | XQ_FLASH_REGION_SLOT0))
        return XQ_ERR_BAD_VALUE;
    unlocked |= regions;
    return XQ_ERR_OK;
}

/* -------------------------------------------------------- operations */
uint16_t flash_read(uint32_t addr, uint8_t *buf, uint32_t n)
{
    CyU3PReturnStatus_t st;
    if (n == 0 || addr >= XQ_FLASH_SIZE || n > XQ_FLASH_SIZE - addr)
        return XQ_ERR_BAD_VALUE;
    spi_lock();
    spi_select_flash(CyTrue);
    st = cmd_addr(CMD_READ, addr);
    if (st == CY_U3P_SUCCESS)
        st = rx(buf, n);
    spi_select_flash(CyFalse);
    spi_unlock();
    return st == CY_U3P_SUCCESS ? XQ_ERR_OK : XQ_ERR_FLASH;
}

uint16_t flash_write(uint32_t addr, const uint8_t *buf, uint32_t n)
{
    uint16_t err = flash_check_write(addr, n);
    if (err != XQ_ERR_OK)
        return err;
    spi_lock();
    while (n > 0) {
        uint32_t chunk = XQ_FLASH_PAGE - (addr % XQ_FLASH_PAGE);   /* stay in the page */
        if (chunk > n)
            chunk = n;
        write_enable();
        spi_select_flash(CyTrue);
        cmd_addr(CMD_PP, addr);
        tx(buf, chunk);
        spi_select_flash(CyFalse);
        err = wait_ready(PP_TIMEOUT_MS);
        if (err != XQ_ERR_OK)
            break;
        addr += chunk;
        buf += chunk;
        n -= chunk;
    }
    spi_unlock();
    return err;
}

uint16_t flash_erase_sector(uint32_t addr)
{
    uint16_t err;
    addr &= ~(XQ_FLASH_SECTOR - 1);
    err = flash_check_write(addr, XQ_FLASH_SECTOR);
    if (err != XQ_ERR_OK)
        return err;
    spi_lock();
    write_enable();
    spi_select_flash(CyTrue);
    cmd_addr(CMD_SE4K, addr);
    spi_select_flash(CyFalse);
    err = wait_ready(SE_TIMEOUT_MS);
    spi_unlock();
    return err;
}

uint16_t flash_info(uint8_t out[16])
{
    uint32_t i;
    CyU3PMemSet(out, 0, 16);
    for (i = 0; i < 3; i++)
        out[i] = flash_jedec[i];
    for (i = 0; i < 8; i++)
        out[8 + i] = flash_uid[i];
    return XQ_ERR_OK;
}
