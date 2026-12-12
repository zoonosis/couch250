"""Shared UI widgets: badges, profile cards, the controller hint bar."""

from __future__ import annotations

import math
import re
from typing import Dict, List, Optional, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .components import KeyCap, label
from .theme import repolish

FOCUSABLE_TYPES = (QAbstractButton, QComboBox, QSlider, QSpinBox, QLineEdit)

ICON_NAMES = {
    "apply": "media-playback-start",
    "edit": "document-edit",
    "delete": "edit-delete",
    "refresh": "view-refresh",
    "details": "document-properties",
}

CATEGORY: Dict[str, Tuple[str, str, str]] = {
    "gaming": ("GAMING", "gaming", "default profile"),
    "lichii": ("EMULATION \u2022 EXPERIMENTAL", "emulation", "lichii"),
    "ps5": ("EMULATION \u2022 COMPUTE", "compute", "ps5"),
}

MIB = 1024 * 1024


def themed_icon(name: str) -> QIcon:
    icon = QIcon.fromTheme(ICON_NAMES.get(name, name))
    return icon if not icon.isNull() else QIcon.fromTheme(name)


def button(text: str, kind: str = "", icon: str = "") -> QPushButton:
    widget = QPushButton(text)
    if kind:
        widget.setProperty("kind", kind)
        if kind == "nav":
            widget.setObjectName("navButton")
    if icon:
        graphic = themed_icon(icon)
        if not graphic.isNull():
            widget.setIcon(graphic)
    return widget


def glyph_icon(glyph: str, on_accent: bool = False, tone: str = "") -> QIcon:
    """A controller-style circular glyph rendered as a button icon."""

    size = 22
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2.0)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    palette = QApplication.palette()
    if on_accent:
        color = QColor(palette.color(QPalette.ColorRole.HighlightedText))
        fill = QColor(color)
        fill.setAlpha(66)
        painter.setBrush(fill)
        painter.setPen(Qt.PenStyle.NoPen)
    elif tone:
        ring = QColor(tone)
        ring.setAlpha(110)
        fill = QColor(tone)
        fill.setAlpha(36)
        painter.setBrush(fill)
        painter.setPen(QPen(ring, 1.0))
        color = QColor(tone)
    else:
        color = QColor(palette.color(QPalette.ColorRole.ButtonText))
        fill = QColor(color)
        fill.setAlpha(44)
        ring = QColor(color)
        ring.setAlpha(60)
        painter.setBrush(fill)
        painter.setPen(QPen(ring, 1.0))
    painter.drawEllipse(QRectF(0.5, 0.5, size - 1, size - 1))
    font = QFont("Adwaita Sans")
    font.setPixelSize(12)
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QPen(color))
    painter.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, glyph)
    painter.end()
    return QIcon(pixmap)


COUCH_GLYPH = (
    "M240,106.17V72a16,16,0,0,0-16-16H32A16,16,0,0,0,16,72v34.17A16,16,0,0,0,8,120v48a16,16,0,0,0,16,16h8v16"
    "a8,8,0,0,0,16,0V184H208v16a8,8,0,0,0,16,0V184h8a16,16,0,0,0,16-16V120A16,16,0,0,0,240,106.17Z"
    "M224,104h-8a16,16,0,0,0-16,16v16H136V72h88Z"
    "M120,72v64H56V120a16,16,0,0,0-16-16H32V72Z"
    "m112,96H24V120H40v24a8,8,0,0,0,8,8H208a8,8,0,0,0,8-8V120h16Z"
)

