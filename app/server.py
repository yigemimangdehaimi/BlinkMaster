"""FastAPI + WebSocket + OpenAPI 3.1 + MCP HTTP server factory for BlinkMaster."""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core_container import BlinkMasterCore
from app.paths import CAPTURES_DIR, UI_DIST_DIR
from app.routers import register_routers

__all__ = ["BlinkMasterCore", "create_app"]


def create_app(core: BlinkMasterCore | None = None) -> tuple[FastAPI, BlinkMasterCore]:
    c = core or BlinkMasterCore()
    app = FastAPI(
        title="点灯大师 (BlinkMaster) AI IDE & Telemetry API",
        version="1.0.0",
        description="面向内置 AI 战队与外部 MCP/REST 客户端的嵌入式数据抓取、量化分析、代码编辑与硬件仿真开放接口。",
    )
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
    register_routers(app, c)

    app.mount("/captures", StaticFiles(directory=str(CAPTURES_DIR)), name="captures")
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
            return FileResponse(str(idx)) if idx.exists() else JSONResponse({"ok": False, "error": "UI dist not built"})

    return app, c
