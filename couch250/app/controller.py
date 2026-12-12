"""Domain controller: owns the helper client and the cached system state."""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QObject, pyqtSignal

from .helper_client import EXIT_AUTH_CANCELLED, EXIT_AUTH_FAILED, HelperClient, describe_exit
from . import libpath  # noqa: F401  (puts the common package on sys.path)

from common import status as status_mod  # noqa: E402

# Only these actions produce visible progress feedback in the UI; background
# polling (status, list-profiles) must not flash the busy state every 2 s.
BUSY_ACTIONS = frozenset(
    {
        "apply",
        "restore",
        "install-profile",
        "delete-profile",
        "reboot",
        "poweroff",
    }
)

ACTION_LABELS = {
    "apply": "Applying '%s' - drop-ins, UMA and grub-mkconfig, this can take up to half a minute...",
    "restore": "Restoring the baseline memory layout - drop-ins, UMA and grub-mkconfig...",
    "install-profile": "Saving the profile...",
    "delete-profile": "Deleting profile '%s'...",
    "reboot": "Restarting...",
    "poweroff": "Powering off...",
}


def action_label(action: str, args: List[str]) -> str:
    template = ACTION_LABELS.get(action)
    if template is None:
        return "Working..."
    if "%s" not in template:
        return template
    for argument in args[1:]:
        if argument.startswith("--target="):
            value = argument.split("=", 1)[1]
            if value:
                return template % value
        if not argument.startswith("-"):
            return template % argument
    return template % "..."


class Controller(QObject):
    """Glue between the UI and ``couch250-ctl``."""

    statusUpdated = pyqtSignal(dict)
    profilesUpdated = pyqtSignal(list)
    busyChanged = pyqtSignal(bool)
    notice = pyqtSignal(str, str)
    operationFinished = pyqtSignal(str, int, str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.client = HelperClient(self)
        self.client.commandFinished.connect(self._on_finished)
        self.status: Dict[str, Any] = {}
        self.profiles: List[Dict[str, Any]] = []
        self._pending_action: str = ""
        self._reboot_pending = False
        self._queue: List[tuple] = []
        self._active: str = ""
        self._busy_visible = False

    @property
    def busy(self) -> bool:
        return self.client.busy or bool(self._active) or bool(self._queue)

    def _run(self, args: List[str], action: str = "", stdin_data: Optional[bytes] = None) -> None:
        action = action or args[0]
        if action in ("status", "list-profiles"):
            self._queue = [item for item in self._queue if item[1] != action]
        self._queue.append((list(args), action, stdin_data))
        self._pump()

    def _pump(self) -> None:
        if self._active or self.client.busy or not self._queue:
            return
        args, action, stdin_data = self._queue.pop(0)
        self._active = action
        self._pending_action = action
        self._reboot_pending = "--reboot" in args or action in ("reboot", "poweroff")
        if action in BUSY_ACTIONS:
            self._busy_visible = True
            self.busyChanged.emit(True)
            self.notice.emit("progress", action_label(action, args))
        if not self.client.run(list(args), stdin_data=stdin_data):
            self._active = ""
            self._pending_action = ""
            self._reboot_pending = False
            self.notice.emit("error", "Failed to start couch250-ctl")
            if self._busy_visible and not self._queue:
                self._busy_visible = False
                self.busyChanged.emit(False)

    def refresh_status(self) -> None:
        self._run(["status", "--json"], "status")

    def refresh_profiles(self) -> None:
        self._run(["list-profiles", "--json"], "list-profiles")

    def apply_profile(
        self,
        profile_id: str,
        *,
        reboot: bool = False,
        force: bool = False,
        reapply: bool = False,
    ) -> None:
        args = ["apply", profile_id]
        if reboot:
            args.append("--reboot")
        if force:
            args.append("--force")
        if reapply:
            args.append("--reapply")
        self._run(args, "apply")

    def restore(self, *, reboot: bool = False) -> None:
        args = ["restore"]
        if reboot:
            args.append("--reboot")
        self._run(args, "restore")

    def install_profile(self, toml_text: str, *, replace: bool = False) -> None:
        args = ["install-profile"]
        if replace:
            args.append("--replace")
        self._run(args, "install-profile", stdin_data=toml_text.encode("utf-8"))

    def delete_profile(self, profile_id: str) -> None:
        self._run(["delete-profile", profile_id], "delete-profile")

    def reboot(self) -> None:
        self._run(["reboot"], "reboot")

    def poweroff(self) -> None:
        self._run(["poweroff"], "poweroff")

    def running_apps(self) -> List[Dict[str, Any]]:
        """Best effort scan for launchers that would be disturbed by a switch."""

        try:
            return status_mod.scan_running_apps()
        except OSError:
            return []

    def _on_finished(self, command: str, code: int, out: str, err: str) -> None:
        action = self._pending_action or command.split(" ")[0]
        self._pending_action = ""
        reboot_pending = self._reboot_pending
        self._reboot_pending = False
        self._active = ""
        try:
            self._handle_result(action, code, out, err, reboot_pending)
        finally:
            self._pump()
            if (
                self._busy_visible
                and not self._active
                and not self.client.busy
                and not self._queue
            ):
                self._busy_visible = False
                self.busyChanged.emit(False)

    def _handle_result(
        self, action: str, code: int, out: str, err: str, reboot_pending: bool
    ) -> None:

        if action == "status":
            if code == 0:
                try:
                    self.status = json.loads(out)
                except (json.JSONDecodeError, ValueError):
                    self.status = {}
                self.statusUpdated.emit(self.status)
            return

        if action == "list-profiles":
            if code == 0:
                try:
                    self.profiles = json.loads(out)
                except (json.JSONDecodeError, ValueError):
                    self.profiles = []
                self.profilesUpdated.emit(self.profiles)
            return

        if code == 0:
            text = (out or err).strip()
            if reboot_pending:
                self.notice.emit("info", "Powering off..." if action == "poweroff" else "Restarting...")
            elif text:
                self.notice.emit("info", text.splitlines()[-1])
            self.operationFinished.emit(action, code, out)
            return

        if code == EXIT_AUTH_CANCELLED:
            self.notice.emit("warning", "Authentication cancelled - nothing was changed")
        elif code == EXIT_AUTH_FAILED:
            if "failed to start" in (err or "").lower():
                self.notice.emit("error", (err or "").strip())
            else:
                self.notice.emit("error", "Authentication failed - nothing was changed")
        else:
            message = (err or out).strip().splitlines()
            detail = message[-1] if message else describe_exit(code)
            self.notice.emit("error", detail)
        self.operationFinished.emit(action, code, err or out)
