/* SPDX-FileCopyrightText: 2026 kocer
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * STM32G031F8P6 hardware layer, register level with the ST CMSIS device
 * header (RM0444, DS12992). Pin assignment: pinmap.h (generated from the
 * schematic).
 *
 * Clocks: HSI16 -> PLL (M 1, N 8, R 2) = 64 MHz SYSCLK = HCLK = PCLK,
 * flash 2 wait states.
 * ADC: PCLK/2 = 32 MHz, 12 bit, 160.5 cycles per channel (5.4 us; VREFINT
 * and the temperature sensor need 4-5 us), continuous scan of ADC_NCH
 * channels, DMA1 channel 1 circular into two half buffers.
 * USART2: 115200 8N1, hardware DE on PA1 (THVD1450 DE and /RE together).
 * I2C2: 100 kHz (TIMINGR from the RM0444 example for tPRESC 250 ns).
 * TIM3 CH1: bias PWM, 4096 counts (15.6 kHz). TIM16 CH1: fan, 25 kHz.
 * IWDG: 250 ms.
 */
#include "hal.h"
#include "stm32g0xx.h"
#include <string.h>

#define SYSCLK_HZ    64000000u
#define RS485_BAUD   115200u
#define FAN_ARR      2559u                 /* 64 MHz / 2560 = 25 kHz */
#define I2C_TIMEOUT_MS 3u
#define FLASH_PAGE   2048u
#define ADC_HALF_SCANS 16u

#define VREFINT_CAL_ADDR ((const uint16_t *)0x1FFF75AAu)   /* DS12992: VREFINT_CAL at VDDA 3.0 V */
#define TS_CAL1_ADDR     ((const uint16_t *)0x1FFF75A8u)   /* 30 C, VDDA 3.0 V */

extern uint32_t __cal_start[];      /* linker script: last flash page */

/* ---------------------------------------------------------------- time */

static volatile uint32_t ms_count;

void SysTick_Handler(void)
{
    ms_count++;
}

uint32_t hal_ms(void)
{
    return ms_count;
}

/* ---------------------------------------------------------------- GPIO */

static GPIO_TypeDef *const ports[] = {GPIOA, GPIOB, GPIOC, 0, 0, GPIOF};

static void gpio_mode(unsigned port, unsigned bit, unsigned mode)
{
    GPIO_TypeDef *g = ports[port];
    g->MODER = (g->MODER & ~(3u << (2 * bit))) | (mode << (2 * bit));
}

static void gpio_af(unsigned port, unsigned bit, unsigned af, bool open_drain)
{
    GPIO_TypeDef *g = ports[port];
    g->AFR[bit >> 3] = (g->AFR[bit >> 3] & ~(0xFu << (4 * (bit & 7)))) | (af << (4 * (bit & 7)));
    if (open_drain)
        g->OTYPER |= 1u << bit;
    g->OSPEEDR = (g->OSPEEDR & ~(3u << (2 * bit))) | (1u << (2 * bit));   /* low-medium */
    gpio_mode(port, bit, 2u);
}

#define MODE_IN  0u
#define MODE_OUT 1u

/* ---------------------------------------------------------------- clock */

static void clock_init(void)
{
    FLASH->ACR = (FLASH->ACR & ~FLASH_ACR_LATENCY) | FLASH_ACR_LATENCY_1 | FLASH_ACR_PRFTEN |
                 FLASH_ACR_ICEN;
    while ((FLASH->ACR & FLASH_ACR_LATENCY) != FLASH_ACR_LATENCY_1)
        ;
    RCC->PLLCFGR = RCC_PLLCFGR_PLLSRC_HSI | (0u << RCC_PLLCFGR_PLLM_Pos) |
                   (8u << RCC_PLLCFGR_PLLN_Pos) | (1u << RCC_PLLCFGR_PLLR_Pos) |
                   RCC_PLLCFGR_PLLREN;
    RCC->CR |= RCC_CR_PLLON;
    while (!(RCC->CR & RCC_CR_PLLRDY))
        ;
    RCC->CFGR = (RCC->CFGR & ~RCC_CFGR_SW) | RCC_CFGR_SW_1;
    while ((RCC->CFGR & RCC_CFGR_SWS_Msk) != RCC_CFGR_SWS_1)
        ;
    SystemCoreClock = SYSCLK_HZ;
    SysTick_Config(SYSCLK_HZ / 1000u);
}

/* ---------------------------------------------------------------- reset cause */

