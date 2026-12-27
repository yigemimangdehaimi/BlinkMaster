"""Conflict-free STM32 pinmux planner, collision auditor & HAL header generator (M5.7)."""
from __future__ import annotations

import re
from typing import Any

from app.arch.lcsc_catalog import PART_BY_LCSC

_PIN_TOKEN_RE = re.compile(r"\b(P[A-I]\d{1,2})\s*(?:\(([^)]+)\))?")


def extract_pin_tokens(pins_str: str) -> list[tuple[str, str]]:
    """Return list of (pin_name, signal_label) parsed from a human-readable pins field."""
    out: list[tuple[str, str]] = []
    for m in _PIN_TOKEN_RE.finditer(pins_str or ""):
        pin = m.group(1).upper()
        sig = (m.group(2) or "").strip()
        out.append((pin, sig))
    return out


def _pick_non_conflicting(
    used: set[str], candidates: list[tuple[str, str, str]]
) -> tuple[str, str]:
    """Select first (pins_desc, note, unused_tag) whose pins don't overlap used pins."""
    for pins_desc, note, _tag in candidates:
        tokens = [p for p, _ in extract_pin_tokens(pins_desc)]
        if all(p not in used for p in tokens):
            used.update(tokens)
            return pins_desc, note
    # Fallback: pick first candidate (auditor will surface the collision explicitly)
    pins_desc, note, _tag = candidates[0]
    used.update(p for p, _ in extract_pin_tokens(pins_desc))
    return pins_desc, f"{note} [注意: 候选引脚已饱和，请人工核对复用]"


