"""One vector canvas behind every NutaDoc graphic.

A scene is drawn once. The same shapes then become SVG for the browser, vector
drawing in the PDF, a PNG for Word and Markdown and, for plans, a draw.io file.
"""

from __future__ import annotations

import base64
import re
from contextlib import contextmanager
from functools import lru_cache
from html import escape

from PIL import ImageFont

from app.paths import app_dir

FONT_DIR = app_dir() / "static" / "fonts"
FACES = {
    "regular": "SofiaSans-Regular.ttf",
    "semibold": "SofiaSans-SemiBold.ttf",
    "bold": "SofiaSans-Bold.ttf",
    "condensed": "SofiaSansCondensed-Bold.ttf",
}

# Every color has a value on light paper and one on a dark screen.
TOKENS = {
    "paper": ("#ffffff", "#141618"),
    "panel": ("#f4f6f6", "#1b1e20"),
    "raised": ("#e6eaeb", "#262b2e"),
    "line": ("#d3dadc", "#363d41"),
    "muted": ("#535d61", "#a7b1b5"),
    "ink": ("#121516", "#eef1f1"),
    "slab": ("#3a4246", "#3a4246"),
    "rack": ("#22282b", "#0d0f10"),
    "onslab": ("#eef1f1", "#eef1f1"),
    "doc": ("#1f5fc4", "#5b9bf0"),
    "flow": ("#e0ac10", "#c79a12"),
    "api": ("#d9571a", "#e8743c"),
    "llm": ("#c23a85", "#e070a8"),
    "teal": ("#00907c", "#12a58f"),
    "violet": ("#6a4fc0", "#8f78ee"),
    "ok": ("#1c7a44", "#82d69c"),
    "warn": ("#b26a00", "#f2b84b"),
    "bad": ("#b3261e", "#ff8a80"),
    "black": ("#000000", "#000000"),
    "white": ("#ffffff", "#ffffff"),
}
# Checked for color vision deficiency between neighbors, on light and on dark.
SERIES = ("doc", "flow", "teal", "api", "violet", "llm")


def _rgb(value: str) -> tuple[int, int, int]:
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def _mix(a: str, b: str, share: float) -> str:
    return "#" + "".join(
        f"{round(x + (y - x) * share):02x}" for x, y in zip(_rgb(a), _rgb(b), strict=True)
    )


def _contrast(a: str, b: str) -> float:
    def lum(c: str) -> float:
        parts = [v / 255 for v in _rgb(c)]
        parts = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in parts]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]

    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def accent_pair(value: str) -> tuple[str, str]:
    """A customer color, darkened for light paper and lightened for dark screens."""
    light = dark = value
    for _ in range(20):
        if _contrast(light, "#ffffff") >= 4.5:
            break
        light = _mix(light, "#000000", 0.1)
    for _ in range(20):
        if _contrast(dark, "#1b1e20") >= 5:
            break
        dark = _mix(dark, "#ffffff", 0.12)
    return light, dark


@lru_cache(maxsize=4096)
def color(expression: str, accent: str = "") -> tuple[str, str]:
    """`doc`, `doc-30` (30 percent darker), `doc+85` (85 percent towards the paper)."""
    match = re.fullmatch(r"(#[0-9a-fA-F]{6}|[a-z]+)((?:[+-]\d+)*)", expression)
    if not match:
        raise ValueError(f"unknown color {expression}")
    name, steps = match.groups()
    if name.startswith("#"):
        pair = (name, name)
    elif name == "accent":
        pair = accent_pair(accent) if accent else TOKENS["doc"]
    else:
        pair = TOKENS[name]
    for sign, amount in re.findall(r"([+-])(\d+)", steps):
        target = ("#06080a", "#06080a") if sign == "-" else TOKENS["paper"]
        pair = (_mix(pair[0], target[0], int(amount) / 100), _mix(pair[1], target[1], int(amount) / 100))
    return pair


@lru_cache(maxsize=8)
def _measure_font(face: str) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / FACES[face]), 200)


@lru_cache(maxsize=16384)
def text_width(text: str, size: float, face: str = "regular") -> float:
    wide = sum(1 for ch in text if ord(ch) >= 0x2E80)
    narrow = "".join(ch for ch in text if ord(ch) < 0x2E80)
    return wide * size + (_measure_font(face).getlength(narrow) * size / 200 if narrow else 0)


