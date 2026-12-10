/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * Calibration and limit parameters. One int32 per parameter; the ID is
 * the index (stable: add new parameters only at the end). The host reads
 * and writes them with CAL_GET / CAL_SET and stores them in flash with
 * CAL_SAVE (PROTOCOL.md). Defaults are design values; ESTIMATE marks a
 * value that a measurement on the board must replace.
 */
#ifndef CAL_H
#define CAL_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/*  X(name, default, min, max)   unit in the name suffix:
 *  _MA mA, _MV mV, _PPM 1e-6, _C10 0.1 degC, _DB10 0.1 dB, _PM 1/1000, _MW mW, _S s */
#define CAL_LIST(X) \
    /* 0  current sense (INA240A1 0.4 V/A), per device */ \
    X(ISNS1_OFS_MA,          0,     -200,     200) \
    X(ISNS1_GAIN_PPM,  1000000,   800000, 1200000) \
    X(ISNS2_OFS_MA,          0,     -200,     200) \
    X(ISNS2_GAIN_PPM,  1000000,   800000, 1200000) \
    /* 4  PA_VIN divider 100 k / 12 k */ \
    X(VIN_OFS_MV,            0,     -500,     500) \
    X(VIN_GAIN_PPM,    1000000,   900000, 1100000) \
    /* 6  heat-sink NTC: PA_3V3 - NTC - PA_NTC_HS - RLOW - GND (sheet 07) */ \
    X(NTC_BETA,           4250,     3000,    5000) \
    X(NTC_R25_OHM,      100000,    50000,  200000) \
    X(NTC_RLOW_OHM,      15000,     5000,   50000) \
    X(NTC_OFS_C10,           0,      -50,      50) \
    /* 10 detector linearisation (both BAT54S doublers): reading above the  \
     *    zero-power reading (mV) -> peak voltage at the coupler amplifier  \
     *    output (mV). ESTIMATE from 2 x (Vpk - VF), VF about 0.3 V.        \
     *    X ascending. */ \
    X(DET_X0,                0,        0,    3300) \
    X(DET_X1,               20,        0,    3300) \
    X(DET_X2,               80,        0,    3300) \
    X(DET_X3,              200,        0,    3300) \
    X(DET_X4,              400,        0,    3300) \
    X(DET_X5,              800,        0,    3300) \
    X(DET_X6,             1600,        0,    3300) \
    X(DET_X7,             3200,        0,    3300) \
    X(DET_Y0,                0,        0,    5000) \
    X(DET_Y1,              150,        0,    5000) \
    X(DET_Y2,              250,        0,    5000) \
    X(DET_Y3,              380,        0,    5000) \
    X(DET_Y4,              500,        0,    5000) \
    X(DET_Y5,              700,        0,    5000) \
    X(DET_Y6,             1100,        0,    5000) \
    X(DET_Y7,             1900,        0,    5000) \
    /* 26 forward wave V+ (mV peak at PA_ANT) per mV at the forward amplifier \
     *    output, x1000, per band code 1-7: 1 / 2k = 1 / 0.016 (sheet 06) */ \
    X(FWD_SCALE_B1,      62500,    20000,  200000) \
    X(FWD_SCALE_B2,      62500,    20000,  200000) \
    X(FWD_SCALE_B3,      62500,    20000,  200000) \
    X(FWD_SCALE_B4,      62500,    20000,  200000) \
    X(FWD_SCALE_B5,      62500,    20000,  200000) \
    X(FWD_SCALE_B6,      62500,    20000,  200000) \
    X(FWD_SCALE_B7,      62500,    20000,  200000) \
    /* 33 reflected wave V-: 1 / (2 x 2k); 6 m +1.7 dB (amplifier roll-off, \
     *    sheet 06) */ \
    X(REFL_SCALE_B1,     31250,    10000,  200000) \
    X(REFL_SCALE_B2,     31250,    10000,  200000) \
    X(REFL_SCALE_B3,     31250,    10000,  200000) \
    X(REFL_SCALE_B4,     31250,    10000,  200000) \
    X(REFL_SCALE_B5,     31250,    10000,  200000) \
    X(REFL_SCALE_B6,     31250,    10000,  200000) \
    X(REFL_SCALE_B7,     38000,    10000,  200000) \
    /* 40 maximum forward power per band */ \
    X(PMAX_B1_MW,        15000,        0,   17000) \
    X(PMAX_B2_MW,        15000,        0,   17000) \
    X(PMAX_B3_MW,        15000,        0,   17000) \
    X(PMAX_B4_MW,        15000,        0,   17000) \
    X(PMAX_B5_MW,        15000,        0,   17000) \
    X(PMAX_B6_MW,        15000,        0,   17000) \
    X(PMAX_B7_MW,        15000,        0,   17000) \
    /* 47 power reduction against PA_VIN (DECISIONS.md 6.2: above 14.0 V,  \
     *    about 1 dB/V start value; the clamp-node measurement sets the     \
     *    final table). X ascending, Y <= 0. */ \
    X(VIN_DR_X0_MV,      14000,     9000,   20000) \
    X(VIN_DR_X1_MV,      15000,     9000,   20000) \
    X(VIN_DR_X2_MV,      16000,     9000,   20000) \
    X(VIN_DR_X3_MV,      17000,     9000,   20000) \
    X(VIN_DR_Y0_DB10,        0,     -300,       0) \
    X(VIN_DR_Y1_DB10,      -10,     -300,       0) \
    X(VIN_DR_Y2_DB10,      -20,     -300,       0) \
    X(VIN_DR_Y3_DB10,      -30,     -300,       0) \
    /* 55 power reduction against the reflection coefficient |G| (1/1000).  \
     *    ESTIMATE: drain swing x (1 + 1.7 |G|) worst phase (6 m, 15 V,     \
     *    VSWR 2: 22-36 V, DECISIONS.md 6.2), 11 % headroom at 13.8 V. */ \
    X(VSWR_DR_X0_PM,         0,        0,    1000) \
    X(VSWR_DR_X1_PM,       100,        0,    1000) \
    X(VSWR_DR_X2_PM,       200,        0,    1000) \
    X(VSWR_DR_X3_PM,       333,        0,    1000) \
    X(VSWR_DR_X4_PM,       500,        0,    1000) \
    X(VSWR_DR_X5_PM,      1000,        0,    1000) \
    X(VSWR_DR_Y0_DB10,       0,     -300,       0) \
    X(VSWR_DR_Y1_DB10,      -5,     -300,       0) \
    X(VSWR_DR_Y2_DB10,     -16,     -300,       0) \
    X(VSWR_DR_Y3_DB10,     -30,     -300,       0) \
    X(VSWR_DR_Y4_DB10,     -44,     -300,       0) \
    X(VSWR_DR_Y5_DB10,    -100,     -300,       0) \
    /* 67 bias: design Idq 1.50 A per device (firmware/NOTES.md 6); the    \
     *    maximum stays below the hardware limit low corner 1.57 A */ \
    X(IDQ_MA,             1500,        0,    1550) \
    X(IDQ_FULL_MA,        1350,      500,    1700) \
    X(IDQ_DERATE_MIN_MA,   900,        0,    1550) \
    /* 70 heat-sink temperature (NTC); hardware trip 52.5 C (sheet 04) */ \
    X(T_DERATE_START_C10,  460,      200,     525) \
    X(T_DERATE_END_C10,    510,      200,     525) \
    X(T_STOP_C10,          515,      200,     525) \
    X(T_REARM_C10,         450,      200,     515) \
    /* 74 fan: mean voltage = duty x PA_VIN, never above 12 V (sheet 07) */ \
    X(FAN_T_ON_C10,        350,        0,     500) \
    X(FAN_T_FULL_C10,      450,        0,     525) \
    X(FAN_MIN_MV,         6000,        0,   12000) \
    X(FAN_MAX_MV,        12000,        0,   12000) \
    X(FAN_TX_MIN_MV,      9000,        0,   12000) \
    /* 79 bias PWM: PA_BIAS_SET = duty x VDDA x 10 / 50.1 (sheet 04) */ \
    X(BIAS_DIV_PPM,     199601,   150000,  250000) \
    X(BIAS_TRIM_PPM,   1000000,   900000, 1100000) \
    /* 81 supply window (SMBJ16A VRWM 16 V; design range 11-15 V) */ \
    X(VIN_MIN_MV,        10500,     9000,   13000) \
    X(VIN_MAX_MV,        15500,    13000,   16000) \
    /* 83 forward power above the limit: soft fault (MCU_EN low) */ \
    X(OVERDRIVE_DB10,       10,        0,      60) \
    X(OVERDRIVE_MS,        100,       10,    1000) \
    /* 85 hardware trips (reflected power, drain over-voltage) */ \
    X(TRIP_PENALTY_DB10,    30,        0,     100) \
    X(TRIP_PENALTY_S,       60,        0,     600) \
    X(TRIP_MAX_COUNT,        3,        1,       8) \
    X(TRIP_WINDOW_S,        60,        1,    3600) \
    X(REFL_TRIP_MV,        302,       50,    2000) \
    /* 90 misc */ \
    X(RS485_ADDR,            1,        1,     254) \
    X(FWD_MIN_MW,          300,       10,    5000)

