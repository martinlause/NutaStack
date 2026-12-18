"""Storage overviews from explicit pool and container relationships only."""

from __future__ import annotations

from app.models.snapshot import NutaFlowDiagram, Snapshot
from app.nutaflow.diagram import diagram_language
from app.renderers.i18n import tr
from app.renderers.schematics import count_label, Sheet, chunks, INK, TEAL, MUTED, WHITE, LINE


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
        ids = {p.uuid for p in pools if p.uuid}
        disks = [d for h in cluster.hosts for d in h.disks]
        title = tr(language, "Storage-Übersicht", "Storage overview", "Resumen de storage")
        missing = tr(
            language, "Keine Pool-Zuordnung gemeldet", "No pool assignment reported", "Sin asignación de pool informada"
        )
        for pool in [*pools, None]:
            linked = [
                c
                for c in containers
                if (pool.uuid and c.storage_pool_uuid == pool.uuid if pool else c.storage_pool_uuid not in ids)
            ]
            if not linked and pool is None:
                continue
            for page, group in enumerate(chunks(linked or [None], 8)):
                suffix = f" · {page + 1}/{(len(linked) + 7) // 8}" if len(linked) > 8 else ""
                height = max(440, 150 + len(group) * 79)
                s = Sheet(
                    f"{title} / {cluster.name}" + suffix,
                    height,
                    language,
                    "storage",
                    TEAL,
                    count_label(len(linked), "Container", language),
                )
                mid = (height + 88) // 2
                s.box(24, 112, 418, height - 136, WHITE, LINE)
                if pool:
                    s.text(46, 143, pool.name, 375, 21, INK, True)
                    cap, used = pool.capacity_bytes, pool.used_bytes
                    valid = cap and cap > 0 and used is not None and 0 <= used <= cap
                    rect = (124, 2 * mid - 160, 444, 2 * mid + 160)
                    s.d.ellipse(rect, outline="#DFEBEF", width=30)
                    if valid and used:
                        s.d.arc(rect, -90, -90 + 360 * used / cap, TEAL, width=30)
                    s.text(142, mid, f"{used / cap:.0%}" if valid else "—", 126, 28, TEAL, True)
                    s.text(248, mid - 48, tr(language, "Belegt", "Used", "Usado"), 174, 16, MUTED)
                    s.text(248, mid - 21, _capacity(used), 174, 21, INK, True)
                    s.text(248, mid + 23, tr(language, "Kapazität", "Capacity", "Capacidad"), 174, 16, MUTED)
                    s.text(248, mid + 50, _capacity(cap), 174, 21, INK, True)
                    count = pool.disk_count
                    if count is None and pool.uuid and any(d.storage_pool_uuid for d in disks):
                        count = sum(d.storage_pool_uuid == pool.uuid for d in disks)
                    s.text(46, height - 54, f"Disks   /   {count if count is not None else '—'}", 360, 18, MUTED, True)
                else:
                    s.icon("storage", 46, mid - 60, MUTED)
                    s.text(46, mid + 10, missing, 380, 18, MUTED, True)
                for i, c in enumerate(group):
                    y = mid - (len(group) - 1) * 39.5 + 79 * i
                    if pool and c:
                        s.wire([(442, mid), (484, mid), (484, y), (528, y)], TEAL)
                    s.box(530, y - 33, 646, 66, WHITE, LINE)
                    if not c:
                        s.text(550, y, missing, 600, 18, MUTED)
                        continue
                    s.icon("storage", 548, y - 18, TEAL)
                    s.text(604, y, c.name, 332, 19, INK, True)
                    s.text(1050, y, _capacity(c.capacity_bytes), 110, 16, MUTED, right=True)
                    s.box(1068, y - 18, 90, 36, "#E3F5F1", radius=8)
                    s.text(1084, y, f"RF {c.replication_factor or '—'}", 68, 17, TEAL, True)
                result.append(s.finish())
    return result
