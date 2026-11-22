"""v1.8 daemon side: turn history, corrections, settings + write-only keys, vocab, and the 'speaking' state."""

import asyncio
import json
import stat

import pytest

import main
from jarvis.brain import orchestrator
from jarvis.core import config, paths
from jarvis.stt import repair


def with_daemon(check):
    """Run a real muted daemon, give async check(daemon) the conversation + command table, stop it."""
    async def scenario():
        daemon = main.Daemon()
        task = asyncio.create_task(daemon.run())
        await asyncio.sleep(0.2)
        try:
            return await check(daemon)
        finally:
            daemon.stop.set()
            await task
    return asyncio.run(scenario())


def test_spoken_correction_is_a_control_word():
    decision = orchestrator.decide("No, I said Rekha Verma.")
    assert (decision.tier, decision.action, decision.arg) == ("control", "correct", "Rekha Verma")
    assert orchestrator.decide("I said").tier == "placeholder"  # nothing after "I said": not a correction


def test_turns_are_timed_and_kept(capsys):
    async def check(daemon):
        await daemon.commands["ask"]({"text": "tell me a joke"}, "ui")
        await daemon.conversation.turn
        return await daemon.commands["history"]({}, "ui")

    turns = with_daemon(check)
    last = turns[-1]
    assert last["text"] == "tell me a joke" and last["status"] == "done"
    assert last["reply"].startswith("I can't answer that right now")  # tests never reach Claude
    assert last["ms"]["decided"] <= last["ms"]["first_words"] <= last["ms"]["total"]
    saved = (paths.folder("data") / "turns.jsonl").read_text().splitlines()
    assert json.loads(saved[-1])["text"] == "tell me a joke"  # kept for the Timeline after a restart


def test_correction_teaches_a_name(capsys):
    async def check(daemon):
        return await daemon.commands["correct"]({"heard": "Reka", "meant": "Rekha Verma"}, "ui")

    assert "Rekha Verma" in with_daemon(check)
    assert repair.vocabulary()[0] == "Rekha Verma"  # newest first: sent to the cloud as a keyterm
    entry = json.loads((paths.folder("data") / "corrections.jsonl").read_text().splitlines()[-1])
    assert entry["heard"] == "Reka" and entry["meant"] == "Rekha Verma"


def test_keys_are_write_only(capsys):
    async def check(daemon):
        await daemon.commands["set_secret"]({"name": "GROQ_API_KEY", "value": "gsk_test_value_123"}, "ui")
        settings = await daemon.commands["settings"]({}, "ui")
        with pytest.raises(ValueError):
            await daemon.commands["set_secret"]({"name": "HOME", "value": "x"}, "ui")
        return settings

    settings = with_daemon(check)
    assert settings["secrets"]["GROQ_API_KEY"] is True
    assert "gsk_test_value_123" not in json.dumps(settings)  # the value never goes back to a client
    assert config.secret("GROQ_API_KEY") == "gsk_test_value_123"
    assert stat.S_IMODE(paths.secrets_file().stat().st_mode) == 0o600


def test_vocab_and_audition_validation(capsys):
    async def check(daemon):
        names = await daemon.commands["vocab"]({"names": ["IIKT", "Rekha Verma", "IIKT"]}, "ui")
        with pytest.raises(ValueError):
            await daemon.commands["audition"]({"voice": "Z9"}, "ui")
        return names

    assert with_daemon(check) == ["IIKT", "Rekha Verma"]


def test_answer_outside_a_turn_ends_idle(capsys):
    """Regression (v1.8): answering from the web page left the state stuck on 'speaking'."""
    async def check(daemon):
        await daemon.commands["do"]({"kind": "shell.run", "args": {"command": "true"}}, "ui")  # asks
        await daemon.commands["no"]({}, "ui")
        return daemon.state.state

    assert with_daemon(check) == "idle"


# ---------- bug fixes (docs/fixes/BUGS.md) ----------

def quiet_conversation():
    """A Conversation whose spoken replies are collected in conv.said_text instead of being spoken."""
    from jarvis.core.events import Bus, VoiceState
    from jarvis.services.conversation import Conversation

    bus = Bus()
    conv = Conversation(bus, VoiceState(bus))
    conv.said_text = []

    async def speak(text, *args, **kwargs):
        """Stand-in for speak(): remember what would have been said."""
        conv.said_text.append(text)
    conv.speak = speak
    return conv


