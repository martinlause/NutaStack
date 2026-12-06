"""Snapshot-backed visual and operational summaries for the Flow chapter."""

from __future__ import annotations

import base64
import io
from collections import Counter, defaultdict
from dataclasses import dataclass

from PIL import Image, ImageDraw

from app.models.snapshot import Snapshot
from app.nutaflow.diagram import _font, _label
from app.renderers.report import Heading, ImageBlock, Paragraph, Table


@dataclass(frozen=True)
class FlowRecord:
    key: str
    policy: str
    policy_type: str
    state: str
    secured_group: str
    source: str
    target: str
    service: str
    action: str
    origin: str
    interpreted: bool


def _records(snapshot: Snapshot) -> list[FlowRecord]:
    rows = []
    for policy in snapshot.security_policies:
        for index, rule in enumerate(policy.rules, 1):
            group = ", ".join(rule.secured_groups) or "Unbekannt"
            source = ", ".join(rule.sources) or group
            target = ", ".join(rule.destinations) or group
            rows.append(
                FlowRecord(
                    f"prism:{policy.uuid}:{rule.uuid or index}",
                    policy.name,
                    policy.policy_type,
                    policy.state,
                    group,
                    source,
                    target,
                    "ALL" if rule.all_protocols else ", ".join(rule.services) or "Unbekannt",
                    rule.action or "Unbekannt",
                    "Prism Central",
                    bool(rule.action),
                )
            )
    nf = snapshot.nutaflow
    if nf:
        for index, rule in enumerate(nf.flow_rules, 1):
            source, target = rule.peer.label, rule.secured_group
            if rule.direction.upper() == "OUTBOUND":
                source, target = target, source
            rows.append(
                FlowRecord(
                    f"nutaflow:{rule.policy_id or rule.policy_name}:{rule.rule_id or index}",
                    rule.policy_name,
                    rule.policy_type,
                    rule.policy_state,
                    rule.secured_group,
                    source,
                    target,
                    " / ".join(x for x in (rule.protocol, rule.ports) if x) or "Unbekannt",
                    rule.action or "Unbekannt",
                    "NutaFlow",
                    rule.interpreted,
                )
            )
    return rows


def _image(title: str, lines: list[tuple[str, str, str]], *, footer: str) -> ImageBlock:
    """Compact policy landscape with explicit labels; no implied traffic measurement."""
    width, height = 1120, 150 + 100 * len(lines)
    im = Image.new("RGB", (width, height), "#f5f6f8")
    draw = ImageDraw.Draw(im)
    draw.text((34, 22), title, font=_font(31, bold=True), fill="#203c56")
    for index, (name, detail, accent) in enumerate(lines):
        top = 75 + index * 100
        draw.rounded_rectangle(
            (30, top, width - 30, top + 85), radius=12, fill="#ffffff", outline="#cbd5e1", width=2
        )
        draw.rounded_rectangle((30, top, 42, top + 85), radius=5, fill=accent)
        draw.text((62, top + 10), _label(name, 58), font=_font(25, bold=True), fill="#111827")
        draw.text((62, top + 47), _label(detail, 88), font=_font(20), fill="#64748b")
    draw.text((34, height - 42), footer, font=_font(19), fill="#64748b")
    output = io.BytesIO()
    im.save(output, format="PNG", optimize=True)
    return ImageBlock(title, base64.b64encode(output.getvalue()).decode(), width, height)


