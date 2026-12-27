"""SquadOrchestrator coordinator delegating roles/skills, context, autopilot & SSE loops."""
from __future__ import annotations

import copy
import json
import time
from collections import deque
from typing import Any, Iterator

from app.ai_bridge.tools_registry import AIToolsRegistry
from app.secret_store import delete_secret, load_secret, mask_secret, save_secret
from app.squad.autopilot import stream_local_autopilot
from app.squad.context_and_relay import build_blackboard, probe_relay_models
from app.squad.openai_loop import stream_openai_tool_loop
from app.squad.roles_and_skills import (
    CONFIG_FILE,
    DEFAULT_ROLES,
    MAX_TOOL_ROUNDS,
    ROLE_BY_ID,
    delete_user_skill_dir,
    list_skills_detail,
    load_skills,
    match_skills,
    merge_roles,
    save_user_skill_file,
)


class SquadOrchestrator:
    def __init__(self, registry: AIToolsRegistry) -> None:
        self.registry = registry
        self.skills = load_skills()
        self.config = self._load_config()
        self.ai_prefs: dict[str, Any] = {
            "temperature": 0.25,
            "maxTokens": 2048,
            "maxToolRounds": MAX_TOOL_ROUNDS,
            "enableThinkingStream": True,
            "enableVisionMultimodal": True,
            "autoInjectSkills": True,
            "disabledSkills": [],
            "globalSystemPrompt": "",
            "rolePrompts": {},
        }
        self.history: list[dict[str, str]] = []
        self.role_notes: deque[dict[str, Any]] = deque(maxlen=20)

    def update_ai_prefs(self, ai_cfg: dict[str, Any] | None) -> None:
        if not isinstance(ai_cfg, dict):
            return
        self.ai_prefs = {
            "temperature": float(ai_cfg.get("temperature", 0.25)),
            "maxTokens": int(ai_cfg.get("maxTokens", 2048)),
            "maxToolRounds": max(1, min(12, int(ai_cfg.get("maxToolRounds", MAX_TOOL_ROUNDS)))),
            "enableThinkingStream": bool(ai_cfg.get("enableThinkingStream", True)),
            "enableVisionMultimodal": bool(ai_cfg.get("enableVisionMultimodal", True)),
            "autoInjectSkills": bool(ai_cfg.get("autoInjectSkills", True)),
            "disabledSkills": list(ai_cfg.get("disabledSkills") or []),
            "globalSystemPrompt": str(ai_cfg.get("globalSystemPrompt") or ""),
            "rolePrompts": dict(ai_cfg.get("rolePrompts") or {}),
        }

    def reload_skills(self) -> list[dict[str, Any]]:
        self.skills = load_skills()
        return self.skills

    def list_skills_detail(self, disabled_skills: list[str] | None = None) -> list[dict[str, Any]]:
        dis = disabled_skills if disabled_skills is not None else self.ai_prefs.get("disabledSkills", [])
        return list_skills_detail(self.skills, dis)

    def save_user_skill(self, slug: str, name: str, description: str, body: str, always_apply: bool = True) -> dict[str, Any]:
        res = save_user_skill_file(slug, name, description, body, always_apply=always_apply)
        self.reload_skills()
        return res

    def delete_user_skill(self, slug: str) -> dict[str, Any]:
        res = delete_user_skill_dir(slug)
        self.reload_skills()
        return res

    def test_relay_connection(self, base_url: str | None = None, api_key: str | None = None, role_id: str | None = None) -> dict[str, Any]:
        role = self._get_role(role_id) if role_id and role_id in ROLE_BY_ID else None
        eff_url = (base_url or (role.get("base_url") if role else None) or self.config.get("base_url") or "").strip().rstrip("/")
        cand_key = str(api_key or "").strip()
        using_candidate = bool(cand_key and not cand_key.startswith("****"))
        if using_candidate:
            eff_key = cand_key
        elif role:
            _, eff_key = self._resolve_endpoint_and_key(role)
        else:
            eff_key, _ = load_secret("default")
        return probe_relay_models(eff_url, eff_key, used_saved_key=bool(eff_key and not using_candidate))

    def _write_config_disk(self) -> None:
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        disk_cfg = {
            "base_url": self.config.get("base_url", "https://rivernexus.vip/v1"),
            "roles": [{k: v for k, v in r.items() if k in ("id", "name", "model", "color", "specialty", "preferred_tools", "base_url")} for r in self.config.get("roles", DEFAULT_ROLES)],
        }
        CONFIG_FILE.write_text(json.dumps(disk_cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    def _load_config(self) -> dict[str, Any]:
        raw: dict[str, Any] = {}
        migrated_legacy_key = False
        if CONFIG_FILE.exists():
            try:
                loaded = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    raw = loaded
            except Exception:
                pass
        legacy_key = str(raw.get("api_key", "")).strip()
        if legacy_key and not legacy_key.startswith("****"):
            try:
                save_secret("default", legacy_key)
                migrated_legacy_key = True
            except Exception:
                pass
        cfg = {"base_url": str(raw.get("base_url") or "https://rivernexus.vip/v1").strip().rstrip("/"), "roles": merge_roles(raw.get("roles"))}
        self.config = cfg
        if migrated_legacy_key:
            self._write_config_disk()
        return cfg

    def save_config(self, cfg: dict[str, Any]) -> dict[str, Any]:
        if "base_url" in cfg and cfg["base_url"] is not None:
            url = str(cfg["base_url"]).strip().rstrip("/")
            if url:
                self.config["base_url"] = url
        if cfg.get("clear_api_key"):
            delete_secret("default")
        elif "api_key" in cfg:
            key = str(cfg.get("api_key") or "").strip()
            if key and not key.startswith("****"):
                save_secret("default", key)
        if cfg.get("reset_roles"):
            self.config["roles"] = copy.deepcopy(DEFAULT_ROLES)
        elif "roles" in cfg and isinstance(cfg["roles"], list):
            for r in cfg["roles"]:
                if not isinstance(r, dict) or not r.get("id"):
                    continue
                rid = str(r["id"])
                if r.get("clear_api_key"):
                    delete_secret(f"role:{rid}")
                elif r.get("api_key"):
                    rk = str(r["api_key"]).strip()
                    if rk and not rk.startswith("****"):
                        save_secret(f"role:{rid}", rk)
            self.config["roles"] = merge_roles(cfg["roles"])
        self._write_config_disk()
        return self.public_config()

    def public_config(self) -> dict[str, Any]:
        key, backend = load_secret("default")
        roles_out: list[dict[str, Any]] = []
        for r in self.config.get("roles", DEFAULT_ROLES):
            rk, rbackend = load_secret(f"role:{r['id']}")
            item = copy.deepcopy(r)
            item["has_custom_key"] = bool(rk)
            item["custom_key_backend"] = rbackend
            roles_out.append(item)
        return {
            "base_url": self.config.get("base_url", ""),
            "api_key_configured": bool(key),
            "api_key_masked": mask_secret(key),
            "secret_backend": backend,
            "roles": roles_out,
            "skills": [{"name": s["name"], "description": s["description"]} for s in self.skills],
        }

    def clear_history(self) -> dict[str, Any]:
        self.history.clear()
        self.role_notes.clear()
        return {"ok": True, "history_count": 0}

    def get_blackboard(self) -> dict[str, Any]:
        return build_blackboard(self.registry, self.role_notes)

    def _get_role(self, role_id: str) -> dict[str, Any]:
        return next((r for r in self.config.get("roles", DEFAULT_ROLES) if r["id"] == role_id), self.config["roles"][0])

    def _select_role(self, prompt: str, requested_role_id: str | None) -> dict[str, Any]:
        if requested_role_id and requested_role_id in ROLE_BY_ID:
            return self._get_role(requested_role_id)
        low = prompt.lower()
        if any(k in low for k in ("审图", "png", "图像", "频谱图", "plot", "screenshot")):
            return self._get_role("vision")
        if any(k in low for k in ("spice", "ngspice", "阻抗", "叠层", "7628", "3313", "ioc", "网表", "pcb", "netlist", "拉电阻")):
            return self._get_role("hardware")
        if any(k in low for k in ("hardfault", "cfsr", "bfar", "fault", "崩溃", "抓数", "波形", "示波器", "黑匣子", "日志", "阶跃")):
            return self._get_role("triage")
        if any(k in low for k in (".c", ".h", "函数", "补丁", "重构", "代码", "pid_init", "main.c", "patch")):
            return self._get_role("firmware")
        return self._get_role("lead")

    def _resolve_endpoint_and_key(self, role: dict[str, Any]) -> tuple[str, str]:
        base_url = str(role.get("base_url") or self.config.get("base_url") or "").strip().rstrip("/")
        rkey, _ = load_secret(f"role:{role['id']}")
        return (base_url, rkey) if rkey else (base_url, load_secret("default")[0])

    def _record_turn(self, user_prompt: str, role: dict[str, Any], reply: str, mode: str) -> None:
        self.history.extend([{"role": "user", "content": user_prompt}, {"role": "assistant", "content": reply[:3000]}])
        if len(self.history) > 20:
            self.history = self.history[-20:]
        self.role_notes.append({"ts": time.time(), "role_id": role["id"], "role_name": role["name"], "mode": mode, "summary": reply.splitlines()[0][:120] if reply else ""})

    def run_task(self, user_prompt: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        final_ev: dict[str, Any] = {"ok": True, "mode": "empty", "role": "Lead", "reply": "", "tool_traces": []}
        for ev in self.stream_task(user_prompt, context):
            if ev.get("type") == "done":
                final_ev = ev
        return final_ev

    def stream_task(self, user_prompt: str, context: dict[str, Any] | None = None) -> Iterator[dict[str, Any]]:
        ctx = context or {}
        role = self._select_role(user_prompt, str(ctx["role_id"]) if ctx.get("role_id") else None)
        base_url, api_key = self._resolve_endpoint_and_key(role)
        matched = match_skills(self.skills, self.ai_prefs, user_prompt, role["id"])
        if not bool(ctx.get("force_autopilot", False)) and api_key and base_url:
            yield from stream_openai_tool_loop(self.registry, self.get_blackboard(), self.history, self.ai_prefs, matched, self._record_turn, user_prompt, ctx, role, base_url, api_key)
            return
        yield from stream_local_autopilot(self.registry, self._get_role, self._record_turn, user_prompt, role, matched)
