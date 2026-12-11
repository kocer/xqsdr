// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// C++ port of software/tuning/xqsdr_tuning.py (PROTOCOL.md section 9).
// The comments and sources of every rule are in the Python file. Keep both
// identical: software/tuning/test_tuning.py compares them with plan_dump.
#include "TuningPlan.hpp"

#include <algorithm>
#include <cmath>
#include <tuple>

namespace xqsdr {
namespace {

constexpr double kAdcFs = 80e6;
constexpr double kDacFs = 160e6;
constexpr double kRef = 160e6;
constexpr int kRSet[] = {2, 3, 4, 5};
// Loop filter limit (calc/lo_loop.py): N <= 150 keeps the phase margin >= 40 deg.
constexpr long long kNLoopMax = 150;
constexpr double kVcoMin = 3000e6;
constexpr double kVcoMax = 6000e6;
constexpr int kDivs[] = {1, 2, 4, 8, 16, 32, 64, 128};
constexpr long long kNMin = 16;
constexpr long long kNMax = 65535;
constexpr double kHfMin = 40e3;      // LW/MW arm (HF_BPF code 7) from 40 kHz
constexpr double kHfMax = 54e6;
constexpr double kTxHfMin = 1.8e6;   // HF transmit from 160 m (the LW/MW arm is RX only)
constexpr int kHfLwMw = 7;
constexpr double kWideMin = 54e6;    // wide RX path (sheet 06, calc/wb_wide.py)
constexpr double kWideMax = 4000e6;
constexpr double kWideIf140Below = 100e6;

constexpr int LOW = 1;
constexpr int HIGH = -1;

struct Band { int code; double lo, hi; };
const Band kHfBpf[] = {{1, 1.8e6, 2.0e6}, {2, 3.5e6, 4.0e6}, {3, 5.25e6, 7.3e6},
                       {4, 10.1e6, 14.35e6}, {5, 18.0e6, 29.7e6}, {6, 50e6, 54e6},
                       {7, 40e3, 1.71e6}};
const Band kPaBands[] = {{1, 1.8e6, 2.0e6}, {2, 3.5e6, 4.0e6}, {3, 5.25e6, 7.3e6},
                         {4, 10.1e6, 14.35e6}, {5, 18.068e6, 21.45e6},
                         {6, 24.89e6, 29.7e6}, {7, 50e6, 54e6}};

struct IfWindow { double min, max, centre; int reg; };
const IfWindow kIf60 = {50e6, 70e6, 60e6, 0};
const IfWindow kIf140 = {130e6, 150e6, 140e6, 1};   // firmware/NOTES.md 3.2, calc/lo_loop.py

// Side map entry: from frequency, side, lowest IF (0 = none).
struct SideEntry { double from; int side; double if_min; };

struct RxArm {
    int arm;
    double lo, hi;
    const IfWindow *win;
    std::vector<SideEntry> map;
};

const std::vector<RxArm> &rxArms()
{
    static const std::vector<RxArm> arms = {
        {1, 2300e6, 2400e6, &kIf60, {{0.0, LOW, 0}, {2311.25e6, HIGH, 58e6},
                                     {2319.25e6, HIGH, 54e6}, {2327.25e6, HIGH, 0}}},
        {2, 2400e6, 2483.5e6, &kIf60, {{0.0, HIGH, 58e6}, {2402.25e6, HIGH, 54e6},
                                       {2410.25e6, HIGH, 0}, {2440.25e6, LOW, 0},
                                       {2470e6, LOW, 54e6}, {2478e6, LOW, 58e6}}},
        {3, 1525e6, 1635e6, &kIf140, {{0.0, LOW, 140e6}}},
        {4, 1670e6, 1710e6, &kIf140, {{0.0, LOW, 0}}},
        {5, 1240e6, 1300e6, &kIf140, {{0.0, LOW, 0}}},
        {6, 1559.1e6, 1605.9e6, &kIf60, {{0.0, LOW, 0}, {1567.1e6, LOW, 54e6},
                                         {1572.1e6, LOW, 58e6}, {1603.1e6, HIGH, 54e6},
                                         {1605.1e6, HIGH, 0}}},
        {7, 430e6, 440e6, &kIf60, {{0.0, LOW, 0}}},
        {8, 135e6, 148e6, &kIf60, {{0.0, HIGH, 0}}},
    };
    return arms;
}

int rxArmPriority(int arm) { return arm == 6 ? 0 : 1; }

struct TxArm {
    int arm;
    double lo, hi;
    bool iq;
    bool pre;
    std::vector<SideEntry> map;   // empty: distance rule
};

const std::vector<TxArm> &txArms()
{
    static const std::vector<TxArm> arms = {
        {1, 2300e6, 2400.5e6, true, true, {}},
        {2, 2401e6, 2450e6, true, true, {{0.0, LOW, 0}}},
        {5, 1240e6, 1300e6, true, true, {}},
        {7, 430e6, 440e6, true, false, {{0.0, LOW, 0}}},
        {8, 144e6, 146e6, false, true, {{0.0, LOW, 0}}},
    };
    return arms;
}

const IfWindow kTxMixIf = {50e6, 70e6, 60e6, 0};
const IfWindow kTxIqOffset = {5e6, 50e6, 50e6, 0};

double rhalf(double x) { return std::floor(x + 0.5); }

double fold(double x, double fs) { return x - rhalf(x / fs) * fs; }

int32_t ftw(double f, double fs)
{
    double v = rhalf(f / fs * 4294967296.0);
    v = std::max(-2147483648.0, std::min(2147483647.0, v));
    return static_cast<int32_t>(static_cast<long long>(v));
}

int divIndex(int div)
{
    for (int i = 0; i < 8; i++)
        if (kDivs[i] == div) return i;
    return 0;
}

struct LoPick { int r; int div; long long n; double lo; double off; };

bool pickLo(double f, int sign, double wmin, double wmax, double centre, bool preferOffset,
            LoPick &out)
{
    double loMin, loMax;
    if (sign > 0) { loMin = f - wmax; loMax = f - wmin; }
    else { loMin = f + wmin; loMax = f + wmax; }
    bool found = false;
    std::tuple<long long, long long, int, long long> best;
    for (int r : kRSet) {
        const double pfd = kRef / r;
        for (int div : kDivs) {
            long long nLo = std::max({(long long)std::ceil(loMin * div / pfd - 1e-9),
                                      (long long)std::ceil(kVcoMin / pfd - 1e-9), kNMin});
            long long nHi = std::min({(long long)std::floor(loMax * div / pfd + 1e-9),
                                      (long long)std::floor(kVcoMax / pfd + 1e-9), kNMax,
                                      kNLoopMax});
            for (long long n = nLo; n <= nHi; n++) {
                const double lo = n * pfd / div;
                const double off = sign * (f - lo);
                if (!(wmin - 1e-6 <= off && off <= wmax + 1e-6)) continue;
                std::tuple<long long, long long, int, long long> key;
                if (preferOffset)
                    key = std::make_tuple((long long)rhalf(std::fabs(off - centre) / 1e6),
                                          (long long)r, div, n);
                else
                    key = std::make_tuple((long long)r,
                                          (long long)rhalf(std::fabs(off - centre)), div, n);
                if (!found || key < best) {
                    found = true;
                    best = key;
                    out = {r, div, n, lo, off};
                }
            }
        }
    }
    return found;
}

std::pair<int, double> mapSide(const std::vector<SideEntry> &map, double f)
{
    int side = map[0].side;
    double ifMin = map[0].if_min;
    for (const auto &e : map) {
        if (f >= e.from) { side = e.side; ifMin = e.if_min; }
    }
    return {side, ifMin};
}

int imageSide(double f, double lo, double hi, double offset)
{
    const double dLow = lo - (f - 2 * offset);
    const double dHigh = (f + 2 * offset) - hi;
    return dLow >= dHigh ? 1 : -1;
}

LoSetting loSetting(const LoPick &p, bool outputB)
{
    LoSetting s;
    s.enabled = true;
    s.pfd_hz = kRef / p.r;
    s.vco_hz = p.n * s.pfd_hz;
    s.freq_hz = p.n * s.pfd_hz / p.div;
    s.r_div = p.r;
    s.n = static_cast<uint32_t>(p.n);
    s.out_div = p.div;
    s.output_b = outputB;
    s.regs = max2871Registers(p.r, s.n, p.div, outputB);
    return s;
}

std::vector<std::pair<double, double>> merge(std::vector<std::pair<double, double>> spans,
                                             double hfMin)
{
    std::sort(spans.begin(), spans.end());
    std::vector<std::pair<double, double>> r = {{hfMin, kHfMax}};
    for (const auto &s : spans) {
        if (s.first <= r.back().second)
            r.back().second = std::max(r.back().second, s.second);
        else
            r.push_back(s);
    }
    return r;
}

}  // namespace

std::array<uint32_t, 6> max2871Registers(int r_div, uint32_t n, int out_div, bool output_b)
{
    const double pfd = kRef / r_div;
    const uint32_t diva = static_cast<uint32_t>(divIndex(out_div));
    const long long cp = std::max(0LL, std::min(15LL, (long long)rhalf(16.0 * n / 60.0) - 1));
    const long long bs = std::max(1LL, std::min(1023LL, (long long)rhalf(pfd / 50e3)));
    const long long cdiv = std::max(1LL, std::min(4095LL, (long long)rhalf(pfd / 100e3)));
    const uint32_t lds = pfd > 32e6 ? 1u : 0u;
    std::array<uint32_t, 6> r{};
    r[0] = (1u << 31) | (n << 15);
    r[1] = (1u << 15) | (4095u << 3) | 1u;
    r[2] = (lds << 31) | (6u << 26) | (static_cast<uint32_t>(r_div) << 14) |
           (static_cast<uint32_t>(cp) << 9) | (1u << 8) | (1u << 7) | (1u << 6) | 2u;
    r[3] = (1u << 24) | (static_cast<uint32_t>(cdiv) << 3) | 3u;
    const uint32_t out = output_b ? ((1u << 8) | (3u << 6)) : ((1u << 5) | (3u << 3));
    r[4] = (3u << 29) | ((static_cast<uint32_t>(bs >> 8) & 3u) << 24) | (1u << 23) |
           (diva << 20) | ((static_cast<uint32_t>(bs) & 0xFFu) << 12) | (1u << 10) | out | 4u;
    r[5] = (3u << 29) | (1u << 24) | (1u << 22) | 5u;
    return r;
}

std::vector<std::pair<double, double>> rxRanges()
{
    std::vector<std::pair<double, double>> s;
    for (const auto &a : rxArms()) s.emplace_back(a.lo, a.hi);
    s.emplace_back(kWideMin, kWideMax);
    return merge(s, kHfMin);
}

std::vector<std::pair<double, double>> txRanges()
{
    std::vector<std::pair<double, double>> s;
    for (const auto &a : txArms()) s.emplace_back(a.lo, a.hi);
    return merge(s, kTxHfMin);
}

namespace {

// Wide path (no sub-band arm): below 100 MHz IF 140 with high-side LO, from
// 100 MHz IF 60 with low-side LO (rule and reason: xqsdr_tuning.py).
RxPlan planRxWide(RxPlan p, double f)
{
    const bool if140 = f < kWideIf140Below;
    const IfWindow *w0 = if140 ? &kIf140 : &kIf60;
    const IfWindow *w1 = if140 ? &kIf60 : &kIf140;
    const int s0 = if140 ? HIGH : LOW;
    // Fallbacks (integer-N grid gaps): other side, then the other IF.
    const struct { const IfWindow *w; int s; } tries[] = {
        {w0, s0}, {w0, -s0}, {w1, s0}, {w1, -s0}};
    LoPick pick{};
    int s = 0;
    const IfWindow *wp = nullptr;
    for (const auto &t : tries) {
        if (pickLo(f, t.s, t.w->min, t.w->max, t.w->centre, false, pick)) {
            s = t.s;
            wp = t.w;
            break;
        }
    }
    if (!wp) {
        p.error = "no integer-N LO with the IF in its window";
        return p;
    }
    if (wp != w0 || s != s0) p.warnings.push_back("preferred IF or LO side not available");
    const IfWindow &w = *wp;
    p.path = RxPath::Wb;
    p.arm = 0;
    p.wide = true;
    p.if_sel = w.reg;
    p.if_hz = pick.off;
    p.adc_channel = 1;
    p.side = s > 0 ? LoSide::Low : LoSide::High;
    p.lo = loSetting(pick, false);
    p.image_hz = f - s * 2 * pick.off;
    p.warnings.push_back("wide path: low image rejection (use a dual-LO scan)");
    p.nco_hz = fold(s * pick.off, kAdcFs);
    p.nco_ftw = ftw(p.nco_hz, kAdcFs);
    p.valid = true;
    return p;
}

}  // namespace

RxPlan planRx(double rf_hz, double xo_ppb)
{
    const double f = rf_hz / (1.0 + xo_ppb * 1e-9);
    RxPlan p;
    p.rf_hz = rf_hz;
    if (kHfMin <= f && f <= kHfMax) {
        p.path = RxPath::Hf;
        p.adc_channel = 0;
        for (const auto &b : kHfBpf) {
            if (b.lo <= f && f <= b.hi) { p.hf_bpf = b.code; break; }
        }
        p.nco_hz = fold(f, kAdcFs);
        p.nco_ftw = ftw(p.nco_hz, kAdcFs);
        if (p.hf_bpf == kHfLwMw) {
            p.hf_pre_allowed = false;
            p.warnings.push_back("LW/MW arm: preamp off, PE4312 bypassed (HF_ATT has no effect)");
        }
        if (p.hf_bpf == 0 && f > kAdcFs - kHfMax)
            p.warnings.push_back("alias: 80 MHz - f is in the pass band (bypass, no band filter)");
        if (std::fabs(p.nco_hz) > 0.95 * kAdcFs / 2)
            p.warnings.push_back("near fs/2 of the ADC");
        p.valid = true;
        return p;
    }
    const RxArm *arm = nullptr;
    std::tuple<int, double, int> bestKey;
    for (const auto &a : rxArms()) {
        if (!(a.lo <= f && f <= a.hi)) continue;
        auto key = std::make_tuple(rxArmPriority(a.arm), -std::min(f - a.lo, a.hi - f), a.arm);
        if (!arm || key < bestKey) { arm = &a; bestKey = key; }
    }
    if (!arm) {
        if (kWideMin < f && f <= kWideMax) return planRxWide(p, f);
        p.error = "frequency not in a supported RX band";
        return p;
    }
    const IfWindow &w = *arm->win;
    const auto sm = mapSide(arm->map, f);
    const int s0 = sm.first;
    struct Try { int s; double a, b, c; };
    std::vector<Try> tries;
    if (sm.second > 0) tries.push_back({s0, sm.second, w.max, 0.5 * (sm.second + w.max)});
    tries.push_back({s0, w.min, w.max, w.centre});
    if (arm->map.size() > 1) tries.push_back({-s0, w.min, w.max, w.centre});
    LoPick pick{};
    int s = 0;
    bool ok = false;
    for (const auto &t : tries) {
        if (pickLo(f, t.s, t.a, t.b, t.c, false, pick)) {
            s = t.s;
            ok = true;
            if (s != s0)
                p.warnings.push_back("preferred LO side not available: less image rejection");
            break;
        }
    }
    if (!ok) {
        p.error = "no integer-N LO with the IF in its window";
        return p;
    }
    p.path = RxPath::Wb;
    p.arm = arm->arm;
    p.if_sel = w.reg;
    p.if_hz = pick.off;
    p.adc_channel = 1;
    p.side = s > 0 ? LoSide::Low : LoSide::High;
    p.lo = loSetting(pick, false);
    p.image_hz = f - s * 2 * pick.off;
    p.nco_hz = fold(s * pick.off, kAdcFs);
    p.nco_ftw = ftw(p.nco_hz, kAdcFs);
    p.valid = true;
    return p;
}

TxPlan planTx(double rf_hz, double xo_ppb)
{
    const double f = rf_hz / (1.0 + xo_ppb * 1e-9);
    TxPlan p;
    p.rf_hz = rf_hz;
    if (kTxHfMin <= f && f <= kHfMax) {
        p.path = TxPath::Hf;
        p.out_mode = 1;
        p.offset_hz = f;
        for (const auto &b : kPaBands) {
            if (b.lo <= f && f <= b.hi) { p.pa_band = b.code; break; }
        }
        if (p.pa_band == 0)
            p.warnings.push_back("no PA filter for this frequency: main board output only");
        p.nco_hz = f;
        p.nco_ftw = ftw(f, kDacFs);
        p.valid = true;
        return p;
    }
    const TxArm *arm = nullptr;
    std::tuple<double, int> bestKey;
    for (const auto &a : txArms()) {
        if (!(a.lo <= f && f <= a.hi)) continue;
        auto key = std::make_tuple(-std::min(f - a.lo, a.hi - f), a.arm);
        if (!arm || key < bestKey) { arm = &a; bestKey = key; }
    }
    if (!arm) {
        p.error = "frequency not in a supported TX band";
        return p;
    }
    LoPick pick{};
    int s = 0;
    if (!arm->iq) {
        const IfWindow &w = kTxMixIf;
        s = mapSide(arm->map, f).first;
        if (!pickLo(f, s, w.min, w.max, w.centre, false, pick)) {
            p.error = "no integer-N LO with the TX IF in its window";
            return p;
        }
        p.path = TxPath::WbMix;
        p.out_mode = 1;
        p.lo = loSetting(pick, false);
    } else {
        const IfWindow &w = kTxIqOffset;
        const int s0 = arm->map.empty() ? imageSide(f, arm->lo, arm->hi, w.centre)
                                        : mapSide(arm->map, f).first;
        bool ok = false;
        for (int t : {s0, -s0}) {
            if (pickLo(f, t, w.min, w.max, w.centre, true, pick)) { s = t; ok = true; break; }
        }
        if (!ok) {
            p.error = "no integer-N LO with the baseband offset in its window";
            return p;
        }
        p.path = TxPath::WbIq;
        p.out_mode = 2;
        p.lo = loSetting(pick, true);
    }
    const double nco = s * pick.off;
    p.arm = arm->arm;
    p.pre_driver = arm->pre;
    p.side = s > 0 ? LoSide::Low : LoSide::High;
    p.offset_hz = pick.off;
    p.nco_hz = nco;
    p.nco_ftw = ftw(nco, kDacFs);
    p.image_hz = f - 2 * nco;
    p.lo_leak_hz = pick.lo;
    p.valid = true;
    return p;
}

}  // namespace xqsdr