static uint32_t rst_cause;
/* Watchdog reset count: kept over a reset (not initialised by the startup code). */
static uint32_t wdg_magic __attribute__((section(".noinit")));
static uint32_t wdg_count __attribute__((section(".noinit")));
#define WDG_MAGIC 0x57444743u

static void reset_cause_init(void)
{
    uint32_t csr = RCC->CSR;
    uint32_t c = 0;
    if (csr & RCC_CSR_PWRRSTF) c |= RST_POWER;
    if (csr & RCC_CSR_PINRSTF) c |= RST_PIN;
    if (csr & RCC_CSR_SFTRSTF) c |= RST_SOFT;
    if (csr & RCC_CSR_IWDGRSTF) c |= RST_IWDG;
    if (csr & (RCC_CSR_WWDGRSTF | RCC_CSR_LPWRRSTF | RCC_CSR_OBLRSTF)) c |= RST_OTHER;
    RCC->CSR |= RCC_CSR_RMVF;
    rst_cause = c;
    if (wdg_magic != WDG_MAGIC || (c & RST_POWER)) {
        wdg_magic = WDG_MAGIC;
        wdg_count = 0;
    }
    if (c & RST_IWDG)
        wdg_count++;
    else
        wdg_count = 0;
}

uint32_t hal_reset_cause(void) { return rst_cause; }
uint32_t hal_wdg_repeat(void) { return wdg_count; }
void hal_wdg_repeat_clear(void) { wdg_count = 0; }

/* A fault (HardFault, NMI): PA_MCU_EN low at once (the latch
 * clears, the hardware gate and the interlock open), then the watchdog
 * resets the MCU. */
static void fault_stop(void)
{
    ports[PIN_PA_MCU_EN_PORT]->BSRR = 1u << (PIN_PA_MCU_EN_BIT + 16);
    TIM3->CCR1 = 0;
    for (;;)
        ;
}

void HardFault_Handler(void) { fault_stop(); }
void NMI_Handler(void) { fault_stop(); }

void hal_reboot(void)
{
    NVIC_SystemReset();
}

void hal_uid(uint8_t uid[12])
{
    memcpy(uid, (const void *)UID_BASE, 12);
}

uint16_t hal_vrefint_cal(void) { return *VREFINT_CAL_ADDR; }
uint16_t hal_ts_cal1(void) { return *TS_CAL1_ADDR; }

/* ---------------------------------------------------------------- watchdog */

static void iwdg_init(void)
{
    DBG->APBFZ1 |= DBG_APB_FZ1_DBG_IWDG_STOP;     /* stop in debug halt */
    IWDG->KR = 0xCCCCu;                            /* start (LSI on) */
    IWDG->KR = 0x5555u;
    IWDG->PR = 3u;                                 /* /32: 1 kHz at 32 kHz LSI */
    IWDG->RLR = 250u;                              /* 250 ms */
    while (IWDG->SR)
        ;
    IWDG->KR = 0xAAAAu;
}

void hal_wdg_kick(void)
{
    IWDG->KR = 0xAAAAu;
}

/* ---------------------------------------------------------------- outputs */

void hal_mcu_en(bool on)
{
    GPIO_TypeDef *g = ports[PIN_PA_MCU_EN_PORT];
    g->BSRR = on ? (1u << PIN_PA_MCU_EN_BIT) : (1u << (PIN_PA_MCU_EN_BIT + 16));
}

