/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * ADC readings to physical values (pure logic). The ADC reference is
 * VDDA = PA_3V3 (TPS7A2033, +-1.5 %): absolute values (currents, PA_VIN,
 * detectors) use the VREFINT reading; the NTC divider is ratiometric to
 * PA_3V3 and uses the raw ratio.
 */
#ifndef CONV_H
#define CONV_H
#include <stdbool.h>
#include <stdint.h>

#define ADC_FULL 4095.0f

/* Piecewise-linear interpolation, x ascending, clamped at both ends. */
float pwl(const int32_t *x, const int32_t *y, unsigned n, float xq);

/* VDDA in mV from the VREFINT reading and the factory value VREFINT_CAL
 * (measured at VDDA = 3.0 V). */
float conv_vdda_mv(float vrefint_raw, uint16_t vrefint_cal);
float conv_mv(float raw, float vdda_mv);

float conv_isns_ma(unsigned dev, float mv);       /* dev 1 or 2 */
float conv_vin_mv(float mv);
/* Heat-sink NTC temperature in 0.1 degC from the raw reading. *open is
 * set for an open NTC (reading below the open-NTC level, 32.7 mV of
 * 3.3 V, sheet 04). */
float conv_ntc_c10(float raw, bool *open);
/* MCU internal sensor, 0.1 degC (TS_CAL1 at 30 degC and VDDA 3.0 V,
 * average slope 2.5 mV/degC, DS12992). Second reading only. */
float conv_tsense_c10(float raw, float vdda_mv, uint16_t ts_cal1);
/* TMP102 register value (12 bit, left aligned) in 0.1 degC. */
float conv_tmp102_c10(int16_t reg);

/* Detector reading (mV above the zero-power reading) -> peak voltage at
 * the coupler amplifier output (mV), DET_X/DET_Y table. */
float conv_det_amp_mv(float det_mv);
/* Wave amplitudes at PA_ANT (V+ and V-, mV peak) for band code 1-7. */
float conv_vfwd_mv(float amp_mv, unsigned band);
float conv_vrefl_mv(float amp_mv, unsigned band);
/* Power into 50 ohm (mW) from a wave amplitude (mV peak). */
float conv_power_mw(float v_mv);

#endif
