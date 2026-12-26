"""Standard MCP JSON-RPC 2.0 protocol handler + stdio bridge for external AI clients."""
from __future__ import annotations

import json
import sys
from typing import Any

import httpx

from app.ai_bridge.tools_registry import AIToolsRegistry
from app.paths import ENDPOINT_FILE, SKILLS_DIR


def _load_skill_prompts() -> list[dict[str, Any]]:
    prompts: list[dict[str, Any]] = []
    if not SKILLS_DIR.exists():
        return prompts
    import yaml

    for md in sorted(SKILLS_DIR.rglob("SKILL.md")):
        raw = md.read_text(encoding="utf-8", errors="ignore")
        name = md.parent.name
        desc = ""
        body = raw
        if raw.startswith("---"):
            parts = raw.split("---", 2)
            if len(parts) == 3:
                try:
                    fm = yaml.safe_load(parts[1]) or {}
                    name = str(fm.get("name", name))
                    desc = str(fm.get("description", ""))
                    body = parts[2].strip()
                except Exception:
                    pass
        prompts.append({"name": name, "description": desc, "body": body})
    return prompts


def handle_mcp_jsonrpc(payload: dict[str, Any], registry: AIToolsRegistry) -> dict[str, Any]:
    req_id = payload.get("id")
    method = payload.get("method", "")
    params = payload.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "blinkmaster-ide", "version": "1.1.0"},
                "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
            },
        }
    if method in ("notifications/initialized", "ping"):
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"tools": registry.tool_definitions()},
        }
    if method == "tools/call":
        tname = str(params.get("name", ""))
        targs = params.get("arguments") or {}
        try:
            out = registry.call_tool(tname, targs, source="mcp")
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, indent=2)}],
                    "isError": not out.get("ok", True),
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True,
                },
            }
    if method == "resources/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "resources": [
                    {
                        "uri": "blinkmaster://blackboard/state",
                        "name": "BlinkMaster Hardware Blackboard",
                        "description": "当前工程快照、串口状态、最近一次抓数 KPI、仿真/审查摘要与工具调用日志。",
                        "mimeType": "application/json",
                    },
                    {
                        "uri": "blinkmaster://telemetry/last_capture",
                        "name": "Latest Telemetry Capture",
                        "description": "最近一次串口/VOFA+ 自动抓数与 SciPy 量化分析结果。",
                        "mimeType": "application/json",
                    },
                ]
            },
        }
    if method == "resources/read":
        uri = str(params.get("uri", ""))
        if uri == "blinkmaster://blackboard/state":
            state = {
                "ide": registry.ide.get_snapshot(),
                "serial": registry.serial_hub.status(),
                "hardware_spec": registry.advisor.active_spec,
                "last_capture": registry.last_capture,
                "last_sim_result": registry.last_sim_result,
                "last_eda_audit": registry.last_eda_audit,
                "recent_tool_calls": list(registry.tool_call_log)[-20:],
            }
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(state, ensure_ascii=False, indent=2)}]},
            }
        if uri == "blinkmaster://telemetry/last_capture":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(registry.last_capture or {}, ensure_ascii=False, indent=2)}]},
            }
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32002, "message": f"Resource not found: {uri}"}}
    if method == "prompts/list":
        skills = _load_skill_prompts()
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "prompts": [
                    {"name": s["name"], "description": s["description"], "arguments": []}
                    for s in skills
                ]
            },
        }
    if method == "prompts/get":
        pname = str(params.get("name", ""))
        skills = {s["name"]: s for s in _load_skill_prompts()}
        if pname not in skills:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Prompt not found: {pname}"}}
        s = skills[pname]
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "description": s["description"],
                "messages": [{"role": "user", "content": {"type": "text", "text": s["body"]}}],
            },
        }
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def run_mcp_stdio_proxy() -> int:
    """Proxy stdio JSON-RPC to the running BlinkMaster desktop instance via runtime_endpoint.json."""
    if not ENDPOINT_FILE.exists():
        sys.stderr.write("BlinkMaster desktop app is not running (missing runtime_endpoint.json)\n")
        return 1
    ep = json.loads(ENDPOINT_FILE.read_text(encoding="utf-8"))
    url = f"{ep['base_url']}/mcp"
    headers = {"Authorization": f"Bearer {ep['token']}"}

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            resp = httpx.post(url, json=req, headers=headers, timeout=30.0, trust_env=False)
            sys.stdout.write(resp.text + "\n")
            sys.stdout.flush()
        except Exception as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32000, "message": str(exc)}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
    return 0
