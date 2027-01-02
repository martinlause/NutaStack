"""Recovery-Plan-Netzwerkmapping: Subnetze zweier Prism Centrals (oder eines) per Namen abgleichen, fehlende VLANs anlegen und das
Mapping in den Recovery Plan schreiben.

Idee und Vorlage: Florian Woitzel, „Network mapping for Nutanix Recovery Plans based on subnet names“ (rp_netmap.py,
https://wissen.woitzel.eu/rp_netmap.py); dies ist eine eigene Umsetzung für NutaLLM, kein kopierter Code. Die Logik (Abgleich,
Planstruktur, Schreiben) ist reiner Code: das Sprachmodell rechnet nichts, es erklärt höchstens die Ergebnisse.

Werkzeuge:
  recovery_plans_list   (lesen)   Recovery Plans des aktiven Prism Central
  rp_netmap_report      (lesen)   Abgleich Quelle <-> Ziel, optional gegen einen Plan
  rp_netmap_apply       (ändernd, mit Freigabe)   fehlende VLANs anlegen + Mapping in den Plan schreiben

Die QUELLE ist der aktive Cluster der Oberfläche (dort liegt der Plan). Das ZIEL ist ein anderer, bereits verbundener Prism Central
(Name wie im Cluster-Menü) oder derselbe (Plan innerhalb eines Prism Central)."""

from __future__ import annotations

import asyncio
import copy
import re
from dataclasses import dataclass, field
from typing import Any

from .connections import Connection, ConnectionManager, current_connection, current_user
from .prism import PrismClient
from .tools import Tool, ToolError, ToolRegistry

MAX_ROWS = 40
MAX_PLANS = 100
_SAME = {"", "gleich", "gleicher", "gleicher pc", "same", "selbst", "dieser"}
_MAX_REGEX = 80


# ---------------------------------------------------------------------------------------------------
# Hilfsfunktionen auf Prism-Daten
# ---------------------------------------------------------------------------------------------------
async def _list_all(prism: PrismClient, kind: str, cap: int = 5000) -> list[dict]:
    out: list[dict] = []
    offset = 0
    while True:
        page = await prism.list(kind, length=500, offset=offset, old=True)
        out += page
        if len(page) < 500 or len(out) >= cap:
            return out
        offset += 500


def _res(ent: dict) -> dict:
    return (ent.get("spec") or {}).get("resources") or (ent.get("status") or {}).get("resources") or {}


def _name(ent: dict) -> str:
    return (ent.get("spec") or {}).get("name") or (ent.get("status") or {}).get("name") or ""


def _subnet_info(ent: dict) -> dict[str, Any]:
    res = _res(ent)
    ip = res.get("ip_config") or {}
    cluster = (
        (ent.get("status") or {}).get("cluster_reference")
        or (ent.get("spec") or {}).get("cluster_reference")
        or {}
    )
    return {
        "name": _name(ent),
        "uuid": (ent.get("metadata") or {}).get("uuid", ""),
        "vlan": res.get("vlan_id"),
        "type": res.get("subnet_type"),
        "cidr": f"{ip.get('subnet_ip', '')}/{ip.get('prefix_length', '')}" if ip.get("subnet_ip") else "",
        "cluster": cluster.get("name", ""),
    }


async def _subnets(prism: PrismClient) -> list[dict]:
    return [_subnet_info(e) for e in await _list_all(prism, "subnet")]


async def _clusters(prism: PrismClient) -> tuple[list[dict], str | None]:
    """([{name, uuid}] der angeschlossenen Cluster, UUID des Prism Central selbst oder None)."""
    out, pc_uuid = [], None
    for e in await _list_all(prism, "cluster", cap=500):
        services = (((e.get("status") or {}).get("resources") or {}).get("config") or {}).get(
            "service_list"
        ) or []
        uuid = (e.get("metadata") or {}).get("uuid", "")
        if "PRISM_CENTRAL" in services:
            pc_uuid = uuid
            continue
        out.append({"name": _name(e), "uuid": uuid})
    return sorted(out, key=lambda x: x["name"].lower()), pc_uuid


async def _plans(prism: PrismClient) -> list[dict]:
    """Alle Recovery Plans mit vollständiger Spezifikation (die Liste liefert sie nicht immer mit)."""
    out = []
    for ent in (await _list_all(prism, "recovery_plan", cap=MAX_PLANS))[:MAX_PLANS]:
        params = _res(ent).get("parameters") or {}
        if "availability_zone_list" not in params:
            ent = await prism.get("recovery_plan", ent["metadata"]["uuid"])
        out.append(ent)
    return out


