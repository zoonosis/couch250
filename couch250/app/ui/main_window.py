"""Main window: page navigation, dialogs and controller input handling."""

from __future__ import annotations

import os
import platform
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFontMetrics, QKeyEvent
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .components import KeyCap, label
from .editor import ProfileEditorDialog
from .health_page import HealthPage
from .help_page import HelpPage
from .launch_page import LaunchPage
from .profiles_page import ProfilesPage
from .settings_page import SettingsPage
from .status_page import StatusPage
from .theme import apply_theme, repolish, resolve_mode, tokens
from .widgets import (
    HintBar,
    Tag,
    brand_pixmap,
    button,
    focusable_widgets,
    glyph_icon,
    tab_icon,
)
from .. import launchers
from .. import libpath  # noqa: F401  (puts the common package on sys.path)
from ..input import battery_percent

from common import profiles as profiles_mod  # noqa: E402

PAGE_NAMES = ("Launch", "Profiles", "Status", "Health", "Settings", "Help")
PAGE_ICONS = ("launch", "profiles", "status", "health", "settings", "help")
PAGE_INDEX = {name.lower(): index for index, name in enumerate(PAGE_NAMES)}


class ApplyConfirmDialog(QDialog):
    """Confirmation shown before a profile is applied."""

    def __init__(
        self,
        profile: Dict[str, Any],
        running: List[Dict[str, Any]],
        parent=None,
        reapply: bool = False,
    ) -> None:
        super().__init__(parent)
        self.reapply = bool(reapply)
        self.setWindowTitle("Reapply profile" if self.reapply else "Apply profile")
        self.setMinimumWidth(560)
        self.result_action = "cancel"
        self.force = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(10)

        title = label(profile.get("label") or profile.get("id", ""), "pageTitle")
        layout.addWidget(title)

        summary = label(profile.get("summary", ""), "secondary")
        summary.setWordWrap(True)
        layout.addWidget(summary)

        description = label(profile.get("description", ""), "muted")
        description.setWordWrap(True)
        layout.addWidget(description)

        self.warning = label("", "secondary")
        self.warning.setObjectName("banner")
        self.warning.setProperty("kind", "warning")
        self.warning.setWordWrap(True)
        if running:
            names = ", ".join(sorted({item.get("name", "?") for item in running}))
            self.warning.setText(
                "These are running right now: %s.\n"
                "Switching the memory layout while they run can crash them." % names
            )
            layout.addWidget(self.warning)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.cancel_button = button("Cancel", "ghost")
        self.cancel_button.clicked.connect(lambda: self._finish("cancel"))
        buttons.addWidget(self.cancel_button)
        self.later_button = button(
            "Reapply later" if self.reapply else "Apply later", "primary"
        )
        self.later_button.clicked.connect(lambda: self._finish("later"))
        buttons.addWidget(self.later_button)
        self.restart_button = button(
            "Reapply and restart" if self.reapply else "Apply and restart"
        )
        self.restart_button.clicked.connect(lambda: self._finish("restart"))
        buttons.addWidget(self.restart_button)
        self.force_button = button("Apply anyway", "danger")
        self.force_button.setVisible(bool(running))
        self.force_button.clicked.connect(self._force)
        buttons.addWidget(self.force_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        hint = label("Cross applies without restarting  ·  D-pad right for more choices  ·  Circle cancels", "muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt name
        super().showEvent(event)
        self.later_button.setFocus(Qt.FocusReason.OtherFocusReason)

    def _finish(self, action: str) -> None:
        self.result_action = action
        self.accept()

    def _force(self) -> None:
        self.force = True
        self.result_action = "later"
        self.accept()

    def focus_groups(self) -> List[List[QWidget]]:
        buttons = [self.cancel_button, self.later_button, self.restart_button]
        if self.force_button.isVisible():
            buttons.append(self.force_button)
        return [[button for button in buttons if button.isEnabled()]]


class MainWindow(QWidget):
    """The application window."""

    def __init__(self, controller, settings, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.settings = settings
        self._appearance = settings.get("appearance", "system")
        self.setWindowTitle("Couch 250")
        self.setObjectName("root")
        self.resize(1280, 860)
        self.setMinimumSize(960, 640)

        self._edit_widget: Optional[QWidget] = None
        self._pages: List[QWidget] = []
        self._nav_pos: Optional[tuple] = None
        self._fitted_launch = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("header")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(24, 14, 24, 10)
        header_layout.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(14)

        brand = QLabel()
        brand.setPixmap(brand_pixmap(40))
        brand.setFixedSize(40, 40)
        top.addWidget(brand)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        self.app_title = label("Couch 250", "appTitle")
        title_row.addWidget(self.app_title)
        version = label("v%s" % getattr(profiles_mod, "__version__", "0.1.0"), "version")
        version.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        title_row.addWidget(version)
        title_row.addStretch(1)
        title_box.addLayout(title_row)
        self.app_subtitle = label(
            "AMD BC-250 APU (Oberon) \u2022 Shared-memory layout & kernel parameter tuner",
            "appSubtitle",
        )
        title_box.addWidget(self.app_subtitle)
        top.addLayout(title_box, 1)

        ram_chip, self.ram_value = self._telemetry_chip("RAM:", "16 GiB Unified GDDR6", dot=True)
        top.addWidget(ram_chip)
        kernel_chip, self.kernel_value = self._telemetry_chip(
            "Kernel:", platform.uname().release
        )
        top.addWidget(kernel_chip)
        controller_chip, self.controller_value = self._telemetry_chip(
            None, "DualSense", accent=True
        )
        self.battery_badge = Tag("--%", "battery")
        self.battery_badge.setVisible(False)
        controller_chip.layout().addWidget(self.battery_badge)
        top.addWidget(controller_chip)

        header_layout.addLayout(top)

        separator = QFrame()
        separator.setObjectName("separator")
        separator.setFixedHeight(1)
        header_layout.addWidget(separator)

        nav = QHBoxLayout()
        nav.setSpacing(6)
        nav.addWidget(KeyCap("L1"))
        self.nav_buttons: List[QPushButton] = []
        for index, name in enumerate(PAGE_NAMES):
            nav_button = button(name, "nav")
            nav_button.setCheckable(True)
            nav_button.setIconSize(QSize(18, 18))
            nav_button.clicked.connect(lambda _=False, i=index: self.show_page(i))
            nav.addWidget(nav_button)
            self.nav_buttons.append(nav_button)
        nav.addWidget(KeyCap("R1"))
        nav.addSpacing(8)
        nav.addStretch(1)
        preset_dot = QLabel("")
        preset_dot.setObjectName("dot")
        preset_dot.setProperty("kind", "ok")
        nav.addWidget(preset_dot)
        nav.addWidget(label("Active Preset:", "preset"))
        self.preset_value = label("none", "presetValue")
        self.preset_value.setMaximumWidth(180)
        nav.addWidget(self.preset_value)
        header_layout.addLayout(nav)
        self._apply_nav_icons()

        layout.addWidget(header)

        self.banner = label("", "banner")
        self.banner.setObjectName("banner")
        self.banner.setProperty("kind", "warning")
        self.banner.setWordWrap(True)
        self.banner.setVisible(False)

        self.work_banner = label("", "banner")
        self.work_banner.setObjectName("banner")
        self.work_banner.setProperty("kind", "progress")
        self.work_banner.setWordWrap(True)
        self.work_banner.setVisible(False)

        banner_box = QWidget()
        banner_layout = QVBoxLayout(banner_box)
        banner_layout.setContentsMargins(24, 10, 24, 0)
        banner_layout.setSpacing(8)
        banner_layout.addWidget(self.banner)
        banner_layout.addWidget(self.work_banner)
        layout.addWidget(banner_box)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

        self.hint_bar = HintBar()
        self.hint_bar.set_visible(bool(settings.get("hints", True)))
        layout.addWidget(self.hint_bar)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        self.notice_label = label("", "muted")
        self.notice_label.setObjectName("noticeText")
        self.notice_label.setProperty("kind", "muted")
        layout.addWidget(self.notice_label)

        self.launch_page = LaunchPage(settings)
        self.profiles_page = ProfilesPage()
        self.status_page = StatusPage()
        self.health_page = HealthPage()
        self.settings_page = SettingsPage(settings)
        self.help_page = HelpPage()
        for page in (
            self.launch_page,
            self.profiles_page,
            self.status_page,
            self.health_page,
            self.settings_page,
            self.help_page,
        ):
            self.stack.addWidget(page)
            self._pages.append(page)

        self._wire()
        self._update_nav()
        self._battery_timer = QTimer(self)
        self._battery_timer.setInterval(30000)
        self._battery_timer.timeout.connect(self._update_battery)
        self._battery_timer.start()
        self._auto_refresh_enabled = bool(settings.get("auto_refresh", True))
        self._auto_refresh_timer = QTimer(self)
        self._auto_refresh_timer.setInterval(2000)
        self._auto_refresh_timer.timeout.connect(self._auto_refresh_tick)
        if self._auto_refresh_enabled:
            self._auto_refresh_timer.start()
        QTimer.singleShot(0, self._update_battery)
        QApplication.instance().focusChanged.connect(self._on_focus_changed)
        self.show_page(PAGE_INDEX["launch"])

    def _wire(self) -> None:
        controller = self.controller
        controller.statusUpdated.connect(self._on_status)
        controller.profilesUpdated.connect(self._on_profiles)
        controller.busyChanged.connect(self._on_busy)
        controller.notice.connect(self._on_notice)
        controller.operationFinished.connect(self._on_operation)

        self.launch_page.notice.connect(self._on_notice)
        self.launch_page.exitRequested.connect(self._exit_app)
        self.launch_page.shutdownRequested.connect(self._shutdown)

        self.profiles_page.applyRequested.connect(self.request_apply)
        self.profiles_page.editRequested.connect(self.request_edit)
        self.profiles_page.deleteRequested.connect(self.request_delete)
        self.profiles_page.newProfileRequested.connect(self.request_new)

        self.health_page.reapplyRequested.connect(self._health_reapply)
        self.health_page.deleteRequested.connect(self.request_delete)
        self.health_page.restoreRequested.connect(self._health_restore)
        self.health_page.rebootRequested.connect(self._health_reboot)

        self.settings_page.fullscreenToggled.connect(self._set_fullscreen)
        self.settings_page.hintsToggled.connect(self._set_hints)
        self.settings_page.autoRefreshToggled.connect(self._set_auto_refresh)
        self.settings_page.appearanceChanged.connect(self._set_appearance)
        self.settings_page.gamesDirChanged.connect(self._set_games_dir)
        self.settings_page.restoreRecommendedRequested.connect(self._restore_recommended)
        self.settings_page.importProfileRequested.connect(self._import_profile)
        self.settings_page.exportProfileRequested.connect(
            lambda _pid, path: self.controller.notice.emit("info", "Exported to %s" % path)
        )
        self.settings_page.launchLayoutChanged.connect(self._set_launch_layout)
        self.settings_page.epicAppimageChanged.connect(self._set_epic_appimage)
        self.settings_page.notice.connect(self.controller.notice)
        self._set_epic_appimage(str(self.settings.get("epic_appimage", "") or ""))

    def _telemetry_chip(self, prefix, value, accent=False, dot=False):
        chip = QFrame()
        chip.setObjectName("telemetry")
        if accent:
            chip.setProperty("accent", True)
        row = QHBoxLayout(chip)
        row.setContentsMargins(12, 6, 12, 6)
        row.setSpacing(8)
        if dot:
            marker = QLabel("")
            marker.setObjectName("dot")
            marker.setProperty("kind", "ok")
            row.addWidget(marker)
        if prefix:
            row.addWidget(label(prefix, "telemetryLabel"))
        value_label = label(value, "telemetryValue")
        row.addWidget(value_label)
        return chip, value_label

    def _apply_nav_icons(self) -> None:
        mode = resolve_mode(getattr(self, "_appearance", "system"))
        theme = tokens(mode)
        for name, nav_button, kind in zip(PAGE_NAMES, self.nav_buttons, PAGE_ICONS):
            nav_button.setIcon(
                tab_icon(kind, theme["text_muted"], theme["accent_text"])
            )

    def refresh_theme(self) -> None:
        """Re-render palette dependent icons after a theme change."""

        self._apply_nav_icons()
        self.profiles_page.new_button.setIcon(glyph_icon("\u25b3", tone="#10b981"))
        self.launch_page.refresh_theme()
        for card in self.profiles_page.cards.values():
            on_accent = card.apply_button.property("kind") == "primary"
            card.apply_button.setIcon(glyph_icon("\u2715", on_accent=on_accent))

    def _update_battery(self) -> None:
        percent = battery_percent()
        self.battery_badge.setVisible(percent is not None)
        if percent is not None:
            self.battery_badge.setText("%d%%" % percent)
        self.hint_bar.set_battery(percent)

    def _refresh(self) -> None:
        self.controller.refresh_status()
        self.controller.refresh_profiles()
        self.launch_page.refresh_running()
        self._update_battery()

    def _auto_refresh_tick(self) -> None:
        if not self._auto_refresh_enabled:
            return
        if not self.isVisible() or self.isMinimized():
            return
        if self.controller.busy:
            return
        self.controller.refresh_status()
        self.launch_page.refresh_running()

    def _on_status(self, status: Dict[str, Any]) -> None:
        self.profiles_page.set_status(status)
        self.status_page.set_status(status)
        self.health_page.set_status(status)
        total = status.get("mem_total_bytes")
        if total:
            vram = status.get("vram_bytes") or 0
            self.ram_value.setText(
                "%.0f GiB Unified GDDR6" % ((total + vram) / float(1 << 30))
            )
        active_id = status.get("profile")
        profile = self._find_profile(active_id) if active_id else None
        preset = (profile or {}).get("label") if profile else active_id
        preset = preset or "none"
        metrics = QFontMetrics(self.preset_value.font())
        self.preset_value.setText(metrics.elidedText(preset, Qt.TextElideMode.ElideRight, 176))
        self.preset_value.setToolTip(preset)
        pending = status.get("pending_profile")
        if status.get("reboot_required") and pending:
            self.banner.setText(
                "Profile '%s' is applied but needs a restart to take effect. "
                "Restart now or apply it again after the restart." % pending
            )
            self.banner.setVisible(True)
        elif status.get("reboot_required"):
            self.banner.setText(
                "A profile change is applied but needs a restart to take effect."
            )
            self.banner.setVisible(True)
        else:
            self.banner.setVisible(False)

    def _on_profiles(self, profiles: List[Dict[str, Any]]) -> None:
        self.profiles_page.set_profiles(profiles)
        self._nav_pos = None
        if self.profiles_page is self.stack.currentWidget():
            if QApplication.activeWindow() is not None:
                self.activateWindow()
            self.focus_first()
            QTimer.singleShot(0, self.focus_first)

    def _on_busy(self, busy: bool) -> None:
        for button in self.nav_buttons:
            button.setEnabled(not busy)
        for page in self._pages:
            page.setEnabled(not busy)
        self.progress_bar.setVisible(busy)
        if not busy:
            self.work_banner.setVisible(False)
            QTimer.singleShot(0, self.ensure_focus)

    def _on_notice(self, level: str, text: str) -> None:
        if level == "error":
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle("couch250")
            box.setText(text)
            box.exec()
            self.ensure_focus()
            return
        if level == "progress":
            self.notice_label.setProperty("kind", "warning")
            self.notice_label.setText(text)
            self.work_banner.setText("Working: " + text)
            self.work_banner.setVisible(True)
            repolish(self.notice_label)
            return
        self.work_banner.setVisible(False)
        self.notice_label.setProperty(
            "kind", "warning" if level == "warning" else "muted"
        )
        self.notice_label.setText(text)
        repolish(self.notice_label)

    def _on_operation(self, action: str, code: int, output: str) -> None:
        if action == "apply" and code == 0:
            self._refresh()
        elif action in ("install-profile", "delete-profile", "restore"):
            self._refresh()

    def _set_appearance(self, mode: str) -> None:
        self._appearance = mode
        self.settings.set("appearance", mode)
        apply_theme(QApplication.instance(), mode)
        self.refresh_theme()

    def _set_fullscreen(self, enabled: bool) -> None:
        self.settings.set("fullscreen", bool(enabled))
        if enabled:
            self.showFullScreen()
        else:
            self.showNormal()

    def _set_games_dir(self, path: str) -> None:
        self.settings.set("games_dir", path)
        self.settings_page.refresh_games_dir()

    def _set_launch_layout(self, order: List[str], hidden: List[str]) -> None:
        self.settings.set("launch_order", list(order))
        self.settings.set("launch_hidden", list(hidden))
        self.launch_page.apply_layout(order, hidden)

    def _set_epic_appimage(self, path: str) -> None:
        if str(self.settings.get("epic_appimage", "") or "") != path:
            self.settings.set("epic_appimage", path)
        launchers.set_appimage_path("epic", path)
        self.settings_page.refresh_epic_appimage()
        self.launch_page.refresh_running()

    def _set_hints(self, enabled: bool) -> None:
        self.settings.set("hints", bool(enabled))
        self.hint_bar.set_visible(bool(enabled))

    def _set_auto_refresh(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self.settings.set("auto_refresh", enabled)
        self._auto_refresh_enabled = enabled
        if enabled:
            self._auto_refresh_timer.start()
        else:
            self._auto_refresh_timer.stop()

    def show_page(self, index: int) -> None:
        if 0 <= index < self.stack.count():
            if self.stack.currentIndex() != index:
                self._nav_pos = None
            self.stack.setCurrentIndex(index)
            self._update_nav()
            if self.stack.currentWidget() is self.status_page:
                self.controller.refresh_status()
            if self.stack.currentWidget() is self.launch_page:
                self.launch_page.refresh_running()
            QTimer.singleShot(0, self.ensure_focus)

    @classmethod
    def page_index(cls, name: str) -> Optional[int]:
        return PAGE_INDEX.get(str(name).lower())

    def _update_nav(self) -> None:
        current = self.stack.currentIndex()
        for index, nav_button in enumerate(self.nav_buttons):
            active = "true" if index == current else "false"
            nav_button.setChecked(index == current)
            nav_button.setProperty("active", active)
            repolish(nav_button)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt name
        super().showEvent(event)
        if not self._fitted_launch:
            self._fitted_launch = True
            QTimer.singleShot(0, self._fit_launch_page)
        QTimer.singleShot(0, self.ensure_focus)

    def _available_height(self) -> int:
        screen = self.screen()
        if screen is None:
            return 10**6
        return screen.availableGeometry().height()

    def _launch_fit_height(self) -> int:
        content = self.launch_page.scroll.widget()
        if content is None:
            return self.height()
        chrome = max(0, self.height() - self.stack.height())
        wanted = content.sizeHint().height() + chrome + 2
        return max(self.minimumHeight(), min(wanted, self._available_height()))

    def _fit_launch_page(self) -> None:
        if self.isFullScreen() or self.isMaximized():
            return
        height = self._launch_fit_height()
        if height > self.height():
            self.resize(self.width(), height)

    def _find_profile(self, profile_id: str) -> Optional[Dict[str, Any]]:
        for profile in self.controller.profiles:
            if profile.get("id") == profile_id:
                return profile
        return None

    def request_apply(self, profile_id: str, from_cli: bool = False) -> None:
        profile = self._find_profile(profile_id)
        if profile is None:
            self.controller.notice.emit("error", "Unknown profile: %s" % profile_id)
            return
        status = self.controller.status or {}
        reapply = status.get("profile") == profile_id and bool(status.get("active"))
        if reapply and from_cli:
            self.controller.notice.emit(
                "info", "%s is already the active profile" % (profile.get("label") or profile_id)
            )
            return
        running = self.controller.running_apps()
        dialog = ApplyConfirmDialog(profile, running, self, reapply=reapply)
        dialog.exec()
        action = dialog.result_action
        self._edit_widget = None
        self.ensure_focus()
        if action == "cancel":
            return
        if action == "restart":
            self.controller.apply_profile(
                profile_id, reboot=True, force=dialog.force, reapply=reapply
            )
        else:
            self.controller.apply_profile(
                profile_id, force=dialog.force, reapply=reapply
            )

    def request_new(self) -> None:
        source = self._current_values_as_profile()
        existing = [p.get("id", "") for p in self.controller.profiles]
        dialog = ProfileEditorDialog(source, existing, self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        self._edit_widget = None
        self.ensure_focus()
        if not accepted or dialog.result_profile is None:
            return
        profile = dialog.result_profile
        replace = profile.id in existing
        self.controller.install_profile(
            profiles_mod.profile_to_toml(profile), replace=replace
        )

    def request_edit(self, profile_id: str) -> None:
        profile = self._find_profile(profile_id)
        if profile is None:
            self.controller.notice.emit("error", "Unknown profile: %s" % profile_id)
            return
        existing = [p.get("id", "") for p in self.controller.profiles]
        dialog = ProfileEditorDialog(profile, existing, self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        self._edit_widget = None
        self.ensure_focus()
        if not accepted or dialog.result_profile is None:
            return
        self.controller.install_profile(
            profiles_mod.profile_to_toml(dialog.result_profile), replace=True
        )

    def request_delete(self, profile_id: str) -> None:
        if profile_id in ("gaming", "lichii", "ps5"):
            self.controller.notice.emit("error", "Built-in profiles cannot be deleted")
            return
        status = self.controller.status
        if status.get("profile") == profile_id or status.get("pending_profile") == profile_id:
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle("Delete profile")
            box.setText(
                "'%s' is the profile that is currently applied.\n\n"
                "Deleting it keeps the live memory values, but the allocator will no "
                "longer know which profile is active. Apply another profile first if "
                "you want to keep the state clean." % profile_id
            )
            box.setStandardButtons(
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
            )
            box.setDefaultButton(QMessageBox.StandardButton.Cancel)
            if box.exec() != QMessageBox.StandardButton.Yes:
                return
        self.controller.delete_profile(profile_id)

    def _current_values_as_profile(self) -> Dict[str, Any]:
        status = self.controller.status
        kernel_params: Dict[str, int] = {}
        for key, value in (status.get("kernel_params") or {}).items():
            kernel_params[key] = int(value)
        if "ttm.pages_limit" not in kernel_params and status.get("ttm_pages_limit"):
            kernel_params["ttm.pages_limit"] = int(status["ttm_pages_limit"])
            pool = int(status.get("ttm_page_pool_size") or 0)
            kernel_params["ttm.page_pool_size"] = pool or int(status["ttm_pages_limit"])
        zram = {"mode": "ram"} if status.get("zram_active") else {"mode": "none"}
        disk_swap: Dict[str, Any] = {}
        swap_paths = status.get("disk_swap_paths")
        if isinstance(swap_paths, dict):
            swapfile_bytes = swap_paths.get(profiles_mod.DISK_SWAP_PATH)
        else:
            swapfile_bytes = status.get("disk_swap_bytes")
        if swapfile_bytes:
            disk_swap = {
                "enabled": True,
                "size_mb": int(round(int(swapfile_bytes) / (1024 * 1024))),
            }
        zswap: Dict[str, Any] = {}
        if status.get("zswap_enabled"):
            zswap = {
                "enabled": 1,
                "compressor": status.get("zswap_compressor") or "zstd",
                "max_pool_percent": int(status.get("zswap_max_pool_percent") or 20),
                "shrinker_enabled": 1 if status.get("zswap_shrinker_enabled") else 0,
            }
        return {
            "id": "",
            "label": "",
            "description": "",
            "uma_mb": int(status.get("uma_mb") or 8192),
            "kernel_params": kernel_params,
            "zram": zram,
            "zswap": zswap,
            "disk_swap": disk_swap,
            "swappiness": int(status.get("swappiness") or 150),
            "compaction_proactiveness": int(status.get("compaction_proactiveness") or 0),
            "watermark_scale_factor": int(status.get("watermark_scale_factor") or 10),
        }

    def _import_profile(self, text: str) -> None:
        try:
            profile = profiles_mod.parse_profile_toml(text)
        except profiles_mod.ProfileError as exc:
            self.controller.notice.emit("error", str(exc))
            return
        existing = [p.get("id", "") for p in self.controller.profiles]
        replace = profile.id in existing
        if replace:
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Question)
            box.setWindowTitle("Replace profile")
            box.setText("'%s' already exists. Replace it?" % profile.id)
            box.setStandardButtons(
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if box.exec() != QMessageBox.StandardButton.Yes:
                return
        self.controller.install_profile(text, replace=replace)

    def _restore_recommended(self) -> None:
        self.request_apply("gaming")

    def _exit_app(self) -> None:
        self.close()

    def _shutdown(self) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Shut down")
        box.setText("Power off the BC-250 now?")
        box.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        box.setDefaultButton(QMessageBox.StandardButton.No)
        answer = box.exec()
        self.ensure_focus()
        if answer == QMessageBox.StandardButton.Yes:
            self.controller.poweroff()

    def _health_reapply(self, profile_id: str) -> None:
        self.controller.apply_profile(profile_id, reapply=True)

    def _health_restore(self) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Restore backup")
        box.setText("Restore the last memory backup?")
        box.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        box.setDefaultButton(QMessageBox.StandardButton.No)
        answer = box.exec()
        self.ensure_focus()
        if answer == QMessageBox.StandardButton.Yes:
            self.controller.restore()

    def _health_reboot(self) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Restart")
        box.setText("Restart the system now?")
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        answer = box.exec()
        self.ensure_focus()
        if answer == QMessageBox.StandardButton.Yes:
            self.controller.reboot()

    # ------------------------------------------------------------------
    # Controller input
    # ------------------------------------------------------------------

    def _focus_gate(self) -> bool:
        return QApplication.activeWindow() is not None

    def _modal(self) -> Optional[QWidget]:
        widget = QApplication.activeModalWidget()
        return widget if isinstance(widget, QWidget) else None

    def _focus_groups(self) -> List[List[QWidget]]:
        modal = self._modal()
        if modal is not None:
            getter = getattr(modal, "focus_groups", None)
            if getter is not None:
                return getter()
            widgets = focusable_widgets(modal)
            return [widgets] if widgets else []
        page = self.stack.currentWidget()
        getter = getattr(page, "focus_groups", None)
        if getter is None:
            return []
        return getter()

    def _focusable_groups(self) -> List[List[QWidget]]:
        groups: List[List[QWidget]] = []
        for group in self._focus_groups():
            usable = [
                widget
                for widget in group
                if widget.isVisible() and widget.isEnabled() and widget.focusPolicy() != Qt.FocusPolicy.NoFocus
            ]
            if usable:
                groups.append(usable)
        return groups

    def _locate_focus(self, groups: List[List[QWidget]]) -> Optional[tuple]:
        focus = QApplication.focusWidget()
        for group_index, group in enumerate(groups):
            for widget_index, widget in enumerate(group):
                if widget is focus:
                    return (group_index, widget_index)
        position = self._nav_pos
        if position is not None:
            group_index, widget_index = position
            if group_index < len(groups) and widget_index < len(groups[group_index]):
                return position
        return None

    def _focus_index(self, groups: List[List[QWidget]], group_index: int, widget_index: int) -> None:
        if not groups:
            return
        group_index = max(0, min(group_index, len(groups) - 1))
        group = groups[group_index]
        widget_index = max(0, min(widget_index, len(group) - 1))
        widget = group[widget_index]
        self._nav_pos = (group_index, widget_index)
        widget.setFocus(Qt.FocusReason.OtherFocusReason)
        if QApplication.focusWidget() is not widget:
            window = widget.window()
            if window is not None and QApplication.activeWindow() is not None:
                window.activateWindow()
                widget.setFocus(Qt.FocusReason.OtherFocusReason)
        self._scroll_into_view(widget)

    def _scroll_into_view(self, widget: QWidget) -> None:
        target = self._focus_container(widget) or widget
        parent = target.parentWidget()
        while parent is not None:
            if isinstance(parent, QScrollArea):
                if target is not widget and target.height() <= parent.viewport().height() - 48:
                    parent.ensureWidgetVisible(target, 24, 24)
                else:
                    parent.ensureWidgetVisible(widget, 24, 24)
                return
            parent = parent.parentWidget()

    def _on_focus_changed(self, _old: Optional[QWidget], _new: Optional[QWidget]) -> None:
        if self._edit_widget is not None and _new is not self._edit_widget:
            self._edit_widget = None
        groups = self._focusable_groups()
        position = self._locate_focus(groups)
        if position is not None:
            self._nav_pos = position
        self._highlight_cards(QApplication.focusWidget())

    def _focus_container(self, focus: Optional[QWidget]) -> Optional[QWidget]:
        parent = focus.parentWidget() if focus is not None else None
        while parent is not None and not hasattr(parent, "set_focused"):
            parent = parent.parentWidget()
        return parent

    def _highlight_cards(self, focus: Optional[QWidget]) -> None:
        parent = self._focus_container(focus)
        for widget in self.findChildren(QWidget):
            setter = getattr(widget, "set_focused", None)
            if setter is not None:
                setter(widget is parent)

    def focus_first(self) -> None:
        groups = self._focusable_groups()
        if groups:
            self._focus_index(groups, 0, 0)

    def ensure_focus(self) -> None:
        groups = self._focusable_groups()
        if not groups:
            self._nav_pos = None
            return
        focus = QApplication.focusWidget()
        inside = focus is not None and any(focus is widget for group in groups for widget in group)
        if not inside:
            group_index, widget_index = self._nav_pos or (0, 0)
            self._focus_index(groups, group_index, widget_index)
            return
        position = self._locate_focus(groups)
        if position is not None:
            self._nav_pos = position
        self._highlight_cards(focus)

    def handle_navigate(self, direction: str) -> None:
        if not self._focus_gate():
            return
        popup = QApplication.activePopupWidget()
        if popup is not None:
            key = {
                "up": Qt.Key.Key_Up,
                "down": Qt.Key.Key_Down,
                "left": Qt.Key.Key_Up,
                "right": Qt.Key.Key_Down,
            }.get(direction)
            if key is not None:
                target = popup.focusWidget() or popup
                QApplication.sendEvent(
                    target,
                    QKeyEvent(
                        QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier
                    ),
                )
            return
        if self._edit_widget is not None and direction in ("left", "right", "up", "down"):
            if self._adjust(self._edit_widget, direction):
                return
        groups = self._focusable_groups()
        if not groups:
            if direction in ("up", "down"):
                page = self.stack.currentWidget()
                scroll_by = getattr(page, "scroll_by", None)
                if scroll_by is not None:
                    scroll_by(-80 if direction == "up" else 80)
            return
        focus = QApplication.focusWidget()
        inside = focus is not None and any(
            focus is widget for group in groups for widget in group
        )
        if not inside:
            self._focus_index(groups, 0, 0)
            return
        position = self._locate_focus(groups)
        if position is None:
            self._focus_index(groups, 0, 0)
            return
        group_index, widget_index = position
        page = self.stack.currentWidget()
        if self._modal() is None and getattr(page, "spatial_navigation", False):
            target = self._spatial_group(groups, group_index, direction)
            if target is not None:
                target_group = groups[target]
                self._focus_index(groups, target, min(widget_index, len(target_group) - 1))
                return
        if direction in ("up", "down"):
            step = -1 if direction == "up" else 1
            self._focus_index(groups, (group_index + step) % len(groups), 0)
        else:
            step = -1 if direction == "left" else 1
            group = groups[group_index]
            self._focus_index(groups, group_index, (widget_index + step) % len(group))

    def _widget_rect(self, widget: QWidget) -> QRect:
        return QRect(widget.mapToGlobal(QPoint(0, 0)), widget.size())

    def _group_rect(self, group: List[QWidget]) -> QRect:
        for widget in group:
            parent = widget.parentWidget()
            while parent is not None:
                if parent.property("navigationCard") or hasattr(parent, "profile_id"):
                    return self._widget_rect(parent)
                parent = parent.parentWidget()
        return self._widget_rect(group[0])

    def _spatial_group(
        self, groups: List[List[QWidget]], current: int, direction: str
    ) -> Optional[int]:
        source = self._group_rect(groups[current])
        best: Optional[int] = None
        best_score: Optional[float] = None
        for index, group in enumerate(groups):
            if index == current:
                continue
            score = self._spatial_score(source, self._group_rect(group), direction)
            if score is None:
                continue
            if best_score is None or score < best_score:
                best_score = score
                best = index
        return best

    @staticmethod
    def _spatial_score(source: QRect, target: QRect, direction: str) -> Optional[float]:
        if direction == "down":
            if target.top() < source.bottom() - 2:
                return None
            primary = target.top() - source.bottom()
            perpendicular = MainWindow._axis_gap(
                source.left(), source.right(), target.left(), target.right()
            )
        elif direction == "up":
            if target.bottom() > source.top() + 2:
                return None
            primary = source.top() - target.bottom()
            perpendicular = MainWindow._axis_gap(
                source.left(), source.right(), target.left(), target.right()
            )
        elif direction == "right":
            if target.left() < source.right() - 2:
                return None
            primary = target.left() - source.right()
            perpendicular = MainWindow._axis_gap(
                source.top(), source.bottom(), target.top(), target.bottom()
            )
        else:
            if target.right() > source.left() + 2:
                return None
            primary = source.left() - target.right()
            perpendicular = MainWindow._axis_gap(
                source.top(), source.bottom(), target.top(), target.bottom()
            )
        if perpendicular > 0:
            return None
        return primary

    @staticmethod
    def _axis_gap(a_start: int, a_end: int, b_start: int, b_end: int) -> int:
        if b_start > a_end:
            return b_start - a_end
        if a_start > b_end:
            return a_start - b_end
        return 0

    def handle_activate(self) -> None:
        if not self._focus_gate():
            return
        popup = QApplication.activePopupWidget()
        if popup is not None:
            target = popup.focusWidget() or popup
            QApplication.sendEvent(
                target,
                QKeyEvent(
                    QEvent.Type.KeyPress,
                    Qt.Key.Key_Return,
                    Qt.KeyboardModifier.NoModifier,
                ),
            )
            return
        widget = QApplication.focusWidget()
        if widget is None:
            return
        modal = self._modal()
        if modal is not None and widget is not modal and not modal.isAncestorOf(widget):
            return
        if isinstance(widget, QAbstractButton):
            widget.click()
            return
        if isinstance(widget, QComboBox):
            widget.showPopup()
            return
        if isinstance(widget, (QSlider, QSpinBox)):
            if self._edit_widget is widget:
                self._edit_widget = None
                widget.setFocus()
            else:
                self._edit_widget = widget
            return

    def handle_back(self) -> None:
        if not self._focus_gate():
            return
        popup = QApplication.activePopupWidget()
        if popup is not None:
            popup.close()
            return
        if self._edit_widget is not None:
            self._edit_widget = None
            focus = QApplication.focusWidget()
            if focus is not None:
                focus.setFocus()
            return
        modal = self._modal()
        if modal is not None:
            if isinstance(modal, QDialog):
                modal.reject()
            else:
                modal.close()
            QTimer.singleShot(0, self.ensure_focus)
            return
        self._edit_widget = None
        self.show_page(PAGE_INDEX["launch"])

    def handle_page(self, delta: int) -> None:
        if not self._focus_gate() or self._modal() is not None:
            return
        index = (self.stack.currentIndex() + delta) % self.stack.count()
        self.show_page(index)

    def handle_new(self) -> None:
        if not self._focus_gate() or self._modal() is not None:
            return
        if self.stack.currentIndex() != PAGE_INDEX["profiles"]:
            self.show_page(PAGE_INDEX["profiles"])
        self.request_new()

    def handle_options(self) -> None:
        """Square: offer the active dialog's context action, when it has one."""

        if not self._focus_gate():
            return
        modal = self._modal()
        if modal is None:
            return
        handler = getattr(modal, "handle_options", None)
        if handler is not None:
            handler()

    def handle_connection(self, connected: bool, message: str) -> None:
        self.hint_bar.set_connection(message)
        self.controller_value.setText("DualSense" if connected else "Not connected")
        if connected:
            self._update_battery()
        else:
            self.battery_badge.setVisible(False)
            self.hint_bar.set_battery(None)

    def _adjust(self, widget: QWidget, direction: str) -> bool:
        step = 1 if direction in ("right", "up") else -1
        if isinstance(widget, QSlider):
            widget.setValue(widget.value() + step * widget.singleStep())
            return True
        if isinstance(widget, QSpinBox):
            widget.setValue(widget.value() + step * widget.singleStep())
            return True
        if isinstance(widget, QComboBox):
            index = widget.currentIndex() + step
            if 0 <= index < widget.count():
                widget.setCurrentIndex(index)
            return True
        if isinstance(widget, QLineEdit):
            return False
        return False
