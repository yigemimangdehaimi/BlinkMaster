"""Requirement decomposition, topology/DFM builder & JLCPCB SMT BOM advisor (M5.7)."""
from __future__ import annotations

import copy
import csv
import io
import json
from pathlib import Path
from typing import Any

from app.arch.lcsc_catalog import CATEGORY_LABELS, PART_BY_LCSC, search_lcsc_catalog
from app.arch.lcsc_live_client import refresh_bom_live
from app.arch.pinmux_planner import (
    audit_pinmux_conflicts,
    plan_conflict_free_pinmux,
    render_board_pinmux_header,
)
from app.code_ide import CodeIdeEngine

JLC_EXTENDED_FEEDER_FEE_CNY = 20.0
DOMAIN_LABELS = {
    "foc_motor": "无刷电机 FOC 驱动板",
    "stepper_motor": "静音步进电机控制器",
    "industrial_io": "工业多总线采集与控制板",
    "iot_wireless": "ESP32-S3 物联网无线主控板",
    "power_meter": "高精度功率/电源监测板",
    "general_mcu": "STM32 通用嵌入式控制板",
}


def _infer_domain(low: str) -> str:
    if any(k in low for k in ("esp32", "wifi", "ble", "蓝牙", "无线", "物联网", "iot")):
        return "iot_wireless"
    if any(k in low for k in ("步进", "stepper", "tmc2209", "drv8833", "3d打印", "云台")):
        return "stepper_motor"
    if any(k in low for k in ("foc", "无刷", "电调", "bldc", "brushless", "fd6288", "drv8313")):
        return "foc_motor"
    if any(k in low for k in ("功率", "功耗", "电量", "ina226", "电压监控", "采样板")):
        return "power_meter"
    if any(k in low for k in ("工业", "网关", "传感器", "485", "modbus", "plc", "采集", "隔离")):
        return "industrial_io"
    return "general_mcu"


def _infer_voltage(low: str, cons: dict[str, Any]) -> str:
    v = str(cons.get("voltage") or "").strip().upper()
    if v in ("5V", "12V", "24V", "36V"):
        return v
    if any(k in low for k in ("36v", "48v")):
        return "36V"
    if "24v" in low:
        return "24V"
    if "12v" in low:
        return "12V"
    return "5V"


def _infer_interfaces(low: str, cons: dict[str, Any]) -> list[str]:
    if isinstance(cons.get("interfaces"), list) and cons["interfaces"]:
        return [str(x).upper() for x in cons["interfaces"]]
    found: list[str] = []
    if any(k in low for k in ("can", "fdcan", "canopen")):
        found.append("CAN")
    if any(k in low for k in ("485", "modbus")):
        found.append("RS485")
    if any(k in low for k in ("usb", "type-c", "typec", "串口", "ch340")):
        found.append("USB")
    if any(k in low for k in ("i2c", "oled", "eeprom", "mpu", "ina226", "编码器")):
        found.append("I2C")
    if any(k in low for k in ("spi", "w25q", "flash", "sd卡", "lcd")):
        found.append("SPI")
    return found or ["USB", "I2C"]


def _slot(slot_id: str, role: str, designator: str, qty: int, primary: str, alts: list[str], reason: str) -> dict[str, Any]:
    codes = [primary] + [c for c in alts if c != primary and c in PART_BY_LCSC]
    return {
        "slot_id": slot_id,
        "role": role,
        "designator": designator,
        "qty": qty,
        "selected_lcsc": primary,
        "reason": reason,
        "candidates": [copy.deepcopy(PART_BY_LCSC[c]) for c in codes if c in PART_BY_LCSC],
    }


