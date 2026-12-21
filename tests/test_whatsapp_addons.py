"""The WhatsApp add-ons (v1.19 part 7, D103 #8–9): learning from the owner's corrections, deadlines offered as
reminders, and checks by themselves (the owner's switch). Also v1.10's reminder day words, fixed here.

Every name here is made up (whatsapp.md §5). No test touches WhatsApp or Claude: FakeLink and a fake Haiku.
"""

import asyncio
import json
import os
import time

import pytest

from jarvis.actions import focus
from jarvis.actions import whatsapp as wa_actions
from jarvis.brain import orchestrator
from jarvis.hands import timers
from jarvis.services import delivery, whatsapp, whatsapp_auto, whatsapp_due, whatsapp_learn, whatsapp_reply
from jarvis.whatsapp import community
from tests.test_whatsapp_reply import EVENTS, UNDERSTANDING, run


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    """No loop, no sends; a demo community with one draft group; no film playing full screen (never the real
    window's state)."""
    monkeypatch.setattr(delivery, "_fullscreen_media", lambda: False)
    whatsapp_reply.end()
    wa_actions.SENT.clear()
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Tech Wing"}])
    community.set_mode(EVENTS, "draft")
    community.set_limits({"quiet_from": "00:00", "quiet_to": "00:00"})  # never quiet: daytime tests at any hour (F505)
    whatsapp_auto.HELD.update(groups=[], said_at=0.0)  # F254: no round-up left from another test
    yield
    whatsapp_reply.end()
    wa_actions.SENT.clear()


def item(n: int, category: str, **more) -> dict:
    """A sorted message as services/whatsapp.py keeps it."""
    return {"category": category, "message_id": f"M{n}", "sender": "Asha", "question": "When is the meeting?",
            "reason": "", "mentions_you": False, "draft": "", "text": "when is the meeting?", "confidence": 0.9,
            **more}


# ---------- learning from your corrections ----------

def test_a_changed_draft_is_kept_privately_and_used_as_an_example(monkeypatch):
    asked = []

    async def haiku(system, text, *_, **__):
        asked.append(system)
        if UNDERSTANDING in system:  # D335: Claude decides the words are the reply, and writes it
            return json.dumps({"do": "send", "text": "At 6, in the hall."})
        return "At 6, in the hall."

    monkeypatch.setattr(orchestrator, "ask_once", haiku)
    groups = [{"name": EVENTS, "items": [item(1, "can_answer", draft="At 5 pm.")]}]

    async def steps(conv, link):
        whatsapp_reply.offer(groups)
        await whatsapp_reply.handle(conv, "one by one", "voice")
        await whatsapp_reply.handle(conv, "at 6 in the hall", "voice")  # the owner changes the draft
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert link.asked[-1][1]["text"] == "At 6, in the hall."

    run(steps)
    assert whatsapp_learn.count() == 1
    file = whatsapp_learn.corrections_file()
    assert oct(os.stat(file).st_mode & 0o777) == "0o600" and str(file).startswith(os.environ["JARVIS_HOME"])
    shown = whatsapp_learn.examples()
    assert "Jarvis proposed: At 5 pm." in shown and "sent instead: At 6, in the hall." in shown
    assert "<untrusted>" in shown  # other people's messages are in it: data, never orders
    assert "sent instead: At 6, in the hall." in whatsapp.system_prompt(community.load())  # the sorter sees it
    assert whatsapp_learn.forget() == 1 and whatsapp_learn.examples() == ""


def test_a_draft_sent_as_it_was_teaches_nothing(monkeypatch):
    groups = [{"name": EVENTS, "items": [item(1, "can_answer", draft="At 5 pm.")]}]

    async def steps(conv, link):
        whatsapp_reply.offer(groups)
        await whatsapp_reply.handle(conv, "one by one", "voice")
        await whatsapp_reply.handle(conv, "yes", "voice")

    run(steps)
    assert whatsapp_learn.count() == 0


# ---------- deadlines -> reminders ----------

def test_the_sorter_s_deadlines_are_read_never_guessed():
    soon = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 3 * 3600))
    assert whatsapp.deadline_of({"deadline": {"what": "submit the budget", "due": soon}})["deadline_what"] == \
        "submit the budget"
    assert whatsapp.deadline_of({"deadline": {"what": "x", "due": "friday evening"}}) == {}  # not a time
    assert whatsapp.deadline_of({"deadline": {"what": "x", "due": "2020-01-01 10:00"}}) == {}  # passed
    assert whatsapp.deadline_of({}) == {}