def test_an_unsure_yes_counts_only_while_a_question_is_open():
    """F1: short "yes" answers came at confidence 0.51-0.55. An unsure yes answers an open question; with none
    open it only gets "nothing waiting", and nothing runs."""
    from jarvis.actions.registry import Action

    async def scenario():
        conv = quiet_conversation()
        await conv.respond("Yes.", "voice", unsure=True)
        nothing = list(conv.said_text)
        conv.said_text.clear()
        await conv.report(conv.gate.ask([Action("shell.run", {"command": "true"}, "voice")], "Run true?", "voice"))
        await conv.respond("Yes.", "voice", unsure=True)
        return nothing, conv.said_text, conv.gate.pending

    nothing, said, pending = asyncio.run(scenario())
    assert nothing == ["There's nothing waiting for an answer."]
    assert said[0].startswith("Run true?") and not pending  # the question was answered and is gone


def test_a_declined_whatsapp_message_asks_what_to_change():
    """F2: seven drafts in a row were declined (11-17 02:06-02:08) and each was dropped. A no to a message now
    asks what to change, and Claude hears that it may send the changed words; other questions are unchanged."""
    from jarvis.actions.registry import Action
    from jarvis.whatsapp import community

    community.confirm("Demo Council", [{"name": "Tech Wing"}])

    async def scenario():
        conv = quiet_conversation()
        conv.gate.ask([Action("whatsapp.send", {"group": "Tech Wing", "text": "hi"}, "claude")], "Send hi?", "claude")
        await conv.answer(False, "voice")
        message = list(conv.said_text)
        conv.said_text.clear()
        conv.gate.ask([Action("shell.run", {"command": "true"}, "voice")], "Run true?", "voice")
        await conv.answer(False, "voice")
        return message, conv.said_text, orchestrator.snapshot()

    message, other, snapshot = asyncio.run(scenario())
    assert message == ["Okay, not sent. What should I change?"] and "declined that WhatsApp message" in snapshot
    assert other == ["Okay, I won't."]


def test_unclear_short_words_never_reach_the_brain(monkeypatch):
    """F11: with a question open, "I can be able to" is re-asked once (then told how to answer), never sent to
    the brain, and the question stays open; a 2-word local-only result asks "did you say" instead of acting."""
    from jarvis.actions.registry import Action
    from jarvis.services import brain_turn

    thought = []

    async def think(conv, text, origin, **kwargs):
        thought.append(text)
    monkeypatch.setattr(brain_turn, "think", think)

    async def scenario():
        conv = quiet_conversation()
        conv.gate.ask([Action("shell.run", {"command": "true"}, "voice")], "Run true?", "voice")
        await conv.respond("I can be able to", "voice", local=True)
        await conv.respond("I can be able to", "voice", local=True)
        open_after = bool(conv.gate.pending)
        conv.gate.pending.clear()
        await conv.respond("Uh definitely.", "voice", local=True)
        await conv.respond("Uh definitely.", "ui")  # typed: always means what it says
        return conv.said_text, open_after

    said, open_after = asyncio.run(scenario())
    assert said[:3] == ["Sorry, was that a yes or a no? Run true?",
                        "I'll keep the question open. Say yes or no, or use the buttons.",
                        "Did you say: Uh definitely.?"]
    assert open_after and thought == []  # nothing spoken went to the brain
    assert said[3].startswith("I can't answer that right now")  # typed: answered as usual (brains are off in tests)


