// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// SoapySDR streams of the xqsdr device (PROTOCOL.md 3, 5).
//
// RX: each bulk transfer holds packetsPerTransfer packets of 16384 bytes
// (16-byte header + payload). readStream returns samples of one packet per
// call, with the time of the first sample.
// TX: writeStream fills packets; a full transfer is submitted. A packet that
// is not full stays in the host until more samples, END_BURST or
// deactivateStream arrive.
// TX without PTT: the FPGA takes the samples but the DUC output stays zero
// (PROTOCOL.md 10.1 rule 7). Use the settings ptt_arm and ptt for RF.
#include "XqsdrDevice.hpp"

#include <SoapySDR/Formats.hpp>
#include <SoapySDR/Logger.hpp>

#include <libusb.h>

#include <algorithm>
#include <cmath>
#include <cstring>
#include <stdexcept>

namespace xqsdr {

static constexpr size_t CS16_PER_PKT = XQ_PKT_PAYLOAD_BYTES / 4;    // 4092
static constexpr size_t RAW16_PER_PKT = XQ_PKT_PAYLOAD_BYTES / 2;   // 8184
static constexpr size_t RAW14P_GROUPS = XQ_PKT_PAYLOAD_BYTES / 14;  // 1169
static constexpr size_t RAW14P_PER_PKT = RAW14P_GROUPS * 8;         // 9352

size_t XqsdrDevice::samplesPerPacket(int fmt) const
{
    switch (fmt) {
    case XQ_FMT_RAW16: return RAW16_PER_PKT;
    case XQ_FMT_RAW14P: return RAW14P_PER_PKT;
    default: return CS16_PER_PKT;
    }
}

// RAW14P: 8 samples of 14 bits in 7 little-endian words, sample k at bit
// 14k of the group, LSB first (PROTOCOL.md 5.2). Output scaled like RAW16.
static void unpackRaw14(const uint8_t *src, size_t groups, int16_t *dst)
{
    for (size_t g = 0; g < groups; g++, src += 14) {
        for (int k = 0; k < 8; k++) {
            const int bit = 14 * k;
            uint32_t w = 0;
            for (int b = 0; b < 3 && (bit / 8 + b) < 14; b++)
                w |= static_cast<uint32_t>(src[bit / 8 + b]) << (8 * b);
            int32_t v = static_cast<int32_t>((w >> (bit % 8)) & 0x3FFF);
            if (v & 0x2000) v -= 0x4000;                // sign extend 14 bit
            *dst++ = static_cast<int16_t>(v * 4);       // shift left 2, as RAW16
        }
    }
}

// ================================================================== formats
std::vector<std::string> XqsdrDevice::getStreamFormats(const int direction, const size_t) const
{
    if (direction == SOAPY_SDR_RX)   // S16 / F32: real samples of a RAW stream (args format=RAW16/RAW14P)
        return {SOAPY_SDR_CS16, SOAPY_SDR_CF32, SOAPY_SDR_S16, SOAPY_SDR_F32};
    return {SOAPY_SDR_CS16, SOAPY_SDR_CF32};
}

std::string XqsdrDevice::getNativeStreamFormat(const int, const size_t, double &fullScale) const
{
    fullScale = 32768.0;
    return SOAPY_SDR_CS16;
}

SoapySDR::ArgInfoList XqsdrDevice::getStreamArgsInfo(const int direction, const size_t) const
{
    SoapySDR::ArgInfoList l;
    if (direction == SOAPY_SDR_RX) {
        SoapySDR::ArgInfo a;
        a.key = "format";
        a.name = "Wire format";
        a.type = SoapySDR::ArgInfo::STRING;
        a.value = "CS16";
        a.options = {"CS16", "RAW16", "RAW14P"};
        a.description = "RAW16 / RAW14P: real ADC samples at 80 MSPS (host format S16 or F32); "
                        "args adc=A|B selects the ADC channel.";
        l.push_back(a);
    }
    SoapySDR::ArgInfo t;
    t.key = "transfers";
    t.name = "Bulk transfers in flight";
    t.type = SoapySDR::ArgInfo::INT;
    t.value = "16";
    l.push_back(t);
    SoapySDR::ArgInfo p;
    p.key = "packets";
    p.name = "16384-byte packets per transfer";
    p.type = SoapySDR::ArgInfo::INT;
    p.value = "4";
    l.push_back(p);
    return l;
}

// ===================================================================== setup
SoapySDR::Stream *XqsdrDevice::setupStream(const int direction, const std::string &format,
                                           const std::vector<size_t> &channels,
                                           const SoapySDR::Kwargs &args)
{
    if (channels.size() > 1 || (channels.size() == 1 && channels[0] != 0))
        throw std::runtime_error("xqsdr: one channel (0) per direction");
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    if ((direction == SOAPY_SDR_RX ? rxStream_ : txStream_) != nullptr)
        throw std::runtime_error("xqsdr: stream already open in this direction");

    auto *s = new XqsdrStream();
    s->direction = direction;
    auto it = args.find("format");
    const std::string wire = it == args.end() ? "CS16" : it->second;
    if (direction == SOAPY_SDR_RX && (wire == "RAW16" || wire == "RAW14P")) {
        if (format != SOAPY_SDR_S16 && format != SOAPY_SDR_F32) {
            delete s;
            throw std::runtime_error("xqsdr: RAW streams give real samples: use format S16 or F32");
        }
        s->real = true;
        s->cf32 = format == SOAPY_SDR_F32;
        s->fmt = wire == "RAW16" ? XQ_FMT_RAW16 : XQ_FMT_RAW14P;
    } else if (wire == "CS16") {
        if (format != SOAPY_SDR_CS16 && format != SOAPY_SDR_CF32) {
            delete s;
            throw std::runtime_error("xqsdr: format must be CS16 or CF32");
        }
        s->cf32 = format == SOAPY_SDR_CF32;
        s->fmt = XQ_FMT_CS16;
    } else {
        delete s;
        throw std::runtime_error("xqsdr: unknown wire format " + wire);
    }
    auto t = args.find("transfers");
    if (t != args.end()) s->transfers = std::max<size_t>(2, std::stoul(t->second));
    auto p = args.find("packets");
    if (p != args.end()) s->packetsPerTransfer = std::clamp<size_t>(std::stoul(p->second), 1, 16);

    if (direction == SOAPY_SDR_RX) {
        rxFormat_ = s->fmt;
        uint32_t fmtReg = static_cast<uint32_t>(s->fmt);
        auto adc = args.find("adc");
        if (adc != args.end() && adc->second == "B") fmtReg |= 0x10;
        if (fpgaReady()) usb_->regWrite(XQ_REG_RX_FORMAT, fmtReg);
        rxStream_ = s;
    } else {
        txStream_ = s;
    }
    return reinterpret_cast<SoapySDR::Stream *>(s);
}

void XqsdrDevice::closeStream(SoapySDR::Stream *stream)
{
    auto *s = reinterpret_cast<XqsdrStream *>(stream);
    if (!s) return;
    if (s->active) deactivateStream(stream);
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    if (s == rxStream_) {
        rxStream_ = nullptr;
        rxFormat_ = XQ_FMT_CS16;
    }
    if (s == txStream_) txStream_ = nullptr;
    delete s;
}

size_t XqsdrDevice::getStreamMTU(SoapySDR::Stream *stream) const
{
    return samplesPerPacket(reinterpret_cast<XqsdrStream *>(stream)->fmt);
}

// ========================================================== activate / stop
int XqsdrDevice::activateStream(SoapySDR::Stream *stream, const int flags, const long long timeNs,
                                const size_t numElems)
{
    auto *s = reinterpret_cast<XqsdrStream *>(stream);
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    if (s->active) return 0;
    if (!fpgaReady()) return SOAPY_SDR_STREAM_ERROR;
    checkBudget(s->direction, true);
    const size_t bytes = s->packetsPerTransfer * XQ_PKT_BYTES;
    s->haveBuf = false;
    s->pkt = s->pos = 0;
    if (s->direction == SOAPY_SDR_RX) {
        s->seqValid = false;
        s->overflowPending = false;
        s->ticksPerSample = s->fmt == XQ_FMT_CS16
                                ? static_cast<unsigned long long>(std::llround(XQ_ADC_HZ / rxRate_))
                                : 1ull;
        // Timed start: the host drops the samples before the start time.
        s->hasStart = (flags & SOAPY_SDR_HAS_TIME) != 0;
        s->startTicks = s->hasStart ? nsToTicks(timeNs) : 0;
        s->burstLimited = (flags & SOAPY_SDR_END_BURST) != 0 && numElems > 0;
        s->burstRemaining = numElems;
        s->ring = &usb_->startRx(s->transfers, bytes);
        usb_->streamStart(XQ_STREAM_RX);
    } else {
        s->txSeq = 0;
        s->ring = &usb_->startTx(s->transfers, bytes);
        usb_->streamStart(XQ_STREAM_TX);
    }
    s->active = true;
    return 0;
}

int XqsdrDevice::deactivateStream(SoapySDR::Stream *stream, const int, const long long)
{
    auto *s = reinterpret_cast<XqsdrStream *>(stream);
    std::lock_guard<std::recursive_mutex> lk(mtx_);
    if (!s->active) return 0;
    try {
        if (s->direction == SOAPY_SDR_RX) {
            usb_->streamStop(XQ_STREAM_RX);
            usb_->stopRx();
        } else {
            // Send the samples that wait in the host, with end of burst.
            if (s->haveBuf) {
                if (s->pos > 0) txClosePacket(s, true);
                txCommit(s);
            }
            s->ring->waitIdle(500000);
            usb_->streamStop(XQ_STREAM_TX);
            usb_->stopTx();
        }
    } catch (const std::exception &e) {
        SoapySDR_logf(SOAPY_SDR_ERROR, "xqsdr: deactivateStream: %s", e.what());
    }
    s->ring = nullptr;
    s->haveBuf = false;
    s->active = false;
    return 0;
}

// ======================================================================== RX
// Get the next packet with samples. Returns 0, or a SOAPY_SDR_* error.
int XqsdrDevice::rxOpenPacket(XqsdrStream *s, long timeoutUs)
{
    for (;;) {
        if (!s->haveBuf) {
            if (!s->ring->acquire(s->buf, timeoutUs)) return SOAPY_SDR_TIMEOUT;
            s->haveBuf = true;
            s->pkt = 0;
            s->pos = 0;
            s->pktSamples = 0;
            if (s->buf.status != LIBUSB_TRANSFER_COMPLETED) {
                s->ring->release(s->buf);
                s->haveBuf = false;
                s->seqValid = false;
                return SOAPY_SDR_STREAM_ERROR;
            }
        }
        if (s->pos < s->pktSamples) return 0;   // current packet has samples
        if (s->pktSamples != 0) {               // current packet done: next one
            s->pkt++;
            s->pos = 0;
            s->pktSamples = 0;
        }
        const size_t nPkts = s->buf.length / XQ_PKT_BYTES;   // a short packet ends the transfer
        if (s->pkt >= nPkts) {
            s->ring->release(s->buf);
            s->haveBuf = false;
            continue;
        }
        const uint8_t *p = s->buf.data + s->pkt * XQ_PKT_BYTES;
        std::memcpy(&s->hdr, p, sizeof(s->hdr));
        if (s->hdr.magic != XQ_PKT_MAGIC || s->hdr.version != XQ_PKT_HDR_VERSION ||
            s->hdr.format != s->fmt || s->hdr.payload_bytes > XQ_PKT_PAYLOAD_BYTES) {
            s->pkt++;
            s->seqValid = false;
            return SOAPY_SDR_CORRUPTION;
        }
        if (s->seqValid && s->hdr.seq != s->nextSeq) s->overflowPending = true;
        if (s->hdr.flags & XQ_PKTF_OVERFLOW) s->overflowPending = true;
        s->seqValid = true;
        s->nextSeq = static_cast<uint8_t>(s->hdr.seq + 1);

        if (s->fmt == XQ_FMT_CS16) s->pktSamples = s->hdr.payload_bytes / 4;
        else if (s->fmt == XQ_FMT_RAW16) s->pktSamples = s->hdr.payload_bytes / 2;
        else {
            const size_t groups = s->hdr.payload_bytes / 14;
            s->scratch.resize(groups * 8);
            unpackRaw14(p + XQ_PKT_HDR_BYTES, groups, s->scratch.data());
            s->pktSamples = groups * 8;
        }
        if (s->pktSamples == 0) {   // empty packet (stream stop): skip
            s->pkt++;
            continue;
        }
        // Timed start: skip samples before the start time.
        if (s->hasStart && (s->hdr.flags & XQ_PKTF_TS_VALID)) {
            const unsigned long long end = s->hdr.time + s->pktSamples * s->ticksPerSample;
            if (end <= s->startTicks) {
                s->pos = s->pktSamples;   // whole packet before the start
                continue;
            }
            if (s->hdr.time < s->startTicks)
                s->pos = static_cast<size_t>((s->startTicks - s->hdr.time) / s->ticksPerSample);
            s->hasStart = false;
            s->overflowPending = false;   // a gap before the start is not an overflow
        }
        if (s->overflowPending) {
            s->overflowPending = false;
            return SOAPY_SDR_OVERFLOW;   // the samples of this packet follow at the next call
        }
        return 0;
    }
}

int XqsdrDevice::readStream(SoapySDR::Stream *stream, void *const *buffs, const size_t numElems,
                            int &flags, long long &timeNs, const long timeoutUs)
{
    auto *s = reinterpret_cast<XqsdrStream *>(stream);
    flags = 0;
    if (!s->active || s->direction != SOAPY_SDR_RX) return SOAPY_SDR_STREAM_ERROR;
    if (s->burstLimited && s->burstRemaining == 0) return SOAPY_SDR_TIMEOUT;
    const int rc = rxOpenPacket(s, timeoutUs);
    if (rc != 0) return rc;

    size_t n = std::min(numElems, s->pktSamples - s->pos);
    if (s->burstLimited) n = std::min(n, s->burstRemaining);
    const uint8_t *payload = s->buf.data + s->pkt * XQ_PKT_BYTES + XQ_PKT_HDR_BYTES;
    if (s->hdr.flags & XQ_PKTF_TS_VALID) {
        flags |= SOAPY_SDR_HAS_TIME;
        timeNs = ticksToNs(s->hdr.time + s->pos * s->ticksPerSample);
    }
    if (s->fmt == XQ_FMT_CS16) {
        const int16_t *src = reinterpret_cast<const int16_t *>(payload) + 2 * s->pos;
        if (s->cf32) {
            float *dst = static_cast<float *>(buffs[0]);
            for (size_t i = 0; i < 2 * n; i++) dst[i] = src[i] * (1.0f / 32768.0f);
        } else {
            std::memcpy(buffs[0], src, n * 4);
        }
    } else {
        const int16_t *src = s->fmt == XQ_FMT_RAW16
                                 ? reinterpret_cast<const int16_t *>(payload) + s->pos
                                 : s->scratch.data() + s->pos;
        if (s->cf32) {
            float *dst = static_cast<float *>(buffs[0]);
            for (size_t i = 0; i < n; i++) dst[i] = src[i] * (1.0f / 32768.0f);
        } else {
            std::memcpy(buffs[0], src, n * 2);
        }
    }
    s->pos += n;
    if (s->burstLimited) {
        s->burstRemaining -= n;
        if (s->burstRemaining == 0) flags |= SOAPY_SDR_END_BURST;
    }
    if (s->pos < s->pktSamples) flags |= SOAPY_SDR_MORE_FRAGMENTS;
    return static_cast<int>(n);
}

// ======================================================================== TX
// Finish the current packet: header with the valid payload length.
void XqsdrDevice::txClosePacket(XqsdrStream *s, bool eob)
{
    uint8_t *p = s->buf.data + s->pkt * XQ_PKT_BYTES;
    xq_pkt_hdr_t h{};
    h.magic = XQ_PKT_MAGIC;
    h.version = XQ_PKT_HDR_VERSION;
    h.format = XQ_FMT_CS16;
    h.payload_bytes = static_cast<uint16_t>(s->pos * 4);
    h.flags = eob ? XQ_PKTF_EOB : 0;
    if (s->txTimedPending) {
        h.flags |= XQ_PKTF_TS_VALID | XQ_PKTF_TIMED;
        h.time = s->txTicks;
        s->txTimedPending = false;
    }
    h.seq = s->txSeq++;
    std::memcpy(p, &h, sizeof(h));
    std::memset(p + XQ_PKT_HDR_BYTES + s->pos * 4, 0, XQ_PKT_PAYLOAD_BYTES - s->pos * 4);
    s->pkt++;
    s->pos = 0;
}

void XqsdrDevice::txCommit(XqsdrStream *s)
{
    if (!s->haveBuf) return;
    if (s->pkt > 0) s->ring->commit(s->buf, s->pkt * XQ_PKT_BYTES);
    else s->ring->giveBack(s->buf);   // nothing filled: no transfer
    s->haveBuf = false;
    s->pkt = 0;
    s->pos = 0;
}

int XqsdrDevice::writeStream(SoapySDR::Stream *stream, const void *const *buffs, const size_t numElems,
                             int &flags, const long long timeNs, const long timeoutUs)
{
    auto *s = reinterpret_cast<XqsdrStream *>(stream);
    if (!s->active || s->direction != SOAPY_SDR_TX) return SOAPY_SDR_STREAM_ERROR;
    if (!s->haveBuf) {
        if (!s->ring->acquire(s->buf, timeoutUs)) return SOAPY_SDR_TIMEOUT;
        s->haveBuf = true;
        s->pkt = 0;
        s->pos = 0;
    }
    // A time stamp applies to the first sample of this call: it must start a packet.
    if (flags & SOAPY_SDR_HAS_TIME) {
        if (s->pos > 0) {
            txClosePacket(s, false);
            if (s->pkt == s->packetsPerTransfer) {
                txCommit(s);
                if (!s->ring->acquire(s->buf, timeoutUs)) return SOAPY_SDR_TIMEOUT;
                s->haveBuf = true;
            }
        }
        s->txTimedPending = true;
        s->txTicks = nsToTicks(timeNs);
    }
    const size_t n = std::min(numElems, CS16_PER_PKT - s->pos);
    int16_t *dst = reinterpret_cast<int16_t *>(s->buf.data + s->pkt * XQ_PKT_BYTES + XQ_PKT_HDR_BYTES) +
                   2 * s->pos;
    if (s->cf32) {
        const float *src = static_cast<const float *>(buffs[0]);
        for (size_t i = 0; i < 2 * n; i++) {
            const float v = std::round(src[i] * 32767.0f);
            dst[i] = static_cast<int16_t>(std::clamp(v, -32767.0f, 32767.0f));
        }
    } else {
        std::memcpy(dst, buffs[0], n * 4);
    }
    s->pos += n;
    const bool eob = (flags & SOAPY_SDR_END_BURST) && n == numElems;
    if (s->pos == CS16_PER_PKT || eob) txClosePacket(s, eob);
    if (s->pkt == s->packetsPerTransfer || eob) txCommit(s);
    flags = 0;
    return static_cast<int>(n);
}

// TX status from the event endpoint (PROTOCOL.md 12.3).
int XqsdrDevice::readStreamStatus(SoapySDR::Stream *stream, size_t &chanMask, int &flags,
                                  long long &timeNs, const long timeoutUs)
{
    auto *s = reinterpret_cast<XqsdrStream *>(stream);
    if (s->direction != SOAPY_SDR_TX) return SOAPY_SDR_NOT_SUPPORTED;
    xq_event_t ev;
    if (!usb_->popEvent(ev, timeoutUs)) return SOAPY_SDR_TIMEOUT;
    chanMask = 1;
    flags = 0;
    if (ev.time) {
        flags |= SOAPY_SDR_HAS_TIME;
        timeNs = ticksToNs(ev.time);
    }
    if (ev.type == XQ_EVT_ERROR) {
        if (ev.value & (1u << 12)) return SOAPY_SDR_TIME_ERROR;   // TX late
        if (ev.value & (1u << 1)) return SOAPY_SDR_UNDERFLOW;     // TX underrun
        return SOAPY_SDR_STREAM_ERROR;
    }
    if (ev.type == XQ_EVT_PTT_OFF) {
        SoapySDR_logf(SOAPY_SDR_WARNING, "xqsdr: transmit off, reason %u (PROTOCOL.md 10.3)", ev.code);
        if (ev.code != XQ_PTTR_HOST) pttOn_ = false;
        return SOAPY_SDR_STREAM_ERROR;
    }
    return SOAPY_SDR_TIMEOUT;   // other events: no TX status
}

}  // namespace xqsdr
