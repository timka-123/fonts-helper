"""Build, cache and query the font index."""

from __future__ import annotations

import concurrent.futures as cf
import dataclasses
import hashlib
import json
import logging
import os
import time
from collections.abc import Callable, Iterable
from pathlib import Path

from . import fontconfig
from .classify import classify
from .model import CATEGORIES, Face, Family, face_from_dict
from .outlines import ShapeMetrics
from .probe import probe_worker

log = logging.getLogger(__name__)

CACHE_VERSION = 4
Progress = Callable[[int, int, str], None]

# Modules whose code decides what ends up in the index. A cached index is
# only reusable if it was produced by the same analysis, so the cache
# records a fingerprint of their source and is rebuilt when it changes.
# Without this, improving the classifier would leave every existing user on
# their old results until something else happened to invalidate the cache.
_ANALYSIS_MODULES = ("outlines.py", "classify.py", "scripts.py", "probe.py", "fontconfig.py")


def analysis_fingerprint() -> str:
    """A short hash of the code that produces the index."""
    digest = hashlib.sha256()
    here = os.path.dirname(os.path.abspath(__file__))
    for name in _ANALYSIS_MODULES:
        try:
            with open(os.path.join(here, name), "rb") as fh:
                digest.update(fh.read())
        except OSError:  # running from a zip or stripped install
            digest.update(name.encode())
    return digest.hexdigest()[:16]


def cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    d = Path(base) / "fonts-helper"
    d.mkdir(parents=True, exist_ok=True)
    return d


def cache_path() -> Path:
    return cache_dir() / "index.json"


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    d = Path(base) / "fonts-helper"
    d.mkdir(parents=True, exist_ok=True)
    return d


def overrides_path() -> Path:
    return config_dir() / "overrides.json"


@dataclasses.dataclass
class FontIndex:
    families: list[Family] = dataclasses.field(default_factory=list)
    built_at: float = 0.0
    face_count: int = 0

    # -- queries --------------------------------------------------------
    def categories(self) -> dict[str, int]:
        counts = {c: 0 for c in CATEGORIES}
        for fam in self.families:
            counts[fam.category] = counts.get(fam.category, 0) + 1
        return counts

    def tag_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for fam in self.families:
            for t in fam.tags:
                counts[t] = counts.get(t, 0) + 1
        return counts

    def script_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for fam in self.families:
            for s in fam.scripts:
                counts[s] = counts.get(s, 0) + 1
        return counts

    def filter(
        self,
        query: str = "",
        categories: Iterable[str] | None = None,
        tags: Iterable[str] | None = None,
        scripts: Iterable[str] | None = None,
        variable: bool | None = None,
        italic: bool | None = None,
        min_weights: int = 0,
    ) -> list[Family]:
        cats = set(categories or [])
        want_tags = set(tags or [])
        want_scripts = set(scripts or [])
        q = query.strip().lower()

        out = []
        for fam in self.families:
            if q and q not in fam.name.lower():
                continue
            if cats and fam.category not in cats:
                continue
            if want_tags and not want_tags.issubset(fam.tags):
                continue
            if want_scripts and not want_scripts.issubset(fam.scripts):
                continue
            if variable is not None and fam.is_variable != variable:
                continue
            if italic is not None and fam.has_italic != italic:
                continue
            if min_weights and len(fam.weights) < min_weights:
                continue
            out.append(fam)
        return out

    # -- persistence ----------------------------------------------------
    def save(self, path: Path | None = None) -> Path:
        path = path or cache_path()
        payload = {
            "version": CACHE_VERSION,
            "analysis": analysis_fingerprint(),
            "built_at": self.built_at,
            "face_count": self.face_count,
            "families": [
                {
                    "name": fam.name,
                    "category": fam.category,
                    "confidence": fam.confidence,
                    "reasons": fam.reasons,
                    "tags": fam.tags,
                    "scripts": fam.scripts,
                    "overridden": fam.overridden,
                    "faces": [dataclasses.asdict(f) for f in fam.faces],
                }
                for fam in self.families
            ],
        }
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        tmp.replace(path)
        return path

    @classmethod
    def load(cls, path: Path | None = None) -> FontIndex | None:
        path = path or cache_path()
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
        if payload.get("version") != CACHE_VERSION:
            return None
        if payload.get("analysis") != analysis_fingerprint():
            log.info("analysis code changed since the cache was written; rescanning")
            return None
        idx = cls(built_at=payload.get("built_at", 0.0), face_count=payload.get("face_count", 0))
        for fd in payload.get("families", []):
            fam = Family(
                name=fd["name"],
                faces=[face_from_dict(x) for x in fd.get("faces", [])],
                category=fd.get("category", "unknown"),
                confidence=fd.get("confidence", 0.0),
                reasons=fd.get("reasons", []),
                tags=fd.get("tags", []),
                scripts=fd.get("scripts", []),
                overridden=fd.get("overridden", False),
            )
            idx.families.append(fam)
        return idx

    def is_stale(self) -> bool:
        """True when any indexed font file changed, or fonts were added."""
        try:
            current = {(f.file, f.index) for f in fontconfig.list_faces()}
        except fontconfig.FontconfigError:
            return False
        known = {(f.file, f.index) for fam in self.families for f in fam.faces}
        if current != known:
            return True
        for fam in self.families:
            for face in fam.faces:
                try:
                    if os.path.getmtime(face.file) > self.built_at:
                        return True
                except OSError:
                    return True
        return False