def test_a_screen_answer_stops_a_voice_turn_that_began_during_the_question():
    """F12 (11-19 17:42): a voice turn began while a send was asked; the overlay's yes ran (and failed) meanwhile,
    but the turn went on to say "that wasn't a clear yes or no". Now the stale turn is stopped and the real result
    is said at once. A turn that began before any question is left alone."""
    from jarvis.actions.registry import Action

    async def scenario():
        conv = quiet_conversation()
        conv.gate.ask([Action("shell.run", {"command": "true"}, "voice")], "Run true?", "voice")
        conv.begin(asyncio.sleep(30), "voice", "voice")  # the voice turn, still thinking about the question
        await asyncio.sleep(0)
        stale = conv.turn
        outcomes = await conv.answer(True, "overlay")
        await asyncio.sleep(0)
        first = (stale.cancelled(), [o.message for o in outcomes], list(conv.said_text))
        conv.begin(asyncio.sleep(30), "voice", "voice")  # no question open when this one began
        conv.gate.ask([Action("shell.run", {"command": "true"}, "voice")], "Run true?", "voice")
        await asyncio.sleep(0)
        await conv.answer(False, "overlay")
        await asyncio.sleep(0)
        second = conv.turn.done()
        conv.turn.cancel()
        return first, second

    (cancelled, results, said), second_done = asyncio.run(scenario())
    assert cancelled and results and said[-1] == results[-1]  # the real result is what was said
    assert not second_done


def test_long_command_output_is_shown_not_read_aloud():
    """F13 (11-19 17:13): a confirmed journalctl's 50 lines were spoken for 31 s. Now one short sentence is said,
    the text goes to the Chat page, and Claude has it (as data) for "what does it say?". Short output is spoken."""
    from jarvis.actions.gate import Outcome

    async def scenario():
        conv = quiet_conversation()
        queue = conv.bus.subscribe()
        lines = "\n".join(f"Nov 19 10:16:{n:02d} omarchy kernel: line {n}" for n in range(50))
        await conv.report(Outcome("done", lines, kind="shell.run"))
        await conv.report(Outcome("done", "up 3 hours", kind="shell.run"))
        shown = [e for e in (queue.get_nowait() for _ in range(queue.qsize())) if e["event"] == "answer"]
        return conv.said_text, shown, orchestrator.snapshot()

    said, shown, snapshot = asyncio.run(scenario())
    assert said == ["Done. The output is on the Chat page; ask me if you want a summary.", "up 3 hours"]
    assert len(shown) == 1 and "line 49" in shown[0]["text"]
    assert "line 49" in snapshot and "<untrusted" in snapshot


def test_the_steps_of_one_request_run_in_order_and_stop_at_a_failure(monkeypatch):
    """F19 (11-19 23:09): "close the chat and then close WhatsApp" called both tools at once; the first failed and
    the second still ran. Steps now run one after another; after a failed step the rest are not run, the brain is
    told which step stopped them, and the turn is recorded as failed. A step waiting for a yes also holds the rest."""
    from jarvis.services import brain_turn

    ran = []

    async def step(conv, name, given):
        """Stand-in for one tool: close_chat fails, ask_first asks, anything else is done."""
        ran.append(name)
        await asyncio.sleep(0.01)
        if name == "close_chat":
            return "failed: a WhatsApp window is open", True
        if name == "ask_first":
            return "NOT DONE YET - the user must confirm.", False
        return "done", False
    monkeypatch.setattr(brain_turn, "_run_step", step)

    async def scenario():
        conv = quiet_conversation()
        conv.current = {"marks": {}}
        first = await asyncio.gather(brain_turn.run_tool(conv, "close_chat", {}),  # asked together …
                                     brain_turn.run_tool(conv, "close_app", {}))
        conv.current = {"marks": {}}
        second = [await brain_turn.run_tool(conv, "ask_first", {}), await brain_turn.run_tool(conv, "close_app", {})]
        return first, second

    first, second = asyncio.run(scenario())
    assert ran == ["close_chat", "ask_first"]  # … but close_app never ran in either request
    assert first[1][1] and "earlier step (close_chat) failed" in first[1][0]
    assert second[1][1] and "waiting for the user's answer" in second[1][0]


def _fake_steps(monkeypatch):
    """Two fake kinds, test.f34ask (always asks) and test.f34go (just runs), and a brain tool for each."""
    from jarvis.actions import registry
    from jarvis.actions.registry import Action
    from jarvis.brain import orchestrator

    ran = []
    for kind, risk in (("test.f34ask", "floor"), ("test.f34go", "change")):
        monkeypatch.setitem(registry._SPECS, kind, registry.Spec(
            kind=kind, title=kind, risk=risk, run=lambda a, k=kind: ran.append(k) or "ok",
            describe=lambda a, k=kind: f"do {k}"))
    monkeypatch.setattr(orchestrator, "tool_actions", lambda name, given: [Action(f"test.{name}", {}, "claude")])
    return ran


