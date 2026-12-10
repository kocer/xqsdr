/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only */
#include "app.h"
#include "cal.h"
#include "conv.h"
#include "hal.h"
#include "pinmap.h"
#include "plimit.h"
#include <math.h>
#include <string.h>

struct app app;

#define TCA_REG_IN   0u
#define TCA_REG_OUT  1u
#define TCA_REG_CFG  3u
#define TCA_CFG      ((uint8_t)~TCA_OUTPUT_MASK)    /* 1 = input */

#define PIN_READ_MS      5u
#define TMP_READ_MS      250u
#define SLOW_MS          10u
#define BOOT_SETTLE_MS   100u
#define SELFTEST_MS      100u
#define IO_FAIL_MAX      3u
#define VIN_BAD_MS       20u
#define IDLE_I_MA        200.0f
#define IDLE_I_MS        50u
#define INTLK_MS         50u
#define ZERO_AFTER_MS    50u
#define ZERO_ALPHA       0.01f      /* per ms: tau 100 ms */
#define GAMMA_DECAY      0.005f     /* per ms toward the new value when lower */
#define WDG_GOOD_MS      10000u
#define T_UNKNOWN_C10    600.0f     /* no heat-sink reading: treat as hot */

static bool pin(uint8_t bit) { return (app.pins >> bit) & 1u; }

/* ---------------------------------------------------------------- expander */

static bool tca_read_in(void *ctx, uint8_t *v)
{
    (void)ctx;
    return hal_i2c_read_reg(I2C_ADDR_TCA9534, TCA_REG_IN, v, 1);
}

static bool tca_write_out(void *ctx, uint8_t out)
{
    (void)ctx;
    uint8_t a[2] = {TCA_REG_OUT, out};
    uint8_t c[2] = {TCA_REG_CFG, TCA_CFG};
    /* output register first: a pin that becomes an output starts with the code */
    return hal_i2c_write(I2C_ADDR_TCA9534, a, 2) && hal_i2c_write(I2C_ADDR_TCA9534, c, 2);
}

static const struct band_io band_io = {tca_read_in, tca_write_out, 0};

static bool tca_init(void)
{
    if (!tca_write_out(0, band_code_to_pins(app.band.code)))
        return false;
    uint8_t cfg;
    return hal_i2c_read_reg(I2C_ADDR_TCA9534, TCA_REG_CFG, &cfg, 1) && cfg == TCA_CFG;
}

static void read_pins(void)
{
    uint8_t v;
    if (tca_read_in(0, &v)) {
        app.pins = v;
        app.pins_valid = true;
        app.pins_ms = app.now;
        app.io_fail = 0;
    } else {
        app.pins_valid = false;
        if (app.io_fail < 255)
            app.io_fail++;
    }
    app.last_pin_read = app.now;
}

/* ---------------------------------------------------------------- init */

void app_init(void)
{
    memset(&app, 0, sizeof app);
    app.now = hal_ms();
    app.boot_ms = app.now;
    cal_defaults();
    size_t words = 0;
    const uint32_t *rec = hal_cal_flash(&words);
    app.cal_from_flash = rec && cal_unpack(rec, words);
    if (!app.cal_from_flash)
        app.warn |= W_CAL_DEFAULTS;

    fault_init(&app.fault);
    band_init(&app.band);
    bias_init(&app.bias, (float)CAL(BIAS_TRIM_PPM) * 1e-6f);
    app.host_limit_mw = 65535u;
    app.host_idq_ma = (float)CAL(IDQ_MA);
    app.m.vdda_mv = 3300.0f;
    app.m.t_hs_c10 = T_UNKNOWN_C10;
    app.reset_cause = hal_reset_cause();
    if (app.reset_cause & RST_IWDG)
        app.warn |= W_WDG_RESET;
    app.wdg_lock = hal_wdg_repeat() >= 3u;
    proto_rx_init(&app.rx);
    hal_mcu_en(false);
}

