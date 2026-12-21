"""Desktop control (v1.10): rules, apps, windows, workspaces, input, media, system, timers.

Nothing here touches your desktop: a fake Hyprland answers the socket and a fake runner answers
every program (Kayra's "fake compositor + recording runner" pattern, hands.md §8).
"""

import asyncio
import json
import time
from datetime import datetime
from types import SimpleNamespace

import pytest

from jarvis.actions import builtin, desktop, policy, registry, screen, system  # noqa: F401  (importing registers them)
from jarvis.actions.gate import Gate
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.brain.fastpath import rules
from jarvis.core import config
from jarvis.hands import apps, hyprland, keymouse, media, timers, tools
from jarvis.hands import system as hands_system

# ---------- fakes ----------


class FakeHyprland:
    """Answers the Hyprland socket like the real compositor, for a few windows on a few workspaces."""

    def __init__(self, lua: bool = True):
        """Two windows: VS Code focused on workspace 2, Files on workspace 5."""
        self.lua = lua
        self.workspace = "2"
        self.clients = [
            {"address": "0xa", "class": "com.microsoft.VSCode", "title": "main.py", "workspace": {"name": "2"},
             "floating": False, "fullscreen": 0, "pinned": False, "focusHistoryID": 0, "mapped": True},
            {"address": "0xb", "class": "org.gnome.Nautilus", "title": "Downloads", "workspace": {"name": "5"},
             "floating": False, "fullscreen": 0, "pinned": False, "focusHistoryID": 1, "mapped": True},
        ]
        self.sent: list[str] = []

    def client(self, selector: str) -> dict:
        """The client named by 'address:0x…'."""
        return next(c for c in self.clients if c["address"] == selector.split("address:")[-1].strip('"'))

    def __call__(self, command: str) -> str:
        """One socket request -> reply text."""
        self.sent.append(command)
        if command == "j/clients":
            return json.dumps(self.clients)
        if command == "j/activewindow":
            return json.dumps(min(self.clients, key=lambda c: c["focusHistoryID"]) if self.clients else {})
        if command == "j/activeworkspace":
            return json.dumps({"name": self.workspace})
        if not command.startswith("dispatch "):
            return "unknown request"
        call = command.removeprefix("dispatch ")
        if not call.startswith("hl.dsp."):
            return "ok" if not self.lua else "error: invalid dispatcher"
        if not self.lua:
            return "error: Lua isn't enabled"
        window = call.split('window = "')[-1].split('"')[0] if 'window = "' in call else ""
        if call.startswith("hl.dsp.focus({ workspace"):
            self.workspace = call.split('"')[1]
        elif call.startswith("hl.dsp.window.move"):
            self.client(window)["workspace"] = {"name": call.split('workspace = "')[1].split('"')[0]}
        elif call.startswith("hl.dsp.window.fullscreen"):
            client = self.client(window)
            mode = 1 if "maximized" in call else 2
            client["fullscreen"] = 0 if client["fullscreen"] == mode else mode
        elif call.startswith("hl.dsp.window.close"):
            self.clients.remove(self.client(window))
        elif call.startswith("hl.dsp.focus({ window"):
            for c in self.clients:
                c["focusHistoryID"] += 1
            self.client(window)["focusHistoryID"] = 0
        return "ok"


@pytest.fixture
def hypr(monkeypatch):
    """A fake Hyprland on the socket."""
    fake = FakeHyprland()
    monkeypatch.setattr(hyprland, "SEND", fake)
    monkeypatch.setattr(hyprland, "_LUA", {"works": None})
    return fake


class FakeRunner:
    """Answers programs from a table of canned outputs and records every call."""

    def __init__(self, answers: dict[str, str]):
        """answers: command line prefix -> stdout."""
        self.answers, self.calls = answers, []

    def __call__(self, args, timeout, stdin):
        """Record the call; answer from the longest matching prefix."""
        line = " ".join(args)
        self.calls.append((line, stdin))
        for prefix in sorted(self.answers, key=len, reverse=True):
            if line.startswith(prefix):
                return SimpleNamespace(returncode=0, stdout=self.answers[prefix], stderr="")
        return SimpleNamespace(returncode=0, stdout="", stderr="")


