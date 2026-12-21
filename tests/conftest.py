"""Every test gets its own temporary JARVIS_HOME, so the real ~/.jarvis is never touched,
and no test can touch your desktop: every hands/ path (programs, Hyprland, uinput) is blocked."""

import os
import shutil
import sys
import tempfile
import time

import pytest


def pytest_configure(config):
    """The made-up calendars, day plans and timers in the tests are written in Indian time (IST): run every test in
    it, so a machine set to another zone gives the same answers (GitHub's runner is in UTC: 10:00 IST read 04:30).
    Set before any test file is imported, since some modules read the zone when they load."""
    os.environ["TZ"] = "Asia/Kolkata"
    time.tzset()


@pytest.fixture(autouse=True)
def temp_jarvis_home(tmp_path, monkeypatch, request):
    home = tmp_path / "jarvis-home"
    monkeypatch.setenv("JARVIS_HOME", str(home))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    if sys.platform == "darwin" and "linux_only" in request.keywords:
        pytest.skip("Linux behaviour read from Linux's own files (/proc, sysfs, systemd): GitHub's Linux runs it")
    if sys.platform == "darwin" and "real_mac" not in request.keywords:  # real_mac: the few that read the real Mac
        _off_the_real_mac(tmp_path, monkeypatch, request)
    # installed apps are read from here, so tests see the same (empty) app list on every machine
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path / "data-dirs"))
    # browser profiles are read from here: never your real Chrome profiles (tests write fake ones)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    # tests must never play sound through your speakers: start every test with the voice off
    from jarvis.core import config, paths

    # never your real API keys from the system keyring: a test that needs a key sets it in the environment
    monkeypatch.setattr(config, "_from_keyring", lambda name: None)
    paths.ensure()
    config.write_default_file()
    config.set_value("voice.enabled", False)
    config.set_value("companion.enabled", False)  # and never open windows on your desktop
    config.set_value("brain.enabled", False)  # and never ask the cloud brain (brain tests turn it on with a fake)
    # F324: any free port, never the real Jarvis's web UI port (28653): a test's Jarvis took it while the real one
    # restarted on 12-06, and the restarted Jarvis came back on another port its open page couldn't find. (The phone
    # listener is off in tests; test_phone_server.py gives it port 0 itself.)
    config.set_value("ui.port", 0)
    from jarvis.brain import chat_api

    monkeypatch.setattr(chat_api, "GROQ_URL", "http://127.0.0.1:9/v1")  # never the real Groq (port 9: nothing listens)
    from jarvis.services import whatsapp_auto

    # D330: auto sends wait at a person's pace; tests never sleep (test_whatsapp_safety.py checks the pace)
    async def no_wait(seconds):
        return None

    monkeypatch.setattr(whatsapp_auto, "pause", no_wait)

    # D336: a reply by itself is first read by one more Claude request; tests pass it unless they test that check
    # (test_whatsapp_involvement.py replaces this with its own fake)
    async def reviewed(group, item):
        return ""

    monkeypatch.setattr(whatsapp_auto, "review", reviewed)
    # D337: a sorting answer that leaves new messages out is asked about once more; older tests' fake answers leave
    # messages out on purpose and count the requests, so the second ask is off unless a test switches it back on
    from jarvis.services import whatsapp_sort

    monkeypatch.setattr(whatsapp_sort, "left_out", lambda ids, items: [])
    from jarvis.hands import desktop, hyprland

    # P0: every test runs against the Hyprland backend (and its fake socket), on any machine or CI runner
    monkeypatch.setattr(desktop, "BACKEND", {"module": hyprland, "name": "hyprland"})
    from jarvis.hands import claude_sessions

    # never your real Claude Code sessions (F185): an empty ~/.claude of the test's own
    monkeypatch.setattr(claude_sessions, "home", lambda: tmp_path / "claude-home" / ".claude")
    from jarvis.hands import antigravity_sessions, codex_sessions, coding_agents

    # nor your real Codex sessions or running agents (D195): no processes, an empty ~/.codex
    monkeypatch.setattr(codex_sessions, "home", lambda: tmp_path / "claude-home" / ".codex")
    monkeypatch.setattr(antigravity_sessions, "home", lambda: tmp_path / "claude-home" / ".gemini" / "agy")
    monkeypatch.setattr(coding_agents, "processes", lambda: [])
    from jarvis.actions import agents

    # the agent used last, talk mode and a question Jarvis said belong to the previous test
    agents.STATE.update(last="", talk="", asked=("", 0.0))
    from jarvis.services import delivery

    # D198: what the delivery router held belongs to the previous test
    delivery.STATE.update(held=[], why="", focus_over=False, notes_at=0.0)
    # F271: never a real call check (pw-dump, the browser) from a test; test_delivery.py tests the real one
    delivery.CALL.update({"with": "", "last": "", "since": 0.0, "user": ""})
    monkeypatch.setattr(delivery, "call_with", lambda: "")
    from jarvis.actions import share

    # F228: a screen share a test left on would hold every later test's spoken line ("sharing your screen")
    share.STATE.update(sharing=None, dnd_set=False, starting=False, stop=False)
    from jarvis.actions import sysadmin
    from jarvis.services import watch_jobs

    watch_jobs.AGENTS.clear()  # and what the background watchers remember
    watch_jobs.JOBS.update(files=None, pending={}, terminals={})
    watch_jobs.BATTERY.update(rates=[], said=set())
    watch_jobs.HEALTH.update(checked=0.0, misses=0, down=False, brain=0.0)
    monkeypatch.setattr(watch_jobs, "online", lambda: True)  # never a real connection from a test
    watch_jobs.SECURITY.update(usb=None, ports=None, away_since=0.0, checked=0.0, unlocks=0)
    monkeypatch.setattr(watch_jobs, "USB", tmp_path / "usb")  # never this PC's devices, ports or journal
    monkeypatch.setattr(sysadmin, "NET_TABLES", (tmp_path / "tcp", tmp_path / "tcp6"))
    monkeypatch.setattr(watch_jobs, "failed_unlocks", lambda since: 0)
    from jarvis.actions import calendar

    # the calendars fetched, the reminder said and the snoozes of the previous test (v1.41)
    calendar.forget()
    calendar.LAST.update(key="", title="", at=0.0, start=0.0)
    calendar.SNOOZED.clear()
    from jarvis.actions import routines

    monkeypatch.setattr(routines, "POWER_SUPPLY", tmp_path / "power_supply")  # never this laptop's battery
    monkeypatch.setattr(watch_jobs, "downloads", lambda: tmp_path / "Downloads")  # never your real Downloads
    from jarvis.brain.fastpath import learned

    learned._CACHE = None  # the learned-sentence cache belongs to the previous test's data folder
    from jarvis.brain import orchestrator
    from jarvis.ipc import devices
    from jarvis.services import whatsapp_notes, whatsapp_reply, whatsapp_sort

    # F146: the phone's firewall check reads ufw's files; tests see an empty folder (no ufw), never this PC's
    monkeypatch.setattr(devices, "UFW", tmp_path / "ufw")
    monkeypatch.setattr(devices, "UFW_DEFAULTS", tmp_path / "ufw-defaults")
    whatsapp_reply.FOCUS.clear()  # F2: the chat in focus is module state; it never leaks between tests
    whatsapp_notes.EMPTY.clear()  # F514: a group one test read empty must not be skipped in the next test
    whatsapp_notes.DECIDED["items"] = None  # D336: the decisions are read again from this test's data folder
    whatsapp_sort.ME.clear()  # D131: the owner's WhatsApp names (memory only) start unknown in every test
    whatsapp_sort.ME["names"] = set()
    orchestrator._STATE["focus"].clear()
    # F126's Hindi words heard lately are module state: one test's words must never reach another's voice
    from jarvis.stt import whisper

    whisper.HEARD.clear()
    if "jarvis.tts.hindi" in sys.modules:
        sys.modules["jarvis.tts.hindi"].LEARNED.clear()
    from jarvis.actions import day

    day.forget_loaded()  # v1.35: today's totals belong to the previous test's data folder
    day.LAST_SAID.update(kind="", at=0.0)  # and so does the last nudge ("not now")
    return home


