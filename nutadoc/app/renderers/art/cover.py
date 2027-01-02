"""The title page, and the look shared by PDF, Word and the HTML document."""

from __future__ import annotations

import base64
import binascii
import io

from PIL import Image

from app.renderers.art.canvas import Canvas
from app.renderers.art.scenes import environment

CHAPTER_ICONS = {
    "zusammenfassung": "check", "aenderungen": "update", "dokumentsteuerung": "key", "umgebung": "site",
    "cluster-steckbriefe": "cluster", "kapazitaet-resilienz": "power", "cluster": "cluster", "prism-central": "prism",
    "software": "update", "netzwerk": "network", "storage": "storage", "files": "files", "datensicherung": "recovery",
    "auth": "user", "notifications": "alarm", "alerts": "alarm", "lizenzen": "license", "vms": "vm", "categories": "license",
    "plattform-firewall": "firewall", "flow": "shield", "versionsabweichungen": "update", "massnahmen": "check",
    "betriebspruefungen": "check", "betriebshandbuch": "backup", "datenqualitaet": "question", "hinweise": "warning",
    "hosts": "node", "disk-inventar": "disk", "flow-referenz": "shield", "begriffe": "question", "sicherheit": "lock",
    "kubernetes": "kubernetes", "datenbanken": "database", "objects": "bucket", "volumes": "volume", "entscheidungen": "key",
    "vcenter": "prism", "infrastruktur": "cluster", "clusterkonfig": "cluster", "host-hardware": "node", "vswitch": "switch",
    "tags": "license", "zugriff": "user", "alarme": "alarm", "vm-disks": "disk", "vm-nics": "network", "host-netzwerk": "network",
}
# These chapters open a new page. The others follow on when there is room.
NEW_PAGE = {
    "zusammenfassung", "aenderungen", "umgebung", "cluster-steckbriefe", "netzwerk", "storage", "datensicherung", "flow",
    "plattform-firewall", "massnahmen", "hosts", "disk-inventar", "sicherheit", "entscheidungen", "kubernetes", "infrastruktur", "host-hardware",
}


def logo_png(value: str) -> bytes | None:
    """A customer logo as PNG. Everything except a readable raster image is refused."""
    if not value:
        return None
    try:
        raw = base64.b64decode(value.split(",", 1)[-1], validate=True)
    except binascii.Error as exc:
        raise ValueError("Das Logo ist keine gültige Bilddatei.") from exc
    if len(raw) > 1_000_000:
        raise ValueError("Das Logo darf höchstens 1 MB groß sein.")
    try:
        with Image.open(io.BytesIO(raw), formats=("PNG", "JPEG", "WEBP")) as image:
            if image.width * image.height > 40_000_000:
                raise ValueError("Das Logo hat zu viele Bildpunkte.")
            image = image.convert("RGBA")
            image.thumbnail((1200, 600))
            out = io.BytesIO()
            image.save(out, format="PNG")
            return out.getvalue()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Das Logo muss eine PNG-, JPEG- oder WebP-Datei sein.") from exc


def add_logo(c: Canvas, x: float, y: float, png: bytes, width: float, height: float, right=False) -> float:
    """Place a logo on a white card so that it stays readable on graphite."""
    with Image.open(io.BytesIO(png)) as image:
        k = min(width / image.width, height / image.height)
        w, h = image.width * k, image.height * k
    if right:
        x -= w + 28
    c.rect(x, y, w + 28, h + 24, "white", r=8)
    c.image(x + 14, y + 12, w, h, png)
    return w + 28


def map_for_cover(snapshot, *, language="de", accent="", platform="nutanix"):
    plans = environment(snapshot, language=language, accent=accent, per_page=6, head=False, platform=platform)
    return next(plans, None)


def cover(snapshot, *, title, language="de", accent="", logo: bytes | None = None, lines=(), text=True, platform="nutanix") -> Canvas:
    """A4 at 1000 pixels width. Draw it in dark mode."""
    c = Canvas(f"{title} {snapshot.metadata.customer_name}", 1000, 1414.3, language=language, accent=accent)
    c.bleed = True
    c.rect(0, 0, 1000, c.height, "paper")
    plan = map_for_cover(snapshot, language=language, accent=accent, platform=platform)
    if plan is not None:
        k = min(0.9, 660 / plan.height)
        x, y = (1000 - plan.width * k) / 2, 560 + (660 - plan.height * k) / 2
        c.embed(plan, x, y, k)
    # Four cables run down the edge, the sign of the NutaStack tools.
    for i, tone in enumerate(("accent", "flow", "api", "llm")):
        c.rect(0, 250 + i * 46, 22, 46, tone)
    if logo:
        add_logo(c, 936, 64, logo, 300, 90, right=True)
    if text:
        m = snapshot.metadata
        size = 92
        from app.renderers.art.canvas import text_width, wrap

        while size > 48 and (len(wrap(m.customer_name, 870, size, "condensed", 9)) > 2 or text_width(max(m.customer_name.split() or [""], key=len), size, "condensed") > 870):
            size -= 4
        y = 250 + size * 0.76
        for row in wrap(m.customer_name, 870, size, "condensed", 2):
            c.text(64, y, row, size, "ink", "condensed")
            y += size * 1.02
        c.text(64, y + 4, title, 30, "muted")
        columns = len(lines) or 1
        for i, (label, value) in enumerate(lines):
            x = 64 + i * 872 / columns
            c.line((x, 1284), (x + 872 / columns - 22, 1284), stroke="line", sw=1.5)
            c.text(x, 1312, label, 16, "muted", width=872 / columns - 24)
            c.text(x, 1340, value, 19, "ink", "semibold", width=872 / columns - 24, smallest=13)
    return c
