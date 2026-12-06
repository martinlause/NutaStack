from __future__ import annotations

import ipaddress
import re
from typing import Any
from urllib.parse import urlsplit

import httpx

NON_IDENTITY_IP_LIST_KEYS = {"name_server_ip_list", "ntp_server_ip_list"}
KEY_TOKEN_RE = re.compile(r"[^a-z0-9]+")


class PrismError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def normalize_host(value: str) -> str:
    raw = value.strip()
    if not raw:
        raise ValueError("Leere Prism-Central-Adresse")
    candidate = raw if "://" in raw else f"https://{raw}"
    parsed = urlsplit(candidate)
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.path not in ("", "/"):
        raise ValueError(f"Ungültige Prism-Central-Adresse: {raw}")
    if not parsed.hostname:
        raise ValueError(f"Ungültige Prism-Central-Adresse: {raw}")
    try:
        host = f"[{ipaddress.IPv6Address(parsed.hostname)}]"
    except ValueError:
        host = parsed.hostname
    port = parsed.port or 9440
    return f"{host}:{port}"


def _looks_like_ip_field(key_name: str) -> bool:
    tokens = KEY_TOKEN_RE.split(key_name.lower())
    return "ip" in tokens or "vip" in tokens


def _collect_ipv4_strings(obj: Any, output: set[str], key_name: str = "") -> None:
    if isinstance(obj, str):
        try:
            ipaddress.IPv4Address(obj)
        except ValueError:
            return
        if _looks_like_ip_field(key_name):
            output.add(obj)
    elif isinstance(obj, dict):
        for key, value in obj.items():
            if key not in NON_IDENTITY_IP_LIST_KEYS:
                _collect_ipv4_strings(value, output, key)
    elif isinstance(obj, list):
        for value in obj:
            _collect_ipv4_strings(value, output, key_name)


def _is_prism_central(entity: dict[str, Any]) -> bool:
    config = ((entity.get("status") or {}).get("resources") or {}).get("config") or {}
    return "PRISM_CENTRAL" in (config.get("service_list") or [])


async def _post(
    client: httpx.AsyncClient, host: str, path: str, payload: dict[str, Any], username: str, password: str
) -> dict[str, Any]:
    response = await client.post(f"https://{host}{path}", json=payload, auth=(username, password))
    if response.status_code in (401, 403):
        raise PrismError(401, "Prism Central hat die Zugangsdaten abgelehnt.")
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict):
        raise PrismError(502, "Prism Central hat eine unerwartete Antwort geliefert.")
    return body


async def import_prism_central(
    hosts: list[str],
    username: str,
    password: str,
    *,
    verify_tls: bool = True,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    if not username or not password:
        raise PrismError(400, "Bitte Benutzername und Passwort ausfüllen.")
    try:
        normalized = [normalize_host(host) for host in hosts if host.strip()]
    except ValueError as exc:
        raise PrismError(400, str(exc)) from exc
    if not normalized:
        raise PrismError(400, "Bitte mindestens eine Prism-Central-Adresse angeben.")

    clusters_data: dict[str, Any] | None = None
    hosts_data: dict[str, Any] | None = None
    used_host = ""
    last_message = "Prism Central war unter keiner der angegebenen Adressen erreichbar."
    async with httpx.AsyncClient(
        verify=verify_tls, timeout=httpx.Timeout(25, connect=15), transport=transport
    ) as client:
        for host in normalized:
            try:
                clusters_data = await _post(
                    client,
                    host,
                    "/api/nutanix/v3/clusters/list",
                    {"kind": "cluster", "length": 200},
                    username,
                    password,
                )
                hosts_data = await _post(
                    client, host, "/api/nutanix/v3/hosts/list", {"kind": "host", "length": 500}, username, password
                )
                used_host = host
                break
            except PrismError:
                raise
            except httpx.TimeoutException:
                last_message = f"Zeitüberschreitung bei Prism Central ({host})."
            except httpx.ConnectError:
                last_message = f"Verbindung zu Prism Central ({host}) fehlgeschlagen."
            except (httpx.HTTPError, ValueError):
                last_message = f"Prism Central ({host}) antwortete nicht wie erwartet."
    if clusters_data is None or hosts_data is None:
        raise PrismError(502, last_message)

    hosts_by_cluster: dict[str | None, list[dict[str, Any]]] = {}
    for host_entity in hosts_data.get("entities", []):
        cluster_uuid = ((host_entity.get("status") or {}).get("cluster_reference") or {}).get("uuid")
        hosts_by_cluster.setdefault(cluster_uuid, []).append(host_entity)

    clusters_out: list[dict[str, Any]] = []
    pc_addresses: set[str] = set()
    pc_vip = ""
    for cluster in clusters_data.get("entities", []):
        cluster_uuid = (cluster.get("metadata") or {}).get("uuid")
        spec = cluster.get("spec") or {}
        status = cluster.get("status") or {}
        resources = status.get("resources") or {}
        network = resources.get("network") or {}
        config = resources.get("config") or {}
        if _is_prism_central(cluster):
            pc_vip = network.get("external_ip", "") or pc_vip
            _collect_ipv4_strings(cluster, pc_addresses)
            for host_entity in hosts_by_cluster.get(cluster_uuid, []):
                _collect_ipv4_strings(host_entity, pc_addresses)
            continue
        cluster_hosts = hosts_by_cluster.get(cluster_uuid, [])
        if not cluster_hosts:
            continue
        nodes = []
        for host_entity in cluster_hosts:
            host_status = host_entity.get("status") or {}
            host_resources = host_status.get("resources") or {}
            nodes.append(
                {
                    "name": host_status.get("name") or (host_entity.get("spec") or {}).get("name") or "",
                    "ahv": (host_resources.get("hypervisor") or {}).get("ip", ""),
                    "cvm": (host_resources.get("controller_vm") or {}).get("ip", ""),
                    "ipmi": (host_resources.get("ipmi") or {}).get("ip", ""),
                }
            )
        clusters_out.append(
            {
                "name": spec.get("name") or status.get("name") or "",
                "vip": network.get("external_ip", ""),
                "rf": config.get("redundancy_factor"),
                "timezone": config.get("timezone", ""),
                "dns": network.get("name_server_ip_list") or [],
                "ntp": network.get("ntp_server_ip_list") or [],
                "nodes": nodes,
            }
        )
    if pc_vip:
        pc_addresses.add(pc_vip)
    used_hostname = (
        used_host.removeprefix("[").split("]", 1)[0] if used_host.startswith("[") else used_host.rsplit(":", 1)[0]
    )
    try:
        ipaddress.IPv4Address(used_hostname)
        pc_addresses.add(used_hostname)
    except ValueError:
        pass
    if not clusters_out and not pc_addresses:
        raise PrismError(404, "Keine Cluster mit Nodes gefunden. Prüfe die Berechtigungen des Prism-Central-Benutzers.")
    return {
        "clusters": clusters_out,
        "prism_central": {
            "vip": pc_vip,
            "pcvm_addresses": sorted(address for address in pc_addresses if address != pc_vip),
            "addresses": sorted(pc_addresses),
        },
        "used_host": used_host,
    }
