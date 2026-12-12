"""The Mac's Jarvis app (platforms P3 part 5, D305): what Python gives it and what it builds.

The Swift app itself is compiled and signed on GitHub's Mac (.github/workflows/tests.yml); these tests cover the
Python side on any machine: restart by exit code 75, `jarvis restart` over the socket, sleep and wake, the shortcuts
as keys.json, notifications as files, macos/launcher/build.py with every program written down instead of run, and
that main.swift, Info.plist and the daemon agree on names and numbers. Every name here is made up.
"""

import asyncio
import json
import plistlib
import re
import signal
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from jarvis import cli
from jarvis.actions import builtin
from jarvis.core import config, paths, platform
from jarvis.hands import macos_system, shortcuts, tools
from jarvis.ipc import commands
from jarvis.services import controls
from macos.launcher import build

LAUNCHER = Path(build.__file__).parent


@pytest.fixture
def mac(monkeypatch):
    """This machine says it is a Mac; restarts are left as they were found."""
    monkeypatch.setattr(platform, "system", lambda: "macos")
    monkeypatch.setitem(controls.EXIT, "code", 0)


# ---------- restarting and sleeping ----------

def test_a_restart_under_the_jarvis_app_stops_with_code_75(mac, monkeypatch):
    """No systemd on a Mac: the daemon takes its one shutdown path (SIGTERM to itself) and returns 75, which the
    app answers by starting it again."""
    monkeypatch.setenv("JARVIS_LAUNCHER", "1")
    sent = []
    monkeypatch.setattr(controls.os, "kill", lambda pid, sig: sent.append((pid, sig)))

    async def ask():
        said = await controls.restart(SimpleNamespace())
        await asyncio.sleep(1.6)  # the restart is said first, the stop follows 1.5 s later
        return said

    assert asyncio.run(ask()).startswith("Restarting")
    assert sent == [(controls.os.getpid(), signal.SIGTERM)] and controls.EXIT["code"] == controls.RESTART_CODE


def test_jarvis_restart_asks_the_daemon_on_a_mac(mac, monkeypatch, capsys):
    asked = []
    monkeypatch.setattr(cli.ipc, "request", lambda cmd, args=None: asked.append(cmd) or "Restarting, sir.")
    assert cli.cmd_restart() == 0 and asked == ["restart"]

    def down(cmd, args=None):
        raise ConnectionError("no socket")

    monkeypatch.setattr(cli.ipc, "request", down)
    assert cli.cmd_restart() == 1 and "Open Jarvis from ~/Applications" in capsys.readouterr().out


def test_sleep_and_wake_from_the_app_reach_hands_free():
    """The app's sleep_wake command does what logind's PrepareForSleep does on Linux."""
    seen = []

    async def sleeping():
        seen.append("sleep")

    async def woke():
        seen.append("wake")

    owner = SimpleNamespace(conv=SimpleNamespace(handsfree=SimpleNamespace(sleeping=sleeping, woke=woke)))
    for state in ("sleep", "wake"):
        assert asyncio.run(commands.Commands.cmd_sleep_wake(owner, {"state": state}, "cli")) == "ok"
    assert seen == ["sleep", "wake"]


# ---------- the shortcuts ----------

def test_the_shortcuts_become_mac_hotkeys_in_keys_json(mac):
    """Super is Cmd+Option on a Mac (plain Cmd belongs to the apps: Cmd+Z is undo); each key is a Mac key code with
    the command it sends over the socket; a key with no Mac code is left out; an empty one is off."""
    config.set_value("keys.talk", "Super + Z")
    config.set_value("keys.reader", "super+shift+r")
    config.set_value("keys.stop", "ctrl+alt+F13")
    config.set_value("keys.yes", "off")
    assert shortcuts.apply() == "ok"
    entries = {e["name"]: e for e in json.loads(shortcuts.mac_keys_file().read_text())}
    assert entries["talk"] == {"name": "talk", "code": 6, "mods": ["command", "option"], "cmd": "talk",
                               "args": {"action": "toggle"}}
    assert entries["reader"]["mods"] == ["command", "option", "shift"] and entries["reader"]["args"] == {"toggle": True}
    assert "stop" not in entries and "yes" not in entries
    assert set(shortcuts.SOCKET) == set(shortcuts.ACTIONS)  # every shortcut has its socket command


