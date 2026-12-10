/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * W25Q128JV boot flash on the FX3 SPI (SSN = GPIO54). The SPI bus is
 * shared with the ECP5 slave SPI port (CS = GPIO57): spi_lock/spi_unlock
 * give one user at a time. Region protection: PROTOCOL.md 11.1.
 * Functions return an XQ_ERR_* code.
 */
#ifndef XQFW_FLASH_H
#define XQFW_FLASH_H

#include "xqfw.h"

#define XQ_FLASH_SIZE       0x1000000u  /* 16 MB */
#define XQ_FLASH_PAGE       256u
#define XQ_FLASH_SECTOR     4096u
#define XQ_SPI_HZ           25000000u   /* FX3 limit 33 MHz; CHECK at bring-up */

void flash_init(void);                  /* SPI config, IDs, xq.serial */
void spi_lock(void);
void spi_unlock(void);
void spi_select_flash(CyBool_t on);     /* SSN */
void spi_select_fpga(CyBool_t on);      /* GPIO57 */

uint16_t flash_read(uint32_t addr, uint8_t *buf, uint32_t n);
uint16_t flash_write(uint32_t addr, const uint8_t *buf, uint32_t n);   /* page program, splits pages */
uint16_t flash_erase_sector(uint32_t addr);
uint16_t flash_info(uint8_t out[16]);   /* JEDEC ID (3), pad (5), unique ID (8) */

/* FLASH_UNLOCK: region mask XQ_FLASH_REGION_*, until the next reset. */
uint16_t flash_unlock(uint16_t key, uint16_t regions);
/* XQ_ERR_OK if [addr, addr + n) may be changed now. */
uint16_t flash_check_write(uint32_t addr, uint32_t n);

#endif
