"""Jarvis speaking up by itself (v1.35, D183): the watcher's presence and counting, the work limit's ladder (the
warning, the limit, repeats only while work is in front, the offer, a snooze, no repeats after a restart), and the
proactive kinds with their gap, cooldowns and "not now". The window in front, the pointer and the speaker are
faked; no model is asked (the brain is off in tests, so the written lines are used)."""

import asyncio
import re
import time
from datetime import datetime

import pytest

from jarvis.actions import day, inbox, registry, routines
from jarvis.actions.gate import Outcome
from jarvis.core import config
from jarvis.core.events import Bus
from jarvis.hands import hyprland
from jarvis.services import care, proactive, suggest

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
    monkeypatch.setattr(routines, "alerts", lambda state, now=None: [])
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


# ---------- the proactive kinds ----------

@pytest.fixture
def chatty(watch):
    """Proactive on (routines.proactive), the work limit off. No break is due unless a test says when you sat down
    (F202: the tests look at "today 09:00", and after midnight the real start time made that 9 hours at the PC)."""
    config.set_value("routines.proactive", True)
    config.set_value("routines.briefing_at", "first")  # D201: the default is 09:00; these tests are about the greeting
    watch[0].present_since = float("inf")
    return watch


def at(hour: int, minute: int = 0) -> float:
    """Today at that time, as a timestamp."""
    return datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()


def test_the_morning_greeting_once_a_day(chatty, monkeypatch):
    w, front = chatty
    monkeypatch.setattr(routines, "briefing", lambda: "Good morning. It's Thursday 26 November, 09:00.")
    conv = FakeConv()
    look(conv, w, at(9))
    assert conv.said == ["Good morning. It's Thursday 26 November, 09:00."]
    look(conv, w, at(9) + 3600)
    assert len(conv.said) == 1
    config.set_value("routines.briefing_at", "07:30")  # a fixed briefing time: the routines loop says it instead
    day.today()["said"].pop("greeting")
    look(conv, w, at(10))
    assert len(conv.said) == 1


def test_welcome_back_with_what_came_in(chatty, monkeypatch):
    """v1.35's welcome counts the messages itself when v1.36's `messages` kind is off."""
    w, front = chatty
    config.set_value("proactive.kinds", ["welcome"])
    day.mark("greeting")
    conv, now = FakeConv(), at(11)
    w.back = (now - 1800, 1800)  # back after half an hour away
    inbox.NOTES.extend([{"at": now - 600, "app": "WhatsApp", "who": "Asha"},
                        {"at": now - 300, "app": "Telegram", "who": "Ravi"}])
    try:
        look(conv, w, now)
    finally:
        inbox.NOTES.clear()
    assert "back" in conv.said[-1] and "2 messages came in on Telegram and WhatsApp" in conv.said[-1]


def test_the_welcome_back_says_what_was_held_while_you_were_away(chatty):
    """D198: what came up while you were away (held by the delivery router) is in the welcome, as one summary,
    together with the messages; it is not said a second time afterwards."""
    from jarvis.services import delivery
    w, front = chatty
    day.mark("greeting")
    conv, now = FakeConv(), at(11)
    # F229: held ten minutes before the test's own "now" (11:00 today), never the real clock: after midnight the
    # real time is more than proactive.hold_max_hours before 11:00, and the item was dropped as stale
    delivery.STATE["held"].append(delivery.Item("agents", "Codex finished in site.", brief="Codex finished in site",
                                                at=now - 600))
    w.back = (now - 1800, 1800)
    inbox.NOTES.append({"at": time.time(), "app": "WhatsApp", "who": "Asha"})
    try:
        asyncio.run(delivery.messages(conv, away=True))  # a look while you were away: the message is held
        for item in delivery.STATE["held"]:  # F229: on the test's clock too (it was held "at" the real time)
            item.at = now - 300
        look(conv, w, now)
    finally:
        inbox.NOTES.clear()
    assert conv.said[-1].endswith("While you were away: Codex finished in site, and a message came in on WhatsApp.")
    assert conv.said[-1].startswith(("Welcome back, sir.", "Ah, you're back, sir.", "Good to have you back, sir."))
    look(conv, w, now + 30)
    assert len(conv.said) == 1 and delivery.STATE["held"] == []


