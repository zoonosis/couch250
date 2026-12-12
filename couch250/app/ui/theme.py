"""Central theme: design tokens, palette and one stylesheet for the whole app.

The palette, type scale and spacing mirror the "obsidian" Stitch design: a
near-black canvas, cyan accent, emerald success state and monospace data text.
Every colour, radius and spacing value the UI uses lives here. Widgets select
styles through ``role`` / ``kind`` dynamic properties or object names instead of
inline stylesheets, so a single ``apply_theme`` call restyles everything and the
app can follow the desktop light/dark preference.
"""

from __future__ import annotations

from string import Template
from typing import Any, Dict

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QPalette
from PyQt6.QtWidgets import QApplication, QWidget

DARK: Dict[str, str] = {
    "window": "#080a0f",
    "base": "#0d1118",
    "surface": "#111722",
    "surface_alt": "#141a24",
    "surface_high": "#1c2433",
    "card_top": "#111722",
    "card_bottom": "#141a24",
    "panel": "rgba(0, 0, 0, 77)",
    "panel_code": "rgba(0, 0, 0, 128)",
    "chip": "rgba(255, 255, 255, 13)",
    "header": "#0d1118",
    "footer": "#0d1118",
    "border": "#232b3a",
    "hairline": "#1a2130",
    "border_soft": "rgba(255, 255, 255, 20)",
    "border_strong": "rgba(255, 255, 255, 36)",
    "text": "#e2e8f0",
    "text_secondary": "#b6c2d2",
    "text_muted": "#8e9bb0",
    "accent": "#00d4ff",
    "accent_2": "#3b82f6",
    "accent_soft": "rgba(0, 212, 255, 31)",
    "accent_line": "rgba(0, 212, 255, 90)",
    "accent_text": "#061018",
    "success": "#10b981",
    "success_soft": "rgba(16, 185, 129, 41)",
    "success_line": "rgba(16, 185, 129, 128)",
    "warning": "#f59e0b",
    "warning_soft": "rgba(245, 158, 11, 36)",
    "warning_line": "rgba(245, 158, 11, 110)",
    "danger": "#ef4444",
    "danger_soft": "rgba(239, 68, 68, 36)",
    "danger_line": "rgba(239, 68, 68, 110)",
    "purple": "#a855f7",
    "purple_soft": "rgba(168, 85, 247, 31)",
    "purple_line": "rgba(168, 85, 247, 100)",
    "blue": "#3b82f6",
    "blue_soft": "rgba(59, 130, 246, 31)",
    "blue_line": "rgba(59, 130, 246, 100)",
    "amber": "#f59e0b",
    "amber_soft": "rgba(245, 158, 11, 31)",
    "amber_line": "rgba(245, 158, 11, 100)",
    "pink": "#ec4899",
    "pink_soft": "rgba(236, 72, 153, 36)",
    "pink_line": "rgba(236, 72, 153, 110)",
    "code": "#a5b4fc",
    "info_soft": "rgba(148, 163, 184, 31)",
    "selection": "#0e3a4a",
    "tooltip": "#1c2433",
}

