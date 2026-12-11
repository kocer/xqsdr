/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * xqsdr USB protocol constants (PROTOCOL.md, protocol version 1.0).
 * Shared by the FX3 firmware (C, arm-none-eabi) and the host software
 * (C++). Plain C99, no includes other than stdint.h.
 *
 * The FPGA register map (XQ_REG_*) is a proposal (PROTOCOL.md 8). When the
 * register file in gateware/rtl/ exists, it is correct: update this file
 * and PROTOCOL.md to agree with it.
 *
 * software/tools/xqsdr_reg.py reads the #define lines of this file. Keep
 * one define per line, values as plain integer literals.
 */
#ifndef XQSDR_PROTOCOL_H
#define XQSDR_PROTOCOL_H

#include <stdint.h>

/* ---------------------------------------------------------------- USB */
#define XQ_PROTOCOL_VERSION         0x0100
#define XQ_USB_VID                  0x1209  /* pid.codes */
#define XQ_USB_PID                  0x0001  /* PLACEHOLDER: pid.codes test PID, request own PID */

#define XQ_EP_RX                    0x81    /* bulk IN, RX stream */
#define XQ_EP_TX                    0x01    /* bulk OUT, TX stream */
#define XQ_EP_EVENT                 0x82    /* interrupt IN, 16-byte events */

#define XQ_PKT_BYTES                16384
#define XQ_PKT_HDR_BYTES            16
#define XQ_PKT_PAYLOAD_BYTES        16368
#define XQ_PKT_MAGIC                0x5158
#define XQ_PKT_HDR_VERSION          1

#define XQ_FMT_CS16                 0
#define XQ_FMT_RAW16                1
#define XQ_FMT_RAW14P               2

#define XQ_PKTF_TS_VALID            0x01
#define XQ_PKTF_OVERFLOW            0x02
#define XQ_PKTF_PPS                 0x04
#define XQ_PKTF_ADC_OVR             0x08
#define XQ_PKTF_TX_LATE             0x10
#define XQ_PKTF_TIMED               0x20
#define XQ_PKTF_EOB                 0x40

#define XQ_TICK_HZ                  80000000
#define XQ_ADC_HZ                   80000000
#define XQ_DAC_HZ                   160000000

/* ---------------------------------------------------- vendor requests */
#define XQ_RT_OUT                   0x40
#define XQ_RT_IN                    0xC0

#define XQ_REQ_GET_INFO             0x01
#define XQ_REQ_GET_STATUS           0x02
#define XQ_REQ_CLEAR_ERRORS         0x03
#define XQ_REQ_RESET                0x04
#define XQ_REQ_REG_READ             0x10
#define XQ_REQ_REG_WRITE            0x11
#define XQ_REQ_REG_LIST             0x12
#define XQ_REQ_REG_READ_BLOCK       0x13
#define XQ_REQ_STREAM_START         0x20
#define XQ_REQ_STREAM_STOP          0x21
#define XQ_REQ_PTT_ARM              0x30
#define XQ_REQ_HEARTBEAT            0x31
#define XQ_REQ_PTT                  0x32
#define XQ_REQ_FPGA_LOAD_BEGIN      0x40
#define XQ_REQ_FPGA_LOAD_DATA       0x41
#define XQ_REQ_FPGA_LOAD_END        0x42
#define XQ_REQ_FPGA_BOOT_SLOT       0x43
#define XQ_REQ_FLASH_READ           0x50
#define XQ_REQ_FLASH_WRITE          0x51
#define XQ_REQ_FLASH_ERASE          0x52
#define XQ_REQ_FLASH_UNLOCK         0x53
#define XQ_REQ_FLASH_INFO           0x54
#define XQ_REQ_I2C_READ             0x60
#define XQ_REQ_I2C_WRITE            0x61
#define XQ_REQ_MS_OS20              0x7F    /* Microsoft OS 2.0 descriptor set (bMS_VendorCode) */

