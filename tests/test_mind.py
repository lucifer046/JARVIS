"""The proactive mind (D325, v1.47): when it looks, what it may do by itself, how its decision is carried out, how
your reactions are kept, what happens when it can't think, and the report it is given. The brain is faked
(orchestrator.mind is replaced): no model is asked, nothing is spoken."""

import asyncio
import json
import time

import pytest

from jarvis.actions import day, desktop, inbox, policy, registry  # noqa: F401 (desktop: window and input actions)
from jarvis.actions.gate import Outcome
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import config
from jarvis.core.events import Bus
from jarvis.services import delivery, mind, senses

FRONT = day.Seen("other", "Code", "", ("0x2", "Code"))


class FakeConv:
    """What the mind needs of the conversation: the bus, a speaker, the gate (ask, submit, questions)."""

    def __init__(self, busy: str = ""):
        self.bus, self.speech, self.said, self.asked, self.submitted = Bus(), None, [], [], []
        self.busy, self.pending, self.gate = busy, {}, self
        self.events = self.bus.subscribe()

    async def may_speak_unprompted(self) -> str:
        return self.busy

    async def speak(self, text: str) -> None:
        self.said.append(text)

    def ask(self, actions, question, origin, reason=""):
        self.asked.append(([a.kind for a in actions], question, origin))
        return Outcome("asked", question, "tok-1", actions[0].kind)

    async def submit(self, action):
        self.submitted.append(action)
        return Outcome("done", f"did {action.kind}", "", action.kind)

    def questions(self) -> list[dict]:
        return []

    async def report(self, outcome) -> None:
        pass


class FakeWatch:
    """The watcher's state the mind reads."""
    away_since, present_since, left = None, time.time() - 600, ()


@pytest.fixture
def on(monkeypatch):
    """The proactive Jarvis on, the brain able to answer, a fresh mind, the senses quick."""
    config.set_value("routines.proactive", True)
    monkeypatch.setattr(orchestrator, "mind_unavailable", lambda: "")
    monkeypatch.setattr(senses, "report", lambda look: f"events: {look.events}")
    monkeypatch.setattr(delivery, "_fullscreen_media", lambda: False)
    mind.STATE.update(task=None, next_at=0.0, last_at=0.0, events=[], urgent=False, fails=0, resume_at=0.0,
                      acted=[], moment="")
    delivery.NOTICES.clear()
    delivery.STATE["held"] = []
    inbox.NOTES.clear()
    yield
    mind.STATE.update(task=None, events=[], urgent=False)


def decide(monkeypatch, reply: str, seen: list | None = None):
    """The faked brain: always this reply; the messages it was sent are kept in `seen`."""
    async def fake(text: str) -> str:
        if seen is not None:
            seen.append(text)
        return reply
    monkeypatch.setattr(orchestrator, "mind", fake)


def one_look(conv, now: float, here: bool = True) -> None:
    """One watcher look, waiting for the mind's look to finish."""
    async def run():
        await mind.look(conv, FakeWatch(), FRONT, here, now)
        if mind.STATE["task"] is not None:
            await mind.STATE["task"]
    asyncio.run(run())


# ---------- the decision ----------

def test_parse_takes_the_last_decision_in_the_reply():
    reply = ('I looked at {"not": "this"} and decided.\n```json\n'
             '{"say": "", "next_look_minutes": 20, "why": "quiet"}\n```')
    assert mind.parse(reply) == {"say": "", "next_look_minutes": 20, "why": "quiet"}
    assert mind.parse("no decision at all") == {}


def test_a_decision_is_said_kept_and_the_next_look_planned(on, monkeypatch):
    seen: list = []
    decide(monkeypatch, json.dumps({"say": "Codex finished in Jarvis, sir.", "next_look_minutes": 500,
                                    "notes": "Likes short lines.", "why": "an agent finished"}), seen)
    conv, now = FakeConv(), time.time()
    mind.event("Codex in Jarvis finished")
    one_look(conv, now)
    assert conv.said == ["Codex finished in Jarvis, sir."]
    assert "Codex in Jarvis finished" in seen[0] and "(none yet)" in seen[0]
    saved = mind.load()
    assert saved["notes"] == "Likes short lines." and saved["lately"][-1]["text"] == "Codex finished in Jarvis, sir."
    assert saved["looks"]["count"] == 1
    assert mind.STATE["next_at"] <= time.time() + mind.NEXT_MAX * 60  # 500 minutes is cut to the longest wait
    assert day.LAST_SAID["kind"] == "mind"  # "not now" now answers this line


