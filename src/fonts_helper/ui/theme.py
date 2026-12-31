"""Colour tokens and the application stylesheet."""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtGui import QColor, QPalette


@dataclass(frozen=True)
class Theme:
    """A flat set of colour tokens, so widgets never hardcode a colour."""

    name: str
    bg: str            # window background
    surface: str       # cards, panels
    surface_alt: str   # hovered surface
    border: str        # hairlines
    border_strong: str
    text: str          # primary text
    text_dim: str      # secondary text
    text_faint: str    # tertiary text
    accent: str        # interactive accent
    accent_hover: str
    accent_soft: str   # accent background wash
    accent_text: str   # text on accent
    chip_bg: str
    chip_text: str
    selection: str
    shadow: str
    toast_bg: str
    toast_text: str

    @property
    def is_dark(self) -> bool:
        return self.name == "dark"

    def q(self, token: str) -> QColor:
        return QColor(getattr(self, token))


LIGHT = Theme(
    name="light",
    bg="#ffffff",
    surface="#ffffff",
    surface_alt="#f8f9fa",
    border="#e3e3e3",
    border_strong="#c7c7c7",
    text="#1f1f1f",
    text_dim="#5f6368",
    text_faint="#80868b",
    accent="#1a73e8",
    accent_hover="#1b66c9",
    accent_soft="#e8f0fe",
    accent_text="#ffffff",
    chip_bg="#f1f3f4",
    chip_text="#3c4043",
    selection="#d2e3fc",
    shadow="rgba(60,64,67,0.15)",
    toast_bg="#323232",
    toast_text="#ffffff",
)

DARK = Theme(
    name="dark",
    bg="#131314",
    surface="#1e1f20",
    surface_alt="#282a2c",
    border="#333537",
    border_strong="#444746",
    text="#e3e3e3",
    text_dim="#9aa0a6",
    text_faint="#80868b",
    accent="#8ab4f8",
    accent_hover="#a8c7fa",
    accent_soft="#1f3047",
    accent_text="#062e6f",
    chip_bg="#2d2f31",
    chip_text="#c4c7c5",
    selection="#2a4567",
    shadow="rgba(0,0,0,0.45)",
    toast_bg="#e3e3e3",
    toast_text="#1f1f1f",
)


def detect(palette: QPalette) -> Theme:
    """Choose light or dark to match the desktop's own palette."""
    bg = palette.color(QPalette.ColorRole.Window)
    # Rec. 601 luma is good enough to tell a dark desktop from a light one.
    luma = (0.299 * bg.red() + 0.587 * bg.green() + 0.114 * bg.blue()) / 255
    return DARK if luma < 0.5 else LIGHT


