"""Vorlagen ("Playbooks") für Aufgaben, die in einer Nutanix-Umgebung immer wieder vorkommen.

Eine Vorlage ist ein festes Verfahren: ein kleines Formular (Parameter) und eine Folge von Werkzeug-Aufrufen. Die Schritte laufen
OHNE Sprachmodell (eindeutig, schnell, keine Token); lesende Schritte laufen sofort, jeder ändernde Schritt geht wie immer über die
Freigabe-Karte mit Vorschau und Audit-Eintrag. Das Ergebnis landet im Gespräch, das Modell kann danach Rückfragen dazu beantworten.

Eine neue Vorlage = ein Eintrag in TEMPLATES (Parameter, Aktionen, build())."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .tools import ToolError

MAX_TEXT = 200


@dataclass(frozen=True)
class Param:
    name: str
    label: str
    kind: str = "text"  # text | bool | number | plan | target_cluster
    required: bool = False
    default: Any = None
    help: str = ""
    placeholder: str = ""
    advanced: bool = False  # unter "Weitere Optionen" einsortiert
    only_for: tuple[str, ...] = ()  # nur für diese Aktionen angezeigt/geprüft (leer = immer)
    required_for: tuple[str, ...] = ()  # Pflichtfeld nur bei diesen Aktionen


@dataclass(frozen=True)
class Action:
    id: str
    label: str
    writes: bool = False  # ändert etwas (läuft über die Freigabe-Karte)
    primary: bool = False


@dataclass(frozen=True)
class Step:
    tool: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Template:
    id: str
    title: str
    summary: str
    params: tuple[Param, ...]
    actions: tuple[Action, ...]
    build: Callable[[dict[str, Any], str], list[Step]]
    two_clusters: bool = False  # braucht Quelle (aktiver Cluster) UND Ziel (zweite Verbindung)
    credit: tuple[str, str, str] | None = None  # (Text, Titel des Originals, Link) für die Quellenangabe
    done: str = "Die Vorlage ist durchgelaufen. Du kannst jetzt Rückfragen zu den Ergebnissen stellen."

    def public(self, available_tools: set[str]) -> dict[str, Any]:
        def ok(a: Action) -> bool:
            try:
                probe = {
                    p.name: (True if p.kind == "bool" else (1 if p.kind == "number" else "x"))
                    for p in self.params
                }
                return {s.tool for s in self.build(probe, a.id)} <= available_tools
            except Exception:  # noqa: BLE001
                return False

        return {
            "id": self.id,
            "title": self.title,
            "summary": self.summary,
            "two_clusters": self.two_clusters,
            "credit": {"text": self.credit[0], "label": self.credit[1], "url": self.credit[2]}
            if self.credit
            else None,
            "params": [p.__dict__ for p in self.params],
            "actions": [{**a.__dict__, "available": ok(a)} for a in self.actions],
        }


def validate_params(tpl: Template, action: str, raw: dict[str, Any]) -> dict[str, Any]:
    """Prüft und bereinigt die Eingaben des Formulars. Wirft ToolError mit verständlichem Text."""
    act = next((a for a in tpl.actions if a.id == action), None)
    if act is None:
        raise ToolError(f"Die Aktion '{action}' gibt es bei dieser Vorlage nicht.")
    known = {p.name: p for p in tpl.params}
    unknown = sorted(set(raw) - set(known))
    if unknown:
        raise ToolError(f"Unbekannte Angaben: {', '.join(unknown)}.")
    out: dict[str, Any] = {}
    for p in tpl.params:
        relevant = not p.only_for or action in p.only_for
        must = (p.required or action in p.required_for) and relevant
        v = raw.get(p.name, p.default)
        if p.kind == "bool":
            out[p.name] = bool(v) if v is not None else bool(p.default)
            continue
        if p.kind == "number":
            if v in (None, ""):
                v = None
            else:
                try:
                    v = int(v)
                except (TypeError, ValueError) as exc:
                    raise ToolError(f"'{p.label}' muss eine ganze Zahl sein.") from exc
                if isinstance(raw.get(p.name), bool) or not 0 <= v <= 100000:
                    raise ToolError(f"'{p.label}' hat einen ungültigen Wert.")
            if v is None and must:
                raise ToolError(f"'{p.label}' ist ein Pflichtfeld.")
            out[p.name] = v
            continue
        s = "" if v is None else str(v).strip()
        if len(s) > MAX_TEXT:
            raise ToolError(f"'{p.label}' ist zu lang (höchstens {MAX_TEXT} Zeichen).")
        if not s and must:
            raise ToolError(f"'{p.label}' ist ein Pflichtfeld.")
        out[p.name] = s
    return out


def _drop_empty(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if v not in ("", None)}


def _netmap_steps(p: dict[str, Any], action: str) -> list[Step]:
    base = _drop_empty(
        {
            "target_cluster": p.get("target_cluster", ""),
            "plan": p.get("plan", ""),
            "name_replace": p.get("name_replace", ""),
            "quell_cluster": p.get("quell_cluster", ""),
            "ziel_cluster": p.get("ziel_cluster", ""),
        }
    )
    base["ignore_case"] = bool(p.get("ignore_case", True))
    steps = [Step("rp_netmap_report", base)]
    if action == "apply":
        steps.append(
            Step("rp_netmap_apply", {**base, "create_missing": bool(p.get("create_missing", False))})
        )
    return steps


def _cleanup_steps(p: dict[str, Any], action: str) -> list[Step]:
    host = p.get("host", "")
    if action == "delete":
        return [Step("file_delete_cvm", {"host": host, "path": p.get("path", "")})]
    return [Step("cvm_diag", {"host": host, "check": "df"}), Step("cvm_cleanup_candidates", {"host": host})]


def _health_steps(_p: dict[str, Any], _action: str) -> list[Step]:
    return [Step("ops_health_check"), Step("alert_triage", {"limit": 15})]


def _subnets_steps(p: dict[str, Any], action: str) -> list[Step]:
    args = _drop_empty(
        {
            "name_prefix": p.get("name_prefix", ""),
            "vlan_start": p.get("vlan_start"),
            "count": p.get("count"),
            "cidr_template": p.get("cidr_template", ""),
            "gateway_template": p.get("gateway_template", ""),
            "dns": p.get("dns", ""),
        }
    )
    return [Step("subnets_create_batch", args)]


TEMPLATES: tuple[Template, ...] = (
    Template(
        id="recovery_netmap",
        title="Recovery-Plan: Netzwerkmapping",
        summary="Subnetze von Quelle und Ziel (zwei Prism Centrals oder einer) per Namen abgleichen, fehlende VLANs anlegen und das Mapping in den Recovery Plan schreiben.",
        two_clusters=True,
        credit=(
            "Idee und Vorlage: Florian Woitzel",
            "Network mapping for Nutanix Recovery Plans based on subnet names (rp_netmap.py)",
            "https://wissen.woitzel.eu/rp_netmap.py",
        ),
        params=(
            Param(
                "target_cluster",
                "Ziel-Prism-Central",
                "target_cluster",
                True,
                "gleich",
                "Ein anderer, bereits verbundener Prism Central, oder derselbe (Plan innerhalb eines Prism Central).",
            ),
            Param(
                "plan",
                "Recovery Plan",
                "plan",
                False,
                "",
                "Für den Bericht optional, zum Schreiben Pflicht.",
                required_for=("apply",),
            ),
            Param("ignore_case", "Groß-/Kleinschreibung der Netznamen ignorieren", "bool", False, True),
            Param(
                "create_missing",
                "Fehlende VLANs vorher auf der jeweils anderen Seite anlegen",
                "bool",
                False,
                False,
                only_for=("apply",),
            ),
            Param(
                "name_replace",
                "Umbenennung der Quell-Netznamen (REGEX=>ERSATZ)",
                "text",
                False,
                "",
                placeholder="z. B. -DR$=>",
                advanced=True,
            ),
            Param(
                "quell_cluster",
                "Cluster der Quellseite",
                "text",
                False,
                "",
                "Nur nötig, wenn er sich nicht aus dem Plan ergibt.",
                advanced=True,
            ),
            Param(
                "ziel_cluster",
                "Cluster der Zielseite",
                "text",
                False,
                "",
                "Nur nötig, wenn er sich nicht aus dem Plan ergibt.",
                advanced=True,
            ),
        ),
        actions=(
            Action("report", "Bericht erstellen", primary=True),
            Action("apply", "Mapping schreiben …", writes=True),
        ),
        build=_netmap_steps,
        done="Fertig. „Mapping schreiben …“ legt (nach deiner Freigabe) fehlende VLANs an und ergänzt den Plan; bestehende Einträge bleiben unverändert.",
    ),
    Template(
        id="health_check",
        title="Betriebscheck",
        summary="Cluster, Hosts, offene Alerts und Tasks, Storage-Belegung und eine nach Schwere gruppierte Alert-Übersicht in einem Durchlauf.",
        params=(),
        actions=(Action("run", "Check starten", primary=True),),
        build=_health_steps,
        done="Betriebscheck fertig. Frag mich gern nach Details zu einzelnen Alerts oder Auffälligkeiten.",
    ),
    Template(
        id="cvm_home_cleanup",
        title="CVM: /home aufräumen (KB 1540)",
        summary="Belegung einer CVM zeigen und die größten Aufräum-Kandidaten laut Nutanix KB 1540 auflisten; einzelne Einträge danach mit Freigabe löschen.",
        params=(
            Param(
                "host",
                "CVM (IP oder Name)",
                "text",
                True,
                "",
                "Zum Beispiel die CVM aus der Alert-Meldung „/home voll“.",
                placeholder="10.0.0.11",
            ),
            Param(
                "path",
                "Zu löschender Eintrag",
                "text",
                False,
                "",
                "Vollen Pfad aus der Kandidatenliste einfügen. Nur Einzelordner oder Dateien unterhalb der KB-1540-Verzeichnisse, nie das Verzeichnis selbst.",
                placeholder="/home/nutanix/bundle_upload/<Ordner>",
                only_for=("delete",),
                required_for=("delete",),
            ),
        ),
        actions=(
            Action("report", "Kandidaten anzeigen", primary=True),
            Action("delete", "Löschen … (mit Freigabe)", writes=True),
        ),
        build=_cleanup_steps,
        done="Fertig. Zum Löschen den vollen Pfad eines Eintrags aus der Liste in „Löschen …“ einfügen; jede Löschung braucht deine Freigabe und lässt sich nicht rückgängig machen.",
    ),
    Template(
        id="subnets_create",
        title="Subnetze anlegen",
        summary="Mehrere VLAN-Subnetze mit fortlaufenden Nummern auf einmal anlegen, eine Freigabe für alle.",
        params=(
            Param(
                "name_prefix",
                "Namens-Präfix",
                "text",
                True,
                "",
                "Name = Präfix + VLAN-ID.",
                placeholder="ntx-prod-v",
            ),
            Param("vlan_start", "Erste VLAN-ID", "number", True, None),
            Param("count", "Anzahl", "number", True, None, "2 bis 40."),
            Param(
                "cidr_template",
                "Netz-Vorlage (optional)",
                "text",
                False,
                "",
                "{vlan} wird durch die VLAN-ID ersetzt.",
                placeholder="10.{vlan}.0.0/24",
                advanced=True,
            ),
            Param(
                "gateway_template",
                "Gateway-Vorlage (optional)",
                "text",
                False,
                "",
                placeholder="10.{vlan}.0.1",
                advanced=True,
            ),
            Param("dns", "DNS-Server (optional, kommagetrennt)", "text", False, "", advanced=True),
        ),
        actions=(Action("apply", "Vorschau und Freigabe …", writes=True, primary=True),),
        build=_subnets_steps,
        done="Fertig.",
    ),
)

BY_ID = {t.id: t for t in TEMPLATES}


def summary_line(tpl: Template, action: str, params: dict[str, Any]) -> str:
    """Kurzer Text für das Gespräch: was wurde mit welchen Angaben gestartet."""
    act = next((a.label.rstrip(" …") for a in tpl.actions if a.id == action), action)
    shown = []
    for p in tpl.params:
        v = params.get(p.name)
        if p.kind == "bool":
            if v and p.name != "ignore_case":
                shown.append(p.label)
        elif v not in (None, ""):
            shown.append(f"{p.label}: {v}")
    return f"Vorlage „{tpl.title}“ · {act}" + (" · " + " · ".join(shown) if shown else "")
