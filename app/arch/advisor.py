"""Requirement decomposition, pinmux budgeting, and JLCPCB SMT BOM exporter (M3)."""
from __future__ import annotations

import copy
import csv
import io
import json
import re
from pathlib import Path
from typing import Any

from app.arch.lcsc_catalog import PART_BY_LCSC, search_lcsc_catalog
from app.code_ide import CodeIdeEngine


def _infer_voltage(low: str, constraints: dict[str, Any]) -> str:
    v = str(constraints.get("voltage") or "").strip().upper()
    if v in ("5V", "12V", "24V", "36V"):
        return v
    if any(k in low for k in ("36v", "48v")):
        return "36V"
    if "24v" in low:
        return "24V"
    if "12v" in low:
        return "12V"
    return "5V"


def _infer_interfaces(low: str, constraints: dict[str, Any]) -> list[str]:
    if isinstance(constraints.get("interfaces"), list) and constraints["interfaces"]:
        return [str(x).upper() for x in constraints["interfaces"]]
    found: list[str] = []
    if any(k in low for k in ("can", "fdcan", "canopen")):
        found.append("CAN")
    if any(k in low for k in ("485", "modbus")):
        found.append("RS485")
    if any(k in low for k in ("usb", "type-c", "typec", "串口", "ch340")):
        found.append("USB")
    if any(k in low for k in ("i2c", "oled", "eeprom", "mpu", "ina226", "编码器")):
        found.append("I2C")
    return found or ["USB", "I2C"]


def _build_slot(slot_id: str, role: str, designator: str, qty: int, primary_lcsc: str, alt_lcscs: list[str], reason: str) -> dict[str, Any]:
    cand_codes = [primary_lcsc] + [c for c in alt_lcscs if c != primary_lcsc and c in PART_BY_LCSC]
    candidates = [copy.deepcopy(PART_BY_LCSC[c]) for c in cand_codes if c in PART_BY_LCSC]
    return {"slot_id": slot_id, "role": role, "designator": designator, "qty": qty, "selected_lcsc": primary_lcsc, "reason": reason, "candidates": candidates}


def _compute_summary(slots: list[dict[str, Any]]) -> dict[str, Any]:
    total_cost = 0.0
    basic_cnt = 0
    for s in slots:
        p = PART_BY_LCSC.get(s["selected_lcsc"])
        if not p:
            continue
        total_cost += float(p["price_cny"]) * int(s.get("qty", 1))
        if p["basic_lib"]:
            basic_cnt += 1
    total_unique = len(slots)
    return {
        "total_unique_parts": total_unique,
        "basic_lib_count": basic_cnt,
        "basic_lib_ratio_pct": round(basic_cnt * 100.0 / max(1, total_unique), 1),
        "estimated_bom_cny": round(total_cost, 2),
    }