def _compute_summary(slots: list[dict[str, Any]]) -> dict[str, Any]:
    total_cost = 0.0
    basic_cnt = 0
    ext_cnt = 0
    total_placements = 0
    for s in slots:
        p = PART_BY_LCSC.get(s.get("selected_lcsc", ""))
        qty = max(1, int(s.get("qty", 1)))
        total_placements += qty
        if not p:
            continue
        total_cost += float(p["price_cny"]) * qty
        if p["basic_lib"]:
            basic_cnt += 1
        else:
            ext_cnt += 1
    unique = len(slots)
    feeder_fee = round(ext_cnt * JLC_EXTENDED_FEEDER_FEE_CNY, 2)
    return {
        "total_unique_parts": unique,
        "total_placements": total_placements,
        "basic_lib_count": basic_cnt,
        "extended_lib_count": ext_cnt,
        "basic_lib_ratio_pct": round(basic_cnt * 100.0 / max(1, unique), 1),
        "estimated_bom_cny": round(total_cost, 2),
        "estimated_jlc_feeder_fee_cny": feeder_fee,
        "estimated_total_smt_cny": round(total_cost + feeder_fee, 2),
    }


def _build_topology_graph(domain: str, voltage: str, interfaces: list[str], slots: list[dict[str, Any]]) -> dict[str, Any]:
    def _lbl(slot_id: str, fallback: str) -> str:
        s = next((x for x in slots if x.get("slot_id") == slot_id), None)
        p = PART_BY_LCSC.get((s or {}).get("selected_lcsc", ""))
        return p["mpn"] if p else fallback

    nodes: list[dict[str, str]] = [{"id": "vin", "label": f"输入 {voltage}", "sub": "TVS/防反接", "group": "power"}]
    edges: list[dict[str, str]] = []
    if voltage != "5V":
        nodes.append({"id": "buck", "label": "Buck 降压", "sub": _lbl("buck", "TPS5430DDAR"), "group": "power"})
        edges.append({"from": "vin", "to": "buck", "label": f"{voltage}→5V"})
        nodes.append({"id": "ldo", "label": "3.3V LDO", "sub": _lbl("ldo", "ME6211C33"), "group": "power"})
        edges.append({"from": "buck", "to": "ldo", "label": "5V→3.3V"})
    else:
        nodes.append({"id": "ldo", "label": "3.3V LDO", "sub": _lbl("ldo", "AMS1117-3.3"), "group": "power"})
        edges.append({"from": "vin", "to": "ldo", "label": "5V→3.3V"})

    nodes.append({"id": "mcu", "label": "主控 MCU", "sub": _lbl("mcu", "STM32"), "group": "mcu"})
    edges.append({"from": "ldo", "to": "mcu", "label": "VDD/VDDA"})

    if domain == "foc_motor":
        nodes.append({"id": "drv", "label": "三相预驱/功率", "sub": _lbl("gate_driver", "FD6288T"), "group": "act"})
        nodes.append({"id": "sns", "label": "相电流采样", "sub": _lbl("current_sense", "INA240"), "group": "act"})
        edges.append({"from": "mcu", "to": "drv", "label": "TIM1 6xPWM"})
        edges.append({"from": "sns", "to": "mcu", "label": "ADC1/2"})
    elif domain == "stepper_motor":
        nodes.append({"id": "drv", "label": "步进驱动器", "sub": _lbl("stepper_drv", "TMC2209"), "group": "act"})
        edges.append({"from": "mcu", "to": "drv", "label": "STEP/DIR"})
    elif domain == "power_meter":
        nodes.append({"id": "sns", "label": "功率监控", "sub": _lbl("ina226", "INA226"), "group": "act"})
        edges.append({"from": "sns", "to": "mcu", "label": "I2C/ALERT"})

    if "CAN" in interfaces:
        nodes.append({"id": "can", "label": "CAN 总线", "sub": _lbl("can_phy", "SN65HVD230"), "group": "io"})
        edges.append({"from": "mcu", "to": "can", "label": "FDCAN"})
    if "RS485" in interfaces:
        nodes.append({"id": "rs485", "label": "RS-485", "sub": _lbl("rs485_phy", "SP3485EN"), "group": "io"})
        edges.append({"from": "mcu", "to": "rs485", "label": "UART+DE"})
    if "USB" in interfaces:
        nodes.append({"id": "usb", "label": "USB-C 调试", "sub": _lbl("usb_uart", "CH340C"), "group": "io"})
        edges.append({"from": "mcu", "to": "usb", "label": "USART1"})
    if any(x.get("slot_id") == "spi_flash" for x in slots):
        nodes.append({"id": "flash", "label": "SPI Flash", "sub": _lbl("spi_flash", "W25Q128"), "group": "mem"})
        edges.append({"from": "mcu", "to": "flash", "label": "SPI1"})
    return {"nodes": nodes, "edges": edges}


