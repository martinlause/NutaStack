"""Nutanix Database Service (NDB, formerly Era), read-only.

NDB runs on its own server with its own login. Nothing is asked when the operator did
not enter one. The field names follow the client in Nutanix' Terraform provider.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.v4 import number, text
from app.models.snapshot import CollectionError, DatabaseInstance, DatabaseService, SourceInfo
from app.prism.client import PrismClient

_API = "/era/v0.9"
_ENGINES = {
    "postgres": "PostgreSQL", "oracle": "Oracle", "sqlserver": "SQL Server", "mssql": "SQL Server",
    "mariadb": "MariaDB", "mysql": "MySQL", "mongodb": "MongoDB", "saphana": "SAP HANA",
}


@dataclass
class NdbResult(CollectorOutcome):
    services: list[DatabaseService] = field(default_factory=list)


def _engine(value: Any) -> str:
    raw = text(value, 80)
    key = raw.casefold().removesuffix("_database").replace("_", "")
    return _ENGINES.get(key, raw.replace("_database", "").replace("_", " "))


def _property(entity: dict[str, Any], *names: str) -> str | None:
    """A named property. Values that NDB marks as secret are skipped."""
    for entry in entity.get("properties") or []:
        if isinstance(entry, dict) and entry.get("name") in names and not entry.get("secure"):
            if entry.get("value"):
                return text(entry["value"], 120)
    return None


def _size(entity: dict[str, Any]) -> int | None:
    storage = ((entity.get("metric") or {}).get("storage") or {}) if isinstance(entity.get("metric"), dict) else {}
    amount = number(storage.get("allocatedSize") or storage.get("size"))
    factor = {"B": 1, "KB": 2**10, "MB": 2**20, "GB": 2**30, "TB": 2**40}.get(str(storage.get("unit") or "").upper())
    return amount * factor if amount is not None and factor else None


def database(
    entity: dict[str, Any], slas: dict[str, dict], clusters: dict[str, str], hosts: dict[str, dict]
) -> DatabaseInstance:
    machine = entity.get("timeMachine") if isinstance(entity.get("timeMachine"), dict) else {}
    sla = machine.get("sla") if isinstance(machine.get("sla"), dict) else slas.get(str(machine.get("slaId")), {})
    servers, places = [], []
    for node in entity.get("databaseNodes") or []:
        server = hosts.get(str(node.get("dbserverId")), {})
        servers.append(text(server.get("name") or node.get("name"), 200))
        places.append(clusters.get(str(server.get("nxClusterId")), ""))
    linked = entity.get("linkedDatabases")
    clone = bool(entity.get("clone"))
    return DatabaseInstance(
        uuid=text(entity.get("id"), 120), name=text(entity.get("name"), 200), engine=_engine(entity.get("type")),
        version=_property(entity, "version", "db_version", "software_version"),
        status=text(entity.get("status"), 80) or None, clone=clone, clustered=bool(entity.get("clustered")),
        servers=[x for x in dict.fromkeys(servers) if x],
        databases=len(linked) if isinstance(linked, list) and linked else None, size_bytes=_size(entity),
        time_machine=None if clone else text(machine.get("name"), 200) or None,
        sla=None if clone else text(sla.get("name"), 120) or None,
        continuous_days=None if clone else number(sla.get("continuousRetention")),
        daily=None if clone else number(sla.get("dailyRetention")),
        weekly=None if clone else number(sla.get("weeklyRetention")),
        monthly=None if clone else number(sla.get("monthlyRetention")),
        quarterly=None if clone else number(sla.get("quarterlyRetention")),
        yearly=None if clone else number(sla.get("yearlyRetention")),
        cluster_uuid=next((x for x in places if x), None),
    )


async def collect(
    client: PrismClient, *, clock: Clock = utcnow, transport: httpx.AsyncBaseTransport | None = None
) -> NdbResult:
    login = client.credentials
    if not (login.ndb_host and login.ndb_username and login.ndb_password):
        return NdbResult()

    def failed(message: str) -> NdbResult:
        return NdbResult(errors=[CollectionError(namespace="ndb", message=message, occurred_at=clock())])

    try:
        target = urlsplit(login.ndb_host if "//" in login.ndb_host else f"https://{login.ndb_host}")
        host, port = target.hostname, target.port or 443
    except ValueError:
        host, port = None, 443
    if not host or target.scheme != "https":
        return failed("Die Adresse des NDB-Servers ist ungültig. Erwartet wird ein Name oder eine IP-Adresse.")
    base = f"https://{f'[{host}]' if ':' in host else host}:{port}{_API}"
    try:
        async with httpx.AsyncClient(
            verify=login.verify_ssl, timeout=30, transport=transport,
            auth=(login.ndb_username, login.ndb_password),
        ) as http:

            async def read(path: str, **params: str) -> Any:
                answer = await http.get(base + path, params=params)
                answer.raise_for_status()
                return answer.json()

            raw = await read("/databases", detailed="true", **{"load-dbserver-cluster": "true"})
            tables: dict[str, dict[str, dict]] = {}
            errors = []
            for path in ("/slas", "/clusters", "/dbservers"):
                try:
                    rows = [x for x in await read(path) if isinstance(x, dict)]
                except (httpx.HTTPError, ValueError, TypeError):
                    errors.append(CollectionError(namespace="ndb", message=f"{path} nicht lesbar.", occurred_at=clock()))
                    continue
                tables[path] = {str(x.get("id")): x for x in rows}
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        return failed("Der NDB-Server hat die Zugangsdaten abgelehnt." if code == 401 else f"Der NDB-Server antwortete mit Status {code}.")
    except (httpx.HTTPError, ValueError) as exc:
        return failed(f"Der NDB-Server war nicht lesbar ({type(exc).__name__}).")
    if not isinstance(raw, list):
        return failed("Der NDB-Server hat keine Liste der Datenbanken geliefert.")
    clusters = {k: str(x.get("nxClusterUUID") or "") for k, x in tables.get("/clusters", {}).items()}
    return NdbResult(
        errors=errors,
        services=[
            DatabaseService(
                source=SourceInfo(namespace="ndb", api_version="v0.9", collected_at=clock()), address=host,
                databases=sorted(
                    (database(x, tables.get("/slas", {}), clusters, tables.get("/dbservers", {})) for x in raw if isinstance(x, dict)),
                    key=lambda d: (d.clone, d.name.casefold()),
                ),
            )
        ],
    )
