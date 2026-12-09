"""v1.13: the learned fast path, follow-ups ("close it"), "why?", "that was wrong", dictation, history
search, keyterm ranking and `replay`. Claude is never called: a stand-in brain runs one tool call."""

import json

import pytest

from jarvis import cli
from jarvis.brain import orchestrator
from jarvis.brain.fastpath import learned, rules
from jarvis.core import config, paths
from jarvis.hands import apps, hyprland, keymouse
from jarvis.services import brain_turn, conversation, dictation, history  # noqa: F401 (registers the actions)
from jarvis.stt import repair
from tests.test_brain import run_daemon

SPEED = ("jarvis.setting", {"key": "voice.speed", "value": 1.2})


async def turn(conv, text: str, origin: str = "ui") -> None:
    """One whole turn, recorded like a real one (history, learning)."""
    work = conv.respond(text, "voice") if origin == "voice" else conv.typed(text, origin)
    conv.begin(work, origin, "voice" if origin == "voice" else "typed")
    await conv.turn


@pytest.fixture
def stand_in_claude(monkeypatch):
    """Claude 'answers' every request by setting the voice speed through one tool call. Counts its turns."""
    calls = []

    async def think(conv, text, origin, hard=False):
        calls.append(text)
        conv.mark("brain", tier="claude")  # as the real turn does when Claude answers
        await conv.run_tool("jarvis_voice", {"speed": 1.2})
        await conv.speak("Done.")

    monkeypatch.setattr(brain_turn, "think", think)
    monkeypatch.setattr(orchestrator, "unavailable", lambda hard=False: "")
    return calls


# ---------- the learned fast path (unit) ----------

def test_three_times_the_same_action_is_learned():
    for count in (1, 2):
        assert learned.observe("Speak quicker please", *SPEED)["learned"] is False
        assert learned.match("speak quicker") is None, count
    row = learned.observe("speak quicker", *SPEED)
    assert row["learned"] and row["hits"] == 3
    assert learned.match("Jarvis, speak quicker!") == SPEED  # same normalised sentence
    learned.used("speak quicker", worked=False)  # a failure: no longer trusted
    assert learned.match("speak quicker") is None


def test_a_different_action_starts_the_count_again():
    learned.observe("speak quicker", *SPEED)
    learned.observe("speak quicker", *SPEED)
    assert learned.observe("speak quicker", "jarvis.setting", {"key": "voice.speed", "value": 1.3})["hits"] == 1


@pytest.mark.parametrize("text, kind, args", [
    ("close it", "workspace.go", {"number": "3"}),  # points at something
    ("move my mail", "workspace.move_window", {"number": "3", "address": "0x1"}),  # bound to one window
    ("remind me", "timer.set", {"due": 1, "text": ""}),  # bound to one moment
    ("shut it all down", "power.action", {"op": "shutdown"}),  # floor: always asks
    ("write hello", "input.type", {"text": "hello"}),  # depends on the focus
    ("do the thing", "no.such.kind", {}),
])
def test_context_and_risky_actions_are_never_learned(text, kind, args):
    assert not learned.learnable(text, kind, args)
    assert learned.observe(text, kind, args) is None


def test_blocked_and_removed():
    for _ in range(3):
        learned.observe("speak quicker", *SPEED)
    assert learned.block("speak quicker")
    assert learned.match("speak quicker") is None
    assert learned.observe("speak quicker", *SPEED) is None  # never learned again …
    learned.remove("speak quicker")
    assert learned.observe("speak quicker", *SPEED)["hits"] == 1  # … until removed on the Memory page
    assert (paths.folder("data") / "learning.db").stat().st_mode & 0o777 == 0o600


# ---------- the learned fast path in a running daemon ----------

def test_claude_answer_becomes_instant_then_wrong_blocks_it(stand_in_claude):
    async def check(daemon):
        conv = daemon.conversation
        for _ in range(3):
            await turn(conv, "make your voice quicker")
        assert orchestrator.decide("make your voice quicker").tier == "learned"
        await turn(conv, "make your voice quicker")  # answered from the fast path: Claude not asked
        fourth = conv.history[-1]
        await turn(conv, "that was wrong")
        return fourth, conv.last_reply, orchestrator.decide("make your voice quicker").tier

    fourth, reply, tier_after = run_daemon(check)
    assert len(stand_in_claude) == 3
    assert fourth["tier"] == "learned" and fourth["actions"][0]["status"] == "done"
    assert "dropped that shortcut" in reply and "undo" in reply
    assert tier_after == "agent"  # back to the model brains
    feedback = history.read_jsonl("feedback.jsonl")
    assert feedback[-1]["text"] == "make your voice quicker" and feedback[-1]["verdict"] == "wrong"
    assert history.search("quicker")[0]["wrong"]  # the History page shows it


