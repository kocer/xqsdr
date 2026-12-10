/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * ECP5 configuration over slave SPI (PROTOCOL.md 11.2). Functions return
 * an XQ_ERR_* code.
 */
#ifndef XQFW_FPGA_CFG_H
#define XQFW_FPGA_CFG_H

#include "xqfw.h"

/* Bitstreams up to this size are copied into FX3 RAM first and sent in
 * one slave SPI burst (README 6.1: the SPI bus is shared with the flash).
 * A compressed bitstream (ecppack --compress) is expected to fit. */
#ifndef XQFW_CFG_STAGE_MAX
#define XQFW_CFG_STAGE_MAX  XQ_FLASH_SLOT_RAM_MAX
#endif

/* Start-up: slot 1 if valid, else slot 0 (sets xq.fpga_source). */
void fpga_cfg_boot(void);

/* FPGA_BOOT_SLOT. */
uint16_t fpga_cfg_from_slot(uint8_t slot);

/* FPGA_LOAD_BEGIN / DATA / END (bitstream sent by the host). */
uint16_t fpga_cfg_host_begin(uint32_t length, uint32_t crc32);
uint16_t fpga_cfg_host_data(const uint8_t *p, uint32_t n);
uint16_t fpga_cfg_host_end(void);

#endif
