/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only */
#include "conv.h"
#include "cal.h"
#include <math.h>

float pwl(const int32_t *x, const int32_t *y, unsigned n, float xq)
{
    if (xq <= (float)x[0])
        return (float)y[0];
    for (unsigned i = 1; i < n; i++) {
        if (xq <= (float)x[i]) {
            float f = (xq - (float)x[i - 1]) / (float)(x[i] - x[i - 1]);
            return (float)y[i - 1] + f * (float)(y[i] - y[i - 1]);
        }
    }
    return (float)y[n - 1];
}

float conv_vdda_mv(float vrefint_raw, uint16_t vrefint_cal)
{
    if (vrefint_raw < 1.0f)
        return 3300.0f;
    return 3000.0f * (float)vrefint_cal / vrefint_raw;
}

float conv_mv(float raw, float vdda_mv)
{
    return raw * vdda_mv / ADC_FULL;
}

float conv_isns_ma(unsigned dev, float mv)
{
    /* INA240A1 20 V/V x 20 mohm = 0.4 V/A -> 2.5 mA/mV */
    int32_t ofs = dev == 2 ? CAL(ISNS2_OFS_MA) : CAL(ISNS1_OFS_MA);
    int32_t gain = dev == 2 ? CAL(ISNS2_GAIN_PPM) : CAL(ISNS1_GAIN_PPM);
    return mv * 2.5f * ((float)gain * 1e-6f) + (float)ofs;
}

float conv_vin_mv(float mv)
{
    /* 100 k / 12 k (sheet 01) */
    return mv * (112.0f / 12.0f) * ((float)CAL(VIN_GAIN_PPM) * 1e-6f) + (float)CAL(VIN_OFS_MV);
}

float conv_ntc_c10(float raw, bool *open)
{
    /* open NTC: PA_NTC_HS at 0 V; open-NTC comparator at 32.7 mV = 40.6
     * counts; firmware level 60 counts (48 mV, NTC 2.3 Mohm = -31 C). */
    *open = raw < 60.0f;
    if (raw < 1.0f)
        raw = 1.0f;
    if (raw > ADC_FULL - 1.0f)
        raw = ADC_FULL - 1.0f;
    float r = (float)CAL(NTC_RLOW_OHM) * (ADC_FULL - raw) / raw;
    float inv_t = 1.0f / 298.15f + logf(r / (float)CAL(NTC_R25_OHM)) / (float)CAL(NTC_BETA);
    return (1.0f / inv_t - 273.15f) * 10.0f + (float)CAL(NTC_OFS_C10);
}

float conv_tsense_c10(float raw, float vdda_mv, uint16_t ts_cal1)
{
    /* reading scaled to VDDA 3.0 V, then (counts x 3000 / 4095) mV / 2.5 mV/C */
    float r3 = raw * vdda_mv / 3000.0f;
    return 300.0f + (r3 - (float)ts_cal1) * (3000.0f / ADC_FULL) / 2.5f * 10.0f;
}

float conv_tmp102_c10(int16_t reg)
{
    return (float)(reg >> 4) * 0.625f;          /* 0.0625 C per LSB */
}

float conv_det_amp_mv(float det_mv)
{
    if (det_mv <= 0.0f)
        return 0.0f;
    return pwl(&cal_v[CAL_DET_X0], &cal_v[CAL_DET_Y0], 8, det_mv);
}

static unsigned bidx(unsigned band)
{
    return (band >= 1 && band <= 7) ? band - 1 : 0;
}

float conv_vfwd_mv(float amp_mv, unsigned band)
{
    return amp_mv * (float)cal_v[CAL_FWD_SCALE_B1 + bidx(band)] * 1e-3f;
}

float conv_vrefl_mv(float amp_mv, unsigned band)
{
    return amp_mv * (float)cal_v[CAL_REFL_SCALE_B1 + bidx(band)] * 1e-3f;
}

float conv_power_mw(float v_mv)
{
    /* P = Vpk^2 / (2 x 50 ohm); mV^2 / 100 ohm = nW -> / 1000 */
    return v_mv * v_mv / 100000.0f;
}
