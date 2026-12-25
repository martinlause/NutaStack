from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from nutaflow_desktop.config_store import default_data_dir

SECRET_KEY = re.compile(
    r"(?:password|passwd|secret|api[_-]?key|authorization|session[_-]?token|access[_-]?token)", re.I
)


def sanitize_project(value: Any) -> Any:
    """Return a deep copy without credentials from current or legacy NutaFlow JSON."""
    if isinstance(value, dict):
        return {key: sanitize_project(item) for key, item in value.items() if not SECRET_KEY.search(str(key))}
    if isinstance(value, list):
        return [sanitize_project(item) for item in value]
    return value


def project_progress(data: dict[str, Any]) -> dict[str, int]:
    """Count what a NutaFlow project already holds. The start page derives the next step from it."""

    def mapping(value: Any) -> dict[str, Any]:
        return value if isinstance(value, dict) else {}

    snapshots = [mapping(entry.get("snapshot")) for entry in data.get("environments") or [] if isinstance(entry, dict)]
    snapshots = snapshots or [data]
    products = {name for snapshot in snapshots for name, chosen in mapping(snapshot.get("productsOn")).items() if chosen}
    values = sum(bool(str(value or "").strip()) for snapshot in snapshots for value in mapping(snapshot.get("values")).values())
    rules = data.get("firewallMatrixRows")
    return {"products": len(products), "values": values, "rules": len(rules) if isinstance(rules, list) else 0}


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


class ProjectStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_data_dir() / "projects.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    def _initialize(self) -> None:
        with closing(self.connect()) as connection, connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    data TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_opened_at TEXT NOT NULL
                )
                """
            )
            connection.execute("CREATE INDEX IF NOT EXISTS projects_updated_idx ON projects(updated_at DESC)")

    def list(self) -> list[dict[str, Any]]:
        with closing(self.connect()) as connection, connection:
            rows = connection.execute(
                "SELECT id, name, created_at, updated_at, last_opened_at FROM projects ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def create(self, name: str, data: dict[str, Any]) -> dict[str, Any]:
        project_id = str(uuid.uuid4())
        now = utc_now()
        clean = sanitize_project(data)
        with closing(self.connect()) as connection, connection:
            connection.execute(
                "INSERT INTO projects(id, name, data, created_at, updated_at, last_opened_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    project_id,
                    name.strip() or "Unbenanntes Projekt",
                    json.dumps(clean, ensure_ascii=False),
                    now,
                    now,
                    now,
                ),
            )
        return self.get(project_id)

    def get(self, project_id: str, *, touch: bool = False) -> dict[str, Any]:
        with closing(self.connect()) as connection, connection:
            if touch:
                connection.execute("UPDATE projects SET last_opened_at = ? WHERE id = ?", (utc_now(), project_id))
            row = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if row is None:
            raise KeyError(project_id)
        result = dict(row)
        result["data"] = json.loads(result["data"])
        return result

    def update(self, project_id: str, *, name: str | None = None, data: dict[str, Any] | None = None) -> dict[str, Any]:
        current = self.get(project_id)
        next_name = name.strip() if name is not None and name.strip() else current["name"]
        next_data = sanitize_project(data) if data is not None else current["data"]
        now = utc_now()
        with closing(self.connect()) as connection, connection:
            connection.execute(
                "UPDATE projects SET name = ?, data = ?, updated_at = ? WHERE id = ?",
                (next_name, json.dumps(next_data, ensure_ascii=False), now, project_id),
            )
        return self.get(project_id)

    def duplicate(self, project_id: str) -> dict[str, Any]:
        current = self.get(project_id)
        return self.create(f"{current['name']} (Kopie)", current["data"])

    def delete(self, project_id: str) -> bool:
        with closing(self.connect()) as connection, connection:
            cursor = connection.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        return cursor.rowcount > 0