def test_steps_after_a_question_run_after_the_yes(monkeypatch):
    """F34 (11-20 23:03): "close WhatsApp and then switch to workspace one" asked about the close; after the yes
    only the close ran. A step called after a question is now kept and runs, in order, after the yes; a no drops
    it and says so."""
    from jarvis.services import brain_turn

    ran = _fake_steps(monkeypatch)
    config.set_value("safety.level", "task")  # floor asks at task (at free it would count down, D129)

    async def scenario(yes: bool):
        conv = quiet_conversation()
        conv.current = {"marks": {}}
        first = await brain_turn.run_tool(conv, "f34ask", {})
        second = await brain_turn.run_tool(conv, "f34go", {})
        before = list(ran)
        await conv.answer(yes, "voice")
        return first, second, before, list(conv.said_text)

    first, second, before, _ = asyncio.run(scenario(True))
    assert "NOT DONE YET" in first[0] and second[0].startswith("QUEUED") and not second[1]
    assert before == [] and ran == ["test.f34ask", "test.f34go"]  # nothing before the yes, then both in order
    ran.clear()
    *_, said = asyncio.run(scenario(False))
    assert ran == [] and any("didn't do the rest" in s for s in said)


def test_a_later_step_that_asks_waits_for_its_own_answer(monkeypatch):
    """F34 (c): the second step needs its own yes: it is asked after the first one runs, and only then runs."""
    from jarvis.services import brain_turn

    ran = _fake_steps(monkeypatch)

    async def scenario():
        conv = quiet_conversation()
        conv.current = {"marks": {}}
        await brain_turn.run_tool(conv, "f34ask", {})
        await brain_turn.run_tool(conv, "f34ask", {})
        await conv.answer(True, "voice")
        middle, still_open = list(ran), len(conv.gate.pending)
        await conv.answer(True, "voice")
        return middle, still_open

    middle, still_open = asyncio.run(scenario())
    assert middle == ["test.f34ask"] and still_open == 1 and ran == ["test.f34ask", "test.f34ask"]


def test_a_turn_cut_off_after_its_question_is_saved_done(tmp_path):
    """F33 (11-20 22:57): the owner's "yes" cut off a turn's spoken question, and the turn that had asked it was
    saved "cancelled" with no reply. A turn that already asked or acted is saved done; one that did nothing
    stays cancelled."""
    async def scenario(acted: bool):
        conv = quiet_conversation()

        async def work():
            conv.mark("decided")  # a real request was being answered
            if acted:
                conv.current.setdefault("actions", []).append({"kind": "app.close", "status": "asked", "said": ""})
            await asyncio.sleep(10)

        conv.begin(work(), "voice", "voice")
        await asyncio.sleep(0.01)
        await conv.cancel("voice")
        return conv.history[-1]["status"] if conv.history else None

    assert asyncio.run(scenario(True)) == "done"
    assert asyncio.run(scenario(False)) in ("cancelled", None)


def test_a_voice_turn_is_saved_as_voice_whoever_pressed_the_key(monkeypatch):
    """F24 (11-20): every voice turn in turns.jsonl had origin "cli" (the Super+Z key runs `ctl talk`)."""
    from jarvis.stt.listen import Heard

    async def scenario():
        from jarvis.stt.listen import Listener

        conv = quiet_conversation()
        state = {"on": False}
        monkeypatch.setattr(Listener, "listening", property(lambda self: state["on"]))

        async def start(source=None):
            state["on"] = True

        async def stop():
            state["on"] = False
            return Heard(text="what time is it", engine="cloud", confidence=0.95)

        monkeypatch.setattr(conv.listener, "start", start)
        monkeypatch.setattr(conv.listener, "stop", stop)
        monkeypatch.setattr(orchestrator, "warm", lambda: asyncio.sleep(0))
        await conv.talk("start", "cli")
        await conv.talk("stop", "cli")
        await conv.turn
        return conv.history[-1]["origin"]

    assert asyncio.run(scenario()) == "voice"


