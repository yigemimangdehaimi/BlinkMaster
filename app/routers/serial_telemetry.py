"""Serial hub, VOFA+ telemetry capture & live WebSocket streaming routes."""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect

from app.core_container import BlinkMasterCore
from app.serial_hub import parse_c_struct_header


def create_serial_telemetry_router(c: BlinkMasterCore) -> APIRouter:
    router = APIRouter()

    @router.get("/api/v1/serial/ports")
    def serial_ports() -> dict[str, Any]:
        return {"ok": True, "ports": c.serial_hub.list_ports(), "status": c.serial_hub.status()}

    @router.post("/api/v1/serial/connect")
    async def serial_connect(req: Request) -> dict[str, Any]:
        body = await req.json()
        try:
            return c.serial_hub.connect(body["port"], int(body.get("baudrate", 921600)), body.get("protocol", "justfloat"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @router.post("/api/v1/serial/disconnect")
    def serial_disconnect() -> dict[str, Any]:
        return c.serial_hub.disconnect()

    @router.post("/api/v1/serial/send")
    async def serial_send(req: Request) -> dict[str, Any]:
        body = await req.json()
        return c.serial_hub.send_command(str(body.get("cmd", "")), source=str(body.get("source", "user")))

    @router.post("/api/v1/serial/estop")
    def serial_estop() -> dict[str, Any]:
        return c.serial_hub.emergency_stop()

    @router.post("/api/v1/serial/reset_estop")
    def serial_reset_estop() -> dict[str, Any]:
        return c.serial_hub.reset_estop()

    @router.post("/api/v1/serial/guardrail")
    async def serial_guardrail(req: Request) -> dict[str, Any]:
        body = await req.json()
        allowed = bool(body.get("auto_experiment_allowed", True))
        c.settings.update({"serial": {"autoExperimentAllowed": allowed}})
        c.apply_settings()
        return c.serial_hub.status()

    @router.get("/api/v1/serial/logs")
    def serial_logs(limit: int = 80, pattern: str | None = None) -> dict[str, Any]:
        return {"ok": True, "logs": c.serial_hub.query_logs(limit=limit, pattern=pattern)}

    @router.post("/api/v1/serial/parse_struct")
    async def parse_struct(req: Request) -> dict[str, Any]:
        body = await req.json()
        return parse_c_struct_header(str(body.get("code", "")))

    @router.post("/api/v1/telemetry/capture")
    async def telemetry_capture(req: Request) -> dict[str, Any]:
        body = await req.json() if (await req.body()) else {}
        return c.tools.call_tool("telemetry_capture_waveform", body)

    @router.get("/api/v1/telemetry/last")
    def telemetry_last() -> dict[str, Any]:
        return c.tools.call_tool("telemetry_analyze_last", {})

    @router.websocket("/ws/stream")
    async def ws_stream(ws: WebSocket) -> None:
        await ws.accept()
        last_log_ts = 0.0
        try:
            init = c.serial_hub.get_recent_samples(160)
            if init:
                await ws.send_json({"type": "samples", "data": init, "status": c.serial_hub.status()})
            while True:
                batch = c.serial_hub.drain_ws_samples(100)
                logs = [x for x in c.serial_hub.query_logs(20) if x["ts"] > last_log_ts]
                if logs:
                    last_log_ts = max(x["ts"] for x in logs)
                if batch or logs:
                    await ws.send_json({"type": "tick", "samples": batch, "logs": logs, "status": c.serial_hub.status()})
                await asyncio.sleep(0.05)
        except (WebSocketDisconnect, Exception):
            pass

    return router
