"""Verified authentic LCSC / JLCPCB SMT component catalog."""
from __future__ import annotations

import copy
from typing import Any

# Verified real LCSC / JLCPCB part numbers (basic_lib = zero extended feeder fee on JLCPCB SMT)
VERIFIED_LCSC_CATALOG: list[dict[str, Any]] = [
    # --- MCUs ---
    {"lcsc": "C529355", "mpn": "STM32G431CBT6", "brand": "ST", "category": "mcu", "package": "LQFP-48", "basic_lib": False, "price_cny": 12.8, "summary": "170MHz Cortex-M4 + FPU/CORDIC/FMAC, 128KB Flash, FDCAN, 12-bit 4MSPS ADC", "best_for": ["foc_motor", "power", "can"]},
    {"lcsc": "C15739", "mpn": "STM32F407VET6", "brand": "ST", "category": "mcu", "package": "LQFP-100", "basic_lib": False, "price_cny": 24.5, "summary": "168MHz Cortex-M4 + FPU, 512KB Flash, 192KB SRAM, 2x CAN, ETH, FSMC", "best_for": ["foc_motor", "industrial_io", "general_mcu"]},
    {"lcsc": "C529361", "mpn": "STM32G473RCT6", "brand": "ST", "category": "mcu", "package": "LQFP-64", "basic_lib": False, "price_cny": 19.6, "summary": "170MHz Cortex-M4, 256KB Flash, 3x FDCAN, 5x ADC, HRTIM/FOC", "best_for": ["foc_motor", "industrial_io", "can"]},
    {"lcsc": "C8734", "mpn": "STM32F103C8T6", "brand": "ST", "category": "mcu", "package": "LQFP-48", "basic_lib": False, "price_cny": 5.8, "summary": "72MHz Cortex-M3, 64KB Flash, 20KB SRAM, 经典高性价比入门控制主控", "best_for": ["general_mcu", "industrial_io"]},
    # --- Power ---
    {"lcsc": "C9864", "mpn": "TPS5430DDAR", "brand": "TI", "category": "buck", "package": "SO-8 PowerPAD", "basic_lib": True, "price_cny": 6.2, "summary": "5.5V-36V 输入, 3A 连续降压 Buck, 500kHz, 嘉立创 SMT 基础库", "best_for": ["12V", "24V", "36V"]},
    {"lcsc": "C6186", "mpn": "AMS1117-3.3", "brand": "AMS", "category": "ldo", "package": "SOT-223", "basic_lib": True, "price_cny": 0.45, "summary": "3.3V / 1A 低成本线性稳压 LDO, 嘉立创 SMT 基础库", "best_for": ["3.3V", "general_mcu"]},
    {"lcsc": "C82942", "mpn": "ME6211C33M5G-N", "brand": "MICRONE", "category": "ldo", "package": "SOT-23-5", "basic_lib": True, "price_cny": 0.35, "summary": "3.3V / 500mA 低噪声 PSRR 高精度 LDO (适合模拟/ADC 供电), 基础库", "best_for": ["3.3V", "analog", "foc_motor"]},
    # --- Motor / Analog / MOSFET ---
    {"lcsc": "C97683", "mpn": "FD6288T", "brand": "FORTIOR", "category": "gate_driver", "package": "TSSOP-20", "basic_lib": False, "price_cny": 2.9, "summary": "250V 三相半桥栅极预驱 IC, 内置死区与直通保护, FOC 电调常用", "best_for": ["foc_motor"]},
    {"lcsc": "C129949", "mpn": "INA240A2PWR", "brand": "TI", "category": "current_sense", "package": "TSSOP-8", "basic_lib": False, "price_cny": 7.5, "summary": "-4V~80V 双向 PWM 抑制零漂电流采样运放 (增益 50 V/V)", "best_for": ["foc_motor"]},
    {"lcsc": "C20917", "mpn": "AO3400A", "brand": "AOS", "category": "mosfet", "package": "SOT-23", "basic_lib": True, "price_cny": 0.18, "summary": "30V / 5.7A N-MOSFET 低导通内阻开关管 (LED/风扇/继电器驱动), 基础库", "best_for": ["general_mcu", "industrial_io", "foc_motor"]},
    # --- Interfaces & Protection ---
    {"lcsc": "C12084", "mpn": "SN65HVD230DR", "brand": "TI", "category": "can", "package": "SOIC-8", "basic_lib": False, "price_cny": 3.2, "summary": "3.3V CAN 2.0B/FD 收发器, 低功耗待机模式, 免 5V 电平转换", "best_for": ["can"]},
    {"lcsc": "C8963", "mpn": "SP3485EN-L/TR", "brand": "MaxLinear", "category": "rs485", "package": "SOIC-8", "basic_lib": False, "price_cny": 1.6, "summary": "3.3V 半双工 RS-485/422 收发器, 最高 10Mbps", "best_for": ["rs485"]},
    {"lcsc": "C84681", "mpn": "CH340C", "brand": "WCH", "category": "usb_uart", "package": "SOP-16", "basic_lib": True, "price_cny": 1.5, "summary": "免晶振 USB 转串口芯片, 支持 3.3V/5V 供电, 嘉立创基础库", "best_for": ["usb", "uart"]},
    {"lcsc": "C2977777", "mpn": "CH340N", "brand": "WCH", "category": "usb_uart", "package": "SOP-8", "basic_lib": False, "price_cny": 1.35, "summary": "超小封装 SOP-8 免晶振 USB 转串口芯片 (适合紧凑板框)", "best_for": ["usb", "uart"]},
    {"lcsc": "C7519", "mpn": "USBLC6-2SC6", "brand": "ST", "category": "esd", "package": "SOT-23-6", "basic_lib": False, "price_cny": 0.42, "summary": "双通道高速低容 ESD/TVS 保护二极管 (USB D+/D- / 信号线防护)", "best_for": ["usb", "can"]},
    {"lcsc": "C165948", "mpn": "TYPE-C-31-M-12", "brand": "KoreanHroparts", "category": "connector", "package": "SMD-16P", "basic_lib": False, "price_cny": 0.55, "summary": "16P贴片 USB Type-C 母座, 兼容 USB2.0 与 5V 供电", "best_for": ["usb"]},
    # --- Basic Library Passives ---
    {"lcsc": "C1525", "mpn": "CL05B104KO5NNNC", "brand": "Samsung", "category": "passive", "package": "0402", "basic_lib": True, "price_cny": 0.02, "summary": "100nF 16V X7R ±10% 去耦电容 (每组 VDD/VDDA 必备), 基础库", "best_for": ["all"]},
    {"lcsc": "C15850", "mpn": "CL21A106KAYNNNE", "brand": "Samsung", "category": "passive", "package": "0805", "basic_lib": True, "price_cny": 0.08, "summary": "10uF 25V X5R ±10% 电源滤波陶瓷电容, 基础库", "best_for": ["all"]},
    {"lcsc": "C25905", "mpn": "0402WGF5101TCE", "brand": "UNI-ROYAL", "category": "passive", "package": "0402", "basic_lib": True, "price_cny": 0.01, "summary": "5.1kΩ ±1% 精密厚膜电阻 (USB Type-C CC1/CC2 下拉必备), 基础库", "best_for": ["usb"]},
    {"lcsc": "C23162", "mpn": "0603WAF4701T5E", "brand": "UNI-ROYAL", "category": "passive", "package": "0603", "basic_lib": True, "price_cny": 0.01, "summary": "4.7kΩ ±1% 精密厚膜电阻 (I2C SCL/SDA 上拉推荐), 基础库", "best_for": ["i2c", "all"]},
]

PART_BY_LCSC = {p["lcsc"]: p for p in VERIFIED_LCSC_CATALOG}


def search_lcsc_catalog(query: str = "", category: str | None = None, basic_only: bool = False) -> list[dict[str, Any]]:
    q = (query or "").strip().lower()
    cat = (category or "").strip().lower()
    out: list[dict[str, Any]] = []
    for p in VERIFIED_LCSC_CATALOG:
        if basic_only and not p["basic_lib"]:
            continue
        if cat and p["category"].lower() != cat:
            continue
        if q:
            blob = f"{p['lcsc']} {p['mpn']} {p['brand']} {p['category']} {p['package']} {p['summary']}".lower()
            if q not in blob:
                continue
        out.append(copy.deepcopy(p))
    return out