def test_push_to_talk_drops_jarvis_own_voice(monkeypatch):
    """F23 (11-20 20:37): with push-to-talk, the mic heard Jarvis's offer ("… two deadlines I can remind you about,
    shall we go …") and it went to Claude as a request. Its own words are dropped; the owner's part is kept; a
    short answer that repeats its words ("yes remind me") still counts."""
    import time as clock

    conv = quiet_conversation()
    conv.said.append((clock.monotonic(), "Only in Communities groups. 2 deadlines I can remind you about. Shall we "
                                         "go through them?"))
    hands = conv.handsfree
    assert hands.without_echo("only in communities groups two deadlines i can remind you about shall we go") == ""
    assert hands.without_echo("yes remind me") == "yes remind me"
    assert hands.without_echo("deadlines I can remind you about open the tech wing group") \
        == "open the tech wing group"
    assert hands.without_echo("what time is it in london today") == "what time is it in london today"


def test_every_crash_animation_is_logged(caplog):
    """F25: "it crashed" could not be traced; each mishap (the character's crash) is now a log line."""
    import logging

    caplog.set_level(logging.INFO, logger="jarvis")
    conv = quiet_conversation()
    conv.mishap("unheard")
    assert any("mishap" in r.getMessage() and "unheard" in r.getMessage() for r in caplog.records)


def test_the_free_countdown_is_said_and_stop_cancels_it(monkeypatch):
    """D128: at "free" a loss action is said ("… Say stop to cancel.") and waits; "stop" or a key press (both call
    cancel) stops it, even when the action came from a brain's tool call outside the turn."""
    from jarvis.services import controls

    monkeypatch.setattr(controls, "COUNTDOWN_S", 0.2)

    async def scenario():
        conv = quiet_conversation()
        quiet = await conv.gate.countdown("Close VS Code")
        waiting = asyncio.create_task(conv.gate.countdown("Close VS Code"))
        await asyncio.sleep(0.05)
        await conv.cancel("voice")  # "stop", or Super+Z pressed
        return quiet, await waiting, conv.said_text

    went, stopped, said = asyncio.run(scenario())
    assert went is True and stopped is False and said[0] == "Close VS Code. Say stop to cancel."


def test_a_share_countdown_says_only_okay_sir_and_stop_still_cancels_it(monkeypatch):
    """F103: at "free" a screen share starts with "Okay, sir." and nothing more; "stop" still cancels it."""
    from jarvis.actions import share  # noqa: F401  (registers share.start)
    from jarvis.actions.registry import Action
    from jarvis.services import controls

    monkeypatch.setattr(controls, "COUNTDOWN_S", 0.2)
    config.set_value("safety.level", "free")

    async def scenario():
        conv = quiet_conversation()
        waiting = asyncio.create_task(conv.gate.submit(Action("share.start", {"surface": "screen"}, "voice")))
        await asyncio.sleep(0.05)
        await conv.cancel("voice")  # "stop" during the wait
        return await waiting, conv.said_text

    outcome, said = asyncio.run(scenario())
    assert said[0] == "Okay, sir." and outcome.message == "Okay, I won't."


def test_super_a_stops_everything_at_once(monkeypatch):
    """D130: Super+A (ctl stop) cuts speech, stops the turn and a WhatsApp check, drops open questions, a request's
    waiting steps and a countdown, and plays the stop sound."""
    from jarvis.actions.registry import Action
    from jarvis.services import whatsapp

    stopped = []

    async def stop_check():
        stopped.append("check")
        return True

    monkeypatch.setattr(whatsapp, "stop", stop_check)

    class Speech:
        def stop(self):
            stopped.append("speech")

        async def earcon(self, name):
            stopped.append(name)

    async def scenario():
        conv = quiet_conversation()
        conv.speech = Speech()
        conv.gate.ask([Action("power.action", {"op": "shutdown"}, "voice")], "Shut down?", "voice")
        conv.later["x"] = [("apps", {})]

        async def long_turn():
            await asyncio.sleep(10)

        conv.begin(long_turn(), "voice", "voice")
        await asyncio.sleep(0.01)
        said = await conv.stop_everything("key")
        return said, conv.gate.pending, conv.later, conv.turn.cancelled(), conv.countdown_stop.is_set()

    said, pending, later, cancelled, countdown = asyncio.run(scenario())
    assert said == "stopped" and not pending and not later and cancelled and countdown
    assert stopped[:2] == ["speech", "check"] and stopped[-1] == "stop"