async def _find_plan(prism: PrismClient, name: str) -> dict:
    plans = await _plans(prism)
    hits = [p for p in plans if _name(p) == name] or [p for p in plans if _name(p).lower() == name.lower()]
    if len(hits) != 1:
        names = ", ".join(sorted(_name(p) for p in plans)[:25]) or "keine"
        raise ToolError(
            f"Recovery Plan '{name}' nicht eindeutig gefunden ({len(hits)} Treffer). Vorhandene Pläne: {names}."
        )
    return await prism.get("recovery_plan", hits[0]["metadata"]["uuid"])


def _params(plan: dict) -> dict:
    return _res(plan).get("parameters") or {}


def _plan_azs(plan: dict) -> tuple[str, str] | None:
    """(Quell-AZ-URL, Ziel-AZ-URL) vom primären Standort aus gesehen; None, wenn der Plan nicht genau zwei Zonen hat."""
    p = _params(plan)
    azs = p.get("availability_zone_list") or []
    if len(azs) != 2:
        return None
    prim = p.get("primary_location_index", 0)
    return azs[prim]["availability_zone_url"], azs[1 - prim]["availability_zone_url"]


def _plan_existing(plan: dict) -> dict[str, str]:
    """Vorhandenes Mapping des Plans: {Quell-Netzname: Ziel-Netzname}."""
    azs = _plan_azs(plan)
    if not azs:
        return {}
    src_az, tgt_az = azs
    out: dict[str, str] = {}
    for m in _params(plan).get("network_mapping_list") or []:
        entries = m.get("availability_zone_network_mapping_list") or []
        if (
            src_az == tgt_az
        ):  # Plan innerhalb EINES Prism Central: die Reihenfolge (Quelle zuerst) unterscheidet die Seiten
            if len(entries) == 2:
                a = (entries[0].get("recovery_network") or {}).get("name")
                b = (entries[1].get("recovery_network") or {}).get("name")
                if a and b:
                    out[a] = b
            continue
        by_az = {
            e.get("availability_zone_url"): (e.get("recovery_network") or {}).get("name") for e in entries
        }
        if by_az.get(src_az) and by_az.get(tgt_az):
            out[by_az[src_az]] = by_az[tgt_az]
    return out


def _add_mapping(plan: dict, pairs: list[tuple[dict, dict]]) -> int:
    """Hängt fehlende Paare an die network_mapping_list an (bestehende Einträge bleiben unberührt). Gibt die Anzahl neuer Einträge zurück."""
    azs = _plan_azs(plan)
    if not azs:
        raise ToolError(
            "Der Plan hat nicht genau zwei Availability Zones; das Mapping kann nicht geschrieben werden."
        )
    src_az, tgt_az = azs
    nml = _params(plan).setdefault("network_mapping_list", [])
    existing = set(_plan_existing(plan))
    added = 0
    for s, t in pairs:
        if s["name"] in existing:
            continue
        nml.append(
            {
                "are_networks_stretched": False,
                "availability_zone_network_mapping_list": [
                    {
                        "availability_zone_url": src_az,
                        "recovery_network": {"name": s["name"]},
                        "test_network": {"name": s["name"]},
                    },
                    {
                        "availability_zone_url": tgt_az,
                        "recovery_network": {"name": t["name"]},
                        "test_network": {"name": t["name"]},
                    },
                ],
            }
        )
        added += 1
    return added


def _walk_uuids(obj: Any, known: dict[str, Any], found: set) -> None:
    if isinstance(obj, dict):
        for v in obj.values():
            _walk_uuids(v, known, found)
    elif isinstance(obj, list):
        for v in obj:
            _walk_uuids(v, known, found)
    elif isinstance(obj, str) and obj in known:
        found.add(known[obj])


def _plan_clusters(plan: dict, cindex: dict[str, tuple[int, str]]) -> tuple[set[str], dict[int, set[str]]]:
    """(Quell-Cluster-Namen, {PC-Index: Ziel-Cluster-Namen}); cindex = {Cluster-UUID: (PC-Index, Name)}, Index 0 = Quelle."""
    scl: set[str] = set()
    tcl: dict[int, set[str]] = {}
    p = _params(plan)
    azs = p.get("availability_zone_list") or []
    if len(azs) == 2:
        prim = p.get("primary_location_index", 0)
        for ref in azs[prim].get("cluster_reference_list") or []:
            hit = cindex.get(ref.get("uuid"))
            if hit and hit[0] == 0:
                scl.add(hit[1])
        for ref in azs[1 - prim].get("cluster_reference_list") or []:
            hit = cindex.get(ref.get("uuid"))
            if hit:
                tcl.setdefault(hit[0], set()).add(hit[1])
    if not scl or not tcl:
        found: set = set()
        _walk_uuids(plan, cindex, found)
        single_pc = len({i for i, _ in cindex.values()}) == 1
        if not scl:
            scl = {n for i, n in found if i == 0}
        if not tcl:
            for i, n in found:
                if i != 0 or single_pc:
                    tcl.setdefault(i, set()).add(n)
    return scl, tcl


