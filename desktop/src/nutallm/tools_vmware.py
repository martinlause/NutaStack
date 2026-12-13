"""Read-only inventory and explicitly approved vCenter changes."""

from __future__ import annotations

import asyncio
from typing import Any

from .tools import Tool, ToolError, ToolRegistry


def _items(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


async def _find_vm(client: Any, name: str) -> tuple[str, dict[str, Any]]:
    entries = _items(await client.get("/vcenter/vm"))
    exact = [entry for entry in entries if str(entry.get("name", "")).casefold() == name.casefold()]
    hits = exact or [entry for entry in entries if name.casefold() in str(entry.get("name", "")).casefold()]
    if not hits:
        raise ToolError(
            f"Keine VM passend zu '{name}' im vCenter gefunden. Mit vcenter_vm_list nach Namen suchen."
        )
    if len(hits) != 1:
        raise ToolError(
            "Mehrere VMs passen: "
            + ", ".join(str(vm.get("name")) for vm in hits[:8])
            + ". Bitte exakten Namen angeben."
        )
    vm_id = str(hits[0].get("vm", ""))
    if not vm_id:
        raise ToolError("vCenter hat für diese VM keine Kennung geliefert.")
    detail = await client.get(f"/vcenter/vm/{vm_id}")
    return vm_id, detail if isinstance(detail, dict) else hits[0]


def _gib(mib: Any) -> str:
    try:
        amount = float(mib or 0)
    except (TypeError, ValueError):
        return "? GiB"
    return f"{amount / 1024:.0f} GiB"


def _first(mapping: dict[str, Any], *keys: str, default: Any = None) -> Any:
    return next((mapping[key] for key in keys if mapping.get(key) is not None), default)


def register_vmware_tools(reg: ToolRegistry, client: Any, *, actions_enabled: bool = True) -> None:
    async def overview() -> str:
        clusters, datacenters, hosts, datastores = await asyncio.gather(
            client.get("/vcenter/cluster"),
            client.get("/vcenter/datacenter"),
            client.get("/vcenter/host"),
            client.get("/vcenter/datastore"),
        )
        return (
            f"vCenter {client.host} · Version {client.version}\n"
            f"Datacenter: {len(_items(datacenters))} · Cluster: {len(_items(clusters))} · "
            f"ESXi-Hosts: {len(_items(hosts))} · Datastores: {len(_items(datastores))}"
        )

    reg.register(
        Tool(
            "vcenter_overview",
            "Liefert den aktuellen Überblick des ausgewählten VMware vCenters: Version, Datacenter, Cluster, ESXi-Hosts und Datastores.",
            handler=overview,
        )
    )

    async def vm_list(
        name_contains: str | None = None, power_state: str | None = None, limit: int = 30
    ) -> str:
        entries = _items(await client.get("/vcenter/vm"))
        rows = []
        for vm in entries:
            name, state = str(vm.get("name", "?")), str(vm.get("power_state", "?")).upper()
            if name_contains and name_contains.casefold() not in name.casefold():
                continue
            if power_state and state != power_state:
                continue
            rows.append(
                f"- {name} | {state} | {vm.get('cpu_count', '?')} vCPU | "
                f"{_gib(_first(vm, 'memory_size_mib', 'memory_size_MiB'))} | VM-ID {vm.get('vm', '?')}"
            )
        limit = max(1, min(int(limit), 100))
        return (
            f"{len(rows)} VM(s), gezeigt {min(len(rows), limit)}:\n" + "\n".join(rows[:limit])
            if rows
            else "Keine passenden VMs gefunden."
        )

    reg.register(
        Tool(
            "vcenter_vm_list",
            "Listet VMware-VMs im aktiven vCenter nach Name und Zustand, mit vCPU, RAM und VM-ID.",
            {
                "type": "object",
                "properties": {
                    "name_contains": {"type": "string", "description": "Optionaler Namensfilter"},
                    "power_state": {"type": "string", "enum": ["POWERED_ON", "POWERED_OFF", "SUSPENDED"]},
                    "limit": {"type": "integer", "description": "Maximale Trefferzahl (1–100, Standard 30)"},
                },
            },
            vm_list,
        )
    )

    async def vm_get(name: str) -> str:
        vm_id, vm = await _find_vm(client, name)
        cpu, memory = vm.get("cpu") or {}, vm.get("memory") or {}
        guest = vm.get("guest_OS", "unbekannt")
        return (
            f"VM {vm.get('name', name)} · ID {vm_id}\nZustand: {vm.get('power_state', 'unbekannt')}\n"
            f"Gastbetriebssystem: {guest}\nCPU: {cpu.get('count', vm.get('cpu_count', '?'))} vCPU"
            + (f", {cpu.get('cores_per_socket')} Kerne/Sockel" if cpu.get("cores_per_socket") else "")
            + f"\nRAM: {_gib(_first(memory, 'size_mib', 'size_MiB', default=_first(vm, 'memory_size_mib', 'memory_size_MiB')))}\n"
            f"Hardware: {(vm.get('hardware') or {}).get('version', 'unbekannt')}"
        )

    reg.register(
        Tool(
            "vcenter_vm_get",
            "Liest Details einer VMware-VM anhand des exakten Namens oder eines eindeutigen Teilnamens.",
            {
                "type": "object",
                "properties": {"name": {"type": "string"}},
                "required": ["name"],
            },
            vm_get,
        )
    )

    async def hosts_list() -> str:
        hosts = _items(await client.get("/vcenter/host"))
        return (
            f"{len(hosts)} ESXi-Host(s):\n"
            + "\n".join(
                f"- {h.get('name', h.get('host', '?'))} | {h.get('connection_state', '?')} | {h.get('power_state', '?')} | Host-ID {h.get('host', '?')}"
                for h in hosts[:100]
            )
            if hosts
            else "Keine ESXi-Hosts gefunden."
        )

    reg.register(
        Tool(
            "vcenter_hosts_list",
            "Listet ESXi-Hosts und deren Verbindungs-/Energiezustand im vCenter.",
            handler=hosts_list,
        )
    )

    async def datastores_list() -> str:
        rows = _items(await client.get("/vcenter/datastore"))
        lines = []
        for ds in rows[:100]:
            capacity, free = int(ds.get("capacity") or 0), int(ds.get("free_space") or 0)
            used = max(0, capacity - free)
            pct = f"{used / capacity * 100:.0f}% belegt" if capacity else "Belegung unbekannt"
            lines.append(
                f"- {ds.get('name', '?')} | {ds.get('type', '?')} | {used / 1024**4:.1f}/{capacity / 1024**4:.1f} TiB | {pct} | ID {ds.get('datastore', '?')}"
            )
        return f"{len(rows)} Datastore(s):\n" + "\n".join(lines) if lines else "Keine Datastores gefunden."

    reg.register(
        Tool(
            "vcenter_datastores_list",
            "Listet VMware-Datastores inklusive Typ, Kapazität, freiem Speicher und Belegung.",
            handler=datastores_list,
        )
    )

    async def networks_list() -> str:
        items = _items(await client.get("/vcenter/network"))
        return (
            f"{len(items)} Netzwerk(e):\n"
            + "\n".join(
                f"- {item.get('name', '?')} | {item.get('type', '?')} | Netzwerk-ID {item.get('network', '?')}"
                for item in items[:100]
            )
            if items
            else "Keine Netzwerke gefunden."
        )

    reg.register(
        Tool(
            "vcenter_networks_list",
            "Listet Portgruppen und Netzwerke, die das vCenter über seine Inventory-API zurückliefert.",
            handler=networks_list,
        )
    )

    if not actions_enabled:
        return

    power_actions = {
        "on": ("POWERED_OFF", "power", "start", "Einschalten"),
        "off": ("POWERED_ON", "guest/power", "shutdown", "Gastbetriebssystem sauber herunterfahren"),
        "force_off": ("POWERED_ON", "power", "stop", "Sofort ausschalten (hart)"),
    }

    async def power_preview(name: str, action: str) -> str:
        required, resource, endpoint_action, label = power_actions[action]
        if action == "off" and getattr(client, "legacy", False):
            resource, endpoint_action = "power", "shutdown-guest"
        vm_id, vm = await _find_vm(client, name)
        state = str(vm.get("power_state", "UNKNOWN")).upper()
        if state != required:
            raise ToolError(
                f"{vm.get('name', name)} steht auf {state}; Aktion '{action}' erwartet {required}."
            )
        note = "Für das saubere Herunterfahren müssen VMware Tools laufen." if action == "off" else ""
        if action == "force_off":
            note = "Hartes Ausschalten kann ungespeicherte Gastdaten verlieren."
        return f"vCenter {client.host}\nVM: {vm.get('name', name)} ({vm_id})\nBisher: {state}\nAktion: {label}\nAPI: POST /vcenter/vm/{vm_id}/{resource}?action={endpoint_action}\n{note}".strip()

    async def power_run(name: str, action: str) -> str:
        await power_preview(name, action)
        vm_id, vm = await _find_vm(client, name)
        _, resource, endpoint_action, _ = power_actions[action]
        if action == "off" and getattr(client, "legacy", False):
            resource, endpoint_action = "power", "shutdown-guest"
        await client.post(f"/vcenter/vm/{vm_id}/{resource}", params={"action": endpoint_action})
        return f"vCenter hat '{endpoint_action}' für {vm.get('name', name)} angenommen. Zustand anschließend mit vcenter_vm_get prüfen."

    reg.register(
        Tool(
            "vcenter_vm_power",
            "ÄNDERND: Schaltet eine VM ein oder fährt sie sauber/hart herunter. Die Ausführung benötigt immer die separate Benutzerfreigabe.",
            {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Exakter VM-Name"},
                    "action": {
                        "type": "string",
                        "enum": list(power_actions),
                        "description": "on, off (VMware Tools) oder force_off",
                    },
                },
                "required": ["name", "action"],
            },
            power_run,
            requires_approval=True,
            preview=power_preview,
        )
    )

    async def resize_preview(name: str, cpu_count: int, memory_mib: int) -> str:
        vm_id, vm = await _find_vm(client, name)
        state = str(vm.get("power_state", "UNKNOWN")).upper()
        if state != "POWERED_OFF":
            raise ToolError(
                f"CPU/RAM wird aus Sicherheitsgründen nur bei ausgeschalteter VM geändert; aktueller Zustand: {state}."
            )
        if cpu_count < 1 or cpu_count > 256:
            raise ToolError("cpu_count muss zwischen 1 und 256 liegen.")
        if memory_mib < 128 or memory_mib > 1_048_576:
            raise ToolError("memory_mib muss zwischen 128 MiB und 1 TiB liegen.")
        cpu, memory = vm.get("cpu") or {}, vm.get("memory") or {}
        old_cpu = _first(cpu, "count", default=vm.get("cpu_count", "?"))
        old_mem = _first(
            memory,
            "size_mib",
            "size_MiB",
            default=_first(vm, "memory_size_mib", "memory_size_MiB", default="?"),
        )
        cores_per_socket = cpu.get("cores_per_socket", 1)
        if isinstance(cores_per_socket, int) and cores_per_socket > 0 and cpu_count % cores_per_socket:
            raise ToolError(f"cpu_count muss ein Vielfaches von {cores_per_socket} Kernen pro Sockel sein.")
        return (
            f"vCenter {client.host}\nVM: {vm.get('name', name)} ({vm_id}) · Zustand: {state}\n"
            f"CPU: {old_cpu} → {cpu_count} vCPU\nRAM: {_gib(old_mem)} → {_gib(memory_mib)}\n"
            f"API: PATCH /vcenter/vm/{vm_id}/hardware/cpu und /hardware/memory\n"
            "CPU- und RAM-Zuteilung werden angepasst; die VM bleibt ausgeschaltet."
        )

    async def resize_run(name: str, cpu_count: int, memory_mib: int) -> str:
        await resize_preview(name, cpu_count, memory_mib)
        vm_id, vm = await _find_vm(client, name)
        cpu_path = f"/vcenter/vm/{vm_id}/hardware/cpu"
        old_cpu = (vm.get("cpu") or {}).get("count", vm.get("cpu_count"))
        await client.patch(cpu_path, {"count": cpu_count})
        try:
            await client.patch(f"/vcenter/vm/{vm_id}/hardware/memory", {"size_mib": memory_mib})
        except ToolError as exc:
            if old_cpu is not None:
                try:
                    await client.patch(cpu_path, {"count": old_cpu})
                except ToolError as rollback_exc:
                    raise ToolError(
                        f"RAM-Änderung fehlgeschlagen ({exc}); auch CPU-Rückstellung auf {old_cpu} schlug fehl ({rollback_exc}). Bitte VM-Konfiguration prüfen."
                    ) from exc
            raise ToolError(
                f"RAM-Änderung fehlgeschlagen ({exc}); CPU wurde auf den vorherigen Wert {old_cpu} zurückgestellt."
            ) from exc
        return f"CPU und RAM von {vm.get('name', name)} wurden auf {cpu_count} vCPU und {_gib(memory_mib)} gesetzt. VM bleibt ausgeschaltet."

    reg.register(
        Tool(
            "vcenter_vm_resize",
            "ÄNDERND: Ändert CPU und RAM einer ausgeschalteten vCenter-VM. Beide Ressourcen werden zusammen angezeigt und erst nach separater Benutzerfreigabe geändert.",
            {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "cpu_count": {"type": "integer"},
                    "memory_mib": {"type": "integer", "description": "RAM in MiB"},
                },
                "required": ["name", "cpu_count", "memory_mib"],
            },
            resize_run,
            requires_approval=True,
            preview=resize_preview,
        )
    )
