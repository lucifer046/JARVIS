"""The hover bot on a Mac (D306): Jarvis's desktop character, the same drawings as on Linux, shown by Qt.

Usage: started by the Jarvis daemon (main.py) when companion.enabled is on, and stopped with it:
    .venv/bin/python macos/companion/companion.py
On Linux the character runs in Quickshell (ui/quickshell/shell.qml), which needs Wayland. A Mac has none, so this
small host runs Companion.qml with PySide6 (a Mac-only library) instead; Companion.qml loads the character files in
ui/quickshell/mascots/ unchanged, so the four characters stay the same on both systems.

The daemon passes what this needs in the environment: JARVIS_SOCKET (jarvis.sock), JARVIS_COMPANION_PLACE
(~/.jarvis/data/companion.json: where it stands), JARVIS_TALK_KEY and JARVIS_YES_KEY (the shortcuts, as a Mac
writes them). It only reads Jarvis's events and sends the same commands as the web UI (talk, cancel, answer).
Nothing here imports Jarvis: it is a separate process, like the Quickshell one.
"""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


# ---------- the place (shared with Linux's companion.json) ----------

def load_place(file: Path) -> dict:
    """Where the character stands: {"x", "y", "hidden"}; x = y = -1 means not placed yet (bottom-right)."""
    place = {"x": -1, "y": -1, "hidden": False}
    try:
        saved = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return place
    if isinstance(saved, dict):
        place.update({key: saved[key] for key in place if key in saved})
    return place


def save_place(file: Path, x: float, y: float, hidden: bool) -> None:
    """Remember the place (atomic: a half-written file is never read)."""
    file.parent.mkdir(parents=True, exist_ok=True)
    part = file.with_suffix(".part")
    part.write_text(json.dumps({"x": round(x), "y": round(y), "hidden": hidden}), encoding="utf-8")
    part.replace(file)


# ---------- the parts that need Qt and macOS (imported only when this runs) ----------

def build():
    """The two QObject classes the QML uses, made once PySide6 is imported (this file stays importable without it,
    for the tests and the daemon)."""
    from PySide6.QtCore import Property, QObject, Signal, Slot
    from PySide6.QtNetwork import QLocalSocket

    class Wire(QObject):
        """One connection to jarvis.sock (JSON lines). The QML makes two, as JarvisLink.qml does: one that only
        receives events, one for commands."""

        line = Signal(str)  # one line from Jarvis
        connectedChanged = Signal()

        def __init__(self, path: str):
            super().__init__()
            self.path, self.buffer = path, b""
            self.socket = QLocalSocket(self)  # a Unix socket: an absolute path is used as it is
            self.socket.readyRead.connect(self._read)
            self.socket.connected.connect(self.connectedChanged)
            self.socket.disconnected.connect(self.connectedChanged)
            self.socket.errorOccurred.connect(lambda error: self.connectedChanged.emit())

        @Property(bool, notify=connectedChanged)
        def connected(self) -> bool:
            return self.socket.state() == QLocalSocket.LocalSocketState.ConnectedState

        @Slot()
        def open(self) -> None:
            """Try to connect (again); does nothing while connected or connecting."""
            if self.socket.state() == QLocalSocket.LocalSocketState.UnconnectedState:
                self.buffer = b""
                self.socket.connectToServer(self.path)

        @Slot(str)
        def write(self, text: str) -> None:
            """Send one line (the QML adds the newline)."""
            if self.connected:
                self.socket.write(text.encode("utf-8"))
                self.socket.flush()

        def _read(self) -> None:
            """Split what arrived into lines; a part line waits for the rest."""
            self.buffer += bytes(self.socket.readAll().data())
            *lines, self.buffer = self.buffer.split(b"\n")
            for raw in lines:
                if raw.strip():
                    self.line.emit(raw.decode("utf-8", "replace"))

    class Host(QObject):
        """What QML can't do by itself: the place file, the shortcut names, and the Mac's window settings."""

        def __init__(self, place_file: Path):
            super().__init__()
            self.place_file = place_file
            self.place = load_place(place_file)

        @Property("QVariantMap", constant=True)
        def saved(self) -> dict:
            return dict(self.place)

        @Property(str, constant=True)
        def talkKey(self) -> str:
            return os.environ.get("JARVIS_TALK_KEY", "")

        @Property(str, constant=True)
        def yesKey(self) -> str:
            return os.environ.get("JARVIS_YES_KEY", "")

        @Property(str, constant=True)
        def socketPath(self) -> str:
            return os.environ.get("JARVIS_SOCKET", "")

        @Slot(float, float, bool)
        def keep(self, x: float, y: float, hidden: bool) -> None:
            """Remember the place (called after a drag)."""
            try:
                save_place(self.place_file, x, y, hidden)
            except OSError:
                pass  # a full disk only loses the place, never the character

        @Slot(QObject, bool)
        def prepare(self, window, shareable: bool) -> None:
            """Make a window float the way the hover bot must on a Mac: on every desktop (Space) and over full-screen
            apps, never in the window list, and hidden from screen shares unless companion.show_in_shares."""
            mac_window(window, shareable)

    return Wire, Host


def mac_window(window, shareable: bool) -> None:
    """The NSWindow behind a Qt window: on all Spaces, beside full-screen apps, kept out of screen shares when
    `shareable` is False (Linux's no-screen-share rule, D102). Nothing to do off a Mac."""
    from PySide6.QtGui import QGuiApplication

    # only a real Mac window has an NSView behind its id: offscreen (the tests) it is something else, and reading it
    # as an NSView crashes the process
    if sys.platform != "darwin" or QGuiApplication.platformName() != "cocoa":
        return
    import AppKit
    import objc

    view = objc.objc_object(c_void_p=int(window.winId()))  # a Qt window's id on a Mac is its NSView
    ns_window = view.window()
    if ns_window is None:
        return
    ns_window.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
                                     | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
                                     | AppKit.NSWindowCollectionBehaviorStationary
                                     | AppKit.NSWindowCollectionBehaviorIgnoresCycle)
    ns_window.setHidesOnDeactivate_(False)
    ns_window.setSharingType_(AppKit.NSWindowSharingReadOnly if shareable else AppKit.NSWindowSharingNone)


def no_dock_icon() -> None:
    """A Python process with windows gets a Dock icon and a menu bar of its own on a Mac: the hover bot has neither
    (it is part of the Jarvis app in the menu bar)."""
    if sys.platform == "darwin":
        import AppKit

        AppKit.NSApplication.sharedApplication().setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)


def main() -> int:
    """Run the hover bot until the daemon stops it (or the QML can't load: then say why and exit 1)."""
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine

    app = QGuiApplication(sys.argv)
    app.setApplicationName("Jarvis hover bot")
    app.setQuitOnLastWindowClosed(False)  # hiding both windows must not end it
    no_dock_icon()
    wire_class, host_class = build()
    place = Path(os.environ.get("JARVIS_COMPANION_PLACE") or Path.home() / ".jarvis" / "data" / "companion.json")
    host = host_class(place)
    events, commands = wire_class(host.socketPath), wire_class(host.socketPath)
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({"host": host, "events": events, "commands": commands})
    engine.load(str(HERE / "Companion.qml"))
    if not engine.rootObjects():
        print("the hover bot's QML didn't load (see the lines above)", file=sys.stderr)
        return 1
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
