// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// xqsdr USB transport (libusb-1.0): vendor requests (PROTOCOL.md 7),
// bulk stream rings (PROTOCOL.md 3, 5) and the event endpoint (12.3).
// No SoapySDR dependency.
#pragma once

#include <atomic>
#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <deque>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#include "xqsdr_protocol.h"

struct libusb_context;
struct libusb_device_handle;
struct libusb_transfer;

namespace xqsdr {

// Error from the device (XQ_ERR_* code) or from libusb (code < 0 is the
// libusb error, code > 0 is the XQ_ERR code).
class XqsdrError : public std::runtime_error {
public:
    XqsdrError(const std::string &what, int code) : std::runtime_error(what), code_(code) {}
    int code() const { return code_; }

private:
    int code_;
};

const char *errorName(int xqErr);

struct DeviceId {
    std::string serial;
    std::string product;
    uint16_t vid = 0, pid = 0;
    uint8_t bus = 0, address = 0;
};

struct FlashInfo {
    uint8_t jedec[3]{};
    uint64_t unique_id = 0;
};

// One stream ring. RX: transfers are always submitted; a completed buffer
// is given to the user (acquire) and submitted again at release. TX: the
// user takes a free buffer (acquire), fills it and submits it (commit).
class BulkRing {
public:
    struct Buffer {
        int index = -1;
        uint8_t *data = nullptr;
        size_t length = 0;   // RX: bytes received; TX: capacity
        int status = 0;      // libusb transfer status of the completed transfer
    };

    BulkRing(libusb_device_handle *h, unsigned char ep, size_t nTransfers, size_t bytesEach);
    ~BulkRing();
    BulkRing(const BulkRing &) = delete;
    BulkRing &operator=(const BulkRing &) = delete;

    void start();                                 // RX: submit all
    void stop();                                  // cancel all, wait until idle
    bool acquire(Buffer &buf, long timeoutUs);    // false on time-out
    void release(const Buffer &buf);              // RX: submit again
    void commit(const Buffer &buf, size_t bytes); // TX: submit
    void giveBack(const Buffer &buf);             // TX: return an unused buffer, no transfer
    bool waitIdle(long timeoutUs);                // TX: all buffers back
    size_t bytesEach() const { return bytesEach_; }
    size_t count() const { return xfers_.size(); }
    unsigned long long errors() const { return errors_.load(); }

private:
    static void callback(libusb_transfer *t);
    void submit(int index, size_t bytes);

    libusb_device_handle *h_;
    unsigned char ep_;
    bool isIn_;
    size_t bytesEach_;
    std::vector<libusb_transfer *> xfers_;
    std::vector<std::vector<uint8_t>> mem_;
    std::vector<int> lastStatus_;
    std::mutex m_;
    std::condition_variable cv_;
    std::deque<int> ready_;   // RX: completed; TX: free
    size_t inFlight_ = 0;
    bool running_ = false;
    std::atomic<unsigned long long> errors_{0};
};

class XqsdrUsb {
public:
    static std::vector<DeviceId> list(uint16_t vid = XQ_USB_VID, uint16_t pid = XQ_USB_PID);

    // serial empty: the first device with vid/pid.
    XqsdrUsb(const std::string &serial, uint16_t vid = XQ_USB_VID, uint16_t pid = XQ_USB_PID);
    ~XqsdrUsb();
    XqsdrUsb(const XqsdrUsb &) = delete;
    XqsdrUsb &operator=(const XqsdrUsb &) = delete;

    int usbSpeed() const { return speed_; }      // 1 Full, 2 High, 3 Super (PROTOCOL.md 7.2)
    const std::string &serial() const { return serial_; }

    // ---- vendor requests (PROTOCOL.md 7.1)
    xq_info_t getInfo();
    xq_status_t getStatus();
    void clearErrors();
    void reset(uint16_t what);                    // XQ_RESET_*
    uint32_t regRead(uint16_t addr);
    void regWrite(uint16_t addr, uint32_t value);
    void regList(const std::vector<xq_record_t> &records);   // split in blocks of XQ_REGLIST_MAX
    std::vector<uint32_t> regReadBlock(uint16_t first, size_t n);
    void streamStart(uint16_t mask);              // XQ_STREAM_*
    void streamStop(uint16_t mask);
    void pttArm(bool arm, uint16_t timeoutMs);
    xq_status_t heartbeat(uint16_t seq);
    void ptt(bool on);
    void fpgaLoadBegin(uint32_t length, uint32_t crc32);
    void fpgaLoadData(const uint8_t *data, size_t n);        // split in 4096-byte requests
    int fpgaLoadEnd();                                       // XQ_ERR code
    void fpgaBootSlot(int slot);
    void flashRead(uint32_t addr, uint8_t *data, size_t n);
    void flashWrite(uint32_t addr, const uint8_t *data, size_t n);
    void flashErase(uint32_t addr);                          // one 4 KB sector
    void flashUnlock(uint16_t regionMask);
    FlashInfo flashInfo();
    std::vector<uint8_t> i2cRead(uint8_t addr7, uint8_t reg, size_t n);
    void i2cWrite(uint8_t addr7, uint8_t reg, const std::vector<uint8_t> &data);

    // ---- streams (16384-byte packets; bytesEach must be a multiple)
    BulkRing &startRx(size_t nTransfers, size_t bytesEach);
    void stopRx();
    BulkRing &startTx(size_t nTransfers, size_t bytesEach);
    void stopTx();

    // ---- events (interrupt endpoint)
    bool popEvent(xq_event_t &ev, long timeoutUs);

private:
    int control(uint8_t reqType, uint8_t req, uint16_t value, uint16_t index,
                uint8_t *data, uint16_t length, unsigned timeoutMs = 1000);
    void controlOut(uint8_t req, uint16_t value, uint16_t index,
                    const void *data = nullptr, uint16_t length = 0, unsigned timeoutMs = 1000);
    void controlIn(uint8_t req, uint16_t value, uint16_t index, void *data, uint16_t length,
                   unsigned timeoutMs = 1000);
    [[noreturn]] void raise(uint8_t req, int rc);
    void eventLoop();
    static void eventCallback(libusb_transfer *t);

    libusb_context *ctx_ = nullptr;
    libusb_device_handle *h_ = nullptr;
    std::string serial_;
    int speed_ = 0;
    std::mutex ctrlMutex_;

    std::unique_ptr<BulkRing> rx_, tx_;

    libusb_transfer *evXfer_ = nullptr;
    uint8_t evBuf_[64]{};
    std::atomic<bool> evActive_{false};
    std::mutex evMutex_;
    std::condition_variable evCv_;
    std::deque<xq_event_t> events_;

    std::atomic<bool> running_{false};
    std::thread thread_;
};

}  // namespace xqsdr
