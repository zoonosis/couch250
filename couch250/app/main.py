"""Application entry point."""

from __future__ import annotations

import os
import sys
from typing import List, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QApplication

from . import libpath  # noqa: F401  (puts the common package on sys.path)
from common import migrate_user_config
from .controller import Controller
from .input import EVDEV_AVAILABLE, ControllerInput
from .settings import Settings
from .singleinstance import SingleInstance
from .ui.main_window import MainWindow
from .ui.theme import apply_theme
from .ui.widgets import app_icon

APP_VERSION = "0.3.0"
DESKTOP_FILE = "couch250"


def parse_args(argv: List[str]) -> dict:
    options = {
        "show": False,
        "profile": None,
        "version": False,
        "debug_input": False,
        "page": None,
    }
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--show":
            options["show"] = True
        elif arg == "--version":
            options["version"] = True
        elif arg == "--debug-input":
            options["debug_input"] = True
        elif arg == "--profile":
            index += 1
            if index < len(argv):
                options["profile"] = argv[index]
        elif arg.startswith("--profile="):
            options["profile"] = arg.split("=", 1)[1]
        elif arg == "--page":
            index += 1
            if index < len(argv):
                options["page"] = argv[index]
        elif arg.startswith("--page="):
            options["page"] = arg.split("=", 1)[1]
        index += 1
    return options


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    options = parse_args(argv)

    if options["version"]:
        print("couch250 %s" % APP_VERSION)
        return 0

    app = QApplication(sys.argv[:1])
    app.setApplicationName("couch250")
    app.setApplicationDisplayName("Couch 250")
    app.setApplicationVersion(APP_VERSION)
    app.setDesktopFileName(DESKTOP_FILE)
    app.setQuitOnLastWindowClosed(True)
    app.setWindowIcon(app_icon())

    single = SingleInstance()
    if not single.try_acquire():
        token = os.environ.get("XDG_ACTIVATION_TOKEN", "")
        single.notify_show(token, options.get("page") or "")
        return 0

    migrate_user_config()
    settings = Settings()
    apply_theme(app, settings.get("appearance", "system"))
    controller = Controller(app)
    window = MainWindow(controller, settings)

    hints = QGuiApplication.styleHints()
    if hints is not None:
        def on_color_scheme(_scheme) -> None:
            apply_theme(app, settings.get("appearance", "system"))
            window.refresh_theme()

        hints.colorSchemeChanged.connect(on_color_scheme)

    input_thread: Optional[ControllerInput] = None
    if EVDEV_AVAILABLE:
        input_thread = ControllerInput(app)
        input_thread.navigate.connect(window.handle_navigate)
        input_thread.activate.connect(window.handle_activate)
        input_thread.back.connect(window.handle_back)
        input_thread.newRequested.connect(window.handle_new)
        input_thread.optionsRequested.connect(window.handle_options)
        input_thread.pageChanged.connect(window.handle_page)
        input_thread.connectionChanged.connect(window.handle_connection)
        input_thread.start()

    def on_show_requested(token: str, page: str = "") -> None:
        if token:
            try:
                QGuiApplication.instance().setActivationToken(token)
            except Exception:  # noqa: BLE001 - older Qt versions
                pass
        if window.isMinimized():
            window.setWindowState(
                (window.windowState() & ~Qt.WindowState.WindowMinimized)
                | Qt.WindowState.WindowActive
            )
            if window.isFullScreen():
                window.showFullScreen()
            else:
                window.showNormal()
        window.show()
        window.raise_()
        window.activateWindow()
        if page:
            index = window.page_index(page)
            if index is not None:
                window.show_page(index)

    single.showRequested.connect(on_show_requested)

    token = os.environ.get("XDG_ACTIVATION_TOKEN", "")
    if token:
        try:
            app.setActivationToken(token)
        except Exception:  # noqa: BLE001
            pass

    window.show()
    if settings.get("fullscreen"):
        window.showFullScreen()
    if options["page"]:
        index = window.page_index(options["page"])
        if index is not None:
            window.show_page(index)

    pending_profile = options["profile"]
    if pending_profile:
        pending_state = {"profiles": False, "status": False, "done": False}

        def maybe_apply_pending() -> None:
            if pending_state["done"]:
                return
            if not (pending_state["profiles"] and pending_state["status"]):
                return
            pending_state["done"] = True
            try:
                controller.profilesUpdated.disconnect(on_profiles_ready)
                controller.statusUpdated.disconnect(on_status_ready)
            except TypeError:
                pass
            window.request_apply(pending_profile, from_cli=True)

        def on_profiles_ready(_profiles) -> None:
            pending_state["profiles"] = True
            maybe_apply_pending()

        def on_status_ready(_status) -> None:
            pending_state["status"] = True
            maybe_apply_pending()

        controller.profilesUpdated.connect(on_profiles_ready)
        controller.statusUpdated.connect(on_status_ready)

    controller.refresh_status()
    controller.refresh_profiles()

    try:
        return app.exec()
    finally:
        if input_thread is not None:
            input_thread.stop()
            input_thread.wait(1500)