def test_a_break_after_ninety_minutes_and_the_gap_between_nudges(chatty):
    w, front = chatty
    day.mark("greeting")
    conv, now = FakeConv(), at(15)
    w.present_since = now - 91 * 60
    look(conv, w, now)
    assert "1 hour 31 minutes" in conv.said[-1]
    w.present_since = now - 200 * 60
    look(conv, w, now + 60)  # another one due, but within the 15-minute gap
    assert len(conv.said) == 1


def test_late_at_night_once(chatty):
    w, front = chatty
    day.mark("greeting")
    conv = FakeConv()
    look(conv, w, at(1, 30))
    assert "one" in conv.said[-1]
    look(conv, w, at(1, 30) + proactive.GAP_S + 60)
    assert len(conv.said) == 1


def test_three_failures_of_one_action_and_not_now(chatty):
    w, front = chatty
    day.mark("greeting")
    conv, now = FakeConv(), at(16)
    w.failures = [(now - 100, "worktime.reopen", ""), (now - 60, "worktime.reopen", ""),
                  (now - 20, "worktime.reopen", "")]
    look(conv, w, now)
    assert "3 times" in conv.said[-1] and "open the work tabs put away last time" in conv.said[-1].lower()
    assert registry.get("proactive.quiet").run({}).startswith("Very well, sir")
    assert day.quiet_today("failing")
    w.failures, w.present_since = [(now + 1000, "worktime.reopen", "")] * 3, now + 1000  # (no break due either)
    look(conv, w, now + proactive.GAP_S + 1000)
    assert len(conv.said) == 1  # quiet for the rest of the day


def test_system_warnings_are_the_system_kind(chatty, monkeypatch):
    w, front = chatty
    day.mark("greeting")
    monkeypatch.setattr(routines, "alerts", lambda state, now=None: ["The battery is at 9 percent, sir. "
                                                                     "Please plug in the charger."])
    conv = FakeConv()
    look(conv, w, at(12))
    assert conv.said == ["The battery is at 9 percent, sir. Please plug in the charger."]
    config.set_value("proactive.kinds", ["greeting"])
    look(conv, w, at(12) + 60)
    assert len(conv.said) == 1


def test_the_same_words_are_not_used_twice_within_six_hours():
    w, now = proactive.Watch(), time.time()
    lines = {proactive._line(w, "break", now, span="2 hours") for _ in range(len(proactive.LINES["break"]))}
    assert len(lines) == len(proactive.LINES["break"])


# ---------- habits (D186) ----------

def _past_days(firsts: list[dict]) -> None:
    """Day files for the days before today, newest first, each with its "first in front" hours."""
    import json
    from datetime import date, timedelta
    for back, first in enumerate(firsts, start=1):
        path = day._file((date.today() - timedelta(days=back)).isoformat())
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"first": first}))


def test_a_habit_is_the_same_hour_on_most_days():
    _past_days([{"web.whatsapp.com": 10, "Chrome:Work": 9}] * 4 + [{"web.whatsapp.com": 14}] + [{"code": 10}] * 3)
    assert proactive.habits(10) == ["web.whatsapp.com"]  # 4 of 5 days at 10; code only 3 days
    assert proactive.habits(9) == ["Chrome:Work"]
    _past_days([{"vlc": 21}, {"vlc": 22}, {"vlc": 21}, {"vlc": 23}, {"vlc": 21}, {"vlc": 22}, {"vlc": 21}, {"vlc": 20},
                {"vlc": 19}])
    assert "vlc" not in proactive.habits(21)  # 4 of 9 days: not half of the days it was used


def test_the_habit_nudge_once_a_day_and_only_when_not_open_yet(chatty):
    w, front = chatty
    config.set_value("proactive.kinds", ["habit"])
    _past_days([{"web.whatsapp.com": 10}] * 5)
    conv = FakeConv()
    look(conv, w, at(10, 5))  # Work's Chrome in front; WhatsApp not opened yet today
    assert len(conv.said) == 1 and "WhatsApp" in conv.said[0]
    w.last_nudge = 0  # past the gap between nudges
    look(conv, w, at(10, 40))
    assert len(conv.said) == 1  # once a day
    assert day.today()["first"]["Chrome:Work"] == 10  # what was in front is learnt as it goes