@pytest.fixture
def runner(monkeypatch):
    """A recording runner in place of real programs."""
    fake = FakeRunner({})
    monkeypatch.setattr(tools, "EXEC", fake)
    return fake


@pytest.fixture
def desktop_entries(tmp_path, monkeypatch):
    """A few desktop entries in the (temporary) XDG data folder."""
    folder = tmp_path / "data" / "applications"
    folder.mkdir(parents=True)
    entries = {
        "com.microsoft.VSCode": "Name=Visual Studio Code\nExec=code %F\n\n[Desktop Action new]\nName=New Window",
        "org.gnome.Nautilus": "Name=Files\nExec=nautilus --new-window %U",
        "WhatsApp": 'Name=WhatsApp\nExec=omarchy-launch-webapp "https://web.whatsapp.com/"\n'
                    "StartupWMClass=chrome-web.whatsapp.com__-Default",
        "hidden-thing": "Name=Hidden\nExec=hidden\nNoDisplay=true",
        "viewer-a": "Name=Viewer\nExec=a", "viewer-b": "Name=Viewer\nExec=b",
    }
    for name, body in entries.items():
        (folder / f"{name}.desktop").write_text(f"[Desktop Entry]\nType=Application\n{body}\n")
    return folder


def run(coroutine):
    """Run one coroutine to the end."""
    return asyncio.run(coroutine)


# ---------- rules (Kayra ledger + catalog cases) ----------

@pytest.mark.parametrize("text, kind, args", [
    ("work space five", "workspace.go", {"number": "5"}),  # Kayra B2
    ("park space 5", "workspace.go", {"number": "5"}),  # Kayra B2: how STT hears "workspace"
    ("open workspace 3", "workspace.go", {"number": "3"}),  # workspace beats "open X"
    ("go to an empty workspace", "workspace.go", {"number": "empty"}),
    ("shut down the computer", "power.action", {"op": "shutdown"}),
    ("lock the screen", "session.lock", {}),
    ("next song", "media.control", {"op": "next"}),
    ("stop the music", "media.control", {"op": "pause"}),  # "stop" alone stays a control word
    ("set the volume to forty five percent", "volume.set", {"level": "45"}),
    ("turn it up", "volume.set", {"level": "+10"}),
    ("unmute the mic", "mic.mute", {"on": False}),
    ("turn on my mic", "mic.mute", {"on": False}),  # F219 (11-26 22:47): went to Claude
    ("Turn on my microphone.", "mic.mute", {"on": False}),
    ("turn my mic off", "mic.mute", {"on": True}),
    ("turn off wi-fi", "wifi.off", {}),
    ("enable bluetooth", "bluetooth.set", {"on": True}),
    ("do not disturb on", "dnd.set", {"on": True}),
    ("what's my battery", "device.info", {"topic": "battery"}),
    ("cancel all timers", "timer.cancel", {"which": "all"}),
    ("press control shift t", "input.keys", {"keys": "ctrl+shift+t"}),
    ("double click", "mouse.click", {"button": "left", "double": True}),
])
def test_rules(text, kind, args):
    assert rules.match(text) == (kind, args)


@pytest.mark.parametrize("text", ["shut down", "turn off", "restart"])
def test_power_target_boundary(text):
    kind, args = rules.match(text)  # "shut down" alone is never the computer (Kayra)
    assert kind == "say" and "me or the computer" in args["text"]


@pytest.mark.parametrize("text", ["on", "well", "open it", "open the door", "close (app name)", "tell me a joke",
                                  "press banana", "workspace 42", ""])
def test_not_rules(text, desktop_entries):
    assert rules.match(text) is None  # Kayra B6 / placeholder guard / unknown names fall through


@pytest.mark.parametrize("text", ["close this tab", "close the tab", "close the current tab", "close that tab"])
def test_closing_a_tab_presses_ctrl_w_never_closes_the_window(text):
    """F14 (11-19 17:53): a tab request closed the whole Chrome window (and the WhatsApp extension with it)."""
    assert rules.match(text) == ("input.keys", {"keys": "ctrl+w"})


