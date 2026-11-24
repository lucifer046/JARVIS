"""Screen share (v1.21): the portal picker helper, the request and ack files, the xdph setup, and every path of
the state machine with a fake computer (Kayra's rig pattern: fake Hyprland, fake portal, fake call page)."""

import importlib.machinery
import importlib.util
import json
import time

import pytest

from jarvis.actions import registry
from jarvis.actions import share as machine
from jarvis.brain.fastpath import rules
from jarvis.browser import page
from jarvis.browser import share as web
from jarvis.core import paths
from jarvis.hands.hyprland import Window


def load_helper():
    """The helper script as a module (it has no .py ending)."""
    loader = importlib.machinery.SourceFileLoader("jarvis_share_picker", str(web.HELPER))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


helper = load_helper()
LISTED = "1[HC>]LM Studio[HT>]Chat[HE>]0x10[HA>]2[HC>]code[HT>]main.py[HE>]0x20[HA>]3[HC>]code[HT>]x.md[HE>]0x30[HA>]"


# ---------- the helper ----------

def test_the_portal_list_is_parsed():
    windows = helper.parse_sharing_list(LISTED)
    assert windows[0] == {"handle": "1", "class": "LM Studio", "title": "Chat", "address": 16}


@pytest.mark.parametrize("request_, line", [
    ({"kind": "window", "address": "0x20"}, "[SELECTION]/window:2"),
    ({"kind": "window", "class": "LM Studio", "title": "other"}, "[SELECTION]/window:1"),
    ({"kind": "window", "class": "code"}, None),  # two windows fit: never a guess
    ({"kind": "monitor", "name": "DP-1"}, "[SELECTION]/screen:DP-1"),
    ({"kind": "monitor", "name": "DP-1\n[SELECTION]/screen:x"}, None),
    (None, None),
])
def test_the_helper_answers_exactly_or_not_at_all(request_, line):
    if request_ is not None:
        request_ = {**request_, "created": time.time()}
    assert helper.select(request_, helper.parse_sharing_list(LISTED))[0] == line


def test_an_old_request_is_never_answered():
    old = {"kind": "monitor", "name": "DP-1", "created": time.time() - 60}
    assert helper.select(old, []) == (None, "the request was too old")