#define XQ_RESET_FPGA_LOGIC         1
#define XQ_RESET_FX3                2

#define XQ_STREAM_RX                0x0001
#define XQ_STREAM_TX                0x0002

#define XQ_PTT_ARM_KEY              0xA55A
#define XQ_PTT_HB_MIN_MS            100
#define XQ_PTT_HB_MAX_MS            1000
#define XQ_FLASH_UNLOCK_KEY         0x5AFE

#define XQ_INFO_BYTES               64
#define XQ_STATUS_BYTES             32
#define XQ_EVENT_BYTES              16
#define XQ_REGLIST_MAX             64
#define XQ_EP0_DATA_MAX             4096

/* status.fx3_flags */
#define XQ_FX3F_FPGA_DONE           0x0001
#define XQ_FX3F_GPIF_RUN            0x0002
#define XQ_FX3F_RX_STREAM           0x0004
#define XQ_FX3F_TX_STREAM           0x0008
#define XQ_FX3F_ARMED               0x0010
#define XQ_FX3F_TX_PERMIT           0x0020
#define XQ_FX3F_PTT_REQ             0x0040
#define XQ_FX3F_SUPERSPEED          0x0080
#define XQ_FX3F_FLASH_OK            0x0100

/* --------------------------------------------- command channel (4.2) */
#define XQ_CMD_MAGIC                0xC3A5
#define XQ_RSP_MAGIC                0xC3A6
#define XQ_CMD_MAX_RECORDS          126
#define XQ_OP_WRITE                 0
#define XQ_OP_READ                  1
#define XQ_OP_DELAY_US              2
#define XQ_OP_WAIT_SET              3

/* ------------------------------------------------ error codes (12.1) */
#define XQ_ERR_OK                   0
#define XQ_ERR_BAD_REQUEST          1
#define XQ_ERR_BAD_LENGTH           2
#define XQ_ERR_BAD_VALUE            3
#define XQ_ERR_FPGA_NOT_CONFIGURED  4
#define XQ_ERR_FPGA_TIMEOUT         5
#define XQ_ERR_FPGA_CMD             6
#define XQ_ERR_FPGA_CFG             7
#define XQ_ERR_CRC                  8
#define XQ_ERR_FLASH_PROTECTED      9
#define XQ_ERR_FLASH                10
#define XQ_ERR_BUSY                 11
#define XQ_ERR_PTT_REFUSED          12
#define XQ_ERR_DMA                  13
#define XQ_ERR_USB_SPEED            14
#define XQ_ERR_I2C                  15

/* ------------------------------------- PTT-off / refusal reasons (10.3) */
#define XQ_PTTR_NONE                0
#define XQ_PTTR_HOST                1
#define XQ_PTTR_HEARTBEAT           2
#define XQ_PTTR_USB                 3
#define XQ_PTTR_NOT_ARMED           4
#define XQ_PTTR_NO_DC               5
#define XQ_PTTR_INTERLOCK           6
#define XQ_PTTR_PA_FAULT            7
#define XQ_PTTR_TOT                 8
#define XQ_PTTR_LO2_UNLOCK          9
#define XQ_PTTR_NO_PERMIT           10
#define XQ_PTTR_PLAN                11
#define XQ_PTTR_DISARM              12
#define XQ_PTTR_FAULT               13

/* event types (12.3) */
#define XQ_EVT_PTT_OFF              1
#define XQ_EVT_ERROR                2
#define XQ_EVT_FPGA                 3
#define XQ_EVT_GPS                  4
#define XQ_EVT_PA                   5