def test_nothing_is_said_in_a_call_but_the_line_is_kept_as_not_said(on, monkeypatch):
    decide(monkeypatch, json.dumps({"say": "Rahul wrote twice, sir.", "next_look_minutes": 10}))
    conv = FakeConv(busy="in a call")
    mind.event("a message from Rahul")
    one_look(conv, time.time())
    assert conv.said == []
    assert "not said aloud (in a call)" in mind.load()["lately"][-1]["reaction"]


def test_an_offer_is_asked_through_the_gate_as_jarvis_own_idea(on, monkeypatch):
    decide(monkeypatch, json.dumps({"say": "", "offer": {"question": "Shall I start a focus session?",
                                    "calls": [{"tool": "run_action", "input": {"kind": "focus.start",
                                                                               "args": {"minutes": 30}}}]}}))
    conv = FakeConv()
    mind.event("behind the study goal")
    one_look(conv, time.time())
    assert conv.asked == [(["focus.start"], "Shall I start a focus session?", "proactive")]
    assert mind.load()["lately"][-1]["token"] == "tok-1"


def test_an_offer_that_crosses_a_hard_line_is_never_asked(on, monkeypatch):
    decide(monkeypatch, json.dumps({"say": "", "offer": {"question": "Shall I type it for you?",
                                    "calls": [{"tool": "run_action", "input": {"kind": "input.type",
                                                                               "args": {"text": "hi"}}}]}}))
    conv = FakeConv()
    mind.event("something")
    one_look(conv, time.time())
    assert conv.asked == []
    assert "can't be done" in mind.load()["lately"][-1]["reaction"]


# ---------- when it looks ----------

def test_it_waits_for_the_first_look_then_events_wake_it(on, monkeypatch):
    calls: list = []
    decide(monkeypatch, '{"say": "", "next_look_minutes": 30}', calls)
    conv, now = FakeConv(), time.time()
    one_look(conv, now)
    assert calls == []  # nothing happened, and the first look waits FIRST_LOOK_S
    mind.event("the user came back after 40 minutes away")
    one_look(conv, now + 1)
    assert len(calls) == 1
    mind.event("an agent finished")
    one_look(conv, now + 10)
    assert len(calls) == 1  # within MIN_GAP_S: batched for the next look
    one_look(conv, now + mind.MIN_GAP_S + 1)
    assert len(calls) == 2



def test_a_watched_groups_notification_does_not_wake_it_but_a_persons_does(on, monkeypatch):
    """F492 (12-20): busy WhatsApp groups woke the mind every minute or two and nearly every look said "group messages
    only, nothing to say", spending the Claude plan. A notification from a group the WhatsApp assistant reads no
    longer brings a look (the report still shows it); one from a person, or a group set to off, still does."""
    from jarvis.whatsapp import community

    community.confirm("Demo Council", [{"name": "Events Team"}, {"name": "Tech Wing"}])
    community.set_mode("Tech Wing", "off")
    calls: list = []
    decide(monkeypatch, '{"say": "", "next_look_minutes": 60}', calls)
    conv, now = FakeConv(), time.time()
    mind.STATE.update(last_at=now - 600, next_at=now + 3600)  # it looked 10 minutes ago and asked for an hour
    inbox.NOTES.append({"at": now, "app": "WhatsApp", "who": "events  team", "text": ""})
    one_look(conv, now + mind.SOFT_WAIT_S + 1)
    assert calls == []
    inbox.NOTES.append({"at": now + 400, "app": "WhatsApp", "who": "Rekha Verma", "text": ""})
    one_look(conv, now + 400 + mind.SOFT_WAIT_S + 1)
    assert len(calls) == 1
    inbox.NOTES.append({"at": now + 800, "app": "WhatsApp", "who": "Tech Wing", "text": ""})  # off: not watched
    one_look(conv, now + 800 + mind.SOFT_WAIT_S + 1)
    assert len(calls) == 2