static void outputs_init(void)
{
    /* PA_MCU_EN: low first, then output (100 k pull-down holds it low before) */
    hal_mcu_en(false);
    gpio_mode(PIN_PA_MCU_EN_PORT, PIN_PA_MCU_EN_BIT, MODE_OUT);
    gpio_mode(PIN_PA_IO_INT_N_PORT, PIN_PA_IO_INT_N_BIT, MODE_IN);   /* 10 k pull-up on the board */

    /* TIM3 CH1: bias setpoint PWM, starts at 0 */
    TIM3->PSC = 0;
    TIM3->ARR = 4095u;
    TIM3->CCR1 = 0;
    TIM3->CCMR1 = TIM_CCMR1_OC1M_2 | TIM_CCMR1_OC1M_1 | TIM_CCMR1_OC1PE;   /* PWM mode 1 */
    TIM3->CCER = TIM_CCER_CC1E;
    TIM3->CR1 = TIM_CR1_ARPE;
    TIM3->EGR = TIM_EGR_UG;
    TIM3->CR1 |= TIM_CR1_CEN;
    gpio_af(PIN_PA_BIAS_PWM_PORT, PIN_PA_BIAS_PWM_BIT, PIN_PA_BIAS_PWM_AF, false);

    /* TIM16 CH1: fan PWM, off */
    TIM16->PSC = 0;
    TIM16->ARR = FAN_ARR;
    TIM16->CCR1 = 0;
    TIM16->CCMR1 = TIM_CCMR1_OC1M_2 | TIM_CCMR1_OC1M_1 | TIM_CCMR1_OC1PE;
    TIM16->CCER = TIM_CCER_CC1E;
    TIM16->BDTR = TIM_BDTR_MOE;
    TIM16->CR1 = TIM_CR1_ARPE;
    TIM16->EGR = TIM_EGR_UG;
    TIM16->CR1 |= TIM_CR1_CEN;
    gpio_af(PIN_PA_FAN_PWM_PORT, PIN_PA_FAN_PWM_BIT, PIN_PA_FAN_PWM_AF, false);

    /* TCA9534 interrupt: EXTI falling edge */
    unsigned line = PIN_PA_IO_INT_N_BIT;
    EXTI->EXTICR[line >> 2] = (EXTI->EXTICR[line >> 2] & ~(0xFFu << (8 * (line & 3)))) |
                              ((uint32_t)PIN_PA_IO_INT_N_PORT << (8 * (line & 3)));
    EXTI->FTSR1 |= 1u << line;
    EXTI->FPR1 = 1u << line;
    EXTI->IMR1 |= 1u << line;
    NVIC_SetPriority(EXTI4_15_IRQn, 2);
    NVIC_EnableIRQ(EXTI4_15_IRQn);
}

void hal_bias_pwm(uint16_t counts)
{
    TIM3->CCR1 = counts > 4096u ? 4096u : counts;
}

void hal_fan_pwm(uint16_t pm)
{
    if (pm > 1000u)
        pm = 1000u;
    TIM16->CCR1 = (uint32_t)pm * (FAN_ARR + 1u) / 1000u;
}

static volatile bool io_int;

void EXTI4_15_IRQHandler(void)
{
    uint32_t m = 1u << PIN_PA_IO_INT_N_BIT;
    if (EXTI->FPR1 & m) {
        EXTI->FPR1 = m;
        io_int = true;
    }
}

bool hal_io_int_take(void)
{
    bool v = io_int;
    io_int = false;
    return v;
}

/* ---------------------------------------------------------------- ADC + DMA */

static volatile uint16_t adc_buf[2 * ADC_HALF_SCANS * ADC_NCH];
static volatile uint32_t acc_sum[ADC_NCH];
static volatile uint16_t acc_peak[ADC_NCH];
static volatile uint32_t acc_n;

static void adc_start(void)
{
    DMA1_Channel1->CCR = 0;
    DMAMUX1_Channel0->CCR = 5u << DMAMUX_CxCR_DMAREQ_ID_Pos;     /* ADC request (RM0444 DMAMUX request table) */
    DMA1_Channel1->CPAR = (uint32_t)&ADC1->DR;
    DMA1_Channel1->CMAR = (uint32_t)adc_buf;
    DMA1_Channel1->CNDTR = 2u * ADC_HALF_SCANS * ADC_NCH;
    DMA1->IFCR = DMA_IFCR_CGIF1;
    DMA1_Channel1->CCR = DMA_CCR_MSIZE_0 | DMA_CCR_PSIZE_0 | DMA_CCR_MINC | DMA_CCR_CIRC |
                         DMA_CCR_HTIE | DMA_CCR_TCIE | DMA_CCR_EN;
    ADC1->ISR = ADC_ISR_OVR;
    ADC1->CR |= ADC_CR_ADSTART;
}

static void adc_init(void)
{
    ADC1->CFGR2 = ADC_CFGR2_CKMODE_0;              /* PCLK / 2 */
    ADC1->CR = ADC_CR_ADVREGEN;
    for (volatile uint32_t i = 0; i < 2000u; i++)  /* tADCVREG_STUP 20 us */
        ;
    ADC1->CR |= ADC_CR_ADCAL;
    while (ADC1->CR & ADC_CR_ADCAL)
        ;
    ADC1_COMMON->CCR |= ADC_CCR_VREFEN | ADC_CCR_TSEN;
    ADC1->CFGR1 = ADC_CFGR1_CONT | ADC_CFGR1_DMAEN | ADC_CFGR1_DMACFG;   /* 12 bit, upward scan */
    ADC1->SMPR = 7u << ADC_SMPR_SMP1_Pos;          /* 160.5 cycles, all channels */
    ADC1->ISR = ADC_ISR_CCRDY;
    ADC1->CHSELR = ADC_CHSELR_MASK;
    while (!(ADC1->ISR & ADC_ISR_CCRDY))
        ;
    ADC1->ISR = ADC_ISR_ADRDY;
    ADC1->CR |= ADC_CR_ADEN;
    while (!(ADC1->ISR & ADC_ISR_ADRDY))
        ;
    NVIC_SetPriority(DMA1_Channel1_IRQn, 1);
    NVIC_EnableIRQ(DMA1_Channel1_IRQn);
    adc_start();
}

