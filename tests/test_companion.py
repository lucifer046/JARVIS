"""The desktop companion's daemon side (v1.18): the jarvis.localhost address, opening the web UI as an
app window, the [companion] settings in the snapshot, the new events and commands, today's numbers,
setup.py's launcher entry, that every QML file stays within the size limit, the four characters (D111)
and the "mishap" event that makes the character crash its head.

No test opens a window: the QML itself is checked by usertests/companion.py (gallery, cycle, panel).
"""

import asyncio
import json
import time
from pathlib import Path

import pytest

import main
import setup
from jarvis.actions.gate import Gate
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import config, paths
from jarvis.core.events import Bus
from jarvis.ipc import web
from jarvis.services import history
from tests.test_web import HEADERS, login, run_with_web, session

UI = Path(__file__).resolve().parents[1] / "ui" / "quickshell"


# ---------- the web UI address (D101) ----------

def test_jarvis_localhost_is_allowed_and_ui_url_uses_it(capsys):
    async def check(base):
        port = base.rsplit(":", 1)[1]
        async with session() as s:
            for host in (f"jarvis.localhost:{port}", f"localhost:{port}", f"[::1]:{port}"):
                async with s.get(f"{base}/", headers={"Host": host}) as r:
                    assert r.status == 200, host
            async with s.get(f"{base}/", headers={"Host": f"jarvis.example.com:{port}"}) as r:
                assert r.status == 403  # only our own names (DNS rebinding)
            async with s.post(f"{base}/api/login", json={"token": web.ui_token()},
                              headers={**HEADERS, "Origin": f"http://jarvis.localhost:{port}"}) as r:
                assert r.status == 200  # the app window's own origin
        url = web.ui_url("history")
        assert url.startswith(f"http://jarvis.localhost:{port}/#token=") and url.endswith("&page=history")

    run_with_web(check)


def test_ui_url_refuses_unknown_pages():
    paths.ensure()
    web.port_file().parent.mkdir(parents=True, exist_ok=True)
    web.port_file().write_text("8765")
    try:
        try:
            web.ui_url("../evil")
            raise AssertionError("an unknown page was accepted")
        except ValueError:
            pass
    finally:
        web.port_file().unlink()


def test_open_command_prefers_a_chrome_app_window(monkeypatch):
    paths.ensure()
    monkeypatch.setattr(web.shutil, "which", lambda name: "/usr/bin/" + name if name == "google-chrome" else None)
    command = web.open_command("http://jarvis.localhost:8765/#token=x")
    # D250 (F326): Jarvis's own Chrome, so Open Browser Use never sees the window and never puts a tab in it
    assert command[0] == "google-chrome" and command[-1] == "--app=http://jarvis.localhost:8765/#token=x"
    assert f"--user-data-dir={paths.folder('cache') / 'ui-chrome'}" in command
    assert not [part for part in command if part.startswith("--profile-directory")]
    monkeypatch.setattr(web.shutil, "which", lambda name: None)
    assert web.open_command("http://x/")[0] == "xdg-open"  # no Chrome: the default browser


def test_the_window_outlives_a_restart_of_the_service(monkeypatch):
    """F356: opened by jarvis.service, the window starts in a systemd scope of its own, so a restart of the service
    (which stops every process in it) leaves it open on the same address; from a terminal nothing is added."""
    paths.ensure()
    monkeypatch.setattr(web.shutil, "which", lambda name: "/usr/bin/" + name if name in ("google-chrome",
                                                                                       "systemd-run") else None)
    monkeypatch.delenv("INVOCATION_ID", raising=False)
    assert web.open_command("http://x/")[0] == "google-chrome"  # a terminal: as before
    monkeypatch.setenv("INVOCATION_ID", "abc")  # inside a systemd unit
    command = web.open_command("http://jarvis.localhost:28653/#token=x")
    assert command[:5] == ["systemd-run", "--user", "--scope", "--collect", "--quiet"]
    assert command[command.index("--") + 1] == "google-chrome" and command[-1].endswith("28653/#token=x")
    monkeypatch.setattr(web.shutil, "which", lambda name: "/usr/bin/" + name if name == "google-chrome" else None)
    assert web.open_command("http://x/")[0] == "google-chrome"  # no systemd-run: started as before


