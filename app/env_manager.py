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


def _find_tools_bulk(roots: list[str], targets: dict[str, str]) -> dict[str, str | None]:
    """Single-pass directory scan for multiple tool executables (much faster than repeated rglob)."""
    found: dict[str, str | None] = {k: None for k in targets}
    name_to_keys: dict[str, list[str]] = {}
    for k, fname in targets.items():
        name_to_keys.setdefault(fname.lower(), []).append(k)
    remaining = len(targets)
    for r in roots:
        if remaining <= 0:
            break
        rp = Path(r)
        if not rp.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(rp):
            # Skip huge unrelated folders like docs/examples/jre/plugins inside CubeIDE
            low_dp = dirpath.lower()
            if "plugins" in dirnames and "stm32cubeide" in low_dp:
                # Keep only gnu-tools / command-line-tools subtrees under CubeIDE plugins
                pass
            for fn in filenames:
                keys = name_to_keys.get(fn.lower())
                if not keys:
                    continue
                full = os.path.join(dirpath, fn)
                for k in keys:
                    if found[k] is None:
                        found[k] = full
                        remaining -= 1
            if remaining <= 0:
                break
    return found


def _probe_version(exe: str | None, args: list[str]) -> tuple[bool, str]:
    if not exe or not Path(exe).exists():
        return False, "未检测到"
    try:
        env = os.environ.copy()
        env["PATH"] = str(Path(exe).parent) + os.pathsep + env.get("PATH", "")
        proc = subprocess.run(
            [exe, *args],
            stdin=subprocess.DEVNULL,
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
        self.toolchain_overrides: dict[str, str] = {}

    def set_overrides(self, overrides: dict[str, str] | None) -> None:
        clean: dict[str, str] = {}
        if isinstance(overrides, dict):
            for k, v in overrides.items():
                sv = str(v or "").strip()
                if sv:
                    clean[str(k)] = sv
        if clean != self.toolchain_overrides:
            self.toolchain_overrides = clean
            self._cache = None

    def scan(self, force: bool = False) -> dict[str, Any]:
        if self._cache and not force:
            return self._cache

        st_roots = [str(TOOLCHAINS_DIR), r"D:\ST", r"C:\ST", r"C:\Program Files\STMicroelectronics"]
        ov = self.toolchain_overrides
        ov_key_map = {
            "arm_none_eabi_gcc": "gccPath",
            "arm_none_eabi_addr2line": "addr2linePath",
            "openocd": "openocdPath",
            "stm32_programmer_cli": "cubeProgrammerPath",
        }
        tool_specs = (
            ("arm_none_eabi_gcc", "arm-none-eabi-gcc.exe", ["--version"]),
            ("arm_none_eabi_addr2line", "arm-none-eabi-addr2line.exe", ["--version"]),
            ("st_make", "make.exe", ["--version"]),
            ("openocd", "openocd.exe", ["--version"]),
            ("stm32_programmer_cli", "STM32_Programmer_CLI.exe", ["--version"]),
        )
        missing_targets: dict[str, str] = {}
        resolved_paths: dict[str, str | None] = {}
        for key, exe_name, _ in tool_specs:
            p = None
            custom_key = ov_key_map.get(key)
            if custom_key and ov.get(custom_key):
                cand = Path(ov[custom_key])
                if cand.is_file():
                    p = str(cand)
                elif cand.is_dir():
                    sub = _find_first_tool([str(cand)], exe_name)
                    if sub:
                        p = sub
            resolved_paths[key] = p
            if not p:
                missing_targets[key] = exe_name
        if missing_targets:
            bulk = _find_tools_bulk(st_roots, missing_targets)
            for key, hit in bulk.items():
                if not resolved_paths.get(key):
                    resolved_paths[key] = hit
        local_stm32 = {}
        for key, _exe_name, args in tool_specs:
            custom_key = ov_key_map.get(key)
            p = resolved_paths.get(key)
            ok, ver = _probe_version(p, args)
            local_stm32[key] = {"ok": ok, "path": p, "version": ver, "custom": bool(custom_key and ov.get(custom_key))}

        jlc_custom = ov.get("jlcedaPath", "")
        ad_custom = ov.get("altiumX2Path", "")
        eda = {
            "jlceda_pro": (
                jlc_custom if jlc_custom and Path(jlc_custom).exists()
                else next(
                    (p for p in (os.path.expandvars(r"%LOCALAPPDATA%\lceda-pro"), r"D:\lceda-pro", r"C:\lceda-pro") if Path(p).exists()),
                    None,
                )
            ),
            "altium_designer": (
                ad_custom if ad_custom and Path(ad_custom).exists()
                else next(
                    (p for p in (r"D:\Altium Designer", r"C:\Program Files\Altium") if Path(p).exists()),
                    None,
                )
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
