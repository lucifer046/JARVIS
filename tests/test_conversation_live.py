"""Conversation fixes found in live use (F49 onwards): spoken progress, 'on it', restart, 'did you say',
the browser turn and newer code on disk. Split from test_conversation.py (size limit)."""

import asyncio

from jarvis.brain import orchestrator
from tests.test_conversation import quiet_conversation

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
    """F49 (11-21 10:49: 26 s of silence after yes to a share): an action still running after SLOW_S says so.
    F522: background work (an auto WhatsApp reply, Jarvis's own idea) says nothing: nobody is waiting for it."""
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
            await gate.submit(Action("test.slow", {}, "whatsapp"))
            await gate.submit(Action("test.slow", {}, "proactive"))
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


def test_the_on_it_filler_is_said_but_not_written_into_the_reply(monkeypatch):
    """F347: a slow coding turn was saved and shown as "On it. I couldn't send the bug report"; the filler is
    still said while you wait, but the written reply starts with the answer."""
    from jarvis.services import brain_turn

    async def think(text, run_tool, hard=False, picture=None, only=None):
        await asyncio.sleep(0.1)
        yield ("text", "I couldn't send it, sir.")

    monkeypatch.setattr(orchestrator, "think", think)
    monkeypatch.setattr(brain_turn, "ACK_S", 0.01)
    conv = quiet_conversation()
    conv.current = {"marks": {}, "start": 0.0}
    asyncio.run(brain_turn.answer(conv, "send it to the agent"))
    assert conv.current["reply"] == "I couldn't send it, sir."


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
    assert rules.match("open chrome on my work profile") == ("browser.open", {"profile": "work"})  # F155: no url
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



def test_a_yes_to_did_you_say_runs_the_words_that_were_asked_about():
    """F143 (11-23 16:49): "open anti-gravity ide" was heard unsurely, Jarvis asked "Did you say: …?", the owner
    said "yes", and Jarvis answered "There's nothing waiting for an answer". The yes now runs those words (in
    tests no brain is on, so running them is the "can't answer right now" line)."""
    async def scenario():
        conv = quiet_conversation()
        await conv.respond("open anti-gravity ide", "voice", unsure=True)
        await conv.respond("yes", "voice")
        await conv.respond("yes", "voice")  # answered already: nothing waits any more
        await conv.respond("open anti-gravity ide", "voice", unsure=True)
        await conv.respond("no", "voice")
        await conv.respond("open anti-gravity ide", "voice", unsure=True)
        await conv.respond("what time is it", "ui")  # something else said: the question is dropped
        conv.said_text.clear()
        await conv.respond("yes", "voice")
        return conv.said_text

    said = asyncio.run(scenario())
    assert said == ["There's nothing waiting for an answer."]


def test_did_you_say_then_yes_runs_the_request():
    """F143: the order of what is said around a "Did you say …?" and its yes or no."""
    async def scenario():
        conv = quiet_conversation()
        await conv.respond("open anti-gravity ide", "voice", unsure=True)
        await conv.respond("yes", "voice")
        await conv.respond("yes", "voice")
        await conv.respond("open anti-gravity ide", "voice", unsure=True)
        await conv.respond("no", "voice")
        return conv.said_text

    said = asyncio.run(scenario())
    assert said[0] == said[3] == "Did you say: open anti-gravity ide?"
    assert said[1].startswith("I can't answer that right now")  # the words ran (no brain in tests)
    assert said[2] == "There's nothing waiting for an answer." and said[4] == "Okay, I won't."


def test_a_few_unsure_words_no_rule_knows_are_asked_about_first():
    """F458 (a friend's Mac, 12-17): "Create all apps." (heard at 0.61, meant "quit all the apps") went to Claude as a
    request. A few words no rule knows, heard under 0.7 by either engine, get "Did you say …?"; a longer request, or
    one heard surely, goes on as before."""
    async def scenario():
        conv = quiet_conversation()
        await conv.respond("Create all apps.", "voice", confidence=0.61)
        await conv.respond("what is the capital of france and why", "voice", confidence=0.61)
        await conv.respond("Create all apps.", "voice", confidence=0.9)
        return conv.said_text

    said = asyncio.run(scenario())
    assert said[0] == "Did you say: Create all apps?"
    assert said[1].startswith("I can't answer that right now") and said[2].startswith("I can't answer that right now")


def test_a_request_cut_off_after_and_is_joined_to_the_next_one(monkeypatch):
    """F154 (11-24 17:08): the phone sent "close chrome and", Claude asked "and what?" and did nothing, and the next
    turn "shut down my laptop" shut down with Chrome open. Now the two turns become one request, run in order."""
    from jarvis.hands import apps

    ran = []
    chrome = apps.App("google-chrome", "Google Chrome", "google-chrome-stable", {"google-chrome"})
    monkeypatch.setattr(apps, "find", lambda name: chrome if name.lower() in ("chrome", "google chrome") else None)

    async def act_in_order(conv, actions, origin):
        ran.append([(a.kind, a.args) for a in actions])
    monkeypatch.setattr(type(quiet_conversation()), "act_in_order", act_in_order)

    async def scenario():
        conv = quiet_conversation()
        await conv.respond("close chrome and", "remote:abc")
        said = list(conv.said_text)
        await conv.respond("Shut down my laptop.", "remote:abc")
        await conv.respond("close chrome and", "voice")
        await conv.respond("stop", "voice")  # a control word drops the kept part instead of joining it
        return said, conv.cut_off
    said, left = asyncio.run(scenario())
    assert said == ["And then?"]
    assert ran == [[("app.close", {"name": "Google Chrome"}), ("power.action", {"op": "shutdown"})]]
    assert left == (0.0, "", "")


