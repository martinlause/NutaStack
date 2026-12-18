"""Chassis facts that Prism does not always expose as sensor inventory."""

from __future__ import annotations

import re

from app.models.snapshot import Host


def host_key(host):
    parts = re.split(r"([0-9]+)", (host.name or "").strip().casefold())
    return tuple(int(p) if i % 2 else p for i, p in enumerate(parts)), host.name, getattr(host, "uuid", "")


def ordered_inventory(snapshot):
    if getattr(snapshot, "platform", None) == "vmware":
        return snapshot.model_copy(update={
            key: sorted(getattr(snapshot, key), key=host_key) for key in ("hosts", "host_details")
        })
    return snapshot.model_copy(update={"clusters": [
        c.model_copy(update={"hosts": sorted(c.hosts, key=host_key)}) for c in snapshot.clusters
    ]})


# Only infer from distinctive server families. Bare R/SR/DL numbers,
# component manufacturers and host names are not reliable identifiers.
_MODEL_VENDORS = (
    ("Nutanix", r"NX-\d"),
    ("HPE", r"(?:HPE|HEWLETT PACKARD ENTERPRISE|(?:HP )?PROLIANT|APOLLO HCI)\b|DX[ -]?[0-9]{3}\b"),
    ("Dell", r"(?:DELL|POWEREDGE)\b|XC[ -]?(?:CORE[ -]?)?[0-9]{3,4}(?:XD|XS|D|C|R|T|F)?\b"),
    ("Lenovo", r"(?:LENOVO|THINKAGILE|THINKSYSTEM)\b|HX[ -]?[0-9]{3,4}(?:-?V[0-9]+|[AFN])?\b"),
    ("Cisco", r"CISCO UCS\b"),
)


def model_vendor(host: Host) -> str | None:
    if host.hardware_vendor:
        return None
    model = " ".join((host.model or "").upper().split())
    return next((vendor for vendor, pattern in _MODEL_VENDORS if re.match(pattern, model)), None)


def expected_power_supply_slots(host: Host) -> int:
    """Return reported PSUs, or the known physical slot count for NX appliances.

    Prism can leave the power-supply list empty although an NX appliance has two
    redundant PSU bays. The inferred count describes physical slots only; the
    UI and report continue to mark their health as not reported.
    """
    if host.power_supplies:
        return len(host.power_supplies)
    return 2 if (host.model or "").strip().upper().startswith("NX-") else 0
