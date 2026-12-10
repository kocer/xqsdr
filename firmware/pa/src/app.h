/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * PA MCU application: self-test, measurement, fault policy, band, bias,
 * power limit, fan, RS-485 commands (PROTOCOL.md).
 */
#ifndef APP_H
#define APP_H
#include <stdbool.h>
#include <stdint.h>
#include "band.h"
#include "bias.h"
#include "fault.h"
#include "proto.h"
#include "thermal.h"

#define FW_MAJOR 0
#define FW_MINOR 1
#define FW_PATCH 0
#define PROTO_VERSION 1

#ifndef BUILD_ID
#define BUILD_ID 0u
#endif

enum cmd {
    CMD_PING          = 0x00,
    CMD_GET_VERSION   = 0x01,
    CMD_GET_STATUS    = 0x02,
    CMD_GET_TELEMETRY = 0x03,
    CMD_SET_BAND      = 0x10,
    CMD_SET_PLIMIT    = 0x11,
    CMD_SET_IDQ       = 0x12,
    CMD_FAULT_RESET   = 0x13,
    CMD_CLEAR_WARN    = 0x14,
    CMD_SET_FAN       = 0x15,
    CMD_CAL_GET       = 0x20,
    CMD_CAL_SET       = 0x21,
    CMD_CAL_SAVE      = 0x22,
    CMD_CAL_DEFAULTS  = 0x23,
    CMD_REBOOT        = 0x30,
};

enum result {
    R_OK = 0,
    R_BAD_CMD,
    R_BAD_LEN,
    R_BAD_ARG,
    R_BUSY_TX,
    R_NOT_READY,
    R_IO_ERR,
    R_FLASH_ERR,
};

/* Warning bits (sticky until CLEAR_WARNINGS) */
enum warn {
    W_INTLK_RELAY    = 1u << 0,
    W_BIAS_LIMIT     = 1u << 1,
    W_BIAS_TRIM      = 1u << 2,
    W_BIAS_SERVO     = 1u << 3,
    W_BIAS_IMBALANCE = 1u << 4,
    W_BAND_RACE      = 1u << 5,
    W_BAND_IO        = 1u << 6,
    W_TMP102         = 1u << 7,
    W_CAL_DEFAULTS   = 1u << 8,
    W_WDG_RESET      = 1u << 9,
    W_OT_DERATE      = 1u << 10,
    W_PTT_AT_BOOT    = 1u << 11,
    W_FAN_OVERRIDE   = 1u << 12,
    W_VDDA           = 1u << 13,
};

/* Self-test failure bits (TELEMETRY) */
enum selftest {
    ST_TCA     = 1u << 0,
    ST_GATE    = 1u << 1,    /* PA_TX_EN or PA_BIAS_EN high with PA_MCU_EN low */
    ST_TRIP    = 1u << 2,    /* a trip comparator is active */
    ST_VIN     = 1u << 3,
    ST_TEMP    = 1u << 4,
    ST_ICURR   = 1u << 5,
    ST_VDDA    = 1u << 6,
    ST_INTLK   = 1u << 7,    /* interlock contact closed with the coil off */
    ST_PTT     = 1u << 8,    /* PTT active (wait, not a failure) */
    ST_ADC     = 1u << 9,
};

#define APP_PEAK_HIST 16u

struct meas {
    float vdda_mv;
    float vin_mv;
    float i1_ma, i2_ma;
    float t_hs_c10;
    bool ntc_open;
    float t_board_c10;
    bool t_board_valid;
    float t_mcu_c10;
    float fwd_det_mv, refl_det_mv;   /* above the zero reading */
    float fwd_zero_mv, refl_zero_mv;
    bool zero_valid;
    float fwd_mw, refl_mw;
    float gamma_pm;
};

struct app {
    uint32_t now;
    uint32_t boot_ms;
    struct meas m;
    /* expander */
    uint8_t pins;
    bool pins_valid;
    uint32_t pins_ms;
    uint8_t io_fail;
    uint32_t last_pin_read;
    uint32_t last_tmp_read;
    uint32_t last_slow;
    /* modules */
    struct fault fault;
    struct band band;
    struct bias bias;
    struct fan fan;
    bool mcu_en;
    /* setpoints */
    uint32_t host_limit_mw;
    float host_idq_ma;
    float idq_eff_ma;
    uint32_t limit_mw;
    uint16_t limit_reasons;
    float gamma_hold[8];
    uint16_t fan_pm;
    uint16_t bias_duty;
    /* conditions */
    uint16_t soft;
    uint32_t vin_bad_since;
    uint32_t idle_i_since;
    uint32_t od_since;
    uint32_t tx_off_since;
    uint32_t intlk_wait_since;
    bool od_active, idle_i_active, vin_bad_active, intlk_waiting;
    /* self-test */
    bool selftest_done;
    uint16_t selftest;
    uint32_t last_selftest;
    bool tca_ready;
    bool wdg_lock;
    /* fault snapshot ring (per-ms peaks) */
    float pk_refl[APP_PEAK_HIST], pk_i1[APP_PEAK_HIST], pk_i2[APP_PEAK_HIST];
    unsigned pk_idx;
    /* info */
    uint16_t warn;
    uint32_t reset_cause;
    bool cal_from_flash;
    bool reboot_pending;
    struct proto_rx rx;
};

extern struct app app;

void app_init(void);
void app_tick(void);
/* Handle one request; writes the reply payload (result byte first). */
void app_command(const struct proto_frame *req, uint8_t *out, uint8_t *out_len);
/* Feed RS-485 bytes and send the replies (main loop). */
void app_poll_rs485(void);

#endif
