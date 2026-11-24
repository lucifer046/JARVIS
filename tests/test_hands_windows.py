"""Desktop control, part 2: paste typing, Ctrl+digit, app placement, the window under a point, screen
clicks, and "close everything (and shut down)" (F133/F134). Split from test_hands.py (size limit).

Nothing here touches your desktop: the fake Hyprland and fake runner come from test_hands.py.
"""

import json
from types import SimpleNamespace

import pytest

from jarvis.actions import builtin, desktop, policy, registry, screen, system  # noqa: F401  (importing registers them)
from jarvis.actions.gate import Gate
from jarvis.actions.registry import Action
from jarvis.brain.fastpath import rules
from jarvis.hands import apps, hyprland, keymouse, tools
from tests import test_hands
from tests.test_hands import FakeHyprland, FakeRunner, run  # noqa: F401  (shared fakes)

# the fake desktop's fixtures, shared with test_hands.py (pytest finds a fixture by its module-level name)
hypr, runner, desktop_entries = test_hands.hypr, test_hands.runner, test_hands.desktop_entries

# ---------- from Auren (2026-11-21): paste typing, Ctrl+digit, app placement, click re-check ----------

def test_text_is_pasted_outside_terminals_and_the_clipboard_is_put_back(hypr, runner, monkeypatch):
    """Auren's lesson: wtype drops letters in Chrome and Electron apps ("This is from Aure The permissions"), and
    a typed newline presses Enter (sends in a chat). Outside a terminal the text is pasted, marked sensitive, and
    your clipboard comes back; a terminal still gets wtype."""
    board = {"text": "my old clipboard"}
    monkeypatch.setattr(keymouse, "clipboard", lambda: board["text"])
    monkeypatch.setattr(keymouse, "copy", lambda text: board.update(text=text) or "copied")
    monkeypatch.setattr(keymouse.time, "sleep", lambda s: None)
    original = runner.__call__

    def wl_copy(args, timeout, stdin):
        if args[0] == "wl-copy":
            board["text"] = stdin
        return original(args, timeout, stdin)
    monkeypatch.setattr(tools, "EXEC", wl_copy)
    hypr.clients[0]["class"] = "google-chrome"  # Chrome in front
    assert keymouse.type_text("line one\nline two") == "Pasted 17 characters."
    lines = [line for line, _ in runner.calls]
    assert lines == ["wl-copy --sensitive --", "wtype -M ctrl -k v -m ctrl"] and board["text"] == "my old clipboard"
    runner.calls.clear()
    hypr.clients[0]["class"] = "kitty"  # a terminal: Ctrl+V isn't paste there
    keymouse.type_text("ls")
    assert runner.calls == [("wtype -", "ls")]


def test_ctrl_and_a_digit_are_pressed_as_real_keys(monkeypatch):
    """Auren's lesson: wtype's Ctrl+2 did nothing in Chromium (it reads the keycode). Modifier + digit goes
    through Jarvis's own virtual device; other shortcuts stay one wtype call."""
    monkeypatch.setattr(tools, "DRY_RUN", [])
    keymouse.press_keys("ctrl+2")
    keymouse.press_keys("ctrl+c")
    assert tools.DRY_RUN == ["uinput keys ctrl+2", "wtype -M ctrl -k c -m ctrl"]
    assert keymouse.KEY_CODES["2"] == 3 and keymouse.KEY_CODES["0"] == 11 and keymouse.KEY_CODES["ctrl"] == 29


def test_an_app_opened_on_a_workspace_is_moved_there_and_checked(desktop_entries, hypr, runner):
    """F44 generalised (Auren's launch_app): "open files on workspace 7" puts its window there and goes there."""
    assert apps.open_app(apps.find("files"), "7") == "Files is on workspace 7."
    assert hypr.client("address:0xb")["workspace"]["name"] == "7" and hypr.workspace == "7"


def test_a_showing_scratchpad_is_hidden_before_an_app_opens(monkeypatch):
    sent = []

    def fake(command):
        sent.append(command)
        if command == "j/monitors":
            return json.dumps([{"focused": True, "specialWorkspace": {"name": "special:scratchpad"}}])
        return "ok"
    monkeypatch.setattr(hyprland, "SEND", fake)
    monkeypatch.setattr(hyprland, "_LUA", {"works": None})
    assert hyprland.hide_special() and 'dispatch hl.dsp.workspace.toggle_special("scratchpad")' in sent


def test_the_window_under_a_point_is_the_topmost_on_a_showing_workspace(monkeypatch):
    clients = [{"address": "0x1", "at": [0, 0], "size": [800, 600], "workspace": {"name": "1"}, "floating": False,
                "focusHistoryID": 1, "mapped": True},
               {"address": "0x2", "at": [100, 100], "size": [200, 200], "workspace": {"name": "1"}, "floating": True,
                "focusHistoryID": 2, "mapped": True},
               {"address": "0x3", "at": [0, 0], "size": [800, 600], "workspace": {"name": "4"}, "floating": False,
                "focusHistoryID": 0, "mapped": True}]
    answers = {"j/clients": clients, "j/monitors": [{"activeWorkspace": {"name": "1"}}]}
    monkeypatch.setattr(hyprland, "SEND", lambda command: json.dumps(answers[command]))
    assert hyprland.window_at(150, 150) == "0x2"  # the floating one on top
    assert hyprland.window_at(500, 500) == "0x1"  # workspace 4 isn't showing
    assert hyprland.window_at(900, 900) == ""