def _off_the_real_mac(tmp_path, monkeypatch, request) -> None:
    """F389/F396 (12-12, the first Mac run): on a Mac the tests reached the real machine. The XDG folders above are
    read only on Linux, so Chrome's real link to Open Browser Use was overwritten, the real apps and profiles were
    read, and 210 tests failed. Every test runs as on Linux (the Mac tests set "macos" themselves, with their own
    fakes), with a home folder of its own. Linux is untouched: this runs only on a Mac."""
    from jarvis.core import platform

    monkeypatch.setattr(platform, "system", lambda: "linux")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))  # Path.home(): ~/Library, ~/Applications, Chrome's folder
    # F527 (12-21, the 0.1.49 Mac run): the terminal (D334) runs commands in the home folder; one that doesn't exist
    # made every command fail as "no such program or file". A real home always exists
    (tmp_path / "home").mkdir(exist_ok=True)
    # a Mac's pytest folder (/private/var/folders/…/pytest-of-…/…) makes jarvis.sock longer than the 104 characters
    # a socket's path may have; a short folder of the test's own instead
    run = tempfile.mkdtemp(prefix="jt", dir="/tmp")
    monkeypatch.setenv("XDG_RUNTIME_DIR", run)
    request.addfinalizer(lambda: shutil.rmtree(run, ignore_errors=True))


