"""Runtime environment doctor & portable toolchain catalog for BlinkMaster (点灯大师)."""
from __future__ import annotations

import importlib
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.paths import BUNDLE_DIR, TOOLCHAINS_DIR, USER_DATA_DIR, find_ngspice_bin_dir, find_ngspice_cm_dir

PORTABLE_PACK_CATALOG: list[dict[str, Any]] = [
    {
        "id": "arm-gnu-toolchain",
        "name": "ARM GNU Toolchain (arm-none-eabi-gcc 13.3)",
        "size_mb": 175,
        "description": "免装 STM32CubeIDE 的独立 STM32/GD32/nRF52 编译与 addr2line 定位工具链",
        "mirror_primary": "https://mirrors.tuna.tsinghua.edu.cn/github-release/arm-gnu-toolchain/",
        "mirror_fallback": "https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads",
    },
    {
        "id": "openocd-portable",
        "name": "OpenOCD 0.12 Portable (ST-Link / CMSIS-DAP / J-Link)",
        "size_mb": 22,
        "description": "跨品牌 SWD/JTAG 烧录与调试服务便携包",
        "mirror_primary": "https://mirrors.tuna.tsinghua.edu.cn/msys2/mingw/ucrt64/",
        "mirror_fallback": "https://xpack-dev-tools.github.io/openocd-xpack/",
    },
    {
        "id": "clangd-lsp",
        "name": "clangd 19 C/C++ LSP 语言服务器（可选增强）",
        "size_mb": 42,
        "description": "全工程跨文件语义补全与重构（内置 tree-sitter-c/cpp 已提供零配置大纲）",
        "mirror_primary": "https://mirrors.tuna.tsinghua.edu.cn/msys2/mingw/ucrt64/",
        "mirror_fallback": "https://github.com/clangd/clangd/releases",
    },
    {
        "id": "stm32-svd-pack",
        "name": "STM32 全系列 CMSIS-SVD 外设寄存器描述库",
        "size_mb": 14,
        "description": "HardFault 与 Live Watch 中文位域翻译库（F1/F4/G4/H7/U5）",
        "mirror_primary": "https://ghproxy.net/https://github.com/STMicroelectronics/cmsis-svd-data",
        "mirror_fallback": "https://github.com/STMicroelectronics/cmsis-svd-data",
    },
]


def _find_first_tool(roots: list[str], filename: str) -> str | None:
    for r in roots:
        rp = Path(r)
        if not rp.exists():
            continue
        for hit in rp.rglob(filename):
            return str(hit)
    return None


def _probe_version(exe: str | None, args: list[str]) -> tuple[bool, str]:
    if not exe or not Path(exe).exists():
        return False, "未检测到"
    try:
        env = os.environ.copy()
        env["PATH"] = str(Path(exe).parent) + os.pathsep + env.get("PATH", "")
        proc = subprocess.run(
            [exe, *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=6,
            env=env,
        )
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        line = next((ln for ln in lines if re.search(r"[A-Za-z0-9]", ln)), "")
        return proc.returncode == 0, line[:96]
    except Exception as exc:
        return False, str(exc)[:80]


def _probe_webview2() -> dict[str, Any]:
    for base in (
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft" / "EdgeWebView" / "Application",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft" / "EdgeWebView" / "Application",
    ):
        if not base.exists():
            continue
        vers = sorted(
            [d for d in base.iterdir() if d.is_dir() and re.match(r"^\d+(\.\d+)+$", d.name)],
            key=lambda d: [int(x) for x in d.name.split(".")],
            reverse=True,
        )
        for v in vers:
            if (v / "msedgewebview2.exe").exists():
                return {"ok": True, "version": v.name, "path": str(v / "msedgewebview2.exe")}
    return {"ok": False, "version": "MISSING", "path": None}


class EnvironmentManager:
    def __init__(self) -> None:
        self._cache: dict[str, Any] | None = None

    def scan(self, force: bool = False) -> dict[str, Any]:
        if self._cache and not force:
            return self._cache

        st_roots = [str(TOOLCHAINS_DIR), r"D:\ST", r"C:\ST", r"C:\Program Files\STMicroelectronics"]
        local_stm32 = {}
        for key, exe_name, args in (
            ("arm_none_eabi_gcc", "arm-none-eabi-gcc.exe", ["--version"]),
            ("arm_none_eabi_addr2line", "arm-none-eabi-addr2line.exe", ["--version"]),
            ("st_make", "make.exe", ["--version"]),
            ("openocd", "openocd.exe", ["--version"]),
            ("stm32_programmer_cli", "STM32_Programmer_CLI.exe", ["--version"]),
        ):
            p = _find_first_tool(st_roots, exe_name)
            ok, ver = _probe_version(p, args)
            local_stm32[key] = {"ok": ok, "path": p, "version": ver}

        eda = {
            "jlceda_pro": next(
                (p for p in (os.path.expandvars(r"%LOCALAPPDATA%\lceda-pro"), r"D:\lceda-pro", r"C:\lceda-pro") if Path(p).exists()),
                None,
            ),
            "altium_designer": next(
                (p for p in (r"D:\Altium Designer", r"C:\Program Files\Altium") if Path(p).exists()),
                None,
            ),
        }

        ngspice_bin = find_ngspice_bin_dir()
        ngspice_cm = find_ngspice_cm_dir()
        cm_count = len(list(ngspice_cm.glob("*.cm"))) if ngspice_cm else 0

        bundled_modules = {}
        for mod in ("serial", "elftools", "cmsis_svd", "pyocd", "numpy", "scipy", "matplotlib", "tree_sitter", "tree_sitter_c", "charset_normalizer", "lxml", "fastapi", "webview"):
            try:
                m = importlib.import_module(mod)
                bundled_modules[mod] = {"ok": True, "version": str(getattr(m, "__version__", "OK"))}
            except Exception as exc:
                bundled_modules[mod] = {"ok": False, "version": str(exc)[:60]}

        webview2 = _probe_webview2()
        result = {
            "data_dir": str(USER_DATA_DIR),
            "data_dir_is_ascii": str(USER_DATA_DIR).isascii(),
            "bundle_dir": str(BUNDLE_DIR),
            "edge_webview2": webview2,
            "ngspice": {
                "ok": ngspice_bin is not None,
                "bin_dir": str(ngspice_bin) if ngspice_bin else None,
                "cm_count": cm_count,
                "version": "ngspice-47 (libngspice-0.dll)" if ngspice_bin else "MISSING",
            },
            "local_stm32": local_stm32,
            "local_eda": {
                k: {"ok": v is not None, "path": v} for k, v in eda.items()
            },
            "bundled_modules": bundled_modules,
            "clangd_available": bool(shutil.which("clangd")),
            "portable_packs": PORTABLE_PACK_CATALOG,
            "summary": {
                "stm32_ready": sum(1 for v in local_stm32.values() if v["ok"]),
                "stm32_total": len(local_stm32),
                "core_ready": sum(1 for v in bundled_modules.values() if v["ok"]),
                "core_total": len(bundled_modules),
                "eda_ready": sum(1 for v in eda.values() if v is not None),
            },
        }
        self._cache = result
        return result

    def find_tool(self, key: str) -> str | None:
        info = self.scan().get("local_stm32", {}).get(key)
        return info["path"] if info and info["ok"] else None