def test_jarvis_writes_a_request_and_reads_the_helpers_ack(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    request_id = web.request_window("0x20", "code", "main.py")
    assert oct((tmp_path / "jarvis" / "share-request.json").stat().st_mode)[-3:] == "600"
    assert web.ack(request_id) is None  # the helper hasn't run yet
    taken = helper.take_request(str(tmp_path / "jarvis" / "share-request.json"))
    line, reason = helper.select(taken, helper.parse_sharing_list(LISTED))
    helper.write_ack(taken, bool(line), reason, str(tmp_path / "jarvis" / "share-ack.json"))
    assert web.ack(request_id)["result"] == "answered"
    assert web.ack("someone-else") is None


def test_one_request_answers_chromes_two_portal_requests_then_is_used_up(tmp_path, monkeypatch):
    """Live 2026-11-21: Chrome asked the portal twice for one share (its dialog's preview, then the stream); a
    one-shot request left the second picker for the owner. The request now answers up to REQUEST_USES times."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    web.request_monitor("eDP-2")
    path = str(tmp_path / "jarvis" / "share-request.json")
    answers = [helper.select(helper.take_request(path), [])[0] for _ in range(web.REQUEST_USES + 1)]
    assert answers[:web.REQUEST_USES] == ["[SELECTION]/screen:eDP-2"] * web.REQUEST_USES
    assert answers[-1] is None and not (tmp_path / "jarvis" / "share-request.json").exists()


def test_setup_points_xdph_at_the_helper_with_a_backup_and_remove_puts_it_back(tmp_path):
    file = web.xdph_file()
    file.parent.mkdir(parents=True)
    original = ("screencopy {\n    allow_token_by_default = true\n"
                "    custom_picker_binary = hyprland-preview-share-picker\n}\n")
    file.write_text(original)
    assert "falls back to hyprland-preview-share-picker" in web.setup()
    assert web.picker_status() == "installed" and str(web.HELPER) in file.read_text()
    assert file.with_name("xdph.conf.jarvis-backup").read_text() == original
    assert (paths.folder("config") / "share-picker-fallback").read_text().strip() == "hyprland-preview-share-picker"
    web.remove()
    assert file.read_text() == original


# ---------- the state machine ----------

def ax(*buttons):
    """AX nodes for a call page with these buttons (names)."""
    nodes = [{"nodeId": "0", "role": {"value": "RootWebArea"}, "childIds": [str(i + 1) for i in range(len(buttons))]}]
    nodes += [{"nodeId": str(i + 1), "role": {"value": "button"}, "name": {"value": name},
               "backendDOMNodeId": 100 + i} for i, name in enumerate(buttons)]
    return nodes


class FakeWorld(machine.World):
    """A call page, Hyprland and notifications in memory. `script` says what happens after the share click."""

    def __init__(self, after_click="presenting", buttons=("Share screen", "Leave call")):
        self.buttons, self.after_click = list(buttons), after_click
        self.clicked, self.presenting, self.entered = [], False, []
        self.wins = [Window("0x1", "google-chrome", "Meet - abc", "1", False, 0, False, 0)]
        self.dnd_on, self.claimed, self.released = False, 0, 0

    def windows(self):
        return list(self.wins)

    def active(self):
        return self.wins[-1]

    def monitors(self):
        return [{"name": "eDP-1", "focused": True}, {"name": "HDMI-A-1", "focused": False}]

    def controls(self, profile, tab):
        return page.snapshot(ax(*self.buttons), profile, tab)

    def page_text(self, profile, tab):
        return "You are presenting" if self.presenting else "Meeting details"

    def click(self, profile, tab, backend_id):
        name = self.buttons[backend_id - 100]
        self.clicked.append(name)
        if name == "Share screen" and self.after_click == "presenting":
            self.presenting = True
        elif name == "Share screen" and self.after_click == "chrome dialog":
            self.wins.append(Window("0x9", "google-chrome", "Choose what to share", "1", True, 0, False, 0))
        elif name == "Share screen" and self.after_click == "second picker":  # Meet says presenting, but the
            self.presenting = True  # system's picker opens again for the stream (live 11-21)
            self.wins.append(Window("0x7", "hyprland-share-picker", "Select what to share", "1", True, 0, False, 0))
        elif name == "Share screen" and self.after_click == "first press lost":  # F65: the first press opens
            if self.clicked.count("Share screen") == 2:  # nothing; the second opens Chrome's dialog
                self.after_click = "in-window dialog"
        elif name == "Share screen" and self.after_click == "menu":
            self.buttons.append("Your entire screen")
        elif name == "Your entire screen":
            self.presenting = True
        elif name == "Stop presenting":
            self.presenting = False

    def run_script(self, profile, tab, script):
        return True

    hidden_bar: tuple = ()  # F160: buttons Meet leaves out until the pointer moves over the call
    woken = 0

    def wake(self, profile, tab):
        self.woken += 1
        self.buttons += [b for b in self.hidden_bar if b not in self.buttons]

    def enter_on(self, window):
        self.entered.append(window.title)
        self.presenting = True
        return True

    def dnd(self):
        return self.dnd_on

    def set_dnd(self, on):
        self.dnd_on = on

    def claim(self, profile, tab):
        self.claimed += 1

    def release(self, profile, tab):
        self.released += 1

    def sleep(self, seconds):
        pass

    came_from = ""  # the workspace bring_forward reports the owner was on ("" = the call was already in front)
    went_back: list = []

    def bring_forward(self, profile, tab):
        return self.came_from

    def go_back(self, workspace):
        self.went_back = [*self.went_back, workspace]

    looks = True  # the screen agent can help (False: off, or not wired)
    looked: list = []

    def can_look(self):
        return self.looks

    def vision(self, goal):
        """The screen agent in memory: it answers Chrome's in-window dialog when the test says one is open."""
        self.looked = [*self.looked, goal]
        if self.after_click == "in-window dialog":
            self.presenting = True
            return "screen agent: done after 2 clicks: Done (2 steps)."
        if self.after_click == "first press lost":
            return "screen agent: done after 0 clicks: Done."  # nothing on screen to click
        pickers = [w for w in self.wins if w.app == "hyprland-share-picker"]
        if pickers and self.picker_answers:  # the agent picks the output: that picker window closes
            self.picker_answers -= 1
            self.wins.remove(pickers[0])
            return "screen agent: done after 1 clicks: Done (1 step)."
        return "screen agent: failed after 0 clicks: nothing there"

    picker_answers = 9  # how many picker windows the fake agent manages to answer
    boxes: list = []  # what answer_box was asked for

    def answer_box(self, target):
        """Chrome's in-window box read by OCR (F97): it is there when the test says so."""
        self.boxes = [*self.boxes, target.surface]
        if self.after_click == "in-window box":
            self.presenting = True
            return "Chrome's box: " + ("picked the tab, " if target.tab_title else "") + "pressed Share"
        return "Chrome's box: no Share button seen"

    def tabs(self, profile):
        return [{"id": 7, "title": "Meet - abc", "url": "https://meet.google.com/abc"},
                {"id": 8, "title": "GitHub - Jarvis", "url": "https://github.com/x/jarvis"},
                {"id": 9, "title": "YouTube - Tum Hi Ho", "url": "https://www.youtube.com/watch?v=1"},
                {"id": 10, "title": "Settings", "url": "chrome://settings"}]


@pytest.fixture(autouse=True)
def quick(monkeypatch, tmp_path):
    """A short budget, a private runtime folder, and no real portal checks."""
    monkeypatch.setattr(machine, "SHARE_BUDGET_S", 0.5)
    monkeypatch.setattr(machine, "STUCK_S", 0.05)
    monkeypatch.setattr(machine, "PICKER_QUIET_S", 0.05)  # the after-share watch (live 11-21), kept short here
    monkeypatch.setattr(machine, "AFTER_WATCH_S", 0.5)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setattr(web, "precheck", lambda: [])
    machine.STATE.update(sharing=None, dnd_set=False, starting=False, stop=False)
    monkeypatch.setitem(machine.VISION, "pick", None)  # a daemon test may have wired the real screen agent
    monkeypatch.setattr(machine, "BOX_AFTER_S", 0.0)
    monkeypatch.setattr(machine, "BOX_GAP_S", 0.0)


@pytest.fixture
def all_surfaces(monkeypatch):
    """Window and tab sharing switched on again (D147); D149 has only the entire screen for now."""
    from jarvis.actions import share_pick

    monkeypatch.setattr(share_pick, "SURFACES", ("screen", "window", "tab"))


def screen_target():
    return machine.Target("screen", monitor="eDP-1")


def test_a_share_is_verified_then_notifications_are_silenced_and_the_tab_given_back():
    world = FakeWorld()
    assert machine.run(screen_target(), "Default", 7, world) == "Screen sharing started, sir."
    assert world.clicked == ["Share screen"] and world.dnd_on and machine.STATE["dnd_set"]
    assert world.released == 1  # the debugger bar is gone before anyone sees the share
    trace = json.loads((paths.folder("logs") / "share-trace.json").read_text())
    # FRONT: the call is on screen before the press; AFTER twice: no picker left open, then the share is remembered
    assert [s["state"] for s in trace["steps"]] == ["RESOLVE", "PRECHECK", "ARM", "FRONT", "PRESS", "VERIFY", "AFTER",
                                                    "AFTER"]
    assert trace["result"]== "Screen sharing started, sir."


def test_chromes_own_dialog_gets_enter_only_after_it_is_seen():
    world = FakeWorld(after_click="chrome dialog")
    assert machine.run(screen_target(), "Default", 7, world)== "Screen sharing started, sir."
    assert world.entered == ["Choose what to share"]


def test_an_old_style_menu_is_handled_by_escalation():
    world = FakeWorld(after_click="menu")
    assert machine.run(screen_target(), "Default", 7, world)== "Screen sharing started, sir."
    assert world.clicked == ["Share screen", "Your entire screen"]


def test_no_share_button_ends_at_once_with_the_reason():
    world = FakeWorld(buttons=("Leave call",))
    with pytest.raises(RuntimeError, match="can't find the share button"):
        machine.run(screen_target(), "Default", 7, world)
    assert world.released == 1
    steps = json.loads((paths.folder("logs") / "share-trace.json").read_text())["steps"]
    assert steps[-1]["note"] == "no share button in the page; 1 buttons seen: Leave call"  # F157: what Meet drew


def test_meets_hidden_bottom_bar_is_woken_before_share_is_looked_for():
    """F160 (11-24 23:03): in the call, someone presenting, no "Share screen" in the page (Meet had hidden its bar);
    40 s later the same request found it. The pointer is moved over the call first, so the bar is drawn."""
    world = FakeWorld(buttons=("Pin DHAIRY PATEL to your main screen",))
    world.hidden_bar = ("Share screen", "Leave call")
    assert "sharing" in machine.run(screen_target(), "Default", 7, world).lower()
    assert world.woken >= 1 and world.clicked[0] == "Share screen"


def test_the_trace_keeps_the_calls_own_buttons_at_the_end():
    labels = {f"r{i}": f'button "Tile {i}"' for i in range(30)} | {"r99": 'button "Leave call"'}
    _say, seen = web.no_button_reason(labels)
    assert seen.startswith("no share button in the page; 31 buttons seen: Tile 0, Tile 1, Tile 2, Tile 3, …")
    assert seen.endswith("Tile 29, Leave call")


def test_on_meets_join_screen_it_says_join_first():
    """F157 (11-24 22:54): Chrome restored the Meet tab after a restart on its "Ready to join?" page; Jarvis only
    asked "are you in the call?" twice."""
    world = FakeWorld(buttons=("Turn off microphone", "Join now", "Other ways to join"))
    with pytest.raises(RuntimeError, match="not in the call yet.*join the meet"):
        machine.run(screen_target(), "Default", 7, world)
    steps = json.loads((paths.folder("logs") / "share-trace.json").read_text())["steps"]
    assert steps[-1]["note"] == "the page is the call's join screen (not in the call yet)" and world.released == 1


def test_nothing_happening_escalates_then_reports_within_the_budget_never_hangs():
    world = FakeWorld(after_click="nothing")
    start = time.monotonic()
    with pytest.raises(RuntimeError, match="couldn't start sharing"):
        machine.run(screen_target(), "Default", 7, world)
    # F40/F65: pressed again only once, when the agent saw no dialog at all; never more (a press while a dialog is
    # open only reopens it)
    assert time.monotonic() - start < 2 and world.clicked.count("Share screen") == 2 and len(world.looked) == 2
    steps = json.loads((paths.folder("logs") / "share-trace.json").read_text())["steps"]
    assert sum(s["state"] == "ESCALATE" for s in steps) == 2


def test_chromes_in_window_dialog_is_answered_by_the_screen_agent():
    """F40 (11-21 09:49): Chrome's "Choose what to share" is drawn inside the Chrome window, so no new window
    appears and no page click reaches it. The escalation hands it to the screen agent with the exact goal."""
    world = FakeWorld(after_click="in-window dialog")
    assert machine.run(screen_target(), "Default", 7, world)== "Screen sharing started, sir."
    assert world.clicked == ["Share screen"] and len(world.looked) == 1
    assert "Choose what to share" in world.looked[0] and "Entire screen" in world.looked[0]


def test_no_picker_helper_and_no_screen_agent_is_said_at_once(monkeypatch):
    """F40: picker helper not set and the screen agent can't help: said in well under a second, with the fix."""
    monkeypatch.setattr(web, "picker_status", lambda: "not-installed")
    world = FakeWorld()
    world.looks = False
    start = time.monotonic()
    with pytest.raises(RuntimeError, match="set up screen sharing"):
        machine.run(screen_target(), "Default", 7, world)
    assert time.monotonic() - start < 1 and world.clicked == [] and world.released == 1


def test_inside_a_share_only_chromes_share_button_is_pressed_unasked():
    """The screen agent's click on "Share" asks as always, except during a share you already said yes to."""
    from jarvis.actions import screen

    assert screen.point_risk({"label": "Share", "share": True}) == "always"  # no share running
    machine.STATE["starting"] = True
    assert screen.point_risk({"label": "Share", "share": True}) == "change"
    assert screen.point_risk({"label": "Share", "share": False}) == "always"
    assert screen.point_risk({"label": "Delete chat", "share": True}) == "always"
    assert screen.point_risk({"label": "", "share": True}) == "always"


def test_already_sharing_is_said_and_instead_restarts_the_share():
    world = FakeWorld(buttons=("Share screen", "Stop presenting"))
    world.presenting = True
    assert machine.run(screen_target(), "Default", 7, world) == "You're already sharing."
    assert machine.run(screen_target(), "Default", 7, world, instead=True)== "Screen sharing started, sir."
    assert world.clicked == ["Stop presenting", "Share screen"]


def test_the_picker_helper_gets_the_exact_monitor_when_it_is_set(monkeypatch, tmp_path):
    monkeypatch.setattr(web, "picker_status", lambda: "installed")
    withdrawn = []
    monkeypatch.setattr(web, "withdraw", lambda: withdrawn.append(1))  # (kept here to read what was asked)
    machine.run(screen_target(), "Default", 7, FakeWorld())
    assert withdrawn  # the attempt's request is withdrawn once it is over
    request = json.loads((tmp_path / "run" / "jarvis" / "share-request.json").read_text())
    assert request["kind"] == "monitor" and request["name"] == "eDP-1"


# ---------- resolve, questions, actions, rules ----------

def test_resolve_finds_monitors_and_exactly_one_window(all_surfaces):
    world = FakeWorld()
    assert machine.resolve({"surface": "screen", "monitor": "second"}, world).monitor == "HDMI-A-1"
    world.wins.append(Window("0x2", "LM Studio", "Chat", "2", False, 0, False, 0))
    assert machine.resolve({"surface": "window", "app": "lm studio"}, world).window.address == "0x2"
    world.wins.append(Window("0x3", "LM Studio", "Models", "2", False, 0, False, 0))
    with pytest.raises(LookupError, match="Which one"):
        machine.resolve({"surface": "window", "app": "lm studio"}, world)
    with pytest.raises(LookupError, match="don't see"):
        machine.resolve({"surface": "window", "app": "blender"}, world)


def test_the_question_names_private_apps_on_the_shared_screen():
    world = FakeWorld()
    world.wins.append(Window("0x5", "org.telegram.desktop", "Chats", "1", False, 0, False, 0))
    assert machine.private_on_screen(screen_target(), world) == ["org.telegram.desktop"]


def test_sharing_always_asks_and_stopping_is_harmless():
    assert registry.get("share.start").risk == "floor" and registry.get("share.stop").risk == "view"
    assert registry.get("share.status").run({}) == "You're not sharing anything that I started."


@pytest.mark.parametrize("said, expected", [
    ("share my screen", ("share.start", {"surface": "screen"})),  # D149: only the entire screen for now
    ("share my entire screen", ("share.start", {"surface": "screen"})),
    ("share my second screen", ("share.start", {"surface": "screen", "monitor": "second"})),
    ("share this tab with sound", ("share.start", {"surface": "tab", "audio": True})),
    ("share the lm studio window", ("share.start", {"surface": "window", "app": "lm studio"})),
    ("share my whole screen instead", ("share.start", {"surface": "screen", "instead": True})),
    ("stop sharing", ("share.stop", {})),
    ("turn off screen share", ("share.stop", {})),  # F102
    ("stop my screen sharing", ("share.stop", {})),
    ("am I sharing my screen", ("share.status", {})),
])
def test_share_rules(said, expected):
    assert rules.match(said) == expected


def test_a_picker_that_opens_again_after_presenting_is_answered_before_sharing_is_said():
    """Live 2026-11-21 11:14-11:15: Meet showed "presenting", Jarvis said "You're sharing", but the system's picker
    had opened again for the real stream. Now the picker is answered first, and only then is it said."""
    world = FakeWorld(after_click="second picker")
    assert machine.run(screen_target(), "Default", 7, world)== "Screen sharing started, sir."
    assert len(world.looked) == 1 and "Outputs" in world.looked[0] and "eDP-1" in world.looked[0]
    assert not [w for w in world.wins if w.app == "hyprland-share-picker"]
    steps = json.loads((paths.folder("logs") / "share-trace.json").read_text())["steps"]
    assert any(s["state"] == "AFTER" and "opened again" in s["note"] for s in steps)


def test_a_picker_that_cant_be_answered_is_never_called_sharing():
    world = FakeWorld(after_click="second picker")
    world.picker_answers = 0
    with pytest.raises(RuntimeError, match="picker is still open"):
        machine.run(screen_target(), "Default", 7, world)


def test_a_first_press_that_opened_nothing_is_pressed_again():
    """F65 (11-21 11:36): after stop and start, the first "Share screen" press opened no dialog; the agent saw
    nothing to click and said "done" until time ran out. When it saw nothing, the button is pressed once more."""
    world = FakeWorld(after_click="first press lost")
    assert machine.run(screen_target(), "Default", 7, world)== "Screen sharing started, sir."
    assert world.clicked.count("Share screen") == 2


def test_the_call_is_brought_on_screen_first_and_a_screen_share_goes_back_to_your_workspace():
    """F72 (11-21 11:34, 11:36): asked from workspace 3 while Meet was on 4, Chrome's dialog opened out of sight and
    the screen agent, looking at workspace 3, saw nothing. The call comes forward before the press; after an
    entire-screen share Jarvis goes back to the workspace you were on (your work is what you share)."""
    world = FakeWorld(after_click="in-window dialog")
    world.came_from = "3"
    assert machine.run(screen_target(), "Default", 7, world)== "Screen sharing started, sir."
    assert world.went_back == ["3"]
    steps = json.loads((paths.folder("logs") / "share-trace.json").read_text())["steps"]
    assert any(s["state"] == "FRONT" and "workspace 3" in s["note"] for s in steps)


def test_every_attempt_is_kept_in_the_trace_history():
    """The trace file kept only the newest attempt; share-traces.jsonl keeps the last TRACES_KEPT with results."""
    machine.run(screen_target(), "Default", 7, FakeWorld())
    with pytest.raises(RuntimeError):
        machine.run(screen_target(), "Default", 7, FakeWorld(buttons=("Leave call",)))
    lines = (paths.folder("logs") / "share-traces.jsonl").read_text().splitlines()
    results = [json.loads(line)["result"] for line in lines]
    assert results[0] == "Screen sharing started, sir."
    assert results[1].startswith("failed: I can't find the share button")


def test_giving_a_tab_back_ends_the_turn_first_so_the_drawn_cursor_is_hidden(monkeypatch):
    """Owner's report 11-21: OBU's drawn cursor stayed on the Meet page after a share. finalize-tabs detaches but
    leaves the cursor painted; turn-ended (sent while the tab is still Jarvis's) hides it, then the tab goes back."""
    from jarvis.browser import obu

    calls = []
    monkeypatch.setattr(obu, "end_turn", lambda profile: calls.append(("turn-ended", profile)))
    monkeypatch.setattr(obu, "session_tabs", lambda profile: [{"id": 7}, {"id": 8}])
    monkeypatch.setattr(obu, "close_tabs", lambda profile, keep=(): calls.append(("finalize", tuple(keep))))
    web.release("Default", 7)
    assert calls == [("turn-ended", "Default"), ("finalize", (8,))]


# ---------- D147: ask which; "this tab"; Chrome's box read on this computer (F97); stop (F98) ----------

def test_no_choice_named_returns_the_question_and_never_shares(monkeypatch, all_surfaces):
    with pytest.raises(machine.NeedChoice, match="entire screen, a window, or a tab"):
        machine.resolve({}, FakeWorld())
    monkeypatch.setattr(machine, "_call_tab", lambda: ("Default", 7))
    spec = registry.get("share.start")
    assert spec.risk_of({}) == "read"  # no yes/no about nothing: the question comes back at once
    assert spec.run({}) == "Which one: your entire screen, a window, or a tab?"
    assert spec.risk_of({"surface": "screen"}) == "floor"


def test_a_window_with_no_name_is_asked_about_by_name(all_surfaces):
    world = FakeWorld()
    world.wins.append(Window("0x2", "LM Studio", "Chat", "2", False, 0, False, 0))
    with pytest.raises(machine.NeedChoice, match="Which window\\? I see google-chrome, LM Studio"):
        machine.resolve({"surface": "window"}, world)


def test_this_tab_is_the_last_used_web_tab_that_isnt_the_call(all_surfaces):
    world = FakeWorld()
    assert machine.resolve({"surface": "tab"}, world, ("Default", 7)).tab_title == "GitHub - Jarvis"
    assert machine.resolve({"surface": "tab", "tab": "this tab"}, world, ("Default", 7)).tab_title == "GitHub - Jarvis"
    assert machine.resolve({"surface": "tab", "tab": "youtube"}, world, ("Default", 7)).tab_title.startswith("YouTube")
    with pytest.raises(machine.NeedChoice, match="Which tab"):
        machine.resolve({"surface": "tab", "tab": "gmail"}, world, ("Default", 7))


def test_chromes_in_window_box_is_answered_by_reading_it_not_by_the_cloud():
    """F97 (11-21 15:51-15:57): the picker answered, Chrome's box sat inside the call window, screen agent off."""
    world = FakeWorld(after_click="in-window box")
    world.looks = False
    target = machine.Target("tab", tab_title="GitHub - Jarvis")
    assert machine.run(target, "Default", 7, world) == "Screen sharing started, sir."
    assert world.boxes == ["tab"] and world.looked == []
    trace = json.loads((paths.folder("logs") / "share-trace.json").read_text())
    assert any(s["note"] == "Chrome's box: picked the tab, pressed Share" for s in trace["steps"])


def test_when_nothing_can_answer_the_box_the_owner_is_told_to_click_share(monkeypatch):
    said = []
    monkeypatch.setattr(machine, "progress", said.append)
    world = FakeWorld(after_click="nothing")
    world.looks, world.vision = False, lambda goal: None  # the real World says None when it can't look
    with pytest.raises(RuntimeError, match="screen pictures are set to never"):
        machine.run(machine.Target("tab", tab_title="GitHub - Jarvis"), "Default", 7, world)
    assert "Click Share in Chrome's box." in said and len(world.boxes) == machine.BOX_TRIES


def test_two_unread_boxes_call_the_screen_agent_at_once(monkeypatch):
    """F161 (11-24): each entire-screen share waited STUCK_S after OCR had twice missed Chrome's Share button,
    then the screen agent did it anyway. Now the agent is called right after the second miss."""
    monkeypatch.setattr(machine, "STUCK_S", 100.0)  # only the early escalation can happen in this budget
    monkeypatch.setattr(machine, "BOX_GAP_S", 0.0)
    monkeypatch.setattr(machine, "BOX_AFTER_S", 0.0)
    world = FakeWorld(after_click="in-window dialog")  # the fake agent finishes the share when asked
    world.boxes = []
    machine.run(machine.Target("tab", tab_title="GitHub - Jarvis"), "Default", 7, world)
    states = [s["state"] for s in json.loads((paths.folder("logs") / "share-trace.json").read_text())["steps"]]
    assert world.boxes == ["tab", "tab"] and len(world.looked) == 1 and "ESCALATE" in states




def test_stop_everything_ends_a_running_share_at_the_next_tick():
    """F98 (11-21 15:57:40): 16 stops while the share kept going until its budget ran out."""
    world = FakeWorld(after_click="nothing")
    world.sleep = lambda seconds: machine.cancel()
    with pytest.raises(RuntimeError, match="Stopped the share"):
        machine.run(screen_target(), "Default", 7, world)
    assert world.released == 1 and not machine.STATE["starting"]
    assert machine.cancel() is False  # nothing running now






def test_the_screen_agent_is_told_the_tab_by_name_never_the_call():
    """F99 (11-21 16:34): told "the call's own tab", the agent shared the Meet window."""
    goal = machine.share_goal(machine.Target("tab", tab_title="(796) MLP OPPE Revision"))
    assert '"(796) MLP OPPE Revision"' in goal and "never the call's own tab" in goal and "NO separate picker" in goal


def test_after_stop_presenting_the_share_button_is_waited_for():
    """F101 (11-21 16:33:29): "instead" stopped the share, then found no Share button before Meet redrew it."""
    world = FakeWorld(buttons=("Stop presenting", "Leave call"))
    world.presenting = True
    calls = {"n": 0}
    real_controls = world.controls

    def controls(profile, tab):
        calls["n"] += 1
        if not world.presenting and calls["n"] >= 4 and "Share screen" not in world.buttons:
            world.buttons = ["Share screen", "Leave call"]  # Meet draws it again a moment after the stop
        return real_controls(profile, tab)

    world.controls = controls
    assert machine.run(screen_target(), "Default", 7, world, instead=True)== "Screen sharing started, sir."


def test_for_now_only_the_entire_screen_is_shared_and_a_tab_or_window_says_so(monkeypatch):
    """D149 (owner, 2026-11-21): window and tab sharing off for now; plain "share my screen" is the entire screen."""
    assert machine.resolve({}, FakeWorld()).surface == "screen"  # no "which one?" question
    monkeypatch.setattr(machine, "_call_tab", lambda: ("Default", 7))
    spec = registry.get("share.start")
    for args in ({"surface": "tab"}, {"surface": "window", "app": "lm studio"}):
        assert spec.risk_of(args) == "read"  # no yes/no: nothing will be shared
        assert spec.run(args).startswith("For now I can only share your entire screen")


def test_a_share_speaks_nothing_until_it_has_started(monkeypatch):
    """F103: no "Pressing share", "Picking the screen" or "Answering Chrome's dialog"; only the end is said."""
    said = []
    monkeypatch.setattr(machine, "progress", said.append)
    assert machine.run(screen_target(), "Default", 7, FakeWorld()) == "Screen sharing started, sir."
    assert said == []