def flow_insights(
    snapshot: Snapshot, baseline: Snapshot | None
) -> list[Heading | Paragraph | Table | ImageBlock]:
    records = _records(snapshot)
    policy_names = {(r.origin, r.policy, r.policy_type, r.state) for r in records}
    policy_names.update(
        ("Prism Central", p.name, p.policy_type, p.state) for p in snapshot.security_policies
    )
    if snapshot.nutaflow:
        policy_names.update(
            ("NutaFlow", p.name, p.policy_type, p.state) for p in snapshot.nutaflow.flow_policies
        )
    policy_rows = sorted(policy_names)
    blocks: list[Heading | Paragraph | Table | ImageBlock] = [
        Heading("Flow auf einen Blick"),
        Paragraph(
            f"{len(policy_rows)} dokumentierte Policies mit {len(records)} Regeln. "
            "Die Grafik zeigt Konfigurationen und Policy-Zustände, keine gemessenen Verbindungen."
        ),
    ]
    for start in range(0, len(policy_rows), 8):
        chunk = policy_rows[start : start + 8]
        blocks.append(
            _image(
                f"Policy-Landschaft · {start + 1}–{start + len(chunk)}",
                [
                    (
                        name,
                        f"{origin} · {kind} · {state} · "
                        f"{sum(r.policy == name and r.origin == origin for r in records)} Regeln",
                        "#0f766e" if state.upper() == "ENFORCE" else "#b45309",
                    )
                    for origin, name, kind, state in chunk
                ],
                footer="ENFORCE = aktiv · MONITOR = beobachtend · Status gemäß Snapshot",
            )
        )

    blocks += [Heading("Policy-Anwendung")]
    blocks.append(
        Table(
            ["Policy", "Geschützte Gruppe", "Zustand", "Quelle", "Regeln"],
            [
                [
                    name,
                    ", ".join(
                        sorted(
                            {
                                r.secured_group
                                for r in records
                                if r.policy == name and r.origin == origin
                            }
                        )
                    )
                    or "Nicht erfasst",
                    state,
                    origin,
                    str(sum(r.policy == name and r.origin == origin for r in records)),
                ]
                for origin, name, _kind, state in policy_rows
            ],
            [1.4, 1.6, 0.8, 1, 0.5],
        )
    )

    blocks += [Heading("Datenflüsse über Policies")]
    flows: dict[tuple[str, str], list[FlowRecord]] = defaultdict(list)
    for record in records:
        flows[record.source, record.target].append(record)
    if flows:
        blocks.append(
            Paragraph(
                "Gleiche Quelle-Ziel-Paare sind zusammengefasst. Die Tabelle nennt "
                "alle beteiligten "
                "Policies; die Darstellung ersetzt die nummerierten Einzelregeln nicht."
            )
        )
        flow_items = sorted(flows.items(), key=lambda item: (-len(item[1]), item[0]))
        for start in range(0, len(flow_items), 6):
            chunk = flow_items[start : start + 6]
            blocks.append(
                _image(
                    f"Verbindungsübersicht · {start + 1}–{start + len(chunk)}",
                    [
                        (
                            f"{source}  →  {target}",
                            f"{len(items)} Regeln · {', '.join(sorted({r.policy for r in items}))}",
                            "#b91c1c"
                            if any(r.action.upper() == "DENY" for r in items)
                            else "#0369a1",
                        )
                        for (source, target), items in chunk
                    ],
                    footer="Aggregierte Konfiguration · keine Aussage über beobachteten Traffic",
                )
            )
        blocks.append(
            Table(
                ["Quelle", "Ziel", "Policies", "Regeln / Aktionen"],
                [
                    [
                        source,
                        target,
                        ", ".join(sorted({r.policy for r in items})),
                        f"{len(items)} · {', '.join(sorted({r.action for r in items}))}",
                    ]
                    for (source, target), items in flow_items
                ],
                [1.3, 1.3, 1.8, 1.2],
            )
        )
    else:
        blocks.append(Paragraph("Keine auswertbaren Quelle-Ziel-Beziehungen im Snapshot."))

    blocks += [Heading("Änderungen der Flow-Regeln")]
    if baseline is None:
        blocks.append(
            Paragraph("Kein vorheriger Snapshot angegeben; ein Regelvergleich ist nicht möglich.")
        )
    else:
        old = {r.key: r for r in _records(baseline)}
        new = {r.key: r for r in records}
        changes = []
        for key in sorted(old.keys() | new.keys()):
            before, after = old.get(key), new.get(key)
            if before is None and after:
                changes.append(
                    [
                        "Hinzugefügt",
                        after.policy,
                        after.source,
                        after.target,
                        after.service,
                        after.action,
                    ]
                )
            elif after is None and before:
                changes.append(
                    [
                        "Entfallen",
                        before.policy,
                        before.source,
                        before.target,
                        before.service,
                        before.action,
                    ]
                )
            elif before != after and after:
                changes.append(
                    [
                        "Geändert",
                        after.policy,
                        after.source,
                        after.target,
                        after.service,
                        after.action,
                    ]
                )
        blocks.append(
            Paragraph(
                f"Vergleich von {baseline.metadata.created_at.date()} mit "
                f"{snapshot.metadata.created_at.date()}: {len(changes)} Regelunterschiede. "
                "Ein entfallener Eintrag kann auch auf eine unvollständige Sammlung zurückgehen."
            )
        )
        if changes:
            blocks.append(
                Table(
                    ["Status", "Policy", "Quelle", "Ziel", "Dienst", "Aktion"],
                    changes,
                    [0.8, 1.2, 1.2, 1.2, 1.2, 0.8],
                )
            )

    blocks += [Heading("Datenquellen und Abdeckung")]
    nf = snapshot.nutaflow
    flow_errors = [
        e
        for e in snapshot.collection_errors
        if e.namespace in {"microseg", "governance", "nutaflow"}
    ]
    blocks.append(
        Table(
            ["Quelle", "Erfasster Umfang", "Bewertung"],
            [
                [
                    "Prism Central",
                    f"{len(snapshot.security_policies)} Policies / "
                    f"{sum(len(p.rules) for p in snapshot.security_policies)} Regeln",
                    "Teilfehler gemeldet"
                    if flow_errors
                    else (
                        "Daten vorhanden"
                        if snapshot.security_policies
                        else "Keine Policy-Daten im Snapshot"
                    ),
                ],
                [
                    "NutaFlow-Projekt",
                    f"{len(nf.flow_policies) if nf else 0} Policies / "
                    f"{len(nf.flow_rules) if nf else 0} Regeln",
                    (
                        f"{nf.flow_unrecognized_count} nicht vollständig interpretiert"
                        if nf and nf.flow_unrecognized_count
                        else "Importiert"
                        if nf
                        else "Nicht verknüpft"
                    ),
                ],
            ],
            [1.1, 1.2, 2.1],
        )
    )
    if flow_errors:
        blocks.append(Paragraph("Sammlungsfehler: " + "; ".join(e.message for e in flow_errors)))
    blocks.append(
        Paragraph(
            "Eine leere Liste beweist keine deaktivierte Flow-Funktion. Quellen können sich "
            "überschneiden; die Zahlen werden deshalb nicht als eindeutige "
            "Gesamtzahl interpretiert."
        )
    )

    blocks += [Heading("Betriebsüberblick und Übergabe")]
    states = Counter(r.state.upper() for r in records)
    actions = Counter(r.action.upper() for r in records)
    blocks.append(
        Table(
            ["Kennzahl", "Stand", "Einordnung"],
            [
                [
                    "ENFORCE / MONITOR",
                    f"{states['ENFORCE']} / {states['MONITOR']}",
                    "Regelzuordnung im Snapshot",
                ],
                [
                    "ALLOW / DENY",
                    f"{actions['ALLOW']} / {actions['DENY']}",
                    "Konfigurierte Aktionen",
                ],
                [
                    "Unklare Interpretation",
                    str(sum(not r.interpreted for r in records)),
                    "Manuelle Prüfung erforderlich",
                ],
            ],
            [1.2, 0.8, 2],
        )
    )
    blocks.append(
        Paragraph(
            "Übergabeprüfung je Regel: Ist die Gegenstelle eindeutig, sind Dienst und Aktion "
            "erfasst und ist der gewünschte Zustand fachlich bestätigt? Ein Snapshot enthält "
            "keinen Nachweis für Traffic-Tests oder Freigaben."
        )
    )
    if records:
        blocks.append(
            Table(
                ["Policy / Regel", "Dokumentiert", "Technischer Test", "Fachliche Freigabe"],
                [
                    [
                        f"{r.policy} / {r.key.rsplit(':', 1)[-1]}",
                        "Prüfen"
                        if not r.interpreted
                        or "Unbekannt" in (r.source, r.target, r.service, r.action)
                        else "Ja",
                        "Offen",
                        "Offen",
                    ]
                    for r in records
                ],
                [2.2, 0.8, 0.9, 0.9],
            )
        )
    return blocks