# ---------- snapshot, settings, commands ----------

def test_snapshot_has_the_companion_settings_and_set_publishes_them(capsys):
    async def check(base):
        async with session() as s:
            await login(s, base)
            async with s.get(f"{base}/api/status") as r:
                snap = (await r.json())["result"]
            assert snap["companion"]["character"] == "jarvis" and snap["answering"] is None
            assert snap["camera"] is False  # the web rail's Gestures button reads this (v1.27 known issue)
            async with s.post(f"{base}/api/set", json={"key": "companion.character", "value": "owl"},
                              headers=HEADERS) as r:
                assert (await r.json())["result"] == {"companion.character": "owl"}
            async with s.post(f"{base}/api/today", json={}, headers=HEADERS) as r:
                assert (await r.json())["result"]["requests"] == 0
            async with s.post(f"{base}/api/fresh", json={}, headers=HEADERS) as r:
                assert (await r.json())["result"] == "fresh conversation"
            async with s.post(f"{base}/api/switch", json={"name": "bogus", "on": True}, headers=HEADERS) as r:
                assert r.status == 400
            # the web rail's Gestures button: the same switch as the panel (off: no camera is ever started here)
            async with s.post(f"{base}/api/switch", json={"name": "gestures", "on": False}, headers=HEADERS) as r:
                assert (await r.json())["result"] == "off"

    run_with_web(check)
    assert config.get("companion.character") == "owl"


def test_companion_size_is_a_live_setting_with_the_same_three_sizes_everywhere(capsys):
    """Bug F148 (D167): the size is companion.size (small | medium | large), not a scroll-wheel factor saved
    in companion.json; the snapshot carries it, so the overlay follows a change at once."""
    async def check(base):
        async with session() as s:
            await login(s, base)
            async with s.get(f"{base}/api/status") as r:
                assert (await r.json())["result"]["companion"]["size"] == "medium"
            async with s.post(f"{base}/api/set", json={"key": "companion.size", "value": "small"},
                              headers=HEADERS) as r:
                assert (await r.json())["result"] == {"companion.size": "small"}

    run_with_web(check)
    assert config.get("companion.size") == "small"
    shell = (UI / "shell.qml").read_text()
    # the overlay maps every size to a unit, medium (4) smaller than the old fixed 6, and has no wheel resize
    assert "({ small: 3, medium: 4, large: 6 })[prefs.size]" in shell
    assert "onWheel" not in shell and "place.size" not in shell
    # the bar panel and the web UI's Settings offer the same three sizes
    panel = (UI / "Panel.qml").read_text()
    settings = (UI.parents[0] / "web" / "src" / "pages" / "Settings.vue").read_text()
    for size in ("small", "medium", "large"):
        assert f'value: "{size}"' in panel and f'value: "{size}"' in settings


def test_a_running_action_is_published_before_it_finishes():
    async def scenario():
        bus = Bus()
        queue = bus.subscribe()
        gate = Gate(bus.publish)
        await gate._run(Action("jarvis.setting", {"key": "voice.speed", "value": 1.1}, "cli"))
        events = [queue.get_nowait() for _ in range(queue.qsize())]
        return [e["event"] for e in events], events[0]

    paths.ensure()
    names, first = asyncio.run(scenario())
    assert names[0] == "doing" and names[-1] == "action"
    assert first["kind"] == "jarvis.setting" and "voice.speed" in first["text"]


def test_fresh_forgets_what_it_points_at():
    orchestrator._STATE["target"] = {"app": "firefox", "at": time.time()}
    orchestrator.fresh()
    assert orchestrator.last_target() is None


