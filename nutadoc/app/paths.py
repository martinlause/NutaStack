"""Resolves NutaDoc's own bundled data files (templates, static assets, the
Textbaustein library) -- Phase 8 (see docs/phasenplan.md). Works both in normal
execution (`Path(__file__).parent`) and inside a PyInstaller-frozen single-file
binary, where bundled data lives under `sys._MEIPASS`'s extracted temp directory
instead of next to the source file.
"""

from __future__ import annotations

import sys
from pathlib import Path


def app_dir() -> Path:
    """The `app/` package directory -- source tree in normal execution, or the
    equivalent extracted path inside a frozen binary (see build/nutadoc.spec,
    which bundles templates/static/textblocks under this same "app/..." layout)."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "app"  # type: ignore[attr-defined]
    return Path(__file__).parent
