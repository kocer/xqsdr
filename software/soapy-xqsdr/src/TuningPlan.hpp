// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// xqsdr tuning plan (PROTOCOL.md section 9). Same algorithm as the Python
// reference software/tuning/xqsdr_tuning.py; software/tuning/test_tuning.py
// compares the two (plan_dump tool). No SoapySDR or libusb dependency.
#pragma once

#include <array>
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace xqsdr {

enum class RxPath { None = -1, Hf = 0, Wb = 1 };              // XQ_RX_PATH_*
enum class TxPath { None = 0, Hf = 1, WbMix = 2, WbIq = 3 };  // XQ_TX_PATH_*
enum class LoSide { None = 0, Low = 1, High = 2 };            // LO below / above the RF

// One MAX2871 setting (integer-N, fundamental feedback).
struct LoSetting {
    bool enabled = false;
    double freq_hz = 0;        // RF output frequency
    double vco_hz = 0;
    double pfd_hz = 0;
    int r_div = 0;             // 2..5
    uint32_t n = 0;            // integer N
    int out_div = 1;           // DIVA: 1, 2, 4, ..., 128
    bool output_b = false;     // LO2 IQ path uses RFOUTB
    std::array<uint32_t, 6> regs{};  // regs[k] = register k (R0..R5); write R5 first, R0 last
};

struct RxPlan {
    bool valid = false;
    std::string error;
    double rf_hz = 0;
    RxPath path = RxPath::None;
    int hf_bpf = 0;            // XQ_REG_HF_BPF value (0 bypass, 1..6, 7 = LW/MW arm)
    bool hf_pre_allowed = true;  // false on the LW/MW arm: XQ_REG_HF_PRE must be 0
    bool wide = false;         // XQ_REG_WBRX_WIDE bit 0: wide path, no sub-band arm
    int arm = 0;               // XQ_REG_WBRX_ARM value (1..8; 0 on the wide path)
    int if_sel = 0;            // XQ_REG_WBRX_IF value (0 = IF 60, 1 = IF 140)
    LoSide side = LoSide::None;
    double if_hz = 0;          // WB: |RF - LO|
    LoSetting lo;              // LO1
    int adc_channel = 0;       // XQ_REG_RX_ADC_SEL value
    double nco_hz = 0;         // signed DDC NCO frequency (Hz at 80 MSPS)
    int32_t nco_ftw = 0;       // XQ_REG_RX_NCO_FTW value
    double image_hz = 0;       // WB: image frequency (2 IF from the RF)
    std::vector<std::string> warnings;
};

struct TxPlan {
    bool valid = false;
    std::string error;
    double rf_hz = 0;
    TxPath path = TxPath::None;
    int pa_band = 0;           // XQ_REG_PA_BAND value (0 = no PA filter)
    int arm = 0;               // XQ_REG_WBTX_ARM value
    bool pre_driver = false;   // XQ_REG_WBTX_PRE bit 0
    LoSide side = LoSide::None;
    double offset_hz = 0;      // mixer: IF; IQ: |baseband offset|; HF: RF
    LoSetting lo;              // LO2
    int out_mode = 0;          // XQ_REG_TX_OUT_MODE value
    double nco_hz = 0;         // signed DUC NCO frequency (Hz at 160 MSPS)
    int32_t nco_ftw = 0;       // XQ_REG_TX_NCO_FTW value
    double image_hz = 0;       // WB: unwanted sideband / mixer image
    double lo_leak_hz = 0;     // WB: LO frequency (carrier leakage)
    std::vector<std::string> warnings;
};

// xo_ppb: measured 160 MHz XO error (XQ_REG_CLK_XO_PPB). The plan is made
// for rf / (1 + ppb * 1e-9), so that LO and NCO are correct on the real clock.
RxPlan planRx(double rf_hz, double xo_ppb = 0.0);
TxPlan planTx(double rf_hz, double xo_ppb = 0.0);

// Supported frequency ranges (Hz), for SoapySDR getFrequencyRange.
std::vector<std::pair<double, double>> rxRanges();
std::vector<std::pair<double, double>> txRanges();

// MAX2871 register words for one setting (integer-N). output_b selects
// RFOUTB (LO2 to the ADL5375) instead of RFOUTA.
std::array<uint32_t, 6> max2871Registers(int r_div, uint32_t n, int out_div, bool output_b);

}  // namespace xqsdr