def _key(name: str, ignore_case: bool, rules: list[tuple[re.Pattern, str]] | None = None) -> str:
    for pat, rep in rules or []:
        name = pat.sub(rep, name)
    name = name.strip()
    return name.lower() if ignore_case else name


def _parse_replace(spec: str | None) -> list[tuple[re.Pattern, str]]:
    """'REGEX=>ERSATZ' (mehrere mit ';' getrennt); wirkt nur auf die Namen der Quellseite."""
    out: list[tuple[re.Pattern, str]] = []
    for part in (spec or "").split(";"):
        if not part.strip():
            continue
        src, sep, dst = part.partition("=>")
        if not sep or not src or len(src) > _MAX_REGEX or len(dst) > _MAX_REGEX:
            raise ToolError(
                "Umbenennung muss 'REGEX=>ERSATZ' sein (je höchstens 80 Zeichen), mehrere mit ';' trennen."
            )
        try:
            out.append((re.compile(src), dst))
        except re.error as exc:
            raise ToolError(f"Ungültiger regulärer Ausdruck '{src}': {exc}") from exc
    return out[:5]


def _match(src: list[dict], tgt: list[dict], ignore_case: bool, rules: list[tuple[re.Pattern, str]]):
    """(Paare, nur Quelle, nur Ziel, mehrdeutig). Mehrdeutige Namen (mehrere Ziel-Treffer) werden nicht gemappt."""
    tmap: dict[str, list[dict]] = {}
    for t in tgt:
        tmap.setdefault(_key(t["name"], ignore_case), []).append(t)
    pairs, only_src, ambiguous, used = [], [], [], set()
    for s in src:
        cands = tmap.get(_key(s["name"], ignore_case, rules), [])
        if len(cands) == 1:
            pairs.append((s, cands[0]))
            used.add(cands[0]["uuid"])
        elif len(cands) > 1:
            ambiguous.append((s, cands))
        else:
            only_src.append(s)
    amb_uuids = {t["uuid"] for _, c in ambiguous for t in c}
    only_tgt = [t for t in tgt if t["uuid"] not in used and t["uuid"] not in amb_uuids]
    return pairs, only_src, only_tgt, ambiguous


def _table(rows: list[list[str]], head: list[str], limit: int = MAX_ROWS) -> str:
    if not rows:
        return "  (keine)"
    shown = rows[:limit]
    w = [max(len(h), *(len(str(r[i])) for r in shown)) for i, h in enumerate(head)]
    line = lambda r: "  " + "  ".join(str(c).ljust(w[i]) for i, c in enumerate(r)).rstrip()
    out = [line(head), *(line(r) for r in shown)]
    if len(rows) > limit:
        out.append(f"  … und {len(rows) - limit} weitere")
    return "\n".join(out)


def _vlan(s: dict) -> str:
    return "-" if s.get("vlan") is None else str(s["vlan"])


# ---------------------------------------------------------------------------------------------------
# Verbindungen: Quelle = aktiver Cluster, Ziel = zweite Verbindung des Benutzers
# ---------------------------------------------------------------------------------------------------
@dataclass
class _Sides:
    src: Connection
    tgt: Connection
    same: bool = False


def _resolve(manager: ConnectionManager, target_cluster: str | None) -> _Sides:
    cur = current_connection.get() or manager.default
    if cur is None:
        raise ToolError(
            "Es ist kein Cluster verbunden. Wähle oben den Quell-Cluster (dort liegt der Recovery Plan)."
        )
    if cur.provider != "nutanix" or cur.prism is None:
        raise ToolError(
            "Der aktive Endpunkt ist kein Nutanix-Cluster. Für Recovery Plans einen Prism Central auswählen."
        )
    name = (target_cluster or "").strip()
    if name.lower() in _SAME:
        return _Sides(cur, cur, True)
    user = current_user.get()
    conns = manager.list(user) if user else ([manager.default] if manager.default else [])
    nutanix = [c for c in conns if c.provider == "nutanix" and c.prism is not None]
    hit = next((c for c in nutanix if name in (c.id, c.host) or c.name.lower() == name.lower()), None)
    if hit is None:
        have = ", ".join(c.name for c in nutanix) or "keiner"
        raise ToolError(
            f"Der Ziel-Cluster '{name}' ist nicht verbunden. Verbundene Nutanix-Cluster: {have}. "
            "Den zweiten Prism Central oben mit „＋ Verbinden“ (Benutzer/Passwort) verbinden oder 'gleich' für denselben Prism Central angeben."
        )
    return _Sides(cur, hit, hit is cur or hit.id == cur.id)