# ---------- real-time fixes from 2026-11-21 (F49, F52, F54, F58, F59) ----------

def test_a_silent_brain_says_on_it_once_and_a_quick_one_does_not(monkeypatch):
    """F49 (11-21 09:42: 49 s of silence): a brain turn with no words after ACK_S says "On it." once, in the same
    voice stream as the answer (never over it)."""
    from jarvis.services import brain_turn

    monkeypatch.setattr(brain_turn, "ACK_S", 0.05)

    async def answer(delay):
        await asyncio.sleep(delay)
        yield "Done, sir."

    async def collect(delay):
        return [piece async for piece in brain_turn.with_ack(answer(delay))]

    assert asyncio.run(collect(0.2)) == [brain_turn.ACK, "Done, sir."]
    assert asyncio.run(collect(0.0)) == ["Done, sir."]


def test_a_slow_action_says_working_on_it_once():
    """F49 (11-21 10:49: 26 s of silence after yes to a share): an action still running after SLOW_S says so."""
    from jarvis.actions import gate as gate_module
    from jarvis.actions import registry
    from jarvis.actions.registry import Action, Spec

    registry.register(Spec(kind="test.slow", title="slow", risk="read", run=lambda a: __import__("time").sleep(0.2),
                           describe=lambda a: "wait", example={}))
    said = []

    async def scenario():
        gate = gate_module.Gate()

        async def slow(words):
            said.append(words)
        gate.on_slow = slow
        old, gate_module.SLOW_S = gate_module.SLOW_S, 0.05
        try:
            await gate.submit(Action("test.slow", {}, "voice"))
        finally:
            gate_module.SLOW_S = old

    asyncio.run(scenario())
    assert said == ["wait"]


def test_a_brain_turn_that_only_acted_says_what_it_did(monkeypatch):
    """F52 (11-21 09:46): two tools ran and the owner heard nothing. A short "Done: …" line is said now."""
    from jarvis.services import brain_turn

    async def think(text, run_tool, hard=False, picture=None, only=None):
        conv.current.setdefault("actions", []).extend([
            {"kind": "input.keys", "status": "done", "said": "press ctrl+w"},
            {"kind": "window.focus_title", "status": "done", "said": "focus the YouTube window"}])
        yield ("tool", ("keyboard", {}))

    monkeypatch.setattr(orchestrator, "think", think)
    conv = quiet_conversation()
    conv.current = {"marks": {}, "start": 0.0}
    monkeypatch.setattr(brain_turn, "ACK_S", 5)
    asyncio.run(brain_turn.answer(conv, "close the tab and switch to youtube"))
    assert conv.said_text == ["Done: press ctrl+w; focus the YouTube window."]


def test_newer_code_on_disk_is_noticed_once(monkeypatch):
    """F54 (11-21): v1.30 was on disk but the daemon from 09:42 kept the old code, silently."""
    import main

    events = []

    async def scenario():
        daemon = main.Daemon()
        daemon.bus.publish = lambda name, **data: events.append(name)
        daemon.code_at = 100.0
        monkeypatch.setattr(main, "code_stamp", lambda: 100.0)
        await daemon.check_code()
        monkeypatch.setattr(main, "code_stamp", lambda: 200.0)
        await daemon.check_code()
        return daemon.update_waiting

    assert asyncio.run(scenario()) and events == ["update_waiting"]
    assert main.code_stamp() > 0  # the real code tree is found


def test_share_on_this_meet_is_a_rule_and_an_empty_search_opens_google():
    """F58 (11-21 10:48: 12.6 s through Claude) and F59 (a Google search for "" was opened)."""
    from jarvis.actions import browser
    from jarvis.brain.fastpath import rules

    assert rules.match("share my entire screen on this meet") == ("share.start", {"surface": "screen"})
    assert rules.match("open chrome on my work profile") == ("browser.open", {"url": "https://www.google.com",
                                                                              "profile": "work"})
    assert browser._describe_open({"query": "", "profile": "work"}) == "open Chrome in the work profile"


