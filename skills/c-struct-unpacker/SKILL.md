---
name: c-struct-unpacker
description: Convert C packed telemetry struct headers into declarative binary frame decoder schemas compatible with VOFA+ and BlinkMaster Serial Hub.
---

# C Struct Binary Frame Unpacker

1. Read the C header defining `typedef struct __attribute__((packed))`.
2. Map C scalar types (`uint8_t`, `uint16_t`, `int16_t`, `uint32_t`, `float`, `double`) into little-endian `struct` format characters (`<B`, `<H`, `<h`, `<I`, `<f`, `<d`).
3. Verify byte offsets match the MCU packet checksum rule (`Sum8` or `CRC8-Maxim`).
4. Register the unpacker schema with `serial_hub` for real-time 60fps `uPlot` plotting.