def test_today_counts_only_todays_heard_turns():
    paths.ensure()
    now = time.time()
    turns = [{"at": now, "text": "volume up", "tier": "rule", "actions": [{"kind": "volume.set", "status": "done"}],
              "ms": {"first_words": 300}},
             {"at": now, "text": "what is a qubit", "tier": "claude", "actions": None, "ms": {"first_words": 900}},
             {"at": now, "text": None, "tier": None},  # nothing heard: not a request
             {"at": now - 3 * 86400, "text": "old", "tier": "claude"}]
    (paths.folder("data") / "turns.jsonl").write_text("".join(json.dumps(t) + "\n" for t in turns))
    numbers = history.today()
    assert numbers["requests"] == 2 and numbers["brains"] == {"rule": 1, "claude": 1}
    assert numbers["actions"] == 1 and numbers["first_words_ms"] == 900


@pytest.mark.linux_only
def test_ram_counts_the_daemon_and_the_processes_it_started():
    import subprocess
    import sys

    from jarvis.ipc import commands
    alone = commands.own_memory_kb()
    assert alone > 0
    # a child that holds ~50 MB of its own: the total must grow by about that much
    child = subprocess.Popen([sys.executable, "-c", "import time; b = bytearray(50 * 2**20); time.sleep(30)"])
    try:
        for _ in range(50):  # wait until the child has filled its memory
            if commands._process_kb(child.pid) > 40 * 1024:
                break
            time.sleep(0.05)
        assert commands.own_memory_kb() - alone > 40 * 1024
    finally:
        child.kill()
        child.wait(timeout=5)
    assert commands._process_kb(child.pid) == 0  # an ended process counts as nothing


def test_the_daemon_passes_the_place_file_to_the_overlay(monkeypatch):
    started = []
    monkeypatch.setattr(main.shutil, "which", lambda name: "/usr/bin/qs")
    monkeypatch.setattr(main.subprocess, "Popen", lambda args, **kw: started.append((args, kw["env"])) or _Done())

    async def check(base):
        return None

    config.set_value("companion.enabled", True)
    run_with_web(check)
    # D249: on a clean system a library lookup (ldconfig) may start first; the overlay is the qs start
    args, env = next((a, e) for a, e in started if a[:1] == ["qs"])
    assert args[:2] == ["qs", "-p"] and args[2].endswith("ui/quickshell")
    assert env["JARVIS_COMPANION_PLACE"] == str(paths.folder("data") / "companion.json")


class _Done:
    """A stand-in for the overlay process (already finished)."""
    def poll(self):
        """Finished."""
        return 0


# ---------- setup.py and the QML files ----------

def test_launcher_entry_opens_the_web_ui_and_is_marked_as_ours():
    entry = setup.launcher_entry()
    assert "Name=Jarvis" in entry and entry.splitlines()[4].endswith("run.py ui") and "X-Jarvis=1" in entry


def test_no_screen_share_rule_matches_the_overlay_layer_names():
    rule = setup.key_lines()[-1]
    assert "no_screen_share = true" in rule and "^jarvis-(overlay|bubble)$" in rule
    shell = (UI / "shell.qml").read_text()
    for name in ("jarvis-overlay", "jarvis-bubble"):
        assert f'WlrLayershell.namespace: "{name}"' in shell
    assert "jarvis-overlay" in (Path(__file__).resolve().parents[1] / "jarvis" / "hands" / "screen.py").read_text()


def test_every_qml_file_is_within_the_size_limit_and_speech_is_plain_text():
    for file in UI.rglob("*.qml"):
        assert len(file.read_text().splitlines()) <= 600, file
    # bubble and panel text comes from speech: it must never be read as markup (companion.md §0)
    for name in ("shell.qml", "PageHome.qml"):
        text = (UI / name).read_text()
        assert "textFormat: Text.PlainText" in text and "Text.RichText" not in text and "StyledText" not in text


# ---------- show in screen shares (owner's request after the install) ----------

