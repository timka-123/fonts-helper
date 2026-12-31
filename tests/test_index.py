"""Index construction, filtering, persistence and overrides."""

from __future__ import annotations

import json

import pytest

from fonts_helper.index import FontIndex, load_overrides, save_override
from fonts_helper.model import Face, Family


def make_family(name, category="sans", tags=(), scripts=(), faces=1, **kw):
    fs = [
        Face(family=name, style=f"S{i}", file=f"/f/{name}{i}.ttf", **kw)
        for i in range(faces)
    ]
    return Family(name=name, faces=fs, category=category, tags=list(tags), scripts=list(scripts))


@pytest.fixture
def index():
    idx = FontIndex(face_count=5)
    idx.families = [
        make_family("Alpha Sans", "sans", ["rounded", "no-serifs"], ["Latin"]),
        make_family("Beta Serif", "serif", ["serifs"], ["Latin", "Cyrillic"]),
        make_family("Gamma Mono", "mono", ["no-serifs"], ["Latin"], faces=3),
        make_family("Delta Pixel", "display", ["pixel", "distressed"], ["Latin"]),
    ]
    return idx


def test_filter_by_query(index):
    assert [f.name for f in index.filter(query="serif")] == ["Beta Serif"]
    assert index.filter(query="SERIF")[0].name == "Beta Serif"


def test_filter_by_category(index):
    assert len(index.filter(categories=["sans", "mono"])) == 2


def test_tags_combine_as_and(index):
    """Selecting two tags narrows the list rather than widening it."""
    assert len(index.filter(tags=["pixel"])) == 1
    assert len(index.filter(tags=["pixel", "distressed"])) == 1
    assert len(index.filter(tags=["pixel", "serifs"])) == 0


def test_scripts_combine_as_and(index):
    assert len(index.filter(scripts=["Latin"])) == 4
    assert len(index.filter(scripts=["Latin", "Cyrillic"])) == 1


def test_filters_compose(index):
    assert len(index.filter(query="a", categories=["serif"], scripts=["Cyrillic"])) == 1


def test_no_filters_returns_everything(index):
    assert len(index.filter()) == 4


def test_counts(index):
    assert index.categories()["sans"] == 1
    assert index.tag_counts()["no-serifs"] == 2
    assert index.script_counts()["Latin"] == 4


def test_roundtrip_through_cache(index, tmp_path):
    path = tmp_path / "index.json"
    index.save(path)
    loaded = FontIndex.load(path)
    assert [f.name for f in loaded.families] == [f.name for f in index.families]
    assert loaded.families[0].tags == index.families[0].tags
    assert len(loaded.families[2].faces) == 3


def test_cache_from_a_future_version_is_rejected(index, tmp_path):
    """A changed format must trigger a rescan, not a crash."""
    path = tmp_path / "index.json"
    index.save(path)
    data = json.loads(path.read_text())
    data["version"] = 999
    path.write_text(json.dumps(data))
    assert FontIndex.load(path) is None


def test_corrupt_cache_is_rejected(tmp_path):
    path = tmp_path / "index.json"
    path.write_text("{not json")
    assert FontIndex.load(path) is None


def test_missing_cache_is_none(tmp_path):
    assert FontIndex.load(tmp_path / "nope.json") is None


def test_overrides_persist(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    save_override("Alpha Sans", category="display", tags=["pixel"])
    data = load_overrides()
    assert data["Alpha Sans"]["category"] == "display"
    assert data["Alpha Sans"]["tags"] == ["pixel"]


def test_representative_face_prefers_upright_regular():
    fam = Family(name="X", faces=[
        Face(family="X", style="Bold", file="/b.ttf", weight=700),
        Face(family="X", style="Italic", file="/i.ttf", weight=400, italic=True),
        Face(family="X", style="Regular", file="/r.ttf", weight=400),
    ])
    assert fam.representative.style == "Regular"


def test_representative_falls_back_when_no_regular_exists():
    fam = Family(name="X", faces=[
        Face(family="X", style="Bold Italic", file="/bi.ttf", weight=700, italic=True),
        Face(family="X", style="Light", file="/l.ttf", weight=300),
    ])
    assert fam.representative.style == "Light"


def test_family_aggregates_its_faces():
    fam = Family(name="X", faces=[
        Face(family="X", style="Regular", file="/r.ttf", weight=400),
        Face(family="X", style="Bold", file="/b.ttf", weight=700),
        Face(family="X", style="Italic", file="/i.ttf", weight=400, italic=True),
    ])
    assert fam.weights == [400, 700]
    assert fam.has_italic
    assert len(fam.files) == 3


def test_cache_is_rejected_when_the_analysis_code_changes(index, tmp_path, monkeypatch):
    """A cache built by different analysis code must not be reused.

    Otherwise an improved classifier would leave existing users on their old
    results until something else happened to invalidate the cache.
    """
    from fonts_helper import index as ix

    path = tmp_path / "index.json"
    index.save(path)
    assert FontIndex.load(path) is not None

    monkeypatch.setattr(ix, "analysis_fingerprint", lambda: "different0000000")
    assert FontIndex.load(path) is None


def test_cache_records_the_fingerprint(index, tmp_path):
    from fonts_helper.index import analysis_fingerprint

    path = tmp_path / "index.json"
    index.save(path)
    assert json.loads(path.read_text())["analysis"] == analysis_fingerprint()


def test_fingerprint_is_stable():
    from fonts_helper.index import analysis_fingerprint

    assert analysis_fingerprint() == analysis_fingerprint()
    assert len(analysis_fingerprint()) == 16