/* ---------------------------------------------------------------- measurement */

static void measure(const struct adc_frame *f)
{
    struct meas *m = &app.m;
    m->vdda_mv = conv_vdda_mv(f->mean[ADC_IDX_VREFINT], hal_vrefint_cal());
    float v = m->vdda_mv;
    m->vin_mv = conv_vin_mv(conv_mv(f->mean[ADC_IDX_PA_VIN_MON], v));
    m->i1_ma = conv_isns_ma(1, conv_mv(f->mean[ADC_IDX_PA_ISNS_1], v));
    m->i2_ma = conv_isns_ma(2, conv_mv(f->mean[ADC_IDX_PA_ISNS_2], v));
    float fwd_mv = conv_mv(f->mean[ADC_IDX_PA_FWD_DET], v);
    float refl_mv = conv_mv(f->mean[ADC_IDX_PA_REFL_DET], v);

    /* zero-power detector reading: only with PA_TX_EN low for a while */
    bool quiet = app.pins_valid && !pin(TCA_BIT_TX_EN) && !pin(TCA_BIT_PTT_ACT) &&
                 (uint32_t)(app.now - app.tx_off_since) >= ZERO_AFTER_MS;
    if (quiet) {
        if (!m->zero_valid) {
            m->fwd_zero_mv = fwd_mv;
            m->refl_zero_mv = refl_mv;
            m->zero_valid = true;
        } else {
            m->fwd_zero_mv += ZERO_ALPHA * (fwd_mv - m->fwd_zero_mv);
            m->refl_zero_mv += ZERO_ALPHA * (refl_mv - m->refl_zero_mv);
        }
    }
    m->fwd_det_mv = fwd_mv - m->fwd_zero_mv;
    m->refl_det_mv = refl_mv - m->refl_zero_mv;
    if (m->fwd_det_mv < 0.0f) m->fwd_det_mv = 0.0f;
    if (m->refl_det_mv < 0.0f) m->refl_det_mv = 0.0f;

    unsigned band = app.band.latched <= 7 ? app.band.latched : app.band.code;
    float vf = conv_vfwd_mv(conv_det_amp_mv(m->fwd_det_mv), band);
    float vr = conv_vrefl_mv(conv_det_amp_mv(m->refl_det_mv), band);
    m->fwd_mw = conv_power_mw(vf);
    m->refl_mw = conv_power_mw(vr);
    float g = 0.0f;
    bool g_valid = m->fwd_mw >= (float)CAL(FWD_MIN_MW) && vf > 0.0f;
    if (g_valid) {
        g = 1000.0f * vr / vf;
        if (g > 1000.0f)
            g = 1000.0f;
    }
    if (band >= 1 && band <= 7 && g_valid) {
        float *h = &app.gamma_hold[band];
        *h = g > *h ? g : *h + GAMMA_DECAY * (g - *h);
    }
    m->gamma_pm = g_valid ? g : (band <= 7 ? app.gamma_hold[band] : 0.0f);

    /* per-ms peaks for the fault cause */
    unsigned k = app.pk_idx;
    app.pk_refl[k] = conv_mv((float)f->peak[ADC_IDX_PA_REFL_DET], v) - m->refl_zero_mv;
    app.pk_i1[k] = conv_isns_ma(1, conv_mv((float)f->peak[ADC_IDX_PA_ISNS_1], v));
    app.pk_i2[k] = conv_isns_ma(2, conv_mv((float)f->peak[ADC_IDX_PA_ISNS_2], v));
    app.pk_idx = (k + 1) % APP_PEAK_HIST;
}

