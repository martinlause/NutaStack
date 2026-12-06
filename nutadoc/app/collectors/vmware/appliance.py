"""appliance collector -- vCenter Server Appliance itself: version/build, health,
time, DNS, services. Every sub-call is optional (vCenter for Windows and restricted
users lack the /appliance API); what is unavailable is reported as ONE CollectionError."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.vmware._common import describe, error, source
from app.models.vmware_snapshot import ApplianceService, ComponentHealth, VCenterInfo
from app.vmware.client import VmwareClient
from app.vmware.errors import VmwareError

_NAMESPACE = "appliance"
_HEALTH_COMPONENTS = (
    "system",
    "load",
    "mem",
    "storage",
    "swap",
    "database-storage",
    "softwarepackages",
)


@dataclass
class ApplianceResult(CollectorOutcome):
    vcenter: VCenterInfo | None = None


def _text(value: Any) -> str:
    """Some endpoints return a bare string, others {"mode": ...}-style objects."""
    if isinstance(value, dict):
        for key in ("mode", "value", "name"):
            if isinstance(value.get(key), str):
                return str(value[key])
        return ""
    return value if isinstance(value, str) else ""


async def collect(client: VmwareClient, *, clock: Clock = utcnow) -> ApplianceResult:
    unavailable: list[str] = []

    async def fetch(path: str) -> Any:
        try:
            return await client.get(path)
        except VmwareError as exc:
            unavailable.append(f"{path} ({describe(exc)})")
            return None

    version = await fetch("/appliance/system/version")
    version = version if isinstance(version, dict) else {}

    health: list[ComponentHealth] = []
    for component in _HEALTH_COMPONENTS:
        status = await fetch(f"/appliance/health/{component}")
        if isinstance(status, str):
            health.append(ComponentHealth(component=component, status=status))

    dns = await fetch("/appliance/networking/dns/servers")
    ntp = await fetch("/appliance/ntp")
    services_raw = await fetch("/appliance/services")
    services = [
        ApplianceService(
            name=name,
            description=str(item.get("description") or ""),
            state=str(item.get("state") or ""),
        )
        for name, item in sorted((services_raw or {}).items())
        if isinstance(item, dict)
    ]

    info = VCenterInfo(
        source=source(client, _NAMESPACE, clock),
        api_style="legacy" if client.api_style == "legacy" else "modern",
        product=str(version.get("product") or ""),
        version=str(version.get("version") or ""),
        build=str(version.get("build") or ""),
        deployment_type=str(version.get("type") or ""),
        summary=str(version.get("summary") or ""),
        release_date=str(version.get("releasedate") or ""),
        install_time=str(version.get("install_time") or ""),
        hostname=_text(await fetch("/appliance/networking/dns/hostname")),
        dns_servers=[str(s) for s in (dns or {}).get("servers", [])]
        if isinstance(dns, dict)
        else [],
        ntp_servers=[str(s) for s in ntp] if isinstance(ntp, list) else [],
        time_sync_mode=_text(await fetch("/appliance/timesync")),
        time_zone=_text(await fetch("/appliance/system/time/timezone")),
        health=health,
        services=services,
    )
    errors = (
        [error(_NAMESPACE, "Nicht abrufbar: " + "; ".join(unavailable), clock)]
        if unavailable
        else []
    )
    return ApplianceResult(vcenter=info, errors=errors)