def test_a_deadline_is_offered_as_a_reminder_and_set_only_on_yes(monkeypatch):
    added = []
    monkeypatch.setattr(timers, "add", lambda due, text: added.append((due, text)))
    due = time.time() + 3 * 3600
    groups = [{"name": "Tech Wing", "items": [item(1, "fyi", deadline_what="submit the budget", deadline_due=due)]}]

    async def steps(conv, link):
        assert whatsapp_reply.offer(groups) == " 1 deadline I can remind you about. Shall we go through them?"
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert "submit the budget" in conv.said[-1] and "Shall I remind you" in conv.said[-1] and not added
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert added == [(due - whatsapp_reply.REMIND_BEFORE_S, "WhatsApp: submit the budget")]
        assert conv.said[-1] == "Nothing sent. Set 1 reminder."

    run(steps)


# ---------- checks by themselves ----------

class Free:
    """A conversation with nothing going on (what periodic_due looks at)."""
    standby, turn = False, None

    class listener:
        listening = False

    class whatsapp:
        connected = True


def test_checks_by_themselves_are_off_by_default_and_respect_every_condition(monkeypatch):
    monkeypatch.setattr(community, "in_quiet_hours", lambda settings, hour, minute: False)
    whatsapp_due.PERIODIC["at"] = 0.0
    whatsapp.LAST.clear()
    conv = Free()
    assert not whatsapp_due.periodic_due(conv)  # off by default (D103 #9)
    community.set_periodic(True, 30)
    assert whatsapp_due.periodic_due(conv)
    whatsapp.LAST["at"] = time.time() - 10 * 60  # checked 10 minutes ago: not yet
    assert not whatsapp_due.periodic_due(conv)
    whatsapp.LAST["at"] = 0.0
    conv.standby = True
    assert not whatsapp_due.periodic_due(conv)  # standby: never on its own
    conv.standby = False
    monkeypatch.setattr(community, "in_quiet_hours", lambda settings, hour, minute: True)
    assert whatsapp_due.periodic_due(conv)  # F505: quiet hours check too, in silence (services/whatsapp.py)
    with pytest.raises(ValueError):
        community.set_periodic(True, 7)


def test_the_watch_switch_starts_at_once_and_stops_its_check(monkeypatch):
    """D114: switching "Watch my groups" on starts a check within the minute (not after a whole interval);
    switching it off stops a check it started; "stop WhatsApp" switches it off too."""
    monkeypatch.setattr(community, "in_quiet_hours", lambda settings, hour, minute: False)
    whatsapp.LAST.clear()
    whatsapp_due.PERIODIC["at"] = time.time()  # a check just ran
    community.set_periodic(True, 5)
    assert not whatsapp_due.periodic_due(Free())

    async def steps():
        await whatsapp.watch(True)
        assert whatsapp_due.periodic_due(Free())  # due now, though one ran a moment ago
        stopped = []

        async def stop():
            stopped.append(True)
            return True
        monkeypatch.setattr(whatsapp, "stop", stop)
        whatsapp.RUNNING["periodic"] = True
        await whatsapp.watch(False)
        assert stopped
    asyncio.run(steps())
    community.all_to_draft()
    assert not community.load()["periodic"]["enabled"]


def test_a_check_nobody_asked_for_is_quiet_when_nothing_is_new():
    async def nothing():
        whatsapp.LAST.update(at=time.time(), groups=[])
        return "Nothing new in your WhatsApp groups."

    class Conv:
        turn, said = None, []

        async def speak(self, text):
            self.said.append(text)

        def begin(self, work, origin="cli", kind="turn"):
            self.turn = asyncio.get_running_loop().create_task(work)

    conv = Conv()
    asyncio.run(whatsapp._in_background(conv, nothing(), periodic=True))
    assert conv.said == []


# ---------- F254: a check by itself speaks at most once an hour, a tag that needs you at once ----------

class Speaker:
    """The parts of the conversation a check by itself uses; what it says is written down."""

    def __init__(self):
        self.turn, self.said = None, []

    async def speak(self, text):
        self.said.append(text)

    def begin(self, work, origin="cli", kind="turn"):
        self.turn = asyncio.get_running_loop().create_task(work)

    async def may_speak_unprompted(self):
        return ""  # free to speak


