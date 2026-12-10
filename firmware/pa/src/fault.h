/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * Fault latch policy and PA_MCU_EN (sheet 04). Pure logic.
 *
 * Hardware: any LM339 trip (reflected power, over-current per device,
 * heat-sink over-temperature 52.5 C, open NTC, drain over-voltage) sets
 * the 74LVC1G74 latch: PA_FAULT high, PA_TX_EN low, interlock loop open.
 * PA_MCU_EN low clears the latch (/CLR); with a trip still present the
 * latch sets again at once when PA_MCU_EN goes high. PA_MCU_EN low also
 * opens the interlock loop (main board PTT driver off).
 * The MCU sees only PA_FAULT (TCA9534 P5), not the trip source: the cause
 * comes from the ADC peak values of the last ms before the trip
 * (FAULT_C_OVP_OR_UNKNOWN when no measured value explains it: the drain
 * over-voltage comparator has no ADC input).
 *
 * Policy:
 *  - Reset: PA_MCU_EN low until the self-test passes (app.c).
 *  - Over-current (either device) or open NTC: LOCKOUT (host FAULT_RESET).
 *  - Over-temperature: re-arm when PTT is off and the heat sink is below
 *    T_REARM.
 *  - Reflected power, drain over-voltage, unknown: re-arm when PTT has been
 *    off for FAULT_REARM_PTT_OFF_MS; TRIP_MAX_COUNT trips within
 *    TRIP_WINDOW_S give LOCKOUT. After each of these trips the power limit
 *    has TRIP_PENALTY_DB10 less for TRIP_PENALTY_S.
 *  - Never re-arm while PTT is active.
 *  - Re-arm: PA_MCU_EN low for FAULT_REARM_LOW_MS, then high; after
 *    FAULT_REARM_CHECK_MS PA_FAULT must be low, else it counts as a new trip.
 *  - Soft faults (firmware, PA_MCU_EN low while present): PA_VIN outside
 *    VIN_MIN..VIN_MAX, expander not readable, overdrive. They clear
 *    FAULT_SOFT_CLEAR_MS after the condition with PTT off. Idle drain
 *    current (bias kill failed) and repeated watchdog resets: LOCKOUT.
 *  - Host FAULT_RESET (PTT off): clears LOCKOUT and the trip history,
 *    then re-arms (refused while over-temperature or a soft fault is
 *    present).
 */
#ifndef FAULT_H
#define FAULT_H
#include <stdbool.h>
#include <stdint.h>

#define FAULT_REARM_PTT_OFF_MS 200u
#define FAULT_REARM_LOW_MS     5u
#define FAULT_REARM_CHECK_MS   20u
#define FAULT_SOFT_CLEAR_MS    500u
#define FAULT_TRIP_HIST        8u

/* Cause and flag bits (STATUS "fault" word, PROTOCOL.md). */
enum fault_bits {
    FAULT_HW_TRIP          = 1u << 0,   /* hardware latch was set */
    FAULT_C_REFL           = 1u << 1,
    FAULT_C_OC1            = 1u << 2,
    FAULT_C_OC2            = 1u << 3,
    FAULT_C_OT             = 1u << 4,
    FAULT_C_NTC_OPEN       = 1u << 5,
    FAULT_C_OVP_OR_UNKNOWN = 1u << 6,
    FAULT_LOCKOUT          = 1u << 7,
    FAULT_S_VIN_HIGH       = 1u << 8,
    FAULT_S_VIN_LOW        = 1u << 9,
    FAULT_S_IO             = 1u << 10,  /* TCA9534 not readable */
    FAULT_S_OVERDRIVE      = 1u << 11,
    FAULT_S_IDLE_CURRENT   = 1u << 12,  /* drain current without PA_TX_EN */
    FAULT_S_SELFTEST       = 1u << 13,
    FAULT_S_WDG_REPEAT     = 1u << 14,  /* 3 watchdog resets in a row */
};
#define FAULT_CAUSE_MASK  0x007Eu
#define FAULT_SOFT_MASK   0x7F00u
#define FAULT_SOFT_LOCK   (FAULT_S_IDLE_CURRENT | FAULT_S_WDG_REPEAT)

enum fault_state {
    FS_SELFTEST = 0,   /* PA_MCU_EN low, self-test not passed */
    FS_ARMED,          /* PA_MCU_EN high, no fault */
    FS_TRIPPED,        /* hardware latch set, waiting for the re-arm rule */
    FS_REARM_LOW,      /* PA_MCU_EN low pulse */
    FS_REARM_CHECK,    /* PA_MCU_EN high, check PA_FAULT */
    FS_SOFT_OFF,       /* soft fault: PA_MCU_EN low */
    FS_LOCKOUT,        /* PA_MCU_EN low until host FAULT_RESET */
};

/* ADC peaks of the last ms before the trip was seen (cause guess). */
struct fault_snapshot {
    float refl_det_mv;   /* detector reading above zero */
    float i1_ma, i2_ma;
    float t_hs_c10;
    bool ntc_open;
};

struct fault_in {
    uint32_t now;
    bool pins_valid;
    uint32_t pins_ms;       /* time of the expander read */
    bool pa_fault;
    bool ptt_act;
    float t_hs_c10;
    uint16_t soft;          /* FAULT_S_* conditions present now */
    struct fault_snapshot snap;
};

struct fault {
    enum fault_state state;
    uint32_t since;
    uint32_t ptt_off_since;
    uint32_t soft_clear_since;
    uint16_t cause;         /* cause of the last trip (FAULT_C_*) */
    uint16_t soft_seen;     /* soft faults that caused FS_SOFT_OFF / lockout */
    uint32_t trip_t[FAULT_TRIP_HIST];
    uint8_t trip_n;         /* entries used in trip_t */
    uint16_t trips_total;
    uint32_t penalty_until;
    bool penalty_valid;
};

void fault_init(struct fault *f);
uint16_t fault_classify(const struct fault_snapshot *s);
/* Self-test result (app.c). ok: arm. */
void fault_selftest_done(struct fault *f, bool ok, uint32_t now);
/* Force lockout (watchdog repeat). */
void fault_lockout(struct fault *f, uint16_t why, uint32_t now);
/* Call every ms; returns the wanted PA_MCU_EN level. */
bool fault_tick(struct fault *f, const struct fault_in *in);
enum fault_reset_result { FR_OK = 0, FR_BUSY_TX, FR_NOT_READY };
enum fault_reset_result fault_host_reset(struct fault *f, const struct fault_in *in);
bool fault_mcu_en(const struct fault *f);
bool fault_penalty(const struct fault *f, uint32_t now);
unsigned fault_recent_trips(const struct fault *f, uint32_t now);
/* Fault word for STATUS: cause | lockout | soft faults present. */
uint16_t fault_word(const struct fault *f, uint16_t soft_now);

#endif