LIGHT: Dict[str, str] = {
    "window": "#f3f5f9",
    "base": "#ffffff",
    "surface": "#ffffff",
    "surface_alt": "#f4f7fb",
    "surface_high": "#e8eef6",
    "card_top": "#ffffff",
    "card_bottom": "#f7f9fc",
    "panel": "rgba(15, 23, 42, 10)",
    "panel_code": "rgba(15, 23, 42, 16)",
    "chip": "rgba(15, 23, 42, 13)",
    "header": "#ffffff",
    "footer": "#ffffff",
    "border": "#d5dce7",
    "hairline": "#e6ebf3",
    "border_soft": "rgba(15, 23, 42, 26)",
    "border_strong": "rgba(15, 23, 42, 46)",
    "text": "#0f1720",
    "text_secondary": "#3d4a5c",
    "text_muted": "#5f6b7c",
    "accent": "#008fbf",
    "accent_2": "#2563eb",
    "accent_soft": "rgba(0, 143, 191, 31)",
    "accent_line": "rgba(0, 143, 191, 110)",
    "accent_text": "#ffffff",
    "success": "#047857",
    "success_soft": "rgba(4, 120, 87, 31)",
    "success_line": "rgba(4, 120, 87, 120)",
    "warning": "#a16207",
    "warning_soft": "rgba(161, 98, 7, 31)",
    "warning_line": "rgba(161, 98, 7, 110)",
    "danger": "#b91c1c",
    "danger_soft": "rgba(185, 28, 28, 26)",
    "danger_line": "rgba(185, 28, 28, 100)",
    "purple": "#7e22ce",
    "purple_soft": "rgba(126, 34, 206, 26)",
    "purple_line": "rgba(126, 34, 206, 90)",
    "blue": "#1d4ed8",
    "blue_soft": "rgba(29, 78, 216, 26)",
    "blue_line": "rgba(29, 78, 216, 90)",
    "amber": "#b45309",
    "amber_soft": "rgba(180, 83, 9, 26)",
    "amber_line": "rgba(180, 83, 9, 90)",
    "pink": "#be185d",
    "pink_soft": "rgba(190, 24, 93, 26)",
    "pink_line": "rgba(190, 24, 93, 100)",
    "code": "#4c1d95",
    "info_soft": "rgba(95, 107, 124, 26)",
    "selection": "#cfe9f5",
    "tooltip": "#ffffff",
}

SANS_FAMILIES = ("Adwaita Sans", "Inter", "Noto Sans", "Open Sans", "Cantarell")
MONO_FAMILIES = (
    "Hack",
    "JetBrains Mono",
    "Adwaita Mono",
    "Noto Sans Mono",
    "DejaVu Sans Mono",
)


def _font_stack(families: tuple, generic: str) -> str:
    return ", ".join('"%s"' % family for family in families) + ", " + generic


SIZES = {
    "radius_card": "16px",
    "radius_panel": "12px",
    "radius_control": "10px",
    "radius_chip": "8px",
    "radius_pill": "999px",
    "space_page": "24px",
    "font_app_title": "21px",
    "font_page_title": "24px",
    "font_section": "12px",
    "font_card_title": "24px",
    "font_body": "14px",
    "font_small": "12px",
    "font_micro": "10px",
    "font_chip": "14px",
    "font_button": "14px",
    "font_nav": "14px",
    "sans": _font_stack(SANS_FAMILIES, "sans-serif"),
    "mono": _font_stack(MONO_FAMILIES, "monospace"),
}


def ui_font(pixel_size: int = 14, bold: bool = False) -> QFont:
    """The app's UI font, for text drawn outside the stylesheet (painters)."""

    font = QFont()
    font.setFamilies(list(SANS_FAMILIES))
    font.setPixelSize(pixel_size)
    font.setBold(bold)
    return font


def mono_font(pixel_size: int = 12, bold: bool = False) -> QFont:
    """The app's data font, for text drawn outside the stylesheet (painters)."""

    font = QFont()
    font.setFamilies(list(MONO_FAMILIES))
    font.setPixelSize(pixel_size)
    font.setBold(bold)
    return font