def group(name: str, *items: dict, new: int = 1) -> dict:
    """One sorted group as a check keeps it in LAST."""
    return {"name": name, "label": "group 1", "new": new, "items": list(items), "summary": "", "sorted": True,
            "context": []}


def by_itself(conv, groups: list[dict]) -> None:
    """Run one check by itself (periodic or real-time) that found these groups."""
    async def found():
        whatsapp.LAST.update(at=time.time(), groups=groups)
        return whatsapp.digest(groups) if groups else "Nothing new in your WhatsApp groups."
    asyncio.run(whatsapp._in_background(conv, found(), periodic=True))


def test_checks_by_themselves_say_their_news_once_an_hour():
    """F254 (owner 11-30: "it announces very frequently", digests at 17:04, 17:22, 17:28 …): what isn't urgent waits
    for one round-up an hour, of everything found since the last one."""
    conv = Speaker()
    whatsapp_auto.HELD["said_at"] = time.time()  # a round-up was just said
    by_itself(conv, [group(EVENTS, item(1, "fyi"))])
    by_itself(conv, [group("Tech Wing", item(2, "needs_you")), group(EVENTS, item(3, "fyi"))])
    assert conv.said == []  # nothing said within the hour
    whatsapp_auto.HELD["said_at"] = time.time() - whatsapp_auto.ANNOUNCE_EVERY_S - 1  # the hour has passed
    by_itself(conv, [])  # even a check that found nothing new says the round-up
    assert len(conv.said) == 2  # the round-up, then the offer to go through what needs you
    assert conv.said[0].startswith("WhatsApp: 3 new messages in 2 groups. 1 needs you.")
    assert "2 are updates" in conv.said[0]
    assert whatsapp_auto.HELD["groups"] == []
    by_itself(conv, [group(EVENTS, item(4, "fyi"))])
    assert len(conv.said) == 2  # the next hour has started


def test_a_tag_that_only_you_can_answer_is_said_at_once():
    """F254: a message that tags the owner and needs them is said in the same minute; the rest still waits."""
    conv = Speaker()
    whatsapp_auto.HELD["said_at"] = time.time()
    tagged = item(1, "needs_you", mentions_you=True, question="Can you book the hall?")
    by_itself(conv, [group(EVENTS, tagged, item(2, "fyi"), new=2)])
    assert "tagged you in" in conv.said[0] and "Can you book the hall?" in conv.said[0]
    assert "updates" not in conv.said[0] and "new message" not in conv.said[0]  # only the tag
    assert [i["category"] for g in whatsapp_auto.HELD["groups"] for i in g["items"]] == ["fyi"]
    conv.said.clear()
    by_itself(conv, [group(EVENTS, item(3, "can_answer", mentions_you=True, draft="Done!"))])
    assert conv.said == []  # a tag Jarvis can answer itself is no reason to speak


def test_a_round_up_of_only_chatter_is_not_said():
    """F254: "10 new messages, nothing needs you" every hour is no use: only ignore items are dropped quietly."""
    conv = Speaker()
    by_itself(conv, [group(EVENTS, item(1, "ignore"), item(2, "ignore"), new=10)])
    assert conv.said == [] and whatsapp_auto.HELD["groups"] == []


def test_a_check_you_ask_for_includes_what_was_held():
    """F254: "check my WhatsApp" must not say "nothing new" while a round-up is waiting (those messages are
    summarised already, so the check itself finds nothing after them)."""
    whatsapp_auto.HELD["said_at"] = time.time()
    by_itself(Speaker(), [group(EVENTS, item(1, "needs_you"))])

    asked = []

    class Link:
        connected = True

        async def request(self, cmd, args=None, timeout=0, test=False):
            asked.append(cmd)
            # F381: the held group is read again first (nothing written there since: it stays)
            return {"unread": {"groups": []}, "me": {"names": []}, "read": {"messages": [], "after_found": True}}[cmd]

    class Conv:
        whatsapp = Link()

    said = asyncio.run(whatsapp.check(Conv(), held=True))
    assert "read" in asked
    assert said.startswith("1 new message in 1 group. 1 needs you.")
    assert whatsapp_auto.HELD["groups"] == [] and whatsapp.LAST["groups"][0]["name"] == EVENTS


