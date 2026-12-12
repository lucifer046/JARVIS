"""Tests for the bugs found by the first real Mac run (2026-12-12, F388 to F405 in docs/fixes/BUGS.md).

Each test names its bug. Everything runs on fakes: no app, window, profile or key of the machine is touched, and
the Linux behaviour each fix sits next to is checked to be unchanged.
"""

import importlib.util
import json

import pytest

from jarvis.actions import browser as actions
from jarvis.browser import obu, profiles
from tests.test_browser import chrome_profiles

# ---------- F389, F390, F391: Chrome's link and the default profile ----------


def test_a_default_profile_without_the_extension_uses_the_one_that_has_it(tmp_path):
    """F390: the default (Personal) has no Open Browser Use, Work has: a request naming no profile goes to Work."""
    chrome_profiles(tmp_path, obu_in=("Profile 1",))
    actions.CURRENT.update(profile=None, tab=None)
    assert actions.profile_for(None).name == "Work"


def test_with_several_that_have_it_the_refusal_names_them(tmp_path):
    """F390: two other profiles have it: Jarvis doesn't guess, and the refusal names them (no web address, F399)."""
    chrome_profiles(tmp_path, obu_in=("Profile 1", "Profile 2"))
    actions.CURRENT.update(profile=None, tab=None)
    with pytest.raises(LookupError, match="Say which profile: Work or Study") as error:
        actions.profile_for(None)
    assert "http" not in str(error.value)


def test_a_named_profile_is_never_swapped_for_another(tmp_path):
    """F390 changes only the request that names no profile: a named one without the extension is still refused,
    and the refusal is spoken without the store's web address (F399)."""
    chrome_profiles(tmp_path, obu_in=("Profile 1",))
    with pytest.raises(LookupError, match="Open Browser Use isn't installed there") as error:
        actions.profile_for("personal")
    assert "http" not in str(error.value)


def test_the_default_with_the_extension_is_used_as_before(tmp_path):
    """Linux and every setup that worked: the default has it, so nothing changes."""
    chrome_profiles(tmp_path)
    actions.CURRENT.update(profile=None, tab=None)
    assert actions.profile_for(None).name == "Personal"


def test_a_real_link_to_a_program_in_a_temporary_folder_is_a_problem(tmp_path, monkeypatch):
    """F389: a test run wrote Chrome's real link, naming an empty file in its own folder. The file existed, so the
    doctor said "yes"; now a link outside a temporary folder to a program inside one is named."""
    program = tmp_path / "obu"
    program.write_text("")
    link = tmp_path / "chrome" / f"{obu.HOST}.json"
    link.parent.mkdir()
    link.write_text(json.dumps({"name": obu.HOST, "path": str(program), "type": "stdio"}))
    monkeypatch.setattr(obu, "host_link", lambda: link)
    assert obu.link_problem() == ""  # a test's own link: both in the temporary folder
    monkeypatch.setattr(obu, "_temporary", lambda path: path == program)  # the link as if in ~/Library
    assert "temporary folder" in obu.link_problem()


def test_the_doctor_warns_when_the_default_profile_has_no_extension(tmp_path):
    """F391: one doctor line for the default profile, naming the ones that have it."""
    from jarvis import firstrun

    seen = []

    def add(good, what, detail, bad="FAIL"):
        seen.append((good, what, detail, bad))

    chrome_profiles(tmp_path, obu_in=("Profile 1",))
    firstrun._default_profile_check(add, profiles)
    assert seen == [(False, "Open Browser Use in your default profile (Personal)",
                     "Personal doesn't have it; these do: Work", firstrun.WARN)]
    seen.clear()
    chrome_profiles(tmp_path)
    firstrun._default_profile_check(add, profiles)
    assert seen[0][0] and seen[0][2] == "yes"


# ---------- F392: a Mac's open mic has a limit ----------


class FakeTalk:
    """Just enough of a Conversation for the mic limit: a listener that stays open and the talk key."""

    def __init__(self, dictating=False):
        self.dictating, self.pressed = dictating, []
        self.listener = type("Listener", (), {"listening": True})()

    async def talk(self, action, origin):
        self.pressed.append((action, origin))
        self.listener.listening = False


def _run_limit(monkeypatch, system: str, dictating=False, phone=False, stop_early=False):
    """Open a recording on `system` with a short limit; the talk presses the limit made."""
    import asyncio

    from jarvis.core import platform
    from jarvis.services import controls

    monkeypatch.setattr(platform, "system", lambda: system)
    monkeypatch.setattr(controls, "MAC_LISTEN_MAX_S", 0.05)
    conv = FakeTalk(dictating)

    async def scene():
        controls.limit_listening(conv, "voice", phone)
        if stop_early:
            controls.unlimit_listening(conv)  # the key pressed again in time
        await asyncio.sleep(0.15)

    asyncio.run(scene())
    return conv.pressed


def test_a_mac_recording_ends_by_itself_after_the_limit(monkeypatch):
    """F392: a missed second press left the mic open 109 s; on a Mac the recording ends as if pressed again."""
    assert _run_limit(monkeypatch, "macos") == [("stop", "voice")]


def test_the_limit_is_cancelled_when_the_key_is_pressed_in_time(monkeypatch):
    assert _run_limit(monkeypatch, "macos", stop_early=True) == []


