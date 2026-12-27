"""Check 13: Modular architecture imports, Pydantic v2 contract validation & <=500 line gate."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any

MAX_LINES_PER_FILE = 500


def run_architecture_and_contracts_check(root_dir: Path) -> dict[str, Any]:
    required_pkgs = (
        "app.contracts",
        "app.core_container",
        "app.routers",
        "app.squad",
        "app.mcu",
        "app.ide",
        "app.arch",
        "app.selftest",
        "app.ai_bridge.tool_schemas",
        "app.ai_bridge.tools_registry",
    )
    missing_pkgs: list[str] = []
    for mod_name in required_pkgs:
        try:
            importlib.import_module(mod_name)
        except Exception as exc:
            missing_pkgs.append(f"{mod_name}: {exc}")

    # Verify Pydantic v2 typed validation & secret stripping
    pydantic_ok = False
    try:
        from app.contracts import AppSettingsModel, validate_settings_dict
        from app.settings_manager import _normalize_settings

        validated = validate_settings_dict({"editor": {"fontSize": 14}})
        norm = _normalize_settings({"ai": {"api_key": "should-never-persist", "maxToolRounds": 99}})
        pydantic_ok = bool(
            isinstance(AppSettingsModel.model_validate(validated), AppSettingsModel)
            and validated["editor"]["fontSize"] == 14
            and norm["ai"]["maxToolRounds"] == 12
            and "api_key" not in norm["ai"]
        )
    except Exception:
        pydantic_ok = False

    is_frozen = bool(getattr(sys, "frozen", False))
    app_dir = root_dir / "app"
    ui_src_dir = root_dir / "ui" / "src"
    oversized_files: list[str] = []
    max_file_lines = 0
    max_file_name = ""
    scanned_files = 0

    if not is_frozen and app_dir.exists() and ui_src_dir.exists():
        for base, exts in ((app_dir, {".py"}), (ui_src_dir, {".ts", ".tsx"})):
            for fp in sorted(base.rglob("*")):
                if not fp.is_file() or fp.suffix.lower() not in exts or "__pycache__" in fp.parts:
                    continue
                cnt = len(fp.read_text(encoding="utf-8", errors="ignore").splitlines())
                scanned_files += 1
                if cnt > max_file_lines:
                    max_file_lines = cnt
                    max_file_name = str(fp.relative_to(root_dir)).replace("\\", "/")
                if cnt > MAX_LINES_PER_FILE:
                    oversized_files.append(f"{str(fp.relative_to(root_dir)).replace(chr(92), '/')}:{cnt}")

    ok = bool(not missing_pkgs and pydantic_ok and len(oversized_files) == 0)
    return {
        "ok": ok,
        "frozen_runtime": is_frozen,
        "missing_pkgs": missing_pkgs,
        "pydantic_v2_ok": pydantic_ok,
        "scanned_files": scanned_files,
        "max_lines_limit": MAX_LINES_PER_FILE,
        "max_file": f"{max_file_name}:{max_file_lines}" if max_file_name else None,
        "oversized_files": oversized_files,
    }
