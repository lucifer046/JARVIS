"""No-lock mode and the screensaver (D188): the flag the idle plugin reads, the sleep block that ends by itself,
the reminder at the end, closing the screensaver before Jarvis uses the screen, and the words that reach it.

Nothing here touches your desktop: the sleep block is a harmless Python process that only looks like one (so the
"is it really ours?" check is tested for real), Hyprland is a fake, and the runner records instead of running.
"""

import asyncio
import os
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from jarvis.actions import system as system_actions  # noqa: F401  (importing registers them)
from jarvis.actions.gate import Gate
from jarvis.actions.registry import Action
from jarvis.brain.claude import tools as claude_tools
from jarvis.brain.fastpath import rules
from jarvis.hands import hyprland, system, timers, tools
from tests.test_hands import FakeHyprland, FakeRunner

pytestmark = pytest.mark.linux_only  # F396: reads Linux's own files; GitHub's Linux runs it


@pytest.fixture
def blocks(monkeypatch):
    """Sleep blocks as harmless Python processes in their own session whose command line names systemd-inhibit and
    the No-lock owner, like the real one. Yields the started processes; any left running are ended after the test."""
    started: list[subprocess.Popen] = []

    def launch(args, **kwargs):
        """Start the look-alike; the real arguments ride along so the test can check them."""
        assert args[0] == "systemd-inhibit" and kwargs.get("start_new_session")
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", *args],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        started.append(proc)
        # just after the fork, /proc/<pid>/cmdline still shows pytest's own command, and Jarvis rightly refuses to
        # end a process that isn't its block; wait until the look-alike is really running (a flaky test otherwise)
        cmdline = f"/proc/{proc.pid}/cmdline"
        tools.wait_for(lambda: b"systemd-inhibit" in open(cmdline, "rb").read(), 2.0)
        return proc

    monkeypatch.setattr(system, "LAUNCH", launch)
    monkeypatch.setattr(tools, "have", lambda program: True)
    # D321: Omarchy's Stay awake answers "off" (yours isn't on); its commands are recorded, never run
    monkeypatch.setattr(tools, "EXEC", FakeRunner({"omarchy-toggle-idle status": '{"enabled":false}'}))
    yield started
    for proc in started:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def run(coro):
    """Run one coroutine to the end."""
    return asyncio.run(coro)


# ---------- the mode itself ----------

def test_on_writes_the_flag_starts_the_block_and_sets_the_end_reminder(blocks):
    until = system.set_no_lock(True, hours=2)
    assert abs(until - (time.time() + 7200)) < 2 and system.no_lock_until() == until
    first, pid = system.no_lock_file().read_text().split()
    assert int(first) == int(until) and int(pid) == blocks[0].pid
    # the block: sleep and the lid only (an idle block would stop the screensaver), and it ends by itself
    args = blocks[0].args
    assert "--what=sleep:handle-lid-switch" in args and f"--who={system.NO_LOCK_WHO}" in args and args[-1] == "7200"
    assert [t.due for t in timers.pending()] == [until]
    assert "locks and sleeps normally again" in timers.pending()[0].text


def test_off_ends_the_block_removes_the_flag_and_the_reminder(blocks):
    system.set_no_lock(True, hours=1)
    assert system.set_no_lock(False) == 0.0
    assert blocks[0].wait(timeout=3) is not None  # the look-alike block was ended
    assert not system.no_lock_file().exists() and system.no_lock_until() == 0.0
    assert timers.pending() == []


def test_on_again_starts_the_hours_over_with_one_block_and_one_reminder(blocks):
    system.set_no_lock(True, hours=1)
    until = system.set_no_lock(True, hours=3)
    assert blocks[0].wait(timeout=3) is not None and blocks[1].poll() is None
    assert [t.due for t in timers.pending()] == [until]


def test_a_process_id_that_is_no_longer_our_block_is_never_killed(blocks, monkeypatch):
    """After a restart the number in the flag may belong to another program by now: it is left alone."""
    killed = []
    monkeypatch.setattr(system.os, "killpg", lambda pid, sig: killed.append(pid))
    system.no_lock_file().parent.mkdir(parents=True, exist_ok=True)
    system.no_lock_file().write_text(f"{int(time.time()) + 600}\n{os.getpid()}\n")  # this test itself
    system.set_no_lock(False)
    assert killed == [] and not system.no_lock_file().exists()