def test_a_command_run_on_your_yes_is_explained_at_once(monkeypatch):
    """F208 (log 2026-11-27 01:22): "why is Antigravity crashing?" -> coredumpctl asked first; after the yes nothing
    was said, and the crash summary came as the reply to the next, unrelated sentence. Now the output is shown and
    Claude explains it right after the yes."""
    from jarvis.actions.registry import Action
    from jarvis.services import brain_turn

    thought = []

    async def think(conv, text, origin, **kwargs):
        thought.append((text, orchestrator._STATE["notes"][-1]))
    monkeypatch.setattr(brain_turn, "think", think)

    async def scenario():
        conv = quiet_conversation()
        events = conv.bus.subscribe()
        conv.report = lambda outcome: (_ for _ in ()).throw(AssertionError("no 'ask me for a summary' line"))
        command = "echo " + "crashed twice. " * 12  # long: shown, not spoken (F13)
        conv.gate.ask([Action("shell.run", {"command": command}, "voice")], "Run echo?", "voice", "test")
        await conv.respond("yes", "voice")
        return [e["text"] for e in [events.get_nowait() for _ in range(events.qsize())] if e["event"] == "answer"]

    shown = asyncio.run(scenario())
    assert shown == [("crashed twice. " * 12).strip()]
    [(text, note)] = thought
    assert text == "Yes." and "Answer the user's request with its output" in note and "crashed twice" in note


# ---------- from the log, 12-03 and 12-04 (F304, F309, F313) ----------

def test_no_for_both_answers_every_open_question_and_a_late_answer_is_explained():
    """F304 (12-03): two questions were open and "No for both" answered only one; the next "No" then heard "nothing
    waiting". Now "no for both" answers all of them, and an answer just after says it was already answered."""
    from jarvis.actions.registry import Action

    async def scenario():
        conv = quiet_conversation()
        conv.gate.ask([Action("shell.run", {"command": "true"}, "voice")], "Run true?", "voice")
        conv.gate.ask([Action("shell.run", {"command": "false"}, "voice")], "Run false?", "voice")
        await conv.respond("No for both.", "voice")
        left = dict(conv.gate.pending)
        conv.said_text.clear()
        await conv.respond("No.", "voice")
        return left, conv.said_text

    left, said = asyncio.run(scenario())
    assert left == {} and said == ["That one's already answered, sir."]


def test_super_a_during_a_countdown_says_it_was_not_done(monkeypatch):
    """F309 (12-03 16:31): Super+A during a reply's read-back cancelled it silently. A stop still cancels a
    countdown (the owner's escape), but now says so, and Claude hears what was not done."""
    from jarvis.services import controls

    monkeypatch.setattr(controls, "COUNTDOWN_S", 5)

    async def scenario():
        conv = quiet_conversation()
        waiting = asyncio.create_task(conv.gate.countdown("Sending your reply to Asha"))
        await asyncio.sleep(0.05)
        await conv.stop_everything("key")
        went = await waiting
        await conv.stop_everything("key")  # nothing counting down: nothing more is said
        return went, conv.said_text, orchestrator.snapshot()

    went, said, snapshot = asyncio.run(scenario())
    assert went is False and said[-1] == "Stopped. That wasn't sent or done; ask again if you still want it."
    assert said.count(said[-1]) == 1 and "NOT done: Sending your reply to Asha" in snapshot


def test_a_call_that_could_not_run_does_not_block_the_right_call_after_it():
    """F313 (12-03 16:32): "pause study mode for half an hour": Claude called the scene tool with 'studymode.break'
    as the name (it could not run), and its next, right call was blocked. A call that did nothing stops nothing,
    and an action's kind given as a scene name now runs as that action."""
    from jarvis.actions import study_mode  # noqa: F401  (registers studymode.break)
    from jarvis.brain import orchestrator
    from jarvis.services import brain_turn

    found = orchestrator.tool_actions("routine", {"op": "scene_run", "name": "studymode.break", "minutes": 30})
    assert [(a.kind, a.args) for a in found] == [("studymode.break", {"minutes": 30})]

    async def scenario():
        conv = quiet_conversation()
        conv.current = {"marks": {}}
        wrong = await brain_turn.run_tool(conv, "routine", {"op": "no_such_op"})
        right = await brain_turn.run_tool(conv, "workspace", {"op": "go", "number": 2})
        return wrong, right, conv.current

    wrong, right, turn = asyncio.run(scenario())
    assert wrong[1] and wrong[0].startswith(brain_turn.NOT_RUN)
    assert not right[0].startswith("NOT DONE")  # it ran (here it fails only because there is no Hyprland)
    assert turn["raw_actions"] == [("workspace.go", {"number": "2"}, "failed")]