def test_no_limit_for_dictation_a_phone_or_linux(monkeypatch):
    """Dictation is meant to run long, a phone has its own mic, and Linux keeps its behaviour."""
    assert _run_limit(monkeypatch, "macos", dictating=True) == []
    assert _run_limit(monkeypatch, "macos", phone=True) == []
    assert _run_limit(monkeypatch, "linux") == []


# ---------- D306: the hover bot on a Mac ----------


def test_the_hover_bots_place_is_kept_and_a_broken_file_means_not_placed(tmp_path):
    from macos.companion import companion

    file = tmp_path / "data" / "companion.json"
    assert companion.load_place(file) == {"x": -1, "y": -1, "hidden": False}  # bottom-right, the first time
    companion.save_place(file, 812.4, 600.6, False)
    assert companion.load_place(file) == {"x": 812, "y": 601, "hidden": False}
    file.write_text("not json")
    assert companion.load_place(file)["x"] == -1


def test_the_daemon_starts_the_hover_bot_on_a_mac_and_its_windows_are_jarvis_own(monkeypatch, tmp_path):
    """main.mac_companion: the script with the socket, the place and this Mac's shortcut names; its pid makes its
    windows Jarvis's own, so they are never counted, closed or read."""
    import main
    from jarvis.hands import macos, shortcuts

    started = []

    class Process:
        pid = 4242

    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(main.subprocess, "Popen", lambda args, **kw: started.append((args, kw["env"])) or Process())
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(macos, "OWN_PIDS", set())
    monkeypatch.setattr(shortcuts, "talk_key", lambda: "Cmd+Option+Z")
    assert main.mac_companion(shortcuts) is not None
    args, env = started[0]
    assert args[1].endswith("macos/companion/companion.py")
    assert env["JARVIS_TALK_KEY"] == "Cmd+Option+Z" and env["JARVIS_SOCKET"].endswith("jarvis.sock")
    assert env["JARVIS_COMPANION_PLACE"].endswith("companion.json")
    assert macos.OWN_PIDS == {4242} and macos._own_name("org.python.python", 4242, "") == macos.COMPANION_APP
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)  # PySide6 missing: said, nothing started
    assert main.mac_companion(shortcuts) is None and len(started) == 1


QML_CHECK = """
import json, os, socket, sys, tempfile, threading
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from macos.companion import companion
from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
folder = tempfile.mkdtemp(dir="/tmp")
path = os.path.join(folder, "j.sock")
server = socket.socket(socket.AF_UNIX)
server.bind(path)
server.listen(2)
def serve():
    while True:
        conn, _ = server.accept()
        def one(conn):
            stream = conn.makefile("rwb")
            for raw in stream:
                if json.loads(raw).get("cmd") == "subscribe":
                    for event in ({"event": "snapshot", "rev": 1, "state": "speaking", "companion": {}},
                                  {"event": "caption", "part": 0, "text": "Hello"}):
                        stream.write(json.dumps(event).encode() + b"\\n")
                    stream.flush()
        threading.Thread(target=one, args=(conn,), daemon=True).start()
threading.Thread(target=serve, daemon=True).start()
app = QGuiApplication([])
wire, host = companion.build()
engine = QQmlApplicationEngine()
keep = {"host": host(Path(folder) / "place.json"), "events": wire(path), "commands": wire(path)}  # alive while QML runs
engine.setInitialProperties(keep)
engine.load(str(Path(sys.argv[1]) / "macos" / "companion" / "Companion.qml"))
def look():
    root = engine.rootObjects()[0]
    shown = [w.isVisible() for w in [root] + root.findChildren(QQuickWindow)]
    print(json.dumps({"mood": root.property("mood"), "bubble": root.property("bubbleText"), "shown": shown,
                      "width": root.width()}))
    app.quit()
QTimer.singleShot(2000, look)
app.exec()
"""


@pytest.mark.skipif(importlib.util.find_spec("PySide6") is None,
                    reason="PySide6 is installed only on a Mac (GitHub's Mac runner runs this)")
def test_the_hover_bot_draws_the_character_and_its_bubble(tmp_path):
    """The real QML with Qt (offscreen): Jarvis's character loads from ui/quickshell/mascots, the bubble shows what
    Jarvis says, and both windows are on."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, "-c", QML_CHECK, str(root)], capture_output=True, text=True, timeout=60,
                          env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, check=False)
    lines = done.stdout.strip().splitlines()
    assert lines, f"the hover bot's check ended with {done.returncode}: {done.stderr[-2000:]}"
    seen = json.loads(lines[-1])
    assert seen == {"mood": "speaking", "bubble": "Hello", "shown": [True, True], "width": 96}, done.stderr


# ---------- F400, F405: a Mac's Low Power Mode and notifications ----------


@pytest.mark.parametrize(("pmset", "status"), [(" lowpowermode 1\n", "warn"), (" lowpowermode 0\n", "ok  ")])
def test_the_doctor_says_when_low_power_mode_slows_speech(monkeypatch, pmset, status):
    from jarvis import firstrun_mac
    from jarvis.hands import tools

    monkeypatch.setattr(tools, "read", lambda args, timeout=0: pmset)
    seen = []
    firstrun_mac.low_power_check(lambda good, what, detail, bad: seen.append(("ok  " if good else bad, what)))
    assert seen == [(status, "Low Power Mode")]


def test_the_notification_log_isnt_started_on_a_mac(monkeypatch):
    from jarvis.actions import inbox
    from jarvis.core import platform

    monkeypatch.setattr(platform, "system", lambda: "macos")
    assert inbox.start() is False  # and nothing was launched: the test setup's guard would have raised
