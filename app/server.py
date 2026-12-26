"""FastAPI + WebSocket + OpenAPI 3.1 + MCP HTTP Server for BlinkMaster (点灯大师)."""
from __future__ import annotations

import asyncio
import json
import secrets
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.ai_bridge.analyzer import TelemetryAnalyzer
from app.ai_bridge.mcp_protocol import handle_mcp_jsonrpc
from app.ai_bridge.tools_registry import AIToolsRegistry
from app.code_ide import CodeIdeEngine
from app.eda_bridge import EdaBridgeManager
from app.env_manager import EnvironmentManager
from app.mcu_devops import McuDevOps
from app.orchestrator import SquadOrchestrator
from app.paths import CAPTURES_DIR, DEMO_PROJECT_DIR, ENDPOINT_FILE, UI_DIST_DIR
from app.req_bom_advisor import RequirementBomAdvisor
from app.serial_hub import SerialHub, parse_c_struct_header
from app.settings_manager import SETTINGS_FILE, SettingsManager
from app.sim_eda import JLC_STACKUPS, audit_ioc_vs_netlist, calc_jlc_stackup_impedance, run_spice_sweep, run_spice_transient


class BlinkMasterCore:
    def __init__(self) -> None:
        self.token = secrets.token_urlsafe(18)
        self.settings = SettingsManager()
        self.env = EnvironmentManager()
        self.ide = CodeIdeEngine(DEMO_PROJECT_DIR)
        self.serial_hub = SerialHub()
        self.analyzer = TelemetryAnalyzer()
        self.mcu = McuDevOps(self.env, self.serial_hub)
        self.advisor = RequirementBomAdvisor()
        self.eda_bridge = EdaBridgeManager(self.env, self.ide, self.advisor)
        self.tools = AIToolsRegistry(self.ide, self.serial_hub, self.analyzer, self.mcu, self.advisor, self.eda_bridge)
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


