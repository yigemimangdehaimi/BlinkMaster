"""Multi-model 5-role embedded engineering squad orchestrator with OpenAI tool_calls SSE streaming."""
from __future__ import annotations

import base64
import copy
import json
import re
import time
from collections import deque
from pathlib import Path
from typing import Any, Iterator

import httpx
import yaml

from app.ai_bridge.tools_registry import AIToolsRegistry, summarize_tool_output
from app.paths import CONFIG_DIR, SKILLS_DIR, USER_SKILLS_DIR
from app.secret_store import delete_secret, load_secret, mask_secret, save_secret

CONFIG_FILE = CONFIG_DIR / "models_config.json"
MAX_TOOL_ROUNDS = 6

DEFAULT_ROLES: list[dict[str, Any]] = [
    {
        "id": "lead",
        "name": "总工 Lead",
        "model": "deepseek-v4-pro",
        "color": "#4fc1ff",
        "specialty": "全局架构分解、跨固件/硬件综合决策与多轮闭环统筹",
        "preferred_tools": [
            "ide_get_project_snapshot",
            "telemetry_capture_waveform",
            "ide_propose_code_patch",
            "eda_audit_ioc_netlist",
        ],
    },
    {
        "id": "firmware",
        "name": "固件 Firmware",
        "model": "kimi-k2.7-code",
        "color": "#3fb950",
        "specialty": "STM32 HAL/LL、C/C++ 源码审阅、PID 控制律整定与 GBK 无损补丁提案",
        "preferred_tools": [
            "ide_get_project_snapshot",
            "ide_read_or_search_code",
            "ide_propose_code_patch",
            "mcu_build_or_decode_fault",
        ],
    },
    {
        "id": "hardware",
        "name": "硬件 Hardware",
        "model": "glm-5.2",
        "color": "#f0a500",
        "specialty": "libngspice-0.dll 电路瞬态仿真、嘉立创叠层阻抗温升、.ioc 与原理图网表防呆审查",
        "preferred_tools": [
            "sim_run_spice_or_stackup",
            "eda_audit_ioc_netlist",
            "ide_read_or_search_code",
        ],
    },
    {
        "id": "triage",
        "name": "侦探 Triage",
        "model": "deepseek-v4.1-flash-1017",
        "color": "#ff6b6b",
        "specialty": "串口/VOFA+ 激励抓数、SciPy 时频域诊断、黑匣子日志检索与 Cortex-M HardFault 源码定界",
        "preferred_tools": [
            "telemetry_capture_waveform",
            "telemetry_query_serial_logs",
            "telemetry_analyze_last",
            "mcu_build_or_decode_fault",
        ],
    },
    {
        "id": "vision",
        "name": "审图 Vision",
        "model": "deepseek-v4-pro",
        "color": "#c084fc",
        "specialty": "SciPy 时频域诊断 PNG 形态审阅（支持多模态图片分析与纯文本 KPI 自动降级）",
        "preferred_tools": [
            "telemetry_analyze_last",
            "telemetry_capture_waveform",
        ],
    },
]

ROLE_BY_ID = {r["id"]: r for r in DEFAULT_ROLES}


