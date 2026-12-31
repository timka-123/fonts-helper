"""Outline measurement: the visual criteria the app categorises by."""

from __future__ import annotations

import pytest

from fonts_helper import classify
from fonts_helper.outlines import measure

from conftest import (
    _draw,
    curved_stem,
    cut_stem,
    inline_stem,
    plain_stem,
    rect,
    round_o,
    serif_stem,
)


def test_serif_stem_flares_at_the_foot(make_font, measure_glyphs):
    """A stem with serifs is three times the stem width at its foot."""
    path = make_font("serif.ttf", {"l": serif_stem(), "n": serif_stem()})
    m = measure_glyphs(path)
    assert m.stem_flare == pytest.approx(3.0, abs=0.15)
    assert m.stem_flare >= classify.SERIF_FLARE_MIN


def test_plain_stem_does_not_flare(make_font, measure_glyphs):
    path = make_font("sans.ttf", {"l": plain_stem(), "n": plain_stem()})
    m = measure_glyphs(path)
    assert m.stem_flare == pytest.approx(1.0, abs=0.05)
    assert m.stem_flare <= classify.SANS_FLARE_MAX


def test_cut_stem_reports_two_runs(make_font, measure_glyphs):
    """A stencil-style gap splits the stroke along its length."""
    path = make_font("cut.ttf", {"l": cut_stem(), "n": cut_stem()})
    m = measure_glyphs(path)
    assert m.stem_runs >= classify.CUT_RUNS_MIN


def test_solid_stem_is_one_run(make_font, measure_glyphs):
    path = make_font("solid.ttf", {"l": plain_stem(), "n": plain_stem()})
    m = measure_glyphs(path)
    assert m.stem_runs == 1


def test_inline_stroke_splits_across(make_font, measure_glyphs):
    """An inner line divides the stroke across its width."""
    path = make_font("inline.ttf", {"l": inline_stem(), "n": inline_stem()})
    m = measure_glyphs(path)
    assert m.stroke_crossings >= classify.STRIPE_CROSSINGS_MIN


def test_solid_stroke_is_one_part(make_font, measure_glyphs):
    path = make_font("plain.ttf", {"l": plain_stem(), "n": plain_stem()})
    m = measure_glyphs(path)
    assert m.stroke_crossings < classify.STRIPE_CROSSINGS_MIN


def test_rectangular_glyphs_look_like_pixel_art(make_font, measure_glyphs):
    glyphs = {ch: _draw([rect(0, 0, 400, 700)]) for ch in "lnoHE"}
    path = make_font("pixel.ttf", glyphs)
    m = measure_glyphs(path)
    assert m.curve_ratio <= classify.PIXEL_CURVE_MAX
    assert m.right_angle_ratio >= classify.PIXEL_RIGHT_MIN
    assert m.axis_aligned_ratio >= classify.PIXEL_AXIS_MIN
    tags = dict(classify.tags_from_geometry(m))
    assert "pixel" in tags


def test_curved_glyphs_have_no_sharp_corners(make_font, measure_glyphs):
    glyphs = {"l": curved_stem(), "n": curved_stem(), "o": round_o()}
    path = make_font("round.ttf", glyphs)
    m = measure_glyphs(path)
    assert m.curve_ratio >= classify.ROUNDED_CURVE_MIN
    assert m.sharp_corner_ratio <= classify.ROUNDED_SHARP_MAX


def test_pixel_grid_is_detected(make_font, measure_glyphs):
    """Coordinates on a coarse grid are the giveaway of a pixel font."""
    glyphs = {ch: _draw([rect(0, 0, 400, 600)]) for ch in "lnoHE"}
    path = make_font("grid.ttf", glyphs)
    m = measure_glyphs(path)
    assert m.grid_quantum >= 100


def test_missing_probe_glyphs_do_not_crash(make_font, measure_glyphs):
    """A symbol font with none of the probe letters must still measure."""
    path = make_font("symbols.ttf", {"★": _draw([rect(0, 0, 500, 500)])})
    m = measure_glyphs(path)
    assert m.glyphs_measured == 0
    assert m.stem_flare is None
    assert classify.tags_from_geometry(m) == []


def test_empty_glyph_set_is_safe():
    m = measure({}, {}, 1000)
    assert m.glyphs_measured == 0


def test_glyphs_with_no_measurable_stem_do_not_raise():
    """A regression guard: an empty max() once crashed a real font's probe.

    The failure was cached as a permanent "unknown" category, so the probe
    must degrade to "no measurement" rather than raising.
    """
    from fonts_helper.outlines import _detail_profile, _stem_profile

    empty = {}
    assert _stem_profile(empty, {}) is None
    assert _detail_profile(empty, {}) == (1.0, 1.0)


def test_probe_never_raises_on_a_degenerate_glyph(make_font, measure_glyphs):
    """A zero-area glyph must not abort the scan."""
    path = make_font("flat.ttf", {"l": _draw([rect(0, 0, 100, 0)]), "n": plain_stem()})
    m = measure_glyphs(path)
    assert m is not None