def fit(text: object, width: float, size: float, face: str = "regular", smallest: float = 0) -> tuple[str, float]:
    """Shrink a label a little, then shorten it, so that it never leaves its box."""
    value = " ".join(str(text).split()) or "—"
    smallest = smallest or size
    while size > smallest and text_width(value, size, face) > width:
        size -= 0.5
    if text_width(value, size, face) <= width:
        return value, size
    low, high = 0, len(value)
    while high - low > 1:
        middle = (low + high) // 2
        if text_width(value[:middle].rstrip() + "…", size, face) <= width:
            low = middle
        else:
            high = middle
    return value[:low].rstrip() + "…", size


def wrap(text: str, width: float, size: float, face: str = "regular", lines: int = 3) -> list[str]:
    result: list[str] = []
    current = ""
    for word in str(text).split():
        trial = f"{current} {word}".strip()
        if current and text_width(trial, size, face) > width:
            result.append(current)
            current = word
        else:
            current = trial
    if current:
        result.append(current)
    if len(result) > lines:
        result = [*result[: lines - 1], " ".join(result[lines - 1 :])]
    return [fit(line, width, size, face)[0] for line in result]


_TOKEN = re.compile(r"([MLHVCQZ])|(-?\d*\.?\d+)")


@lru_cache(maxsize=2048)
def parse_path(data: str) -> tuple[tuple, ...]:
    """Absolute M, L, H, V, C, Q and Z only. That is all the symbols need."""
    out: list[tuple] = []
    command, numbers, x, y = "", [], 0.0, 0.0
    need = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "Q": 4}
    for letter, number in _TOKEN.findall(data):
        if letter:
            command, numbers = letter, []
            if letter == "Z":
                out.append(("Z",))
            continue
        numbers.append(float(number))
        if len(numbers) < need[command]:
            continue
        n, numbers = numbers, []
        if command == "H":
            n = [n[0], y]
        elif command == "V":
            n = [x, n[0]]
        if command in "MLHV":
            out.append(("M" if command == "M" else "L", *n))
            if command == "M":
                command = "L"
        elif command == "Q":
            a, b, c, d = n
            out.append((
                "C", x + (a - x) * 2 / 3, y + (b - y) * 2 / 3, c + (a - c) * 2 / 3, d + (b - d) * 2 / 3, c, d,
            ))
        else:
            out.append(("C", *n))
        x, y = out[-1][-2:]
    return tuple(out)


def _n(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".")


