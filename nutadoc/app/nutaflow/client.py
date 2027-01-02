"""Client for the NutaFlow integration -- Phase 3b (see docs/phasenplan.md).

Only usable in `server` mode: NutaFlow is reachable exclusively inside the
cluster, and this client authenticates by forwarding NutaDoc's own incoming
X-Forwarded-User header (set by the shared Traefik forwardauth middleware) --
NutaDoc never implements its own login for this, see app/api/nutaflow.py for
where that header is read and required.

Only the specific matrix/flow fields are ever copied out of a NutaFlow project
(see _map_project_data below) -- never the raw project `data` blob, which also
carries IPMI/cluster credentials NutaFlow stores by design (see its own
projectJson() comment) but NutaDoc's own "Credentials nur im RAM" guardrail
forbids surfacing.
"""

from __future__ import annotations

import base64
import io
import re
from datetime import datetime
from typing import Any

import httpx
import resvg_py
from PIL import Image
from pydantic import BaseModel

from app.collectors.base import Clock, utcnow
from app.models.snapshot import (
    FirewallMatrixRow,
    FirewallMatrixVlanRow,
    NutaFlowData,
    NutaFlowDiagram,
    NutaFlowRackCable,
    NutaFlowRackDevice,
    SourceInfo,
)
from app.nutaflow.errors import (
    NutaFlowAuthError,
    NutaFlowNetworkError,
    NutaFlowNotFoundError,
    NutaFlowResponseError,
)
from app.nutaflow.flow import map_flow, records, text

_TIMEOUT = 10.0
_NAMESPACE = "nutaflow"
_DIAGRAM_SCALE = 2.0
_DIAGRAM_EXPORT_COLORS = {
    "bg": "#f5f6f8", "panel": "#ffffff", "panel2": "#eef1f5",
    "text": "#111827", "text2": "#334155", "muted": "#64748b",
    "border": "#e2e8f0", "border2": "#cbd5e1", "hover": "#e5e9ef",
    "brand-text": "#0f766e", "brand2-text": "#0369a1",
    "warn-text": "#92400e", "err-text": "#b91c1c", "ok-text": "#15803d",
    "brand": "#0f766e", "brand2": "#0369a1",
    "warn": "#92400e", "err": "#b91c1c", "ok": "#15803d",
}
_CSS_VAR = re.compile(r"var\(--([a-zA-Z0-9-]+)(?:\s*,\s*([^)]*))?\)")
_FONT_FAMILY = re.compile(r'font-family="([^"]+)"')


def _resolve_diagram_colors(svg: str) -> str:
    """Give legacy NutaFlow SVGs concrete Office-safe colors before resvg renders them."""
    return _CSS_VAR.sub(
        lambda match: _DIAGRAM_EXPORT_COLORS.get(match.group(1), match.group(2) or match.group(0)),
        svg,
    )


def _prepare_diagram_svg(svg: str) -> str:
    """Use standalone colors and fonts available in the server container."""
    colored = _resolve_diagram_colors(svg)

    def available_font(match: re.Match[str]) -> str:
        family = match.group(1)
        if "ui-monospace" in family or "monospace" in family:
            return 'font-family="DejaVu Sans Mono"'
        if "system-ui" in family or "sans-serif" in family:
            return 'font-family="DejaVu Sans"'
        return match.group(0)

    return _FONT_FAMILY.sub(available_font, colored)


def _rasterize_diagram(title: str, svg: str) -> NutaFlowDiagram | None:
    """Rasterize one of NutaFlow's own diagram SVGs (projectJson()'s diagramSvgs field) to
    PNG. NutaDoc shows exactly the diagram NutaFlow itself draws for this project -- not a
    reinterpretation from the raw matrix rows -- so the report matches what a colleague
    already saw and exported in NutaFlow."""
    if not title or not svg:
        return None
    png_bytes = bytes(resvg_py.svg_to_bytes(
        svg_string=_prepare_diagram_svg(svg), zoom=_DIAGRAM_SCALE
    ))
    width, height = Image.open(io.BytesIO(png_bytes)).size
    return NutaFlowDiagram(
        title=title,
        png_base64=base64.b64encode(png_bytes).decode("ascii"),
        width=width,
        height=height,
    )


class NutaFlowProjectSummary(BaseModel):
    id: str
    name: str
    username: str
    updated_at: datetime


