"""Status page: plain language summary plus a raw details view."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .components import PageHeader, SectionCard
from .widgets import button


def _mib(value: Optional[int]) -> str:
    if value is None:
        return "unknown"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "unknown"
    return "%.2f GiB" % (number / float(1024 ** 3))


def _text(value: Any) -> str:
    return "unknown" if value is None else str(value)


class StatusPage(QWidget):
    """Shows the live memory configuration."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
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
            "Status",
            "What the running system reports right now. Refreshes automatically while this page is open.",
        )
        layout.addWidget(self.header)

        self.cards = {
            "state": SectionCard("Memory layout"),
            "video": SectionCard("Video memory"),
            "compressed": SectionCard("Compressed memory"),
            "tuning": SectionCard("Memory tuning"),
            "system": SectionCard("System"),
        }
        self.rows: Dict[str, QLabel] = {}
        self.cards["state"].add_row("profile", "Active profile", "none")
        self.cards["state"].add_row("pending", "Pending profile", "none")
        self.cards["state"].add_row("state", "State", "inactive", mono=False)
        self.cards["state"].add_row("reboot", "Restart needed", "no", mono=False)
        self.cards["video"].add_row("uma", "UMA carve-out", "unknown")
        self.cards["video"].add_row("vram", "Video memory", "unknown")
        self.cards["video"].add_row("gtt", "GTT (shared)", "unknown")
        self.cards["video"].add_row("pages_limit", "TTM pages_limit", "unknown")
        self.cards["video"].add_row("page_pool", "TTM page_pool_size", "unknown")
        self.cards["compressed"].add_row("zram", "zram", "unknown", mono=False)
        self.cards["compressed"].add_row("zswap", "zswap", "unknown", mono=False)
        self.cards["compressed"].add_row("disk_swap", "disk swap", "unknown", mono=False)
        self.cards["tuning"].add_row("swappiness", "vm.swappiness", "unknown")
        self.cards["tuning"].add_row("compaction", "vm.compaction_proactiveness", "unknown")
        self.cards["tuning"].add_row("watermark", "vm.watermark_scale_factor", "unknown")
        self.cards["system"].add_row("memcfg", "bc250memcfg", "not found")

        for card in self.cards.values():
            for key, widget in card.rows.items():
                self.rows[key] = widget
            layout.addWidget(card)

        details_row = QHBoxLayout()
        self.details_button = button("Show raw details", "ghost", "details")
        self.details_button.setCheckable(True)
        self.details_button.toggled.connect(self._toggle_details)
        details_row.addWidget(self.details_button)
        details_row.addStretch(1)
        layout.addLayout(details_row)

        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setVisible(False)
        self.details.setMinimumHeight(240)
        layout.addWidget(self.details)

        layout.addStretch(1)
        self.scroll.setWidget(container)

        self.status: Dict[str, Any] = {}

    def _toggle_details(self, checked: bool) -> None:
        self.details.setVisible(checked)
        self.details_button.setText("Hide raw details" if checked else "Show raw details")
        if checked:
            self.details.setPlainText(json.dumps(self.status, indent=2, sort_keys=True))

    def set_status(self, status: Dict[str, Any]) -> None:
        self.status = status
        uma_mb = status.get("uma_mb")
        values = [
            ("profile", status.get("profile") or "none"),
            ("pending", status.get("pending_profile") or "none"),
            (
                "state",
                "active" if status.get("active") else ("partially applied" if status.get("mixed") else "inactive"),
            ),
            ("reboot", "yes" if status.get("reboot_required") else "no"),
            ("uma", ("%s MB" % uma_mb) if uma_mb is not None else "unknown"),
            ("vram", _mib(status.get("vram_bytes"))),
            ("gtt", _mib(status.get("gtt_bytes"))),
            ("pages_limit", _text(status.get("ttm_pages_limit"))),
            ("page_pool", _text(status.get("ttm_page_pool_size"))),
            (
                "zram",
                (
                    "%s, active" % _mib(status.get("zram_bytes"))
                    if status.get("zram_active")
                    else "not active"
                ),
            ),
            (
                "zswap",
                (
                    "%s, %s%% pool"
                    % (status.get("zswap_compressor"), status.get("zswap_max_pool_percent"))
                    if status.get("zswap_enabled")
                    else "not active"
                ),
            ),
            (
                "disk_swap",
                _mib(status.get("disk_swap_bytes"))
                if status.get("disk_swap_bytes")
                else "not in use",
            ),
            ("swappiness", _text(status.get("swappiness"))),
            ("compaction", _text(status.get("compaction_proactiveness"))),
            ("watermark", _text(status.get("watermark_scale_factor"))),
            ("memcfg", status.get("bc250memcfg_path") or "not found"),
        ]
        for key, value in values:
            widget = self.rows.get(key)
            if widget is not None:
                widget.setText(str(value))
        if self.details.isVisible():
            self.details.setPlainText(json.dumps(self.status, indent=2, sort_keys=True))

    def focus_groups(self) -> List[List[QWidget]]:
        return [[self.details_button]]
