"""5-role squad definitions and built-in/user SKILL.md management."""
from __future__ import annotations

import copy
import re
import shutil
from pathlib import Path
from typing import Any

import yaml

from app.paths import CONFIG_DIR, SKILLS_DIR, USER_SKILLS_DIR

CONFIG_FILE = CONFIG_DIR / "models_config.json"
MAX_TOOL_ROUNDS = 6

DEFAULT_ROLES: list[dict[str, Any]] = [
    {
        "id": "lead",
        "name": "总工 Lead",
        "model": "deepseek-v4-pro",
        "color": "#4fc1ff",
        "specialty": "全局架构分解、跨固件/硬件综合决策与多轮闭环统筹",
        "preferred_tools": ["ide_get_project_snapshot", "telemetry_capture_waveform", "ide_propose_code_patch", "eda_audit_ioc_netlist"],
    },
    {
        "id": "firmware",
        "name": "固件 Firmware",
        "model": "kimi-k2.7-code",
        "color": "#3fb950",
        "specialty": "STM32 HAL/LL、C/C++ 源码审阅、PID 控制律整定与 GBK 无损补丁提案",
        "preferred_tools": ["ide_get_project_snapshot", "ide_read_or_search_code", "ide_propose_code_patch", "mcu_build_or_decode_fault"],
    },
    {
        "id": "hardware",
        "name": "硬件 Hardware",
        "model": "glm-5.2",
        "color": "#f0a500",
        "specialty": "libngspice-0.dll 电路瞬态仿真、嘉立创叠层阻抗温升、.ioc 与原理图网表防呆审查",
        "preferred_tools": ["sim_run_spice_or_stackup", "eda_audit_ioc_netlist", "ide_read_or_search_code"],
    },
    {
        "id": "triage",
        "name": "侦探 Triage",
        "model": "deepseek-v4.1-flash-1017",
        "color": "#ff6b6b",
        "specialty": "串口/VOFA+ 激励抓数、SciPy 时频域诊断、黑匣子日志检索与 Cortex-M HardFault 源码定界",
        "preferred_tools": ["telemetry_capture_waveform", "telemetry_query_serial_logs", "telemetry_analyze_last", "mcu_build_or_decode_fault"],
    },
    {
        "id": "vision",
        "name": "审图 Vision",
        "model": "deepseek-v4-pro",
        "color": "#c084fc",
        "specialty": "SciPy 时频域诊断 PNG 形态审阅（支持多模态图片分析与纯文本 KPI 自动降级）",
        "preferred_tools": ["telemetry_analyze_last", "telemetry_capture_waveform"],
    },
]

ROLE_BY_ID = {r["id"]: r for r in DEFAULT_ROLES}


def _load_skills_from_dir(base_dir: Path, source: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if not base_dir.exists():
        return items
    for md in sorted(base_dir.rglob("SKILL.md")):
        raw = md.read_text(encoding="utf-8", errors="ignore")
        slug, name, desc, body = md.parent.name, md.parent.name, "", raw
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
        items.append({"slug": slug, "name": name, "description": desc, "path": str(md), "body": body, "source": source, "always_apply": always_apply})
    return items


def load_skills() -> list[dict[str, Any]]:
    skills = _load_skills_from_dir(SKILLS_DIR, "builtin")
    skills.extend(_load_skills_from_dir(USER_SKILLS_DIR, "user"))
    return skills


def sanitize_skill_slug(slug: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "-", (slug or "").strip().lower()).strip("-_")
    if not clean:
        raise ValueError("技能标识 slug 仅允许字母、数字、中划线和下划线")
    return clean[:64]


def save_user_skill_file(slug: str, name: str, description: str, body: str, always_apply: bool = True) -> dict[str, Any]:
    safe_slug = sanitize_skill_slug(slug)
    skill_dir = USER_SKILLS_DIR / safe_slug
    skill_dir.mkdir(parents=True, exist_ok=True)
    fm = {"name": (name or safe_slug).strip(), "description": (description or "").strip(), "always_apply": bool(always_apply)}
    content = f"---\n{yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip()}\n---\n\n{(body or '').strip()}\n"
    (skill_dir / "SKILL.md").write_text(content, encoding="utf-8")
    return {"ok": True, "slug": safe_slug, "path": str(skill_dir / "SKILL.md")}


def delete_user_skill_dir(slug: str) -> dict[str, Any]:
    safe_slug = sanitize_skill_slug(slug)
    skill_dir = (USER_SKILLS_DIR / safe_slug).resolve()
    if str(skill_dir).lower().startswith(str(USER_SKILLS_DIR.resolve()).lower()) and skill_dir.exists():
        shutil.rmtree(skill_dir, ignore_errors=True)
    return {"ok": True, "slug": safe_slug}


def list_skills_detail(skills: list[dict[str, Any]], disabled_skills: list[str]) -> list[dict[str, Any]]:
    dis = set(disabled_skills)
    return [
        {
            "slug": s.get("slug") or s["name"],
            "name": s["name"],
            "description": s["description"],
            "source": s.get("source", "builtin"),
            "always_apply": bool(s.get("always_apply", False)),
            "enabled": ((s.get("slug") or s["name"]) not in dis) and (s["name"] not in dis),
            "body": s["body"],
            "path": s["path"],
        }
        for s in skills
    ]


def merge_roles(saved_roles: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    by_id = {str(r["id"]): r for r in (saved_roles or []) if isinstance(r, dict) and r.get("id")}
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


def match_skills(skills: list[dict[str, Any]], ai_prefs: dict[str, Any], prompt: str, role_id: str) -> list[dict[str, Any]]:
    if not ai_prefs.get("autoInjectSkills", True):
        return []
    disabled = set(ai_prefs.get("disabledSkills") or [])
    low = prompt.lower()
    matched: list[dict[str, Any]] = []
    for s in skills:
        slug = s.get("slug") or s["name"]
        if slug in disabled or s["name"] in disabled:
            continue
        nm = s["name"].lower()
        hit = False
        if s.get("source") == "user":
            hit = bool(s.get("always_apply", True)) or slug.lower() in low or nm in low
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
