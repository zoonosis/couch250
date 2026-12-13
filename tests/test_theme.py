"""Theme and appearance tests: tokens, stylesheet roles and page rendering."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from app import libpath  # noqa: F401

PyQt6 = pytest.importorskip("PyQt6")

from PyQt6.QtGui import QColor  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from app.controller import Controller  # noqa: E402
from app.settings import Settings  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.theme import (  # noqa: E402
    MONO_FAMILIES,
    SANS_FAMILIES,
    apply_theme,
    build_palette,
    mono_font,
    resolve_mode,
    stylesheet,
    tokens,
    ui_font,
)


@pytest.fixture(scope="module")
def qt_app():
    application = QApplication.instance() or QApplication([])
    yield application


def test_resolve_mode_honours_explicit_choices():
    assert resolve_mode("dark") == "dark"
    assert resolve_mode("light") == "light"
    assert resolve_mode("anything else") in ("dark", "light")


def test_tokens_differ_between_modes():
    dark = tokens("dark")
    light = tokens("light")
    assert dark["window"] != light["window"]
    assert dark["text"] != light["text"]
    assert QColor(dark["window"]).isValid()
    assert QColor(light["accent"]).isValid()


def test_stylesheet_has_role_and_property_selectors():
    for mode in ("dark", "light"):
        sheet = stylesheet(mode)
        for selector in (
            "QFrame#card",
            'QLabel#badge[kind="active"]',
            'QPushButton#navButton[active="true"]',
            'QLabel#banner[kind="warning"]',
            'QLabel#banner[kind="progress"]',
            "QFrame#hintBar",
            "QLabel#keycap",
            'QLabel[role="pageTitle"]',
            'QLabel[role="muted"]',
        ):
            assert selector in sheet, "%s missing from the %s stylesheet" % (selector, mode)


def test_build_palette_uses_theme_colours():
    data = tokens("light")
    palette = build_palette(data)
    assert palette.window().color() == QColor(data["window"])
    assert palette.text().color() == QColor(data["text"])


def test_apply_theme_returns_the_resolved_mode(qt_app):
    assert apply_theme(qt_app, "light") == "light"
    assert qt_app.palette().window().color() == QColor(tokens("light")["window"])
    assert apply_theme(qt_app, "dark") == "dark"
    assert qt_app.palette().window().color() == QColor(tokens("dark")["window"])


def test_painter_fonts_share_the_theme_family_stacks():
    assert ui_font(14).families() == list(SANS_FAMILIES)
    assert mono_font(12, bold=True).families() == list(MONO_FAMILIES)


def _window(tmp_path):
    settings = Settings(path=str(tmp_path / "settings.json"))
    controller = Controller()
    return MainWindow(controller, settings), settings


def test_navigation_marks_the_current_page(qt_app, tmp_path):
    window, _settings = _window(tmp_path)
    try:
        window.show()
        qt_app.processEvents()
        window.show_page(2)
        qt_app.processEvents()
        flags = [button.property("active") for button in window.nav_buttons]
        assert flags == ["false", "false", "true", "false", "false", "false"]
        assert window.stack.currentIndex() == 2
    finally:
        window.close()


def test_appearance_choice_is_persisted_and_applied(qt_app, tmp_path):
    window, settings = _window(tmp_path)
    try:
        combo = window.settings_page.appearance_box
        assert combo.currentData() == "system"
        assert [combo] in window.settings_page.focus_groups()
        index = combo.findData("light")
        combo.setCurrentIndex(index)
        qt_app.processEvents()
        assert settings.get("appearance") == "light"
        assert qt_app.palette().window().color() == QColor(tokens("light")["window"])
    finally:
        apply_theme(qt_app, "dark")
        window.close()


def test_every_page_renders_in_both_modes(qt_app, tmp_path):
    window, _settings = _window(tmp_path)
    try:
        window.resize(1100, 700)
        window.show()
        qt_app.processEvents()
        for mode in ("dark", "light"):
            apply_theme(qt_app, mode)
            qt_app.processEvents()
            for index in range(window.stack.count()):
                window.show_page(index)
                qt_app.processEvents()
                page = window.stack.widget(index)
                pixmap = page.grab()
                assert not pixmap.isNull(), "%s page %d failed to render in %s mode" % (
                    type(page).__name__,
                    index,
                    mode,
                )
                assert pixmap.width() > 0 and pixmap.height() > 0
    finally:
        apply_theme(qt_app, "dark")
        window.close()
