"""v1.45 parts 6 and 7 on a Mac: install.sh, uninstall.sh and update.py's Mac path, and the permissions in doctor
and the first-run wizard. All on fakes: a fake Mac's programs in a folder of the test's own, a fake Jarvis."""

import json
import os
import shutil
import socket
import subprocess
import tempfile
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


# ---------- part 6: install.sh on a Mac ----------

def fake_mac_bin(folder: Path, have: tuple[str, ...]) -> dict:
    """A PATH holding only a fake Mac's programs: uname says Darwin, sw_vers 14.5, the Command Line Tools and
    Homebrew are there, and of the tools only `have`. The real cut, id and dirname come along (the script uses them)."""
    folder.mkdir()
    fakes = {"uname": "echo Darwin", "sw_vers": "echo 14.5", "xcode-select": "echo /Library/Developer/CommandLineTools",
             "brew": "exit 0", **{name: "exit 0" for name in have}}
    for name, body in fakes.items():
        (folder / name).write_text(f"#!/bin/sh\n{body}\n")
        (folder / name).chmod(0o755)
    for real in ("cut", "id", "dirname", "tr", "grep"):
        (folder / real).symlink_to(shutil.which(real))
    return {"PATH": str(folder), "HOME": str(folder.parent / "home")}


@pytest.mark.skipif(not shutil.which("bash"), reason="needs bash")
def test_install_sh_on_a_mac_takes_the_homebrew_path(tmp_path):
    """--dry-run on a fake Mac: brew installs only the missing tools, no pacman, sudo or /dev/uinput, setup.py through
    uv's Python 3.13, and the zsh PATH hint."""
    env = fake_mac_bin(tmp_path / "bin", have=("git", "uv"))
    done = subprocess.run([shutil.which("bash"), str(ROOT / "install.sh"), "--dry-run", "--no-wizard"], env=env,
                          capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stdout[-500:] + done.stderr[-500:]
    out = done.stdout
    assert "$ brew install node tesseract blueutil switchaudio-osx qrencode" in out
    assert "$ npm install -g @anthropic-ai/claude-code" in out  # Claude Code, the brain, when it is missing
    assert "pacman" not in out and "sudo" not in out and "uinput" not in out
    assert f"$ uv --directory {ROOT} run --python 3.13 python setup.py" in out
    assert "~/.zshrc" in out


# a real Mac has Homebrew in /opt/homebrew, which install.sh finds by itself (F415): the fake one runs on Linux only
@pytest.mark.linux_only
@pytest.mark.skipif(not shutil.which("bash"), reason="needs bash")
def test_install_sh_stops_without_homebrew_or_on_an_old_mac(tmp_path):
    env = fake_mac_bin(tmp_path / "bin", have=())
    (tmp_path / "bin" / "brew").unlink()
    done = subprocess.run([shutil.which("bash"), str(ROOT / "install.sh"), "--dry-run"], env=env,
                          capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 1 and "https://brew.sh" in done.stderr
    (tmp_path / "bin" / "sw_vers").write_text("#!/bin/sh\necho 12.7\n")
    done = subprocess.run([shutil.which("bash"), str(ROOT / "install.sh"), "--dry-run"], env=env,
                          capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 1 and "macOS 13 or newer" in done.stderr


def test_uninstall_sh_has_a_mac_path_without_sudo():
    """The Mac branch quits the app, takes it out of the Login Items (only the app can), removes it and its logs,
    and asks before the certificate; sudo is asked only on Linux."""
    script = (ROOT / "uninstall.sh").read_text(encoding="utf-8")
    assert "--forget-login" in script and 'delete-identity -c "Jarvis Local Signing"' in script
    assert script.index('if [ "$mac" = 0 ]; then\n    say "Your password') > 0
    assert "--forget-login" in (ROOT / "macos" / "launcher" / "main.swift").read_text(encoding="utf-8")


# ---------- part 6: update.py restarts the Jarvis app ----------

def test_an_update_on_a_mac_restarts_the_app_and_waits_for_jarvis(monkeypatch):
    import update

    running = iter([True, True, False])  # open; still quitting; quit
    said, scripts, opened = [], [], []
    monkeypatch.setattr(update, "mac_app_running", lambda: next(running))
    monkeypatch.setattr(update, "osascript", lambda script: scripts.append(script) or "")
    monkeypatch.setattr(update.subprocess, "run", lambda args, **kw: opened.append(args))
    monkeypatch.setattr(update, "jarvis_answers", lambda: True)
    monkeypatch.setattr(update.time, "sleep", lambda s: None)
    assert update.restart_mac_app(said.append)
    assert scripts == ['tell application id "local.jarvis.launcher" to quit']
    assert opened == [["open", str(update.MAC_APP)]]
    monkeypatch.setattr(update, "mac_app_running", lambda: False)  # not open: nothing to restart, it says so
    assert update.restart_mac_app(said.append) and "isn't open" in said[-1]


def test_jarvis_answers_is_a_ping_on_jarvis_sock(monkeypatch):
    import update
    from jarvis.core import paths

    folder = Path(tempfile.mkdtemp(dir="/tmp"))
    monkeypatch.setattr(paths, "runtime_dir", lambda: folder)
    assert not update.jarvis_answers()  # nobody there
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(folder / "jarvis.sock"))
    server.listen(1)

    def answer():
        conn, _ = server.accept()
        with conn:
            asked = json.loads(conn.makefile("rb").readline())
            conn.sendall(json.dumps({"id": asked["id"], "ok": asked["cmd"] == "ping", "result": "pong"}).encode()
                         + b"\n")

    threading.Thread(target=answer, daemon=True).start()
    try:
        assert update.jarvis_answers()
    finally:
        server.close()
        shutil.rmtree(folder, ignore_errors=True)


# ---------- part 7: the permissions in doctor and the wizard ----------

def doctor_seen(monkeypatch, found):
    """The doctor's Mac lines with the running Jarvis answering `found` (None: not running)."""
    from jarvis import firstrun_mac

    monkeypatch.setattr(firstrun_mac, "permissions_now", lambda: found)
    monkeypatch.setattr(firstrun_mac, "low_power_check", lambda add: None)
    seen = []
    firstrun_mac.doctor_lines(lambda good, what, detail, bad: seen.append((good, what, detail)))
    return seen


def test_doctor_shows_each_permission_of_the_jarvis_app(monkeypatch):
    seen = doctor_seen(monkeypatch, {"accessibility": True, "screen_recording": False})
    assert seen[0] == (True, "permission: Accessibility", "given")
    assert not seen[1][0] and "Privacy & Security > Screen Recording" in seen[1][2]
    assert doctor_seen(monkeypatch, None) == [(False, "Mac permissions",
                                               "Jarvis isn't running: open the Jarvis app, then run doctor again")]


def test_the_wizard_opens_each_missing_permissions_page_then_restarts_jarvis(monkeypatch, capsys):
    from jarvis import firstrun_mac

    answers = iter([{"accessibility": False, "screen_recording": False},
                    {"accessibility": True, "screen_recording": True}])
    monkeypatch.setattr(firstrun_mac, "wait_for_jarvis", lambda seconds=0: next(answers))
    monkeypatch.setattr(firstrun_mac.time, "sleep", lambda s: None)
    ran, asked = [], []
    assert firstrun_mac.walk_permissions(asked.append, lambda args, **kw: ran.append(args))
    pages = [args[1] for args in ran if args[0] == "open" and args[1].startswith("x-apple")]
    assert pages == [firstrun_mac.PANES["accessibility"][2], firstrun_mac.PANES["screen_recording"][2]]
    assert len(asked) == 2  # one Enter per page
    assert ran[-2][0] == "osascript" and ran[-1] == ["open", "-b", firstrun_mac.APP_ID]  # restarted once
    assert "Both permissions are given" in capsys.readouterr().out


def test_the_wizard_has_nothing_to_open_when_both_are_given(monkeypatch):
    from jarvis import firstrun_mac

    monkeypatch.setattr(firstrun_mac, "wait_for_jarvis", lambda seconds=0: {"accessibility": True,
                                                                            "screen_recording": True})
    ran = []
    assert firstrun_mac.walk_permissions(lambda prompt: "", lambda args, **kw: ran.append(args)) and ran == []


def test_the_permissions_command_answers_only_on_a_mac(monkeypatch):
    import asyncio

    from jarvis.core import platform
    from jarvis.hands import macos
    from jarvis.ipc.commands import Commands

    monkeypatch.setattr(macos, "permissions", lambda: {"accessibility": True, "screen_recording": False})
    command = Commands.cmd_permissions
    assert asyncio.run(command(None, {}, "cli")) == {}  # Linux: nothing to say
    monkeypatch.setattr(platform, "system", lambda: "macos")
    assert asyncio.run(command(None, {}, "cli")) == {"accessibility": True, "screen_recording": False}
    assert os.environ.get("JARVIS_HOME")  # the test setup's own data folder, never yours