STYLESHEET = Template(
    """
* {
    outline: none;
}
QWidget {
    color: $text;
    background: transparent;
    font-family: $sans;
    font-size: $font_body;
}
QWidget#root {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 $base, stop:1 $window);
}
QScrollArea, QScrollArea > QWidget > QWidget {
    background: transparent;
}

/* ------------------------------------------------------------------ */
/* Cards, panels and parameter chips                                   */
/* ------------------------------------------------------------------ */
QFrame#card {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 $card_top, stop:1 $card_bottom);
    border: 1px solid $border_soft;
    border-radius: $radius_card;
}
QFrame#card:hover {
    border: 1px solid $accent_line;
}
QFrame#card[active="true"] {
    border: 2px solid $accent;
}
QFrame#card[focused="true"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 $surface_high, stop:1 $surface_alt);
    border: 2px solid $accent;
}
QFrame#panel {
    background: $panel;
    border: 1px solid $border_soft;
    border-radius: $radius_panel;
}
QFrame#panel[kind="code"] {
    background: $panel_code;
    border-radius: $radius_chip;
}
QFrame#chip {
    background: $chip;
    border: 1px solid $border_soft;
    border-radius: $radius_chip;
}
QFrame#row {
    background: $surface;
    border: 1px solid $border_soft;
    border-radius: $radius_control;
}
QFrame#header {
    background: $header;
    border-bottom: 1px solid $border_soft;
}
QFrame#footerbar, QFrame#hintBar {
    background: $footer;
    border-top: 1px solid $border_soft;
    border-radius: 0px;
}
QFrame#brandTile {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 $accent_soft, stop:1 $blue_soft);
    border: 1px solid $accent_line;
    border-radius: 12px;
}
QFrame#telemetry {
    background: $surface;
    border: 1px solid $border_soft;
    border-radius: $radius_chip;
}
QFrame#telemetry[accent="true"] {
    border: 1px solid $accent_line;
}
QFrame#separator {
    background: $hairline;
    max-height: 1px;
    border: none;
}

/* ------------------------------------------------------------------ */
/* Text roles                                                          */
/* ------------------------------------------------------------------ */
QLabel {
    background: transparent;
}
QLabel[role="appTitle"] {
    font-size: $font_app_title;
    font-weight: 700;
    color: $text;
}
QLabel[role="appSubtitle"] {
    font-size: $font_small;
    color: $text_muted;
}
QLabel[role="pageTitle"] {
    font-size: $font_page_title;
    font-weight: 700;
    color: $text;
}
QLabel[role="pageSubtitle"] {
    font-size: $font_body;
    color: $text_muted;
}
QLabel[role="section"] {
    font-size: $font_section;
    font-weight: 600;
    color: $text_secondary;
}
QLabel[role="title"] {
    font-size: $font_card_title;
    font-weight: 700;
    color: $text;
}
QLabel[role="muted"] {
    color: $text_muted;
}
QLabel[role="secondary"] {
    color: $text_secondary;
}
QLabel[role="mono"] {
    font-family: $mono;
    color: $text_secondary;
    font-size: $font_small;
}
QLabel[role="value"] {
    font-family: $mono;
    font-size: $font_body;
    color: $text;
}
QLabel[role="id"] {
    font-size: $font_micro;
    color: $text_muted;
}
QLabel[role="caps"] {
    font-family: $mono;
    font-size: $font_micro;
    font-weight: 600;
    color: $text_muted;
}
QLabel[role="accentTag"] {
    font-family: $mono;
    font-size: $font_micro;
    font-weight: 600;
    color: $accent;
}
QLabel[role="chipLabel"] {
    font-family: $mono;
    font-size: $font_micro;
    color: $text_muted;
}
QLabel[role="chipValue"] {
    font-family: $mono;
    font-size: $font_chip;
    font-weight: 700;
    color: $text;
}
QLabel[role="chipHint"] {
    font-family: $mono;
    font-size: $font_micro;
    color: $text_muted;
}
QLabel[role="code"] {
    font-family: $mono;
    font-size: 11px;
    color: $code;
}
QLabel[role="version"] {
    font-family: $mono;
    font-size: 11px;
    font-weight: 500;
    color: $text_secondary;
    background: $chip;
    border: 1px solid $border_soft;
    border-radius: 6px;
    padding: 1px 8px;
}
QLabel[role="telemetryLabel"] {
    font-family: $mono;
    font-size: 11px;
    color: $text_muted;
}
QLabel[role="telemetryValue"] {
    font-family: $mono;
    font-size: 11px;
    font-weight: 600;
    color: $text;
}
QLabel[role="preset"] {
    font-family: $mono;
    font-size: $font_small;
    color: $text_muted;
}
QLabel[role="presetValue"] {
    font-family: $mono;
    font-size: $font_small;
    font-weight: 600;
    color: $text;
}

/* ------------------------------------------------------------------ */
/* Pills, tags and keycaps                                             */
/* ------------------------------------------------------------------ */
QLabel#badge {
    border-radius: $radius_pill;
    padding: 3px 12px;
    font-family: $mono;
    font-size: 11px;
    font-weight: 700;
    border: 1px solid transparent;
}
QLabel#badge[kind="active"] {
    background: $success_soft;
    color: $success;
    border-color: $success_line;
}
QLabel#badge[kind="pending"] {
    background: $warning_soft;
    color: $warning;
    border-color: $warning_line;
}
QLabel#badge[kind="muted"] {
    background: $info_soft;
    color: $text_muted;
    border-color: $border_soft;
}
QLabel#badge[kind="error"] {
    background: $danger_soft;
    color: $danger;
    border-color: $danger_line;
}
QLabel#tag {
    border-radius: 6px;
    padding: 2px 8px;
    font-family: $mono;
    font-size: $font_micro;
    font-weight: 700;
    border: 1px solid transparent;
}
QLabel#tag[kind="gaming"] {
    background: $accent_soft;
    color: $accent;
    border-color: $accent_line;
}
QLabel#tag[kind="emulation"] {
    background: $purple_soft;
    color: $purple;
    border-color: $purple_line;
}
QLabel#tag[kind="compute"] {
    background: $blue_soft;
    color: $blue;
    border-color: $blue_line;
}
QLabel#tag[kind="rocm"] {
    background: $amber_soft;
    color: $amber;
    border-color: $amber_line;
}
QLabel#tag[kind="custom"] {
    background: $info_soft;
    color: $text_muted;
    border-color: $border_soft;
}
QLabel#tag[kind="battery"] {
    background: $success_soft;
    color: $success;
    border-color: $success_line;
}
QLabel#keycap {
    background: $chip;
    border: 1px solid $border_strong;
    border-radius: 5px;
    padding: 1px 6px;
    font-family: $mono;
    font-size: 11px;
    font-weight: 700;
    color: $text_secondary;
}
QLabel#glyph {
    min-width: 20px;
    max-width: 20px;
    min-height: 20px;
    max-height: 20px;
    border-radius: 10px;
    font-size: 11px;
    font-weight: 700;
    border: 1px solid transparent;
}
QLabel#glyph[kind="cross"] {
    background: $blue_soft;
    color: $blue;
    border-color: $blue_line;
}
QLabel#glyph[kind="circle"] {
    background: $danger_soft;
    color: $danger;
    border-color: $danger_line;
}
QLabel#glyph[kind="triangle"] {
    background: $success_soft;
    color: $success;
    border-color: $success_line;
}
QLabel#glyph[kind="square"] {
    background: $pink_soft;
    color: $pink;
    border-color: $pink_line;
}
QLabel#noticeText[kind="warning"] {
    color: $warning;
    font-weight: 600;
}
QLabel#hintText {
    color: $text_muted;
    font-size: $font_small;
}
QLabel#notice {
    color: $text_muted;
    font-size: $font_small;
}
QLabel#notice[level="progress"] {
    color: $warning;
    font-weight: 600;
}
QLabel#banner {
    border-radius: $radius_control;
    padding: 9px 12px;
    font-size: $font_small;
}
QLabel#banner[kind="warning"] {
    background: $warning_soft;
    color: $warning;
    border: 1px solid $warning_line;
}
QLabel#banner[kind="progress"] {
    background: $accent_soft;
    color: $accent;
    border: 1px solid $accent_line;
    font-weight: 600;
}
QLabel#dot {
    border-radius: 5px;
    min-width: 10px;
    max-width: 10px;
    min-height: 10px;
    max-height: 10px;
}
QLabel#dot[kind="ok"] { background: $success; }
QLabel#dot[kind="info"] { background: $text_muted; }
QLabel#dot[kind="warn"] { background: $warning; }
QLabel#dot[kind="error"] { background: $danger; }

/* ------------------------------------------------------------------ */
/* Buttons                                                             */
/* ------------------------------------------------------------------ */
QPushButton {
    background: $chip;
    border: 1px solid $border_strong;
    border-radius: $radius_control;
    padding: 8px 16px;
    min-height: 18px;
    color: $text;
    font-size: $font_button;
    font-weight: 600;
}
QPushButton:hover {
    background: $surface_high;
    border-color: $accent_line;
}
QPushButton:pressed {
    background: $surface_alt;
}
QPushButton:focus {
    border: 2px solid $accent;
    padding: 7px 15px;
}
QPushButton:disabled {
    color: $text_muted;
    background: $surface;
    border-color: $border_soft;
}
QPushButton[kind="primary"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 $accent, stop:1 $accent_2);
    border-color: $accent;
    color: $accent_text;
    font-weight: 700;
}
QPushButton[kind="primary"]:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 $accent, stop:1 $accent);
    border-color: $text;
}
QPushButton[kind="primary"]:focus {
    border: 2px solid $text;
}
QPushButton[kind="ghost"] {
    background: transparent;
    border-color: transparent;
    color: $text_secondary;
}
QPushButton[kind="ghost"]:hover {
    background: $chip;
    border-color: $border_soft;
    color: $text;
}
QPushButton[kind="ghost"]:focus {
    background: $chip;
    border: 2px solid $accent;
    padding: 7px 15px;
    color: $text;
}
QPushButton[kind="danger"] {
    color: $danger;
}
QPushButton[kind="danger"]:hover {
    background: $danger_soft;
    border-color: $danger_line;
}
QPushButton[kind="cover"] {
    background: transparent;
    border: 2px solid transparent;
    border-radius: $radius_panel;
    padding: 0px;
}
QPushButton[kind="cover"]:hover {
    background: transparent;
    border-color: $border_soft;
}
QPushButton[kind="cover"]:focus {
    background: transparent;
    border: 2px solid $accent;
    padding: 0px;
}
QPushButton#navButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: $radius_control;
    padding: 8px 16px;
    color: $text_muted;
    font-size: $font_nav;
    font-weight: 600;
}
QPushButton#navButton:hover {
    background: $chip;
    color: $text;
}
QPushButton#navButton:checked,
QPushButton#navButton[active="true"] {
    background: $accent;
    border-color: $accent;
    color: $accent_text;
}
QPushButton#navButton:focus {
    border: 2px solid $text;
}

/* ------------------------------------------------------------------ */
/* Inputs and indicators                                               */
/* ------------------------------------------------------------------ */
QCheckBox {
    spacing: 9px;
    padding: 3px 0;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 5px;
    border: 1px solid $border_strong;
    background: $surface;
}
QCheckBox::indicator:hover {
    border-color: $accent;
}
QCheckBox::indicator:checked {
    background: $accent;
    border-color: $accent;
    image: none;
}
QCheckBox:focus {
    color: $accent;
}
QCheckBox:disabled {
    color: $text_muted;
}
QComboBox, QSpinBox, QLineEdit, QPlainTextEdit {
    background: $surface;
    border: 1px solid $border_strong;
    border-radius: $radius_control;
    padding: 6px 10px;
    min-height: 20px;
    selection-background-color: $selection;
    selection-color: $text;
}
QComboBox:hover, QSpinBox:hover, QLineEdit:hover {
    border-color: $accent_line;
}
QComboBox:focus, QSpinBox:focus, QLineEdit:focus, QPlainTextEdit:focus {
    border: 2px solid $accent;
    padding: 5px 9px;
}
QComboBox:disabled, QSpinBox:disabled, QLineEdit:disabled {
    color: $text_muted;
    background: $surface_alt;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background: $surface_high;
    border: 1px solid $border_strong;
    selection-background-color: $accent_soft;
    selection-color: $text;
    padding: 4px;
    outline: none;
}
QSpinBox::up-button, QSpinBox::down-button {
    width: 16px;
    border: none;
    background: $chip;
    border-radius: 3px;
}
QPlainTextEdit {
    font-family: $mono;
    font-size: 12px;
}
QProgressBar {
    background: $surface_alt;
    border: none;
    border-radius: 3px;
    min-height: 5px;
    max-height: 5px;
}
QProgressBar::chunk {
    background: $accent;
    border-radius: 3px;
}

/* ------------------------------------------------------------------ */
/* Scrolling and popups                                                */
/* ------------------------------------------------------------------ */
QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: $surface_high;
    border-radius: 3px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: $text_muted;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar:horizontal {
    background: transparent;
    height: 6px;
    margin: 2px;
}
QScrollBar::handle:horizontal {
    background: $surface_high;
    border-radius: 3px;
    min-width: 28px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}
QSlider::groove:horizontal {
    height: 4px;
    background: $surface_high;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: $accent;
    width: 14px;
    margin: -6px 0;
    border-radius: 7px;
}
QSlider:focus::handle {
    border: 2px solid $text;
}
QToolTip {
    background: $tooltip;
    color: $text;
    border: 1px solid $border_strong;
    border-radius: 6px;
    padding: 5px 8px;
}
QMenu {
    background: $surface_high;
    border: 1px solid $border_strong;
    border-radius: 8px;
    padding: 4px;
}
QMenu::item {
    padding: 6px 18px;
    border-radius: 5px;
}
QMenu::item:selected {
    background: $accent_soft;
    color: $text;
}
QDialog {
    background: $window;
}
"""
)