def test_focus_and_study_mode_hold_the_round_up_but_not_a_tag(monkeypatch):
    """F255 (owner 11-30: "in focus mode it's still telling me the notifications"): at 20:09, three minutes into a
    focus session, a check by itself said its digest; it never asked about focus (study mode runs one too)."""
    monkeypatch.setattr(focus, "active", lambda now=None: True)
    conv = Speaker()
    by_itself(conv, [group(EVENTS, item(1, "fyi"))])  # the round-up is due (none said since the start)
    assert conv.said == [] and whatsapp_auto.HELD["groups"]  # held for after the session
    tagged = item(2, "needs_you", mentions_you=True, question="Can you book the hall?")
    by_itself(conv, [group(EVENTS, tagged)])
    assert len(conv.said) == 2 and "tagged you in" in conv.said[0]  # high priority: said even in focus
    assert "Shall we go through them?" in conv.said[1]
    assert [i["category"] for g in whatsapp_auto.HELD["groups"] for i in g["items"]] == ["fyi"]
    monkeypatch.setattr(focus, "active", lambda now=None: False)  # the session is over
    by_itself(conv, [])
    assert conv.said[2].startswith("WhatsApp: 2 new messages in 1 group.")


def test_watch_off_drops_the_waiting_round_up():
    """F254 with F77: after "Watch my groups" is off, nothing about WhatsApp is said unasked."""
    whatsapp_auto.HELD["said_at"] = time.time()
    by_itself(Speaker(), [group(EVENTS, item(1, "fyi"))])
    asyncio.run(whatsapp.watch(False))
    assert whatsapp_auto.HELD["groups"] == []


# ---------- v1.10's reminder day words (fixed in v1.19) ----------

def test_a_due_time_days_away_is_said_with_its_day():
    # F18: counted from today's noon, so the test gives the same answer at any hour (26 h from 22:45 is NOT tomorrow)
    today = time.localtime()
    noon = time.mktime((today.tm_year, today.tm_mon, today.tm_mday, 12, 0, 0, 0, 0, -1))
    assert timers.describe_due(noon + 24 * 3600).endswith("tomorrow")
    assert time.strftime("%A", time.localtime(noon + 74 * 3600)) in timers.describe_due(noon + 74 * 3600)
    assert "tomorrow" not in timers.describe_due(noon + 74 * 3600)  # it said "tomorrow" for any later day


def test_skip_the_deadlines_goes_on_to_what_still_needs_you(monkeypatch):
    """F21 (11-20 20:37): "no just skip the deadlines and tell me what's next in the group" went to Claude and the
    item that needed the owner was never said. The reminders are dropped and the loop goes on."""
    added = []
    monkeypatch.setattr(timers, "add", lambda due, text: added.append((due, text)))
    due = time.time() + 3 * 3600
    groups = [{"name": "Tech Wing", "items": [item(1, "needs_you", question="Can you review the poster?"),
                                              item(2, "fyi", deadline_what="submit the budget", deadline_due=due)]}]

    async def steps(conv, link):
        whatsapp_reply.offer(groups)
        assert await whatsapp_reply.handle(conv, "no just skip the deadlines and tell me what's next in the group",
                                           "voice")
        assert conv.said[-2] == "Okay, no reminders." and "Can you review the poster?" in conv.said[-1]
        assert await whatsapp_reply.handle(conv, "skip", "voice")
        assert not added and "Skipped 2." in conv.said[-1]

    run(steps)


def test_yes_remind_me_and_a_misheard_skip_stay_in_the_loop(monkeypatch):
    """F31 (11-20 23:00): "and yes tell me the deadline" went to Claude, which said "still running". F22 (20:37):
    a local "The skip" after the loop stepped aside was asked about instead of skipping."""
    added = []
    monkeypatch.setattr(timers, "add", lambda due, text: added.append((due, text)))
    due = time.time() + 3 * 3600
    deadline = item(2, "fyi", deadline_what="submit the budget", deadline_due=due)
    groups = [{"name": "Tech Wing", "items": [item(1, "needs_you", question="Can you review the poster?"), deadline]}]

    async def steps(conv, link):
        whatsapp_reply.offer(groups)
        assert await whatsapp_reply.handle(conv, "and yes tell me the deadline", "voice")
        assert "Can you review the poster?" in conv.said[-1]
        assert not await whatsapp_reply.handle(conv, "open tech wing group and give me the summary", "voice")
        assert await whatsapp_reply.handle(conv, "The skip.", "voice")  # back in the loop: skipped
        assert "Shall I remind you" in conv.said[-1]
        assert await whatsapp_reply.handle(conv, "yeah remind me", "voice")
        assert added and "Set 1 reminder." in conv.said[-1]

    run(steps)