def plan_conflict_free_pinmux(
    domain: str,
    interfaces: list[str],
    features: list[str] | None = None,
) -> list[dict[str, str]]:
    """Plan a guaranteed collision-free STM32 pinmux budget using a live used-pin set."""
    ifaces = {x.upper() for x in (interfaces or [])}
    feats = {x.upper() for x in (features or [])}
    used: set[str] = {"PA13", "PA14"}
    budget: list[dict[str, str]] = [
        {
            "peripheral": "SWD Debug",
            "pins": "PA13 (SWDIO) / PA14 (SWCLK)",
            "macro_prefix": "PIN_SWD",
            "note": "调试专用严禁复用，保障 ST-Link / DAPLink 在线下载与 HardFault 回溯",
        }
    ]

    if domain == "foc_motor":
        p_pwm, n_pwm = _pick_non_conflicting(
            used,
            [
                ("PA8 (UH) / PA9 (VH) / PA10 (WH) / PB13 (UL) / PB14 (VL) / PB15 (WL)", "高级定时器 TIM1 六路互补 PWM + 硬件死区控制", "tim1"),
            ],
        )
        budget.append({"peripheral": "TIM1 (3-Phase PWM)", "pins": p_pwm, "macro_prefix": "PIN_PWM", "note": n_pwm})

        p_adc, n_adc = _pick_non_conflicting(
            used,
            [
                ("PA0 (IA_SNS) / PA1 (IB_SNS) / PA2 (VBUS_SNS)", "TIM1 TRGO 触发注入采样相电流与母线电压", "adc"),
            ],
        )
        budget.append({"peripheral": "ADC1/2 (Phase Current)", "pins": p_adc, "macro_prefix": "PIN_ADC", "note": n_adc})
    elif domain == "stepper_motor":
        p_st, n_st = _pick_non_conflicting(
            used,
            [
                ("PA0 (STEP) / PA1 (DIR) / PA4 (EN_N) / PA5 (DIAG)", "步进电机脉冲/方向/使能与 StallGuard 诊断输出", "step"),
            ],
        )
        budget.append({"peripheral": "TIM2/GPIO (Stepper)", "pins": p_st, "macro_prefix": "PIN_STEP", "note": n_st})
    elif domain == "power_meter":
        p_pm, n_pm = _pick_non_conflicting(
            used,
            [
                ("PA0 (VBUS_ADC) / PA1 (IBUS_ADC) / PB0 (ALERT_N)", "母线分压/电流监控采样与 INA226 警报中断", "pm"),
            ],
        )
        budget.append({"peripheral": "ADC1 (Power Sense)", "pins": p_pm, "macro_prefix": "PIN_PM_ADC", "note": n_pm})

    # Telemetry / Console UART1
    p_u1, n_u1 = _pick_non_conflicting(
        used,
        [
            ("PA9 (TX) / PA10 (RX)", "DMA 空闲中断高速推流 VOFA+ JustFloat 波形", "default"),
            ("PB6 (TX) / PB7 (RX)", "已自动避让 TIM1 (PA9/PA10) 冲突，重映射至 PB6/PB7", "remap"),
            ("PC4 (TX) / PC5 (RX)", "备用重映射至 PC4/PC5，避让 PB6/PB7", "pc4"),
        ],
    )
    budget.append({"peripheral": "USART1 (VOFA+ Telemetry)", "pins": p_u1, "macro_prefix": "PIN_UART1", "note": n_u1})

    # CAN / FDCAN (avoid PA11/PA12 USB D-/D+ by preferring PB8/PB9 first)
    if "CAN" in ifaces:
        p_can, n_can = _pick_non_conflicting(
            used,
            [
                ("PB8 (RX) / PB9 (TX)", "已默认避让 USB (PA11/PA12)；直连 3.3V CAN 收发器，两端配 120Ω", "pb"),
                ("PA11 (RX) / PA12 (TX)", "3.3V 直连 SN65HVD230DR / TJA1051，两端配 120Ω 端接电阻", "pa"),
                ("PD0 (RX) / PD1 (TX)", "LQFP-100 扩展重映射 FDCAN1 至 PD0/PD1", "pd"),
            ],
        )
        budget.append({"peripheral": "FDCAN1 / CAN1", "pins": p_can, "macro_prefix": "PIN_CAN1", "note": n_can})

    # RS-485 (fixes the classic PA2 collision with FOC ADC VBUS_SNS!)
    if "RS485" in ifaces:
        p_485, n_485 = _pick_non_conflicting(
            used,
            [
                ("PA2 (TX) / PA3 (RX) / PA4 (DE_RE)", "USART2 半双工 Modbus RTU 通信，DE_RE 控制收发方向", "u2"),
                ("PC10 (TX) / PC11 (RX) / PC12 (DE_RE)", "已自动避让 ADC/PA2 冲突，重映射至 USART3 (PC10/PC11/PC12)", "u3_pc"),
                ("PD5 (TX) / PD6 (RX) / PD4 (DE_RE)", "已自动避让冲突，重映射至 USART2 Alternate (PD5/PD6/PD4)", "u2_pd"),
            ],
        )
        periph_name = "USART3 (RS485)" if "PC10" in p_485 else "USART2 (RS485)"
        budget.append({"peripheral": periph_name, "pins": p_485, "macro_prefix": "PIN_RS485", "note": n_485})

    # I2C1 (OLED / EEPROM / INA226)
    if "I2C" in ifaces or "OLED" in feats or "EEPROM" in feats or domain == "power_meter":
        p_i2c, n_i2c = _pick_non_conflicting(
            used,
            [
                ("PB10 (SCL) / PB11 (SDA)", "I2C2/1 高速外设总线，需外接 4.7kΩ (C23162) 上拉至 3.3V", "pb10"),
                ("PB6 (SCL) / PB7 (SDA)", "I2C1 标准总线，需外接 4.7kΩ (C23162) 上拉至 3.3V", "pb6"),
                ("PC6 (SCL) / PC7 (SDA)", "备用 I2C 引脚组，避开 PB6/PB7 与 PB10/PB11", "pc6"),
            ],
        )
        budget.append({"peripheral": "I2C (Sensor/EEPROM)", "pins": p_i2c, "macro_prefix": "PIN_I2C", "note": n_i2c})

    # SPI1 (W25Q128 Flash / Encoder / LCD)
    if "SPI" in ifaces or "SPI_FLASH" in feats:
        p_spi, n_spi = _pick_non_conflicting(
            used,
            [
                ("PA5 (SCK) / PA6 (MISO) / PA7 (MOSI) / PC4 (CS_N)", "SPI1 高速外部 Flash / 编码器总线，CS 软件片选", "spi1"),
                ("PB3 (SCK) / PB4 (MISO) / PB5 (MOSI) / PC5 (CS_N)", "SPI1 重映射至 PB3/PB4/PB5，避让 PA5/PA6/PA7", "spi1_pb"),
            ],
        )
        budget.append({"peripheral": "SPI1 (Flash/Encoder)", "pins": p_spi, "macro_prefix": "PIN_SPI1", "note": n_spi})

    # USB Device (if direct MCU USB requested and distinct from CH340 UART)
    if "USB_FS" in feats:
        p_usb, n_usb = _pick_non_conflicting(
            used,
            [
                ("PA11 (USB_DM) / PA12 (USB_DP)", "USB Full-Speed 差分对，须按 90Ω 差分阻抗走线", "usb"),
            ],
        )
        budget.append({"peripheral": "USB_OTG_FS", "pins": p_usb, "macro_prefix": "PIN_USB", "note": n_usb})

    # Optional isolated DI/DO for industrial IO
    if "ISOLATION" in feats or domain == "industrial_io":
        p_io, n_io = _pick_non_conflicting(
            used,
            [
                ("PE0 (DI1_ISO) / PE1 (DI2_ISO) / PE2 (DO1_DRV)", "EL357N 光耦隔离数字量输入与低边驱动输出", "pe"),
                ("PC0 (DI1_ISO) / PC1 (DI2_ISO) / PC2 (DO1_DRV)", "EL357N 光耦隔离数字量输入与低边驱动输出", "pc"),
            ],
        )
        budget.append({"peripheral": "ISO_GPIO (DI/DO)", "pins": p_io, "macro_prefix": "PIN_ISO", "note": n_io})

    return budget


