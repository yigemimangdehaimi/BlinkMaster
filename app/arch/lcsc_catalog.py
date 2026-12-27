"""Verified authentic LCSC / JLCPCB SMT component catalog (47 parts, 16 categories)."""
from __future__ import annotations

import copy
from typing import Any

CATEGORY_LABELS: dict[str, str] = {
    "mcu": "主控 MCU / 模组",
    "buck": "DC-DC 降压 Buck",
    "ldo": "线性稳压 LDO",
    "gate_driver": "栅极预驱 IC",
    "motor_driver": "步进 / 直流电机驱动",
    "current_sense": "电流采样 / 功率监控",
    "mosfet": "MOSFET 功率管",
    "can": "CAN / FDCAN 收发器",
    "rs485": "RS-485 收发器",
    "usb_uart": "USB 转串口",
    "memory": "外部存储 Flash/EEPROM",
    "crystal": "晶振时钟",
    "isolator": "光耦隔离",
    "protection": "ESD / TVS / 肖特基",
    "connector": "接口连接器",
    "passive": "阻容感基础阻容件",
}

# Verified real LCSC / JLCPCB part numbers (basic_lib = zero extended feeder fee on JLCPCB SMT)
VERIFIED_LCSC_CATALOG: list[dict[str, Any]] = [
    # --- MCUs & Wireless Modules (8) ---
    {"lcsc": "C529355", "mpn": "STM32G431CBT6", "brand": "ST", "category": "mcu", "package": "LQFP-48", "basic_lib": False, "price_cny": 12.8, "summary": "170MHz Cortex-M4 + FPU/CORDIC/FMAC, 128KB Flash, FDCAN, 12-bit 4MSPS ADC", "best_for": ["foc_motor", "power_meter", "can"]},
    {"lcsc": "C15739", "mpn": "STM32F407VET6", "brand": "ST", "category": "mcu", "package": "LQFP-100", "basic_lib": False, "price_cny": 24.5, "summary": "168MHz Cortex-M4 + FPU, 512KB Flash, 192KB SRAM, 2x CAN, ETH, FSMC", "best_for": ["foc_motor", "industrial_io", "general_mcu"]},
    {"lcsc": "C529361", "mpn": "STM32G473RCT6", "brand": "ST", "category": "mcu", "package": "LQFP-64", "basic_lib": False, "price_cny": 19.6, "summary": "170MHz Cortex-M4, 256KB Flash, 3x FDCAN, 5x ADC, HRTIM/FOC", "best_for": ["foc_motor", "industrial_io", "can"]},
    {"lcsc": "C8734", "mpn": "STM32F103C8T6", "brand": "ST", "category": "mcu", "package": "LQFP-48", "basic_lib": False, "price_cny": 5.8, "summary": "72MHz Cortex-M3, 64KB Flash, 20KB SRAM, 经典高性价比入门控制主控", "best_for": ["general_mcu", "stepper_motor", "industrial_io"]},
    {"lcsc": "C8324", "mpn": "STM32F103RCT6", "brand": "ST", "category": "mcu", "package": "LQFP-64", "basic_lib": False, "price_cny": 10.5, "summary": "72MHz Cortex-M3, 256KB Flash, 48KB SRAM, 3x ADC, 5x UART", "best_for": ["stepper_motor", "industrial_io", "general_mcu"]},
    {"lcsc": "C529336", "mpn": "STM32G070CBT6", "brand": "ST", "category": "mcu", "package": "LQFP-48", "basic_lib": False, "price_cny": 6.4, "summary": "64MHz Cortex-M0+, 128KB Flash, 36KB SRAM, 低成本新一代通用主控", "best_for": ["general_mcu", "power_meter", "stepper_motor"]},
    {"lcsc": "C117347", "mpn": "STM32H743VIT6", "brand": "ST", "category": "mcu", "package": "LQFP-100", "basic_lib": False, "price_cny": 46.0, "summary": "480MHz Cortex-M7 + DP-FPU, 2MB Flash, 1MB SRAM, 双 FDCAN/ETH/LCD", "best_for": ["industrial_io", "foc_motor", "general_mcu"]},
    {"lcsc": "C2913202", "mpn": "ESP32-S3-WROOM-1-N16R8", "brand": "Espressif", "category": "mcu", "package": "SMD-41P", "basic_lib": False, "price_cny": 22.8, "summary": "双核 240MHz Wi-Fi 4 + BLE 5.0 模组, 16MB Flash, 8MB PSRAM, AI 向量指令", "best_for": ["iot_wireless", "general_mcu"]},
    # --- DC-DC Buck (4) ---
    {"lcsc": "C9864", "mpn": "TPS5430DDAR", "brand": "TI", "category": "buck", "package": "SO-8 PowerPAD", "basic_lib": True, "price_cny": 6.2, "summary": "5.5V-36V 输入, 3A 连续降压 Buck, 500kHz, 嘉立创 SMT 基础库", "best_for": ["12V", "24V", "36V"]},
    {"lcsc": "C9865", "mpn": "TPS54331DR", "brand": "TI", "category": "buck", "package": "SOIC-8", "basic_lib": True, "price_cny": 4.9, "summary": "3.5V-28V 输入, 3A 降压 Buck, 570kHz 高频小体积, 嘉立创基础库", "best_for": ["12V", "24V"]},
    {"lcsc": "C14259", "mpn": "MP1584EN-LF-Z", "brand": "MPS", "category": "buck", "package": "SOIC-8E", "basic_lib": True, "price_cny": 2.4, "summary": "4.5V-28V 输入, 3A 降压 Buck, 最高 1.5MHz 开关频率, 基础库高性价比", "best_for": ["12V", "24V", "compact"]},
    {"lcsc": "C78980", "mpn": "SY8089AAAC", "brand": "Silergy", "category": "buck", "package": "SOT-23-5", "basic_lib": False, "price_cny": 0.48, "summary": "2.7V-5.5V 输入, 2A 高效率同步降压 Buck (锂电/5V 转 3.3V 首选)", "best_for": ["5V", "iot_wireless", "compact"]},
    # --- LDO (3) ---
    {"lcsc": "C6186", "mpn": "AMS1117-3.3", "brand": "AMS", "category": "ldo", "package": "SOT-223", "basic_lib": True, "price_cny": 0.45, "summary": "3.3V / 1A 低成本线性稳压 LDO, 嘉立创 SMT 基础库", "best_for": ["3.3V", "general_mcu"]},
    {"lcsc": "C82942", "mpn": "ME6211C33M5G-N", "brand": "MICRONE", "category": "ldo", "package": "SOT-23-5", "basic_lib": True, "price_cny": 0.35, "summary": "3.3V / 500mA 低噪声高 PSRR LDO (适合模拟/ADC 供电), 基础库", "best_for": ["3.3V", "analog", "foc_motor", "compact"]},
    {"lcsc": "C14289", "mpn": "HT7533-1", "brand": "HOLTEK", "category": "ldo", "package": "SOT-89", "basic_lib": False, "price_cny": 0.38, "summary": "最高 30V 耐压, 3.3V / 100mA 超低静态电流 2.5uA 稳压器", "best_for": ["power_meter", "iot_wireless"]},
    # --- Gate / Motor Drivers (4) ---
    {"lcsc": "C97683", "mpn": "FD6288T", "brand": "FORTIOR", "category": "gate_driver", "package": "TSSOP-20", "basic_lib": False, "price_cny": 2.9, "summary": "250V 三相半桥栅极预驱 IC, 内置死区与直通保护, FOC 电调常用", "best_for": ["foc_motor"]},
    {"lcsc": "C92482", "mpn": "DRV8313PWPR", "brand": "TI", "category": "motor_driver", "package": "HTSSOP-28", "basic_lib": False, "price_cny": 13.5, "summary": "8-60V / 2.5A 三相集成半桥无刷电机驱动器, 适合小型云台/紧凑 FOC", "best_for": ["foc_motor", "compact"]},
    {"lcsc": "C465772", "mpn": "TMC2209-LA-T", "brand": "Trinamic", "category": "motor_driver", "package": "QFN-28", "basic_lib": False, "price_cny": 12.6, "summary": "5.5-29V / 2A RMS 静音步进驱动器, UART 配置 + StealthChop2 + 无限位归零", "best_for": ["stepper_motor"]},
    {"lcsc": "C50506", "mpn": "DRV8833PWPR", "brand": "TI", "category": "motor_driver", "package": "HTSSOP-16", "basic_lib": False, "price_cny": 2.8, "summary": "2.7-10.8V / 1.5A 双通道 H 桥有刷直流/小型步进电机驱动", "best_for": ["stepper_motor", "compact"]},
    # --- Current Sense / OpAmp (3) ---
    {"lcsc": "C129949", "mpn": "INA240A2PWR", "brand": "TI", "category": "current_sense", "package": "TSSOP-8", "basic_lib": False, "price_cny": 7.5, "summary": "-4V~80V 双向 PWM 抑制零漂电流采样运放 (增益 50 V/V)", "best_for": ["foc_motor"]},
    {"lcsc": "C47839", "mpn": "INA226AIDGSR", "brand": "TI", "category": "current_sense", "package": "VSSOP-10", "basic_lib": False, "price_cny": 8.4, "summary": "36V 16-bit I2C 数字电压/电流/功率监控芯片, 警报输出引脚", "best_for": ["power_meter", "industrial_io", "i2c"]},
    {"lcsc": "C7950", "mpn": "LM358DR2G", "brand": "ONSEMI", "category": "current_sense", "package": "SOIC-8", "basic_lib": True, "price_cny": 0.42, "summary": "双通道通用运算放大器 (基础库零换料费, 低成本信号调理/采样)", "best_for": ["power_meter", "general_mcu", "analog"]},
    # --- MOSFETs (2) ---
    {"lcsc": "C20917", "mpn": "AO3400A", "brand": "AOS", "category": "mosfet", "package": "SOT-23", "basic_lib": True, "price_cny": 0.18, "summary": "30V / 5.7A N-MOSFET 低导通内阻开关管 (LED/风扇/继电器驱动), 基础库", "best_for": ["general_mcu", "industrial_io", "foc_motor"]},
    {"lcsc": "C520545", "mpn": "HYG015N04LS1C2", "brand": "HUAYI", "category": "mosfet", "package": "DFN5x6-8L", "basic_lib": False, "price_cny": 3.4, "summary": "40V / 1.5mΩ 大电流 N-MOSFET, 适合 24V FOC 三相功率桥 (需 6 颗)", "best_for": ["foc_motor"]},
    # --- Interfaces (7) ---
    {"lcsc": "C12084", "mpn": "SN65HVD230DR", "brand": "TI", "category": "can", "package": "SOIC-8", "basic_lib": False, "price_cny": 3.2, "summary": "3.3V CAN 2.0B/FD 收发器, 低功耗待机模式, 免 5V 电平转换", "best_for": ["can"]},
    {"lcsc": "C38642", "mpn": "TJA1051T/3,118", "brand": "NXP", "category": "can", "package": "SOIC-8", "basic_lib": False, "price_cny": 3.8, "summary": "车规级 5Mbps CAN FD 高速收发器 (独立 3.3V VIO 口, 抗干扰极强)", "best_for": ["can", "industrial_io", "performance"]},
    {"lcsc": "C8963", "mpn": "SP3485EN-L/TR", "brand": "MaxLinear", "category": "rs485", "package": "SOIC-8", "basic_lib": False, "price_cny": 1.6, "summary": "3.3V 半双工 RS-485/422 收发器, 最高 10Mbps", "best_for": ["rs485"]},
    {"lcsc": "C84681", "mpn": "CH340C", "brand": "WCH", "category": "usb_uart", "package": "SOP-16", "basic_lib": True, "price_cny": 1.5, "summary": "免晶振 USB 转串口芯片, 支持 3.3V/5V 供电, 嘉立创基础库", "best_for": ["usb", "uart"]},
    {"lcsc": "C2977777", "mpn": "CH340N", "brand": "WCH", "category": "usb_uart", "package": "SOP-8", "basic_lib": False, "price_cny": 1.35, "summary": "超小封装 SOP-8 免晶振 USB 转串口芯片 (适合紧凑板框)", "best_for": ["usb", "uart", "compact"]},
    {"lcsc": "C969171", "mpn": "CP2102N-A02-GQFN28R", "brand": "SiliconLabs", "category": "usb_uart", "package": "QFN-28", "basic_lib": False, "price_cny": 8.9, "summary": "3Mbps 工业级高稳定 USB 转 UART 桥接芯片, 支持自动下载流控", "best_for": ["usb", "performance", "iot_wireless"]},
    # --- Memory (2) ---
    {"lcsc": "C97521", "mpn": "W25Q128JVSIQ", "brand": "Winbond", "category": "memory", "package": "SOIC-8-208mil", "basic_lib": False, "price_cny": 4.2, "summary": "16MB (128Mbit) SPI NOR Flash, 用于字库/日志/OTA 固件暂存", "best_for": ["spi", "industrial_io", "iot_wireless"]},
    {"lcsc": "C6482", "mpn": "AT24C02C-SSHM-T", "brand": "Microchip", "category": "memory", "package": "SOIC-8", "basic_lib": True, "price_cny": 0.65, "summary": "2Kbit (256B) I2C EEPROM, 存储 PID/校准参数/设备 ID, 嘉立创基础库", "best_for": ["i2c", "foc_motor", "power_meter"]},
    # --- Clock / Isolator / Protection / Connector (6) ---
    {"lcsc": "C9002", "mpn": "X32258MSB4SI", "brand": "YXC", "category": "crystal", "package": "SMD3225-4P", "basic_lib": True, "price_cny": 0.48, "summary": "8MHz ±10ppm 四脚贴片无源晶振 (STM32 HSE 外部高精度时钟), 基础库", "best_for": ["all", "mcu"]},
    {"lcsc": "C32571", "mpn": "EL357N(B)(TA)-G", "brand": "EVERLIGHT", "category": "isolator", "package": "SOP-4", "basic_lib": True, "price_cny": 0.28, "summary": "3750Vrms 晶体管输出贴片光耦 (工业 DI/继电器输入电气隔离), 基础库", "best_for": ["industrial_io", "isolation"]},
    {"lcsc": "C7519", "mpn": "USBLC6-2SC6", "brand": "ST", "category": "protection", "package": "SOT-23-6", "basic_lib": False, "price_cny": 0.42, "summary": "双通道高速低容 ESD/TVS 保护二极管 (USB D+/D- / 信号线防护)", "best_for": ["usb", "can"]},
    {"lcsc": "C88321", "mpn": "SMBJ24CA", "brand": "Littelfuse", "category": "protection", "package": "SMB", "basic_lib": True, "price_cny": 0.35, "summary": "24V 双向 600W TVS 瞬态抑制二极管 (工业电源浪涌/反接防护), 基础库", "best_for": ["24V", "industrial_io", "foc_motor"]},
    {"lcsc": "C8678", "mpn": "SS34", "brand": "MDD", "category": "protection", "package": "SMA", "basic_lib": True, "price_cny": 0.14, "summary": "40V / 3A 肖特基二极管 (DC-DC 续流或电源防反接保护), 基础库", "best_for": ["buck", "12V", "24V", "36V"]},
    {"lcsc": "C165948", "mpn": "TYPE-C-31-M-12", "brand": "KoreanHroparts", "category": "connector", "package": "SMD-16P", "basic_lib": False, "price_cny": 0.55, "summary": "16P 贴片 USB Type-C 母座, 兼容 USB2.0 与 5V 供电", "best_for": ["usb"]},
    # --- Basic Library Passives & Shunt (9) ---
    {"lcsc": "C1525", "mpn": "CL05B104KO5NNNC", "brand": "Samsung", "category": "passive", "package": "0402", "basic_lib": True, "price_cny": 0.02, "summary": "100nF 16V X7R ±10% 去耦电容 (每组 VDD/VDDA 必备), 基础库", "best_for": ["all"]},
    {"lcsc": "C15850", "mpn": "CL21A106KAYNNNE", "brand": "Samsung", "category": "passive", "package": "0805", "basic_lib": True, "price_cny": 0.08, "summary": "10uF 25V X5R ±10% 电源滤波陶瓷电容, 基础库", "best_for": ["all"]},
    {"lcsc": "C12891", "mpn": "CL31A226KAHNNNE", "brand": "Samsung", "category": "passive", "package": "1206", "basic_lib": True, "price_cny": 0.16, "summary": "22uF 25V X5R 大容量输出滤波陶瓷电容 (DC-DC/电机母线), 基础库", "best_for": ["buck", "foc_motor", "power_meter"]},
    {"lcsc": "C25905", "mpn": "0402WGF5101TCE", "brand": "UNI-ROYAL", "category": "passive", "package": "0402", "basic_lib": True, "price_cny": 0.01, "summary": "5.1kΩ ±1% 精密厚膜电阻 (USB Type-C CC1/CC2 下拉必备), 基础库", "best_for": ["usb"]},
    {"lcsc": "C23162", "mpn": "0603WAF4701T5E", "brand": "UNI-ROYAL", "category": "passive", "package": "0603", "basic_lib": True, "price_cny": 0.01, "summary": "4.7kΩ ±1% 精密厚膜电阻 (I2C SCL/SDA 上拉推荐), 基础库", "best_for": ["i2c", "all"]},
    {"lcsc": "C22787", "mpn": "0603WAF1200T5E", "brand": "UNI-ROYAL", "category": "passive", "package": "0603", "basic_lib": True, "price_cny": 0.01, "summary": "120Ω ±1% 精密电阻 (CAN / RS485 总线端接匹配电阻), 基础库", "best_for": ["can", "rs485"]},
    {"lcsc": "C261209", "mpn": "LR2512-23R005F4", "brand": "YAGEO", "category": "passive", "package": "2512", "basic_lib": False, "price_cny": 0.68, "summary": "5mΩ 1% 2W 合金低阻采样电阻 (FOC 相电流/母线功率采样)", "best_for": ["foc_motor", "power_meter"]},
    {"lcsc": "C10566", "mpn": "CD54-220M", "brand": "Sunlord", "category": "passive", "package": "SMD-CD54", "basic_lib": True, "price_cny": 0.45, "summary": "22uH 1.5A 功率绕线电感 (TPS5430/MP1584 Buck 降压配套), 基础库", "best_for": ["buck", "12V", "24V"]},
    {"lcsc": "C1002", "mpn": "BLM18PG601SN1D", "brand": "Murata", "category": "passive", "package": "0603", "basic_lib": True, "price_cny": 0.08, "summary": "600Ω@100MHz 磁珠 (隔离数字 VDD 与模拟 VDDA/ADC 电源), 基础库", "best_for": ["analog", "foc_motor", "power_meter"]},
]

PART_BY_LCSC: dict[str, dict[str, Any]] = {p["lcsc"]: p for p in VERIFIED_LCSC_CATALOG}


def register_parts_into_catalog(parts: list[dict[str, Any]]) -> None:
    """Merge live-fetched LCSC parts into PART_BY_LCSC so BOM/CSV/header/bridge work seamlessly."""
    for p in parts or []:
        code = str(p.get("lcsc") or "").strip().upper()
        if not code:
            continue
        existing = PART_BY_LCSC.get(code)
        if existing:
            merged = dict(existing)
            for k, v in p.items():
                if v is not None and v != "":
                    merged[k] = v
            PART_BY_LCSC[code] = merged
        else:
            PART_BY_LCSC[code] = copy.deepcopy(p)


def search_lcsc_catalog(
    query: str = "", category: str | None = None, basic_only: bool = False
) -> list[dict[str, Any]]:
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
