"""AI tools, MCP JSON-RPC 2.0 endpoint, and 5-role Squad cockpit routes."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.ai_bridge.mcp_protocol import handle_mcp_jsonrpc
from app.core_container import BlinkMasterCore
from app.paths import ENDPOINT_FILE


def create_ai_mcp_squad_router(c: BlinkMasterCore) -> APIRouter:
    router = APIRouter()

    @router.get("/api/v1/ai/tools")
    def list_ai_tools() -> dict[str, Any]:
        base = "http://127.0.0.1:18666"
        if ENDPOINT_FILE.exists():
            try:
                base = json.loads(ENDPOINT_FILE.read_text(encoding="utf-8")).get("base_url", base)
            except Exception:
                pass
        if getattr(sys, "frozen", False):
            stdio_cmd, stdio_args = sys.executable, ["--mcp-stdio"]
        else:
            stdio_cmd = sys.executable
            stdio_args = [str((Path(__file__).resolve().parent.parent / "main.py")), "--mcp-stdio"]
        return {
            "ok": True,
            "tools": c.tools.tool_definitions(),
            "recent_calls": list(c.tools.tool_call_log)[-15:],
            "mcp_config": {"mcpServers": {"blinkmaster": {"url": f"{base}/mcp", "transport": "http"}}},
            "mcp_stdio_config": {"mcpServers": {"blinkmaster-stdio": {"command": stdio_cmd, "args": stdio_args}}},
        }

    @router.post("/api/v1/ai/tools/call")
    async def call_ai_tool(req: Request) -> dict[str, Any]:
        body = await req.json()
        return await asyncio.to_thread(c.tools.call_tool, str(body.get("name", "")), body.get("arguments") or {}, "rest")

    @router.post("/mcp")
    async def mcp_endpoint(req: Request) -> JSONResponse:
        payload = await req.json()
        res = await asyncio.to_thread(handle_mcp_jsonrpc, payload, c.tools)
        return JSONResponse(res)

    @router.get("/api/v1/squad/config")
    def squad_get_config() -> dict[str, Any]:
        return c.squad.public_config()

    @router.post("/api/v1/squad/config")
    async def squad_save_config(req: Request) -> dict[str, Any]:
        return c.squad.save_config(await req.json())

    @router.post("/api/v1/squad/chat")
    async def squad_chat(req: Request) -> dict[str, Any]:
        b = await req.json()
        return c.squad.run_task(str(b.get("prompt", "")), context=b.get("context"))

    @router.post("/api/v1/squad/chat/stream")
    async def squad_chat_stream(req: Request) -> StreamingResponse:
        b = await req.json()
        prompt, ctx = str(b.get("prompt", "")), b.get("context")

        def _gen():
            for ev in c.squad.stream_task(prompt, context=ctx):
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(_gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @router.get("/api/v1/squad/blackboard")
    def squad_blackboard() -> dict[str, Any]:
        return c.squad.get_blackboard()

    @router.post("/api/v1/squad/clear")
    def squad_clear() -> dict[str, Any]:
        return c.squad.clear_history()

    return router