def test_an_old_share_rule_line_is_replaced_not_doubled():
    old = 'hl.layer_rule({ match = { namespace = "^jarvis-(overlay|bubble)$" }, no_screen_share = true })'
    before = ["bind A", "", setup.BIND_MARK, *setup.key_lines()[:-1], old, "bind B"]  # every key but the rule
    after, added = setup.add_keys(before)
    assert old not in after and after.count(setup.key_lines()[-1]) == 1 and added == ["the no-screen-share rule"]
    assert setup.remove_keys(after) == ["bind A", "", "bind B"]


def test_the_share_rule_is_switchable_and_reads_the_setting():
    rule = setup.key_lines()[-1]
    assert rule.startswith("JARVIS_NO_SHARE = hl.layer_rule(") and str(setup.config_toml()) in rule
    # F355: hidden only when config.toml says so; shown is the default, so no setting or no file shows it
    assert "show_in_shares%s*=%s*false" in rule and "enabled = not" not in rule
    config.set_value("companion.show_in_shares", False)
    assert "show_in_shares = false" in paths.config_file().read_text()


def test_the_character_is_shown_in_screen_shares_by_default():
    """F355: people on a call saw a big black dot where the hover bot was (it was hidden from shares by default)."""
    from jarvis.core.config import DEFAULTS
    assert DEFAULTS["companion"]["show_in_shares"] is True
    assert "show_in_shares: true" in (UI / "Panel.qml").read_text()


def test_turning_show_in_shares_on_switches_the_rule_off(monkeypatch):
    from jarvis.hands import hyprland
    sent = []
    monkeypatch.setattr(hyprland, "SEND", lambda command: sent.append(command) or "ok")
    config.set_value("companion.show_in_shares", True)
    hyprland.apply_share_setting()
    config.set_value("companion.show_in_shares", False)
    hyprland.apply_share_setting()
    assert sent == ["eval if JARVIS_NO_SHARE then JARVIS_NO_SHARE:set_enabled(false) end",
                    "eval if JARVIS_NO_SHARE then JARVIS_NO_SHARE:set_enabled(true) end"]


# ---------- the characters and the head-crash (D111, owner's request 2026-11-17) ----------

CHARACTERS = ("jarvis", "panda", "owl", "penguin")


def test_the_four_characters_are_listed_everywhere_and_the_old_ones_are_gone():
    for kind in CHARACTERS:
        assert (UI / "mascots" / kind / f"{kind.capitalize()}.qml").is_file(), kind
        for name in ("shell.qml", "gallery.qml", "Panel.qml", "MiniMascot.qml"):
            assert f'"{kind}"' in (UI / name).read_text() or kind in (UI / name).read_text(), (kind, name)
    for old in ("auren", "veyra", "orb"):
        assert not (UI / "mascots" / old).exists(), old      # moved to archive/
        assert f'kind: "{old}"' not in (UI / "Panel.qml").read_text()
    # an old saved choice falls back to Jarvis: the shell only accepts the four
    assert '["jarvis", "panda", "owl", "penguin"].indexOf(prefs.character)' in (UI / "shell.qml").read_text()


def _report(outcome):
    """Run Conversation.report on one outcome without speaking; return the mishap kinds it published."""
    from jarvis.core.events import VoiceState
    from jarvis.services.conversation import Conversation

    async def scenario():
        bus = Bus()
        queue = bus.subscribe()
        conversation = Conversation(bus, VoiceState(bus))

        async def quiet(text):
            """Stand-in for speak(): nothing is said in a test."""
        conversation.speak = quiet
        await conversation.report(outcome)
        events = [queue.get_nowait() for _ in range(queue.qsize())]
        return [e["kind"] for e in events if e["event"] == "mishap"]

    return asyncio.run(scenario())


def test_a_failure_or_refusal_makes_the_character_crash_but_your_own_no_does_not():
    from jarvis.actions.gate import Outcome

    assert _report(Outcome("failed", "Firefox didn't open.")) == ["failed"]
    assert _report(Outcome("denied", "I won't do that: it is blocked.")) == ["refused"]
    assert _report(Outcome("failed", "Okay, I won't.")) == []
    assert _report(Outcome("done", "Opened Firefox.")) == []