static void measure_slow(const struct adc_frame *f)
{
    struct meas *m = &app.m;
    float t = conv_ntc_c10(f->mean[ADC_IDX_PA_NTC_HS], &m->ntc_open);
    if (m->ntc_open)
        t = m->t_board_valid ? m->t_board_c10 : T_UNKNOWN_C10;
    m->t_hs_c10 = t;
    m->t_mcu_c10 = conv_tsense_c10(f->mean[ADC_IDX_TSENSE], m->vdda_mv, hal_ts_cal1());
    if (m->vdda_mv < 3135.0f || m->vdda_mv > 3465.0f)
        app.warn |= W_VDDA;
}

static void snapshot(struct fault_snapshot *s)
{
    memset(s, 0, sizeof *s);
    for (unsigned i = 0; i < APP_PEAK_HIST; i++) {
        if (app.pk_refl[i] > s->refl_det_mv) s->refl_det_mv = app.pk_refl[i];
        if (app.pk_i1[i] > s->i1_ma) s->i1_ma = app.pk_i1[i];
        if (app.pk_i2[i] > s->i2_ma) s->i2_ma = app.pk_i2[i];
    }
    s->t_hs_c10 = app.m.t_hs_c10;
    s->ntc_open = app.m.ntc_open;
}

/* ---------------------------------------------------------------- conditions */

static bool held(bool cond, bool *active, uint32_t *since, uint32_t ms)
{
    if (!cond) {
        *active = false;
        return false;
    }
    if (!*active) {
        *active = true;
        *since = app.now;
    }
    return (uint32_t)(app.now - *since) >= ms;
}

static uint16_t soft_conditions(void)
{
    uint16_t s = 0;
    const struct meas *m = &app.m;
    bool vlow = m->vin_mv < (float)CAL(VIN_MIN_MV);
    bool vhigh = m->vin_mv > (float)CAL(VIN_MAX_MV);
    if (held(vlow || vhigh, &app.vin_bad_active, &app.vin_bad_since, VIN_BAD_MS))
        s |= vlow ? FAULT_S_VIN_LOW : FAULT_S_VIN_HIGH;
    if (app.io_fail >= IO_FAIL_MAX)
        s |= FAULT_S_IO;
    bool tx_en = app.pins_valid && pin(TCA_BIT_TX_EN);
    bool idle_i = app.pins_valid && !tx_en && (m->i1_ma > IDLE_I_MA || m->i2_ma > IDLE_I_MA);
    if (held(idle_i, &app.idle_i_active, &app.idle_i_since, IDLE_I_MS))
        s |= FAULT_S_IDLE_CURRENT;
    float od = (float)app.limit_mw * powf(10.0f, (float)CAL(OVERDRIVE_DB10) / 100.0f);
    if (od < (float)CAL(FWD_MIN_MW))
        od = (float)CAL(FWD_MIN_MW);
    if (held(tx_en && m->fwd_mw > od, &app.od_active, &app.od_since, (uint32_t)CAL(OVERDRIVE_MS)))
        s |= FAULT_S_OVERDRIVE;
    return s;
}

/* ---------------------------------------------------------------- self-test */

static void selftest_step(void)
{
    if ((uint32_t)(app.now - app.boot_ms) < BOOT_SETTLE_MS)
        return;
    if ((uint32_t)(app.now - app.last_selftest) < SELFTEST_MS)
        return;
    app.last_selftest = app.now;
    const struct meas *m = &app.m;
    uint16_t st = 0;
    if (!app.tca_ready)
        app.tca_ready = tca_init();
    if (!app.tca_ready || !app.pins_valid) {
        st |= ST_TCA;
    } else {
        if (pin(TCA_BIT_TX_EN) || pin(TCA_BIT_BIAS_EN))
            st |= ST_GATE;
        if (pin(TCA_BIT_FAULT))
            st |= ST_TRIP;       /* PA_MCU_EN low: PA_FAULT shows a present trip */
        if (pin(TCA_BIT_INTLK_OK))
            st |= ST_INTLK;
        if (pin(TCA_BIT_PTT_ACT)) {
            st |= ST_PTT;
            app.warn |= W_PTT_AT_BOOT;
        }
    }
    if (m->vin_mv < (float)CAL(VIN_MIN_MV) || m->vin_mv > (float)CAL(VIN_MAX_MV))
        st |= ST_VIN;
    if (m->ntc_open || m->t_hs_c10 >= (float)CAL(T_REARM_C10))
        st |= ST_TEMP;
    if (m->i1_ma > 150.0f || m->i2_ma > 150.0f)
        st |= ST_ICURR;
    if (m->vdda_mv < 3135.0f || m->vdda_mv > 3465.0f)
        st |= ST_VDDA;
    if (!m->zero_valid)
        st |= ST_ADC;
    app.selftest = st;
    if (st)
        return;
    app.selftest_done = true;
    if (app.wdg_lock)
        fault_lockout(&app.fault, FAULT_S_WDG_REPEAT, app.now);
    else
        fault_selftest_done(&app.fault, true, app.now);
}

