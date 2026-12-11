// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// plan_dump: print xqsdr tuning plans as CSV, one line per frequency.
// software/tuning/test_tuning.py compares this output with the Python
// reference planner.
//
// Usage:
//   plan_dump rx|tx FREQ_HZ [FREQ_HZ ...]
//   plan_dump rx|tx sweep START_HZ STOP_HZ STEP_HZ
//   plan_dump --header            print the two column lists and stop
// Option (before the direction): --ppb VALUE  (XO error, default 0)
//
// CSV columns (no header line in the data output):
//   rx: dir,rf_hz,valid,path,hf_bpf,arm,if_sel,side,if_hz,lo_hz,r_div,n,
//       out_div,nco_hz,nco_ftw,image_hz,reg0,reg1,reg2,reg3,reg4,reg5
//   tx: dir,rf_hz,valid,path,pa_band,arm,pre_driver,side,offset_hz,lo_hz,
//       r_div,n,out_div,output_b,out_mode,nco_hz,nco_ftw,image_hz,
//       lo_leak_hz,reg0,reg1,reg2,reg3,reg4,reg5
// Field formats:
//   dir: "rx" or "tx"; frequencies (Hz): %.3f; path: RxPath / TxPath enum
//   value (rx: -1 none, 0 HF, 1 WB; tx: 0 none, 1 HF, 2 WB mixer, 3 WB IQ);
//   side: 0 none, 1 low, 2 high; valid, pre_driver, output_b: 0 or 1;
//   nco_ftw: signed decimal; reg0..reg5: MAX2871 register k as 0x%08x
//   (0x00000000 when the LO is off). An invalid plan prints valid=0 and
//   zeros in all other fields (rf_hz keeps the requested frequency).
#include <cerrno>
#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

#include "TuningPlan.hpp"

using namespace xqsdr;

static const char *RX_COLS =
    "dir,rf_hz,valid,path,hf_bpf,hf_pre_allowed,wide,arm,if_sel,side,if_hz,lo_hz,r_div,n,out_div,"
    "nco_hz,nco_ftw,image_hz,reg0,reg1,reg2,reg3,reg4,reg5";
static const char *TX_COLS =
    "dir,rf_hz,valid,path,pa_band,arm,pre_driver,side,offset_hz,lo_hz,r_div,n,"
    "out_div,output_b,out_mode,nco_hz,nco_ftw,image_hz,lo_leak_hz,"
    "reg0,reg1,reg2,reg3,reg4,reg5";

static void printRegs(const LoSetting &lo, bool valid)
{
    for (int k = 0; k < 6; k++)
        std::printf(",0x%08" PRIx32, (valid && lo.enabled) ? lo.regs[k] : 0u);
    std::printf("\n");
}

static void dumpRx(double f, double ppb)
{
    RxPlan p = planRx(f, ppb);
    if (!p.valid) {
        std::printf("rx,%.3f,0,0,0,0,0,0,0,0,0.000,0.000,0,0,0,0.000,0,0.000", f);
        printRegs(p.lo, false);
        return;
    }
    const LoSetting &lo = p.lo;
    std::printf("rx,%.3f,1,%d,%d,%d,%d,%d,%d,%d,%.3f,%.3f,%d,%" PRIu32 ",%d,%.3f,%" PRId32 ",%.3f",
                f, static_cast<int>(p.path), p.hf_bpf, p.hf_pre_allowed ? 1 : 0,
                p.wide ? 1 : 0, p.arm, p.if_sel,
                static_cast<int>(p.side), p.if_hz,
                lo.enabled ? lo.freq_hz : 0.0, lo.enabled ? lo.r_div : 0,
                lo.enabled ? lo.n : 0u, lo.enabled ? lo.out_div : 0,
                p.nco_hz, p.nco_ftw, p.image_hz);
    printRegs(lo, true);
}

static void dumpTx(double f, double ppb)
{
    TxPlan p = planTx(f, ppb);
    if (!p.valid) {
        std::printf("tx,%.3f,0,0,0,0,0,0,0.000,0.000,0,0,0,0,0,0.000,0,0.000,0.000", f);
        printRegs(p.lo, false);
        return;
    }
    const LoSetting &lo = p.lo;
    std::printf("tx,%.3f,1,%d,%d,%d,%d,%d,%.3f,%.3f,%d,%" PRIu32 ",%d,%d,%d,%.3f,%" PRId32
                ",%.3f,%.3f",
                f, static_cast<int>(p.path), p.pa_band, p.arm, p.pre_driver ? 1 : 0,
                static_cast<int>(p.side), p.offset_hz,
                lo.enabled ? lo.freq_hz : 0.0, lo.enabled ? lo.r_div : 0,
                lo.enabled ? lo.n : 0u, lo.enabled ? lo.out_div : 0,
                (lo.enabled && lo.output_b) ? 1 : 0, p.out_mode,
                p.nco_hz, p.nco_ftw, p.image_hz, p.lo_leak_hz);
    printRegs(lo, true);
}

static bool parseDouble(const char *s, double &out)
{
    errno = 0;
    char *end = nullptr;
    out = std::strtod(s, &end);
    return errno == 0 && end != s && *end == '\0';
}

static int usage()
{
    std::fprintf(stderr,
                 "usage: plan_dump [--ppb V] rx|tx FREQ_HZ [FREQ_HZ ...]\n"
                 "       plan_dump [--ppb V] rx|tx sweep START_HZ STOP_HZ STEP_HZ\n"
                 "       plan_dump --header\n");
    return 2;
}

int main(int argc, char **argv)
{
    int i = 1;
    double ppb = 0.0;
    if (i < argc && std::strcmp(argv[i], "--header") == 0) {
        std::printf("%s\n%s\n", RX_COLS, TX_COLS);
        return 0;
    }
    if (i + 1 < argc && std::strcmp(argv[i], "--ppb") == 0) {
        if (!parseDouble(argv[i + 1], ppb)) return usage();
        i += 2;
    }
    if (i >= argc) return usage();
    const std::string dir = argv[i++];
    if (dir != "rx" && dir != "tx") return usage();
    auto dump = [&](double f) { dir == "rx" ? dumpRx(f, ppb) : dumpTx(f, ppb); };

    if (i < argc && std::strcmp(argv[i], "sweep") == 0) {
        double a, b, s;
        if (argc - i != 4 || !parseDouble(argv[i + 1], a) || !parseDouble(argv[i + 2], b) ||
            !parseDouble(argv[i + 3], s) || s <= 0 || b < a)
            return usage();
        // Integer step count: no accumulated rounding error.
        const long long n = static_cast<long long>((b - a) / s + 1e-9);
        for (long long k = 0; k <= n; k++) dump(a + static_cast<double>(k) * s);
        return 0;
    }
    if (i >= argc) return usage();
    for (; i < argc; i++) {
        double f;
        if (!parseDouble(argv[i], f)) return usage();
        dump(f);
    }
    return 0;
}
