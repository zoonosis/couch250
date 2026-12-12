"""Runtime settings stored in ``~/.config/couch250/settings.json``."""

from __future__ import annotations

import json
import os
import tempfile
from typing import Any, Dict

CONFIG_DIR = os.path.join(
    os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config"),
    "couch250",
)
SETTINGS_PATH = os.path.join(CONFIG_DIR, "settings.json")

DEFAULTS: Dict[str, Any] = {
    "fullscreen": False,
    "hints": True,
    "auto_refresh": True,
    "appearance": "system",
    "games_dir": os.path.join(os.path.expanduser("~"), "Games", "PS5"),
    "launch_order": [],
    "launch_hidden": [],
    "epic_appimage": "",
}

# Launchers added after a settings file was written are inserted next to the
# launcher they belong with, so an old saved order does not bury them.
LAUNCH_ORDER_INSERTIONS = {"epic": "heroic"}


def _migrate_launch_order(order: Any) -> Any:
    if not isinstance(order, list) or not order:
        return order
    migrated = list(order)
    for item_id, after_id in LAUNCH_ORDER_INSERTIONS.items():
        if item_id in migrated:
            continue
        position = migrated.index(after_id) + 1 if after_id in migrated else len(migrated)
        migrated.insert(position, item_id)
    return migrated


class Settings:
    """Tiny JSON backed settings store."""

    def __init__(self, path: str = SETTINGS_PATH) -> None:
        self.path = path
        self.data: Dict[str, Any] = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            self.data = dict(DEFAULTS)
            return
        if not isinstance(data, dict):
            self.data = dict(DEFAULTS)
            return
        merged = dict(DEFAULTS)
        for key in DEFAULTS:
            if key in data and type(data[key]) is type(DEFAULTS[key]):
                merged[key] = data[key]
        merged["launch_order"] = _migrate_launch_order(merged["launch_order"])
        self.data = merged

    def save(self) -> None:
        directory = os.path.dirname(self.path) or "."
        temp_path = ""
        try:
            os.makedirs(directory, exist_ok=True)
            handle = tempfile.NamedTemporaryFile(
                "w", dir=directory, encoding="utf-8", delete=False
            )
            temp_path = handle.name
            with handle:
                json.dump(self.data, handle, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, self.path)
        except (OSError, TypeError, ValueError):
            if temp_path:
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value
        self.save()
