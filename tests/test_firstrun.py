"""The first-run wizard and the full doctor (v1.29, D240): scripted answers walk the steps; the keys go to
secrets.env (0600); a done step is offered again only on request; the new doctor checks say what is missing.
No sound is recorded or played, no service is started, nothing reaches the network."""

import os
import shutil
import stat
import subprocess
import sys
import types
from pathlib import Path

import numpy as np
import pytest

from jarvis import firstrun
from jarvis.core import config, paths
from jarvis.stt import repair

ROOT = Path(__file__).resolve().parents[1]


def answers(*replies):
    """An `ask` that gives these replies in order (and records the questions)."""
    queue, asked = list(replies), []

    def ask(question=""):
        asked.append(question)
        return queue.pop(0)

    ask.asked = asked
    return ask


def test_the_wizard_sets_your_name_words_and_level():
    ask = answers("", "Asha", "Rekha, PR team", "", "free")
    assert firstrun.cmd_first_run(ask, steps=("you", "safety"), full=True) == 0
    assert config.get("user.name") == "Asha" and config.get("safety.level") == "free"
    assert {"Rekha", "PR team"} <= set(repair.vocabulary())
    assert set(firstrun.load_done()) == {"you", "safety"}


def test_a_done_step_is_skipped_unless_asked_again():
    firstrun.cmd_first_run(answers("", "", "", "", "ask"), steps=("you", "safety"), full=True)
    ask = answers("", "")  # Enter at "again?" = no, for both
    firstrun.cmd_first_run(ask, steps=("you", "safety"), full=True)
    assert all("again?" in q for q in ask.asked) and config.get("safety.level") == "ask"


def test_skip_and_quit():
    ask = answers("s", "q")
    assert firstrun.cmd_first_run(ask, steps=("you", "safety", "start"), full=True) == 0
    assert firstrun.load_done() == {} and len(ask.asked) == 2


def test_the_keys_are_saved_privately_and_enter_keeps_them():
    secrets = iter(["aai-key", "gsk-key"])
    assert firstrun._keys(answers(), lambda prompt: next(secrets))
    assert config.secret("ASSEMBLYAI_API_KEY") == "aai-key" and config.secret("GROQ_API_KEY") == "gsk-key"
    assert stat.S_IMODE(paths.secrets_file().stat().st_mode) == 0o600
    firstrun._keys(answers(), lambda prompt: "")  # Enter: both kept
    assert config.secret("GROQ_API_KEY") == "gsk-key"
    config.set_secret("GROQ_API_KEY", "")  # an empty value removes a key
    assert config.secret("GROQ_API_KEY") is None and config.secret("ASSEMBLYAI_API_KEY") == "aai-key"


def test_a_quiet_microphone_is_said(monkeypatch, capsys):
    fake = types.SimpleNamespace(rec=lambda frames, **kw: np.zeros((frames, 1), np.int16), wait=lambda: None)
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    assert not firstrun._microphone(answers(""), None)
    assert "very quiet" in capsys.readouterr().out or "no audio" in capsys.readouterr().out


