"""Chassis facts that Prism does not always expose as sensor inventory."""

from __future__ import annotations

from app.models.snapshot import Host


def expected_power_supply_slots(host: Host) -> int:
    """Return reported PSUs, or the known physical slot count for NX appliances.

    Prism can leave the power-supply list empty although an NX appliance has two
    redundant PSU bays. The inferred count describes physical slots only; the
    UI and report continue to mark their health as not reported.
    """
    if host.power_supplies:
        return len(host.power_supplies)
    return 2 if (host.model or "").strip().upper().startswith("NX-") else 0
