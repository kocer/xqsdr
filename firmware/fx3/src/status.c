/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 * With the additional permission (GPL-3.0 section 7) for the FX3 SDK in COPYRIGHT.
 *
 * GET_INFO (64 bytes) and status (32 bytes), PROTOCOL.md 7.2. Little
 * endian on the FX3 (ARM926EJ-S), so the packed structures of
 * xqsdr_protocol.h are the wire format.
 */
#include "status.h"
#include "fpga_cmd.h"
#include "flash.h"
#include "ptt.h"
#include "events.h"

static uint8_t usb_speed_code(void)
{
    switch (CyU3PUsbGetSpeed()) {
    case CY_U3P_SUPER_SPEED: return 3;
    case CY_U3P_HIGH_SPEED:  return 2;
    case CY_U3P_FULL_SPEED:  return 1;
    default:                 return 0;
    }
}

void status_fill_info(xq_info_t *info)
{
    uint32_t sys[4] = { 0, 0, 0, 0 };
    uint32_t caps[2] = { 0, 0 };
    uint8_t devinfo[16];
    uint32_t i;

    CyU3PMemSet((uint8_t *)info, 0, sizeof(*info));
    info->protocol_version = XQ_PROTOCOL_VERSION;
    info->fw_version = XQFW_VERSION;
    info->fw_build = XQFW_BUILD;
    info->usb_speed = usb_speed_code();
    info->fpga_source = xq.fpga_source;
    info->pkt_bytes = XQ_PKT_BYTES;
    for (i = 0; i < sizeof(info->serial); i++)
        info->serial[i] = xq.serial[i];

    if (xq.fpga_done && !xq.loading) {
        if (fpga_reg_read_block(XQ_REG_SYS_ID, 4, sys) == XQ_ERR_OK) {
            info->fpga_id = sys[0];
            info->fpga_version = sys[1];
            info->fpga_build = sys[2];
            info->fpga_caps = sys[3];
        }
        if (fpga_reg_read_block(XQ_REG_DECIM_CAPS, 2, caps) == XQ_ERR_OK) {
            info->decim_caps = caps[0];
            info->interp_caps = caps[1];
        }
    }

    /* Device information sector: byte 0 = hardware revision (format of
     * the sector: open item, README 8). */
    info->hw_rev = 0xFF;
    if (xq.flash_ok && !xq.loading &&
        flash_read(XQ_FLASH_DEVINFO, devinfo, sizeof(devinfo)) == XQ_ERR_OK)
        info->hw_rev = devinfo[0];
}

void status_fill(xq_status_t *st)
{
    xq_record_t r[3] = {
        { XQ_REG_SYS_STATUS, XQ_OP_READ, 0 },
        { XQ_REG_SYS_ERROR,  XQ_OP_READ, 0 },
        { XQ_REG_PTT_STATUS, XQ_OP_READ, 0 },
    };
    uint32_t v[3] = { 0, 0, 0 };
    CyBool_t permit = CyFalse;
    uint32_t f = 0;

    CyU3PMemSet((uint8_t *)st, 0, sizeof(*st));
    CyU3PGpioGetValue(XQ_GPIO_TX_PERMIT, &permit);

    if (xq.fpga_done)          f |= XQ_FX3F_FPGA_DONE;
    if (xq.gpif_running)       f |= XQ_FX3F_GPIF_RUN;
    if (xq.rx_streaming)       f |= XQ_FX3F_RX_STREAM;
    if (xq.tx_streaming)       f |= XQ_FX3F_TX_STREAM;
    if (ptt_armed())           f |= XQ_FX3F_ARMED;
    if (permit)                f |= XQ_FX3F_TX_PERMIT;
    if (ptt_requested())       f |= XQ_FX3F_PTT_REQ;
    if (usb_speed_code() == 3) f |= XQ_FX3F_SUPERSPEED;
    if (xq.flash_ok)           f |= XQ_FX3F_FLASH_OK;
    st->fx3_flags = f;

    if (xq.fpga_done && !xq.loading &&
        fpga_cmd_exec(r, 3, v, 3, NULL) == XQ_ERR_OK) {
        st->fpga_status = v[0];
        st->fpga_error = v[1];
        st->ptt_status = v[2];
    }
    st->last_error = xq.last_error;
    st->last_request = xq.last_request;
    st->last_ptt_reason = ptt_last_reason();
    st->heartbeat_age_ms = ptt_heartbeat_age_ms();
    st->uptime_ms = CyU3PGetTime();
    st->events_lost = events_lost();
}