async def _request(
    method: str,
    base_url: str,
    path: str,
    forwarded_user: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> httpx.Response:
    url = f"{base_url}{path}"
    headers = {"X-Forwarded-User": forwarded_user}
    async with httpx.AsyncClient(timeout=_TIMEOUT, transport=transport) as client:
        try:
            return await client.request(method, url, headers=headers)
        except httpx.ConnectError as exc:
            raise NutaFlowNetworkError(f"NutaFlow ({base_url}) nicht erreichbar.") from exc
        except httpx.TimeoutException as exc:
            raise NutaFlowNetworkError(
                f"Zeitüberschreitung bei NutaFlow ({base_url}, keine Antwort nach {_TIMEOUT:.0f}s)."
            ) from exc


def _raise_for_status(resp: httpx.Response, *, context: str) -> None:
    if resp.status_code == 401:
        raise NutaFlowAuthError("NutaFlow hat den weitergereichten Benutzer abgelehnt.")
    if resp.status_code == 404:
        raise NutaFlowNotFoundError(f"{context} nicht gefunden.")
    if resp.status_code >= 400:
        raise NutaFlowResponseError(
            f"NutaFlow antwortete bei {context} mit Status {resp.status_code}.",
            resp.status_code,
        )


async def list_projects(
    base_url: str,
    forwarded_user: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[NutaFlowProjectSummary]:
    resp = await _request("GET", base_url, "/api/projects", forwarded_user, transport=transport)
    _raise_for_status(resp, context="Projekt-Liste")
    return [NutaFlowProjectSummary.model_validate(p) for p in resp.json()]


async def get_project_data(
    base_url: str,
    project_id: str,
    forwarded_user: str,
    *,
    clock: Clock = utcnow,
    transport: httpx.AsyncBaseTransport | None = None,
) -> NutaFlowData:
    """Fetch one project and map ONLY its matrix/flow fields into NutaFlowData --
    never the raw `data` blob (see module docstring)."""
    resp = await _request(
        "GET", base_url, f"/api/projects/{project_id}", forwarded_user, transport=transport
    )
    _raise_for_status(resp, context=f"Projekt {project_id}")
    try:
        return _map_project_data(resp.json(), clock=clock)
    except (ValueError, TypeError, AttributeError):
        raise NutaFlowResponseError(
            "Das NutaFlow-Projekt hat ein ungültiges Datenformat.", 502
        ) from None


def _map_rack(data: dict[str, Any]) -> tuple[list[NutaFlowRackDevice], list[NutaFlowRackCable]]:
    devices: list[NutaFlowRackDevice] = []
    cables: list[NutaFlowRackCable] = []
    environments = records(data.get("environments")) or [{"snapshot": data}]
    for env in environments:
        name = text(env.get("name"))
        snapshot = env.get("snapshot")
        if not isinstance(snapshot, dict) or not isinstance(snapshot.get("foundation"), dict):
            continue
        foundation = snapshot["foundation"]
        plan = foundation.get("rackPlan")
        chassis = (
            [
                {**device, "name": label}
                for label, device in plan.items()
                if isinstance(device, dict)
            ]
            if isinstance(plan, dict)
            else []
        )
        for device in [*chassis, *records(foundation.get("rackDevices")),
                       *records(foundation.get("rackSharedDevices"))]:
            label = text(device.get("name"))
            devices.append(NutaFlowRackDevice(
                environment=name, name=label, rack=text(device.get("rack")),
                start=str(device.get("start") or ""), height=str(device.get("height") or ""),
                nodes=[name for node in records(device.get("nodes")) if (name := text(node.get("name")))],
            ))
            for node in records(device.get("nodes")):
                for cable in records(node.get("cables")):
                    cables.append(NutaFlowRackCable(
                        environment=name, node=text(node.get("name")) or label,
                        source=text(cable.get("source")), target=text(cable.get("target")),
                        port=str(cable.get("port") or ""), speed=text(cable.get("speed")),
                        status="Angeschlossen" if cable.get("done") is True else "Geplant",
                    ))
    return devices, cables


def _map_project_data(project: dict[str, Any], *, clock: Clock) -> NutaFlowData:
    data = project.get("data") or {}
    if not isinstance(data, dict):
        raise NutaFlowResponseError("Ungültiges NutaFlow-Projektformat.", 422)
    source = SourceInfo(
        namespace=_NAMESPACE,
        api_version=str(data.get("version", "unknown")),
        collected_at=clock(),
    )

    firewall_matrix = [_map_matrix_row(r) for r in records(data.get("firewallMatrixRows"))]
    firewall_matrix_vlan = [_map_vlan_row(r) for r in records(data.get("firewallMatrixVlanRows"))]

    flow_parsed = data.get("flowDiscoveryParsed") or {}
    envelope = data.get("flowDiscoveryRaw") or {}
    if not isinstance(flow_parsed, dict) or not isinstance(envelope, dict):
        raise NutaFlowResponseError("Ungültiges Flow-Datenformat im Projekt.", 422)
    flow = map_flow(envelope, flow_parsed)
    warnings = []
    if "firewallMatrixRows" not in data:
        warnings.append(
            "Dieses Projekt enthält keine gespeicherte Firewall-Matrix. "
            "Bitte in NutaFlow öffnen, die gewünschte Umgebung wählen und erneut "
            "speichern oder als Projekt-JSON exportieren. Danach hier neu laden."
        )
    elif not firewall_matrix:
        warnings.append(
            "Die gespeicherte Firewall-Matrix ist leer. Bitte Produkte, "
            "Endpunkte und Filter in NutaFlow prüfen und das Projekt erneut speichern."
        )
    if not envelope and not flow_parsed:
        warnings.append(
            "Keine Flow-Policies gespeichert. Falls Mikrosegmentierung eingesetzt "
            "wird, Flow Discovery in NutaFlow importieren und speichern oder "
            "den Flow-Export hier separat laden."
        )
    if flow["flow_unrecognized_count"]:
        warnings.append(
            f"{flow['flow_unrecognized_count']} Flow-Regeln sind nicht vollständig "
            "interpretiert und müssen fachlich geprüft werden."
        )
    environments = records(data.get("environments"))
    active = next((e for e in environments if e.get("id") == data.get("activeEnvId")), {})
    if len(environments) > 1:
        warnings.append(
            "Das Projekt enthält mehrere Umgebungen. Die gespeicherte Matrix "
            "beschreibt nur die beim Speichern aktive Umgebung."
        )
    diagram_specs = records(data.get("diagramSvgs"))
    diagrams = [
        d
        for d in (
            _rasterize_diagram(text(spec.get("title")), text(spec.get("svg")))
            for spec in diagram_specs
        )
        if d
    ]
    if not diagram_specs and firewall_matrix:
        warnings.append(
            "Dieses Projekt enthält keine gespeicherten Kommunikationsdiagramme "
            "(erst ab NutaFlow v2.45.0 gespeichert). Bitte in NutaFlow öffnen und "
            "erneut speichern, um die Diagramme zu übernehmen."
        )

    rack_devices, rack_cables = _map_rack(data)
    return NutaFlowData(
        source=source,
        rack_devices=rack_devices,
        rack_cables=rack_cables,
        project_id=text(project.get("id")),
        project_name=text(project.get("name")) or text(data.get("customerName")),
        firewall_matrix=firewall_matrix,
        firewall_matrix_vlan=firewall_matrix_vlan,
        environment_name=text(active.get("name")),
        saved_at=text(data.get("saved")),
        warnings=warnings,
        diagrams=diagrams,
        **flow,
    )


def _map_matrix_row(row: dict[str, Any]) -> FirewallMatrixRow:
    return FirewallMatrixRow(
        product=text(row.get("Product")),
        product_id=text(row.get("ProductId")),
        source=text(row.get("Source")),
        source_type=text(row.get("SourceType")),
        src_vlan=text(row.get("SrcVLAN")),
        destination=text(row.get("Destination")),
        destination_type=text(row.get("DestinationType")),
        dst_vlan=text(row.get("DstVLAN")),
        protocol=text(row.get("Protocol")),
        port=text(row.get("Port")),
        service=text(row.get("Service")),
        notes=text(row.get("Notes")),
    )


def _map_vlan_row(row: dict[str, Any]) -> FirewallMatrixVlanRow:
    return FirewallMatrixVlanRow(
        src_vlan=text(row.get("SrcVLAN")),
        src_service=text(row.get("SrcDienst")),
        dst_vlan=text(row.get("DstVLAN")),
        dst_service=text(row.get("DstDienst")),
        protocol=text(row.get("Protocol")),
        port=text(row.get("Port")),
        service=text(row.get("Service")),
        product=text(row.get("Product")),
        notes=text(row.get("Notes")),
    )