def test_why_explains_the_last_turn(stand_in_claude):
    async def check(daemon):
        conv = daemon.conversation
        await turn(conv, "why")
        nothing = conv.last_reply
        await turn(conv, "set a timer for 10 minutes")
        await turn(conv, "why did you do that")
        rule = conv.last_reply
        await turn(conv, "make your voice quicker")
        await turn(conv, "why?")
        return nothing, rule, conv.last_reply

    nothing, rule, claude = run_daemon(check)
    assert nothing == "I haven't done anything yet."
    assert "set a timer for 10 minutes" in rule and "built-in commands" in rule and "I did this" in rule
    assert "Claude decided" in claude and "voice.speed" in claude


# ---------- follow-ups ----------

def test_close_it_means_the_app_jarvis_just_opened(monkeypatch):
    firefox = apps.App("firefox", "Firefox", "firefox", {"firefox"})
    monkeypatch.setattr(apps, "find", lambda name: firefox if name.lower() == "firefox" else None)
    docs = hyprland.Window("0xf", "firefox", "Docs", "2", False, 0, False, 0)
    monkeypatch.setattr(apps, "windows_of", lambda app: [docs])
    monkeypatch.setattr(hyprland, "active", lambda: hyprland.Window("0xa", "kitty", "shell", "1", False, 0, False, 0))
    orchestrator._STATE["target"] = None
    assert orchestrator.decide("close it").args["address"] == "0xa"  # nothing acted on: the focused window
    orchestrator.acted_on("app.open", {"name": "Firefox"})
    assert orchestrator.decide("close it").args == {"address": "0xf", "title": "Docs"}
    assert orchestrator.decide("close this").args["address"] == "0xa"  # "this" is always the focused one
    assert "last acted on: app Firefox" in orchestrator.snapshot()
    orchestrator._STATE["target"]["at"] -= orchestrator.FOLLOW_UP_S + 1  # too long ago
    assert orchestrator.decide("close it").args["address"] == "0xa"
    orchestrator.acted_on("app.close", {"name": "Firefox"})
    assert orchestrator.last_target() is None


def test_move_it_follows_a_window_that_still_exists(monkeypatch):
    mail = hyprland.Window("0x1", "chrome", "Mail", "1", False, 0, False, 0)
    monkeypatch.setattr(hyprland, "find", lambda address: mail if address == "0x1" else None)
    monkeypatch.setattr(hyprland, "active", lambda: None)
    orchestrator.acted_on("window.minimize", {"address": "0x1", "title": "Mail"})
    assert rules.match("move it to workspace 4", orchestrator.last_target()) == (
        "workspace.move_window", {"number": "4", "address": "0x1", "title": "Mail"})
    orchestrator.acted_on("window.minimize", {"address": "0xgone", "title": "Old"})
    gone = rules.match("move it to workspace 4", orchestrator.last_target())
    assert gone == ("workspace.move_window", {"number": "4"})  # that window closed: the focused one (none here)


# ---------- dictation ----------

@pytest.mark.parametrize("said, start, typed", [
    ("hello comma how are you question mark", True, "Hello, how are you? "),
    ("done full stop next one", False, "done. Next one "),
    ("first line new line second", True, "First line\nSecond "),
    ("end of note new paragraph", False, "end of note\n\n"),
])
def test_dictation_formatting(said, start, typed):
    assert dictation.format_text(said, start) == typed


def test_dictation_types_voice_only_until_stopped(monkeypatch):
    typed = []
    monkeypatch.setattr(keymouse, "type_text", lambda text: typed.append(text) or "typed")

    async def check(daemon):
        conv = daemon.conversation
        await turn(conv, "start dictation", "voice")
        on = daemon.snapshot()["dictating"]
        await turn(conv, "dear team full stop", "voice")
        await turn(conv, "the meeting is at five", "voice")
        await turn(conv, "what time is it", "ui")  # typed in the web chat: a normal request, not dictated
        await turn(conv, "stop dictation", "voice")
        await turn(conv, "the meeting is at five", "voice")  # dictation off: not typed
        return on, conv.dictating

    on, still = run_daemon(check)
    assert on and not still
    assert typed == ["Dear team. ", "The meeting is at five "]


