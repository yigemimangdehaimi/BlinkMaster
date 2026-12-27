"""IDE workspace, files, search, terminal, staged patches & snapshot routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.core_container import BlinkMasterCore


def create_ide_router(c: BlinkMasterCore) -> APIRouter:
    router = APIRouter()

    @router.get("/api/v1/ide/workspace")
    def get_workspace(path: str | None = None) -> dict[str, Any]:
        try:
            return c.ide.open_workspace(path)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @router.get("/api/v1/ide/file")
    def read_file(path: str) -> dict[str, Any]:
        try:
            return c.ide.read_file(path)
        except Exception as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @router.post("/api/v1/ide/file")
    async def save_file(req: Request) -> dict[str, Any]:
        body = await req.json()
        try:
            return c.ide.save_file(body["path"], body["content"], body.get("encoding"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @router.get("/api/v1/ide/search")
    def search_code(q: str, regex: bool = False) -> dict[str, Any]:
        return {"ok": True, "hits": c.ide.search(q, is_regex=regex)}

    @router.get("/api/v1/ide/files")
    def list_files() -> dict[str, Any]:
        return {"ok": True, "files": c.ide.list_all_files()}

    @router.get("/api/v1/ide/workspaces")
    def list_workspaces() -> dict[str, Any]:
        return {"ok": True, **c.ide.discover_workspaces()}

    @router.post("/api/v1/ide/open_folder")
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
                    picked = wins[0].create_file_dialog(webview.FOLDER_DIALOG, directory=str(c.ide.workspace_root))
                    if picked and len(picked) > 0:
                        return {"ok": True, "workspace": c.ide.open_workspace(str(picked[0]))}
                    return {"ok": False, "cancelled": True}
            except Exception:
                pass
        return {"ok": False, "needs_path_modal": True, **c.ide.discover_workspaces()}

    @router.post("/api/v1/ide/terminal/exec")
    async def ide_terminal_exec(req: Request) -> dict[str, Any]:
        body = await req.json()
        return c.ide.run_terminal_command(str(body.get("cmd", "")))

    @router.get("/api/v1/ide/patches")
    def list_patches() -> dict[str, Any]:
        return {"ok": True, "patches": c.ide.list_patches()}

    @router.post("/api/v1/ide/patches/accept_all")
    def accept_all_patches() -> dict[str, Any]:
        return c.ide.accept_all_patches()

    @router.post("/api/v1/ide/patches/reject_all")
    def reject_all_patches() -> dict[str, Any]:
        return c.ide.reject_all_patches()

    @router.post("/api/v1/ide/patches/{patch_id}/accept")
    def accept_patch(patch_id: str) -> dict[str, Any]:
        try:
            return c.ide.accept_patch(patch_id)
        except Exception as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @router.post("/api/v1/ide/patches/{patch_id}/reject")
    def reject_patch(patch_id: str) -> dict[str, Any]:
        try:
            return c.ide.reject_patch(patch_id)
        except Exception as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @router.get("/api/v1/ide/snapshots")
    def list_snapshots(rel_path: str | None = None) -> dict[str, Any]:
        return {"ok": True, "snapshots": c.ide.list_snapshots(rel_path)}

    @router.post("/api/v1/ide/snapshots/restore")
    async def restore_snapshot(req: Request) -> dict[str, Any]:
        body = await req.json()
        try:
            return c.ide.restore_snapshot(str(body["snapshot_id"]), str(body["rel_path"]))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    return router
