"""VS Code + Keil Dual-Mode Code IDE Engine (uvprojx, GBK lossless, tree-sitter-c/cpp, AI Diffs)."""
from __future__ import annotations

import difflib
import re
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from charset_normalizer import from_bytes
from tree_sitter import Language, Parser

from app.paths import DEMO_PROJECT_DIR, SNAPSHOTS_DIR

try:
    import tree_sitter_c
    _C_LANG = Language(tree_sitter_c.language())
except Exception:
    _C_LANG = None

try:
    import tree_sitter_cpp
    _CPP_LANG = Language(tree_sitter_cpp.language())
except Exception:
    _CPP_LANG = None

TEXT_EXTENSIONS = {
    ".c", ".h", ".cpp", ".hpp", ".cc", ".s", ".asm", ".ld", ".sct",
    ".py", ".js", ".ts", ".tsx", ".json", ".yaml", ".yml", ".md",
    ".ioc", ".uvprojx", ".net", ".txt", ".cmake", ".mk", ".ini", ".pas",
}

SKIP_DIRS = {".git", "node_modules", "__pycache__", "dist", "build", ".venv"}


def detect_encoding_and_decode(raw: bytes) -> tuple[str, str]:
    """Accurately decode legacy Keil GBK/GB2312 files vs UTF-8 with zero mojibake."""
    if not raw:
        return "utf-8", ""
    # Fast path for UTF-8 BOM or valid UTF-8
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig", raw.decode("utf-8-sig")
    try:
        text = raw.decode("utf-8")
        return "utf-8", text
    except UnicodeDecodeError:
        pass
    # Check GB18030/GBK explicitly (common in Keil uVision Chinese comments)
    try:
        text = raw.decode("gbk")
        return "gbk", text
    except UnicodeDecodeError:
        pass
    best = from_bytes(raw).best()
    if best is not None:
        enc = best.encoding or "utf-8"
        if enc.lower() in {"cp936", "gb2312", "gb18030", "gbk"}:
            enc = "gbk"
        return enc, str(best)
    return "latin-1", raw.decode("latin-1", errors="replace")


def _extract_c_symbols(code: str, ext: str) -> list[dict[str, Any]]:
    lang = _CPP_LANG if ext in {".cpp", ".hpp", ".cc"} and _CPP_LANG else _C_LANG
    if lang is None:
        return _extract_regex_symbols(code)

    parser = Parser(lang)
    data = code.encode("utf-8", errors="ignore")
    tree = parser.parse(data)
    symbols: list[dict[str, Any]] = []

    def _text(node: Any) -> str:
        return data[node.start_byte:node.end_byte].decode("utf-8", errors="ignore")

    def _find_ident(node: Any) -> str | None:
        if node.type == "identifier" or node.type == "type_identifier":
            return _text(node)
        for ch in node.children:
            res = _find_ident(ch)
            if res:
                return res
        return None

    def _walk(node: Any) -> None:
        t = node.type
        if t == "function_definition":
            decl = node.child_by_field_name("declarator")
            name = _find_ident(decl) if decl else None
            if name:
                kind = "isr" if ("IRQHandler" in name or "Fault_Handler" in name or "SysTick_Handler" in name) else "function"
                symbols.append({"name": name, "kind": kind, "line": node.start_point[0] + 1})
        elif t == "type_definition":
            decl = node.child_by_field_name("declarator")
            name = _find_ident(decl) if decl else None
            if name:
                symbols.append({"name": name, "kind": "struct", "line": node.start_point[0] + 1})
        elif t == "struct_specifier":
            name_node = node.child_by_field_name("name")
            if name_node:
                symbols.append({"name": _text(name_node), "kind": "struct", "line": node.start_point[0] + 1})
        elif t == "preproc_def":
            name_node = node.child_by_field_name("name")
            if name_node:
                symbols.append({"name": _text(name_node), "kind": "macro", "line": node.start_point[0] + 1})
        for ch in node.children:
            _walk(ch)

    _walk(tree.root_node)
    # Deduplicate by (name, line)
    seen = set()
    uniq = []
    for s in symbols:
        key = (s["name"], s["line"])
        if key not in seen:
            seen.add(key)
            uniq.append(s)
    return sorted(uniq, key=lambda x: x["line"])