def test_no_service_means_start_it_by_hand(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(firstrun.Path, "home", lambda: tmp_path)
    assert not firstrun._start(answers(), None)
    assert "jarvis" in capsys.readouterr().out


@pytest.mark.parametrize(("keys", "status"), [((), firstrun.BAD), (("GROQ_API_KEY",), firstrun.WARN),
                                              (("GROQ_API_KEY", "ASSEMBLYAI_API_KEY"), firstrun.OK)])
def test_the_hearing_keys_check(monkeypatch, keys, status):
    monkeypatch.setattr(config, "secret", lambda name: "x" if name in keys else None)
    checks = []
    firstrun.ship_checks(lambda good, what, detail, bad=firstrun.BAD: checks.append(
        (firstrun.OK if good else bad, what, detail)))
    found = next(c for c in checks if c[1] == "hearing keys")
    assert found[0] == status
    assert {"Claude (the brain)", "microphone", "web UI built", "Jarvis service", "free disk space", "memory model",
            "updates"} <= {c[1] for c in checks}


@pytest.mark.skipif(not (shutil.which("bash") and shutil.which("pacman")), reason="install.sh is for Arch (pacman)")
def test_install_sh_works_without_the_user_variable():
    """F325 (12-06): building the container image ran install.sh where $USER isn't set (no login), and `set -u`
    stopped it at the input-group step. Its dry run (prints, runs nothing) now goes through without $USER."""
    env = {k: v for k, v in os.environ.items() if k != "USER"}
    done = subprocess.run(["bash", str(ROOT / "install.sh"), "--dry-run", "--no-wizard"], env=env,
                          capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr[-300:]
    assert "unbound variable" not in done.stderr


def test_the_key_step_does_not_go_on_without_any_key(capsys):
    """F330: with no key Jarvis is deaf, so the step asks again; s skips on purpose and the step stays unfinished."""
    typed = iter(["", "", "", "gsk-test-groq"])  # round 1: Enter twice (nothing); round 2: only the Groq key
    assert firstrun._keys(answers(""), lambda prompt: next(typed))
    assert "can't hear you" in capsys.readouterr().out
    from jarvis.core import config

    config.set_secret("GROQ_API_KEY", "")
    assert not firstrun._keys(answers("s"), lambda prompt: "")


def test_a_file_picker_that_points_at_a_removed_program_is_found(monkeypatch, tmp_path):
    """F331 (seen on another computer): the portal settings still named a removed file manager, so Chrome's "Load
    unpacked" picker never opened. Doctor names the line and the fix; the GNOME picker with GDK_BACKEND set too."""
    mine, system, portals = tmp_path / "mine", tmp_path / "system", tmp_path / "portals"
    for folder in (mine, system, portals):
        folder.mkdir()
    monkeypatch.setattr(firstrun, "PORTAL_CONFIGS", (mine, system))
    monkeypatch.setattr(firstrun, "PORTALS", portals)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "Hyprland")
    monkeypatch.delenv("GDK_BACKEND", raising=False)
    assert firstrun.file_picker()[0]  # no settings at all: the default
    (portals / "gtk.portal").write_text("[portal]\n")
    (system / "hyprland-portals.conf").write_text("[preferred]\ndefault=hyprland;gtk\n"
                                                   "org.freedesktop.impl.portal.FileChooser=gonefm;gtk\n")
    good, detail = firstrun.file_picker()
    assert not good and "'gonefm'" in detail and "FileChooser=gtk" in detail
    (mine / "hyprland-portals.conf").write_text("[preferred]\norg.freedesktop.impl.portal.FileChooser=gtk\n")
    assert firstrun.file_picker() == (True, "gtk")  # your own file wins over the system's
    (portals / "gnome.portal").write_text("[portal]\n")
    (mine / "hyprland-portals.conf").write_text("[preferred]\norg.freedesktop.impl.portal.FileChooser=gnome;gtk\n")
    monkeypatch.setenv("GDK_BACKEND", "wayland,x11,*")
    assert "UnsetEnvironment=GDK_BACKEND" in firstrun.file_picker()[1]


def test_the_short_wizard_asks_only_what_jarvis_needs(monkeypatch, capsys):
    """D252: no "Enter to start" before each step; the name comes from the account; the voice and the safety level
    keep their defaults and are said in one line. Only the keys and the mic's Enter are asked here."""
    monkeypatch.setattr(firstrun, "account_name", lambda: "Rekha Verma")
    monkeypatch.setattr(firstrun, "_microphone", lambda ask, secret: bool(ask("  Press Enter: ")) or True)
    monkeypatch.setitem(firstrun.WIZARD, "microphone", firstrun._microphone)
    ask, typed = answers(""), iter(["gsk-test-groq", ""])
    steps = ("keys", "microphone", "name", "defaults")
    assert firstrun.cmd_first_run(ask, lambda prompt: next(typed), steps=steps) == 0
    assert len(ask.asked) == 1 and config.get("user.name") == "Rekha Verma"
    assert config.get("safety.level") == "task" and "Settings" in capsys.readouterr().out
    # a second run passes over what was done, asking nothing
    again = answers()
    assert firstrun.cmd_first_run(again, lambda prompt: "", steps=steps) == 0 and again.asked == []
    assert set(firstrun.STEPS) - {"voice", "safety", "you"} == set(firstrun.STEPS)  # not in the short wizard


def test_the_name_is_asked_only_when_the_account_has_none(monkeypatch):
    monkeypatch.setattr(firstrun, "account_name", lambda: "")
    ask = answers("Rahul")
    assert firstrun._name(ask, None) and config.get("user.name") == "Rahul" and len(ask.asked) == 1
    ask = answers()
    assert firstrun._name(ask, None) and ask.asked == []  # set now: just a hello


def test_a_closed_uinput_says_how_to_open_it(monkeypatch):
    """F463 (12-17 22:07): after a fresh install clicks failed "no permission": install.sh had added you to `input`
    a second before Jarvis started, and a new group only comes with the next login. The rule now also gives the
    person at the screen access at once (uaccess), and the message says which step is missing."""
    import grp
    from types import SimpleNamespace

    from jarvis.core import platform

    script = (ROOT / "install.sh").read_text(encoding="utf-8")
    assert 'TAG+="uaccess"' in script and 'GROUP="input"' in script
    monkeypatch.setenv("USER", "rahul")
    monkeypatch.setattr(grp, "getgrnam", lambda name: SimpleNamespace(gr_mem=["rahul"], gr_gid=992))
    monkeypatch.setattr(platform.os, "getgroups", lambda: [1000, 998])
    assert platform.uinput_fix().startswith("log out and back in once")
    monkeypatch.setattr(grp, "getgrnam", lambda name: SimpleNamespace(gr_mem=[], gr_gid=992))
    assert platform.uinput_fix() == "run install.sh, then log out and back in once"