def test_no_habit_is_learnt_or_nudged_before_five(chatty):
    """F314 (12-02 to 12-04, 00:00-00:17): "you usually open Claude around this time" at midnight. Working past
    midnight taught hour 0; hours before 05:00 are now neither learnt nor nudged."""
    w, front = chatty
    config.set_value("proactive.kinds", ["habit"])
    _past_days([{"claude": 0, "web.whatsapp.com": 10}] * 5)
    assert proactive.habits(0) == [] and proactive.habits(10) == ["web.whatsapp.com"]
    _past_days([{"Chrome:Work": 0}] * 5)  # even a habit from old files at hour 0 is never said at night
    conv = FakeConv()
    look(conv, w, at(0, 5))
    assert conv.said == [] and "Chrome:Work" not in (day.today().get("first") or {})


def test_no_habit_nudge_for_an_app_already_open_today(chatty):
    w, front = chatty
    config.set_value("proactive.kinds", ["habit"])
    _past_days([{"web.whatsapp.com": 10}] * 5)
    day.first_seen("web.whatsapp.com", 8)
    look(FakeConv(), w, at(10, 5))
    conv = FakeConv()
    look(conv, w, at(10, 6))
    assert conv.said == []
    assert suggest.app_words("Chrome:Study") == "your Study profile" and suggest.app_words("code") == "VS Code"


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


# ---------- D198 part 11: pick up where you left off ----------

def test_the_welcome_back_says_what_you_were_on(chatty):
    w, front = chatty
    day.mark("greeting")
    conv, now = FakeConv(), at(11)
    w.back, w.left = (now - 1800, 1800), ("Chrome", "Study", "DBMS Quiz 3 | Study - Google Chrome")
    look(conv, w, now)
    assert conv.said[-1].endswith("You were on DBMS Quiz 3 in your Study profile.")
    assert w.left == ()  # said once


@pytest.mark.parametrize("left, said", [
    (("Chrome", "Personal", "Inbox (12) - me@gmail.com - Gmail - Google Chrome"), "You were on Chrome."),
    (("web.whatsapp.com", "", "Asha"), "You were on WhatsApp."),
    (("code", "", "proactive.py - Jarvis - Visual Studio Code"),
     "You were on proactive.py - Jarvis - Visual Studio Code."),
    (("screensaver", "", ""), ""),
])
def test_a_private_title_is_never_said(left, said):
    assert proactive.left_on(left) == said


def test_going_away_remembers_the_window_in_front(watch, monkeypatch):
    w, front = watch
    conv = FakeConv()
    monkeypatch.setattr(hyprland, "cursor_pos", lambda: (0, 0))  # nothing moves: away after five minutes
    look(conv, w, at(10))
    look(conv, w, at(10, 6))
    assert w.left == ("Chrome", "Work", "Council agenda")


# ---------- D198 part 12: failure with a fix ----------

def test_a_known_cause_is_said_instead_of_three_times(chatty):
    w, front = chatty
    day.mark("greeting")
    conv, now = FakeConv(), at(16)
    message = "That didn't work: I can't control Chrome (Study): Open Browser Use isn't installed there"
    w.failures = [(now - n, "browser.open", message) for n in (100, 60, 20)]
    look(conv, w, now)
    assert conv.said[-1].startswith("That keeps failing because Chrome's control extension")


def test_a_known_cause_with_a_fix_is_offered_yes_or_no(chatty):
    w, front = chatty
    day.mark("greeting")
    conv, now = FakeConv(), at(16)
    w.failures = [(now - n, "whatsapp.send", "WhatsApp isn't open, so I didn't look there.") for n in (90, 50, 10)]
    look(conv, w, now)
    assert conv.asked == [("app.open", "That keeps failing because WhatsApp isn't open, sir. Shall I open it?",
                           "proactive")]
    assert conv.said == [] and w.fix == ()


def test_an_unknown_failure_keeps_the_v135_line():
    assert care.known_cause("the page didn't load") is None


def test_jarviss_own_lines_say_plainly_what_and_what_to_do():
    """F293 (12-03 01:00): "Sir, it's gone one. Tomorrow will thank you for some sleep." was not understood. The line
    names the time in full and what to do; no idioms in any of the watchers' lines."""
    from jarvis.services import care, study_push

    for line in proactive.LINES["late"]:
        said = line.format(clock="one")
        assert "past one in the morning" in said and "sleep" in said, said
    every = [line for table in (proactive.LINES, study_push.LINES, study_push.WARNINGS) for lines in table.values()
             for line in lines] + care.LINES + care.MEAL_LINES + care.EYES_LINES
    for line in every:
        assert not re.search(r"it's gone|thank you|midnight oil|Bed would|stretch your legs|up by this hour|been at it|"
                             r"^\{app\}, sir\?|Tomorrow, then|A word about|is waiting|goes away", line, re.I), line
