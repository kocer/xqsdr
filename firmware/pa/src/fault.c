/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only */
#include "fault.h"
#include "cal.h"
#include <string.h>

#define OC_CLASS_MA   2300.0f   /* hardware trip 2.58 A per device (sheet 04) */
#define OT_CLASS_C10  505.0f    /* hardware trip 52.5 C */
#define REFL_CLASS    0.8f      /* fraction of the reflected-power trip level */

void fault_init(struct fault *f)
{
    memset(f, 0, sizeof *f);
    f->state = FS_SELFTEST;
}

uint16_t fault_classify(const struct fault_snapshot *s)
{
    uint16_t c = 0;
    if (s->refl_det_mv >= REFL_CLASS * (float)CAL(REFL_TRIP_MV))
        c |= FAULT_C_REFL;
    if (s->i1_ma >= OC_CLASS_MA)
        c |= FAULT_C_OC1;
    if (s->i2_ma >= OC_CLASS_MA)
        c |= FAULT_C_OC2;
    if (s->t_hs_c10 >= OT_CLASS_C10)
        c |= FAULT_C_OT;
    if (s->ntc_open)
        c |= FAULT_C_NTC_OPEN;
    if (!c)
        c = FAULT_C_OVP_OR_UNKNOWN;
    return c;
}

static void go(struct fault *f, enum fault_state s, uint32_t now)
{
    f->state = s;
    f->since = now;
}

unsigned fault_recent_trips(const struct fault *f, uint32_t now)
{
    uint32_t win = (uint32_t)CAL(TRIP_WINDOW_S) * 1000u;
    unsigned n = 0;
    for (unsigned i = 0; i < f->trip_n; i++)
        if ((uint32_t)(now - f->trip_t[i]) < win)
            n++;
    return n;
}

static void trip(struct fault *f, const struct fault_in *in)
{
    f->cause = fault_classify(&in->snap);
    f->trip_t[f->trips_total % FAULT_TRIP_HIST] = in->now;
    if (f->trip_n < FAULT_TRIP_HIST)
        f->trip_n++;
    f->trips_total++;
    if (f->cause & (FAULT_C_REFL | FAULT_C_OVP_OR_UNKNOWN)) {
        f->penalty_until = in->now + (uint32_t)CAL(TRIP_PENALTY_S) * 1000u;
        f->penalty_valid = true;
    }
    go(f, FS_TRIPPED, in->now);
}

void fault_selftest_done(struct fault *f, bool ok, uint32_t now)
{
    if (f->state != FS_SELFTEST)
        return;
    if (ok)
        go(f, FS_REARM_CHECK, now);
}

void fault_lockout(struct fault *f, uint16_t why, uint32_t now)
{
    f->soft_seen |= why;
    go(f, FS_LOCKOUT, now);
}

bool fault_mcu_en(const struct fault *f)
{
    return f->state == FS_ARMED || f->state == FS_TRIPPED || f->state == FS_REARM_CHECK;
}

bool fault_penalty(const struct fault *f, uint32_t now)
{
    return f->penalty_valid && (int32_t)(f->penalty_until - now) > 0;
}

/* PA_FAULT read after the given time (not a stale read). */
static bool fresh_fault(const struct fault_in *in, uint32_t after)
{
    return in->pins_valid && in->pa_fault && (int32_t)(in->pins_ms - after) > 0;
}

bool fault_tick(struct fault *f, const struct fault_in *in)
{
    uint32_t now = in->now;
    uint16_t soft = in->soft & FAULT_SOFT_MASK;
    if (in->ptt_act)
        f->ptt_off_since = now;
    bool ptt_quiet = !in->ptt_act && (uint32_t)(now - f->ptt_off_since) >= FAULT_REARM_PTT_OFF_MS;

    if (soft & FAULT_SOFT_LOCK && f->state != FS_LOCKOUT && f->state != FS_SELFTEST) {
        fault_lockout(f, soft & FAULT_SOFT_LOCK, now);
        return false;
    }

    switch (f->state) {
    case FS_SELFTEST:
    case FS_LOCKOUT:
        break;

    case FS_ARMED:
        if (fresh_fault(in, f->since)) {
            trip(f, in);
        } else if (soft) {
            f->soft_seen = soft;
            f->soft_clear_since = now;
            go(f, FS_SOFT_OFF, now);
        }
        break;

    case FS_TRIPPED:
        if (f->cause & (FAULT_C_OC1 | FAULT_C_OC2 | FAULT_C_NTC_OPEN) ||
            fault_recent_trips(f, now) >= (unsigned)CAL(TRIP_MAX_COUNT)) {
            go(f, FS_LOCKOUT, now);
        } else if (ptt_quiet && !soft &&
                   (!(f->cause & FAULT_C_OT) || in->t_hs_c10 < (float)CAL(T_REARM_C10))) {
            go(f, FS_REARM_LOW, now);
        }
        break;

    case FS_REARM_LOW:
        if ((uint32_t)(now - f->since) >= FAULT_REARM_LOW_MS)
            go(f, FS_REARM_CHECK, now);
        break;

    case FS_REARM_CHECK:
        if (fresh_fault(in, f->since)) {
            trip(f, in);            /* trip still present: counts as a new trip */
        } else if (soft) {
            f->soft_seen = soft;
            f->soft_clear_since = now;
            go(f, FS_SOFT_OFF, now);
        } else if ((uint32_t)(now - f->since) >= FAULT_REARM_CHECK_MS &&
                   in->pins_valid && (int32_t)(in->pins_ms - f->since) > 0) {
            go(f, FS_ARMED, now);
        }
        break;

    case FS_SOFT_OFF:
        if (soft) {
            f->soft_seen |= soft;
            f->soft_clear_since = now;
        } else if (ptt_quiet && (uint32_t)(now - f->soft_clear_since) >= FAULT_SOFT_CLEAR_MS) {
            go(f, FS_REARM_CHECK, now);     /* PA_MCU_EN was low: latch is clear */
        }
        break;
    }
    return fault_mcu_en(f);
}

enum fault_reset_result fault_host_reset(struct fault *f, const struct fault_in *in)
{
    if (in->ptt_act)
        return FR_BUSY_TX;
    if (f->state == FS_SELFTEST)
        return FR_NOT_READY;
    if (in->t_hs_c10 >= (float)CAL(T_REARM_C10))
        return FR_NOT_READY;
    if (in->soft & FAULT_SOFT_MASK & ~FAULT_SOFT_LOCK)
        return FR_NOT_READY;
    f->trip_n = 0;
    f->penalty_valid = false;
    f->cause = 0;
    f->soft_seen = 0;
    go(f, FS_REARM_LOW, in->now);
    return FR_OK;
}

uint16_t fault_word(const struct fault *f, uint16_t soft_now)
{
    uint16_t w = soft_now & FAULT_SOFT_MASK;
    switch (f->state) {
    case FS_TRIPPED:
    case FS_REARM_LOW:
    case FS_REARM_CHECK:
        w |= FAULT_HW_TRIP | f->cause;
        break;
    case FS_LOCKOUT:
        w |= FAULT_LOCKOUT | f->cause | f->soft_seen;
        if (f->cause)
            w |= FAULT_HW_TRIP;
        break;
    case FS_SOFT_OFF:
        w |= f->soft_seen;
        break;
    default:
        break;
    }
    return w;
}
