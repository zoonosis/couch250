"""Per-game settings for the Kyty PS5 gaming session.

The app keeps its own profile per title and writes it into Kyty's per-title
configuration files when a session starts. Env lines the app does not manage
are preserved, so hand-added title-specific switches survive.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

TITLE_ID_RE = re.compile(r"[A-Z0-9]{9}")
ENV_LINE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")
RESOLUTION_RE = re.compile(r"^\d{3,4}x\d{3,4}$")

BLOCK_BEGIN = "# BEGIN couch250 managed"
BLOCK_END = "# END couch250 managed"

MANAGED_ENV_KEYS = (
    "KYTY_UPSCALER",
    "KYTY_UPSCALE_PRESET",
    "KYTY_UPSCALE_OUTPUT",
    "KYTY_FRAMEGEN",
    "KYTY_DUALSENSE_BT_HAPTICS",
    "KYTYPS5_DS_SPEAKER",
    "KYTYPS5_DS_HAPTICS",
    "BC250_GAMESCOPE_RENDER",
    "BC250_GAMESCOPE_OUTPUT",
)

PRESENT_MODES = ("Fifo", "Immediate")
AUDIO_CHANNELS = ("2", "6", "8", "auto")
MAX_BACKUPS = 10
PROFILE_VERSION = 1


@dataclass
class GameSettings:
    """Everything couch250 manages for one PS5 title."""

    upscaler: str = ""
    upscale_preset: str = ""
    upscale_output: str = ""
    framegen: str = ""
    gamescope_render: str = ""
    gamescope_output: str = ""
    present_mode: str = ""
    vblank: str = ""
    audio_channels: str = ""
    bt_haptics: str = ""
    ds_speaker: str = ""
    ds_haptics: str = ""
    extra_env: List[str] = field(default_factory=list)

    TEXT_FIELDS = (
        "upscaler",
        "upscale_preset",
        "upscale_output",
        "framegen",
        "gamescope_render",
        "gamescope_output",
        "present_mode",
        "vblank",
        "audio_channels",
        "bt_haptics",
        "ds_speaker",
        "ds_haptics",
    )

    def env_values(self) -> Dict[str, str]:
        values = {
            "KYTY_UPSCALER": self.upscaler,
            "KYTY_UPSCALE_PRESET": self.upscale_preset,
            "KYTY_UPSCALE_OUTPUT": self.upscale_output,
            "KYTY_FRAMEGEN": self.framegen,
            "KYTY_DUALSENSE_BT_HAPTICS": self.bt_haptics,
            "KYTYPS5_DS_SPEAKER": self.ds_speaker,
            "KYTYPS5_DS_HAPTICS": self.ds_haptics,
            "BC250_GAMESCOPE_RENDER": self.gamescope_render,
            "BC250_GAMESCOPE_OUTPUT": self.gamescope_output,
        }
        return {key: value for key, value in values.items() if value}

    def validate(self) -> List[str]:
        errors: List[str] = []
        if self.present_mode and self.present_mode not in PRESENT_MODES:
            errors.append("unknown present mode %r" % self.present_mode)
        if self.vblank:
            try:
                hz = int(self.vblank)
            except ValueError:
                errors.append("vblank must be a number")
            else:
                if not 30 <= hz <= 360:
                    errors.append("vblank must be between 30 and 360")
        if self.audio_channels and self.audio_channels not in AUDIO_CHANNELS:
            errors.append("unknown audio channel count %r" % self.audio_channels)
        if self.bt_haptics and self.bt_haptics not in ("0", "1"):
            errors.append("BT haptics must be 0 or 1")
        for name in ("gamescope_render", "gamescope_output"):
            value = getattr(self, name)
            if value and not RESOLUTION_RE.match(value):
                errors.append("%s must look like 1280x720" % name)
        for name in ("ds_speaker", "ds_haptics"):
            value = getattr(self, name)
            if not value or value == "off":
                continue
            try:
                level = int(value)
            except ValueError:
                errors.append("%s must be a number or 'off'" % name)
            else:
                if not 0 <= level <= 100:
                    errors.append("%s must be between 0 and 100" % name)
        for line in self.extra_env:
            if not ENV_LINE_RE.match(line):
                errors.append("invalid env line %r" % line)
                continue
            if line.split("=", 1)[0] in MANAGED_ENV_KEYS:
                errors.append(
                    "%s is managed by the form; remove it from extra env"
                    % line.split("=", 1)[0]
                )
        return errors

    def to_dict(self) -> Dict[str, object]:
        payload: Dict[str, object] = {
            name: getattr(self, name) for name in self.TEXT_FIELDS
        }
        payload["extra_env"] = list(self.extra_env)
        return payload

    @classmethod
    def from_dict(cls, data: Dict[str, object]) -> "GameSettings":
        settings = cls()
        for name in cls.TEXT_FIELDS:
            value = data.get(name)
            if isinstance(value, str):
                setattr(settings, name, value)
        extra = data.get("extra_env")
        if isinstance(extra, list):
            settings.extra_env = [line for line in extra if isinstance(line, str)]
        return settings


# ----------------------------------------------------------------------
# Paths (computed at call time so tests can point XDG_CONFIG_HOME anywhere)
# ----------------------------------------------------------------------


def config_home() -> str:
    return os.environ.get("XDG_CONFIG_HOME") or os.path.join(
        os.path.expanduser("~"), ".config"
    )


def kyty_config_dir() -> str:
    return os.path.join(config_home(), "KytyPS5-Native")


def profile_dir() -> str:
    return os.path.join(config_home(), "couch250", "kyty-games")


def backup_root() -> str:
    return os.path.join(config_home(), "couch250", "kyty-backups")


def profile_path(title_id: str) -> str:
    return os.path.join(profile_dir(), title_id + ".json")


def env_path(title_id: str) -> str:
    return os.path.join(kyty_config_dir(), "env", title_id)


def present_mode_path(title_id: str) -> str:
    return os.path.join(kyty_config_dir(), "present-mode", title_id)


def vblank_path(title_id: str) -> str:
    return os.path.join(kyty_config_dir(), "vblank", title_id)


def audio_path(title_id: str) -> str:
    return os.path.join(kyty_config_dir(), "audio", title_id)


# ----------------------------------------------------------------------
# Small file helpers
# ----------------------------------------------------------------------


def _read_text(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        return None


def _write_text(path: str, text: str) -> None:
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=directory or ".", prefix=".kyty-games-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
        temp = ""
    finally:
        if temp and os.path.exists(temp):
            os.unlink(temp)


def _first_line(path: str) -> str:
    text = _read_text(path)
    if not text:
        return ""
    return text.splitlines()[0].strip() if text.splitlines() else ""


# ----------------------------------------------------------------------
# App-owned profiles
# ----------------------------------------------------------------------


def load(title_id: str) -> Optional[GameSettings]:
    text = _read_text(profile_path(title_id))
    if text is None:
        return None
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    return GameSettings.from_dict(data)


def save(title_id: str, settings: GameSettings) -> None:
    payload = settings.to_dict()
    payload["title_id"] = title_id
    payload["version"] = PROFILE_VERSION
    _write_text(profile_path(title_id), json.dumps(payload, indent=2, sort_keys=True) + "\n")


def read_current(title_id: str) -> GameSettings:
    """The settings as they currently are in Kyty's files."""

    settings = GameSettings()
    env_values: Dict[str, str] = {}
    extra: List[str] = []
    text = _read_text(env_path(title_id)) or ""
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key in MANAGED_ENV_KEYS:
            env_values[key] = value
        else:
            extra.append("%s=%s" % (key, value))
    settings.upscaler = env_values.get("KYTY_UPSCALER", "")
    settings.upscale_preset = env_values.get("KYTY_UPSCALE_PRESET", "")
    settings.upscale_output = env_values.get("KYTY_UPSCALE_OUTPUT", "")
    settings.framegen = env_values.get("KYTY_FRAMEGEN", "")
    settings.bt_haptics = env_values.get("KYTY_DUALSENSE_BT_HAPTICS", "")
    settings.ds_speaker = env_values.get("KYTYPS5_DS_SPEAKER", "")
    settings.ds_haptics = env_values.get("KYTYPS5_DS_HAPTICS", "")
    settings.gamescope_render = env_values.get("BC250_GAMESCOPE_RENDER", "")
    settings.gamescope_output = env_values.get("BC250_GAMESCOPE_OUTPUT", "")
    present = _first_line(present_mode_path(title_id))
    settings.present_mode = "" if present == "Mailbox" else present
    settings.vblank = _first_line(vblank_path(title_id))
    settings.audio_channels = _first_line(audio_path(title_id))
    settings.extra_env = extra
    return settings