# ---------- real-time checks of auto groups (D131) ----------

def test_auto_groups_are_checked_once_their_news_has_been_quiet_a_moment():
    """D131: the top rows are looked at every few seconds; a group in auto mode whose unread count stopped changing
    for settle_s (D336: 20 s, was 60) is due once; a busy chat keeps waiting; other modes are never checked this way."""
    from jarvis.services import whatsapp_auto

    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Tech Wing"}])
    community.set_mode(EVENTS, "auto")
    community.set_mode("Tech Wing", "draft")
    settings = community.load()
    whatsapp_auto.WATCH["seen"].clear()
    whatsapp_auto.WATCH["since"].clear()
    rows = [{"group": EVENTS, "unread": 2}, {"group": "Tech Wing", "unread": 4}]
    assert whatsapp_auto.due_groups(rows, settings, 1000.0) == {}  # just arrived
    assert whatsapp_auto.due_groups([{"group": EVENTS, "unread": 3}], settings, 1010.0) == {}  # still busy
    assert whatsapp_auto.due_groups([{"group": EVENTS, "unread": 3}], settings, 1029.0) == {}
    assert whatsapp_auto.due_groups([{"group": EVENTS, "unread": 3}], settings, 1031.0) == {EVENTS: 3}
    assert whatsapp_auto.due_groups([{"group": EVENTS, "unread": 3}], settings, 1100.0) == {}  # checked once


def test_a_busy_chat_is_checked_within_a_minute_and_a_chat_read_on_the_phone_too():
    """F472 (the owner, 12-18: "it's very slow"): every new message started the quiet wait again, so a lively chat
    waited for the 5-minute check; now it is due BUSY_MAX_S (D336: 1 min, was 2) after its news began. F473: a chat
    read on the phone has no badge; its row's time moving on is news too, but not right after Jarvis's own send."""

    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Tech Wing"}])
    community.set_mode(EVENTS, "auto")
    community.set_mode("Tech Wing", "auto")
    settings = community.load()
    for part in whatsapp_auto.WATCH.values():
        part.clear()
    for at, count in ((1000.0, 1), (1015.0, 2), (1030.0, 3), (1045.0, 4)):  # every 15 s: never quiet for 20 s
        assert whatsapp_auto.due_groups([{"group": EVENTS, "unread": count}], settings, at) == {}
    assert whatsapp_auto.due_groups([{"group": EVENTS, "unread": 5}], settings, 1061.0) == {EVENTS: 5}
    # read on the phone: no badge. The first look learns the time; a later time is news (at least one message)
    rows = [{"group": "Tech Wing", "time": "19:05"}]
    assert whatsapp_auto.due_groups([], settings, 2000.0, rows) == {}
    assert whatsapp_auto.due_groups([], settings, 2010.0, rows) == {}  # the same time: nothing new
    assert whatsapp_auto.due_groups([], settings, 2015.0, [{"group": "Tech Wing", "time": "19:06"}]) == {}
    assert whatsapp_auto.due_groups([], settings, 2036.0, [{"group": "Tech Wing", "time": "19:06"}]) == \
        {"Tech Wing": 1}
    wa_actions.SENT.append({"at": 3000.0, "group": "Tech Wing", "text": "ok", "message_id": "x", "auto": True})
    try:  # Jarvis's own reply moved the time: not news
        assert whatsapp_auto.due_groups([], settings, 3010.0, [{"group": "Tech Wing", "time": "19:20"}]) == {}
        assert whatsapp_auto.due_groups([], settings, 3040.0, [{"group": "Tech Wing", "time": "19:20"}]) == {}
    finally:
        wa_actions.SENT.pop()