def _load_skills_from_dir(base_dir: Path, source: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if not base_dir.exists():
        return items
    for md in sorted(base_dir.rglob("SKILL.md")):
        raw = md.read_text(encoding="utf-8", errors="ignore")
        slug = md.parent.name
        name = slug
        desc = ""
        body = raw
        always_apply = source == "user"
        if raw.startswith("---"):
            parts = raw.split("---", 2)
            if len(parts) == 3:
                try:
                    fm = yaml.safe_load(parts[1]) or {}
                    name = str(fm.get("name", name))
                    desc = str(fm.get("description", ""))
                    if "always_apply" in fm:
                        always_apply = bool(fm.get("always_apply"))
                    body = parts[2].strip()
                except Exception:
                    pass
        items.append({
            "slug": slug,
            "name": name,
            "description": desc,
            "path": str(md),
            "body": body,
            "source": source,
            "always_apply": always_apply,
        })
    return items


def load_skills() -> list[dict[str, Any]]:
    skills = _load_skills_from_dir(SKILLS_DIR, "builtin")
    skills.extend(_load_skills_from_dir(USER_SKILLS_DIR, "user"))
    return skills


def _sanitize_skill_slug(slug: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "-", (slug or "").strip().lower()).strip("-_")
    if not clean:
        raise ValueError("技能标识 slug 仅允许字母、数字、中划线和下划线")
    return clean[:64]


def _merge_roles(saved_roles: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    if isinstance(saved_roles, list):
        for r in saved_roles:
            if isinstance(r, dict) and r.get("id"):
                by_id[str(r["id"])] = r
    merged: list[dict[str, Any]] = []
    for d in DEFAULT_ROLES:
        item = copy.deepcopy(d)
        ov = by_id.get(d["id"])
        if ov:
            if ov.get("model"):
                item["model"] = str(ov["model"]).strip()
            if ov.get("base_url") is not None:
                clean_url = str(ov.get("base_url") or "").strip().rstrip("/")
                if clean_url:
                    item["base_url"] = clean_url
            if ov.get("name"):
                item["name"] = str(ov["name"]).strip()
        merged.append(item)
    return merged


def _safe_parse_json_args(raw_args: str) -> dict[str, Any]:
    s = (raw_args or "").strip()
    if not s:
        return {}
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else {"value": obj}
    except Exception:
        return {}


def _extract_artifact(tool_name: str, res: dict[str, Any]) -> dict[str, Any] | None:
    if not res.get("ok", True):
        return None
    if tool_name == "telemetry_capture_waveform":
        return {"kind": "capture", "data": res}
    if tool_name == "ide_propose_code_patch":
        return {"kind": "patch", "data": res}
    if tool_name == "mcu_build_or_decode_fault" and res.get("source_location"):
        return {"kind": "jump_to", "data": res["source_location"]}
    if tool_name == "eda_audit_ioc_netlist":
        return {"kind": "audit", "data": res}
    return None


def _compact_tool_result_for_llm(tool_name: str, res: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(res)
    if tool_name == "ide_read_or_search_code" and isinstance(out.get("content"), str) and len(out["content"]) > 10000:
        out["content"] = out["content"][:10000] + "\n/* ... truncated at 10000 chars ... */"
    if tool_name == "telemetry_capture_waveform":
        out.pop("csv_path", None)
        out.pop("plot_path", None)
    return out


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
        dis = set(disabled_skills if disabled_skills is not None else self.ai_prefs.get("disabledSkills", []))
        out: list[dict[str, Any]] = []
        for s in self.skills:
            slug = s.get("slug") or s["name"]
            out.append({
                "slug": slug,
                "name": s["name"],
                "description": s["description"],
                "source": s.get("source", "builtin"),
                "always_apply": bool(s.get("always_apply", False)),
                "enabled": (slug not in dis) and (s["name"] not in dis),
                "body": s["body"],
                "path": s["path"],
            })
        return out

    def save_user_skill(
        self,
        slug: str,
        name: str,
        description: str,
        body: str,
        always_apply: bool = True,
    ) -> dict[str, Any]:
        safe_slug = _sanitize_skill_slug(slug)
        skill_dir = USER_SKILLS_DIR / safe_slug
        skill_dir.mkdir(parents=True, exist_ok=True)
        fm = {
            "name": (name or safe_slug).strip(),
            "description": (description or "").strip(),
            "always_apply": bool(always_apply),
        }
        content = f"---\n{yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip()}\n---\n\n{(body or '').strip()}\n"
        (skill_dir / "SKILL.md").write_text(content, encoding="utf-8")
        self.reload_skills()
        return {"ok": True, "slug": safe_slug, "path": str(skill_dir / "SKILL.md")}

    def delete_user_skill(self, slug: str) -> dict[str, Any]:
        import shutil

        safe_slug = _sanitize_skill_slug(slug)
        skill_dir = (USER_SKILLS_DIR / safe_slug).resolve()
        if str(skill_dir).lower().startswith(str(USER_SKILLS_DIR.resolve()).lower()) and skill_dir.exists():
            shutil.rmtree(skill_dir, ignore_errors=True)
        self.reload_skills()
        return {"ok": True, "slug": safe_slug}

    def test_relay_connection(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        role_id: str | None = None,
    ) -> dict[str, Any]:
        role = self._get_role(role_id) if role_id and role_id in ROLE_BY_ID else None
        eff_url = (base_url or (role.get("base_url") if role else None) or self.config.get("base_url") or "").strip().rstrip("/")
        if not eff_url:
            return {"ok": False, "error": "Base URL 不能为空", "models": []}
        cand_key = str(api_key or "").strip()
        if cand_key and not cand_key.startswith("****"):
            eff_key = cand_key
        elif role:
            _, eff_key = self._resolve_endpoint_and_key(role)
        else:
            eff_key, _ = load_secret("default")

        is_loopback = any(h in eff_url for h in ("127.0.0.1", "localhost"))
        headers = {"Accept": "application/json"}
        if eff_key:
            headers["Authorization"] = f"Bearer {eff_key}"
        t0 = time.perf_counter()
        try:
            with httpx.Client(trust_env=not is_loopback, timeout=10.0) as client:
                resp = client.get(f"{eff_url}/models", headers=headers)
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            if resp.status_code >= 400:
                return {
                    "ok": False,
                    "base_url": eff_url,
                    "status_code": resp.status_code,
                    "latency_ms": latency_ms,
                    "error": f"HTTP {resp.status_code}: {resp.text[:220]}",
                    "models": [],
                }
            data = resp.json()
            raw_list = data.get("data") if isinstance(data, dict) else (data if isinstance(data, list) else [])
            models = sorted({
                str(m.get("id") if isinstance(m, dict) else m).strip()
                for m in (raw_list or [])
                if (isinstance(m, dict) and m.get("id")) or (isinstance(m, str) and m.strip())
            })
            return {
                "ok": True,
                "base_url": eff_url,
                "latency_ms": latency_ms,
                "count": len(models),
                "models": models,
                "used_saved_key": bool(eff_key and not (cand_key and not cand_key.startswith("****"))),
            }
        except Exception as exc:
            return {
                "ok": False,
                "base_url": eff_url,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "error": str(exc),
                "models": [],
            }

    def _write_config_disk(self) -> None:
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        disk_cfg = {
            "base_url": self.config.get("base_url", "https://rivernexus.vip/v1"),
            "roles": [
                {
                    k: v
                    for k, v in r.items()
                    if k in ("id", "name", "model", "color", "specialty", "preferred_tools", "base_url")
                }
                for r in self.config.get("roles", DEFAULT_ROLES)
            ],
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
                raw = {}

        # Migrate any legacy plaintext api_key out of models_config.json into Windows vault
        legacy_key = str(raw.get("api_key", "")).strip()
        if legacy_key and not legacy_key.startswith("****"):
            try:
                save_secret("default", legacy_key)
                migrated_legacy_key = True
            except Exception:
                pass

        cfg = {
            "base_url": str(raw.get("base_url") or "https://rivernexus.vip/v1").strip().rstrip("/"),
            "roles": _merge_roles(raw.get("roles")),
        }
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
            self.config["roles"] = _merge_roles(cfg["roles"])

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
        last_cap = self.registry.last_capture
        cap_digest = None
        if last_cap and last_cap.get("ok"):
            sr = last_cap.get("step_response") or {}
            fft = last_cap.get("fft") or {}
            cap_digest = {
                "capture_id": last_cap.get("capture_id"),
                "samples": last_cap.get("samples"),
                "duration_ms": last_cap.get("duration_ms"),
                "overshoot_pct": sr.get("overshoot_pct"),
                "settling_time_2pct_ms": sr.get("settling_time_2pct_ms"),
                "steady_state_error": sr.get("steady_state_error"),
                "dominant_freq_hz": fft.get("dominant_freq_hz"),
                "plot_url": last_cap.get("plot_url"),
            }
        sim_digest = None
        if self.registry.last_sim_result and self.registry.last_sim_result.get("ok"):
            sr_res = self.registry.last_sim_result
            sim_digest = {
                "circuit": sr_res.get("circuit"),
                "stackup": sr_res.get("stackup"),
                "metrics": sr_res.get("metrics") or sr_res.get("results"),
            }
        eda_digest = None
        if self.registry.last_eda_audit and self.registry.last_eda_audit.get("ok"):
            ea = self.registry.last_eda_audit
            eda_digest = {
                "ioc_file": ea.get("ioc_file"),
                "net_file": ea.get("net_file"),
                "nets_checked": ea.get("nets_checked"),
                "finding_count": ea.get("finding_count"),
            }
        hw_spec = None
        if self.registry.advisor.active_spec:
            sp = self.registry.advisor.active_spec
            hw_spec = {
                "project_title": sp.get("project_title"),
                "voltage": sp.get("voltage"),
                "layers": sp.get("layers"),
                "stackup_id": sp.get("stackup_id"),
                "interfaces": sp.get("interfaces"),
                "summary": sp.get("summary"),
            }
        return {
            "ok": True,
            "ide": self.registry.ide.get_snapshot(),
            "serial": self.registry.serial_hub.status(),
            "hardware_spec": hw_spec,
            "last_capture": cap_digest,
            "last_sim_result": sim_digest,
            "last_eda_audit": eda_digest,
            "recent_tool_calls": list(self.registry.tool_call_log)[-20:],
            "role_notes": list(self.role_notes),
        }

    def _get_role(self, role_id: str) -> dict[str, Any]:
        for r in self.config.get("roles", DEFAULT_ROLES):
            if r["id"] == role_id:
                return r
        return self.config["roles"][0]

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

    def _match_skills(self, prompt: str, role_id: str) -> list[dict[str, Any]]:
        if not self.ai_prefs.get("autoInjectSkills", True):
            return []
        disabled = set(self.ai_prefs.get("disabledSkills") or [])
        low = prompt.lower()
        matched: list[dict[str, Any]] = []
        for s in self.skills:
            slug = s.get("slug") or s["name"]
            if slug in disabled or s["name"] in disabled:
                continue
            nm = s["name"].lower()
            hit = False
            if s.get("source") == "user":
                if s.get("always_apply", True):
                    hit = True
                elif slug.lower() in low or nm in low:
                    hit = True
            elif "pid" in nm and (any(k in low for k in ("pid", "超调", "阶跃", "整定", "step")) or role_id in ("triage", "firmware")):
                hit = True
            elif "hardfault" in nm and (any(k in low for k in ("hardfault", "cfsr", "bfar", "fault", "崩溃", "异常")) or role_id == "triage"):
                hit = True
            elif "stackup" in nm and (any(k in low for k in ("spice", "ngspice", "叠层", "阻抗", "7628", "ioc", "网表", "pcb")) or role_id == "hardware"):
                hit = True
            elif "struct" in nm and any(k in low for k in ("struct", "结构体", "解包", "binary", "justfloat", "协议")):
                hit = True
            if hit:
                matched.append(s)
        return matched

    def _resolve_mentions(self, prompt: str, ctx: dict[str, Any]) -> tuple[str, list[str]]:
        blocks: list[str] = []
        refs: list[str] = []
        tokens = re.findall(r"@([A-Za-z0-9_./\\\-\u4e00-\u9fa5]+)", prompt)
        seen: set[str] = set()
        for tok in tokens:
            t_low = tok.lower()
            if t_low in seen:
                continue
            seen.add(t_low)
            if t_low in ("capture", "抓数快照", "抓数", "waveform"):
                if self.registry.last_capture:
                    c_copy = _compact_tool_result_for_llm("telemetry_capture_waveform", self.registry.last_capture)
                    blocks.append(f"[引用 @capture]\n```json\n{json.dumps(c_copy, ensure_ascii=False, indent=2)[:4000]}\n```")
                    refs.append("@capture")
            elif t_low in ("logs", "串口日志", "日志"):
                logs = self.registry.serial_hub.query_logs(limit=30)
                blocks.append(f"[引用 @logs ({len(logs)}条)]\n" + "\n".join(x["text"] for x in logs))
                refs.append("@logs")
            elif t_low in ("blackboard", "黑板"):
                bb = self.get_blackboard()
                blocks.append(f"[引用 @blackboard]\n```json\n{json.dumps(bb, ensure_ascii=False, indent=2)[:4000]}\n```")
                refs.append("@blackboard")
            elif "/" in tok or "\\" in tok or "." in tok:
                try:
                    finfo = self.registry.ide.read_file(tok.replace("\\", "/"))
                    code = finfo["content"][:8000]
                    blocks.append(
                        f"[引用 @{finfo['path']} ({finfo['encoding'].upper()}, {finfo['line_count']}行)]\n"
                        f"```{finfo['language']}\n{code}\n```"
                    )
                    refs.append(f"@{finfo['path']}")
                except Exception:
                    pass

        if ctx.get("active_file") and f"@{ctx['active_file']}" not in refs and ctx.get("active_code"):
            blocks.append(
                f"[当前打开文件 {ctx['active_file']}]\n```c\n{str(ctx['active_code'])[:3000]}\n```"
            )
        return "\n\n".join(blocks), refs

    def _resolve_endpoint_and_key(self, role: dict[str, Any]) -> tuple[str, str]:
        base_url = str(role.get("base_url") or self.config.get("base_url") or "").strip().rstrip("/")
        rkey, _ = load_secret(f"role:{role['id']}")
        if rkey:
            return base_url, rkey
        dkey, _ = load_secret("default")
        return base_url, dkey

    def _record_turn(self, user_prompt: str, role: dict[str, Any], reply: str, mode: str) -> None:
        self.history.append({"role": "user", "content": user_prompt})
        self.history.append({"role": "assistant", "content": reply[:3000]})
        if len(self.history) > 20:
            self.history = self.history[-20:]
        self.role_notes.append({
            "ts": time.time(),
            "role_id": role["id"],
            "role_name": role["name"],
            "mode": mode,
            "summary": reply.splitlines()[0][:120] if reply else "",
        })

    def run_task(self, user_prompt: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        final_ev: dict[str, Any] = {"ok": True, "mode": "empty", "role": "Lead", "reply": "", "tool_traces": []}
        for ev in self.stream_task(user_prompt, context):
            if ev.get("type") == "done":
                final_ev = ev
        return final_ev

    def stream_task(self, user_prompt: str, context: dict[str, Any] | None = None) -> Iterator[dict[str, Any]]:
        ctx = context or {}
        requested_role = ctx.get("role_id")
        force_autopilot = bool(ctx.get("force_autopilot", False))
        role = self._select_role(user_prompt, str(requested_role) if requested_role else None)
        base_url, api_key = self._resolve_endpoint_and_key(role)

        if not force_autopilot and api_key and base_url:
            yield from self._stream_openai_tool_loop(user_prompt, ctx, role, base_url, api_key)
            return

        yield from self._stream_local_autopilot(user_prompt, ctx, role)

    def _stream_local_autopilot(self, user_prompt: str, ctx: dict[str, Any], role: dict[str, Any]) -> Iterator[dict[str, Any]]:
        low = user_prompt.lower()
        matched_skills = self._match_skills(user_prompt, role["id"])
        traces: list[dict[str, Any]] = []
        patches: list[dict[str, Any]] = []
        capture_obj: dict[str, Any] | None = None
        jump_to: dict[str, Any] | None = None
        audit_obj: dict[str, Any] | None = None

        if any(k in low for k in ("pid", "阶跃", "抓数", "超调", "整定", "step")):
            eff_role = self._get_role("triage")
            yield {
                "type": "role_start",
                "role_id": eff_role["id"],
                "role_name": "侦探 Triage + 固件 Firmware",
                "model": "local-autopilot",
                "mode": "autopilot_pid",
                "skills": [s["name"] for s in matched_skills],
            }
            yield {"type": "thinking_delta", "delta": "正在执行本地零 Key 闭环：复位虚拟电机基线 → 下发 step 1200 激励抓数 → SciPy 提取超调/调节时间 → 提交 Monaco Diff 整定补丁…"}

            cur_pid = self.registry.serial_hub.status()["sim_pid"]
            self.registry.serial_hub.send_command("step 400", source="ai")

            yield {"type": "tool_call_start", "call_id": "ap_pid_1", "tool": "telemetry_capture_waveform", "arguments": {"duration_ms": 1400, "stimulus_cmd": "step 1200", "pre_trigger_ms": 120}, "round": 1}
            t0 = time.perf_counter()
            capture_obj = self.registry.call_tool("telemetry_capture_waveform", {"duration_ms": 1400, "stimulus_cmd": "step 1200", "pre_trigger_ms": 120}, source="autopilot")
            dur = round((time.perf_counter() - t0) * 1000.0, 1)
            summ = summarize_tool_output("telemetry_capture_waveform", capture_obj)
            traces.append({"tool": "telemetry_capture_waveform", "summary": summ, "ok": bool(capture_obj.get("ok")), "duration_ms": dur})
            yield {"type": "tool_call_result", "call_id": "ap_pid_1", "tool": "telemetry_capture_waveform", "ok": bool(capture_obj.get("ok")), "summary": summ, "duration_ms": dur, "artifact": _extract_artifact("telemetry_capture_waveform", capture_obj)}

            sr = capture_obj.get("step_response", {})
            ov = sr.get("overshoot_pct", 0.0)
            ts = sr.get("settling_time_2pct_ms", 0.0)
            dom_hz = capture_obj.get("fft", {}).get("dominant_freq_hz", 0.0)

            old_kp, old_ki, old_kd = cur_pid["kp"], cur_pid["ki"], cur_pid["kd"]
            if ov > 10.0:
                new_kp = round(old_kp * 0.68, 2)
                new_ki = round(old_ki * 0.85, 2)
                new_kd = round(old_kd * 1.60 + 0.02, 3)
            else:
                new_kp = round(max(0.8, old_kp * 0.90), 2)
                new_ki = round(old_ki, 2)
                new_kd = round(old_kd + 0.015, 3)

            patch_info = None
            try:
                finfo = self.registry.ide.read_file("User/main.c")
                old_line = re.search(r"PID_Init\(&g_speed_pid,\s*[^;]+;", finfo["content"])
                if old_line:
                    new_line = f"PID_Init(&g_speed_pid, {new_kp:.2f}f, {new_ki:.2f}f, {new_kd:.3f}f);"
                    proposed = finfo["content"].replace(old_line.group(0), new_line, 1)
                    p_args = {
                        "path": "User/main.c",
                        "proposed_content": proposed,
                        "title": f"PID 阻尼整定补丁 (Kp {old_kp:.2f} → {new_kp:.2f})",
                        "summary": f"实测超调 {ov}% / 调节时间 {ts}ms，建议降低 Kp 并增大 Kd 抑制振荡",
                    }
                    yield {"type": "tool_call_start", "call_id": "ap_pid_2", "tool": "ide_propose_code_patch", "arguments": {"path": "User/main.c", "title": p_args["title"]}, "round": 2}
                    t1 = time.perf_counter()
                    patch_info = self.registry.call_tool("ide_propose_code_patch", p_args, source="autopilot")
                    dur2 = round((time.perf_counter() - t1) * 1000.0, 1)
                    summ2 = summarize_tool_output("ide_propose_code_patch", patch_info)
                    traces.append({"tool": "ide_propose_code_patch", "summary": summ2, "ok": bool(patch_info.get("patch_id")), "duration_ms": dur2})
                    if patch_info.get("patch_id"):
                        patches.append(patch_info)
                    yield {"type": "tool_call_result", "call_id": "ap_pid_2", "tool": "ide_propose_code_patch", "ok": bool(patch_info.get("patch_id")), "summary": summ2, "duration_ms": dur2, "artifact": _extract_artifact("ide_propose_code_patch", patch_info)}
            except Exception:
                pass

            reply = (
                f"### 🤖 [侦探 Triage + 固件 Firmware] 闭环抓数与 PID 整定报告\n"
                f"- **采集ID**：`{capture_obj.get('capture_id')}`（`{capture_obj.get('samples')}` 帧，时长 `{capture_obj.get('duration_ms')} ms`）\n"
                f"- **阶跃响应 KPI（SciPy 精确计算）**：超调量 **`{ov}%`**｜调节时间 `Ts(±2%)` **`{ts} ms`**｜稳态误差 **`{sr.get('steady_state_error', 0)} rpm`**\n"
                f"- **频域主纹波**：`{dom_hz} Hz`（母线通道 `{capture_obj.get('fft', {}).get('channel')}`）\n"
                f"- **整定建议**：当前参数 `Kp={old_kp:.2f}, Ki={old_ki:.2f}, Kd={old_kd:.3f}` → 建议改为 **`Kp={new_kp:.2f}, Ki={new_ki:.2f}, Kd={new_kd:.3f}`**\n\n"
                f"已将代码修改提交至左侧 **Monaco DiffEditor**，请点击下方「在编辑器预览 Diff」审阅并 `[Accept]`。"
            )
            yield {"type": "text_delta", "delta": reply}
            self._record_turn(user_prompt, eff_role, reply, "autopilot_pid")
            yield {
                "type": "done",
                "ok": True,
                "mode": "autopilot_pid",
                "role_id": eff_role["id"],
                "role": "Triage + Firmware",
                "model": "local-autopilot",
                "reply": reply,
                "tool_traces": traces,
                "capture": capture_obj,
                "patch": patch_info,
                "patches": patches,
            }
            return

        if any(k in low for k in ("hardfault", "崩溃", "cfsr", "fault", "异常")):
            eff_role = self._get_role("triage")
            yield {"type": "role_start", "role_id": eff_role["id"], "role_name": eff_role["name"], "model": "local-autopilot", "mode": "autopilot_fault", "skills": [s["name"] for s in matched_skills]}
            self.registry.serial_hub.send_command("fault_test", source="ai")
            f_args = {"action": "decode_fault", "pc": "0x08001234", "lr": "0x08001180", "cfsr": "0x00008200", "hfsr": "0x40000000", "bfar": "0x00000004"}
            yield {"type": "tool_call_start", "call_id": "ap_fault_1", "tool": "mcu_build_or_decode_fault", "arguments": f_args, "round": 1}
            t0 = time.perf_counter()
            dec = self.registry.call_tool("mcu_build_or_decode_fault", f_args, source="autopilot")
            dur = round((time.perf_counter() - t0) * 1000.0, 1)
            loc = dec.get("source_location")
            jump_to = loc
            summ = summarize_tool_output("mcu_build_or_decode_fault", dec)
            traces.append({"tool": "mcu_build_or_decode_fault", "summary": summ, "ok": bool(dec.get("ok")), "duration_ms": dur})
            yield {"type": "tool_call_result", "call_id": "ap_fault_1", "tool": "mcu_build_or_decode_fault", "ok": bool(dec.get("ok")), "summary": summ, "duration_ms": dur, "artifact": _extract_artifact("mcu_build_or_decode_fault", dec)}

            reply = (
                f"### 🐞 [侦探 Triage] HardFault 根因定位报告\n"
                f"- **故障源码位置**：`{loc['file']}:{loc['line']}` (`{loc['function']}`)\n"
                f"- **寄存器解读**：{dec['summary']}\n"
                f"- **BFAR 出错地址**：`0x00000004`（典型空指针解引用写操作）\n\n"
                f"编辑器已自动高亮对应代码行，建议检查指针初始化或加入断言保护。"
            )
            yield {"type": "text_delta", "delta": reply}
            self._record_turn(user_prompt, eff_role, reply, "autopilot_fault")
            yield {
                "type": "done",
                "ok": True,
                "mode": "autopilot_fault",
                "role_id": eff_role["id"],
                "role": "Triage",
                "model": "local-autopilot",
                "reply": reply,
                "tool_traces": traces,
                "jump_to": jump_to,
            }
            return

        if any(k in low for k in ("ioc", "网表", "pcb", "引脚", "拉电阻", "netlist")):
            eff_role = self._get_role("hardware")
            yield {"type": "role_start", "role_id": eff_role["id"], "role_name": eff_role["name"], "model": "local-autopilot", "mode": "autopilot_eda", "skills": [s["name"] for s in matched_skills]}
            yield {"type": "tool_call_start", "call_id": "ap_eda_1", "tool": "eda_audit_ioc_netlist", "arguments": {}, "round": 1}
            t0 = time.perf_counter()
            audit_obj = self.registry.call_tool("eda_audit_ioc_netlist", {}, source="autopilot")
            dur = round((time.perf_counter() - t0) * 1000.0, 1)
            summ = summarize_tool_output("eda_audit_ioc_netlist", audit_obj)
            traces.append({"tool": "eda_audit_ioc_netlist", "summary": summ, "ok": bool(audit_obj.get("ok")), "duration_ms": dur})
            yield {"type": "tool_call_result", "call_id": "ap_eda_1", "tool": "eda_audit_ioc_netlist", "ok": bool(audit_obj.get("ok")), "summary": summ, "duration_ms": dur, "artifact": _extract_artifact("eda_audit_ioc_netlist", audit_obj)}
            if not audit_obj.get("ok"):
                reply = audit_obj.get("error", "审查失败")
            else:
                lines = [f"- **[{f['severity'].upper()}] `{f['rule']}` ({f['net']})**：{f['detail']}" for f in audit_obj["findings"]]
                reply = f"### 📐 [硬件 Hardware] `.ioc` ↔ 网表交叉防呆报告\n共核查 `{audit_obj['nets_checked']}` 条网络，发现 **`{audit_obj['finding_count']}`** 项风险：\n" + "\n".join(lines)
            yield {"type": "text_delta", "delta": reply}
            self._record_turn(user_prompt, eff_role, reply, "autopilot_eda")
            yield {
                "type": "done",
                "ok": True,
                "mode": "autopilot_eda",
                "role_id": eff_role["id"],
                "role": "Hardware",
                "model": "local-autopilot",
                "reply": reply,
                "tool_traces": traces,
                "audit": audit_obj,
            }
            return

        if any(k in low for k in ("spice", "ngspice", "纹波", "阻抗", "叠层", "7628")):
            eff_role = self._get_role("hardware")
            yield {"type": "role_start", "role_id": eff_role["id"], "role_name": eff_role["name"], "model": "local-autopilot", "mode": "autopilot_spice", "skills": [s["name"] for s in matched_skills]}
            sp_args = {"mode": "spice", "circuit": "rc_step", "r_ohm": 1000, "c_uf": 1.0}
            yield {"type": "tool_call_start", "call_id": "ap_sp_1", "tool": "sim_run_spice_or_stackup", "arguments": sp_args, "round": 1}
            t0 = time.perf_counter()
            sp = self.registry.call_tool("sim_run_spice_or_stackup", sp_args, source="autopilot")
            dur1 = round((time.perf_counter() - t0) * 1000.0, 1)
            summ1 = summarize_tool_output("sim_run_spice_or_stackup", sp)
            traces.append({"tool": "sim_run_spice_or_stackup", "summary": summ1, "ok": bool(sp.get("ok")), "duration_ms": dur1})
            yield {"type": "tool_call_result", "call_id": "ap_sp_1", "tool": "sim_run_spice_or_stackup", "ok": bool(sp.get("ok")), "summary": summ1, "duration_ms": dur1}

            st_args = {"mode": "stackup", "stackup_id": "JLC04161H-7628", "width_mm": 0.35, "gap_mm": 0.20}
            yield {"type": "tool_call_start", "call_id": "ap_sp_2", "tool": "sim_run_spice_or_stackup", "arguments": st_args, "round": 1}
            t1 = time.perf_counter()
            st = self.registry.call_tool("sim_run_spice_or_stackup", st_args, source="autopilot")
            dur2 = round((time.perf_counter() - t1) * 1000.0, 1)
            summ2 = summarize_tool_output("sim_run_spice_or_stackup", st)
            traces.append({"tool": "sim_run_spice_or_stackup", "summary": summ2, "ok": bool(st.get("ok")), "duration_ms": dur2})
            yield {"type": "tool_call_result", "call_id": "ap_sp_2", "tool": "sim_run_spice_or_stackup", "ok": bool(st.get("ok")), "summary": summ2, "duration_ms": dur2}

            reply = (
                f"### ⚡ [硬件 Hardware] `libngspice-0.dll` + 嘉立创叠层联合验证\n"
                f"- **SPICE 瞬态实算**（`R=1kΩ, C=1μF`）：`V(1τ) = {sp['metrics']['v_1tau']} V`（理论 `2.0860 V`）｜稳态 `{sp['metrics']['v_final']} V`\n"
                f"- **JLC04161H-7628 阻抗**（线宽 `0.35mm` / 间距 `0.20mm`）：单端 **`{st['results']['single_ended_z0_ohm']} Ω`**｜差分 **`{st['results']['diff_zdiff_ohm']} Ω`**｜温升 `+{st['results']['trace_temp_rise_c']} °C`"
            )
            yield {"type": "text_delta", "delta": reply}
            self._record_turn(user_prompt, eff_role, reply, "autopilot_spice")
            yield {
                "type": "done",
                "ok": True,
                "mode": "autopilot_spice",
                "role_id": eff_role["id"],
                "role": "Hardware",
                "model": "local-autopilot",
                "reply": reply,
                "tool_traces": traces,
            }
            return

        # No API key & general prompt
        yield {"type": "role_start", "role_id": role["id"], "role_name": role["name"], "model": "local-guide", "mode": "local_guide", "skills": []}
        reply = (
            "已收到您的指令。当前尚未配置外部模型 API Key（加密保存在 Windows 凭据管理器 / DPAPI 保险箱中），您可以：\n"
            "1. 点击上方 **⚙ 模型配置** 填入中转站地址、Key 与各角色独立模型 ID，解锁 **五角色多轮真 Tool-Calling 流式协同**；\n"
            "2. 或直接点击快捷按钮体验 **零 Key 本地闭环硬件工具链**（`PID 自动抓数整定`、`HardFault 源码定位`、`.ioc 网表防呆审查`、`libngspice 真实仿真`）。"
        )
        yield {"type": "text_delta", "delta": reply}
        yield {
            "type": "done",
            "ok": True,
            "mode": "local_guide",
            "role_id": role["id"],
            "role": role["name"],
            "model": "local-guide",
            "reply": reply,
            "tool_traces": [],
        }

    def _stream_openai_tool_loop(
        self,
        user_prompt: str,
        ctx: dict[str, Any],
        role: dict[str, Any],
        base_url: str,
        api_key: str,
    ) -> Iterator[dict[str, Any]]:
        model = str(role.get("model") or "deepseek-v4-pro")
        matched_skills = self._match_skills(user_prompt, role["id"])
        mention_ctx, mention_refs = self._resolve_mentions(user_prompt, ctx)
        blackboard = self.get_blackboard()

        yield {
            "type": "role_start",
            "role_id": role["id"],
            "role_name": role["name"],
            "model": model,
            "mode": "remote_llm",
            "skills": [s["name"] for s in matched_skills],
            "mentions": mention_refs,
        }

        skill_block = "\n\n".join(
            f"### 技能规范: {s['name']}\n{s['body']}" for s in matched_skills
        )
        sys_parts = [
            f"你是《点灯大师 (BlinkMaster)》五角色嵌入式多模型 AI 战队的【{role['name']}】。",
            f"专长职责：{role.get('specialty', '')}",
            f"优先推荐工具：{', '.join(role.get('preferred_tools', []))}",
            "工程铁律：\n"
            "1. 需要波形数据、PID KPI、源码内容、编译检查、HardFault 解码、SPICE 仿真或 .ioc 网表审查时，必须调用工具获取真实结果，严禁臆测数值。\n"
            "2. 修改源代码时必须调用 `ide_propose_code_patch` 提交补丁到 Monaco DiffEditor，绝不假装已写入磁盘。\n"
            "3. 回答简洁、结构化、面向 STM32 / C / PCB 硬件工程。",
            f"当前共享黑板状态：\n```json\n{json.dumps(blackboard, ensure_ascii=False)[:3500]}\n```",
        ]
        if skill_block:
            sys_parts.append(f"已按需加载的完整 SKILL.md 技能规范：\n\n{skill_block}")
        global_sp = str(self.ai_prefs.get("globalSystemPrompt") or "").strip()
        if global_sp:
            sys_parts.append(f"用户全局附加指令：\n{global_sp}")
        role_sp = str((self.ai_prefs.get("rolePrompts") or {}).get(role["id"]) or "").strip()
        if role_sp:
            sys_parts.append(f"当前角色【{role['name']}】用户自定义提示词：\n{role_sp}")
        if mention_ctx:
            sys_parts.append(f"用户 @ 引用的实时上下文：\n\n{mention_ctx}")

        messages: list[dict[str, Any]] = [{"role": "system", "content": "\n\n".join(sys_parts)}]
        messages.extend(self.history[-10:])

        user_content: Any = user_prompt
        used_image = False
        if (
            self.ai_prefs.get("enableVisionMultimodal", True)
            and role["id"] == "vision"
            and ctx.get("attach_image", True)
            and self.registry.last_capture
        ):
            plot_path = self.registry.last_capture.get("plot_path")
            if plot_path and Path(plot_path).exists():
                b64 = base64.b64encode(Path(plot_path).read_bytes()).decode("ascii")
                user_content = [
                    {"type": "text", "text": user_prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                ]
                used_image = True
        messages.append({"role": "user", "content": user_content})

        openai_tools = self.registry.openai_tools()
        url = f"{base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        is_loopback = any(h in base_url for h in ("127.0.0.1", "localhost"))

        traces: list[dict[str, Any]] = []
        patches: list[dict[str, Any]] = []
        last_patch: dict[str, Any] | None = None
        last_capture: dict[str, Any] | None = None
        last_jump: dict[str, Any] | None = None
        last_audit: dict[str, Any] | None = None
        final_text = ""

        max_rounds = max(1, min(12, int(self.ai_prefs.get("maxToolRounds", MAX_TOOL_ROUNDS))))
        eff_temp = float(self.ai_prefs.get("temperature", 0.25))
        eff_max_tokens = int(self.ai_prefs.get("maxTokens", 2048))

        try:
            with httpx.Client(trust_env=not is_loopback, timeout=60.0) as client:
                for round_idx in range(1, max_rounds + 1):
                    if self.registry.serial_hub.emergency_stopped and round_idx > 1:
                        warn_txt = "\n\n[已触发全局急停，终止后续自动工具调用]"
                        final_text += warn_txt
                        yield {"type": "text_delta", "delta": warn_txt}
                        break

                    req_body: dict[str, Any] = {
                        "model": model,
                        "messages": messages,
                        "tools": openai_tools,
                        "tool_choice": "auto",
                        "stream": True,
                        "temperature": eff_temp,
                        "max_tokens": eff_max_tokens,
                    }

                    content_buf, tool_calls_acc = yield from self._stream_one_round(
                        client, url, headers, req_body, used_image and round_idx == 1, messages, user_prompt
                    )
                    if content_buf:
                        final_text += content_buf

                    if not tool_calls_acc:
                        break

                    assistant_tool_calls = [
                        {
                            "id": tc["id"] or f"call_{round_idx}_{idx}",
                            "type": "function",
                            "function": {
                                "name": tc["name"],
                                "arguments": tc["arguments"] or "{}",
                            },
                        }
                        for idx, tc in sorted(tool_calls_acc.items())
                    ]
                    messages.append({
                        "role": "assistant",
                        "content": content_buf or None,
                        "tool_calls": assistant_tool_calls,
                    })

                    for tc in assistant_tool_calls:
                        tname = tc["function"]["name"]
                        targs = _safe_parse_json_args(tc["function"]["arguments"])
                        call_id = tc["id"]
                        yield {
                            "type": "tool_call_start",
                            "call_id": call_id,
                            "tool": tname,
                            "arguments": targs,
                            "round": round_idx,
                        }
                        t0 = time.perf_counter()
                        t_res = self.registry.call_tool(tname, targs, source=f"squad:{role['id']}")
                        dur = round((time.perf_counter() - t0) * 1000.0, 1)
                        summ = summarize_tool_output(tname, t_res)
                        artifact = _extract_artifact(tname, t_res)
                        traces.append({
                            "tool": tname,
                            "summary": summ,
                            "ok": bool(t_res.get("ok", True)),
                            "duration_ms": dur,
                        })
                        if artifact:
                            if artifact["kind"] == "capture":
                                last_capture = artifact["data"]
                            elif artifact["kind"] == "patch":
                                last_patch = artifact["data"]
                                patches.append(last_patch)
                            elif artifact["kind"] == "jump_to":
                                last_jump = artifact["data"]
                            elif artifact["kind"] == "audit":
                                last_audit = artifact["data"]
                        yield {
                            "type": "tool_call_result",
                            "call_id": call_id,
                            "tool": tname,
                            "ok": bool(t_res.get("ok", True)),
                            "summary": summ,
                            "duration_ms": dur,
                            "artifact": artifact,
                        }
                        messages.append({
                            "role": "tool",
                            "tool_call_id": call_id,
                            "content": json.dumps(_compact_tool_result_for_llm(tname, t_res), ensure_ascii=False),
                        })

                # Final synthesis turn if tool rounds maxed out with no assistant text
                if not final_text.strip() and traces:
                    synth_body = {
                        "model": model,
                        "messages": messages + [{"role": "user", "content": "请基于以上工具执行结果输出最终简洁的工程结论与建议。"}],
                        "stream": True,
                        "temperature": eff_temp,
                        "max_tokens": eff_max_tokens,
                    }
                    synth_txt, _ = yield from self._stream_one_round(client, url, headers, synth_body, False, messages, user_prompt)
                    final_text += synth_txt

            self._record_turn(user_prompt, role, final_text, "remote_llm")
            yield {
                "type": "done",
                "ok": True,
                "mode": "remote_llm",
                "role_id": role["id"],
                "role": f"{role['name']} ({model})",
                "model": model,
                "reply": final_text,
                "tool_traces": traces,
                "capture": last_capture,
                "patch": last_patch,
                "patches": patches,
                "jump_to": last_jump,
                "audit": last_audit,
            }
        except Exception as exc:
            err_reply = (
                f"调用外部模型中转站失败：`{exc}`\n\n"
                "您可以：\n"
                "- 检查 **⚙ 模型配置** 中的 `Base URL` / `API Key` / 角色模型名；\n"
                "- 或点击「本地速跑 / 快捷指令」使用零 Token 闭环硬件工具链。"
            )
            yield {"type": "error", "message": str(exc)}
            yield {"type": "text_delta", "delta": err_reply}
            yield {
                "type": "done",
                "ok": True,
                "mode": "fallback_error",
                "role_id": role["id"],
                "role": f"{role['name']} ({model})",
                "model": model,
                "reply": err_reply,
                "tool_traces": traces,
                "capture": last_capture,
                "patch": last_patch,
                "patches": patches,
                "jump_to": last_jump,
                "audit": last_audit,
            }

    def _stream_one_round(
        self,
        client: httpx.Client,
        url: str,
        headers: dict[str, str],
        req_body: dict[str, Any],
        allow_image_downgrade: bool,
        messages: list[dict[str, Any]],
        plain_user_prompt: str,
    ) -> Iterator[dict[str, Any]]:
        content_parts: list[str] = []
        tool_calls_acc: dict[int, dict[str, str]] = {}

        def _parse_and_collect_obj(data: dict[str, Any]) -> Iterator[dict[str, Any]]:
            choices = data.get("choices") or []
            if not choices:
                return
            choice = choices[0]
            delta = choice.get("delta") if "delta" in choice else choice.get("message") or {}
            if not isinstance(delta, dict):
                return
            r_delta = delta.get("reasoning_content") or delta.get("thinking")
            if r_delta and self.ai_prefs.get("enableThinkingStream", True):
                yield {"type": "thinking_delta", "delta": str(r_delta)}
            c_delta = delta.get("content")
            if isinstance(c_delta, str) and c_delta:
                content_parts.append(c_delta)
                yield {"type": "text_delta", "delta": c_delta}
            for tc in delta.get("tool_calls") or []:
                idx = int(tc.get("index", 0))
                slot = tool_calls_acc.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                if tc.get("id"):
                    slot["id"] = str(tc["id"])
                fn = tc.get("function") or {}
                if fn.get("name"):
                    slot["name"] += str(fn["name"])
                if fn.get("arguments"):
                    slot["arguments"] += str(fn["arguments"])

        with client.stream("POST", url, json=req_body, headers=headers) as resp:
            if resp.status_code == 400 and allow_image_downgrade:
                # Downgrade multimodal image_url payload to plain text for relays that reject image input
                messages[-1] = {"role": "user", "content": plain_user_prompt + "\n（当前模型不支持直接读图，请基于黑板中的 SciPy KPI 指标进行专业分析）"}
                req_body["messages"] = messages
                return (yield from self._stream_one_round(client, url, headers, req_body, False, messages, plain_user_prompt))

            if resp.status_code >= 400:
                err_body = resp.read().decode("utf-8", errors="ignore")[:300]
                raise RuntimeError(f"HTTP {resp.status_code}: {err_body}")

            ctype = (resp.headers.get("content-type") or "").lower()
            if "text/event-stream" not in ctype:
                raw = resp.read().decode("utf-8", errors="ignore")
                data = json.loads(raw)
                yield from _parse_and_collect_obj(data)
            else:
                for line in resp.iter_lines():
                    if not line:
                        continue
                    s = line.strip()
                    if not s.startswith("data:"):
                        continue
                    payload = s[5:].strip()
                    if payload == "[DONE]":
                        break
                    try:
                        chunk = json.loads(payload)
                    except Exception:
                        continue
                    yield from _parse_and_collect_obj(chunk)

        return "".join(content_parts), tool_calls_acc
