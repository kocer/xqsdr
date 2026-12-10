/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * PA board MCU firmware (STM32G031F8P6), main loop.
 *
 * Safe state: PA_MCU_EN is low from reset (100 k pull-down, then the
 * output is driven low in hal_init) until the self-test passes (app.c).
 * With PA_MCU_EN low the hardware gate holds PA_TX_EN low and the
 * interlock loop open: no transmit is possible.
 */
#include "app.h"
#include "hal.h"

int main(void)
{
    hal_init();
    app_init();
    uint32_t last = hal_ms();
    for (;;) {
        uint32_t now = hal_ms();
        if (now != last) {
            last = now;
            app_tick();
        }
        app_poll_rs485();
        hal_wdg_kick();
    }
}
