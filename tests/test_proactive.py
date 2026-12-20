"""The day watcher (v1.35, D183; D325): presence and counting, the work limit's ladder (the warning, the limit,
repeats only while work is in front, the offer, a snooze, no repeats after a restart), and what it tells the
proactive mind (you came back, your first time today, a failed action, your reactions). The window in front, the
pointer and the speaker are faked; no model is asked (the brain is off in tests)."""

import asyncio
import re
import time
from datetime import datetime

import pytest

from jarvis.actions import day, registry
from jarvis.actions.gate import Outcome
from jarvis.core import config
from jarvis.core.events import Bus
from jarvis.hands import hyprland
from jarvis.services import mind, proactive

WORK = day.Seen("work", "Chrome", "Work", ("0x1", "Council agenda"))
OTHER = day.Seen("other", "Code", "", ("0x2", "Code"))


class FakeConv:
    """What proactive needs of the conversation: the bus, a speaker, the gate's questions."""

    def __init__(self):
        self.bus, self.speech, self.said, self.asked, self.reported = Bus(), None, [], [], []
        self.pending: dict = {}  # the gate's open questions (the fake never keeps one open)
        self.gate = self
        self.events = self.bus.subscribe()

    async def may_speak_unprompted(self) -> str:
        return ""

    async def speak(self, text: str) -> None:
        self.said.append(text)

    def ask(self, actions, question, origin, reason=""):
        self.asked.append((actions[0].kind, question, origin))
        return Outcome("asked", question, "tok", actions[0].kind)

    async def report(self, outcome) -> None:
        self.reported.append(outcome.message)

    def published(self, name: str) -> list[dict]:
        found = []
        while not self.events.empty():
            event = self.events.get_nowait()
            if event["event"] == name:
                found.append(event)
        return found


@pytest.fixture
def watch(monkeypatch):
    """A fresh day, the pointer moving at every look (so you are at the PC), Work in front."""
    day.forget_loaded()
    front = {"seen": WORK, "x": 0}
    monkeypatch.setattr(day, "look", lambda: front["seen"])

    def pointer():
        front["x"] += 1
        return (front["x"], 0)
    monkeypatch.setattr(hyprland, "cursor_pos", pointer)
    monkeypatch.setattr(hyprland, "locked", lambda: False)
    mind.STATE.update(events=[], urgent=False)
    yield proactive.Watch(), front
    day.forget_loaded()


def look(conv, w, now):
    """One look of the watcher at time `now`."""
    asyncio.run(proactive.tick(conv, w, now))


def test_time_counts_only_while_you_are_at_the_pc(watch, monkeypatch):
    w, front = watch
    conv, now = FakeConv(), time.time()
    look(conv, w, now)
    assert day.today()["work"] == proactive.TICK_S and conv.published("day")[0]["work_s"] == 30
    monkeypatch.setattr(hyprland, "cursor_pos", lambda: (5, 5))  # nothing moves any more
    look(conv, w, now + 30)  # the pointer stopped here: still at the PC
    look(conv, w, now + 30 + proactive.AWAY_S + 1)  # five still minutes later: away, not counted
    assert day.today()["work"] == 60 and w.away_since is not None
    monkeypatch.setattr(hyprland, "locked", lambda: True)
    look(conv, w, now + 400)
    assert day.today()["work"] == 60


def test_the_screensaver_is_away_not_time_at_the_pc(watch):
    # F198: on the first live day 5.5 minutes of "screensaver" were counted as other time at the PC
    w, front = watch
    conv, now = FakeConv(), time.time()
    look(conv, w, now)
    front["seen"] = day.Seen("other", "screensaver", "", ("0xsaver", ""))
    look(conv, w, now + 30)
    assert day.today()["other"] == 0 and w.away_since is not None
    front["seen"] = WORK  # you're back: counted again
    look(conv, w, now + 60)
    assert day.today()["work"] == 60 and w.away_since is None