@dataclass
class _State:
    sides: _Sides
    all_src: list[dict]  # alle Subnetze des Quell-Prism-Central (für Namenskonflikte)
    all_tgt: list[dict]
    src_subs: list[dict]  # die verglichenen Subnetze (ggf. auf einen Cluster eingegrenzt)
    tgt_subs: list[dict]
    s_clusters: list[dict] = field(default_factory=list)
    t_clusters: list[dict] = field(default_factory=list)
    scl: set = field(default_factory=set)  # Quell-Cluster laut Plan
    tcl: set = field(default_factory=set)  # Ziel-Cluster laut Plan
    src_cluster: str | None = None  # gewählter Cluster der Quellseite
    tgt_cluster: str | None = None
    pairs: list = field(default_factory=list)
    only_src: list = field(default_factory=list)
    only_tgt: list = field(default_factory=list)
    ambiguous: list = field(default_factory=list)
    plan: dict | None = None
    existing: dict[str, str] = field(default_factory=dict)
    new_pairs: list = field(default_factory=list)
    already: list = field(default_factory=list)


def _only_cluster(
    wanted: str | None, from_plan: set, clusters: list[dict], side: str, required: bool
) -> str | None:
    """Wählt den Cluster einer Seite: Angabe > genau einer laut Plan > genau einer vorhanden. Sonst None (oder Fehler, wenn nötig)."""
    if wanted:
        hit = next((c for c in clusters if c["name"].lower() == wanted.lower()), None)
        if hit is None:
            raise ToolError(
                f"Der Cluster '{wanted}' ({side}) wurde nicht gefunden. Vorhanden: {', '.join(c['name'] for c in clusters) or 'keine'}."
            )
        return hit["name"]
    if len(from_plan) == 1:
        return next(iter(from_plan))
    if len(clusters) == 1:
        return clusters[0]["name"]
    if required:
        cands = ", ".join(sorted(from_plan) or [c["name"] for c in clusters]) or "keine"
        raise ToolError(
            f"Auf der {side}-Seite ist nicht eindeutig, welcher Cluster gemeint ist (Kandidaten: {cands}). "
            f"Gib ihn an (Argument {'quell_cluster' if side == 'Quell' else 'ziel_cluster'})."
        )
    return None


async def _state(
    manager, target_cluster, plan_name, ignore_case, replace, quell_cluster=None, ziel_cluster=None
) -> _State:
    sides = _resolve(manager, target_cluster)
    rules = _parse_replace(replace)
    all_src = await _subnets(sides.src.prism)  # type: ignore[arg-type]
    all_tgt = all_src if sides.same else await _subnets(sides.tgt.prism)  # type: ignore[arg-type]
    st = _State(sides, all_src, all_tgt, all_src, all_tgt)
    if plan_name:
        st.plan = await _find_plan(sides.src.prism, plan_name)  # type: ignore[arg-type]
        st.existing = _plan_existing(st.plan)
    # Cluster beider Seiten: nötig für Eingrenzung, für Pläne innerhalb eines Prism Central und für neue VLANs
    st.s_clusters, _ = await _clusters(sides.src.prism)  # type: ignore[arg-type]
    st.t_clusters = st.s_clusters if sides.same else (await _clusters(sides.tgt.prism))[0]  # type: ignore[arg-type]
    cindex: dict[str, tuple[int, str]] = {c["uuid"]: (0, c["name"]) for c in st.s_clusters}
    if not sides.same:
        cindex.update({c["uuid"]: (1, c["name"]) for c in st.t_clusters})
    if st.plan:
        st.scl, tcl = _plan_clusters(st.plan, cindex)
        st.tcl = tcl.get(0 if sides.same else 1, set())
    if sides.same:
        st.src_cluster = _only_cluster(quell_cluster, st.scl, st.s_clusters, "Quell", True)
        st.tgt_cluster = _only_cluster(ziel_cluster, st.tcl - {st.src_cluster}, st.t_clusters, "Ziel", True)
        if st.src_cluster == st.tgt_cluster:
            raise ToolError(
                "Bei einem Plan innerhalb eines Prism Central müssen Quell- und Ziel-Cluster verschieden sein."
            )
    else:
        st.src_cluster = (
            _only_cluster(quell_cluster, st.scl, st.s_clusters, "Quell", False) if quell_cluster else None
        )
        st.tgt_cluster = (
            _only_cluster(ziel_cluster, st.tcl, st.t_clusters, "Ziel", False) if ziel_cluster else None
        )
    if st.src_cluster and (sides.same or quell_cluster):
        st.src_subs = [s for s in all_src if s["cluster"] == st.src_cluster]
    if st.tgt_cluster and (sides.same or ziel_cluster):
        st.tgt_subs = [s for s in all_tgt if s["cluster"] == st.tgt_cluster]
    st.pairs, st.only_src, st.only_tgt, st.ambiguous = _match(st.src_subs, st.tgt_subs, ignore_case, rules)
    if st.plan:
        st.new_pairs = [(s, t) for s, t in st.pairs if s["name"] not in st.existing]
        st.already = [(s, t) for s, t in st.pairs if s["name"] in st.existing]
    return st


