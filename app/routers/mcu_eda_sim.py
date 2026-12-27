"""MCU build/flash/debug, SPICE/stackup simulation, external EDA bridges & M3 BOM routes."""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from app.arch import refine_spec, refresh_bom_live, search_lcsc_live
from app.core_container import BlinkMasterCore
from app.sim_eda import JLC_STACKUPS, calc_jlc_stackup_impedance, run_spice_transient


def create_mcu_eda_sim_router(c: BlinkMasterCore) -> APIRouter:
    router = APIRouter()

    @router.get("/api/v1/mcu/probes")
    def mcu_probes() -> dict[str, Any]:
        return c.mcu.list_debug_probes()

    @router.post("/api/v1/mcu/build")
    def mcu_build() -> dict[str, Any]:
        return c.tools.call_tool("mcu_build_or_decode_fault", {"action": "build"})

    @router.post("/api/v1/mcu/flash")
    def mcu_flash() -> dict[str, Any]:
        return c.mcu.flash_firmware(c.ide.get_snapshot()["mcu_name"])

    @router.post("/api/v1/mcu/live_watch")
    async def mcu_live_watch(req: Request) -> dict[str, Any]:
        body = await req.json() if (await req.body()) else {}
        return c.tools.call_tool("mcu_live_watch", body, source="rest")

    @router.post("/api/v1/mcu/svd")
    async def mcu_svd(req: Request) -> dict[str, Any]:
        body = await req.json() if (await req.body()) else {}
        return c.tools.call_tool("mcu_inspect_svd", body, source="rest")

    @router.post("/api/v1/mcu/decode_fault")
    async def mcu_decode_fault(req: Request) -> dict[str, Any]:
        body = await req.json() if (await req.body()) else {}
        body["action"] = "decode_fault"
        return c.tools.call_tool("mcu_build_or_decode_fault", body)

    @router.get("/api/v1/sim/stackups")
    def get_stackups() -> dict[str, Any]:
        return {"ok": True, "stackups": JLC_STACKUPS}

    @router.post("/api/v1/sim/spice")
    async def api_spice(req: Request) -> dict[str, Any]:
        b = await req.json()
        return await asyncio.to_thread(run_spice_transient, circuit=str(b.get("circuit", "rc_step")), r_ohm=float(b.get("r_ohm", 1000.0)), c_uf=float(b.get("c_uf", 1.0)), l_uh=float(b.get("l_uh", 10.0)))

    @router.post("/api/v1/sim/spice_sweep")
    async def api_spice_sweep(req: Request) -> dict[str, Any]:
        b = await req.json()
        return await asyncio.to_thread(c.tools.call_tool, "sim_run_spice_sweep", b, "rest")

    @router.get("/api/v1/eda/status")
    def api_eda_status() -> dict[str, Any]:
        return c.eda_bridge.status()

    @router.get("/api/v1/eda/jlceda/eext")
    def api_download_eext() -> FileResponse:
        info = c.eda_bridge.package_jlceda_eext()
        return FileResponse(info["path"], filename=info["filename"], media_type="application/octet-stream")

    @router.post("/api/v1/eda/bridge")
    async def api_eda_bridge(req: Request) -> dict[str, Any]:
        b = await req.json()
        return await asyncio.to_thread(c.tools.call_tool, "eda_external_bridge", b, "rest")

    @router.websocket("/ws/eda/jlceda")
    async def ws_eda_jlceda(ws: WebSocket) -> None:
        await ws.accept()
        loop = asyncio.get_running_loop()
        c.eda_bridge.attach_jlceda_ws(ws, loop)
        try:
            while True:
                msg = await ws.receive_json()
                if isinstance(msg, dict):
                    c.eda_bridge.on_jlceda_message(msg)
        except (WebSocketDisconnect, Exception):
            pass
        finally:
            c.eda_bridge.detach_jlceda_ws(ws)

    @router.post("/api/v1/sim/stackup")
    async def api_stackup(req: Request) -> dict[str, Any]:
        b = await req.json()
        return calc_jlc_stackup_impedance(stackup_id=str(b.get("stackup_id", "JLC04161H-7628")), width_mm=float(b.get("width_mm", 0.35)), gap_mm=float(b.get("gap_mm", 0.20)), current_a=float(b.get("current_a", 1.0)))

    @router.post("/api/v1/eda/audit")
    def api_eda_audit() -> dict[str, Any]:
        return c.tools.call_tool("eda_audit_ioc_netlist", {})

    @router.get("/api/v1/arch/catalog")
    async def arch_catalog(q: str = "", category: str | None = None, basic_only: bool = False, live: bool = False) -> dict[str, Any]:
        if live:
            res = await asyncio.to_thread(
                search_lcsc_live,
                query=q,
                category=category or "",
                library_type="basic" if basic_only else "all",
                in_stock_only=False,
                eda_bridge=c.eda_bridge,
            )
            res["categories"] = c.advisor.category_labels()
            return res
        items = c.advisor.search_catalog(query=q, category=category, basic_only=basic_only)
        return {"ok": True, "online": False, "source_used": "baseline_catalog", "count": len(items), "categories": c.advisor.category_labels(), "items": items}

    @router.post("/api/v1/arch/lcsc/search")
    async def arch_lcsc_search(req: Request) -> dict[str, Any]:
        b = await req.json()
        return await asyncio.to_thread(
            search_lcsc_live,
            query=str(b.get("query", "")),
            library_type=str(b.get("library_type", "all")),
            package=str(b.get("package", "")),
            brand=str(b.get("brand", "")),
            category=str(b.get("category", "")),
            in_stock_only=bool(b.get("in_stock_only", True)),
            min_stock=int(b.get("min_stock", 0) or 0),
            smt_only=bool(b.get("smt_only", False)),
            sort_by=str(b.get("sort_by", "relevance")),
            page=int(b.get("page", 1) or 1),
            page_size=int(b.get("page_size", 24) or 24),
            source=str(b.get("source", "auto")),
            eda_bridge=c.eda_bridge,
            offline_only=bool(b.get("offline_only", False)),
        )

    @router.post("/api/v1/arch/bom/refresh_live")
    async def arch_bom_refresh_live(req: Request) -> dict[str, Any]:
        b = await req.json()
        spec = b.get("spec")
        if not isinstance(spec, dict) or not spec.get("bom_slots"):
            return {"ok": False, "error": "缺少有效 bom_slots"}
        live_res = await asyncio.to_thread(refresh_bom_live, spec.get("bom_slots", []), bool(b.get("offline_only", False)))
        updated = dict(spec)
        updated["bom_slots"] = live_res["bom_slots"]
        updated["stock_alerts"] = live_res["stock_alerts"]
        updated["live_enriched"] = live_res["online"]
        recalc = c.advisor.recalculate_spec(updated)
        return {
            "ok": True,
            "online": live_res["online"],
            "refreshed_count": live_res["refreshed_count"],
            "total_unique": live_res["total_unique"],
            "stock_alerts": live_res["stock_alerts"],
            "spec": recalc,
        }

    @router.post("/api/v1/arch/decompose")
    async def arch_decompose(req: Request) -> dict[str, Any]:
        b = await req.json()
        return c.tools.call_tool("arch_decompose_and_select_bom", {"requirement": str(b.get("requirement", "")), **(b.get("constraints") or {})}, source="wizard")

    @router.post("/api/v1/arch/refine")
    async def arch_refine(req: Request) -> dict[str, Any]:
        b = await req.json()
        spec = b.get("spec")
        if not isinstance(spec, dict) or not spec.get("bom_slots"):
            spec = c.advisor.active_spec or c.advisor.decompose_requirement(str(b.get("instruction", "")))
        instruction = str(b.get("instruction", "")).strip()
        use_llm = bool(b.get("use_llm", True))
        return await asyncio.to_thread(refine_spec, c.advisor, spec, instruction, c.squad, use_llm)

    @router.post("/api/v1/arch/validate")
    async def arch_validate(req: Request) -> dict[str, Any]:
        b = await req.json()
        spec = b.get("spec")
        if not isinstance(spec, dict):
            return {"ok": False, "error": "缺少有效 spec 对象"}
        recalc = c.advisor.recalculate_spec(spec, selected_overrides=b.get("selected_overrides") or {})
        return {"ok": True, "spec": recalc, "pin_audit": recalc["pin_audit"], "summary": recalc["summary"]}

    @router.post("/api/v1/arch/commit")
    async def arch_commit(req: Request) -> dict[str, Any]:
        b = await req.json()
        return c.tools.call_tool("arch_commit_hardware_spec", {"spec": b.get("spec"), "requirement": b.get("requirement", ""), "selected_overrides": b.get("selected_overrides") or {}}, source="wizard")

    return router
