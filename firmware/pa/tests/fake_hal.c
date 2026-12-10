/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only */
#include "fake_hal.h"
#include <math.h>
#include <string.h>

struct fake fk;

#define VREFINT_CAL 1654u     /* 1.212 V at 3.0 V */

void fake_set_ntc(float c)
{
    fk.ntc_c = c;
    float r = 100000.0f * expf(4250.0f * (1.0f / (c + 273.15f) - 1.0f / 298.15f));
    fk.mv[ADC_IDX_PA_NTC_HS] = 3300.0f * 15000.0f / (r + 15000.0f);
}

void fake_reset(void)
{
    memset(&fk, 0, sizeof fk);
    fk.tca_cfg = 0xFF;
    fk.tmp_c = 25.0f;
    fk.mv[ADC_IDX_PA_VIN_MON] = 13800.0f * 12.0f / 112.0f;
    fk.mv[ADC_IDX_VREFINT] = 1212.0f;
    fk.mv[ADC_IDX_TSENSE] = 760.0f;
    fake_set_ntc(25.0f);
    memset(fk.flash, 0xFF, sizeof fk.flash);
    fk.reset_cause = RST_POWER;
}

/* sheet 04: 74LVC1G74 with /PRE = trip, /CLR = PA_MCU_EN */
static void board_update(void)
{
    if (!fk.mcu_en)
        fk.latch = fk.trip;          /* /CLR low: Q follows /PRE (both low -> Q high) */
    else if (fk.trip)
        fk.latch = true;
}

uint8_t fake_pins(void)
{
    board_update();
    uint8_t band = fk.tca_out & ~fk.tca_cfg & TCA_OUTPUT_MASK;
    bool intlk = fk.mcu_en && !fk.latch;
    bool tx_en = fk.ptt && intlk && fk.mcu_en && !fk.latch;
    bool bias_en = tx_en && band != 0;
    uint8_t p = band;
    if (fk.ptt) p |= 1u << TCA_BIT_PTT_ACT;
    if (intlk) p |= 1u << TCA_BIT_INTLK_OK;
    if (fk.latch) p |= 1u << TCA_BIT_FAULT;
    if (bias_en) p |= 1u << TCA_BIT_BIAS_EN;
    if (tx_en) p |= 1u << TCA_BIT_TX_EN;
    return p;
}

void hal_init(void) {}
uint32_t hal_ms(void) { return fk.ms; }

bool hal_adc_take(struct adc_frame *f)
{
    board_update();
    for (unsigned c = 0; c < ADC_NCH; c++) {
        float vdda = 3300.0f;
        f->mean[c] = fk.mv[c] / vdda * 4095.0f;
        float pk = fk.peak_mv[c] > 0.0f ? fk.peak_mv[c] : fk.mv[c];
        f->peak[c] = (uint16_t)(pk / vdda * 4095.0f);
    }
    if (fk.ntc_open)
        f->mean[ADC_IDX_PA_NTC_HS] = 0.0f;
    f->n = 16;
    return true;
}

uint16_t hal_vrefint_cal(void) { return VREFINT_CAL; }
uint16_t hal_ts_cal1(void) { return 1040; }

bool hal_i2c_write(uint8_t addr, const uint8_t *p, size_t n)
{
    if (addr != I2C_ADDR_TCA9534 || fk.tca_fail || n != 2)
        return false;
    if (p[0] == 1) fk.tca_out = p[1];
    else if (p[0] == 3) fk.tca_cfg = p[1];
    return true;
}

bool hal_i2c_read_reg(uint8_t addr, uint8_t reg, uint8_t *p, size_t n)
{
    if (addr == I2C_ADDR_TMP102) {
        if (fk.tmp_fail || n != 2)
            return false;
        int16_t v = (int16_t)((int)lrintf(fk.tmp_c / 0.0625f) << 4);
        p[0] = (uint8_t)((uint16_t)v >> 8);
        p[1] = (uint8_t)v;
        return true;
    }
    if (addr != I2C_ADDR_TCA9534 || fk.tca_fail || n != 1)
        return false;
    if (reg == 0) {
        if (fk.force_ptt_on_next_read && (fk.tca_out & ~fk.tca_cfg & TCA_OUTPUT_MASK)) {
            fk.ptt = true;
            fk.force_ptt_on_next_read = false;
        }
        *p = fake_pins();
    } else if (reg == 1) {
        *p = fk.tca_out;
    } else if (reg == 3) {
        *p = fk.tca_cfg;
    } else {
        return false;
    }
    return true;
}

bool hal_io_int_take(void) { return false; }
void hal_mcu_en(bool on) { fk.mcu_en = on; board_update(); }
void hal_bias_pwm(uint16_t c) { fk.bias_pwm = c; }
void hal_fan_pwm(uint16_t pm) { fk.fan_pm = pm; }

bool hal_rs485_getc(uint8_t *c, uint32_t *t)
{
    if (fk.rx_pos >= fk.rx_len)
        return false;
    *c = fk.rx[fk.rx_pos++];
    *t = fk.ms;
    return true;
}

void hal_rs485_send(const uint8_t *p, size_t n)
{
    memcpy(fk.tx, p, n);
    fk.tx_len = n;
}

bool hal_rs485_busy(void) { return false; }
void hal_wdg_kick(void) {}
uint32_t hal_reset_cause(void) { return fk.reset_cause; }
uint32_t hal_wdg_repeat(void) { return fk.wdg_repeat; }
void hal_wdg_repeat_clear(void) { fk.wdg_repeat = 0; }
void hal_reboot(void) { fk.rebooted = true; }
void hal_uid(uint8_t uid[12]) { for (int i = 0; i < 12; i++) uid[i] = (uint8_t)i; }

const uint32_t *hal_cal_flash(size_t *words)
{
    *words = 512;
    return fk.flash;
}

bool hal_cal_write(const uint32_t *w, size_t words)
{
    if (fk.flash_fail || words > 512)
        return false;
    memset(fk.flash, 0xFF, sizeof fk.flash);
    memcpy(fk.flash, w, words * 4);
    return true;
}