def test_a_confirmed_screen_click_lands_only_where_it_was_decided(monkeypatch):
    """From Auren: after your yes, the screen may have changed. screen.point re-checks the window in front and
    the window under the point, and asks again instead of clicking something else."""
    from jarvis.actions import screen as screen_actions

    monkeypatch.setattr(screen_actions.screen, "on_own_layer", lambda x, y: False)
    monkeypatch.setattr(hyprland, "active", lambda: SimpleNamespace(address="0xb"))
    monkeypatch.setattr(hyprland, "window_at", lambda x, y: "0xb")
    monkeypatch.setattr(tools, "DRY_RUN", [])
    run = registry.get("screen.point").run
    with pytest.raises(PermissionError, match="different window is in front"):
        run({"x": 5, "y": 5, "label": "Share", "front": "0xa", "under": "0xa"})
    with pytest.raises(PermissionError, match="another window"):
        run({"x": 5, "y": 5, "label": "Share", "front": "0xb", "under": "0xa"})
    assert run({"x": 5, "y": 5, "label": "Share", "front": "0xb", "under": "0xb"}).startswith("Would click")


# ---------- close everything (and then shut down), F133 / F134 ----------

def _close_all_desktop(hypr):
    """VS Code (ws 2), Files (ws 5), plus the Claude app (ws 3) and a Claude Code terminal (ws 4)."""
    def client(address, cls, title, ws):
        return {"address": address, "class": cls, "title": title, "workspace": {"name": ws}, "floating": False,
                "fullscreen": 0, "pinned": False, "focusHistoryID": 5, "mapped": True}

    hypr.clients += [client("0xc", "com.anthropic.Claude", "Claude", "3"),
                     client("0xd", "com.mitchellh.ghostty", "✳ claude ~/Jarvis", "4")]


def test_close_everything_is_one_question_for_every_workspace_then_shuts_down(hypr, runner):
    """F134 (11-23 01:57): "close all the apps on all my workspaces and then shut down" was one countdown per
    workspace plus one for the shutdown. Now one action reads the whole plan back once, closes every window at once
    (the Claude app hidden, F133; a Claude Code terminal kept), then shuts down."""
    _close_all_desktop(hypr)
    gate = Gate()
    outcome = run(gate.submit(Action("windows.close_all", {"keep": [], "then": "shutdown"}, "voice")))
    assert outcome.status == "asked"
    message = outcome.message
    assert "close 3 windows on 3 workspaces" in message.lower() and "then shut down the computer" in message
    assert "Claude Code terminal stays open, and shutting down ends it" in outcome.message
    done = run(gate.answer(outcome.token, True, "voice"))[0]
    assert done.status == "done" and done.message == "Closed 3 windows. Shutting down."
    assert sorted(c["address"] for c in hypr.clients) == ["0xc", "0xd"]  # Claude hidden, the terminal kept
    assert hyprland.find("0xc").workspace == apps.MINIMIZED
    assert any(line == "systemctl poweroff" for line, _ in runner.calls)


def test_an_app_asking_to_save_stops_the_shutdown(hypr, runner, monkeypatch):
    """F134: a window still open after the close (an editor asking to save) is never forced, and the computer is
    NOT shut down: that would lose the work. Jarvis says which app is waiting."""
    real = hypr.__call__

    def stubborn(command):  # VS Code doesn't close: it is asking to save
        if "hl.dsp.window.close" in command and "0xa" in command:
            hypr.sent.append(command)
            return "ok"
        return real(command)

    monkeypatch.setattr(hyprland, "SEND", stubborn)
    monkeypatch.setattr(apps, "EVERYTHING_WAIT_S", 0.2)
    gate = Gate()
    outcome = run(gate.submit(Action("windows.close_all", {"then": "shutdown"}, "voice")))
    failed = run(gate.answer(outcome.token, True, "voice"))[0]
    assert failed.status == "failed" and "VSCode is still open" in failed.message
    assert "didn't shut down" in failed.message
    assert not any("poweroff" in line for line, _ in runner.calls)


def test_close_everything_keeps_the_apps_you_name_and_its_example_closes_nothing(desktop_entries, hypr):
    """F134: "close everything except files" keeps Files; the usertest's example (keep "*") closes nothing."""
    targets, kept = apps.everything(["files"])
    assert [w.address for w in targets] == ["0xa"] and [w.address for w in kept] == ["0xb"]
    assert apps.everything(["*"])[0] == []


def test_close_everything_and_shut_down_is_an_instant_rule():
    """F134: the owner's own words (11-23 01:56 and 01:57) are rules: no Claude round trip."""
    said = "Close all the apps and whatever running on my all the workspaces and then shut down my computer"
    assert rules.match(said) == ("windows.close_all", {"keep": [], "then": "shutdown"})
    assert rules.match("Close all the things which are open on my each and every workspace.") == \
        ("windows.close_all", {"keep": [], "then": ""})
    assert rules.match("close everything except spotify and code and restart") == \
        ("windows.close_all", {"keep": ["spotify", "code"], "then": "restart"})
    assert rules.match("close all my chrome tabs") is None  # not everything: Claude decides