/* ---------------------------------------------------------------- tick */

void app_tick(void)
{
    app.now = hal_ms();

    /* inputs */
    bool int_seen = hal_io_int_take();
    if (int_seen || (uint32_t)(app.now - app.last_pin_read) >= PIN_READ_MS)
        read_pins();
    bool tx_en = app.pins_valid && pin(TCA_BIT_TX_EN);
    if (tx_en)
        app.tx_off_since = app.now;

    if ((uint32_t)(app.now - app.last_tmp_read) >= TMP_READ_MS) {
        app.last_tmp_read = app.now;
        uint8_t b[2];
        if (hal_i2c_read_reg(I2C_ADDR_TMP102, 0, b, 2)) {
            app.m.t_board_c10 = conv_tmp102_c10((int16_t)((b[0] << 8) | b[1]));
            app.m.t_board_valid = true;
        } else {
            app.m.t_board_valid = false;
            app.warn |= W_TMP102;
        }
    }

    struct adc_frame f;
    bool slow = (uint32_t)(app.now - app.last_slow) >= SLOW_MS;
    if (hal_adc_take(&f)) {
        measure(&f);
        if (slow)
            measure_slow(&f);
    }

    /* self-test and fault policy */
    if (!app.selftest_done)
        selftest_step();
    app.soft = soft_conditions();
    struct fault_in fi;
    memset(&fi, 0, sizeof fi);
    fi.now = app.now;
    fi.pins_valid = app.pins_valid;
    fi.pins_ms = app.pins_ms;
    fi.pa_fault = app.pins_valid && pin(TCA_BIT_FAULT);
    fi.ptt_act = !app.pins_valid || pin(TCA_BIT_PTT_ACT);
    fi.t_hs_c10 = app.m.t_hs_c10;
    fi.soft = app.selftest_done ? app.soft : 0;
    snapshot(&fi.snap);
    app.mcu_en = fault_tick(&app.fault, &fi);
    hal_mcu_en(app.mcu_en);

    /* interlock relay check */
    bool intlk_bad = app.mcu_en && app.fault.state == FS_ARMED && app.pins_valid &&
                     !pin(TCA_BIT_INTLK_OK);
    if (held(intlk_bad, &app.intlk_waiting, &app.intlk_wait_since, INTLK_MS))
        app.warn |= W_INTLK_RELAY;

    /* band */
    if (app.tca_ready)
        band_tick(&app.band, &band_io, app.pins_valid, app.pins, app.now);
    if (app.band.race)
        app.warn |= W_BAND_RACE;
    if (app.band.io_err)
        app.warn |= W_BAND_IO;

    /* bias */
    app.idq_eff_ma = thermal_idq_ma(app.m.t_hs_c10, app.host_idq_ma);
    if (app.selftest_done && app.idq_eff_ma < app.host_idq_ma)
        app.warn |= W_OT_DERATE;
    bool bias_en = app.pins_valid && pin(TCA_BIT_BIAS_EN);
    /* setpoint 0 until the self-test has passed (safe state) */
    float idq_set = app.selftest_done ? app.idq_eff_ma : 0.0f;
    app.bias_duty = bias_tick(&app.bias, app.now, idq_set, app.m.vdda_mv, bias_en,
                              app.m.i1_ma, app.m.i2_ma);
    hal_bias_pwm(app.bias_duty);
    if (app.bias.flags & BIAS_F_LIMIT) app.warn |= W_BIAS_LIMIT;
    if (app.bias.flags & BIAS_F_TRIM_RANGE) app.warn |= W_BIAS_TRIM;
    if (app.bias.flags & BIAS_F_SERVO) app.warn |= W_BIAS_SERVO;
    if (app.bias.flags & BIAS_F_IMBALANCE) app.warn |= W_BIAS_IMBALANCE;
    app.bias.flags = 0;

    if (slow) {
        app.last_slow = app.now;
        /* power limit */
        struct plimit_in pi;
        struct plimit_out po;
        uint8_t band = tx_en ? app.band.latched : app.band.code;
        pi.vin_mv = app.m.vin_mv;
        pi.band = band <= 7 ? band : 0;
        pi.band_known = band <= 7 && !app.band.race;
        pi.gamma_pm = pi.band ? app.gamma_hold[pi.band] : 0.0f;
        pi.host_mw = app.host_limit_mw;
        pi.idq_ma = app.idq_eff_ma;
        pi.t_hs_c10 = app.m.t_hs_c10;
        pi.penalty = fault_penalty(&app.fault, app.now);
        pi.armed = app.fault.state == FS_ARMED;
        plimit_compute(&pi, &po);
        app.limit_mw = po.limit_mw;
        app.limit_reasons = po.reasons;

        /* fan */
        float fan_mv = fan_target_mv(&app.fan, app.m.t_hs_c10, tx_en);
        app.fan_pm = fan_duty_pm(fan_mv, app.m.vin_mv);
        hal_fan_pwm(app.fan_pm);
        if (app.fan.override_mv)
            app.warn |= W_FAN_OVERRIDE;
    }

    /* a long good run ends the watchdog repeat count */
    if (app.selftest_done && (uint32_t)(app.now - app.boot_ms) >= WDG_GOOD_MS && !app.wdg_lock)
        hal_wdg_repeat_clear();
}