def test_a_blocked_dangerous_request_makes_the_character_angry_instead_of_crashing():
    """D269: the gate refusing something Jarvis never does (here a deny-listed command) sends "angry" (blocked) and
    marks the outcome blocked, so no head-crash is added on top; an allowed or merely asked action sends nothing."""
    from jarvis.actions.gate import Gate, Outcome
    from jarvis.actions.registry import Action

    events = []
    gate = Gate(lambda event, **data: events.append((event, data)))
    refused = asyncio.run(gate.submit(Action("shell.run", {"command": "rm -rf /tmp/x"}, "voice")))
    assert refused.status == "denied" and refused.blocked
    assert ("angry", {"why": "blocked"}) in events
    events.clear()
    asyncio.run(gate.submit(Action("shell.run", {"command": "true"}, "voice")))  # an unknown command only asks
    assert not any(name == "angry" for name, _ in events)
    assert _report(Outcome("denied", "I won't do that: 'rm' is on the deny list.", blocked=True)) == []


def test_a_security_alert_said_out_loud_makes_the_character_angry(monkeypatch):
    """D269: a security alert spoken (now, or later in a summary) sends "angry" (security); other news doesn't."""
    from jarvis.services import delivery
    from tests.test_proactive import FakeConv

    async def free(conv, away=False):
        return ""
    monkeypatch.setattr(delivery, "why_not", free)
    monkeypatch.setattr(delivery, "_speak", lambda conv, text: asyncio.sleep(0))
    conv = FakeConv()
    alert = delivery.Item("security", "Someone tried to unlock the PC once, sir.", "urgent")
    asyncio.run(delivery.deliver(conv, alert))
    assert [e["why"] for e in conv.published("angry")] == ["security"]
    asyncio.run(delivery.deliver(conv, delivery.Item("jobs", "The download finished, sir.")))
    assert conv.published("angry") == []
    delivery.STATE["held"][:] = [delivery.Item("security", "x", brief="a new USB device was plugged in")]
    asyncio.run(delivery.release(conv, "away"))
    assert [e["why"] for e in conv.published("angry")] == ["security"]


def test_every_character_can_be_angry():
    """D269: the shared base has anger(), the shell passes Jarvis's "angry" event on, the gallery shows it, and each
    of the four drawings gives it a pose."""
    base = (UI / "mascots" / "common" / "MascotBase.qml").read_text()
    assert "function anger(why)" in base and '"angry"' in base
    assert "onAngryCountChanged" in (UI / "shell.qml").read_text()
    assert 'e.event === "angry"' in (UI / "JarvisLink.qml").read_text()
    assert 'label: "angry"' in (UI / "gallery.qml").read_text()
    for kind in ("jarvis", "panda", "owl", "penguin"):
        assert "wAngry" in (UI / "mascots" / kind / f"{kind.capitalize()}.qml").read_text(), kind


# ---------- the bar panel's new design (D202) ----------

def test_the_panel_command_gives_the_today_block(monkeypatch):
    """`ctl panel`: today's numbers, the study pace, focus, held, the next deadline and the agents (names only)."""
    from jarvis.actions import agents, day, focus, study
    from jarvis.hands.coding_agents import Agent
    from jarvis.ipc import panel_commands
    from jarvis.services import delivery
    day.forget_loaded()
    day.today().update(work=2 * 3600, study=40 * 60, active_from=time.time() - 3600)
    monkeypatch.setattr(agents, "live", lambda: [Agent("", "codex", "blocked", "/home/me/site", pid=5)])
    monkeypatch.setattr(focus, "active", lambda now=None: True)
    monkeypatch.setattr(focus, "until", lambda: time.time() + 600)
    monkeypatch.setattr(study, "upcoming", lambda days: [{"text": "DBMS exam " + "x" * 100, "valid_until": 2e9}])
    delivery.STATE["held"].append(delivery.Item("agents", "x"))
    found = panel_commands.panel_state()
    assert found["day"]["work_s"] == 7200 and found["held"] == 1 and found["focus_until"] > time.time()
    assert found["study"]["goal_s"] == config.get("worktime.study_goal_minutes") * 60
    assert found["next"]["text"].startswith("DBMS exam") and len(found["next"]["text"]) == 80
    assert found["agents"] == [{"label": "Codex in site", "status": "blocked", "trust": False}]