def resolve_mode(mode: str = "system") -> str:
    """Map the preference to a concrete palette name."""

    if mode in ("dark", "light"):
        return mode
    app = QApplication.instance()
    if app is not None:
        hints = app.styleHints()
        try:
            scheme = hints.colorScheme()
        except AttributeError:  # pragma: no cover - older Qt
            scheme = None
        if scheme == Qt.ColorScheme.Light:
            return "light"
    return "dark"


def tokens(mode: str = "system") -> Dict[str, str]:
    return dict(LIGHT if resolve_mode(mode) == "light" else DARK)


def build_palette(data: Dict[str, str]) -> QPalette:
    def color(key: str) -> QColor:
        return QColor(data[key])

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, color("window"))
    palette.setColor(QPalette.ColorRole.WindowText, color("text"))
    palette.setColor(QPalette.ColorRole.Base, color("surface"))
    palette.setColor(QPalette.ColorRole.AlternateBase, color("surface_alt"))
    palette.setColor(QPalette.ColorRole.Text, color("text"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, color("text_muted"))
    palette.setColor(QPalette.ColorRole.Button, color("surface_alt"))
    palette.setColor(QPalette.ColorRole.ButtonText, color("text"))
    palette.setColor(QPalette.ColorRole.BrightText, color("danger"))
    palette.setColor(QPalette.ColorRole.Highlight, color("accent"))
    palette.setColor(QPalette.ColorRole.HighlightedText, color("accent_text"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, color("tooltip"))
    palette.setColor(QPalette.ColorRole.ToolTipText, color("text"))
    palette.setColor(QPalette.ColorRole.Link, color("accent"))
    palette.setColor(QPalette.ColorRole.Mid, color("border"))
    palette.setColor(QPalette.ColorRole.Dark, color("window"))
    palette.setColor(QPalette.ColorRole.Light, color("surface_high"))
    for group in (QPalette.ColorGroup.Disabled,):
        palette.setColor(group, QPalette.ColorRole.Text, color("text_muted"))
        palette.setColor(group, QPalette.ColorRole.WindowText, color("text_muted"))
        palette.setColor(group, QPalette.ColorRole.ButtonText, color("text_muted"))
    return palette


def stylesheet(mode: str = "system") -> str:
    data = tokens(mode)
    values: Dict[str, Any] = dict(data)
    values.update(SIZES)
    return STYLESHEET.substitute(values)


def apply_theme(app: QApplication, mode: str = "system") -> str:
    """Apply palette and stylesheet, returning the concrete mode used."""

    concrete = resolve_mode(mode)
    from PyQt6.QtWidgets import QStyleFactory

    if not getattr(app, "_bc250_style_set", False):
        styles = QStyleFactory.keys()
        for name in ("Breeze", "Fusion"):
            if name in styles:
                app.setStyle(QStyleFactory.create(name))
                break
        app._bc250_style_set = True
    app.setPalette(build_palette(tokens(concrete)))
    font = ui_font(14)
    font.setStyleHint(QFont.StyleHint.SansSerif)
    app.setFont(font)
    app.setStyleSheet(stylesheet(concrete))
    return concrete


def repolish(widget: QWidget) -> None:
    """Re-apply the stylesheet after changing a dynamic property."""

    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()
