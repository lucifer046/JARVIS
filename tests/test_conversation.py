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
    the brain, and the question stays open. (Its local-engine case went with that engine, D176.)"""
    from jarvis.actions.registry import Action
    from jarvis.services import brain_turn

    thought = []

    async def think(conv, text, origin, **kwargs):
        thought.append(text)
    monkeypatch.setattr(brain_turn, "think", think)

    async def scenario():
        conv = quiet_conversation()
        conv.gate.ask([Action("shell.run", {"command": "true"}, "voice")], "Run true?", "voice")
        await conv.respond("I can be able to", "voice")
        await conv.respond("I can be able to", "voice")
        open_after = bool(conv.gate.pending)
        conv.gate.pending.clear()
        await conv.respond("Uh definitely.", "ui")  # typed: always means what it says
        return conv.said_text, open_after

    said, open_after = asyncio.run(scenario())
    assert said[:2] == ["Sorry, was that a yes or a no? Run true?",
                        "I'll keep the question open. Say yes or no, or use the buttons."]
    assert open_after and thought == []  # nothing spoken went to the brain
    assert said[2].startswith("I can't answer that right now")  # typed: answered as usual (brains are off in tests)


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


def test_a_view_only_step_still_runs_after_a_failed_step(monkeypatch):
    """F138 (11-23 15:53): "close the chat and switch to workspace 1": the close failed and the switch never ran.
    A workspace switch (risk "view") still runs after a failure; a step that changes things is still stopped."""
    from jarvis.services import brain_turn

    ran = []

    async def step(conv, name, given):
        """Stand-in for one tool: whatsapp fails, anything else is done."""
        ran.append(name)
        return ("failed: a WhatsApp window is open", True) if name == "whatsapp" else ("done", False)
    monkeypatch.setattr(brain_turn, "_run_step", step)

    async def scenario():
        conv = quiet_conversation()
        conv.current = {"marks": {}}
        await brain_turn.run_tool(conv, "whatsapp", {"op": "close"})
        switched = await brain_turn.run_tool(conv, "workspace", {"number": "1"})
        closed = await brain_turn.run_tool(conv, "apps", {"op": "close", "name": "firefox"})
        return switched, closed

    switched, closed = asyncio.run(scenario())
    assert ran == ["whatsapp", "workspace"]
    assert switched == ("done", False) and closed[1] and "earlier step (whatsapp) failed" in closed[0]


def test_a_read_only_step_runs_after_a_failed_read_but_a_change_does_not(monkeypatch):
    """F274 (12-02 12:51): a screen peek failed ("I can't find a window for terminal") and the next look was skipped.
    A read-only step runs after a failed read-only step; a change is still stopped, and after a failed CHANGE a
    read is still stopped too (F19)."""
    from jarvis.services import brain_turn

    ran = []

    async def step(conv, name, given):
        """Stand-in for one tool: the peek and the app close fail, anything else is done."""
        ran.append(f"{name}.{given.get('op')}")
        return ("failed", True) if given.get("op") in ("peek", "close") else ("done", False)
    monkeypatch.setattr(brain_turn, "_run_step", step)

    async def scenario():
        conv = quiet_conversation()
        conv.current = {"marks": {}}
        await brain_turn.run_tool(conv, "screen", {"op": "peek", "app": "terminal"})
        looked = await brain_turn.run_tool(conv, "routine", {"op": "diagnose"})
        agent = await brain_turn.run_tool(conv, "screen", {"op": "agent", "goal": "click it"})
        closed = await brain_turn.run_tool(conv, "apps", {"op": "close", "name": "firefox"})
        conv.current = {"marks": {}}
        await brain_turn.run_tool(conv, "apps", {"op": "close", "name": "firefox"})
        after_change = await brain_turn.run_tool(conv, "routine", {"op": "diagnose"})
        return looked, agent, closed, after_change

    looked, agent, closed, after_change = asyncio.run(scenario())
    assert brain_turn._risks("run_action", {"kind": "no.such", "args": {}}) == {"change"}  # unknown: never a crash
    assert looked == ("done", False)
    assert agent[1] and closed[1] and after_change[1]
    assert ran == ["screen.peek", "routine.diagnose", "apps.close"]


def test_a_failed_step_may_be_tried_again_corrected_but_never_skipped_past(monkeypatch):
    """F287 (12-02 22:38): browser.open failed on a wrong profile name and the corrected call was not run. The same
    kind of browser step may be tried again with other arguments, at most twice; a success lets the rest go on.
    Asked together with the failed step it is the NEXT step and stays stopped (F19), and so do other kinds."""
    from jarvis.services import brain_turn

    ran = []

    async def step(conv, name, given):
        """Stand-in for one tool: anything in a profile that isn't Work fails; a refused command is denied."""
        ran.append(given.get("profile") or given.get("op") or name)
        await asyncio.sleep(0.01)
        if name == "shell":
            return "denied: pipes aren't supported", True
        bad = given.get("op") == "open" and given.get("profile") not in ("Work", None)
        return ("failed: I don't know that profile", True) if bad else ("done: opened", False)
    monkeypatch.setattr(brain_turn, "_run_step", step)

    def opened(profile):
        """A browser open in this profile."""
        return {"op": "open", "url": "meet.google.com/abc-defg-hij", "profile": profile}

    async def scenario():
        conv = quiet_conversation()
        conv.current = {"marks": {}}
        await brain_turn.run_tool(conv, "browser", opened("School"))
        stopped = await brain_turn.run_tool(conv, "web", {"op": "call", "action": "join"})
        same = await brain_turn.run_tool(conv, "browser", opened("School"))  # not corrected: the very same call
        again = await brain_turn.run_tool(conv, "browser", opened("Work"))
        after = await brain_turn.run_tool(conv, "web", {"op": "call", "action": "join"})
        fixed = conv.current.get("step_failed")
        conv.current = {"marks": {}}
        for profile in ("A", "B", "C"):
            await brain_turn.run_tool(conv, "browser", opened(profile))
        fourth = await brain_turn.run_tool(conv, "browser", opened("Work"))
        conv.current = {"marks": {}}
        together = await asyncio.gather(brain_turn.run_tool(conv, "browser", opened("School")),
                                        brain_turn.run_tool(conv, "browser", opened("Work")))
        conv.current = {"marks": {}}
        await brain_turn.run_tool(conv, "shell", {"command": "a | b"})
        denied = await brain_turn.run_tool(conv, "shell", {"command": "a"})
        return stopped, same, again, after, fixed, fourth, together, denied

    stopped, same, again, after, fixed, fourth, together, denied = asyncio.run(scenario())
    assert stopped[1] and same[1] and not again[1] and not after[1] and not fixed
    assert fourth[1] and "NOT DONE" in fourth[0]  # two corrected tries, not more
    assert together[0][1] and together[1][1] and "NOT DONE" in together[1][0]
    assert denied[1] and "NOT DONE" in denied[0]  # a refusal is never tried again


