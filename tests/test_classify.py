"""Category and style-tag assignment."""

from __future__ import annotations

import pytest

from fonts_helper.classify import (
    STYLE_TAGS,
    category_from_name,
    category_from_panose,
    classify,
    tags_from_name,
)
from fonts_helper.model import Face, Family
from fonts_helper.outlines import ShapeMetrics


def fam(name, **face_kw):
    face = Face(family=name, style="Regular", file=f"/fonts/{name}.ttf", **face_kw)
    return Family(name=name, faces=[face])


# --- name tokens ---------------------------------------------------------
@pytest.mark.parametrize(
    "name,expected",
    [
        ("Noto Sans", "sans"),
        ("Noto Serif", "serif"),
        ("JetBrains Mono", "mono"),
        ("Brush Script MT", "script"),
        ("Font Awesome 6 Free", "symbol"),
        ("Liberation Serif", "serif"),
        ("Kozuka Mincho Pr6N", "serif"),
        ("Roboto Slab", "slab"),
        ("DejaVu Sans Mono", "mono"),
    ],
)
def test_category_from_name(name, expected):
    hit = category_from_name(name)
    assert hit is not None and hit[0] == expected


def test_sans_serif_is_not_read_as_serif():
    """"Sans Serif" contains "serif" and must not be mistaken for one."""
    assert category_from_name("Sans Serif")[0] == "sans"
    assert category_from_name("Open Sans")[0] == "sans"


def test_tokens_match_whole_words_only():
    """"pen" must not match inside "Open", which would make it a script."""
    assert category_from_name("Open Sans")[0] == "sans"
    assert category_from_name("Harmonia Sans")[0] == "sans"


@pytest.mark.parametrize(
    "name,tag",
    [
        ("Comfortaa", "rounded"),
        ("Press Start 2P", "pixel"),
        ("USSR Stencil", "cut"),
        ("PF Stamps Pro", "distressed"),
        ("Rex Bold Inline", "striped"),
        ("Bank Gothic", "square"),
    ],
)
def test_tags_from_name(name, tag):
    assert tag in dict(tags_from_name(name))


# --- panose --------------------------------------------------------------
def test_panose_serif_and_sans():
    assert category_from_panose([2, 3, 0, 0])[0] == "serif"
    assert category_from_panose([2, 11, 0, 0])[0] == "sans"
    assert category_from_panose([3, 0, 0, 0])[0] == "script"
    assert category_from_panose([5, 0, 0, 0])[0] == "symbol"
    assert category_from_panose([2, 11, 0, 9])[0] == "mono"


def test_zeroed_panose_is_ignored():
    """Most fonts leave panose blank; that must not be read as a category."""
    assert category_from_panose([0] * 10) is None
    assert category_from_panose([]) is None


# --- full classification -------------------------------------------------
def test_fontconfig_monospace_wins():
    """The fixed-pitch flag comes from the font's own metrics, so it wins."""
    f = fam("Some Display Face", spacing=100)
    classify(f)
    assert f.category == "mono"
    assert f.confidence > 0.9


def test_name_and_panose_agreeing_raises_confidence():
    weak = fam("Noto Serif")
    classify(weak)
    strong = fam("Noto Serif")
    strong.faces[0].panose = [2, 3, 5, 2, 0, 0, 0, 0, 0, 0]
    classify(strong)
    assert strong.confidence > weak.confidence


def test_geometry_classifies_an_unnamed_font():
    """With no usable name or panose, the outlines decide."""
    f = fam("Zyzzyva 2000")
    metrics = ShapeMetrics(glyphs_measured=6, stem_flare=2.8)
    classify(f, metrics)
    assert f.category == "serif"
    assert "serifs" in f.tags
    assert any("outline analysis" in r for r in f.reasons)


def test_serif_and_no_serif_are_never_both_claimed():
    f = fam("Noto Serif")
    classify(f, ShapeMetrics(glyphs_measured=6, stem_flare=1.0))
    assert not ("serifs" in f.tags and "no-serifs" in f.tags)


def test_named_serif_beats_a_contradicting_measurement():
    """A name is strong evidence; one odd face must not flip the family."""
    f = fam("Bitter")
    classify(f, ShapeMetrics(glyphs_measured=6, stem_flare=1.0))
    assert f.category == "slab"
    assert "no-serifs" not in f.tags


def test_every_tag_is_declared():
    f = fam("Grunge Stencil Inline Rounded Pixel")
    classify(f, ShapeMetrics(glyphs_measured=6))
    assert set(f.tags).issubset(STYLE_TAGS)


def test_reasons_are_always_recorded():
    f = fam("Noto Sans")
    classify(f)
    assert f.reasons, "a classified family must explain itself"


def test_unknown_stays_unknown_without_evidence():
    f = fam("Qwrtzl")
    classify(f, None)
    assert f.category == "unknown"
    assert f.confidence == 0.0
