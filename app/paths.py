"""Cross-environment path resolver (dev vs frozen PyInstaller + strict ASCII data dir)."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_bundle_dir() -> Path:
    if _is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_app_root() -> Path:
    if _is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_user_data_dir() -> Path:
    """Guarantee a pure-ASCII writable directory so ngspice/OpenOCD never hit ANSI fopen bugs."""
    local_app = os.environ.get("LOCALAPPDATA", "")
    candidates = []
    if local_app:
        candidates.append(Path(local_app) / "BlinkMaster")
    candidates.append(Path(r"C:\Users\Public\BlinkMasterData"))
    candidates.append(Path(r"C:\BlinkMasterData"))

    for c in candidates:
        if not str(c).isascii():
            continue
        try:
            c.mkdir(parents=True, exist_ok=True)
            probe = c / ".write_probe"
            probe.write_text("ok", encoding="ascii")
            probe.unlink(missing_ok=True)
            return c
        except Exception:
            continue
    fallback = get_app_root() / "_blinkmaster_data"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


BUNDLE_DIR = get_bundle_dir()
APP_ROOT = get_app_root()
USER_DATA_DIR = get_user_data_dir()

UI_DIST_DIR = BUNDLE_DIR / "ui_dist" if (BUNDLE_DIR / "ui_dist").exists() else APP_ROOT / "ui" / "dist"
SKILLS_DIR = BUNDLE_DIR / "skills" if (BUNDLE_DIR / "skills").exists() else APP_ROOT / "skills"
DEMO_PROJECT_DIR = (
    BUNDLE_DIR / "demo_project" / "STM32F407_FOC_Demo"
    if (BUNDLE_DIR / "demo_project" / "STM32F407_FOC_Demo").exists()
    else APP_ROOT / "demo_project" / "STM32F407_FOC_Demo"
)
ASSETS_DIR = BUNDLE_DIR / "assets" if (BUNDLE_DIR / "assets").exists() else APP_ROOT / "assets"
EDA_PLUGINS_DIR = BUNDLE_DIR / "eda_plugins" if (BUNDLE_DIR / "eda_plugins").exists() else APP_ROOT / "eda_plugins"

CONFIG_DIR = USER_DATA_DIR / "config"
LOGS_DIR = USER_DATA_DIR / "logs"
CAPTURES_DIR = USER_DATA_DIR / "captures"
TOOLCHAINS_DIR = USER_DATA_DIR / "toolchains"
SNAPSHOTS_DIR = USER_DATA_DIR / "snapshots"
USER_SKILLS_DIR = USER_DATA_DIR / "user_skills"
ENDPOINT_FILE = USER_DATA_DIR / "runtime_endpoint.json"

for _d in (CONFIG_DIR, LOGS_DIR, CAPTURES_DIR, TOOLCHAINS_DIR, SNAPSHOTS_DIR, USER_SKILLS_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def find_ngspice_bin_dir() -> Path | None:
    candidates = [
        BUNDLE_DIR / "toolchains" / "ngspice" / "bin",
        APP_ROOT / "toolchains" / "ngspice" / "bin",
        APP_ROOT.parent / "embedded-agent-runtime" / "toolchains" / "ngspice" / "ucrt64" / "bin",
        TOOLCHAINS_DIR / "ngspice" / "bin",
    ]
    for c in candidates:
        if (c / "libngspice-0.dll").exists():
            return c
    return None


def find_ngspice_cm_dir() -> Path | None:
    candidates = [
        BUNDLE_DIR / "toolchains" / "ngspice" / "lib" / "ngspice",
        APP_ROOT / "toolchains" / "ngspice" / "lib" / "ngspice",
        APP_ROOT.parent / "embedded-agent-runtime" / "toolchains" / "ngspice" / "ucrt64" / "lib" / "ngspice",
        TOOLCHAINS_DIR / "ngspice" / "lib" / "ngspice",
    ]
    for c in candidates:
        if c.exists() and any(c.glob("*.cm")):
            return c
    return None
