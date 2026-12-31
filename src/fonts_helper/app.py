"""The fonts-helper desktop application."""

from __future__ import annotations

import logging
import sys

from PyQt6.QtCore import QObject, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QFont, QGuiApplication, QIcon, QKeySequence, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import index as ix
from .model import Family
from .ui import theme as theming
from .ui.fontres import FontResolver
from .ui.grid import FontGrid
from .ui.sidebar import FilterSidebar
from .ui.specimen import SpecimenPage

log = logging.getLogger(__name__)

APP_NAME = "Fonts Helper"

# Ready-made sample texts; the field stays editable for anything else.
SAMPLES: list[tuple[str, str]] = [
    ("Pangram", "The quick brown fox jumps over the lazy dog"),
    ("Панграмма", "Съешь же ещё этих мягких французских булок, да выпей чаю"),
    ("Alphabet", "ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyz"),
    ("Алфавит", "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ абвгдеёжзийклмнопрстуфхцчшщъыьэюя"),
    ("Numbers", "0123456789  !?@#$%&*()[]{}/\\ +-=<> .,:;\"'"),
    ("Family name", ""),
]

SORTS: list[tuple[str, str]] = [
    ("Name (A–Z)", "name"),
    ("Name (Z–A)", "name_desc"),
    ("Most styles", "styles"),
    ("Most characters", "coverage"),
    ("Category", "category"),
]


class ScanWorker(QObject):
    """Builds the index off the GUI thread."""

    progress = pyqtSignal(int, int, str)
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, refresh: bool):
        super().__init__()
        self._refresh = refresh

    def run(self) -> None:
        try:
            index = ix.load_or_build(
                progress=lambda d, t, m: self.progress.emit(d, t, m),
                refresh=self._refresh,
            )
        except Exception as exc:  # a broken font store must not kill the app
            log.exception("scan failed")
            self.failed.emit(str(exc))
            return
        self.finished.emit(index)


