// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// SoapySDR device "xqsdr": one RX channel, one TX channel.
// Protocol: PROTOCOL.md. Tuning: TuningPlan.hpp (PROTOCOL.md 9).
#pragma once

#include <SoapySDR/Device.hpp>
#include <SoapySDR/Types.hpp>

#include <atomic>
#include <condition_variable>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "TuningPlan.hpp"
#include "XqsdrUsb.hpp"

namespace xqsdr {

// State of one stream (XqsdrStreaming.cpp).
struct XqsdrStream {
    int direction = 0;              // SOAPY_SDR_RX or SOAPY_SDR_TX
    bool cf32 = false;              // host format CF32 / F32 (else CS16 / S16)
    bool real = false;              // RAW formats: real samples (S16 / F32)
    int fmt = XQ_FMT_CS16;          // XQ_FMT_* on the wire
    size_t transfers = 16;          // bulk transfers in flight
    size_t packetsPerTransfer = 4;  // 16384-byte packets per transfer
    bool active = false;
    BulkRing *ring = nullptr;

    // current transfer and packet
    BulkRing::Buffer buf;
    bool haveBuf = false;
    size_t pkt = 0;                 // packet index in the transfer
    size_t pos = 0;                 // sample index in the packet
    size_t pktSamples = 0;          // valid samples in the packet (RX)
    xq_pkt_hdr_t hdr{};             // header of the current packet (RX)
    std::vector<int16_t> scratch;   // RAW14P unpacked samples

    // RX
    bool seqValid = false;
    uint8_t nextSeq = 0;
    bool overflowPending = false;
    unsigned long long ticksPerSample = 1;
    bool hasStart = false;
    unsigned long long startTicks = 0;
    bool burstLimited = false;
    size_t burstRemaining = 0;

    // TX
    uint8_t txSeq = 0;
    bool txTimedPending = false;
    unsigned long long txTicks = 0;
};

class XqsdrDevice : public SoapySDR::Device {
public:
    explicit XqsdrDevice(const SoapySDR::Kwargs &args);
    ~XqsdrDevice() override;

    // ---- identification
    std::string getDriverKey() const override;
    std::string getHardwareKey() const override;
    SoapySDR::Kwargs getHardwareInfo() const override;
    size_t getNumChannels(const int direction) const override;
    bool getFullDuplex(const int direction, const size_t channel) const override;

    // ---- streams (XqsdrStreaming.cpp)
    std::vector<std::string> getStreamFormats(const int direction, const size_t channel) const override;
    std::string getNativeStreamFormat(const int direction, const size_t channel,
                                      double &fullScale) const override;
    SoapySDR::ArgInfoList getStreamArgsInfo(const int direction, const size_t channel) const override;
    SoapySDR::Stream *setupStream(const int direction, const std::string &format,
                                  const std::vector<size_t> &channels = std::vector<size_t>(),
                                  const SoapySDR::Kwargs &args = SoapySDR::Kwargs()) override;
    void closeStream(SoapySDR::Stream *stream) override;
    size_t getStreamMTU(SoapySDR::Stream *stream) const override;
    int activateStream(SoapySDR::Stream *stream, const int flags = 0, const long long timeNs = 0,
                       const size_t numElems = 0) override;
    int deactivateStream(SoapySDR::Stream *stream, const int flags = 0,
                         const long long timeNs = 0) override;
    int readStream(SoapySDR::Stream *stream, void *const *buffs, const size_t numElems, int &flags,
                   long long &timeNs, const long timeoutUs = 100000) override;
    int writeStream(SoapySDR::Stream *stream, const void *const *buffs, const size_t numElems,
                    int &flags, const long long timeNs = 0, const long timeoutUs = 100000) override;
    int readStreamStatus(SoapySDR::Stream *stream, size_t &chanMask, int &flags, long long &timeNs,
                         const long timeoutUs = 100000) override;

    // ---- antennas
    std::vector<std::string> listAntennas(const int direction, const size_t channel) const override;
    void setAntenna(const int direction, const size_t channel, const std::string &name) override;
    std::string getAntenna(const int direction, const size_t channel) const override;

    // ---- gains
    std::vector<std::string> listGains(const int direction, const size_t channel) const override;
    void setGain(const int direction, const size_t channel, const double value) override;
    void setGain(const int direction, const size_t channel, const std::string &name,
                 const double value) override;
    double getGain(const int direction, const size_t channel) const override;
    double getGain(const int direction, const size_t channel, const std::string &name) const override;
    SoapySDR::Range getGainRange(const int direction, const size_t channel) const override;
    SoapySDR::Range getGainRange(const int direction, const size_t channel,
                                 const std::string &name) const override;