def test_an_urgent_notice_wakes_it_at_once(on, monkeypatch):
    calls: list = []
    decide(monkeypatch, '{"say": "Plug in now, sir.", "urgent": true, "next_look_minutes": 5}', calls)
    conv, now = FakeConv(), time.time()
    mind.STATE["last_at"] = now - 5  # it just looked
    delivery.notice("system", "About ten minutes of battery left", True)
    one_look(conv, now)
    assert len(calls) == 1 and conv.said == ["Plug in now, sir."]


def test_it_never_thinks_when_switched_off(on, monkeypatch):
    calls: list = []
    decide(monkeypatch, '{"say": "hello"}', calls)
    config.set_value("routines.proactive", False)
    mind.event("something")
    one_look(FakeConv(), time.time())
    assert calls == [] and mind.STATE["events"] == []


def test_the_days_looks_are_limited(on, monkeypatch):
    config.set_value("proactive.max_looks", 20)
    mind._save({"notes": "", "lately": [], "looks": {"date": day.today()["date"], "count": 20}})
    assert not mind.active()


# ---------- when it can't think ----------

def test_a_failed_look_backs_off_and_keeps_what_happened(on, monkeypatch):
    async def broken(text: str) -> str:
        raise RuntimeError("usage limit")
    monkeypatch.setattr(orchestrator, "mind", broken)
    mind.event("an agent is waiting")
    one_look(FakeConv(), time.time())
    assert mind.STATE["fails"] == 1 and mind.STATE["resume_at"] > time.time()
    assert "an agent is waiting" in mind.STATE["events"]
    assert not mind.active()  # backing off


def test_an_urgent_notice_is_said_as_it_is_when_the_mind_cannot_think(on, monkeypatch):
    monkeypatch.setattr(orchestrator, "mind_unavailable", lambda: "my brains are switched off")
    conv = FakeConv()
    delivery.notice("security", "Someone tried to unlock the PC twice while you were away, sir.", True)
    one_look(conv, time.time())
    assert conv.said == ["Someone tried to unlock the PC twice while you were away, sir."]


# ---------- your reactions ----------

def test_your_answer_and_your_words_are_kept_as_reactions(on):
    mind._remember(saved := mind.load(), "Shall I start a focus session?", "", "tok-9")
    mind._save(saved)
    mind.heard("confirm_done", {"token": "tok-9", "answer": "no"})
    assert mind.load()["lately"][-1]["reaction"] == "the user said no"
    mind._remember(saved := mind.load(), "You've been at it three hours, sir.", "")
    mind._save(saved)
    mind.heard("action", {"kind": "proactive.quiet", "status": "done"})
    assert "dismissed" in mind.load()["lately"][-1]["reaction"]


def test_a_line_with_no_reaction_shows_as_ignored_later(on):
    old = [{"at": time.time() - 600, "text": "Battery at 20 percent.", "reaction": "", "token": ""}]
    assert "ignored" in mind._with_reactions(old, time.time())[0]["reaction"]


def test_not_now_after_the_mind_is_taken_without_a_kind_list():
    day.LAST_SAID.update(kind="mind", at=time.time())
    assert "keep that in mind" in day._quiet({})
    day.LAST_SAID.update(kind="worklimit", at=time.time())
    assert "can't be hushed" in day._quiet({})


# ---------- what it may do by itself ----------

def test_hard_lines_on_what_it_does_without_asking(monkeypatch):
    config.set_value("proactive.watch_screen", False)
    assert mind.allowed("focus.start", {}) == ""  # change: undoable, done and then said
    assert mind.allowed("volume.set", {"level": 30}) == ""
    assert "offer it" in mind.allowed("window.close", {})  # loss: only as a question
    assert "offer it" in mind.allowed("agent.prompt", {"text": "x"})  # a prompt to an agent: only as a question
    assert "offer it" in mind.allowed("whatsapp.mark_read", {})  # never a change in WhatsApp by itself
    assert "never" in mind.allowed("input.type", {"text": "x"})
    assert "never" in mind.allowed("whatsapp.send", {})
    assert "screen" in mind.allowed("screen.read", {})  # reading the screen only when you allowed it
    config.set_value("proactive.watch_screen", True)
    assert mind.allowed("screen.read", {}) == ""


