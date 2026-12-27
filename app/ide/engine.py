"""VS Code + Keil dual-mode workspace engine (uvprojx, GBK lossless, search, terminal)."""
from __future__ import annotations

import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from app.ide.encoding_and_ast import (
    SKIP_DIRS,
    TEXT_EXTENSIONS,
    detect_encoding_and_decode,
    extract_c_symbols,
)
from app.ide.patches_and_snapshots import PatchSnapshotManager
from app.paths import CONFIG_DIR, DEMO_PROJECT_DIR, SNAPSHOTS_DIR

IDE_STATE_FILE = CONFIG_DIR / "ide_workspaces.json"


class CodeIdeEngine:
    def __init__(self, initial_workspace: Path | None = None) -> None:
        self.workspace_root: Path = (initial_workspace or DEMO_PROJECT_DIR).resolve()
        self.active_file: str | None = None
        self.active_selection: str = ""
        self.diagnostics: list[dict[str, Any]] = []
        self.hardfault_marker: dict[str, Any] | None = None
        self.create_backup_snapshots: bool = True
        self.default_encoding: str = "auto"
        self.recent_workspaces: list[str] = self._load_recent_workspaces()
        self._patch_mgr = PatchSnapshotManager(
            get_root=lambda: self.workspace_root,
            safe_resolve=self._safe_resolve,
            read_file=self.read_file,
            save_file=self.save_file,
        )

    def _load_recent_workspaces(self) -> list[str]:
        items: list[str] = []
        if IDE_STATE_FILE.exists():
            try:
                loaded = json.loads(IDE_STATE_FILE.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get("recent"), list):
                    items.extend(str(p) for p in loaded["recent"] if p)
            except Exception:
                pass
        demo_s = str(DEMO_PROJECT_DIR.resolve())
        if demo_s not in items:
            items.append(demo_s)
        st_ws = Path(r"D:\STM32IDE_workspace")
        try:
            if st_ws.exists() and st_ws.is_dir():
                for child in sorted(st_ws.iterdir()):
                    if child.is_dir() and not child.name.startswith("."):
                        cs = str(child.resolve())
                        if cs not in items:
                            items.append(cs)
        except Exception:
            pass
        return items[:12]

    def _record_recent_workspace(self, root: Path) -> None:
        rs = str(root.resolve())
        self.recent_workspaces = [rs] + [p for p in self.recent_workspaces if p.lower() != rs.lower()]
        self.recent_workspaces = self.recent_workspaces[:12]
        try:
            IDE_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            IDE_STATE_FILE.write_text(json.dumps({"recent": self.recent_workspaces}, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def discover_workspaces(self) -> dict[str, Any]:
        return {"current": str(self.workspace_root), "demo": str(DEMO_PROJECT_DIR.resolve()), "recent": self.recent_workspaces}

    def list_all_files(self, max_files: int = 1000) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for fp in sorted(self.workspace_root.rglob("*"), key=lambda p: str(p).lower()):
            if not fp.is_file():
                continue
            try:
                rel_obj = fp.relative_to(self.workspace_root)
                if any(part in SKIP_DIRS for part in rel_obj.parts[:-1]):
                    continue
                rel = str(rel_obj).replace("\\", "/")
                sz = fp.stat().st_size
            except Exception:
                continue
            out.append({"path": rel, "name": fp.name, "ext": fp.suffix.lower(), "size": sz})
            if len(out) >= max_files:
                break
        return out

    def run_terminal_command(self, cmd: str, timeout_s: int = 25) -> dict[str, Any]:
        clean = (cmd or "").strip()
        if not clean:
            return {"ok": True, "returncode": 0, "cwd": str(self.workspace_root), "output": "", "duration_ms": 0.0}
        t0 = time.perf_counter()
        try:
            proc = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", clean],
                cwd=str(self.workspace_root),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                timeout=timeout_s,
            )
            return {
                "ok": proc.returncode == 0,
                "returncode": proc.returncode,
                "cwd": str(self.workspace_root),
                "output": (proc.stdout or "")[-12000:],
                "duration_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            }
        except subprocess.TimeoutExpired:
            return {"ok": False, "returncode": -1, "cwd": str(self.workspace_root), "output": f"[TIMEOUT] 命令超过 {timeout_s}s 已自动中止", "duration_ms": round((time.perf_counter() - t0) * 1000.0, 1)}
        except Exception as exc:
            return {"ok": False, "returncode": -1, "cwd": str(self.workspace_root), "output": f"[ERROR] {exc}", "duration_ms": round((time.perf_counter() - t0) * 1000.0, 1)}

    def _safe_resolve(self, path_str: str) -> Path:
        p = Path(path_str)
        if not p.is_absolute():
            p = self.workspace_root / p
        rp = p.resolve()
        if not str(rp).lower().startswith(str(self.workspace_root).lower()):
            raise ValueError(f"Path escapes workspace root: {path_str}")
        return rp

    def _build_physical_tree(self, root: Path, max_depth: int = 5, depth: int = 0) -> list[dict[str, Any]]:
        if depth > max_depth or not root.exists():
            return []
        nodes: list[dict[str, Any]] = []
        for entry in sorted(root.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower())):
            if entry.name in SKIP_DIRS:
                continue
            rel = str(entry.relative_to(self.workspace_root)).replace("\\", "/")
            if entry.is_dir():
                nodes.append({"name": entry.name, "path": rel, "type": "dir", "children": self._build_physical_tree(entry, max_depth, depth + 1)})
            else:
                nodes.append({"name": entry.name, "path": rel, "type": "file", "ext": entry.suffix.lower()})
        return nodes

    def _parse_keil_uvprojx(self, uvprojx_path: Path) -> dict[str, Any]:
        tree = ET.parse(uvprojx_path)
        root = tree.getroot()
        target_name = root.findtext(".//Target/TargetName") or uvprojx_path.stem
        device = root.findtext(".//TargetCommonOption/Device") or "STM32"
        groups: list[dict[str, Any]] = []
        base = uvprojx_path.parent
        for grp in root.findall(".//Groups/Group"):
            gname = grp.findtext("GroupName") or "Group"
            children = []
            for f in grp.findall("./Files/File"):
                fpath_raw = (f.findtext("FilePath") or "").replace("\\", "/")
                fname = f.findtext("FileName") or Path(fpath_raw).name
                abs_f = (base / fpath_raw).resolve()
                try:
                    rel = str(abs_f.relative_to(self.workspace_root)).replace("\\", "/")
                except ValueError:
                    rel = fpath_raw
                children.append({"name": fname, "path": rel, "type": "file", "ext": Path(fname).suffix.lower(), "exists": abs_f.exists()})
            groups.append({"name": gname, "path": f"__group__/{gname}", "type": "dir", "children": children})
        return {"target_name": target_name, "device": device, "source": uvprojx_path.name, "groups": groups}

    def _synthesize_keil_groups(self) -> dict[str, Any]:
        buckets: dict[str, list[dict[str, Any]]] = {"Application/User": [], "Control/Algorithm": [], "Drivers/BSP": [], "Hardware/Config": []}
        for fp in self.workspace_root.rglob("*"):
            if not fp.is_file():
                continue
            rel_obj = fp.relative_to(self.workspace_root)
            if any(part in SKIP_DIRS for part in rel_obj.parts[:-1]):
                continue
            rel = str(rel_obj).replace("\\", "/")
            item = {"name": fp.name, "path": rel, "type": "file", "ext": fp.suffix.lower(), "exists": True}
            low = rel.lower()
            if "pid" in low or "control" in low or "foc" in low:
                buckets["Control/Algorithm"].append(item)
            elif "driver" in low or "hal" in low or "bsp" in low:
                buckets["Drivers/BSP"].append(item)
            elif fp.suffix.lower() in {".ioc", ".net", ".uvprojx", ".ld", ".sct"}:
                buckets["Hardware/Config"].append(item)
            else:
                buckets["Application/User"].append(item)
        groups = [{"name": k, "path": f"__group__/{k}", "type": "dir", "children": v} for k, v in buckets.items() if v]
        return {"target_name": self.workspace_root.name, "device": "Auto-Detected", "source": "synthesized", "groups": groups}

    def open_workspace(self, path_str: str | None = None) -> dict[str, Any]:
        if path_str:
            p = Path(path_str).resolve()
            if not p.exists():
                raise FileNotFoundError(f"Workspace path not found: {path_str}")
            self.workspace_root = p if p.is_dir() else p.parent
        self._record_recent_workspace(self.workspace_root)
        uv_files = list(self.workspace_root.glob("*.uvprojx")) or list(self.workspace_root.rglob("*.uvprojx"))
        if uv_files:
            try:
                keil_info = self._parse_keil_uvprojx(uv_files[0])
            except Exception:
                keil_info = self._synthesize_keil_groups()
        else:
            keil_info = self._synthesize_keil_groups()
        ioc_files = list(self.workspace_root.rglob("*.ioc"))
        mcu_name = keil_info.get("device", "STM32")
        if ioc_files:
            m = re.search(r"Mcu\.Name=(.+)", ioc_files[0].read_text(encoding="utf-8", errors="ignore"))
            if m:
                mcu_name = m.group(1).strip()
        return {
            "root": str(self.workspace_root),
            "name": self.workspace_root.name,
            "mcu_name": mcu_name,
            "target_name": keil_info["target_name"],
            "keil_source": keil_info["source"],
            "physical_tree": self._build_physical_tree(self.workspace_root),
            "keil_tree": keil_info["groups"],
            "patches": self.list_patches(),
            "diagnostics": self.diagnostics,
            "hardfault_marker": self.hardfault_marker,
        }

    def read_file(self, rel_or_abs: str) -> dict[str, Any]:
        fp = self._safe_resolve(rel_or_abs)
        if not fp.exists() or not fp.is_file():
            raise FileNotFoundError(f"File not found: {rel_or_abs}")
        raw = fp.read_bytes()
        enc, text = detect_encoding_and_decode(raw)
        rel = str(fp.relative_to(self.workspace_root)).replace("\\", "/")
        self.active_file = rel
        ext = fp.suffix.lower()
        symbols = extract_c_symbols(text, ext) if ext in {".c", ".h", ".cpp", ".hpp", ".cc"} else []
        lang = {".c": "c", ".h": "c", ".cpp": "cpp", ".hpp": "cpp", ".cc": "cpp", ".py": "python", ".json": "json", ".md": "markdown", ".uvprojx": "xml", ".ioc": "ini", ".net": "lisp", ".yaml": "yaml", ".yml": "yaml", ".pas": "pascal", ".s": "asm", ".asm": "asm", ".ld": "ini"}.get(ext, "plaintext")
        return {"path": rel, "name": fp.name, "encoding": enc, "language": lang, "content": text, "line_count": len(text.splitlines()), "byte_size": len(raw), "symbols": symbols}

    def save_file(self, rel_or_abs: str, content: str, encoding: str | None = None) -> dict[str, Any]:
        fp = self._safe_resolve(rel_or_abs)
        if fp.exists():
            raw_old = fp.read_bytes()
            if self.create_backup_snapshots:
                (SNAPSHOTS_DIR / f"{int(time.time() * 1000)}_{fp.name}.bak").write_bytes(raw_old)
            if not encoding:
                encoding, _ = detect_encoding_and_decode(raw_old)
        elif not encoding and self.default_encoding in {"utf-8", "gbk"}:
            encoding = self.default_encoding
        enc = (encoding or "utf-8").lower()
        if enc in {"gb2312", "cp936"}:
            enc = "gbk"
        raw = content.encode(enc, errors="replace")
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_bytes(raw)
        rel = str(fp.relative_to(self.workspace_root)).replace("\\", "/")
        ext = fp.suffix.lower()
        symbols = extract_c_symbols(content, ext) if ext in {".c", ".h", ".cpp", ".hpp", ".cc"} else []
        return {"ok": True, "path": rel, "encoding": enc, "byte_size": len(raw), "symbols": symbols}

    def search(self, query: str, is_regex: bool = False, max_hits: int = 80) -> list[dict[str, Any]]:
        if not query:
            return []
        pattern = re.compile(query if is_regex else re.escape(query), re.IGNORECASE)
        hits: list[dict[str, Any]] = []
        for fp in self.workspace_root.rglob("*"):
            if not fp.is_file():
                continue
            rel_obj = fp.relative_to(self.workspace_root)
            if any(part in SKIP_DIRS for part in rel_obj.parts[:-1]) or fp.suffix.lower() not in TEXT_EXTENSIONS:
                continue
            try:
                _, text = detect_encoding_and_decode(fp.read_bytes())
            except Exception:
                continue
            rel = str(rel_obj).replace("\\", "/")
            for ln_no, line in enumerate(text.splitlines(), start=1):
                if pattern.search(line):
                    hits.append({"path": rel, "line": ln_no, "preview": line.strip()[:140]})
                    if len(hits) >= max_hits:
                        return hits
        return hits

    # --- Delegated Patch & Snapshot Operations ---
    def stage_patch(self, rel_path: str, proposed_content: str, title: str, summary: str) -> dict[str, Any]:
        return self._patch_mgr.stage_patch(rel_path, proposed_content, title, summary)

    def list_patches(self) -> list[dict[str, Any]]:
        return self._patch_mgr.list_patches()

    def accept_patch(self, patch_id: str) -> dict[str, Any]:
        return self._patch_mgr.accept_patch(patch_id)

    def reject_patch(self, patch_id: str) -> dict[str, Any]:
        return self._patch_mgr.reject_patch(patch_id)

    def accept_all_patches(self) -> dict[str, Any]:
        return self._patch_mgr.accept_all_patches()

    def reject_all_patches(self) -> dict[str, Any]:
        return self._patch_mgr.reject_all_patches()

    def list_snapshots(self, rel_path: str | None = None) -> list[dict[str, Any]]:
        return self._patch_mgr.list_snapshots(rel_path)

    def restore_snapshot(self, snapshot_id: str, rel_path: str) -> dict[str, Any]:
        return self._patch_mgr.restore_snapshot(snapshot_id, rel_path)

    def get_snapshot(self) -> dict[str, Any]:
        ws = self.open_workspace()
        return {
            "workspace_root": ws["root"],
            "mcu_name": ws["mcu_name"],
            "target_name": ws["target_name"],
            "active_file": self.active_file,
            "diagnostics": self.diagnostics,
            "hardfault_marker": self.hardfault_marker,
            "pending_patches": [p["patch_id"] for p in ws["patches"] if p["status"] == "pending"],
            "files_indexed": sum(len(g["children"]) for g in ws["keil_tree"]),
        }
