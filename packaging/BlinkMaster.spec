# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller --onedir spec for 点灯大师 (BlinkMaster) standalone Windows desktop AI IDE."""
import sysconfig
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH).resolve().parent
VENV_SP = Path(sysconfig.get_paths()["purelib"])

# Prefer self-contained toolchains inside BlinkMaster; fallback to sibling runtime if absent
NGSPICE_BIN = next(
    (
        p
        for p in (
            ROOT / "toolchains" / "ngspice" / "bin",
            ROOT.parent / "embedded-agent-runtime" / "toolchains" / "ngspice" / "ucrt64" / "bin",
        )
        if (p / "libngspice-0.dll").exists()
    ),
    ROOT / "toolchains" / "ngspice" / "bin",
)
NGSPICE_CM = next(
    (
        p
        for p in (
            ROOT / "toolchains" / "ngspice" / "lib" / "ngspice",
            ROOT.parent / "embedded-agent-runtime" / "toolchains" / "ngspice" / "ucrt64" / "lib" / "ngspice",
        )
        if p.exists() and any(p.glob("*.cm"))
    ),
    ROOT / "toolchains" / "ngspice" / "lib" / "ngspice",
)

datas = [
    (str(ROOT / "ui" / "dist"), "ui_dist"),
    (str(ROOT / "skills"), "skills"),
    (str(ROOT / "demo_project"), "demo_project"),
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "eda_plugins"), "eda_plugins"),
]

# WebView2 Loader & WinForms DLLs
webview_lib = VENV_SP / "webview" / "lib"
if webview_lib.exists():
    datas.append((str(webview_lib), "webview/lib"))

# libusb-1.0.dll for ST-Link / DAPLink
binaries = []
libusb_dll = VENV_SP / "libusb_package" / "libusb-1.0.dll"
if libusb_dll.exists():
    binaries.append((str(libusb_dll), "libusb_package"))

# pywin32 DLLs for Windows Credential Manager & DPAPI (win32cred / win32crypt)
pywin32_sys32 = VENV_SP / "pywin32_system32"
if pywin32_sys32.exists():
    for dll in sorted(pywin32_sys32.glob("*.dll")):
        binaries.append((str(dll), "pywin32_system32"))

# ngspice-47 runtime DLLs (all 18 DLLs) + 7 XSPICE code models
if NGSPICE_BIN.exists():
    for dll in sorted(NGSPICE_BIN.glob("*.dll")):
        binaries.append((str(dll), "toolchains/ngspice/bin"))
if NGSPICE_CM.exists():
    for cm in sorted(NGSPICE_CM.glob("*.cm")):
        datas.append((str(cm), "toolchains/ngspice/lib/ngspice"))

# Collect data & dynamic libs for tree-sitter C/C++, cmsis_svd
for pkg in ("tree_sitter", "tree_sitter_c", "tree_sitter_cpp", "cmsis_svd"):
    datas += collect_data_files(pkg)
    binaries += collect_dynamic_libs(pkg)

hiddenimports = (
    [
        "app",
        "app.main",
        "app.server",
        "app.paths",
        "app.env_manager",
        "app.code_ide",
        "app.serial_hub",
        "app.mcu_devops",
        "app.sim_eda",
        "app.orchestrator",
        "app.req_bom_advisor",
        "app.eda_bridge",
        "app.secret_store",
        "app.settings_manager",
        "win32cred",
        "win32crypt",
        "pywintypes",
        "app.ai_bridge",
        "app.ai_bridge.analyzer",
        "app.ai_bridge.tools_registry",
        "app.ai_bridge.mcp_protocol",
        "uvicorn.logging",
        "uvicorn.loops.auto",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan.on",
        "serial.tools.list_ports",
        "charset_normalizer.md__mypyc",
        "clr",
        "pythonnet",
        "webview",
        "webview.platforms.edgechromium",
        "webview.platforms.winforms",
    ]
    + collect_submodules("app")
    + collect_submodules("tree_sitter_c")
    + collect_submodules("tree_sitter_cpp")
    + collect_submodules("scipy.signal")
    + collect_submodules("scipy.fft")
    + collect_submodules("websockets")
    + collect_submodules("elftools")
)

a = Analysis(
    [str(ROOT / "app" / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["litellm", "langgraph", "tkinter", "pytest", "IPython", "jupyter", "notebook"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="点灯大师",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(ROOT / "assets" / "blinkmaster.ico"),
    version=str(ROOT / "packaging" / "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="BlinkMaster",
)