def test_the_ladder_warning_limit_repeats_while_work_is_in_front(watch):
    w, front = watch
    config.set_value("worktime.enabled", True)
    config.set_value("worktime.limit_minutes", 20)
    conv, now = FakeConv(), time.time()
    day.add("work", 270)
    look(conv, w, now)  # 300 s of 1200: fifteen minutes left
    assert "fifteen minutes" in conv.said[-1].lower() or "quarter of an hour" in conv.said[-1]
    day.add("work", 870)
    look(conv, w, now + 30)  # 1200 s: the limit
    assert "study" in conv.said[-1].lower() or "Study" in conv.said[-1]
    assert conv.published("worklimit")  # under the phone's bell too
    count = len(conv.said)
    look(conv, w, now + 60)
    assert len(conv.said) == count  # no repeat within ten minutes
    front["seen"] = OTHER
    look(conv, w, now + 700)
    assert len(conv.said) == count  # work isn't in front: no reminder
    front["seen"] = WORK
    look(conv, w, now + 730)
    assert len(conv.said) == count + 1  # back on work, ten minutes on: again


def test_no_repeat_of_the_limit_after_a_restart_and_a_snooze_gets_its_own(watch):
    w, front = watch
    config.set_value("worktime.enabled", True)
    config.set_value("worktime.limit_minutes", 20)
    conv, now = FakeConv(), time.time()
    day.add("work", 1200)
    look(conv, w, now)
    said = len(conv.said)
    day.forget_loaded()  # Jarvis restarts: today's file says the limit was already said
    look(conv, proactive.Watch(), now + 30)
    assert len(conv.said) == said
    registry.get("worktime.snooze").run({})  # twenty more minutes
    day.add("work", 1170)
    look(conv, w, now + 60)  # the new limit (40 min) is reached: said once more
    assert len(conv.said) == said + 1 and "study" in conv.said[-1].lower()


def test_the_offer_to_put_work_away_is_a_yes_or_no_question_once_a_day(watch):
    w, front = watch
    config.set_value("worktime.enabled", True)
    config.set_value("worktime.limit_minutes", 20)
    conv, now = FakeConv(), time.time()
    day.add("work", 1200)
    look(conv, w, now)  # the limit
    day.add("work", 1800)  # thirty minutes over
    look(conv, w, now + 30)
    assert conv.asked == [("worktime.put_away", "Shall I put your work tabs away for today?", "proactive")]
    look(conv, w, now + 60)
    assert len(conv.asked) == 1


def test_the_limit_is_off_unless_switched_on(watch):
    w, front = watch
    conv = FakeConv()
    day.add("work", 99999)
    look(conv, w, time.time())
    assert conv.said == []


# ---------- what the mind is told (D325) ----------

def at(hour: int, minute: int = 0) -> float:
    """Today at that time, as a timestamp."""
    return datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()


def test_coming_back_and_the_first_look_today_are_events_for_the_mind(watch, monkeypatch):
    w, front = watch
    config.set_value("routines.proactive", True)  # off, the mind drops what happened (it won't think about it)
    conv = FakeConv()
    look(conv, w, at(9))
    assert "the user's first time at the PC today" in mind.STATE["events"]
    monkeypatch.setattr(hyprland, "cursor_pos", lambda: (0, 0))  # nothing moves: away after five minutes
    look(conv, w, at(9, 1))
    look(conv, w, at(9, 40))
    assert w.away_since is not None and w.left == ("Chrome", "Work", "Council agenda")
    mind.STATE["events"] = []
    monkeypatch.setattr(hyprland, "cursor_pos", lambda: (9, 9))  # you're back
    look(conv, w, at(9, 41))
    assert [e for e in mind.STATE["events"] if e.startswith("the user came back after")]
    assert "the user's first time at the PC today" not in mind.STATE["events"]  # once a day


def test_no_first_look_before_five_in_the_morning(watch):
    w, front = watch
    config.set_value("routines.proactive", True)
    look(FakeConv(), w, at(3))
    assert "the user's first time at the PC today" not in mind.STATE["events"]


