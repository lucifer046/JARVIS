"""Desktop control, part 2: paste typing, Ctrl+digit, app placement, the window under a point, screen
clicks, and "close everything (and shut down)" (F133/F134). Split from test_hands.py (size limit).

Nothing here touches your desktop: the fake Hyprland and fake runner come from test_hands.py.
"""

import json
import time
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
    assert keymouse.type_text("line one\nline two") == "Pasted 17 characters into main.py."  # F318: where it went
    lines = [line for line, _ in runner.calls]
    assert lines == ["wl-copy --sensitive --", "wtype -M ctrl -k v -m ctrl"] and board["text"] == "my old clipboard"
    runner.calls.clear()
    hypr.clients[0]["class"] = "kitty"  # a terminal: Ctrl+V isn't paste there
    keymouse.type_text("ls")
    assert runner.calls == [("wtype -", "ls")]


def test_the_selection_is_read_and_the_clipboard_put_back(hypr, runner, monkeypatch):
    """F348: Claude Desktop's Code tab box is checked empty by select-all + copy. Nothing selected leaves the marker
    on the clipboard (= ''), a draft replaces it; your clipboard comes back either way."""
    board = {"text": "my old clipboard", "selected": ""}
    monkeypatch.setattr(keymouse, "clipboard", lambda: board["text"])
    monkeypatch.setattr(keymouse, "copy", lambda text: board.update(text=text) or "copied")
    monkeypatch.setattr(keymouse.time, "sleep", lambda s: None)

    def fake(args, timeout, stdin):
        if args[0] == "wl-copy":
            board["text"] = stdin
        if args[0] == "wtype" and board["selected"]:  # Ctrl+C copies what is selected
            board["text"] = board["selected"]
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(tools, "EXEC", fake)
    assert keymouse.selection() == "" and board["text"] == "my old clipboard"
    board["selected"] = "a half written prompt"
    assert keymouse.selection() == "a half written prompt" and board["text"] == "my old clipboard"


def test_nothing_is_typed_with_no_window_or_only_jarvis_in_front(hypr, runner):
    """F318 (12-04 14:28): "typed into the box" was said, but the text was not on the screen. With nothing in front,
    or Jarvis's own window, nothing is typed and the answer says why."""
    hypr.clients.clear()
    with pytest.raises(LookupError, match="no window is in front"):
        keymouse.type_text("hello")
    hypr.clients.append({"address": "0xj", "class": "jarvis-bubble", "title": "Jarvis", "workspace": {"name": "2"},
                         "floating": True, "fullscreen": 0, "pinned": True, "focusHistoryID": 0, "mapped": True})
    with pytest.raises(LookupError, match="my own window"):
        keymouse.type_text("hello")
    assert runner.calls == []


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


def test_a_quiet_open_puts_the_window_out_of_sight_and_you_stay(desktop_entries, hypr, runner):
    """D204: WhatsApp at start goes to a far workspace without taking you there; an open window is never moved."""
    hypr.workspace = "1"
    assert apps.open_app(apps.find("files"), "8", quiet=True) == "Files is already open, on workspace 5."
    assert hypr.client("address:0xb")["workspace"]["name"] == "5"  # an open window is never moved
    hypr.clients.pop()  # Files closed: now it has to be started
    started = {"address": "0xc", "class": "org.gnome.Nautilus", "title": "Home", "workspace": {"name": "1"},
               "floating": False, "fullscreen": 0, "pinned": False, "focusHistoryID": 0, "mapped": True}
    runner.answers["uwsm-app"] = ""
    original = runner.__call__

    def start_app(args, timeout, stdin):
        """Launching makes the window appear on the workspace you are on, like the real app."""
        hypr.clients.append(started)
        return original(args, timeout, stdin)

    tools.EXEC = start_app
    assert apps.open_app(apps.find("files"), "6", quiet=True) == "Files is open on workspace 6, out of sight."
    assert hypr.client("address:0xc")["workspace"]["name"] == "6" and hypr.workspace == "1"  # you stay on 1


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


