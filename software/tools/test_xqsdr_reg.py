# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
"""Tests of xqsdr_reg.py without a device: header parsing, register names,
structure decoding, dry-run transfers."""
import io
import os
import struct
import sys
import zlib

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xqsdr_reg as xr  # noqa: E402

C = xr.C


def test_header_values():
    assert C["XQ_USB_VID"] == 0x1209
    assert C["XQ_PKT_BYTES"] == 16384
    assert C["XQ_PKT_HDR_BYTES"] + C["XQ_PKT_PAYLOAD_BYTES"] == C["XQ_PKT_BYTES"]
    assert C["XQ_REQ_REG_WRITE"] == 0x11
    assert C["XQ_SYS_ID_VALUE"] == 0x58515344
    assert C["XQ_FLASH_SLOT_MAGIC"] == struct.unpack("<I", b"XQBS")[0]


def test_struct_sizes():
    assert struct.calcsize(xr.INFO_FMT) == 64
    assert struct.calcsize(xr.STATUS_FMT) == 32


def test_register_names():
    assert xr.reg_address("SYS_ID") == 0x0000
    assert xr.reg_address("xq_reg_sys_scratch") == 0x0004
    assert xr.reg_address("Ptt_Status") == 0x0083
    assert xr.reg_address("0x0042") == 0x42
    assert xr.reg_address("LO1_WRITE") == 0x0062
    assert xr.reg_address("LO2_STATUS") == 0x0071
    assert "LO_CTRL" not in xr.REGS and "LO1_BASE" not in xr.REGS
    with pytest.raises(KeyError):
        xr.reg_address("NO_SUCH_REGISTER")
    assert xr.reg_name(0x0083) == "PTT_STATUS"
    # every address is unique
    assert len(set(xr.REGS.values())) == len(xr.REGS)


def test_decode_info():
    b = struct.pack(xr.INFO_FMT, 0x0100, 0x0105, 0xdeadbeef, C["XQ_SYS_ID_VALUE"],
                    0x01020003, 0x12345678, 3, 2, 16384, 0x7F, 0x7FE, 0xFF8,
                    b"0123456789ABCDEF", 0xFF, b"\0" * 11)
    d = xr.decode_info(b)
    assert d["protocol_version"] == "1.0"
    assert d["fw_version"] == "0.1.5"
    assert d["fpga_configured"] is True
    assert d["fpga_version"] == "1.2.3"
    assert d["usb_speed"] == "Super"
    assert d["fpga_source"] == "flash slot 1"
    assert d["serial"] == "0123456789ABCDEF"
    assert d["hw_rev"] == "unknown"


def test_decode_status():
    flags = C["XQ_FX3F_FPGA_DONE"] | C["XQ_FX3F_ARMED"]
    b = struct.pack(xr.STATUS_FMT, flags, 0x21, 0x4, C["XQ_ERR_PTT_REFUSED"],
                    C["XQ_REQ_PTT"], C["XQ_PTTR_NO_DC"], 0x1, 0xFFFFFFFF, 1234, 0)
    d = xr.decode_status(b)
    assert "fpga_done" in d["fx3_flags"] and "armed" in d["fx3_flags"]
    assert d["last_error"] == "XQ_ERR_PTT_REFUSED"
    assert "PTT" in d["last_request"]
    assert d["last_ptt_reason"] == C["XQ_PTTR_NO_DC"]
    assert d["heartbeat_age_ms"] == "none"


def test_slot_header():
    bit = bytes(range(256)) * 10
    h = xr.slot_header(bit, 0x01000000, 0xabcdef01)
    assert len(h) == 256
    magic, ver, length, crc, sv, sb = struct.unpack("<IIIIII", h[:24])
    assert (magic, ver, length) == (C["XQ_FLASH_SLOT_MAGIC"], 1, len(bit))
    assert crc == zlib.crc32(bit) & 0xFFFFFFFF
    assert (sv, sb) == (0x01000000, 0xabcdef01)
    assert h[24:] == b"\xff" * 232


def _dry(*args):
    buf = io.StringIO()
    old = sys.stdout
    sys.stdout = buf
    try:
        rc = xr.main(["--dry-run", *args])
    finally:
        sys.stdout = old
    return rc, buf.getvalue()


def test_dry_run_write():
    rc, out = _dry("write", "sys_scratch", "0x12345678")
    assert rc == 0
    assert "OUT req=0x11 REG_WRITE" in out
    assert "wIndex=0x0004" in out
    assert "data=78563412" in out


def test_dry_run_read_block():
    rc, out = _dry("read", "TIME_NOW_LO", "70")
    assert rc == 0
    lines = [l for l in out.splitlines() if l.startswith("IN ")]
    assert len(lines) == 2                      # 64 + 6 registers
    assert "REG_READ_BLOCK" in lines[0] and "wLength=256" in lines[0]
    assert "wIndex=0x0050" in lines[1] and "wLength=24" in lines[1]


def test_dry_run_slot_write(tmp_path):
    f = tmp_path / "top.bit"
    f.write_bytes(b"\xaa" * 5000)
    rc, out = _dry("slot-write", "0", str(f))
    assert rc == 1                              # slot 0 needs --unlock
    rc, out = _dry("slot-write", "0", "--unlock", str(f))
    assert rc == 0
    assert "FLASH_UNLOCK" in out and "wValue=0x5afe" in out
    erases = [l for l in out.splitlines() if "FLASH_ERASE" in l]
    assert len(erases) == 2                     # 5256 bytes: two 4 KB sectors
    assert "wIndex=0x0010" in erases[0]         # 0x100000
    writes = [l for l in out.splitlines() if "FLASH_WRITE" in l]
    assert len(writes) == 2


def test_dry_run_fpga_load(tmp_path):
    f = tmp_path / "top.bit"
    f.write_bytes(b"\x55" * 9000)
    rc, out = _dry("fpga-load", str(f))
    assert rc == 0
    assert "FPGA_LOAD_BEGIN" in out
    assert len([l for l in out.splitlines() if "FPGA_LOAD_DATA" in l]) == 3
    assert "FPGA_LOAD_END" in out


def test_list():
    rc, out = _dry("list")
    assert rc == 0 and "SYS_ID" in out and "LO2_WRITE" in out