def test_every_command_the_app_sends_is_one_jarvis_answers():
    """main.swift's commands (its menu, sleep and wake, restart) and keys.json's are real socket commands."""
    swift = (LAUNCHER / "main.swift").read_text()
    sent = set(re.findall(r'send\("(\w+)"', swift)) | set(re.findall(r'\("[^"]+", "(\w+)", \[', swift))
    sent |= {cmd for cmd, _args in shortcuts.SOCKET.values()}
    assert {"talk", "stop", "open_ui", "reader", "restart", "sleep_wake"} <= sent
    assert all(hasattr(commands.Commands, f"cmd_{cmd}") for cmd in sent), sent


# ---------- notifications ----------

def test_notifications_go_to_the_app_as_files_or_to_applescript(mac, monkeypatch):
    """Under the app: a finished *.json in notify/ (mode 600), shown as Jarvis. From a terminal: AppleScript, the
    words as arguments, never inside the script."""
    monkeypatch.setenv("JARVIS_LAUNCHER", "1")
    macos_system.notify("Timer", "Tea is ready")
    [file] = (paths.runtime_dir() / "notify").glob("*.json")
    assert json.loads(file.read_text()) == {"title": "Timer", "text": "Tea is ready"}
    assert file.stat().st_mode & 0o777 == 0o600
    monkeypatch.delenv("JARVIS_LAUNCHER")
    ran = []
    monkeypatch.setattr(tools, "change", lambda args, timeout=0, stdin=None: ran.append(args))
    macos_system.notify("Timer", 'Say "hi" & go')
    assert ran[0][0] == "osascript" and ran[0][-2:] == ["Timer", 'Say "hi" & go']
    assert 'Say "hi"' not in " ".join(ran[0][:-2])


def test_the_notify_action_uses_the_app_on_a_mac(mac, monkeypatch):
    shown = []
    monkeypatch.setattr(macos_system, "notify", lambda title, text: shown.append((title, text)))
    assert builtin._notify({"title": "Reminder", "text": "Call Rahul"}) == "Notification shown."
    assert shown == [("Reminder", "Call Rahul")]


# ---------- building the app ----------

class FakeBuild:
    """macOS's build programs, written down: swiftc writes a program, codesign answers, security says whether the
    certificate is there."""

    def __init__(self, identity: bool):
        self.ran, self.identity = [], identity

    def run(self, args, timeout=300):
        """build.run: record the program; swiftc's output file is made so the app can be put together."""
        args = [str(a) for a in args]
        self.ran.append(args)
        if args[0] == "swiftc":
            Path(args[args.index("-o") + 1]).write_bytes(b"\xcf\xfa\xed\xfe")
        if args[:2] == ["codesign", "-d"]:
            return subprocess.CompletedProcess(args, 0, "", 'designated => identifier "local.jarvis.launcher" and '
                                                            'certificate leaf = H"ab12"\n')
        return subprocess.CompletedProcess(args, 0, "", "")


