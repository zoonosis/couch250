"""Launch page: start or close the local game launchers and emulators."""

from __future__ import annotations

import os
from typing import Dict, List, Optional

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .components import PageHeader, label
from .game_picker import GamePickerDialog
from .theme import repolish
from .widgets import Badge, Tag, button, glyph_icon
from .. import kyty_games, launchers
from ..helper_client import HelperClient, describe_exit

COLUMNS = 2

LAUNCH_ITEM_LABELS: Dict[str, str] = {
    launcher.id: launcher.label for launcher in launchers.LAUNCHERS
}
LAUNCH_ITEM_LABELS.update({"exit": "Exit", "shutdown": "Shutdown"})
LAUNCH_ITEM_IDS = tuple(LAUNCH_ITEM_LABELS)


def normalized_order(order: Optional[List[str]]) -> List[str]:
    """Keep known ids from ``order``, then append anything missing."""

    result: List[str] = []
    for item_id in order or []:
        if item_id in LAUNCH_ITEM_LABELS and item_id not in result:
            result.append(item_id)
    for item_id in LAUNCH_ITEM_IDS:
        if item_id not in result:
            result.append(item_id)
    return result


class LaunchCard(QFrame):
    """Card for one launcher with its live running state."""

    actionRequested = pyqtSignal(str, bool)

    def __init__(self, launcher: launchers.Launcher, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.launcher = launcher
        self._running = False
        self._installed = False
        self._focused = False
        self.setObjectName("card")
        self.setProperty("focused", "false")
        self.setProperty("navigationCard", True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(12)
        heading = QVBoxLayout()
        heading.setSpacing(6)

        tag_row = QHBoxLayout()
        tag_row.setSpacing(8)
        self.tag = Tag(launcher.tag, launcher.tag_kind)
        tag_row.addWidget(self.tag)
        tag_row.addStretch(1)
        heading.addLayout(tag_row)

        self.title = label(launcher.label, "title")
        self.title.setWordWrap(True)
        heading.addWidget(self.title)
        header.addLayout(heading, 1)

        self.badge = Badge("", "muted")
        header.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self.description = label(launcher.description, "secondary")
        self.description.setWordWrap(True)
        layout.addWidget(self.description)
        layout.addStretch(1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.note_dot = QLabel("", self)
        self.note_dot.setObjectName("dot")
        self.note_dot.setProperty("kind", "info")
        footer.addWidget(self.note_dot)
        self.note = label("", "muted")
        self.note.setWordWrap(True)
        footer.addWidget(self.note)
        footer.addStretch(1)

        self.action_button = button("Open", "primary")
        self.action_button.clicked.connect(self._emit_action)
        footer.addWidget(self.action_button)
        layout.addLayout(footer)

    def set_runtime(self, running: bool, installed: bool) -> None:
        self._running = bool(running)
        self._installed = bool(installed)

        if not self._installed:
            self.badge.set_badge("NOT INSTALLED", "error")
            self.note_dot.setProperty("kind", "error")
            self.note.setText("Not installed")
            self.action_button.setText("Unavailable")
            self.action_button.setProperty("kind", "secondary")
        elif self._running:
            self.badge.set_badge("RUNNING", "active")
            self.note_dot.setProperty("kind", "warn")
            self.note.setText("Running \u2022 close it before switching profiles")
            self.action_button.setText("Close")
            self.action_button.setProperty("kind", "secondary")
        else:
            self.badge.set_badge("READY", "muted")
            self.note_dot.setProperty("kind", "info")
            self.note.setText("Not running")
            self.action_button.setText("Open")
            self.action_button.setProperty("kind", "primary")

        self.action_button.setEnabled(self._installed)
        self._update_icon()
        repolish(self.action_button)
        repolish(self.note_dot)
        repolish(self)

    def _update_icon(self) -> None:
        if not self._installed:
            glyph, on_accent = "\u2715", False
        elif self._running:
            glyph, on_accent = "\u25a0", False
        else:
            glyph, on_accent = "\u25b6", True
        self.action_button.setIcon(glyph_icon(glyph, on_accent=on_accent))

    def set_focused(self, focused: bool) -> None:
        focused = bool(focused)
        if focused == self._focused:
            return
        self._focused = focused
        self.setProperty("focused", "true" if focused else "false")
        repolish(self)

    def refresh_theme(self) -> None:
        self._update_icon()

    def _emit_action(self) -> None:
        self.actionRequested.emit(self.launcher.id, self._running)


class SystemCard(QFrame):
    """Card for an application-level action such as Exit or Shutdown."""

    actionRequested = pyqtSignal(str)

    def __init__(
        self,
        action_id: str,
        tag_text: str,
        title: str,
        description: str,
        button_text: str,
        button_kind: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.action_id = action_id
        self._focused = False
        self.setObjectName("card")
        self.setProperty("focused", "false")
        self.setProperty("navigationCard", True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)

        heading = QVBoxLayout()
        heading.setSpacing(6)
        tag_row = QHBoxLayout()
        tag_row.setSpacing(8)
        tag_row.addWidget(Tag(tag_text, "custom"))
        tag_row.addStretch(1)
        heading.addLayout(tag_row)

        title_label = label(title, "title")
        title_label.setWordWrap(True)
        heading.addWidget(title_label)
        layout.addLayout(heading)

        description_label = label(description, "secondary")
        description_label.setWordWrap(True)
        layout.addWidget(description_label)
        layout.addStretch(1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.action_button = button(button_text, button_kind)
        self.action_button.clicked.connect(
            lambda: self.actionRequested.emit(self.action_id)
        )
        footer.addWidget(self.action_button)
        layout.addLayout(footer)

    def set_focused(self, focused: bool) -> None:
        focused = bool(focused)
        if focused == self._focused:
            return
        self._focused = focused
        self.setProperty("focused", "true" if focused else "false")
        repolish(self)

    def refresh_theme(self) -> None:
        repolish(self.action_button)


class LaunchPage(QWidget):
    """Grid of launcher cards plus application actions."""

    spatial_navigation = True

    exitRequested = pyqtSignal()
    shutdownRequested = pyqtSignal()
    notice = pyqtSignal(str, str)

    def __init__(self, settings=None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._helper = HelperClient(self)
        self._helper.commandFinished.connect(self._on_command_finished)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        outer.addWidget(self.scroll)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(24)
        layout.addWidget(
            PageHeader(
                "Launch",
                "Start or close the launchers available on this BC-250.",
            )
        )

        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(24)
        self.grid.setVerticalSpacing(24)
        for column in range(COLUMNS):
            self.grid.setColumnStretch(column, 1)
        layout.addLayout(self.grid)

        self.cards: Dict[str, LaunchCard] = {}
        self.system_cards: Dict[str, SystemCard] = {}
        self._cards_by_id: Dict[str, QWidget] = {}
        self._order: List[str] = list(LAUNCH_ITEM_IDS)
        self._hidden: set = set()

        for launcher in launchers.LAUNCHERS:
            card = LaunchCard(launcher)
            card.actionRequested.connect(self._on_card_action)
            self.cards[launcher.id] = card
            self._cards_by_id[launcher.id] = card

        for spec in (
            (
                "exit",
                "SYSTEM",
                "Exit",
                "Close Couch 250.",
                "Exit",
                "secondary",
            ),
            (
                "shutdown",
                "SYSTEM",
                "Shutdown",
                "Power off the BC-250.",
                "Shut down",
                "danger",
            ),
        ):
            card = SystemCard(*spec)
            card.actionRequested.connect(self._on_system_action)
            self.system_cards[spec[0]] = card
            self._cards_by_id[spec[0]] = card

        layout.addStretch(1)
        self.scroll.setWidget(container)
        self.apply_layout()

        self.refresh_running()

    def apply_layout(
        self,
        order: Optional[List[str]] = None,
        hidden: Optional[List[str]] = None,
    ) -> None:
        if order is None:
            order = (
                self.settings.get("launch_order", []) if self.settings is not None else []
            )
        if hidden is None:
            hidden = (
                self.settings.get("launch_hidden", []) if self.settings is not None else []
            )
        self._order = normalized_order(order)
        self._hidden = {item for item in hidden if item in LAUNCH_ITEM_LABELS}
        while self.grid.count():
            item = self.grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setVisible(False)
        index = 0
        for item_id in self._order:
            if item_id in self._hidden:
                continue
            card = self._cards_by_id[item_id]
            card.setVisible(True)
            self.grid.addWidget(card, index // COLUMNS, index % COLUMNS)
            index += 1

    def showEvent(self, event) -> None:  # noqa: N802 - Qt name
        super().showEvent(event)
        self.refresh_running()

    def refresh_running(self) -> None:
        running = launchers.running_ids()
        for launcher_id, card in self.cards.items():
            card.set_runtime(
                launcher_id in running,
                launchers.installed(card.launcher),
            )

    def _on_card_action(self, launcher_id: str, running: bool) -> None:
        launcher = launchers.get_launcher(launcher_id)
        if launcher is not None and launcher.session_template:
            self._start_session()
            return
        if running:
            ok, message = launchers.close(launcher_id)
        else:
            ok, message = launchers.launch(launcher_id)
        self.notice.emit("info" if ok else "error", message)
        for delay in (500, 1500):
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(self.refresh_running)
            timer.start(delay)

    def _games_dir(self) -> str:
        games_dir = ""
        if self.settings is not None:
            games_dir = str(self.settings.get("games_dir", "") or "")
        return games_dir or os.path.expanduser("~/Games/PS5")

    def _start_session(self) -> None:
        if self._helper.busy:
            self.notice.emit("error", "Another command is still running")
            return
        picker = GamePickerDialog(self._games_dir(), self)
        if picker.exec() != QDialog.DialogCode.Accepted:
            return
        game = picker.selected()
        if game is None:
            return
        try:
            kyty_games.materialize(game.title_id)
        except (OSError, ValueError) as exc:
            self.notice.emit("error", "Could not write the game settings: %s" % exc)
            return
        self.notice.emit("info", "Starting the gaming session for %s..." % game.name)
        if not self._helper.run(["session", "start", game.title_id, game.folder]):
            self.notice.emit("error", "Another command is still running")

    def _on_command_finished(self, _command: str, code: int, _out: str, err: str) -> None:
        if code == 0:
            return
        message = (err or "").strip() or describe_exit(code)
        self.notice.emit("error", message)

    def _on_system_action(self, action_id: str) -> None:
        if action_id == "exit":
            self.exitRequested.emit()
        elif action_id == "shutdown":
            self.shutdownRequested.emit()

    def focus_groups(self) -> List[List[QWidget]]:
        groups: List[List[QWidget]] = []
        for item_id in self._order:
            if item_id in self._hidden:
                continue
            button = self._cards_by_id[item_id].action_button
            if button.isVisible() and button.isEnabled():
                groups.append([button])
        return groups

    def refresh_theme(self) -> None:
        for card in self.cards.values():
            card.refresh_theme()
        for card in self.system_cards.values():
            card.refresh_theme()

    def scroll_by(self, delta_y: int) -> None:
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.value() + int(delta_y))
