"""licensing collector -- Lizenzen (see docs/phasenplan.md Phase 3).

"Reifegrad gegen die eingesetzte pc-Version prüfen. Wenn v4 nicht ausreicht,
dokumentieren was fehlt statt zu improvisieren." -- whether this v4 namespace even
exists/suffices for what colleagues expect is an explicitly open point (see
"Offene Punkte vor Phase 3" in docs/phasenplan.md and docs/prism-v4-api-notes.md).
A missing namespace (404/501) is documented as its own CollectionError rather than
guessed around with a Prism-Element fallback that no real case has justified yet
(see docs/pe-fallbacks.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.models.snapshot import CollectionError, License, SourceInfo
from app.prism.client import PrismClient
from app.prism.errors import PrismError, PrismNotFoundError

_NAMESPACE = "licensing"
_API_VERSION = "v4.0"

_LICENSES_PATH = "/api/licensing/v4.0/config/licenses"


@dataclass
class LicensingResult(CollectorOutcome):
    licenses: list[License] = field(default_factory=list)


def _parse_expiry_date(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _license_from_v4(entity: dict[str, Any], *, source: SourceInfo) -> License:
    # Live-verified against a real PC (pc.7.6.0.6): no "clusterReference" at all --
    # licenses are scope-based ("PE"/"PC_PE"/...), not tied to one cluster's extId --
    # and the type field is "type", not "licenseType". No compliance flag exists in
    # this shape either; "isCompliant" stays best-effort (None on this PC version).
    return License(
        source=source,
        cluster_uuid=None,
        category=entity.get("category", ""),
        license_type=entity.get("type", ""),
        is_compliant=entity.get("isCompliant"),
        expiry_date=_parse_expiry_date(entity.get("expiryDate")),
    )


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> LicensingResult:
    try:
        raw_licenses = await client.get_v4_paginated(_LICENSES_PATH)
    except PrismNotFoundError as exc:
        return LicensingResult(
            licenses=[],
            errors=[
                CollectionError(
                    namespace=_NAMESPACE,
                    cluster_uuid=None,
                    message=f"v4-Lizenz-API auf dieser PC-Version nicht verfuegbar: {exc}",
                    occurred_at=clock(),
                )
            ],
        )
    except PrismError as exc:
        return LicensingResult(
            licenses=[],
            errors=[
                CollectionError(
                    namespace=_NAMESPACE,
                    cluster_uuid=None,
                    message=f"Lizenz-Abruf fehlgeschlagen: {exc}",
                    occurred_at=clock(),
                )
            ],
        )

    licenses = [
        _license_from_v4(
            entry,
            source=SourceInfo(namespace=_NAMESPACE, api_version=_API_VERSION, collected_at=clock()),
        )
        for entry in raw_licenses
    ]
    return LicensingResult(licenses=licenses, errors=[])