static void adc_accumulate(const volatile uint16_t *p)
{
    for (unsigned s = 0; s < ADC_HALF_SCANS; s++) {
        for (unsigned c = 0; c < ADC_NCH; c++) {
            uint16_t v = p[s * ADC_NCH + c];
            acc_sum[c] += v;
            if (v > acc_peak[c])
                acc_peak[c] = v;
        }
    }
    acc_n += ADC_HALF_SCANS;
}

void DMA1_Channel1_IRQHandler(void)
{
    uint32_t isr = DMA1->ISR;
    if (isr & DMA_ISR_HTIF1) {
        DMA1->IFCR = DMA_IFCR_CHTIF1;
        adc_accumulate(&adc_buf[0]);
    }
    if (isr & DMA_ISR_TCIF1) {
        DMA1->IFCR = DMA_IFCR_CTCIF1;
        adc_accumulate(&adc_buf[ADC_HALF_SCANS * ADC_NCH]);
    }
    if (isr & DMA_ISR_TEIF1)
        DMA1->IFCR = DMA_IFCR_CTEIF1;
}

bool hal_adc_take(struct adc_frame *f)
{
    if (ADC1->ISR & ADC_ISR_OVR) {
        /* overrun: the scan order in the buffer may be lost, start again */
        ADC1->CR |= ADC_CR_ADSTP;
        while (ADC1->CR & ADC_CR_ADSTP)
            ;
        adc_start();
    }
    __disable_irq();
    uint32_t n = acc_n;
    for (unsigned c = 0; c < ADC_NCH; c++) {
        f->mean[c] = n ? (float)acc_sum[c] : 0.0f;
        f->peak[c] = acc_peak[c];
        acc_sum[c] = 0;
        acc_peak[c] = 0;
    }
    acc_n = 0;
    __enable_irq();
    f->n = n;
    if (!n)
        return false;
    for (unsigned c = 0; c < ADC_NCH; c++)
        f->mean[c] /= (float)n;
    return true;
}

/* ---------------------------------------------------------------- I2C2 */

static void i2c_init(void)
{
    I2C2->CR1 = 0;
    I2C2->TIMINGR = (15u << I2C_TIMINGR_PRESC_Pos) | (4u << 20) | (2u << 16) | (0x0Fu << 8) | 0x13u;
    I2C2->CR1 = I2C_CR1_PE;
    gpio_af(PIN_PA_SCL_PORT, PIN_PA_SCL_BIT, PIN_PA_SCL_AF, true);
    gpio_af(PIN_PA_SDA_PORT, PIN_PA_SDA_BIT, PIN_PA_SDA_AF, true);
}

static void i2c_recover(void)
{
    I2C2->CR1 &= ~I2C_CR1_PE;          /* software reset (RM0444 I2C) */
    for (volatile int i = 0; i < 100; i++)
        ;
    I2C2->CR1 |= I2C_CR1_PE;
}

static bool i2c_wait(uint32_t flag)
{
    uint32_t t0 = hal_ms();
    for (;;) {
        uint32_t isr = I2C2->ISR;
        if (isr & (I2C_ISR_NACKF | I2C_ISR_BERR | I2C_ISR_ARLO))
            return false;
        if (isr & flag)
            return true;
        if ((uint32_t)(hal_ms() - t0) > I2C_TIMEOUT_MS)
            return false;
    }
}

static bool i2c_end(bool ok)
{
    if (ok)
        ok = i2c_wait(I2C_ISR_STOPF);
    if (!ok) {
        if (I2C2->ISR & I2C_ISR_NACKF)
            (void)i2c_wait(I2C_ISR_STOPF);    /* AUTOEND sends STOP after a NACK */
        i2c_recover();
    }
    I2C2->ICR = I2C_ICR_STOPCF | I2C_ICR_NACKCF | I2C_ICR_BERRCF | I2C_ICR_ARLOCF;
    return ok;
}

