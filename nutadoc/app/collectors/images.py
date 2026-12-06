"""Read-only Prism Central image inventory used by the audit profile."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.models.snapshot import CollectionError, Image, SourceInfo
from app.prism.client import PrismClient
from app.prism.errors import PrismError

_PATH = "/api/vmm/v4.0/content/images"


@dataclass
class ImagesResult(CollectorOutcome):
    images: list[Image] = field(default_factory=list)


def _image(entity: dict[str, Any], source: SourceInfo) -> Image:
    return Image(
        source=source,
        uuid=str(entity.get("extId") or ""),
        name=str(entity.get("name") or ""),
        image_type=entity.get("type") or entity.get("imageType"),
        size_bytes=entity.get("sizeBytes") or entity.get("size"),
        state=entity.get("state"),
        checksum=entity.get("checksum"),
        created_at=entity.get("creationTime") or entity.get("createdTime"),
        updated_at=entity.get("lastUpdateTime") or entity.get("updatedTime"),
    )


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> ImagesResult:
    source = SourceInfo(namespace="images", api_version="v4.0", collected_at=clock())
    try:
        entities = await client.get_v4_paginated(_PATH)
    except PrismError as exc:
        return ImagesResult(
            errors=[
                CollectionError(
                    namespace="images",
                    message=f"Image-Inventar nicht verfügbar: {exc}",
                    occurred_at=clock(),
                )
            ]
        )
    return ImagesResult(images=[_image(entity, source) for entity in entities])