def test_close_everything_and_shut_down_is_an_instant_rule(monkeypatch):
    """F134: the owner's own words (11-23 01:56 and 01:57) are rules: no Claude round trip. (F452: the exceptions must
    be apps Jarvis knows: here Spotify and Code are.)"""
    known = ("spotify", "code")
    monkeypatch.setattr(apps, "find", lambda name: apps.App(name, name, "", {name}) if name in known else None)
    said = "Close all the apps and whatever running on my all the workspaces and then shut down my computer"
    assert rules.match(said) == ("windows.close_all", {"keep": [], "then": "shutdown"})
    assert rules.match("Close all the things which are open on my each and every workspace.") == \
        ("windows.close_all", {"keep": [], "then": ""})
    assert rules.match("close everything except spotify and code and restart") == \
        ("windows.close_all", {"keep": ["spotify", "code"], "then": "restart"})
    assert rules.match("close all my chrome tabs") is None  # not everything: Claude decides


def test_close_everything_and_shut_down_my_computer_keeps_the_shutdown():
    """F478 (log 12-18 15:55 and 12-19 01:36): "close all the apps and shut down my computer" closed the apps and
    never shut down: the extra words allowed before "computer" ate the whole "and shut down my computer"."""
    for said, then in (("close all the apps and shut down my computer", "shutdown"),
                       ("Close all the apps and shut down my computer.", "shutdown"),
                       ("close everything and restart my computer", "restart"),
                       ("close all apps and then shut down the computer", "shutdown"),
                       ("close all the apps and turn off the pc", "shutdown"),
                       ("close everything on my computer and shut down", "shutdown"),
                       ("close all the apps running on my laptop", "")):
        assert rules.match(said) == ("windows.close_all", {"keep": [], "then": then}), said


def test_an_app_is_found_without_its_hyphens_app_word_or_last_words(desktop_entries):
    """F206 (log 2026-11-26 02:16, 2026-11-27 01:27): "Close Anti-Gravity" and "Open Claude Desktop App" found no app,
    though the launcher has "Antigravity IDE" and "Claude"."""
    for name, body in {"antigravity-ide": "Name=Antigravity IDE\nExec=antigravity-ide %F",
                       "com.anthropic.Claude": "Name=Claude\nExec=claude-desktop %U",
                       "git-gui": "Name=Git GUI\nExec=git gui"}.items():
        (desktop_entries / f"{name}.desktop").write_text(f"[Desktop Entry]\nType=Application\n{body}\n")
    for said in ("antigravity", "anti-gravity", "Anti-Gravity IDE", "the antigravity app"):
        assert apps.find(said).id == "antigravity-ide", said
    for said in ("claude desktop", "Claude Desktop App", "the claude desktop app", "claude"):
        assert apps.find(said).id == "com.anthropic.Claude", said
    # still never a guess (Kayra lesson): no part of a word, no misspelling, no two equal matches
    assert apps.find("github") is None and apps.find("antigravty") is None and apps.find("viewer") is None


@pytest.mark.linux_only
def test_a_shutdown_waits_until_the_closed_apps_have_really_quit(hypr, runner, monkeypatch):
    """F209 (log 2026-11-26 02:40 and 17:57): "close all the apps and shut down" closed Chrome's window and shut
    down 120 ms later, while Chrome was still saving; Chrome restored every tab at the next start. The shutdown now
    waits for the closed apps' processes to end, and an app still quitting stops it."""
    import subprocess
    import sys

    quick = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.3)"])
    for client in hypr.clients:
        client["pid"] = quick.pid  # every window is this app's: its window goes at once, the app 0.3 s later
    gate = Gate()
    outcome = run(gate.submit(Action("windows.close_all", {"then": "shutdown"}, "voice")))
    started = time.monotonic()
    done = run(gate.answer(outcome.token, True, "voice"))[0]
    assert done.status == "done" and time.monotonic() - started >= 0.2  # waited for the app, then shut down
    assert any(line == "systemctl poweroff" for line, _ in runner.calls)
    quick.wait()


@pytest.mark.linux_only
def test_an_app_still_quitting_stops_the_shutdown(hypr, runner, monkeypatch):
    import subprocess
    import sys

    # it won't even quit when asked (SIGTERM ignored): then the shutdown waits for you (F209, F335)
    slow = subprocess.Popen([sys.executable, "-c", "import signal, time; signal.signal(signal.SIGTERM, "
                             "signal.SIG_IGN); print('ready', flush=True); time.sleep(30)"], stdout=subprocess.PIPE)
    slow.stdout.readline()  # the ignore is in place before Jarvis asks it to quit
    try:
        for client in hypr.clients:
            client["pid"] = slow.pid
            client["class"] = "google-chrome"
        monkeypatch.setattr(desktop, "QUIT_ALONE_S", 0.3)
        monkeypatch.setattr(desktop, "END_WAIT_S", 0.3)
        gate = Gate()
        outcome = run(gate.submit(Action("windows.close_all", {"then": "shutdown"}, "voice")))
        failed = run(gate.answer(outcome.token, True, "voice"))[0]
        assert failed.status == "failed" and "still quitting, so I didn't shut down" in failed.message
        assert "windows. Chrome is still quitting" in failed.message and "google" not in failed.message
        assert not any("poweroff" in line for line, _ in runner.calls)
    finally:
        slow.kill()
        slow.wait()


