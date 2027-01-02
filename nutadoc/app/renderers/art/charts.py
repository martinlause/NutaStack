"""The numbers as pictures: page one, storage, failure test, rules, deadlines and changes."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from datetime import date, timedelta

from app.renderers.art import facts
from app.renderers.art.canvas import Canvas, text_width
from app.renderers.art.scenes import _tr, chunks, count, tones, tower

LIGHTS = {"good": ("ok", "check"), "warn": ("warn", "warning"), "bad": ("bad", "cross"), "unknown": ("muted", "question")}


def arc(cx, cy, r, start, end):
    """Path commands for an arc. 0 is at the top, angles in degrees, clockwise."""
    steps = max(1, math.ceil(abs(end - start) / 60))
    commands = []
    a = math.radians(start - 90)
    delta = math.radians((end - start) / steps)
    k = 4 / 3 * math.tan(delta / 4)
    commands.append(("M", cx + r * math.cos(a), cy + r * math.sin(a)))
    for _ in range(steps):
        b = a + delta
        commands.append((
            "C", cx + r * (math.cos(a) - k * math.sin(a)), cy + r * (math.sin(a) + k * math.cos(a)),
            cx + r * (math.cos(b) + k * math.sin(b)), cy + r * (math.sin(b) - k * math.cos(b)),
            cx + r * math.cos(b), cy + r * math.sin(b),
        ))
        a = b
    return commands


def short_names(names):
    """Drop what all names share, but only whole parts such as `RZ-NORD-`."""
    parts = [re.split(r"(?<=[-_.])", name) for name in names]
    while len(parts) > 1 and all(len(p) > 1 for p in parts) and len({p[0] for p in parts}) == 1:
        parts = [p[1:] for p in parts]
    return ["".join(p) for p in parts]


def light(c: Canvas, x, y, status, r=15):
    tone, symbol = LIGHTS[status]
    c.circle(x, y, r, tone if status != "unknown" else "raised")
    c.icon(symbol, x - r * 0.62, y - r * (0.72 if symbol == "warning" else 0.62), r * 1.24, "paper" if status != "unknown" else "muted", 2.6)


def _day(value: date, language: str) -> str:
    return value.strftime("%d.%m.%Y") if language in {"de", "hes", "cs", "pl", "da", "fi", "ro", "uk", "ru", "tr"} else value.isoformat()


# Page one -------------------------------------------------------------------------


def overview(snapshot, *, language="de", accent="", baseline=None, checks=None, used=None):
    """Key figures and traffic lights for readers who only open page one."""
    tr = _tr(language)
    checks = facts.health(snapshot, baseline, tr) if checks is None else checks
    hosts = [h for c in snapshot.clusters for h in c.hosts]
    pools = [p for p in facts.pools(snapshot, baseline) if p.total]
    memory = sum(h.memory_bytes or 0 for h in hosts)
    cores = sum(h.cpu_cores or 0 for h in hosts)
    used, total = used or (sum(p.used for p in pools), sum(p.total for p in pools))
    tiles = [
        ("cluster", len(snapshot.clusters), tr("Cluster", "Clusters", "Clústeres"), count(len(hosts), "Host", "Hosts")),
        ("vm", len(snapshot.vms) if snapshot.vms else "—", tr("Virtuelle Maschinen", "Virtual machines", "Máquinas virtuales"),
         count(sum((v.power_state or "").upper() in facts.ON for v in snapshot.vms), *(tr("läuft", "running", "activa"), tr("laufen", "running", "activas"))) if snapshot.vms else tr("nicht erfasst", "not collected", "no recopilado")),
        ("cpu", cores or "—", tr("CPU-Kerne", "CPU cores", "Núcleos de CPU"), f"{facts.size(memory)} RAM" if memory else "—"),
        ("storage", f"{100 * used / total:.0f} %" if total else "—", tr("Speicher belegt", "Storage used", "Almacenamiento usado"),
         tr("{0} von {1}", "{0} of {1}", "{0} de {1}").format(facts.size(used), facts.size(total)) if total else tr("nicht erfasst", "not collected", "no recopilado")),
    ]
    rows = math.ceil(len(checks) / 2)
    c = Canvas(tr("Lage auf einen Blick", "Status at a glance", "Estado de un vistazo"), 1000, 164 + 46 + rows * 92 + 40, language=language, accent=accent)
    for i, (symbol, number, label, detail) in enumerate(tiles):
        x = i * 254
        c.rect(x, 0, 238, 138, "panel", r=14)
        c.icon(symbol, x + 190, 18, 28, "accent")
        c.text(x + 20, 58, number, 46, "ink", "condensed", width=160, smallest=26)
        c.text(x + 20, 92, label, 16, "ink", "semibold", width=200)
        c.text(x + 20, 115, detail, 15, "muted", width=200)
        if symbol == "storage" and total:
            c.rect(x + 20, 124, 198, 5, "raised", r=2.5)
            c.rect(x + 20, 124, 198 * used / total, 5, "accent", r=2.5)
    tally = Counter(check.status for check in checks)
    y = 184
    at = 0.0
    for status, label in (("bad", tr("handeln", "act", "actuar")), ("warn", tr("beobachten", "watch", "vigilar")), ("good", tr("in Ordnung", "fine", "correcto")), ("unknown", tr("nicht bewertet", "not assessed", "sin evaluar"))):
        if tally[status]:
            light(c, at + 11, y, status, 10)
            at += 30 + c.text(at + 30, y, f"{tally[status]} {label}", 16, "ink", "semibold", mid=True) + 24
    top = 212
    for i, check in enumerate(checks):
        x, y = (i % 2) * 508, top + (i // 2) * 92
        tone = LIGHTS[check.status][0]
        with c.group(f"section:{check.section}", check.area):
            c.rect(x, y, 492, 78, "panel", r=12)
            c.rect(x, y, 6, 78, tone, r=3)
            light(c, x + 36, y + 39, check.status, 16)
            c.text(x + 68, y + 24, check.area, 17, "ink", "semibold", width=410)
            c.paragraph(x + 68, y + 46, check.text, 412, 14.5, "muted", lines=2, leading=1.25)
    c.text(0, c.height - 14, tr("Grundlage sind nur die erfassten Werte vom {0}. Fehlende Werte werden nicht als in Ordnung gezählt.",
                                 "Based only on the values collected on {0}. Missing values never count as fine.",
                                 "Solo valores recopilados el {0}. Los datos ausentes no cuentan como correctos.").format(_day(snapshot.metadata.created_at.date(), language)), 14, "muted", width=1000)
    return c


# Storage ----------------------------------------------------------------------------


def storage(snapshot, *, language="de", accent="", baseline=None):
    """Usage of every cluster, the limit for a rebuild and the forecast."""
    tr = _tr(language)
    palette = tones(snapshot)
    known = [p for p in facts.pools(snapshot, baseline) if p.total]
    today = snapshot.metadata.created_at.date()
    for number, group in enumerate(pages := chunks(known, 4), 1):
        c = Canvas(tr("Speicher und Prognose", "Storage and forecast", "Almacenamiento y pronóstico") + (f" ({number}/{len(pages)})" if len(pages) > 1 else ""),
                   1000, len(group) * 246 + 22, language=language, accent=accent)
        for i, pool in enumerate(group):
            y = i * 246
            tone = palette[pool.cluster.uuid]
            share = 100 * pool.used / pool.total
            state = "bad" if share >= 90 or (pool.limit and pool.used > pool.limit) else "warn" if share >= 75 else "ok"
            with c.group(f"cluster:{pool.cluster.uuid}", pool.cluster.name):
                c.rect(0, y, 1000, 230, "panel", r=14)
                cx, cy, r = 116, y + 122, 68
                c.path(arc(cx, cy, r, 0, 359.9), None, "raised", 20)
                c.path(arc(cx, cy, r, 0, min(359.9, 3.6 * share)), None, tone, 20)
                if pool.limit:
                    a = math.radians(360 * pool.limit / pool.total - 90)
                    c.line((cx + 54 * math.cos(a), cy + 54 * math.sin(a)), (cx + 86 * math.cos(a), cy + 86 * math.sin(a)), stroke="bad", sw=3)
                c.text(cx, cy, f"{share:.0f} %", 32, "ink", "condensed", "middle", mid=True)
                c.text(24, y + 32, pool.cluster.name, 20, "ink", "condensed", width=340)
                x = 226
                for k, (label, value, strong) in enumerate((
                    (tr("Belegt", "Used", "Usado"), facts.size(pool.used), True),
                    (tr("Frei", "Free", "Libre"), facts.size(pool.total - pool.used), False),
                    (tr("Gesamt", "Total", "Total"), facts.size(pool.total), False),
                )):
                    c.text(x, y + 78 + k * 44, label, 14, "muted")
                    c.text(x, y + 99 + k * 44, value, 19, "ink", "semibold" if strong else "regular", width=130)
                light(c, 236, y + 206, {"ok": "good"}.get(state, state), 10)
                verdict = tr("Wiederaufbau passt", "Rebuild fits", "Reconstrucción posible") if pool.limit and pool.used <= pool.limit else tr("Wiederaufbau passt nicht", "No space to rebuild", "Sin espacio para reconstruir") if pool.limit else tr("Wiederaufbau nicht berechnet", "Rebuild not calculated", "Reconstrucción sin calcular")
                c.text(254, y + 206, verdict, 13.5, "muted", mid=True, width=186)
            # The chart: share of the pool over time.
            left, right, top, bottom = 496, 972, y + 46, y + 186
            level = lambda v, a=bottom, b=top: a - (a - b) * v / 100  # noqa: E731
            for mark in (0, 50, 100):
                c.line((left, level(mark)), (right, level(mark)), stroke="line", sw=1)
                c.text(left - 10, level(mark), f"{mark} %", 13, "muted", anchor="end", mid=True)
            limit = level(100 * pool.limit / pool.total) if pool.limit else None
            if limit:
                c.line((left, limit), (right, limit), stroke="bad", sw=1.6)
            if pool.rate is None:
                c.line((left, level(share)), (right, level(share)), stroke=tone, sw=2.5)
                c.circle(right, level(share), 5, tone)
                c.text((left + right) / 2, level(share) + (26 if share > 30 else -14), tr("Für eine Prognose einen älteren Stand als Vergleich laden", "Load an older snapshot as baseline for a forecast", "Cargue un estado anterior para el pronóstico"), 14, "muted", anchor="middle", width=right - left - 10)
                c.text(right, bottom + 24, _day(today, language), 13, "muted", anchor="end")
                continue
            past = (today - baseline.metadata.created_at.date()).days
            full = pool.days_to_full if pool.days_to_full is not None else None
            horizon = max(60, min(full * 1.06 if full is not None else past, 730))
            span = past + horizon
            at = lambda day, a=left, b=right, p=past, s=span: a + (b - a) * (day + p) / s  # noqa: E731
            end_share = share + 100 * pool.rate * horizon / pool.total
            zero = at(0)
            c.rect(zero, top, right - zero, bottom - top, tone, op=0.07)
            c.line((zero, top - 6), (zero, bottom), stroke="muted", sw=1)
            c.poly([(at(-past), level(pool.history)), (zero, level(share)), (zero, bottom), (at(-past), bottom)], tone, op=0.14)
            c.line((at(-past), level(pool.history)), (zero, level(share)), stroke=tone, sw=3)
            stop = horizon if end_share <= 100 else full
            c.line((zero, level(share)), (at(stop), level(min(100, max(0, share + 100 * pool.rate * stop / pool.total)))), stroke=tone, sw=3, dash=(8, 7))
            c.circle(at(-past), level(pool.history), 5, tone, "panel", 2)
            c.circle(zero, level(share), 6.5, tone, "panel", 2)
            c.text(zero, top - 12, tr("heute", "today", "hoy"), 13, "muted", anchor="middle")
            c.text(at(-past), bottom + 24, _day(baseline.metadata.created_at.date(), language), 13, "muted")
            if pool.rate <= 0:
                message = tr("Belegung sinkt oder bleibt gleich", "Usage is falling or flat", "El uso baja o se mantiene")
            else:
                when = today + timedelta(days=min(full, 36500))
                message = tr("voll etwa am {0}, in {1} Tagen", "full around {0}, in {1} days", "lleno hacia el {0}, en {1} días").format(_day(when, language), full) if full < 3650 else tr("in den nächsten zehn Jahren nicht voll", "not full within ten years", "sin llenarse en diez años")
                message = f"+{facts.size(pool.rate * 30)} {tr('pro Monat', 'per month', 'por mes')} · " + message
                if full <= horizon:
                    c.circle(at(full), level(100), 6.5, "bad", "panel", 2)
            c.text(right, bottom + 24, message, 14, "ink", "semibold", "end", width=380)
        c.legend(0, c.height - 8, [("line", "muted", tr("gemessen", "measured", "medido")), *([("dash", "muted", tr("gerade fortgeschrieben", "straight-line projection", "proyección lineal"))] if baseline else []),
                                    ("line", "bad", tr("Grenze, bis zu der ein Host wieder aufgebaut werden kann", "limit up to which a host can be rebuilt", "límite para reconstruir un host"))])
        yield c


# Failure test -------------------------------------------------------------------------


def failure(snapshot, *, language="de", accent=""):
    """Memory per host today and after losing the largest host."""
    tr = _tr(language)
    palette = tones(snapshot)
    tests = [f for f in facts.failures(snapshot) if f.hosts]
    for number, group in enumerate(pages := chunks(tests, 4), 1):
        c = Canvas(tr("Ausfalltest: Was passiert, wenn ein Host wegfällt?", "Failure test: what if one host is lost?", "Prueba de fallo: ¿y si cae un host?") + (f" ({number}/{len(pages)})" if len(pages) > 1 else ""),
                   1000, len(group) * 252 + 22, language=language, accent=accent)
        for i, test in enumerate(group):
            y = i * 252
            tone = palette[test.cluster.uuid]
            c.rect(0, y, 1000, 236, "panel", r=14)
            c.text(24, y + 34, test.cluster.name, 20, "ink", "condensed", width=220)
            short = short_names([h.host.name.split(".")[0] for h in test.hosts])
            top_value = max(h.memory for h in test.hosts)
            base, height = y + 196, 118
            rest = [k for k in range(len(test.hosts)) if k != test.lost]
            room = {k: max(0.0, test.hosts[k].memory - test.hosts[k].used) for k in rest}
            free = sum(room.values())
            moving = test.hosts[test.lost].vms + test.unplaced
            fits = test.free_after >= 0
            for side, x0 in enumerate((24, 404)):
                c.text(x0, y + 62, tr("Heute", "Today", "Hoy") if side == 0 else tr("Ohne {0}", "Without {0}", "Sin {0}").format(test.hosts[test.lost].host.name), 15, "muted", "semibold", width=320)
                shown = test.hosts[:14]
                step = 340 / max(len(shown), 4)
                w = min(44, step - 8)
                for k, load in enumerate(shown):
                    x = x0 + k * step
                    full = height * load.memory / top_value
                    lost = side == 1 and k == test.lost
                    with c.group(f"host:{load.host.uuid}", f"{load.host.name}: {facts.size(load.used)} / {facts.size(load.memory)}, {load.count} VMs"):
                        c.rect(x, base - full, w, full, "raised" if not lost else None, "bad" if lost else None, 2, r=4, dash=(6, 5) if lost else None)
                        if not lost:
                            cvm = height * load.cvm / top_value
                            vms = height * load.vms / top_value
                            if cvm:
                                c.rect(x, base - cvm, w, cvm, "muted", r=4)
                            if vms:
                                c.rect(x, base - cvm - vms, w, vms - (2 if cvm else 0), tone, r=4)
                            if side == 1:
                                share = moving * (room[k] / free if free and fits else 1 / len(rest))
                                extra = height * share / top_value
                                over = max(0.0, cvm + vms + extra - full)
                                c.rect(x, base - cvm - vms - extra, w, extra - 2, tone + "+45", r=4)
                                if over > 0.5:
                                    c.rect(x, base - cvm - vms - extra, w, over, "bad", r=4)
                        else:
                            c.icon("cross", x + w / 2 - 14, base - full / 2 - 14, 28, "bad", 2.4)
                    if len(shown) <= 8:
                        c.text(x + w / 2, base + 20, short[k], 13, "bad" if lost else "muted", anchor="middle", width=step - 2)
            light(c, 800, y + 84, "good" if fits else "bad", 20)
            c.text(832, y + 84, tr("Reicht", "Fits", "Suficiente") if fits else tr("Reicht nicht", "Does not fit", "Insuficiente"), 21, "ok" if fits else "bad", "condensed", mid=True, width=156)
            c.text(780, y + 128, f"{facts.size(abs(test.free_after))} RAM", 19, "ink", "semibold", width=206)
            c.text(780, y + 149, tr("bleiben frei", "stay free", "quedan libres") if fits else tr("fehlen", "missing", "faltan"), 14.5, "muted")
            c.text(780, y + 180, f"{min(test.share_after, 999):.0f} %", 19, "ink", "semibold")
            c.text(780, y + 201, tr("Auslastung danach", "load afterwards", "carga después"), 14.5, "muted")
        c.legend(0, c.height - 8, [*([("box", "muted", "CVM")] if any(h.cvm for t in group for h in t.hosts) else []), ("box", palette[group[0].cluster.uuid], "VMs"), ("box", palette[group[0].cluster.uuid] + "+45", tr("umgezogene VMs", "moved VMs", "VM reubicadas")),
                                    ("box", "raised", tr("frei", "free", "libre")), ("box", "bad", tr("passt nicht", "does not fit", "no cabe"))])
        yield c


# Rules --------------------------------------------------------------------------------


def rules(title, entries, *, language="de", accent="", limit=14):
    """Entries: (source, target, service, action, watched only). The width is the number of rules."""
    tr = _tr(language)
    flows = defaultdict(lambda: [0, [], False])
    other = tr("weitere", "others", "otros")

    def top(index):
        ranked = [name for name, _ in Counter(e[index] for e in entries).most_common()]
        return set(ranked if len(ranked) <= limit else ranked[: limit - 1])

    left_names, right_names = top(0), top(1)
    for source, target, service, action, watching in entries:
        deny = any(word in action.upper() for word in ("DENY", "DROP", "BLOCK"))
        unclear = not deny and "ALLOW" not in action.upper() and "PERMIT" not in action.upper() and bool(action)
        kind = "deny" if deny else "unclear" if unclear else "watch" if watching else "allow"
        flow = flows[(source if source in left_names else other, target if target in right_names else other, kind)]
        flow[0] += 1
        if service and service not in flow[1]:
            flow[1].append(service)
    if not flows:
        return None
    tone = {"allow": "doc", "watch": "flow", "deny": "bad", "unclear": "muted"}
    left, right = defaultdict(int), defaultdict(int)
    for (source, target, _), (number, _, _) in flows.items():
        left[source] += number
        right[target] += number
    total = sum(left.values())
    lines = max(len(left), len(right))
    gap = 16
    minimum = 34
    height = max(lines * (minimum + gap), min(900, lines * 60))

    def place(sizes):
        unit = (height - gap * (len(sizes) - 1) - minimum * len(sizes)) / total
        y, spots = 0.0, {}
        for name, number in sorted(sizes.items(), key=lambda e: (e[0] == other, -e[1], e[0])):
            h = minimum + unit * number
            spots[name] = [y, h, y]
            y += h + gap
        return spots

    a, b = place(left), place(right)
    c = Canvas(title, 1000, height + 74, language=language, accent=accent)
    top_y = 30
    c.text(276, 14, tr("Quelle", "Source", "Origen"), 15, "muted", "semibold", "end")
    c.text(724, 14, tr("Ziel", "Destination", "Destino"), 15, "muted", "semibold")
    order = sorted(flows.items(), key=lambda e: (a[e[0][0]][0], b[e[0][1]][0]))
    labels = []
    for (source, target, kind), (number, services, _) in order:
        s, t = a[source], b[target]
        h1, h2 = s[1] * number / left[source], t[1] * number / right[target]
        y1, y2 = s[2] + top_y, t[2] + top_y
        s[2] += h1
        t[2] += h2
        with c.group("", f"{source} → {target}: {', '.join(services)} ({number})"):
            c.path([("M", 300, y1 + 1), ("C", 500, y1 + 1, 500, y2 + 1, 700, y2 + 1), ("L", 700, y2 + h2 - 1),
                    ("C", 500, y2 + h2 - 1, 500, y1 + h1 - 1, 300, y1 + h1 - 1), ("Z",)], tone[kind], op=0.34)
        labels.append((y1 + h1 / 2, services, h1))
        c.edge(f"from:{source}", f"to:{target}", ", ".join(services)[:120], tone[kind], dash=kind == "watch", arrow=True)
    for y, services, h in labels:
        if h >= 18:
            c.text(314, y, ", ".join(services), 13.5, "ink", mid=True, width=250)
    for spots, side in ((a, 0), (b, 1)):
        for name, (y, h, _) in spots.items():
            x = 288 if side == 0 else 700
            c.rect(x, top_y + y, 12, h, "ink", r=3)
            c.text(276 if side == 0 else 724, top_y + y + h / 2, name, 16, "ink", "semibold", "end" if side == 0 else "start", mid=True, width=272)
            c.node(("from:" if side == 0 else "to:") + name, 0 if side == 0 else 724, top_y + y, 276, h, name, "", "doc", "group")
    kinds = {kind for _, _, kind in flows}
    c.legend(0, c.height - 12, [("box", tone[k], label) for k, label in (
        ("allow", tr("erlaubt", "allowed", "permitido")), ("watch", tr("nur beobachtet", "monitored only", "solo observado")),
        ("deny", tr("gesperrt", "blocked", "bloqueado")), ("unclear", tr("Aktion unklar", "action unclear", "acción incierta"))) if k in kinds]
             + [("ring", "muted", tr("Breite: Zahl der Regeln, nicht der Datenmenge", "Width: number of rules, not traffic", "Ancho: número de reglas, no de datos"))])
    return c


# Deadlines ----------------------------------------------------------------------------


def timeline(snapshot, *, language="de", accent=""):
    """When something runs out, and which updates are waiting."""
    tr = _tr(language)
    today = snapshot.metadata.created_at.date()
    entries = facts.deadlines(snapshot)
    waiting = facts.updates(snapshot)
    if not entries and not waiting:
        return None
    shown = entries[:14]
    lanes: list[float] = []
    placed = []
    first = min([today, *(e.day for e in shown)])
    last = max([today + timedelta(days=180), *(e.day for e in shown)])
    first = max(first, today - timedelta(days=365))
    last = min(last, today + timedelta(days=365 * 4))
    span = (last - first).days * 1.02 or 1
    x_of = lambda day: 20 + 960 * max(0.0, min(1.0, (day - first).days / span))  # noqa: E731
    for entry in shown:
        x = x_of(entry.day)
        w = min(300, max(text_width(" ".join([entry.label, entry.detail]), 15, "semibold"), 190)) + 30
        start = x - 12 if x + w <= 1000 else 1000 - w
        lane = next((i for i, end in enumerate(lanes) if end + 14 < start), len(lanes))
        if lane == len(lanes):
            lanes.append(0)
        lanes[lane] = start + w
        placed.append((entry, x, start, w, lane))
    axis = 40 + len(lanes) * 74 if shown else 0
    chart = axis + 52 if shown else 0
    rows = math.ceil(len(waiting[:16]) / 2)
    c = Canvas(tr("Fristen und Updates", "Deadlines and updates", "Plazos y actualizaciones"), 1000, chart + (44 + rows * 58 if waiting else 0) + 6, language=language, accent=accent)
    if shown:
        c.rect(20, axis - 3, 960, 6, "raised", r=3)
        soon = x_of(today + timedelta(days=90))
        c.rect(x_of(today), axis - 3, soon - x_of(today), 6, "warn", r=3, op=0.55)
        day = date(first.year, first.month, 1)
        every = max(1, math.ceil(span / 30 / 12))
        month = 0
        while day <= last:
            if day >= first and month % every == 0:
                c.line((x_of(day), axis + 6), (x_of(day), axis + 12), stroke="muted", sw=1)
                if abs(x_of(day) - x_of(today)) > 46:
                    c.text(x_of(day), axis + 28, f"{day.month:02}/{day.year}", 13, "muted", anchor="middle")
            month += 1
            day = date(day.year + day.month // 12, day.month % 12 + 1, 1)
        x = x_of(today)
        c.poly([(x, axis - 9), (x - 8, axis - 22), (x + 8, axis - 22)], "ink")
        c.text(max(x, 24), axis + 28, tr("heute", "today", "hoy"), 14, "ink", "bold", "middle" if x > 44 else "start")
        def urgency(entry):
            left = (entry.day - today).days
            return left, "bad" if left <= 30 else "warn" if left <= 90 else "ok"

        # All lines first, so that none of them crosses a label.
        for entry, x, start, w, lane in placed:
            c.line((x, 36 + lane * 74), (x, axis), stroke=urgency(entry)[1], sw=2)
            c.circle(x, axis, 7, urgency(entry)[1], "paper", 2)
        for entry, x, start, w, lane in placed:
            left, tone = urgency(entry)
            y = 6 + lane * 74
            with c.group("section:lizenzen", f"{entry.label} {entry.detail} · {entry.day}"):
                c.rect(start, y, w, 56, "panel", tone, 1.6, r=9)
                c.icon("license" if entry.kind == "license" else "key", start + 9, y + 10, 18, tone)
                c.text(start + 34, y + 23, " ".join(filter(None, [entry.label, entry.detail])), 15, "ink", "semibold", width=w - 42)
                when = tr("seit {0} Tagen abgelaufen", "expired {0} days ago", "vencido hace {0} días") if left < 0 else tr("in {0} Tagen", "in {0} days", "en {0} días")
                c.text(start + 34, y + 43, f"{_day(entry.day, language)}, {when.format(abs(left))}", 14, tone, width=w - 42)
    if waiting:
        c.icon("update", 0, chart + 4, 22, "accent")
        c.text(32, chart + 15, tr("Verfügbare Updates laut LCM", "Available updates according to LCM", "Actualizaciones según LCM"), 17, "ink", "semibold", mid=True)
        for i, (product, old, new, number) in enumerate(waiting[:16]):
            x, y = (i % 2) * 508, chart + 40 + (i // 2) * 58
            c.rect(x, y, 492, 48, "panel", r=9)
            c.text(x + 16, y + 24, product, 16, "ink", "semibold", mid=True, width=170)
            c.text(x + 290, y + 24, old, 15, "muted", anchor="end", mid=True, width=96)
            c.line((x + 302, y + 24), (x + 330, y + 24), stroke="accent", sw=2)
            c.poly([(x + 338, y + 24), (x + 328, y + 19), (x + 328, y + 29)], "accent")
            c.text(x + 350, y + 24, new, 15, "ink", "semibold", mid=True, width=90)
            c.text(x + 478, y + 24, f"{number}×", 14, "muted", anchor="end", mid=True)
    return c


# Changes ------------------------------------------------------------------------------


def changes(snapshot, baseline, *, language="de", accent="", diff=None):
    """Before and after: what came, what went, what changed."""
    from app.diff.compare import compare_snapshots
    from app.renderers.art.scenes import node_box  # noqa: F401

    tr = _tr(language)
    diff = diff or compare_snapshots(baseline, snapshot)
    status = defaultdict(dict)
    for entity in diff.entities:
        status[entity.entity_type][entity.key] = entity
    before = {c.uuid: c for c in baseline.clusters}
    now = {c.uuid: c for c in snapshot.clusters}
    color = {"added": "ok", "removed": "bad", "changed": "flow"}
    runtime = {"used_bytes", "free_bytes", "host_uuid", "power_state"}

    def state(kind, uid):
        entity = status[kind].get(uid)
        if entity is None:
            return ""
        if entity.status == "changed" and {x.field for x in entity.changes} <= runtime:
            return ""
        return entity.status

    clusters = list({**before, **now}.values())
    for number, group in enumerate(pages := chunks(clusters, 3), 1):
        c = Canvas(tr("Vorher und nachher", "Before and after", "Antes y después") + (f" ({number}/{len(pages)})" if len(pages) > 1 else ""), 1000, 44 + len(group) * 266, language=language, accent=accent)
        c.text(0, 22, f"{_day(baseline.metadata.created_at.date(), language)} → {_day(snapshot.metadata.created_at.date(), language)}", 18, "ink", "condensed")
        c.legend(330, 16, [("box", "ok", tr("neu", "new", "nuevo")), ("box", "bad", tr("entfallen", "removed", "eliminado")), ("box", "flow", tr("geändert", "changed", "modificado")), ("box", "muted+55", tr("unverändert", "unchanged", "sin cambios"))])
        for i, cluster in enumerate(group):
            y = 44 + i * 266
            uid = cluster.uuid
            c.rect(0, y, 1000, 250, "panel", r=14)
            old_hosts = {h.uuid: h for h in before[uid].hosts} if uid in before else {}
            new_hosts = {h.uuid: h for h in now[uid].hosts} if uid in now else {}
            every = [*new_hosts.values(), *(h for k, h in old_hosts.items() if k not in new_hosts)]
            marks = {h.uuid: color.get("added" if h.uuid not in old_hosts else "removed" if h.uuid not in new_hosts else state("host", h.uuid), "muted+35") for h in every}
            tower(c, 150, y + 158, every, "muted", 0.84, marks)
            c.text(24, y + 32, cluster.name, 20, "ink", "condensed", width=270)
            note = tr("neuer Cluster", "new cluster", "clúster nuevo") if uid not in before else tr("Cluster entfallen", "cluster removed", "clúster eliminado") if uid not in now else ""
            if not note and before[uid].aos_version != now[uid].aos_version:
                note = f"AOS {before[uid].aos_version} → {now[uid].aos_version}"
            if note:
                c.text(24, y + 54, note, 14.5, "ok" if uid not in before else "bad" if uid not in now else "flow-45", "semibold", width=270)
            x0 = 318
            at = y + 22
            for label, symbol, kind, source in (
                ("VMs", "vm", "vm", "vms"), (tr("Netzwerke", "Networks", "Redes"), "network", "subnet", "subnets"),
            ):
                olds = {v.uuid: v for v in (baseline.vms if source == "vms" else baseline.networking.subnets) if v.cluster_uuid == uid}
                news = {v.uuid: v for v in (snapshot.vms if source == "vms" else snapshot.networking.subnets) if v.cluster_uuid == uid}
                added = [v for k, v in news.items() if k not in olds]
                removed = [v for k, v in olds.items() if k not in news]
                edited = [v for k, v in news.items() if k in olds and state(kind, k) == "changed"]
                c.icon(symbol, x0, at, 20, "ink")
                w = c.text(x0 + 28, at + 16, label, 16, "ink", "semibold")
                c.text(x0 + 28 + w + 12, at + 16, f"{len(olds)} → {len(news)}", 16, "muted")
                x = 978
                for shade, sign, items in (("flow", "~", edited), ("bad", "−", removed), ("ok", "+", added)):
                    if items:
                        x -= c.chip(x, at - 2, f"{sign}{len(items)}", shade, 14, right=True) + 8
                size, step, per = (15, 19, 34) if len(news) + len(removed) <= 68 else (9, 12, 54)
                cells = [*("ok" for _ in added), *("bad" for _ in removed), *("flow" for _ in edited), *("muted+55" for _ in range(len(news) - len(added) - len(edited)))]
                room = per * (3 if size == 15 else 5) if source == "vms" else per
                for k, shade in enumerate(cells[:room]):
                    c.rect(x0 + (k % per) * step, at + 30 + (k // per) * step, size, size, shade, r=3)
                lines = math.ceil(min(len(cells), room) / per) or 1
                if len(cells) > room:
                    c.text(978, at + 30 + lines * step + 10, f"+{len(cells) - room}", 13, "muted", anchor="end")
                yy = at + 30 + lines * step + 16
                for shade, sign, items in (("ok", "+", added), ("bad", "−", removed), ("flow", "~", edited)):
                    if items:
                        c.text(x0, yy, sign, 16, "flow-45" if shade == "flow" else shade, "bold")
                        c.text(x0 + 18, yy, ", ".join(v.name for v in items), 14.5, "ink", width=640)
                        yy += 21
                at = max(yy + 12, y + 142 if source == "vms" else 0)
        yield c


KINDS = {
    "cluster": ("Cluster", "Cluster", "Clúster"), "host": ("Host", "Host", "Host"), "vm": ("VM", "VM", "VM"), "disk": ("Disk", "Disk", "Disco"),
    "cvm": ("CVM", "CVM", "CVM"), "subnet": ("Netzwerk", "Network", "Red"), "virtual_switch": ("Virtueller Switch", "Virtual switch", "Switch virtual"),
    "storage_container": ("Container", "Container", "Contenedor"), "storage_pool": ("Speicherpool", "Storage pool", "Pool"), "license": ("Lizenz", "License", "Licencia"),
    "software": ("Software", "Software", "Software"), "security_policy": ("Flow-Regelwerk", "Flow policy", "Política Flow"), "security_rule": ("Flow-Regel", "Flow rule", "Regla Flow"),
    "certificate": ("Zertifikat", "Certificate", "Certificado"), "volume_group": ("Volume Group", "Volume group", "Volume group"), "bucket": ("Bucket", "Bucket", "Bucket"),
    "database": ("Datenbank", "Database", "Base de datos"), "kubernetes_node": ("Kubernetes-Knoten", "Kubernetes node", "Nodo Kubernetes"),
    "cluster_security": ("Sicherheit", "Security", "Seguridad"), "disabled_check": ("Abgeschaltete Prüfung", "Disabled check", "Comprobación desactivada"),
}


def history(snapshot, *, language="de", accent=""):
    """Scheduled collections as bars, and the latest changes by name."""
    tr = _tr(language)
    entries = sorted(snapshot.history, key=lambda e: e.at)
    if len(entries) < 2:
        return
    shown = entries[-60:]
    listed = [e for e in reversed(entries) if e.items][:7]
    top, base = 46, 176
    c = Canvas(tr("Verlauf der Änderungen", "History of changes", "Historial de cambios"), 1000, base + 52 + len(listed) * 58, language=language, accent=accent)
    c.text(0, 22, tr("{0} automatische Erfassungen", "{0} automatic collections", "{0} capturas automáticas").format(len(entries)), 18, "ink", "condensed")
    c.legend(330, 16, [("box", "ok", tr("neu", "new", "nuevo")), ("box", "flow", tr("geändert", "changed", "modificado")), ("box", "bad", tr("entfallen", "removed", "eliminado")), ("box", "muted+55", tr("nicht erfasst", "not collected", "sin captura"))])
    c.rect(0, top - 8, 1000, base - top + 42, "panel", r=14)
    step = 952 / max(len(shown), 14)
    width = min(30, step * 0.66)
    most = max((e.added + e.changed + e.removed for e in shown), default=0) or 1
    c.line((24, base), (976, base), stroke="line", sw=1.5)
    for i, entry in enumerate(shown):
        x, y = 24 + step * (i + 0.5), base
        if entry.status == "failed":
            c.line((x - 5, base - 14), (x + 5, base - 4), stroke="muted", sw=2)
            c.line((x + 5, base - 14), (x - 5, base - 4), stroke="muted", sw=2)
            continue
        total = entry.added + entry.changed + entry.removed
        if not total:
            c.circle(x, base, 3.5, "ok")
            continue
        # The square root keeps one big night from hiding all the small ones.
        height = max(8, (base - top - 26) * math.sqrt(total / most))
        for tone, value in (("ok", entry.added), ("flow", entry.changed), ("bad", entry.removed)):
            if value:
                h = height * value / total
                y -= h
                c.rect(x - width / 2, y, width, max(1, h - 1), tone, r=min(3, h / 3))
        if len(shown) <= 32 or total == most:
            c.text(x, y - 6, str(total), 13, "ink", "semibold", "middle")
    every = max(1, math.ceil(len(shown) / 9))
    for i in range(0, len(shown), every):
        c.text(24 + step * (i + 0.5), base + 22, f"{shown[i].at:%d.%m.}" if language in {"de", "hes"} else f"{shown[i].at:%m-%d}", 13, "muted", anchor="middle")
    y = base + 52
    for entry in listed:
        c.rect(0, y, 1000, 50, "panel", r=9)
        c.text(18, y + 30, _day(entry.at.date(), language), 15, "ink", "semibold")
        x = 128
        for tone, sign, value in (("ok", "+", entry.added), ("flow", "~", entry.changed), ("bad", "−", entry.removed)):
            if value:
                x += c.chip(x, y + 13, f"{sign}{value}", tone, 14) + 6
        names = defaultdict(list)
        for item in entry.items:
            names[tr(*KINDS.get(item.kind, (item.kind.replace("_", " "),) * 3))].append(item.name)
        c.text(330, y + 30, " · ".join(f"{kind}: {', '.join(dict.fromkeys(found))}" for kind, found in names.items()), 15, "ink", width=650)
        y += 58
    yield c