def _build_dfm_checklist(layers: int, voltage: str, interfaces: list[str], domain: str) -> list[dict[str, Any]]:
    items = [
        {"id": "decouple", "level": "must", "text": "每个 MCU VDD/VDDA 引脚就近摆放 100nF (0402) 去耦电容，回流地过孔 ≤ 1.5mm", "checked": True},
        {"id": "swd", "level": "must", "text": "预留 1.27mm/2.54mm SWD 调试排针（PA13/PA14/NRST/3V3/GND）便于烧录与 HardFault 回溯", "checked": True},
        {"id": "stackup", "level": "warn", "text": f"当前采用 {layers} 层板；电源大电流路径铜宽建议 ≥ 1.0mm，必要时开窗加锡", "checked": False},
    ]
    if "USB" in interfaces:
        items.append({"id": "usb_cc", "level": "must", "text": "Type-C CC1/CC2 必须各挂一颗 5.1kΩ (C25905) 下拉至 GND，否则 C-to-C 线无供电", "checked": True})
    if "CAN" in interfaces or "RS485" in interfaces:
        items.append({"id": "bus_120", "level": "warn", "text": "CAN / RS485 总线两端需预留 120Ω (C22787) 端接电阻焊盘与跳帽", "checked": False})
    if voltage in ("24V", "36V"):
        items.append({"id": "surge", "level": "must", "text": f"{voltage} 输入端靠近接插件放置 SMBJ24CA 浪涌 TVS 与 40V+ 耐压滤波电容", "checked": False})
    if domain == "foc_motor":
        items.append({"id": "kelvin", "level": "must", "text": "相电流采样电阻 (5mΩ 2512) 必须走 Kelvin 四线差分回 INA240，避开功率开关回路", "checked": False})
    return items


