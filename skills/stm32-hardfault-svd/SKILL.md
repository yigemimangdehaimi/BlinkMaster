---
name: stm32-hardfault-svd
description: Decode Cortex-M4/M7 HardFault stack frames (PC, LR, CFSR, HFSR, BFAR) with arm-none-eabi-addr2line and CMSIS-SVD register meanings.
---

# STM32 HardFault Diagnosis

1. Extract `PC`, `LR`, `CFSR`, `HFSR`, and `BFAR` from `telemetry_query_serial_logs`.
2. Invoke `mcu_build_or_decode_fault(action="decode_fault", ...)`.
3. Map `CFSR` bits:
   - `0x00008200` (`PRECISERR` + `BFARVALID`): exact invalid data memory access at `BFAR`.
   - `0x00000001` (`IACCVIOL`): illegal instruction fetch.
   - `0x00010000` (`UNDEFINSTR`): corrupted code or wrong Thumb bit.
4. Highlight the exact source line in Monaco Editor and inspect pointer/bounds safety before proposing a patch.