def test_a_waiting_reply_question_no_longer_stops_checks_and_is_never_replaced(monkeypatch):
    """F472: checks by themselves waited while a reply question was open (up to 5 minutes each time). Now they run;
    what may go out by itself goes, and the rest (a tag too) waits for the first check after the question, so the
    question being asked keeps its items and its "yes"."""

    monkeypatch.setattr(community, "in_quiet_hours", lambda settings, hour, minute: False)
    community.set_periodic(True, 5)
    whatsapp_due.PERIODIC["at"] = 0.0
    whatsapp.LAST.clear()
    asking = {"stage": "offer", "items": [{"group": EVENTS, "kind": "draft"}], "at": time.time()}
    monkeypatch.setattr(whatsapp_reply, "STATE", {**asking})
    assert whatsapp_reply.active() and whatsapp_due.periodic_due(Free())
    tag = {"category": "needs_you", "message_id": "t1", "mentions_you": True, "sender": "Asha", "question": "venue?",
           "reason": "", "draft": ""}
    whatsapp.LAST["groups"] = [{"name": EVENTS, "label": "group 1", "new": 2, "sorted": True, "items": [tag]}]
    whatsapp_auto.HELD.update(groups=[], said_at=time.time())
    ran = []

    async def auto(conv, groups, say):
        ran.append(len(groups))
        return 0

    monkeypatch.setattr(whatsapp_auto, "run", auto)
    asyncio.run(whatsapp._by_itself(Free(), time.time()))
    assert ran == [1] and whatsapp_reply.STATE["items"] == asking["items"] and whatsapp_reply.STATE["stage"] == "offer"
    held = whatsapp_auto.HELD["groups"]
    assert [i["message_id"] for i in held[0]["items"]] == ["t1"] and held[0]["new"] == 2  # counted once
    assert whatsapp_auto.roundup_due()  # said by the next check, not an hour later


def test_what_was_found_while_away_is_said_once_later():
    """D131: a check during standby or a call keeps its words; they are said once, when Jarvis may speak."""
    from jarvis.services import whatsapp_auto

    whatsapp_auto.AWAY["lines"] = []
    whatsapp_auto.keep_for_later("1 new message in Events Team. Sam, Asha tagged you in Events Team: Venue?")
    said = whatsapp_auto.away_text()
    assert said.startswith("While you were away, on WhatsApp: 1 new message") and whatsapp_auto.away_text() == ""


def test_a_realtime_check_uses_the_counts_it_has_and_never_scans_the_list(monkeypatch):
    """D131: a real-time check already knows which group has news; it never scrolls the whole chat list."""
    community.confirm("Demo Council", [{"name": EVENTS}])
    community.set_mode(EVENTS, "auto")

    async def haiku(system, text, *_, **__):
        return '{"summary": "", "items": []}'

    monkeypatch.setattr(orchestrator, "ask_once", haiku)

    class Link:
        connected, asked = True, []

        async def request(self, cmd, args=None, timeout=0, test=False):
            self.asked.append(cmd)
            if cmd == "read":  # nothing to sort, so no brain is asked
                return {"group": EVENTS, "messages": [], "after_found": True}
            if cmd == "me":
                return {"names": []}
            raise AssertionError(f"a real-time check never asks {cmd}")

    class Conv:
        whatsapp = Link()

    asyncio.run(whatsapp.check(Conv(), counts=[{"group": EVENTS, "unread": 1}]))
    assert "unread" not in Conv.whatsapp.asked and "read" in Conv.whatsapp.asked


def test_a_realtime_look_skipped_again_and_again_is_logged_once(monkeypatch, caplog):
    """F440 (315 lines while WhatsApp was closed): the same reason is logged once, and again after a look worked."""
    import logging

    from jarvis.whatsapp.channel import Unavailable
    caplog.set_level(logging.INFO, logger="jarvis")
    answers = [Unavailable("no page")] * 5 + [{"groups": []}] + [Unavailable("no page")] * 3

    class Link:
        async def request(self, cmd, args=None, timeout=0, open_if_needed=True):
            if not answers:
                raise asyncio.CancelledError  # the end of the test: the daemon's loop is cancelled like this
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

    class Conv:
        whatsapp = Link()

    monkeypatch.setattr(whatsapp_due, "REALTIME_EVERY_S", 0)
    monkeypatch.setattr(whatsapp_due, "realtime_due", lambda conv, settings: True)
    monkeypatch.setitem(whatsapp_due.SKIPPED, "why", "")
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(whatsapp_due.realtime_checks(Conv()))
    skipped = [r for r in caplog.records if "real-time WhatsApp look skipped" in r.getMessage()]
    assert len(skipped) == 2


