"""Unified VS Code-style settings engine for BlinkMaster (点灯大师).

Persists IDE, Workbench, AI tuning/prompts, Serial/VOFA+, and Toolchain path overrides
into CONFIG_DIR / "settings.json". Guarantees zero plaintext secrets ever hit disk.
"""
from __future__ import annotations

import copy
import json
from typing import Any

from app.contracts import validate_settings_dict
from app.paths import CONFIG_DIR

SETTINGS_FILE = CONFIG_DIR / "settings.json"

FORBIDDEN_SECRET_KEYS = {"api_key", "apikey", "secret", "token", "access_token", "password"}

DEFAULT_SETTINGS: dict[str, Any] = {
    "editor": {
        "fontSize": 13,
        "fontFamily": 'Consolas, "Cascadia Code", "Courier New", monospace',
        "tabSize": 4,
        "wordWrap": "off",
        "minimap": True,
        "lineNumbers": "on",
        "renderWhitespace": "selection",
        "bracketPairColorization": True,
        "defaultEncoding": "auto",
        "createBackupSnapshots": True,
        "diffSideBySide": True,
        "showBreadcrumbs": True,
    },
    "workbench": {
        "defaultTreeMode": "keil",
        "uiFontScale": 100,
        "restoreLastWorkspace": True,
        "defaultBottomTab": "scope",
        "confirmAcceptAllPatches": False,
    },
    "ai": {
        "temperature": 0.25,
        "maxTokens": 2048,
        "maxToolRounds": 6,
        "enableThinkingStream": True,
        "enableVisionMultimodal": True,
        "autoInjectSkills": True,
        "disabledSkills": [],
        "globalSystemPrompt": "",
        "rolePrompts": {
            "lead": "",
            "firmware": "",
            "hardware": "",
            "triage": "",
            "vision": "",
        },
    },
    "serial": {
        "defaultBaudrate": 921600,
        "defaultProtocol": "justfloat",
        "scopeWindowPoints": 360,
        "autoExperimentAllowed": True,
        "maxTargetRpmLimit": 3000.0,
        "udpForwardEnabled": False,
        "udpForwardHost": "127.0.0.1",
        "udpForwardPort": 1347,
    },
    "toolchains": {
        "gccPath": "",
        "addr2linePath": "",
        "openocdPath": "",
        "cubeProgrammerPath": "",
        "jlcedaPath": "",
        "altiumX2Path": "",
        "mcpPreferredPort": 18666,
    },
}


def _strip_secrets(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            k: _strip_secrets(v)
            for k, v in obj.items()
            if str(k).lower() not in FORBIDDEN_SECRET_KEYS
        }
    if isinstance(obj, list):
        return [_strip_secrets(x) for x in obj]
    return obj


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in patch.items():
        if k not in out:
            continue
        if isinstance(out[k], dict) and isinstance(v, dict):
            if k == "rolePrompts":
                rp = copy.deepcopy(out[k])
                for rk, rv in v.items():
                    if rk in rp:
                        rp[rk] = str(rv or "")
                out[k] = rp
            else:
                out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _clamp_int(val: Any, default: int, lo: int, hi: int) -> int:
    try:
        n = int(round(float(val)))
    except Exception:
        return default
    return max(lo, min(hi, n))


def _clamp_float(val: Any, default: float, lo: float, hi: float) -> float:
    try:
        n = float(val)
    except Exception:
        return default
    return max(lo, min(hi, n))


def _sanitize_enum(val: Any, default: str, allowed: set[str]) -> str:
    s = str(val if val is not None else default).strip()
    return s if s in allowed else default


