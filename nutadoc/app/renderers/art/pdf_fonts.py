"""Register the NutaDoc faces for ReportLab and pick one that has every glyph."""

from __future__ import annotations

from functools import lru_cache

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont

from app.renderers.art.canvas import FACES, FONT_DIR


@lru_cache(maxsize=1)
def register() -> dict[str, str]:
    names = {}
    for face, file in FACES.items():
        name = f"NutaDoc-{face}"
        pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / file)))
        names[face] = name
    return names


@lru_cache(maxsize=1)
def glyphs() -> frozenset[int]:
    return frozenset(pdfmetrics.getFont(register()["regular"]).face.charToGlyph)


def _cjk() -> str:
    if "STSong-Light" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    return "STSong-Light"


def font_for(text: str, face: str = "regular", language: str = "de") -> str:
    names = register()
    missing = [ch for ch in text if ord(ch) not in glyphs()]
    if not missing:
        return names[face]
    if any(ord(ch) >= 0x2E80 for ch in missing):
        return _cjk()
    from app.renderers.pdf import fallback_fonts

    return fallback_fonts()[1 if face != "regular" else 0]
