"""Squad context helpers: blackboard digest, @mention resolution, tool compaction & relay /models probe."""
from __future__ import annotations

import copy
import json
import re
import time
from typing import Any, Iterable

import httpx

from app.ai_bridge.tools_registry import AIToolsRegistry


def safe_parse_json_args(raw_args: str) -> dict[str, Any]:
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


def extract_artifact(tool_name: str, res: dict[str, Any]) -> dict[str, Any] | None:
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


def compact_tool_result_for_llm(tool_name: str, res: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(res)
    if tool_name == "ide_read_or_search_code" and isinstance(out.get("content"), str) and len(out["content"]) > 10000:
        out["content"] = out["content"][:10000] + "\n/* ... truncated at 10000 chars ... */"
    if tool_name == "telemetry_capture_waveform":
        out.pop("csv_path", None)
        out.pop("plot_path", None)
    return out


def build_blackboard(registry: AIToolsRegistry, role_notes: Iterable[dict[str, Any]]) -> dict[str, Any]:
    last_cap = registry.last_capture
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
    if registry.last_sim_result and registry.last_sim_result.get("ok"):
        sr_res = registry.last_sim_result
        sim_digest = {"circuit": sr_res.get("circuit"), "stackup": sr_res.get("stackup"), "metrics": sr_res.get("metrics") or sr_res.get("results")}
    eda_digest = None
    if registry.last_eda_audit and registry.last_eda_audit.get("ok"):
        ea = registry.last_eda_audit
        eda_digest = {"ioc_file": ea.get("ioc_file"), "net_file": ea.get("net_file"), "nets_checked": ea.get("nets_checked"), "finding_count": ea.get("finding_count")}
    hw_spec = None
    if registry.advisor.active_spec:
        sp = registry.advisor.active_spec
        hw_spec = {"project_title": sp.get("project_title"), "voltage": sp.get("voltage"), "layers": sp.get("layers"), "stackup_id": sp.get("stackup_id"), "interfaces": sp.get("interfaces"), "summary": sp.get("summary")}
    return {
        "ok": True,
        "ide": registry.ide.get_snapshot(),
        "serial": registry.serial_hub.status(),
        "hardware_spec": hw_spec,
        "last_capture": cap_digest,
        "last_sim_result": sim_digest,
        "last_eda_audit": eda_digest,
        "recent_tool_calls": list(registry.tool_call_log)[-20:],
        "role_notes": list(role_notes),
    }


def resolve_mentions(registry: AIToolsRegistry, blackboard: dict[str, Any], prompt: str, ctx: dict[str, Any]) -> tuple[str, list[str]]:
    blocks: list[str] = []
    refs: list[str] = []
    seen: set[str] = set()
    for tok in re.findall(r"@([A-Za-z0-9_./\\\-\u4e00-\u9fa5]+)", prompt):
        t_low = tok.lower()
        if t_low in seen:
            continue
        seen.add(t_low)
        if t_low in ("capture", "抓数快照", "抓数", "waveform") and registry.last_capture:
            c_copy = compact_tool_result_for_llm("telemetry_capture_waveform", registry.last_capture)
            blocks.append(f"[引用 @capture]\n```json\n{json.dumps(c_copy, ensure_ascii=False, indent=2)[:4000]}\n```")
            refs.append("@capture")
        elif t_low in ("logs", "串口日志", "日志"):
            logs = registry.serial_hub.query_logs(limit=30)
            blocks.append(f"[引用 @logs ({len(logs)}条)]\n" + "\n".join(x["text"] for x in logs))
            refs.append("@logs")
        elif t_low in ("blackboard", "黑板"):
            blocks.append(f"[引用 @blackboard]\n```json\n{json.dumps(blackboard, ensure_ascii=False, indent=2)[:4000]}\n```")
            refs.append("@blackboard")
        elif "/" in tok or "\\" in tok or "." in tok:
            try:
                finfo = registry.ide.read_file(tok.replace("\\", "/"))
                blocks.append(f"[引用 @{finfo['path']} ({finfo['encoding'].upper()}, {finfo['line_count']}行)]\n```{finfo['language']}\n{finfo['content'][:8000]}\n```")
                refs.append(f"@{finfo['path']}")
            except Exception:
                pass
    if ctx.get("active_file") and f"@{ctx['active_file']}" not in refs and ctx.get("active_code"):
        blocks.append(f"[当前打开文件 {ctx['active_file']}]\n```c\n{str(ctx['active_code'])[:3000]}\n```")
    return "\n\n".join(blocks), refs


def probe_relay_models(eff_url: str, eff_key: str, used_saved_key: bool) -> dict[str, Any]:
    if not eff_url:
        return {"ok": False, "error": "Base URL 不能为空", "models": []}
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
            return {"ok": False, "base_url": eff_url, "status_code": resp.status_code, "latency_ms": latency_ms, "error": f"HTTP {resp.status_code}: {resp.text[:220]}", "models": []}
        data = resp.json()
        raw_list = data.get("data") if isinstance(data, dict) else (data if isinstance(data, list) else [])
        models = sorted({str(m.get("id") if isinstance(m, dict) else m).strip() for m in (raw_list or []) if (isinstance(m, dict) and m.get("id")) or (isinstance(m, str) and m.strip())})
        return {"ok": True, "base_url": eff_url, "latency_ms": latency_ms, "count": len(models), "models": models, "used_saved_key": used_saved_key}
    except Exception as exc:
        return {"ok": False, "base_url": eff_url, "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1), "error": str(exc), "models": []}