class MainWindow(QMainWindow):
    def __init__(self, refresh: bool = False):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1360, 880)
        self.setMinimumSize(520, 400)

        self._index: ix.FontIndex | None = None
        self._theme = theming.detect(QGuiApplication.palette())
        self._resolver = FontResolver()
        self._thread: QThread | None = None
        self._worker: ScanWorker | None = None

        self._build_ui()
        self._apply_theme()
        self._start_scan(refresh)

    # -- construction ---------------------------------------------------
    def _build_ui(self) -> None:
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        outer.addWidget(self._build_topbar())
        outer.addWidget(self._build_previewbar())

        self._progress = QProgressBar()
        self._progress.setTextVisible(False)
        self._progress.setFixedHeight(3)
        outer.addWidget(self._progress)

        # Browse page: sidebar + grid.
        browse = QWidget()
        browse_row = QHBoxLayout(browse)
        browse_row.setContentsMargins(0, 0, 0, 0)
        browse_row.setSpacing(0)
        self._sidebar = FilterSidebar()
        self._sidebar.changed.connect(self._refilter)
        browse_row.addWidget(self._sidebar)

        self._grid = FontGrid(self._resolver, self._theme)
        self._grid.activated.connect(self._open_specimen)
        self._grid.copied.connect(self._show_copied)
        browse_row.addWidget(self._grid, 1)

        self._specimen = SpecimenPage(self._resolver, self._theme)
        self._specimen.back.connect(self._close_specimen)
        self._specimen.override_changed.connect(self._apply_override)

        self._stack = QStackedWidget()
        self._stack.addWidget(browse)
        self._stack.addWidget(self._specimen)
        outer.addWidget(self._stack, 1)

        self.setCentralWidget(root)

        # Transient confirmation, floating above the page.
        self._toast = QLabel("", root)
        self._toast.setObjectName("Toast")
        self._toast.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._toast.hide()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._toast.hide)

        # Shortcuts
        find = QAction(self)
        find.setShortcut(QKeySequence.StandardKey.Find)
        find.triggered.connect(lambda: self._search.setFocus())
        self.addAction(find)
        back = QAction(self)
        back.setShortcut(QKeySequence(Qt.Key.Key_Escape))
        back.triggered.connect(self._escape)
        self.addAction(back)
        rescan = QAction(self)
        rescan.setShortcut(QKeySequence.StandardKey.Refresh)
        rescan.triggered.connect(lambda: self._start_scan(True))
        self.addAction(rescan)

    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("TopBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(20, 12, 20, 12)
        row.setSpacing(14)

        titles = QVBoxLayout()
        titles.setSpacing(0)
        title = QLabel(APP_NAME)
        title.setObjectName("AppTitle")
        titles.addWidget(title)
        self._subtitle = QLabel("Scanning installed fonts…")
        self._subtitle.setObjectName("AppSub")
        titles.addWidget(self._subtitle)
        wrap = QWidget()
        wrap.setLayout(titles)
        row.addWidget(wrap)

        self._filters_btn = QPushButton("Hide filters")
        self._filters_btn.setObjectName("Toggle")
        self._filters_btn.setCheckable(True)
        self._filters_btn.setChecked(True)
        self._filters_btn.setToolTip("Show or hide the filter sidebar")
        self._filters_btn.toggled.connect(self._toggle_filters)
        row.addWidget(self._filters_btn)

        self._search = QLineEdit()
        self._search.setObjectName("SearchInput")
        self._search.setPlaceholderText("Search fonts by name…")
        self._search.setClearButtonEnabled(True)
        self._search.setMinimumWidth(140)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(120)
        self._debounce.timeout.connect(self._refilter)
        self._search.textChanged.connect(lambda _: self._debounce.start())
        row.addWidget(self._search, 1)

        self._sort = QComboBox()
        for label, key in SORTS:
            self._sort.addItem(label, key)
        self._sort.currentIndexChanged.connect(lambda _: self._refilter())
        row.addWidget(self._sort)

        self._rescan = QPushButton("Rescan")
        self._rescan.clicked.connect(lambda: self._start_scan(True))
        row.addWidget(self._rescan)
        return bar

    def _build_previewbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("PreviewBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(20, 10, 20, 10)
        row.setSpacing(12)

        self._sample_pick = QComboBox()
        for label, _ in SAMPLES:
            self._sample_pick.addItem(label)
        self._sample_pick.currentIndexChanged.connect(self._pick_sample)
        row.addWidget(self._sample_pick)

        self._preview = QLineEdit(SAMPLES[0][1])
        self._preview.setPlaceholderText("Type anything to preview it in every font…")
        self._preview.textChanged.connect(self._preview_changed)
        row.addWidget(self._preview, 1)

        size_label = QLabel("Size")
        size_label.setObjectName("CountLabel")
        row.addWidget(size_label)
        self._size = QSlider(Qt.Orientation.Horizontal)
        self._size.setRange(12, 96)
        self._size.setValue(34)
        self._size.setFixedWidth(150)
        self._size.valueChanged.connect(self._size_changed)
        row.addWidget(self._size)
        self._size_value = QLabel("34")
        self._size_value.setObjectName("CountLabel")
        self._size_value.setFixedWidth(28)
        row.addWidget(self._size_value)

        self._count = QLabel("")
        self._count.setObjectName("CountLabel")
        row.addWidget(self._count)
        return bar

    def _apply_theme(self) -> None:
        self.setStyleSheet(theming.stylesheet(self._theme))
        self._grid.set_theme(self._theme)
        self._specimen.set_theme(self._theme)

    # -- scanning -------------------------------------------------------
    def _start_scan(self, refresh: bool) -> None:
        if self._thread is not None:
            return
        self._rescan.setEnabled(False)
        self._progress.setRange(0, 0)
        self._progress.setVisible(True)
        self._subtitle.setText("Scanning installed fonts…")

        self._thread = QThread(self)
        self._worker = ScanWorker(refresh)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_scanned)
        self._worker.failed.connect(self._on_failed)
        self._thread.start()

    def _on_progress(self, done: int, total: int, message: str) -> None:
        if total:
            self._progress.setRange(0, total)
            self._progress.setValue(done)
        self._subtitle.setText(f"Reading fonts… {done}/{total}")

    def _finish_thread(self) -> None:
        if self._thread:
            self._thread.quit()
            self._thread.wait()
            self._thread.deleteLater()
        self._thread = None
        self._worker = None
        self._rescan.setEnabled(True)
        self._progress.setVisible(False)

    def _on_failed(self, message: str) -> None:
        self._finish_thread()
        self._subtitle.setText("Scan failed")
        QMessageBox.warning(
            self,
            "Could not read the font collection",
            f"{message}\n\nfonts-helper needs fontconfig (fc-list) to list installed fonts.",
        )

    def _on_scanned(self, index: ix.FontIndex) -> None:
        self._finish_thread()
        self._index = index
        self._resolver.refresh()
        self._sidebar.populate(index)
        self._subtitle.setText(
            f"{len(index.families)} families · {index.face_count} styles installed"
        )
        self._refilter()

    # -- filtering ------------------------------------------------------
    def _toggle_filters(self, visible: bool) -> None:
        self._sidebar.setVisible(visible)
        self._update_filter_button()

    def _update_filter_button(self) -> None:
        active = self._sidebar.active_count()
        suffix = f" ({active})" if active else ""
        action = "Hide" if self._filters_btn.isChecked() else "Show"
        self._filters_btn.setText(f"{action} filters{suffix}")

    def _refilter(self) -> None:
        if not self._index:
            return
        sel = self._sidebar.selection()
        families = self._index.filter(
            query=self._search.text(),
            categories=sel["categories"],
            tags=sel["tags"],
            scripts=sel["scripts"],
            variable=sel["variable"],
            italic=sel["italic"],
        )
        families = self._sorted(families)
        self._grid.set_families(families)
        total = len(self._index.families)
        active = self._sidebar.active_count()
        self._update_filter_button()
        if len(families) == total:
            self._count.setText(f"{total} families")
        else:
            suffix = f" · {active} filter" + ("s" if active != 1 else "") if active else ""
            self._count.setText(f"{len(families)} of {total}{suffix}")

    def _sorted(self, families: list[Family]) -> list[Family]:
        key = self._sort.currentData()
        if key == "name_desc":
            return sorted(families, key=lambda f: f.name.lower(), reverse=True)
        if key == "styles":
            return sorted(families, key=lambda f: (-len(f.faces), f.name.lower()))
        if key == "coverage":
            return sorted(families, key=lambda f: (-f.codepoints, f.name.lower()))
        if key == "category":
            return sorted(families, key=lambda f: (f.category, f.name.lower()))
        return sorted(families, key=lambda f: f.name.lower())

    # -- preview --------------------------------------------------------
    def _preview_changed(self, text: str) -> None:
        self._grid.set_preview_text(text)

    def _pick_sample(self, i: int) -> None:
        if 0 <= i < len(SAMPLES):
            self._preview.setText(SAMPLES[i][1])

    def _size_changed(self, value: int) -> None:
        self._size_value.setText(str(value))
        self._grid.set_preview_size(value)

    # -- navigation -----------------------------------------------------
    def _open_specimen(self, family: Family) -> None:
        self._specimen.set_preview_text(self._preview.text())
        self._specimen.show_family(family)
        self._stack.setCurrentIndex(1)

    def _close_specimen(self) -> None:
        self._stack.setCurrentIndex(0)

    def _escape(self) -> None:
        if self._stack.currentIndex() == 1:
            self._close_specimen()
        elif self._search.text():
            self._search.clear()

    def _show_copied(self, name: str) -> None:
        self._toast.setText(f"Copied  \u201c{name}\u201d")
        self._toast.adjustSize()
        self._place_toast()
        self._toast.show()
        self._toast.raise_()
        self._toast_timer.start(1800)

    def _place_toast(self) -> None:
        parent = self._toast.parentWidget()
        if parent is None:
            return
        size = self._toast.size()
        self._toast.move(
            max(0, (parent.width() - size.width()) // 2),
            max(0, parent.height() - size.height() - 32),
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._toast.isVisible():
            self._place_toast()

    def _apply_override(self, family_name: str, category: str, tags: list[str]) -> None:
        ix.save_override(family_name, category=category, tags=tags)
        if not self._index:
            return
        for fam in self._index.families:
            if fam.name == family_name:
                fam.category = category
                fam.overridden = True
                fam.confidence = 1.0
                if "set manually" not in fam.reasons:
                    fam.reasons = ["set manually"] + fam.reasons
                break
        try:
            self._index.save()
        except OSError:
            pass
        self._sidebar.populate(self._index)
        self._refilter()


def _app_icon() -> QIcon:
    """A simple glyph-based icon, drawn so no asset file is needed at runtime."""
    from PyQt6.QtCore import QRectF
    from PyQt6.QtGui import QColor, QPainter, QPainterPath

    pix = QPixmap(256, 256)
    pix.fill(QColor(0, 0, 0, 0))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(16, 16, 224, 224), 48, 48)
    p.fillPath(path, QColor("#1a73e8"))
    f = QFont("DejaVu Serif")
    f.setPixelSize(170)
    f.setWeight(QFont.Weight.Bold)
    p.setFont(f)
    p.setPen(QColor("#ffffff"))
    p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, "A")
    p.end()
    return QIcon(pix)


def run(refresh: bool = False) -> int:
    QApplication.setApplicationName(APP_NAME)
    QApplication.setApplicationDisplayName(APP_NAME)
    QApplication.setDesktopFileName("io.github.fonts_helper.FontsHelper")
    app = QApplication(sys.argv[:1])
    # The base size for unstyled widgets. Set here rather than in the
    # stylesheet so that per-widget setFont() calls still win.
    base = app.font()
    base.setPixelSize(14)
    app.setFont(base)
    app.setWindowIcon(_app_icon())
    window = MainWindow(refresh=refresh)
    window.show()
    return app.exec()