def test_an_open_app_is_done_only_when_its_window_is_really_in_front(desktop_entries, hypr, monkeypatch):
    """F316 (12-03 01:44-01:59): "open Chrome" was said done four times in a row. An app already open is done only
    once its window is active; a focus that doesn't take is said as that."""
    hypr.clients[1]["focusHistoryID"] = 3  # VS Code in front, Files open on workspace 5
    monkeypatch.setattr(hyprland, "focus", lambda window: None)  # a focus that doesn't take
    monkeypatch.setattr(apps, "FRONT_WAIT_S", 0.2)
    with pytest.raises(RuntimeError, match="open on workspace 5, but I couldn't bring it to the front"):
        apps.open_app(apps.find("files"))


def test_an_app_that_keeps_running_after_its_windows_close_is_asked_to_quit(hypr, runner, monkeypatch):
    """F335 (12-06 14:09): Chrome keeps running for its background apps when its last window closes, so "close all
    the apps and shut down" waited 15 s and refused. Such an app is asked to quit (SIGTERM, by its own pid), and the
    shutdown goes on once it has."""
    import subprocess
    import sys

    background = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        for client in hypr.clients:
            client["pid"] = background.pid
            client["class"] = "google-chrome"
        monkeypatch.setattr(desktop, "QUIT_ALONE_S", 0.3)
        gate = Gate()
        outcome = run(gate.submit(Action("windows.close_all", {"then": "shutdown"}, "voice")))
        done = run(gate.answer(outcome.token, True, "voice"))[0]
        assert done.status == "done" and any(line == "systemctl poweroff" for line, _ in runner.calls)
    finally:
        background.kill()
        background.wait()


def test_close_all_then_shutdown_asks_a_lingering_app_to_quit_within_seconds(hypr, runner):
    """F364 (12-09 14:38): "close all the apps and shut down" took 25 s: 15 s waiting for Chrome to quit by itself
    (it never does, it runs on for its background apps), then the ask to quit. With the real waits, an app that
    keeps running is now asked after about 1 s, and the shutdown follows as soon as it has quit."""
    import subprocess
    import sys

    background = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        for client in hypr.clients:
            client["pid"] = background.pid
            client["class"] = "google-chrome"
        gate = Gate()
        outcome = run(gate.submit(Action("windows.close_all", {"then": "shutdown"}, "voice")))
        started = time.monotonic()
        done = run(gate.answer(outcome.token, True, "voice"))[0]
        assert done.status == "done" and any(line == "systemctl poweroff" for line, _ in runner.calls)
        assert time.monotonic() - started < 5  # was 15 s or more
    finally:
        background.kill()
        background.wait()


def test_window_app_names_are_said_plainly():
    """F335: "google, com__ are still quitting" was google-chrome and chrome-web.whatsapp.com__-Default."""
    def window(app, title=""):
        return SimpleNamespace(app=app, title=title)

    assert desktop.app_name(window("google-chrome")) == "Chrome"
    assert desktop.app_name(window("chrome-web.whatsapp.com__-Default", "WhatsApp")) == "Whatsapp"
    assert desktop.app_name(window("chrome-mail.google.com__-Profile_1", "Inbox")) == "Inbox"
    assert desktop.app_name(window("org.gnome.Nautilus")) == "Nautilus"


def test_the_history_keeps_the_close_all_words_said_before_it_ran(hypr, runner):
    """F369 (12-09 14:38): the turn's history said "close nothing (no windows open) and then shut down" for a
    close-all that had closed two windows: it was described again after they were gone. The gate keeps its words."""
    from jarvis.services import learning

    gate = Gate()
    action = Action("windows.close_all", {"then": ""}, "voice")
    outcome = run(gate.submit(action))
    run(gate.answer(outcome.token, True, "voice"))
    assert action.said.startswith("close ") and "nothing" not in action.said
    assert "nothing" in desktop._describe_close_all(action.args)  # what describe() says now, afterwards
    conv = SimpleNamespace(current={})
    learning.acted(conv, action, outcome)
    assert conv.current["actions"][0]["said"] == action.said
