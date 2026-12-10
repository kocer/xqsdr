/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * Hardware interface. hal_stm32.c implements it for the STM32G031;
 * tests/fake_hal.c implements it for the host tests.
 */
#ifndef HAL_H
#define HAL_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "pinmap.h"

/* ADC: mean and peak of each channel (raw counts) since the last call. */
struct adc_frame {
    float mean[ADC_NCH];
    uint16_t peak[ADC_NCH];
    uint32_t n;              /* scans in the frame; 0 = no new data */
};

/* Reset cause (hal_reset_cause) */
enum {
    RST_POWER = 1u << 0,
    RST_PIN   = 1u << 1,
    RST_SOFT  = 1u << 2,
    RST_IWDG  = 1u << 3,
    RST_OTHER = 1u << 4,
};

void hal_init(void);
uint32_t hal_ms(void);
bool hal_adc_take(struct adc_frame *f);
uint16_t hal_vrefint_cal(void);
uint16_t hal_ts_cal1(void);

bool hal_i2c_write(uint8_t addr, const uint8_t *p, size_t n);
bool hal_i2c_read_reg(uint8_t addr, uint8_t reg, uint8_t *p, size_t n);
/* TCA9534 interrupt seen since the last call */
bool hal_io_int_take(void);

void hal_mcu_en(bool on);
void hal_bias_pwm(uint16_t counts);       /* 0..4096 of 4096 */
void hal_fan_pwm(uint16_t permille);

/* RS-485 (USART2, hardware DE) */
bool hal_rs485_getc(uint8_t *c, uint32_t *t_ms);
void hal_rs485_send(const uint8_t *p, size_t n);
bool hal_rs485_busy(void);

void hal_wdg_kick(void);
uint32_t hal_reset_cause(void);
/* Count of consecutive watchdog resets (RAM kept over a reset). */
uint32_t hal_wdg_repeat(void);
void hal_wdg_repeat_clear(void);
void hal_reboot(void);
void hal_uid(uint8_t uid[12]);

/* Calibration record in the last flash page. */
const uint32_t *hal_cal_flash(size_t *words);
bool hal_cal_write(const uint32_t *w, size_t words);

#endif
