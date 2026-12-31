"""Parsing of fc-list output."""

from __future__ import annotations

import pytest

from fonts_helper.fontconfig import _TOKEN, fc_weight_to_css, parse_line


def line(**kw):
    fields = {
        "family": "Test Sans",
        "style": "Regular",
        "file": "/usr/share/fonts/test.ttf",
        "index": "0",
        "weight": "80",
        "width": "100",
        "slant": "0",
        "spacing": "",
        "foundry": "TEST",
        "fontformat": "TrueType",
        "variable": "False",
        "scalable": "True",
        "outline": "True",
    }
    fields.update(kw)
    order = [
        "family", "style", "file", "index", "weight", "width", "slant",
        "spacing", "foundry", "fontformat", "variable", "scalable", "outline",
    ]
    return _TOKEN.join(fields[k] for k in order)


def test_parses_a_regular_face():
    face = parse_line(line())
    assert face.family == "Test Sans"
    assert face.weight == 400
    assert face.width == 100
    assert not face.italic
    assert face.foundry == "TEST"


def test_italic_and_oblique_are_distinguished():
    assert parse_line(line(slant="100")).italic
    assert parse_line(line(slant="110")).oblique
    assert not parse_line(line(slant="0")).italic


@pytest.mark.parametrize(
    "fc,css",
    [("0", 100), ("40", 200), ("50", 300), ("80", 400), ("100", 500),
     ("200", 700), ("210", 900)],
)
def test_weight_scale_mapping(fc, css):
    assert parse_line(line(weight=fc)).weight == css


def test_weight_mapping_is_nearest_not_exact():
    """fontconfig emits values between its own constants."""
    assert fc_weight_to_css(79) == 400    # just under Regular (80)
    assert fc_weight_to_css(201) == 700   # just over Bold (200)
    assert fc_weight_to_css(204) == 800   # nearer ExtraBold (205)


def test_localised_family_names_take_the_first():
    face = parse_line(line(family="Test Sans,テスト"))
    assert face.family == "Test Sans"


def test_empty_spacing_means_proportional():
    assert parse_line(line(spacing="")).spacing == 0
    assert parse_line(line(spacing="100")).spacing == 100


def test_placeholder_foundries_are_dropped():
    assert parse_line(line(foundry="unknown")).foundry == ""
    assert parse_line(line(foundry="NONE")).foundry == ""


def test_malformed_lines_are_skipped():
    assert parse_line("not a record") is None
    assert parse_line("") is None
    assert parse_line(line(file="")) is None


def test_missing_numbers_fall_back_to_defaults():
    face = parse_line(line(weight="", width="", index=""))
    assert face.weight == 400
    assert face.width == 100
    assert face.index == 0