def test_its_tool_calls_go_through_the_gate_and_the_hard_lines(on):
    conv = FakeConv()
    text, failed = asyncio.run(mind.run_tool(conv, "workspace", {"number": "2"}))
    assert not failed and [a.kind for a in conv.submitted] == ["workspace.go"]
    assert conv.submitted[0].origin == "proactive"
    text, failed = asyncio.run(mind.run_tool(conv, "whatsapp", {"op": "send", "to": "Rahul", "text": "hi"}))
    assert failed and "only read" in text
    text, failed = asyncio.run(mind.run_tool(conv, "files", {"op": "find", "query": "x"}))
    assert failed and "isn't one of yours" in text
    text, failed = asyncio.run(mind.run_tool(conv, "run_action", {"kind": "window.close", "args": {}}))
    assert failed and "offer it" in text and len(conv.submitted) == 1  # nothing more reached the gate


def test_the_gate_asks_for_a_countdown_action_when_jarvis_had_the_idea():
    action = Action("window.close", {}, policy.PROACTIVE)
    verdict = policy.classify(action, registry.get("window.close"), "free")
    assert verdict.decision == "CONFIRM" and "own idea" in verdict.reason
    assert policy.classify(Action("window.close", {}, "voice"), registry.get("window.close"), "free").decision \
        == "COUNTDOWN"  # the same action you asked for yourself


# ---------- the report and the notices ----------

def test_the_report_puts_events_first_and_your_guide_last(monkeypatch):
    config.set_value("proactive.guide", "Tell me when Rekha Verma writes.")
    look = senses.Look(now=time.time(), here=True, seen=FRONT, moment="", away_since=None,
                       present_since=time.time() - 3600, left=(), events=["the user came back"], held=[],
                       questions=[], lately=[], since=0.0)
    def broken(look):
        raise OSError("no calendar")
    parts = [("Screen", lambda look: ["Code in front"]), ("Ahead", broken), ("Today", lambda look: ["2 h of work"])]
    monkeypatch.setattr(senses, "PARTS", parts)  # a failing part says so, the rest still come
    text = senses.report(look)
    assert text.index("the user came back") < text.index("Code in front") < text.index("2 h of work")
    assert "unavailable" in text and text.rstrip().endswith("Tell me when Rekha Verma writes.")


def test_a_notice_is_kept_until_the_mind_takes_it():
    delivery.NOTICES.clear()
    delivery.notice("jobs", "the download finished", False)
    assert [n["text"] for n in delivery.take_notices()] == ["the download finished"]
    assert delivery.take_notices() == []


def test_a_message_keeps_its_start_without_the_website_line():
    assert inbox.message_text("web.whatsapp.com\nRahul: are you coming to the\nmeeting?") == \
        "Rahul: are you coming to the meeting?"
    assert len(inbox.message_text("x" * 500)) == inbox.TEXT_CHARS


# ---------- v1.48: facts instead of scripts (F510, F511) ----------

@pytest.mark.linux_only  # F527: the memory line is read from /proc/meminfo, which a Mac has not
def test_the_report_says_memory_swap_and_the_heaviest_apps(monkeypatch):
    """F510: the mind saw no memory at all when the Claude app was killed at 03:06. Each app's processes are added
    up (F506: one Chrome tab's 4.7 % was named, not Chrome's quarter of the memory)."""
    from jarvis.hands import tools

    monkeypatch.setattr(tools, "read", lambda cmd, timeout=0: "2000000 chrome\n1500000 chrome\n900000 claude\n"
                                                            "300000 Isolated Web Co\n100 bash\n")
    assert senses.heaviest_apps() == [("chrome", 3500000), ("claude", 900000), ("Isolated Web Co", 300000)]
    line = senses._memory()
    assert line.startswith("Memory: ") and "GB used" in line and "heaviest apps: chrome 3.3 GB" in line


