"""Modular IDE package (encoding/AST, patches/snapshots, workspace engine)."""
from app.ide.encoding_and_ast import SKIP_DIRS, TEXT_EXTENSIONS, detect_encoding_and_decode, extract_c_symbols
from app.ide.engine import CodeIdeEngine
from app.ide.patches_and_snapshots import PatchSnapshotManager, StagedPatch

__all__ = [
    "CodeIdeEngine",
    "PatchSnapshotManager",
    "SKIP_DIRS",
    "StagedPatch",
    "TEXT_EXTENSIONS",
    "detect_encoding_and_decode",
    "extract_c_symbols",
]
