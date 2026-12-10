/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * FPGA command channel (PROTOCOL.md 4.2).
 * Command buffer (thread 2): u16 0xC3A5, u16 n, u32 seq, n x 8-byte record.
 * Response buffer (thread 3): u16 0xC3A6, u16 m, u32 seq, u32 status,
 * m x u32 read data.
 */
#include "fpga_cmd.h"
#include "dma.h"

uint32_t fpga_cmd_last_status;
static uint32_t cmd_seq;

static void put16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static void put32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24);
}
static uint16_t get16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static uint32_t get32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

uint16_t fpga_cmd_exec(const xq_record_t *rec, uint16_t n,
                       uint32_t *reads, uint16_t max_reads,
                       uint32_t *fpga_status)
{
    CyU3PDmaBuffer_t buf;
    CyU3PReturnStatus_t st;
    uint16_t i, nreads = 0, m;
    uint32_t seq, status;
    uint8_t *p;

    if (!xq.fpga_done || !xq.gpif_running)
        return XQ_ERR_FPGA_NOT_CONFIGURED;
    if (n == 0 || n > XQ_CMD_MAX_RECORDS)
        return XQ_ERR_BAD_LENGTH;
    for (i = 0; i < n; i++)
        if (rec[i].op == XQ_OP_READ)
            nreads++;
    if (nreads > max_reads || (nreads && reads == NULL))
        return XQ_ERR_BAD_VALUE;

    /* Build and commit the command buffer. */
    st = CyU3PDmaChannelGetBuffer(&dma_cmd, &buf, 10);
    if (st != CY_U3P_SUCCESS)
        return XQ_ERR_FPGA_TIMEOUT;
    seq = ++cmd_seq;
    p = buf.buffer;
    put16(p, XQ_CMD_MAGIC);
    put16(p + 2, n);
    put32(p + 4, seq);
    for (i = 0; i < n; i++) {
        uint8_t *r = p + 8 + 8 * i;
        put16(r, rec[i].addr);
        put16(r + 2, rec[i].op);
        put32(r + 4, rec[i].data);
    }
    st = CyU3PDmaChannelCommitBuffer(&dma_cmd, (uint16_t)(8 + 8 * n), 0);
    if (st != CY_U3P_SUCCESS)
        return XQ_ERR_DMA;

    /* Wait for the response (the FPGA ends it with PKTEND). */
    st = CyU3PDmaChannelGetBuffer(&dma_rsp, &buf, XQ_CMD_TIMEOUT_MS);
    if (st != CY_U3P_SUCCESS) {
        /* The FPGA is not answering: reset both channels, so that a late
         * response does not pair with the next command. */
        CyU3PDmaChannelReset(&dma_cmd);
        CyU3PDmaChannelReset(&dma_rsp);
        CyU3PDmaChannelSetXfer(&dma_cmd, 0);
        CyU3PDmaChannelSetXfer(&dma_rsp, 0);
        return XQ_ERR_FPGA_TIMEOUT;
    }
    p = buf.buffer;
    if (buf.count < 12 || get16(p) != XQ_RSP_MAGIC || get32(p + 4) != seq) {
        CyU3PDmaChannelDiscardBuffer(&dma_rsp);
        return XQ_ERR_FPGA_CMD;
    }
    m = get16(p + 2);
    status = get32(p + 8);
    if (buf.count < (uint16_t)(12 + 4 * m) || m > nreads) {
        CyU3PDmaChannelDiscardBuffer(&dma_rsp);
        return XQ_ERR_FPGA_CMD;
    }
    for (i = 0; i < m; i++)
        reads[i] = get32(p + 12 + 4 * i);
    CyU3PDmaChannelDiscardBuffer(&dma_rsp);

    if (fpga_status)
        *fpga_status = status;
    if (status != 0) {
        fpga_cmd_last_status = status;
        return XQ_ERR_FPGA_CMD;
    }
    return XQ_ERR_OK;
}

uint16_t fpga_reg_read(uint16_t addr, uint32_t *value)
{
    xq_record_t r = { addr, XQ_OP_READ, 0 };
    return fpga_cmd_exec(&r, 1, value, 1, NULL);
}

uint16_t fpga_reg_write(uint16_t addr, uint32_t value)
{
    xq_record_t r = { addr, XQ_OP_WRITE, value };
    return fpga_cmd_exec(&r, 1, NULL, 0, NULL);
}

uint16_t fpga_reg_read_block(uint16_t addr, uint16_t n, uint32_t *values)
{
    xq_record_t r[XQ_REGLIST_MAX];
    uint16_t i;
    if (n == 0 || n > XQ_REGLIST_MAX)
        return XQ_ERR_BAD_LENGTH;
    for (i = 0; i < n; i++) {
        r[i].addr = (uint16_t)(addr + i);
        r[i].op = XQ_OP_READ;
        r[i].data = 0;
    }
    return fpga_cmd_exec(r, n, values, n, NULL);
}