/* ----------------------------------------------- flash layout (11.1) */
#define XQ_FLASH_FX3_IMAGE          0x000000
#define XQ_FLASH_FX3_IMAGE_SIZE     0x080000
#define XQ_FLASH_DEVINFO            0x080000
#define XQ_FLASH_CAL                0x081000
#define XQ_FLASH_FPGA_SLOT0         0x100000
#define XQ_FLASH_FPGA_SLOT1         0x200000
#define XQ_FLASH_FPGA_SLOT_SIZE     0x100000
#define XQ_FLASH_SLOT_HDR_BYTES     256
#define XQ_FLASH_SLOT_MAGIC         0x53425158  /* "XQBS" little endian */
#define XQ_FLASH_SLOT_RAM_MAX       196608      /* FX3 RAM copy limit of a flash bitstream (PROTOCOL.md 11.2) */
#define XQ_FLASH_REGION_FX3         0x0001
#define XQ_FLASH_REGION_DEVINFO     0x0002
#define XQ_FLASH_REGION_SLOT0       0x0004

/* ------------------------------------ FPGA register map (8, proposal) */
#define XQ_SYS_ID_VALUE             0x58515344  /* "XQSD" */

#define XQ_REG_SYS_ID               0x0000
#define XQ_REG_SYS_VERSION          0x0001
#define XQ_REG_SYS_BUILD            0x0002
#define XQ_REG_SYS_CAPS             0x0003
#define XQ_REG_SYS_SCRATCH          0x0004
#define XQ_REG_SYS_RESET            0x0005
#define XQ_REG_SYS_STATUS           0x0006
#define XQ_REG_SYS_ERROR            0x0007
#define XQ_REG_PWR_EN               0x0008
#define XQ_REG_LED                  0x0009
#define XQ_REG_TEMP                 0x000A
#define XQ_REG_CLK_XO_PPB           0x000B
#define XQ_REG_CLK_STATUS           0x000C
#define XQ_REG_DDC_DELAY            0x000D
#define XQ_REG_DUC_DELAY            0x000E

#define XQ_REG_TIME_NOW_LO          0x0010
#define XQ_REG_TIME_NOW_HI          0x0011
#define XQ_REG_TIME_SET_LO          0x0012
#define XQ_REG_TIME_SET_HI          0x0013
#define XQ_REG_TIME_CTRL            0x0014
#define XQ_REG_PPS_TIME_LO          0x0015
#define XQ_REG_PPS_TIME_HI          0x0016
#define XQ_REG_PPS_COUNT            0x0017

#define XQ_REG_STREAM_CTRL          0x0020
#define XQ_REG_RX_FORMAT            0x0021
#define XQ_REG_RX_DECIM             0x0022
#define XQ_REG_TX_INTERP            0x0023
#define XQ_REG_PKT_BYTES            0x0024
#define XQ_REG_RX_START_TIME_LO     0x0025
#define XQ_REG_RX_START_TIME_HI     0x0026
#define XQ_REG_RX_OVERFLOW_COUNT    0x0027
#define XQ_REG_TX_UNDERRUN_COUNT    0x0028
#define XQ_REG_DECIM_CAPS           0x0029
#define XQ_REG_INTERP_CAPS          0x002A
#define XQ_REG_TX_LATE_COUNT        0x002B

#define XQ_REG_RX_NCO_FTW           0x0030
#define XQ_REG_RX_ADC_SEL           0x0031
#define XQ_REG_RX_DDC_GAIN          0x0032
#define XQ_REG_RX_ADC_SPI           0x0033
#define XQ_REG_TX_NCO_FTW           0x0038
#define XQ_REG_TX_OUT_MODE          0x0039
#define XQ_REG_TX_SCALE             0x003A
#define XQ_REG_TX_IQ_GAIN_PHASE     0x003B
#define XQ_REG_TX_DC_OFFSET         0x003C

#define XQ_REG_RX_PATH              0x0040
#define XQ_REG_HF_BPF               0x0041
#define XQ_REG_HF_ATT               0x0042
#define XQ_REG_HF_PRE               0x0043
#define XQ_REG_WBRX_ARM             0x0044
#define XQ_REG_WBRX_LNA             0x0045
#define XQ_REG_WBRX_IF              0x0046
#define XQ_REG_WBRX_BIAS_TEE        0x0047
#define XQ_REG_ADCB_SRC             0x0048
#define XQ_REG_WBRX_LOOP            0x0049   /* bit 0: TX -> RX loop-back (WBRX_LOOP_SEL) */
#define XQ_REG_WBRX_WIDE            0x004A   /* bit 0: wide path 50 MHz-4 GHz (WBRX_WIDE_SEL) */

