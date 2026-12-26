---
name: jlc-stackup-spice
description: Run in-memory libngspice-0.dll transient/AC circuit simulations and JLCPCB 4-layer stackup (JLC04161H-7628 / 3313) impedance checks.
---

# JLCPCB Stackup & SPICE Verification

1. For single-ended `50 Ohm`, USB `90 Ohm` differential, or Ethernet `100 Ohm` differential pairs, select the exact JLCPCB stackup (`JLC04161H-7628`, `JLC04161H-3313`, or `2L-1.6mm`).
2. Verify power-stage LC filters, RC snubbers, and load transients using `sim_run_spice_or_stackup` (real `libngspice-0.dll` kernel).
3. Cross-audit `.ioc` pinmux files against exported netlists to catch TX-to-TX swaps, missing I2C pull-ups, and SWD pin conflicts before ordering PCBs.
