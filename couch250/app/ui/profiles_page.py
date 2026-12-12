"""Profiles page: pick a profile, create or edit custom ones."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .components import label
from .widgets import ProfileCard, Tag, button, glyph_icon

COLUMNS = 2


class ProfilesPage(QWidget):
    """Lists every profile with its state and actions."""

    spatial_navigation = True

    applyRequested = pyqtSignal(str)
    editRequested = pyqtSignal(str)
    deleteRequested = pyqtSignal(str)
    newProfileRequested = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        outer.addWidget(self.scroll)

        container = QWidget()
        self.layout = QVBoxLayout(container)
        self.layout.setContentsMargins(24, 24, 24, 24)
        self.layout.setSpacing(24)

        header_row = QHBoxLayout()
        header_row.setSpacing(12)
        heading = QVBoxLayout()
        heading.setSpacing(4)
        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        self.title = label("Memory Profiles", "pageTitle")
        title_row.addWidget(self.title)
        self.count_badge = Tag("0 presets configured", "custom")
        title_row.addWidget(self.count_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addStretch(1)
        heading.addLayout(title_row)
        subtitle = label(
            "Pick the memory layout for what you are about to run. Nothing is launched or closed for you.",
            "pageSubtitle",
        )
        subtitle.setWordWrap(True)
        heading.addWidget(subtitle)
        header_row.addLayout(heading, 1)
        self.new_button = button("New Custom Profile")
        self.new_button.setIcon(glyph_icon("\u25b3", tone="#10b981"))
        self.new_button.clicked.connect(self._emit_new)
        header_row.addWidget(self.new_button, 0, Qt.AlignmentFlag.AlignTop)
        self.layout.addLayout(header_row)

        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(24)
        self.grid.setVerticalSpacing(24)
        for column in range(COLUMNS):
            self.grid.setColumnStretch(column, 1)
        self.layout.addLayout(self.grid)

        self.empty = label("No profiles found. Reinstall the package or create a custom profile.", "muted")
        self.empty.setWordWrap(True)
        self.empty.setVisible(False)
        self.layout.addWidget(self.empty)

        self.layout.addStretch(1)

        self.cards: Dict[str, ProfileCard] = {}
        self.status: Dict[str, Any] = {}

        self.scroll.setWidget(container)

    def _emit_new(self) -> None:
        self.newProfileRequested.emit()

    def _clear_grid(self) -> None:
        while self.grid.count():
            item = self.grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def set_profiles(self, profiles: List[Dict[str, Any]]) -> None:
        self._clear_grid()
        self.cards.clear()

        for index, profile in enumerate(profiles):
            card = ProfileCard(profile)
            card.applyRequested.connect(self.applyRequested)
            card.editRequested.connect(self.editRequested)
            card.deleteRequested.connect(self.deleteRequested)
            self.cards[profile.get("id", "")] = card
            self.grid.addWidget(card, index // COLUMNS, index % COLUMNS)
            card.show()

        self.empty.setVisible(not profiles)
        self.count_badge.setText("%d preset%s configured" % (len(profiles), "" if len(profiles) == 1 else "s"))
        self.set_status(self.status)

    def set_status(self, status: Dict[str, Any]) -> None:
        self.status = status
        active_id = status.get("profile")
        pending_id = status.get("pending_profile")
        for profile_id, card in self.cards.items():
            card.set_runtime(status)
            builtin = card.profile.get("builtin")
            card.edit_button.setVisible(not builtin)
            card.delete_button.setVisible(not builtin)
            if profile_id == active_id and status.get("active"):
                card.set_state("ACTIVE", "active", "Reapply")
                card.apply_button.setEnabled(True)
            elif profile_id == pending_id:
                card.set_state("Pending restart", "pending", "Apply")
                card.apply_button.setEnabled(True)
            elif profile_id == active_id:
                card.set_state("APPLIED", "muted", "Apply")
                card.apply_button.setEnabled(True)
            else:
                card.set_state("", "muted", "Apply")
                card.apply_button.setEnabled(True)

    def focus_groups(self) -> List[List[QWidget]]:
        groups: List[List[QWidget]] = []
        for card in self.cards.values():
            buttons = [
                widget
                for widget in (card.apply_button, card.edit_button, card.delete_button)
                if widget.isVisible() and widget.isEnabled()
            ]
            if buttons:
                groups.append(buttons)
        return groups
