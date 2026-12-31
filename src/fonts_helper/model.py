"""Core data types for the font index."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field

# Category identifiers. Order matters: it is the display order in the UI.
CATEGORIES = [
    "serif",
    "sans",
    "slab",
    "mono",
    "script",
    "display",
    "symbol",
    "unknown",
]

CATEGORY_LABELS = {
    "serif": "Serif",
    "sans": "Sans-serif",
    "slab": "Slab serif",
    "mono": "Monospace",
    "script": "Script & handwriting",
    "display": "Display & decorative",
    "symbol": "Symbol & icons",
    "unknown": "Uncategorized",
}


@dataclass
class Face:
    """A single installed font face (one style of one family)."""

    family: str
    style: str
    file: str
    index: int = 0
    # fontconfig-reported properties
    weight: int = 400          # normalised to CSS scale (100-900)
    width: int = 100           # CSS percentage, 100 == normal
    italic: bool = False
    oblique: bool = False
    spacing: int = 0           # fontconfig: 0 proportional, 90 dual, 100 mono
    foundry: str = ""
    fontformat: str = ""
    variable: bool = False
    scalable: bool = True
    outline: bool = True
    # probed from the font binary
    panose: list[int] = field(default_factory=list)
    family_class: int = 0
    axes: dict[str, list[float]] = field(default_factory=dict)
    glyph_count: int = 0
    units_per_em: int = 1000
    is_fixed_pitch: bool = False
    stem_flare: float | None = None
    scripts: list[str] = field(default_factory=list)
    codepoints: int = 0
    version: str = ""
    designer: str = ""
    license: str = ""
    probe_error: str = ""

    @property
    def css_style(self) -> str:
        if self.italic:
            return "italic"
        if self.oblique:
            return "oblique"
        return "normal"


@dataclass
class Family:
    """A font family: the unit the UI lists, filters and previews."""

    name: str
    faces: list[Face] = field(default_factory=list)
    category: str = "unknown"
    confidence: float = 0.0
    reasons: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    scripts: list[str] = field(default_factory=list)
    overridden: bool = False

    @property
    def weights(self) -> list[int]:
        return sorted({f.weight for f in self.faces})

    @property
    def widths(self) -> list[int]:
        return sorted({f.width for f in self.faces})

    @property
    def has_italic(self) -> bool:
        return any(f.italic or f.oblique for f in self.faces)

    @property
    def is_variable(self) -> bool:
        return any(f.variable or f.axes for f in self.faces)

    @property
    def axes(self) -> list[str]:
        out: list[str] = []
        for f in self.faces:
            for tag in f.axes:
                if tag not in out:
                    out.append(tag)
        return sorted(out)

    @property
    def representative(self) -> Face | None:
        """The face that best defines the family's look.

        Upright before italic and weight nearest regular, because that is
        the face a reader pictures and the only one whose geometry should
        drive classification.
        """
        if not self.faces:
            return None
        return min(
            self.faces,
            key=lambda f: (
                f.italic or f.oblique,
                abs(f.weight - 400),
                f.width != 100,
                f.style,
            ),
        )

    @property
    def files(self) -> list[str]:
        return sorted({f.file for f in self.faces})

    @property
    def glyph_count(self) -> int:
        return max((f.glyph_count for f in self.faces), default=0)

    @property
    def codepoints(self) -> int:
        return max((f.codepoints for f in self.faces), default=0)

    def to_json(self) -> dict:
        """Compact representation sent to the browser."""
        return {
            "name": self.name,
            "category": self.category,
            "confidence": round(self.confidence, 2),
            "reasons": self.reasons,
            "tags": self.tags,
            "scripts": self.scripts,
            "overridden": self.overridden,
            "weights": self.weights,
            "widths": self.widths,
            "italic": self.has_italic,
            "variable": self.is_variable,
            "axes": self.axes,
            "faceCount": len(self.faces),
            "glyphs": self.glyph_count,
            "codepoints": self.codepoints,
            "formats": sorted({f.fontformat for f in self.faces if f.fontformat}),
            "foundries": sorted({f.foundry for f in self.faces if f.foundry}),
            "files": self.files,
            "styles": [
                {
                    "style": f.style,
                    "weight": f.weight,
                    "width": f.width,
                    "style_css": f.css_style,
                    "file": f.file,
                }
                for f in sorted(self.faces, key=lambda f: (f.weight, f.italic, f.style))
            ],
        }


def face_from_dict(d: dict) -> Face:
    fields = {f.name for f in dataclasses.fields(Face)}
    return Face(**{k: v for k, v in d.items() if k in fields})