def test_a_yes_to_a_question_the_brain_asked_in_words_goes_back_to_the_brain(monkeypatch):
    """Live 11-21 11:25: Claude asked in words, the owner said "yes", and Jarvis said "There's nothing waiting for
    an answer". With no gate question open, a yes right after the brain's question is its answer."""
    from jarvis.services import brain_turn

    thought = []

    async def think(conv, text, origin, **kwargs):
        thought.append(text)
    monkeypatch.setattr(brain_turn, "think", think)

    async def scenario():
        conv = quiet_conversation()
        conv.brain_said = (__import__("time").monotonic(), "Shall I play the second result?")
        await conv.respond("yes", "voice")
        await conv.respond("yes", "voice")  # already answered: back to the usual "nothing waiting"
        return conv.said_text

    said = asyncio.run(scenario())
    assert thought == ["Yes."] and said == ["There's nothing waiting for an answer."]


def test_progress_lines_are_only_shown_in_hands_free_mode():
    """F66 (11-21 11:35): the open hands-free mic heard Jarvis's own "Clicking eDP-2 screen thumbnail" as the
    owner's words. In hands-free mode a progress line goes to the bubble and captions only."""
    async def scenario():
        conv = quiet_conversation()
        captions = []
        conv.bus.publish = lambda event, **data: captions.append(data.get("text")) if event == "caption" else None
        conv.handsfree.on = True
        await conv.progress("Clicking Share.")
        return captions, conv.last_reply

    captions, spoken = asyncio.run(scenario())
    assert captions == ["Clicking Share."] and spoken == ""


def test_a_turn_that_used_the_browser_ends_open_browser_uses_turn(monkeypatch):
    """Owner's report 11-21: "Open Browser Use started debugging this browser" stayed up for good. A turn that
    drove Chrome ends OBU's turn afterwards (detach + hidden cursor); other turns leave Chrome alone. F93: what
    counts is that Chrome was sent a command, by any action (a tab search by window.focus_title, a failed step)."""
    from jarvis.browser import obu

    ended = []
    monkeypatch.setattr(obu, "end_turns", lambda: ended.append(1))
    monkeypatch.setattr(obu, "USED", set())

    async def scenario(kind, touched):
        conv = quiet_conversation()

        async def work():
            conv.current["actions"] = [{"kind": kind, "status": "failed", "said": "x"}]
            if touched:
                obu.USED.add("Profile 1")
        conv.begin(work(), "voice")
        await conv.turn
        await asyncio.sleep(0.05)  # the clean-up runs in a worker thread

    asyncio.run(scenario("window.focus_title", True))
    obu.USED.clear()
    asyncio.run(scenario("volume.set", False))
    assert ended == [1]


def test_restart_yourself_asks_then_systemd_restarts_jarvis_but_never_mid_request(monkeypatch):
    """F88 (11-21 12:27, 12:37): new code on disk was used only after a manual restart nobody was told about.
    "Restart yourself" asks first; the yes queues systemd's restart (--no-block, so the stop can't cut it off).
    The web UI's button is refused while a request runs; outside the service it says why instead."""
    from jarvis.brain.fastpath import control
    from jarvis.ipc.commands import Commands
    from jarvis.services import controls

    ran = []
    monkeypatch.setattr("subprocess.run", lambda args, **k: ran.append(args))
    monkeypatch.setenv("INVOCATION_ID", "abc")  # what systemd sets for its services
    assert control.match("restart yourself") == "restart" and control.match("Jarvis, apply the update") == "restart"

    async def scenario():
        conv = quiet_conversation()
        await controls.run(conv, "restart", "voice")
        asked = conv.gate.latest()
        said = await conv.answer(True, "voice")
        await asyncio.sleep(1.7)  # the restart goes 1.5 s later, after the words are said
        commands = Commands(conv, lambda: {}, asyncio.Event())
        conv.turn = asyncio.create_task(asyncio.sleep(1))  # a request is running
        busy = await commands.cmd_restart({}, "web")
        conv.turn.cancel()
        return asked.question, said, busy

    question, said, busy = asyncio.run(scenario())
    assert question == "Restart myself to use the new code?"
    assert ran == [controls.RESTART] and "--no-block" in controls.RESTART
    assert busy.startswith("busy")
    monkeypatch.delenv("INVOCATION_ID")
    assert "not running as the Jarvis service" in asyncio.run(controls.restart(None))