class RequirementBomAdvisor:
    def __init__(self) -> None:
        self.active_spec: dict[str, Any] | None = None

    def search_catalog(self, query: str = "", category: str | None = None, basic_only: bool = False) -> list[dict[str, Any]]:
        return search_lcsc_catalog(query=query, category=category, basic_only=basic_only)

    def decompose_requirement(self, requirement: str, constraints: dict[str, Any] | None = None) -> dict[str, Any]:
        req = (requirement or "").strip() or "设计一块 24V 15A 带 CAN 与 Type-C 的无刷电机 FOC 驱动板"
        cons = constraints or {}
        low = req.lower()

        is_foc = any(k in low for k in ("foc", "电机", "电调", "bldc", "brushless", "无刷", "drv", "mos"))
        is_ind = any(k in low for k in ("工业", "网关", "传感器", "485", "modbus", "plc", "采集"))
        domain = "foc_motor" if is_foc else ("industrial_io" if is_ind else "general_mcu")

        voltage = _infer_voltage(low, cons)
        interfaces = _infer_interfaces(low, cons)
        if is_foc and "CAN" not in interfaces and "can" in low:
            interfaces.append("CAN")
        if "USB" not in interfaces and not cons.get("interfaces"):
            interfaces.append("USB")

        raw_layers = cons.get("layers")
        if raw_layers in (2, 4, "2", "4"):
            layers = int(raw_layers)
        else:
            layers = 4 if (is_foc or "CAN" in interfaces or voltage in ("24V", "36V")) else 2
        stackup_id = "JLC04161H-7628" if layers == 4 else "JLC0216-1.6mm"

        if domain == "foc_motor":
            mcu_slot = _build_slot("mcu", "主控 MCU", "U1", 1, "C529355", ["C529361", "C15739"], "内置 CORDIC/FMAC 数学加速与互补高级定时器 TIM1，直驱三相 FOC 控制环")
            title = "无刷电机 FOC 驱动板"
        elif domain == "industrial_io":
            mcu_slot = _build_slot("mcu", "主控 MCU", "U1", 1, "C529361", ["C15739", "C8734"], "3x FDCAN 与多路 UART/DMA 兼顾工业现场 RS485/CAN 协议并发")
            title = "工业多总线采集与控制板"
        else:
            mcu_slot = _build_slot("mcu", "主控 MCU", "U1", 1, "C15739", ["C529355", "C8734"], "资源充裕 (512KB Flash / 192KB SRAM)，适合通用嵌入式控制与快速原型验证")
            title = "STM32 通用嵌入式控制板"

        slots: list[dict[str, Any]] = [mcu_slot]
        power_tree: list[dict[str, str]] = []
        if voltage in ("12V", "24V", "36V"):
            slots.append(_build_slot("buck", f"主降压 DC-DC ({voltage}→5V/12V)", "U2", 1, "C9864", [], "宽压 5.5–36V 输入，3A 输出裕量充足，属于嘉立创 SMT 基础库免换料费"))
            power_tree.append({"stage": f"{voltage} 输入总线", "rail": f"VIN ({voltage})", "part": "保险丝/TVS + TPS5430DDAR (C9864)", "note": "建议 24V 输入预留 40V 裕量滤波电解电容"})
            power_tree.append({"stage": "二级降压", "rail": "5V / 12V 辅助轨", "part": "TPS5430DDAR (C9864)", "note": "供栅极预驱/USB 逻辑与后级 LDO"})

        ldo_primary = "C82942" if domain == "foc_motor" else "C6186"
        ldo_alts = ["C6186"] if ldo_primary == "C82942" else ["C82942"]
        slots.append(_build_slot("ldo", "3.3V 系统稳压 LDO", "U3", 1, ldo_primary, ldo_alts, "为 MCU VDD/VDDA 提供干净 3.3V 电源（基础库器件，零换料费）"))
        power_tree.append({"stage": "数字/模拟供电", "rail": "3.3V_MCU / VDDA", "part": f"{PART_BY_LCSC[ldo_primary]['mpn']} ({ldo_primary})", "note": "建议 VDDA 经磁珠与 100nF+10uF 独立滤波"})

        if domain == "foc_motor":
            slots.append(_build_slot("gate_driver", "三相半桥预驱 IC", "U4", 1, "C97683", [], "FD6288T 集成自举与死区保护，适合 24V–48V BLDC/FOC 驱动"))
            slots.append(_build_slot("current_sense", "低/高端电流采样运放", "U5", 2, "C129949", [], "INA240 具备强 PWM 共模抑制，用于相电流闭环 ADC 采集"))
        else:
            slots.append(_build_slot("mos_switch", "外设低边驱动 N-MOS", "Q1", 2, "C20917", [], "AO3400A 基础库管，可用于继电器/蜂鸣器/风扇 PWM 控制"))

        if "CAN" in interfaces:
            slots.append(_build_slot("can_phy", "CAN 总线收发器", "U6", 1, "C12084", [], "3.3V 直连 MCU FDCAN/bxCAN，无需额外 5V 电平转换"))
        if "RS485" in interfaces:
            slots.append(_build_slot("rs485_phy", "RS-485 总线收发器", "U7", 1, "C8963", [], "工业半双工 Modbus RTU 通信，注意端接 120Ω 匹配电阻"))
        if "USB" in interfaces:
            slots.append(_build_slot("usb_uart", "USB 转串口调试桥", "U8", 1, "C84681", ["C2977777"], "CH340C 免晶振基础库直连 VOFA+ 与点灯大师高速串口示波器"))
            slots.append(_build_slot("usb_conn", "USB Type-C 母座", "J1", 1, "C165948", [], "16P 标准母座，需为 CC1/CC2 各挂一颗 5.1kΩ 下拉电阻"))
            slots.append(_build_slot("esd", "接口 ESD/TVS 保护", "D1", 1, "C7519", [], "保护 USB D+/D- 免受插拔静电击穿"))

        slots.append(_build_slot("cap_100nf", "去耦电容 100nF (0402)", "C1-C12", 12, "C1525", [], "MCU 每个 VDD/VDDA 脚就近摆放 100nF 陶瓷电容（基础库）"))
        slots.append(_build_slot("cap_10uf", "储能电容 10uF/25V (0805)", "C13-C16", 4, "C15850", [], "Buck/LDO 输入输出主去耦电容（基础库）"))
        if "USB" in interfaces:
            slots.append(_build_slot("res_cc", "Type-C CC 下拉 5.1kΩ", "R1-R2", 2, "C25905", [], "确保 C-to-C 线缆正常识别 5V 供电（基础库）"))
        slots.append(_build_slot("res_pullup", "I2C/控制上拉 4.7kΩ", "R3-R6", 4, "C23162", [], "预防 I2C 悬空死锁与开漏信号失真（基础库）"))

        peripheral_budget: list[dict[str, str]] = [
            {"peripheral": "SWD Debug", "pins": "PA13 (SWDIO) / PA14 (SWCLK)", "macro_prefix": "PIN_SWD", "note": "严禁复用，确保 ST-Link / DAPLink 在线调试与崩溃回溯"},
        ]
        if domain == "foc_motor":
            peripheral_budget.append({"peripheral": "TIM1 (3-Phase PWM)", "pins": "PA8/PA9/PA10 (UH/VH/WH), PB13/PB14/PB15 (UL/VL/WL)", "macro_prefix": "PIN_PWM", "note": "高级定时器互补 PWM + 硬件死区"})
            peripheral_budget.append({"peripheral": "ADC1/2 (Phase Current)", "pins": "PA0 (IA_SNS) / PA1 (IB_SNS) / PA2 (VBUS_SNS)", "macro_prefix": "PIN_ADC", "note": "TIM1 TRGO 触发注入采样，避开开关振铃"})
            peripheral_budget.append({"peripheral": "USART1 (VOFA+ Telemetry)", "pins": "PB6 (TX) / PB7 (RX)", "macro_prefix": "PIN_UART1", "note": "已自动避让 TIM1 (PA9/PA10) 冲突，重映射至 PB6/PB7"})
        else:
            peripheral_budget.append({"peripheral": "USART1 (VOFA+ Telemetry)", "pins": "PA9 (TX) / PA10 (RX)", "macro_prefix": "PIN_UART1", "note": "DMA 循环/空闲中断高速推流 JustFloat 波形"})
        if "CAN" in interfaces:
            peripheral_budget.append({"peripheral": "FDCAN1 / CAN1", "pins": "PA11 (RX) / PA12 (TX)" if domain != "industrial_io" else "PB8 (RX) / PB9 (TX)", "macro_prefix": "PIN_CAN1", "note": "3.3V 直连 SN65HVD230DR；总线两端需 120Ω 端接电阻"})
        if "RS485" in interfaces:
            peripheral_budget.append({"peripheral": "USART2 (RS485)", "pins": "PA2 (TX) / PA3 (RX) / PA4 (DE_RE)", "macro_prefix": "PIN_RS485", "note": "半双工收发方向脚 DE_RE"})
        if "I2C" in interfaces:
            peripheral_budget.append({"peripheral": "I2C1", "pins": "PB10 (SCL) / PB11 (SDA)" if domain == "foc_motor" else "PB6 (SCL) / PB7 (SDA)", "macro_prefix": "PIN_I2C1", "note": "需外接 4.7kΩ (C23162) 上拉至 3.3V"})

        clarifying_questions = [
            {"id": "voltage", "label": "确认供电电压范围", "options": ["5V", "12V", "24V", "36V"], "default": voltage},
            {"id": "layers", "label": "PCB 目标层数与叠层", "options": ["4层 JLC04161H-7628", "2层 JLC0216-1.6mm"], "default": f"{layers}层 {stackup_id}"},
            {"id": "interfaces", "label": "必选外部通信总线", "options": ["CAN", "RS485", "USB", "I2C"], "default": ", ".join(interfaces)},
            {"id": "smt", "label": "SMT 贴片成本策略", "options": ["优先嘉立创基础库", "性能优先"], "default": "优先嘉立创基础库"},
        ]

        return {
            "ok": True,
            "project_title": title,
            "requirement": req,
            "domain": domain,
            "voltage": voltage,
            "interfaces": interfaces,
            "layers": layers,
            "stackup_id": stackup_id,
            "clarifying_questions": clarifying_questions,
            "power_tree": power_tree,
            "peripheral_budget": peripheral_budget,
            "bom_slots": slots,
            "summary": _compute_summary(slots),
        }

    def commit_hardware_spec(self, ide: CodeIdeEngine, spec: dict[str, Any], selected_overrides: dict[str, str] | None = None) -> dict[str, Any]:
        final_spec = copy.deepcopy(spec)
        overrides = selected_overrides or {}
        for slot in final_spec.get("bom_slots", []):
            sid = slot.get("slot_id")
            if sid in overrides and overrides[sid] in PART_BY_LCSC:
                slot["selected_lcsc"] = overrides[sid]
        final_spec["summary"] = _compute_summary(final_spec.get("bom_slots", []))

        root = Path(ide.workspace_root)
        hw_dir = root / "Hardware"
        hw_dir.mkdir(parents=True, exist_ok=True)
        spec_path = hw_dir / "hardware_spec.json"
        spec_path.write_text(json.dumps(final_spec, ensure_ascii=False, indent=2), encoding="utf-8")

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for slot in final_spec.get("bom_slots", []):
            part = PART_BY_LCSC.get(slot["selected_lcsc"])
            if part:
                writer.writerow([part["mpn"], slot.get("designator", ""), part["package"], part["lcsc"]])
        bom_path = hw_dir / "BOM_JLCPCB_SMT.csv"
        bom_path.write_text(buf.getvalue(), encoding="utf-8")

        header_lines = [
            "/* Auto-generated by BlinkMaster M3 Requirement & LCSC BOM Wizard */",
            "#ifndef __BOARD_PINMUX_H__",
            "#define __BOARD_PINMUX_H__",
            "",
            f"/* Project: {final_spec.get('project_title', 'BlinkMaster Board')} */",
            f"/* Stackup: {final_spec.get('layers', 4)}L ({final_spec.get('stackup_id', 'JLC04161H-7628')}) | Supply: {final_spec.get('voltage', '24V')} */",
            "/* Selected LCSC BOM Summary:",
        ]
        for slot in final_spec.get("bom_slots", []):
            p = PART_BY_LCSC.get(slot["selected_lcsc"])
            if p:
                header_lines.append(f" *   - {slot.get('designator', '')}: {p['mpn']} ({p['lcsc']}, {p['package']}, {'Basic' if p['basic_lib'] else 'Ext'})")
        header_lines.extend([" */", ""])
        for pb in final_spec.get("peripheral_budget", []):
            macro = re.sub(r"[^A-Z0-9_]", "_", str(pb.get("macro_prefix", "PIN")).upper())
            header_lines.extend([f"/* {pb.get('peripheral')}: {pb.get('pins')} -- {pb.get('note')} */", f'#define {macro}_DESC "{pb.get("pins")}"', ""])
        header_lines.extend(["#endif /* __BOARD_PINMUX_H__ */", ""])

        patch = ide.stage_patch(
            rel_path="User/board_pinmux.h",
            proposed_content="\n".join(header_lines),
            title=f"生成软硬件引脚契约头文件 ({final_spec.get('project_title', '')})",
            summary=f"已导出 {len(final_spec.get('bom_slots', []))} 类立创器件至 Hardware/BOM_JLCPCB_SMT.csv，推荐叠层 {final_spec.get('stackup_id')}，基础库占比 {final_spec['summary']['basic_lib_ratio_pct']}%",
        )
        self.active_spec = final_spec
        return {
            "ok": True,
            "spec_path": str(spec_path.relative_to(root)).replace("\\", "/"),
            "bom_path": str(bom_path.relative_to(root)).replace("\\", "/"),
            "summary": final_spec["summary"],
            "patch": patch,
            "hardware_spec": final_spec,
        }
