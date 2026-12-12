"""Asynchronous wrapper around ``couch250-ctl``.

Every helper call runs in a :class:`QProcess` so the UI thread never blocks on
polkit authentication, grub-mkconfig or a long ``sysctl --system``.
"""

from __future__ import annotations

import os
from typing import List, Optional

from PyQt6.QtCore import QObject, QProcess, pyqtSignal

CTL_PATH = "/usr/bin/couch250-ctl"

if not os.path.isfile(CTL_PATH):
    _repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _candidate = os.path.join(_repo, "cli", "couch250-ctl")
    if os.path.isfile(_candidate):
        CTL_PATH = _candidate

EXIT_AUTH_CANCELLED = 126
EXIT_AUTH_FAILED = 127


class HelperClient(QObject):
    """Runs helper commands and reports the result asynchronously."""

    commandFinished = pyqtSignal(str, int, str, str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._process: Optional[QProcess] = None
        self._args: List[str] = []
        self._stdout: bytes = b""
        self._stderr: bytes = b""

    @property
    def busy(self) -> bool:
        return self._process is not None and self._process.state() != QProcess.ProcessState.NotRunning

    def run(self, args: List[str], stdin_data: Optional[bytes] = None) -> bool:
        """Start *args*; returns False when a command is already running."""

        if self.busy:
            return False
        process = QProcess(self)
        process.setProgram(CTL_PATH)
        process.setArguments(list(args))
        process.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
        home = os.path.expanduser("~")
        process.setWorkingDirectory(home if os.path.isdir(home) else "/")
        if stdin_data is not None:
            def write_stdin() -> None:
                process.write(stdin_data)
                process.closeWriteChannel()

            process.started.connect(write_stdin)
        self._process = process
        self._args = list(args)
        self._stdout = b""
        self._stderr = b""
        process.readyReadStandardOutput.connect(self._read_stdout)
        process.readyReadStandardError.connect(self._read_stderr)
        process.finished.connect(self._finished)
        process.errorOccurred.connect(self._error)
        process.start()
        return True

    def _read_stdout(self) -> None:
        if self._process is None:
            return
        data = bytes(self._process.readAllStandardOutput())
        if data:
            self._stdout += data

    def _read_stderr(self) -> None:
        if self._process is None:
            return
        data = bytes(self._process.readAllStandardError())
        if data:
            self._stderr += data

    def _error(self, error: QProcess.ProcessError) -> None:
        if error != QProcess.ProcessError.FailedToStart:
            return
        process = self._process
        self._process = None
        if process is not None:
            process.deleteLater()
        self.commandFinished.emit(" ".join(self._args), 127, "", "failed to start couch250-ctl")

    def _finished(self, code: int, _status: QProcess.ExitStatus) -> None:
        if self._process is None:
            return
        self._read_stdout()
        self._read_stderr()
        out = self._stdout.decode("utf-8", "replace")
        err = self._stderr.decode("utf-8", "replace")
        process = self._process
        self._process = None
        if process is not None:
            process.deleteLater()
        self.commandFinished.emit(" ".join(self._args), code, out, err)


def describe_exit(code: int) -> str:
    """Human readable description of a helper exit code."""

    if code == 0:
        return "Success"
    if code == EXIT_AUTH_CANCELLED:
        return "Authentication was cancelled"
    if code == EXIT_AUTH_FAILED:
        return "Authentication failed"
    if code == 126:
        return "The polkit agent refused the request"
    if code == 127:
        return "The helper could not be started"
    if code == 2:
        return "Invalid command line"
    return "The command failed (exit %d)" % code
