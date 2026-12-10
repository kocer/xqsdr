/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * Host unit tests: protocol and CRC, calibration record, power limit,
 * derating and fan, bias setpoint and trim, band state machine, fault
 * policy, and the application with the board model (fake_hal.c).
 */
#include "app.h"
#include "band.h"
#include "bias.h"
#include "cal.h"
#include "conv.h"
#include "crc.h"
#include "fake_hal.h"
#include "fault.h"
#include "plimit.h"
#include "proto.h"
#include "thermal.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

static int n_checks, n_fail;
static const char *cur;

#define CHECK(c) do { n_checks++; if (!(c)) { n_fail++; \
    printf("FAIL %s:%d [%s] %s\n", __FILE__, __LINE__, cur, #c); } } while (0)
#define NEAR(a, b, tol) do { double a_ = (a), b_ = (b); n_checks++; \
    if (fabs(a_ - b_) > (tol)) { n_fail++; \
    printf("FAIL %s:%d [%s] %s = %g, expected %g +- %g\n", __FILE__, __LINE__, cur, #a, a_, b_, (double)(tol)); } } while (0)
#define RUN(t) do { cur = #t; cal_defaults(); t(); } while (0)

/* ================================================================ CRC, protocol */

static void t_crc(void)
{
    const uint8_t s[] = "123456789";
    CHECK(crc16_ccitt(CRC16_INIT, s, 9) == 0x29B1);
    CHECK(crc32_ieee(s, 9) == 0xCBF43926u);
}

static enum proto_rx_result feed(struct proto_rx *rx, const uint8_t *p, unsigned n, uint32_t t)
{
    enum proto_rx_result r = PROTO_RX_NONE;
    for (unsigned i = 0; i < n; i++) {
        r = proto_rx_byte(rx, p[i], t);
        if (r != PROTO_RX_NONE && i + 1 < n)
            return (enum proto_rx_result)-1;   /* result before the end */
    }
    return r;
}

static void t_proto(void)
{
    struct proto_rx rx;
    uint8_t f[PROTO_MAX_FRAME];
    uint8_t d[3] = {0x10, 0xA5, 0x00};
    unsigned n = proto_build(f, 1, CMD_SET_BAND, 7, d, 3);
    CHECK(n == 10);
    CHECK(f[0] == PROTO_SOF && f[1] == 1 && f[2] == CMD_SET_BAND && f[3] == 7 && f[4] == 3);
    uint16_t c = crc16_ccitt(CRC16_INIT, &f[1], 7);
    CHECK(f[8] == (c & 0xFF) && f[9] == (c >> 8));

    proto_rx_init(&rx);
    CHECK(feed(&rx, f, n, 100) == PROTO_RX_FRAME);
    CHECK(rx.frame.addr == 1 && rx.frame.cmd == CMD_SET_BAND && rx.frame.seq == 7);
    CHECK(rx.frame.len == 3 && memcmp(rx.frame.data, d, 3) == 0);

    /* garbage before SOF, then two frames back to back */
    uint8_t g[40] = {0x00, 0x13, 0xFF};
    unsigned k = 3;
    k += proto_build(&g[k], 1, CMD_PING, 1, 0, 0);
    unsigned k2 = k;
    k += proto_build(&g[k], 1, CMD_GET_STATUS, 2, 0, 0);
    proto_rx_init(&rx);
    CHECK(feed(&rx, g, k2, 5) == PROTO_RX_FRAME && rx.frame.cmd == CMD_PING && rx.frame.len == 0);
    CHECK(feed(&rx, &g[k2], k - k2, 5) == PROTO_RX_FRAME && rx.frame.cmd == CMD_GET_STATUS);

    /* CRC error: each flipped byte after SOF is detected */
    for (unsigned i = 1; i < n; i++) {
        uint8_t b[PROTO_MAX_FRAME];
        memcpy(b, f, n);
        b[i] ^= 0x04;
        proto_rx_init(&rx);
        enum proto_rx_result r = PROTO_RX_NONE;
        for (unsigned j = 0; j < n; j++)
            r = proto_rx_byte(&rx, b[j], 10);
        if (i == 4) {
            /* LEN changed 3 -> 7: frame incomplete (waits), no false accept */
            CHECK(r == PROTO_RX_NONE);
        } else {
            CHECK(r == PROTO_RX_ERR_CRC);
        }
    }

    /* LEN above the maximum */
    uint8_t bad[] = {PROTO_SOF, 1, 2, 3, PROTO_MAX_DATA + 1};
    proto_rx_init(&rx);
    CHECK(feed(&rx, bad, 5, 0) == PROTO_RX_ERR_LEN);
    CHECK(rx.n_len == 1);

    /* gap inside a frame resets; the next frame is received */
    proto_rx_init(&rx);
    CHECK(feed(&rx, f, 5, 100) == PROTO_RX_NONE);
    CHECK(feed(&rx, f, n, 100 + PROTO_GAP_MS + 1) == PROTO_RX_FRAME);
    CHECK(rx.n_gap == 1);
    /* no reset for a gap within the limit */
    proto_rx_init(&rx);
    CHECK(feed(&rx, f, 5, 100) == PROTO_RX_NONE);
    CHECK(feed(&rx, &f[5], n - 5, 100 + PROTO_GAP_MS) == PROTO_RX_FRAME);

    CHECK(proto_build(f, 1, 0, 0, d, PROTO_MAX_DATA + 1) == 0);

    /* example frames of PROTOCOL.md */
    const uint8_t ping[] = {0xA5, 0x01, 0x00, 0x00, 0x00, 0x74, 0xF2};
    CHECK(proto_build(f, 1, CMD_PING, 0, 0, 0) == 7 && memcmp(f, ping, 7) == 0);
    const uint8_t band[] = {0xA5, 0x01, 0x10, 0x18, 0x01, 0x04, 0x8D, 0x39};
    uint8_t four = 4;
    CHECK(proto_build(f, 1, CMD_SET_BAND, 0x18, &four, 1) == 8 && memcmp(f, band, 8) == 0);
    const uint8_t lim[] = {0xA5, 0x01, 0x11, 0x19, 0x02, 0x10, 0x27, 0xFD, 0x34};
    uint8_t l[2];
    put_u16(l, 10000);
    CHECK(proto_build(f, 1, CMD_SET_PLIMIT, 0x19, l, 2) == 9 && memcmp(f, lim, 9) == 0);
    const uint8_t rep[] = {0xA5, 0x01, 0x80, 0x00, 0x01, 0x00, 0x54, 0x55};
    proto_rx_init(&rx);
    CHECK(feed(&rx, rep, 8, 0) == PROTO_RX_FRAME && rx.frame.cmd == 0x80 && rx.frame.data[0] == 0);
}

/* ================================================================ calibration */

static void t_cal(void)
{
    CHECK(cal_check(cal_v));
    CHECK(CAL(IDQ_MA) == 1500);
    CHECK(!cal_set(CAL_IDQ_MA, 1600));                    /* above 1.55 A */
    CHECK(cal_set(CAL_IDQ_MA, 1400) && CAL(IDQ_MA) == 1400);
    CHECK(!cal_set(CAL_FAN_MAX_MV, 13000));               /* 15 V rule: 12 V maximum */
    CHECK(!cal_set(CAL_DET_X3, 10));                      /* table no longer ascending */
    CHECK(!cal_set(CAL_VIN_DR_Y1_DB10, 5));               /* reduction must be <= 0 */
    CHECK(!cal_set(CAL_T_DERATE_END_C10, 520));           /* above T_STOP 51.5 C */
    CHECK(!cal_set(CAL_COUNT, 0));
    int32_t v;
    CHECK(!cal_get(CAL_COUNT, &v));

    uint32_t rec[CAL_RECORD_WORDS];
    CHECK(cal_set(CAL_REFL_TRIP_MV, 333));
    size_t w = cal_pack(rec);
    CHECK(w == CAL_RECORD_WORDS && (w & 1) == 0);
    cal_defaults();
    CHECK(cal_unpack(rec, w) && CAL(REFL_TRIP_MV) == 333 && CAL(IDQ_MA) == 1400);
    rec[5] ^= 1;
    cal_defaults();
    CHECK(!cal_unpack(rec, w) && CAL(REFL_TRIP_MV) == 302);
    rec[5] ^= 1;
    /* older layout with fewer parameters: those load, the rest stay default */
    uint32_t old[8] = {CAL_MAGIC, CAL_LAYOUT | (3u << 16), 5, 1100000, 7};
    old[5] = crc32_ieee((const uint8_t *)old, 5 * 4);
    CHECK(cal_unpack(old, 8) && CAL(ISNS1_OFS_MA) == 5 && CAL(ISNS1_GAIN_PPM) == 1100000 &&
          CAL(ISNS2_OFS_MA) == 7 && CAL(REFL_TRIP_MV) == 302);
    /* valid CRC but a value out of range: refused */
    cal_defaults();
    uint32_t bad[8] = {CAL_MAGIC, CAL_LAYOUT | (1u << 16), 999};
    bad[3] = crc32_ieee((const uint8_t *)bad, 3 * 4);
    CHECK(!cal_unpack(bad, 8) && CAL(ISNS1_OFS_MA) == 0);
    /* erased flash */
    uint32_t ff[8];
    memset(ff, 0xFF, sizeof ff);
    CHECK(!cal_unpack(ff, 8));
}

/* ================================================================ conversions */

static void t_conv(void)
{
    bool open;
    /* NTC divider values of sheet 07: 0.43 V at 25 C, 1.10 V at 52.5 C */
    NEAR(conv_ntc_c10(0.430f / 3.3f * 4095.0f, &open), 250, 3);
    CHECK(!open);
    NEAR(conv_ntc_c10(1.100f / 3.3f * 4095.0f, &open), 525, 3);
    /* 2.14 V = 90 C in the docstring (NTC table); the B25/50 model reads
     * about 1.3 C lower there: tolerance 15 */
    NEAR(conv_ntc_c10(2.14f / 3.3f * 4095.0f, &open), 900, 15);
    conv_ntc_c10(0.0f, &open);
    CHECK(open);
    NEAR(conv_isns_ma(1, 600.0f), 1500, 0.01);            /* 0.4 V/A */
    NEAR(conv_vin_mv(13800.0f * 12.0f / 112.0f), 13800, 0.5);
    NEAR(conv_vdda_mv(1504.0f, 1654), 3299, 2);
    NEAR(conv_power_mw(38700.0f), 14977, 1);              /* 15 W: 38.7 V peak */
    NEAR(conv_tmp102_c10((int16_t)(0x190 << 4)), 250, 0.01);   /* 25 C */
    NEAR(conv_tmp102_c10((int16_t)(0xE70 << 4)), -250, 0.01); /* -25 C */
    /* forward chain at 15 W: amplifier 0.62 V peak (sheet 06) */
    float det = pwl(&cal_v[CAL_DET_Y0], &cal_v[CAL_DET_X0], 8, 620.0f);
    NEAR(conv_vfwd_mv(conv_det_amp_mv(det), 4), 38750, 50);
}

/* ================================================================ power limit */

static struct plimit_in pl_in(void)
{
    struct plimit_in in = {
        .vin_mv = 13800, .gamma_pm = 0, .band = 4, .band_known = true, .host_mw = 65535,
        .idq_ma = 1500, .t_hs_c10 = 300, .penalty = false, .armed = true,
    };
    return in;
}

static void t_plimit(void)
{
    struct plimit_in in = pl_in();
    struct plimit_out o;
    plimit_compute(&in, &o);
    CHECK(o.limit_mw == 15000 && o.reasons == 0);

    in.vin_mv = 14000;                        /* start of the reduction */
    plimit_compute(&in, &o);
    CHECK(o.limit_mw == 15000);
    in.vin_mv = 15000;                        /* -1 dB */
    plimit_compute(&in, &o);
    NEAR(o.limit_mw, 15000 * pow(10, -0.1), 2);
    CHECK(o.reasons == PL_VIN && o.derate_db10 == -10);
    in.vin_mv = 14500;                        /* -0.5 dB */
    plimit_compute(&in, &o);
    NEAR(o.limit_mw, 15000 * pow(10, -0.05), 2);

    in = pl_in();
    in.gamma_pm = 333;                        /* VSWR 2: -3.0 dB */
    plimit_compute(&in, &o);
    NEAR(o.limit_mw, 15000 * pow(10, -0.3), 2);
    CHECK(o.reasons == PL_VSWR);
    in.vin_mv = 15000;                        /* both: -4 dB */
    plimit_compute(&in, &o);
    NEAR(o.limit_mw, 15000 * pow(10, -0.4), 2);
    CHECK(o.reasons == (PL_VIN | PL_VSWR));
    in.gamma_pm = 1000;                       /* open or short: -10 dB */
    in.vin_mv = 13000;
    plimit_compute(&in, &o);
    NEAR(o.limit_mw, 1500, 1);

    in = pl_in();
    in.penalty = true;
    plimit_compute(&in, &o);
    NEAR(o.limit_mw, 15000 * pow(10, -0.3), 2);
    CHECK(o.reasons == PL_PENALTY);

    in = pl_in();
    in.host_mw = 5000;
    plimit_compute(&in, &o);
    CHECK(o.limit_mw == 5000 && o.reasons == PL_HOST);

    in = pl_in();
    in.idq_ma = 900;                          /* class A limit (900/1350)^2 */
    plimit_compute(&in, &o);
    NEAR(o.limit_mw, 15000.0 * (900.0 / 1350.0) * (900.0 / 1350.0), 2);
    CHECK(o.reasons == PL_IDQ);

    in = pl_in();
    cal_set(CAL_PMAX_B7_MW, 12000);
    in.band = 7;
    plimit_compute(&in, &o);
    CHECK(o.limit_mw == 12000 && o.reasons == PL_BAND);

    in = pl_in();
    in.t_hs_c10 = 515;
    plimit_compute(&in, &o);
    CHECK(o.limit_mw == 0 && o.reasons == PL_TEMP);
    in = pl_in();
    in.band = 0;
    plimit_compute(&in, &o);
    CHECK(o.limit_mw == 0 && o.reasons == PL_NOBAND);
    in = pl_in();
    in.band_known = false;
    plimit_compute(&in, &o);
    CHECK(o.limit_mw == 0 && o.reasons == PL_NOBAND);
    in = pl_in();
    in.armed = false;
    plimit_compute(&in, &o);
    CHECK(o.limit_mw == 0 && o.reasons == PL_FAULT);

    /* monotonic: more PA_VIN or more reflection never gives more power */
    in = pl_in();
    uint32_t prev = 0xFFFFFFFFu;
    for (int v = 11000; v <= 16000; v += 100) {
        in.vin_mv = (float)v;
        plimit_compute(&in, &o);
        CHECK(o.limit_mw <= prev);
        prev = o.limit_mw;
    }
    in = pl_in();
    prev = 0xFFFFFFFFu;
    for (int g = 0; g <= 1000; g += 10) {
        in.gamma_pm = (float)g;
        plimit_compute(&in, &o);
        CHECK(o.limit_mw <= prev);
        prev = o.limit_mw;
    }
}

/* ================================================================ derating, fan */

static void t_thermal(void)
{
    NEAR(thermal_idq_ma(300, 1500), 1500, 0.01);
    NEAR(thermal_idq_ma(460, 1500), 1500, 0.01);
    NEAR(thermal_idq_ma(485, 1500), 1200, 0.5);          /* half way 46 -> 51 C */
    NEAR(thermal_idq_ma(510, 1500), 900, 0.01);
    NEAR(thermal_idq_ma(600, 1500), 900, 0.01);
    NEAR(thermal_idq_ma(600, 800), 800, 0.01);           /* host below the minimum */
    float prev = 2000;
    for (int t = 400; t <= 530; t += 5) {
        float i = thermal_idq_ma((float)t, 1500);
        CHECK(i <= prev);
        prev = i;
    }

    struct fan f = {0};
    CHECK(fan_target_mv(&f, 300, false) == 0);
    NEAR(fan_target_mv(&f, 350, false), 6000, 0.1);
    NEAR(fan_target_mv(&f, 400, false), 9000, 0.1);
    NEAR(fan_target_mv(&f, 450, false), 12000, 0.1);
    NEAR(fan_target_mv(&f, 600, false), 12000, 0.1);
    NEAR(fan_target_mv(&f, 330, false), 6000, 0.1);      /* hysteresis: still on */
    CHECK(fan_target_mv(&f, 310, false) == 0);           /* off below 32 C */
    NEAR(fan_target_mv(&f, 250, true), 9000, 0.1);       /* transmit minimum */

    /* 15 V rule: duty x PA_VIN <= 12 V */
    for (int v = 11000; v <= 16000; v += 250) {
        uint16_t d = fan_duty_pm(12000, (float)v);
        CHECK(d * (float)v / 1000.0f <= 12000.0f + 0.01f);
    }
    CHECK(fan_duty_pm(12000, 15000) == 800);
    CHECK(fan_duty_pm(12000, 11000) == 1000);
    CHECK(fan_duty_pm(12000, 0) == 750);                 /* PA_VIN not known: computed for 16 V */
    CHECK(fan_duty_pm(0, 13800) == 0);
    f.override_mv = 20000;                               /* override limited to 12 V */
    NEAR(fan_target_mv(&f, 250, false), 12000, 0.1);
}

/* ================================================================ bias */

static void t_bias(void)
{
    /* firmware/NOTES.md 6 table */
    NEAR(bias_duty_nominal(1500, 3300) / 4096.0, 0.911, 0.001);
    NEAR(bias_duty_nominal(1000, 3300) / 4096.0, 0.607, 0.001);
    NEAR(bias_duty_nominal(500, 3300) / 4096.0, 0.304, 0.001);
    NEAR(bias_duty_nominal(1647, 3300) / 4096.0, 1.000, 0.002);

    struct bias b;
    bias_init(&b, 1.0f);
    /* without bias enable: jump */
    uint16_t d = bias_tick(&b, 0, 1500, 3300, false, 0, 0);
    CHECK(d == bias_duty_nominal(1500, 3300));
    /* 97 % maximum */
    d = bias_tick(&b, 1, 1550, 2900, false, 0, 0);
    CHECK(d == BIAS_DUTY_MAX && (b.flags & BIAS_F_LIMIT));

    /* trim: the PWM-to-setpoint path is 3 % low on this board */
    bias_init(&b, 1.0f);
    uint32_t t = 100;
    float i = 0;
    bias_tick(&b, t, 1500, 3300, false, 0, 0);
    for (int k = 0; k < 1000; k++, t++) {
        d = bias_tick(&b, t, 1500, 3300, true, i, i);
        i = (float)d / 4096.0f * 3.3f * 0.199601f * 0.97f / 0.4e-3f;   /* servo follows */
    }
    NEAR(i, 1500, 5);
    NEAR(b.trim, 1.0 / 0.97, 0.005);
    CHECK(!(b.flags & (BIAS_F_SERVO | BIAS_F_TRIM_RANGE | BIAS_F_IMBALANCE)));

    /* ramp while the bias is on: setpoint step 1500 -> 1000 mA */
    uint16_t d0 = b.duty;
    d = bias_tick(&b, t++, 1000, 3300, true, i, i);
    CHECK(d0 - d == BIAS_RAMP_PER_MS);
    for (int k = 0; k < 2000; k++)
        d = bias_tick(&b, t++, 1000, 3300, true, 1000, 1000);
    NEAR(d, bias_duty_nominal(1000, 3300) * b.trim, 2);

    /* servo not in regulation (current 50 % low): no trim, flag */
    bias_init(&b, 1.0f);
    bias_tick(&b, 999, 1500, 3300, false, 0, 0);
    for (int k = 0; k < 200; k++)
        bias_tick(&b, 1000 + k, 1500, 3300, true, 750, 750);
    CHECK(b.flags & BIAS_F_SERVO);
    NEAR(b.trim, 1.0, 1e-6);
    /* imbalance */
    bias_init(&b, 1.0f);
    bias_tick(&b, 999, 1500, 3300, false, 0, 0);
    for (int k = 0; k < 200; k++)
        bias_tick(&b, 1000 + k, 1500, 3300, true, 1800, 1200);
    CHECK(b.flags & BIAS_F_IMBALANCE);
    /* trim range limit */
    bias_init(&b, 1.0f);
    bias_tick(&b, 999, 1500, 3300, false, 0, 0);
    for (int k = 0; k < 3000; k++)
        bias_tick(&b, 1000 + k, 1500, 3300, true, 1300, 1300);
    CHECK(b.flags & BIAS_F_TRIM_RANGE);
    NEAR(b.trim, BIAS_TRIM_MAX, 1e-6);
}

/* ================================================================ band */

struct fio {
    uint8_t out, cfg;
    bool ptt, tx_en;
    bool fail_write, fail_read, stuck_pins;
    bool ptt_after_write;
    int writes, reads;
};

static bool f_read(void *c, uint8_t *p)
{
    struct fio *f = c;
    f->reads++;
    if (f->fail_read)
        return false;
    uint8_t v = f->stuck_pins ? 0 : (uint8_t)(f->out & TCA_OUTPUT_MASK);
    if (f->ptt) v |= 1u << TCA_BIT_PTT_ACT;
    if (f->tx_en) v |= 1u << TCA_BIT_TX_EN;
    *p = v;
    return true;
}

static bool f_write(void *c, uint8_t out)
{
    struct fio *f = c;
    f->writes++;
    if (f->fail_write)
        return false;
    f->out = out;
    if (f->ptt_after_write) {
        f->ptt = true;
        f->tx_en = true;
    }
    return true;
}

static uint8_t f_pins(struct fio *f)
{
    uint8_t p;
    f_read(f, &p);
    return p;
}

static void t_band(void)
{
    struct fio f = {0};
    struct band_io io = {f_read, f_write, &f};
    struct band b;
    band_init(&b);
    CHECK(b.code == 0 && b.latched == 0);

    /* code mapping: code bit n -> 74HC237 An -> TCA bit (pinmap.h) */
    for (uint8_t c = 0; c < 8; c++)
        CHECK(band_pins_to_code(band_code_to_pins(c)) == c);

    CHECK(band_set(&b, &io, 8, 0) == BAND_BADARG && f.writes == 0);
    CHECK(band_set(&b, &io, 4, 0) == BAND_OK && b.code == 4 && b.latched == 4 && f.writes == 1);
    CHECK(band_pins_to_code(f.out) == 4 && b.settling);
    band_tick(&b, &io, true, f_pins(&f), 5);
    CHECK(b.settling);
    band_tick(&b, &io, true, f_pins(&f), 10);
    CHECK(!b.settling);
    /* same code again: no write */
    CHECK(band_set(&b, &io, 4, 20) == BAND_OK && f.writes == 1);

    /* refused during PTT and during PA_TX_EN: no write */
    f.ptt = true;
    CHECK(band_set(&b, &io, 2, 30) == BAND_BUSY_TX && f.writes == 1 && b.code == 4);
    f.ptt = false;
    f.tx_en = true;
    CHECK(band_set(&b, &io, 2, 31) == BAND_BUSY_TX && f.writes == 1 && b.code == 4);
    f.tx_en = false;

    /* latched at the PA_TX_EN edge, held during transmit */
    band_tick(&b, &io, true, f_pins(&f), 40);
    f.ptt = f.tx_en = true;
    band_tick(&b, &io, true, f_pins(&f), 41);
    CHECK(b.latched == 4);
    f.ptt = f.tx_en = false;
    band_tick(&b, &io, true, f_pins(&f), 60);

    /* race: PTT comes on between the check and the write */
    f.ptt_after_write = true;
    CHECK(band_set(&b, &io, 6, 100) == BAND_BUSY_TX);
    CHECK(b.code == 6 && b.race && b.latched == BAND_UNKNOWN);
    band_tick(&b, &io, true, f_pins(&f), 101);      /* still in transmit */
    CHECK(b.race && b.latched == BAND_UNKNOWN);
    f.ptt_after_write = false;
    f.ptt = f.tx_en = false;
    band_tick(&b, &io, true, f_pins(&f), 200);       /* PTT off: latch transparent */
    CHECK(!b.race && b.latched == 6);

    /* write error */
    f.fail_write = true;
    CHECK(band_set(&b, &io, 1, 300) == BAND_IO_ERR && b.io_err);
    f.fail_write = false;
    band_tick(&b, &io, true, f_pins(&f), 301);       /* tick writes the code again */
    CHECK(!b.io_err && band_pins_to_code(f.out) == 6);
    /* read error */
    f.fail_read = true;
    CHECK(band_set(&b, &io, 1, 310) == BAND_IO_ERR);
    f.fail_read = false;
    /* pins do not follow (expander lost its configuration) */
    f.stuck_pins = true;
    CHECK(band_set(&b, &io, 3, 320) == BAND_IO_ERR && b.io_err);
    int w = f.writes;
    f.ptt = true;                                    /* no rewrite during PTT */
    band_tick(&b, &io, true, f_pins(&f), 321);
    CHECK(f.writes == w);
    f.ptt = false;
    f.stuck_pins = false;
    band_tick(&b, &io, true, f_pins(&f), 322);
    CHECK(f.writes == w + 1 && !b.io_err && b.code == 3);
}

/* ================================================================ fault */

static struct fault_in fin(uint32_t now)
{
    struct fault_in in;
    memset(&in, 0, sizeof in);
    in.now = now;
    in.pins_valid = true;
    in.pins_ms = now;
    in.t_hs_c10 = 300;
    return in;
}

static uint32_t arm(struct fault *f, uint32_t t)
{
    fault_init(f);
    CHECK(!fault_tick(f, &(struct fault_in){.now = t, .pins_valid = true, .pins_ms = t}));
    fault_selftest_done(f, true, t);
    for (int k = 1; k <= 25; k++) {
        struct fault_in in = fin(t + (uint32_t)k);
        fault_tick(f, &in);
    }
    CHECK(f->state == FS_ARMED && fault_mcu_en(f));
    return t + 26;
}

static uint32_t run(struct fault *f, uint32_t t, uint32_t ms, struct fault_in tmpl)
{
    for (uint32_t k = 0; k < ms; k++, t++) {
        tmpl.now = t;
        tmpl.pins_ms = t;
        fault_tick(f, &tmpl);
    }
    return t;
}

static void t_fault(void)
{
    struct fault f;
    fault_init(&f);
    struct fault_in in = fin(0);
    CHECK(!fault_tick(&f, &in) && f.state == FS_SELFTEST);
    fault_selftest_done(&f, false, 1);
    CHECK(f.state == FS_SELFTEST);

    /* classification */
    struct fault_snapshot s = {0};
    CHECK(fault_classify(&s) == FAULT_C_OVP_OR_UNKNOWN);
    s.refl_det_mv = 290;
    CHECK(fault_classify(&s) == FAULT_C_REFL);
    s.refl_det_mv = 0;
    s.i2_ma = 2600;
    CHECK(fault_classify(&s) == FAULT_C_OC2);
    s.i2_ma = 0;
    s.t_hs_c10 = 524;
    CHECK(fault_classify(&s) == FAULT_C_OT);
    s.t_hs_c10 = 0;
    s.ntc_open = true;
    CHECK(fault_classify(&s) == FAULT_C_NTC_OPEN);

    /* reflected-power trip: re-arm only after PTT off for 200 ms */
    uint32_t t = arm(&f, 100);
    in = fin(t);
    in.pa_fault = true;
    in.ptt_act = true;
    in.snap.refl_det_mv = 400;
    CHECK(fault_tick(&f, &in));                       /* PA_MCU_EN stays high: latch visible */
    CHECK(f.state == FS_TRIPPED && f.cause == FAULT_C_REFL && fault_penalty(&f, t));
    CHECK(fault_word(&f, 0) == (FAULT_HW_TRIP | FAULT_C_REFL));
    t = run(&f, t + 1, 500, in);                      /* PTT still active */
    CHECK(f.state == FS_TRIPPED);
    in.ptt_act = false;
    t = run(&f, t, FAULT_REARM_PTT_OFF_MS - 1, in);
    CHECK(f.state == FS_TRIPPED);
    t = run(&f, t, 1, in);
    CHECK(f.state == FS_REARM_LOW && !fault_mcu_en(&f));
    in.pa_fault = false;                              /* MCU_EN low cleared the latch */
    t = run(&f, t, FAULT_REARM_LOW_MS, in);
    CHECK(f.state == FS_REARM_CHECK && fault_mcu_en(&f));
    t = run(&f, t, FAULT_REARM_CHECK_MS + 1, in);
    CHECK(f.state == FS_ARMED);
    CHECK(fault_penalty(&f, t) && !fault_penalty(&f, 100 + 26 + 60000 + 1));

    /* stale PA_FAULT read (taken before the re-arm) does not count */
    t = arm(&f, 1000);
    in = fin(t);
    in.pa_fault = true;
    in.pins_ms = f.since;               /* read before the state change */
    fault_tick(&f, &in);
    CHECK(f.state == FS_ARMED);

    /* over-temperature: re-arm only below T_REARM */
    t = arm(&f, 2000);
    in = fin(t);
    in.pa_fault = true;
    in.t_hs_c10 = 526;
    in.snap.t_hs_c10 = 526;
    fault_tick(&f, &in);
    CHECK(f.cause == FAULT_C_OT && !fault_penalty(&f, t + 1));
    t = run(&f, t + 1, 1000, in);
    CHECK(f.state == FS_TRIPPED);
    in.t_hs_c10 = 449;
    t = run(&f, t, 2, in);
    CHECK(f.state == FS_REARM_LOW);

    /* over-current and open NTC: lockout, host reset needed */
    t = arm(&f, 3000);
    in = fin(t);
    in.pa_fault = true;
    in.snap.i1_ma = 2700;
    t = run(&f, t, 2, in);
    CHECK(f.state == FS_LOCKOUT && !fault_mcu_en(&f));
    CHECK(fault_word(&f, 0) & FAULT_LOCKOUT);
    in = fin(t);
    t = run(&f, t, 5000, in);
    CHECK(f.state == FS_LOCKOUT);
    in.ptt_act = true;
    CHECK(fault_host_reset(&f, &in) == FR_BUSY_TX);
    in.ptt_act = false;
    in.t_hs_c10 = 460;
    CHECK(fault_host_reset(&f, &in) == FR_NOT_READY);
    in.t_hs_c10 = 300;
    CHECK(fault_host_reset(&f, &in) == FR_OK && f.state == FS_REARM_LOW);
    t = run(&f, t, 30, in);
    CHECK(f.state == FS_ARMED);

    t = arm(&f, 10000);
    in = fin(t);
    in.pa_fault = true;
    in.snap.ntc_open = true;
    t = run(&f, t, 2, in);
    CHECK(f.state == FS_LOCKOUT && (f.cause & FAULT_C_NTC_OPEN));

    /* three trips within 60 s: lockout */
    t = arm(&f, 20000);
    for (int k = 0; k < 3; k++) {
        in = fin(t);
        in.pa_fault = true;
        t = run(&f, t, 1, in);
        CHECK(f.state == FS_TRIPPED || f.state == FS_LOCKOUT);
        in.pa_fault = false;
        t = run(&f, t, 300, in);
    }
    CHECK(f.state == FS_LOCKOUT && f.trips_total == 3);
    /* host reset clears the history */
    in = fin(t);
    CHECK(fault_host_reset(&f, &in) == FR_OK);
    CHECK(fault_recent_trips(&f, t) == 0 && !fault_penalty(&f, t));

    /* two trips 61 s apart: no lockout */
    t = arm(&f, 100000);
    in = fin(t);
    in.pa_fault = true;
    t = run(&f, t, 1, in);
    in.pa_fault = false;
    t = run(&f, t, 61000, in);
    CHECK(f.state == FS_ARMED);
    in.pa_fault = true;
    t = run(&f, t, 1, in);
    CHECK(f.state == FS_TRIPPED && fault_recent_trips(&f, t) == 1);

    /* trip still present at the re-arm check: counts, then lockout */
    t = arm(&f, 300000);
    in = fin(t);
    in.pa_fault = true;
    t = run(&f, t, 2000, in);
    CHECK(f.state == FS_LOCKOUT && f.trips_total >= 3);

    /* soft fault: PA_VIN high -> MCU_EN low, back after the condition */
    t = arm(&f, 400000);
    in = fin(t);
    in.soft = FAULT_S_VIN_HIGH;
    t = run(&f, t, 1, in);
    CHECK(f.state == FS_SOFT_OFF && !fault_mcu_en(&f));
    CHECK(fault_word(&f, in.soft) & FAULT_S_VIN_HIGH);
    t = run(&f, t, 1000, in);
    CHECK(f.state == FS_SOFT_OFF);
    in.soft = 0;
    t = run(&f, t, FAULT_SOFT_CLEAR_MS - 2, in);
    CHECK(f.state == FS_SOFT_OFF);
    t = run(&f, t, 3, in);
    CHECK(f.state == FS_REARM_CHECK);
    t = run(&f, t, 25, in);
    CHECK(f.state == FS_ARMED);
    /* soft fault does not clear while PTT is active */
    in.soft = FAULT_S_OVERDRIVE;
    in.ptt_act = true;
    t = run(&f, t, 1, in);
    in.soft = 0;
    t = run(&f, t, 2000, in);
    CHECK(f.state == FS_SOFT_OFF);
    in.ptt_act = false;
    t = run(&f, t, 600, in);
    CHECK(f.state == FS_REARM_CHECK || f.state == FS_ARMED);

    /* idle drain current: lockout */
    t = arm(&f, 500000);
    in = fin(t);
    in.soft = FAULT_S_IDLE_CURRENT;
    t = run(&f, t, 1, in);
    CHECK(f.state == FS_LOCKOUT && (fault_word(&f, 0) & FAULT_S_IDLE_CURRENT));
}

/* ================================================================ application + board model */

static void tick_ms(unsigned n)
{
    for (unsigned k = 0; k < n; k++) {
        fk.ms++;
        app_tick();
    }
}

static uint8_t cmd(uint8_t c, const uint8_t *d, uint8_t n, uint8_t *out, uint8_t *olen)
{
    struct proto_frame q = {.addr = 1, .cmd = c, .seq = 0, .len = n};
    if (n)
        memcpy(q.data, d, n);
    app_command(&q, out, olen);
    return out[0];
}

static void boot(void)
{
    app_init();
    tick_ms(400);
}

static void t_app(void)
{
    uint8_t o[PROTO_MAX_DATA], ol;

    /* boot: PA_MCU_EN low until the self-test passes */
    fake_reset();
    app_init();
    tick_ms(50);
    CHECK(!fk.mcu_en && fk.bias_pwm == 0);
    tick_ms(350);
    CHECK(app.selftest == 0 && fk.mcu_en && app.fault.state == FS_ARMED);
    CHECK(app.warn & W_CAL_DEFAULTS);
    CHECK(fk.tca_cfg == (uint8_t)~TCA_OUTPUT_MASK && (fk.tca_out & TCA_OUTPUT_MASK) == 0);
    /* idle: band 0, limit 0 */
    CHECK(app.limit_mw == 0 && (app.limit_reasons & PL_NOBAND));
    /* bias PWM set to 1.50 A while idle */
    NEAR(fk.bias_pwm, bias_duty_nominal(1500, 3300), 3);

    /* PTT at boot: wait */
    fake_reset();
    fk.ptt = true;
    boot();
    CHECK(!fk.mcu_en && (app.selftest & ST_PTT) && (app.warn & W_PTT_AT_BOOT));
    fk.ptt = false;
    tick_ms(300);
    CHECK(fk.mcu_en);

    /* trip present at boot (e.g. no reference): self-test fails */
    fake_reset();
    fk.trip = true;
    boot();
    CHECK(!fk.mcu_en && (app.selftest & ST_TRIP));
    fk.trip = false;
    tick_ms(200);
    CHECK(fk.mcu_en);

    /* PA_VIN out of range at boot */
    fake_reset();
    fk.mv[ADC_IDX_PA_VIN_MON] = 15800.0f * 12.0f / 112.0f;
    boot();
    CHECK(!fk.mcu_en && (app.selftest & ST_VIN));

    /* band commands */
    fake_reset();
    boot();
    uint8_t b = 4;
    CHECK(cmd(CMD_SET_BAND, &b, 1, o, &ol) == R_OK && ol == 3 && o[1] == 4);
    CHECK(band_pins_to_code(fk.tca_out) == 4);
    tick_ms(20);
    CHECK(app.limit_mw == 15000);
    fk.ptt = true;
    tick_ms(10);
    b = 5;
    CHECK(cmd(CMD_SET_BAND, &b, 1, o, &ol) == R_BUSY_TX && band_pins_to_code(fk.tca_out) == 4);
    b = 9;
    fk.ptt = false;
    tick_ms(10);
    CHECK(cmd(CMD_SET_BAND, &b, 1, o, &ol) == R_BAD_ARG);
    CHECK(cmd(CMD_SET_BAND, 0, 0, o, &ol) == R_BAD_LEN);

    /* status and telemetry */
    CHECK(cmd(CMD_GET_STATUS, 0, 0, o, &ol) == R_OK && ol == 20);
    CHECK(o[1] == FS_ARMED && o[4] == 4 && get_u16(&o[6]) == 15000);
    CHECK(cmd(CMD_GET_TELEMETRY, 0, 0, o, &ol) == R_OK && ol == 48);
    NEAR(get_u16(&o[1]), 13800, 10);
    NEAR((int16_t)get_u16(&o[7]), 250, 3);
    CHECK(cmd(CMD_GET_VERSION, 0, 0, o, &ol) == R_OK && ol == 23 && o[4] == PROTO_VERSION);
    CHECK(cmd(0x7F, 0, 0, o, &ol) == R_BAD_CMD);

    /* host limit and Idq */
    uint8_t v[2];
    put_u16(v, 5000);
    CHECK(cmd(CMD_SET_PLIMIT, v, 2, o, &ol) == R_OK);
    tick_ms(20);
    CHECK(app.limit_mw == 5000);
    put_u16(v, 65535);
    cmd(CMD_SET_PLIMIT, v, 2, o, &ol);
    put_u16(v, 1600);
    CHECK(cmd(CMD_SET_IDQ, v, 2, o, &ol) == R_BAD_ARG);
    put_u16(v, 1200);
    CHECK(cmd(CMD_SET_IDQ, v, 2, o, &ol) == R_OK);
    tick_ms(5);
    NEAR(fk.bias_pwm, bias_duty_nominal(1200, 3300), 3);

    /* PA_VIN 15 V: -1 dB */
    put_u16(v, 1500);
    cmd(CMD_SET_IDQ, v, 2, o, &ol);
    fk.mv[ADC_IDX_PA_VIN_MON] = 15000.0f * 12.0f / 112.0f;
    tick_ms(40);
    NEAR(app.limit_mw, 15000 * pow(10, -0.1), 30);
    fk.mv[ADC_IDX_PA_VIN_MON] = 13800.0f * 12.0f / 112.0f;
    tick_ms(40);

    /* transmit with a reflected-power trip */
    fk.ptt = true;
    tick_ms(10);
    CHECK(fake_pins() & (1u << TCA_BIT_TX_EN));
    fk.peak_mv[ADC_IDX_PA_REFL_DET] = 600.0f;        /* detector peak before the trip */
    fk.trip = true;
    tick_ms(2);
    fk.trip = false;
    fk.peak_mv[ADC_IDX_PA_REFL_DET] = 0.0f;
    tick_ms(5);
    CHECK(app.fault.state == FS_TRIPPED && app.fault.cause == FAULT_C_REFL);
    CHECK(!(fake_pins() & (1u << TCA_BIT_TX_EN)) && fk.latch);
    cmd(CMD_GET_STATUS, 0, 0, o, &ol);
    CHECK(get_u16(&o[16]) == (FAULT_HW_TRIP | FAULT_C_REFL) && get_u16(&o[6]) == 0);
    tick_ms(1000);                                    /* PTT still on: no re-arm */
    CHECK(app.fault.state == FS_TRIPPED && fk.latch);
    fk.ptt = false;
    tick_ms(300);
    CHECK(app.fault.state == FS_ARMED && !fk.latch && fk.mcu_en);
    tick_ms(20);
    NEAR(app.limit_mw, 15000 * pow(10, -0.3), 30);   /* trip penalty */

    /* overdrive: forward power far above the limit during transmit */
    fake_reset();
    boot();
    b = 3;
    cmd(CMD_SET_BAND, &b, 1, o, &ol);
    put_u16(v, 2000);
    cmd(CMD_SET_PLIMIT, v, 2, o, &ol);
    tick_ms(20);
    fk.ptt = true;
    /* about 15 W forward: amplifier 620 mV -> detector reading */
    fk.mv[ADC_IDX_PA_FWD_DET] = pwl(&cal_v[CAL_DET_Y0], &cal_v[CAL_DET_X0], 8, 620.0f);
    tick_ms(50);
    CHECK(fk.mcu_en);
    tick_ms(100);
    CHECK(!fk.mcu_en && app.fault.state == FS_SOFT_OFF);
    fk.mv[ADC_IDX_PA_FWD_DET] = 0.0f;
    fk.ptt = false;
    tick_ms(800);
    CHECK(fk.mcu_en && app.fault.state == FS_ARMED);

    /* idle current (bias kill failed): lockout */
    fake_reset();
    boot();
    fk.mv[ADC_IDX_PA_ISNS_1] = 400.0f;               /* 1 A without PA_TX_EN */
    tick_ms(100);
    CHECK(!fk.mcu_en && app.fault.state == FS_LOCKOUT);
    fk.mv[ADC_IDX_PA_ISNS_1] = 0.0f;
    tick_ms(10);
    CHECK(cmd(CMD_FAULT_RESET, 0, 0, o, &ol) == R_OK);
    tick_ms(50);
    CHECK(fk.mcu_en);

    /* over-temperature derating and fan */
    fake_reset();
    boot();
    fake_set_ntc(48.5f);
    tick_ms(20);
    NEAR(app.idq_eff_ma, 1200, 10);
    CHECK(app.warn & W_OT_DERATE);
    CHECK(fk.fan_pm > 0 && fk.fan_pm * 13.8f <= 12000.0f);

    /* calibration: set, save, reboot loads it */
    fake_reset();
    boot();
    uint8_t cs[5] = {CAL_REFL_TRIP_MV};
    put_u32(&cs[1], 350);
    CHECK(cmd(CMD_CAL_SET, cs, 5, o, &ol) == R_OK);
    put_u32(&cs[1], 100000);
    CHECK(cmd(CMD_CAL_SET, cs, 5, o, &ol) == R_BAD_ARG);
    fk.ptt = true;
    tick_ms(10);
    CHECK(cmd(CMD_CAL_SAVE, 0, 0, o, &ol) == R_BUSY_TX);
    fk.ptt = false;
    tick_ms(10);
    CHECK(cmd(CMD_CAL_SAVE, 0, 0, o, &ol) == R_OK);
    cal_defaults();
    app_init();
    CHECK(app.cal_from_flash && CAL(REFL_TRIP_MV) == 350 && !(app.warn & W_CAL_DEFAULTS));
    uint8_t id = CAL_REFL_TRIP_MV;
    CHECK(cmd(CMD_CAL_GET, &id, 1, o, &ol) == R_OK && ol == 6 && get_u32(&o[2]) == 350);
    fk.flash_fail = true;
    CHECK(cmd(CMD_CAL_SAVE, 0, 0, o, &ol) == R_FLASH_ERR);

    /* RS-485 path: request bytes in, reply frame out */
    fake_reset();
    boot();
    fk.rx_len = proto_build(fk.rx, 1, CMD_PING, 0x42, 0, 0);
    fk.rx_len += proto_build(&fk.rx[fk.rx_len], 2, CMD_PING, 0x43, 0, 0);   /* other address */
    app_poll_rs485();
    CHECK(fk.tx_len == 8 && fk.tx[2] == (CMD_PING | 0x80) && fk.tx[3] == 0x42 && fk.tx[5] == R_OK);
    fk.tx_len = 0;
    app_poll_rs485();
    app_poll_rs485();
    CHECK(fk.tx_len == 0);

    /* watchdog repeat: lockout after the self-test */
    fake_reset();
    fk.reset_cause = RST_IWDG;
    fk.wdg_repeat = 3;
    boot();
    CHECK(!fk.mcu_en && app.fault.state == FS_LOCKOUT && (app.warn & W_WDG_RESET));
    CHECK(cmd(CMD_FAULT_RESET, 0, 0, o, &ol) == R_OK);
    tick_ms(50);
    CHECK(fk.mcu_en);

    /* expander lost: soft fault */
    fake_reset();
    boot();
    fk.tca_fail = true;
    tick_ms(30);
    CHECK(!fk.mcu_en);
    fk.tca_fail = false;
    tick_ms(800);
    CHECK(fk.mcu_en);
}

int main(void)
{
    RUN(t_crc);
    RUN(t_proto);
    RUN(t_cal);
    RUN(t_conv);
    RUN(t_plimit);
    RUN(t_thermal);
    RUN(t_bias);
    RUN(t_band);
    RUN(t_fault);
    RUN(t_app);
    printf("%d checks, %d failed\n", n_checks, n_fail);
    return n_fail ? 1 : 0;
}
