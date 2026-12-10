/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * Over-temperature derating and fan control (pure logic).
 *
 * Class A: the heat is mostly Idq x VDD (22 W per device at idle,
 * DECISIONS.md 6.1); a lower RF drive does NOT lower the heat. So the
 * derating lowers Idq (linear from T_DERATE_START to T_DERATE_END, down
 * to IDQ_DERATE_MIN), and the power limit follows the lower Idq (class A
 * limit, plimit.c). At T_STOP the power limit is 0. The hardware trip at
 * 52.5 C (sheet 04) stays the last protection.
 *
 * Fan (sheet 07): 12 V fan on PA_VIN through a low-side switch. The mean
 * fan voltage is duty x PA_VIN; the firmware keeps it at or below
 * FAN_MAX_MV (12 V). With PA_VIN not known (reading below VIN_MIN_MV),
 * the duty is computed for 16 V (the lowest duty, the safe direction for
 * the fan).
 */
#ifndef THERMAL_H
#define THERMAL_H
#include <stdbool.h>
#include <stdint.h>

float thermal_idq_ma(float t_hs_c10, float host_idq_ma);

struct fan {
    bool on;
    uint32_t override_mv;   /* 0 = automatic */
};

/* Fan target mean voltage (mV). */
float fan_target_mv(struct fan *f, float t_hs_c10, bool tx_active);
/* PWM duty in 1/1000 for a target mean voltage and PA_VIN. */
uint16_t fan_duty_pm(float target_mv, float vin_mv);

#endif
