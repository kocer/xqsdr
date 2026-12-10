/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * Host model of the PA board for the tests: time, ADC, TCA9534, TMP102,
 * flash, and the hardware gate / fault latch of sheet 04.
 */
#ifndef FAKE_HAL_H
#define FAKE_HAL_H
#include "hal.h"

struct fake {
    uint32_t ms;
    /* analog inputs (mV at the pin, VDDA 3300 mV) */
    float mv[ADC_NCH];
    float peak_mv[ADC_NCH];      /* 0: same as mv */
    float ntc_c;                 /* heat sink */
    bool ntc_open;
    /* board */
    bool ptt;                    /* PTT active (cable) */
    bool trip;                   /* a comparator output is active */
    bool latch;                  /* 74LVC1G74 Q */
    bool mcu_en;
    bool tca_fail;
    bool tmp_fail;
    float tmp_c;
    uint8_t tca_out, tca_cfg;
    bool force_ptt_on_next_read; /* race test: PTT comes on during a band write */
    /* outputs */
    uint16_t bias_pwm, fan_pm;
    uint8_t tx[128];
    size_t tx_len;
    bool rebooted;
    /* RS-485 input */
    uint8_t rx[256];
    size_t rx_len, rx_pos;
    /* flash */
    uint32_t flash[512];
    bool flash_fail;
    uint32_t reset_cause, wdg_repeat;
};

extern struct fake fk;
void fake_reset(void);
/* Board logic: latch, PA_TX_EN, interlock, bias enable. */
uint8_t fake_pins(void);
void fake_set_ntc(float c);

#endif
