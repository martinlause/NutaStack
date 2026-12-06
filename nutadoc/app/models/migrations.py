"""Snapshot schema versioning and migration path (see docs/phasenplan.md Phase 2:
"Serialisierung nach JSON und wieder zurück, inkl. Migrationspfad bei
Schema-Änderungen.").

A migration is a plain function taking the raw dict at version N and returning it
at version N+1, registered in MIGRATIONS under its FROM version. load_snapshot()
walks a raw dict up to CURRENT_SCHEMA_VERSION before validating it, so a snapshot
file written by an older NutaDoc version still loads correctly.

There is nothing to migrate yet -- only schema_version 1 exists, so MIGRATIONS is
empty until a real breaking change adds its first entry. The walking logic itself
is proven correct now, against a synthetic migration, in
tests/models/test_migrations.py, rather than waiting until it's needed for real.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.models.snapshot import CURRENT_SCHEMA_VERSION, Snapshot

Migration = Callable[[dict[str, Any]], dict[str, Any]]

# Keyed by the version a migration upgrades FROM (e.g. {1: migrate_1_to_2}).
MIGRATIONS: dict[int, Migration] = {}


class SnapshotVersionError(ValueError):
    """Raised when a snapshot's schema_version can't be reconciled with
    CURRENT_SCHEMA_VERSION -- either it's newer than this NutaDoc build understands,
    missing, or there's a gap in the migration chain."""


def migrate_to_current(data: dict[str, Any]) -> dict[str, Any]:
    """Apply registered migrations in order until `data` is at
    CURRENT_SCHEMA_VERSION. Returns a new dict; never mutates the input."""
    data = dict(data)
    version = data.get("schema_version")
    if not isinstance(version, int):
        raise SnapshotVersionError(f"Snapshot hat keine gültige schema_version: {version!r}")
    if version > CURRENT_SCHEMA_VERSION:
        raise SnapshotVersionError(
            f"Snapshot-Version {version} ist neuer als die unterstützte Version "
            f"{CURRENT_SCHEMA_VERSION} -- NutaDoc aktualisieren."
        )
    while version < CURRENT_SCHEMA_VERSION:
        migration = MIGRATIONS.get(version)
        if migration is None:
            raise SnapshotVersionError(
                f"Keine Migration von schema_version {version} nach {version + 1} registriert."
            )
        data = migration(data)
        new_version = data.get("schema_version")
        if not isinstance(new_version, int) or new_version <= version:
            raise SnapshotVersionError(
                f"Migration von schema_version {version} hat schema_version nicht "
                "korrekt erhöht."
            )
        version = new_version
    return data


def load_snapshot(data: dict[str, Any]) -> Snapshot:
    """Validate a raw dict (e.g. json.load() of a .snapshot.json file) into a
    Snapshot, migrating it up to CURRENT_SCHEMA_VERSION first if needed."""
    return Snapshot.model_validate(migrate_to_current(data))


def dump_snapshot(snapshot: Snapshot) -> dict[str, Any]:
    """The inverse of load_snapshot() -- a JSON-safe dict (datetimes/dates as ISO
    strings), always at CURRENT_SCHEMA_VERSION."""
    return snapshot.model_dump(mode="json")
