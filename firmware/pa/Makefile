# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
#
# PA board MCU firmware (STM32G031F8P6).
#
#   make vendor     fetch the CMSIS files (tools/fetch_cmsis.sh, pinned + SHA-256)
#   make            firmware: build/pa.elf, build/pa.bin, build/pa.hex
#   make test       host unit tests (gcc, sanitizers)
#   make pinmap     src/pinmap.h from the schematic (kicad-cli)
#   make pincheck   fail when src/pinmap.h is older than the schematic
#   make flash      write with openocd (ST-Link, SWD header)
#
# VENDOR=dir selects another CMSIS directory.

VENDOR  ?= vendor
BUILD   ?= build
CROSS   ?= arm-none-eabi-
CC       = $(CROSS)gcc
OBJCOPY  = $(CROSS)objcopy
SIZE     = $(CROSS)size
HOSTCC  ?= gcc

BUILD_ID := 0x$(shell git rev-parse --short=8 HEAD 2>/dev/null || echo 0)

LOGIC   = src/crc.c src/proto.c src/cal.c src/conv.c src/plimit.c src/thermal.c \
          src/bias.c src/band.c src/fault.c src/app.c
TARGET_SRC = $(LOGIC) src/hal_stm32.c src/main.c $(VENDOR)/st/Source/system_stm32g0xx.c
TARGET_ASM = $(VENDOR)/st/Source/startup_stm32g031xx.s

ARCH    = -mcpu=cortex-m0plus -mthumb
CFLAGS  = $(ARCH) -std=c11 -Os -g3 -Wall -Wextra -Werror -Wshadow -Wdouble-promotion \
          -ffunction-sections -fdata-sections -fno-common -fsingle-precision-constant \
          -DSTM32G031xx -DBUILD_ID=$(BUILD_ID) \
          -Isrc -I$(VENDOR)/st/Include -I$(VENDOR)/arm/Include
LDFLAGS = $(ARCH) -Tstm32g031x8.ld -Wl,--gc-sections -Wl,-Map=$(BUILD)/pa.map \
          --specs=nano.specs --specs=nosys.specs -Wl,--no-warn-rwx-segments
LDLIBS  = -lm

OBJS = $(patsubst %.c,$(BUILD)/%.o,$(notdir $(TARGET_SRC))) \
       $(patsubst %.s,$(BUILD)/%.o,$(notdir $(TARGET_ASM)))
vpath %.c src $(VENDOR)/st/Source
vpath %.s $(VENDOR)/st/Source

.PHONY: all test pinmap pincheck vendor flash clean

all: $(BUILD)/pa.bin $(BUILD)/pa.hex

$(VENDOR)/st/Include/stm32g031xx.h:
	@echo "CMSIS files missing: run 'make vendor' (or VENDOR=dir)"; exit 1

$(BUILD)/%.o: %.c src/pinmap.h | $(BUILD) $(VENDOR)/st/Include/stm32g031xx.h
	$(CC) $(CFLAGS) -c $< -o $@

# vendor code: own warning level (not ours to fix)
$(BUILD)/system_stm32g0xx.o: system_stm32g0xx.c | $(BUILD)
	$(CC) $(ARCH) -Os -DSTM32G031xx -I$(VENDOR)/st/Include -I$(VENDOR)/arm/Include -c $< -o $@

$(BUILD)/%.o: %.s | $(BUILD)
	$(CC) $(ARCH) -c $< -o $@

$(BUILD)/pa.elf: $(OBJS) stm32g031x8.ld
	$(CC) $(LDFLAGS) $(OBJS) $(LDLIBS) -o $@
	$(SIZE) $@

$(BUILD)/pa.bin: $(BUILD)/pa.elf
	$(OBJCOPY) -O binary $< $@

$(BUILD)/pa.hex: $(BUILD)/pa.elf
	$(OBJCOPY) -O ihex $< $@

$(BUILD):
	mkdir -p $@

vendor:
	tools/fetch_cmsis.sh $(VENDOR)

# ---------------------------------------------------------------- host tests
TEST_CFLAGS = -std=c11 -O1 -g -Wall -Wextra -Werror -Wshadow -Isrc -Itests \
              -fsanitize=address,undefined -fno-sanitize-recover=all
TEST_SRC = tests/test_main.c tests/fake_hal.c $(LOGIC)

$(BUILD)/host/test_pa: $(TEST_SRC) $(wildcard src/*.h) $(wildcard tests/*.h)
	mkdir -p $(BUILD)/host
	$(HOSTCC) $(TEST_CFLAGS) $(TEST_SRC) -lm -o $@

test: $(BUILD)/host/test_pa
	$(BUILD)/host/test_pa

# ---------------------------------------------------------------- pin map
pinmap:
	tools/gen_pinmap.py

pincheck:
	tools/gen_pinmap.py --check

flash: $(BUILD)/pa.elf
	openocd -f interface/stlink.cfg -f target/stm32g0x.cfg \
	        -c "program $< verify reset exit"

clean:
	rm -rf $(BUILD)