# ----------------------------------------------------------------------
# Materializing a profile into Kyty's files
# ----------------------------------------------------------------------


def merge_env(current: str, settings: GameSettings) -> str:
    managed = settings.env_values()
    extra_keys = {
        line.split("=", 1)[0].strip()
        for line in settings.extra_env
        if "=" in line
    }
    kept: List[str] = []
    in_block = False
    for line in current.splitlines():
        stripped = line.strip()
        if stripped == BLOCK_BEGIN:
            in_block = True
            continue
        if stripped == BLOCK_END:
            in_block = False
            continue
        if in_block:
            continue
        key = stripped.split("=", 1)[0].strip() if "=" in stripped else ""
        if key in MANAGED_ENV_KEYS and not stripped.startswith("#"):
            continue
        if key in extra_keys and not stripped.startswith("#"):
            continue
        kept.append(line)
    block: List[str] = []
    for key in MANAGED_ENV_KEYS:
        if key in managed:
            block.append("%s=%s" % (key, managed[key]))
    block.extend(settings.extra_env)
    while kept and not kept[-1].strip():
        kept.pop()
    if block:
        if kept:
            kept.append("")
        kept.append(BLOCK_BEGIN)
        kept.extend(block)
        kept.append(BLOCK_END)
    text = "\n".join(kept)
    return text + "\n" if text else ""