def test_a_passed_end_time_or_a_broken_flag_counts_as_off():
    system.no_lock_file().parent.mkdir(parents=True, exist_ok=True)
    system.no_lock_file().write_text(f"{int(time.time()) - 5}\n123\n")
    assert system.no_lock_until() == 0.0
    system.no_lock_file().write_text("abc\n")
    assert system.no_lock_until() == 0.0


def test_a_dry_run_only_says_what_it_would_do(blocks, monkeypatch):
    monkeypatch.setattr(tools, "DRY_RUN", [])
    assert system.set_no_lock(True, hours=1) == 0.0
    assert "no-lock on for 1 h" in tools.DRY_RUN[0] and "systemd-inhibit" in tools.DRY_RUN[0]
    assert blocks == [] and not system.no_lock_file().exists()


def test_sleep_you_ask_for_ends_no_lock_first_and_lock_still_locks(blocks, monkeypatch):
    system.set_no_lock(True, hours=1)
    runner = FakeRunner({})
    monkeypatch.setattr(tools, "EXEC", runner)
    system.power("lock")  # you asked: it locks, and No-lock stays on
    assert system.no_lock_until() > 0
    system.power("sleep")  # the block would refuse the sleep you asked for
    assert system.no_lock_until() == 0.0
    calls = [line for line, _ in runner.calls]
    assert calls[0] == "omarchy-system-lock" and calls[-1] == "systemctl suspend"
    assert "omarchy-toggle-idle allow-idle" in calls  # No-lock's Stay awake ended before the sleep


def test_no_lock_uses_omarchys_stay_awake_and_leaves_yours_alone(blocks, monkeypatch):
    """D321 (owner, 12-17): No-lock relied on a guard line put by hand into the idle plugin, missing on a new system.
    It now turns on Omarchy's own Stay awake, with a systemd timer of its own to end it; one you had on already is
    never turned off; one a reboot left on past the end goes off at Jarvis's next start."""
    runner = FakeRunner({"omarchy-toggle-idle status": '{"enabled":false}'})
    monkeypatch.setattr(tools, "EXEC", runner)
    system.set_no_lock(True, hours=1)
    calls = [line for line, _ in runner.calls]
    assert calls[:2] == ["omarchy-toggle-idle status", "omarchy-toggle-idle stay-awake"]
    assert calls[2].startswith("systemd-run --user --unit=jarvis-no-lock-end --on-active=3600 --collect")
    assert "omarchy-toggle-idle allow-idle" in calls[2] and system._awake_marker().exists()
    runner.calls.clear()
    system.set_no_lock(False)
    assert [line for line, _ in runner.calls] == ["systemctl --user stop jarvis-no-lock-end.timer",
                                                  "omarchy-toggle-idle allow-idle"]
    assert not system._awake_marker().exists()
    # your own Stay awake: left on, before and after
    mine = FakeRunner({"omarchy-toggle-idle status": '{"enabled":true}'})
    monkeypatch.setattr(tools, "EXEC", mine)
    system.set_no_lock(True, hours=1)
    system.set_no_lock(False)
    assert [line for line, _ in mine.calls] == ["omarchy-toggle-idle status"]
    # a reboot in the middle: the marker's time has passed, so the next start turns it off (once)
    system._awake_marker().write_text(f"{int(time.time()) - 5}\n")
    assert system.end_stay_awake_if_over() and not system.end_stay_awake_if_over()
    assert mine.calls[-1][0] == "omarchy-toggle-idle allow-idle"
    system._awake_marker().write_text(f"{int(time.time()) + 600}\n")  # still in its time: left on
    assert not system.end_stay_awake_if_over()


# ---------- the screensaver ----------

SAVER = {"address": "0xs", "class": "org.omarchy.screensaver", "title": "screensaver",
         "workspace": {"name": "special:screensaver"}, "mapped": True, "focusHistoryID": 0}


class SaverHyprland(FakeHyprland):
    """The fake compositor with the screensaver up, which closes when asked to, and a lock state."""

    def __init__(self, locked: bool = False):
        """The two usual windows, the screensaver over them."""
        super().__init__()
        self.clients.append(dict(SAVER))
        self.locked = locked

    def __call__(self, command: str) -> str:
        """Answer "locked" and the close of the screensaver; the rest as the usual fake."""
        if command == "j/locked":
            return '{"locked": %s}' % ("true" if self.locked else "false")
        if command.startswith("dispatch hl.dsp.window.close") and "0xs" in command:
            self.sent.append(command)
            self.clients = [c for c in self.clients if c["address"] != "0xs"]
            return "ok"
        return super().__call__(command)


