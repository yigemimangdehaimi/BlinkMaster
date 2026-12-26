"""Environment Doctor & Auto-Discovery Manifest Generator for 点灯大师 (BlinkMaster).

Audits all 6 dependency categories required for development, runtime execution,
and standalone Windows EXE packaging:
  1. local_stm32_toolchain
  2. local_eda_apps
  3. bundled_clis
  4. python_modules
  5. desktop_build_and_packaging
  6. optional_installer_tools (informational; does not fail all_required_ok)
"""
from __future__ import annotations

import importlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
VENV_SCRIPTS = Path(sys.executable).resolve().parent
MANIFEST_PATH = ROOT_DIR / "docs" / "toolchain_manifest.json"


def find_first(roots: list[str], filename: str) -> str | None:
    for r in roots:
        rp = Path(r)
        if not rp.exists():
            continue
        for hit in rp.rglob(filename):
            return str(hit)
    return None


def probe_version(exe: str | None, args: list[str]) -> tuple[bool, str]:
    if not exe or not Path(exe).exists():
        return False, "MISSING"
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
            timeout=10,
            env=env,
        )
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        # Skip pure separator banner lines like "-------" or "******"
        meaningful = next((ln for ln in lines if re.search(r"[A-Za-z0-9]", ln)), "")
        first_line = meaningful or (lines[0] if lines else "")
        return proc.returncode == 0, first_line[:120]
    except Exception as e:
        return False, str(e)[:120]


def probe_edge_webview2() -> dict:
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Microsoft"
        / "EdgeWebView"
        / "Application",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Microsoft"
        / "EdgeWebView"
        / "Application",
    ]
    for base in candidates:
        if not base.exists():
            continue
        ver_dirs = sorted(
            [d for d in base.iterdir() if d.is_dir() and re.match(r"^\d+(\.\d+)+$", d.name)],
            key=lambda d: [int(x) for x in d.name.split(".")],
            reverse=True,
        )
        for vd in ver_dirs:
            exe = vd / "msedgewebview2.exe"
            if exe.exists():
                return {"ok": True, "path": str(exe), "version": vd.name}
    return {"ok": False, "path": None, "version": "MISSING"}


def probe_webview2_loader_dlls() -> dict:
    try:
        import webview  # type: ignore

        lib_dir = Path(webview.__file__).parent / "lib"
        required = [
            "Microsoft.Web.WebView2.Core.dll",
            "Microsoft.Web.WebView2.WinForms.dll",
            "WebView2Loader.dll",
        ]
        found: dict[str, list[str]] = {}
        missing_dlls: list[str] = []
        for name in required:
            hits = [str(p.relative_to(lib_dir)) for p in lib_dir.rglob(name)]
            if hits:
                found[name] = hits
            else:
                missing_dlls.append(name)
        ok = len(missing_dlls) == 0
        summary = (
            f"{len(found)}/{len(required)} DLL sets in {lib_dir}"
            if ok
            else f"MISSING: {missing_dlls}"
        )
        return {"ok": ok, "path": str(lib_dir), "version": summary, "found": found, "missing": missing_dlls}
    except Exception as e:
        return {"ok": False, "path": None, "version": str(e)[:120]}


def probe_libusb_native_dll() -> dict:
    try:
        import libusb_package  # type: ignore

        dll_path = libusb_package.get_library_path()
        exists = bool(dll_path and Path(dll_path).exists())
        return {
            "ok": exists,
            "path": str(dll_path) if dll_path else None,
            "version": Path(dll_path).name if exists else "MISSING",
        }
    except Exception as e:
        return {"ok": False, "path": None, "version": str(e)[:120]}


def probe_pyinstaller_versioninfo() -> dict:
    try:
        from PyInstaller.utils.win32 import versioninfo  # type: ignore

        ok = hasattr(versioninfo, "VSVersionInfo")
        return {
            "ok": ok,
            "path": str(Path(versioninfo.__file__)),
            "version": "VSVersionInfo available" if ok else "VSVersionInfo missing",
        }
    except Exception as e:
        return {"ok": False, "path": None, "version": str(e)[:120]}