class RequirementBomAdvisor:
    def __init__(self) -> None:
        self.active_spec: dict[str, Any] | None = None

    def search_catalog(self, query: str = "", category: str | None = None, basic_only: bool = False) -> list[dict[str, Any]]:
        return search_lcsc_catalog(query=query, category=category, basic_only=basic_only)

    def category_labels(self) -> dict[str, str]:
        return dict(CATEGORY_LABELS)

    def recalculate_spec(self, spec: dict[str, Any], selected_overrides: dict[str, str] | None = None) -> dict[str, Any]:
        out = copy.deepcopy(spec)
        overrides = selected_overrides or {}
        for slot in out.get("bom_slots", []):
            sid = slot.get("slot_id")
            if sid in overrides and overrides[sid] in PART_BY_LCSC:
                slot["selected_lcsc"] = overrides[sid]
        out["summary"] = _compute_summary(out.get("bom_slots", []))
        out["pin_audit"] = audit_pinmux_conflicts(out.get("peripheral_budget") or [])
        out["topology_graph"] = _build_topology_graph(
            str(out.get("domain", "general_mcu")),
            str(out.get("voltage", "24V")),
            list(out.get("interfaces") or []),
            list(out.get("bom_slots") or []),
        )
        out["header_preview"] = render_board_pinmux_header(out)
        return out

    def decompose_requirement(self, requirement: str, constraints: dict[str, Any] | None = None) -> dict[str, Any]:
        req = (requirement or "").strip() or "设计一块 24V 15A 带 CAN 与 Type-C 的无刷电机 FOC 驱动板"
        cons = constraints or {}
        low = req.lower()
        domain = _infer_domain(low)
        voltage = _infer_voltage(low, cons)
        interfaces = _infer_interfaces(low, cons)
        features = [str(x).upper() for x in (cons.get("features") or [])]
        strategy = str(cons.get("strategy") or "basic_first").lower()
        if "USB" not in interfaces and not cons.get("interfaces"):
            interfaces.append("USB")

        raw_layers = cons.get("layers")
        layers = int(raw_layers) if raw_layers in (2, 4, "2", "4") else (4 if (domain == "foc_motor" or "CAN" in interfaces or voltage in ("24V", "36V")) else 2)
        stackup_id = str(cons.get("stackup_id") or ("JLC04161H-7628" if layers == 4 else "JLC0216-1.6mm"))

        mcu_map = {
            "foc_motor": ("C529355", ["C529361", "C15739", "C117347"], "内置 CORDIC/FMAC 数学加速与互补 TIM1，直驱三相 FOC 控制环"),
            "stepper_motor": ("C529336", ["C8734", "C8324"], "低成本 64MHz Cortex-M0+ 多定时器驱动静音步进电机与归零检测"),
            "industrial_io": ("C529361", ["C15739", "C117347", "C8324"], "3x FDCAN 与多路 UART/DMA 兼顾工业现场 RS485/CAN 并发"),
            "iot_wireless": ("C2913202", ["C15739", "C529336"], "双核 Wi-Fi 4 + BLE 5.0 模组，16MB Flash + 8MB PSRAM"),
            "power_meter": ("C529336", ["C529355", "C8734"], "低功耗高性价比主控搭配 INA226 16-bit 功率测量"),
            "general_mcu": ("C15739", ["C529355", "C529336", "C8734"], "资源充裕 (512KB Flash / 192KB SRAM)，适合通用嵌入式控制原型"),
        }
        p_mcu, a_mcu, r_mcu = mcu_map[domain]
        if strategy == "performance" and domain in ("foc_motor", "industrial_io"):
            p_mcu, a_mcu = "C117347", [p_mcu, *a_mcu]
        slots: list[dict[str, Any]] = [_slot("mcu", "主控 MCU / 模组", "U1", 1, p_mcu, a_mcu, r_mcu)]

        power_tree: list[dict[str, str]] = []
        if voltage in ("12V", "24V", "36V"):
            buck_p = "C14259" if strategy == "compact" else "C9864"
            slots.append(_slot("buck", f"主降压 DC-DC ({voltage}→5V)", "U2", 1, buck_p, ["C9865", "C14259"], "宽压降压 DC-DC（嘉立创基础库，免换料费）"))
            slots.append(_slot("inductor", "Buck 功率电感 22uH", "L1", 1, "C10566", [], "CD54 22uH 1.5A 基础库功率电感"))
            slots.append(_slot("ss34_vin", "续流/防反接肖特基", "D2", 1, "C8678", [], "SS34 40V/3A 基础库肖特基二极管"))
            power_tree.append({"stage": f"{voltage} 输入总线", "rail": f"VIN ({voltage})", "part": "SMBJ24CA + SS34", "note": "输入端预留 TVS 浪涌抑制与防反接保护"})
            power_tree.append({"stage": "二级降压", "rail": "5V 辅助轨", "part": f"{PART_BY_LCSC[buck_p]['mpn']} ({buck_p})", "note": "供 USB/驱动/后级 LDO"})

        ldo_p = "C82942" if (domain in ("foc_motor", "power_meter") or strategy == "compact") else "C6186"
        slots.append(_slot("ldo", "3.3V 系统稳压 LDO", "U3", 1, ldo_p, ["C6186", "C82942", "C14289"], "为 MCU VDD/VDDA 提供干净 3.3V 电源（基础库免换料费）"))
        power_tree.append({"stage": "数字/模拟供电", "rail": "3.3V_MCU / VDDA", "part": f"{PART_BY_LCSC[ldo_p]['mpn']} ({ldo_p})", "note": "VDDA 经 BLM18PG601 磁珠与 100nF 滤波"})

        if domain == "foc_motor":
            slots.append(_slot("gate_driver", "三相半桥预驱 IC", "U4", 1, "C97683", ["C92482"], "FD6288T 集成自举与死区保护；紧凑小板可选 DRV8313"))
            slots.append(_slot("current_sense", "低/高端电流采样运放", "U5", 2, "C129949", ["C7950"], "INA240 具备强 PWM 共模抑制，用于相电流闭环 ADC"))
            slots.append(_slot("shunt", "合金低阻采样电阻 5mΩ", "R_S1-S2", 2, "C261209", [], "2512 封装 2W 1% 精密采样电阻"))
        elif domain == "stepper_motor":
            slots.append(_slot("stepper_drv", "静音步进驱动器", "U4", 1, "C465772", ["C50506"], "TMC2209 UART 静音驱动，可选 DRV8833 降本"))
        elif domain == "power_meter":
            slots.append(_slot("ina226", "I2C 数字功率监控", "U4", 1, "C47839", ["C7950"], "16-bit 高精度电压/电流/功率测量"))
            slots.append(_slot("shunt", "采样电阻 5mΩ (2512)", "R_S1", 1, "C261209", [], "母线精密分流采样电阻"))
        else:
            slots.append(_slot("mos_switch", "外设低边驱动 N-MOS", "Q1-Q2", 2, "C20917", [], "AO3400A 基础库，驱动继电器/蜂鸣器/风扇 PWM"))

        if "CAN" in interfaces:
            can_p = "C38642" if strategy == "performance" else "C12084"
            slots.append(_slot("can_phy", "CAN 总线收发器", "U6", 1, can_p, ["C12084", "C38642"], "3.3V 直连 FDCAN/bxCAN，无需电平转换"))
        if "RS485" in interfaces:
            slots.append(_slot("rs485_phy", "RS-485 总线收发器", "U7", 1, "C8963", [], "工业半双工 Modbus RTU 通信"))
        if "CAN" in interfaces or "RS485" in interfaces:
            slots.append(_slot("res_120", "总线端接电阻 120Ω", "R7-R8", 2, "C22787", [], "CAN/RS485 总线阻抗匹配（基础库）"))
        if "USB" in interfaces:
            u_p = "C969171" if strategy == "performance" else ("C2977777" if strategy == "compact" else "C84681")
            slots.append(_slot("usb_uart", "USB 转串口调试桥", "U8", 1, u_p, ["C84681", "C2977777", "C969171"], "直连 VOFA+ 与点灯大师高速串口示波器"))
            slots.append(_slot("usb_conn", "USB Type-C 母座", "J1", 1, "C165948", [], "16P 贴片母座，兼容 USB2.0 与 5V 供电"))
            slots.append(_slot("esd", "接口 ESD 保护二极管", "D1", 1, "C7519", [], "保护 USB D+/D- 免受静电击穿"))
            slots.append(_slot("res_cc", "Type-C CC 下拉 5.1kΩ", "R1-R2", 2, "C25905", [], "确保 C-to-C 线缆正常识别供电（基础库）"))
        if "SPI" in interfaces or "SPI_FLASH" in features:
            slots.append(_slot("spi_flash", "SPI NOR Flash (16MB)", "U10", 1, "C97521", [], "OTA 升级暂存、日志与字库存储"))
        if "EEPROM" in features or domain == "foc_motor":
            slots.append(_slot("eeprom", "I2C EEPROM (2Kbit)", "U11", 1, "C6482", [], "基础库存储 PID 与零点校准参数"))
        if "ISOLATION" in features or domain == "industrial_io":
            slots.append(_slot("optocoupler", "工业输入隔离光耦", "U12-U15", 4, "C32571", [], "EL357N 电气隔离（基础库）"))
        if voltage in ("24V", "36V"):
            slots.append(_slot("tvs_vin", "电源 TVS 浪涌保护", "D3", 1, "C88321", [], "SMBJ24CA 600W 双向瞬态抑制（基础库）"))
        if domain != "iot_wireless":
            slots.append(_slot("xtal_8m", "HSE 8MHz 无源晶振", "Y1", 1, "C9002", [], "STM32 外部高精度时钟源（基础库）"))

        slots.append(_slot("cap_100nf", "去耦电容 100nF (0402)", "C1-C12", 12, "C1525", [], "每个 VDD/VDDA 脚就近摆放（基础库）"))
        slots.append(_slot("cap_10uf", "滤波电容 10uF/25V (0805)", "C13-C16", 4, "C15850", [], "电源主去耦滤波（基础库）"))
        slots.append(_slot("ferrite", "磁珠 600Ω (0603)", "FB1", 1, "C1002", [], "模拟 VDDA 与数字 VDD 隔离（基础库）"))
        slots.append(_slot("res_pullup", "I2C/控制上拉 4.7kΩ", "R3-R6", 4, "C23162", [], "预防 I2C 悬空死锁（基础库）"))

        pinmux = plan_conflict_free_pinmux(domain, interfaces, features)
        live_info = None
        if cons.get("live_enrich"):
            live_res = refresh_bom_live(slots, offline_only=False)
            slots = live_res.get("bom_slots") or slots
            live_info = {"online": live_res.get("online"), "refreshed_count": live_res.get("refreshed_count"), "stock_alerts": live_res.get("stock_alerts", [])}
        spec: dict[str, Any] = {
            "ok": True,
            "project_title": DOMAIN_LABELS[domain],
            "requirement": req,
            "domain": domain,
            "voltage": voltage,
            "interfaces": interfaces,
            "features": features,
            "strategy": strategy,
            "layers": layers,
            "stackup_id": stackup_id,
            "architecture_notes": [
                f"已按「{strategy}」策略完成 {DOMAIN_LABELS[domain]} 拆解，共 {len(slots)} 类器件。",
                "引脚规划器已自动避让 SWD (PA13/PA14)、TIM1 (PA9/PA10)、USB (PA11/PA12) 与 ADC (PA0-PA2)。",
            ],
            "power_tree": power_tree,
            "peripheral_budget": pinmux,
            "dfm_checklist": _build_dfm_checklist(layers, voltage, interfaces, domain),
            "bom_slots": slots,
            **({"stock_alerts": live_info["stock_alerts"], "live_enriched": live_info["online"]} if live_info else {}),
        }
        return self.recalculate_spec(spec)

    def commit_hardware_spec(self, ide: CodeIdeEngine, spec: dict[str, Any], selected_overrides: dict[str, str] | None = None) -> dict[str, Any]:
        final_spec = self.recalculate_spec(spec, selected_overrides=selected_overrides)
        root = Path(ide.workspace_root)
        hw_dir = root / "Hardware"
        hw_dir.mkdir(parents=True, exist_ok=True)
        spec_path = hw_dir / "hardware_spec.json"
        spec_path.write_text(json.dumps(final_spec, ensure_ascii=False, indent=2), encoding="utf-8")

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for slot in final_spec.get("bom_slots", []):
            lcsc = str(slot.get("selected_lcsc", ""))
            part = PART_BY_LCSC.get(lcsc)
            if part:
                writer.writerow([part["mpn"], slot.get("designator", ""), part["package"], part["lcsc"]])
            else:
                writer.writerow([slot.get("role", "Custom"), slot.get("designator", ""), slot.get("package", "SMD"), lcsc])
        bom_path = hw_dir / "BOM_JLCPCB_SMT.csv"
        bom_path.write_text(buf.getvalue(), encoding="utf-8")

        header_text = render_board_pinmux_header(final_spec)
        patch = ide.stage_patch(
            rel_path="User/board_pinmux.h",
            proposed_content=header_text,
            title=f"生成软硬件引脚契约头文件 ({final_spec.get('project_title', '')})",
            summary=f"导出 {len(final_spec.get('bom_slots', []))} 类立创器件至 Hardware/BOM_JLCPCB_SMT.csv，叠层 {final_spec.get('stackup_id')}，基础库占比 {final_spec['summary']['basic_lib_ratio_pct']}%，引脚冲突 {final_spec['pin_audit']['conflict_count']} 处",
        )
        self.active_spec = final_spec
        return {
            "ok": True,
            "spec_path": str(spec_path.relative_to(root)).replace("\\", "/"),
            "bom_path": str(bom_path.relative_to(root)).replace("\\", "/"),
            "summary": final_spec["summary"],
            "pin_audit": final_spec["pin_audit"],
            "patch": patch,
            "hardware_spec": final_spec,
        }