#define XQ_REG_TX_PATH              0x0050
#define XQ_REG_WBTX_ARM             0x0051
#define XQ_REG_WBTX_PRE             0x0052
#define XQ_REG_PA_BAND              0x0053

#define XQ_REG_LO1_BASE             0x0060
#define XQ_REG_LO2_BASE             0x0070
#define XQ_REG_LO_CTRL              0x0000  /* offset from LOx base */
#define XQ_REG_LO_STATUS            0x0001
#define XQ_REG_LO_WRITE             0x0002
#define XQ_REG_LO_READ              0x0003

#define XQ_REG_PTT_ARM              0x0080
#define XQ_REG_PTT_HEARTBEAT        0x0081
#define XQ_REG_PTT_CTRL             0x0082
#define XQ_REG_PTT_STATUS           0x0083
#define XQ_REG_PTT_RF_DELAY         0x0084
#define XQ_REG_TX_TOT               0x0085

#define XQ_REG_GPS_RX               0x0090
#define XQ_REG_GPS_TX               0x0091
#define XQ_REG_GPS_CTRL             0x0092
#define XQ_REG_GPS_STATUS           0x0093
#define XQ_REG_PA_TX                0x00A0
#define XQ_REG_PA_RX                0x00A1
#define XQ_REG_PA_STATUS            0x00A2

/* register field values */
#define XQ_RX_PATH_HF               0
#define XQ_RX_PATH_WB               1
#define XQ_HF_BPF_LWMW              7        /* LW/MW arm 40 kHz-1.71 MHz (HFRX_LF_ON) */
#define XQ_WBRX_IF_60               0
#define XQ_WBRX_IF_140              1
#define XQ_TX_PATH_NONE             0
#define XQ_TX_PATH_HF               1
#define XQ_TX_PATH_WB_MIX           2
#define XQ_TX_PATH_WB_IQ            3
#define XQ_TX_OUT_ZERO              0
#define XQ_TX_OUT_REAL              1
#define XQ_TX_OUT_COMPLEX           2
#define XQ_LO_CTRL_CE               0x0001
#define XQ_LO_CTRL_RFOUT_EN         0x0002
#define XQ_LO_STATUS_LD             0x0001
#define XQ_LO_STATUS_BUSY           0x0004
#define XQ_PTT_ARM_REG_KEY          0xA55A0000

/* SYS_STATUS bits */
#define XQ_SYSST_PLL_LOCK           0x0001
#define XQ_SYSST_ADC_ALIGNED        0x0002
#define XQ_SYSST_CLK_BUF_OE         0x0004
#define XQ_SYSST_PG_V5P6            0x0008
#define XQ_SYSST_PG_3V3_A           0x0010
#define XQ_SYSST_DC_PRESENT         0x0020
#define XQ_SYSST_LO1_LOCK           0x0040
#define XQ_SYSST_LO2_LOCK           0x0080
#define XQ_SYSST_BT_FAULT           0x0100
#define XQ_SYSST_TEMP_ALERT         0x0200
#define XQ_SYSST_PPS_PRESENT        0x0400
#define XQ_SYSST_GPS_DISCIPLINED    0x0800
#define XQ_SYSST_PA_INTERLOCK       0x1000

/* PTT_STATUS bits */
#define XQ_PTTST_ARMED              0x0001
#define XQ_PTTST_TX_ON              0x0002
#define XQ_PTTST_RF_ON              0x0004
#define XQ_PTTST_PERMIT             0x0008
#define XQ_PTTST_DC                 0x0010
#define XQ_PTTST_INTERLOCK          0x0020
#define XQ_PTTST_HB_FRESH           0x0040
#define XQ_PTTST_PLAN_OK            0x0080

