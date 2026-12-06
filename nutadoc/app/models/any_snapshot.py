"""One request/response type for "a snapshot of either platform".

A JSON file with `"platform": "vmware"` is a VmwareSnapshot; a file without the field is a
(legacy) Nutanix Snapshot -- the Nutanix schema stays untouched, so every snapshot ever
exported keeps loading.
"""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Discriminator, Tag

from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot


def _platform(value: Any) -> str:
    if isinstance(value, VmwareSnapshot):
        return "vmware"
    if isinstance(value, dict) and value.get("platform") == "vmware":
        return "vmware"
    return "nutanix"


AnySnapshot = Annotated[
    Annotated[Snapshot, Tag("nutanix")] | Annotated[VmwareSnapshot, Tag("vmware")],
    Discriminator(_platform),
]
