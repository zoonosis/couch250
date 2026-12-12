"""Settings page: application preferences and profile import/export."""

from __future__ import annotations

import os
import shutil
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .components import PageHeader, SectionCard, label
from .launch_page import LAUNCH_ITEM_LABELS, normalized_order
from .widgets import button

CUSTOM_PROFILE_DIR = "/etc/couch250/profiles.d"


class _ExportProfileDialog(QDialog):
    """Pick the custom profile that should be exported."""

    def __init__(self, profiles: List[str], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Export profile")
        self.setMinimumWidth(360)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(label("Which profile should be exported?", "secondary"))

        self.combo = QComboBox()
        for name in profiles:
            self.combo.addItem(name[: -len(".toml")], name)
        layout.addWidget(self.combo)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.export_button = button("Export", "primary")
        self.export_button.clicked.connect(self.accept)
        buttons.addWidget(self.export_button)
        self.cancel_button = button("Cancel", "ghost")
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.export_button.setDefault(True)
        self.export_button.setFocus()

    def selected_name(self) -> str:
        return str(self.combo.currentData() or "")

    def focus_groups(self) -> List[List[QWidget]]:
        return [[self.combo], [self.export_button, self.cancel_button]]


class SettingsPage(QWidget):
    """Toggles, import/export and the recommended-settings action."""

    fullscreenToggled = pyqtSignal(bool)
    hintsToggled = pyqtSignal(bool)
    autoRefreshToggled = pyqtSignal(bool)
    appearanceChanged = pyqtSignal(str)
    restoreRecommendedRequested = pyqtSignal()
    importProfileRequested = pyqtSignal(str)
    exportProfileRequested = pyqtSignal(str, str)
    gamesDirChanged = pyqtSignal(str)
    launchLayoutChanged = pyqtSignal(list, list)
    epicAppimageChanged = pyqtSignal(str)
    notice = pyqtSignal(str, str)

    def __init__(self, settings, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.settings = settings

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        outer.addWidget(self.scroll)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        self.header = PageHeader(
            "Settings",
            "Appearance, launch page layout, controller hints and profile import or export.",
        )
        layout.addWidget(self.header)

        appearance = SectionCard("Appearance")
        self.appearance_box = QComboBox()
        self.appearance_box.addItem("Follow the desktop", "system")
        self.appearance_box.addItem("Dark", "dark")
        self.appearance_box.addItem("Light", "light")
        current = str(self.settings.get("appearance", "system"))
        index = self.appearance_box.findData(current)
        self.appearance_box.setCurrentIndex(index if index >= 0 else 0)
        self.appearance_box.currentIndexChanged.connect(
            lambda _index: self.appearanceChanged.emit(self.appearance_box.currentData())
        )
        appearance.add_widget(self.appearance_box)
        self.fullscreen_box = QCheckBox("Start in fullscreen")
        self.fullscreen_box.setChecked(bool(settings.get("fullscreen")))
        self.fullscreen_box.toggled.connect(self.fullscreenToggled)
        appearance.add_widget(self.fullscreen_box)
        self.hints_box = QCheckBox("Show the controller hint bar")
        self.hints_box.setChecked(bool(settings.get("hints")))
        self.hints_box.toggled.connect(self.hintsToggled)
        appearance.add_widget(self.hints_box)
        self.refresh_box = QCheckBox("Refresh automatically")
        self.refresh_box.setChecked(bool(settings.get("auto_refresh")))
        self.refresh_box.toggled.connect(self.autoRefreshToggled)
        appearance.add_widget(self.refresh_box)
        layout.addWidget(appearance)

        launch = SectionCard("Launch page")
        launch_hint = label(
            "Choose which cards appear on the Launch page and their order.",
            "secondary",
        )
        launch_hint.setWordWrap(True)
        launch.add_widget(launch_hint)
        self._launch_order = normalized_order(self.settings.get("launch_order", []))
        self._launch_hidden = {
            item
            for item in self.settings.get("launch_hidden", [])
            if item in LAUNCH_ITEM_LABELS
        }
        self._launch_rows = QVBoxLayout()
        self._launch_rows.setSpacing(6)
        launch.body.addLayout(self._launch_rows)
        layout.addWidget(launch)
        self._rebuild_launch_rows()

        epic = SectionCard("Epic Games Launcher")
        epic_hint = label(
            "The official Epic launcher ships as an AppImage. Hide its Launch card "
            "with the checkbox above; pick a different AppImage file here.",
            "secondary",
        )
        epic_hint.setWordWrap(True)
        epic.add_widget(epic_hint)
        self.epic_path_label = label("", "secondary")
        self.epic_path_label.setWordWrap(True)
        epic.add_widget(self.epic_path_label)
        epic_row = QHBoxLayout()
        epic_row.setSpacing(8)
        self.epic_pick_button = button("Locate AppImage", "ghost", "document-open")
        self.epic_pick_button.clicked.connect(self._choose_epic_appimage)
        epic_row.addWidget(self.epic_pick_button)
        self.epic_auto_button = button("Detect automatically", "ghost", "edit-undo")
        self.epic_auto_button.clicked.connect(lambda: self.epicAppimageChanged.emit(""))
        epic_row.addWidget(self.epic_auto_button)
        epic_row.addStretch(1)
        epic.body.addLayout(epic_row)
        layout.addWidget(epic)
        self.refresh_epic_appimage()

        profiles = SectionCard("Profiles")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.import_button = button("Import profile", "ghost", "document-open")
        self.import_button.clicked.connect(self._import_profile)
        row.addWidget(self.import_button)
        self.export_button = button("Export profile", "ghost", "document-save")
        self.export_button.clicked.connect(self._export_profile)
        row.addWidget(self.export_button)
        row.addStretch(1)
        profiles.body.addLayout(row)
        self.restore_button = button("Restore recommended settings", "ghost", "edit-undo")
        self.restore_button.setToolTip("Applies the recommended memory values (gaming profile)")
        self.restore_button.clicked.connect(self.restoreRecommendedRequested)
        profiles.add_widget(self.restore_button)
        layout.addWidget(profiles)

        session = SectionCard("Gaming session")
        self.games_dir_label = label(str(self.settings.get("games_dir", "")), "secondary")
        self.games_dir_label.setWordWrap(True)
        session.add_widget(self.games_dir_label)
        games_row = QHBoxLayout()
        games_row.setSpacing(8)
        self.games_dir_button = button("Change PS5 games folder", "ghost", "document-open")
        self.games_dir_button.clicked.connect(self._choose_games_dir)
        games_row.addWidget(self.games_dir_button)
        games_row.addStretch(1)
        session.body.addLayout(games_row)
        layout.addWidget(session)

        about_card = SectionCard("About")
        about = label(
            "couch250 - memory profile switcher for the AMD BC-250.\n\n"
            "Profiles change the UMA carve-out, the TTM GTT window, the zram size and "
            "the memory related sysctls. Every change is backed up and can be undone "
            "from the Health page. The Launch page only starts and stops launchers.\n\n"
            "A profile switch never touches the CU count, the governor, the ACPI "
            "tables, or boot loader changes outside the managed kernel parameters.",
            "secondary",
        )
        about.setWordWrap(True)
        about_card.add_widget(about)
        layout.addWidget(about_card)

        layout.addStretch(1)

        self.scroll.setWidget(container)

    def _rebuild_launch_rows(self) -> None:
        while self._launch_rows.count():
            item = self._launch_rows.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._launch_controls: Dict[str, tuple] = {}
        last = len(self._launch_order) - 1
        for index, item_id in enumerate(self._launch_order):
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)
            check = QCheckBox(LAUNCH_ITEM_LABELS[item_id])
            check.setChecked(item_id not in self._launch_hidden)
            check.toggled.connect(
                lambda checked, target=item_id: self._set_launch_hidden(target, checked)
            )
            row.addWidget(check)
            row.addStretch(1)
            up = button("\u25b2", "ghost")
            up.setToolTip("Move up")
            up.setEnabled(index > 0)
            up.clicked.connect(
                lambda _checked=False, target=item_id: self._move_launch(target, -1)
            )
            row.addWidget(up)
            down = button("\u25bc", "ghost")
            down.setToolTip("Move down")
            down.setEnabled(index < last)
            down.clicked.connect(
                lambda _checked=False, target=item_id: self._move_launch(target, 1)
            )
            row.addWidget(down)
            self._launch_rows.addWidget(row_widget)
            self._launch_controls[item_id] = (check, up, down)

    def _emit_launch_layout(self) -> None:
        self.launchLayoutChanged.emit(
            list(self._launch_order), sorted(self._launch_hidden)
        )

    def _set_launch_hidden(self, item_id: str, visible: bool) -> None:
        if visible:
            self._launch_hidden.discard(item_id)
        else:
            self._launch_hidden.add(item_id)
        self._emit_launch_layout()

    def _move_launch(self, item_id: str, delta: int) -> None:
        index = self._launch_order.index(item_id)
        target = index + delta
        if not 0 <= target < len(self._launch_order):
            return
        self._launch_order[index], self._launch_order[target] = (
            self._launch_order[target],
            self._launch_order[index],
        )
        self._rebuild_launch_rows()
        check, up, down = self._launch_controls[item_id]
        (down if delta > 0 else up).setFocus(Qt.FocusReason.OtherFocusReason)
        self._emit_launch_layout()

    def _choose_games_dir(self) -> None:
        start = str(self.settings.get("games_dir", "") or os.path.expanduser("~"))
        path = QFileDialog.getExistingDirectory(
            self, "Choose the PS5 games folder", start
        )
        if not path:
            return
        self.gamesDirChanged.emit(path)

    def refresh_games_dir(self) -> None:
        self.games_dir_label.setText(str(self.settings.get("games_dir", "")))

    def refresh_epic_appimage(self) -> None:
        from .. import launchers

        configured = str(self.settings.get("epic_appimage", "") or "")
        resolved = launchers.appimage_path("epic")
        if resolved:
            self.epic_path_label.setText("Using: %s" % resolved)
        elif configured:
            self.epic_path_label.setText("Configured but missing: %s" % configured)
        else:
            self.epic_path_label.setText(
                "No EpicGamesLauncher*.AppImage found in ~/Applications, ~/Desktop or ~/Downloads"
            )

    def _choose_epic_appimage(self) -> None:
        start = str(
            self.settings.get("epic_appimage", "")
            or os.path.expanduser("~/Desktop")
        )
        path, _ = QFileDialog.getOpenFileName(
            self, "Locate the Epic Games Launcher AppImage", start, "AppImage (*.AppImage);;All files (*)"
        )
        if not path:
            return
        self.epicAppimageChanged.emit(path)

    def _import_profile(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Import a memory profile", os.path.expanduser("~"), "Profiles (*.toml);;All files (*)"
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError as exc:
            self.notice.emit("error", str(exc))
            return
        self.importProfileRequested.emit(text)

    def _export_profile(self) -> None:
        profiles = []
        try:
            profiles = sorted(
                name for name in os.listdir(CUSTOM_PROFILE_DIR) if name.endswith(".toml")
            )
        except OSError:
            profiles = []
        if not profiles:
            self.notice.emit("info", "There are no custom profiles to export")
            return
        dialog = _ExportProfileDialog(profiles, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        name = dialog.selected_name()
        if not name:
            return
        source = os.path.join(CUSTOM_PROFILE_DIR, name)
        stem = name[: -len(".toml")]
        target, _ = QFileDialog.getSaveFileName(
            self, "Export profile", os.path.expanduser("~/%s.toml" % stem),
            "Profiles (*.toml)",
        )
        if not target:
            return
        if not target.lower().endswith(".toml"):
            target += ".toml"
        try:
            shutil.copyfile(source, target)
        except OSError as exc:
            self.notice.emit("error", str(exc))
            return
        self.exportProfileRequested.emit(name, target)

    def focus_groups(self) -> List[List[QWidget]]:
        groups: List[List[QWidget]] = [
            [self.appearance_box],
            [self.fullscreen_box],
            [self.hints_box],
            [self.refresh_box],
        ]
        for item_id in self._launch_order:
            controls = self._launch_controls.get(item_id)
            if controls is not None:
                groups.append(list(controls))
        groups.extend(
            [
                [self.import_button, self.export_button],
                [self.restore_button],
                [self.games_dir_button],
                [self.epic_pick_button, self.epic_auto_button],
            ]
        )
        return groups