enum cal_id {
#define CAL_ENUM(n, d, lo, hi) CAL_##n,
    CAL_LIST(CAL_ENUM)
#undef CAL_ENUM
    CAL_COUNT
};

#define CAL_MAGIC   0x31415058u        /* "XPA1" */
#define CAL_LAYOUT  1u
/* Record: magic, layout | count << 16, params[count], crc32, padding to
 * an even number of words (double-word flash programming). */
#define CAL_RECORD_WORDS (((CAL_COUNT + 3u) + 1u) & ~1u)

extern int32_t cal_v[CAL_COUNT];
#define CAL(name) (cal_v[CAL_##name])

void cal_defaults(void);
bool cal_get(unsigned id, int32_t *v);
/* Set one parameter. Refused (false) outside its range or when the set
 * breaks a relation (ascending table, threshold order). */
bool cal_set(unsigned id, int32_t v);
bool cal_check(const int32_t *p);
/* Record for flash. Returns the number of words (CAL_RECORD_WORDS). */
size_t cal_pack(uint32_t *w);
/* Load a flash record. Returns false (and keeps cal_v) when the record is
 * not valid. A record with fewer parameters (older layout) loads them and
 * keeps the defaults of the others. */
bool cal_unpack(const uint32_t *w, size_t avail_words);

#endif
