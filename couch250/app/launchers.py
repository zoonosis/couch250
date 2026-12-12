"""Launcher definitions and process actions for the Launch page."""

from __future__ import annotations

import fnmatch
import glob
import os
import shutil
import signal
import subprocess
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from . import libpath  # noqa: F401  (puts the common package on sys.path)
from common import status as status_mod  # noqa: E402


@dataclass(frozen=True)
class Launcher:
    id: str
    label: str
    description: str
    tag: str
    tag_kind: str
    open_candidates: Tuple[str, ...]
    open_args: Tuple[str, ...]
    close_argv: Tuple[str, ...]
    match_names: Tuple[str, ...]
    session_template: str = ""
    appimage_globs: Tuple[str, ...] = ()


LAUNCHERS: Tuple[Launcher, ...] = (
    Launcher(
        id="faugus",
        label="Faugus Launcher",
        description="Windows games through Proton/Wine.",
        tag="GAMING",
        tag_kind="gaming",
        open_candidates=("faugus-launcher",),
        open_args=(),
        close_argv=(),
        match_names=("faugus", "faugus-*", "faugus.*"),
    ),
    Launcher(
        id="steam",
        label="Steam Big Picture",
        description="Couch-friendly Steam mode.",
        tag="GAMING",
        tag_kind="gaming",
        open_candidates=("steam",),
        open_args=("-bigpicture",),
        close_argv=("steam", "-shutdown"),
        match_names=("steam",),
    ),
    Launcher(
        id="heroic",
        label="Heroic Games Launcher",
        description="Epic, GOG and Amazon games.",
        tag="GAMING",
        tag_kind="gaming",
        open_candidates=("heroic",),
        open_args=(),
        close_argv=(),
        match_names=("heroic", "heroic-*"),
    ),
    Launcher(
        id="epic",
        label="Epic Games Launcher",
        description="Official Epic Games launcher (AppImage).",
        tag="GAMING",
        tag_kind="gaming",
        open_candidates=(),
        open_args=(),
        close_argv=(),
        match_names=("EpicGamesLaunch*", "epicgameslaunch*"),
        appimage_globs=(
            "~/Applications/EpicGamesLauncher*.AppImage",
            "~/Desktop/EpicGamesLauncher*.AppImage",
            "~/Downloads/EpicGamesLauncher*.AppImage",
        ),
    ),
    Launcher(
        id="lichii",
        label="Lichii (Switch 2)",
        description="Experimental Switch 2 emulator.",
        tag="EMULATION",
        tag_kind="emulation",
        open_candidates=("lichii-bc250", "lichii"),
        open_args=(),
        close_argv=(),
        match_names=("lichii", "lichii-bc250", "lichii-cli"),
    ),
    Launcher(
        id="kyty",
        label="Kyty (PS5)",
        description="Native-GPU PS5 emulator in its own fullscreen session.",
        tag="EMULATION",
        tag_kind="emulation",
        open_candidates=("kytyps5-run",),
        open_args=(),
        close_argv=(),
        match_names=("kyty_emulator", "kytyps5-native", "kyty"),
        session_template="kyty-game@.service",
    ),
)

_BY_ID = {launcher.id: launcher for launcher in LAUNCHERS}

_CHILDREN: List[subprocess.Popen] = []

_APPIMAGE_OVERRIDES: Dict[str, str] = {}


def get_launcher(launcher_id: str) -> Optional[Launcher]:
    return _BY_ID.get(launcher_id)


def set_appimage_path(launcher_id: str, path: str) -> None:
    """Point an AppImage-backed launcher at an explicit file (empty = auto)."""

    if path:
        _APPIMAGE_OVERRIDES[launcher_id] = path
    else:
        _APPIMAGE_OVERRIDES.pop(launcher_id, None)


def _resolve_appimage(launcher: Launcher) -> Optional[str]:
    override = _APPIMAGE_OVERRIDES.get(launcher.id)
    if override:
        return override if os.path.isfile(override) else None
    matches: List[str] = []
    for pattern in launcher.appimage_globs:
        matches.extend(glob.glob(os.path.expanduser(pattern)))
    matches = [path for path in matches if os.path.isfile(path)]
    if not matches:
        return None
    return max(matches, key=lambda path: os.path.getmtime(path))


def appimage_path(launcher_id: str) -> Optional[str]:
    """Return the AppImage currently used by a launcher, if it has one."""

    launcher = get_launcher(launcher_id)
    if launcher is None or not launcher.appimage_globs:
        return None
    return _resolve_appimage(launcher)


def installed(launcher: Launcher) -> bool:
    if launcher.session_template:
        return (
            os.path.isfile("/usr/lib/systemd/system/" + launcher.session_template)
            and shutil.which("kytyps5-run") is not None
            and shutil.which("gamescope") is not None
        )
    if launcher.appimage_globs:
        appimage = _resolve_appimage(launcher)
        return appimage is not None and os.access(appimage, os.X_OK)
    return any(shutil.which(candidate) for candidate in launcher.open_candidates)


def _prune_children() -> None:
    for proc in list(_CHILDREN):
        if proc.poll() is not None:
            _CHILDREN.remove(proc)


def _spawn(argv: List[str], env: Optional[Dict[str, str]] = None) -> subprocess.Popen:
    proc = subprocess.Popen(
        argv,
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    _CHILDREN.append(proc)
    return proc


def _appimage_env() -> Optional[Dict[str, str]]:
    """Fall back to extraction when FUSE is not available for the AppImage."""

    if os.path.exists("/dev/fuse"):
        return None
    env = dict(os.environ)
    env["APPIMAGE_EXTRACT_AND_RUN"] = "1"
    return env


def running_ids() -> Set[str]:
    _prune_children()
    try:
        apps = status_mod.scan_running_apps()
    except OSError:
        return set()
    running: Set[str] = set()
    for launcher in LAUNCHERS:
        if launcher.session_template:
            continue
        for app in apps:
            name = str(app.get("name", ""))
            if any(fnmatch.fnmatch(name, pattern) for pattern in launcher.match_names):
                running.add(launcher.id)
                break
    return running


def launch(launcher_id: str) -> Tuple[bool, str]:
    launcher = get_launcher(launcher_id)
    if launcher is None:
        return False, "Unknown launcher: %s" % launcher_id
    if launcher.session_template:
        return False, "Managed by the Launch page"
    appimage = _resolve_appimage(launcher) if launcher.appimage_globs else None
    resolved = next(
        (candidate for candidate in launcher.open_candidates if shutil.which(candidate)),
        None,
    )
    if appimage is not None:
        resolved = appimage
    if resolved is None:
        return False, "%s is not installed" % launcher.label
    try:
        _spawn([resolved] + list(launcher.open_args), _appimage_env() if appimage else None)
    except OSError as exc:
        return False, str(exc)
    return True, "Starting %s..." % launcher.label


def close(launcher_id: str) -> Tuple[bool, str]:
    launcher = get_launcher(launcher_id)
    if launcher is None:
        return False, "Unknown launcher: %s" % launcher_id
    if launcher.session_template:
        return False, "Managed by the Launch page"
    try:
        if launcher.close_argv:
            _spawn(list(launcher.close_argv))
        else:
            for app in status_mod.scan_running_apps():
                name = str(app.get("name", ""))
                if not any(
                    fnmatch.fnmatch(name, pattern) for pattern in launcher.match_names
                ):
                    continue
                try:
                    pid = int(app["pid"])
                except (KeyError, TypeError, ValueError):
                    continue
                try:
                    os.kill(pid, signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    continue
    except OSError as exc:
        return False, str(exc)
    return True, "Closing %s..." % launcher.label
