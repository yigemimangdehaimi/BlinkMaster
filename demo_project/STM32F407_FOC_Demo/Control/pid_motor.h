#ifndef __PID_MOTOR_H__
#define __PID_MOTOR_H__

#include <stdint.h>

typedef struct {
    float kp;
    float ki;
    float kd;
    float target_rpm;
    float actual_rpm;
    float integral;
    float prev_error;
    float out_limit;
} PID_Controller_t;

typedef struct __attribute__((packed)) {
    uint16_t head;
    float target_rpm;
    float actual_rpm;
    float iq_amp;
    float vbus_v;
    uint8_t crc8;
} MotorTelemetry_t;

void PID_Init(PID_Controller_t *pid, float kp, float ki, float kd);
float PID_Update(PID_Controller_t *pid, float target, float actual, float dt);
void Motor_SendJustFloat(float ch0, float ch1, float ch2, float ch3);
void HardFault_TriggerTest(void);

#endif /* __PID_MOTOR_H__ */
