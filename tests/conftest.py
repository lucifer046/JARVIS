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
    # tests must never play sound through your speakers: start every test with the voice off
    from jarvis.core import config, paths

    paths.ensure()
    config.write_default_file()
    config.set_value("voice.enabled", False)
    config.set_value("companion.enabled", False)  # and never open windows on your desktop
    config.set_value("brain.enabled", False)  # and never ask the cloud brain (brain tests turn it on with a fake)
    config.set_value("brain.local_url", "http://127.0.0.1:9/v1")  # never your LM Studio (port 9: nothing listens)
    from jarvis.brain.fastpath import learned

    learned._CACHE = None  # the learned-sentence cache belongs to the previous test's data folder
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
    monkeypatch.setattr(keymouse, "_mouse", no_mouse)
    yield
    timers.stop()  # a test that started timers must not leave countdown threads behind
    # a Conversation registers these hooks; one left over would point at a finished test's event loop
    from jarvis.actions import builtin

    builtin.SETTING_HOOKS.clear()
    timers.ON_DUE.clear()