def stylesheet(t: Theme) -> str:
    """The application stylesheet, built from the theme tokens."""
    return f"""
    /* Containers stay transparent so a plain QWidget used purely for
       layout cannot paint the window colour on top of a surface panel.
       Anything that owns a background states it explicitly below.

       No font-size here either: a size set on QWidget cascades to every
       child and overrides setFont(), which would break the font previews.
       The base size comes from QApplication.setFont(). */
    QWidget {{
        background: transparent;
        color: {t.text};
    }}
    QMainWindow, QStackedWidget {{ background: {t.bg}; }}
    QLabel {{ background: transparent; }}

    /* ---- top bars ---- */
    #TopBar, #PreviewBar {{
        background: {t.surface};
        border-bottom: 1px solid {t.border};
    }}
    #AppTitle {{
        font-size: 20px;
        font-weight: 600;
        color: {t.text};
    }}
    #AppSub {{
        font-size: 12px;
        color: {t.text_faint};
    }}
    #CountLabel {{
        font-size: 13px;
        color: {t.text_dim};
    }}

    /* ---- inputs ---- */
    QLineEdit {{
        background: {t.surface_alt};
        border: 1px solid {t.border};
        border-radius: 20px;
        padding: 9px 16px;
        selection-background-color: {t.selection};
        selection-color: {t.text};
        color: {t.text};
    }}
    QLineEdit:focus {{
        border: 1px solid {t.accent};
        background: {t.surface};
    }}
    #SearchInput {{ font-size: 15px; }}

    QComboBox {{
        background: {t.surface};
        border: 1px solid {t.border};
        border-radius: 8px;
        padding: 7px 12px;
        min-width: 90px;
        color: {t.text};
    }}
    QComboBox:hover {{ border-color: {t.border_strong}; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox QAbstractItemView {{
        background: {t.surface};
        border: 1px solid {t.border};
        border-radius: 8px;
        selection-background-color: {t.accent_soft};
        selection-color: {t.text};
        padding: 4px;
        outline: none;
    }}

    /* ---- buttons ---- */
    QPushButton {{
        background: {t.surface};
        border: 1px solid {t.border};
        border-radius: 8px;
        padding: 8px 16px;
        color: {t.text};
    }}
    QPushButton:hover {{
        background: {t.surface_alt};
        border-color: {t.border_strong};
    }}
    QPushButton:pressed {{ background: {t.chip_bg}; }}
    QPushButton#Primary {{
        background: {t.accent};
        border: none;
        color: {t.accent_text};
        font-weight: 600;
    }}
    QPushButton#Primary:hover {{ background: {t.accent_hover}; }}
    QPushButton#Ghost {{
        background: transparent;
        border: none;
        color: {t.accent};
        padding: 6px 10px;
        font-weight: 600;
    }}
    QPushButton#Ghost:hover {{
        background: {t.accent_soft};
        border-radius: 6px;
    }}
    QPushButton#Toggle:checked {{
        background: {t.accent_soft};
        border-color: {t.accent};
        color: {t.accent if t.is_dark else t.accent_hover};
    }}
    QPushButton#Chip {{
        background: {t.chip_bg};
        border: 1px solid transparent;
        border-radius: 16px;
        padding: 6px 14px;
        color: {t.chip_text};
        font-size: 13px;
    }}
    QPushButton#Chip:hover {{ border-color: {t.border_strong}; }}
    QPushButton#Chip:checked {{
        background: {t.accent_soft};
        border-color: {t.accent};
        color: {t.accent if t.is_dark else t.accent_hover};
        font-weight: 600;
    }}

    /* ---- sidebar ---- */
    #Sidebar {{
        background: {t.surface};
        border-right: 1px solid {t.border};
    }}
    #SectionTitle {{
        font-size: 11px;
        font-weight: 700;
        color: {t.text_faint};
        letter-spacing: 0.8px;
        padding: 14px 0 4px 0;
    }}
    #SectionSub {{
        font-size: 11px;
        color: {t.text_faint};
        padding-bottom: 4px;
    }}
    QCheckBox {{
        spacing: 9px;
        padding: 5px 0;
        color: {t.text};
        font-size: 13px;
    }}
    QCheckBox::indicator {{
        width: 16px; height: 16px;
        border: 2px solid {t.border_strong};
        border-radius: 3px;
        background: transparent;
    }}
    QCheckBox::indicator:hover {{ border-color: {t.accent}; }}
    QCheckBox::indicator:checked {{
        background: {t.accent};
        border-color: {t.accent};
        image: url(none);
    }}

    /* ---- sliders ---- */
    QSlider::groove:horizontal {{
        height: 4px;
        background: {t.border};
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {t.accent};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: {t.accent};
        width: 14px; height: 14px;
        margin: -6px 0;
        border-radius: 7px;
    }}
    QSlider::handle:horizontal:hover {{ background: {t.accent_hover}; }}

    /* ---- scrollbars ---- */
    QScrollBar:vertical {{
        background: transparent;
        width: 12px;
        margin: 0;
    }}
    QScrollBar::handle:vertical {{
        background: {t.border_strong};
        border-radius: 6px;
        min-height: 36px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {t.text_faint}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
    QScrollBar:horizontal {{ background: transparent; height: 12px; }}
    QScrollBar::handle:horizontal {{
        background: {t.border_strong};
        border-radius: 6px;
        min-width: 36px;
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

    /* ---- specimen ---- */
    #SpecimenName {{ font-size: 30px; font-weight: 600; }}
    #SpecimenMeta {{ font-size: 13px; color: {t.text_dim}; }}
    #Card {{
        background: {t.surface};
        border: 1px solid {t.border};
        border-radius: 12px;
    }}
    #Reason {{
        font-size: 12px;
        color: {t.text_dim};
        padding: 2px 0;
    }}
    /* Transient confirmation, e.g. after a middle-click copy. */
    #Toast {{
        background: {t.toast_bg};
        color: {t.toast_text};
        border-radius: 8px;
        padding: 10px 18px;
        font-size: 13px;
        font-weight: 500;
    }}
    QToolTip {{
        background: {t.surface};
        color: {t.text};
        border: 1px solid {t.border_strong};
        padding: 6px 8px;
        border-radius: 6px;
    }}
    """
