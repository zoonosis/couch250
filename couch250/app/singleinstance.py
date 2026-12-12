"""Single instance handling for the Wayland desktop.

A second launch talks to the running instance over a local socket and asks it
to raise its window instead of starting a second copy.
"""

from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

SOCKET_NAME = "couch250"


class SingleInstance(QObject):
    """Owns the local socket used to raise an already running window."""

    showRequested = pyqtSignal(str, str)

    def __init__(self, parent: Optional[QObject] = None, name: str = SOCKET_NAME) -> None:
        super().__init__(parent)
        self._server: Optional[QLocalServer] = None
        self._name = name

    def try_acquire(self) -> bool:
        """Return True when this process owns the socket (i.e. it is the app)."""

        socket = QLocalSocket()
        socket.connectToServer(self._name)
        if socket.waitForConnected(300):
            socket.abort()
            return False
        QLocalServer.removeServer(self._name)
        self._server = QLocalServer()
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not self._server.listen(self._name):
            self._server = None
            return True
        self._server.newConnection.connect(self._on_connection)
        return True

    def _on_connection(self) -> None:
        if self._server is None:
            return
        socket = self._server.nextPendingConnection()
        if socket is None:
            return

        state = {
            "buffer": "",
            "token": "",
            "page": "",
            "show": False,
            "done": False,
        }

        def parse() -> None:
            state["buffer"] += bytes(socket.readAll()).decode("utf-8", "replace")
            while "\n" in state["buffer"]:
                line, state["buffer"] = state["buffer"].split("\n", 1)
                line = line.strip()
                if line.startswith("token="):
                    state["token"] = line.split("=", 1)[1].strip()
                elif line.startswith("page="):
                    state["page"] = line.split("=", 1)[1].strip()
                elif line == "show":
                    state["show"] = True

        def finish() -> None:
            if state["done"]:
                return
            state["done"] = True
            try:
                parse()
            except (OSError, RuntimeError):
                pass
            if state["show"]:
                self.showRequested.emit(state["token"], state["page"])
            socket.deleteLater()

        def read() -> None:
            parse()
            if state["show"]:
                QTimer.singleShot(0, finish)

        socket.readyRead.connect(read)
        socket.disconnected.connect(finish)

    def notify_show(self, token: str = "", page: str = "") -> None:
        """Ask a running instance to show its window."""

        socket = QLocalSocket()
        socket.connectToServer(self._name)
        if not socket.waitForConnected(300):
            return
        payload = ""
        if token:
            payload += "token=%s\n" % token
        if page:
            payload += "page=%s\n" % page
        payload += "show\n"
        socket.write(payload.encode("utf-8"))
        socket.flush()
        socket.waitForBytesWritten(300)
        socket.disconnectFromServer()