bool hal_i2c_write(uint8_t addr, const uint8_t *p, size_t n)
{
    I2C2->ICR = I2C_ICR_STOPCF | I2C_ICR_NACKCF | I2C_ICR_BERRCF | I2C_ICR_ARLOCF;
    I2C2->CR2 = ((uint32_t)addr << 1) | ((uint32_t)n << I2C_CR2_NBYTES_Pos) | I2C_CR2_AUTOEND |
                I2C_CR2_START;
    bool ok = true;
    for (size_t i = 0; i < n && ok; i++) {
        ok = i2c_wait(I2C_ISR_TXIS);
        if (ok)
            I2C2->TXDR = p[i];
    }
    return i2c_end(ok);
}

bool hal_i2c_read_reg(uint8_t addr, uint8_t reg, uint8_t *p, size_t n)
{
    I2C2->ICR = I2C_ICR_STOPCF | I2C_ICR_NACKCF | I2C_ICR_BERRCF | I2C_ICR_ARLOCF;
    I2C2->CR2 = ((uint32_t)addr << 1) | (1u << I2C_CR2_NBYTES_Pos) | I2C_CR2_START;
    bool ok = i2c_wait(I2C_ISR_TXIS);
    if (ok) {
        I2C2->TXDR = reg;
        ok = i2c_wait(I2C_ISR_TC);
    }
    if (ok) {
        I2C2->CR2 = ((uint32_t)addr << 1) | I2C_CR2_RD_WRN | ((uint32_t)n << I2C_CR2_NBYTES_Pos) |
                    I2C_CR2_AUTOEND | I2C_CR2_START;
        for (size_t i = 0; i < n && ok; i++) {
            ok = i2c_wait(I2C_ISR_RXNE);
            if (ok)
                p[i] = (uint8_t)I2C2->RXDR;
        }
    } else if (!(I2C2->ISR & I2C_ISR_NACKF)) {
        I2C2->CR2 |= I2C_CR2_STOP;
    }
    return i2c_end(ok);
}

/* ---------------------------------------------------------------- RS-485 */

#define RX_RING 128u
static volatile uint8_t rx_b[RX_RING];
static volatile uint32_t rx_t[RX_RING];
static volatile uint8_t rx_head, rx_tail;
static volatile const uint8_t *tx_p;
static volatile size_t tx_n;
static volatile bool tx_busy;

static void usart_init(void)
{
    USART2->CR1 = 0;
    USART2->BRR = (SYSCLK_HZ + RS485_BAUD / 2u) / RS485_BAUD;
    USART2->CR3 = USART_CR3_DEM;                      /* DE active high (DEP = 0) */
    USART2->CR1 = (16u << USART_CR1_DEAT_Pos) | (16u << USART_CR1_DEDT_Pos) |   /* 1 bit time */
                  USART_CR1_RXNEIE_RXFNEIE | USART_CR1_TE | USART_CR1_RE;
    USART2->CR1 |= USART_CR1_UE;
    gpio_af(PIN_PA_RS485_DE_PORT, PIN_PA_RS485_DE_BIT, PIN_PA_RS485_DE_AF, false);
    gpio_af(PIN_PA_RS485_TX_PORT, PIN_PA_RS485_TX_BIT, PIN_PA_RS485_TX_AF, false);
    gpio_af(PIN_PA_RS485_RX_PORT, PIN_PA_RS485_RX_BIT, PIN_PA_RS485_RX_AF, false);
    NVIC_SetPriority(USART2_IRQn, 0);
    NVIC_EnableIRQ(USART2_IRQn);
}

void USART2_IRQHandler(void)
{
    uint32_t isr = USART2->ISR;
    if (isr & (USART_ISR_ORE | USART_ISR_FE | USART_ISR_NE))
        USART2->ICR = USART_ICR_ORECF | USART_ICR_FECF | USART_ICR_NECF;
    if (isr & USART_ISR_RXNE_RXFNE) {
        uint8_t b = (uint8_t)USART2->RDR;
        uint8_t h = rx_head;
        uint8_t nh = (uint8_t)((h + 1u) % RX_RING);
        if (nh != rx_tail) {
            rx_b[h] = b;
            rx_t[h] = ms_count;
            rx_head = nh;
        }
    }
    if ((USART2->CR1 & USART_CR1_TXEIE_TXFNFIE) && (isr & USART_ISR_TXE_TXFNF)) {
        if (tx_n) {
            USART2->TDR = *tx_p++;
            tx_n--;
        }
        if (!tx_n) {
            USART2->CR1 &= ~USART_CR1_TXEIE_TXFNFIE;
            USART2->CR1 |= USART_CR1_TCIE;
        }
    }
    if ((USART2->CR1 & USART_CR1_TCIE) && (isr & USART_ISR_TC)) {
        USART2->ICR = USART_ICR_TCCF;
        USART2->CR1 &= ~USART_CR1_TCIE;
        tx_busy = false;
    }
}

