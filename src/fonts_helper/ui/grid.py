"""A virtualised card grid that previews each family in its own font.

Only the cards inside the viewport are painted, so a collection of several
thousand families scrolls without Qt having to load every font or build a
widget per family.
"""

from __future__ import annotations

from PyQt6.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtGui import (
    QClipboard,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import QAbstractScrollArea

from ..classify import STYLE_TAGS
from ..model import CATEGORY_LABELS, Family
from .fontres import FontResolver
from .theme import Theme

# Card geometry.
MIN_CARD_WIDTH = 200
MIN_CARD_WIDTH_WIDE = 330
CARD_GAP = 16
CARD_PADDING = 12
HEADER_HEIGHT = 26
CHIP_HEIGHT = 22
GRID_MARGIN = 16


def copy_font_name(name: str) -> None:
    """Put a family name on the clipboard.

    Both selections are set: X11 and Wayland paste the PRIMARY selection on
    a middle click, which is how the name is most likely to be pasted, while
    the regular clipboard is what Ctrl+V reads.
    """
    clipboard = QGuiApplication.clipboard()
    if clipboard is None:
        return
    clipboard.setText(name, QClipboard.Mode.Clipboard)
    if clipboard.supportsSelection():
        clipboard.setText(name, QClipboard.Mode.Selection)


class FontGrid(QAbstractScrollArea):
    """Scrollable grid of font preview cards."""

    activated = pyqtSignal(object)   # Family
    hovered = pyqtSignal(object)     # Family | None
    copied = pyqtSignal(str)         # family name put on the clipboard

    def __init__(self, resolver: FontResolver, theme: Theme, parent=None):
        super().__init__(parent)
        self._resolver = resolver
        self._theme = theme
        self._families: list[Family] = []
        self._preview_text = "The quick brown fox"
        self._preview_size = 34
        self._hover = -1
        self._columns = 1
        self._card_height = 150

        self.setFrameShape(QAbstractScrollArea.Shape.NoFrame)
        self.viewport().setMouseTracking(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.verticalScrollBar().setSingleStep(42)

    # -- data -----------------------------------------------------------
    def set_families(self, families: list[Family]) -> None:
        self._families = families
        self._hover = -1
        self._relayout()
        self.verticalScrollBar().setValue(0)

    def set_preview_text(self, text: str) -> None:
        self._preview_text = text
        self.viewport().update()

    def set_preview_size(self, size: int) -> None:
        self._preview_size = size
        self._relayout()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.viewport().update()

    def family_at(self, pos: QPoint) -> Family | None:
        i = self._index_at(pos)
        return self._families[i] if 0 <= i < len(self._families) else None

    # -- layout ---------------------------------------------------------
    def _relayout(self) -> None:
        width = self.viewport().width() - 2 * GRID_MARGIN
        if width <= 0:
            return
        # Allow a single column down to a narrow width so the window can be
        # squeezed hard enough to show one font per row.
        if width < MIN_CARD_WIDTH_WIDE - CARD_GAP:
            min_w = MIN_CARD_WIDTH
        else:
            min_w = MIN_CARD_WIDTH_WIDE
        self._columns = max(1, (width + CARD_GAP) // (min_w + CARD_GAP))
        # The preview line needs room for the font's own ascent and descent.
        preview_block = int(self._preview_size * 1.42) + 10
        self._card_height = (
            CARD_PADDING * 2 + HEADER_HEIGHT + preview_block + CHIP_HEIGHT + 10
        )
        rows = (len(self._families) + self._columns - 1) // max(1, self._columns)
        total = rows * (self._card_height + CARD_GAP) + 2 * GRID_MARGIN
        bar = self.verticalScrollBar()
        bar.setPageStep(max(1, self.viewport().height()))
        bar.setRange(0, max(0, total - self.viewport().height()))
        self.viewport().update()

    def _card_width(self) -> int:
        width = self.viewport().width() - 2 * GRID_MARGIN
        return int((width - CARD_GAP * (self._columns - 1)) / max(1, self._columns))

    def _card_rect(self, i: int) -> QRect:
        row, col = divmod(i, max(1, self._columns))
        w = self._card_width()
        x = GRID_MARGIN + col * (w + CARD_GAP)
        y = GRID_MARGIN + row * (self._card_height + CARD_GAP)
        return QRect(x, y - self.verticalScrollBar().value(), w, self._card_height)

    def _index_at(self, pos: QPoint) -> int:
        if not self._families or self._columns < 1:
            return -1
        y = pos.y() + self.verticalScrollBar().value() - GRID_MARGIN
        x = pos.x() - GRID_MARGIN
        if y < 0 or x < 0:
            return -1
        stride = self._card_height + CARD_GAP
        row = int(y // stride)
        if y - row * stride > self._card_height:
            return -1
        w = self._card_width()
        col = int(x // (w + CARD_GAP))
        if col >= self._columns or x - col * (w + CARD_GAP) > w:
            return -1
        i = row * self._columns + col
        return i if i < len(self._families) else -1

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout()

    # -- interaction ----------------------------------------------------
    def mouseMoveEvent(self, event):
        i = self._index_at(event.pos())
        if i != self._hover:
            self._hover = i
            self.setCursor(
                Qt.CursorShape.PointingHandCursor if i >= 0 else Qt.CursorShape.ArrowCursor
            )
            self.hovered.emit(self._families[i] if i >= 0 else None)
            self.viewport().update()

    def leaveEvent(self, event):
        if self._hover != -1:
            self._hover = -1
            self.hovered.emit(None)
            self.viewport().update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        i = self._index_at(event.pos())
        if not (0 <= i < len(self._families)):
            return
        family = self._families[i]
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit(family)
        elif event.button() == Qt.MouseButton.MiddleButton:
            copy_font_name(family.name)
            self.copied.emit(family.name)

    def mousePressEvent(self, event):
        # Claim the middle button on press as well, so the press and release
        # form one gesture and nothing else interprets it as a paste.
        if event.button() == Qt.MouseButton.MiddleButton:
            event.accept()
            return
        super().mousePressEvent(event)

    # -- painting -------------------------------------------------------
    def paintEvent(self, event):
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        t = self._theme
        painter.fillRect(event.rect(), t.q("bg"))

        if not self._families:
            self._paint_empty(painter)
            painter.end()
            return

        # Work out which rows intersect the viewport and draw only those.
        stride = self._card_height + CARD_GAP
        top = self.verticalScrollBar().value()
        first_row = max(0, (top - GRID_MARGIN) // stride)
        last_row = (top + self.viewport().height() - GRID_MARGIN) // stride + 1
        start = int(first_row) * self._columns
        end = min(len(self._families), int(last_row + 1) * self._columns)

        for i in range(start, end):
            rect = self._card_rect(i)
            if rect.bottom() < 0 or rect.top() > self.viewport().height():
                continue
            self._paint_card(painter, rect, self._families[i], i == self._hover)
        painter.end()

    def _paint_empty(self, painter: QPainter) -> None:
        t = self._theme
        painter.setPen(QPen(t.q("text_faint")))
        f = QFont()
        f.setPixelSize(16)
        painter.setFont(f)
        painter.drawText(
            self.viewport().rect(),
            Qt.AlignmentFlag.AlignCenter,
            "No fonts match these filters.\nTry clearing a filter or changing the search.",
        )

    def _paint_card(self, painter: QPainter, rect: QRect, fam: Family, hover: bool) -> None:
        t = self._theme
        path = QPainterPath()
        path.addRoundedRect(float(rect.x()), float(rect.y()), float(rect.width()), float(rect.height()), 12, 12)
        painter.fillPath(path, t.q("surface_alt" if hover else "surface"))
        painter.setPen(QPen(t.q("accent") if hover else t.q("border"), 1))
        painter.drawPath(path)

        inner = rect.adjusted(CARD_PADDING, CARD_PADDING, -CARD_PADDING, -CARD_PADDING)

        # Header: family name on the left, face count on the right.
        name_font = QFont()
        name_font.setPixelSize(14)
        name_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(name_font)
        fm = QFontMetrics(name_font)
        count = f"{len(fam.faces)} style" + ("s" if len(fam.faces) != 1 else "")
        count_w = QFontMetrics(name_font).horizontalAdvance(count) + 10
        name_rect = QRect(inner.x(), inner.y(), inner.width() - count_w, HEADER_HEIGHT)
        painter.setPen(QPen(t.q("text")))
        painter.drawText(
            name_rect,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            fm.elidedText(fam.name, Qt.TextElideMode.ElideRight, name_rect.width()),
        )
        meta_font = QFont()
        meta_font.setPixelSize(12)
        painter.setFont(meta_font)
        painter.setPen(QPen(t.q("text_faint")))
        painter.drawText(
            QRect(inner.right() - count_w, inner.y(), count_w, HEADER_HEIGHT),
            int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
            count,
        )

        # The preview itself, drawn in the family's own font.
        preview_top = inner.y() + HEADER_HEIGHT + 2
        preview_h = inner.height() - HEADER_HEIGHT - CHIP_HEIGHT - 10
        preview_rect = QRect(inner.x(), preview_top, inner.width(), max(10, preview_h))
        preview_font = self._resolver.font(fam, self._preview_size)
        painter.setFont(preview_font)
        painter.setPen(QPen(t.q("text")))
        pfm = QFontMetrics(preview_font)
        text = pfm.elidedText(
            self._preview_text or fam.name,
            Qt.TextElideMode.ElideRight,
            preview_rect.width(),
        )
        painter.drawText(
            preview_rect,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            text,
        )

        # Footer chips: category first, then the style tags.
        chip_y = inner.bottom() - CHIP_HEIGHT + 2
        x = inner.x()
        x = self._paint_chip(
            painter,
            x,
            chip_y,
            CATEGORY_LABELS.get(fam.category, fam.category),
            accent=True,
            limit=inner.right(),
        )
        for tag in fam.tags:
            label = STYLE_TAGS.get(tag, (tag, "", ""))[0]
            if x >= inner.right() - 40:
                break
            x = self._paint_chip(painter, x, chip_y, label, accent=False, limit=inner.right())

    def _paint_chip(
        self,
        painter: QPainter,
        x: int,
        y: int,
        label: str,
        accent: bool,
        limit: int,
    ) -> int:
        t = self._theme
        font = QFont()
        font.setPixelSize(11)
        if accent:
            font.setWeight(QFont.Weight.DemiBold)
        fm = QFontMetrics(font)
        w = fm.horizontalAdvance(label) + 18
        if x + w > limit:
            w = limit - x
            if w < 30:
                return x
        rect = QRect(x, y, w, CHIP_HEIGHT - 2)
        path = QPainterPath()
        path.addRoundedRect(
            float(rect.x()), float(rect.y()), float(rect.width()), float(rect.height()), 10, 10
        )
        painter.fillPath(path, t.q("accent_soft") if accent else t.q("chip_bg"))
        painter.setFont(font)
        painter.setPen(QPen(t.q("accent") if accent else t.q("chip_text")))
        painter.drawText(
            rect,
            Qt.AlignmentFlag.AlignCenter,
            fm.elidedText(label, Qt.TextElideMode.ElideRight, rect.width() - 8),
        )
        return x + w + 6
