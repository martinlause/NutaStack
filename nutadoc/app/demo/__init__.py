"""The example documentation: a fictitious customer, complete enough to fill every chapter."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Literal

from app.models.snapshot import ActionTracking, Snapshot
from app.models.vmware_snapshot import VmwareSnapshot

Platform = Literal["nutanix", "vmware"]
_OWNERS = {
    "NCI": ("Einkauf IT", "In Arbeit"),
    "AOS": ("Team Plattform", "In Arbeit"),
    "AHV": ("Team Plattform", "In Arbeit"),
}
_DATE = re.compile(r"(?<!\d)20\d\d-\d\d-\d\d(?!\d)")


def load(
    platform: Platform, today: date | None = None
) -> tuple[Snapshot, Snapshot] | tuple[VmwareSnapshot, VmwareSnapshot]:
    """The current state and the one of three months before. All dates move along, so the example never looks outdated."""
    if platform == "vmware":
        from app.demo.vmware import vmware as now
        from app.demo.vmware import vmware_base as before
    else:
        from app.demo.nutanix import base as before
        from app.demo.nutanix import snap as now
    shift = (today or date.today()) - now.metadata.created_at.date()

    def moved(snapshot):
        text = json.dumps(snapshot.model_dump(mode="json", warnings=False), ensure_ascii=False)
        text = _DATE.sub(lambda found: _move(found.group(), shift), text)
        return type(snapshot).model_validate_json(text)

    current = moved(now)
    if isinstance(current, Snapshot):
        _assign(current)
    return current, moved(before)


def _assign(snapshot: Snapshot) -> None:
    """Give the action plan some owners. Its ids contain the dates, so this has to follow the move."""
    from app.renderers.enhancements import action_items
    from app.renderers.insights import findings

    for item in action_items(snapshot, findings(snapshot)):
        owner, status = _OWNERS.get(item["area"].split(" ")[0], ("Team Plattform", "Offen"))
        snapshot.metadata.action_tracking[item["id"]] = ActionTracking(owner=owner, status=status)


def _move(text: str, shift: timedelta) -> str:
    try:
        return (date.fromisoformat(text) + shift).isoformat()
    except ValueError:
        return text