class Canvas:
    """Coordinates are pixels at a page width of 1000. 16 px become 8 pt in the PDF."""

    def __init__(self, title: str, width: float = 1000, height: float = 600, *, language: str = "de", accent: str = ""):
        self.title = title
        self.width = width
        self.height = height
        self.language = language
        self.accent = accent
        self.ops: list[tuple] = []
        # The plan behind the picture, used for the editable draw.io file.
        self.nodes: list[dict] = []
        self.edges: list[dict] = []
        self.bleed = False  # fills its page up to the edge
        self._png: dict = {}

    # Shapes -----------------------------------------------------------------

    def rect(self, x, y, w, h, fill=None, stroke=None, sw=1.5, r=0, op=1.0, dash=None):
        if w > 0 and h > 0:
            self.ops.append(("rect", (x, y, w, h, min(r, w / 2, h / 2)), fill, stroke, sw, op, dash))

    def circle(self, x, y, r, fill=None, stroke=None, sw=1.5, op=1.0, dash=None):
        self.ops.append(("circle", (x, y, r), fill, stroke, sw, op, dash))

    def path(self, commands, fill=None, stroke=None, sw=1.5, op=1.0, dash=None):
        if isinstance(commands, str):
            commands = parse_path(commands)
        self.ops.append(("path", tuple(commands), fill, stroke, sw, op, dash))

    def poly(self, points, fill=None, stroke=None, sw=1.5, op=1.0, dash=None, close=True):
        commands = [("M" if i == 0 else "L", *p) for i, p in enumerate(points)]
        self.path([*commands, *([("Z",)] if close else [])], fill, stroke, sw, op, dash)

    def line(self, *points, stroke="line", sw=1.5, op=1.0, dash=None):
        self.poly(points, None, stroke, sw, op, dash, close=False)

    def curve(self, x1, y1, x2, y2, stroke, sw=2.5, op=1.0, dash=None, vertical=False, bend=0.5):
        if vertical:
            m = (y2 - y1) * bend
            commands = [("M", x1, y1), ("C", x1, y1 + m, x2, y2 - m, x2, y2)]
        else:
            m = (x2 - x1) * bend
            commands = [("M", x1, y1), ("C", x1 + m, y1, x2 - m, y2, x2, y2)]
        self.path(commands, None, stroke, sw, op, dash)

    def text(self, x, y, value, size=16, fill="ink", face="regular", anchor="start", width=0, smallest=0, mid=False):
        """`y` is the baseline, or the vertical middle with `mid`."""
        value = " ".join(str(value).split())
        if not value:
            return 0.0
        if width:
            value, size = fit(value, width, size, face, smallest or max(13, size - 3))
        if mid:
            y += size * 0.335
        self.ops.append(("text", (x, y, size), value, fill, face, anchor))
        return text_width(value, size, face)

    def embed(self, other: "Canvas", x: float, y: float, k: float):
        """Draw another canvas inside this one, moved and scaled."""
        for op in other.ops:
            if op[0] == "text":
                a, b, size = op[1]
                self.ops.append(("text", (x + a * k, y + b * k, size * k), *op[2:]))
            elif op[0] == "rect":
                a, b, w, h, r = op[1]
                self.ops.append(("rect", (x + a * k, y + b * k, w * k, h * k, r * k), op[2], op[3], op[4] * k, op[5], op[6]))
            elif op[0] == "circle":
                a, b, r = op[1]
                self.ops.append(("circle", (x + a * k, y + b * k, r * k), op[2], op[3], op[4] * k, op[5], op[6]))
            elif op[0] == "path":
                moved = tuple((c[0], *[(x if i % 2 == 0 else y) + v * k for i, v in enumerate(c[1:])]) for c in op[1])
                self.ops.append(("path", moved, op[2], op[3], op[4] * k, op[5], op[6]))
            else:
                self.ops.append(op)

    def image(self, x, y, w, h, png: bytes):
        self.ops.append(("image", (x, y, w, h), png))

    def paragraph(self, x, y, value, width, size=16, fill="muted", face="regular", lines=3, leading=1.32, anchor="start"):
        for i, row in enumerate(wrap(value, width, size, face, lines)):
            self.text(x, y, row, size, fill, face, anchor)
            y += size * leading
        return y

    @contextmanager
    def group(self, ref: str = "", tip: str = ""):
        """`ref` links the shapes to an entry of the document, `tip` is read on hover."""
        self.ops.append(("open", ref, tip))
        yield self
        self.ops.append(("close",))

    # Parts that occur in many graphics --------------------------------------

    def icon(self, name, x, y, size=24, stroke="ink", sw=1.7, fill=None):
        from app.renderers.art.icons import ICONS

        k = size / 24
        for part in ICONS[name]:
            kind, *values = part
            solid = kind.endswith("!")
            paint = (stroke, None) if solid else (fill, stroke)
            if kind[0] == "p":
                commands = [
                    (c[0], *[(x if i % 2 == 0 else y) + v * k for i, v in enumerate(c[1:])])
                    for c in parse_path(values[0])
                ]
                self.path(commands, *paint, sw * k)
            elif kind[0] == "c":
                self.circle(x + values[0] * k, y + values[1] * k, values[2] * k, *paint, sw * k)
            else:
                a, b, w, h, r = values
                self.rect(x + a * k, y + b * k, w * k, h * k, *paint, sw * k, r * k)

    def chip(self, x, y, label, color_name="doc", size=14, icon=None, solid=False, right=False, width=0):
        """A small label with a colored ground. Returns its width."""
        value, size = fit(label, width - 20 if width else 1000, size, "semibold", 13)
        w = text_width(value, size, "semibold") + 20 + (20 if icon else 0)
        if right:
            x -= w
        h = size + 10
        self.rect(x, y, w, h, color_name if solid else color_name + "+86", None, r=6)
        tone = "white" if solid else color_name + "-12"
        if icon:
            self.icon(icon, x + 8, y + h / 2 - 8, 16, tone)
        self.text(x + 10 + (20 if icon else 0), y + h / 2, value, size, tone, "semibold", mid=True)
        return w

    def legend(self, x, y, entries, size=14):
        """Entries: (kind, color, text) with kind line, dash, box, ring or dot."""
        for kind, tone, label in entries:
            if kind in {"line", "dash"}:
                self.line((x, y), (x + 30, y), stroke=tone, sw=3, dash=(7, 5) if kind == "dash" else None)
                x += 38
            elif kind == "ring":
                self.circle(x + 7, y, 6, None, tone, 2)
                x += 21
            elif kind == "dot":
                self.circle(x + 7, y, 7, tone)
                x += 21
            else:
                self.rect(x, y - 7, 14, 14, tone, r=3)
                x += 21
            x += self.text(x, y, label, size, "muted", mid=True) + 24
        return x

    def iso(self, x, y, w, d, h, tone, op=1.0):
        """A box in isometric view. x, y is its upper corner on the ground."""
        self.poly([iso(x, y, 0, d), iso(x, y, w, d), iso(x, y, w, d, h), iso(x, y, 0, d, h)], tone + "-22", op=op)
        self.poly([iso(x, y, w, 0), iso(x, y, w, d), iso(x, y, w, d, h), iso(x, y, w, 0, h)], tone + "-48", op=op)
        self.poly([iso(x, y, 0, 0, h), iso(x, y, w, 0, h), iso(x, y, w, d, h), iso(x, y, 0, d, h)], tone, op=op)

    # The editable plan ------------------------------------------------------

    def node(self, key, x, y, w, h, label, detail="", tone="doc", shape="box", parent=""):
        self.nodes.append(dict(key=key, x=x, y=y, w=w, h=h, label=label, detail=detail, tone=tone, shape=shape, parent=parent))

    def edge(self, source, target, label="", tone="doc", dash=False, arrow=False):
        self.edges.append(dict(source=source, target=target, label=label, tone=tone, dash=dash, arrow=arrow))

    # Output -----------------------------------------------------------------

    def _paint(self, tone, mode):
        if tone is None:
            return "none"
        light, dark = color(tone, self.accent)
        if mode == "theme":
            return light if light == dark else f"var(--k{light[1:]}{dark[1:]},{light})"
        return dark if mode == "dark" else light

    def palette(self) -> set[tuple[str, str]]:
        tones = set()
        for op in self.ops:
            if op[0] in {"rect", "circle", "path"}:
                tones |= {op[2], op[3]}
            elif op[0] == "text":
                tones.add(op[3])
        return {pair for tone in tones - {None} if (pair := color(tone, self.accent))[0] != pair[1]}

    def svg(self, mode="light", *, standalone=True, label="") -> str:
        weights = {"regular": "400", "semibold": "600", "bold": "700", "condensed": "700"}
        parts = []
        for op in self.ops:
            kind = op[0]
            if kind == "open":
                ref = f' data-ref="{escape(op[1])}"' if op[1] and mode == "theme" else ""
                parts.append(f"<g{ref}>" + (f"<title>{escape(op[2])}</title>" if op[2] else ""))
            elif kind == "close":
                parts.append("</g>")
            elif kind == "image":
                x, y, w, h = op[1]
                parts.append(
                    f'<image x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}" '
                    f'href="data:image/png;base64,{base64.b64encode(op[2]).decode("ascii")}"/>'
                )
            elif kind == "text":
                x, y, size = op[1]
                family = "Sofia Sans Condensed" if op[4] == "condensed" else "Sofia Sans"
                anchor = "" if op[5] == "start" else f' text-anchor="{op[5]}"'
                parts.append(
                    f'<text x="{_n(x)}" y="{_n(y)}" font-size="{_n(size)}" font-family="{family}" '
                    f'font-weight="{weights[op[4]]}" fill="{self._paint(op[3], mode)}"{anchor}>{escape(op[2])}</text>'
                )
            else:
                _, geometry, fill, stroke, sw, opacity, dash = op
                style = f' fill="{self._paint(fill, mode)}"'
                if stroke:
                    style += f' stroke="{self._paint(stroke, mode)}" stroke-width="{_n(sw)}"'
                    if kind == "path" and sw < 12:
                        style += ' stroke-linecap="round" stroke-linejoin="round"'
                    if dash:
                        style += f' stroke-dasharray="{" ".join(map(_n, dash))}"'
                if opacity != 1:
                    # Not `opacity`: that makes the PNG renderer build a full layer per shape.
                    style += f' fill-opacity="{opacity:g}" stroke-opacity="{opacity:g}"'
                if kind == "rect":
                    x, y, w, h, r = geometry
                    parts.append(
                        f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}"'
                        + (f' rx="{_n(r)}"' if r else "") + style + "/>"
                    )
                elif kind == "circle":
                    x, y, r = geometry
                    parts.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(r)}"{style}/>')
                else:
                    data = "".join(c[0] + " ".join(map(_n, c[1:])) for c in geometry)
                    parts.append(f'<path d="{data}"{style}/>')
        pad = 0 if self.bleed else 2
        size = f' width="{_n(self.width)}" height="{_n(self.height)}"' if standalone else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg"{size} viewBox="{-pad} {-pad} {_n(self.width + 2 * pad)} {_n(self.height + 2 * pad)}" '
            f'role="img" aria-label="{escape(label or self.title)}">' + "".join(parts) + "</svg>"
        )

    def png(self, scale=2.0, mode="light", background="paper") -> bytes:
        key = (scale, mode, background)
        if key not in self._png:
            import resvg_py

            shade = color(background, self.accent)[1 if mode == "dark" else 0] if background else None
            self._png[key] = bytes(resvg_py.svg_to_bytes(
                svg_string=self.svg(mode), zoom=scale, background=shade,
                font_files=[str(FONT_DIR / name) for name in FACES.values()], font_family="Sofia Sans",
                skip_system_fonts=not _needs_system_font(self),
            ))
        return self._png[key]

    def png_base64(self) -> str:
        return base64.b64encode(self.png()).decode("ascii")

    def draw_pdf(self, pdf, x: float, y: float, width: float, mode="light") -> float:
        """Draw on a ReportLab canvas with the lower left corner at x, y."""
        from app.renderers.art.pdf_fonts import font_for

        k = width / self.width
        pdf.saveState()
        pdf.translate(x, y)
        pdf.scale(k, k)
        top = self.height
        from reportlab.lib.colors import HexColor

        for op in self.ops:
            kind = op[0]
            if kind in {"open", "close"}:
                continue
            if kind == "image":
                from io import BytesIO

                from reportlab.lib.utils import ImageReader

                ix, iy, w, h = op[1]
                pdf.drawImage(ImageReader(BytesIO(op[2])), ix, top - iy - h, w, h, mask="auto")
                continue
            if kind == "text":
                tx, ty, size = op[1]
                name = font_for(op[2], op[4], self.language)
                pdf.setFont(name, size)
                pdf.setFillColor(HexColor(self._paint(op[3], mode)))
                pdf.setFillAlpha(1)
                draw = {"start": pdf.drawString, "middle": pdf.drawCentredString, "end": pdf.drawRightString}[op[5]]
                draw(tx, top - ty, op[2])
                continue
            _, geometry, fill, stroke, sw, opacity, dash = op
            if fill:
                pdf.setFillColor(HexColor(self._paint(fill, mode)))
            if stroke:
                pdf.setStrokeColor(HexColor(self._paint(stroke, mode)))
                pdf.setLineWidth(sw)
                pdf.setDash(list(dash) if dash else [])
                pdf.setLineCap(0 if sw >= 12 else 1)
                pdf.setLineJoin(1)
            pdf.setFillAlpha(opacity)
            pdf.setStrokeAlpha(opacity)
            flags = dict(fill=int(bool(fill)), stroke=int(bool(stroke)))
            if kind == "rect":
                rx, ry, w, h, r = geometry
                if r:
                    pdf.roundRect(rx, top - ry - h, w, h, r, **flags)
                else:
                    pdf.rect(rx, top - ry - h, w, h, **flags)
            elif kind == "circle":
                pdf.circle(geometry[0], top - geometry[1], geometry[2], **flags)
            else:
                path = pdf.beginPath()
                for command in geometry:
                    points = [v if i % 2 == 0 else top - v for i, v in enumerate(command[1:])]
                    if command[0] == "M":
                        path.moveTo(*points)
                    elif command[0] == "L":
                        path.lineTo(*points)
                    elif command[0] == "C":
                        path.curveTo(*points)
                    else:
                        path.close()
                pdf.drawPath(path, **flags)
        pdf.restoreState()
        return self.height * k


def iso(x, y, a, b, z=0.0):
    """Ground coordinates a (to the right) and b (to the left), z upwards."""
    return x + (a - b) * 0.866, y + (a + b) * 0.5 - z


def _needs_system_font(canvas: Canvas) -> bool:
    return any(op[0] == "text" and any(ord(ch) >= 0x2E80 or 0x590 <= ord(ch) < 0x1E00 for ch in op[2]) for op in canvas.ops)