def test_claude_is_told_a_tab_is_not_a_window_and_a_remark_is_not_a_request():
    """F14: the brain's instructions and its window tool say so."""
    from jarvis.brain.claude import agent
    from jarvis.brain.claude import tools as claude_tools

    prompt = agent.system_prompt(False)
    assert "A tab is not a window" in prompt and "Act only on a request" in prompt
    window = next(t for t in claude_tools.TOOLS if t["name"] == "window")
    # F497: a tab is closed by the browser tool's close_tab (checked), never by a key press meant for another window
    assert "op close_tab" in window["description"] and "ui.close" in window["description"]
    browser_tool = next(t for t in claude_tools.TOOLS if t["name"] == "browser")
    assert "close_tab" in browser_tool["inputSchema"]["properties"]["op"]["enum"]


def test_a_bare_skip_is_a_media_command_only_while_a_player_is_open(monkeypatch):
    """F3: "skip" with no media player open meant WhatsApp, not "next track": it is no rule then."""
    from jarvis.hands import media

    monkeypatch.setattr(media, "players", lambda: [])
    assert rules.match("skip") is None and rules.match("next") is None
    assert rules.match("next song") == ("media.control", {"op": "next"})  # clearly media: always a rule
    monkeypatch.setattr(media, "players", lambda: ["org.mpris.MediaPlayer2.spotify"])
    assert rules.match("skip") == ("media.control", {"op": "next"})


def test_rules_resolve_apps_and_bind_windows(desktop_entries, hypr):
    assert rules.match("open vs code") == ("app.open", {"name": "Visual Studio Code"})
    assert rules.match("switch to files") == ("window.focus", {"name": "Files"})  # open -> focus, not launch
    assert rules.match("close this window") == ("window.close", {"address": "0xa", "title": "main.py"})
    assert rules.match("open viewer") is None  # two apps share the name: never a guess


def test_reminder_keeps_capitals_and_times():
    kind, args = rules.match("Remind me to call Mom at 9:30 p.m.")
    assert kind == "timer.set" and args["text"] == "call Mom"
    assert time.localtime(args["due"]).tm_hour == 21 and time.localtime(args["due"]).tm_min == 30
    assert abs(rules.match("set a timer for 10 minutes")[1]["due"] - (time.time() + 600)) < 2


def test_numbers_durations_clock():
    assert [rules.number(w) for w in ("7", "seven", "twenty five", "a hundred", "lots")] == [7, 7, 25, 100, None]
    assert rules.duration("one and a half hours") == 5400 and rules.duration("half an hour") == 1800
    afternoon = datetime(2026, 11, 16, 15, 0)
    assert datetime.fromtimestamp(rules.clock_time("7", afternoon)).hour == 19  # "at 7" at 3 pm = 7 pm
    assert datetime.fromtimestamp(rules.clock_time("9 am", afternoon)).day == 17  # passed today -> tomorrow
    assert rules.clock_time("25 30", afternoon) is None


def test_orchestrator_tiers():
    assert orchestrator.decide("volume 40").tier == "rule"
    assert orchestrator.decide("stop").tier == "control"  # control words come first
    assert orchestrator.decide("put chrome next to the terminal").tier == "placeholder"
    # F44: since 11-21 "open chrome on workspace two" is a rule (the window is moved there and checked)
    assert orchestrator.decide("open chrome on workspace two").action == "browser.open"


# ---------- apps ----------

def test_apps_exact_identity(desktop_entries):
    assert apps.find("visual studio code").id == "com.microsoft.VSCode"
    assert apps.find("vs code").id == "com.microsoft.VSCode"  # alias
    assert apps.find("hidden") is None and apps.find("new window") is None  # NoDisplay / an action section
    assert apps.find("code editor") is None and apps.find("on") is None


def test_web_app_owns_windows_of_any_profile(desktop_entries):
    whatsapp = apps.find("whatsapp")
    other_profile = hyprland.Window("0x1", "chrome-web.whatsapp.com__-Profile_1", "", "1", False, 0, False, 0)
    assert whatsapp.owns(other_profile)  # Kayra: the class names one profile, the window may use another