def _where(c: Connection) -> str:
    return f"{c.name} ({c.host})"


def _report_text(st: _State, plan_name: str | None) -> str:
    sd = st.sides
    head = [
        f"Quelle: {_where(sd.src)}",
        f"Ziel:   {_where(sd.tgt)}" + ("  (derselbe Prism Central)" if sd.same else ""),
    ]
    if plan_name:
        head.append(f"Recovery Plan: {plan_name}")
    lines = head + [""]
    lines.append(f"Passende Netze (nach Namen): {len(st.pairs)}")
    rows = [[s["name"], _vlan(s), t["name"], _vlan(t)] for s, t in st.pairs]
    lines.append(_table(rows, ["Quelle", "VLAN", "Ziel", "VLAN"]))
    mismatch = [(s, t) for s, t in st.pairs if s["vlan"] != t["vlan"]]
    if mismatch:
        lines.append(
            f"  Hinweis: bei {len(mismatch)} Paar(en) unterscheiden sich die VLAN-IDs (gleicher Name, andere ID)."
        )
    lines += ["", f"Nur in der Quelle (kein Gegenstück im Ziel): {len(st.only_src)}"]
    lines.append(
        _table([[s["name"], _vlan(s), s["type"] or "-"] for s in st.only_src], ["Name", "VLAN", "Typ"])
    )
    lines += ["", f"Nur im Ziel (kein Gegenstück in der Quelle): {len(st.only_tgt)}"]
    lines.append(
        _table([[t["name"], _vlan(t), t["type"] or "-"] for t in st.only_tgt], ["Name", "VLAN", "Typ"])
    )
    if st.ambiguous:
        lines += ["", f"Mehrdeutig (mehrere Ziel-Treffer, werden NICHT gemappt): {len(st.ambiguous)}"]
        lines.append(
            _table(
                [[s["name"], ", ".join(t["name"] for t in c[:3])] for s, c in st.ambiguous],
                ["Quelle", "Ziel-Treffer"],
            )
        )
    if plan_name and st.plan is not None:
        lines += [
            "",
            f"Im Plan '{plan_name}': {len(st.existing)} Netz(e) schon gemappt, {len(st.new_pairs)} neu mappbar.",
        ]
        if st.new_pairs:
            lines.append(
                _table([[s["name"], t["name"]] for s, t in st.new_pairs], ["Neu zu mappen: Quelle", "→ Ziel"])
            )
        if _plan_azs(st.plan) is None:
            lines.append(
                "  Achtung: Der Plan hat nicht genau zwei Availability Zones; Schreiben ist nicht möglich."
            )
    elif not plan_name:
        lines += [
            "",
            "Tipp: mit Angabe eines Recovery Plans zeigt der Bericht auch, was im Plan schon gemappt ist und was neu dazukäme.",
        ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------------------
# VLANs anlegen
# ---------------------------------------------------------------------------------------------------
async def _creation_plan(
    st: _State, quell_cluster: str | None, ziel_cluster: str | None
) -> tuple[list[dict], list[dict]]:
    """Plant das Anlegen der fehlenden VLAN-Subnetze auf der jeweils anderen Seite. -> (anzulegen, übersprungen)."""
    sd = st.sides
    todo: list[dict] = []
    skipped: list[dict] = []

    def plan_side(
        items: list[dict],
        dest_all: list[dict],
        dest_side: str,
        wanted,
        from_plan,
        clusters,
        dest_conn,
        chosen,
    ):
        if not items:
            return
        name = chosen or _only_cluster(wanted, from_plan, clusters, dest_side, True)
        cl = next(c for c in clusters if c["name"] == name)
        taken = {t["name"].lower() for t in dest_all}
        for s in items:
            if s["type"] != "VLAN" or s["vlan"] is None:
                skipped.append({"name": s["name"], "reason": f"kein VLAN-Subnetz (Typ {s['type'] or '?'})"})
            elif s["name"].lower() in taken:
                skipped.append({"name": s["name"], "reason": f"Name existiert auf {dest_side} schon"})
            else:
                todo.append(
                    {
                        "name": s["name"],
                        "vlan": s["vlan"],
                        "cluster": cl["name"],
                        "cluster_uuid": cl["uuid"],
                        "side": dest_side,
                        "conn": dest_conn,
                    }
                )
                taken.add(s["name"].lower())

    plan_side(st.only_src, st.all_tgt, "Ziel", ziel_cluster, st.tcl, st.t_clusters, sd.tgt, st.tgt_cluster)
    plan_side(st.only_tgt, st.all_src, "Quell", quell_cluster, st.scl, st.s_clusters, sd.src, st.src_cluster)
    return todo, skipped


async def _wait_subnet(prism: PrismClient, uuid: str, tries: int = 20) -> str:
    state = "?"
    for _ in range(tries):
        await asyncio.sleep(1.5)
        state = ((await prism.get("subnet", uuid)).get("status") or {}).get("state", "?")
        if state in ("COMPLETE", "ERROR"):
            break
    return state


async def _create_vlans(todo: list[dict]) -> tuple[list[str], list[str]]:
    done, failed = [], []
    streak = 0
    for t in todo:
        prism: PrismClient = t["conn"].prism
        body = {
            "api_version": "3.1.0",
            "metadata": {"kind": "subnet"},
            "spec": {
                "name": t["name"],
                "cluster_reference": {"kind": "cluster", "uuid": t["cluster_uuid"]},
                "resources": {"subnet_type": "VLAN", "vlan_id": t["vlan"]},
            },
        }
        label = f"{t['name']} (VLAN {t['vlan']}) auf {t['conn'].name}/{t['cluster']}"
        try:
            created = await prism.create("subnet", body)
            state = await _wait_subnet(prism, created["metadata"]["uuid"])
            if state == "ERROR":
                raise ToolError("Prism Central meldet einen Fehler beim Anlegen")
            done.append(label)
            streak = 0
        except ToolError as exc:
            failed.append(f"{label}: {exc}")
            streak += 1
            if streak >= 3:
                failed.append("Abbruch nach drei Fehlern in Folge; die übrigen wurden nicht versucht.")
                break
    return done, failed


async def _wait_task(prism: PrismClient, resp: dict, timeout: int = 120) -> tuple[bool | None, str]:
    uuid = ((resp.get("status") or {}).get("execution_context") or {}).get("task_uuid")
    if not uuid:
        return None, "keine Task-UUID zurückgegeben, Ergebnis unklar"
    for _ in range(timeout // 2):
        await asyncio.sleep(2)
        t = await prism.get("task", uuid)
        status = t.get("status", "")
        if status == "SUCCEEDED":
            return True, "ok"
        if status in ("FAILED", "ABORTED"):
            return False, f"{status} {t.get('error_detail') or t.get('progress_message') or ''}".strip()
    return None, f"nach {timeout} s noch nicht abgeschlossen"


# ---------------------------------------------------------------------------------------------------
# Werkzeuge
# ---------------------------------------------------------------------------------------------------
async def plan_names(manager: ConnectionManager, conn: Connection | None) -> list[str]:
    """Namen der Recovery Plans eines Prism Central (für das Formular der Vorlage)."""
    c = conn or manager.default
    if c is None or c.provider != "nutanix" or c.prism is None:
        raise ToolError("Kein Nutanix-Cluster ausgewählt.")
    return sorted(_name(p) for p in await _list_all(c.prism, "recovery_plan", cap=MAX_PLANS))


def register_recovery_tools(
    reg: ToolRegistry, manager: ConnectionManager, *, actions_enabled: bool = True
) -> None:
    async def plans_list() -> str:
        sides = _resolve(manager, "gleich")
        plans = await _plans(sides.src.prism)  # type: ignore[arg-type]
        if not plans:
            return f"Auf {_where(sides.src)} gibt es keine Recovery Plans."
        rows = []
        for p in plans:
            azs = _plan_azs(p)
            rows.append(
                [
                    _name(p),
                    str(len(_plan_existing(p))),
                    "ja" if azs and azs[0] == azs[1] else ("nein" if azs else "?"),
                ]
            )
        return f"Recovery Plans auf {_where(sides.src)}: {len(plans)}\n" + _table(
            rows, ["Name", "gemappte Netze", "innerhalb 1 PC"]
        )

    async def report(
        target_cluster: str = "gleich",
        plan: str = "",
        ignore_case: bool = True,
        name_replace: str = "",
        quell_cluster: str = "",
        ziel_cluster: str = "",
    ) -> str:
        st = await _state(
            manager,
            target_cluster,
            plan.strip() or None,
            ignore_case,
            name_replace,
            quell_cluster or None,
            ziel_cluster or None,
        )
        return _report_text(st, plan.strip() or None)

    async def _prepare(
        plan, target_cluster, ignore_case, name_replace, create_missing, quell_cluster, ziel_cluster
    ):
        if not plan or not plan.strip():
            raise ToolError("Der Name des Recovery Plans fehlt (recovery_plans_list zeigt die vorhandenen).")
        if create_missing and name_replace:
            raise ToolError("Fehlende VLANs lassen sich nur ohne Umbenennung (name_replace) anlegen.")
        st = await _state(
            manager,
            target_cluster,
            plan.strip(),
            ignore_case,
            name_replace,
            quell_cluster or None,
            ziel_cluster or None,
        )
        if _plan_azs(st.plan) is None:  # type: ignore[arg-type]
            raise ToolError(
                "Der Plan hat nicht genau zwei Availability Zones; das Mapping kann nicht geschrieben werden."
            )
        todo, skipped = ([], [])
        if create_missing and (st.only_src or st.only_tgt):
            todo, skipped = await _creation_plan(st, quell_cluster or None, ziel_cluster or None)
        return st, todo, skipped

    async def apply_preview(
        plan: str,
        target_cluster: str = "gleich",
        ignore_case: bool = True,
        name_replace: str = "",
        create_missing: bool = False,
        quell_cluster: str = "",
        ziel_cluster: str = "",
    ) -> str:
        st, todo, skipped = await _prepare(
            plan, target_cluster, ignore_case, name_replace, create_missing, quell_cluster, ziel_cluster
        )
        if not st.new_pairs and not todo:
            raise ToolError(
                "Es gibt nichts zu tun: alle passenden Netze sind im Plan schon gemappt"
                + (
                    " und es fehlen keine VLANs."
                    if create_missing
                    else ". (Fehlende VLANs würden mit create_missing=true angelegt.)"
                )
            )
        sd = st.sides
        lines = [
            f"Recovery-Plan-Netzwerkmapping schreiben\nPlan: {plan.strip()}",
            f"Quelle (Plan liegt hier): {_where(sd.src)}",
            f"Ziel: {_where(sd.tgt)}" + ("  (derselbe Prism Central)" if sd.same else ""),
            "",
        ]
        if todo:
            lines.append(f"1) Fehlende VLAN-Subnetze ANLEGEN: {len(todo)}")
            lines.append(
                _table(
                    [[t["name"], str(t["vlan"]), f"{t['conn'].name} / {t['cluster']}"] for t in todo],
                    ["Name", "VLAN", "wo"],
                    30,
                )
            )
            lines.append("")
        n = "2)" if todo else "1)"
        lines.append(
            f"{n} Neue Einträge im Mapping des Plans: {len(st.new_pairs)}"
            + (" (zusätzlich zu den danach passenden neuen Netzen)" if todo else "")
        )
        lines.append(_table([[s["name"], t["name"]] for s, t in st.new_pairs], ["Quelle", "→ Ziel"], 30))
        if skipped:
            lines += [
                "",
                f"Übersprungen: {len(skipped)}",
                _table([[s["name"], s["reason"]] for s in skipped], ["Name", "Grund"], 15),
            ]
        if st.ambiguous:
            lines += [
                "",
                f"Mehrdeutig, wird NICHT gemappt: {', '.join(s['name'] for s, _ in st.ambiguous[:8])}",
            ]
        lines += [
            "",
            f"Bestehende Mapping-Einträge ({len(st.existing)}) bleiben unverändert. Der Plan wird per PUT auf {sd.src.host} geschrieben.",
            "Ein Recovery Plan beeinflusst Failover und Tests: vor dem Freigeben prüfen, ob die Zuordnung fachlich stimmt.",
        ]
        return "\n".join(lines)

    async def apply_run(
        plan: str,
        target_cluster: str = "gleich",
        ignore_case: bool = True,
        name_replace: str = "",
        create_missing: bool = False,
        quell_cluster: str = "",
        ziel_cluster: str = "",
    ) -> str:
        st, todo, _skipped = await _prepare(
            plan, target_cluster, ignore_case, name_replace, create_missing, quell_cluster, ziel_cluster
        )
        out: list[str] = []
        if todo:
            done, failed = await _create_vlans(todo)
            out.append(
                f"VLAN-Subnetze angelegt: {len(done)} von {len(todo)}."
                + (" " + "; ".join(done[:6]) if done else "")
            )
            if failed:
                out.append("Fehler beim Anlegen: " + " | ".join(failed[:4]))
            # nach dem Anlegen neu abgleichen, damit die neuen Netze mitgemappt werden
            st = await _state(
                manager,
                target_cluster,
                plan.strip(),
                ignore_case,
                name_replace,
                quell_cluster or None,
                ziel_cluster or None,
            )
        fresh = await _find_plan(st.sides.src.prism, plan.strip())  # type: ignore[arg-type]
        before = copy.deepcopy(_params(fresh).get("network_mapping_list") or [])
        added = _add_mapping(fresh, st.pairs)
        if added == 0:
            out.append("Im Plan war nichts zu ergänzen; er wurde nicht geschrieben.")
            return "\n".join(out)
        fresh.pop("status", None)  # die API lehnt ein PUT mit status-Block ab
        resp = await st.sides.src.prism.put("recovery_plan", fresh["metadata"]["uuid"], fresh)  # type: ignore[union-attr]
        ok, msg = await _wait_task(st.sides.src.prism, resp)  # type: ignore[arg-type]
        if ok is False:
            out.append(
                f"Der Plan konnte NICHT geschrieben werden: {msg}. Das Mapping blieb unverändert ({len(before)} Einträge)."
            )
            raise ToolError("\n".join(out))
        state = "bestätigt" if ok else f"unklar ({msg}), bitte im Plan prüfen"
        out.append(
            f"Mapping im Plan '{plan.strip()}' geschrieben: {added} neue Einträge ({len(before)} bestehende unverändert), Ergebnis {state}."
        )
        return "\n".join(out)

    reg.register(
        Tool(
            "recovery_plans_list",
            "Listet die Recovery Plans des aktiven Prism Central (Name, Zahl der gemappten Netze). Nur lesend.",
            {"type": "object", "properties": {}},
            plans_list,
        )
    )
    props = {
        "target_cluster": {
            "type": "string",
            "description": "Name des ZIEL-Prism-Central wie im Cluster-Menü (muss verbunden sein); 'gleich' = derselbe Prism Central",
        },
        "plan": {
            "type": "string",
            "description": "Name des Recovery Plans (leer = nur Abgleich der Subnetze)",
        },
        "ignore_case": {
            "type": "boolean",
            "description": "Groß-/Kleinschreibung der Netznamen ignorieren (Standard true)",
        },
        "name_replace": {
            "type": "string",
            "description": "Optional: 'REGEX=>ERSATZ' wirkt auf die Quell-Netznamen vor dem Vergleich",
        },
        "quell_cluster": {
            "type": "string",
            "description": "Nur wenn nötig: Cluster-Name der Quellseite (Subnetze nur dieses Clusters; Pflicht bei Plan innerhalb eines Prism Central, falls nicht aus dem Plan ableitbar)",
        },
        "ziel_cluster": {
            "type": "string",
            "description": "Nur wenn nötig: Cluster-Name der Zielseite (wie quell_cluster)",
        },
    }
    reg.register(
        Tool(
            "rp_netmap_report",
            "Vergleicht die Subnetze von Quelle (aktiver Cluster) und Ziel-Prism-Central per Namen: passende Paare, Netze nur auf einer Seite, "
            "mehrdeutige. Mit plan zusätzlich: was ist im Recovery Plan schon gemappt, was käme neu dazu. Nur lesend; vor rp_netmap_apply aufrufen.",
            {"type": "object", "properties": props},
            report,
        )
    )
    if actions_enabled:
        aprops = dict(props)
        aprops["create_missing"] = {
            "type": "boolean",
            "description": "Fehlende VLAN-Subnetze auf der jeweils anderen Seite vorher anlegen (Standard false)",
        }
        reg.register(
            Tool(
                "rp_netmap_apply",
                "ÄNDERND (braucht Freigabe): Schreibt das Netzwerkmapping (nach Subnetz-Namen) in einen Recovery Plan und legt auf Wunsch vorher "
                "fehlende VLAN-Subnetze an. Vorher rp_netmap_report aufrufen. Bestehende Mapping-Einträge bleiben unverändert.",
                {"type": "object", "properties": aprops, "required": ["plan"]},
                apply_run,
                requires_approval=True,
                preview=apply_preview,
            )
        )
