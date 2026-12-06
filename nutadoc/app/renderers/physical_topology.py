"""Deterministic physical-link diagram from reported host NIC neighbors."""

from __future__ import annotations

# ruff: noqa: E501
from textwrap import wrap

from PIL import Image, ImageDraw

from app.models.snapshot import NutaFlowDiagram, Snapshot
from app.nutaflow.diagram import _font, _png, diagram_language
from app.renderers.i18n import tr


def _fit(draw: ImageDraw.ImageDraw, text: str, width: int, font: object) -> str:
    value = " ".join(text.split()) or "—"
    while len(value) > 1 and draw.textlength(value, font=font) > width:
        value = value[:-2].rstrip("…") + "…"
    return value


def render_node_port_layout(snapshot: Snapshot, *, language: str = "de") -> NutaFlowDiagram | None:
    """Show reported physical NICs as host port rows, without guessing cabling."""
    hosts = [
        (cluster.name, host)
        for cluster in sorted(snapshot.clusters, key=lambda item: (item.name, item.uuid))
        for host in sorted(cluster.hosts, key=lambda item: (item.name, item.uuid))
        if host.physical_nics is not None
    ]
    if not hosts:
        return None
    language = diagram_language(language)
    title = tr(language, "Node-Port-Übersicht", "Node port overview", "Puertos de los nodos")
    unknown = tr(language, "Status unbekannt", "Status unknown", "Estado desconocido")
    collected = tr(language, "Erfasst", "Collected", "Recopilado")
    width = 1200
    heights = [118 + 91 * max(1, (len(host.physical_nics or []) + 5) // 6) for _, host in hosts]
    height = 88 + sum(heights) + 16 * (len(hosts) - 1)
    image = Image.new("RGB", (width, height), "#f5f6f8")
    draw = ImageDraw.Draw(image)
    title_font = _font(23, bold=True, cjk=language == "zh")
    label_font = _font(15, bold=True, cjk=language == "zh")
    detail_font = _font(12, cjk=language == "zh")
    draw.text((25, 20), title, fill="#111827", font=title_font)
    y = 70
    for (cluster_name, host), panel_height in zip(hosts, heights, strict=True):
        draw.rounded_rectangle((20, y, 1180, y + panel_height), radius=12,
                               fill="#ffffff", outline="#cbd5e1", width=2)
        draw.rounded_rectangle((20, y, 28, y + panel_height), radius=3, fill="#0f766e")
        draw.text((44, y + 15), _fit(draw, f"{cluster_name} / {host.name}", 650, label_font),
                  fill="#111827", font=label_font)
        nics = sorted(host.physical_nics or [], key=lambda nic: (nic.name, nic.uuid))
        stamp = nics[0].source.collected_at.isoformat() if nics else host.source.collected_at.isoformat()
        draw.text((1150, y + 17), f"{collected}: {stamp}", fill="#64748b",
                  font=detail_font, anchor="ra")
        if not nics:
            draw.text((44, y + 78), tr(language, "Keine NICs gemeldet", "No NICs reported",
                                      "No se informaron NIC"), fill="#92400e", font=detail_font)
        for index, nic in enumerate(nics):
            column, row = index % 6, index // 6
            x, top = 44 + column * 187, y + 53 + row * 91
            status = (nic.interface_status or "").upper()
            color = "#0f766e" if status in {"UP", "CONNECTED"} else (
                "#92400e" if status in {"DOWN", "DISCONNECTED"} else "#64748b"
            )
            draw.rounded_rectangle((x, top, x + 172, top + 73), radius=8,
                                   fill="#eef6f5", outline=color, width=2)
            draw.ellipse((x + 12, top + 13, x + 22, top + 23), fill=color)
            draw.text((x + 30, top + 9), _fit(draw, nic.name or nic.uuid, 130, label_font),
                      fill="#111827", font=label_font)
            speed = f"{nic.link_speed_kbps / 1_000_000:g} Gb/s" if nic.link_speed_kbps else "—"
            draw.text((x + 12, top + 40), _fit(draw, f"{speed} / {status or unknown}",
                                            148, detail_font), fill="#475569", font=detail_font)
        y += panel_height + 16
    return NutaFlowDiagram(title=title, png_base64=_png(image), width=width, height=height)


def render_cabling_overviews(snapshot: Snapshot, *, language: str = "de") -> list[NutaFlowDiagram]:
    """Group only confirmed LLDP/CDP links by switch; keep unknown NICs separate."""
    language = diagram_language(language)
    diagrams: list[NutaFlowDiagram] = []
    for cluster in sorted(snapshot.clusters, key=lambda item: (item.name, item.uuid)):
        hosts = [host for host in sorted(cluster.hosts, key=lambda item: (item.name, item.uuid))
                 if host.physical_nics]
        if not hosts:
            continue
        switches = sorted({
            nic.switch_device_id for host in hosts for nic in host.physical_nics or []
            if nic.switch_device_id and nic.switch_port_id
        })
        unknown_label = tr(language, "Nachbar unbekannt", "Neighbor unknown",
                           "Vecino desconocido")
        columns = [*switches, unknown_label]
        width = max(1200, 230 + 290 * len(columns))
        height = 152 + 92 * len(hosts)
        image = Image.new("RGB", (width, height), "#f5f6f8")
        draw = ImageDraw.Draw(image)
        title = tr(language, "Verkabelungsübersicht", "Cabling overview",
                   "Resumen del cableado") + f" / {cluster.name}"
        title_font = _font(23, bold=True, cjk=language == "zh")
        label_font = _font(14, bold=True, cjk=language == "zh")
        small = _font(11, cjk=language == "zh")
        draw.text((25, 20), _fit(draw, title, width - 50, title_font),
                  fill="#111827", font=title_font)
        draw.text((25, 56), tr(
            language, "Nur gemeldete Switchports gelten als bestätigte Verbindung.",
            "Only reported switch ports count as confirmed links.",
            "Solo los puertos informados son enlaces confirmados."
        ), fill="#64748b", font=small)
        for index, switch in enumerate(columns):
            x = 225 + index * 290
            known = index < len(switches)
            color = "#0f766e" if known else "#92400e"
            fill = "#e6f4f1" if known else "#fff7ed"
            draw.rounded_rectangle((x, 82, x + 270, 125), radius=8,
                                   fill=fill, outline=color, width=2)
            draw.text((x + 12, 93), _fit(draw, switch, 246, label_font),
                      fill=color, font=label_font)
        for row, host in enumerate(hosts):
            top = 143 + row * 92
            draw.rounded_rectangle((20, top, 205, top + 70), radius=8,
                                   fill="#ffffff", outline="#cbd5e1", width=2)
            draw.text((34, top + 20), _fit(draw, host.name, 155, label_font),
                      fill="#111827", font=label_font)
            nics = host.physical_nics or []
            for index, switch in enumerate(columns):
                if index < len(switches):
                    linked = [f"{nic.name} → {nic.switch_port_id}" for nic in nics
                              if nic.switch_device_id == switch and nic.switch_port_id]
                else:
                    linked = [nic.name for nic in nics
                              if not (nic.switch_device_id and nic.switch_port_id)]
                if not linked:
                    continue
                x = 225 + index * 290
                color = "#0f766e" if index < len(switches) else "#92400e"
                draw.rounded_rectangle((x, top, x + 270, top + 70), radius=8,
                                       fill="#ffffff", outline=color, width=2)
                draw.text((x + 10, top + 22), _fit(draw, ", ".join(linked), 250, small),
                          fill=color, font=small)
        diagrams.append(NutaFlowDiagram(
            title=title, png_base64=_png(image), width=width, height=height
        ))
    return diagrams


def render_site_rack_overview(snapshot: Snapshot, *, language: str = "de") -> NutaFlowDiagram | None:
    """Visualize only the manually entered site and rack notes of this snapshot."""
    site = snapshot.metadata.site.strip()
    racks = snapshot.metadata.rack_details.strip()
    if not site and not racks:
        return None
    language = diagram_language(language)
    title = tr(
        language,
        "Standort- und Rackübersicht",
        "Site and rack overview",
        "Resumen de sitio y racks",
    )
    source = tr(
        language,
        "Manuelle Dokumentangabe",
        "Manually entered document data",
        "Dato introducido manualmente",
    )
    site_label = tr(language, "Standort", "Site", "Sitio")
    rack_label = tr(language, "Rack und Positionen", "Rack and positions", "Rack y posiciones")
    missing = tr(language, "Nicht angegeben", "Not specified", "No especificado")
    site_line = wrap(site or missing, width=92, break_long_words=True, max_lines=1, placeholder="…")[0]
    rack_lines = wrap(racks or missing, width=92, break_long_words=True, max_lines=6, placeholder="…")
    height = 190 + 25 * len(rack_lines)
    image = Image.new("RGB", (1200, height), "#f5f6f8")
    draw = ImageDraw.Draw(image)
    draw.text((25, 20), title, fill="#111827", font=_font(23, bold=True, cjk=language == "zh"))
    draw.text((25, 56), source, fill="#64748b", font=_font(13, cjk=language == "zh"))
    draw.rounded_rectangle((20, 85, 1180, height - 20), radius=8, fill="#ffffff")
    label_font = _font(15, bold=True, cjk=language == "zh")
    body_font = _font(15, cjk=language == "zh")
    draw.text((35, 105), site_label, fill="#64748b", font=label_font)
    draw.text((245, 105), site_line, fill="#111827", font=body_font)
    draw.text((35, 145), rack_label, fill="#64748b", font=label_font)
    for index, line in enumerate(rack_lines):
        draw.text((245, 145 + 25 * index), line, fill="#111827", font=body_font)
    return NutaFlowDiagram(title=title, png_base64=_png(image), width=1200, height=height)


def render_physical_topology(snapshot: Snapshot, *, language: str = "de") -> NutaFlowDiagram | None:
    rows = [
        (
            cluster.name,
            host.name,
            nic.name,
            nic.switch_device_id,
            nic.switch_port_id,
            nic.discovery_protocol,
            nic.source.collected_at.isoformat(),
        )
        for cluster in sorted(snapshot.clusters, key=lambda item: (item.name, item.uuid))
        for host in sorted(cluster.hosts, key=lambda item: (item.name, item.uuid))
        for nic in sorted(host.physical_nics or [], key=lambda item: (item.name, item.uuid))
    ]
    if not rows:
        return None

    language = diagram_language(language)
    width, line_height = 1200, 68
    height = 88 + len(rows) * line_height
    image = Image.new("RGB", (width, height), "#f5f6f8")
    draw = ImageDraw.Draw(image)
    title = tr(
        language,
        "Physische Netzwerktopologie",
        "Physical network topology",
        "Topología física de red",
    )
    header = _font(23, bold=True, cjk=language == "zh")
    font = _font(15, cjk=language == "zh")
    draw.text((25, 20), title, fill="#111827", font=header)
    for index, (cluster, host, nic, switch, port, protocol, timestamp) in enumerate(rows):
        y = 70 + index * line_height
        draw.rounded_rectangle((20, y, width - 20, y + 56), radius=8, fill="#ffffff")
        draw.text((34, y + 7), f"{cluster} / {host} / {nic}", fill="#111827", font=font)
        if switch and port:
            neighbor = f"{switch} / {port}"
            color = "#0f766e"
        else:
            neighbor = tr(language, "Nachbar unbekannt", "Neighbor unknown", "Vecino desconocido")
            color = "#92400e"
        draw.line((480, y + 29, 555, y + 29), fill=color, width=3)
        draw.text((565, y + 7), neighbor, fill=color, font=font)
        detail = f"{protocol or '—'} · {timestamp}"
        draw.text((565, y + 31), detail, fill="#64748b", font=_font(11, cjk=language == "zh"))
    return NutaFlowDiagram(title=title, png_base64=_png(image), width=width, height=height)


def render_virtual_topology(snapshot: Snapshot, *, language: str = "de") -> NutaFlowDiagram | None:
    """Layer cluster subnets and confirmed vSwitch-to-host uplinks without false edges."""
    switches = sorted(snapshot.networking.virtual_switches, key=lambda item: (item.name, item.uuid))
    if not switches:
        return None
    language = diagram_language(language)
    if not any(switch.host_uplinks for switch in switches):
        return None
    width = 1200
    subnets = sorted(snapshot.networking.subnets, key=lambda item: (item.name, item.uuid))
    shown_subnets = subnets[:12]
    subnet_rows = (len(shown_subnets) + 3) // 4
    subnet_height = 50 + subnet_rows * 78 if shown_subnets else 0
    switch_heights = [148 + 100 * max(1, (len(switch.host_uplinks) + 3) // 4)
                      for switch in switches]
    height = 82 + subnet_height + sum(switch_heights) + 18 * (len(switches) - 1)
    image = Image.new("RGB", (width, height), "#f5f6f8")
    draw = ImageDraw.Draw(image)
    title = tr(
        language,
        "Virtuelle Netzwerktopologie",
        "Virtual network topology",
        "Topología virtual de red",
    )
    draw.text((25, 20), title, fill="#111827", font=_font(23, bold=True, cjk=language == "zh"))
    label_font = _font(15, bold=True, cjk=language == "zh")
    font = _font(13, cjk=language == "zh")
    small = _font(11, cjk=language == "zh")
    y = 70
    if shown_subnets:
        draw.rounded_rectangle((20, y, 1180, y + subnet_height - 10), radius=10,
                               fill="#ffffff", outline="#cbd5e1", width=2)
        note = tr(language, "Cluster-Subnetze; direkte Switch-Zuordnung nicht gemeldet",
                  "Cluster subnets; direct switch assignment not reported",
                  "Subredes del clúster; asignación al switch no indicada")
        draw.text((38, y + 12), _fit(draw, note, 1120, font), fill="#64748b", font=font)
        for index, subnet in enumerate(shown_subnets):
            col, row = index % 4, index // 4
            x, top = 38 + 282 * col, y + 42 + 78 * row
            draw.rounded_rectangle((x, top, x + 268, top + 64), radius=8,
                                   fill="#eef4fa", outline="#0369a1", width=2)
            draw.text((x + 12, top + 8), _fit(draw, subnet.name, 240, label_font),
                      fill="#111827", font=label_font)
            detail = f"VLAN {subnet.vlan_id if subnet.vlan_id is not None else '?'}"
            if subnet.ip_prefix:
                detail += f" / {subnet.ip_prefix}"
            draw.text((x + 12, top + 37), _fit(draw, detail, 240, small),
                      fill="#475569", font=small)
        if len(subnets) > len(shown_subnets):
            draw.text((1145, y + 14), f"+{len(subnets) - len(shown_subnets)}",
                      fill="#64748b", font=small, anchor="ra")
        y += subnet_height
    host_names = {host.uuid: host.name for cluster in snapshot.clusters for host in cluster.hosts}
    cluster_names = {cluster.uuid: cluster.name for cluster in snapshot.clusters}
    for switch, panel_height in zip(switches, switch_heights, strict=True):
        draw.rounded_rectangle((20, y, 1180, y + panel_height - 16), radius=10,
                               fill="#ffffff", outline="#cbd5e1", width=2)
        draw.rounded_rectangle((38, y + 18, 1162, y + 72), radius=8, fill="#0369a1")
        draw.text((54, y + 28), _fit(draw, switch.name, 400, label_font),
                  fill="#ffffff", font=label_font)
        mode = switch.bond_mode or tr(language, "Bond-Modus unbekannt", "Bond mode unknown",
                                      "Modo de enlace desconocido")
        draw.text((1140, y + 31), _fit(draw, mode, 560, font),
                  fill="#ffffff", font=font, anchor="ra")
        uplinks = sorted(switch.host_uplinks,
                         key=lambda item: (item.cluster_uuid or "", item.host_uuid or ""))
        for index, uplink in enumerate(uplinks):
            col, row = index % 4, index // 4
            x, top = 42 + 282 * col, y + 100 + 100 * row
            if row == 0:
                draw.line((x + 130, y + 72, x + 130, top), fill="#0f766e", width=2)
            draw.rounded_rectangle((x, top, x + 260, top + 74), radius=8,
                                   fill="#eef6f5", outline="#0f766e", width=2)
            host = host_names.get(uplink.host_uuid or "", uplink.host_uuid or "—")
            cluster = cluster_names.get(uplink.cluster_uuid or "", "")
            draw.text((x + 10, top + 8), _fit(draw, f"{cluster} / {host}" if cluster else host,
                                             240, label_font), fill="#111827", font=label_font)
            nic_text = ", ".join(uplink.uplinks) or tr(
                language, "Uplink unbekannt", "Uplink unknown", "Enlace desconocido"
            )
            draw.text((x + 10, top + 41), _fit(draw, nic_text, 240, font),
                      fill="#475569", font=font)
        draw.text((38, y + panel_height - 36),
                  f"{switch.source.namespace} {switch.source.api_version} / "
                  f"{switch.source.collected_at.isoformat()}", fill="#64748b", font=small)
        y += panel_height + 18
    return NutaFlowDiagram(title=title, png_base64=_png(image), width=width, height=height)


def render_dr_topology(snapshot: Snapshot, *, language: str = "de") -> NutaFlowDiagram | None:
    """Show only remote sites explicitly reported for a cluster by Prism Element."""
    rows = [
        (cluster.name, site.name, site.source.collected_at.isoformat())
        for cluster in sorted(snapshot.clusters, key=lambda item: (item.name, item.uuid))
        for site in sorted(
            cluster.data_protection.remote_sites if cluster.data_protection else [],
            key=lambda item: item.name,
        )
    ]
    if not rows:
        return None
    language = diagram_language(language)
    width, line_height = 1200, 68
    height = 88 + len(rows) * line_height
    image = Image.new("RGB", (width, height), "#f5f6f8")
    draw = ImageDraw.Draw(image)
    title = tr(language, "DR-Standorte", "DR sites", "Sitios de recuperación")
    draw.text((25, 20), title, fill="#111827", font=_font(23, bold=True, cjk=language == "zh"))
    font = _font(15, cjk=language == "zh")
    small = _font(11, cjk=language == "zh")
    for index, (cluster, site, timestamp) in enumerate(rows):
        y = 70 + index * line_height
        draw.rounded_rectangle((20, y, width - 20, y + 56), radius=8, fill="#ffffff")
        draw.text((34, y + 18), cluster, fill="#111827", font=font)
        draw.line((480, y + 29, 555, y + 29), fill="#0369a1", width=3)
        draw.text((565, y + 7), site, fill="#0369a1", font=font)
        draw.text((565, y + 31), timestamp, fill="#64748b", font=small)
    return NutaFlowDiagram(title=title, png_base64=_png(image), width=width, height=height)


def physical_topology_svg(snapshot: Snapshot, *, language: str = "de") -> str | None:
    """Editable vector view of exactly the reported physical neighbor links."""
    from xml.sax.saxutils import escape

    rows = [
        (
            cluster.name,
            host.name,
            nic.name,
            nic.switch_device_id,
            nic.switch_port_id,
            nic.discovery_protocol,
            nic.source.collected_at.isoformat(),
        )
        for cluster in sorted(snapshot.clusters, key=lambda item: (item.name, item.uuid))
        for host in sorted(cluster.hosts, key=lambda item: (item.name, item.uuid))
        for nic in sorted(host.physical_nics or [], key=lambda item: (item.name, item.uuid))
    ]
    if not rows:
        return None
    title = tr(
        language,
        "Physische Netzwerktopologie",
        "Physical network topology",
        "Topología física de red",
    )
    height = 88 + 68 * len(rows)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="{height}" viewBox="0 0 1200 {height}">',
        f'<rect width="1200" height="{height}" fill="#f5f6f8"/>',
        f'<text x="25" y="42" fill="#111827" font-size="23" font-family="sans-serif">{escape(title)}</text>',
    ]
    for index, (cluster, host, nic, switch, port, protocol, timestamp) in enumerate(rows):
        y = 70 + index * 68
        known = bool(switch and port)
        target = (
            f"{switch} / {port}"
            if known
            else tr(language, "Nachbar unbekannt", "Neighbor unknown", "Vecino desconocido")
        )
        color = "#0f766e" if known else "#92400e"
        parts.extend(
            [
                f'<rect x="20" y="{y}" width="1160" height="56" rx="8" fill="white"/>',
                f'<text x="34" y="{y + 27}" fill="#111827" font-size="15" font-family="sans-serif">{escape(f"{cluster} / {host} / {nic}")}</text>',
                f'<path d="M480 {y + 29} H555" stroke="{color}" stroke-width="3"/>',
                f'<text x="565" y="{y + 27}" fill="{color}" font-size="15" font-family="sans-serif">{escape(target)}</text>',
                f'<text x="565" y="{y + 46}" fill="#64748b" font-size="11" font-family="sans-serif">{escape(f"{protocol or '—'} · {timestamp}")}</text>',
            ]
        )
    return "\n".join([*parts, "</svg>"])