def test_open_focuses_or_launches(desktop_entries, hypr, runner):
    assert apps.open_app(apps.find("files")) == "Files is in front, on workspace 5."  # F316: where it was
    hypr.clients.pop()  # Files closed: now it has to be started
    hypr_add = {"address": "0xc", "class": "org.gnome.Nautilus", "title": "Home", "workspace": {"name": "2"},
                "floating": False, "fullscreen": 0, "pinned": False, "focusHistoryID": 0, "mapped": True}
    runner.answers["uwsm-app"] = ""
    original = runner.__call__

    def start_app(args, timeout, stdin):
        """Launching makes the window appear, like the real app would."""
        hypr.clients.append(hypr_add)
        return original(args, timeout, stdin)

    tools.EXEC = start_app
    assert apps.open_app(apps.find("files")) == "Files is open."


# ---------- Hyprland dispatch ----------

def test_dispatch_lua_first_then_legacy(monkeypatch):
    old = FakeHyprland(lua=False)
    monkeypatch.setattr(hyprland, "SEND", old)
    monkeypatch.setattr(hyprland, "_LUA", {"works": None})
    hyprland.go_to_workspace("3")
    assert old.sent == ['dispatch hl.dsp.focus({ workspace = "3" })', "dispatch workspace 3"]
    hyprland.go_to_workspace("4")
    assert old.sent[-1] == "dispatch workspace 4" and len(old.sent) == 3  # learned: no Lua attempt again


def test_dispatch_error_string_is_not_success(monkeypatch):
    monkeypatch.setattr(hyprland, "SEND", lambda command: "error: something")  # Kayra 0.55 lesson
    monkeypatch.setattr(hyprland, "_LUA", {"works": None})
    with pytest.raises(RuntimeError):
        hyprland.go_to_workspace("3")


# ---------- through the gate: run, verify, undo ----------

def test_workspace_go_verify_and_undo(hypr):
    gate = Gate()
    outcome = run(gate.submit(Action("workspace.go", {"number": "4"}, "cli")))
    assert outcome.status == "done" and outcome.message == "Workspace 4." and hypr.workspace == "4"
    assert run(gate.undo()).status == "done" and hypr.workspace == "2"


def test_move_window_binds_target_and_undoes(hypr):
    gate = Gate()
    assert run(gate.submit(Action("workspace.move_window", {"number": "empty"}, "cli"))).status == "done"
    assert hypr.client("0xa")["workspace"]["name"] == "1"  # lowest-numbered empty workspace
    run(gate.undo())
    assert hypr.client("0xa")["workspace"]["name"] == "2"


def test_window_state_toggle_and_undo(hypr):
    gate = Gate()
    assert run(gate.submit(Action("window.state", {"op": "maximize"}, "cli"))).status == "done"
    assert hypr.client("0xa")["fullscreen"] == 1
    run(gate.undo())
    assert hypr.client("0xa")["fullscreen"] == 0


def test_minimize_hides_and_undo_brings_back(hypr):
    gate = Gate()
    assert run(gate.submit(Action("window.minimize", {}, "cli"))).status == "done"
    assert "0xa" not in [w.address for w in hyprland.windows()]  # hidden from view …
    assert hyprland.find("0xa").workspace == "special:minimized"  # … but still found by address
    run(gate.undo())
    assert hypr.client("0xa")["workspace"]["name"] == "2"


def test_close_asks_and_closes_exactly_the_bound_window(hypr):
    gate = Gate()
    outcome = run(gate.submit(Action("window.close", rules.match("close this window")[1], "voice")))
    assert outcome.status == "asked"  # floor: closing can lose work
    assert outcome.message == 'Close the window "main.py"?'  # capitals kept (v1.9 lowercased the rest)
    hyprland.focus(hyprland.find("0xb"))  # focus moves before you answer
    run(gate.answer(outcome.token, True, "voice"))
    assert [c["address"] for c in hypr.clients] == ["0xb"]  # the window asked about, not the focused one


def test_own_windows_are_never_targets(hypr):
    hypr.clients[0]["class"] = "jarvis-overlay"
    assert all(w.address != "0xa" for w in hyprland.windows())