def test_how_long_the_user_has_been_on_crosses_midnight_and_counts_only_real_breaks():
    """F511 (12-21 03:30): "at the PC" restarted after 5 still minutes and today's totals at midnight. The session runs
    from the end of the last break of 15 minutes or more, yesterday's included."""
    from jarvis.services import care

    def at(day_number, hour, minute=0):
        """A moment on 2026-12-<day_number>."""
        return time.mktime((2026, 12, day_number, hour, minute, 0, 0, 0, -1))

    yesterday = {"rests": [[at(20, 2), at(20, 13)], [at(20, 21, 24), at(20, 22, 10)]]}
    today = {"rests": [[at(21, 1), at(21, 1, 6)]]}  # six minutes: not a real break
    assert care.on_since(today, yesterday, at(21, 3, 30)) == at(20, 22, 10)
    assert care.on_since({}, {}, at(21, 3, 30)) is None
    nights = [{"rests": [[at(day_number, 1, 30), at(day_number, 9)]]} for day_number in (15, 16, 17)] + \
        [{"rests": [[at(18, 23), at(19, 8)]]}, {"rests": [[at(19, 2), at(19, 10)]]}]
    assert care.usual_stop(nights) == 90  # 01:30 is the middle of 23:00, 01:30, 01:30, 01:30, 02:00
    assert care.usual_stop(nights[:2]) is None


def test_a_video_playing_counts_as_being_there(monkeypatch):
    """F511: watching a video while the window in front is another one is being at the PC, for the session."""
    from jarvis.hands import desktop as hands_desktop
    from jarvis.hands import media
    from jarvis.services import proactive

    monkeypatch.setattr(hands_desktop, "locked", lambda: False)
    monkeypatch.setattr(media, "now_playing", lambda: "Playing in vlc: Episode 4")
    assert proactive._watching(FRONT)
    monkeypatch.setattr(media, "now_playing", lambda: "Playing in spotify: a song")
    assert not proactive._watching(FRONT)
    monkeypatch.setattr(media, "now_playing", lambda: "Playing in vlc: Episode 4")
    monkeypatch.setattr(hands_desktop, "locked", lambda: True)
    assert not proactive._watching(FRONT)


def test_an_app_killed_for_memory_wakes_the_mind(monkeypatch):
    """F510: systemd-oomd's and the kernel's kills, read from the journal, are an urgent notice naming the app."""
    from jarvis.hands import tools
    from jarvis.services import watch_jobs

    journal = ("Marked /user.slice/user-1000.slice/user@1000.service/app.slice/app-com.anthropic.Claude-6658.scope "
               "for killing due to memory used (14664724480) / total (15472558080)\n"
               "Out of memory: Killed process 4242 (java) total-vm:9000000kB\n")
    asked = []
    monkeypatch.setattr(tools, "read", lambda cmd, timeout=0: asked.append(cmd) or journal)
    delivery.NOTICES.clear()
    monkeypatch.setitem(watch_jobs.KILLED, "since", 0.0)
    asyncio.run(watch_jobs.kills_check(None, False, now=1000.0))  # the first look only starts the clock
    assert not asked and not delivery.NOTICES
    asyncio.run(watch_jobs.kills_check(None, False, now=1040.0))
    notices = delivery.take_notices()
    assert [n["urgent"] for n in notices] == [True, True] and "Claude" in notices[0]["text"]
    assert "java" in notices[1]["text"] and "--since=@1000" in asked[0]


def test_the_mind_is_told_to_care_and_never_gets_the_terminal():
    """F511: health over silence; D334: no terminal for the mind (its tools, its hard lines and the gate)."""
    from jarvis.brain.claude import agent, prompts

    text = prompts.mind_prompt()
    assert "Their health matters" in text and "Working late is never a reason to stay silent" in text
    assert "shell" not in agent.MIND_TOOLS and mind.allowed("shell.run", {"command": "uptime"})


def test_the_whatsapp_settings_are_read_once_per_look(on, monkeypatch):
    """F515 (12-20 23:58): the settings file was parsed once per notification kept, and the event loop stalled about
    350 ms every 30 s by the evening. A hundred notifications now cost one read."""
    from jarvis.whatsapp import community

    community.confirm("Demo Council", [{"name": "Events Team"}])
    loads = []
    real = community.load
    monkeypatch.setattr(community, "load", lambda: loads.append(1) or real())
    now = time.time()
    for n in range(100):
        inbox.NOTES.append({"at": now - n, "app": "WhatsApp", "who": "Events Team", "text": ""})
    mind.STATE.update(last_at=now, next_at=now + 3600)
    assert not mind._due(now + 1)
    assert len(loads) == 1
    inbox.NOTES.clear()
