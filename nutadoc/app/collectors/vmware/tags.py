"""tags collector -- tag categories and tags (vSphere tagging API).

The tagging API lives under a different path in the legacy dialect."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.vmware._common import describe, error, get_list, source
from app.models.vmware_snapshot import Tag, TagCategory
from app.vmware.client import VmwareClient
from app.vmware.errors import VmwareError

_NAMESPACE = "tags"


@dataclass
class TagsResult(CollectorOutcome):
    categories: list[TagCategory] = field(default_factory=list)
    tags: list[Tag] = field(default_factory=list)


async def collect(client: VmwareClient, *, clock: Clock = utcnow) -> TagsResult:
    result = TagsResult()
    src = source(client, _NAMESPACE, clock)
    base = "/cis/tagging" if client.api_style == "modern" else "/com/vmware/cis/tagging"

    async def detail(kind: str, item_id: str) -> dict[str, Any]:
        try:
            data = await client.get(f"{base}/{kind}/{item_id}")
        except VmwareError as exc:
            result.errors.append(error(_NAMESPACE, f"{kind} {item_id}: {describe(exc)}", clock))
            return {}
        return data if isinstance(data, dict) else {}

    for category_id in await get_list(client, _NAMESPACE, f"{base}/category", result.errors, clock):
        d = await detail("category", str(category_id))
        if d:
            result.categories.append(
                TagCategory(
                    source=src,
                    id=str(d.get("id", category_id)),
                    name=str(d.get("name", "")),
                    description=str(d.get("description", "")),
                    cardinality=str(d.get("cardinality", "")),
                    associable_types=[str(t) for t in d.get("associable_types") or []],
                )
            )
    for tag_id in await get_list(client, _NAMESPACE, f"{base}/tag", result.errors, clock):
        d = await detail("tag", str(tag_id))
        if d:
            result.tags.append(
                Tag(
                    source=src,
                    id=str(d.get("id", tag_id)),
                    name=str(d.get("name", "")),
                    description=str(d.get("description", "")),
                    category_id=str(d.get("category_id", "")),
                )
            )
    return result