def _normalize_settings(raw: dict[str, Any]) -> dict[str, Any]:
    s = _deep_merge(DEFAULT_SETTINGS, _strip_secrets(raw if isinstance(raw, dict) else {}))

    ed = s["editor"]
    ed["fontSize"] = _clamp_int(ed.get("fontSize"), 13, 10, 26)
    ed["fontFamily"] = str(ed.get("fontFamily") or DEFAULT_SETTINGS["editor"]["fontFamily"]).strip() or DEFAULT_SETTINGS["editor"]["fontFamily"]
    ed["tabSize"] = _clamp_int(ed.get("tabSize"), 4, 2, 8)
    ed["wordWrap"] = _sanitize_enum(ed.get("wordWrap"), "off", {"off", "on"})
    ed["minimap"] = bool(ed.get("minimap", True))
    ed["lineNumbers"] = _sanitize_enum(ed.get("lineNumbers"), "on", {"on", "relative", "off"})
    ed["renderWhitespace"] = _sanitize_enum(ed.get("renderWhitespace"), "selection", {"selection", "all", "none"})
    ed["bracketPairColorization"] = bool(ed.get("bracketPairColorization", True))
    ed["defaultEncoding"] = _sanitize_enum(ed.get("defaultEncoding"), "auto", {"auto", "utf-8", "gbk"})
    ed["createBackupSnapshots"] = bool(ed.get("createBackupSnapshots", True))
    ed["diffSideBySide"] = bool(ed.get("diffSideBySide", True))
    ed["showBreadcrumbs"] = bool(ed.get("showBreadcrumbs", True))

    wb = s["workbench"]
    wb["defaultTreeMode"] = _sanitize_enum(wb.get("defaultTreeMode"), "keil", {"keil", "physical"})
    wb["uiFontScale"] = _clamp_int(wb.get("uiFontScale"), 100, 85, 120)
    wb["restoreLastWorkspace"] = bool(wb.get("restoreLastWorkspace", True))
    wb["defaultBottomTab"] = _sanitize_enum(wb.get("defaultBottomTab"), "scope", {"scope", "terminal", "serial", "problems"})
    wb["confirmAcceptAllPatches"] = bool(wb.get("confirmAcceptAllPatches", False))

    ai = s["ai"]
    ai["temperature"] = round(_clamp_float(ai.get("temperature"), 0.25, 0.0, 1.5), 2)
    ai["maxTokens"] = _clamp_int(ai.get("maxTokens"), 2048, 256, 16384)
    ai["maxToolRounds"] = _clamp_int(ai.get("maxToolRounds"), 6, 1, 12)
    ai["enableThinkingStream"] = bool(ai.get("enableThinkingStream", True))
    ai["enableVisionMultimodal"] = bool(ai.get("enableVisionMultimodal", True))
    ai["autoInjectSkills"] = bool(ai.get("autoInjectSkills", True))
    raw_dis = ai.get("disabledSkills")
    ai["disabledSkills"] = sorted({str(x).strip() for x in raw_dis if str(x).strip()}) if isinstance(raw_dis, list) else []
    ai["globalSystemPrompt"] = str(ai.get("globalSystemPrompt") or "")
    rp = copy.deepcopy(DEFAULT_SETTINGS["ai"]["rolePrompts"])
    if isinstance(ai.get("rolePrompts"), dict):
        for rid in rp:
            if rid in ai["rolePrompts"]:
                rp[rid] = str(ai["rolePrompts"][rid] or "")
    ai["rolePrompts"] = rp

    ser = s["serial"]
    ser["defaultBaudrate"] = _clamp_int(ser.get("defaultBaudrate"), 921600, 9600, 3000000)
    ser["defaultProtocol"] = _sanitize_enum(ser.get("defaultProtocol"), "justfloat", {"justfloat", "firewater", "raw", "binary_struct"})
    ser["scopeWindowPoints"] = _clamp_int(ser.get("scopeWindowPoints"), 360, 120, 1500)
    ser["autoExperimentAllowed"] = bool(ser.get("autoExperimentAllowed", True))
    ser["maxTargetRpmLimit"] = round(_clamp_float(ser.get("maxTargetRpmLimit"), 3000.0, 100.0, 20000.0), 1)
    ser["udpForwardEnabled"] = bool(ser.get("udpForwardEnabled", False))
    ser["udpForwardHost"] = str(ser.get("udpForwardHost") or "127.0.0.1").strip() or "127.0.0.1"
    ser["udpForwardPort"] = _clamp_int(ser.get("udpForwardPort"), 1347, 1024, 65535)

    tc = s["toolchains"]
    for k in ("gccPath", "addr2linePath", "openocdPath", "cubeProgrammerPath", "jlcedaPath", "altiumX2Path"):
        tc[k] = str(tc.get(k) or "").strip()
    tc["mcpPreferredPort"] = _clamp_int(tc.get("mcpPreferredPort"), 18666, 1024, 65535)

    return validate_settings_dict(_strip_secrets(s))


class SettingsManager:
    def __init__(self) -> None:
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        if SETTINGS_FILE.exists():
            try:
                raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    return _normalize_settings(raw)
            except Exception:
                pass
        return copy.deepcopy(DEFAULT_SETTINGS)

    def _persist(self) -> None:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        safe = _strip_secrets(self._data)
        SETTINGS_FILE.write_text(json.dumps(safe, ensure_ascii=False, indent=2), encoding="utf-8")

    def defaults(self) -> dict[str, Any]:
        return copy.deepcopy(DEFAULT_SETTINGS)

    def get_all(self) -> dict[str, Any]:
        return copy.deepcopy(self._data)

    def update(self, patch: dict[str, Any], replace_all: bool = False) -> dict[str, Any]:
        clean_patch = _strip_secrets(patch if isinstance(patch, dict) else {})
        merged = clean_patch if replace_all else _deep_merge(self._data, clean_patch)
        self._data = _normalize_settings(merged)
        self._persist()
        return self.get_all()

    def reset_key(self, dotted_key: str | None = None) -> dict[str, Any]:
        if not dotted_key or dotted_key in ("*", "all"):
            self._data = copy.deepcopy(DEFAULT_SETTINGS)
            self._persist()
            return self.get_all()
        parts = [p for p in str(dotted_key).split(".") if p]
        if not parts:
            return self.get_all()
        cur_def: Any = DEFAULT_SETTINGS
        cur_val: Any = self._data
        for p in parts[:-1]:
            if not isinstance(cur_def, dict) or p not in cur_def or not isinstance(cur_val, dict):
                return self.get_all()
            cur_def = cur_def[p]
            cur_val = cur_val[p]
        leaf = parts[-1]
        if isinstance(cur_def, dict) and leaf in cur_def and isinstance(cur_val, dict):
            cur_val[leaf] = copy.deepcopy(cur_def[leaf])
            self._data = _normalize_settings(self._data)
            self._persist()
        return self.get_all()
