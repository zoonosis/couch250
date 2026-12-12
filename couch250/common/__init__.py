"""Shared, stdlib-only helpers for couch250."""

import os
import shutil

__all__ = ["profiles", "status", "toml_write", "user_config_dir", "migrate_user_config"]


def user_config_dir() -> str:
    """The per-user configuration directory of the application."""

    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(
        os.path.expanduser("~"), ".config"
    )
    return os.path.join(base, "couch250")


def migrate_user_config() -> None:
    """rename-migration: move the pre-rename user config directory once.

    The old application stored settings, Kyty game data and the DualSense chord
    files under ``~/.config/bc250-memory``. Move that directory to
    ``~/.config/couch250`` so nothing is lost. Safe to call on every start.
    """

    new = user_config_dir()
    old = os.path.join(os.path.dirname(new), "bc250-memory")
    if not os.path.isdir(old) or os.path.isdir(new):
        return
    try:
        os.rename(old, new)
    except OSError:
        shutil.copytree(old, new, dirs_exist_ok=True)
        shutil.rmtree(old, ignore_errors=True)
