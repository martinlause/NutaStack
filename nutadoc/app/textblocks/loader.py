"""Loads the Textbaustein-Bibliothek -- reusable standard blocks (Vorwort,
Betriebshinweise, Ansprechpartner) as YAML files (see docs/phasenplan.md Phase 5).
A colleague adds a new standard block by dropping a YAML file into a library
directory, never by touching Python code ("ohne das Tool anzufassen").

Placeholders inside `content_markdown` (`{{cluster_name}}` etc.) are NOT resolved
here -- a library entry is a template, resolution happens per-snapshot at render
time (see app/textblocks/placeholders.py).
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel

from app.paths import app_dir

# Phase 8: resolved via app_dir() rather than Path(__file__).parent so this still
# finds the bundled library YAML files inside a frozen PyInstaller binary.
DEFAULT_LIBRARY_DIR = app_dir() / "textblocks" / "library"


class TextBlockTemplate(BaseModel):
    """One reusable block from the library -- same shape as
    app.models.snapshot.FreeTextBlock minus `visible`, which is per-snapshot
    instance state, not a property of the template itself."""

    id: str
    chapter: str
    title: str | None = None
    content_markdown: str = ""
    order: int = 0


class TextBlockLibraryError(ValueError):
    """A library YAML file is missing, malformed, or fails schema validation."""


def load_library(directory: Path = DEFAULT_LIBRARY_DIR) -> list[TextBlockTemplate]:
    """Load every `*.yaml`/`*.yml` file in `directory` as one TextBlockTemplate
    each, sorted by `order`. A missing directory yields an empty list (nothing
    required to exist for the tool to function -- an empty library is valid)."""
    if not directory.is_dir():
        return []

    templates: list[TextBlockTemplate] = []
    for path in sorted(directory.glob("*.y*ml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise TextBlockLibraryError(
                f"Textbaustein-Datei {path.name} ist kein YAML-Objekt (Mapping)."
            )
        try:
            templates.append(TextBlockTemplate.model_validate(raw))
        except Exception as exc:  # noqa: BLE001 -- re-raised with the offending file named
            raise TextBlockLibraryError(
                f"Textbaustein-Datei {path.name} ist ungültig: {exc}"
            ) from exc

    return sorted(templates, key=lambda t: t.order)
