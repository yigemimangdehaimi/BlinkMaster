"""AI staged Diff patches and timestamped .bak snapshot rollback manager."""
from __future__ import annotations

import difflib
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from app.ide.encoding_and_ast import detect_encoding_and_decode
from app.paths import SNAPSHOTS_DIR


@dataclass
class StagedPatch:
    patch_id: str
    rel_path: str
    abs_path: str
    title: str
    summary: str
    encoding: str
    original_content: str
    proposed_content: str
    unified_diff: str
    status: str = "pending"
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "patch_id": self.patch_id,
            "rel_path": self.rel_path,
            "title": self.title,
            "summary": self.summary,
            "encoding": self.encoding,
            "original_content": self.original_content,
            "proposed_content": self.proposed_content,
            "unified_diff": self.unified_diff,
            "status": self.status,
            "created_at": self.created_at,
        }


class PatchSnapshotManager:
    def __init__(
        self,
        get_root: Callable[[], Path],
        safe_resolve: Callable[[str], Path],
        read_file: Callable[[str], dict[str, Any]],
        save_file: Callable[[str, str, str | None], dict[str, Any]],
    ) -> None:
        self._get_root = get_root
        self._safe_resolve = safe_resolve
        self._read_file = read_file
        self._save_file = save_file
        self._patches: dict[str, StagedPatch] = {}

    def stage_patch(self, rel_path: str, proposed_content: str, title: str, summary: str) -> dict[str, Any]:
        abs_p = self._safe_resolve(rel_path)
        norm_rel = str(abs_p.relative_to(self._get_root())).replace("\\", "/")
        if abs_p.exists() and abs_p.is_file():
            info = self._read_file(norm_rel)
            orig = info["content"]
            enc = info["encoding"]
        else:
            orig = ""
            enc = "utf-8"
        diff_lines = difflib.unified_diff(
            orig.splitlines(keepends=True),
            proposed_content.splitlines(keepends=True),
            fromfile=f"a/{norm_rel}",
            tofile=f"b/{norm_rel}",
        )
        pid = uuid.uuid4().hex[:8]
        patch = StagedPatch(
            patch_id=pid,
            rel_path=norm_rel,
            abs_path=str(abs_p),
            title=title,
            summary=summary,
            encoding=enc,
            original_content=orig,
            proposed_content=proposed_content,
            unified_diff="".join(diff_lines),
        )
        self._patches[pid] = patch
        return patch.to_dict()

    def list_patches(self) -> list[dict[str, Any]]:
        return [p.to_dict() for p in sorted(self._patches.values(), key=lambda x: x.created_at, reverse=True)]

    def accept_patch(self, patch_id: str) -> dict[str, Any]:
        patch = self._patches.get(patch_id)
        if not patch:
            raise KeyError(f"Patch not found: {patch_id}")
        res = self._save_file(patch.rel_path, patch.proposed_content, patch.encoding)
        patch.status = "accepted"
        return {"ok": True, "patch_id": patch_id, "saved": res}

    def reject_patch(self, patch_id: str) -> dict[str, Any]:
        patch = self._patches.get(patch_id)
        if not patch:
            raise KeyError(f"Patch not found: {patch_id}")
        patch.status = "rejected"
        return {"ok": True, "patch_id": patch_id}

    def accept_all_patches(self) -> dict[str, Any]:
        accepted = [self.accept_patch(p.patch_id) for p in list(self._patches.values()) if p.status == "pending"]
        return {"ok": True, "count": len(accepted), "accepted": accepted}

    def reject_all_patches(self) -> dict[str, Any]:
        rejected: list[str] = []
        for p in list(self._patches.values()):
            if p.status == "pending":
                p.status = "rejected"
                rejected.append(p.patch_id)
        return {"ok": True, "count": len(rejected), "rejected": rejected}

    def list_snapshots(self, rel_path: str | None = None) -> list[dict[str, Any]]:
        if not SNAPSHOTS_DIR.exists():
            return []
        target_name = Path(rel_path).name if rel_path else None
        items: list[dict[str, Any]] = []
        for f in SNAPSHOTS_DIR.glob("*.bak"):
            parts = f.name[:-4].split("_", 1)
            if len(parts) != 2 or not parts[0].isdigit():
                continue
            created_ms = int(parts[0])
            fname = parts[1]
            if target_name and fname != target_name:
                continue
            try:
                sz = f.stat().st_size
            except OSError:
                continue
            items.append({"snapshot_id": f.name, "file_name": fname, "size": sz, "created_ms": created_ms})
        items.sort(key=lambda x: x["created_ms"], reverse=True)
        return items[:30]

    def restore_snapshot(self, snapshot_id: str, rel_path: str) -> dict[str, Any]:
        if not snapshot_id or Path(snapshot_id).name != snapshot_id or "/" in snapshot_id or "\\" in snapshot_id:
            raise ValueError(f"Invalid snapshot_id: {snapshot_id}")
        snap_path = (SNAPSHOTS_DIR / snapshot_id).resolve()
        if not str(snap_path).lower().startswith(str(SNAPSHOTS_DIR.resolve()).lower()) or not snap_path.is_file():
            raise FileNotFoundError(f"Snapshot not found: {snapshot_id}")
        raw = snap_path.read_bytes()
        enc, _text = detect_encoding_and_decode(raw)
        dest = self._safe_resolve(rel_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        info = self._read_file(rel_path)
        info["ok"] = True
        info["restored_from"] = snapshot_id
        info["restored_encoding"] = enc
        return info