bool hal_rs485_getc(uint8_t *c, uint32_t *t)
{
    uint8_t tl = rx_tail;
    if (tl == rx_head)
        return false;
    *c = rx_b[tl];
    *t = rx_t[tl];
    rx_tail = (uint8_t)((tl + 1u) % RX_RING);
    return true;
}

void hal_rs485_send(const uint8_t *p, size_t n)
{
    if (!n)
        return;
    tx_p = p;
    tx_n = n;
    tx_busy = true;
    USART2->CR1 |= USART_CR1_TXEIE_TXFNFIE;
}

bool hal_rs485_busy(void)
{
    return tx_busy;
}

/* ---------------------------------------------------------------- flash */

const uint32_t *hal_cal_flash(size_t *words)
{
    *words = FLASH_PAGE / 4u;
    return __cal_start;
}

static bool flash_wait(void)
{
    while (FLASH->SR & (FLASH_SR_BSY1 | FLASH_SR_CFGBSY))
        ;
    uint32_t err = FLASH->SR & (FLASH_SR_OPERR | FLASH_SR_PROGERR | FLASH_SR_WRPERR | FLASH_SR_PGAERR |
                                FLASH_SR_SIZERR | FLASH_SR_PGSERR | FLASH_SR_MISERR | FLASH_SR_FASTERR);
    FLASH->SR = err | FLASH_SR_EOP;
    return err == 0;
}

bool hal_cal_write(const uint32_t *w, size_t words)
{
    if (words > FLASH_PAGE / 4u || (words & 1u))
        return false;
    uint32_t addr = (uint32_t)__cal_start;
    uint32_t page = (addr - FLASH_BASE) / FLASH_PAGE;
    bool ok;

    __disable_irq();
    (void)flash_wait();
    if (FLASH->CR & FLASH_CR_LOCK) {
        FLASH->KEYR = 0x45670123u;
        FLASH->KEYR = 0xCDEF89ABu;
    }
    FLASH->CR = (FLASH->CR & ~(FLASH_CR_PNB_Msk | FLASH_CR_PG)) | FLASH_CR_PER |
                (page << FLASH_CR_PNB_Pos);
    FLASH->CR |= FLASH_CR_STRT;
    ok = flash_wait();
    FLASH->CR &= ~FLASH_CR_PER;
    IWDG->KR = 0xAAAAu;
    if (ok) {
        FLASH->CR |= FLASH_CR_PG;
        for (size_t i = 0; i < words && ok; i += 2) {
            volatile uint32_t *d = (volatile uint32_t *)(addr + 4u * i);
            d[0] = w[i];
            d[1] = w[i + 1];
            ok = flash_wait();
        }
        FLASH->CR &= ~FLASH_CR_PG;
    }
    FLASH->CR |= FLASH_CR_LOCK;
    __enable_irq();
    return ok && memcmp(__cal_start, w, words * 4u) == 0;
}

/* ---------------------------------------------------------------- init */

void hal_init(void)
{
    RCC->IOPENR |= RCC_IOPENR_GPIOAEN | RCC_IOPENR_GPIOBEN | RCC_IOPENR_GPIOCEN | RCC_IOPENR_GPIOFEN;
    RCC->AHBENR |= RCC_AHBENR_DMA1EN | RCC_AHBENR_FLASHEN;
    RCC->APBENR1 |= RCC_APBENR1_TIM3EN | RCC_APBENR1_USART2EN | RCC_APBENR1_I2C2EN |
                    RCC_APBENR1_PWREN | RCC_APBENR1_DBGEN;
    RCC->APBENR2 |= RCC_APBENR2_SYSCFGEN | RCC_APBENR2_TIM16EN | RCC_APBENR2_ADCEN;
    (void)RCC->APBENR2;

    reset_cause_init();
    outputs_init();          /* PA_MCU_EN low before anything else */
    clock_init();
    iwdg_init();
    adc_init();
    i2c_init();
    usart_init();
    /* the bonded ports (PINMAP_BONDED_UNUSED) stay in analog mode (reset state) */
}
