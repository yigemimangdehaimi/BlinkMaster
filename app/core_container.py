"""BlinkMasterCore dependency-injection container uniting all backend services."""
from __future__ import annotations

import secrets
from typing import Any

from app.ai_bridge.analyzer import TelemetryAnalyzer
from app.ai_bridge.tools_registry import AIToolsRegistry
from app.arch import RequirementBomAdvisor
from app.eda_bridge import EdaBridgeManager
from app.env_manager import EnvironmentManager
from app.ide import CodeIdeEngine
from app.mcu import McuDevOps
from app.paths import DEMO_PROJECT_DIR
from app.serial_hub import SerialHub
from app.settings_manager import SETTINGS_FILE, SettingsManager
from app.squad import SquadOrchestrator


class BlinkMasterCore:
    def __init__(self) -> None:
        self.token = secrets.token_urlsafe(18)
        self.settings = SettingsManager()
        self.env = EnvironmentManager()
        # Keep DEMO_PROJECT_DIR as startup default so self-tests and first-run work deterministically
        self.ide = CodeIdeEngine(DEMO_PROJECT_DIR)
        self.serial_hub = SerialHub()
        self.analyzer = TelemetryAnalyzer()
        self.mcu = McuDevOps(self.env, self.serial_hub)
        self.advisor = RequirementBomAdvisor()
        self.eda_bridge = EdaBridgeManager(self.env, self.ide, self.advisor)
        self.tools = AIToolsRegistry(
            self.ide, self.serial_hub, self.analyzer, self.mcu, self.advisor, self.eda_bridge
        )
        self.squad = SquadOrchestrator(self.tools)
        self.apply_settings()

    def apply_settings(self) -> None:
        cfg = self.settings.get_all()
        ed = cfg.get("editor", {})
        self.ide.create_backup_snapshots = bool(ed.get("createBackupSnapshots", True))
        self.ide.default_encoding = str(ed.get("defaultEncoding", "auto"))

        ser = cfg.get("serial", {})
        self.serial_hub.auto_experiment_allowed = bool(ser.get("autoExperimentAllowed", True))
        self.serial_hub.max_target_rpm_limit = float(ser.get("maxTargetRpmLimit", 3000.0))
        if ser.get("udpForwardEnabled"):
            host = str(ser.get("udpForwardHost") or "127.0.0.1").strip()
            port = int(ser.get("udpForwardPort", 1347))
            self.serial_hub.udp_forward_addr = (host, port)
        else:
            self.serial_hub.udp_forward_addr = None

        self.env.set_overrides(cfg.get("toolchains", {}))
        self.squad.update_ai_prefs(cfg.get("ai", {}))

    def settings_payload(self) -> dict[str, Any]:
        s = self.settings.get_all()
        disabled = s.get("ai", {}).get("disabledSkills", [])
        return {
            "ok": True,
            "settings": s,
            "defaults": self.settings.defaults(),
            "squad": self.squad.public_config(),
            "skills": self.squad.list_skills_detail(disabled),
            "settings_file": str(SETTINGS_FILE),
        }

    def shutdown(self) -> None:
        self.serial_hub.disconnect()
