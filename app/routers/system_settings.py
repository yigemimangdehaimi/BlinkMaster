"""System health, environment doctor, and unified VS Code settings routes."""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.core_container import BlinkMasterCore


def create_system_settings_router(c: BlinkMasterCore) -> APIRouter:
    router = APIRouter()

    @router.get("/api/v1/health")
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

    @router.get("/api/v1/env")
    def get_env(force: bool = False) -> dict[str, Any]:
        return c.env.scan(force=force)

    @router.get("/api/v1/settings")
    def get_unified_settings() -> dict[str, Any]:
        return c.settings_payload()

    @router.post("/api/v1/settings")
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

    @router.post("/api/v1/settings/ai/test_connection")
    async def test_ai_connection(req: Request) -> dict[str, Any]:
        body = await req.json() if (await req.body()) else {}
        return await asyncio.to_thread(
            c.squad.test_relay_connection,
            body.get("base_url"),
            body.get("api_key"),
            body.get("role_id"),
        )

    @router.post("/api/v1/settings/skills")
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

    return router
