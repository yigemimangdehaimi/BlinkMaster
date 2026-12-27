"""GCC diagnostics parser, .map memory analyzer, pyelftools ELF reader & ARM GCC build runner."""
from __future__ import annotations

import io
import os
import re
import struct
import subprocess
from pathlib import Path
from typing import Any

from elftools.elf.elffile import ELFFile
from elftools.elf.sections import SymbolTableSection

from app.env_manager import EnvironmentManager
from app.paths import USER_DATA_DIR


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


def build_minimal_arm_elf_fixture() -> bytes:
    """Build a valid 32-bit little-endian ARM ELF binary in memory for pyelftools self-testing."""
    text_bytes = b"\x00\xbf\x00\xbf\x70\x47\x00\xbf" * 8
    data_bytes = struct.pack("<8f", 2.2, 0.45, 0.03, 1000.0, 0.0, 0.0, 0.0, 24.0)
    shstrtab = b"\x00.text\x00.data\x00.strtab\x00.symtab\x00.shstrtab\x00"
    strtab = b"\x00g_speed_pid\x00PID_Update\x00"
    sym0 = struct.pack("<IIIBBH", 0, 0, 0, 0, 0, 0)
    sym_var = struct.pack("<IIIBBH", 1, 0x20000100, 32, (1 << 4) | 1, 0, 2)
    sym_fn = struct.pack("<IIIBBH", 13, 0x08000400, 64, (1 << 4) | 2, 0, 1)
    symtab = sym0 + sym_var + sym_fn

    def _pad4(b: bytes) -> bytes:
        rem = len(b) % 4
        return b if rem == 0 else b + (b"\x00" * (4 - rem))

    eh_size = 52
    off_text = eh_size
    off_data = off_text + len(text_bytes)
    off_str = off_data + len(data_bytes)
    off_sym = off_str + len(_pad4(strtab))
    off_shstr = off_sym + len(symtab)
    off_shdr = off_shstr + len(_pad4(shstrtab))

    e_ident = b"\x7fELF\x01\x01\x01" + b"\x00" * 9
    ehdr = e_ident + struct.pack("<HHIIIIIHHHHHH", 2, 40, 1, 0x08000400, 0, off_shdr, 0x05000000, eh_size, 0, 0, 40, 6, 5)
    sh_null = struct.pack("<10I", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    sh_text = struct.pack("<10I", 1, 1, 6, 0x08000400, off_text, len(text_bytes), 0, 0, 4, 0)
    sh_data = struct.pack("<10I", 7, 1, 3, 0x20000100, off_data, len(data_bytes), 0, 0, 4, 0)
    sh_str = struct.pack("<10I", 13, 3, 0, 0, off_str, len(strtab), 0, 0, 1, 0)
    sh_sym = struct.pack("<10I", 21, 2, 0, 0, off_sym, len(symtab), 3, 1, 4, 16)
    sh_shstr = struct.pack("<10I", 29, 3, 0, 0, off_shstr, len(shstrtab), 0, 0, 1, 0)
    return ehdr + text_bytes + data_bytes + _pad4(strtab) + symtab + _pad4(shstrtab) + sh_null + sh_text + sh_data + sh_str + sh_sym + sh_shstr


def parse_elf_symbols(elf_source: Path | str | bytes, flash_total_kb: int = 1024, ram_total_kb: int = 128) -> dict[str, Any]:
    """Parse real ARM ELF sections & global variables/functions using pyelftools."""
    should_close = False
    if isinstance(elf_source, (bytes, bytearray)):
        fh: Any = io.BytesIO(elf_source)
    else:
        fh = open(elf_source, "rb")
        should_close = True
    try:
        elf = ELFFile(fh)
        flash_used = 0
        ram_used = 0
        for sec in elf.iter_sections():
            nm, sz = sec.name, int(sec["sh_size"])
            if nm in (".text", ".rodata", ".ARM.exidx", ".isr_vector"):
                flash_used += sz
            elif nm in (".data", ".bss"):
                ram_used += sz
        symbols: list[dict[str, Any]] = []
        for sec in elf.iter_sections():
            if not isinstance(sec, SymbolTableSection):
                continue
            for sym in sec.iter_symbols():
                st_type, name = sym["st_info"]["type"], sym.name
                if not name or name.startswith("$") or st_type not in ("STT_OBJECT", "STT_FUNC"):
                    continue
                addr = int(sym["st_value"])
                if addr == 0:
                    continue
                symbols.append({"name": name, "address": f"0x{addr:08X}", "size": int(sym["st_size"]), "kind": "variable" if st_type == "STT_OBJECT" else "function"})
        symbols.sort(key=lambda s: (0 if s["kind"] == "variable" else 1, s["name"]))
        return {
            "ok": True,
            "memory": {
                "flash_used_bytes": flash_used,
                "flash_total_bytes": flash_total_kb * 1024,
                "flash_pct": round(flash_used * 100.0 / max(1, flash_total_kb * 1024), 2),
                "ram_used_bytes": ram_used,
                "ram_total_bytes": ram_total_kb * 1024,
                "ram_pct": round(ram_used * 100.0 / max(1, ram_total_kb * 1024), 2),
            },
            "symbol_count": len(symbols),
            "symbols": symbols[:120],
        }
    finally:
        if should_close:
            fh.close()


def run_mcu_build(env_mgr: EnvironmentManager, project_dir: str) -> dict[str, Any]:
    p = Path(project_dir)
    make_exe = env_mgr.find_tool("st_make")
    gcc_exe = env_mgr.find_tool("arm_none_eabi_gcc")
    build_out_dir = USER_DATA_DIR / "mcu_build"
    build_out_dir.mkdir(parents=True, exist_ok=True)

    if (p / "Makefile").exists() and make_exe:
        env = os.environ.copy()
        if gcc_exe:
            env["PATH"] = str(Path(gcc_exe).parent) + os.pathsep + env.get("PATH", "")
        proc = subprocess.run([make_exe, "-j4"], cwd=str(p), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="ignore", timeout=60, env=env)
        elfs = sorted(p.rglob("*.elf"), key=lambda x: x.stat().st_mtime, reverse=True)
        maps = sorted(p.rglob("*.map"), key=lambda x: x.stat().st_mtime, reverse=True)
        memory, symbols, elf_path = None, [], (str(elfs[0]) if elfs else None)
        if elfs:
            try:
                ep = parse_elf_symbols(elfs[0])
                memory, symbols = ep["memory"], ep["symbols"]
            except Exception:
                pass
        elif maps:
            memory = parse_map_memory(maps[0].read_text(encoding="utf-8", errors="ignore"))
        return {"ok": proc.returncode == 0, "mode": "makefile_build", "returncode": proc.returncode, "output": proc.stdout[-4000:], "diagnostics": parse_gcc_diagnostics(proc.stdout), "elf_path": elf_path, "memory": memory, "symbols": symbols}

    c_files = [x for x in (p / "Control" / "pid_motor.c", p / "User" / "main.c") if x.exists()]
    if c_files and gcc_exe:
        elf_out = build_out_dir / "firmware.elf"
        map_out = build_out_dir / "firmware.map"
        cmd = [gcc_exe, "-g", "-O1", "-Wall", "-mcpu=cortex-m4", "-mthumb", "-nostartfiles", "-nostdlib", f"-I{p / 'Control'}", f"-I{p / 'User'}", *[str(cf) for cf in c_files], "-Wl,-e,main", f"-Wl,-Map={map_out}", "-o", str(elf_out)]
        proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="ignore", timeout=30)
        memory, symbols = None, []
        if proc.returncode == 0 and elf_out.exists():
            try:
                ep = parse_elf_symbols(elf_out)
                memory, symbols = ep["memory"], ep["symbols"]
            except Exception:
                if map_out.exists():
                    memory = parse_map_memory(map_out.read_text(encoding="utf-8", errors="ignore"))
        return {"ok": proc.returncode == 0, "mode": "arm_gcc_elf_build", "tool": gcc_exe, "output": proc.stdout.strip() or f"[OK] 编译生成 {elf_out.name} (0 errors)", "diagnostics": parse_gcc_diagnostics(proc.stdout), "elf_path": str(elf_out) if elf_out.exists() else None, "memory": memory, "symbols": symbols}

    return {"ok": False, "mode": "toolchain_missing", "output": "未检测到 Makefile 或 arm-none-eabi-gcc（可前往环境体检页查看便携工具链目录）", "diagnostics": [], "memory": None, "symbols": []}
