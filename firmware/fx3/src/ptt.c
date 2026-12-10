/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * Transmit safety (PROTOCOL.md 10.1 rules 1-4, 10.3 reason codes).
 *
 * TX PERMIT (GPIO27 = FX3_FPGA_MODE) rules:
 *   - High only between a valid PTT_ARM and disarm, while the heartbeat is
 *     fresh.
 *   - Low at once (in the callback context, before any FPGA access) on
 *     heartbeat expiry, USB reset / suspend / disconnect / SETCONF 0,
 *     FPGA reconfiguration and disarm.
 *   - At an FX3 reset the GPIO is high impedance; the FPGA pull-down gives
 *     "no permit". The watchdog (main.c) resets a firmware that stops.
 * The FPGA registers PTT_ARM / PTT_HEARTBEAT / PTT_CTRL get the same
 * state, so that the FPGA heartbeat timer also runs.
 */
#include "ptt.h"
#include "fpga_cmd.h"

static CyU3PTimer hb_timer;
static volatile CyBool_t armed;
static volatile CyBool_t ptt_req;
static volatile uint8_t last_reason;
static uint16_t hb_timeout_ms;
static volatile uint32_t last_hb_ms;
static CyBool_t hb_seen;

static void permit(CyBool_t on)
{
    CyU3PGpioSetValue(XQ_GPIO_TX_PERMIT, on);
}

/* Timer thread context: no FPGA access here. */
static void hb_timer_cb(uint32_t arg)
{
    (void)arg;
    if (!armed)
        return;
    permit(CyFalse);
    CyU3PEventSet(&xq_app_event, XQ_EVT_HB_EXPIRED, CYU3P_EVENT_OR);
}

void ptt_init(void)
{
    armed = CyFalse;
    ptt_req = CyFalse;
    last_reason = XQ_PTTR_NONE;
    hb_seen = CyFalse;
    permit(CyFalse);
    /* One-shot timer, started by ptt_arm. Ticks are ms (SDK default). */
    CyU3PTimerCreate(&hb_timer, hb_timer_cb, 0, 1000, 0, CYU3P_NO_ACTIVATE);
}

static void hb_restart(void)
{
    CyU3PTimerStop(&hb_timer);
    CyU3PTimerModify(&hb_timer, hb_timeout_ms, 0);
    CyU3PTimerStart(&hb_timer);
    last_hb_ms = CyU3PGetTime();
    hb_seen = CyTrue;
}

void ptt_force_off(uint8_t reason)
{
    CyBool_t was = armed || ptt_req;

    permit(CyFalse);                    /* hardware path first */
    CyU3PTimerStop(&hb_timer);
    armed = CyFalse;
    ptt_req = CyFalse;
    if (was)
        last_reason = reason;
    if (xq.fpga_done) {
        /* RF drive off and disarm in the FPGA. Errors are ignored here:
         * TX PERMIT low already stops the transmitter in the FPGA. */
        xq_record_t r[2] = {
            { XQ_REG_PTT_CTRL, XQ_OP_WRITE, 0 },
            { XQ_REG_PTT_ARM, XQ_OP_WRITE, 0 },
        };
        (void)fpga_cmd_exec(r, 2, NULL, 0, NULL);
    }
}

uint16_t ptt_arm(uint16_t key, uint16_t timeout_ms)
{
    uint16_t err;

    if (key == 0) {
        ptt_force_off(XQ_PTTR_DISARM);
        return XQ_ERR_OK;
    }
    if (key != XQ_PTT_ARM_KEY || timeout_ms < XQ_PTT_HB_MIN_MS ||
        timeout_ms > XQ_PTT_HB_MAX_MS)
        return XQ_ERR_BAD_VALUE;
    if (!xq.fpga_done)
        return XQ_ERR_FPGA_NOT_CONFIGURED;

    hb_timeout_ms = timeout_ms;
    {
        xq_record_t r[2] = {
            { XQ_REG_PTT_ARM, XQ_OP_WRITE, XQ_PTT_ARM_REG_KEY | timeout_ms },
            { XQ_REG_PTT_HEARTBEAT, XQ_OP_WRITE, 0 },
        };
        err = fpga_cmd_exec(r, 2, NULL, 0, NULL);
    }
    if (err != XQ_ERR_OK) {
        ptt_force_off(XQ_PTTR_DISARM);
        return err;
    }
    armed = CyTrue;
    hb_restart();                       /* arming counts as the first heartbeat */
    permit(CyTrue);
    return XQ_ERR_OK;
}

uint16_t ptt_heartbeat(uint16_t seq)
{
    (void)seq;
    if (!armed)
        return XQ_ERR_OK;               /* status only, nothing to refresh */
    hb_restart();
    return fpga_reg_write(XQ_REG_PTT_HEARTBEAT, seq);
}

uint16_t ptt_request(CyBool_t on)
{
    uint32_t st = 0;
    uint16_t err;

    if (!on) {
        ptt_req = CyFalse;
        last_reason = XQ_PTTR_HOST;
        return xq.fpga_done ? fpga_reg_write(XQ_REG_PTT_CTRL, 0) : XQ_ERR_OK;
    }
    if (!armed) {
        last_reason = XQ_PTTR_NOT_ARMED;
        return XQ_ERR_PTT_REFUSED;
    }
    if (CyU3PGetTime() - last_hb_ms > hb_timeout_ms) {
        /* The timer is about to fire; refuse now. */
        last_reason = XQ_PTTR_HEARTBEAT;
        return XQ_ERR_PTT_REFUSED;
    }
    err = fpga_reg_write(XQ_REG_PTT_CTRL, 1);
    if (err != XQ_ERR_OK)
        return err;
    /* The FPGA checks its own conditions (10.1 rule 5) at once and sets
     * TX_ON, or records a refusal reason in bits 23:16. */
    err = fpga_reg_read(XQ_REG_PTT_STATUS, &st);
    if (err != XQ_ERR_OK)
        return err;
    if (!(st & XQ_PTTST_TX_ON)) {
        last_reason = (uint8_t)((st >> 16) & 0xFF);
        (void)fpga_reg_write(XQ_REG_PTT_CTRL, 0);
        return XQ_ERR_PTT_REFUSED;
    }
    ptt_req = CyTrue;
    return XQ_ERR_OK;
}

/* USB driver thread context. */
void ptt_usb_lost(void)
{
    permit(CyFalse);
    CyU3PEventSet(&xq_app_event, XQ_EVT_USB_LOST, CYU3P_EVENT_OR);
}

void ptt_handle_heartbeat_expired(void)
{
    if (armed)
        ptt_force_off(XQ_PTTR_HEARTBEAT);
}

void ptt_fpga_dropped(uint8_t reason, uint32_t ptt_status)
{
    ptt_req = CyFalse;
    last_reason = reason;
    /* The FPGA disarmed itself (heartbeat lost, disarm): disarm here too,
     * so that TX PERMIT and the FX3 state agree. Other reasons (TOT, DC
     * lost, interlock, LO unlock) keep the arm; the host decides. */
    if (!(ptt_status & XQ_PTTST_ARMED))
        ptt_force_off(reason);
}

CyBool_t ptt_armed(void)      { return armed; }
CyBool_t ptt_requested(void)  { return ptt_req; }
uint8_t ptt_last_reason(void) { return last_reason; }

uint32_t ptt_heartbeat_age_ms(void)
{
    if (!hb_seen)
        return 0xFFFFFFFFu;
    return CyU3PGetTime() - last_hb_ms;
}
