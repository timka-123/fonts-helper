"""Synthetic fonts with known shapes, so geometry tests are deterministic."""

from __future__ import annotations

import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

UPEM = 1000
STEM = 100          # stem width
HEIGHT = 700        # cap height
SERIF_OVERHANG = 100


def _draw(contours: list[list[tuple[int, int]]]):
    """Build a TrueType glyph from closed polygons."""
    pen = TTGlyphPen(None)
    for contour in contours:
        pen.moveTo(contour[0])
        for point in contour[1:]:
            pen.lineTo(point)
        pen.closePath()
    return pen.glyph()


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def plain_stem():
    """A bare vertical bar: no serifs, solid, one stroke."""
    return _draw([rect(0, 0, STEM, HEIGHT)])


def serif_stem():
    """A stem with a flared foot and head, like a serif 'l'.

    Drawn as one merged I-beam outline rather than overlapping rectangles,
    because that is how a real font stores it and overlaps would confuse a
    scanline.
    """
    x0, x1 = 0, STEM
    sx0, sx1 = -SERIF_OVERHANG, STEM + SERIF_OVERHANG
    bar = 60
    return _draw([[
        (sx0, 0), (sx1, 0), (sx1, bar), (x1, bar),
        (x1, HEIGHT - bar), (sx1, HEIGHT - bar), (sx1, HEIGHT), (sx0, HEIGHT),
        (sx0, HEIGHT - bar), (x0, HEIGHT - bar), (x0, bar), (sx0, bar),
    ]])


def cut_stem():
    """A stem split by a wide horizontal gap, like a stencil."""
    return _draw([
        rect(0, 0, STEM, 300),
        rect(0, 420, STEM, HEIGHT),
    ])


def inline_stem():
    """A wide stroke with an inner line running up it."""
    return _draw([
        rect(0, 0, 120, HEIGHT),
        rect(180, 0, 300, HEIGHT),
    ])


def round_o(cx=350, cy=350, r=350):
    """A circular 'o' built from real quadratic curves."""
    k = int(r * 0.5523)
    pen = TTGlyphPen(None)
    pen.moveTo((cx, cy - r))
    pen.qCurveTo((cx + k, cy - r), (cx + r, cy - k), (cx + r, cy))
    pen.qCurveTo((cx + r, cy + k), (cx + k, cy + r), (cx, cy + r))
    pen.qCurveTo((cx - k, cy + r), (cx - r, cy + k), (cx - r, cy))
    pen.qCurveTo((cx - r, cy - k), (cx - k, cy - r), (cx, cy - r))
    pen.closePath()
    return pen.glyph()


def curved_stem():
    """A stem whose corners are all rounded off, like a soft sans."""
    r = 30
    pen = TTGlyphPen(None)
    pen.moveTo((r, 0))
    pen.lineTo((STEM - r, 0))
    pen.qCurveTo((STEM, 0), (STEM, r))
    pen.lineTo((STEM, HEIGHT - r))
    pen.qCurveTo((STEM, HEIGHT), (STEM - r, HEIGHT))
    pen.lineTo((r, HEIGHT))
    pen.qCurveTo((0, HEIGHT), (0, HEIGHT - r))
    pen.lineTo((0, r))
    pen.qCurveTo((0, 0), (r, 0))
    pen.closePath()
    return pen.glyph()


def _glyph_name(ch: str) -> str:
    """A glyph name that is safe for the post table, which is latin-1."""
    if len(ch) == 1 and ch.isascii() and ch.isalnum():
        return ch
    return "uni%04X" % ord(ch) if len(ch) == 1 else ch


def build_font(path, glyphs: dict[str, object], family="Test Family", panose=None):
    """Write a minimal but valid TTF containing *glyphs*.

    Keys are the characters to map; glyph names are derived so that
    non-ASCII characters remain representable in the post table.
    """
    named = {_glyph_name(ch): glyph for ch, glyph in glyphs.items()}
    cmap = {ord(ch): _glyph_name(ch) for ch in glyphs if len(ch) == 1}
    order = [".notdef", *sorted(named)]
    fb = FontBuilder(UPEM, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    allglyphs = {".notdef": _draw([rect(0, 0, 10, 10)]), **named}
    fb.setupGlyf(allglyphs)
    fb.setupHorizontalMetrics({g: (600, 0) for g in order})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": family, "styleName": "Regular",
                       "fullName": family, "psName": family.replace(" ", "")})
    fb.setupOS2()
    if panose:
        for attr, value in zip(
            ("bFamilyType", "bSerifStyle", "bWeight", "bProportion", "bContrast",
             "bStrokeVariation", "bArmStyle", "bLetterform", "bMidline", "bXHeight"),
            panose,
        ):
            setattr(fb.font["OS/2"].panose, attr, value)
    fb.setupPost()
    fb.save(str(path))
    return str(path)


@pytest.fixture
def make_font(tmp_path):
    """Factory: make_font('name.ttf', {'l': plain_stem()}) -> path."""
    def _make(name, glyphs, **kw):
        return build_font(tmp_path / name, glyphs, **kw)
    return _make


@pytest.fixture
def measure_glyphs():
    """Measure a dict of glyphs through the real analysis pipeline."""
    import logging

    from fontTools.ttLib import TTFont

    from fonts_helper.outlines import measure

    logging.getLogger("fontTools").setLevel(logging.ERROR)

    def _measure(path):
        font = TTFont(path, lazy=True)
        try:
            return measure(font.getGlyphSet(), font.getBestCmap(), UPEM)
        finally:
            font.close()
    return _measure
