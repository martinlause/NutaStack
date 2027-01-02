"""Lese-Werkzeuge für Prism Central. Ausgaben sind kurze Textzeilen (kein rohes JSON), damit sie in den kleinen
Kontext passen. Nichts hier verändert etwas am Cluster."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from . import prism_v4
from .prism import PrismClient, PrismError
from .tools import Tool, ToolError, ToolRegistry

_PLACEHOLDER = re.compile(r"\{([a-zA-Z0-9_]+)\}")


def _param(v: Any) -> str:
    if isinstance(v, dict):
        for k in ("string_value", "int_value", "bool_value", "uint64_value", "double_value"):
            if k in v:
                return str(v[k])
    return str(v)


def render_title(title: str, params: dict | None) -> str:
    """Alert-Titel enthalten Platzhalter wie {mount_path}; aus den Parametern füllen, Unbekanntes bleibt stehen."""
    params = params or {}
    return _PLACEHOLDER.sub(
        lambda m: _param(params[m.group(1)]) if m.group(1) in params else m.group(0), title or ""
    )


def _t(ts: str | None) -> str:
    return (ts or "")[:16].replace("T", " ")


def _gib(mib: float | None) -> str:
    m = mib or 0
    return f"{m:.0f} MiB" if m < 1024 else f"{m / 1024:.0f} GiB"


def _tib(b: float) -> str:
    return f"{b / 1024**4:.1f} TiB"


def _hours(hours: int) -> dict[str, str]:
    end = datetime.now(UTC)
    form = "%Y-%m-%dT%H:%M:%S.000Z"
    return {
        "$startTime": (end - timedelta(hours=hours)).strftime(form),
        "$endTime": end.strftime(form),
        "$samplingInterval": "300",
    }


def _newest(stats: dict[str, Any], key: str) -> Any:
    """Der jüngste Messwert einer v4-Zeitreihe."""
    rows = [x for x in stats.get(key) or [] if isinstance(x, dict) and x.get("value") is not None]
    return max(rows, key=lambda x: str(x.get("timestamp") or ""))["value"] if rows else None


async def _storage_by_cluster(prism: PrismClient, clusters: list[dict]) -> list[str]:
    rows = []
    for c in clusters:
        answer = await prism.v4_query("clustermgmt", "v4.0", f"stats/clusters/{c['metadata']['uuid']}",
                                      {**_hours(1), "$select": "storageCapacityBytes,storageUsageBytes"})  # fmt: skip
        stats = answer.get("data") if isinstance(answer.get("data"), dict) else {}
        cap, use = _newest(stats, "storageCapacityBytes"), _newest(stats, "storageUsageBytes")
        if cap and use is not None:
            rows.append(f"{c['status'].get('name')}: {_tib(use)} von {_tib(cap)} ({use / cap:.0%})")
    return rows


async def cluster_overview(prism: PrismClient) -> str:
    clusters = await prism.list("cluster", length=50)
    hosts = await prism.list("host", length=200)
    by_cluster: dict[str, list[dict]] = {}
    for h in hosts:
        by_cluster.setdefault(((h["status"].get("cluster_reference") or {}).get("uuid")), []).append(h)
    lines: list[str] = []
    for c in clusters:
        st = c["status"]
        res = st.get("resources", {})
        cfg, net = res.get("config", {}), res.get("network", {})
        kind = "Prism Central" if "PRISM_CENTRAL" in (cfg.get("service_list") or []) else "Cluster"
        ver = (cfg.get("build") or {}).get("version", "?")
        extra = f", RF{cfg['redundancy_factor']}" if cfg.get("redundancy_factor") else ""
        vip = f", VIP {net['external_ip']}" if net.get("external_ip") else ""
        lines.append(f"{kind} {st.get('name')}: Version {ver}{vip}{extra}")
        for h in by_cluster.get(c["metadata"]["uuid"], []):
            hs, hr = h["status"], h["status"].get("resources", {})
            gpus = ", ".join(
                f"{g.get('name')} [{g['status']}]" if g.get("status") else str(g.get("name")) for g in hr.get("gpu_list") or []
            )
            lines.append(
                f"  - {hs.get('name') or '(PCVM)'}: CVM {(hr.get('controller_vm') or {}).get('ip', '?')}, "
                f"Hypervisor {(hr.get('hypervisor') or {}).get('ip', '?')}, {hr.get('num_cpu_cores', '?')} Kerne, "
                f"{_gib(hr.get('memory_capacity_mib'))} RAM" + (f", GPU {gpus}" if gpus else "")
            )
    try:  # Speicher je Cluster über v4, sonst je Host über v3 (best effort)
        rows = await _storage_by_cluster(
            prism, [c for c in clusters if "PRISM_CENTRAL" not in (c["status"].get("resources", {}).get("config", {}).get("service_list") or [])]
        )
        if rows:
            return "\n".join([*lines, "Speicher je Cluster: " + "; ".join(rows)])
    except PrismError as exc:
        if not exc.old_api_may_help:
            return "\n".join(lines) or "Keine Cluster gefunden."
    try:
        g = await prism.groups(
            {
                "entity_type": "host",
                "group_member_attributes": [
                    {"attribute": "storage.capacity_bytes"},
                    {"attribute": "storage.usage_bytes"},
                    {"attribute": "ipv4_addresses"},
                ],
                "group_member_count": 50,
            }
        )
        rows = []
        for grp in g.get("group_results", []):
            for e in grp.get("entity_results", []):
                v = {
                    x["name"]: (
                        x["values"][0]["values"][0]
                        if x.get("values") and x["values"][0].get("values")
                        else None
                    )
                    for x in e["data"]
                }
                cap, use = (
                    float(v.get("storage.capacity_bytes") or 0),
                    float(v.get("storage.usage_bytes") or 0),
                )
                if cap:
                    rows.append(
                        f"{str(v.get('ipv4_addresses') or '?').split('/')[0]}: {_tib(use)} von {_tib(cap)} ({use / cap:.0%})"
                    )
        if rows:
            lines.append("Speicher je Host: " + "; ".join(rows))
    except ToolError:
        pass
    return "\n".join(lines) or "Keine Cluster gefunden."


async def alerts_list(
    prism: PrismClient, severity: str | None = None, limit: int = 15, include_resolved: bool = False
) -> str:
    flt = None if include_resolved else "resolved==false"
    ents = await prism.list("alert", length=200, filter=flt)
    rows = []
    for e in ents:
        r = e["status"]["resources"]
        if severity and r.get("severity") != severity:
            continue
        ent = ", ".join(
            x.get("name") or x.get("type", "")
            for x in (r.get("affected_entity_list") or [])[:2]
            if x.get("name")
        )
        rows.append(
            (
                r.get("creation_time") or "",
                r.get("severity", "?"),
                render_title(r.get("title", ""), r.get("parameters")),
                ent,
            )
        )
    rows.sort(reverse=True)
    order = {"critical": 0, "warning": 1, "info": 2}
    rows.sort(key=lambda x: order.get(x[1], 3))
    shown = rows[:limit]
    head = (
        f"{len(rows)} Alert(s)"
        + (f" mit Schweregrad {severity}" if severity else "")
        + (f", gezeigt {len(shown)}" if len(shown) < len(rows) else "")
        + ":"
    )
    return "\n".join(
        [head]
        + [
            f"- [{sev}] {_t(ts)} {title}" + (f" (Entität: {ent})" if ent else "")
            for ts, sev, title, ent in shown
        ]
    )


async def tasks_list(prism: PrismClient, status: str | None = None, limit: int = 15) -> str:
    ents = await prism.list("task", length=100, sort="creation_time")
    rows = []
    for t in ents:
        s = t.get("status", "?")
        if status and s != status:
            continue
        if not status and s in ("SUCCEEDED",):  # ohne Filter interessiert, was nicht sauber durch ist
            continue
        msg = (t.get("progress_message") or "")[:100]
        rows.append(
            f"- {t.get('uuid', '')} {t.get('operation_type')} {s} {t.get('percentage_complete', '?')}% seit {_t(t.get('creation_time'))}"
            + (f" – {msg}" if msg else "")
        )
    note = f" (Filter: {status})" if status else " (ohne erfolgreiche)"
    return (
        f"{len(rows)} Task(s){note} unter den letzten 100:\n" + "\n".join(rows[:limit])
        if rows
        else f"Keine Tasks{note} unter den letzten 100."
    )


def _vm_ips(r: dict) -> str:
    return (
        ",".join(
            i.get("ip", "")
            for n in r.get("nic_list") or []
            for i in n.get("ip_endpoint_list") or []
            if i.get("ip")
        )
        or "-"
    )


async def vm_list(
    prism: PrismClient,
    name_contains: str | None = None,
    power_state: str | None = None,
    gpu_only: bool = False,
    limit: int = 25,
    ip_address: str | None = None,
) -> str:
    ents = await prism.list_all("vm", length=500)
    rows = []
    for e in ents:
        n, r = e["status"]["name"], e["status"]["resources"]
        if ip_address and ip_address not in _vm_ips(r).split(","):
            continue
        if name_contains and name_contains.lower() not in n.lower():
            continue
        ps = (r.get("power_state") or "?").upper()
        if power_state and ps != power_state:
            continue
        if gpu_only and not r.get("gpu_list"):
            continue
        host = (r.get("host_reference") or {}).get("name") or "-"
        rows.append(
            f"- {n} | {ps} | Host {host} | {r.get('num_sockets', 1) * r.get('num_vcpus_per_socket', 1)} vCPU, {_gib(r.get('memory_size_mib'))} | IP {_vm_ips(r)}"
            + (" | GPU" if r.get("gpu_list") else "")
        )
    return (
        f"{len(rows)} VM(s) gefunden, gezeigt {min(len(rows), limit)}:\n" + "\n".join(rows[:limit])
        if rows
        else "Keine passenden VMs."
    )


async def vm_get(prism: PrismClient, name: str) -> str:
    ents = await prism.list_all("vm", length=500)
    hits = [e for e in ents if e["status"]["name"] == name] or [
        e for e in ents if name.lower() in e["status"]["name"].lower()
    ]
    if not hits:
        raise ToolError(
            f"Keine VM mit dem Namen '{name}' gefunden. Mit vm_list nach Teilen des Namens suchen."
        )
    if len(hits) > 1:
        raise ToolError(
            "Mehrere VMs passen: "
            + ", ".join(h["status"]["name"] for h in hits[:10])
            + ". Bitte den genauen Namen angeben."
        )
    s = hits[0]["status"]
    r = s["resources"]
    disks = [
        f"{d['device_properties']['device_type']} {d['device_properties']['disk_address']['adapter_type']}{d['device_properties']['disk_address']['device_index']} {(d.get('disk_size_bytes') or 0) / 1024**3:.0f} GiB"
        for d in r.get("disk_list") or []
    ]
    nics = [
        f"{(n.get('subnet_reference') or {}).get('name', '?')} {','.join(i.get('ip', '') for i in n.get('ip_endpoint_list') or []) or 'keine IP'}"
        for n in r.get("nic_list") or []
    ]
    boot = r.get("boot_config") or {}
    gpus = [f"{g.get('name')} ({g.get('mode')})" for g in r.get("gpu_list") or []]
    cats = hits[0]["metadata"].get("categories") or {}
    return "\n".join(
        [
            f"VM {s['name']} ({hits[0]['metadata']['uuid']})",
            f"Zustand: {(r.get('power_state') or '?').upper()}, Host: {(r.get('host_reference') or {}).get('name') or '-'}",
            f"CPU: {r.get('num_sockets', 1)} x {r.get('num_vcpus_per_socket', 1)} vCPU, RAM {_gib(r.get('memory_size_mib'))}",
            f"Boot: {boot.get('boot_type', '?')}, Reihenfolge {boot.get('boot_device_order_list') or '-'}",
            "Disks: " + ("; ".join(disks) or "keine"),
            "NICs: " + ("; ".join(nics) or "keine"),
            "GPU: " + (", ".join(gpus) or "keine"),
            f"cloud-init: {'ja' if (r.get('guest_customization') or {}).get('cloud_init') else 'nein'}",
            "Kategorien: " + (", ".join(f"{k}={v}" for k, v in cats.items()) or "keine"),
        ]
    )


async def images_list(prism: PrismClient, name_contains: str | None = None, limit: int = 30) -> str:
    ents = await prism.list("image", length=200)
    rows = []
    for e in ents:
        s = e["status"]
        if name_contains and name_contains.lower() not in s["name"].lower():
            continue
        rows.append(
            f"- {s['name']} | {s['resources'].get('image_type', '?')} | {s.get('state', '?')} | {(s['resources'].get('size_bytes') or 0) / 1024**3:.1f} GiB"
        )
    return f"{len(rows)} Image(s):\n" + "\n".join(rows[:limit]) if rows else "Keine passenden Images."


async def subnets_list(prism: PrismClient) -> str:
    ents = await prism.list("subnet", length=100)
    rows = []
    for e in ents:
        s = e["status"]
        r = s["resources"]
        ip = (r.get("ip_config") or {}).get("subnet_ip")
        rows.append(f"- {s['name']} | VLAN {r.get('vlan_id', '?')} | {ip or 'ohne IPAM'}")
    return f"{len(rows)} Netz(e):\n" + "\n".join(rows) if rows else "Keine Netze."


def _v4_items(response: dict[str, Any]) -> list[dict[str, Any]]:
    data = response.get("data", [])
    return data if isinstance(data, list) else []


async def _v4_or_old(
    prism: PrismClient,
    new: tuple[str, str],
    old: Callable[[], Awaitable[list[dict]]],
    convert: Callable[[dict], dict] = lambda x: x,
) -> tuple[list[dict[str, Any]], bool]:
    """(Einträge, aus der alten API?). Hat auch die alte API nichts, zählt der Fehler von v4."""
    try:
        return _v4_items(await prism.v4_list(new[0], "v4.0", new[1])), False
    except PrismError as exc:
        if not exc.old_api_may_help:
            raise
        try:
            return [convert(x) for x in await old()], True
        except PrismError as second:
            raise (exc if second.status in (404, 405) else second) from None


async def flow_policies_list(prism: PrismClient, name_contains: str | None = None, limit: int = 50) -> str:
    """Flow Network Security Policies inkl. Status und Regelanzahl (read-only, Prism Central v4)."""
    policies, _ = await _v4_or_old(
        prism,
        ("microseg", "config/policies"),
        lambda: prism.list_all("network_security_rule", old=True),
        prism_v4.old_policy,
    )
    if name_contains:
        policies = [p for p in policies if name_contains.casefold() in str(p.get("name", "")).casefold()]
    rows = []
    for p in policies[:limit]:
        rules = p.get("rules") or []
        scope = p.get("scope") or {}
        rows.append(
            f"- {p.get('name', '(ohne Name)')} | {p.get('state', '?')} | Typ {p.get('type', '?')} | "
            f"{'System' if p.get('isSystemDefined') else 'Benutzerdefiniert'} | "
            f"{len(rules)} Regel(n) | {len(p.get('securedGroups') or [])} gesicherte Gruppe(n) | "
            f"zuletzt geändert {str(p.get('lastUpdateTime') or '?')[:19]}"
            + (f" | Scope {scope}" if scope else "")
        )
    return (
        f"{len(policies)} Flow-Policy(ies), gezeigt {len(rows)}:\n" + "\n".join(rows)
        if rows
        else "Keine passenden Flow-Policies gefunden."
    )


async def vm_snapshots_list(prism: PrismClient, name_contains: str | None = None, limit: int = 30) -> str:
    """AHV VM Recovery Points (lokale/geschützte Snapshots), read-only."""
    try:
        points = _v4_items(await prism.v4_list("vmm", "v4.2", "ahv/config/vm-recovery-points", limit=100))
    except PrismError as exc:
        if not exc.old_api_may_help:
            raise
        # Ältere Prism Central führen sie nur unter Data Protection, je Recovery Point mit allen VMs darin.
        found = _v4_items(await prism.v4_list("dataprotection", "v4.0", "config/recovery-points", limit=100))
        points = [{**point, "vmExtId": vm.get("vmExtId")} for point in found for vm in point.get("vmRecoveryPoints") or []]
    vm_names = {e["metadata"]["uuid"]: e["status"]["name"] for e in await prism.list_all("vm", length=500)} if points or name_contains else {}
    if name_contains:
        vm_names = {k: n for k, n in vm_names.items() if name_contains.casefold() in n.casefold()}
        if not vm_names:
            return f"Keine VM mit '{name_contains}' gefunden; für Snapshots wird der VM-Name gefiltert."
    rows = []
    for point in points:
        vm_id = point.get("vmExtId")
        vm_name = vm_names.get(vm_id, "")
        if name_contains and vm_id not in vm_names:
            continue
        rows.append(
            f"- {point.get('name') or point.get('extId', '(ohne Name)')} | VM {vm_name or vm_id or '?'} | "
            f"{point.get('recoveryPointType', '?')} | {point.get('status', '?')} | "
            f"erstellt {str(point.get('creationTime') or '?')[:19]}"
        )
    return (
        f"{len(rows)} VM-Recovery-Point(s), gezeigt {min(len(rows), limit)}:\n" + "\n".join(rows[:limit])
        if rows
        else "Keine VM-Recovery-Points gefunden."
    )


def _fmt_bytes(value: Any) -> str:
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return "?"
    units = ("B", "KiB", "MiB", "GiB", "TiB")
    for unit in units:
        if amount < 1024 or unit == units[-1]:
            return f"{amount:.1f} {unit}"
        amount /= 1024
    return "?"


async def storage_containers_list(
    prism: PrismClient, name_contains: str | None = None, hours: int = 1, limit: int = 30
) -> str:
    """Storage Container configuration and recent capacity/IOPS stats, read-only."""
    containers, old = await _v4_or_old(
        prism,
        ("clustermgmt", "config/storage-containers"),
        lambda: prism.v2_list("storage_containers/"),
        prism_v4.old_container,
    )
    if name_contains:
        containers = [c for c in containers if name_contains.casefold() in str(c.get("name", "")).casefold()]
    span = _hours(max(1, min(hours, 24)))
    rows = []
    for c in containers[:limit]:
        ext_id, stats = c.get("containerExtId"), {}
        if ext_id and not old:
            try:
                answer = await prism.v4_query(
                    "clustermgmt", "v4.0", f"stats/storage-containers/{ext_id}", {**span, "$statType": "AVG"}
                )
                stats = answer["data"] if isinstance(answer.get("data"), dict) else {}
            except PrismError as exc:
                if not exc.old_api_may_help:
                    raise
        cap, used, free = (_newest(stats, f"storage{x}Bytes") for x in ("Capacity", "Usage", "Free"))
        if cap and used is not None:
            capacity = f"{_fmt_bytes(used)} / {_fmt_bytes(cap)} ({float(used) / float(cap):.0%})"
        else:
            capacity = f"max {_fmt_bytes(c.get('maxCapacityBytes'))}; Stats nicht verfügbar"
        iops = _newest(stats, "controllerNumIops")
        latency = _newest(stats, "controllerAvgIoLatencyuSecs")
        rows.append(
            f"- {c.get('name', '(ohne Name)')} | {c.get('clusterName') or '?'} | Belegung {capacity}"
            + (f" | frei {_fmt_bytes(free)}" if free is not None else "")
            + f" | IOPS {'?' if iops is None else iops} | Ø Latenz {'?' if latency is None else latency} µs | RF {c.get('replicationFactor') or '?'}"
        )
    return (
        f"{len(containers)} Storage Container, gezeigt {len(rows)} (Stats: letzte {max(1, min(hours, 24))} h):\n"
        + "\n".join(rows)
        if rows
        else "Keine Storage Container gefunden."
    )


async def ops_health_check(prism: PrismClient) -> str:
    """Kompakter, ausschließlich lesender Betriebscheck: Alerts, offene Tasks, Cluster/Hosts und Storage."""
    alerts, tasks, overview, storage = await asyncio.gather(
        alerts_list(prism, limit=100),
        tasks_list(prism, limit=100),
        cluster_overview(prism),
        storage_containers_list(prism, limit=100),
    )
    alert_count = int(alerts.split(" Alert(s)", 1)[0]) if " Alert(s)" in alerts else 0
    critical = sum(1 for line in alerts.splitlines() if line.startswith("- [critical]"))
    warn = sum(1 for line in alerts.splitlines() if line.startswith("- [warning]"))
    task_count = int(tasks.split(" Task(s)", 1)[0]) if " Task(s)" in tasks else 0
    return "\n".join(
        [
            f"Nutanix Health-Check · {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}",
            f"Statusindikatoren: {critical} kritische und {warn} Warn-Alerts (angezeigt {alert_count}); {task_count} nicht erfolgreiche Tasks.",
            "\nCluster und Hosts:\n" + overview,
            "\nStorage:\n" + storage,
            "Quelle: Prism Central live. Snapshot des Abfragezeitpunkts; keine Änderung ausgeführt.",
        ]
    )


async def alert_triage(prism: PrismClient, limit: int = 100) -> str:
    """Gruppiert aktive Alerts grob nach Severity und betroffener Entität, ohne automatische Remediation."""
    ents = await prism.list("alert", length=200, filter="resolved==false")
    grouped: dict[tuple[str, str], list[str]] = {}
    for e in ents:
        r = e["status"]["resources"]
        sev = str(r.get("severity", "unknown")).lower()
        entities = r.get("affected_entity_list") or []
        entity = (
            (entities[0].get("name") or entities[0].get("type") or "Allgemein") if entities else "Allgemein"
        )
        grouped.setdefault((sev, entity), []).append(render_title(r.get("title", ""), r.get("parameters")))
    order = {"critical": 0, "warning": 1, "info": 2}
    rows = []
    for (sev, entity), titles in sorted(
        grouped.items(), key=lambda item: (order.get(item[0][0], 3), item[0][1].casefold())
    ):
        rows.append(f"- [{sev}] {entity} · {len(titles)} Alert(s): " + "; ".join(titles[:4]))
    return (
        f"Alert-Triage: {len(ents)} offene Alerts in {len(grouped)} Gruppen.\n"
        + "\n".join(rows[:limit])
        + "\nNur Gruppierung; keine Diagnose/Remediation unterstellt. Quelle: Prism Central live."
    )


async def cluster_compare(prism: PrismClient) -> str:
    """Vergleichbare Zusammenfassung aller Cluster, die Prism Central über cluster listet."""
    clusters = await prism.list("cluster", length=100)
    hosts = await prism.list("host", length=500)
    alerts = await prism.list("alert", length=200, filter="resolved==false")
    hosts_by_cluster: dict[str, int] = {}
    for host in hosts:
        cid = (host.get("status", {}).get("cluster_reference") or {}).get("uuid")
        if cid:
            hosts_by_cluster[cid] = hosts_by_cluster.get(cid, 0) + 1
    alerts_by_cluster: dict[str, int] = {}
    for alert in alerts:
        cid = alert.get("status", {}).get("resources", {}).get("cluster_reference", {}).get("uuid")
        if cid:
            alerts_by_cluster[cid] = alerts_by_cluster.get(cid, 0) + 1
    lines = [
        "Clustervergleich · Live-Snapshot",
        "| Cluster | Version | Hosts | offene Alerts |",
        "|---|---:|---:|---:|",
    ]
    for item in clusters:
        meta, status = item.get("metadata", {}), item.get("status", {})
        cid = meta.get("uuid")
        config = status.get("resources", {}).get("config", {})
        version = (config.get("build") or {}).get("version", "?")
        lines.append(
            f"| {status.get('name', '?')} | {version} | {hosts_by_cluster.get(cid, 0)} | {alerts_by_cluster.get(cid, 0)} |"
        )
    return (
        "\n".join(lines)
        + "\nQuelle: Prism Central live. Nur Cluster, die von dieser Prism-Central-Instanz geliefert werden."
    )


_NUTADOC_DATASETS = {
    "authentication": "Authentifizierung und Verzeichnisdienste",
    "alerts_config": "Alert-Konfiguration",
    "licenses": "Lizenzen",
    "disks": "Disk-Inventar",
    "software": "Software-/Lifecycle-Inventar",
    "storage_containers": "Storage Container (Prism-Central-Sicht)",
    "host_hardware": "Host-Hardware",
    "storage_pools": "Storage Pools je Prism-Element-Cluster",
    "data_protection": "Protection Domains und Remote Sites je Prism-Element-Cluster",
    "networking": "Subnetze, virtuelle Switches und VPCs",
    "governance": "Prism-Kategorien, Flow-Policies und Service-Gruppen",
    "files": "Nutanix Files Server und Shares",
    "notifications": "SNMP- und SMTP-Konfiguration",
    "pc_backup_targets": "Prism-Central-Domain-Manager und Backup-Ziele",
}


def _redact_inventory(value: Any) -> Any:
    """Never pass credential-like config fields from Prism to the model."""
    if isinstance(value, dict):
        return {
            key: "[redacted]"
            if re.search(r"password|secret|token|credential|api.?key", key, re.IGNORECASE)
            else _redact_inventory(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_inventory(item) for item in value]
    return value


async def _old_license(prism: PrismClient) -> list[dict]:
    return [await prism.v1_get("license")]


async def _parts(prism: PrismClient, *parts: tuple[str, str, str, str | None]) -> dict[str, Any]:
    """Mehrere Listen. Fehlt eine, steht dort der Grund, und die übrigen kommen trotzdem."""
    found: dict[str, Any] = {}
    for key, area, path, kind in parts:
        try:
            if kind:
                found[key], _ = await _v4_or_old(prism, (area, path), lambda kind=kind: prism.list_all(kind, old=True))
            else:
                found[key] = _v4_items(await prism.v4_list(area, "v4.0", path))
        except PrismError as exc:
            if not exc.old_api_may_help:
                raise
            found[key] = {"unavailable": str(exc)}
    return found


async def nutadoc_inventory(prism: PrismClient, dataset: str, limit: int = 50) -> str:
    """Read further datasets collected by Nutadoc, using Prism Central only."""
    limit = max(1, min(int(limit or 50), 100))
    if dataset == "authentication":
        config = await prism.v2_get("authconfig")
        directories = await prism.v2_list("authconfig/directories", length=limit)
        records: Any = {"auth_type_list": config.get("auth_type_list", []), "directories": directories}
    elif dataset == "alerts_config":
        records = await prism.v2_get("alerts/configuration")
    elif dataset == "licenses":
        records, _ = await _v4_or_old(prism, ("licensing", "config/licenses"), lambda: _old_license(prism))
    elif dataset == "disks":
        records, _ = await _v4_or_old(prism, ("clustermgmt", "config/disks"), lambda: prism.v2_list("disks/"))
    elif dataset == "software":
        records = _v4_items(await prism.v4_list("lifecycle", "v4.0", "resources/entities", limit=limit))
    elif dataset == "storage_containers":
        records = await prism.v2_list("storage_containers/", length=limit)
    elif dataset == "host_hardware":
        records = {"prism_central": await prism.v2_list("hosts/", length=limit), "prism_element": []}
        for cluster_name, vip in await _cluster_vips(prism):
            try:
                hosts = await prism.v2_list_at(vip, "hosts/", length=limit)
                records["prism_element"].append({"cluster": cluster_name, "hosts": hosts})
            except ToolError as exc:
                records["prism_element"].append({"cluster": cluster_name, "unavailable": str(exc)})
    elif dataset == "storage_pools":
        records = []
        for cluster_name, vip in await _cluster_vips(prism):
            try:
                pools = await prism.v1_list_at(vip, "storage_pools", length=limit)
                records.append({"cluster": cluster_name, "storage_pools": pools})
            except ToolError as exc:
                records.append({"cluster": cluster_name, "unavailable": str(exc)})
    elif dataset == "data_protection":
        records = []
        for cluster_name, vip in await _cluster_vips(prism):
            entry: dict[str, Any] = {"cluster": cluster_name}
            for key, path in (
                ("protection_domains", "protection_domains/"),
                ("remote_sites", "remote_sites/"),
            ):
                try:
                    entry[key] = await prism.v2_list_at(vip, path, length=limit)
                except ToolError as exc:
                    entry[key] = {"unavailable": str(exc)}
            records.append(entry)
    elif dataset == "networking":
        records = await _parts(
            prism,
            ("subnets", "networking", "config/subnets", "subnet"),
            ("virtual_switches", "networking", "config/virtual-switches", None),
            ("vpcs", "networking", "config/vpcs", "vpc"),
        )
    elif dataset == "governance":
        records = await _parts(
            prism,
            ("categories", "prism", "config/categories", "category"),
            ("flow_policies", "microseg", "config/policies", "network_security_rule"),
            ("service_groups", "microseg", "config/service-groups", "service_group"),
        )
        # Policies are summaries; Nutadoc also reads each full policy to expose its rules.
        details = []
        for policy in records["flow_policies"] if isinstance(records["flow_policies"], list) else []:
            ext_id = policy.get("extId")  # Einträge aus v3 haben keine extId und sind schon vollständig
            if ext_id:
                details.append(await prism.v4_get("microseg", "v4.0", f"config/policies/{ext_id}"))
        records["flow_policy_details"] = details
    elif dataset == "files":
        servers = _v4_items(await prism.v4_list("files", "v4.0", "config/file-servers", limit=limit))
        records = {"file_servers": servers, "mount_targets": []}
        for server in servers:
            ext_id = server.get("extId")
            if ext_id:
                targets = await prism.v4_list(
                    "files", "v4.0", f"config/file-servers/{ext_id}/mount-targets", limit=limit
                )
                records["mount_targets"].extend(_v4_items(targets))
    elif dataset == "notifications":
        results = {}
        for key, path in (("snmp", "snmp"), ("smtp", "smtp")):
            try:
                results[key] = await prism.v2_get(path)
            except ToolError as exc:
                results[key] = {"unavailable": str(exc)}
        records = results
    elif dataset == "pc_backup_targets":
        managers = _v4_items(await prism.v4_list("prism", "v4.0", "config/domain-managers", limit=limit))
        records = {"domain_managers": managers, "backup_targets": []}
        for manager in managers:
            ext_id = manager.get("extId")
            if ext_id:
                targets = await prism.v4_list(
                    "prism", "v4.0", f"management/domain-managers/{ext_id}/backup-targets", limit=limit
                )
                records["backup_targets"].extend(_v4_items(targets))
    else:
        raise ToolError(f"Unbekannter Datensatz. Erlaubt: {', '.join(_NUTADOC_DATASETS)}.")
    safe = _redact_inventory(records)
    payload = json.dumps(safe, ensure_ascii=False, indent=2, default=str)
    count = len(records) if isinstance(records, list) else "Konfiguration"
    return f"{_NUTADOC_DATASETS[dataset]} · {count} Einträge (max. {limit} je Liste):\n{payload}"


async def _cluster_vips(prism: PrismClient) -> list[tuple[str, str]]:
    clusters = await prism.list("cluster", length=100)
    result = []
    for entity in clusters:
        status = entity.get("status", {})
        resources = status.get("resources", {})
        config = resources.get("config", {})
        if "PRISM_CENTRAL" in (config.get("service_list") or []):
            continue
        vip = (resources.get("network") or {}).get("external_ip")
        if vip:
            result.append((status.get("name") or "Cluster", str(vip)))
    return result


async def prism_capabilities(prism: PrismClient) -> str:
    """Probe a small set of read-only APIs; absence and access denied are not equivalent."""
    checks = [
        ("VMs", "vmm", "v4.0", "ahv/config/vms"),
        ("Cluster und Hosts", "clustermgmt", "v4.0", "config/clusters"),
        ("Netze", "networking", "v4.0", "config/subnets"),
        ("Alerts", "monitoring", "v4.0", "serviceability/alerts"),
        ("Tasks", "prism", "v4.0", "config/tasks"),
        ("Flow Network Security", "microseg", "v4.0", "config/policies"),
        ("VM Recovery Points", "vmm", "v4.2", "ahv/config/vm-recovery-points"),
        ("Storage Container", "clustermgmt", "v4.0", "config/storage-containers"),
        ("Lizenzen", "licensing", "v4.0", "config/licenses"),
    ]
    lines = []
    for label, namespace, version, resource in checks:
        try:
            await prism.v4_query(namespace, version, resource, {"$page": "0", "$limit": "1"})
            state = "verfügbar und lesbar"
        except PrismError as exc:
            if not exc.old_api_may_help:
                raise
            if exc.status == 403:
                state = "nicht prüfbar: Leseberechtigung fehlt (403)"
            elif exc.status == 404:
                state = "Endpunkt nicht gefunden (404): Version oder Dienst prüfen"
            else:
                state = "Prüfung fehlgeschlagen: " + str(exc)
        version = await prism.v4_version(namespace, version)
        lines.append(f"- {label} ({version}): {state}")
    old = sorted(kind for kind, api in prism.read_by.items() if api == "v3" and kind in prism_v4.KINDS)
    if old:
        lines.append(f"Über die alte API v3 gelesen: {', '.join(old)}")
    return "Prism-Funktionsprüfung (nur Lesezugriffe; zeitpunktbezogen):\n" + "\n".join(lines)


def register_prism_tools(reg: ToolRegistry, prism: PrismClient) -> None:
    def tool(name, desc, props, handler, required=()):
        async def run(**kw):
            return await handler(prism, **kw)

        reg.register(
            Tool(name, desc, {"type": "object", "properties": props, "required": list(required)}, run)
        )

    tool(
        "prism_capabilities",
        "Prüft lesend, welche Prism-v4-Funktionen auf dem ausgewählten Cluster erreichbar sind und ob Leserechte fehlen.",
        {},
        prism_capabilities,
    )
    tool(
        "cluster_overview",
        "Überblick: Cluster, Prism Central, Hosts mit CVM-/Hypervisor-IP, Kerne, RAM, GPU, Speicherbelegung. Zuerst nutzen, um Namen/IPs zu kennen.",
        {},
        cluster_overview,
    )
    tool(
        "nutadoc_inventory",
        "Liest weitere Nutadoc-Datensätze live aus Prism Central (nur GET/read-only): Authentifizierung/Directory Services, Alert-Konfiguration, Lizenzen, Disks, Software/Lifecycle, Storage Container, Netzwerk-Topologie, Governance, Nutanix Files, Benachrichtigungen, Host-Hardware oder Prism-Central-Backup-Ziele. Lokale Prism-Element-Konten werden separat über pe_users_list auf einer CVM gelesen.",
        {
            "dataset": {"type": "string", "enum": list(_NUTADOC_DATASETS)},
            "limit": {"type": "integer", "description": "Maximal 100 Einträge je Liste (Standard 50)."},
        },
        nutadoc_inventory,
        ["dataset"],
    )
    tool(
        "alerts_list",
        "Offene Alerts von Prism Central, kritische zuerst, Platzhalter im Titel sind schon ausgefüllt.",
        {
            "severity": {"type": "string", "enum": ["critical", "warning", "info"]},
            "limit": {"type": "integer"},
            "include_resolved": {"type": "boolean"},
        },
        alerts_list,
    )
    tool(
        "tasks_list",
        "Letzte Tasks von Prism Central. Ohne status: alles außer erfolgreich (laufend, wartend, fehlgeschlagen).",
        {
            "status": {"type": "string", "enum": ["RUNNING", "QUEUED", "FAILED", "SUCCEEDED", "ABORTED"]},
            "limit": {"type": "integer"},
        },
        tasks_list,
    )
    tool(
        "vm_list",
        "VMs auflisten (Zustand, Host, vCPU/RAM, IPs, GPU). Filter: Namensteil, Zustand (ON/OFF), gpu_only. Zeigt höchstens limit (Standard 25); bei vielen VMs filtern.",
        {
            "name_contains": {"type": "string"},
            "power_state": {"type": "string", "enum": ["ON", "OFF"]},
            "ip_address": {"type": "string", "description": "Exakte IP-Adresse einer VM"},
            "limit": {"type": "integer"},
        },
        vm_list,
    )
    tool(
        "vm_get",
        "Details einer VM: CPU, RAM, Disks, NICs/IPs, GPU, Boot, cloud-init, Kategorien.",
        {"name": {"type": "string", "description": "VM-Name (genau oder Teil)"}},
        vm_get,
        ["name"],
    )
    tool(
        "images_list",
        "Images im Image-Store (Typ, Status, Größe).",
        {"name_contains": {"type": "string"}, "limit": {"type": "integer"}},
        images_list,
    )
    tool("subnets_list", "Netze (Subnetze) mit VLAN und Adressbereich.", {}, subnets_list)
    tool(
        "flow_policies_list",
        "Flow Network Security Policies in Prism Central: Name, Status, Typ, Regelzahl und gesicherte Gruppen. Nur lesend, Prism Central v4.0.",
        {"name_contains": {"type": "string"}, "limit": {"type": "integer"}},
        flow_policies_list,
    )
    tool(
        "vm_snapshots_list",
        "VM-Recovery-Points/Snapshots in Prism Central, optional nach VM-Namensteil gefiltert. Nur lesend, Prism Central v4.2.",
        {"name_contains": {"type": "string"}, "limit": {"type": "integer"}},
        vm_snapshots_list,
    )
    tool(
        "storage_containers_list",
        "Storage Container und (wenn vom Prism Central unterstützt) aktuelle Kapazitäts-/Belegungs-/IOPS-/Latenzstatistiken. Nur lesend.",
        {"name_contains": {"type": "string"}, "hours": {"type": "integer"}, "limit": {"type": "integer"}},
        storage_containers_list,
    )
    tool(
        "ops_health_check",
        "Bündelt lesend Cluster/Hosts, offene Alerts/Tasks und Storage-Belegung/IOPS zu einem Betriebscheck.",
        {},
        ops_health_check,
    )
    tool(
        "alert_triage",
        "Gruppiert aktuelle Alerts nach Schwere und betroffener Entität, ohne Ursache oder Abhilfe zu erfinden.",
        {"limit": {"type": "integer"}},
        alert_triage,
    )
    tool(
        "cluster_compare",
        "Vergleicht Clustername, AOS-Version, Hostanzahl und offene Alerts der verbundenen Prism-Central-Instanz.",
        {},
        cluster_compare,
    )