def test_held_says_what_was_held_and_forgets_it():
    from jarvis.ipc.panel_commands import PanelCommands
    from jarvis.services import delivery

    class Conv:
        def __init__(self):
            self.bus, self.spoken, self.started = Bus(), [], []

        async def cancel(self, origin):
            pass

        async def speak(self, text):
            self.spoken.append(text)

        def begin(self, work, origin, kind):
            self.started.append(asyncio.ensure_future(work))

    commands = PanelCommands()
    commands.conv = Conv()
    delivery.STATE["held"].append(delivery.Item("agents", "x", brief="Codex finished in site"))

    async def scenario():
        words = await commands.cmd_held({}, "cli")
        await asyncio.gather(*commands.conv.started)
        return words, await commands.cmd_held({}, "cli")

    words, again = asyncio.run(scenario())
    assert words == "Held for you: Codex finished in site." and commands.conv.spoken == [words]
    assert again == "Nothing is held."


def test_the_panel_pages_match_their_files_and_speech_stays_plain_text():
    panel = (UI / "Panel.qml").read_text()
    for page in ("PageHome", "PageSpeaking", "PageCharacter", "PageVoice", "PageBrain", "PagePhone", "PageBrowser"):
        assert f"{page} {{ id:" in panel and (UI / f"{page}.qml").is_file(), page
    assert "PageListening" not in panel and "PageOpen" not in panel  # joined Voice / moved to the footer
    assert not (UI / "PageListening.qml").exists() and not (UI / "PageOpen.qml").exists()
    # the deadline and the agents' names in the Today block, and the live line, are never read as markup
    today, home = (UI / "TodayCard.qml").read_text(), (UI / "PageHome.qml").read_text()
    assert today.count("textFormat: Text.PlainText") >= 2 and "RichText" not in today + home
    # the shortcuts never take the kit's own keys (h j k l move, x deletes)
    keys = panel[panel.index("function shortcut(key)"):panel.index("function shortcut(key)") + 700]
    assert not any(f'case "{k}"' in keys for k in "hjklx")


def test_picking_a_character_switches_to_its_voice_from_any_screen():
    """Bug F338: the web deck's character picker only changed the character; the voice stayed. The daemon's `set`
    now switches the voice too (voice follows character, D111), so every screen gets it, and a voice picked by
    hand afterwards still stays."""
    from types import SimpleNamespace

    from jarvis.ipc.commands import Commands
    applied, said = [], []
    conv = SimpleNamespace(apply_setting=lambda k, v: applied.append((k, v)), speech=object(), muted=False,
                           standby=False, turn=None, speak=lambda text: text, begin=lambda work, *a: said.append(work))
    commands = SimpleNamespace(conv=conv)
    asyncio.run(Commands.cmd_set(commands, {"key": "companion.character", "value": "panda"}, "web"))
    assert config.get("voice.name") == "F1" and ("voice.name", "F1") in applied  # live, not at the next start
    assert said == ["Hi, I'm Panda."]  # F341: the daemon says the hello, from any screen
    asyncio.run(Commands.cmd_set(commands, {"key": "voice.name", "value": "M2"}, "web"))  # a voice by hand stays
    assert config.get("voice.name") == "M2" and config.get("companion.character") == "panda"
    conv.muted = True  # text only: the voice still switches, but no hello is said
    asyncio.run(Commands.cmd_set(commands, {"key": "companion.character", "value": "owl"}, "remote:phone1"))
    assert config.get("voice.name") == "M3" and said == ["Hi, I'm Panda."]
    # with "voice follows character" off, the voice stays where it is
    config.set_value("companion.voice_follows", False)
    asyncio.run(Commands.cmd_set(commands, {"key": "companion.character", "value": "penguin"}, "web"))
    assert config.get("voice.name") == "M3"