/* ---------------------------------------------------------------- commands */

static uint16_t u16c(float v)
{
    if (v <= 0.0f) return 0;
    if (v >= 65535.0f) return 65535u;
    return (uint16_t)(v + 0.5f);
}

static int16_t i16c(float v)
{
    if (v <= -32767.0f) return -32767;
    if (v >= 32767.0f) return 32767;
    return (int16_t)lrintf(v);
}

static bool tx_now(void)
{
    /* fresh read: a command must not act on an old PTT state */
    read_pins();
    return !app.pins_valid || pin(TCA_BIT_PTT_ACT) || pin(TCA_BIT_TX_EN);
}

static uint8_t status_payload(uint8_t *p)
{
    uint8_t flags = (uint8_t)((app.mcu_en ? 1u : 0u) | (app.pins_valid ? 2u : 0u) |
                              (app.band.settling ? 4u : 0u) |
                              ((app.band.latched <= 7 && !app.band.race) ? 8u : 0u) |
                              (app.selftest_done ? 16u : 0u));
    p[0] = (uint8_t)app.fault.state;
    p[1] = app.pins;
    p[2] = flags;
    p[3] = app.band.code;
    p[4] = app.band.latched;
    put_u16(&p[5], u16c((float)app.limit_mw));
    put_u16(&p[7], app.limit_reasons);
    put_u16(&p[9], u16c(app.m.fwd_mw));
    put_u16(&p[11], u16c(app.m.refl_mw));
    put_u16(&p[13], u16c(app.m.gamma_pm));
    put_u16(&p[15], fault_word(&app.fault, app.selftest_done ? app.soft :
                               (app.selftest ? FAULT_S_SELFTEST : 0)));
    put_u16(&p[17], app.warn);
    return 19;
}

