"""Helpers shared by the vCenter collectors.

Same contract as the Prism collectors (see app/collectors/base.py): a collector never
lets a failing call raise past `collect()`; it turns a `VmwareError` into a
`CollectionError` and keeps whatever else it could read.

ASSUMPTION: REST response shapes below follow the vSphere Automation API reference and
are NOT yet verified against a real vCenter -- see docs/vmware-api-notes.md. Everything
is read with `.get()` so a missing/renamed field degrades to an empty value instead of
crashing a whole collector.
"""

from __future__ import annotations

from typing import Any

from app.collectors.base import Clock
from app.models.snapshot import CollectionError, SourceInfo
from app.vmware.client import VmwareClient
from app.vmware.errors import VmwareError, VmwareNotFoundError


def source(client: VmwareClient, namespace: str, clock: Clock) -> SourceInfo:
    return SourceInfo(
        namespace=namespace,
        api_version="vcenter-rest-" + client.api_style,
        collected_at=clock(),
    )


def error(namespace: str, message: str, clock: Clock) -> CollectionError:
    return CollectionError(
        namespace=namespace, cluster_uuid=None, message=message, occurred_at=clock()
    )


def describe(exc: VmwareError) -> str:
    if isinstance(exc, VmwareNotFoundError):
        return f"auf dieser vCenter-Version nicht verfügbar ({exc})"
    return str(exc)


async def get_list(
    client: VmwareClient,
    namespace: str,
    path: str,
    errors: list[CollectionError],
    clock: Clock,
    *,
    params: dict[str, Any] | None = None,
    quiet: bool = False,
) -> list[Any]:
    """GET a list endpoint; on failure record one CollectionError and return []."""
    try:
        data = await client.get(path, params=params)
    except VmwareError as exc:
        if not quiet:
            errors.append(error(namespace, f"Abruf {path} fehlgeschlagen: {describe(exc)}", clock))
        return []
    return data if isinstance(data, list) else []


def as_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def as_bool(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def sub(raw: Any, key: str) -> dict[str, Any]:
    """raw[key] if it is a JSON object, else {} -- keeps nested reads crash-free."""
    value = raw.get(key) if isinstance(raw, dict) else None
    return value if isinstance(value, dict) else {}