def create_app(core: BlinkMasterCore | None = None) -> tuple[FastAPI, BlinkMasterCore]:
    c = core or BlinkMasterCore()
    app = FastAPI(
        title="点灯大师 (BlinkMaster) AI IDE & Telemetry API",
        version="1.0.0",
        description="面向内置 AI 战队与外部 MCP/REST 客户端的嵌入式数据抓取、量化分析、代码编辑与硬件仿真开放接口。",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/v1/health")
    def health() -> dict[str, Any]:
        return {
            "ok": True,
            "app": "点灯大师",
            "slug": "BlinkMaster",
            "version": "1.0.0",
            "serial": c.serial_hub.status(),
            "mcp_endpoint": "/mcp",
            "docs": "/docs",
        }

    # --- Environment & Toolchain Manager ---
    @app.get("/api/v1/env")
    def get_env(force: bool = False) -> dict[str, Any]:
        return c.env.scan(force=force)

    # --- Code IDE (VS Code + Keil dual mode) ---
    @app.get("/api/v1/ide/workspace")
    def get_workspace(path: str | None = None) -> dict[str, Any]:
        try:
            return c.ide.open_workspace(path)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/v1/ide/file")
    def read_file(path: str) -> dict[str, Any]:
        try:
            return c.ide.read_file(path)
        except Exception as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.post("/api/v1/ide/file")
    async def save_file(req: Request) -> dict[str, Any]:
        body = await req.json()
        try:
            return c.ide.save_file(body["path"], body["content"], body.get("encoding"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/v1/ide/search")
    def search_code(q: str, regex: bool = False) -> dict[str, Any]:
        return {"ok": True, "hits": c.ide.search(q, is_regex=regex)}

    @app.get("/api/v1/ide/files")
    def list_files() -> dict[str, Any]:
        return {"ok": True, "files": c.ide.list_all_files()}

    @app.get("/api/v1/ide/workspaces")
    def list_workspaces() -> dict[str, Any]:
        return {"ok": True, **c.ide.discover_workspaces()}

    @app.post("/api/v1/ide/open_folder")
    async def open_folder(req: Request) -> dict[str, Any]:
        body = await req.json() if (await req.body()) else {}
        if body.get("path"):
            try:
                return {"ok": True, "workspace": c.ide.open_workspace(str(body["path"]))}
            except Exception as exc:
                raise HTTPException(status_code=400, detail=str(exc))
        if body.get("native_dialog"):
            try:
                import webview

                wins = getattr(webview, "windows", None) or []
                if wins:
                    picked = wins[0].create_file_dialog(
                        webview.FOLDER_DIALOG,
                        directory=str(c.ide.workspace_root),
                    )
                    if picked and len(picked) > 0:
                        return {"ok": True, "workspace": c.ide.open_workspace(str(picked[0]))}
                    return {"ok": False, "cancelled": True}
            except Exception:
                pass
            return {"ok": False, "needs_path_modal": True, **c.ide.discover_workspaces()}
        return {"ok": False, "needs_path_modal": True, **c.ide.discover_workspaces()}

    @app.post("/api/v1/ide/terminal/exec")
    async def ide_terminal_exec(req: Request) -> dict[str, Any]:
        body = await req.json()
        return c.ide.run_terminal_command(str(body.get("cmd", "")))

    @app.get("/api/v1/ide/patches")
    def list_patches() -> dict[str, Any]:
        return {"ok": True, "patches": c.ide.list_patches()}

    @app.post("/api/v1/ide/patches/accept_all")
    def accept_all_patches() -> dict[str, Any]:
        return c.ide.accept_all_patches()

    @app.post("/api/v1/ide/patches/reject_all")
    def reject_all_patches() -> dict[str, Any]:
        return c.ide.reject_all_patches()

    @app.post("/api/v1/ide/patches/{patch_id}/accept")
    def accept_patch(patch_id: str) -> dict[str, Any]:
        try:
            return c.ide.accept_patch(patch_id)
        except Exception as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.post("/api/v1/ide/patches/{patch_id}/reject")
    def reject_patch(patch_id: str) -> dict[str, Any]:
        try:
            return c.ide.reject_patch(patch_id)
        except Exception as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.get("/api/v1/ide/snapshots")
    def list_snapshots(rel_path: str | None = None) -> dict[str, Any]:
        return {"ok": True, "snapshots": c.ide.list_snapshots(rel_path)}

    @app.post("/api/v1/ide/snapshots/restore")
    async def restore_snapshot(req: Request) -> dict[str, Any]:
        body = await req.json()
        try:
            return c.ide.restore_snapshot(str(body["snapshot_id"]), str(body["rel_path"]))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    # --- Serial Hub & VOFA+ ---
    @app.get("/api/v1/serial/ports")
    def serial_ports() -> dict[str, Any]:
        return {"ok": True, "ports": c.serial_hub.list_ports(), "status": c.serial_hub.status()}

    @app.post("/api/v1/serial/connect")
    async def serial_connect(req: Request) -> dict[str, Any]:
        body = await req.json()
        try:
            return c.serial_hub.connect(body["port"], int(body.get("baudrate", 921600)), body.get("protocol", "justfloat"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/v1/serial/disconnect")
    def serial_disconnect() -> dict[str, Any]:
        return c.serial_hub.disconnect()

    @app.post("/api/v1/serial/send")
    async def serial_send(req: Request) -> dict[str, Any]:
        body = await req.json()
        return c.serial_hub.send_command(str(body.get("cmd", "")), source=str(body.get("source", "user")))

    @app.post("/api/v1/serial/estop")
    def serial_estop() -> dict[str, Any]:
        return c.serial_hub.emergency_stop()

    @app.post("/api/v1/serial/reset_estop")
    def serial_reset_estop() -> dict[str, Any]:
        return c.serial_hub.reset_estop()

    @app.post("/api/v1/serial/guardrail")
    async def serial_guardrail(req: Request) -> dict[str, Any]:
        body = await req.json()
        allowed = bool(body.get("auto_experiment_allowed", True))
        c.settings.update({"serial": {"autoExperimentAllowed": allowed}})
        c.apply_settings()
        return c.serial_hub.status()

    @app.get("/api/v1/serial/logs")
    def serial_logs(limit: int = 80, pattern: str | None = None) -> dict[str, Any]:
        return {"ok": True, "logs": c.serial_hub.query_logs(limit=limit, pattern=pattern)}

    @app.post("/api/v1/serial/parse_struct")
    async def parse_struct(req: Request) -> dict[str, Any]:
        body = await req.json()
        return parse_c_struct_header(str(body.get("code", "")))

    # --- AI Telemetry Capture & Analysis Open API ---
    @app.post("/api/v1/telemetry/capture")
    async def telemetry_capture(req: Request) -> dict[str, Any]:
        body = await req.json() if (await req.body()) else {}
        return c.tools.call_tool("telemetry_capture_waveform", body)

    @app.get("/api/v1/telemetry/last")
    def telemetry_last() -> dict[str, Any]:
        return c.tools.call_tool("telemetry_analyze_last", {})

    @app.get("/api/v1/ai/tools")
    def list_ai_tools() -> dict[str, Any]:
        base = "http://127.0.0.1:18666"
        if ENDPOINT_FILE.exists():
            try:
                base = json.loads(ENDPOINT_FILE.read_text(encoding="utf-8")).get("base_url", base)
            except Exception:
                pass
        if getattr(sys, "frozen", False):
            stdio_cmd = sys.executable
            stdio_args = ["--mcp-stdio"]
        else:
            stdio_cmd = sys.executable
            stdio_args = [str((Path(__file__).resolve().parent / "main.py")), "--mcp-stdio"]
        return {
            "ok": True,
            "tools": c.tools.tool_definitions(),
            "recent_calls": list(c.tools.tool_call_log)[-15:],
            "mcp_config": {
                "mcpServers": {
                    "blinkmaster": {
                        "url": f"{base}/mcp",
                        "transport": "http",
                    }
                }
            },
            "mcp_stdio_config": {
                "mcpServers": {
                    "blinkmaster-stdio": {
                        "command": stdio_cmd,
                        "args": stdio_args,
                    }
                }
            },
        }

    @app.post("/api/v1/ai/tools/call")
    async def call_ai_tool(req: Request) -> dict[str, Any]:
        body = await req.json()
        return await asyncio.to_thread(c.tools.call_tool, str(body.get("name", "")), body.get("arguments") or {}, "rest")

    # Standard MCP JSON-RPC 2.0 endpoint (offloaded to threadpool so WebSocket calls never block loop)
    @app.post("/mcp")
    async def mcp_endpoint(req: Request) -> JSONResponse:
        payload = await req.json()
        res = await asyncio.to_thread(handle_mcp_jsonrpc, payload, c.tools)
        return JSONResponse(res)

    # --- MCU Build / Flash / HardFault / Live Watch / SVD ---
    @app.get("/api/v1/mcu/probes")
    def mcu_probes() -> dict[str, Any]:
        return c.mcu.list_debug_probes()

    @app.post("/api/v1/mcu/build")
    def mcu_build() -> dict[str, Any]:
        return c.tools.call_tool("mcu_build_or_decode_fault", {"action": "build"})

    @app.post("/api/v1/mcu/flash")
    def mcu_flash() -> dict[str, Any]:
        return c.mcu.flash_firmware(c.ide.get_snapshot()["mcu_name"])

    @app.post("/api/v1/mcu/live_watch")
    async def mcu_live_watch(req: Request) -> dict[str, Any]:
        body = await req.json() if (await req.body()) else {}
        return c.tools.call_tool("mcu_live_watch", body, source="rest")

    @app.post("/api/v1/mcu/svd")
    async def mcu_svd(req: Request) -> dict[str, Any]:
        body = await req.json() if (await req.body()) else {}
        return c.tools.call_tool("mcu_inspect_svd", body, source="rest")

    @app.post("/api/v1/mcu/decode_fault")
    async def mcu_decode_fault(req: Request) -> dict[str, Any]:
        body = await req.json() if (await req.body()) else {}
        body["action"] = "decode_fault"
        return c.tools.call_tool("mcu_build_or_decode_fault", body)

    # --- SPICE / JLC Stackup / EDA Auditor ---
    @app.get("/api/v1/sim/stackups")
    def get_stackups() -> dict[str, Any]:
        return {"ok": True, "stackups": JLC_STACKUPS}

    @app.post("/api/v1/sim/spice")
    async def api_spice(req: Request) -> dict[str, Any]:
        b = await req.json()
        return await asyncio.to_thread(
            run_spice_transient,
            circuit=str(b.get("circuit", "rc_step")),
            r_ohm=float(b.get("r_ohm", 1000.0)),
            c_uf=float(b.get("c_uf", 1.0)),
            l_uh=float(b.get("l_uh", 10.0)),
        )

    @app.post("/api/v1/sim/spice_sweep")
    async def api_spice_sweep(req: Request) -> dict[str, Any]:
        b = await req.json()
        return await asyncio.to_thread(c.tools.call_tool, "sim_run_spice_sweep", b, "rest")

    @app.get("/api/v1/eda/status")
    def api_eda_status() -> dict[str, Any]:
        return c.eda_bridge.status()

    @app.get("/api/v1/eda/jlceda/eext")
    def api_download_eext() -> FileResponse:
        info = c.eda_bridge.package_jlceda_eext()
        return FileResponse(info["path"], filename=info["filename"], media_type="application/octet-stream")

    @app.post("/api/v1/eda/bridge")
    async def api_eda_bridge(req: Request) -> dict[str, Any]:
        b = await req.json()
        return await asyncio.to_thread(c.tools.call_tool, "eda_external_bridge", b, "rest")

    @app.websocket("/ws/eda/jlceda")
    async def ws_eda_jlceda(ws: WebSocket) -> None:
        await ws.accept()
        loop = asyncio.get_running_loop()
        c.eda_bridge.attach_jlceda_ws(ws, loop)
        try:
            while True:
                msg = await ws.receive_json()
                if isinstance(msg, dict):
                    c.eda_bridge.on_jlceda_message(msg)
        except WebSocketDisconnect:
            pass
        except Exception:
            pass
        finally:
            c.eda_bridge.detach_jlceda_ws(ws)

    @app.post("/api/v1/sim/stackup")
    async def api_stackup(req: Request) -> dict[str, Any]:
        b = await req.json()
        return calc_jlc_stackup_impedance(
            stackup_id=str(b.get("stackup_id", "JLC04161H-7628")),
            width_mm=float(b.get("width_mm", 0.35)),
            gap_mm=float(b.get("gap_mm", 0.20)),
            current_a=float(b.get("current_a", 1.0)),
        )

    @app.post("/api/v1/eda/audit")
    def api_eda_audit() -> dict[str, Any]:
        return c.tools.call_tool("eda_audit_ioc_netlist", {})

    # --- M3 Requirement Decomposition & LCSC Component Selection Wizard ---
    @app.get("/api/v1/arch/catalog")
    def arch_catalog(q: str = "", category: str | None = None, basic_only: bool = False) -> dict[str, Any]:
        items = c.advisor.search_catalog(query=q, category=category, basic_only=basic_only)
        return {"ok": True, "count": len(items), "items": items}

    @app.post("/api/v1/arch/decompose")
    async def arch_decompose(req: Request) -> dict[str, Any]:
        b = await req.json()
        spec = c.tools.call_tool(
            "arch_decompose_and_select_bom",
            {
                "requirement": str(b.get("requirement", "")),
                **(b.get("constraints") or {}),
            },
            source="wizard",
        )
        return spec

    @app.post("/api/v1/arch/commit")
    async def arch_commit(req: Request) -> dict[str, Any]:
        b = await req.json()
        return c.tools.call_tool(
            "arch_commit_hardware_spec",
            {
                "spec": b.get("spec"),
                "requirement": b.get("requirement", ""),
                "selected_overrides": b.get("selected_overrides") or {},
            },
            source="wizard",
        )

    # --- Unified VS Code-style Settings Center ---
    @app.get("/api/v1/settings")
    def get_unified_settings() -> dict[str, Any]:
        return c.settings_payload()

    @app.post("/api/v1/settings")
    async def update_unified_settings(req: Request) -> dict[str, Any]:
        body = await req.json()
        if body.get("reset_key"):
            c.settings.reset_key(str(body["reset_key"]))
        elif isinstance(body.get("settings"), dict):
            c.settings.update(body["settings"], replace_all=bool(body.get("replace_all", False)))
        if isinstance(body.get("squad"), dict):
            c.squad.save_config(body["squad"])
        c.apply_settings()
        return c.settings_payload()

    @app.post("/api/v1/settings/ai/test_connection")
    async def test_ai_connection(req: Request) -> dict[str, Any]:
        body = await req.json() if (await req.body()) else {}
        return await asyncio.to_thread(
            c.squad.test_relay_connection,
            body.get("base_url"),
            body.get("api_key"),
            body.get("role_id"),
        )

    @app.post("/api/v1/settings/skills")
    async def manage_user_skills(req: Request) -> dict[str, Any]:
        body = await req.json()
        action = str(body.get("action", "save")).lower()
        try:
            if action == "delete":
                res = c.squad.delete_user_skill(str(body.get("slug", "")))
            else:
                res = c.squad.save_user_skill(
                    slug=str(body.get("slug", "")),
                    name=str(body.get("name", "")),
                    description=str(body.get("description", "")),
                    body=str(body.get("body", "")),
                    always_apply=bool(body.get("always_apply", True)),
                )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        disabled = c.settings.get_all().get("ai", {}).get("disabledSkills", [])
        return {**res, "skills": c.squad.list_skills_detail(disabled)}

    # --- AI Squad Cockpit ---
    @app.get("/api/v1/squad/config")
    def squad_get_config() -> dict[str, Any]:
        return c.squad.public_config()

    @app.post("/api/v1/squad/config")
    async def squad_save_config(req: Request) -> dict[str, Any]:
        return c.squad.save_config(await req.json())

    @app.post("/api/v1/squad/chat")
    async def squad_chat(req: Request) -> dict[str, Any]:
        b = await req.json()
        return c.squad.run_task(str(b.get("prompt", "")), context=b.get("context"))

    @app.post("/api/v1/squad/chat/stream")
    async def squad_chat_stream(req: Request) -> StreamingResponse:
        b = await req.json()
        prompt = str(b.get("prompt", ""))
        ctx = b.get("context")

        def _gen():
            for ev in c.squad.stream_task(prompt, context=ctx):
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(
            _gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/v1/squad/blackboard")
    def squad_blackboard() -> dict[str, Any]:
        return c.squad.get_blackboard()

    @app.post("/api/v1/squad/clear")
    def squad_clear() -> dict[str, Any]:
        return c.squad.clear_history()

    # --- WebSocket live waveform & log stream ---
    @app.websocket("/ws/stream")
    async def ws_stream(ws: WebSocket) -> None:
        await ws.accept()
        last_log_ts = 0.0
        try:
            # Send initial burst so oscilloscope isn't blank
            init = c.serial_hub.get_recent_samples(160)
            if init:
                await ws.send_json({"type": "samples", "data": init, "status": c.serial_hub.status()})
            while True:
                batch = c.serial_hub.drain_ws_samples(100)
                logs = [x for x in c.serial_hub.query_logs(20) if x["ts"] > last_log_ts]
                if logs:
                    last_log_ts = max(x["ts"] for x in logs)
                if batch or logs:
                    await ws.send_json({
                        "type": "tick",
                        "samples": batch,
                        "logs": logs,
                        "status": c.serial_hub.status(),
                    })
                await asyncio.sleep(0.05)
        except WebSocketDisconnect:
            pass
        except Exception:
            pass

    # Serve saved telemetry plots / CSVs
    app.mount("/captures", StaticFiles(directory=str(CAPTURES_DIR)), name="captures")

    # Serve built offline Vite + Monaco frontend
    if UI_DIST_DIR.exists():
        assets_sub = UI_DIST_DIR / "assets"
        if assets_sub.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_sub)), name="ui_assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str) -> Any:
            if full_path.startswith(("api/", "mcp", "ws/", "captures/", "docs", "openapi.json")):
                raise HTTPException(status_code=404)
            target = (UI_DIST_DIR / full_path).resolve()
            if full_path and target.exists() and target.is_file() and str(target).startswith(str(UI_DIST_DIR.resolve())):
                return FileResponse(str(target))
            idx = UI_DIST_DIR / "index.html"
            if idx.exists():
                return FileResponse(str(idx))
            return JSONResponse({"ok": False, "error": "UI dist not built"})

    return app, c
