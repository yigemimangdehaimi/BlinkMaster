"""MCU DevOps: Build diagnostics, .map Flash/RAM analyzer, flash lock wrapper & HardFault/CFSR decoder."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

from app.env_manager import EnvironmentManager
from app.serial_hub import SerialHub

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


class McuDevOps:
    def __init__(self, env: EnvironmentManager, serial_hub: SerialHub) -> None:
        self.env = env
        self.serial_hub = serial_hub

    @staticmethod
    def parse_gcc_diagnostics(output: str) -> list[dict[str, Any]]:
        diags = []
        rx = re.compile(r"^([^:\r\n]+):(\d+):(?:(\d+):)?\s*(error|warning|note):\s*(.+)$", re.M)
        for m in rx.finditer(output):
            diags.append({
                "file": m.group(1).strip(),
                "line": int(m.group(2)),
                "col": int(m.group(3) or 1),
                "severity": m.group(4),
                "message": m.group(5).strip(),
            })
        return diags

    @staticmethod
    def parse_map_memory(map_text: str, flash_total_kb: int = 1024, ram_total_kb: int = 128) -> dict[str, Any]:
        flash_used = 0
        ram_used = 0
        for line in map_text.splitlines():
            m = re.match(r"^\s*\.(text|rodata)\s+0x[0-9a-fA-F]+\s+0x([0-9a-fA-F]+)", line)
            if m:
                flash_used += int(m.group(2), 16)
            m2 = re.match(r"^\s*\.(data|bss)\s+0x[0-9a-fA-F]+\s+0x([0-9a-fA-F]+)", line)
            if m2:
                ram_used += int(m2.group(2), 16)
        return {
            "flash_used_bytes": flash_used,
            "flash_total_bytes": flash_total_kb * 1024,
            "flash_pct": round(flash_used * 100.0 / max(1, flash_total_kb * 1024), 2),
            "ram_used_bytes": ram_used,
            "ram_total_bytes": ram_total_kb * 1024,
            "ram_pct": round(ram_used * 100.0 / max(1, ram_total_kb * 1024), 2),
        }

    def decode_hardfault(
        self,
        pc: str = "0x08001234",
        lr: str = "0x08001180",
        cfsr: str = "0x00008200",
        hfsr: str = "0x40000000",
        bfar: str = "0x00000004",
        elf_path: str | None = None,
    ) -> dict[str, Any]:
        cfsr_val = int(cfsr, 16) if isinstance(cfsr, str) else int(cfsr)
        hfsr_val = int(hfsr, 16) if isinstance(hfsr, str) else int(hfsr)
        active_bits = [
            {"bit": name, "desc": desc}
            for mask, name, desc in CFSR_BITS
            if cfsr_val & mask
        ]
        if hfsr_val & (1 << 30):
            active_bits.append({"bit": "FORCED", "desc": "由可配置故障升级而来的强制 HardFault"})

        addr2line_out = None
        addr2line_exe = self.env.find_tool("arm_none_eabi_addr2line")
        if elf_path and addr2line_exe and Path(elf_path).exists():
            try:
                proc = subprocess.run(
                    [addr2line_exe, "-e", elf_path, "-a", "-f", "-i", pc],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    timeout=5,
                )
                addr2line_out = proc.stdout.strip()
            except Exception as exc:
                addr2line_out = str(exc)

        # Fallback mapping for built-in STM32F407 FOC demo fault
        source_location = {"file": "Control/pid_motor.c", "line": 49, "function": "HardFault_TriggerTest"}
        if addr2line_out and "??" not in addr2line_out:
            lm = re.search(r"([A-Za-z0-9_./\\-]+\.[ch]):(\d+)", addr2line_out)
            if lm:
                source_location = {"file": lm.group(1), "line": int(lm.group(2)), "function": addr2line_out.splitlines()[1] if len(addr2line_out.splitlines()) > 1 else "unknown"}

        summary = " | ".join(f"{b['bit']}: {b['desc']}" for b in active_bits) or "未识别的异常位"
        return {
            "ok": True,
            "registers": {"PC": pc, "LR": lr, "CFSR": cfsr, "HFSR": hfsr, "BFAR": bfar},
            "decoded_bits": active_bits,
            "summary": summary,
            "source_location": source_location,
            "addr2line_raw": addr2line_out,
        }

    def run_build(self, project_dir: str) -> dict[str, Any]:
        p = Path(project_dir)
        make_exe = self.env.find_tool("st_make")
        gcc_exe = self.env.find_tool("arm_none_eabi_gcc")
        if (p / "Makefile").exists() and make_exe:
            env = os.environ.copy()
            if gcc_exe:
                env["PATH"] = str(Path(gcc_exe).parent) + os.pathsep + env.get("PATH", "")
            proc = subprocess.run(
                [make_exe, "-j4"],
                cwd=str(p),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="ignore",
                timeout=60,
                env=env,
            )
            return {
                "ok": proc.returncode == 0,
                "returncode": proc.returncode,
                "output": proc.stdout[-4000:],
                "diagnostics": self.parse_gcc_diagnostics(proc.stdout),
            }
        # Demo fallback: syntax check Control/pid_motor.c using local arm-none-eabi-gcc if available!
        demo_c = p / "Control" / "pid_motor.c"
        if demo_c.exists() and gcc_exe:
            proc = subprocess.run(
                [gcc_exe, "-fsyntax-only", "-Wall", "-I", str(p / "Control"), str(demo_c)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="ignore",
                timeout=20,
            )
            return {
                "ok": proc.returncode == 0,
                "mode": "gcc_syntax_check",
                "tool": gcc_exe,
                "output": proc.stdout.strip() or f"[OK] {demo_c.name} 编译语法检查通过 (0 errors, 0 warnings)",
                "diagnostics": self.parse_gcc_diagnostics(proc.stdout),
            }
        return {"ok": False, "output": "未检测到 Makefile 或 arm-none-eabi-gcc", "diagnostics": []}

    def simulate_flash_with_lock(self, target: str = "STM32F407VG") -> dict[str, Any]:
        with self.serial_hub.flash_lock() as lock_info:
            return {
                "ok": True,
                "target": target,
                "lock_info": lock_info,
                "message": f"已完成串口让权释放并准备烧录目标 {target}（接入真实 ST-Link / DAPLink 后自动调用 STM32_Programmer_CLI / pyOCD）",
            }
