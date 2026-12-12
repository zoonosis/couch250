"""Controller friendly custom profile editor.

No free text input: every value is picked from a list or a stepper so the
whole flow works with a gamepad.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import libpath  # noqa: F401  (puts the common package on sys.path)

from common import profiles as profiles_mod

from .components import label
from .widgets import button

UMA_CHOICES = list(profiles_mod.UMA_CHOICES)
DISABLED_UMA = 2048
TTM_GIB_CHOICES = [0] + list(range(1, 15))


class ProfileEditorDialog(QDialog):
    """Creates or edits a custom memory profile."""

    saveRequested = pyqtSignal(str)

    def __init__(
        self,
        source: Optional[Dict[str, Any]] = None,
        existing_ids: Optional[List[str]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Custom profile")
        self.setMinimumWidth(520)
        self.source = source or {}
        self.existing_ids = list(existing_ids or [])
        self.result_profile: Optional[profiles_mod.Profile] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)
        title = label("Custom profile", "pageTitle")
        layout.addWidget(title)
        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self._creating = not bool(self.source.get("id"))
        self.id_box = QLineEdit(self.source.get("id", ""))
        self.id_box.setPlaceholderText("custom-1")
        if not self._creating:
            self.id_box.setReadOnly(True)
        form.addRow("Id", self.id_box)

        self.label_box = QLineEdit(self.source.get("label", ""))
        self.label_box.setPlaceholderText("Custom profile")
        form.addRow("Name", self.label_box)
        self.description_box = QLineEdit(self.source.get("description", ""))
        form.addRow("Description", self.description_box)

        self.uma_box = QComboBox()
        for value in UMA_CHOICES:
            self.uma_box.addItem("%d MB" % value, value)
        self.uma_box.addItem("%d MB (does not boot)" % DISABLED_UMA, DISABLED_UMA)
        current_uma = int(self.source.get("uma_mb", 8192))
        index = self.uma_box.findData(current_uma)
        self.uma_box.setCurrentIndex(index if index >= 0 else 0)
        form.addRow("UMA carve-out", self.uma_box)

        self.ttm_box = QComboBox()
        self.ttm_box.addItem("Default (kernel decides)", 0)
        for gib in TTM_GIB_CHOICES[1:]:
            self.ttm_box.addItem("%d GiB" % gib, gib)
        current_pages = int((self.source.get("kernel_params") or {}).get("ttm.pages_limit", 0))
        current_gib = current_pages // 262144 if current_pages else 0
        index = self.ttm_box.findData(current_gib)
        self.ttm_box.setCurrentIndex(index if index >= 0 else 0)
        form.addRow("TTM GTT window", self.ttm_box)

        self.zram_mode_box = QComboBox()
        self.zram_mode_box.addItem("Size of RAM", "ram")
        self.zram_mode_box.addItem("Disabled (no zram)", "none")
        self.zram_mode_box.addItem("Percent of RAM", "percent")
        self.zram_mode_box.addItem("Fixed size", "fixed")
        zram = self.source.get("zram") or {"mode": "ram"}
        mode = zram.get("mode", "ram")
        mode_index = self.zram_mode_box.findData(mode)
        self.zram_mode_box.setCurrentIndex(mode_index if mode_index >= 0 else 0)
        form.addRow("Compressed memory", self.zram_mode_box)

        self.zram_percent_box = QSpinBox()
        self.zram_percent_box.setRange(1, 100)
        self.zram_percent_box.setValue(int(zram.get("percent", 75)))
        self.zram_percent_box.setSuffix(" %")
        form.addRow("Percent of RAM", self.zram_percent_box)

        self.zram_fixed_box = QSpinBox()
        self.zram_fixed_box.setRange(64, 65536)
        self.zram_fixed_box.setValue(int(zram.get("mb", 4096)))
        self.zram_fixed_box.setSuffix(" MiB")
        form.addRow("Fixed size", self.zram_fixed_box)

        zswap = self.source.get("zswap") or {}
        self.zswap_enabled_box = QCheckBox("Compress swap pages with zswap")
        self.zswap_enabled_box.setChecked(bool(zswap.get("enabled")))
        form.addRow("zswap", self.zswap_enabled_box)

        self.zswap_compressor_box = QComboBox()
        for name in profiles_mod.ZSWAP_COMPRESSORS:
            self.zswap_compressor_box.addItem(name, name)
        current_compressor = zswap.get("compressor", "zstd")
        compressor_index = self.zswap_compressor_box.findData(current_compressor)
        self.zswap_compressor_box.setCurrentIndex(
            compressor_index if compressor_index >= 0 else 0
        )
        form.addRow("zswap compressor", self.zswap_compressor_box)

        self.zswap_pool_box = QSpinBox()
        self.zswap_pool_box.setRange(1, 100)
        self.zswap_pool_box.setValue(int(zswap.get("max_pool_percent", 25)))
        self.zswap_pool_box.setSuffix(" %")
        form.addRow("zswap max pool", self.zswap_pool_box)

        self.zswap_shrinker_box = QCheckBox("Enable zswap shrinker")
        self.zswap_shrinker_box.setChecked(bool(zswap.get("shrinker_enabled", 1)))
        form.addRow("zswap shrinker", self.zswap_shrinker_box)

        disk_swap = self.source.get("disk_swap") or {}
        self.disk_swap_enabled_box = QCheckBox("Create and use a disk swapfile")
        self.disk_swap_enabled_box.setChecked(bool(disk_swap.get("enabled")))
        form.addRow("Disk swapfile", self.disk_swap_enabled_box)

        self.disk_swap_size_box = QSpinBox()
        self.disk_swap_size_box.setRange(
            profiles_mod.DISK_SWAP_SIZE_MIN_MB, profiles_mod.DISK_SWAP_SIZE_MAX_MB
        )
        self.disk_swap_size_box.setValue(
            int(disk_swap.get("size_mb", profiles_mod.DEFAULT_DISK_SWAP_SIZE_MB))
        )
        self.disk_swap_size_box.setSuffix(" MiB")
        form.addRow("Swapfile size", self.disk_swap_size_box)

        self.swappiness_box = QSpinBox()
        self.swappiness_box.setRange(0, 200)
        self.swappiness_box.setValue(int(self.source.get("swappiness", 150)))
        form.addRow("vm.swappiness", self.swappiness_box)

        self.compaction_box = QSpinBox()
        self.compaction_box.setRange(0, 100)
        self.compaction_box.setValue(int(self.source.get("compaction_proactiveness", 0)))
        form.addRow("vm.compaction_proactiveness", self.compaction_box)

        self.watermark_box = QSpinBox()
        self.watermark_box.setRange(0, 3000)
        self.watermark_box.setValue(int(self.source.get("watermark_scale_factor", 10)))
        form.addRow("vm.watermark_scale_factor", self.watermark_box)

        layout.addLayout(form)

        self.summary = label("", "muted")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)

        buttons = QHBoxLayout()
        self.save_button = button("Save profile", "primary", "document-save")
        self.save_button.clicked.connect(self._save)
        buttons.addWidget(self.save_button)
        self.cancel_button = button("Cancel", "ghost")
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.zram_mode_box.currentIndexChanged.connect(self._sync_zram_fields)
        self.zram_mode_box.currentIndexChanged.connect(self._update_summary)
        self.zswap_enabled_box.toggled.connect(self._sync_zswap_fields)
        self.zswap_enabled_box.toggled.connect(self._update_summary)
        self.zswap_compressor_box.currentIndexChanged.connect(self._update_summary)
        self.zswap_pool_box.valueChanged.connect(self._update_summary)
        self.zswap_shrinker_box.toggled.connect(self._update_summary)
        self.disk_swap_enabled_box.toggled.connect(self._sync_disk_swap_fields)
        self.disk_swap_enabled_box.toggled.connect(self._update_summary)
        self.disk_swap_size_box.valueChanged.connect(self._update_summary)
        self.uma_box.currentIndexChanged.connect(self._update_summary)
        self.ttm_box.currentIndexChanged.connect(self._update_summary)
        self.id_box.textChanged.connect(self._update_summary)
        self.label_box.textChanged.connect(self._update_summary)
        self.description_box.textChanged.connect(self._update_summary)
        for box in (
            self.zram_percent_box,
            self.zram_fixed_box,
            self.swappiness_box,
            self.compaction_box,
            self.watermark_box,
        ):
            box.valueChanged.connect(self._update_summary)
        if not self.source.get("id"):
            next_id = self._next_id()
            self.id_box.setText(next_id)
            if not self.source.get("label"):
                self.label_box.setText("Custom %s" % next_id.rsplit("-", 1)[-1])
        self._sync_zram_fields()
        self._sync_zswap_fields()
        self._sync_disk_swap_fields()
        self._update_summary()

    def _sync_zram_fields(self) -> None:
        mode = self.zram_mode_box.currentData()
        self.zram_percent_box.setEnabled(mode == "percent")
        self.zram_fixed_box.setEnabled(mode == "fixed")

    def _sync_zswap_fields(self) -> None:
        enabled = self.zswap_enabled_box.isChecked()
        self.zswap_compressor_box.setEnabled(enabled)
        self.zswap_pool_box.setEnabled(enabled)
        self.zswap_shrinker_box.setEnabled(enabled)

    def _sync_disk_swap_fields(self) -> None:
        self.disk_swap_size_box.setEnabled(self.disk_swap_enabled_box.isChecked())

    def _next_id(self) -> str:
        index = 1
        while "custom-%d" % index in self.existing_ids:
            index += 1
        return "custom-%d" % index

    def _collect(self) -> Dict[str, Any]:
        profile_id = self.id_box.text().strip() or self._next_id()
        mode = self.zram_mode_box.currentData()
        if mode in ("ram", "none"):
            zram: Dict[str, Any] = {"mode": mode}
        elif mode == "percent":
            zram = {
                "mode": "percent",
                "percent": int(self.zram_percent_box.value()),
                "cap_mb": 16384,
            }
        else:
            zram = {"mode": "fixed", "mb": int(self.zram_fixed_box.value())}

        zswap: Dict[str, Any] = {}
        if self.zswap_enabled_box.isChecked():
            zswap = {
                "enabled": 1,
                "compressor": self.zswap_compressor_box.currentData(),
                "max_pool_percent": int(self.zswap_pool_box.value()),
                "shrinker_enabled": 1 if self.zswap_shrinker_box.isChecked() else 0,
            }

        disk_swap: Dict[str, Any] = {}
        if self.disk_swap_enabled_box.isChecked():
            disk_swap = {
                "enabled": True,
                "size_mb": int(self.disk_swap_size_box.value()),
            }

        kernel_params: Dict[str, int] = {}
        gib = int(self.ttm_box.currentData() or 0)
        if gib:
            pages = gib * 262144
            kernel_params["ttm.pages_limit"] = pages
            kernel_params["ttm.page_pool_size"] = pages
        for key, value in (self.source.get("kernel_params") or {}).items():
            if key.startswith("amdgpu."):
                kernel_params[key] = int(value)

        return {
            "id": profile_id,
            "label": self.label_box.text().strip() or profile_id,
            "description": self.description_box.text().strip(),
            "uma_mb": int(self.uma_box.currentData()),
            "kernel_params": kernel_params,
            "zram": zram,
            "zswap": zswap,
            "disk_swap": disk_swap,
            "swappiness": int(self.swappiness_box.value()),
            "compaction_proactiveness": int(self.compaction_box.value()),
            "watermark_scale_factor": int(self.watermark_box.value()),
        }

    def _id_problem(self, profile: profiles_mod.Profile) -> Optional[str]:
        if not self._creating:
            return None
        if profile.id in profiles_mod.BUILTIN_IDS:
            return "'%s' is a reserved built-in profile id" % profile.id
        if profile.id in self.existing_ids:
            return "a profile with id '%s' already exists" % profile.id
        return None

    def _update_summary(self) -> None:
        try:
            profile = profiles_mod.validate_profile(self._collect())
        except profiles_mod.ProfileError as exc:
            self.summary.setText("Not valid yet: %s" % exc)
            self.save_button.setEnabled(False)
            return
        problem = self._id_problem(profile)
        if problem is not None:
            self.summary.setText("Not valid: %s" % problem)
            self.save_button.setEnabled(False)
            return
        self.save_button.setEnabled(True)
        self.summary.setText(profile.summary())

    def _save(self) -> None:
        try:
            profile = profiles_mod.validate_profile(self._collect())
        except profiles_mod.ProfileError as exc:
            self.summary.setText("Not valid: %s" % exc)
            self.save_button.setEnabled(False)
            return
        problem = self._id_problem(profile)
        if problem is not None:
            self.summary.setText("Not valid: %s" % problem)
            self.save_button.setEnabled(False)
            return
        self.result_profile = profile
        self.saveRequested.emit(profiles_mod.profile_to_toml(profile))
        self.accept()

    def focus_groups(self) -> List[List[QWidget]]:
        return [
            [self.id_box],
            [self.label_box],
            [self.description_box],
            [self.uma_box],
            [self.ttm_box],
            [self.zram_mode_box],
            [self.zram_percent_box, self.zram_fixed_box],
            [self.zswap_enabled_box, self.zswap_compressor_box],
            [self.zswap_pool_box, self.zswap_shrinker_box],
            [self.disk_swap_enabled_box, self.disk_swap_size_box],
            [self.swappiness_box],
            [self.compaction_box],
            [self.watermark_box],
            [self.save_button, self.cancel_button],
        ]
