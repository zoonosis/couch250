"""Small shared building blocks that follow the theme."""

from __future__ import annotations

from typing import Dict, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from .theme import repolish


def label(text: str = "", role: str = "") -> QLabel:
    widget = QLabel(text)
    if role:
        widget.setProperty("role", role)
    return widget


class PageHeader(QWidget):
    """Title and one-line description shown above each page's content."""

    def __init__(self, title: str, subtitle: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 6)
        layout.setSpacing(2)
        self.title = label(title, "pageTitle")
        layout.addWidget(self.title)
        self.subtitle = label(subtitle, "pageSubtitle")
        self.subtitle.setWordWrap(True)
        self.subtitle.setVisible(bool(subtitle))
        layout.addWidget(self.subtitle)

    def set_subtitle(self, text: str) -> None:
        self.subtitle.setText(text)
        self.subtitle.setVisible(bool(text))


class SectionCard(QFrame):
    """Card container with an optional section heading and label/value rows."""

    def __init__(self, title: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self._focused = False
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 14, 16, 14)
        self.body.setSpacing(8)
        if title:
            self.body.addWidget(label(title.upper(), "caps"))
        self.rows: Dict[str, QLabel] = {}

    def add_row(self, key: str, title: str, value: str = "", mono: bool = True) -> QLabel:
        row = QHBoxLayout()
        row.setSpacing(12)
        name = label(title, "muted")
        row.addWidget(name)
        row.addStretch(1)
        widget = label(value, "value" if mono else "secondary")
        widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row.addWidget(widget)
        self.body.addLayout(row)
        self.rows[key] = widget
        return widget

    def set_value(self, key: str, value: str) -> None:
        widget = self.rows.get(key)
        if widget is not None:
            widget.setText(value)

    def add_widget(self, widget: QWidget) -> None:
        self.body.addWidget(widget)

    def add_stretch(self) -> None:
        self.body.addStretch(1)

    def set_focused(self, focused: bool) -> None:
        focused = bool(focused)
        if focused == self._focused:
            return
        self._focused = focused
        self.setProperty("focused", "true" if focused else "false")
        repolish(self)


class KeyCap(QLabel):
    """Tiny keycap chip used by the controller hint bar."""

    def __init__(self, text: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("keycap")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)


class Dot(QLabel):
    """Coloured status dot."""

    def __init__(self, kind: str = "info", parent: Optional[QWidget] = None) -> None:
        super().__init__("", parent)
        self.setObjectName("dot")
        self.set_kind(kind)

    def set_kind(self, kind: str) -> None:
        self.setProperty("kind", kind)
        repolish(self)


class Separator(QFrame):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("separator")
        self.setFrameShape(QFrame.Shape.HLine)
        self.setFixedHeight(1)