def test_what_you_said_means_the_last_thing_said_aloud(monkeypatch):
    """F294 (12-03 01:00): "What you said last time I didn't understand", 23 s after a nudge, was answered about JSX.
    The snapshot now says which words came last."""
    from jarvis.services import delivery

    delivery.remember([delivery.Item("late", "It's past one in the morning, sir. You should go to sleep now.")])
    line = delivery.lately_line(last="It's past one in the morning, sir. You should go to sleep now.")
    assert line.endswith('"what did you say" means that one.') and "spoken last" in line
    assert "spoken last" not in delivery.lately_line(last="Paris, sir.")  # an answer came after it


def test_a_brain_that_fails_is_said_aloud_and_the_turn_is_failed(monkeypatch):
    """F273 (12-02 12:39): "claude failed (down)" four times with nothing said and the turns saved as done."""
    from jarvis.services import brain_turn, speaking
    from jarvis.tts import streamer

    class Voice:
        def synth(self, text):
            """The text stands in for its audio."""
            return text

    class Speaker:
        rate = 24000

        async def play(self, samples):
            """'Play' instantly."""
            return True

        def stop(self):
            """Nothing to stop."""

    async def failing(*args, **kwargs):
        """A brain that fails before its first word."""
        raise orchestrator.BrainError("Claude Haiku: Failed to authenticate")
        yield

    monkeypatch.setattr(orchestrator, "think", failing)
    monkeypatch.setattr(speaking, "quiet", lambda conv: False)

    async def scenario():
        conv = quiet_conversation()
        conv.current = {"marks": {}, "start": 0.0}
        conv.speech = streamer.Speech(Voice(), Speaker())
        try:
            await brain_turn.answer(conv, "fix the error")
        finally:
            conv.speech.close()
        return conv

    conv = asyncio.run(scenario())
    assert conv.said_text == ["I couldn't answer that: Claude Haiku: Failed to authenticate"]
    assert conv.current.get("step_failed") and conv.current.get("reply") != "(done)"


@pytest.mark.parametrize(("said", "op"), [
    ("Turn off the screen share and end this meet for me.", "leave"),
    ("Leave this meet, don't end it for everyone", "leave"),
    ("Close all my tabs and end the meet", "leave"),
    ("Stop sharing and end the meet for everyone", "end_all"),
    ("Stop sharing and end this call for all", "end_all"),
])
@pytest.mark.parametrize("name, given", [
    ("web", {"op": "call", "action": "end_all"}),
    ("run_action", {"kind": "web.call", "args": {"op": "end_all"}}),
])
def test_a_brain_can_end_a_call_for_everyone_only_if_you_said_so(monkeypatch, said, op, name, given):
    """F276 (12-02 13:19): Claude chose end_all for "end this meet for me" and the meet ended for everyone, which
    can't be undone. Unless the owner's own words say everyone or all, the step is turned into leaving."""
    from jarvis.services import brain_turn

    ran = []

    async def step(conv, name, given):
        """Stand-in for one tool: keep what would run."""
        ran.append((name, given))
        return "done", False
    monkeypatch.setattr(brain_turn, "_run_step", step)

    async def scenario():
        conv = quiet_conversation()
        conv.current = {"marks": {}, "text": said}
        await brain_turn.run_tool(conv, name, given)

    asyncio.run(scenario())
    assert (ran[0][1].get("action") or ran[0][1]["args"]["op"]) == op
    assert given.get("action") == "end_all" or given["args"]["op"] == "end_all"  # the brain's own call is not edited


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