@pytest.fixture
def saver(monkeypatch):
    """The screensaver is up; programs are recorded, not run."""
    fake = SaverHyprland()
    monkeypatch.setattr(hyprland, "SEND", fake)
    monkeypatch.setattr(hyprland, "_LUA", {"works": None})
    monkeypatch.setattr(hyprland, "CLOSE_ANIMATION_S", 0)
    runner = FakeRunner({})
    monkeypatch.setattr(tools, "EXEC", runner)
    monkeypatch.setattr(tools, "have", lambda program: True)
    return SimpleNamespace(hypr=fake, runner=runner)


def test_the_screensaver_is_closed_and_the_screens_turned_on(saver):
    assert hyprland.wake_screen() is True
    assert not any(c["address"] == "0xs" for c in saver.hypr.clients)
    assert [line for line, _ in saver.runner.calls] == ["omarchy-system-wake"]
    assert hyprland.wake_screen() is False  # nothing left to close: nothing is sent or run
    assert len(saver.runner.calls) == 1


def test_a_locked_screen_stays_locked(saver):
    saver.hypr.locked = True
    assert hyprland.wake_screen() is False
    assert any(c["address"] == "0xs" for c in saver.hypr.clients) and saver.runner.calls == []


def test_no_hyprland_is_no_error():
    assert hyprland.wake_screen() is False  # the tests' Hyprland answers nothing


def test_the_gate_closes_the_screensaver_before_screen_actions_only(monkeypatch):
    woken = []
    monkeypatch.setattr(hyprland, "wake_screen", lambda: woken.append(1) or False)
    gate = Gate()
    run(gate.submit(Action("windows.list", {}, "text")))
    assert woken == [1]
    run(gate.submit(Action("timer.list", {}, "text")))
    assert woken == [1]  # a timer question needs no screen


def test_the_gate_tells_the_uis_when_no_lock_changes(blocks):
    events = []
    gate = Gate(lambda event, **data: events.append((event, data)))
    outcome = run(gate.submit(Action("session.no_lock", {"on": True, "hours": 1}, "text")))
    assert outcome.status == "done" and "No-lock is on until" in outcome.message
    settings = [data for event, data in events if event == "setting"]
    assert settings[-1]["key"] == "no_lock" and settings[-1]["value"] == system.no_lock_until() > 0
    run(gate.undo())  # undo turns it off again, and says so too
    assert system.no_lock_until() == 0.0
    assert [data for event, data in events if event == "setting"][-1]["value"] == 0.0


# ---------- the words that reach it ----------

@pytest.mark.parametrize("text, on", [("turn on no lock", True), ("no lock mode off", False),
                                      ("switch off no lock mode", False), ("nolock on", True)])
def test_the_instant_rule(text, on):
    assert rules.match(text) == ("session.no_lock", {"on": on})


def test_claude_power_tool_maps_no_lock():
    assert claude_tools._power({"op": "no_lock", "on": False}) == ("session.no_lock", {"on": False})
    assert claude_tools._power({"op": "no_lock", "hours": 2}) == ("session.no_lock", {"on": True, "hours": 2})


# ---------- the phone's toggle tiles (D190) ----------

def test_quick_state_reads_sound_mic_and_music_and_says_null_when_it_cannot_tell(monkeypatch):
    from jarvis.hands import media
    from jarvis.ipc.commands import Commands

    monkeypatch.setattr(media, "audio", lambda device: (40, device == media.MIC))
    monkeypatch.setattr(media, "playing", lambda: True)
    found = run(Commands.cmd_quick_state(None, {}, "remote:x"))
    assert found == {"speaker_muted": False, "mic_muted": True, "playing": True}

    def broken(*args):
        """No sound server, no session bus."""
        raise tools.Unavailable("pactl isn't installed")
    monkeypatch.setattr(media, "audio", broken)
    monkeypatch.setattr(media, "playing", broken)
    found = run(Commands.cmd_quick_state(None, {}, "remote:x"))
    assert found == {"speaker_muted": None, "mic_muted": None, "playing": None}


def test_the_phone_may_ask_quick_state_and_the_default_list_has_no_pairs():
    from jarvis.core import config
    from jarvis.ipc import phone

    assert "quick_state" in phone.PHONE_OK
    words = [b["text"] for b in config.get("phone.quick_buttons")]
    assert not {"mute", "unmute", "play", "pause"} & set(words)

