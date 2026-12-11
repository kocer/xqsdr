// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// SoapySDR device "xqsdr": identification, antennas, gains, frequency,
// sample rates, sensors, settings, time. Streams: XqsdrStreaming.cpp.
//
// Gain values marked ESTIMATE come from the data sheets (typical gain at
// mid band); the real gain depends on frequency. A calibration table in
// the flash calibration region (PROTOCOL.md 11.1) replaces them later.
#include "XqsdrDevice.hpp"

#include <SoapySDR/Formats.hpp>
#include <SoapySDR/Logger.hpp>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <stdexcept>

namespace xqsdr {

// Gain elements (dB).
static constexpr double HF_ATT_MAX = 31.5;    // PE4312, 0.5 dB steps
static constexpr double HF_PRE_DB = 20.0;     // PHA-13LN+, ESTIMATE
static constexpr double LNA1_DB = 20.0;       // PGA-103+, ESTIMATE (26 dB at 50 MHz, 11 dB at 2 GHz)
static constexpr double LNA2_DB = 20.0;       // TQL9092, ESTIMATE (GHz arms only)
static constexpr double DIG_MAX = 42.0;       // RX_DDC_GAIN 0-7, 6 dB steps
static constexpr double TX_DIG_MIN = -40.0;   // TX_SCALE
static constexpr double TX_PRE_DB = 14.0;     // PGA-103+ with 6 dB pad, ESTIMATE

static constexpr uint16_t PTT_HB_TIMEOUT_MS = 300;
static constexpr auto HB_PERIOD = std::chrono::milliseconds(100);

static uint16_t argId(const SoapySDR::Kwargs &args, const char *key, uint16_t dflt)
{
    auto it = args.find(key);
    if (it == args.end() || it->second.empty()) return dflt;
    return static_cast<uint16_t>(std::strtoul(it->second.c_str(), nullptr, 0));
}

static xq_record_t rec(uint16_t addr, uint16_t op, uint32_t data)
{
    xq_record_t r;
    r.addr = addr;
    r.op = op;
    r.data = data;
    return r;
}

static xq_record_t wr(uint16_t addr, uint32_t data) { return rec(addr, XQ_OP_WRITE, data); }

static int32_t ftw(double hz, double fs)
{
    // Signed 32-bit frequency tuning word, wraps modulo fs.
    const double x = hz / fs;
    const double frac = x - std::floor(x + 0.5);           // -0.5 .. 0.5
    const long long v = std::llround(frac * 4294967296.0);
    return static_cast<int32_t>(static_cast<uint32_t>(static_cast<unsigned long long>(v)));
}

static bool parseBool(const std::string &v)
{
    return v == "true" || v == "1" || v == "on" || v == "yes";
}

static void checkChannel(const size_t channel)
{
    if (channel != 0) throw std::runtime_error("xqsdr: channel " + std::to_string(channel) + " does not exist");
}

// ================================================================ life cycle
XqsdrDevice::XqsdrDevice(const SoapySDR::Kwargs &args)
{
    auto s = args.find("serial");
    usb_.reset(new XqsdrUsb(s == args.end() ? std::string() : s->second,
                            argId(args, "vid", XQ_USB_VID), argId(args, "pid", XQ_USB_PID)));
    info_ = usb_->getInfo();
    if (usb_->usbSpeed() < 2)
        SoapySDR_logf(SOAPY_SDR_WARNING, "xqsdr: Full Speed USB, streaming is not possible");
    if (usb_->usbSpeed() == 2)
        SoapySDR_logf(SOAPY_SDR_WARNING, "xqsdr: High Speed USB, at most 35 MB/s (PROTOCOL.md 6)");
    if (!fpgaReady()) {
        SoapySDR_logf(SOAPY_SDR_ERROR,
                      "xqsdr: FPGA not configured (SYS_ID 0x%08x); load a bitstream with "
                      "software/tools/xqsdr_reg.py fpga-load", info_.fpga_id);
        return;
    }
    initAdc();
    std::vector<xq_record_t> r;
    r.push_back(wr(XQ_REG_RX_DECIM, static_cast<uint32_t>(std::lround(XQ_ADC_HZ / rxRate_))));
    r.push_back(wr(XQ_REG_TX_INTERP, static_cast<uint32_t>(std::lround(XQ_DAC_HZ / txRate_))));
    r.push_back(wr(XQ_REG_TX_SCALE,
                   static_cast<uint32_t>(std::lround(std::pow(10.0, txDig_ / 20.0) * 32768.0))));
    usb_->regList(r);
}

XqsdrDevice::~XqsdrDevice()
{
    try {
        if (pttOn_) usb_->ptt(false);
        if (armed_) usb_->pttArm(false, 0);
    } catch (const std::exception &e) {
        SoapySDR_logf(SOAPY_SDR_ERROR, "xqsdr: transmit off at close: %s", e.what());
    }
    stopHeartbeat();
    if (rxStream_) closeStream(reinterpret_cast<SoapySDR::Stream *>(rxStream_));
    if (txStream_) closeStream(reinterpret_cast<SoapySDR::Stream *>(txStream_));
}

// AD9251 start-up (firmware/NOTES.md 1): clock divider /2, 1.8 V CMOS,
// interleaved output on port A, two's complement (PROTOCOL.md 5.2), port B
// outputs off. Each RX_ADC_SPI record completes after the SPI shift.
// TODO: test-pattern check of channel B on port A (NOTES.md 1.5).
void XqsdrDevice::initAdc()
{
    auto spi = [](uint16_t a, uint8_t d) { return wr(XQ_REG_RX_ADC_SPI, (uint32_t(a) << 8) | d); };
    std::vector<xq_record_t> r = {
        spi(0x0B, 0x01), spi(0xFF, 0x01),                    // clock divide by 2, transfer
        spi(0x05, 0x03), spi(0x14, 0xA1), spi(0xFF, 0x01),   // both: 1.8 V CMOS, mux, two's compl.
        spi(0x05, 0x02), spi(0x14, 0xB1), spi(0xFF, 0x01),   // channel B: port B output disable
        spi(0x05, 0x03),
    };
    usb_->regList(r);
}

// ============================================================ identification
std::string XqsdrDevice::getDriverKey() const { return "xqsdr"; }
std::string XqsdrDevice::getHardwareKey() const { return "xqsdr"; }

SoapySDR::Kwargs XqsdrDevice::getHardwareInfo() const
{
    char b[32];
    SoapySDR::Kwargs k;
    k["serial"] = usb_->serial();
    std::snprintf(b, sizeof(b), "%u.%u", info_.protocol_version >> 8, info_.protocol_version & 0xFF);
    k["protocol_version"] = b;
    std::snprintf(b, sizeof(b), "%u.%u.%u", info_.fw_version >> 12, (info_.fw_version >> 8) & 0xF,
                  info_.fw_version & 0xFF);
    k["fx3_version"] = b;
    std::snprintf(b, sizeof(b), "%08x", info_.fw_build);
    k["fx3_build"] = b;
    std::snprintf(b, sizeof(b), "%u.%u.%u", info_.fpga_version >> 24, (info_.fpga_version >> 16) & 0xFF,
                  info_.fpga_version & 0xFFFF);
    k["fpga_version"] = b;
    std::snprintf(b, sizeof(b), "%08x", info_.fpga_build);
    k["fpga_build"] = b;
    static const char *src[] = {"none", "flash slot 0", "flash slot 1", "host"};
    k["fpga_source"] = info_.fpga_source < 4 ? src[info_.fpga_source] : "unknown";
    static const char *spd[] = {"unknown", "Full Speed", "High Speed", "SuperSpeed"};
    k["usb_speed"] = spd[std::min(usb_->usbSpeed(), 3)];
    k["hw_rev"] = info_.hw_rev == 0xFF ? std::string("unknown") : std::to_string(info_.hw_rev);
    return k;
}

size_t XqsdrDevice::getNumChannels(const int) const { return 1; }
bool XqsdrDevice::getFullDuplex(const int, const size_t) const { return true; }

// ================================================================== antennas
// The antenna follows the frequency: "HF" (1.8-54 MHz, direct sampling) or
// "WB" (converter). setAntenna only forces one of them: a frequency outside
// the forced path is then refused.
std::vector<std::string> XqsdrDevice::listAntennas(const int, const size_t) const
{
    return {"HF", "WB"};
}

void XqsdrDevice::setAntenna(const int direction, const size_t channel, const std::string &name)
{
    checkChannel(channel);
    if (name != "HF" && name != "WB" && name != "AUTO" && !name.empty())
        throw std::runtime_error("xqsdr: antenna must be HF, WB or AUTO");
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    std::string &f = direction == SOAPY_SDR_RX ? rxAntForce_ : txAntForce_;
    f = (name == "AUTO") ? std::string() : name;
    if (!f.empty() && getAntenna(direction, channel) != f)
        SoapySDR_logf(SOAPY_SDR_WARNING,
                      "xqsdr: antenna %s forced; tune to a frequency of that path", name.c_str());
}

std::string XqsdrDevice::getAntenna(const int direction, const size_t) const
{
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    if (direction == SOAPY_SDR_RX) {
        if (rxPlan_.valid) return rxPlan_.path == RxPath::Hf ? "HF" : "WB";
        return rxAntForce_.empty() ? "HF" : rxAntForce_;
    }
    if (txPlan_.valid) return txPlan_.path == TxPath::Hf ? "HF" : "WB";
    return txAntForce_.empty() ? "HF" : txAntForce_;
}

// ===================================================================== gains
std::vector<std::string> XqsdrDevice::listGains(const int direction, const size_t channel) const
{
    if (direction == SOAPY_SDR_TX) return {"PRE", "DIG"};
    if (getAntenna(direction, channel) == "HF") return {"ATT", "PRE", "DIG"};
    return {"LNA1", "LNA2", "DIG"};
}

SoapySDR::Range XqsdrDevice::getGainRange(const int direction, const size_t channel,
                                          const std::string &name) const
{
    if (direction == SOAPY_SDR_TX) {
        if (name == "DIG") return SoapySDR::Range(TX_DIG_MIN, 0.0, 0.1);
        if (name == "PRE") return SoapySDR::Range(0.0, TX_PRE_DB, TX_PRE_DB);
    } else {
        if (name == "ATT") return SoapySDR::Range(-HF_ATT_MAX, 0.0, 0.5);
        if (name == "PRE") return SoapySDR::Range(0.0, HF_PRE_DB, HF_PRE_DB);
        if (name == "LNA1") return SoapySDR::Range(0.0, LNA1_DB, LNA1_DB);
        if (name == "LNA2") return SoapySDR::Range(0.0, LNA2_DB, LNA2_DB);
        if (name == "DIG") return SoapySDR::Range(0.0, DIG_MAX, 6.0);
    }
    (void)channel;
    throw std::runtime_error("xqsdr: unknown gain " + name);
}

SoapySDR::Range XqsdrDevice::getGainRange(const int direction, const size_t channel) const
{
    if (direction == SOAPY_SDR_TX) return SoapySDR::Range(TX_DIG_MIN, TX_PRE_DB);
    if (getAntenna(direction, channel) == "HF") return SoapySDR::Range(-HF_ATT_MAX, HF_PRE_DB + DIG_MAX);
    return SoapySDR::Range(0.0, LNA1_DB + LNA2_DB + DIG_MAX);
}

void XqsdrDevice::setGain(const int direction, const size_t channel, const double value)
{
    checkChannel(channel);
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    if (direction == SOAPY_SDR_TX) {
        // Pre-driver first (only if the plan permits it), then digital scale.
        const bool pre = value > 0.0 && (!txPlan_.valid || txPlan_.pre_driver);
        txPre_ = pre;
        txDig_ = std::clamp(value - (pre ? TX_PRE_DB : 0.0), TX_DIG_MIN, 0.0);
        if (fpgaReady() && txPlan_.valid) applyTx();
        return;
    }
    if (getAntenna(direction, channel) == "HF") {
        // Preamp above 20 dB, then attenuator, then digital gain.
        hfPre_ = value >= HF_PRE_DB;
        double rem = value - (hfPre_ ? HF_PRE_DB : 0.0);
        const double att = std::clamp(rem, -HF_ATT_MAX, 0.0);
        hfAtt_ = std::round(-att * 2.0) / 2.0;
        rem -= att;
        rxDig_ = std::clamp(std::floor(rem / 6.0) * 6.0, 0.0, DIG_MAX);
    } else {
        const bool ghz = rxRf_ > 1e9;
        lna1_ = value >= LNA1_DB;
        lna2_ = ghz && value >= LNA1_DB + LNA2_DB;
        double rem = value - (lna1_ ? LNA1_DB : 0.0) - (lna2_ ? LNA2_DB : 0.0);
        rxDig_ = std::clamp(std::floor(rem / 6.0) * 6.0, 0.0, DIG_MAX);
    }
    if (fpgaReady()) {
        std::vector<xq_record_t> r;
        applyRxGains(r);
        usb_->regList(r);
    }
}

void XqsdrDevice::setGain(const int direction, const size_t channel, const std::string &name,
                          const double value)
{
    checkChannel(channel);
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    const SoapySDR::Range rg = getGainRange(direction, channel, name);
    const double v = std::clamp(value, rg.minimum(), rg.maximum());
    if (direction == SOAPY_SDR_TX) {
        if (name == "DIG") txDig_ = v;
        if (name == "PRE") {
            txPre_ = v >= TX_PRE_DB / 2;
            if (txPre_ && txPlan_.valid && !txPlan_.pre_driver)
                SoapySDR_logf(SOAPY_SDR_WARNING, "xqsdr: TX pre-driver not used on this arm");
        }
        if (fpgaReady() && txPlan_.valid) applyTx();
        else if (fpgaReady() && name == "DIG")
            usb_->regWrite(XQ_REG_TX_SCALE,
                           static_cast<uint32_t>(std::lround(std::pow(10.0, txDig_ / 20.0) * 32768.0)));
        return;
    }
    if (name == "ATT") hfAtt_ = std::round(-v * 2.0) / 2.0;
    else if (name == "PRE") hfPre_ = v >= HF_PRE_DB / 2;
    else if (name == "LNA1") lna1_ = v >= LNA1_DB / 2;
    else if (name == "LNA2") lna2_ = v >= LNA2_DB / 2;
    else if (name == "DIG") rxDig_ = std::round(v / 6.0) * 6.0;
    if (fpgaReady()) {
        std::vector<xq_record_t> r;
        applyRxGains(r);
        usb_->regList(r);
    }
}

double XqsdrDevice::getGain(const int direction, const size_t channel, const std::string &name) const
{
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    (void)channel;
    if (direction == SOAPY_SDR_TX) {
        if (name == "DIG") return txDig_;
        if (name == "PRE") return (txPre_ && (!txPlan_.valid || txPlan_.pre_driver)) ? TX_PRE_DB : 0.0;
    } else {
        if (name == "ATT") return -hfAtt_;
        if (name == "PRE") return hfPre_ ? HF_PRE_DB : 0.0;
        if (name == "LNA1") return lna1_ ? LNA1_DB : 0.0;
        if (name == "LNA2") return (lna2_ && rxRf_ > 1e9) ? LNA2_DB : 0.0;
        if (name == "DIG") return rxDig_;
    }
    throw std::runtime_error("xqsdr: unknown gain " + name);
}

double XqsdrDevice::getGain(const int direction, const size_t channel) const
{
    double g = 0;
    for (const auto &n : listGains(direction, channel)) g += getGain(direction, channel, n);
    return g;
}

void XqsdrDevice::applyRxGains(std::vector<xq_record_t> &r) const
{
    r.push_back(wr(XQ_REG_HF_ATT, static_cast<uint32_t>(std::lround(hfAtt_ * 2.0))));
    r.push_back(wr(XQ_REG_HF_PRE, (hfPre_ && rxPlan_.hf_pre_allowed) ? 1u : 0u));
    const bool ghz = rxRf_ > 1e9;
    r.push_back(wr(XQ_REG_WBRX_LNA, (lna1_ ? 1u : 0u) | ((lna2_ && ghz) ? 2u : 0u)));
    r.push_back(wr(XQ_REG_RX_DDC_GAIN, static_cast<uint32_t>(std::lround(rxDig_ / 6.0))));
}

// ================================================================= frequency
double XqsdrDevice::readXoPpb() const
{
    if (!fpgaReady()) return 0.0;
    return static_cast<double>(static_cast<int32_t>(usb_->regRead(XQ_REG_CLK_XO_PPB)));
}

void XqsdrDevice::appendLo(std::vector<xq_record_t> &r, uint16_t base, const LoSetting &lo,
                           bool &init) const
{
    r.push_back(wr(base + XQ_REG_LO_CTRL, XQ_LO_CTRL_CE | XQ_LO_CTRL_RFOUT_EN));
    const int passes = init ? 2 : 1;   // power-up: all registers twice, 20 ms apart (p.13)
    for (int p = 0; p < passes; p++) {
        if (p == 1) r.push_back(rec(0, XQ_OP_DELAY_US, 20000));
        for (int k = 5; k >= 0; k--) r.push_back(wr(base + XQ_REG_LO_WRITE, lo.regs[k]));
    }
    init = false;
    r.push_back(rec(base + XQ_REG_LO_STATUS, XQ_OP_WAIT_SET, XQ_LO_STATUS_LD));
}

// PROTOCOL.md 9.5: path and switches, LO1, lock, ADC channel and NCO.
void XqsdrDevice::applyRx()
{
    if (!fpgaReady()) return;
    const RxPlan &p = rxPlan_;
    std::vector<xq_record_t> r;
    if (p.path == RxPath::Hf) {
        // EN_5V0_HF; off on the LW/MW arm (preamp not used, firmware/NOTES.md 3.11)
        r.push_back(wr(XQ_REG_PWR_EN, p.hf_pre_allowed ? 0x4 : 0x0));
        r.push_back(wr(XQ_REG_RX_PATH, XQ_RX_PATH_HF));
        r.push_back(wr(XQ_REG_HF_BPF, static_cast<uint32_t>(p.hf_bpf)));
        r.push_back(wr(XQ_REG_LO1_BASE + XQ_REG_LO_CTRL, 0));
    } else {
        r.push_back(wr(XQ_REG_PWR_EN, 0x3));               // EN_5V0_LNA, EN_5V0_IF
        r.push_back(wr(XQ_REG_RX_PATH, XQ_RX_PATH_WB));
        r.push_back(wr(XQ_REG_WBRX_WIDE, p.wide ? 1u : 0u));
        r.push_back(wr(XQ_REG_WBRX_ARM, static_cast<uint32_t>(p.arm)));
        r.push_back(wr(XQ_REG_WBRX_IF, static_cast<uint32_t>(p.if_sel)));
        r.push_back(wr(XQ_REG_ADCB_SRC, 0));
        appendLo(r, XQ_REG_LO1_BASE, p.lo, lo1Init_);
    }
    applyRxGains(r);
    r.push_back(wr(XQ_REG_RX_ADC_SEL, static_cast<uint32_t>(p.adc_channel)));
    r.push_back(wr(XQ_REG_RX_NCO_FTW, static_cast<uint32_t>(ftw(p.nco_hz + rxBb_, XQ_ADC_HZ))));
    usb_->regList(r);
}

void XqsdrDevice::applyTx()
{
    if (!fpgaReady()) return;
    const TxPlan &p = txPlan_;
    std::vector<xq_record_t> r;
    r.push_back(wr(XQ_REG_TX_PATH, static_cast<uint32_t>(p.path)));
    r.push_back(wr(XQ_REG_WBTX_ARM, static_cast<uint32_t>(p.arm)));
    r.push_back(wr(XQ_REG_WBTX_PRE, (p.pre_driver && txPre_) ? 1u : 0u));
    r.push_back(wr(XQ_REG_PA_BAND, static_cast<uint32_t>(p.pa_band)));
    r.push_back(wr(XQ_REG_TX_OUT_MODE, static_cast<uint32_t>(p.out_mode)));
    r.push_back(wr(XQ_REG_TX_SCALE,
                   static_cast<uint32_t>(std::lround(std::pow(10.0, txDig_ / 20.0) * 32768.0))));
    if (p.lo.enabled) appendLo(r, XQ_REG_LO2_BASE, p.lo, lo2Init_);
    else r.push_back(wr(XQ_REG_LO2_BASE + XQ_REG_LO_CTRL, 0));
    r.push_back(wr(XQ_REG_TX_NCO_FTW, static_cast<uint32_t>(ftw(p.nco_hz + txBb_, XQ_DAC_HZ))));
    usb_->regList(r);
}

void XqsdrDevice::writeNco(int direction)
{
    if (!fpgaReady()) return;
    if (direction == SOAPY_SDR_RX && rxPlan_.valid)
        usb_->regWrite(XQ_REG_RX_NCO_FTW, static_cast<uint32_t>(ftw(rxPlan_.nco_hz + rxBb_, XQ_ADC_HZ)));
    if (direction == SOAPY_SDR_TX && txPlan_.valid)
        usb_->regWrite(XQ_REG_TX_NCO_FTW, static_cast<uint32_t>(ftw(txPlan_.nco_hz + txBb_, XQ_DAC_HZ)));
}

static void logWarnings(const std::vector<std::string> &w, double f)
{
    for (const auto &s : w) SoapySDR_logf(SOAPY_SDR_WARNING, "xqsdr %.6f MHz: %s", f / 1e6, s.c_str());
}

// The BB component is an offset of the NCO from the planned RF frequency.
// The NCO frequencies of the plan keep the spectrum orientation
// (PROTOCOL.md 9.1 rule 4), so an RF offset d adds d to the NCO.
void XqsdrDevice::setFrequency(const int direction, const size_t channel, const std::string &name,
                               const double frequency, const SoapySDR::Kwargs &)
{
    checkChannel(channel);
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    if (name == "BB") {
        const double half = 0.5 * getSampleRate(direction, channel);
        if (std::abs(frequency) > half) throw std::runtime_error("xqsdr: BB offset outside +-rate/2");
        (direction == SOAPY_SDR_RX ? rxBb_ : txBb_) = frequency;
        writeNco(direction);
        return;
    }
    if (name != "RF") throw std::runtime_error("xqsdr: unknown frequency component " + name);
    const double ppb = readXoPpb();
    if (direction == SOAPY_SDR_RX) {
        RxPlan p = planRx(frequency, ppb);
        if (!p.valid) throw std::runtime_error("xqsdr RX: " + p.error);
        const std::string ant = p.path == RxPath::Hf ? "HF" : "WB";
        if (!rxAntForce_.empty() && rxAntForce_ != ant)
            throw std::runtime_error("xqsdr RX: antenna " + rxAntForce_ + " forced, frequency needs " + ant);
        logWarnings(p.warnings, frequency);
        rxPlan_ = p;
        rxRf_ = frequency;
        applyRx();
    } else {
        TxPlan p = planTx(frequency, ppb);
        if (!p.valid) throw std::runtime_error("xqsdr TX: " + p.error);
        const std::string ant = p.path == TxPath::Hf ? "HF" : "WB";
        if (!txAntForce_.empty() && txAntForce_ != ant)
            throw std::runtime_error("xqsdr TX: antenna " + txAntForce_ + " forced, frequency needs " + ant);
        logWarnings(p.warnings, frequency);
        if (pttOn_)
            SoapySDR_logf(SOAPY_SDR_WARNING,
                          "xqsdr TX: retune during transmit; the path takes effect at the next PTT");
        txPlan_ = p;
        txRf_ = frequency;
        applyTx();
    }
}

void XqsdrDevice::setFrequency(const int direction, const size_t channel, const double frequency,
                               const SoapySDR::Kwargs &args)
{
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    (direction == SOAPY_SDR_RX ? rxBb_ : txBb_) = 0.0;
    setFrequency(direction, channel, "RF", frequency, args);
}

double XqsdrDevice::getFrequency(const int direction, const size_t channel, const std::string &name) const
{
    (void)channel;
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    if (name == "RF") return direction == SOAPY_SDR_RX ? rxRf_ : txRf_;
    if (name == "BB") return direction == SOAPY_SDR_RX ? rxBb_ : txBb_;
    throw std::runtime_error("xqsdr: unknown frequency component " + name);
}

double XqsdrDevice::getFrequency(const int direction, const size_t channel) const
{
    return getFrequency(direction, channel, "RF") + getFrequency(direction, channel, "BB");
}

std::vector<std::string> XqsdrDevice::listFrequencies(const int, const size_t) const
{
    return {"RF", "BB"};
}

SoapySDR::RangeList XqsdrDevice::getFrequencyRange(const int direction, const size_t) const
{
    SoapySDR::RangeList out;
    for (const auto &r : direction == SOAPY_SDR_RX ? rxRanges() : txRanges())
        out.push_back(SoapySDR::Range(r.first, r.second));
    return out;
}

SoapySDR::RangeList XqsdrDevice::getFrequencyRange(const int direction, const size_t channel,
                                                   const std::string &name) const
{
    if (name == "RF") return getFrequencyRange(direction, channel);
    if (name == "BB") {
        const double half = 0.5 * getSampleRate(direction, channel);
        return {SoapySDR::Range(-half, half)};
    }
    throw std::runtime_error("xqsdr: unknown frequency component " + name);
}

// ============================================================ sample rates
std::vector<double> XqsdrDevice::rates(int direction) const
{
    std::vector<double> out;
    uint32_t caps = direction == SOAPY_SDR_RX ? info_.decim_caps : info_.interp_caps;
    if (caps == 0) caps = direction == SOAPY_SDR_RX ? 0x1F8u : 0x1F0u;   // gateware/rtl xq_ddc.v, xq_duc.v (PROTOCOL.md 6)
    const double base = direction == SOAPY_SDR_RX ? XQ_ADC_HZ : XQ_DAC_HZ;
    for (int k = 31; k >= 0; k--)
        if (caps & (1u << k)) out.push_back(base / static_cast<double>(1ull << k));
    return out;   // ascending
}

std::vector<double> XqsdrDevice::listSampleRates(const int direction, const size_t) const
{
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    if (direction == SOAPY_SDR_RX && rxFormat_ != XQ_FMT_CS16) return {double(XQ_ADC_HZ)};
    return rates(direction);
}

SoapySDR::RangeList XqsdrDevice::getSampleRateRange(const int direction, const size_t channel) const
{
    SoapySDR::RangeList out;
    for (double r : listSampleRates(direction, channel)) out.push_back(SoapySDR::Range(r, r));
    return out;
}

void XqsdrDevice::setSampleRate(const int direction, const size_t channel, const double rate)
{
    checkChannel(channel);
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    if (direction == SOAPY_SDR_RX && rxFormat_ != XQ_FMT_CS16) {
        if (std::abs(rate - XQ_ADC_HZ) > 1.0) throw std::runtime_error("xqsdr: RAW stream runs at 80 MSPS only");
        return;
    }
    const auto list = rates(direction);
    double best = list.front();
    for (double r : list)
        if (std::abs(r - rate) < std::abs(best - rate)) best = r;
    if (std::abs(best - rate) > 1.0)
        SoapySDR_logf(SOAPY_SDR_WARNING, "xqsdr: rate %.0f not supported, using %.0f", rate, best);
    double &cur = direction == SOAPY_SDR_RX ? rxRate_ : txRate_;
    const double old = cur;
    cur = best;
    try {
        checkBudget(direction, false);
    } catch (...) {
        cur = old;
        throw;
    }
    if (!fpgaReady()) return;
    if (direction == SOAPY_SDR_RX)
        usb_->regWrite(XQ_REG_RX_DECIM, static_cast<uint32_t>(std::lround(XQ_ADC_HZ / best)));
    else
        usb_->regWrite(XQ_REG_TX_INTERP, static_cast<uint32_t>(std::lround(XQ_DAC_HZ / best)));
}

double XqsdrDevice::getSampleRate(const int direction, const size_t) const
{
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    if (direction == SOAPY_SDR_RX) return rxFormat_ != XQ_FMT_CS16 ? double(XQ_ADC_HZ) : rxRate_;
    return txRate_;
}

double XqsdrDevice::streamBytesPerSecond(int direction) const
{
    if (direction == SOAPY_SDR_TX) return txRate_ * 4.0;
    if (rxFormat_ == XQ_FMT_RAW16) return XQ_ADC_HZ * 2.0;
    if (rxFormat_ == XQ_FMT_RAW14P) return XQ_ADC_HZ * 1.75;
    return rxRate_ * 4.0;
}

// PROTOCOL.md 6: GPIF 170 MB/s for RX + TX (half duplex bus), High Speed
// 35 MB/s, no streams at Full Speed.
void XqsdrDevice::checkBudget(int direction, bool starting) const
{
    const bool rxOn = (rxStream_ && rxStream_->active) || (starting && direction == SOAPY_SDR_RX);
    const bool txOn = (txStream_ && txStream_->active) || (starting && direction == SOAPY_SDR_TX);
    if (!rxOn && !txOn) return;
    const int speed = usb_->usbSpeed();
    if (speed < 2) throw XqsdrError("xqsdr: streaming needs High Speed or SuperSpeed", XQ_ERR_USB_SPEED);
    double total = 0;
    if (rxOn) total += streamBytesPerSecond(SOAPY_SDR_RX);
    if (txOn) total += streamBytesPerSecond(SOAPY_SDR_TX);
    const double limit = speed == 2 ? 35e6 : 170e6;
    if (total > limit) {
        char b[160];
        std::snprintf(b, sizeof(b), "xqsdr: %.0f MB/s exceeds the %s budget of %.0f MB/s (PROTOCOL.md 6)",
                      total / 1e6, speed == 2 ? "High Speed" : "GPIF II", limit / 1e6);
        throw std::runtime_error(b);
    }
}

// Bandwidth: informational only (the DDC/DUC filters follow the rate).
void XqsdrDevice::setBandwidth(const int, const size_t, const double)
{
    SoapySDR_logf(SOAPY_SDR_DEBUG, "xqsdr: bandwidth follows the sample rate");
}

double XqsdrDevice::getBandwidth(const int direction, const size_t channel) const
{
    return 0.8 * getSampleRate(direction, channel);
}

SoapySDR::RangeList XqsdrDevice::getBandwidthRange(const int direction, const size_t channel) const
{
    const auto l = listSampleRates(direction, channel);
    return {SoapySDR::Range(0.8 * l.front(), 0.8 * l.back())};
}

// =================================================================== sensors
std::vector<std::string> XqsdrDevice::listSensors() const
{
    return {"temperature", "gps_locked", "gps_pps", "lo1_locked", "lo2_locked", "xo_ppb", "dc_power"};
}

SoapySDR::ArgInfo XqsdrDevice::getSensorInfo(const std::string &key) const
{
    SoapySDR::ArgInfo a;
    a.key = key;
    a.type = SoapySDR::ArgInfo::BOOL;
    if (key == "temperature") {
        a.name = "Board temperature";
        a.type = SoapySDR::ArgInfo::FLOAT;
        a.units = "C";
    } else if (key == "xo_ppb") {
        a.name = "160 MHz XO error";
        a.type = SoapySDR::ArgInfo::FLOAT;
        a.units = "ppb";
    } else if (key == "gps_locked") a.name = "TCXO disciplined by GPS";
    else if (key == "gps_pps") a.name = "GPS PPS present";
    else if (key == "lo1_locked") a.name = "LO1 (RX) locked";
    else if (key == "lo2_locked") a.name = "LO2 (TX) locked";
    else if (key == "dc_power") a.name = "DC input present (transmit possible)";
    else throw std::runtime_error("xqsdr: unknown sensor " + key);
    return a;
}

std::string XqsdrDevice::readSensor(const std::string &key) const
{
    if (!fpgaReady()) throw std::runtime_error("xqsdr: FPGA not configured");
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    if (key == "temperature") {
        const uint32_t t = usb_->regRead(XQ_REG_TEMP);
        if (!(t & 0x80000000u)) return "nan";
        char b[32];
        std::snprintf(b, sizeof(b), "%.2f", static_cast<int16_t>(t & 0xFFFF) / 16.0);
        return b;
    }
    if (key == "xo_ppb") return std::to_string(readXoPpb());
    const uint32_t st = usb_->regRead(XQ_REG_SYS_STATUS);
    uint32_t bit = 0;
    if (key == "gps_locked") bit = XQ_SYSST_GPS_DISCIPLINED;
    else if (key == "gps_pps") bit = XQ_SYSST_PPS_PRESENT;
    else if (key == "lo1_locked") bit = XQ_SYSST_LO1_LOCK;
    else if (key == "lo2_locked") bit = XQ_SYSST_LO2_LOCK;
    else if (key == "dc_power") bit = XQ_SYSST_DC_PRESENT;
    else throw std::runtime_error("xqsdr: unknown sensor " + key);
    return (st & bit) ? "true" : "false";
}

// ================================================================== settings
SoapySDR::ArgInfoList XqsdrDevice::getSettingInfo() const
{
    SoapySDR::ArgInfoList l;
    SoapySDR::ArgInfo a;
    a.key = "bias_tee";
    a.name = "WB RX bias-tee";
    a.type = SoapySDR::ArgInfo::BOOL;
    a.value = "false";
    a.description = "Antenna supply on WB RX IN. Off at power-up; the FPGA turns it off during WB TX.";
    l.push_back(a);
    a = SoapySDR::ArgInfo();
    a.key = "ptt_arm";
    a.name = "Arm transmit";
    a.type = SoapySDR::ArgInfo::BOOL;
    a.value = "false";
    a.description = "Arms PTT with a 300 ms heartbeat time-out; a thread sends HEARTBEAT every 100 ms.";
    l.push_back(a);
    a = SoapySDR::ArgInfo();
    a.key = "ptt";
    a.name = "PTT";
    a.type = SoapySDR::ArgInfo::BOOL;
    a.value = "false";
    a.description = "Transmit on. Needs ptt_arm and the DC input. TX samples without PTT give no RF.";
    l.push_back(a);
    a = SoapySDR::ArgInfo();
    a.key = "tx_tot_s";
    a.name = "Transmit time-out";
    a.type = SoapySDR::ArgInfo::INT;
    a.units = "s";
    a.value = "300";
    a.description = "0 = off";
    l.push_back(a);
    a = SoapySDR::ArgInfo();
    a.key = "reg:<addr>";
    a.name = "Raw FPGA register";
    a.type = SoapySDR::ArgInfo::STRING;
    a.description = "Debug: reg:0x0004 reads or writes one register (PROTOCOL.md 8).";
    l.push_back(a);
    return l;
}

void XqsdrDevice::startHeartbeat()
{
    stopHeartbeat();
    {
        std::lock_guard<std::mutex> lk(hbMutex_);
        hbStop_ = false;
    }
    hbThread_ = std::thread([this] {
        uint16_t seq = 0;
        bool warned = false;
        std::unique_lock<std::mutex> lk(hbMutex_);
        while (!hbStop_) {
            lk.unlock();
            try {
                const xq_status_t st = usb_->heartbeat(seq++);
                lastFx3Flags_ = st.fx3_flags;
                if (!(st.fx3_flags & XQ_FX3F_ARMED) && !warned) {
                    SoapySDR_logf(SOAPY_SDR_ERROR, "xqsdr: device disarmed transmit (reason %u)",
                                  st.last_ptt_reason);
                    warned = true;
                }
            } catch (const std::exception &e) {
                SoapySDR_logf(SOAPY_SDR_ERROR, "xqsdr: heartbeat failed: %s", e.what());
            }
            lk.lock();
            hbCv_.wait_for(lk, HB_PERIOD, [this] { return hbStop_; });
        }
    });
}

void XqsdrDevice::stopHeartbeat()
{
    {
        std::lock_guard<std::mutex> lk(hbMutex_);
        hbStop_ = true;
    }
    hbCv_.notify_all();
    if (hbThread_.joinable()) hbThread_.join();
}

void XqsdrDevice::writeSetting(const std::string &key, const std::string &value)
{
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    if (key.rfind("reg:", 0) == 0) {
        const auto addr = static_cast<uint16_t>(std::strtoul(key.c_str() + 4, nullptr, 0));
        usb_->regWrite(addr, static_cast<uint32_t>(std::strtoul(value.c_str(), nullptr, 0)));
        return;
    }
    if (key == "bias_tee") {
        usb_->regWrite(XQ_REG_WBRX_BIAS_TEE, parseBool(value) ? 1u : 0u);
    } else if (key == "tx_tot_s") {
        usb_->regWrite(XQ_REG_TX_TOT, static_cast<uint32_t>(std::strtoul(value.c_str(), nullptr, 0)));
    } else if (key == "ptt_arm") {
        if (parseBool(value)) {
            usb_->pttArm(true, PTT_HB_TIMEOUT_MS);
            armed_ = true;
            startHeartbeat();
        } else {
            if (pttOn_) usb_->ptt(false);
            pttOn_ = false;
            usb_->pttArm(false, 0);
            stopHeartbeat();
            armed_ = false;
        }
    } else if (key == "ptt") {
        const bool on = parseBool(value);
        if (on && !armed_) throw std::runtime_error("xqsdr: PTT refused, write ptt_arm=true first");
        try {
            usb_->ptt(on);
        } catch (const XqsdrError &e) {
            if (e.code() == XQ_ERR_PTT_REFUSED && fpgaReady()) {
                const uint32_t ps = usb_->regRead(XQ_REG_PTT_STATUS);
                throw std::runtime_error(std::string(e.what()) + ", reason " +
                                         std::to_string((ps >> 16) & 0xFF) + " (PROTOCOL.md 10.3)");
            }
            throw;
        }
        pttOn_ = on;
    } else {
        throw std::runtime_error("xqsdr: unknown setting " + key);
    }
}

std::string XqsdrDevice::readSetting(const std::string &key) const
{
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    char b[16];
    if (key.rfind("reg:", 0) == 0) {
        const auto addr = static_cast<uint16_t>(std::strtoul(key.c_str() + 4, nullptr, 0));
        std::snprintf(b, sizeof(b), "0x%08x", usb_->regRead(addr));
        return b;
    }
    if (key == "bias_tee") return (usb_->regRead(XQ_REG_WBRX_BIAS_TEE) & 1) ? "true" : "false";
    if (key == "tx_tot_s") return std::to_string(usb_->regRead(XQ_REG_TX_TOT));
    if (key == "ptt_arm") return armed_ ? "true" : "false";
    if (key == "ptt") return (usb_->regRead(XQ_REG_PTT_STATUS) & XQ_PTTST_TX_ON) ? "true" : "false";
    throw std::runtime_error("xqsdr: unknown setting " + key);
}

// ====================================================================== time
// One tick = 12.5 ns (80 MHz, PROTOCOL.md 5.3).
long long XqsdrDevice::ticksToNs(unsigned long long ticks)
{
    return static_cast<long long>(ticks * 25ull / 2ull);
}

unsigned long long XqsdrDevice::nsToTicks(long long ns)
{
    if (ns <= 0) return 0;
    return (static_cast<unsigned long long>(ns) * 2ull + 12ull) / 25ull;
}

bool XqsdrDevice::hasHardwareTime(const std::string &what) const
{
    return what.empty() || what == "PPS";
}

long long XqsdrDevice::getHardwareTime(const std::string &what) const
{
    if (!hasHardwareTime(what)) throw std::runtime_error("xqsdr: unknown time source " + what);
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    // A read of the LO word latches the HI word.
    const uint16_t lo = what == "PPS" ? XQ_REG_PPS_TIME_LO : XQ_REG_TIME_NOW_LO;
    const uint16_t hi = what == "PPS" ? XQ_REG_PPS_TIME_HI : XQ_REG_TIME_NOW_HI;
    const unsigned long long l = usb_->regRead(lo);
    const unsigned long long h = usb_->regRead(hi);
    return ticksToNs((h << 32) | l);
}

void XqsdrDevice::setHardwareTime(const long long timeNs, const std::string &what)
{
    if (!hasHardwareTime(what)) throw std::runtime_error("xqsdr: unknown time source " + what);
    const unsigned long long t = nsToTicks(timeNs);
    std::vector<xq_record_t> r = {
        wr(XQ_REG_TIME_SET_LO, static_cast<uint32_t>(t)),
        wr(XQ_REG_TIME_SET_HI, static_cast<uint32_t>(t >> 32)),
        wr(XQ_REG_TIME_CTRL, what == "PPS" ? 2u : 1u),
    };
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    usb_->regList(r);
}

}  // namespace xqsdr
