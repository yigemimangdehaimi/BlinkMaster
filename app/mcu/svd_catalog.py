"""Cortex-M CFSR definitions, built-in Chinese STM32 SVD catalog & CMSIS-SVD inspector."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from app.paths import TOOLCHAINS_DIR

CFSR_BITS = [
    (1 << 0, "IACCVIOL", "指令访问违例（取指地址非法）"),
    (1 << 1, "DACCVIOL", "数据访问违例（越界或非法写只读区）"),
    (1 << 7, "MMARVALID", "MMFAR 寄存器保存了精确出错地址"),
    (1 << 8, "IBUSERR", "指令总线错误"),
    (1 << 9, "PRECISERR", "精确数据总线错误（BFAR 指向导致崩溃的确切内存地址）"),
    (1 << 10, "IMPRECISERR", "不精确数据总线错误（缓冲写/异步总线异常）"),
    (1 << 15, "BFARVALID", "BFAR 寄存器内容有效"),
    (1 << 16, "UNDEFINSTR", "执行了未定义指令"),
    (1 << 17, "INVSTATE", "无效执行状态（可能缺失 Thumb 位）"),
    (1 << 18, "INVPC", "非法 PC 加载值"),
    (1 << 24, "UNALIGNED", "非对齐内存访问"),
    (1 << 25, "DIVBYZERO", "除零错误"),
]

# Built-in Chinese CMSIS-SVD register bitfield catalog (always available offline)
BUILTIN_STM32_SVD: dict[str, dict[str, Any]] = {
    "SCB": {
        "base": "0xE000ED00",
        "desc": "Cortex-M4 系统控制块",
        "registers": {
            "CFSR": {
                "offset": "0x28",
                "desc": "可配置故障状态寄存器 (MMFSR/BFSR/UFSR)",
                "fields": [
                    (0, 0, "IACCVIOL", "指令访问违例"),
                    (1, 1, "DACCVIOL", "数据访问违例"),
                    (7, 7, "MMARVALID", "MMFAR 地址有效"),
                    (8, 8, "IBUSERR", "指令总线错误"),
                    (9, 9, "PRECISERR", "精确数据总线错误（BFAR 有效时直指罪魁地址）"),
                    (10, 10, "IMPRECISERR", "不精确数据总线错误（写缓冲异步故障）"),
                    (15, 15, "BFARVALID", "BFAR 寄存器保存了有效出错地址"),
                    (16, 16, "UNDEFINSTR", "未定义指令"),
                    (17, 17, "INVSTATE", "无效执行状态（检查 Thumb 位）"),
                    (18, 18, "INVPC", "非法 PC 加载"),
                    (24, 24, "UNALIGNED", "非对齐内存访问"),
                    (25, 25, "DIVBYZERO", "除零错误"),
                ],
            },
            "HFSR": {
                "offset": "0x2C",
                "desc": "HardFault 状态寄存器",
                "fields": [
                    (1, 1, "VECTTBL", "取中断向量表时总线错误"),
                    (30, 30, "FORCED", "由可配置故障升级的强制 HardFault"),
                    (31, 31, "DEBUGEVT", "调试事件触发"),
                ],
            },
            "CPUID": {
                "offset": "0x00",
                "desc": "内核识别寄存器",
                "fields": [
                    (0, 3, "REVISION", "修订号"),
                    (4, 15, "PARTNO", "部件号 (0xC24 = Cortex-M4)"),
                    (20, 23, "VARIANT", "变体号"),
                    (24, 31, "IMPLEMENTER", "实现者 (0x41 = ARM)"),
                ],
            },
        },
    },
    "TIM1": {
        "base": "0x40010000",
        "desc": "高级控制定时器 (三相互补 PWM / FOC 死区)",
        "registers": {
            "CR1": {
                "offset": "0x00",
                "desc": "控制寄存器 1",
                "fields": [
                    (0, 0, "CEN", "计数器使能"),
                    (1, 1, "UDIS", "更新事件禁止"),
                    (4, 4, "DIR", "计数方向 (0=向上, 1=向下)"),
                    (5, 6, "CMS", "中心对齐模式选择"),
                    (7, 7, "ARPE", "自动重装载预装载使能"),
                ],
            },
            "BDTR": {
                "offset": "0x44",
                "desc": "刹车和死区寄存器",
                "fields": [
                    (0, 7, "DTG", "死区时间发生器配置"),
                    (10, 10, "OSSI", "空闲模式下关闭状态选择"),
                    (11, 11, "OSSR", "运行模式下关闭状态选择"),
                    (12, 12, "BKE", "刹车输入使能"),
                    (13, 13, "BKP", "刹车输入极性"),
                    (15, 15, "MOE", "主输出使能 (FOC PWM 总开关)"),
                ],
            },
            "CCER": {
                "offset": "0x20",
                "desc": "捕获/比较使能寄存器",
                "fields": [
                    (0, 0, "CC1E", "CH1 主输出使能"),
                    (2, 2, "CC1NE", "CH1N 互补输出使能"),
                    (4, 4, "CC2E", "CH2 主输出使能"),
                    (6, 6, "CC2NE", "CH2N 互补输出使能"),
                    (8, 8, "CC3E", "CH3 主输出使能"),
                    (10, 10, "CC3NE", "CH3N 互补输出使能"),
                ],
            },
        },
    },
    "USART1": {
        "base": "0x40011000",
        "desc": "高速调试与 VOFA+ 遥测串口",
        "registers": {
            "SR": {
                "offset": "0x00",
                "desc": "状态寄存器",
                "fields": [
                    (0, 0, "PE", "奇偶校验错误"),
                    (1, 1, "FE", "帧错误"),
                    (3, 3, "ORE", "溢出错误"),
                    (4, 4, "IDLE", "空闲总线中断标志"),
                    (5, 5, "RXNE", "接收数据非空"),
                    (6, 6, "TC", "发送完成"),
                    (7, 7, "TXE", "发送数据寄存器空"),
                ],
            },
            "CR1": {
                "offset": "0x04",
                "desc": "控制寄存器 1",
                "fields": [
                    (2, 2, "RE", "接收器使能"),
                    (3, 3, "TE", "发送器使能"),
                    (4, 4, "IDLEIE", "空闲中断使能"),
                    (5, 5, "RXNEIE", "接收中断使能"),
                    (7, 7, "TXEIE", "发送空中断使能"),
                    (10, 10, "PCE", "奇偶校验使能"),
                    (12, 12, "M", "字长 (0=8位, 1=9位)"),
                    (13, 13, "UE", "USART 模块总使能"),
                ],
            },
            "BRR": {
                "offset": "0x08",
                "desc": "波特率寄存器",
                "fields": [(0, 3, "DIV_Fraction", "小数分频系数"), (4, 15, "DIV_Mantissa", "整数分频系数")],
            },
        },
    },
    "ADC1": {
        "base": "0x40012000",
        "desc": "模数转换器 (相电流/母线电压注入采样)",
        "registers": {
            "SR": {"offset": "0x00", "desc": "状态寄存器", "fields": [(0, 0, "AWD", "模拟看门狗标志"), (1, 1, "EOC", "规则通道转换结束"), (2, 2, "JEOC", "注入通道转换结束"), (5, 5, "OVR", "数据溢出")]},
            "CR1": {"offset": "0x04", "desc": "控制寄存器 1", "fields": [(5, 5, "EOCIE", "规则 EOC 中断使能"), (7, 7, "JEOCIE", "注入 JEOC 中断使能"), (8, 8, "SCAN", "扫描模式使能"), (24, 25, "RES", "分辨率 (00=12bit, 01=10bit)")]},
            "CR2": {"offset": "0x08", "desc": "控制寄存器 2", "fields": [(0, 0, "ADON", "ADC 电源总开关"), (1, 1, "CONT", "连续转换模式"), (8, 8, "DMA", "DMA 模式使能"), (22, 22, "JSWSTART", "软件启动注入通道"), (30, 30, "SWSTART", "软件启动规则通道")]},
        },
    },
    "CAN1": {
        "base": "0x40006400",
        "desc": "bxCAN 控制器局域网",
        "registers": {
            "MCR": {"offset": "0x00", "desc": "主控制寄存器", "fields": [(0, 0, "INRQ", "初始化请求"), (1, 1, "SLEEP", "睡眠模式请求"), (6, 6, "ABOM", "自动离线恢复使能"), (16, 16, "DBF", "调试冻结模式")]},
            "MSR": {"offset": "0x04", "desc": "主状态寄存器", "fields": [(0, 0, "INAK", "初始化应答"), (1, 1, "SLAK", "睡眠应答"), (8, 8, "TXM", "发送模式"), (9, 9, "RXM", "接收模式")]},
            "ESR": {"offset": "0x18", "desc": "错误状态寄存器", "fields": [(0, 0, "EWGF", "错误警告标志"), (1, 1, "EPVF", "错误被动标志"), (2, 2, "BOFF", "总线关闭 (Bus-Off)"), (4, 6, "LEC", "最后错误代码"), (16, 23, "TEC", "发送错误计数器"), (24, 31, "REC", "接收错误计数器")]},
        },
    },
    "I2C1": {
        "base": "0x40005400",
        "desc": "I2C 总线接口",
        "registers": {
            "CR1": {"offset": "0x00", "desc": "控制寄存器 1", "fields": [(0, 0, "PE", "外设使能"), (8, 8, "START", "产生起始条件"), (9, 9, "STOP", "产生停止条件"), (10, 10, "ACK", "应答使能"), (15, 15, "SWRST", "软件复位 (锁死恢复)")]},
            "SR1": {"offset": "0x14", "desc": "状态寄存器 1", "fields": [(0, 0, "SB", "起始位发送成功"), (1, 1, "ADDR", "地址发送完成"), (2, 2, "BTF", "字节传输结束"), (6, 6, "RXNE", "接收寄存器非空"), (7, 7, "TXE", "发送寄存器空"), (8, 8, "BERR", "总线错误"), (10, 10, "AF", "应答失败 (NACK)")]},
            "SR2": {"offset": "0x18", "desc": "状态寄存器 2", "fields": [(0, 0, "MSL", "主模式标志"), (1, 1, "BUSY", "总线忙 (排查缺上拉锁死)"), (2, 2, "TRA", "发送/接收状态")]},
        },
    },
}


class SvdInspector:
    def __init__(self) -> None:
        self._svd_device_cache: Any = None
        self._svd_file_path: str | None = None

    def _try_load_local_svd(self) -> Any:
        if self._svd_device_cache is not None:
            return self._svd_device_cache
        for rt in (TOOLCHAINS_DIR, Path(r"D:\ST"), Path(r"C:\ST")):
            try:
                if not rt.exists():
                    continue
                for hit in rt.rglob("*STM32F407*.svd"):
                    from cmsis_svd.parser import SVDParser

                    dev = SVDParser.for_xml_file(str(hit)).get_device()
                    self._svd_device_cache = dev
                    self._svd_file_path = str(hit)
                    return dev
            except Exception:
                continue
        return None

    def inspect_svd(self, peripheral: str = "SCB", register: str | None = None, hex_value: str | None = None) -> dict[str, Any]:
        """Decode peripheral registers into readable Chinese bitfields (builtin + local STM32F407.svd)."""
        pname = (peripheral or "SCB").strip().upper()
        builtin_p = BUILTIN_STM32_SVD.get(pname)
        val_int = 0
        if hex_value is not None and str(hex_value).strip():
            s = str(hex_value).strip()
            val_int = int(s, 16) if s.lower().startswith("0x") or any(c in s.lower() for c in "abcdef") else int(s, 0)

        if builtin_p:
            regs = builtin_p["registers"]
            reg_name = (register or next(iter(regs.keys()))).strip().upper()
            reg_def = regs.get(reg_name)
            if not reg_def:
                return {"ok": False, "error": f"{pname} 中未找到寄存器 {reg_name}", "available_peripherals": list(BUILTIN_STM32_SVD.keys()), "available_registers": list(regs.keys())}
            decoded = []
            for lsb, msb, fname, fdesc in reg_def["fields"]:
                fval = (val_int >> lsb) & ((1 << (msb - lsb + 1)) - 1)
                decoded.append({"name": fname, "bit_range": f"[{msb}:{lsb}]" if msb != lsb else f"[{lsb}]", "value": fval, "active": bool(fval), "description": fdesc})
            return {
                "ok": True, "source": "builtin_stm32_svd_zh", "peripheral": pname, "peripheral_desc": builtin_p["desc"],
                "base_address": builtin_p["base"], "register": reg_name, "register_desc": reg_def["desc"], "offset": reg_def["offset"],
                "hex_value": f"0x{val_int:08X}", "active_fields": [f["name"] for f in decoded if f["active"]], "fields": decoded,
                "available_peripherals": list(BUILTIN_STM32_SVD.keys()), "available_registers": list(regs.keys()),
            }

        dev = self._try_load_local_svd()
        if dev is not None:
            per = next((p for p in dev.peripherals if p.name.upper() == pname), None)
            if per is not None:
                regs_list = per.registers or []
                reg_name = (register or (regs_list[0].name if regs_list else "")).strip().upper()
                reg_obj = next((r for r in regs_list if r.name.upper() == reg_name), None)
                if reg_obj is not None:
                    decoded = []
                    for f in reg_obj.fields or []:
                        lsb, width = int(f.bit_offset), int(f.bit_width)
                        msb = lsb + width - 1
                        fval = (val_int >> lsb) & ((1 << width) - 1)
                        decoded.append({"name": f.name, "bit_range": f"[{msb}:{lsb}]" if msb != lsb else f"[{lsb}]", "value": fval, "active": bool(fval), "description": (f.description or "").strip()})
                    return {
                        "ok": True, "source": self._svd_file_path, "peripheral": per.name, "peripheral_desc": (per.description or "").strip(),
                        "base_address": f"0x{int(per.base_address):08X}", "register": reg_obj.name, "register_desc": (reg_obj.description or "").strip(),
                        "offset": f"0x{int(reg_obj.address_offset):02X}", "hex_value": f"0x{val_int:08X}",
                        "active_fields": [f["name"] for f in decoded if f["active"]], "fields": decoded,
                        "available_peripherals": sorted(set(list(BUILTIN_STM32_SVD.keys()) + [p.name for p in dev.peripherals[:24]])),
                        "available_registers": [r.name for r in regs_list[:30]],
                    }

        return {"ok": False, "error": f"未找到外设 {pname} 的 SVD 定义", "available_peripherals": list(BUILTIN_STM32_SVD.keys())}