static uint8_t telemetry_payload(uint8_t *p)
{
    const struct meas *m = &app.m;
    put_u16(&p[0], u16c(m->vin_mv));
    put_u16(&p[2], u16c(m->i1_ma));
    put_u16(&p[4], u16c(m->i2_ma));
    put_u16(&p[6], (uint16_t)i16c(m->t_hs_c10));
    put_u16(&p[8], (uint16_t)(m->t_board_valid ? i16c(m->t_board_c10) : INT16_MIN));
    put_u16(&p[10], (uint16_t)i16c(m->t_mcu_c10));
    put_u16(&p[12], u16c(m->vdda_mv));
    put_u16(&p[14], u16c(m->fwd_mw));
    put_u16(&p[16], u16c(m->refl_mw));
    put_u16(&p[18], u16c(m->gamma_pm));
    put_u16(&p[20], u16c(m->fwd_det_mv));
    put_u16(&p[22], u16c(m->refl_det_mv));
    put_u16(&p[24], app.bias_duty);
    put_u16(&p[26], u16c(app.idq_eff_ma));
    put_u32(&p[28], (uint32_t)lrintf(app.bias.trim * 1e6f));
    put_u16(&p[32], app.fan_pm);
    put_u16(&p[34], app.fault.trips_total);
    put_u16(&p[36], app.fault.cause);
    put_u16(&p[38], app.selftest);
    p[40] = (uint8_t)app.reset_cause;
    put_u32(&p[41], (uint32_t)(app.now - app.boot_ms) / 1000u);
    put_u16(&p[45], app.rx.n_crc);
    return 47;
}

