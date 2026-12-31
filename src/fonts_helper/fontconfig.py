"""Enumerate installed fonts through fontconfig (`fc-list`).

fontconfig is the authority on what is actually installed and visible to
applications on this system, so it drives enumeration. Richer per-file
metadata is added later by :mod:`fonts_helper.probe`.
"""

from __future__ import annotations

import logging
import shutil
import subprocess

from .model import Face

log = logging.getLogger(__name__)

# fc-list's --format does not expand \x escapes, so records are joined with
# a literal token that cannot occur inside a family name or a path.
_FIELDS = [
    "family",
    "style",
    "file",
    "index",
    "weight",
    "width",
    "slant",
    "spacing",
    "foundry",
    "fontformat",
    "variable",
    "scalable",
    "outline",
]
_TOKEN = "@@FH@@"
_FORMAT = _TOKEN.join("%{" + f + "}" for f in _FIELDS) + "\n"

# fontconfig weight (0-215) -> CSS weight (100-900).
_FC_WEIGHT = [
    (0, 100),
    (40, 200),
    (50, 300),
    (55, 350),
    (75, 380),
    (80, 400),
    (100, 500),
    (180, 600),
    (200, 700),
    (205, 800),
    (210, 900),
    (215, 950),
]

# fontconfig width (50-200) is already a percentage of normal.
_NORMAL_WIDTH = 100


class FontconfigError(RuntimeError):
    """Raised when fontconfig is unavailable or unusable."""


def available() -> bool:
    return shutil.which("fc-list") is not None


def fc_weight_to_css(value: int) -> int:
    """Map a fontconfig weight onto the CSS 100-900 scale."""
    best = 400
    best_dist = None
    for fc, css in _FC_WEIGHT:
        dist = abs(fc - value)
        if best_dist is None or dist < best_dist:
            best, best_dist = css, dist
    return best


def _to_int(raw: str, default: int = 0) -> int:
    raw = raw.strip()
    if not raw:
        return default
    try:
        return int(float(raw))
    except ValueError:
        return default


def _to_bool(raw: str, default: bool = False) -> bool:
    raw = raw.strip().lower()
    if not raw:
        return default
    return raw in {"true", "1", "yes"}


def parse_line(line: str) -> Face | None:
    """Parse one `fc-list --format` record into a :class:`Face`."""
    parts = line.split(_TOKEN)
    if len(parts) != len(_FIELDS):
        return None
    rec = dict(zip(_FIELDS, parts))

    path = rec["file"].strip()
    if not path:
        return None

    # `family` may carry several localised names; the first is the canonical one.
    families = [f.strip() for f in rec["family"].split(",") if f.strip()]
    if not families:
        return None

    styles = [s.strip() for s in rec["style"].split(",") if s.strip()]
    slant = _to_int(rec["slant"])

    return Face(
        family=families[0],
        style=styles[0] if styles else "Regular",
        file=path,
        index=_to_int(rec["index"]),
        weight=fc_weight_to_css(_to_int(rec["weight"], 80)),
        width=_to_int(rec["width"], _NORMAL_WIDTH) or _NORMAL_WIDTH,
        italic=slant == 100,
        oblique=slant >= 110,
        spacing=_to_int(rec["spacing"]),
        foundry=rec["foundry"].strip().strip("-") if rec["foundry"].strip() not in {"unknown", "NONE", ""} else "",
        fontformat=rec["fontformat"].strip(),
        variable=_to_bool(rec["variable"]),
        scalable=_to_bool(rec["scalable"], True),
        outline=_to_bool(rec["outline"], True),
    )


def list_faces() -> list[Face]:
    """Return every font face fontconfig reports as installed."""
    if not available():
        raise FontconfigError(
            "fc-list not found. Install fontconfig to enumerate system fonts."
        )
    proc = subprocess.run(
        ["fc-list", "--format", _FORMAT],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        raise FontconfigError(f"fc-list failed: {proc.stderr.strip()[:200]}")

    faces: list[Face] = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        face = parse_line(line)
        if face is not None:
            faces.append(face)
    log.info("fontconfig reported %d faces", len(faces))
    return faces
