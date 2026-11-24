"""Every test gets its own temporary JARVIS_HOME, so the real ~/.jarvis is never touched,
and no test can touch your desktop: every hands/ path (programs, Hyprland, uinput) is blocked."""

import pytest


@pytest.fixture(autouse=True)
def temp_jarvis_home(tmp_path, monkeypatch):
    home = tmp_path / "jarvis-home"
    monkeypatch.setenv("JARVIS_HOME", str(home))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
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
    config.set_value("brain.local_url", "http://127.0.0.1:9/v1")  # never your LM Studio (port 9: nothing listens)
    from jarvis.brain.fastpath import learned

    learned._CACHE = None  # the learned-sentence cache belongs to the previous test's data folder
    from jarvis.brain import orchestrator
    from jarvis.ipc import devices
    from jarvis.services import whatsapp_reply, whatsapp_sort

    # F146: the phone's firewall check reads ufw's files; tests see an empty folder (no ufw), never this PC's
    monkeypatch.setattr(devices, "UFW", tmp_path / "ufw")
    monkeypatch.setattr(devices, "UFW_DEFAULTS", tmp_path / "ufw-defaults")
    whatsapp_reply.FOCUS.clear()  # F2: the chat in focus is module state; it never leaks between tests
    whatsapp_sort.ME.clear()  # D131: the owner's WhatsApp names (memory only) start unknown in every test
    whatsapp_sort.ME["names"] = set()
    orchestrator._STATE["focus"].clear()
    # F126's Hindi words heard lately are module state: one test's words must never reach another's voice (the
    # v1.28 phone voice tests speak through services/speaking.py, which copies them into the voice's list)
    import sys

    from jarvis.stt import whisper

    whisper.HEARD.clear()
    if "jarvis.tts.hindi" in sys.modules:  # only if a test loaded the voice's module (it is not light)
        sys.modules["jarvis.tts.hindi"].LEARNED.clear()
    return home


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
    monkeypatch.setattr(hyprland, "SEND", lambda command: None)
    from jarvis.browser import obu

    def no_browser(args, timeout):
        """Open Browser Use in a test is a bug: say so (browser tests install their own fake)."""
        raise obu.Unavailable("tests never run open-browser-use")
    monkeypatch.setattr(obu, "RUN", no_browser)
    monkeypatch.setattr(obu, "LAUNCH", lambda args: None)
    obu._SCAN.update(at=0.0, rows=[])
    monkeypatch.setattr(keymouse, "_mouse", no_mouse)
    from jarvis.actions import inbox

    def no_watcher(args, **kwargs):
        """The notification watcher (dbus-monitor) is a desktop program: never started by a test."""
        raise tools.Unavailable("tests never watch desktop notifications")
    monkeypatch.setattr(inbox, "LAUNCH", no_watcher)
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
