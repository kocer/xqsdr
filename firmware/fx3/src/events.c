/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * Event queue for the interrupt endpoint (PROTOCOL.md 12.3). The queue
 * keeps the last 8 events; older ones are counted as lost. Every 10 ms the
 * application thread reads PTT_STATUS and SYS_ERROR and makes events from
 * the changes, then sends queued events if the endpoint has a free buffer.
 */
#include "events.h"
#include "dma.h"
#include "fpga_cmd.h"
#include "ptt.h"

static xq_event_t q[XQ_EVENT_QUEUE];
static uint8_t q_head, q_count;
static uint16_t evt_seq;
static uint32_t lost;
static uint32_t prev_ptt_status, prev_sys_error, prev_sys_status;
static CyBool_t prev_fpga_done;
static uint64_t last_time;              /* FPGA time of the last poll */

void events_init(void)
{
    q_head = q_count = 0;
    evt_seq = 0;
    lost = 0;
    prev_ptt_status = prev_sys_error = prev_sys_status = 0;
    prev_fpga_done = CyFalse;
    last_time = 0;
}

uint32_t events_lost(void)
{
    return lost;
}

void events_push(uint8_t type, uint8_t code, uint32_t value)
{
    xq_event_t *e;
    uint8_t idx;

    if (q_count == XQ_EVENT_QUEUE) {     /* drop the oldest */
        q_head = (uint8_t)((q_head + 1) % XQ_EVENT_QUEUE);
        q_count--;
        lost++;
    }
    idx = (uint8_t)((q_head + q_count) % XQ_EVENT_QUEUE);
    e = &q[idx];
    e->type = type;
    e->code = code;
    e->seq = evt_seq++;
    e->value = value;
    e->time = last_time;
    q_count++;
}

static void send_queued(void)
{
    CyU3PDmaBuffer_t b;

    if (!xq.configured || !dma_usb_ready())
        return;
    while (q_count > 0) {
        /* No wait: if the host does not read, keep the events. */
        if (CyU3PDmaChannelGetBuffer(&dma_evt, &b, CYU3P_NO_WAIT) != CY_U3P_SUCCESS)
            return;
        CyU3PMemCopy(b.buffer, (uint8_t *)&q[q_head], XQ_EVENT_BYTES);
        CyU3PDmaChannelCommitBuffer(&dma_evt, XQ_EVENT_BYTES, 0);
        q_head = (uint8_t)((q_head + 1) % XQ_EVENT_QUEUE);
        q_count--;
    }
}

void events_poll(void)
{
    xq_record_t r[5] = {
        { XQ_REG_PTT_STATUS,   XQ_OP_READ, 0 },
        { XQ_REG_SYS_ERROR,    XQ_OP_READ, 0 },
        { XQ_REG_SYS_STATUS,   XQ_OP_READ, 0 },
        { XQ_REG_TIME_NOW_LO,  XQ_OP_READ, 0 },
        { XQ_REG_TIME_NOW_HI,  XQ_OP_READ, 0 },
    };
    uint32_t v[5];
    uint32_t newerr, changed;

    if (xq.fpga_done != prev_fpga_done) {
        prev_fpga_done = xq.fpga_done;
        events_push(XQ_EVT_FPGA, 0, xq.fpga_done ? XQ_FX3F_FPGA_DONE : 0);
    }
    if (xq.fpga_done && !xq.loading &&
        fpga_cmd_exec(r, 5, v, 5, NULL) == XQ_ERR_OK) {
        last_time = ((uint64_t)v[4] << 32) | v[3];

        /* Transmitter went off without a host request. */
        if ((prev_ptt_status & XQ_PTTST_TX_ON) && !(v[0] & XQ_PTTST_TX_ON))
            events_push(XQ_EVT_PTT_OFF, (uint8_t)((v[0] >> 8) & 0xFF), v[0]);
        prev_ptt_status = v[0];

        newerr = v[1] & ~prev_sys_error;
        if (newerr)
            events_push(XQ_EVT_ERROR, 0, newerr);
        prev_sys_error = v[1];

        changed = v[2] ^ prev_sys_status;
        if (changed & (XQ_SYSST_PPS_PRESENT | XQ_SYSST_GPS_DISCIPLINED))
            events_push(XQ_EVT_GPS, 0, v[2]);
        if (changed & XQ_SYSST_PA_INTERLOCK)
            events_push(XQ_EVT_PA, 0, v[2]);
        prev_sys_status = v[2];

        /* The FPGA dropped transmit on its own: keep the FX3 state the
         * same (ptt.c decides if this also disarms). */
        if (ptt_requested() && !(v[0] & XQ_PTTST_TX_ON))
            ptt_fpga_dropped((uint8_t)((v[0] >> 8) & 0xFF), v[0]);
    }
    send_queued();
}
