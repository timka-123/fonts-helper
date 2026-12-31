"""Detail page for one family: every face, a size ramp and the reasoning."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QFontMetrics, QGuiApplication
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..classify import STYLE_TAGS
from ..model import CATEGORIES, CATEGORY_LABELS, Family
from .fontres import FontResolver
from .theme import Theme

RAMP_SIZES = (14, 18, 24, 32, 44, 60)


class SpecimenPage(QScrollArea):
    """A full page of detail about a single family."""

    back = pyqtSignal()
    override_changed = pyqtSignal(str, str, list)  # family, category, tags

    def __init__(self, resolver: FontResolver, theme: Theme, parent=None):
        super().__init__(parent)
        self._resolver = resolver
        self._theme = theme
        self._family: Family | None = None
        self._preview_text = "The quick brown fox jumps over the lazy dog"
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._body = QWidget()
        self._layout = QVBoxLayout(self._body)
        self._layout.setContentsMargins(36, 24, 36, 48)
        self._layout.setSpacing(0)
        self.setWidget(self._body)

    def set_preview_text(self, text: str) -> None:
        self._preview_text = text
        if self._family:
            self.show_family(self._family)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme

    # -- rendering ------------------------------------------------------
    def show_family(self, family: Family) -> None:
        self._family = family
        while self._layout.count():
            item = self._layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        t = self._theme
        sample = self._preview_text or family.name

        # Back link
        back = QPushButton("←  Back to all fonts")
        back.setObjectName("Ghost")
        back.setCursor(Qt.CursorShape.PointingHandCursor)
        back.clicked.connect(self.back.emit)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 8)
        row.addWidget(back)
        row.addStretch(1)
        self._layout.addWidget(_wrap(row))

        # Title + metadata
        name = QLabel(family.name)
        name.setObjectName("SpecimenName")
        name.setWordWrap(True)
        self._layout.addWidget(name)

        rep = family.representative
        bits = [
            f"{len(family.faces)} style" + ("s" if len(family.faces) != 1 else ""),
            CATEGORY_LABELS.get(family.category, family.category),
        ]
        if family.is_variable:
            bits.append("variable: " + ", ".join(family.axes))
        if family.glyph_count:
            bits.append(f"{family.glyph_count} glyphs")
        if family.codepoints:
            bits.append(f"{family.codepoints} characters")
        if rep and rep.foundry:
            bits.append(rep.foundry)
        meta = QLabel("  ·  ".join(bits))
        meta.setObjectName("SpecimenMeta")
        meta.setWordWrap(True)
        self._layout.addWidget(meta)
        self._layout.addSpacing(18)

        # Big hero preview
        hero = _PreviewLabel(sample, self._resolver.font(family, 54))
        self._layout.addWidget(hero)
        self._layout.addSpacing(8)

        # Why this category
        if family.reasons:
            self._layout.addWidget(_section("WHY THIS CATEGORY"))
            card = QVBoxLayout()
            card.setContentsMargins(16, 12, 16, 12)
            card.setSpacing(2)
            conf = QLabel(
                f"Classified as <b>{CATEGORY_LABELS.get(family.category, family.category)}</b>"
                + (
                    f" · {family.confidence:.0%} confidence"
                    if not family.overridden
                    else " · set manually"
                )
            )
            conf.setObjectName("Reason")
            card.addWidget(conf)
            for reason in family.reasons:
                lab = QLabel("•  " + reason)
                lab.setObjectName("Reason")
                lab.setWordWrap(True)
                card.addWidget(lab)
            frame = _wrap(card)
            frame.setObjectName("Card")
            self._layout.addWidget(frame)
            self._layout.addSpacing(8)

        # Manual override
        self._layout.addWidget(_section("CORRECT THE CATEGORY"))
        ov = QHBoxLayout()
        ov.setContentsMargins(0, 0, 0, 0)
        combo = QComboBox()
        for cat in CATEGORIES:
            combo.addItem(CATEGORY_LABELS.get(cat, cat), cat)
        idx = CATEGORIES.index(family.category) if family.category in CATEGORIES else 0
        combo.setCurrentIndex(idx)
        combo.currentIndexChanged.connect(
            lambda _: self.override_changed.emit(
                family.name, combo.currentData(), list(family.tags)
            )
        )
        ov.addWidget(QLabel("Category:"))
        ov.addWidget(combo)
        ov.addStretch(1)
        self._layout.addWidget(_wrap(ov))
        self._layout.addSpacing(8)

        # Tags
        if family.tags:
            self._layout.addWidget(_section("STYLE TAGS"))
            flow = QHBoxLayout()
            flow.setContentsMargins(0, 0, 0, 0)
            flow.setSpacing(6)
            for tag in family.tags:
                en, ru, _ = STYLE_TAGS.get(tag, (tag, "", ""))
                chip = QPushButton(f"{en}  ·  {ru}" if ru else en)
                chip.setObjectName("Chip")
                chip.setEnabled(False)
                flow.addWidget(chip)
            flow.addStretch(1)
            self._layout.addWidget(_wrap(flow))
            self._layout.addSpacing(8)

        # Writing systems
        if family.scripts:
            self._layout.addWidget(_section("WRITING SYSTEMS & COVERAGE"))
            scripts = QLabel("  ".join(family.scripts))
            scripts.setObjectName("SpecimenMeta")
            scripts.setWordWrap(True)
            self._layout.addWidget(scripts)
            self._layout.addSpacing(8)

        # Size ramp
        self._layout.addWidget(_section("SIZES"))
        for size in RAMP_SIZES:
            line = QHBoxLayout()
            line.setContentsMargins(0, 0, 0, 0)
            tag = QLabel(f"{size}")
            tag.setObjectName("SpecimenMeta")
            tag.setFixedWidth(34)
            line.addWidget(tag, 0, Qt.AlignmentFlag.AlignVCenter)
            line.addWidget(_PreviewLabel(sample, self._resolver.font(family, size)), 1)
            self._layout.addWidget(_wrap(line))
        self._layout.addSpacing(8)

        # Every face
        self._layout.addWidget(_section("STYLES IN THIS FAMILY"))
        for face in sorted(
            family.faces, key=lambda f: (f.weight, f.italic or f.oblique, f.style)
        ):
            line = QVBoxLayout()
            line.setContentsMargins(0, 6, 0, 6)
            line.setSpacing(2)
            desc = f"{face.style}  ·  {face.weight}"
            if face.width != 100:
                desc += f"  ·  width {face.width}%"
            if face.italic or face.oblique:
                desc += "  ·  italic"
            head = QLabel(desc)
            head.setObjectName("SpecimenMeta")
            line.addWidget(head)
            line.addWidget(_PreviewLabel(sample, self._resolver.face_font(family, face, 30)))
            self._layout.addWidget(_wrap(line))

        # Files
        self._layout.addWidget(_section("FILES"))
        for path in family.files:
            row2 = QHBoxLayout()
            row2.setContentsMargins(0, 0, 0, 0)
            lab = QLabel(path)
            lab.setObjectName("Reason")
            lab.setWordWrap(True)
            lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            row2.addWidget(lab, 1)
            copy = QPushButton("Copy")
            copy.setObjectName("Ghost")
            copy.clicked.connect(lambda _, p=path: _copy(p))
            row2.addWidget(copy, 0)
            self._layout.addWidget(_wrap(row2))

        self._layout.addStretch(1)
        self.verticalScrollBar().setValue(0)


class _PreviewLabel(QLabel):
    """A single line of sample text rendered in a given font."""

    def __init__(self, text: str, font: QFont, parent=None):
        super().__init__(text, parent)
        self.setFont(font)
        self.setWordWrap(False)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        # Decorative fonts often overflow their nominal line height, so the
        # label is sized from the font's real metrics.
        self.setMinimumHeight(QFontMetrics(font).height() + 6)


def _section(title: str) -> QLabel:
    label = QLabel(title)
    label.setObjectName("SectionTitle")
    return label


def _wrap(layout) -> QFrame:
    frame = QFrame()
    frame.setLayout(layout)
    return frame


def _copy(text: str) -> None:
    clip = QGuiApplication.clipboard()
    if clip:
        clip.setText(text)
