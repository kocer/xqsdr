/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only */
#include "cal.h"
#include "crc.h"
#include <string.h>

int32_t cal_v[CAL_COUNT];

static const int32_t cal_def[CAL_COUNT] = {
#define CAL_DEF(n, d, lo, hi) d,
    CAL_LIST(CAL_DEF)
#undef CAL_DEF
};
static const int32_t cal_lo[CAL_COUNT] = {
#define CAL_LO(n, d, lo, hi) lo,
    CAL_LIST(CAL_LO)
#undef CAL_LO
};
static const int32_t cal_hi[CAL_COUNT] = {
#define CAL_HI(n, d, lo, hi) hi,
    CAL_LIST(CAL_HI)
#undef CAL_HI
};

void cal_defaults(void)
{
    memcpy(cal_v, cal_def, sizeof cal_v);
}

bool cal_get(unsigned id, int32_t *v)
{
    if (id >= CAL_COUNT)
        return false;
    *v = cal_v[id];
    return true;
}

static bool ascending(const int32_t *p, unsigned first, unsigned n)
{
    for (unsigned i = first + 1; i < first + n; i++)
        if (p[i] <= p[i - 1])
            return false;
    return true;
}

static bool non_increasing(const int32_t *p, unsigned first, unsigned n)
{
    for (unsigned i = first + 1; i < first + n; i++)
        if (p[i] > p[i - 1])
            return false;
    return true;
}

bool cal_check(const int32_t *p)
{
    for (unsigned i = 0; i < CAL_COUNT; i++)
        if (p[i] < cal_lo[i] || p[i] > cal_hi[i])
            return false;
    if (!ascending(p, CAL_DET_X0, 8) || !ascending(p, CAL_DET_Y0, 8))
        return false;
    if (!ascending(p, CAL_VIN_DR_X0_MV, 4) || !non_increasing(p, CAL_VIN_DR_Y0_DB10, 4))
        return false;
    if (!ascending(p, CAL_VSWR_DR_X0_PM, 6) || !non_increasing(p, CAL_VSWR_DR_Y0_DB10, 6))
        return false;
    if (!(p[CAL_T_DERATE_START_C10] < p[CAL_T_DERATE_END_C10] &&
          p[CAL_T_DERATE_END_C10] <= p[CAL_T_STOP_C10] &&
          p[CAL_T_REARM_C10] < p[CAL_T_STOP_C10]))
        return false;
    if (!(p[CAL_FAN_T_ON_C10] < p[CAL_FAN_T_FULL_C10] && p[CAL_FAN_MIN_MV] <= p[CAL_FAN_MAX_MV] &&
          p[CAL_FAN_TX_MIN_MV] <= p[CAL_FAN_MAX_MV]))
        return false;
    if (p[CAL_VIN_MIN_MV] >= p[CAL_VIN_MAX_MV])
        return false;
    return true;
}

bool cal_set(unsigned id, int32_t v)
{
    if (id >= CAL_COUNT)
        return false;
    int32_t tmp[CAL_COUNT];
    memcpy(tmp, cal_v, sizeof tmp);
    tmp[id] = v;
    if (!cal_check(tmp))
        return false;
    cal_v[id] = v;
    return true;
}

size_t cal_pack(uint32_t *w)
{
    w[0] = CAL_MAGIC;
    w[1] = CAL_LAYOUT | ((uint32_t)CAL_COUNT << 16);
    for (unsigned i = 0; i < CAL_COUNT; i++)
        w[2 + i] = (uint32_t)cal_v[i];
    w[2 + CAL_COUNT] = crc32_ieee((const uint8_t *)w, (2u + CAL_COUNT) * 4u);
    for (unsigned i = 3 + CAL_COUNT; i < CAL_RECORD_WORDS; i++)
        w[i] = 0xFFFFFFFFu;
    return CAL_RECORD_WORDS;
}

bool cal_unpack(const uint32_t *w, size_t avail_words)
{
    if (avail_words < 4 || w[0] != CAL_MAGIC)
        return false;
    uint32_t layout = w[1] & 0xFFFFu;
    uint32_t count = w[1] >> 16;
    if (layout != CAL_LAYOUT || count == 0 || count + 3u > avail_words)
        return false;
    if (crc32_ieee((const uint8_t *)w, (2u + count) * 4u) != w[2 + count])
        return false;
    int32_t tmp[CAL_COUNT];
    memcpy(tmp, cal_def, sizeof tmp);
    for (unsigned i = 0; i < count && i < CAL_COUNT; i++)
        tmp[i] = (int32_t)w[2 + i];
    if (!cal_check(tmp))
        return false;
    memcpy(cal_v, tmp, sizeof cal_v);
    return true;
}
