/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only */
#include "bias.h"
#include "cal.h"

#define ISNS_V_PER_A 0.4f
#define TRIM_GAIN    0.25f      /* per 10 ms step: settles in about 100 ms */
#define TRIM_MIN_MA  300.0f     /* no trim below this setpoint */

void bias_init(struct bias *b, float trim)
{
    b->trim = trim;
    b->duty = 0;
    b->want = 0;
    b->en_prev = false;
    b->en_since = 0;
    b->last_trim = 0;
    b->flags = 0;
}

uint16_t bias_duty_nominal(float idq_ma, float vdda_mv)
{
    if (idq_ma <= 0.0f || vdda_mv <= 0.0f)
        return 0;
    float set_v = idq_ma * 1e-3f * ISNS_V_PER_A;
    float full_v = vdda_mv * 1e-3f * (float)CAL(BIAS_DIV_PPM) * 1e-6f;
    float d = set_v / full_v * (float)BIAS_PWM_PERIOD;
    if (d > 65535.0f)
        d = 65535.0f;
    return (uint16_t)(d + 0.5f);
}

static float absf(float x) { return x < 0.0f ? -x : x; }

uint16_t bias_tick(struct bias *b, uint32_t now, float idq, float vdda, bool en,
                   float i1, float i2)
{
    if (en && !b->en_prev) {
        b->en_since = now;
        b->last_trim = now;
    }
    b->en_prev = en;

    /* trim */
    bool settled = en && (uint32_t)(now - b->en_since) >= BIAS_SETTLE_MS;
    if (settled && b->duty == b->want && idq >= TRIM_MIN_MA &&
        (uint32_t)(now - b->last_trim) >= BIAS_TRIM_EVERY_MS) {
        b->last_trim = now;
        float mean = 0.5f * (i1 + i2);
        float err = (idq - mean) / idq;
        if (absf(i1 - i2) > 0.25f * idq)
            b->flags |= BIAS_F_IMBALANCE;
        if (absf(err) > 0.30f) {
            b->flags |= BIAS_F_SERVO;
        } else {
            b->trim *= 1.0f + TRIM_GAIN * err;
            if (b->trim > BIAS_TRIM_MAX) {
                b->trim = BIAS_TRIM_MAX;
                b->flags |= BIAS_F_TRIM_RANGE;
            } else if (b->trim < BIAS_TRIM_MIN) {
                b->trim = BIAS_TRIM_MIN;
                b->flags |= BIAS_F_TRIM_RANGE;
            }
        }
    }

    /* setpoint */
    float w = (float)bias_duty_nominal(idq, vdda) * b->trim;
    uint16_t want;
    if (w > (float)BIAS_DUTY_MAX) {
        want = BIAS_DUTY_MAX;
        b->flags |= BIAS_F_LIMIT;
    } else {
        want = (uint16_t)(w + 0.5f);
    }
    b->want = want;

    /* ramp only while the bias is on */
    if (!en) {
        b->duty = want;
    } else if (b->duty < want) {
        b->duty = (uint16_t)(((unsigned)(want - b->duty) > BIAS_RAMP_PER_MS) ? b->duty + BIAS_RAMP_PER_MS : want);
    } else if (b->duty > want) {
        b->duty = (uint16_t)(((unsigned)(b->duty - want) > BIAS_RAMP_PER_MS) ? b->duty - BIAS_RAMP_PER_MS : want);
    }
    return b->duty;
}