@pytest.fixture
def builder(monkeypatch, tmp_path):
    """A Mac with swiftc, its Applications folder in a temporary place, and the certificate already trusted."""
    fake = FakeBuild(identity=True)
    monkeypatch.setattr(build.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(build.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(build, "APP", tmp_path / "Applications" / "Jarvis.app")
    monkeypatch.setattr(build, "run", fake.run)
    monkeypatch.setattr(build, "has_identity", lambda: fake.identity)
    return fake


def test_the_app_is_built_signed_and_placed_then_left_alone(builder, tmp_path):
    root = tmp_path / "jarvis-project"
    said = build.install(root)
    assert said.startswith("Jarvis.app is in") and build.CERT_NAME in said
    contents = build.APP / "Contents"
    assert plistlib.loads((contents / "Info.plist").read_bytes())["CFBundleIdentifier"] == build.BUNDLE_ID
    assert (contents / "Resources" / "jarvis-root").read_text().strip() == str(root)
    assert (contents / "MacOS" / "Jarvis").exists()
    assert plistlib.loads((contents / "Info.plist").read_bytes())["CFBundleIconFile"] == "AppIcon"
    assert any(args[0] == "iconutil" and args[-1].endswith("Resources/AppIcon.icns") for args in builder.ran)
    assert sum(args[0] == "sips" for args in builder.ran) == 10  # 5 sizes, each also at 2x
    swiftc = next(args for args in builder.ran if args[0] == "swiftc")
    assert "-swift-version" in swiftc and "5" in swiftc
    assert ["codesign", "--force", "--sign", build.CERT_NAME, "--identifier", build.BUNDLE_ID] == \
        next(args for args in builder.ran if args[:2] == ["codesign", "--force"])[:6]
    builder.ran.clear()
    assert build.install(root) == "Jarvis.app is up to date." and builder.ran == []  # nothing changed
    assert build.install(tmp_path / "elsewhere").startswith("Jarvis.app is in")  # another project folder
    assert "certificate leaf" in build.requirement()


def test_without_a_trusted_certificate_the_app_is_signed_ad_hoc_and_says_so(builder, monkeypatch, tmp_path):
    """You cancelled the password question: setup goes on, and the answer says what that costs."""
    builder.identity = False
    monkeypatch.setattr(build, "has_certificate", lambda: False)

    def refused(trust=True):
        raise RuntimeError("security failed: the user canceled")

    monkeypatch.setattr(build, "make_certificate", refused)
    said = build.install(tmp_path / "project")
    assert "signed ad hoc" in said
    assert next(args for args in builder.ran if args[:2] == ["codesign", "--force"])[3] == "-"


def test_a_certificate_made_but_not_trusted_is_only_trusted_again(builder, monkeypatch, tmp_path):
    builder.identity = False
    made, trusted = [], []
    monkeypatch.setattr(build, "has_certificate", lambda: True)
    monkeypatch.setattr(build, "certificate_file", lambda: tmp_path / "jarvis-signing.pem")
    (tmp_path / "jarvis-signing.pem").write_text("public part")
    monkeypatch.setattr(build, "make_certificate", lambda trust=True: made.append(1))
    monkeypatch.setattr(build, "trust_certificate", lambda: trusted.append(1))
    build.install(tmp_path / "project")
    assert made == [] and trusted == [1]


def test_the_app_is_only_for_a_mac_and_needs_swiftc(monkeypatch, tmp_path):
    # the system is set both ways, so on a real Mac nothing is ever built, signed or put in its keychain here
    monkeypatch.setattr(build.platform, "system", lambda: "Linux")
    assert build.install(tmp_path) == "Jarvis.app is for a Mac only."
    monkeypatch.setattr(build.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(build.shutil, "which", lambda name: None)
    assert "xcode-select --install" in build.install(tmp_path)


# ---------- the app's own files agree with Jarvis ----------

def test_info_plist_main_swift_and_the_daemon_agree():
    """The bundle id, menu bar only, the permission reasons macOS needs, the restart code and the runtime folder."""
    info = plistlib.loads((LAUNCHER / "Info.plist").read_bytes())
    assert info["CFBundleIdentifier"] == build.BUNDLE_ID and info["LSUIElement"] is True
    assert info["CFBundleExecutable"] == "Jarvis" and info["LSMinimumSystemVersion"] == "13.0"
    for reason in ("NSMicrophoneUsageDescription", "NSCameraUsageDescription", "NSAppleEventsUsageDescription"):
        assert info[reason]
    swift = (LAUNCHER / "main.swift").read_text()
    assert f"let restartCode: Int32 = {controls.RESTART_CODE}" in swift
    assert 'appendingPathComponent("jarvis")' in swift and paths.runtime_dir().name == "jarvis"
    assert '"keys.json"' in swift and shortcuts.mac_keys_file().name == "keys.json"
    assert 'environment["JARVIS_LAUNCHER"] = "1"' in swift
    assert all(len(line) <= 120 for line in swift.splitlines())  # the project's line length, Swift too


def test_the_source_hash_changes_only_with_the_source():
    """The hash of main.swift and Info.plist: the same twice in a row (setup.py rebuilds only when it changes)."""
    assert build.source_hash() == build.source_hash() and len(build.source_hash()) == 64


# ---------- doctor and the first-run wizard on a Mac ----------

def test_claude_code_signed_in_is_read_from_the_keychain_on_a_mac(mac, monkeypatch, tmp_path):
    """On a Mac Claude Code keeps its login in the Keychain, not in ~/.claude/.credentials.json; only the item's
    presence is asked for (no -w: never its contents)."""
    from jarvis import firstrun

    monkeypatch.setattr(firstrun.Path, "home", lambda: tmp_path)
    asked = []

    def security(args, **kwargs):
        asked.append(args)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(firstrun.subprocess, "run", security)
    assert firstrun.claude_signed_in()
    assert asked == [["security", "find-generic-password", "-s", "Claude Code-credentials"]]
    monkeypatch.setattr(platform, "system", lambda: "linux")
    assert not firstrun.claude_signed_in()  # Linux: the file only, as before


def test_doctor_and_the_wizard_use_the_jarvis_app_on_a_mac(mac, monkeypatch, tmp_path):
    """The service check becomes "Jarvis app" (built from this code?), and the wizard's last step opens the app."""
    from jarvis import firstrun

    monkeypatch.setattr(build, "APP", tmp_path / "Jarvis.app")
    seen = []
    firstrun.ship_checks(lambda good, what, detail, bad=None: seen.append((what, good, detail)))
    names = [what for what, _good, _detail in seen]
    assert "Jarvis app" in names and "Jarvis service" not in names and "updates" in names
    assert ("Jarvis app", False, "missing or older than this code: python setup.py --launcher") in seen
    assert not firstrun._start(None, None)  # not built: says how
    (tmp_path / "Jarvis.app").mkdir()
    opened = []
    monkeypatch.setattr(firstrun, "OPEN_APP", lambda args, **kwargs: opened.append(args))
    assert firstrun._start(None, None) and opened == [["open", str(tmp_path / "Jarvis.app")]]


# ---------- found on GitHub's Mac (the first real start, 2026-12-12) ----------

def test_the_loop_watchers_clock_exists_on_every_system():
    """CLOCK_BOOTTIME is Linux only: on a Mac the lag watcher crashed, and Jarvis's stop with it, so the Jarvis app
    would have taken every stop for a crash. BOOT_CLOCK is a clock that counts sleep on both."""
    import time

    import main

    assert time.clock_gettime(main.BOOT_CLOCK) > 0
    assert "CLOCK_BOOTTIME)" not in Path(main.__file__).read_text().replace('"CLOCK_BOOTTIME", ', "")


def test_doctor_on_a_mac_leaves_out_what_only_linux_has(mac):
    """No "[FAIL] Linux" on a Mac, and no Wayland, Hyprland, PipeWire, session bus or /dev/uinput lines."""
    from jarvis import firstrun

    checks = {what: status for status, what, _detail in firstrun.doctor_checks()}
    assert checks["system kind"] == firstrun.OK
    for linux_only in ("Linux", "Wayland session", "Hyprland", "PipeWire", "desktop notifications",
                       "mouse control (/dev/uinput)"):
        assert linux_only not in checks
    # v1.45 part 7: the permissions are asked of the running Jarvis app; here it isn't running, so doctor says so
    assert checks["Mac permissions"] == firstrun.WARN and "mouse control" not in checks


def test_shortcuts_are_named_the_way_the_computer_names_them(monkeypatch):
    """The web UI shows the daemon's words: Super on Linux; Cmd+Option on a Mac (D305), whose Settings page
    needs no Hyprland install note."""
    monkeypatch.setattr(platform, "system", lambda: "linux")
    assert shortcuts.shown("SUPER + SHIFT + R") == ["Super", "Shift", "R"]
    assert shortcuts.shown("CTRL + PAGE_UP") == ["Ctrl", "Page up"] and shortcuts.shown("") == []
    config.set_value("keys.talk", "Super + Z")
    assert shortcuts.talk_key() == "Super+Z"
    monkeypatch.setattr(platform, "system", lambda: "macos")
    assert shortcuts.shown("SUPER + SHIFT + R") == ["Cmd", "Option", "Shift", "R"]
    assert shortcuts.shown("CTRL + ALT + Z") == ["Control", "Option", "Z"]
    assert shortcuts.talk_key() == "Cmd+Option+Z" and shortcuts.installed()
    config.set_value("keys.talk", "off")
    assert shortcuts.talk_key() == ""


def test_opening_the_app_again_shows_its_menu_at_the_pointer():
    """The way in when macOS hides the menu-bar icon (no room beside the notch): the reopen handler pops the menu."""
    swift = (LAUNCHER / "main.swift").read_text()
    assert "func applicationShouldHandleReopen" in swift
    assert "popUp(positioning: nil, at: NSEvent.mouseLocation" in swift