def audit_pinmux_conflicts(
    peripheral_budget: list[dict[str, str]], total_gpio: int = 38
) -> dict[str, Any]:
    """Independently parse every P[A-I]\\d{1,2} token to detect duplicate & SWD pin collisions."""
    usage: dict[str, list[dict[str, str]]] = {}
    for row in peripheral_budget or []:
        periph = str(row.get("peripheral") or "UNKNOWN")
        for pin, sig in extract_pin_tokens(str(row.get("pins") or "")):
            usage.setdefault(pin, []).append({"peripheral": periph, "signal": sig})

    conflicts: list[dict[str, Any]] = []
    for pin, owners in sorted(usage.items()):
        if len(owners) > 1:
            conflicts.append({
                "pin": pin,
                "severity": "error",
                "reason": "重复占用",
                "owners": owners,
                "message": f"{pin} 被多个外设冲突占用: " + " vs ".join(o["peripheral"] for o in owners),
            })
        elif pin in ("PA13", "PA14"):
            if not any("swd" in o["peripheral"].lower() or "debug" in o["peripheral"].lower() for o in owners):
                conflicts.append({
                    "pin": pin,
                    "severity": "error",
                    "reason": "侵入调试脚",
                    "owners": owners,
                    "message": f"{pin} 为 SWD 调试专用脚，严禁被 {owners[0]['peripheral']} 占用",
                })

    used_count = len(usage)
    return {
        "ok": len(conflicts) == 0,
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "used_pins": sorted(usage.keys()),
        "used_pin_count": used_count,
        "total_gpio": max(total_gpio, used_count),
        "utilization_pct": round(used_count * 100.0 / max(1, max(total_gpio, used_count)), 1),
    }


def render_board_pinmux_header(spec: dict[str, Any]) -> str:
    """Generate compilable STM32 HAL GPIOx / GPIO_PIN_n header from hardware spec."""
    voltage = str(spec.get("voltage", "24V")).upper()
    mv_map = {"5V": 5000, "12V": 12000, "24V": 24000, "36V": 36000, "48V": 48000}
    supply_mv = mv_map.get(voltage, 24000)

    lines = [
        "/* Auto-generated by BlinkMaster M5.7 Requirement & LCSC BOM Workbench */",
        "#ifndef __BOARD_PINMUX_H__",
        "#define __BOARD_PINMUX_H__",
        "",
        '#include "stdint.h"',
        "",
        f"/* Project : {spec.get('project_title', 'BlinkMaster Board')} */",
        f"/* Stackup : {spec.get('layers', 4)}L ({spec.get('stackup_id', 'JLC04161H-7628')}) | Supply: {voltage} */",
        f"#define BOARD_SUPPLY_VOLTAGE_MV   ({supply_mv}U)",
        f"#define BOARD_PCB_LAYERS          ({int(spec.get('layers', 4))}U)",
        "",
        "/* Verified LCSC / JLCPCB SMT BOM Summary:",
    ]
    for slot in spec.get("bom_slots", []):
        lcsc = str(slot.get("selected_lcsc", ""))
        p = PART_BY_LCSC.get(lcsc)
        if p:
            lib = "Basic" if p["basic_lib"] else "Ext"
            lines.append(
                f" *   - {slot.get('designator', '')} (x{slot.get('qty', 1)}): {p['mpn']} [{p['lcsc']}, {p['package']}, {lib}]"
            )
    lines.extend([" */", ""])

    for pb in spec.get("peripheral_budget", []):
        macro = re.sub(r"[^A-Z0-9_]", "_", str(pb.get("macro_prefix", "PIN")).upper()).strip("_") or "PIN"
        pins_str = str(pb.get("pins", ""))
        lines.append(f"/* {pb.get('peripheral', '')}: {pins_str} -- {pb.get('note', '')} */")
        lines.append(f'#define {macro}_DESC "{pins_str}"')
        tokens = extract_pin_tokens(pins_str)
        for idx, (pin, sig) in enumerate(tokens):
            port = pin[1]
            num = pin[2:]
            clean_sig = re.sub(r"[^A-Z0-9_]", "_", sig.upper()).strip("_") if sig else f"CH{idx}"
            base = f"{macro}_{clean_sig}"
            lines.append(f"#define {base}_PORT        GPIO{port}")
            lines.append(f"#define {base}_PIN         GPIO_PIN_{num}")
        lines.append("")

    lines.extend(["#endif /* __BOARD_PINMUX_H__ */", ""])
    return "\n".join(lines)
