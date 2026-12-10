# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
#
# xqsdr FX3 firmware build (README.md section 4).
#
# The Cypress / Infineon EZ-USB FX3 SDK is NOT in this repository (licence,
# README.md section 2). Install it and set:
#   FX3_INSTALL_PATH  SDK root (contains fw_lib/ and fw_build/)
#   FX3_FW_LIB        library version directory below fw_lib (default 1_3_4)
#   ELF2IMG           path of the SDK elf2img tool
#
#   make FX3_INSTALL_PATH=$HOME/opt/cyfx3sdk
#   make img
#
# The build copies two SDK source files (cyfxtx.c, cyfx_gcc_startup.S) from
# the SDK into build/sdk/ and compiles them there. They are never committed.
# The GPIF II Designer output (cyfxgpif2config.h) goes into gpif/ (also not
# committed); without it the firmware builds, but cannot start the GPIF II.

FX3_INSTALL_PATH ?= $(error set FX3_INSTALL_PATH to the FX3 SDK root)
FX3_FW_LIB       ?= 1_3_4
ELF2IMG          ?= $(FX3_INSTALL_PATH)/util/elf2img/elf2img
CROSS            ?= arm-none-eabi-

CC      := $(CROSS)gcc
AS      := $(CROSS)gcc
OBJCOPY := $(CROSS)objcopy
SIZE    := $(CROSS)size

SDK_INC := $(FX3_INSTALL_PATH)/fw_lib/$(FX3_FW_LIB)/inc
SDK_LIB := $(FX3_INSTALL_PATH)/fw_lib/$(FX3_FW_LIB)/fx3_release
SDK_BLD := $(FX3_INSTALL_PATH)/fw_build/fx3_fw

BUILD   := build
TARGET  := $(BUILD)/xqsdr_fx3
GIT_ID  := $(shell git rev-parse --short=8 HEAD 2>/dev/null || echo 00000000)

SRC := src/main.c src/usb.c src/usb_desc.c src/dma.c src/vendor.c \
       src/fpga_cmd.c src/fpga_cfg.c src/flash.c src/ptt.c src/events.c \
       src/status.c

SDK_SRC := $(BUILD)/sdk/cyfxtx.c
SDK_ASM := $(BUILD)/sdk/cyfx_gcc_startup.S

DEFS := -D__CYU3P_TX__=1 -DXQFW_BUILD=0x$(GIT_ID)
ifneq ($(wildcard gpif/cyfxgpif2config.h),)
DEFS += -DXQFW_HAVE_GPIF_CONFIG
endif

# CHECK the flags against fw_build/fx3_fw/fx3_build_config.mak of the
# installed SDK version.
CPUFLAGS := -mcpu=arm926ej-s -mthumb-interwork
CFLAGS   := $(CPUFLAGS) -std=gnu99 -O2 -g -Wall -Wextra -Wno-unused-parameter \
            -ffunction-sections -fdata-sections -fno-strict-aliasing \
            $(DEFS) -Isrc -Igpif -I../../software/include -I$(SDK_INC)
ASFLAGS  := $(CPUFLAGS) -x assembler-with-cpp $(DEFS) -I$(SDK_INC)
LDFLAGS  := $(CPUFLAGS) -nostartfiles -Wl,--entry,CyU3PFirmwareEntry \
            -T $(SDK_BLD)/fx3.ld -Wl,--gc-sections -Wl,-Map,$(TARGET).map
LIBS     := -Wl,--start-group $(SDK_LIB)/libcyu3lpp.a $(SDK_LIB)/libcyfxapi.a \
            $(SDK_LIB)/libcyu3threadx.a -lc -lgcc -Wl,--end-group

OBJ := $(patsubst src/%.c,$(BUILD)/%.o,$(SRC)) \
       $(BUILD)/sdk/cyfxtx.o $(BUILD)/sdk/cyfx_gcc_startup.o

.PHONY: all img clean

all: $(TARGET).elf

$(BUILD)/sdk/cyfxtx.c: | $(BUILD)/sdk
	cp $(SDK_BLD)/cyfxtx.c $@
$(BUILD)/sdk/cyfx_gcc_startup.S: | $(BUILD)/sdk
	cp $(SDK_BLD)/cyfx_gcc_startup.S $@

$(BUILD) $(BUILD)/sdk:
	mkdir -p $@

$(BUILD)/%.o: src/%.c src/*.h ../../software/include/xqsdr_protocol.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@

$(BUILD)/sdk/cyfxtx.o: $(SDK_SRC)
	$(CC) $(CFLAGS) -c $< -o $@

$(BUILD)/sdk/cyfx_gcc_startup.o: $(SDK_ASM)
	$(AS) $(ASFLAGS) -c $< -o $@

$(TARGET).elf: $(OBJ)
	$(CC) $(LDFLAGS) $(OBJ) $(LIBS) -o $@
	$(SIZE) $@

# FX3 boot image for the SPI flash (address 0). CHECK the elf2img options
# of the installed SDK version.
img: $(TARGET).img
$(TARGET).img: $(TARGET).elf
	$(ELF2IMG) -i $< -o $@ -v

clean:
	rm -rf $(BUILD)
