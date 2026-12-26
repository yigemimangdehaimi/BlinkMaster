#include "pid_motor.h"
#include <string.h>

PID_Controller_t g_speed_pid;

void PID_Init(PID_Controller_t *pid, float kp, float ki, float kd)
{
    pid->kp = kp;
    pid->ki = ki;
    pid->kd = kd;
    pid->target_rpm = 1000.0f;
    pid->actual_rpm = 0.0f;
    pid->integral = 0.0f;
    pid->prev_error = 0.0f;
    pid->out_limit = 24.0f;
}

float PID_Update(PID_Controller_t *pid, float target, float actual, float dt)
{
    float err = target - actual;
    float deriv = (err - pid->prev_error) / (dt > 0.0001f ? dt : 0.001f);
    pid->integral += err * dt;

    /* Clamp integral to prevent windup */
    if (pid->integral > 200.0f) pid->integral = 200.0f;
    if (pid->integral < -200.0f) pid->integral = -200.0f;

    float out = pid->kp * err + pid->ki * pid->integral + pid->kd * deriv;
    if (out > pid->out_limit) out = pid->out_limit;
    if (out < -pid->out_limit) out = -pid->out_limit;

    pid->prev_error = err;
    pid->target_rpm = target;
    pid->actual_rpm = actual;
    return out;
}

void Motor_SendJustFloat(float ch0, float ch1, float ch2, float ch3)
{
    float frame[4] = {ch0, ch1, ch2, ch3};
    static const uint8_t tail[4] = {0x00, 0x00, 0x80, 0x7F};
    /* Placeholder UART DMA transmit for STM32F407 USART1 */
    (void)frame;
    (void)tail;
}

void HardFault_TriggerTest(void)
{
    volatile uint32_t *bad_addr = (volatile uint32_t *)0x00000004U;
    *bad_addr = 0xDEADBEEFU;
}
