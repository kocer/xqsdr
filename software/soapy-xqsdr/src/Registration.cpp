// SPDX-FileCopyrightText: 2026 kocer
// SPDX-License-Identifier: GPL-3.0-only
//
// SoapySDR registration of the "xqsdr" driver.
// Device arguments: driver=xqsdr, serial=<16 hex characters>,
// pid=<USB product ID> (default XQ_USB_PID, the pid.codes test PID; set it
// when the project has its own PID), vid=<USB vendor ID>.
#include <SoapySDR/Logger.hpp>
#include <SoapySDR/Registry.hpp>

#include <cstdlib>

#include "XqsdrDevice.hpp"

using namespace xqsdr;

static uint16_t argId(const SoapySDR::Kwargs &args, const char *key, uint16_t dflt)
{
    auto it = args.find(key);
    if (it == args.end() || it->second.empty()) return dflt;
    return static_cast<uint16_t>(std::strtoul(it->second.c_str(), nullptr, 0));
}

static SoapySDR::KwargsList findXqsdr(const SoapySDR::Kwargs &args)
{
    SoapySDR::KwargsList out;
    auto d = args.find("driver");
    if (d != args.end() && d->second != "xqsdr") return out;
    const uint16_t vid = argId(args, "vid", XQ_USB_VID);
    const uint16_t pid = argId(args, "pid", XQ_USB_PID);
    auto s = args.find("serial");
    for (const auto &id : XqsdrUsb::list(vid, pid)) {
        if (s != args.end() && !s->second.empty() && s->second != id.serial) continue;
        SoapySDR::Kwargs k;
        k["driver"] = "xqsdr";
        k["serial"] = id.serial;
        k["label"] = "xqsdr " + (id.serial.empty() ? std::string("(no access)") : id.serial);
        if (vid != XQ_USB_VID) k["vid"] = std::to_string(vid);
        if (pid != XQ_USB_PID) k["pid"] = std::to_string(pid);
        out.push_back(k);
    }
    return out;
}

static SoapySDR::Device *makeXqsdr(const SoapySDR::Kwargs &args)
{
    return new XqsdrDevice(args);
}

static SoapySDR::Registry registerXqsdr("xqsdr", &findXqsdr, &makeXqsdr, SOAPY_SDR_ABI_VERSION);
