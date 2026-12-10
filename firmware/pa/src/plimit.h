/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * Firmware forward-power limit (DECISIONS.md 6.2, "FIRMWARE VIN AND VSWR
 * LIMIT"). The PA board has no drive control: the limit goes to the main
 * board in each STATUS reply, and the main board scales its drive. The PA
 * MCU enforces it only as a backstop (OVERDRIVE soft fault, app.c).
 *
 * The drain peak is PA_VIN + RF swing; the drain over-voltage trip is at
 * 29.2 V (28.9-29.5 V). Reductions in dB, added:
 *   - PA_VIN table (VIN_DR_*), start 0 dB at 14.0 V, -1 dB/V above,
 *   - reflection coefficient table (VSWR_DR_*),
 *   - trip penalty (TRIP_PENALTY_DB10) for TRIP_PENALTY_S after a
 *     reflected-power or drain over-voltage trip.
 * Caps (minimum of): host limit, band maximum PMAX_Bn, class A limit
 * PMAX x (Idq / IDQ_FULL)^2 (the RF peak drain current must stay below
 * Idq), 0 W at or above T_STOP, 0 W for band code 0 or an uncertain band.
 */
#ifndef PLIMIT_H
#define PLIMIT_H
#include <stdbool.h>
#include <stdint.h>

enum plimit_reason {
    PL_HOST    = 1u << 0,
    PL_BAND    = 1u << 1,    /* band maximum below 15 W */
    PL_VIN     = 1u << 2,
    PL_VSWR    = 1u << 3,
    PL_PENALTY = 1u << 4,
    PL_IDQ     = 1u << 5,    /* class A limit from the (derated) Idq */
    PL_TEMP    = 1u << 6,    /* T_STOP */
    PL_NOBAND  = 1u << 7,    /* band code 0 or not known */
    PL_FAULT   = 1u << 8,    /* PA not armed */
};

struct plimit_in {
    float vin_mv;
    float gamma_pm;          /* |reflection coefficient| x 1000 */
    unsigned band;           /* 1-7; 0 = no filter */
    bool band_known;         /* false: band latch state not known (race) */
    uint32_t host_mw;
    float idq_ma;            /* Idq setpoint in use */
    float t_hs_c10;
    bool penalty;
    bool armed;
};

struct plimit_out {
    uint32_t limit_mw;
    uint16_t reasons;        /* enum plimit_reason: terms that reduce the limit */
    int16_t derate_db10;     /* sum of the dB reductions */
};

void plimit_compute(const struct plimit_in *in, struct plimit_out *out);

#endif