def test_volume_relative_capped_verified_and_undone(runner, monkeypatch):
    monkeypatch.setattr(tools, "have", lambda program: False)  # no Omarchy: the default speaker through wpctl
    state = {"volume": 0.95}

    def wpctl(args, timeout, stdin):
        """A tiny PipeWire: remembers the volume."""
        runner.calls.append((" ".join(args), stdin))
        if args[1] == "set-volume":
            state["volume"] = float(args[3])
        return SimpleNamespace(returncode=0, stdout=f"Volume: {state['volume']:.2f}", stderr="")

    tools.EXEC = wpctl
    gate = Gate()
    outcome = run(gate.submit(Action("volume.set", {"level": "+10"}, "cli")))
    assert outcome.message == "Volume 100." and state["volume"] == 1.0  # never above 100 %
    run(gate.undo())
    assert state["volume"] == 0.95


class FakeSpeakers:
    """pactl and Omarchy's sink resolver over two sinks: a DSP filter in front (the default) and the real speaker
    under it, each with its own volume and mute (the owner's PC, 11-25)."""
    REAL, FILTER = "alsa_output.pci-0000_65_00.6.analog-stereo", "effect_input.laptop_speaker_studio"

    def __init__(self):
        self.sinks = {self.REAL: [40, False], self.FILTER: [100, False]}

    def __call__(self, args, timeout, stdin):
        out = ""
        if args[0] == "omarchy-audio-output-sink":
            out = self.REAL
        elif args[:2] == ["pactl", "get-sink-volume"]:
            out = f"Volume: front-left: 26214 /  {self.sinks[args[2]][0]}% / -23.88 dB"
        elif args[:2] == ["pactl", "get-sink-mute"]:
            out = f"Mute: {'yes' if self.sinks[args[2]][1] else 'no'}"
        elif args[:2] == ["pactl", "set-sink-volume"]:
            self.sinks[args[2]][0] = int(args[3].rstrip("%"))
        elif args[:2] == ["pactl", "set-sink-mute"]:
            self.sinks[args[2]][1] = args[3] == "1"
        else:
            raise AssertionError(args)
        return SimpleNamespace(returncode=0, stdout=out, stderr="")


def test_volume_and_mute_change_the_real_speaker_the_keys_and_bar_use(monkeypatch):
    """Live 11-25: Jarvis changed the DSP filter's level and mute (the default sink), so the top bar showed another
    number and the keyboard's mute key (which toggles the real speaker) could not unmute it."""
    speakers = FakeSpeakers()
    monkeypatch.setattr(tools, "EXEC", speakers)
    monkeypatch.setattr(tools, "have", lambda program: program == "omarchy-audio-output-sink")
    assert media.set_volume("50") == 50
    media.set_mute(True)
    assert speakers.sinks == {FakeSpeakers.REAL: [50, True], FakeSpeakers.FILTER: [100, False]}
    assert media.audio() == (50, True)
    assert media.set_volume("+10") == 60 and speakers.sinks[FakeSpeakers.REAL] == [60, False]  # unmutes too


def test_volume_up_never_lowers_a_speaker_above_100(monkeypatch):
    """The keys go to 150 %: "volume up" at 120 % must not drop it to the old 100 % cap."""
    speakers = FakeSpeakers()
    speakers.sinks[FakeSpeakers.REAL][0] = 120
    monkeypatch.setattr(tools, "EXEC", speakers)
    monkeypatch.setattr(tools, "have", lambda program: program == "omarchy-audio-output-sink")
    assert media.set_volume("+10") == 120
    assert media.set_volume("-10") == 110


def test_brightness_never_below_minimum(runner, monkeypatch):
    monkeypatch.setattr(tools, "have", lambda program: program == "omarchy-brightness-display")
    runner.answers["omarchy-brightness-display --no-osd"] = "8"
    assert media.set_brightness("-10") == media.MIN_BRIGHTNESS
    assert runner.calls[-1][0] == f"omarchy-brightness-display {media.MIN_BRIGHTNESS}%"