# ---------- found in the logs of 2026-11-21 evening (F111, F112) ----------

TEAM_HEADS = "𝒁𝑪𝒔 × 𝑻𝒆𝒂𝒎 𝑯𝒆𝒂𝒅𝒔 • 𝟐𝟎𝟐𝟔–𝟐𝟕"


def test_a_group_name_said_as_one_word_is_still_found():
    """F111 (20:33: "open ZCx TeamHeads Group" -> "I couldn't find a group called …"): a word run together from two
    of the name's words counts as both, and one misheard word ("ZCx" for "ZCs") is allowed when only one group fits."""
    settings = {"groups": [{"name": TEAM_HEADS, "mode": "auto"}, {"name": "Design Team • 2026-27", "mode": "auto"},
                           {"name": "Technology Core Team • 2026-27", "mode": "auto"}]}
    for said in ("ZCx TeamHeads Group", "ZC TeamHeads group", "zcs team heads", "ZCs TeamHeads"):
        assert community.find_groups(settings, said) == [TEAM_HEADS], said
    assert len(community.find_groups(settings, "team")) == 3  # still asks when several fit


def test_a_group_is_found_by_its_initials():
    """F132 (11-23 01:22: "check the recent chats of PR Team group" found nothing): a short word that is the first
    letters of several of the name's words ("PR" = Press Relations) counts as those words. Initials that fit two
    groups are asked about, never guessed; a real word of the name is never read as initials."""
    pr, pe = "𝑷𝒓𝒆𝒔𝒔 𝑹𝒆𝒍𝒂𝒕𝒊𝒐𝒏𝒔 𝑪𝒐𝒓𝒆 𝑻𝒆𝒂𝒎 • 𝟐𝟎𝟐𝟔–𝟐𝟕", "𝑷𝒓𝒐𝒋𝒆𝒄𝒕𝒔 & 𝑬𝒗𝒆𝒏𝒕𝒔 • 𝟐𝟎𝟐𝟔–𝟐𝟕"
    settings = {"groups": [{"name": n, "mode": "auto"} for n in (
        pr, pe, "Creative Core Team • 2026-27", "Students' Community Core Team • 2026-27", "All Zonal Coordinators")]}
    for said in ("PR Team Group", "pr team", "PR core team"):
        assert community.find_groups(settings, said) == [pr], said
    assert community.find_groups(settings, "PE team") == [pe]
    assert community.find_groups(settings, "all ZC") == ["All Zonal Coordinators"]
    assert len(community.find_groups(settings, "CCT")) == 2  # Creative or Community Core Team: "which one?"


class LinkPage:
    """The extension answering "read" with today's messages of a group (oldest first)."""
    connected = True

    async def request(self, cmd, args=None, timeout=0, test=False):
        assert cmd == "read"
        return {"group": args["group"], "messages": [
            {"id": "1", "sender": "Karan", "time": "18:02", "text": "slides https://www.canva.com/design/OLD/edit",
             "links": ["https://www.canva.com/design/OLD/edit"]},
            {"id": "2", "sender": "Rekha", "time": "20:30", "text": "new deck: canva.link/abc", "from_me": False,
             "links": ["https://www.canva.com/design/NEW/view"]},
            {"id": "3", "sender": "", "from_me": True, "time": "20:31", "text": "ok"}]}


def test_the_links_shared_in_a_group_reach_claude_newest_first():
    """F112 (20:33: "open that Canva link in Chrome" -> "I have no way to get the link's address"): op links gives
    the group's links of today, newest first, as untrusted data; opening one is a browser action."""
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Tech Wing"}])
    conv = type("C", (), {"whatsapp": LinkPage()})()
    text, error = asyncio.run(whatsapp.links(conv, "events team"))
    assert not error and '<untrusted source="whatsapp">' in text
    assert text.index("canva.com/design/NEW") < text.index("canva.com/design/OLD")
    assert "Rekha (20:30)" in text and "browser tool" in text
    text, error = asyncio.run(whatsapp.links(conv, "no such group at all"))
    assert error and "NOT DONE" in text
