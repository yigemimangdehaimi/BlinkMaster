---
name: pid-auto-tuning
description: Automated closed-loop motor/power PID step-response capture, SciPy overshoot/settling analysis, and damped gain tuning for STM32 firmware.
---

# PID Auto-Tuning Workflow (BlinkMaster)

1. Trigger a step stimulus (`step <target_rpm>`) and capture 1.2s–2.0s of multi-channel waveform via `telemetry_capture_waveform`.
2. Inspect deterministic SciPy metrics:
   - `overshoot_pct`: target `< 8%` for speed loops (`< 5%` for voltage loops).
   - `settling_time_2pct_ms`: minimize without inducing oscillation.
   - `steady_state_error`: eliminate with balanced `Ki`.
3. If `overshoot_pct > 15%`, reduce `Kp` by `20%–35%`, increase `Kd` by `30%–50%`, and slightly soften `Ki`.
4. Propose the updated parameters in `Control/pid_motor.c` using `ide_propose_code_patch` so the engineer reviews the red/green diff in Monaco DiffEditor before saving or flashing.