def group_faces(faces: list[Face]) -> dict[str, list[Face]]:
    groups: dict[str, list[Face]] = {}
    for face in faces:
        groups.setdefault(face.family, []).append(face)
    return groups


def build(
    progress: Progress | None = None,
    workers: int | None = None,
    with_geometry: bool = True,
) -> FontIndex:
    """Scan the system and build a fresh index."""
    faces = fontconfig.list_faces()
    idx = FontIndex(built_at=time.time(), face_count=len(faces))

    # Each distinct (file, face index) is probed once, however many families
    # reference it.
    targets = sorted({(f.file, f.index) for f in faces})
    results: dict[tuple[str, int], dict] = {}

    if with_geometry and targets:
        workers = workers or min(8, (os.cpu_count() or 2))
        total = len(targets)
        done = 0
        if progress:
            progress(0, total, "Reading font files")
        try:
            with cf.ProcessPoolExecutor(max_workers=workers) as pool:
                for path, index, fields in pool.map(probe_worker, targets, chunksize=8):
                    results[(path, index)] = fields
                    done += 1
                    if progress and (done % 25 == 0 or done == total):
                        progress(done, total, Path(path).name)
        except Exception as exc:
            log.warning("parallel probe failed (%s); falling back to serial", exc)
            for n, target in enumerate(targets, 1):
                path, index, fields = probe_worker(target)
                results[(path, index)] = fields
                if progress and (n % 25 == 0 or n == total):
                    progress(n, total, Path(path).name)

    shapes: dict[tuple[str, int], ShapeMetrics] = {}
    for key, fields in results.items():
        shape = fields.pop("_shape", None)
        if shape:
            shapes[key] = ShapeMetrics(**shape)

    # Merge probe results onto the faces.
    for face in faces:
        fields = results.get((face.file, face.index))
        if not fields:
            continue
        for k, v in fields.items():
            if k.startswith("_"):
                continue
            if hasattr(face, k) and v is not None:
                setattr(face, k, v)

    overrides = load_overrides()
    for name, group in group_faces(faces).items():
        fam = Family(name=name, faces=group)
        # Family-level script coverage is the union across its faces.
        scripts: list[str] = []
        for face in group:
            for s in face.scripts:
                if s not in scripts:
                    scripts.append(s)
        fam.scripts = scripts

        rep = fam.representative or group[0]
        classify(fam, shapes.get((rep.file, rep.index)))

        ov = overrides.get(name)
        if ov:
            if ov.get("category"):
                fam.category = ov["category"]
            if ov.get("tags") is not None:
                fam.tags = list(ov["tags"])
            fam.overridden = True
            fam.confidence = 1.0
            fam.reasons = ["set manually"] + fam.reasons
        idx.families.append(fam)

    idx.families.sort(key=lambda f: f.name.lower())
    if progress:
        progress(len(targets), len(targets), "Done")
    return idx


def load_overrides() -> dict[str, dict]:
    path = overrides_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_override(family: str, category: str | None = None, tags: list[str] | None = None) -> None:
    data = load_overrides()
    entry = data.setdefault(family, {})
    if category is not None:
        entry["category"] = category
    if tags is not None:
        entry["tags"] = tags
    overrides_path().write_text(json.dumps(data, indent=2), encoding="utf-8")


def clear_override(family: str) -> None:
    data = load_overrides()
    if data.pop(family, None) is not None:
        overrides_path().write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_or_build(progress: Progress | None = None, refresh: bool = False) -> FontIndex:
    if not refresh:
        cached = FontIndex.load()
        if cached is not None and not cached.is_stale():
            return cached
    idx = build(progress=progress)
    try:
        idx.save()
    except OSError as exc:
        log.warning("could not write cache: %s", exc)
    return idx