def test_risk_classes():
    """D128/D129: every cell of the table (policy.py): read and view always run; change asks only at "ask"; loss and
    floor ask, except at "free" (a countdown); always asks at every level; deny never runs."""
    def decide(kind, args, level):
        """The policy decision for one action at a level."""
        return policy.classify(Action(kind, args, "voice"), registry.get(kind), level).decision

    cases = {  # kind, args -> (ask, task, free)
        ("device.info", (("topic", "time"),)): ("ALLOW", "ALLOW", "ALLOW"),  # read
        ("volume.set", (("level", "+0"),)): ("ALLOW", "ALLOW", "ALLOW"),  # view
        ("workspace.go", (("number", "2"),)): ("ALLOW", "ALLOW", "ALLOW"),  # view
        ("wifi.on", ()): ("CONFIRM", "ALLOW", "ALLOW"),  # change
        ("wifi.off", ()): ("CONFIRM", "CONFIRM", "COUNTDOWN"),  # loss
        ("power.action", (("op", "sleep"),)): ("CONFIRM", "CONFIRM", "COUNTDOWN"),  # loss
        ("power.action", (("op", "shutdown"),)): ("CONFIRM", "CONFIRM", "COUNTDOWN"),  # floor (D129)
        ("power.action", (("op", "restart"),)): ("CONFIRM", "CONFIRM", "COUNTDOWN"),  # floor (D129)
        ("shell.run", (("command", "touch x"),)): ("CONFIRM", "ALLOW", "ALLOW"),  # D334: an ordinary change
        ("shell.run", (("command", "true"),)): ("CONFIRM", "CONFIRM", "COUNTDOWN"),  # D334: unknown = loss
        ("screen.click", (("text", "Pay now"),)): ("CONFIRM", "CONFIRM", "CONFIRM"),  # always
        ("shell.run", (("command", "rm -rf x"),)): ("CONFIRM", "CONFIRM", "COUNTDOWN"),  # D334: deleting is loss
        ("shell.run", (("command", "sudo rm -rf x"),)): ("CONFIRM", "CONFIRM", "CONFIRM"),  # D334: sudo asks
        ("shell.run", (("command", "pkill x"),)): ("DENY", "DENY", "DENY"),  # never by name
    }
    for (kind, args), wanted in cases.items():
        assert tuple(decide(kind, dict(args), level) for level in policy.LEVELS) == wanted, kind


def test_closing_counts_down_at_free_and_a_terminal_asks_at_task(hypr):
    """D128/D129: closing one window is "loss", a terminal "floor": both ask at "task"; at "free" both are said
    first and "stop" cancels them."""
    hypr.clients.append({"address": "0xt", "class": "com.mitchellh.ghostty", "title": "make build",
                         "workspace": {"name": "2"}, "floating": False, "fullscreen": 0, "pinned": False,
                         "focusHistoryID": 3, "mapped": True})
    said, go = [], {"ahead": True}

    async def countdown(words, quiet=False, shown=False):
        said.append(words)
        return go["ahead"]

    gate = Gate()
    gate.countdown = countdown
    assert run(gate.submit(Action("window.close", {"address": "0xt"}, "voice"))).status == "asked"  # task
    config.set_value("safety.level", "free")
    go["ahead"] = False  # "stop" during the countdown
    stopped = run(gate.submit(Action("window.close", {"address": "0xb"}, "voice")))
    assert stopped.status == "failed" and stopped.message == "Okay, I won't." and hyprland.find("0xb")
    go["ahead"] = True
    assert run(gate.submit(Action("window.close", {"address": "0xb"}, "voice"))).status == "done"
    assert run(gate.submit(Action("window.close", {"address": "0xt"}, "voice"))).status == "done"  # terminal
    assert hyprland.find("0xb") is None and hyprland.find("0xt") is None and len(said) == 3
    no_voice = Gate()  # no countdown available (tests, usertests): asked instead, the safe way round
    assert run(no_voice.submit(Action("window.close", {"address": "0xa"}, "voice"))).status == "asked"


# ---------- input, media, system ----------

def test_shortcut_is_one_wtype_call(runner):
    keymouse.press_keys("Ctrl + Shift + T")
    assert runner.calls == [("wtype -M ctrl -M shift -k t -m shift -m ctrl", None)]  # Kayra: no stuck modifiers
    with pytest.raises(ValueError):
        keymouse.parse_keys("hyper+x")


def test_typing_goes_on_stdin(runner):
    keymouse.type_text("rm -rf ~; echo 'hi'")
    assert runner.calls == [("wtype -", "rm -rf ~; echo 'hi'")]  # text is never part of a command line