    // ---- frequency
    void setFrequency(const int direction, const size_t channel, const double frequency,
                      const SoapySDR::Kwargs &args = SoapySDR::Kwargs()) override;
    void setFrequency(const int direction, const size_t channel, const std::string &name,
                      const double frequency,
                      const SoapySDR::Kwargs &args = SoapySDR::Kwargs()) override;
    double getFrequency(const int direction, const size_t channel) const override;
    double getFrequency(const int direction, const size_t channel,
                        const std::string &name) const override;
    std::vector<std::string> listFrequencies(const int direction, const size_t channel) const override;
    SoapySDR::RangeList getFrequencyRange(const int direction, const size_t channel) const override;
    SoapySDR::RangeList getFrequencyRange(const int direction, const size_t channel,
                                          const std::string &name) const override;

    // ---- sample rate and bandwidth
    void setSampleRate(const int direction, const size_t channel, const double rate) override;
    double getSampleRate(const int direction, const size_t channel) const override;
    std::vector<double> listSampleRates(const int direction, const size_t channel) const override;
    SoapySDR::RangeList getSampleRateRange(const int direction, const size_t channel) const override;
    void setBandwidth(const int direction, const size_t channel, const double bw) override;
    double getBandwidth(const int direction, const size_t channel) const override;
    SoapySDR::RangeList getBandwidthRange(const int direction, const size_t channel) const override;

    // ---- sensors
    std::vector<std::string> listSensors() const override;
    SoapySDR::ArgInfo getSensorInfo(const std::string &key) const override;
    std::string readSensor(const std::string &key) const override;

    // ---- settings
    SoapySDR::ArgInfoList getSettingInfo() const override;
    void writeSetting(const std::string &key, const std::string &value) override;
    std::string readSetting(const std::string &key) const override;

    // ---- time
    bool hasHardwareTime(const std::string &what = "") const override;
    long long getHardwareTime(const std::string &what = "") const override;
    void setHardwareTime(const long long timeNs, const std::string &what = "") override;

    // ---- used by XqsdrStreaming.cpp
    static long long ticksToNs(unsigned long long ticks);
    static unsigned long long nsToTicks(long long ns);

private:
    bool fpgaReady() const { return info_.fpga_id == XQ_SYS_ID_VALUE; }
    void initAdc();
    void applyRx();                   // write the RX plan and the RX gains
    void applyRxGains(std::vector<xq_record_t> &recs) const;
    void applyTx();
    void writeNco(int direction);
    void appendLo(std::vector<xq_record_t> &recs, uint16_t base, const LoSetting &lo, bool &init) const;
    double readXoPpb() const;
    std::vector<double> rates(int direction) const;
    double streamBytesPerSecond(int direction) const;
    void checkBudget(int direction, bool starting) const;
    void startHeartbeat();
    void stopHeartbeat();
    size_t samplesPerPacket(int fmt) const;
    int rxOpenPacket(XqsdrStream *s, long timeoutUs);   // 0 ok, else SOAPY_SDR_* error
    void rxNextPacket(XqsdrStream *s);
    void txClosePacket(XqsdrStream *s, bool eob);
    void txCommit(XqsdrStream *s);

    std::unique_ptr<XqsdrUsb> usb_;
    xq_info_t info_{};
    mutable std::recursive_mutex mtx_;

    // tuning
    RxPlan rxPlan_;
    TxPlan txPlan_;
    double rxRf_ = 0, txRf_ = 0;      // planned RF frequency
    double rxBb_ = 0, txBb_ = 0;      // BB component: NCO fine offset
    std::string rxAntForce_, txAntForce_;
    bool lo1Init_ = true, lo2Init_ = true;   // first programming: write twice, 20 ms apart

    // gains (dB)
    double hfAtt_ = 31.5;             // PE4312 attenuation, power-up value
    bool hfPre_ = false;
    bool lna1_ = true, lna2_ = true;
    double rxDig_ = 0;
    double txDig_ = -20;
    bool txPre_ = true;

    // rates
    double rxRate_ = 5e6, txRate_ = 5e6;
    int rxFormat_ = XQ_FMT_CS16;      // XQ_FMT_* of the RX stream (RAW needs 80 MSPS)

    // streams
    XqsdrStream *rxStream_ = nullptr;
    XqsdrStream *txStream_ = nullptr;

    // transmit
    bool armed_ = false;
    bool pttOn_ = false;
    std::thread hbThread_;
    std::mutex hbMutex_;
    std::condition_variable hbCv_;
    bool hbStop_ = false;
    std::atomic<uint32_t> lastFx3Flags_{0};
};

}  // namespace xqsdr