_SVG_TOKEN = re.compile(r"[MmHhVvAaZzLlCc]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _arc_to(
    path: QPainterPath,
    current: QPointF,
    rx: float,
    ry: float,
    rotation: float,
    large: bool,
    sweep: bool,
    end: QPointF,
) -> None:
    """Append an SVG endpoint-parameterised elliptical arc as cubic curves."""

    if rx == 0 or ry == 0 or current == end:
        path.lineTo(end)
        return
    rx, ry = abs(rx), abs(ry)
    phi = math.radians(rotation % 360)
    cosphi, sinphi = math.cos(phi), math.sin(phi)
    dx2, dy2 = (current.x() - end.x()) / 2.0, (current.y() - end.y()) / 2.0
    x1p = cosphi * dx2 + sinphi * dy2
    y1p = -sinphi * dx2 + cosphi * dy2
    lam = x1p * x1p / (rx * rx) + y1p * y1p / (ry * ry)
    if lam > 1:
        scale = math.sqrt(lam)
        rx *= scale
        ry *= scale
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    num = rx * rx * ry * ry - den
    coef = math.sqrt(max(0.0, num / den)) if den else 0.0
    if large == sweep:
        coef = -coef
    cxp = coef * rx * y1p / ry
    cyp = -coef * ry * x1p / rx
    cx = cosphi * cxp - sinphi * cyp + (current.x() + end.x()) / 2
    cy = sinphi * cxp + cosphi * cyp + (current.y() + end.y()) / 2

    def angle(ux: float, uy: float, vx: float, vy: float) -> float:
        dot = ux * vx + uy * vy
        norm = math.hypot(ux, uy) * math.hypot(vx, vy)
        value = math.acos(max(-1.0, min(1.0, dot / norm)))
        return -value if ux * vy - uy * vx < 0 else value

    theta = angle(1.0, 0.0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    delta = angle(
        (x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry
    )
    if not sweep and delta > 0:
        delta -= 2 * math.pi
    elif sweep and delta < 0:
        delta += 2 * math.pi
    segments = max(1, int(math.ceil(abs(delta) / (math.pi / 2))))
    step = delta / segments

    def point(t: float) -> QPointF:
        return QPointF(
            cx + cosphi * rx * math.cos(t) - sinphi * ry * math.sin(t),
            cy + sinphi * rx * math.cos(t) + cosphi * ry * math.sin(t),
        )

    def derivative(t: float) -> QPointF:
        return QPointF(
            -cosphi * rx * math.sin(t) - sinphi * ry * math.cos(t),
            -sinphi * rx * math.sin(t) + cosphi * ry * math.cos(t),
        )

    for index in range(segments):
        start = theta + index * step
        stop = start + step
        alpha = math.sin(step) * (math.sqrt(4 + 3 * math.tan(step / 2) ** 2) - 1) / 3
        p1, p2 = point(start), point(stop)
        d1, d2 = derivative(start), derivative(stop)
        path.cubicTo(
            QPointF(p1.x() + alpha * d1.x(), p1.y() + alpha * d1.y()),
            QPointF(p2.x() - alpha * d2.x(), p2.y() - alpha * d2.y()),
            p2,
        )


def _svg_path(data: str) -> QPainterPath:
    """A small SVG path parser covering the drawing commands the glyphs use."""

    path = QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    tokens = _SVG_TOKEN.findall(data)
    index = 0
    command = ""
    current = QPointF()
    origin = QPointF()

    def number() -> float:
        nonlocal index
        value = float(tokens[index])
        index += 1
        return value

    while index < len(tokens):
        if tokens[index].isalpha():
            command = tokens[index]
            index += 1
        if command in ("M", "m"):
            point = QPointF(number(), number())
            current = point if command == "M" else current + point
            path.moveTo(current)
            origin = current
            command = "L" if command == "M" else "l"
        elif command in ("L", "l"):
            point = QPointF(number(), number())
            current = point if command == "L" else current + point
            path.lineTo(current)
        elif command in ("H", "h"):
            x = number()
            current = QPointF(x if command == "H" else current.x() + x, current.y())
            path.lineTo(current)
        elif command in ("V", "v"):
            y = number()
            current = QPointF(current.x(), y if command == "V" else current.y() + y)
            path.lineTo(current)
        elif command in ("A", "a"):
            rx, ry, rotation = number(), number(), number()
            large, sweep = number(), number()
            point = QPointF(number(), number())
            end = point if command == "A" else current + point
            _arc_to(path, current, rx, ry, rotation, bool(large), bool(sweep), end)
            current = end
        elif command in ("Z", "z"):
            path.closeSubpath()
            current = origin
        else:
            raise ValueError("unsupported SVG path command: %s" % command)
    return path


_COUCH_PATH = _svg_path(COUCH_GLYPH)


def brand_pixmap(size: int = 40) -> QPixmap:
    """The app mark: a rounded tile with the Phosphor couch glyph (MIT)."""

    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2.0)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    gradient = QLinearGradient(0, 0, size, size)
    gradient.setColorAt(0.0, QColor("#0b2b36"))
    gradient.setColorAt(1.0, QColor("#12224a"))
    painter.setBrush(gradient)
    painter.setPen(QPen(QColor(0, 212, 255, 120), 1.2))
    radius = size * 0.22
    painter.drawRoundedRect(QRectF(0.6, 0.6, size - 1.2, size - 1.2), radius, radius)

    inset = size * 0.17
    painter.translate(inset, inset)
    painter.scale((size - 2 * inset) / 256.0, (size - 2 * inset) / 256.0)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#00d4ff"))
    painter.drawPath(_COUCH_PATH)
    painter.end()
    return pixmap


def app_icon() -> QIcon:
    """The brand mark as a window/taskbar icon at every common size."""

    icon = QIcon()
    for size in (16, 22, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(brand_pixmap(size))
    return icon


TAB_ICON_KINDS = ("launch", "profiles", "status", "health", "sysctl", "settings", "help")


def tab_icon(kind: str, color: str, active_color: str = "#061018") -> QIcon:
    """Simple stroked line icons for the page tabs, in Normal and Checked states."""

    def render(ink: str) -> QPixmap:
        size = 18
        pixmap = QPixmap(size * 2, size * 2)
        pixmap.setDevicePixelRatio(2.0)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(ink), 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        s = float(size)
        if kind == "launch":
            path = QPainterPath(QPointF(6.0, 4.0))
            path.lineTo(14.0, 9.0)
            path.lineTo(6.0, 14.0)
            path.closeSubpath()
            painter.drawPath(path)
        elif kind == "profiles":
            painter.drawRoundedRect(QRectF(2.5, 3.5, s - 5, s - 7), 2, 2)
            painter.drawLine(QPointF(5.5, 7.0), QPointF(s - 5.5, 7.0))
            painter.drawLine(QPointF(5.5, 10.5), QPointF(s - 5.5, 10.5))
        elif kind == "status":
            painter.drawLine(QPointF(4.5, 14.0), QPointF(4.5, 9.5))
            painter.drawLine(QPointF(9.0, 14.0), QPointF(9.0, 5.0))
            painter.drawLine(QPointF(13.5, 14.0), QPointF(13.5, 7.5))
        elif kind == "health":
            path = QPainterPath(QPointF(9.8, 2.6))
            path.lineTo(5.0, 10.0)
            path.lineTo(8.4, 10.0)
            path.lineTo(7.8, 15.4)
            path.lineTo(13.2, 7.6)
            path.lineTo(9.6, 7.6)
            path.closeSubpath()
            painter.drawPath(path)
        elif kind == "sysctl":
            painter.drawLine(QPointF(7.2, 5.5), QPointF(3.0, 9.0))
            painter.drawLine(QPointF(3.0, 9.0), QPointF(7.2, 12.5))
            painter.drawLine(QPointF(10.8, 5.5), QPointF(15.0, 9.0))
            painter.drawLine(QPointF(15.0, 9.0), QPointF(10.8, 12.5))
            painter.drawLine(QPointF(10.3, 3.8), QPointF(7.7, 14.2))
        elif kind == "settings":
            painter.drawEllipse(QRectF(6.6, 6.6, 4.8, 4.8))
            for index in range(8):
                import math

                angle = math.pi * index / 4.0
                x1 = 9.0 + math.cos(angle) * 5.4
                y1 = 9.0 + math.sin(angle) * 5.4
                x2 = 9.0 + math.cos(angle) * 7.0
                y2 = 9.0 + math.sin(angle) * 7.0
                painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        else:
            font = QFont("Adwaita Sans")
            font.setPixelSize(15)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(QRectF(0, 0, s, s), Qt.AlignmentFlag.AlignCenter, "?")
        painter.end()
        return pixmap

    icon = QIcon()
    icon.addPixmap(render(color), QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(render(active_color), QIcon.Mode.Normal, QIcon.State.On)
    icon.addPixmap(render(active_color), QIcon.Mode.Active, QIcon.State.On)
    return icon


class Badge(QLabel):
    """Small coloured state pill."""

    KINDS = ("active", "pending", "muted", "error")

    def __init__(self, text: str = "", kind: str = "muted", parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("badge")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_kind(kind)

    def set_kind(self, kind: str) -> None:
        self.setProperty("kind", kind if kind in self.KINDS else "muted")
        repolish(self)

    def set_badge(self, text: str, kind: str = "muted") -> None:
        self.setText(text)
        self.set_kind(kind)


class Tag(QLabel):
    """Category / source tag shown above a card title."""

    KINDS = ("gaming", "emulation", "compute", "rocm", "custom", "battery")

    def __init__(self, text: str = "", kind: str = "custom", parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("tag")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_kind(kind)

    def set_kind(self, kind: str) -> None:
        self.setProperty("kind", kind if kind in self.KINDS else "custom")
        repolish(self)


def _gtt_gib(profile: dict) -> Optional[int]:
    params = profile.get("kernel_params") or {}
    pages = params.get("ttm.pages_limit")
    if not isinstance(pages, int) or pages <= 0:
        return None
    gib = round(pages * 4096 / (1024 ** 3) * 10) / 10
    if abs(gib - round(gib)) < 0.05:
        return int(round(gib))
    return int(gib) if gib >= 1 else None


def _uma_text(uma_mb: int) -> Tuple[str, str]:
    if uma_mb and uma_mb % 1024 == 0:
        return "%d MB" % uma_mb, "(%d GiB)" % (uma_mb // 1024)
    return "%d MB" % uma_mb, ""


def _zram_text(zram: dict) -> Tuple[str, str]:
    mode = zram.get("mode", "ram")
    if mode == "none":
        return "Disabled", "(no zram)"
    if mode == "percent":
        cap = int(zram.get("cap_mb") or 0)
        return "%d%% RAM" % int(zram.get("percent") or 0), ("(Cap %d MB)" % cap) if cap else ""
    if mode == "fixed":
        return "%d MB" % int(zram.get("mb") or 0), "fixed"
    return "100% RAM", "(size = RAM)"


def _disk_swap_note(profile: dict) -> str:
    disk_swap = profile.get("disk_swap") or {}
    if disk_swap.get("enabled"):
        return " \u2022 disk swap %d MiB" % int(disk_swap.get("size_mb", 16384))
    return ""


def _subsystem(profile: dict) -> str:
    params = profile.get("kernel_params") or {}
    has_amdgpu = any(key.startswith("amdgpu.") for key in params)
    has_ttm = any(key.startswith("ttm.") for key in params)
    if has_amdgpu and has_ttm:
        return "amdgpu + ttm flags"
    if has_ttm:
        return "ttm memory pool"
    if has_amdgpu:
        return "amdgpu flags"
    return "sysfs + amdgpu"


def _allocation_tag(profile: dict) -> str:
    params = profile.get("kernel_params") or {}
    gib = _gtt_gib(profile)
    if gib is None:
        return "sysfs + amdgpu"
    uma_mb = int(profile.get("uma_mb") or 0)
    if uma_mb <= 1024 and gib <= 12:
        return "high-vram gtt"
    return "%d GiB GTT" % gib


def _default_note(profile: dict) -> str:
    uma_mb = int(profile.get("uma_mb") or 0)
    if uma_mb <= 1024:
        return "Requires driver reload (safe)"
    return "Allocated in GDDR6 \u2022 Optimal stability"


class _Chip(QFrame):
    def __init__(self, title: str, value: str, hint: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("chip")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(2)
        self.title = label(title, "chipLabel")
        layout.addWidget(self.title)
        row = QHBoxLayout()
        row.setSpacing(5)
        self.value = label(value, "chipValue")
        row.addWidget(self.value)
        self.hint = label(hint, "chipHint")
        self.hint.setVisible(bool(hint))
        row.addWidget(self.hint)
        row.addStretch(1)
        layout.addLayout(row)

    def set_value(self, value: str, hint: Optional[str] = None) -> None:
        self.value.setText(value)
        if hint is not None:
            self.hint.setText(hint)
            self.hint.setVisible(bool(hint))


class ProfileCard(QFrame):
    """Card describing a single memory profile."""

    applyRequested = pyqtSignal(str)
    editRequested = pyqtSignal(str)
    deleteRequested = pyqtSignal(str)

    def __init__(self, profile: dict, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.profile = profile
        self.setObjectName("card")
        self._focused = False
        self.setProperty("focused", "false")
        self.setProperty("active", "false")
        self.setProperty("navigationCard", True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)

        # Header: category tag, tagline, title and state pill.
        header = QHBoxLayout()
        header.setSpacing(12)
        heading = QVBoxLayout()
        heading.setSpacing(6)

        tag_text, tag_kind, tagline_text = CATEGORY.get(
            self.profile_id,
            ("CUSTOM", "custom", self.profile_id),
        )
        tag_row = QHBoxLayout()
        tag_row.setSpacing(8)
        self.tag = Tag(tag_text, tag_kind)
        tag_row.addWidget(self.tag)
        if tagline_text:
            tagline = label(tagline_text, "muted")
            tagline.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            tag_row.addWidget(tagline)
        tag_row.addStretch(1)
        heading.addLayout(tag_row)

        title = label(profile.get("label") or profile.get("id", ""), "title")
        title.setWordWrap(True)
        heading.addWidget(title)
        header.addLayout(heading, 1)

        self.badge = Badge("", "muted")
        self.badge.setVisible(False)
        header.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        description = label(profile.get("description", ""), "secondary")
        description.setWordWrap(True)
        description.setVisible(bool(profile.get("description")))
        layout.addWidget(description)

        # Parameter panel.
        panel = QFrame()
        panel.setObjectName("panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(14, 12, 14, 12)
        panel_layout.setSpacing(10)

        panel_header = QHBoxLayout()
        panel_header.setSpacing(8)
        panel_header.addWidget(label("MEMORY ALLOCATION PARAMETERS", "caps"))
        panel_header.addStretch(1)
        panel_header.addWidget(label(_allocation_tag(profile), "accentTag"))
        panel_layout.addLayout(panel_header)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        uma_mb = int(profile.get("uma_mb") or 0)
        uma_value, uma_hint = _uma_text(uma_mb)
        zram_value, zram_hint = _zram_text(profile.get("zram") or {})
        gtt_gib = _gtt_gib(profile)

        self.chips: Dict[str, _Chip] = {
            "uma": _Chip("UMA BUFFER", uma_value, uma_hint),
            "zram": _Chip("ZRAM SIZE", zram_value, zram_hint),
            "swappiness": _Chip("SWAPPINESS", str(profile.get("swappiness", "")).strip()),
            "compaction": _Chip(
                "COMPACTION", str(profile.get("compaction_proactiveness", "")).strip()
            ),
            "watermark": _Chip(
                "WATERMARK", str(profile.get("watermark_scale_factor", "")).strip()
            ),
            "gtt": _Chip(
                "GTT APERTURE",
                ("%d GiB Window" % gtt_gib) if gtt_gib else "Auto",
                "" if gtt_gib else "(Dynamic)",
            ),
        }
        for index, chip in enumerate(self.chips.values()):
            grid.addWidget(chip, index // 3, index % 3)
        panel_layout.addLayout(grid)
        layout.addWidget(panel)

        # Kernel parameter block.
        self.kernel_panel = QFrame()
        self.kernel_panel.setObjectName("panel")
        self.kernel_panel.setProperty("kind", "code")
        kernel_layout = QVBoxLayout(self.kernel_panel)
        kernel_layout.setContentsMargins(12, 10, 12, 10)
        kernel_layout.setSpacing(4)
        kernel_params = profile.get("kernel_params") or {}
        kernel_header = QHBoxLayout()
        kernel_header.setSpacing(8)
        kernel_header.addWidget(
            label("%d kernel parameter(s):" % len(kernel_params), "secondary")
        )
        kernel_header.addStretch(1)
        kernel_header.addWidget(label(_subsystem(profile), "chipHint"))
        kernel_layout.addLayout(kernel_header)
        values = ", ".join(
            "%s=%s" % (key, value) for key, value in sorted(kernel_params.items())
        )
        self.kernel_text = label(values, "code")
        self.kernel_text.setWordWrap(True)
        self.kernel_text.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        kernel_layout.addWidget(self.kernel_text)
        self.kernel_panel.setVisible(bool(kernel_params))
        layout.addWidget(self.kernel_panel)

        layout.addStretch(1)

        # Footer: status note and actions.
        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.note_dot = QLabel("", self)
        self.note_dot.setObjectName("dot")
        self.note_dot.setProperty("kind", "info")
        footer.addWidget(self.note_dot)
        self.note = label(_default_note(profile) + _disk_swap_note(profile), "muted")
        self.note.setWordWrap(True)
        footer.addWidget(self.note)
        footer.addStretch(1)

        self.edit_button = button("Edit", "ghost", "edit")
        self.edit_button.clicked.connect(self._emit_edit)
        footer.addWidget(self.edit_button)
        self.delete_button = button("Delete", "ghost", "delete")
        self.delete_button.setProperty("kind", "danger")
        self.delete_button.clicked.connect(self._emit_delete)
        footer.addWidget(self.delete_button)

        self.apply_button = button("Apply", "secondary")
        self.apply_button.setIcon(glyph_icon("\u2715", on_accent=False))
        self.apply_button.setIconSize(self.apply_button.iconSize())
        self.apply_button.clicked.connect(self._emit_apply)
        footer.addWidget(self.apply_button)
        layout.addLayout(footer)

    @property
    def profile_id(self) -> str:
        return self.profile.get("id", "")

    def _emit_apply(self) -> None:
        self.applyRequested.emit(self.profile_id)

    def _emit_edit(self) -> None:
        self.editRequested.emit(self.profile_id)

    def _emit_delete(self) -> None:
        self.deleteRequested.emit(self.profile_id)

    def set_focused(self, focused: bool) -> None:
        focused = bool(focused)
        if focused == self._focused:
            return
        self._focused = focused
        self.setProperty("focused", "true" if focused else "false")
        repolish(self)

    def set_state(self, badge_text: str, badge_kind: str, apply_text: str = "Apply") -> None:
        if badge_kind in ("active", "pending"):
            kind = badge_kind
        elif badge_kind == "error":
            kind = "error"
        else:
            kind = "muted"
        text = badge_text
        self.badge.set_badge(text, kind)
        self.badge.setVisible(bool(badge_text))
        self.apply_button.setText(apply_text)
        primary = badge_kind == "active"
        self.apply_button.setProperty("kind", "primary" if primary else "secondary")
        self.apply_button.setIcon(glyph_icon("\u2715", on_accent=primary))
        repolish(self.apply_button)
        self.setProperty("active", "true" if primary else "false")
        if primary:
            if self.graphicsEffect() is None:
                effect = QGraphicsDropShadowEffect(self)
                effect.setBlurRadius(42)
                effect.setColor(QColor(0, 212, 255, 110))
                effect.setOffset(0, 0)
                self.setGraphicsEffect(effect)
        elif self.graphicsEffect() is not None:
            self.setGraphicsEffect(None)
        repolish(self)

        if badge_kind == "active":
            self.note_dot.setProperty("kind", "ok")
            self.note.setText(
                "Applied and active \u2022 Optimal stability" + _disk_swap_note(self.profile)
            )
        elif badge_kind == "pending":
            self.note_dot.setProperty("kind", "warn")
            self.note.setText(
                "Pending restart \u2022 Apply again after reboot" + _disk_swap_note(self.profile)
            )
        else:
            self.note_dot.setProperty("kind", "info")
            self.note.setText(_default_note(self.profile) + _disk_swap_note(self.profile))
        repolish(self.note_dot)

    def set_runtime(self, status: dict) -> None:
        """Fill in runtime-dependent hints such as the real zram size."""

        zram = self.profile.get("zram") or {}
        mem_total = status.get("mem_total_bytes")
        if zram.get("mode", "ram") == "ram" and mem_total:
            self.chips["zram"].set_value(
                "100% RAM", "(%d GiB)" % round(mem_total / (1024 ** 3))
            )


class HintBar(QFrame):
    """Bottom bar listing the controller shortcuts."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("hintBar")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 10, 20, 10)
        layout.setSpacing(8)

        for glyph, kind, text in (
            ("\u2715", "cross", "Select"),
            ("\u25cb", "circle", "Back"),
            ("\u25b3", "triangle", "New profile"),
        ):
            badge = label(glyph, "")
            badge.setObjectName("glyph")
            badge.setProperty("kind", kind)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(badge)
            hint = label(text, "muted")
            hint.setObjectName("hintText")
            layout.addWidget(hint)
            layout.addSpacing(12)

        layout.addWidget(KeyCap("L1/R1"))
        hint = label("Page Tab", "muted")
        hint.setObjectName("hintText")
        layout.addWidget(hint)
        layout.addSpacing(12)

        layout.addStretch(1)
        self.connection_dot = QLabel("")
        self.connection_dot.setObjectName("dot")
        self.connection_dot.setProperty("kind", "info")
        layout.addWidget(self.connection_dot)
        self.connection = QLabel("DualSense not connected")
        self.connection.setObjectName("hintText")
        layout.addWidget(self.connection)

    def set_visible(self, visible: bool) -> None:
        self.setVisible(visible)

    def set_connection(self, text: str) -> None:
        self.connection.setText(text)
        connected = "not connected" not in text.lower()
        self.connection_dot.setProperty("kind", "ok" if connected else "info")
        repolish(self.connection_dot)

    def set_battery(self, percent: Optional[int]) -> None:
        base = self.connection.text().split(" \u2022 ")[0]
        if percent is None:
            self.connection.setText(base)
            return
        self.connection.setText("%s \u2022 %d%%" % (base, percent))


def focusable_widgets(widget: QWidget) -> List[QWidget]:
    """All visible, enabled widgets that can take keyboard focus."""

    result: List[QWidget] = []
    for child in widget.findChildren(QWidget):
        if not isinstance(child, FOCUSABLE_TYPES):
            continue
        if not child.isVisible() or not child.isEnabled():
            continue
        if child.parent() and not child.parent().isVisible():
            continue
        result.append(child)
    return result


def group_focusables(widget: QWidget) -> List[List[QWidget]]:
    """Split the focusable widgets of *widget* into per-row groups."""

    groups: List[List[QWidget]] = []
    for child in widget.findChildren(QWidget):
        if not isinstance(child, FOCUSABLE_TYPES):
            continue
        if not child.isVisible() or not child.isEnabled():
            continue
        layout = child.parentWidget().layout() if child.parentWidget() else None
        row: List[QWidget] = []
        if layout is not None:
            for index in range(layout.count()):
                item = layout.itemAt(index)
                if item.widget() is child:
                    row = [
                        entry.widget()
                        for entry in (layout.itemAt(i) for i in range(layout.count()))
                        if entry.widget() is not None
                    ]
                    break
        if not row:
            row = [child]
        groups.append([w for w in row if isinstance(w, FOCUSABLE_TYPES) and w.isVisible() and w.isEnabled()])
    return [group for group in groups if group]