def _extract_regex_symbols(code: str) -> list[dict[str, Any]]:
    symbols = []
    for idx, line in enumerate(code.splitlines(), start=1):
        m = re.match(r"^\s*(?:static\s+)?[\w\*]+\s+(\w+)\s*\([^;]*\)\s*\{?\s*$", line)
        if m and m.group(1) not in {"if", "for", "while", "switch"}:
            name = m.group(1)
            symbols.append({"name": name, "kind": "isr" if "Handler" in name else "function", "line": idx})
        d = re.match(r"^\s*#define\s+(\w+)", line)
        if d:
            symbols.append({"name": d.group(1), "kind": "macro", "line": idx})
    return symbols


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


class CodeIdeEngine:
    def __init__(self, initial_workspace: Path | None = None) -> None:
        self.workspace_root: Path = (initial_workspace or DEMO_PROJECT_DIR).resolve()
        self.active_file: str | None = None
        self.active_selection: str = ""
        self.diagnostics: list[dict[str, Any]] = []
        self.hardfault_marker: dict[str, Any] | None = None
        self._patches: dict[str, StagedPatch] = {}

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
                nodes.append({
                    "name": entry.name,
                    "path": rel,
                    "type": "dir",
                    "children": self._build_physical_tree(entry, max_depth, depth + 1),
                })
            else:
                nodes.append({
                    "name": entry.name,
                    "path": rel,
                    "type": "file",
                    "ext": entry.suffix.lower(),
                })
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
                children.append({
                    "name": fname,
                    "path": rel,
                    "type": "file",
                    "ext": Path(fname).suffix.lower(),
                    "exists": abs_f.exists(),
                })
            groups.append({"name": gname, "path": f"__group__/{gname}", "type": "dir", "children": children})
        return {"target_name": target_name, "device": device, "source": uvprojx_path.name, "groups": groups}

    def _synthesize_keil_groups(self) -> dict[str, Any]:
        buckets: dict[str, list[dict[str, Any]]] = {
            "Application/User": [],
            "Control/Algorithm": [],
            "Drivers/BSP": [],
            "Hardware/Config": [],
        }
        for fp in self.workspace_root.rglob("*"):
            if not fp.is_file() or any(part in SKIP_DIRS for part in fp.parts):
                continue
            rel = str(fp.relative_to(self.workspace_root)).replace("\\", "/")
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
        groups = [
            {"name": k, "path": f"__group__/{k}", "type": "dir", "children": v}
            for k, v in buckets.items()
            if v
        ]
        return {"target_name": self.workspace_root.name, "device": "Auto-Detected", "source": "synthesized", "groups": groups}

    def open_workspace(self, path_str: str | None = None) -> dict[str, Any]:
        if path_str:
            p = Path(path_str).resolve()
            if not p.exists():
                raise FileNotFoundError(f"Workspace path not found: {path_str}")
            self.workspace_root = p if p.is_dir() else p.parent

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
            text = ioc_files[0].read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"Mcu\.Name=(.+)", text)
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
        symbols = _extract_c_symbols(text, ext) if ext in {".c", ".h", ".cpp", ".hpp", ".cc"} else []
        lang = {
            ".c": "c", ".h": "c", ".cpp": "cpp", ".hpp": "cpp", ".cc": "cpp",
            ".py": "python", ".json": "json", ".md": "markdown", ".uvprojx": "xml",
            ".ioc": "ini", ".net": "lisp", ".yaml": "yaml", ".yml": "yaml",
            ".pas": "pascal", ".s": "asm", ".asm": "asm", ".ld": "ini",
        }.get(ext, "plaintext")
        return {
            "path": rel,
            "name": fp.name,
            "encoding": enc,
            "language": lang,
            "content": text,
            "line_count": len(text.splitlines()),
            "byte_size": len(raw),
            "symbols": symbols,
        }

    def save_file(self, rel_or_abs: str, content: str, encoding: str | None = None) -> dict[str, Any]:
        fp = self._safe_resolve(rel_or_abs)
        if fp.exists():
            # Keep timestamped backup snapshot for rollback safety
            snap = SNAPSHOTS_DIR / f"{int(time.time() * 1000)}_{fp.name}.bak"
            snap.write_bytes(fp.read_bytes())
            if not encoding:
                encoding, _ = detect_encoding_and_decode(fp.read_bytes())
        enc = (encoding or "utf-8").lower()
        if enc in {"gb2312", "cp936"}:
            enc = "gbk"
        raw = content.encode(enc, errors="replace")
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_bytes(raw)
        rel = str(fp.relative_to(self.workspace_root)).replace("\\", "/")
        ext = fp.suffix.lower()
        symbols = _extract_c_symbols(content, ext) if ext in {".c", ".h", ".cpp", ".hpp", ".cc"} else []
        return {"ok": True, "path": rel, "encoding": enc, "byte_size": len(raw), "symbols": symbols}

    def search(self, query: str, is_regex: bool = False, max_hits: int = 80) -> list[dict[str, Any]]:
        if not query:
            return []
        flags = re.IGNORECASE
        pattern = re.compile(query if is_regex else re.escape(query), flags)
        hits: list[dict[str, Any]] = []
        for fp in self.workspace_root.rglob("*"):
            if not fp.is_file() or any(part in SKIP_DIRS for part in fp.parts):
                continue
            if fp.suffix.lower() not in TEXT_EXTENSIONS:
                continue
            try:
                _, text = detect_encoding_and_decode(fp.read_bytes())
            except Exception:
                continue
            rel = str(fp.relative_to(self.workspace_root)).replace("\\", "/")
            for ln_no, line in enumerate(text.splitlines(), start=1):
                if pattern.search(line):
                    hits.append({"path": rel, "line": ln_no, "preview": line.strip()[:140]})
                    if len(hits) >= max_hits:
                        return hits
        return hits

    def stage_patch(self, rel_path: str, proposed_content: str, title: str, summary: str) -> dict[str, Any]:
        info = self.read_file(rel_path)
        orig = info["content"]
        diff_lines = difflib.unified_diff(
            orig.splitlines(keepends=True),
            proposed_content.splitlines(keepends=True),
            fromfile=f"a/{info['path']}",
            tofile=f"b/{info['path']}",
        )
        pid = uuid.uuid4().hex[:8]
        patch = StagedPatch(
            patch_id=pid,
            rel_path=info["path"],
            abs_path=str(self._safe_resolve(info["path"])),
            title=title,
            summary=summary,
            encoding=info["encoding"],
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
        res = self.save_file(patch.rel_path, patch.proposed_content, encoding=patch.encoding)
        patch.status = "accepted"
        return {"ok": True, "patch_id": patch_id, "saved": res}

    def reject_patch(self, patch_id: str) -> dict[str, Any]:
        patch = self._patches.get(patch_id)
        if not patch:
            raise KeyError(f"Patch not found: {patch_id}")
        patch.status = "rejected"
        return {"ok": True, "patch_id": patch_id}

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
            items.append({
                "snapshot_id": f.name,
                "file_name": fname,
                "size": sz,
                "created_ms": created_ms,
            })
        items.sort(key=lambda x: x["created_ms"], reverse=True)
        return items[:30]

    def restore_snapshot(self, snapshot_id: str, rel_path: str) -> dict[str, Any]:
        if not snapshot_id or Path(snapshot_id).name != snapshot_id or "/" in snapshot_id or "\\" in snapshot_id:
            raise ValueError(f"Invalid snapshot_id: {snapshot_id}")
        snap_path = (SNAPSHOTS_DIR / snapshot_id).resolve()
        if not str(snap_path).lower().startswith(str(SNAPSHOTS_DIR.resolve()).lower()) or not snap_path.is_file():
            raise FileNotFoundError(f"Snapshot not found: {snapshot_id}")
        raw = snap_path.read_bytes()
        enc, text = detect_encoding_and_decode(raw)
        dest = self._safe_resolve(rel_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        info = self.read_file(rel_path)
        info["ok"] = True
        info["restored_from"] = snapshot_id
        info["restored_encoding"] = enc
        _ = text
        return info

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
