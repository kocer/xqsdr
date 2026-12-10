#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""xqsdr register and maintenance tool (pyusb), PROTOCOL.md 7 and 8.

The constants come from software/include/xqsdr_protocol.h (the #define
lines), so this tool and the C/C++ code use the same numbers.

Examples:
    xqsdr_reg.py info
    xqsdr_reg.py status
    xqsdr_reg.py list
    xqsdr_reg.py read SYS_ID
    xqsdr_reg.py read 0x0010 4
    xqsdr_reg.py write sys_scratch 0x12345678
    xqsdr_reg.py dump
    xqsdr_reg.py heartbeat
    xqsdr_reg.py flash-info
    xqsdr_reg.py flash-read 0x100000 256 slot0.bin
    xqsdr_reg.py fpga-load top.bit
    xqsdr_reg.py slot-write 1 top.bit
    xqsdr_reg.py --dry-run write SYS_SCRATCH 1     (print the transfers, no device)

Options --vid, --pid (default: the pid.codes test PID of the header; the
project must request its own PID), --serial.
"""
import argparse
import os
import re
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
HEADER = os.path.join(HERE, "..", "include", "xqsdr_protocol.h")

_DEFINE = re.compile(r"^\s*#define\s+(XQ_[A-Z0-9_]+)\s+(0x[0-9A-Fa-f]+|\d+)\b")


def parse_header(path=HEADER):
    """Return {name: int} for every '#define XQ_NAME <integer>' line."""
    out = {}
    with open(path) as f:
        for line in f:
            m = _DEFINE.match(line)
            if m:
                out[m.group(1)] = int(m.group(2), 0)
    return out


C = parse_header()

INFO_FMT = "<HHIIIIBBHIII16sB11s"
STATUS_FMT = "<IIIHBBIIII"
assert struct.calcsize(INFO_FMT) == C["XQ_INFO_BYTES"]
assert struct.calcsize(STATUS_FMT) == C["XQ_STATUS_BYTES"]

# Registers with a side effect at read (FIFO pop, latch) or write only:
# "dump" does not read them.
DUMP_SKIP = {"SYS_RESET", "TIME_CTRL", "PTT_ARM", "PTT_HEARTBEAT", "GPS_RX", "GPS_TX",
             "PA_TX", "PA_RX", "LO1_WRITE", "LO2_WRITE", "TIME_NOW_LO", "TIME_NOW_HI",
             "PPS_TIME_LO", "PPS_TIME_HI"}


def register_map(c=C):
    """{name without XQ_REG_: address}. The LO blocks are expanded
    (LO1_CTRL, LO2_STATUS, ...); the offsets and bases are not registers."""
    regs = {}
    offs = {}
    for k, v in c.items():
        if not k.startswith("XQ_REG_"):
            continue
        n = k[len("XQ_REG_"):]
        if n.endswith("_BASE"):
            continue
        if n.startswith("LO_"):
            offs[n[3:]] = v
            continue
        regs[n] = v
    for lo in (1, 2):
        base = c["XQ_REG_LO%d_BASE" % lo]
        for off_name, off in offs.items():
            regs["LO%d_%s" % (lo, off_name)] = base + off
    return dict(sorted(regs.items(), key=lambda kv: kv[1]))


REGS = register_map()
REQ_NAMES = {v: k[len("XQ_REQ_"):] for k, v in C.items() if k.startswith("XQ_REQ_")}
ERR_NAMES = {v: k for k, v in C.items() if k.startswith("XQ_ERR_")}


def reg_address(name_or_addr, regs=REGS):
    """Register name (with or without XQ_REG_, any case) or a number."""
    s = str(name_or_addr).strip()
    try:
        return int(s, 0)
    except ValueError:
        pass
    n = s.upper()
    if n.startswith("XQ_REG_"):
        n = n[len("XQ_REG_"):]
    if n not in regs:
        raise KeyError("unknown register %r (use 'list')" % s)
    return regs[n]


def reg_name(addr, regs=REGS):
    for k, v in regs.items():
        if v == addr:
            return k
    return "0x%04x" % addr


def decode_info(b):
    f = struct.unpack(INFO_FMT, bytes(b))
    return {
        "protocol_version": "%d.%d" % (f[0] >> 8, f[0] & 0xFF),
        "fw_version": "%d.%d.%d" % (f[1] >> 12, (f[1] >> 8) & 0xF, f[1] & 0xFF),
        "fw_build": "%08x" % f[2],
        "fpga_id": "0x%08x" % f[3],
        "fpga_configured": f[3] == C["XQ_SYS_ID_VALUE"],
        "fpga_version": "%d.%d.%d" % (f[4] >> 24, (f[4] >> 16) & 0xFF, f[4] & 0xFFFF),
        "fpga_build": "%08x" % f[5],
        "usb_speed": {1: "Full", 2: "High", 3: "Super"}.get(f[6], "unknown"),
        "fpga_source": {0: "none", 1: "flash slot 0", 2: "flash slot 1", 3: "host"}.get(f[7], "?"),
        "pkt_bytes": f[8],
        "fpga_caps": "0x%08x" % f[9],
        "decim_caps": "0x%08x" % f[10],
        "interp_caps": "0x%08x" % f[11],
        "serial": f[12].split(b"\0")[0].decode("ascii", "replace"),
        "hw_rev": "unknown" if f[13] == 0xFF else f[13],
    }


FX3_FLAG_NAMES = [(C[k], k[len("XQ_FX3F_"):].lower()) for k in sorted(C) if k.startswith("XQ_FX3F_")]


def decode_status(b):
    f = struct.unpack(STATUS_FMT, bytes(b))
    return {
        "fx3_flags": "0x%08x %s" % (f[0], " ".join(n for bit, n in FX3_FLAG_NAMES if f[0] & bit)),
        "fpga_status": "0x%08x" % f[1],
        "fpga_error": "0x%08x" % f[2],
        "last_error": ERR_NAMES.get(f[3], str(f[3])),
        "last_request": "0x%02x %s" % (f[4], REQ_NAMES.get(f[4], "")),
        "last_ptt_reason": f[5],
        "ptt_status": "0x%08x" % f[6],
        "heartbeat_age_ms": "none" if f[7] == 0xFFFFFFFF else f[7],
        "uptime_ms": f[8],
        "events_lost": f[9],
    }


def slot_header(bitstream, sys_version=0, sys_build=0):
    """256-byte FPGA slot header, PROTOCOL.md 11.1."""
    h = struct.pack("<IIIIII", C["XQ_FLASH_SLOT_MAGIC"], 1, len(bitstream),
                    zlib.crc32(bitstream) & 0xFFFFFFFF, sys_version, sys_build)
    return h + b"\xff" * (C["XQ_FLASH_SLOT_HDR_BYTES"] - len(h))


class XqError(Exception):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.code = code


class Device:
    """Vendor requests on EP0. dry_run: print the transfers, IN data = zeros."""

    def __init__(self, vid=None, pid=None, serial=None, dry_run=False, out=None):
        self.dry = dry_run
        self.out = out if out is not None else sys.stdout
        self.dev = None
        if dry_run:
            return
        try:
            import usb.core  # noqa: lazy import, so --help and --dry-run need no pyusb
        except ImportError:
            raise XqError("pyusb is not installed (python3 -m pip install pyusb)")
        vid = C["XQ_USB_VID"] if vid is None else vid
        pid = C["XQ_USB_PID"] if pid is None else pid
        match = None
        if serial:
            match = lambda d: _serial(d) == serial  # noqa: E731
        self.dev = usb.core.find(idVendor=vid, idProduct=pid, custom_match=match)
        if self.dev is None:
            raise XqError("no xqsdr %04x:%04x%s" % (vid, pid, " serial " + serial if serial else ""))

    def _log(self, direction, req, value, index, data):
        name = REQ_NAMES.get(req, "?")
        d = ""
        if direction == "OUT" and data:
            d = " data=" + bytes(data[:32]).hex() + ("..." if len(data) > 32 else "")
        if direction == "IN":
            d = " wLength=%d" % data
        print("%s req=0x%02x %-16s wValue=0x%04x wIndex=0x%04x%s"
              % (direction, req, name, value, index, d), file=self.out)

    def _err(self, req, e):
        if getattr(e, "errno", None) == 32 and req != C["XQ_REQ_GET_STATUS"]:   # STALL
            try:
                st = self.status()
                raise XqError("request 0x%02x %s refused: %s"
                              % (req, REQ_NAMES.get(req, ""), st["last_error"]))
            except XqError:
                raise
            except Exception:
                pass
        raise XqError("request 0x%02x %s: %s" % (req, REQ_NAMES.get(req, ""), e))

    def ctrl_out(self, req, value=0, index=0, data=b"", timeout=2000):
        if self.dry:
            self._log("OUT", req, value, index, data)
            return
        try:
            self.dev.ctrl_transfer(C["XQ_RT_OUT"], req, value, index, data, timeout)
        except Exception as e:  # usb.core.USBError
            self._err(req, e)

    def ctrl_in(self, req, value=0, index=0, length=0, timeout=2000):
        if self.dry:
            self._log("IN", req, value, index, length)
            return bytes(length)
        try:
            b = bytes(self.dev.ctrl_transfer(C["XQ_RT_IN"], req, value, index, length, timeout))
        except Exception as e:
            self._err(req, e)
        if len(b) != length:
            raise XqError("request 0x%02x: %d of %d bytes" % (req, len(b), length))
        return b

    # ---- requests
    def info(self):
        return decode_info(self.ctrl_in(C["XQ_REQ_GET_INFO"], length=C["XQ_INFO_BYTES"]))

    def status(self):
        return decode_status(self.ctrl_in(C["XQ_REQ_GET_STATUS"], length=C["XQ_STATUS_BYTES"]))

    def heartbeat(self, seq=0):
        return decode_status(self.ctrl_in(C["XQ_REQ_HEARTBEAT"], seq & 0xFFFF,
                                          length=C["XQ_STATUS_BYTES"]))

    def read(self, addr, count=1):
        if count == 1:
            return [struct.unpack("<I", self.ctrl_in(C["XQ_REQ_REG_READ"], 0, addr, 4))[0]]
        out = []
        for i in range(0, count, C["XQ_REGLIST_MAX"]):
            n = min(C["XQ_REGLIST_MAX"], count - i)
            b = self.ctrl_in(C["XQ_REQ_REG_READ_BLOCK"], 0, addr + i, 4 * n)
            out += list(struct.unpack("<%dI" % n, b))
        return out

    def write(self, addr, value):
        self.ctrl_out(C["XQ_REQ_REG_WRITE"], 0, addr, struct.pack("<I", value & 0xFFFFFFFF))

    def flash_info(self):
        b = self.ctrl_in(C["XQ_REQ_FLASH_INFO"], length=16)
        return {"jedec": b[0:3].hex(), "unique_id": b[8:16].hex()}

    def flash_read(self, addr, length):
        out = bytearray()
        step = C["XQ_EP0_DATA_MAX"]
        for a in range(addr, addr + length, step):
            n = min(step, addr + length - a)
            out += self.ctrl_in(C["XQ_REQ_FLASH_READ"], a & 0xFFFF, (a >> 16) & 0xFF, n)
        return bytes(out)

    def flash_write(self, addr, data):
        step = C["XQ_EP0_DATA_MAX"]
        for i in range(0, len(data), step):
            a = addr + i
            self.ctrl_out(C["XQ_REQ_FLASH_WRITE"], a & 0xFFFF, (a >> 16) & 0xFF,
                          data[i:i + step], timeout=3000)

    def flash_erase(self, addr, length):
        for a in range(addr & ~0xFFF, addr + length, 0x1000):
            self.ctrl_out(C["XQ_REQ_FLASH_ERASE"], a & 0xFFFF, (a >> 16) & 0xFF, timeout=3000)

    def flash_unlock(self, mask):
        self.ctrl_out(C["XQ_REQ_FLASH_UNLOCK"], C["XQ_FLASH_UNLOCK_KEY"], mask)

    def fpga_load(self, bitstream):
        crc = zlib.crc32(bitstream) & 0xFFFFFFFF
        self.ctrl_out(C["XQ_REQ_FPGA_LOAD_BEGIN"], data=struct.pack("<II", len(bitstream), crc))
        step = C["XQ_EP0_DATA_MAX"]
        for i in range(0, len(bitstream), step):
            self.ctrl_out(C["XQ_REQ_FPGA_LOAD_DATA"], data=bitstream[i:i + step])
        code = struct.unpack("<I", self.ctrl_in(C["XQ_REQ_FPGA_LOAD_END"], length=4,
                                                timeout=3000))[0]
        return ERR_NAMES.get(code, str(code))


def _serial(d):
    try:
        import usb.util
        return usb.util.get_string(d, d.iSerialNumber)
    except Exception:
        return None


def _int(s):
    return int(s, 0)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--vid", type=_int, default=None)
    ap.add_argument("--pid", type=_int, default=None)
    ap.add_argument("--serial", default=None)
    ap.add_argument("--dry-run", action="store_true", help="print the control transfers only")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("info")
    sub.add_parser("status")
    sub.add_parser("list", help="list the register names")
    p = sub.add_parser("read")
    p.add_argument("reg")
    p.add_argument("count", nargs="?", type=_int, default=1)
    p = sub.add_parser("write")
    p.add_argument("reg")
    p.add_argument("value", type=_int)
    sub.add_parser("dump", help="read all registers without read side effects")
    sub.add_parser("heartbeat")
    sub.add_parser("flash-info")
    p = sub.add_parser("flash-read")
    p.add_argument("addr", type=_int)
    p.add_argument("length", type=_int)
    p.add_argument("file")
    p = sub.add_parser("fpga-load", help="load a bitstream into the FPGA (not into flash)")
    p.add_argument("file")
    p = sub.add_parser("slot-write", help="write a bitstream into a flash slot (11.1)")
    p.add_argument("slot", type=int, choices=(0, 1))
    p.add_argument("file")
    p.add_argument("--unlock", action="store_true", help="needed for slot 0 (golden)")
    p.add_argument("--allow-large", action="store_true",
                   help="permit a bitstream above the FX3 RAM copy limit (PROTOCOL.md 11.2)")
    p.add_argument("--sys-version", type=_int, default=0)
    p.add_argument("--sys-build", type=_int, default=0)
    a = ap.parse_args(argv)

    if a.cmd == "list":
        for n, v in REGS.items():
            print("0x%04x  %s" % (v, n))
        return 0

    try:
        dev = Device(a.vid, a.pid, a.serial, a.dry_run)
        if a.cmd == "info":
            for k, v in dev.info().items():
                print("%-17s %s" % (k, v))
        elif a.cmd in ("status", "heartbeat"):
            st = dev.status() if a.cmd == "status" else dev.heartbeat()
            for k, v in st.items():
                print("%-17s %s" % (k, v))
        elif a.cmd == "read":
            addr = reg_address(a.reg)
            for i, v in enumerate(dev.read(addr, a.count)):
                print("0x%04x %-20s 0x%08x" % (addr + i, reg_name(addr + i), v))
        elif a.cmd == "write":
            dev.write(reg_address(a.reg), a.value)
        elif a.cmd == "dump":
            for n, addr in REGS.items():
                if n in DUMP_SKIP:
                    continue
                print("0x%04x %-20s 0x%08x" % (addr, n, dev.read(addr)[0]))
        elif a.cmd == "flash-info":
            for k, v in dev.flash_info().items():
                print("%-10s %s" % (k, v))
        elif a.cmd == "flash-read":
            data = dev.flash_read(a.addr, a.length)
            with open(a.file, "wb") as f:
                f.write(data)
        elif a.cmd == "fpga-load":
            with open(a.file, "rb") as f:
                bit = f.read()
            res = dev.fpga_load(bit)
            print("FPGA_LOAD_END:", res)
            return 0 if res == "XQ_ERR_OK" or a.dry_run else 1
        elif a.cmd == "slot-write":
            with open(a.file, "rb") as f:
                bit = f.read()
            room = C["XQ_FLASH_FPGA_SLOT_SIZE"] - C["XQ_FLASH_SLOT_HDR_BYTES"]
            if len(bit) > room:
                raise XqError("bitstream %d bytes, slot holds %d" % (len(bit), room))
            if len(bit) > C["XQ_FLASH_SLOT_RAM_MAX"] and not a.allow_large:
                raise XqError("bitstream %d bytes is above %d (FX3 RAM copy, PROTOCOL.md 11.2): "
                              "build it with ecppack --compress, or add --allow-large"
                              % (len(bit), C["XQ_FLASH_SLOT_RAM_MAX"]))
            if a.slot == 0 and not a.unlock:
                raise XqError("slot 0 is the golden slot: add --unlock")
            base = C["XQ_FLASH_FPGA_SLOT0"] if a.slot == 0 else C["XQ_FLASH_FPGA_SLOT1"]
            image = slot_header(bit, a.sys_version, a.sys_build) + bit
            if a.slot == 0:
                dev.flash_unlock(C["XQ_FLASH_REGION_SLOT0"])
            dev.flash_erase(base, len(image))
            dev.flash_write(base, image)
            if not a.dry_run:
                back = dev.flash_read(base, len(image))
                if back != image:
                    raise XqError("read-back differs from the written image")
                print("slot %d: %d bytes written and verified" % (a.slot, len(image)))
    except (XqError, KeyError) as e:
        print("error:", e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