void app_command(const struct proto_frame *q, uint8_t *out, uint8_t *out_len)
{
    uint8_t *d = &out[1];
    uint8_t n = 0;
    uint8_t r = R_OK;
    const uint8_t *a = q->data;

    switch (q->cmd) {
    case CMD_PING:
        break;

    case CMD_GET_VERSION:
        d[0] = FW_MAJOR;
        d[1] = FW_MINOR;
        d[2] = FW_PATCH;
        d[3] = PROTO_VERSION;
        put_u32(&d[4], BUILD_ID);
        hal_uid(&d[8]);
        d[20] = app.cal_from_flash ? 1 : 0;
        d[21] = CAL_COUNT;
        n = 22;
        break;

    case CMD_GET_STATUS:
        n = status_payload(d);
        break;

    case CMD_GET_TELEMETRY:
        n = telemetry_payload(d);
        break;

    case CMD_SET_BAND:
        if (q->len != 1) { r = R_BAD_LEN; break; }
        if (!app.tca_ready) { r = R_NOT_READY; break; }
        switch (band_set(&app.band, &band_io, a[0], hal_ms())) {
        case BAND_OK: r = R_OK; break;
        case BAND_BADARG: r = R_BAD_ARG; break;
        case BAND_BUSY_TX: r = R_BUSY_TX; break;
        default: r = R_IO_ERR; break;
        }
        read_pins();            /* band_tick() must see the new pins */
        if (app.band.race)
            app.warn |= W_BAND_RACE;
        d[0] = app.band.code;
        d[1] = app.band.latched;
        n = 2;
        break;

    case CMD_SET_PLIMIT:
        if (q->len != 2) { r = R_BAD_LEN; break; }
        app.host_limit_mw = get_u16(a);
        break;

    case CMD_SET_IDQ: {
        if (q->len != 2) { r = R_BAD_LEN; break; }
        uint16_t ma = get_u16(a);
        if (ma > 1550u) { r = R_BAD_ARG; break; }       /* below the 1.57 A hardware low corner */
        app.host_idq_ma = (float)ma;
        break;
    }

    case CMD_FAULT_RESET: {
        if (q->len != 0) { r = R_BAD_LEN; break; }
        struct fault_in fi;
        memset(&fi, 0, sizeof fi);
        fi.now = hal_ms();
        fi.ptt_act = tx_now();
        fi.t_hs_c10 = app.m.t_hs_c10;
        fi.soft = app.soft;
        enum fault_reset_result fr = fault_host_reset(&app.fault, &fi);
        r = fr == FR_OK ? R_OK : fr == FR_BUSY_TX ? R_BUSY_TX : R_NOT_READY;
        if (fr == FR_OK)
            app.wdg_lock = false;
        break;
    }

    case CMD_CLEAR_WARN:
        if (q->len != 0) { r = R_BAD_LEN; break; }
        app.warn = app.cal_from_flash ? 0 : W_CAL_DEFAULTS;
        break;

    case CMD_SET_FAN:
        if (q->len != 2) { r = R_BAD_LEN; break; }
        app.fan.override_mv = get_u16(a);
        break;

    case CMD_CAL_GET: {
        int32_t v;
        if (q->len != 1) { r = R_BAD_LEN; break; }
        if (!cal_get(a[0], &v)) { r = R_BAD_ARG; break; }
        d[0] = a[0];
        put_u32(&d[1], (uint32_t)v);
        n = 5;
        break;
    }

    case CMD_CAL_SET:
        if (q->len != 5) { r = R_BAD_LEN; break; }
        if (tx_now()) { r = R_BUSY_TX; break; }
        if (!cal_set(a[0], (int32_t)get_u32(&a[1]))) { r = R_BAD_ARG; break; }
        if (a[0] == CAL_IDQ_MA)
            app.host_idq_ma = (float)CAL(IDQ_MA);
        break;

    case CMD_CAL_SAVE: {
        if (q->len != 0) { r = R_BAD_LEN; break; }
        if (tx_now()) { r = R_BUSY_TX; break; }
        static uint32_t rec[CAL_RECORD_WORDS];
        size_t w = cal_pack(rec);
        hal_wdg_kick();
        if (!hal_cal_write(rec, w)) { r = R_FLASH_ERR; break; }
        app.cal_from_flash = true;
        app.warn &= (uint16_t)~W_CAL_DEFAULTS;
        break;
    }

    case CMD_CAL_DEFAULTS:
        if (q->len != 0) { r = R_BAD_LEN; break; }
        if (tx_now()) { r = R_BUSY_TX; break; }
        cal_defaults();
        app.host_idq_ma = (float)CAL(IDQ_MA);
        break;

    case CMD_REBOOT:
        if (q->len != 0) { r = R_BAD_LEN; break; }
        if (tx_now()) { r = R_BUSY_TX; break; }
        app.reboot_pending = true;
        break;

    default:
        r = R_BAD_CMD;
        break;
    }
    out[0] = r;
    *out_len = (uint8_t)(n + 1);
}

void app_poll_rs485(void)
{
    uint8_t c;
    uint32_t t;
    while (!hal_rs485_busy() && hal_rs485_getc(&c, &t)) {
        if (proto_rx_byte(&app.rx, c, t) != PROTO_RX_FRAME)
            continue;
        const struct proto_frame *q = &app.rx.frame;
        if (q->addr != (uint8_t)CAL(RS485_ADDR) || (q->cmd & PROTO_RESP_FLAG))
            continue;
        uint8_t payload[PROTO_MAX_DATA];
        uint8_t len;
        uint8_t addr = (uint8_t)CAL(RS485_ADDR);  /* reply from the old address */
        app_command(q, payload, &len);
        static uint8_t frame[PROTO_MAX_FRAME];
        unsigned fl = proto_build(frame, addr, (uint8_t)(q->cmd | PROTO_RESP_FLAG), q->seq,
                                  payload, len);
        hal_rs485_send(frame, fl);
        break;      /* one request at a time (half duplex) */
    }
    if (app.reboot_pending && !hal_rs485_busy())
        hal_reboot();
}
