/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only */
#include "plimit.h"
#include "cal.h"
#include "conv.h"
#include <math.h>

void plimit_compute(const struct plimit_in *in, struct plimit_out *out)
{
    uint16_t why = 0;
    out->derate_db10 = 0;

    if (!in->armed) {
        out->limit_mw = 0;
        out->reasons = PL_FAULT;
        return;
    }
    if (in->band < 1 || in->band > 7 || !in->band_known) {
        out->limit_mw = 0;
        out->reasons = PL_NOBAND;
        return;
    }
    if (in->t_hs_c10 >= (float)CAL(T_STOP_C10)) {
        out->limit_mw = 0;
        out->reasons = PL_TEMP;
        return;
    }

    float pmax = (float)cal_v[CAL_PMAX_B1_MW + in->band - 1];

    float d_vin = pwl(&cal_v[CAL_VIN_DR_X0_MV], &cal_v[CAL_VIN_DR_Y0_DB10], 4, in->vin_mv);
    float d_vswr = pwl(&cal_v[CAL_VSWR_DR_X0_PM], &cal_v[CAL_VSWR_DR_Y0_DB10], 6, in->gamma_pm);
    float d_pen = in->penalty ? -(float)CAL(TRIP_PENALTY_DB10) : 0.0f;
    if (d_vin < 0.0f)
        why |= PL_VIN;
    if (d_vswr < 0.0f)
        why |= PL_VSWR;
    if (d_pen < 0.0f)
        why |= PL_PENALTY;
    float db10 = d_vin + d_vswr + d_pen;
    out->derate_db10 = (int16_t)lrintf(db10);

    float p = pmax * powf(10.0f, db10 / 100.0f);       /* 0.1 dB units */
    if (pmax < 15000.0f)
        why |= PL_BAND;

    float iq = in->idq_ma / (float)CAL(IDQ_FULL_MA);
    float p_idq = pmax * iq * iq;
    if (p_idq < p) {
        p = p_idq;
        why |= PL_IDQ;
    }
    if ((float)in->host_mw < p) {
        p = (float)in->host_mw;
        why |= PL_HOST;
    }
    if (p < 0.0f)
        p = 0.0f;
    out->limit_mw = (uint32_t)p;
    out->reasons = why;
}