def _planned_files(title_id: str, settings: GameSettings) -> Dict[str, Optional[str]]:
    targets: Dict[str, Optional[str]] = {}
    current_env = _read_text(env_path(title_id)) or ""
    targets[env_path(title_id)] = merge_env(current_env, settings)
    targets[present_mode_path(title_id)] = (
        settings.present_mode + "\n" if settings.present_mode else None
    )
    targets[vblank_path(title_id)] = settings.vblank + "\n" if settings.vblank else None
    targets[audio_path(title_id)] = (
        settings.audio_channels + "\n" if settings.audio_channels else None
    )
    return targets


def _prune_backups() -> None:
    root = backup_root()
    try:
        entries = sorted(
            (os.path.join(root, name) for name in os.listdir(root)),
            key=os.path.getmtime,
            reverse=True,
        )
    except OSError:
        return
    for old in entries[MAX_BACKUPS:]:
        shutil.rmtree(old, ignore_errors=True)


def _backup(title_id: str, paths: List[str]) -> Optional[str]:
    if not paths:
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = os.path.join(backup_root(), "%s-%s" % (title_id, stamp))
    suffix = 1
    while os.path.exists(target):
        target = os.path.join(backup_root(), "%s-%s-%d" % (title_id, stamp, suffix))
        suffix += 1
    os.makedirs(target)
    for path in paths:
        name = "%s-%s" % (os.path.basename(os.path.dirname(path)), os.path.basename(path))
        try:
            shutil.copy2(path, os.path.join(target, name))
        except OSError:
            continue
    _prune_backups()
    return target


def materialize(title_id: str) -> Optional[str]:
    """Write the saved profile into Kyty's files.

    Does nothing (returns None) when the app has no profile for the title.
    Returns the backup directory when files had to change.
    """

    settings = load(title_id)
    if settings is None:
        return None
    errors = settings.validate()
    if errors:
        raise ValueError("; ".join(errors))
    changed: Dict[str, Optional[str]] = {}
    for path, content in _planned_files(title_id, settings).items():
        current = _read_text(path)
        if content is None:
            if current is not None:
                changed[path] = None
        elif current != content:
            changed[path] = content
    backup = _backup(title_id, [path for path in changed if os.path.exists(path)])
    for path, content in changed.items():
        if content is None:
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
        else:
            _write_text(path, content)
    return backup