def test_dry_run_records_and_runs_nothing(runner, hypr, monkeypatch):
    monkeypatch.setattr(tools, "DRY_RUN", [])
    keymouse.press_keys("ctrl+c")
    hyprland.go_to_workspace("3")
    assert runner.calls == [] and hypr.workspace == "2"
    assert tools.DRY_RUN == ["wtype -M ctrl -k c -m ctrl", 'hyprland dispatch hl.dsp.focus({ workspace = "3" })']


def test_media_picks_the_playing_player(runner):
    runner.answers.update({
        "gdbus call --session --dest org.freedesktop.DBus": "(['org.mpris.MediaPlayer2.mpv', "
                                                            "'org.mpris.MediaPlayer2.spotify'],)",
        "gdbus call --session --dest org.mpris.MediaPlayer2.mpv --object-path /org/mpris/MediaPlayer2 --method "
        "org.freedesktop.DBus.Properties.Get org.mpris.MediaPlayer2.Player PlaybackStatus": "(<'Paused'>,)",
        "gdbus call --session --dest org.mpris.MediaPlayer2.spotify --object-path /org/mpris/MediaPlayer2 --method "
        "org.freedesktop.DBus.Properties.Get org.mpris.MediaPlayer2.Player PlaybackStatus": "(<'Playing'>,)",
    })
    assert media.pick_player("pause") == "org.mpris.MediaPlayer2.spotify"
    assert media.pick_player("play") == "org.mpris.MediaPlayer2.mpv"


def test_battery_from_sysfs(tmp_path, monkeypatch):
    cell = tmp_path / "BAT0"
    cell.mkdir()
    for name, value in {"capacity": "42", "status": "Discharging", "charge_now": "3000000",
                        "current_now": "2000000"}.items():
        (cell / name).write_text(value)
    monkeypatch.setattr(hands_system, "POWER_SUPPLY", tmp_path)
    assert hands_system.info("battery") == "Battery is at 42 %, discharging. About 1 hours 30 minutes left."


# ---------- timers ----------

def test_timer_fires_and_survives_restart(runner):
    fired = []
    timers.ON_DUE[:] = [fired.append]
    timers.start()
    timers.add(time.time() + 0.05, "tea")
    timers.add(time.time() + 3600, "later")
    assert tools.wait_for(lambda: fired, 2)
    assert fired[0].text == "tea" and any("notify-send" in call for call, _ in runner.calls)
    timers.stop()  # daemon restart: the hour-long one is still saved
    timers.start()
    assert [t.text for t in timers.pending()] == ["later"]
    assert timers.cancel("all") == 1 and timers.pending() == []
    timers.ON_DUE.clear()


def test_missed_timer_is_late(runner):
    fired = []
    timers.ON_DUE[:] = [fired.append]
    timers.start()
    timers.add(time.time() + 3600, "meeting")
    timers.stop()
    saved = timers._file()
    data = json.loads(saved.read_text())
    data[0]["due"] = time.time() - 600  # it came due while Jarvis was off
    saved.write_text(json.dumps(data))
    timers.start()
    assert tools.wait_for(lambda: fired, 2) and fired[0].late and "Sorry" in fired[0].words()
    timers.ON_DUE.clear()


def test_timer_set_through_the_gate_can_be_undone(runner):
    config.set_value("safety.level", "task")
    timers.start()
    gate = Gate()
    outcome = run(gate.submit(Action("timer.set", {"due": time.time() + 600, "text": ""}, "voice")))
    assert outcome.status == "done" and "in 10 minutes" in outcome.message
    run(gate.undo())
    assert timers.pending() == []


def test_a_failing_notification_is_logged_once_and_the_timer_still_fires(monkeypatch, caplog):
    """F29 (11-20 12:01): notify-send failed (no notification service). The timer still reaches the daemon (which
    speaks it, or shows a caption when it can't speak), and the failure is logged once, not at every timer."""
    def broken(args, timeout, stdin):
        raise tools.Unavailable("notify-send failed: The name is not activatable")

    monkeypatch.setattr(tools, "EXEC", broken)
    monkeypatch.setitem(timers.NOTIFY, "ok", True)
    fired = []
    timers.ON_DUE[:] = [fired.append]
    timers.start()
    timers.add(time.time() + 0.02, "tea")
    timers.add(time.time() + 0.04, "coffee")
    assert tools.wait_for(lambda: len(fired) == 2, 2)
    timers.stop()
    timers.ON_DUE.clear()
    assert not timers.NOTIFY["ok"]
    assert sum("timer notification failed" in r.getMessage() for r in caplog.records) == 1


