"""Backwards-compatible facade for app.ide."""
from app.ide import (
    SKIP_DIRS,
    TEXT_EXTENSIONS,
    CodeIdeEngine,
    StagedPatch,
    detect_encoding_and_decode,
    extract_c_symbols,
)

__all__ = [
    "CodeIdeEngine",
    "SKIP_DIRS",
    "StagedPatch",
    "TEXT_EXTENSIONS",
    "detect_encoding_and_decode",
    "extract_c_symbols",
]
