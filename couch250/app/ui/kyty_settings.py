"""Per-game settings dialog for the Kyty gaming session."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from typing import Dict, List, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .components import label
from .widgets import button
from .. import cheats, kyty_games

CHOICES = {
    "upscaler": (
        ("Default", ""),
        ("HLX FSR 4", "hlx_fsr4"),
        ("Game", "game"),
    ),
    "upscale_preset": (
        ("Default", ""),
        ("Performance (fastest)", "performance"),
        ("Balanced", "balanced"),
        ("Quality (sharpest)", "quality"),
    ),
    "upscale_output": (
        ("Default", ""),
        ("1080p", "1080"),
        ("1440p", "1440"),
        ("2160p", "2160"),
    ),
    "framegen": (
        ("Default", ""),
        ("Off", "off"),
        ("FSR 3", "fsr3"),
        ("Auto (below 50 FPS)", "auto"),
    ),
    "gamescope_output": (
        ("Default (display native)", ""),
        ("720p", "1280x720"),
        ("1080p", "1920x1080"),
        ("1440p", "2560x1440"),
        ("2160p", "3840x2160"),
    ),
    "present_mode": (
        ("Default (Mailbox)", ""),
        ("FIFO", "Fifo"),
        ("Immediate", "Immediate"),
    ),
    "vblank": (
        ("Default (60 Hz)", ""),
        ("60 Hz", "60"),
        ("90 Hz", "90"),
        ("120 Hz", "120"),
        ("144 Hz", "144"),
        ("165 Hz", "165"),
        ("240 Hz", "240"),
    ),
    "audio_channels": (
        ("Default", ""),
        ("Stereo", "2"),
        ("5.1", "6"),
        ("7.1", "8"),
        ("Auto", "auto"),
    ),
    "bt_haptics": (
        ("Default", ""),
        ("Off", "0"),
        ("On", "1"),
    ),
    "ds_speaker": (
        ("System default (50%)", ""),
        ("Leave levels alone", "off"),
        ("Mute (0%)", "0"),
        ("10%", "10"),
        ("25%", "25"),
        ("50%", "50"),
        ("75%", "75"),
        ("100%", "100"),
    ),
    "ds_haptics": (
        ("System default (90%)", ""),
        ("Leave levels alone", "off"),
        ("Mute (0%)", "0"),
        ("10%", "10"),
        ("25%", "25"),
        ("50%", "50"),
        ("75%", "75"),
        ("90%", "90"),
        ("100%", "100"),
    ),
}

ROW_TITLES = {
    "upscaler": "Upscaler",
    "upscale_preset": "Upscale quality",
    "upscale_output": "Upscaler output (FSR)",
    "gamescope_output": "Gamescope output (display)",
    "framegen": "Frame generation",
    "present_mode": "Present mode",
    "vblank": "Vblank frequency",
    "audio_channels": "Audio channels",
    "bt_haptics": "BT haptics (audio-driven)",
    "ds_speaker": "DualSense speaker volume",
    "ds_haptics": "DualSense haptics volume",
}

ROW_ORDER = (
    "upscaler",
    "upscale_preset",
    "upscale_output",
    "gamescope_output",
    "framegen",
    "present_mode",
    "vblank",
    "audio_channels",
    "bt_haptics",
    "ds_speaker",
    "ds_haptics",
)

TOOLTIPS = {
    "upscaler": (
        "Which upscaler Kyty uses. HLX FSR 4 is AMD FSR 4 (via HelixSR); "
        "Game keeps the title's own scaling. Default leaves Kyty's choice."
    ),
    "upscale_preset": (
        "How much the game renders below the upscaler output. Performance "
        "renders at half the output size (720p -> 1440p): fastest, softest. "
        "Balanced is about 59% (~850p -> 1440p). Quality about 67% "
        "(~960p -> 1440p): sharpest, slowest."
    ),
    "upscale_output": (
        "The resolution FSR upscales to. Set it to your display resolution "
        "(or to what gamescope outputs) so the image is scaled only once."
    ),
    "gamescope_output": (
        "The resolution gamescope presents to the display. Default uses the "
        "display's native mode. Keep it equal to the upscaler output."
    ),
    "framegen": (
        "Inserts generated frames (FSR 3.1) between rendered ones. Auto turns "
        "it on below 50 FPS. Uses extra memory and can add latency."
    ),
    "present_mode": (
        "How frames reach the display. Mailbox (default) drops stale frames: "
        "lowest latency. FIFO waits for every vblank: smooth but laggier. "
        "Immediate presents without waiting: can tear."
    ),
    "vblank": (
        "The refresh rate Kyty uses for the game's vblank timing. Default is "
        "60 Hz. Set your display's rate (e.g. 120 Hz) if the game runs at the "
        "wrong speed. Does not change the display mode."
    ),
    "audio_channels": (
        "Channel count of the emulated PS5 audio output (stereo, 5.1, 7.1)."
    ),
    "bt_haptics": (
        "Haptics that follow the game audio over Bluetooth. Turn Off to stop "
        "the controller vibrating - the in-game vibration option does not "
        "cover this path."
    ),
    "ds_speaker": (
        "Volume of the DualSense speaker (front channels of its audio "
        "device). Mute sets it to 0%."
    ),
    "ds_haptics": (
        "Volume of the DualSense haptic actuators (rear channels of its audio "
        "device). Mute stops haptic vibration."
    ),
}


class GameSettingsDialog(QDialog):
    """Edit the per-game settings couch250 writes before a session."""

    def __init__(
        self,
        title_id: str,
        game_name: str,
        parent: Optional[QWidget] = None,
        game_version: str = "",
    ) -> None:
        super().__init__(parent)
        self.title_id = title_id
        self.game_name = game_name
        self.game_version = game_version
        self._saved = False
        self._combos: Dict[str, QComboBox] = {}
        self._cheat_boxes: Dict[int, QCheckBox] = {}

        self.setWindowTitle("Settings for %s" % game_name)
        self.setMinimumWidth(640)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        outer.addWidget(scroll)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        heading = label("%s (%s)" % (game_name, title_id), "title")
        layout.addWidget(heading)
        description = label(
            "These settings are written into Kyty's per-game files when the session "
            "starts. Lines the app does not manage are kept as they are.",
            "secondary",
        )
        description.setWordWrap(True)
        layout.addWidget(description)

        for key in ROW_ORDER:
            if key in CHOICES:
                self._add_combo_row(layout, key)

        self._add_cheats_section(layout)

        extra_title = label("Extra environment (one NAME=value per line)", "secondary")
        extra_title.setToolTip(
            "Extra NAME=value lines for Kyty, written below the app's block. "
            "Keys the app manages (e.g. KYTY_UPSCALER) cannot be repeated here."
        )
        layout.addWidget(extra_title)
        self.env_edit = QPlainTextEdit()
        self.env_edit.setToolTip(extra_title.toolTip())
        self.env_edit.setPlaceholderText("KYTY_SOME_SWITCH=1")
        self.env_edit.setFixedHeight(110)
        layout.addWidget(self.env_edit)

        self.error_label = label("", "secondary")
        self.error_label.setWordWrap(True)
        self.error_label.setVisible(False)
        layout.addWidget(self.error_label)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.import_button = button("Import from Kyty", "ghost")
        self.import_button.setToolTip(
            "Replace the form with the values currently in Kyty's files."
        )
        self.import_button.clicked.connect(self._import)
        buttons.addWidget(self.import_button)
        self.open_button = button("Open env file", "ghost")
        self.open_button.setToolTip(
            "Open this game's Kyty env file in your editor, for keys the form "
            "does not cover."
        )
        self.open_button.clicked.connect(self._open_env_file)
        buttons.addWidget(self.open_button)
        buttons.addStretch(1)
        self.cancel_button = button("Cancel", "ghost")
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)
        self.save_button = button("Save", "primary")
        self.save_button.setToolTip(
            "Store this profile. It is written into Kyty's files the next time "
            "the game starts."
        )
        self.save_button.clicked.connect(self._save)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)

        layout.addStretch(1)
        scroll.setWidget(container)

        saved = kyty_games.load(title_id)
        self._populate(saved if saved is not None else kyty_games.read_current(title_id))
        self._fit_to_content(container)

    def _fit_to_content(self, container: QWidget) -> None:
        wanted = container.sizeHint().height()
        screen = self.screen()
        if screen is not None:
            available = screen.availableGeometry().height()
            wanted = min(wanted, available - 80)
        self.resize(max(640, self.width()), max(560, wanted))

    # ------------------------------------------------------------------
    # Building the form
    # ------------------------------------------------------------------

    def _add_combo_row(self, layout: QVBoxLayout, key: str) -> None:
        row = QHBoxLayout()
        row.setSpacing(8)
        title = label(ROW_TITLES[key], "secondary")
        title.setToolTip(TOOLTIPS[key])
        row.addWidget(title)
        row.addStretch(1)
        combo = QComboBox()
        combo.setMinimumWidth(220)
        combo.setToolTip(TOOLTIPS[key])
        for text, value in CHOICES[key]:
            combo.addItem(text, value)
        row.addWidget(combo)
        layout.addLayout(row)
        self._combos[key] = combo

    def _add_cheats_section(self, layout: QVBoxLayout) -> None:
        row = QHBoxLayout()
        row.setSpacing(8)
        heading = label("Cheats", "secondary")
        row.addWidget(heading)
        self.cheat_status = label("", "secondary")
        self.cheat_status.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        row.addWidget(self.cheat_status)
        row.addStretch(1)
        self.cheat_download = button("Download cheats", "ghost")
        self.cheat_download.setToolTip(
            "Fetch this game's cheat file from the KytyPS5 cheat catalog and "
            "save it as Kyty's patch file for the title."
        )
        self.cheat_download.clicked.connect(self._download_cheats)
        row.addWidget(self.cheat_download)
        self.cheat_open = button("Open file", "ghost")
        self.cheat_open.setToolTip(
            "Use a cheat JSON you already have (the Kyty app's cheats are in "
            "its _Patches folder)."
        )
        self.cheat_open.clicked.connect(self._open_cheat_file)
        row.addWidget(self.cheat_open)
        layout.addLayout(row)
        self.cheat_combo = QComboBox()
        self.cheat_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.cheat_combo.setMinimumContentsLength(20)
        self.cheat_combo.setVisible(False)
        layout.addWidget(self.cheat_combo)
        self.cheat_list = QWidget()
        self.cheat_list_layout = QVBoxLayout(self.cheat_list)
        self.cheat_list_layout.setContentsMargins(0, 0, 0, 0)
        self.cheat_list_layout.setSpacing(4)
        layout.addWidget(self.cheat_list)
        self._refresh_cheats()

    def _refresh_cheats(self) -> None:
        while self.cheat_list_layout.count():
            item = self.cheat_list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._cheat_boxes = {}
        data = cheats.load(self.title_id)
        if data is None:
            self.cheat_status.setText("no cheat file yet")
            self.cheat_status.setToolTip(
                "Download a cheat file to choose its cheats."
            )
            return
        mods = data.get("mods", [])
        on = sum(1 for mod in mods if mod.get("enabled"))
        self.cheat_status.setText(
            "%s (%s): %d cheat(s), %d on"
            % (
                data.get("name") or self.title_id,
                data.get("version") or "?",
                len(mods),
                on,
            )
        )
        self.cheat_status.setToolTip("Changes apply on the next game start.")
        metrics = QFontMetrics(self.font())
        for index, mod in enumerate(mods):
            name = str(mod.get("name"))
            box = QCheckBox(
                metrics.elidedText(name, Qt.TextElideMode.ElideRight, 520)
            )
            box.setToolTip(name)
            box.setChecked(bool(mod.get("enabled")))
            self.cheat_list_layout.addWidget(box)
            self._cheat_boxes[index] = box

    def _catalog_entry(self) -> Optional[dict]:
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        self.cheat_status.setText("Loading the cheat catalog...")
        QApplication.processEvents()
        try:
            entries = cheats.available(self.title_id)
        except cheats.CheatError as exc:
            self.cheat_status.setText(str(exc))
            return None
        finally:
            QApplication.restoreOverrideCursor()
        if not entries:
            self.cheat_status.setText(
                "no cheats found - open a cheat file you have"
            )
            return None
        self.cheat_combo.clear()
        for entry in entries:
            self.cheat_combo.addItem(
                "%s - %s"
                % (
                    entry.get("version") or "?",
                    entry.get("title") or entry.get("path"),
                ),
                entry,
            )
        self.cheat_combo.setCurrentIndex(cheats.pick(entries, self.game_version))
        self.cheat_combo.setVisible(len(entries) > 1)
        return self.cheat_combo.currentData()

    def _download_cheats(self) -> None:
        entry = self.cheat_combo.currentData()
        if entry is None:
            entry = self._catalog_entry()
            if entry is None:
                return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            cheats.download(self.title_id, entry)
        except cheats.CheatError as exc:
            self.cheat_status.setText(str(exc))
            return
        finally:
            QApplication.restoreOverrideCursor()
        self._refresh_cheats()

    def _open_cheat_file(self) -> None:
        start = cheats.local_cheats_dir()
        if not os.path.isdir(start):
            start = os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(
            self, "Open cheat file", start, "Cheat files (*.json)"
        )
        if not path:
            return
        try:
            cheats.import_file(self.title_id, path)
        except cheats.CheatError as exc:
            self.cheat_status.setText(str(exc))
            return
        self._refresh_cheats()

    # ------------------------------------------------------------------
    # Data flow
    # ------------------------------------------------------------------

    def _populate(self, settings: kyty_games.GameSettings) -> None:
        for key, combo in self._combos.items():
            value = getattr(settings, key)
            if value and combo.findData(value) < 0:
                text = "%s Hz" % value if key == "vblank" else value
                combo.addItem(text, value)
            index = combo.findData(value)
            combo.setCurrentIndex(index if index >= 0 else 0)
        self.env_edit.setPlainText("\n".join(settings.extra_env))

    def _collect(self) -> kyty_games.GameSettings:
        settings = kyty_games.GameSettings()
        for key, combo in self._combos.items():
            setattr(settings, key, str(combo.currentData() or ""))
        settings.extra_env = [
            line.strip()
            for line in self.env_edit.toPlainText().splitlines()
            if line.strip()
        ]
        return settings

    def _show_errors(self, errors: List[str]) -> None:
        self.error_label.setText(" ".join(errors))
        self.error_label.setVisible(bool(errors))

    def _save(self) -> bool:
        settings = self._collect()
        errors = settings.validate()
        if errors:
            self._show_errors(errors)
            return False
        kyty_games.save(self.title_id, settings)
        if self._cheat_boxes:
            try:
                cheats.set_enabled(
                    self.title_id,
                    {
                        index: box.isChecked()
                        for index, box in self._cheat_boxes.items()
                    },
                )
            except cheats.CheatError as exc:
                self._show_errors([str(exc)])
                return False
        self._saved = True
        self.accept()
        return True

    def saved(self) -> bool:
        return self._saved

    def _import(self) -> None:
        self._populate(kyty_games.read_current(self.title_id))
        self._show_errors([])

    def _open_env_file(self) -> None:
        path = kyty_games.env_path(self.title_id)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path):
            with open(path, "a", encoding="utf-8"):
                pass
        opener = shutil.which("xdg-open")
        try:
            if opener is not None:
                subprocess.Popen([opener, path])
            else:
                editor = os.environ.get("EDITOR")
                if editor:
                    subprocess.Popen(shlex.split(editor) + [path])
        except OSError:
            pass

    # ------------------------------------------------------------------
    # Controller navigation
    # ------------------------------------------------------------------

    def showEvent(self, event) -> None:  # noqa: N802 - Qt name
        super().showEvent(event)
        first = self._combos[ROW_ORDER[0]]
        first.setFocus(Qt.FocusReason.OtherFocusReason)

    def focus_groups(self) -> List[List[QWidget]]:
        groups: List[List[QWidget]] = [[self._combos[key]] for key in ROW_ORDER]
        groups.append([self.cheat_download, self.cheat_open])
        groups.append([self.cheat_combo])
        for index in sorted(self._cheat_boxes):
            groups.append([self._cheat_boxes[index]])
        groups.append([self.env_edit])
        groups.append([self.import_button, self.open_button])
        groups.append([self.cancel_button, self.save_button])
        return groups
