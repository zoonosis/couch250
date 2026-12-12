"""Health page: checklist of detected problems and their fixes."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from PyQt6.QtCore import pyqtSignal

from .components import Dot, PageHeader, label
from .widgets import button

STATUS_LABELS = {
    "ok": "OK",
    "info": "INFO",
    "warn": "WARN",
    "error": "ERROR",
}


class HealthPage(QWidget):
    """Lists every health check and offers the matching repair action."""

    reapplyRequested = pyqtSignal(str)
    deleteRequested = pyqtSignal(str)
    restoreRequested = pyqtSignal()
    rebootRequested = pyqtSignal()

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
        self.layout.setSpacing(10)

        self.header = PageHeader(
            "Health",
            "Checks for conflicting settings and leftovers from older memory layouts.",
        )
        self.layout.addWidget(self.header)

        self.rows: List[QWidget] = []
        self._render_key: Optional[str] = None
        self.scroll.setWidget(container)

    def _clear(self) -> None:
        while self.layout.count() > 1:
            item = self.layout.takeAt(1)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.rows = []

    def set_status(self, status: Dict[str, Any]) -> None:
        checks = status.get("checks") or {}
        active_id = status.get("profile") or status.get("pending_profile") or ""
        profile_id = status.get("unknown_profile") or active_id
        try:
            key = json.dumps(checks, sort_keys=True, default=str) + "|" + str(profile_id)
        except (TypeError, ValueError):
            key = None
        if key is not None and key == self._render_key:
            return
        self._render_key = key
        self._clear()

        for name, check in checks.items():
            state = check.get("status", "ok")
            frame = QFrame()
            frame.setObjectName("card")
            row = QHBoxLayout(frame)
            row.setContentsMargins(14, 10, 14, 10)
            row.setSpacing(11)

            dot = Dot(state)
            row.addWidget(dot)

            text = QVBoxLayout()
            text.setSpacing(2)
            title_row = QHBoxLayout()
            title_row.setSpacing(8)
            title_row.addWidget(label(name.replace("_", " "), "title"))
            title_row.addWidget(label(STATUS_LABELS.get(state, "INFO"), "id"))
            title_row.addStretch(1)
            text.addLayout(title_row)
            detail = label(check.get("detail", ""), "secondary")
            detail.setWordWrap(True)
            text.addWidget(detail)
            row.addLayout(text, 1)

            action = check.get("action")
            if action == "reapply" and profile_id:
                widget = button("Re-apply", "ghost", "apply")
                widget.clicked.connect(lambda _=False, pid=profile_id: self.reapplyRequested.emit(pid))
                row.addWidget(widget)
            elif action == "reinstall":
                widget = button("How to reinstall", "ghost")
                widget.clicked.connect(self._show_reinstall_hint)
                row.addWidget(widget)

            self.layout.addWidget(frame)
            self.rows.append(frame)

        if not checks:
            empty = label("No checks available yet.", "muted")
            self.layout.addWidget(empty)
            self.rows.append(empty)

        footer = QFrame()
        footer.setObjectName("card")
        footer_row = QHBoxLayout(footer)
        footer_row.setContentsMargins(14, 10, 14, 10)
        footer_row.setSpacing(8)
        footer_row.addWidget(label("Repair actions", "section"))
        footer_row.addStretch(1)
        restore = button("Restore last backup", "ghost", "edit-undo")
        restore.clicked.connect(self.restoreRequested)
        footer_row.addWidget(restore)
        restart = button("Restart now", "ghost", "system-reboot")
        restart.clicked.connect(self.rebootRequested)
        footer_row.addWidget(restart)
        self.layout.addWidget(footer)
        self.rows.append(footer)

        self.layout.addStretch(1)

    def _show_reinstall_hint(self) -> None:
        from PyQt6.QtWidgets import QMessageBox

        box = QMessageBox(self)
        box.setWindowTitle("Reinstall couch250")
        box.setText(
            "The package files are missing or damaged.\n\n"
            "Run these commands in a terminal:\n\n"
            "  pacman -Qkk couch250\n"
            "  sudo pacman -S couch250"
        )
        box.setIcon(QMessageBox.Icon.Information)
        box.exec()

    def focus_groups(self) -> List[List[QWidget]]:
        groups: List[List[QWidget]] = []
        for row in self.rows:
            buttons = row.findChildren(QPushButton)
            if buttons:
                groups.append(list(buttons))
        return groups
