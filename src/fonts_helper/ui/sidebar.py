"""Faceted filter sidebar."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..classify import STYLE_TAGS, TAG_AXES
from ..index import FontIndex
from ..model import CATEGORIES, CATEGORY_LABELS

SIDEBAR_WIDTH = 220
# Writing systems beyond this count are hidden behind "show all", since the
# list is dominated by scripts a given user never needs.
SCRIPTS_SHOWN = 8


class FilterSidebar(QScrollArea):
    """Checkbox facets for category, style tags, writing system and more."""

    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumWidth(160)
        self.setMaximumWidth(280)
        self.setFixedWidth(SIDEBAR_WIDTH)
        self.setFrameShape(QScrollArea.Shape.NoFrame)

        self._body = QWidget()
        self._body.setObjectName("Sidebar")
        self._layout = QVBoxLayout(self._body)
        self._layout.setContentsMargins(18, 8, 14, 24)
        self._layout.setSpacing(0)
        self.setWidget(self._body)

        self._category_boxes: dict[str, QCheckBox] = {}
        self._tag_boxes: dict[str, QCheckBox] = {}
        self._script_boxes: dict[str, QCheckBox] = {}
        self._variable: QCheckBox | None = None
        self._italic: QCheckBox | None = None
        self._extra_scripts: list[QCheckBox] = []
        self._more_button: QPushButton | None = None

    # -- construction ---------------------------------------------------
    def populate(self, index: FontIndex) -> None:
        """(Re)build the facets from the indexed collection."""
        while self._layout.count():
            item = self._layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._category_boxes.clear()
        self._tag_boxes.clear()
        self._script_boxes.clear()
        self._extra_scripts.clear()

        header = QHBoxLayout()
        title = QLabel("FILTERS")
        title.setObjectName("SectionTitle")
        header.addWidget(title)
        header.addStretch(1)
        clear = QPushButton("Clear all")
        clear.setObjectName("Ghost")
        clear.clicked.connect(self.clear)
        header.addWidget(clear)
        wrap = QWidget()
        wrap.setLayout(header)
        self._layout.addWidget(wrap)

        # Categories
        cat_counts = index.categories()
        self._add_section("CATEGORY")
        for cat in CATEGORIES:
            n = cat_counts.get(cat, 0)
            if not n:
                continue
            box = self._add_check(f"{CATEGORY_LABELS.get(cat, cat)}", n)
            self._category_boxes[cat] = box

        # Style tags, grouped by the axis they describe.
        tag_counts = index.tag_counts()
        for axis, (label, ru) in TAG_AXES.items():
            rows = [
                (tag, tag_counts.get(tag, 0))
                for tag, meta in STYLE_TAGS.items()
                if meta[2] == axis and tag_counts.get(tag, 0)
            ]
            if not rows:
                continue
            self._add_section(label.upper(), subtitle=ru)
            for tag, n in sorted(rows, key=lambda kv: -kv[1]):
                en, rulabel, _ = STYLE_TAGS[tag]
                box = self._add_check(en, n, tooltip=rulabel)
                self._tag_boxes[tag] = box

        # Writing systems
        script_counts = index.script_counts()
        if script_counts:
            self._add_section("WRITING SYSTEM")
            ordered = sorted(script_counts.items(), key=lambda kv: -kv[1])
            for i, (name, n) in enumerate(ordered):
                box = self._add_check(name, n)
                self._script_boxes[name] = box
                if i >= SCRIPTS_SHOWN:
                    box.setVisible(False)
                    self._extra_scripts.append(box)
            if self._extra_scripts:
                more = QPushButton(f"Show {len(self._extra_scripts)} more")
                more.setObjectName("Ghost")
                more.clicked.connect(self._toggle_scripts)
                self._more_button = more
                self._layout.addWidget(more)

        # Properties
        self._add_section("PROPERTIES")
        self._variable = self._add_check("Variable fonts", None)
        self._italic = self._add_check("Has italics", None)
        self._layout.addStretch(1)

    def _add_section(self, title: str, subtitle: str | None = None) -> None:
        label = QLabel(title)
        label.setObjectName("SectionTitle")
        self._layout.addWidget(label)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setObjectName("SectionSub")
            sub.setWordWrap(True)
            self._layout.addWidget(sub)

    def _add_check(self, label: str, count: int | None, tooltip: str = "") -> QCheckBox:
        text = f"{label}  ({count})" if count is not None else label
        # Qt reads a single "&" as a mnemonic marker and swallows it.
        box = QCheckBox(text.replace("&", "&&"))
        if tooltip:
            box.setToolTip(tooltip)
        box.toggled.connect(lambda _: self.changed.emit())
        self._layout.addWidget(box)
        return box

    def _toggle_scripts(self) -> None:
        show = not self._extra_scripts[0].isVisible()
        for box in self._extra_scripts:
            box.setVisible(show)
        if self._more_button:
            self._more_button.setText(
                "Show fewer" if show else f"Show {len(self._extra_scripts)} more"
            )

    # -- state ----------------------------------------------------------
    def selection(self) -> dict:
        return {
            "categories": [c for c, b in self._category_boxes.items() if b.isChecked()],
            "tags": [t for t, b in self._tag_boxes.items() if b.isChecked()],
            "scripts": [s for s, b in self._script_boxes.items() if b.isChecked()],
            "variable": True if self._variable and self._variable.isChecked() else None,
            "italic": True if self._italic and self._italic.isChecked() else None,
        }

    def active_count(self) -> int:
        sel = self.selection()
        return (
            len(sel["categories"])
            + len(sel["tags"])
            + len(sel["scripts"])
            + (1 if sel["variable"] else 0)
            + (1 if sel["italic"] else 0)
        )

    def clear(self) -> None:
        for group in (self._category_boxes, self._tag_boxes, self._script_boxes):
            for box in group.values():
                box.blockSignals(True)
                box.setChecked(False)
                box.blockSignals(False)
        for box in (self._variable, self._italic):
            if box:
                box.blockSignals(True)
                box.setChecked(False)
                box.blockSignals(False)
        self.changed.emit()

    def check_category(self, category: str) -> None:
        box = self._category_boxes.get(category)
        if box:
            box.setChecked(True)

    def check_tag(self, tag: str) -> None:
        box = self._tag_boxes.get(tag)
        if box:
            box.setChecked(True)