# ---------- history, keyterms, replay ----------

def test_history_search_newest_first_and_paged():
    for number in range(5):
        history.append_jsonl("turns.jsonl", {"id": str(1000 + number), "at": number, "text": f"volume {number}",
                                             "reply": "ok", "kind": "typed", "tier": "rule"})
    history.append_jsonl("turns.jsonl", {"id": "2000", "at": 9, "text": "hello", "reply": "Hi", "kind": "typed"})
    assert [t["id"] for t in history.search("VOLUME", limit=2)] == ["1004", "1003"]
    assert [t["id"] for t in history.search("volume", before="1003")] == ["1002", "1001", "1000"]
    assert history.search("hi")[0]["id"] == "2000"  # the reply is searched too


def test_corrected_names_are_sent_first():
    repair.save_vocabulary(["Alpha", "Bravo", "Charlie", "Delta"])
    for meant in ("Charlie", "Delta", "Charlie", "Gone"):  # Gone was removed from the list: never sent
        history.append_jsonl("corrections.jsonl", {"heard": "x", "meant": meant})
    assert repair.keyterms()[:4] == ["Charlie", "Delta", "Alpha", "Bravo"]  # then the study words (F305)


def test_replay_shows_what_changed(capsys):
    config.set_value("brain.enabled", False)
    history.append_jsonl("turns.jsonl", {"id": "1", "at": 1, "text": "volume up", "kind": "voice", "tier": "rule",
                                         "action": "volume.set"})
    history.append_jsonl("turns.jsonl", {"id": "2", "at": 2, "text": "speak quicker", "kind": "typed",
                                         "tier": "claude", "action": ""})
    for _ in range(3):
        learned.observe("speak quicker", *SPEED)
    assert cli.main(["replay", "all"]) == 0
    out = capsys.readouterr().out
    assert "now:  learned jarvis.setting" in out and "CHANGED" in out and "1 decided differently" in out
    assert json.loads(out.split("now:  rule volume.set ")[1].splitlines()[0]) == {"level": "+10"}


def test_memory_and_history_commands(stand_in_claude):
    async def check(daemon):
        commands, conv = daemon.commands, daemon.conversation
        await turn(conv, "make your voice quicker")
        await commands["correct"]({"heard": "make her", "meant": "Rekha"}, "ui")
        found = await commands["turns"]({"query": "quicker"}, "ui")
        reply = await commands["wrong"]({"id": found[0]["id"]}, "ui")
        rows = await commands["learned"]({}, "ui")
        await commands["unlearn"]({"sentence": rows[0]["sentence"]}, "ui")
        return found, reply, rows, await commands["learned"]({}, "ui"), await commands["corrections"]({}, "ui")

    found, reply, rows, after, fixes = run_daemon(check)
    assert found[0]["text"] == "make your voice quicker" and found[0]["actions"][0]["kind"] == "jarvis.setting"
    assert "told my brain" in reply
    assert rows[0]["blocked"] and after == []
    assert fixes[0]["meant"] == "Rekha"


def test_an_action_finishing_after_its_turn_is_not_written_into_the_next_turn(caplog):
    """F372 (12-09 20:03): a phone press cut off "play Kesariya" while its song was starting; Claude's tool call ran on,
    and 4 s later the play was saved in the next turn ("close YouTube"). It is only logged now."""
    from jarvis.actions.gate import Outcome
    from jarvis.actions.registry import Action
    from jarvis.services import learning

    class Conv:
        current = {"text": "close YouTube"}

    old_turn = {"text": "play Kesariya"}
    play = Action("music.play", {"query": "kesariya"}, "claude", said="play Kesariya on YouTube")
    learning.acted(Conv, play, Outcome("done", "Playing Kesariya."), old_turn)
    assert "actions" not in Conv.current and "after its turn 'play Kesariya' ended" in caplog.text
    learning.acted(Conv, play, Outcome("done", "Playing Kesariya."), Conv.current)  # its own turn: kept
    assert Conv.current["actions"] == [{"kind": "music.play", "status": "done", "said": "play Kesariya on YouTube"}]
