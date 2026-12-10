/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * Bias setpoint (firmware/NOTES.md 6, sheet 04). Pure logic.
 *
 * PB4 TIM3_CH1, 64 MHz / 4096 counts (15.6 kHz). PA_BIAS_SET = duty x
 * VDDA x BIAS_DIV (10 k / 50.1 k); each servo holds its drain current at
 * PA_BIAS_SET / 0.4 V/A. 100 % duty = hardware limit (1.647 A nominal).
 *
 * - Nominal duty from the Idq setpoint and the measured VDDA.
 * - Trim at each transmission: when PA_BIAS_EN has been high for
 *   BIAS_SETTLE_MS (servo settled, 30 ms worst case), every 10 ms the trim
 *   factor moves the mean of the two currents to the setpoint. The trim
 *   stays for the next transmission. Range +-10 % (the stack is +-4.7 %).
 * - Duty never above 97 % (NOTES.md 6 rule 2): a setpoint that needs more
 *   sets BIAS_F_LIMIT (sense or servo fault).
 * - Ramp: while the bias is on, a setpoint change (host, temperature
 *   derating, trim) moves the duty by at most BIAS_RAMP_PER_MS counts per
 *   ms. With the bias off (no transmission) the duty jumps: the hardware
 *   kills the bias and the integrator restarts from zero at each PTT, so
 *   no ramp is necessary there (NOTES.md 6 rule 3).
 */
#ifndef BIAS_H
#define BIAS_H
#include <stdbool.h>
#include <stdint.h>

#define BIAS_PWM_PERIOD   4096u
#define BIAS_DUTY_MAX     3973u      /* 97 % */
#define BIAS_SETTLE_MS    40u
#define BIAS_TRIM_EVERY_MS 10u
#define BIAS_RAMP_PER_MS  4u         /* 4 counts = about 1.6 mA of Idq */
#define BIAS_TRIM_MIN     0.90f
#define BIAS_TRIM_MAX     1.10f

enum bias_flag {
    BIAS_F_LIMIT      = 1u << 0,   /* setpoint needs more than 97 % */
    BIAS_F_TRIM_RANGE = 1u << 1,   /* trim at its limit */
    BIAS_F_SERVO      = 1u << 2,   /* mean current more than 30 % off: servo not in regulation */
    BIAS_F_IMBALANCE  = 1u << 3,   /* devices differ by more than 25 % of the setpoint */
};

struct bias {
    float trim;
    uint16_t duty;
    uint16_t want;
    bool en_prev;
    uint32_t en_since;
    uint32_t last_trim;
    uint8_t flags;
};

void bias_init(struct bias *b, float trim);
uint16_t bias_duty_nominal(float idq_ma, float vdda_mv);
/* Call every ms. Returns the PWM compare value (0..BIAS_DUTY_MAX). */
uint16_t bias_tick(struct bias *b, uint32_t now, float idq_ma, float vdda_mv,
                   bool bias_en, float i1_ma, float i2_ma);

#endif
