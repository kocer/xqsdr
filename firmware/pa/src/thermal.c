/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only */
#include "thermal.h"
#include "cal.h"

#define FAN_HYST_C10 30.0f        /* fan off 3 C below FAN_T_ON */
#define VIN_UNKNOWN_MV 16000.0f

float thermal_idq_ma(float t, float host)
{
    float lo = (float)CAL(T_DERATE_START_C10);
    float hi = (float)CAL(T_DERATE_END_C10);
    float imin = (float)CAL(IDQ_DERATE_MIN_MA);
    if (imin > host)
        imin = host;
    if (t <= lo)
        return host;
    if (t >= hi)
        return imin;
    return host + (imin - host) * (t - lo) / (hi - lo);
}

float fan_target_mv(struct fan *f, float t, bool tx)
{
    float fmax = (float)CAL(FAN_MAX_MV);
    if (f->override_mv)
        return (float)f->override_mv < fmax ? (float)f->override_mv : fmax;

    float ton = (float)CAL(FAN_T_ON_C10);
    float tfull = (float)CAL(FAN_T_FULL_C10);
    if (tx || t >= ton)
        f->on = true;
    else if (t < ton - FAN_HYST_C10)
        f->on = false;
    if (!f->on)
        return 0.0f;

    float fmin = (float)CAL(FAN_MIN_MV);
    float v;
    if (t <= ton)
        v = fmin;
    else if (t >= tfull)
        v = fmax;
    else
        v = fmin + (fmax - fmin) * (t - ton) / (tfull - ton);
    if (tx && v < (float)CAL(FAN_TX_MIN_MV))
        v = (float)CAL(FAN_TX_MIN_MV);
    return v > fmax ? fmax : v;
}

uint16_t fan_duty_pm(float target_mv, float vin_mv)
{
    if (target_mv <= 0.0f)
        return 0;
    if (vin_mv < (float)CAL(VIN_MIN_MV))
        vin_mv = VIN_UNKNOWN_MV;
    float d = 1000.0f * target_mv / vin_mv;
    if (d > 1000.0f)
        d = 1000.0f;
    /* duty x PA_VIN <= FAN_MAX_MV, also with rounding */
    uint16_t pm = (uint16_t)d;
    return pm;
}