def test_two_timers_failing_at_once_log_it_once(monkeypatch, caplog):
    """F415 (12-12, GitHub's Mac): each timer fires on its own thread; two whose notifications failed together both
    logged the failure. Both are held inside the failing command until the other one is there too."""
    import threading

    both_in = threading.Barrier(2, timeout=5)

    def broken(args, timeout, stdin):
        both_in.wait()  # the two threads fail at the same moment
        raise tools.Unavailable("notify-send failed: The name is not activatable")

    class SlowFlag(dict):
        """NOTIFY with a slow read: both threads read it before either sets it, unless the read is locked."""

        def __getitem__(self, key):
            value = super().__getitem__(key)
            time.sleep(0.05)  # read, then held: the other thread reads the same value meanwhile
            return value

    monkeypatch.setattr(tools, "EXEC", broken)
    monkeypatch.setattr(timers, "NOTIFY", SlowFlag(ok=True))
    fired = []
    timers.ON_DUE[:] = [fired.append]
    timers.start()
    now = time.time()
    timers.add(now + 0.02, "tea")
    timers.add(now + 0.02, "coffee")
    assert tools.wait_for(lambda: len(fired) == 2, 5)
    timers.stop()
    timers.ON_DUE.clear()
    assert sum("timer notification failed" in r.getMessage() for r in caplog.records) == 1


def test_a_claude_code_terminal_is_never_closed_but_the_claude_app_is(hypr):
    """F26 (11-20 22:52): "close the app running in workspace 5" offered to close the owner's Claude Code session: a
    terminal running Claude Code is never closed. F133 (11-23 01:57): the Claude desktop app is closed like any app
    ("close claude", "close everything"): its window is hidden off the screen, never closed, so its background process
    keeps running. Closing a workspace names each window; the list says what runs where."""

    def client(address, cls, title):
        return {"address": address, "class": cls, "title": title, "workspace": {"name": "5"}, "floating": False,
                "fullscreen": 0, "pinned": False, "focusHistoryID": 5, "mapped": True}

    hypr.clients += [client("0xc", "com.anthropic.Claude", "Claude"),
                     client("0xd", "com.mitchellh.ghostty", "✳ claude ~/Jarvis"),
                     client("0xe", "chrome-web.whatsapp.com__-Default", "WhatsApp")]
    gate = Gate()
    listed = desktop._list_windows()
    assert "claude ~/Jarvis\" (protected)" in listed and "Claude\" (protected)" not in listed and "WhatsApp" in listed
    outcome = run(gate.submit(Action("windows.close_workspace", {"number": "5"}, "voice")))
    assert outcome.status == "asked" and "Nautilus" in outcome.message and "workspace 5" in outcome.message
    assert "Claude 'Claude'" in outcome.message and "ghostty" not in outcome.message  # the app goes, the terminal not
    run(gate.answer(outcome.token, True, "voice"))
    assert sorted(c["address"] for c in hypr.clients) == ["0xa", "0xc", "0xd"]  # WhatsApp went
    assert hyprland.find("0xc").workspace == apps.MINIMIZED  # F133: the Claude app is hidden, its process untouched
    with pytest.raises(PermissionError):  # the last guard, whatever asked for it
        apps.close_windows([hyprland.find("0xd")])


def test_a_window_is_found_by_words_from_its_title(hypr):
    """F36 (11-20 13:46): "switch to the Meet tab" was refused. A tab in front of its window is found by its title;
    none or several matches are said, never guessed."""
    from jarvis.brain.claude import tools as claude_tools

    hypr.clients[1]["title"] = "Meet - weekly sync - Google Chrome"
    gate = Gate()
    action = claude_tools.to_actions("window", {"op": "focus_title", "title": "meet"})[0]
    outcome = run(gate.submit(action))
    assert outcome.status == "done" and hyprland.active().address == "0xb"
    missing = run(gate.submit(Action("window.focus_title", {"title": "calendar"}, "claude")))
    assert missing.status == "failed" and "no window or browser tab shows" in missing.message  # F36: tabs searched too
