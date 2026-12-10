#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
#
# Download the CMSIS files for the STM32G031 into vendor/ (not in git).
#
#   STMicroelectronics cmsis_device_g0 v1.4.5  (Apache-2.0)
#     device header, startup file (GCC), system file
#   ARM CMSIS_5 5.9.0, CMSIS/Core/Include  (Apache-2.0)
#     Cortex-M0+ core header and compiler headers
#
# Licence: Apache-2.0 files may be combined with GPL-3.0 code (the FSF
# lists Apache-2.0 as compatible with GPLv3, one direction). The firmware
# binary is then distributed under GPL-3.0-only, and the Apache-2.0
# notices of these files stay with them (vendor/*/LICENSE*). The files are
# not copied into the repository: this script fetches pinned versions and
# checks each file against its SHA-256.
#
#   tools/fetch_cmsis.sh [DESTDIR]     default DESTDIR: vendor (next to tools/)
set -euo pipefail

here="$(cd "$(dirname "$0")/.." && pwd)"
dest="${1:-$here/vendor}"
st_tag=v1.4.5
arm_tag=5.9.0
st_url=https://raw.githubusercontent.com/STMicroelectronics/cmsis_device_g0/$st_tag
arm_url=https://raw.githubusercontent.com/ARM-software/CMSIS_5/$arm_tag

# sha256  destination  source path
files=(
"f67dcdf72b69776ef2308a84090cd3ea87affc83470c225d39377494fac7c296 st/Include/stm32g0xx.h $st_url/Include/stm32g0xx.h"
"336a1cdbbb54593c0d78c4c9440914deac58a523021883b7c96a76e7613f0a90 st/Include/stm32g031xx.h $st_url/Include/stm32g031xx.h"
"20ee999e4431472a7c351e2412537aa0ef7f5f5e499a21a92c1d4cc21f84ebf1 st/Include/system_stm32g0xx.h $st_url/Include/system_stm32g0xx.h"
"19c2c7668ac7aa0bba11a7ec806b6ba493cd5343bdea56ea0cc011f842ca252e st/Source/startup_stm32g031xx.s $st_url/Source/Templates/gcc/startup_stm32g031xx.s"
"d95e3aef373a5842d9166e2e3670991b98249082f989e2eea60151bc44588841 st/Source/system_stm32g0xx.c $st_url/Source/Templates/system_stm32g0xx.c"
"c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4 st/LICENSE.md $st_url/LICENSE.md"
"a09fa9c6b8b21d1920bce15b98aa56182b027e9278cca0b154812bac2aea3cfa arm/Include/core_cm0plus.h $arm_url/CMSIS/Core/Include/core_cm0plus.h"
"184c19fd3ee73632edf35a0b4d49cd48be75fbf49e6ccb19d9db05fa83bea4b3 arm/Include/cmsis_version.h $arm_url/CMSIS/Core/Include/cmsis_version.h"
"b51963d271c1571ca3463654c76aa7ea50c4eac5d0a2710df10414ac64d9e0f8 arm/Include/cmsis_compiler.h $arm_url/CMSIS/Core/Include/cmsis_compiler.h"
"43bfd1fe69fbbc2ca70aaf7d43cc3e20f16e0c7f66e1bdef9b51af6dc14b2617 arm/Include/cmsis_gcc.h $arm_url/CMSIS/Core/Include/cmsis_gcc.h"
"29206b52ee02290ed6f5a5415ebd4187de802cf176d9b3cb844390d8e5571372 arm/Include/mpu_armv7.h $arm_url/CMSIS/Core/Include/mpu_armv7.h"
"b40930bbcf80744c86c46a12bc9da056641d722716c378f5659b9e555ef833e1 arm/LICENSE.txt $arm_url/LICENSE.txt"
)

for e in "${files[@]}"; do
    read -r sum rel url <<<"$e"
    out="$dest/$rel"
    if [ -f "$out" ] && echo "$sum  $out" | sha256sum -c --status; then
        continue
    fi
    mkdir -p "$(dirname "$out")"
    curl -sfL --connect-timeout 5 --max-time 60 -o "$out.part" "$url"
    if ! echo "$sum  $out.part" | sha256sum -c --status; then
        rm -f "$out.part"
        echo "fetch_cmsis: SHA-256 mismatch for $url" >&2
        exit 1
    fi
    mv "$out.part" "$out"
    echo "ok $rel"
done
echo "CMSIS files in $dest"
