"""Jarvis's keyboard shortcuts (D218): checked, written to keys.lua, loaded in Hyprland live, changed from Settings,
and "show the answer" by voice. No real Hyprland: its replies are faked, and keys.lua lands in the test JARVIS_HOME."""

import asyncio
from types import SimpleNamespace

import pytest

from jarvis.actions import policy
from jarvis.brain.fastpath import control
from jarvis.core import config
from jarvis.hands import hyprland, shortcuts
from jarvis.ipc.commands import Commands

# two of Omarchy's binds, as `hyprctl binds -j` lists them (Super = 64, Shift = 1)
OMARCHY = [{"modmask": 64, "key": "SPACE", "description": "Launch apps", "arg": "walker"},
           {"modmask": 65, "key": "B", "description": "", "arg": "omarchy-launch-browser --private"},
           {"modmask": 64, "key": "Z", "description": "Jarvis: talk (press again to send)", "arg": "__lua"}]


@pytest.fixture
def hypr(monkeypatch, tmp_path):
    """Hyprland's binds faked; what Jarvis sends recorded; bindings.lua already loads keys.lua."""
    sent = []
    monkeypatch.setattr(hyprland, "ask", lambda what: OMARCHY)
    monkeypatch.setattr(hyprland, "SEND", lambda command: sent.append(command) or "ok")
    bindings = tmp_path / "bindings.lua"
    bindings.write_text(f'pcall(dofile, "{shortcuts.keys_file()}")\n')
    monkeypatch.setattr(shortcuts, "BINDINGS", bindings)
    return sent


@pytest.mark.parametrize("given, written", [("super+shift+r", "SUPER + SHIFT + R"),
                                            ("Super Shift R", "SUPER + SHIFT + R"),
                                            ("shift + super + r", "SUPER + SHIFT + R"),
                                            ("ctrl+alt+F5", "CTRL + ALT + F5"),
                                            ("win+space", "SUPER + SPACE"), ("Super + Enter", "SUPER + RETURN"),
                                            ("", ""), ("off", "")])
def test_any_usual_spelling_becomes_hyprlands(given, written):
    assert shortcuts.normalise(given) == written


@pytest.mark.parametrize("given, why", [("r", "needs Super, Ctrl or Alt"), ("shift+r", "needs Super, Ctrl or Alt"),
                                        ("super+r+t", "ONE other key"), ("super+hello", "isn't a key"),
                                        ("super+shift", "ONE other key")])
def test_what_cant_be_a_shortcut_is_refused_in_plain_words(given, why):
    with pytest.raises(ValueError, match=why):
        shortcuts.normalise(given)


def test_a_key_omarchy_or_another_jarvis_shortcut_has_is_refused(hypr):
    with pytest.raises(ValueError, match="Super \\+ Space is already used: Launch apps"):
        shortcuts.check("reader", "super+space")
    with pytest.raises(ValueError, match="omarchy-launch-browser"):  # no description: its command is named
        shortcuts.check("reader", "super+shift+b")
    with pytest.raises(ValueError, match="already Jarvis's talk"):
        shortcuts.check("reader", "super+z")
    assert shortcuts.check("talk", "super+z") == "SUPER + Z"  # its own key, unchanged: fine
    assert shortcuts.check("reader", "super+alt+r") == "SUPER + ALT + R"
    assert shortcuts.check("reader", "") == "off"  # saved as the word: an empty setting means the default
    with pytest.raises(ValueError, match="no shortcut called"):
        shortcuts.check("dance", "super+d")


def test_keys_lua_removes_the_last_binds_then_binds_each_shortcut_that_is_on(hypr):
    config.set_value("keys.yes", "off")
    assert shortcuts.apply() == "ok"
    text = shortcuts.keys_file().read_text()
    assert text.index("bound:remove()") < text.index("JARVIS_KEYS = {}") < text.index('key("SUPER + Z"')
    assert 'key("SUPER + SHIFT + R", "Jarvis: open or close the answer reader", ' in text
    assert 'run.py ctl reader toggle")' in text  # D236: pressed again, it closes the reader
    assert "ctl yes" not in text  # the shortcut that is off isn't bound
    assert hypr == [f'eval dofile("{shortcuts.keys_file()}")']  # loaded in Hyprland at once


def test_before_setup_moved_bindings_lua_to_keys_lua_nothing_is_bound_twice(hypr):
    shortcuts.BINDINGS.write_text('o.bind("SUPER + Z", "Jarvis: talk (press again to send)", "…")\n')  # old fixed lines
    assert "setup.py --desktop" in shortcuts.apply()
    assert shortcuts.keys_file().exists() and hypr == []  # written for later, but not loaded


def test_settings_change_a_shortcut_live_and_refuse_a_taken_one(hypr):
    commands = SimpleNamespace(conv=SimpleNamespace(apply_setting=lambda k, v: None))
    assert asyncio.run(Commands.cmd_set(commands, {"key": "keys.reader", "value": "super+alt+r"}, "ui")) \
        == {"keys.reader": "SUPER + ALT + R"}
    # D236: a key you set toggles the reader too (the toggle is in the command, not the key)
    assert 'key("SUPER + ALT + R", "Jarvis: open or close the answer reader"' in shortcuts.keys_file().read_text()
    assert "ctl reader toggle" in shortcuts.keys_file().read_text() and len(hypr) == 1
    with pytest.raises(ValueError, match="Launch apps"):
        asyncio.run(Commands.cmd_set(commands, {"key": "keys.reader", "value": "super+space"}, "ui"))
    assert config.get("keys.reader") == "SUPER + ALT + R"  # the refused one was never saved
    listed = asyncio.run(Commands.cmd_shortcuts(commands, {}, "ui"))
    assert listed["installed"] and listed["keys"][-1] == {
        "name": "reader", "keys": "SUPER + ALT + R", "default": "SUPER + SHIFT + R",
        "does": "open or close the answer reader", "shown": ["Super", "Alt", "R"],
        "default_shown": ["Super", "Shift", "R"]}
    assert listed["mac"] is False  # D305: Linux names (a Mac's are in test_macos_launcher.py)


def test_shortcuts_are_changed_only_at_the_pc():
    assert policy.protected("keys.talk") and policy.protected("keys.reader")


def test_the_defaults_match_in_both_places():
    assert {name: default for name, (default, _d, _a) in shortcuts.ACTIONS.items()} == config.DEFAULTS["keys"]


@pytest.mark.parametrize("said", ["show the answer", "Open the answer panel.", "show me my last answer",
                                  "answer panel", "open the reader"])
def test_show_the_answer_is_an_instant_control_word(said):
    assert control.match(said) == "reader"


def test_show_the_answer_opens_the_reader_only_when_there_is_one():
    from jarvis.core import paths
    from jarvis.core.events import Bus
    from jarvis.services import controls
    said, bus = [], Bus()
    events = bus.subscribe()

    async def speak(text):
        said.append(text)
    conv = SimpleNamespace(bus=bus, speak=speak)
    asyncio.run(controls.run(conv, "reader", "voice"))
    assert said == ["There's no full answer yet. Ask me to explain something."] and events.empty()
    folder = paths.folder("data") / "answers"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "answer-20261201-120000.md").write_text("# q\n\nan answer\n")
    asyncio.run(controls.run(conv, "reader", "voice"))
    assert said[-1] == "Here's your last answer." and events.get_nowait()["event"] == "reader_open"
