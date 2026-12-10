/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * FPGA command channel (PROTOCOL.md 4.2): register operations over GPIF II
 * threads 2 and 3. All functions return an XQ_ERR_* code.
 */
#ifndef XQFW_FPGA_CMD_H
#define XQFW_FPGA_CMD_H

#include "xqfw.h"

#define XQ_CMD_TIMEOUT_MS   200

/* Execute n records (1..XQ_CMD_MAX_RECORDS) in order. READ results go to
 * reads[] (may be NULL if there is no READ record; at most max_reads).
 * *fpga_status receives the response status word (may be NULL). */
uint16_t fpga_cmd_exec(const xq_record_t *rec, uint16_t n,
                       uint32_t *reads, uint16_t max_reads,
                       uint32_t *fpga_status);

uint16_t fpga_reg_read(uint16_t addr, uint32_t *value);
uint16_t fpga_reg_write(uint16_t addr, uint32_t value);
uint16_t fpga_reg_read_block(uint16_t addr, uint16_t n, uint32_t *values);

/* Status of the last failed command (REG_LIST), for diagnostics. */
extern uint32_t fpga_cmd_last_status;

#endif