def test_a_failed_action_and_your_words_reach_the_mind(watch, monkeypatch):
    w, front = watch
    conv = FakeConv()
    heard: list = []

    async def run():
        events = conv.bus.subscribe()
        task = asyncio.create_task(proactive._listen(events, w))
        conv.bus.publish("action", kind="volume.set", status="failed", message="no sound card", origin="voice")
        conv.bus.publish("turn", origin="voice", text="what's the weather")
        await asyncio.sleep(0.05)
        task.cancel()

    monkeypatch.setattr(mind, "heard", lambda name, found: heard.append(name))
    asyncio.run(run())
    assert [e for e in mind.STATE["events"] if e.startswith("an action failed") and "no sound card" in e]
    assert heard == ["action", "turn"]


def test_a_lecture_playing_behind_a_call_counts_as_study_but_work_stays_work(watch, monkeypatch):
    # F201 (live 11-26): a lecture watched together with a friend over Meet; the call was in front, so "other"
    from jarvis.hands import media
    w, front = watch
    conv, now = FakeConv(), time.time()
    monkeypatch.setattr(media, "playing_track", lambda: ("WEB 2 fetch API", "WEB II"))
    config.set_value("worktime.study_words", ["lecture", "WEB II"])  # the channel, added by the owner
    front["seen"] = day.Seen("other", "Chrome", "Personal", ("0x3", "Meet - Study / Revision"))
    look(conv, w, now)
    assert day.today()["study"] == 30 and day.today()["other"] == 0
    front["seen"] = WORK  # the limit can't be dodged by a lecture playing next to work
    look(conv, w, now + 30)
    assert day.today()["work"] == 30
    monkeypatch.setattr(media, "playing_track", lambda: ("Some film trailer", "Movie Channel"))
    front["seen"] = OTHER
    look(conv, w, now + 60)
    assert day.today()["other"] == 30


def test_the_call_a_lecture_was_watched_in_stays_study_while_it_pauses(watch, monkeypatch):
    """F253 (owner, 11-30 16:00): sharing a lecture over Meet; the lecture paused or ended (the player said
    "Stopped"), and the call, named "Study / Revision", counted as other. It stays study while the call goes on."""
    from jarvis.hands import media
    w, front = watch
    conv, now = FakeConv(), time.time()
    meet = day.Seen("other", "Chrome", "Personal", ("0x3", "Meet - Study / Revision | Personal"))
    playing, call = {"track": ("WEB 2 Week-6 Continued", "WEB II")}, {"on": True}
    monkeypatch.setattr(media, "playing_track", lambda: playing["track"])
    monkeypatch.setattr(media, "mic_in_use", lambda: call["on"])
    config.set_value("worktime.study_words", ["lecture", "WEB II"])
    front["seen"] = meet
    look(conv, w, now)  # the lecture plays: study
    playing["track"] = ("", "")  # paused, ended, or a friend shares
    look(conv, w, now + 30)
    assert day.today()["study"] == 60 and day.today()["other"] == 0
    call["on"] = False  # the call is over: the same window is no longer study
    look(conv, w, now + 60)
    assert day.today()["other"] == 30
    call["on"] = True  # another window in a call, with no lecture seen behind it, is not study
    front["seen"] = day.Seen("other", "Chrome", "Personal", ("0x9", "Meet - Movie night | Personal"))
    look(conv, w, now + 90)
    assert day.today()["other"] == 60


def test_going_away_remembers_the_window_in_front(watch, monkeypatch):
    w, front = watch
    conv = FakeConv()
    monkeypatch.setattr(hyprland, "cursor_pos", lambda: (0, 0))  # nothing moves: away after five minutes
    look(conv, w, at(10))
    look(conv, w, at(10, 6))
    assert w.left == ("Chrome", "Work", "Council agenda")


def test_the_written_lines_say_plainly_what_and_what_to_do():
    """F293 (12-03 01:00): an idiom ("Tomorrow will thank you for some sleep") was not understood. The lines still
    written in code (the work limit you set, study mode's warnings) have no idioms."""
    from jarvis.services import study_push

    every = [line for table in (proactive.LINES, study_push.WARNINGS) for lines in table.values() for line in lines]
    for line in every:
        assert not re.search(r"it's gone|thank you|midnight oil|Bed would|stretch your legs|up by this hour|been at it|"
                             r"^\{app\}, sir\?|Tomorrow, then|A word about|is waiting|goes away", line, re.I), line
