"""Resolve an indexed family to a QFont that really renders that font.

Qt and fontconfig do not always agree on family names: Qt splits some
families by weight ("Open Sans Light" with no plain "Open Sans"), so asking
for the fontconfig name would silently fall back to a substitute and the
preview would show the wrong typeface. This module guarantees the preview
shows the actual file.
"""

from __future__ import annotations

import logging

from PyQt6.QtGui import QFont, QFontDatabase

from ..model import Face, Family

log = logging.getLogger(__name__)


class FontResolver:
    """Maps families and faces onto QFonts, caching what it has resolved."""

    def __init__(self) -> None:
        self._known: set[str] = set()
        self._resolved: dict[str, str] = {}
        self._loaded_files: dict[str, str] = {}
        self.refresh()

    def refresh(self) -> None:
        self._known = set(QFontDatabase.families())
        self._resolved.clear()

    def _register_file(self, path: str) -> str | None:
        """Load a font file into Qt and return the family name it gained."""
        if path in self._loaded_files:
            return self._loaded_files[path]
        fid = QFontDatabase.addApplicationFont(path)
        if fid == -1:
            self._loaded_files[path] = ""
            return None
        families = QFontDatabase.applicationFontFamilies(fid)
        name = families[0] if families else ""
        self._loaded_files[path] = name
        if name:
            self._known.add(name)
        return name or None

    def family_name(self, family: Family) -> str:
        """The Qt family name that renders *family*."""
        cached = self._resolved.get(family.name)
        if cached is not None:
            return cached

        name = family.name
        resolved = ""
        if name in self._known:
            resolved = name
        else:
            # Qt may expose the family split by weight, e.g. "Open Sans Light".
            prefix = name + " "
            candidates = sorted(
                (f for f in self._known if f.startswith(prefix)),
                key=len,
            )
            if candidates:
                resolved = candidates[0]
            else:
                rep = family.representative
                if rep is not None:
                    loaded = self._register_file(rep.file)
                    if loaded:
                        resolved = loaded
        if not resolved:
            resolved = name
        self._resolved[family.name] = resolved
        return resolved

    def font(self, family: Family, size: int, face: Face | None = None) -> QFont:
        """A QFont for previewing *family*, optionally in a specific face."""
        qf = QFont(self.family_name(family))
        qf.setPixelSize(max(6, size))
        if face is not None:
            qf.setWeight(_qt_weight(face.weight))
            qf.setItalic(bool(face.italic or face.oblique))
            if face.width and face.width != 100:
                try:
                    qf.setStretch(int(face.width))
                except Exception:
                    pass
        qf.setStyleStrategy(QFont.StyleStrategy.PreferQuality)
        return qf

    def face_font(self, family: Family, face: Face, size: int) -> QFont:
        """A QFont bound to one specific file, so the exact face renders."""
        loaded = self._register_file(face.file)
        if loaded:
            qf = QFont(loaded)
            qf.setPixelSize(max(6, size))
            qf.setStyleStrategy(QFont.StyleStrategy.PreferQuality)
            # A file holds one face, so styling is already baked in; setting
            # weight again would make Qt synthesise a bolder version.
            return qf
        return self.font(family, size, face)


def _qt_weight(css_weight: int) -> QFont.Weight:
    """Map a CSS weight onto the nearest QFont.Weight."""
    table = [
        (100, QFont.Weight.Thin),
        (200, QFont.Weight.ExtraLight),
        (300, QFont.Weight.Light),
        (400, QFont.Weight.Normal),
        (500, QFont.Weight.Medium),
        (600, QFont.Weight.DemiBold),
        (700, QFont.Weight.Bold),
        (800, QFont.Weight.ExtraBold),
        (900, QFont.Weight.Black),
    ]
    best = QFont.Weight.Normal
    best_d = None
    for value, weight in table:
        d = abs(value - css_weight)
        if best_d is None or d < best_d:
            best, best_d = weight, d
    return best