@pytest.fixture(autouse=True)
def no_desktop(monkeypatch):
    """Block every way hands/ reaches the machine. Tests that need hands install their own fakes."""
    from jarvis.hands import hyprland, keymouse, timers, tools

    def refuse(args, timeout, stdin):
        """A real command in a test is a bug: fail loudly."""
        raise tools.Unavailable(f"tests never run desktop programs ({args[0]})")

    def no_mouse():
        """No virtual mouse in tests."""
        raise tools.Unavailable("tests never create a virtual mouse")

    monkeypatch.setattr(tools, "EXEC", refuse)
    # never the real Claude CLI: it costs your plan's usage. Brain tests use tests/fake_claude.py
    from jarvis.brain.claude import agent

    monkeypatch.setattr(agent, "CLAUDE", ["false"])
    # F301: the watcher's study judge never asks in the background (it would fail on "false" and rest the brain);
    # tests/test_study_mode.py calls it with a fake answer
    from jarvis.services import study_judge

    monkeypatch.setattr(study_judge, "start", lambda seen, now=None: None)
    monkeypatch.setattr(hyprland, "SEND", lambda command: None)
    from jarvis.browser import obu

    def no_browser(args, timeout):
        """Open Browser Use in a test is a bug: say so (browser tests install their own fake)."""
        raise obu.Unavailable("tests never run open-browser-use")
    monkeypatch.setattr(obu, "RUN", no_browser)
    monkeypatch.setattr(obu, "LAUNCH", lambda args: None)
    monkeypatch.setattr(obu, "HYPRCTL", lambda args: "")  # F326: no Hyprland windows, never a real focus change
    obu._SCAN.update(at=0.0, rows=[])
    monkeypatch.setattr(keymouse, "_mouse", no_mouse)
    from jarvis.actions import inbox

    def no_watcher(args, **kwargs):
        """The notification watcher (dbus-monitor) is a desktop program: never started by a test."""
        raise tools.Unavailable("tests never watch desktop notifications")
    monkeypatch.setattr(inbox, "LAUNCH", no_watcher)
    from jarvis.hands import system

    def no_block(args, **kwargs):
        """No-lock's sleep block (systemd-inhibit) changes the machine: never started by a test (D188)."""
        raise tools.Unavailable("tests never block sleep")
    monkeypatch.setattr(system, "LAUNCH", no_block)
    from jarvis.ipc import reader

    def no_window(args):
        """The answer reader is a real browser window (D214): never opened by a test."""
        raise tools.Unavailable("tests never open the answer reader")
    monkeypatch.setattr(reader, "LAUNCH", no_window)
    from jarvis import firstrun

    def no_app(args, **kwargs):
        """F397: the first run opens the Jarvis app on a Mac: never from a test."""
        raise tools.Unavailable("tests never open the Jarvis app")
    monkeypatch.setattr(firstrun, "OPEN_APP", no_app)
    yield
    timers.stop()  # a test that started timers must not leave countdown threads behind
    # a Conversation registers these hooks; one left over would point at a finished test's event loop
    from jarvis.actions import builtin

    builtin.SETTING_HOOKS.clear()
    timers.ON_DUE.clear()
    # the routines loop hands the actions layer the brain and a speaker (v1.25); never left over for the next test
    from jarvis.actions import research, routines

    research.ASK, routines.CHECK_STEP = None, None
    research.ON_DONE.clear()
    # v1.30 / F49: the daemon wires the screen agent into sharing and a speaker into long actions
    from jarvis.actions import registry, share

    share.VISION["pick"], registry.PROGRESS["say"] = None, None
    from jarvis.core import tasks

    tasks._TASKS.clear()  # background tasks are module state (v1.26)
    tasks.ON_FINISH.clear()  # and the phone listener's alert hook (v1.28)
    from jarvis.ipc import devices

    devices.REVOKED.clear()  # v1.28: a phone server's hook would point at a finished test's event loop
    devices._STATE.update(code="", until=0.0, nonces={})
    devices.DeviceCommands.PHONE["server"] = None
    from jarvis.services import controls

    controls.PHONE.update(switch=None, forget=None)
    tasks._STATE["file"] = None  # and the list is read again from the next test's data folder


# ---------- coding agents (v1.34, D195): fakes shared by the agent tests ----------

@pytest.fixture
def fake(monkeypatch):
    """A fake desk (tests/fake_agents.py): Claude Code idle in site and Codex in Jarvis, each in its own terminal
    window; starting a job opens a fake terminal. No process, window or key of yours is touched."""
    from jarvis.actions import agent_jobs
    from tests.fake_agents import FakeDesk

    monkeypatch.setattr(agent_jobs, "TRUST_DRAWN_S", 0)  # no real TUI to wait for
    monkeypatch.setattr(agent_jobs, "TRUST_TAKEN_S", 0.3)
    monkeypatch.setattr(agent_jobs, "AGY_TRUST_FIRST_S", 0)
    monkeypatch.setattr(agent_jobs, "AGY_TRUST_EVERY_S", 0.05)
    monkeypatch.setattr(agent_jobs, "AGY_TRUST_MAX_S", 0.3)
    return FakeDesk(monkeypatch)


@pytest.fixture
def sessions(monkeypatch):
    """A fake ~/.claude with live processes (pids under 900 run; their start times match), and no other agents."""
    from jarvis.hands import claude_sessions, coding_agents

    monkeypatch.setattr(coding_agents, "started", lambda pid: "77" if pid < 900 else "")
    monkeypatch.setattr(coding_agents, "has_tty", lambda pid: True)
    return claude_sessions.home()
