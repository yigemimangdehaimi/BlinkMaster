"""IDE encoding detection (GBK/UTF-8 lossless) and tree-sitter C/C++ symbol extraction."""
from __future__ import annotations

import re
from typing import Any

from charset_normalizer import from_bytes
from tree_sitter import Language, Parser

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
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig", raw.decode("utf-8-sig")
    try:
        return "utf-8", raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    try:
        return "gbk", raw.decode("gbk")
    except UnicodeDecodeError:
        pass
    best = from_bytes(raw).best()
    if best is not None:
        enc = best.encoding or "utf-8"
        if enc.lower() in {"cp936", "gb2312", "gb18030", "gbk"}:
            enc = "gbk"
        return enc, str(best)
    return "latin-1", raw.decode("latin-1", errors="replace")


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


def extract_c_symbols(code: str, ext: str) -> list[dict[str, Any]]:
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
        if node.type in ("identifier", "type_identifier"):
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
    seen = set()
    uniq = []
    for s in symbols:
        key = (s["name"], s["line"])
        if key not in seen:
            seen.add(key)
            uniq.append(s)
    return sorted(uniq, key=lambda x: x["line"])