/* ------------------------------------------------ packed structures */
#if defined(__GNUC__)
#define XQ_PACKED __attribute__((packed))
#else
#define XQ_PACKED
#endif

typedef struct XQ_PACKED {
    uint16_t magic;          /* XQ_PKT_MAGIC */
    uint8_t  version;        /* XQ_PKT_HDR_VERSION */
    uint8_t  format;         /* XQ_FMT_* */
    uint16_t payload_bytes;
    uint8_t  flags;          /* XQ_PKTF_* */
    uint8_t  seq;
    uint64_t time;           /* 80 MHz ticks */
} xq_pkt_hdr_t;

typedef struct XQ_PACKED {
    uint16_t addr;
    uint16_t op;             /* XQ_OP_* */
    uint32_t data;
} xq_record_t;

typedef struct XQ_PACKED {
    uint16_t protocol_version;
    uint16_t fw_version;
    uint32_t fw_build;
    uint32_t fpga_id;
    uint32_t fpga_version;
    uint32_t fpga_build;
    uint8_t  usb_speed;
    uint8_t  fpga_source;
    uint16_t pkt_bytes;
    uint32_t fpga_caps;
    uint32_t decim_caps;
    uint32_t interp_caps;
    char     serial[16];
    uint8_t  hw_rev;
    uint8_t  reserved[11];
} xq_info_t;

typedef struct XQ_PACKED {
    uint32_t fx3_flags;
    uint32_t fpga_status;
    uint32_t fpga_error;
    uint16_t last_error;
    uint8_t  last_request;
    uint8_t  last_ptt_reason;
    uint32_t ptt_status;
    uint32_t heartbeat_age_ms;
    uint32_t uptime_ms;
    uint32_t events_lost;
} xq_status_t;

typedef struct XQ_PACKED {
    uint8_t  type;
    uint8_t  code;
    uint16_t seq;
    uint32_t value;
    uint64_t time;
} xq_event_t;

typedef struct XQ_PACKED {
    uint32_t magic;          /* XQ_FLASH_SLOT_MAGIC */
    uint32_t version;
    uint32_t length;
    uint32_t crc32;
    uint32_t sys_version;
    uint32_t sys_build;
    uint8_t  reserved[232];
} xq_slot_hdr_t;

/* Compile-time size checks (C11 / C++11; ignored by older compilers). */
#if defined(__cplusplus) && __cplusplus >= 201103L
static_assert(sizeof(xq_pkt_hdr_t) == XQ_PKT_HDR_BYTES, "pkt hdr size");
static_assert(sizeof(xq_record_t) == 8, "record size");
static_assert(sizeof(xq_info_t) == XQ_INFO_BYTES, "info size");
static_assert(sizeof(xq_status_t) == XQ_STATUS_BYTES, "status size");
static_assert(sizeof(xq_event_t) == XQ_EVENT_BYTES, "event size");
static_assert(sizeof(xq_slot_hdr_t) == XQ_FLASH_SLOT_HDR_BYTES, "slot hdr size");
#elif defined(__STDC_VERSION__) && __STDC_VERSION__ >= 201112L
_Static_assert(sizeof(xq_pkt_hdr_t) == XQ_PKT_HDR_BYTES, "pkt hdr size");
_Static_assert(sizeof(xq_record_t) == 8, "record size");
_Static_assert(sizeof(xq_info_t) == XQ_INFO_BYTES, "info size");
_Static_assert(sizeof(xq_status_t) == XQ_STATUS_BYTES, "status size");
_Static_assert(sizeof(xq_event_t) == XQ_EVENT_BYTES, "event size");
_Static_assert(sizeof(xq_slot_hdr_t) == XQ_FLASH_SLOT_HDR_BYTES, "slot hdr size");
#endif

#endif /* XQSDR_PROTOCOL_H */
