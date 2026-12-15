"""Game picker for the Kyty gaming session."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPalette, QPen, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..zarfs import is_zar, zar_game_info, zar_stem
from .components import PageHeader, label
from .kyty_settings import GameSettingsDialog
from .theme import mono_font
from .widgets import button

TITLE_ID_RE = re.compile(r"[A-Z0-9]{9}")
TITLE_ID_PREFIX_RE = re.compile(r"([A-Z0-9]{9})(?![A-Z0-9])")

COVER_NAMES = ("icon0.png", "pic2.png", "save_data.png")

FOCUSED_SIZE = 200
NEIGHBOUR_SIZE = 132
OTHER_SIZE = 96


@dataclass(frozen=True)
class Game:
    title_id: str
    name: str
    folder: str
    zar: bool = False
    cover: Optional[bytes] = None
    version: str = ""


def _title_name(data: Optional[dict], title_id: str) -> str:
    if not isinstance(data, dict):
        return title_id
    localized = data.get("localizedParameters")
    if isinstance(localized, dict):
        for language in ("en-US", "en-GB", "en"):
            entry = localized.get(language)
            if isinstance(entry, dict) and entry.get("titleName"):
                return str(entry["titleName"])
        for entry in localized.values():
            if isinstance(entry, dict) and entry.get("titleName"):
                return str(entry["titleName"])
    name = data.get("titleName")
    return str(name) if name else title_id


def game_label(game: Game) -> str:
    if game.name == game.title_id:
        return game.title_id
    return "%s (%s)" % (game.name, game.title_id)


def _title_id(name: str, data: Optional[dict]) -> str:
    if isinstance(data, dict):
        title_id = data.get("titleId")
        if isinstance(title_id, str) and TITLE_ID_RE.fullmatch(title_id):
            return title_id
    match = TITLE_ID_PREFIX_RE.match(name)
    return match.group(1) if match else ""


def _param_json(path: Path) -> Optional[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _param_version(data: Optional[dict]) -> str:
    if not isinstance(data, dict):
        return ""
    return str(data.get("contentVersion", ""))


def _folder_cover(entry: Path) -> Optional[bytes]:
    for name in COVER_NAMES:
        try:
            data = (entry / "sce_sys" / name).read_bytes()
        except OSError:
            continue
        if data:
            return data
    return None


def _folder_game(entry: Path) -> Optional[Game]:
    if not (entry / "eboot.bin").is_file():
        return None
    data = _param_json(entry / "sce_sys" / "param.json")
    title_id = _title_id(entry.name, data)
    if not title_id:
        return None
    return Game(
        title_id,
        _title_name(data, title_id),
        str(entry),
        cover=_folder_cover(entry),
        version=_param_version(data),
    )


def _zar_game(entry: Path) -> Optional[Game]:
    info = zar_game_info(str(entry))
    if info is None:
        data, has_eboot, cover = None, True, None
    else:
        data, has_eboot, cover = info.param, info.has_eboot, info.cover
    if not has_eboot:
        return None
    title_id = _title_id(zar_stem(str(entry)), data)
    if not title_id:
        return None
    return Game(
        title_id,
        _title_name(data, title_id),
        str(entry),
        zar=True,
        cover=cover,
        version=_param_version(data),
    )


def discover_games(games_dir: str) -> List[Game]:
    root = Path(os.path.expanduser(games_dir))
    games = {}
    if not root.is_dir():
        return []
    for entry in sorted(root.iterdir()):
        if entry.is_dir():
            game = _folder_game(entry)
        elif entry.is_file() and is_zar(str(entry)):
            game = _zar_game(entry)
        else:
            game = None
        if game is None:
            continue
        current = games.get(game.title_id)
        if current is None or (game.zar and not current.zar):
            games[game.title_id] = game
    return sorted(games.values(), key=lambda game: game.title_id)


def _placeholder_pixmap(title_id: str, size: int = 256) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    palette = QApplication.palette()
    background = QColor(palette.color(QPalette.ColorRole.Base))
    border = QColor(palette.color(QPalette.ColorRole.Highlight))
    ink = QColor(palette.color(QPalette.ColorRole.Text))
    painter.setBrush(background)
    painter.setPen(QPen(border, 2.0))
    painter.drawRoundedRect(1, 1, size - 2, size - 2, 16, 16)
    painter.setFont(mono_font(size // 6, bold=True))
    painter.setPen(QPen(ink))
    painter.drawText(
        pixmap.rect(), Qt.AlignmentFlag.AlignCenter, title_id or "?"
    )
    painter.end()
    return pixmap


def _cover_pixmap(game: Game) -> QPixmap:
    if game.cover:
        pixmap = QPixmap()
        if pixmap.loadFromData(game.cover) and not pixmap.isNull():
            return pixmap
    return _placeholder_pixmap(game.title_id)


class _CoverButton(QPushButton):
    """A borderless cover tile that reports focus and controller activation."""

    def __init__(
        self,
        index: int,
        on_focus,
        on_activate,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.index = index
        self._on_focus = on_focus
        self._on_activate = on_activate
        self.setProperty("kind", "cover")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFlat(True)

    def focusInEvent(self, event) -> None:  # noqa: N802 - Qt name
        super().focusInEvent(event)
        self._on_focus(self.index)

    def click(self) -> None:  # noqa: N802 - Qt name
        # Cross from the controller and Enter/Space from the keyboard call
        # click() directly: those start the game. A mouse click goes through
        # Qt's own click handling (the clicked signal), which only focuses.
        self._on_activate(self.index)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt name
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.click()
            return
        super().keyPressEvent(event)


def _controller_hints() -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(8)
    for glyph, kind, text in (
        ("\u2715", "cross", "Play"),
        ("\u25cb", "circle", "Back"),
        ("\u25a1", "square", "Settings"),
    ):
        badge = label(glyph)
        badge.setObjectName("glyph")
        badge.setProperty("kind", kind)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(badge)
        hint = label(text, "muted")
        hint.setObjectName("hintText")
        row.addWidget(hint)
        row.addSpacing(8)
    row.addStretch(1)
    return row


class GamePickerDialog(QDialog):
    """Pick which installed PS5 game the session should run."""

    def __init__(self, games_dir: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Choose a PS5 game")
        self.setMinimumWidth(520)
        self._selected: Optional[Game] = None
        self._play_buttons: List[QPushButton] = []
        self._settings_buttons: List[QPushButton] = []
        self._cover_buttons: List[QPushButton] = []
        self._games: List[Game] = discover_games(games_dir)
        self._current: Optional[Game] = self._games[0] if self._games else None
        self._focused = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        if self._games:
            layout.addWidget(
                PageHeader(
                    "Choose a PS5 game",
                    "Which game should run in the gaming session?",
                )
            )
            layout.addWidget(self._build_carousel())
            actions = QHBoxLayout()
            actions.setSpacing(8)
            actions.addStretch(1)
            self.settings_button = button("Settings", "ghost")
            self.settings_button.setToolTip("Edit this game's Kyty settings (Square)")
            self.settings_button.clicked.connect(self._configure_current)
            actions.addWidget(self.settings_button)
            self.play_button = button("Play", "primary")
            self.play_button.setToolTip("Start the selected game (Cross)")
            self.play_button.clicked.connect(self._play_current)
            actions.addWidget(self.play_button)
            layout.addLayout(actions)
            self._settings_buttons.append(self.settings_button)
            self._play_buttons.append(self.play_button)
        else:
            empty = label(
                "No PS5 games found in %s\n"
                "Copy an installed game folder (for example PPSA00000-app0) there and reopen this dialog."
                % games_dir,
                "secondary",
            )
            empty.setWordWrap(True)
            layout.addWidget(empty)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        if self._games:
            buttons.addLayout(_controller_hints())
        else:
            buttons.addStretch(1)
        self.cancel_button = button("Cancel", "ghost")
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)

        self._apply_cover_sizes()

    def _build_carousel(self) -> QScrollArea:
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setFixedHeight(FOCUSED_SIZE + 28)
        container = QWidget()
        row = QHBoxLayout(container)
        row.setContentsMargins(12, 12, 12, 12)
        row.setSpacing(12)
        row.addStretch(1)
        for index, game in enumerate(self._games):
            cover = _CoverButton(index, self._on_cover_focus, self._play_index)
            cover.setIcon(QIcon(_cover_pixmap(game)))
            cover.setToolTip(game_label(game))
            cover.setAccessibleName(game_label(game))
            cover.clicked.connect(lambda _checked=False, i=index: self._focus_cover(i))
            row.addWidget(cover, 0, Qt.AlignmentFlag.AlignVCenter)
            self._cover_buttons.append(cover)
        row.addStretch(1)
        self._scroll.setWidget(container)
        return self._scroll

    def _apply_cover_sizes(self) -> None:
        for index, cover in enumerate(self._cover_buttons):
            distance = abs(index - self._focused)
            if distance == 0:
                size = FOCUSED_SIZE
            elif distance == 1:
                size = NEIGHBOUR_SIZE
            else:
                size = OTHER_SIZE
            cover.setFixedSize(size, size)
            cover.setIconSize(QSize(size, size))

    def _on_cover_focus(self, index: int) -> None:
        if not self._games or not (0 <= index < len(self._games)):
            return
        self._focused = index
        self._current = self._games[index]
        self._apply_cover_sizes()
        self._scroll.ensureWidgetVisible(self._cover_buttons[index], 24, 0)

    def _focus_cover(self, index: int) -> None:
        if not self._games or not (0 <= index < len(self._games)):
            return
        cover = self._cover_buttons[index]
        if cover.hasFocus():
            self._on_cover_focus(index)
        else:
            cover.setFocus(Qt.FocusReason.OtherFocusReason)

    def _play_current(self) -> None:
        if self._current is not None:
            self._choose(self._current)

    def _play_index(self, index: int) -> None:
        if 0 <= index < len(self._games):
            self._choose(self._games[index])

    def _configure_current(self) -> None:
        if self._current is not None:
            self._configure(self._current)

    def handle_options(self) -> None:
        """Square on the controller: edit the focused game's settings."""

        self._configure_current()

    def _choose(self, game: Game) -> None:
        self._selected = game
        self.accept()

    def _configure(self, game: Game) -> None:
        dialog = GameSettingsDialog(
            game.title_id, game.name, self, game_version=game.version
        )
        dialog.exec()

    def current_game(self) -> Optional[Game]:
        return self._current

    def selected(self) -> Optional[Game]:
        return self._selected

    def showEvent(self, event) -> None:  # noqa: N802 - Qt name
        super().showEvent(event)
        if self._cover_buttons:
            self._cover_buttons[0].setFocus(Qt.FocusReason.OtherFocusReason)
        else:
            self.cancel_button.setFocus(Qt.FocusReason.OtherFocusReason)

    def focus_groups(self) -> List[List[QWidget]]:
        if not self._games:
            return [[self.cancel_button]]
        return [
            list(self._cover_buttons),
            [self.settings_button, self.play_button],
            [self.cancel_button],
        ]
