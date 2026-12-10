// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// xqsdr USB transport, libusb-1.0 implementation (PROTOCOL.md 3, 7, 12).
// The host must be little endian (x86, ARM): the structures of
// xqsdr_protocol.h are copied as bytes.
#include "XqsdrUsb.hpp"

#include <libusb.h>

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstring>

namespace xqsdr {

static_assert(sizeof(xq_record_t) == 8, "record size");

const char *errorName(int e)
{
    switch (e) {
    case XQ_ERR_OK: return "XQ_ERR_OK";
    case XQ_ERR_BAD_REQUEST: return "XQ_ERR_BAD_REQUEST";
    case XQ_ERR_BAD_LENGTH: return "XQ_ERR_BAD_LENGTH";
    case XQ_ERR_BAD_VALUE: return "XQ_ERR_BAD_VALUE";
    case XQ_ERR_FPGA_NOT_CONFIGURED: return "XQ_ERR_FPGA_NOT_CONFIGURED";
    case XQ_ERR_FPGA_TIMEOUT: return "XQ_ERR_FPGA_TIMEOUT";
    case XQ_ERR_FPGA_CMD: return "XQ_ERR_FPGA_CMD";
    case XQ_ERR_FPGA_CFG: return "XQ_ERR_FPGA_CFG";
    case XQ_ERR_CRC: return "XQ_ERR_CRC";
    case XQ_ERR_FLASH_PROTECTED: return "XQ_ERR_FLASH_PROTECTED";
    case XQ_ERR_FLASH: return "XQ_ERR_FLASH";
    case XQ_ERR_BUSY: return "XQ_ERR_BUSY";
    case XQ_ERR_PTT_REFUSED: return "XQ_ERR_PTT_REFUSED";
    case XQ_ERR_DMA: return "XQ_ERR_DMA";
    case XQ_ERR_USB_SPEED: return "XQ_ERR_USB_SPEED";
    case XQ_ERR_I2C: return "XQ_ERR_I2C";
    default: return "XQ_ERR_UNKNOWN";
    }
}

static void check(int rc, const char *what)
{
    if (rc < 0)
        throw XqsdrError(std::string(what) + ": " + libusb_error_name(rc), rc);
}

static std::string readString(libusb_device_handle *h, uint8_t index)
{
    if (index == 0) return {};
    unsigned char buf[128];
    int n = libusb_get_string_descriptor_ascii(h, index, buf, sizeof(buf));
    return n > 0 ? std::string(reinterpret_cast<char *>(buf), static_cast<size_t>(n)) : std::string();
}

// ======================================================================= list
std::vector<DeviceId> XqsdrUsb::list(uint16_t vid, uint16_t pid)
{
    std::vector<DeviceId> out;
    libusb_context *ctx = nullptr;
    if (libusb_init(&ctx) < 0) return out;
    libusb_device **devs = nullptr;
    ssize_t n = libusb_get_device_list(ctx, &devs);
    for (ssize_t i = 0; i < n; i++) {
        libusb_device_descriptor d{};
        if (libusb_get_device_descriptor(devs[i], &d) < 0) continue;
        if (d.idVendor != vid || d.idProduct != pid) continue;
        DeviceId id;
        id.vid = vid;
        id.pid = pid;
        id.bus = libusb_get_bus_number(devs[i]);
        id.address = libusb_get_device_address(devs[i]);
        libusb_device_handle *h = nullptr;
        if (libusb_open(devs[i], &h) == 0) {   // no permission: listed without serial
            id.serial = readString(h, d.iSerialNumber);
            id.product = readString(h, d.iProduct);
            libusb_close(h);
        }
        out.push_back(id);
    }
    if (devs) libusb_free_device_list(devs, 1);
    libusb_exit(ctx);
    return out;
}

// ================================================================ open/close
XqsdrUsb::XqsdrUsb(const std::string &serial, uint16_t vid, uint16_t pid)
{
    check(libusb_init(&ctx_), "libusb_init");
    libusb_device **devs = nullptr;
    ssize_t n = libusb_get_device_list(ctx_, &devs);
    for (ssize_t i = 0; i < n && !h_; i++) {
        libusb_device_descriptor d{};
        if (libusb_get_device_descriptor(devs[i], &d) < 0) continue;
        if (d.idVendor != vid || d.idProduct != pid) continue;
        libusb_device_handle *h = nullptr;
        if (libusb_open(devs[i], &h) != 0) continue;
        std::string s = readString(h, d.iSerialNumber);
        if (!serial.empty() && s != serial) {
            libusb_close(h);
            continue;
        }
        h_ = h;
        serial_ = s;
        switch (libusb_get_device_speed(devs[i])) {
        case LIBUSB_SPEED_FULL: speed_ = 1; break;
        case LIBUSB_SPEED_HIGH: speed_ = 2; break;
        case LIBUSB_SPEED_SUPER:
        case LIBUSB_SPEED_SUPER_PLUS: speed_ = 3; break;
        default: speed_ = 0; break;
        }
    }
    if (devs) libusb_free_device_list(devs, 1);
    if (!h_) {
        libusb_exit(ctx_);
        char buf[96];
        std::snprintf(buf, sizeof(buf), "xqsdr %04x:%04x serial '%s' not found or no access",
                      vid, pid, serial.c_str());
        throw XqsdrError(buf, LIBUSB_ERROR_NO_DEVICE);
    }
    libusb_set_auto_detach_kernel_driver(h_, 1);
    int rc = libusb_claim_interface(h_, 0);
    if (rc < 0) {
        libusb_close(h_);
        libusb_exit(ctx_);
        check(rc, "claim interface 0");
    }

    running_ = true;
    thread_ = std::thread(&XqsdrUsb::eventLoop, this);

    // Event endpoint: one interrupt transfer, submitted again at completion.
    evXfer_ = libusb_alloc_transfer(0);
    if (evXfer_) {
        libusb_fill_interrupt_transfer(evXfer_, h_, XQ_EP_EVENT, evBuf_, sizeof(evBuf_),
                                       &XqsdrUsb::eventCallback, this, 0);
        evActive_ = true;
        if (libusb_submit_transfer(evXfer_) < 0) evActive_ = false;   // old firmware: no events
    }
}

XqsdrUsb::~XqsdrUsb()
{
    try {
        stopRx();
        stopTx();
    } catch (...) {
    }
    running_ = false;
    if (evXfer_ && evActive_) libusb_cancel_transfer(evXfer_);
    if (thread_.joinable()) thread_.join();   // the loop runs until the event transfer is done
    if (evXfer_ && !evActive_) libusb_free_transfer(evXfer_);
    libusb_release_interface(h_, 0);
    libusb_close(h_);
    libusb_exit(ctx_);
}

void XqsdrUsb::eventLoop()
{
    while (running_.load() || evActive_.load()) {
        timeval tv{0, 100000};
        libusb_handle_events_timeout_completed(ctx_, &tv, nullptr);
    }
}

void XqsdrUsb::eventCallback(libusb_transfer *t)
{
    auto *self = static_cast<XqsdrUsb *>(t->user_data);
    if (t->status == LIBUSB_TRANSFER_COMPLETED) {
        std::lock_guard<std::mutex> lk(self->evMutex_);
        for (int off = 0; off + XQ_EVENT_BYTES <= t->actual_length; off += XQ_EVENT_BYTES) {
            xq_event_t ev;
            std::memcpy(&ev, t->buffer + off, sizeof(ev));
            if (self->events_.size() >= 256) self->events_.pop_front();
            self->events_.push_back(ev);
        }
        self->evCv_.notify_all();
    }
    const bool again = self->running_.load() && t->status != LIBUSB_TRANSFER_CANCELLED &&
                       t->status != LIBUSB_TRANSFER_NO_DEVICE;
    if (!again || libusb_submit_transfer(t) < 0) self->evActive_ = false;
}

bool XqsdrUsb::popEvent(xq_event_t &ev, long timeoutUs)
{
    std::unique_lock<std::mutex> lk(evMutex_);
    if (!evCv_.wait_for(lk, std::chrono::microseconds(timeoutUs), [&] { return !events_.empty(); }))
        return false;
    ev = events_.front();
    events_.pop_front();
    return true;
}

// ============================================================ control path
int XqsdrUsb::control(uint8_t reqType, uint8_t req, uint16_t value, uint16_t index,
                      uint8_t *data, uint16_t length, unsigned timeoutMs)
{
    std::lock_guard<std::mutex> lk(ctrlMutex_);
    return libusb_control_transfer(h_, reqType, req, value, index, data, length, timeoutMs);
}

void XqsdrUsb::raise(uint8_t req, int rc)
{
    char buf[128];
    if (rc == LIBUSB_ERROR_PIPE && req != XQ_REQ_GET_STATUS) {
        // The device STALLed the request: GET_STATUS gives the cause.
        xq_status_t st{};
        int r = control(XQ_RT_IN, XQ_REQ_GET_STATUS, 0, 0, reinterpret_cast<uint8_t *>(&st),
                        sizeof(st), 1000);
        if (r == static_cast<int>(sizeof(st))) {
            std::snprintf(buf, sizeof(buf), "xqsdr request 0x%02x refused: %s", req,
                          errorName(st.last_error));
            throw XqsdrError(buf, st.last_error);
        }
    }
    std::snprintf(buf, sizeof(buf), "xqsdr request 0x%02x: %s", req, libusb_error_name(rc));
    throw XqsdrError(buf, rc);
}

void XqsdrUsb::controlOut(uint8_t req, uint16_t value, uint16_t index, const void *data,
                          uint16_t length, unsigned timeoutMs)
{
    int rc = control(XQ_RT_OUT, req, value, index,
                     const_cast<uint8_t *>(static_cast<const uint8_t *>(data)), length, timeoutMs);
    if (rc < 0) raise(req, rc);
    if (rc != length) raise(req, LIBUSB_ERROR_IO);
}

void XqsdrUsb::controlIn(uint8_t req, uint16_t value, uint16_t index, void *data,
                         uint16_t length, unsigned timeoutMs)
{
    int rc = control(XQ_RT_IN, req, value, index, static_cast<uint8_t *>(data), length, timeoutMs);
    if (rc < 0) raise(req, rc);
    if (rc != length) {
        char buf[96];
        std::snprintf(buf, sizeof(buf), "xqsdr request 0x%02x: %d of %u bytes", req, rc, length);
        throw XqsdrError(buf, XQ_ERR_BAD_LENGTH);
    }
}

xq_info_t XqsdrUsb::getInfo()
{
    xq_info_t v{};
    controlIn(XQ_REQ_GET_INFO, 0, 0, &v, sizeof(v));
    return v;
}

xq_status_t XqsdrUsb::getStatus()
{
    xq_status_t v{};
    controlIn(XQ_REQ_GET_STATUS, 0, 0, &v, sizeof(v));
    return v;
}

void XqsdrUsb::clearErrors() { controlOut(XQ_REQ_CLEAR_ERRORS, 0, 0); }

void XqsdrUsb::reset(uint16_t what)
{
    try {
        controlOut(XQ_REQ_RESET, what, 0);
    } catch (const XqsdrError &e) {
        // An FX3 reset can drop the device before the status stage.
        if (what != XQ_RESET_FX3) throw;
    }
}

uint32_t XqsdrUsb::regRead(uint16_t addr)
{
    uint32_t v = 0;
    controlIn(XQ_REQ_REG_READ, 0, addr, &v, sizeof(v));
    return v;
}

void XqsdrUsb::regWrite(uint16_t addr, uint32_t value)
{
    controlOut(XQ_REQ_REG_WRITE, 0, addr, &value, sizeof(value));
}

void XqsdrUsb::regList(const std::vector<xq_record_t> &recs)
{
    for (size_t i = 0; i < recs.size(); i += XQ_REGLIST_MAX) {
        const size_t n = std::min<size_t>(XQ_REGLIST_MAX, recs.size() - i);
        // A list can hold delays (at most 100 ms each) and LO lock waits.
        controlOut(XQ_REQ_REG_LIST, 0, 0, &recs[i], static_cast<uint16_t>(n * sizeof(xq_record_t)),
                   5000);
    }
}

std::vector<uint32_t> XqsdrUsb::regReadBlock(uint16_t first, size_t n)
{
    std::vector<uint32_t> out(n);
    for (size_t i = 0; i < n; i += XQ_REGLIST_MAX) {
        const size_t k = std::min<size_t>(XQ_REGLIST_MAX, n - i);
        controlIn(XQ_REQ_REG_READ_BLOCK, 0, static_cast<uint16_t>(first + i), &out[i],
                  static_cast<uint16_t>(k * 4));
    }
    return out;
}

void XqsdrUsb::streamStart(uint16_t mask) { controlOut(XQ_REQ_STREAM_START, mask, 0); }
void XqsdrUsb::streamStop(uint16_t mask) { controlOut(XQ_REQ_STREAM_STOP, mask, 0); }

void XqsdrUsb::pttArm(bool arm, uint16_t timeoutMs)
{
    controlOut(XQ_REQ_PTT_ARM, arm ? XQ_PTT_ARM_KEY : 0, arm ? timeoutMs : 0);
}

xq_status_t XqsdrUsb::heartbeat(uint16_t seq)
{
    xq_status_t v{};
    controlIn(XQ_REQ_HEARTBEAT, seq, 0, &v, sizeof(v), 200);
    return v;
}

void XqsdrUsb::ptt(bool on) { controlOut(XQ_REQ_PTT, on ? 1 : 0, 0); }

void XqsdrUsb::fpgaLoadBegin(uint32_t length, uint32_t crc)
{
    uint32_t d[2] = {length, crc};
    controlOut(XQ_REQ_FPGA_LOAD_BEGIN, 0, 0, d, sizeof(d), 2000);
}

void XqsdrUsb::fpgaLoadData(const uint8_t *data, size_t n)
{
    for (size_t i = 0; i < n; i += XQ_EP0_DATA_MAX) {
        const size_t k = std::min<size_t>(XQ_EP0_DATA_MAX, n - i);
        controlOut(XQ_REQ_FPGA_LOAD_DATA, 0, 0, data + i, static_cast<uint16_t>(k), 2000);
    }
}

int XqsdrUsb::fpgaLoadEnd()
{
    uint32_t r = 0;
    controlIn(XQ_REQ_FPGA_LOAD_END, 0, 0, &r, sizeof(r), 3000);
    return static_cast<int>(r);
}

void XqsdrUsb::fpgaBootSlot(int slot)
{
    controlOut(XQ_REQ_FPGA_BOOT_SLOT, static_cast<uint16_t>(slot), 0, nullptr, 0, 3000);
}

void XqsdrUsb::flashRead(uint32_t addr, uint8_t *data, size_t n)
{
    for (size_t i = 0; i < n; i += XQ_EP0_DATA_MAX) {
        const size_t k = std::min<size_t>(XQ_EP0_DATA_MAX, n - i);
        const uint32_t a = addr + static_cast<uint32_t>(i);
        controlIn(XQ_REQ_FLASH_READ, a & 0xFFFF, (a >> 16) & 0xFF, data + i,
                  static_cast<uint16_t>(k), 2000);
    }
}

void XqsdrUsb::flashWrite(uint32_t addr, const uint8_t *data, size_t n)
{
    for (size_t i = 0; i < n; i += XQ_EP0_DATA_MAX) {
        const size_t k = std::min<size_t>(XQ_EP0_DATA_MAX, n - i);
        const uint32_t a = addr + static_cast<uint32_t>(i);
        controlOut(XQ_REQ_FLASH_WRITE, a & 0xFFFF, (a >> 16) & 0xFF, data + i,
                   static_cast<uint16_t>(k), 3000);
    }
}

void XqsdrUsb::flashErase(uint32_t addr)
{
    controlOut(XQ_REQ_FLASH_ERASE, addr & 0xFFFF, (addr >> 16) & 0xFF, nullptr, 0, 3000);
}

void XqsdrUsb::flashUnlock(uint16_t mask)
{
    controlOut(XQ_REQ_FLASH_UNLOCK, XQ_FLASH_UNLOCK_KEY, mask);
}

FlashInfo XqsdrUsb::flashInfo()
{
    uint8_t b[16]{};
    controlIn(XQ_REQ_FLASH_INFO, 0, 0, b, sizeof(b));
    FlashInfo fi;
    std::memcpy(fi.jedec, b, 3);
    std::memcpy(&fi.unique_id, b + 8, 8);
    return fi;
}

std::vector<uint8_t> XqsdrUsb::i2cRead(uint8_t addr7, uint8_t reg, size_t n)
{
    if (n < 1 || n > 64) throw XqsdrError("i2cRead: 1-64 bytes", XQ_ERR_BAD_LENGTH);
    std::vector<uint8_t> out(n);
    controlIn(XQ_REQ_I2C_READ, addr7, reg, out.data(), static_cast<uint16_t>(n));
    return out;
}

void XqsdrUsb::i2cWrite(uint8_t addr7, uint8_t reg, const std::vector<uint8_t> &data)
{
    if (data.empty() || data.size() > 64) throw XqsdrError("i2cWrite: 1-64 bytes", XQ_ERR_BAD_LENGTH);
    controlOut(XQ_REQ_I2C_WRITE, addr7, reg, data.data(), static_cast<uint16_t>(data.size()));
}

// ================================================================== streams
BulkRing &XqsdrUsb::startRx(size_t nTransfers, size_t bytesEach)
{
    stopRx();
    rx_.reset(new BulkRing(h_, XQ_EP_RX, nTransfers, bytesEach));
    rx_->start();
    return *rx_;
}

void XqsdrUsb::stopRx()
{
    if (rx_) rx_->stop();
    rx_.reset();
}

BulkRing &XqsdrUsb::startTx(size_t nTransfers, size_t bytesEach)
{
    stopTx();
    tx_.reset(new BulkRing(h_, XQ_EP_TX, nTransfers, bytesEach));
    tx_->start();
    return *tx_;
}

void XqsdrUsb::stopTx()
{
    if (tx_) tx_->stop();
    tx_.reset();
}

// ================================================================ BulkRing
BulkRing::BulkRing(libusb_device_handle *h, unsigned char ep, size_t n, size_t bytesEach)
    : h_(h), ep_(ep), isIn_((ep & 0x80) != 0), bytesEach_(bytesEach)
{
    if (n == 0 || bytesEach == 0 || bytesEach % XQ_PKT_BYTES != 0)
        throw XqsdrError("BulkRing: bytesEach must be a multiple of 16384", XQ_ERR_BAD_VALUE);
    for (size_t i = 0; i < n; i++) {
        libusb_transfer *t = libusb_alloc_transfer(0);
        if (!t) throw XqsdrError("libusb_alloc_transfer", LIBUSB_ERROR_NO_MEM);
        xfers_.push_back(t);
        mem_.emplace_back(bytesEach);
        lastStatus_.push_back(0);
        if (!isIn_) ready_.push_back(static_cast<int>(i));   // TX: all buffers free
    }
}

BulkRing::~BulkRing()
{
    stop();
    std::lock_guard<std::mutex> lk(m_);
    // A transfer that is still in flight cannot be freed: leak it (the
    // device is gone or the event thread does not run).
    if (inFlight_ == 0)
        for (auto *t : xfers_) libusb_free_transfer(t);
}

void BulkRing::submit(int i, size_t bytes)
{
    libusb_transfer *t = xfers_[static_cast<size_t>(i)];
    libusb_fill_bulk_transfer(t, h_, ep_, mem_[static_cast<size_t>(i)].data(),
                              static_cast<int>(bytes), &BulkRing::callback, this, 0);
    {
        std::lock_guard<std::mutex> lk(m_);
        inFlight_++;
    }
    int rc = libusb_submit_transfer(t);
    if (rc < 0) {
        std::lock_guard<std::mutex> lk(m_);
        inFlight_--;
        errors_++;
        if (!isIn_) ready_.push_back(i);
        cv_.notify_all();
        throw XqsdrError(std::string("submit bulk transfer: ") + libusb_error_name(rc), rc);
    }
}

void BulkRing::callback(libusb_transfer *t)
{
    auto *r = static_cast<BulkRing *>(t->user_data);
    std::lock_guard<std::mutex> lk(r->m_);
    const auto it = std::find(r->xfers_.begin(), r->xfers_.end(), t);
    const int i = static_cast<int>(it - r->xfers_.begin());
    r->inFlight_--;
    r->lastStatus_[static_cast<size_t>(i)] = t->status;
    if (t->status != LIBUSB_TRANSFER_COMPLETED && t->status != LIBUSB_TRANSFER_CANCELLED)
        r->errors_++;
    if (t->status == LIBUSB_TRANSFER_NO_DEVICE) r->running_ = false;
    if (r->isIn_) {
        if (r->running_ && t->status != LIBUSB_TRANSFER_CANCELLED) r->ready_.push_back(i);
    } else {
        r->ready_.push_back(i);
    }
    r->cv_.notify_all();
}

void BulkRing::start()
{
    {
        std::lock_guard<std::mutex> lk(m_);
        running_ = true;
    }
    if (isIn_)
        for (size_t i = 0; i < xfers_.size(); i++) submit(static_cast<int>(i), bytesEach_);
}

void BulkRing::stop()
{
    std::unique_lock<std::mutex> lk(m_);
    running_ = false;
    // Cancel all transfers that are not in the ready queue.
    for (size_t i = 0; i < xfers_.size(); i++)
        if (std::find(ready_.begin(), ready_.end(), static_cast<int>(i)) == ready_.end())
            libusb_cancel_transfer(xfers_[i]);   // not in flight: returns NOT_FOUND, harmless
    cv_.wait_for(lk, std::chrono::seconds(2), [&] { return inFlight_ == 0; });
    if (isIn_) ready_.clear();
}

bool BulkRing::acquire(Buffer &buf, long timeoutUs)
{
    std::unique_lock<std::mutex> lk(m_);
    if (!cv_.wait_for(lk, std::chrono::microseconds(timeoutUs),
                      [&] { return !ready_.empty() || (isIn_ && !running_); }))
        return false;
    if (ready_.empty()) return false;
    const int i = ready_.front();
    ready_.pop_front();
    buf.index = i;
    buf.data = mem_[static_cast<size_t>(i)].data();
    buf.length = isIn_ ? static_cast<size_t>(xfers_[static_cast<size_t>(i)]->actual_length)
                       : bytesEach_;
    buf.status = lastStatus_[static_cast<size_t>(i)];
    return true;
}

void BulkRing::release(const Buffer &buf)
{
    if (!isIn_ || buf.index < 0) return;
    bool run;
    {
        std::lock_guard<std::mutex> lk(m_);
        run = running_;
    }
    if (run) submit(buf.index, bytesEach_);
}

void BulkRing::commit(const Buffer &buf, size_t bytes)
{
    if (isIn_ || buf.index < 0) return;
    if (bytes > bytesEach_) throw XqsdrError("commit: too many bytes", XQ_ERR_BAD_LENGTH);
    submit(buf.index, bytes);
}

void BulkRing::giveBack(const Buffer &buf)
{
    if (isIn_ || buf.index < 0) return;
    std::lock_guard<std::mutex> lk(m_);
    ready_.push_back(buf.index);
    cv_.notify_all();
}

bool BulkRing::waitIdle(long timeoutUs)
{
    std::unique_lock<std::mutex> lk(m_);
    return cv_.wait_for(lk, std::chrono::microseconds(timeoutUs), [&] { return inFlight_ == 0; });
}

}  // namespace xqsdr
