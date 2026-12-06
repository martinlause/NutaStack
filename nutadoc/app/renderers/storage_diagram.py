"""Storage overviews from explicit pool and container relationships only."""

from __future__ import annotations

from PIL import Image, ImageDraw

from app.models.snapshot import NutaFlowDiagram, Snapshot
from app.nutaflow.diagram import _font, _png, diagram_language
from app.renderers.i18n import tr


def _fit(draw: ImageDraw.ImageDraw, text: str, width: int, font: object) -> str:
    value = " ".join(text.split()) or "—"
    while len(value) > 1 and draw.textlength(value, font=font) > width:
        value = value[:-2].rstrip("…") + "…"
    return value


def _capacity(value: int | None) -> str:
    if value is None or value < 0:
        return "—"
    if value >= 1024**4:
        return f"{value / 1024**4:.1f} TiB"
    return f"{value / 1024**3:.1f} GiB"


def render_storage_overviews(snapshot: Snapshot, *, language: str = "de") -> list[NutaFlowDiagram]:
    language = diagram_language(language)
    result: list[NutaFlowDiagram] = []
    for cluster in sorted(snapshot.clusters, key=lambda item: (item.name, item.uuid)):
        pools = sorted(cluster.storage_pools, key=lambda item: (item.name, item.uuid))
        containers = sorted(cluster.storage_containers, key=lambda item: (item.name, item.uuid))
        if not pools and not containers:
            continue
        pool_ids = {pool.uuid for pool in pools}
        unassigned = [c for c in containers if c.storage_pool_uuid not in pool_ids]
        rows = len(pools) + bool(unassigned)
        width, height = 1200, 115 + rows * 144
        image = Image.new("RGB", (width, height), "#f5f6f8")
        draw = ImageDraw.Draw(image)
        title_font = _font(23, bold=True, cjk=language == "zh")
        label_font = _font(16, bold=True, cjk=language == "zh")
        body_font = _font(13, cjk=language == "zh")
        small_font = _font(11, cjk=language == "zh")
        title = tr(language, "Storage-Übersicht", "Storage overview", "Resumen de storage")
        draw.text((25, 20), _fit(draw, f"{title} / {cluster.name}", 1150, title_font),
                  fill="#111827", font=title_font)
        note = tr(
            language,
            "Container werden nur bei gemeldeter Pool-UUID verbunden; "
            "Maximalwerte werden nicht addiert.",
            "Containers connect only by reported pool UUID; maximum values are not summed.",
            "Los contenedores solo se conectan por UUID del pool; no se suman los máximos.",
        )
        draw.text((25, 56), _fit(draw, note, 1150, body_font),
                  fill="#64748b", font=body_font)
        disks = [disk for host in cluster.hosts for disk in host.disks]
        for index, pool in enumerate(pools):
            y = 90 + index * 144
            linked = [
                container for container in containers if container.storage_pool_uuid == pool.uuid
            ]
            disk_count = sum(disk.storage_pool_uuid == pool.uuid for disk in disks)
            draw.rounded_rectangle((20, y, 1180, y + 126), radius=10,
                                   fill="#ffffff", outline="#cbd5e1", width=2)
            draw.rounded_rectangle((36, y + 16, 406, y + 109), radius=8, fill="#eef4fa")
            draw.text((50, y + 25), _fit(draw, pool.name, 330, label_font),
                      fill="#111827", font=label_font)
            capacity = pool.capacity_bytes
            used = pool.used_bytes
            valid = (capacity is not None and capacity > 0 and used is not None
                     and 0 <= used <= capacity)
            usage = f"{_capacity(used)} / {_capacity(capacity)}" if valid else tr(
                language, "Nutzung nicht gemeldet", "Usage not reported", "Uso no informado"
            )
            draw.text((50, y + 52), _fit(draw, usage, 330, body_font),
                      fill="#475569", font=body_font)
            if valid:
                draw.rounded_rectangle((50, y + 83, 370, y + 92), radius=4, fill="#dbe4ea")
                if used:
                    draw.rounded_rectangle(
                        (50, y + 83, 50 + max(3, int(320 * used / capacity)), y + 92),
                        radius=4, fill="#0f766e",
                    )
            if linked:
                draw.line((406, y + 63, 432, y + 63), fill="#0f766e", width=3)
            draw.text(
                (448, y + 20),
                tr(
                    language, "Zugeordnete Container", "Linked containers",
                    "Contenedores asociados",
                ),
                fill="#64748b", font=small_font,
            )
            for position, container in enumerate(linked[:3]):
                x = 448 + position * 235
                draw.rounded_rectangle((x, y + 43, x + 220, y + 88), radius=7,
                                       fill="#e6f4f1", outline="#0f766e", width=2)
                draw.text((x + 9, y + 55), _fit(draw, container.name, 200, body_font),
                          fill="#111827", font=body_font)
            if len(linked) > 3:
                draw.text((1150, y + 55), f"+{len(linked) - 3}", fill="#0f766e",
                          font=body_font, anchor="ra")
            if not linked:
                draw.text((448, y + 54), tr(language, "Keine Pool-Zuordnung gemeldet",
                                               "No pool assignment reported",
                                               "Sin asignación de pool informada"),
                          fill="#92400e", font=body_font)
            if pool.disk_count is not None:
                count_label = tr(language, "Gemeldete Disks", "Reported disks", "Discos informados")
                disks_note = f"{count_label}: {pool.disk_count}"
            elif any(disk.storage_pool_uuid for disk in disks):
                count_label = tr(
                    language, "Disks mit dieser Pool-ID", "Disks with this pool ID",
                    "Discos con este ID de pool",
                )
                disks_note = f"{count_label}: {disk_count}"
            else:
                disks_note = tr(
                    language, "Disk-Zuordnung nicht gemeldet", "Disk assignment not reported",
                    "Asignación de discos no informada",
                )
            draw.text((448, y + 100), disks_note,
                      fill="#64748b", font=small_font)
        if unassigned:
            y = 90 + len(pools) * 144
            draw.rounded_rectangle((20, y, 1180, y + 126), radius=10,
                                   fill="#fff7ed", outline="#92400e", width=2)
            unknown = tr(language, "Pool-Zuordnung unbekannt", "Pool assignment unknown",
                         "Asignación de pool desconocida")
            draw.text((38, y + 17), unknown, fill="#92400e", font=label_font)
            names = ", ".join(container.name for container in unassigned)
            draw.text((38, y + 53), _fit(draw, names, 1100, body_font),
                      fill="#111827", font=body_font)
            draw.text((38, y + 94), f"{len(unassigned)} Container", fill="#64748b",
                      font=small_font)
        source = pools[0].source if pools else containers[0].source
        draw.text((25, height - 19),
                  f"{source.namespace} {source.api_version} / {source.collected_at.isoformat()}",
                  fill="#64748b", font=small_font)
        result.append(NutaFlowDiagram(title=f"{title} / {cluster.name}",
                                      png_base64=_png(image), width=width, height=height))
    return result
