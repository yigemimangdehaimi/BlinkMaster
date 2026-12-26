/* 点灯大师示例工程：STM32F407 无刷电机速度环 PID 与 VOFA+ 遥测 */
/* 本文件刻意采用 Keil 经典 GBK (CP936) 编码保存，用于验证无乱码无损读写 */

#include "pid_motor.h"
#include <stdint.h>

extern PID_Controller_t g_speed_pid;

static void SystemClock_Config_168MHz(void)
{
    /* 配置 PLL: HSE 8MHz -> SYSCLK 168MHz */
}

static void BSP_UART1_Init(uint32_t baudrate)
{
    /* 初始化 USART1 DMA 发送，用于向 VOFA+ 与点灯大师推送 JustFloat 波形 */
    (void)baudrate;
}

void HardFault_Handler(void)
{
    /* 异常捕获：打印 PC/LR/CFSR/BFAR 寄存器快照供点灯大师自动定位源码 */
    while (1) {
    }
}

int main(void)
{
    float target_rpm = 1200.0f;
    float actual_rpm = 0.0f;
    float iq_amp = 0.0f;
    float vbus_v = 24.0f;

    SystemClock_Config_168MHz();
    BSP_UART1_Init(921600U);
    PID_Init(&g_speed_pid, 2.20f, 0.45f, 0.03f);

    while (1) {
        iq_amp = PID_Update(&g_speed_pid, target_rpm, actual_rpm, 0.004f);
        Motor_SendJustFloat(target_rpm, actual_rpm, iq_amp, vbus_v);
    }
}