def probe_pillow_ico() -> dict:
    try:
        from PIL import IcoImagePlugin, Image  # type: ignore

        ok = hasattr(Image, "open") and hasattr(IcoImagePlugin, "IcoFile")
        ver = getattr(Image, "__version__", "OK")
        return {"ok": ok, "path": str(Path(IcoImagePlugin.__file__)), "version": f"Pillow {ver} (ICO ready)"}
    except Exception as e:
        return {"ok": False, "path": None, "version": str(e)[:120]}


def find_first_existing(paths: list[str | None]) -> str | None:
    for p in paths:
        if p and Path(p).exists():
            return str(p)
    return None


def main() -> int:
    st_roots = [r"D:\ST", r"C:\ST", r"C:\Program Files\STMicroelectronics"]

    local_tools = {
        "arm_none_eabi_gcc": (find_first(st_roots, "arm-none-eabi-gcc.exe"), ["--version"]),
        "arm_none_eabi_addr2line": (find_first(st_roots, "arm-none-eabi-addr2line.exe"), ["--version"]),
        "arm_none_eabi_gdb": (find_first(st_roots, "arm-none-eabi-gdb.exe"), ["--version"]),
        "st_make": (find_first(st_roots, "make.exe"), ["--version"]),
        "openocd": (find_first(st_roots, "openocd.exe"), ["--version"]),
        "stm32_programmer_cli": (find_first(st_roots, "STM32_Programmer_CLI.exe"), ["--version"]),
    }

    eda_apps = {
        "jlceda_pro": next(
            (
                p
                for p in [
                    os.path.expandvars(r"%LOCALAPPDATA%\lceda-pro"),
                    r"D:\lceda-pro",
                    r"C:\lceda-pro",
                    r"D:\JLCEDA-Pro",
                ]
                if Path(p).exists()
            ),
            None,
        ),
        "altium_designer": next(
            (
                p
                for p in [
                    r"D:\Altium Designer",
                    r"C:\Program Files\Altium",
                ]
                if Path(p).exists()
            ),
            None,
        ),
    }

    ngspice_dir = next((p for p in [ROOT_DIR / "toolchains" / "ngspice" / "bin", ROOT_DIR / "toolchains" / "ngspice" / "ucrt64" / "bin"] if (p / "libngspice-0.dll").exists()), ROOT_DIR / "toolchains" / "ngspice" / "bin")
    ngspice_exe = ngspice_dir / "ngspice_con.exe"
    ngspice_dll = ngspice_dir / "libngspice-0.dll"
    bundled_clis = {
        "cmake": (str(VENV_SCRIPTS / "cmake.exe"), ["--version"]),
        "ninja": (str(VENV_SCRIPTS / "ninja.exe"), ["--version"]),
        "pyocd": (str(VENV_SCRIPTS / "pyocd.exe"), ["--version"]),
        "esptool": (str(VENV_SCRIPTS / "esptool.exe"), ["version"]),
        "ngspice": (str(ngspice_exe), ["-v"]),
    }

    py_modules = [
        "serial",
        "elftools",
        "intelhex",
        "cmsis_svd",
        "pyocd",
        "usb",
        "libusb_package",
        "hid",
        "pylink",
        "yaml",
        "zstandard",
        "PIL",
        "psutil",
        "watchfiles",
        "lxml",
        "charset_normalizer",
        "tree_sitter",
        "tree_sitter_c",
        "tree_sitter_cpp",
        "numpy",
        "scipy",
        "matplotlib",
        "fastapi",
        "uvicorn",
        "websockets",
        "pydantic",
        "httpx",
        "openai",
        "litellm",
        "langgraph",
        "mcp",
        "fastmcp",
        "webview",
        "PyInstaller",
        "pefile",
        "win32api",
    ]

    report: dict = {
        "app_name": "点灯大师",
        "app_slug": "BlinkMaster",
        "python": sys.executable,
        "python_version": sys.version.split()[0],
        "local_stm32_toolchain": {},
        "local_eda_apps": {},
        "bundled_clis": {},
        "python_modules": {},
        "desktop_build_and_packaging": {},
        "optional_installer_tools": {},
    }

    missing: list[str] = []
    optional_missing: list[str] = []

    print("=== 1. Local Auto-Discovered STM32 Toolchain ===")
    for k, (path, args) in local_tools.items():
        ok, ver = probe_version(path, args)
        report["local_stm32_toolchain"][k] = {"ok": ok, "path": path, "version": ver}
        print(f"  [{'OK' if ok else 'MISS'}] {k:<26} {ver}")
        if not ok:
            missing.append(k)

    print("=== 2. Local EDA Apps ===")
    for k, path in eda_apps.items():
        ok = path is not None
        report["local_eda_apps"][k] = {"ok": ok, "path": path}
        print(f"  [{'OK' if ok else 'MISS'}] {k:<26} {path or 'NOT FOUND'}")
        if not ok:
            missing.append(k)

    print("=== 3. Bundled Portable CLIs & Native Engines ===")
    for k, (path, args) in bundled_clis.items():
        ok, ver = probe_version(path, args)
        extra = {}
        if k == "ngspice":
            dll_ok = ngspice_dll.exists()
            extra["libngspice_dll"] = str(ngspice_dll) if dll_ok else None
            extra["libngspice_dll_ok"] = dll_ok
            ok = ok and dll_ok
            ver = f"{ver} | libngspice-0.dll={'OK' if dll_ok else 'MISSING'}"
        report["bundled_clis"][k] = {"ok": ok, "path": path, "version": ver, **extra}
        print(f"  [{'OK' if ok else 'MISS'}] {k:<26} {ver}")
        if not ok:
            missing.append(k)

    print("=== 4. Bundled Python Core & Packaging Modules ===")
    for mod in py_modules:
        try:
            m = importlib.import_module(mod)
            ver = getattr(m, "__version__", None)
            if not ver:
                try:
                    import importlib.metadata as md

                    dist_map = {
                        "yaml": "PyYAML",
                        "PIL": "Pillow",
                        "serial": "pyserial",
                        "elftools": "pyelftools",
                        "usb": "pyusb",
                        "hid": "hidapi",
                        "pylink": "pylink-square",
                        "webview": "pywebview",
                        "win32api": "pywin32",
                        "cmsis_svd": "cmsis-svd",
                        "libusb_package": "libusb-package",
                        "tree_sitter": "tree-sitter",
                        "tree_sitter_c": "tree-sitter-c",
                        "tree_sitter_cpp": "tree-sitter-cpp",
                        "charset_normalizer": "charset-normalizer",
                    }
                    ver = md.version(dist_map.get(mod, mod))
                except Exception:
                    ver = "OK"
            report["python_modules"][mod] = {"ok": True, "version": str(ver)}
            print(f"  [OK] {mod:<20} {ver}")
        except Exception as e:
            report["python_modules"][mod] = {"ok": False, "error": str(e)}
            print(f"  [MISS] {mod:<20} {e}")
            missing.append(mod)

    print("=== 5. Desktop App Build & EXE Packaging Dependencies ===")
    node_exe = shutil.which("node.exe") or shutil.which("node")
    node_ok, node_ver = probe_version(node_exe, ["--version"])
    npm_cmd = shutil.which("npm.cmd")
    npm_ok, npm_ver = probe_version(npm_cmd, ["--version"])
    pyi_exe = str(VENV_SCRIPTS / "pyinstaller.exe")
    pyi_ok, pyi_ver = probe_version(pyi_exe, ["--version"])
    git_exe = shutil.which("git.exe") or shutil.which("git")
    git_ok, git_ver = probe_version(git_exe, ["--version"])

    packaging_checks = {
        "node_js": {"ok": node_ok, "path": node_exe, "version": node_ver},
        "npm_cli": {"ok": npm_ok, "path": npm_cmd, "version": npm_ver},
        "portable_git": {"ok": git_ok, "path": git_exe, "version": git_ver},
        "edge_webview2_runtime": probe_edge_webview2(),
        "pyinstaller_cli": {"ok": pyi_ok, "path": pyi_exe, "version": pyi_ver},
        "pyinstaller_versioninfo": probe_pyinstaller_versioninfo(),
        "webview2_loader_dlls": probe_webview2_loader_dlls(),
        "libusb_native_dll": probe_libusb_native_dll(),
        "pillow_ico_builder": probe_pillow_ico(),
    }
    for k, info in packaging_checks.items():
        report["desktop_build_and_packaging"][k] = info
        print(f"  [{'OK' if info['ok'] else 'MISS'}] {k:<26} {info['version']}")
        if not info["ok"]:
            missing.append(k)

    print("=== 6. Optional Windows Installer & Post-Processing Tools ===")
    iscc_path = find_first_existing(
        [
            shutil.which("ISCC.exe"),
            r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"),
        ]
    )
    iscc_ok, iscc_ver = probe_version(iscc_path, ["/?"] if False else []) if iscc_path else (False, "NOT INSTALLED")
    if iscc_path:
        iscc_ok, iscc_ver = True, f"Found ({iscc_path})"

    nsis_path = find_first_existing(
        [
            shutil.which("makensis.exe"),
            r"C:\Program Files (x86)\NSIS\makensis.exe",
        ]
    )
    nsis_ok, nsis_ver = probe_version(nsis_path, ["/VERSION"]) if nsis_path else (False, "NOT INSTALLED")

    upx_path = shutil.which("upx.exe")
    upx_ok, upx_ver = probe_version(upx_path, ["--version"]) if upx_path else (False, "NOT INSTALLED (intentionally skipped for AV safety)")

    cl_path = shutil.which("cl.exe")
    cargo_path = shutil.which("cargo.exe")
    native_cc_ok = bool(cl_path or cargo_path)
    native_cc_ver = (
        f"cl={cl_path or 'no'}, cargo={cargo_path or 'no'}"
        if native_cc_ok
        else "NOT INSTALLED (not needed for PyInstaller + pywebview)"
    )

    clangd_path = shutil.which("clangd.exe") or shutil.which("clangd")
    clangd_ok, clangd_ver = probe_version(clangd_path, ["--version"]) if clangd_path else (False, "NOT INSTALLED")

    optional_checks = {
        "clangd_lsp": {
            "ok": clangd_ok,
            "path": clangd_path,
            "version": clangd_ver,
            "note": "Optional Pro C/C++ LSP server (downloadable via Toolchain Manager; tree-sitter-c/cpp provides built-in zero-config symbol navigation)",
        },
        "inno_setup_iscc": {
            "ok": iscc_ok,
            "path": iscc_path,
            "version": iscc_ver,
            "note": "Optional: only needed to compile Setup Wizard .exe (Portable .zip works natively)",
        },
        "nsis_makensis": {
            "ok": nsis_ok,
            "path": nsis_path,
            "version": nsis_ver,
            "note": "Optional alternative to Inno Setup",
        },
        "upx_packer": {
            "ok": upx_ok,
            "path": upx_path,
            "version": upx_ver,
            "note": "Not recommended with PyInstaller DLL bundles (Defender false positives & slower startup)",
        },
        "c_or_rust_compiler": {
            "ok": native_cc_ok,
            "path": cl_path or cargo_path,
            "version": native_cc_ver,
            "note": "Not required for PyInstaller + pywebview (only needed if switching to Tauri/Nuitka)",
        },
    }
    for k, info in optional_checks.items():
        report["optional_installer_tools"][k] = info
        tag = "OK" if info["ok"] else "OPT"
        print(f"  [{tag:<3}] {k:<26} {info['version']}")
        if not info["ok"]:
            optional_missing.append(k)

    report["all_required_ok"] = len(missing) == 0
    report["all_ok"] = len(missing) == 0
    report["missing"] = missing
    report["optional_missing"] = optional_missing
    MANIFEST_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = (
        "ALL REQUIRED PASSED (0 missing)"
        if not missing
        else f"MISSING {len(missing)} REQUIRED: {missing}"
    )
    print(f"\n=== SUMMARY: {summary} | Optional absent: {len(optional_missing)} ===")
    print(f"Manifest saved to: {MANIFEST_PATH}")
    return 0 if not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
