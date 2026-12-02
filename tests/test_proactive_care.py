"""v1.36 parts 13-16 (D198): Jarvis looking after you. Part 13: the rests kept in the day files, a night worked out
from them, the week's average and when it is said. Day files are written to the test's own JARVIS_HOME or given as
dicts; the conversation is a fake; nothing is spoken for real."""

import asyncio
import json
import time
from datetime import date, datetime, timedelta

import pytest

from jarvis.actions import day
from jarvis.core import config
from jarvis.services import care
from tests.test_delivery import Conv


def at(days_back: int, hour: int, minute: int = 0) -> float:
    """That many days before today, at that time, as a timestamp."""
    moment = datetime.combine(date.today() - timedelta(days=days_back), datetime.min.time())
    return moment.replace(hour=hour, minute=minute).timestamp()


def night(days_back: int, slept_at: tuple, woke_at: tuple) -> dict:
    """A day file whose night began the evening before (or after midnight) and ended that morning."""
    start_back = days_back + 1 if slept_at[0] >= 12 else days_back
    return {"date": (date.today() - timedelta(days=days_back)).isoformat(),
            "rests": [[at(start_back, *slept_at), at(days_back, *woke_at)]]}


# ---------- one night ----------

def test_a_night_is_the_pause_from_the_evening_to_the_morning():
    assert care.night_of(night(1, (23, 30), (7, 0))) == 7.5
    assert care.night_of(night(1, (1, 0), (6, 30))) == 5.5  # to bed after midnight


def test_the_longest_night_like_pause_counts_and_an_evening_out_does_not():
    found = night(1, (0, 30), (8, 30))
    found["rests"].append([at(1, 19), at(1, 22)])  # out for the evening: ended at night, not in the morning
    assert care.night_of(found) == 8.0
    evening_only = {"date": "x", "rests": [[at(1, 19), at(1, 22)]]}
    assert care.night_of(evening_only) is None


def test_a_day_away_is_not_a_night():
    assert care.night_of({"rests": [[at(2, 20), at(1, 15)]]}) is None  # 19 hours: the PC was simply off
    assert care.night_of({"rests": [[at(1, 9), at(1, 13)]]}) is None  # a morning away began in the day


def test_up_through_the_small_hours_without_a_rest_is_an_all_nighter():
    assert care.night_of({"active_from": at(1, 0, 5)}) == 0.0
    # the rests kept only from the afternoon on (Jarvis started then): the night can't be told
    assert care.night_of({"first": {"foot": 0}, "active_from": at(1, 14)}) is None
    assert care.night_of({"first": {"foot": 2}}) is None  # a day file from before the rests were kept
    assert care.night_of({}) is None


# ---------- the week ----------

def test_a_week_of_nights_gives_the_average_and_the_best():
    files = [night(0, (1, 0), (6, 0)), night(1, (0, 0), (5, 0)), night(2, (23, 0), (7, 0)),
             night(3, (1, 30), (6, 30)), night(4, (2, 0), (7, 0)), {},
             {"active_from": at(5, 0, 1), "date": "2026-01-01"}]  # up all night
    average, best = care.sleep_week(files)
    assert average == pytest.approx((5 + 5 + 8 + 5 + 5 + 0) / 6)  # the empty day is left out, the all-nighter is 0
    # the best night ended two days ago, so it began the evening before that
    assert best == (date.today() - timedelta(days=3)).strftime("%A")


def test_fewer_than_three_known_nights_say_nothing():
    assert care.sleep_week([night(0, (1, 0), (6, 0)), night(1, (0, 0), (5, 0)), {}, {}]) is None
    assert care.sleep_week([]) is None


@pytest.mark.parametrize("hours, words", [(5.4, "five and a half hours"), (6.1, "six hours"), (0.9, "one hour"),
                                          (1.5, "one and a half hours"), (0.3, "half an hour"), (0.1, "no sleep")])
def test_hours_are_said_to_the_nearest_half(hours, words):
    assert care.hours_words(hours) == words


# ---------- the rests, kept in the day file ----------

def test_a_long_pause_at_the_pc_is_kept_as_a_rest():
    day.forget_loaded()
    now = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0).timestamp()
    day.active(now, care.REST_S)
    day.active(now + 1800, care.REST_S)  # half an hour later: not a rest
    day.active(now + 1800 + 3 * 3600, care.REST_S)
    assert day.today()["rests"] == [[round(now + 1800), round(now + 1800 + 3 * 3600)]]
    assert day.today()["last_at"] == round(now + 1800 + 3 * 3600) and day.today()["active_from"] == round(now)


def test_the_night_with_the_pc_off_counts_from_yesterdays_last_time():
    day.forget_loaded()
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    path = day._file(yesterday)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"date": yesterday, "last_at": at(1, 23, 40)}))
    day.active(at(0, 7, 10), care.REST_S)
    assert day.today()["rests"] == [[round(at(1, 23, 40)), round(at(0, 7, 10))]]
    assert care.night_of(day.today()) == 7.5


# ---------- when it is said ----------

@pytest.fixture
def week(monkeypatch):
    """Proactive on (the greeting and sleep kinds only: F229, on a Sunday evening the weekly review would speak too),
    the greeting said two minutes before 09:00 today, and a short-sleep week in the day files."""
    config.set_value("routines.proactive", True)
    config.set_value("proactive.kinds", ["greeting", "sleep"])
    config.set_value("routines.briefing_at", "first")  # the greeting comes first (D201: 09:00 would replace it)
    day.forget_loaded()
    day.mark("greeting", at(0, 8, 58))
    day.today()["rests"] = night(0, (1, 0), (6, 30))["rests"]
    past = [night(1, (1, 0), (6, 0)), night(2, (0, 0), (5, 0)), night(3, (23, 0), (7, 30))]
    monkeypatch.setattr(day, "past", lambda days: past[:days] + [{}] * max(0, days - len(past)))
    return past


def check(conv, now, away=False):
    asyncio.run(care.check(conv, away, now))


def test_a_short_week_is_said_once_after_the_greeting(week):
    conv = Conv()
    check(conv, at(0, 9))
    assert len(conv.said) == 1 and "six hours" in conv.said[0]  # (5.5 + 5 + 5 + 8.5) / 4 = 6
    best = (date.today() - timedelta(days=4)).strftime("%A")
    assert best in conv.said[0]
    check(conv, at(0, 9, 30))
    assert len(conv.said) == 1  # once a week


def test_a_good_week_says_nothing(week):
    config.set_value("proactive.sleep_hours", 5)
    conv = Conv()
    check(conv, at(0, 9))
    assert conv.said == [] and day.said("sleep")  # looked at, so not worked out again this week


def test_not_before_the_greeting_nor_in_the_evening(week):
    conv = Conv()
    day.today()["said"].pop("greeting")
    check(conv, at(0, 9))  # the greeting hasn't been said yet: it goes first
    day.mark("greeting", at(0, 9) - 30)
    check(conv, at(0, 9))  # half a minute after it: too soon
    check(conv, at(0, 19))  # evening
    assert conv.said == [] and not day.said("sleep")


def test_once_a_week_from_monday_on(monkeypatch):
    monkeypatch.setattr(day, "past", lambda days: [{}, {"said": {"sleep": 1.0}}][:days])
    assert care._said_this_week(date(2026, 11, 25))  # a Wednesday: said on Monday
    assert not care._said_this_week(date(2026, 11, 23))  # Monday: a new week


def test_switched_off_or_away_says_nothing(week):
    conv = Conv()
    check(conv, at(0, 9), away=True)
    config.set_value("proactive.kinds", ["greeting"])
    check(conv, at(0, 9))
    assert conv.said == []


# ---------- part 14: meals and eyes ----------

def lunches(days: int, hour: int = 13, minute: int = 0, length_min: int = 40) -> list[dict]:
    """Past day files, newest first, each with one break of `length_min` minutes at that time."""
    return [{"rests": [[at(back, hour, minute), at(back, hour, minute) + length_min * 60]]}
            for back in range(1, days + 1)]


def here(conv, now, away=False):
    """One look, with you at the PC right up to it (the watcher looks every 30 s; a test jumps minutes ahead,
    which day.active would otherwise keep as a break)."""
    if not away:
        day.today()["last_at"] = now - 30
    check(conv, now, away)


@pytest.fixture
def meals(monkeypatch):
    """Proactive on with the care kind; the usual lunch at 13:00 learned from a week; at the PC since 10:00."""
    config.set_value("routines.proactive", True)
    day.forget_loaded()
    care.CARE.update(eyes_from=0.0, meals=(None, []))
    config.set_value("proactive.meal_hours", [])  # learned, not D201's written default
    monkeypatch.setattr(day, "past", lambda days: lunches(7)[:days])
    day.today().update(active_from=at(0, 10), rests=[])
    yield
    care.CARE.update(eyes_from=0.0, meals=(None, []))


def test_the_usual_meal_times_are_learned_from_the_breaks():
    config.set_value("proactive.meal_hours", [])  # blank = learned (D201's default writes 13:30 and 20:30)
    days = lunches(4, 13) + lunches(2, 12, 30) + [{"rests": [[at(1, 20), at(1, 20, 45)]]}] * 6
    assert care.meal_times(days) == [13 * 60, 20 * 60]  # the median lunch; dinner on six days
    assert care.meal_times(lunches(4)) == []  # four days aren't a habit yet
    # a night (2 hours or more) and a too-short pause are not meals
    assert care.meal_times(lunches(7, 13, length_min=150) + lunches(7, 13, length_min=10)) == []


def test_written_meal_times_replace_the_learned_ones():
    config.set_value("proactive.meal_hours", ["20:30", "13:15", "noon"])
    assert care.meal_times(lunches(7)) == [13 * 60 + 15, 20 * 60 + 30]  # "noon" isn't HH:MM: left out


@pytest.mark.parametrize("clock, words", [((13, 10), "one"), ((10, 40), "half past ten"), ((0, 5), "twelve"),
                                          ((11, 50), "twelve")])
def test_times_are_said_to_the_nearest_half_hour(clock, words):
    assert care.clock_words(at(0, *clock)) == words


def test_a_missed_lunch_is_said_once(meals):
    conv = Conv()
    here(conv, at(0, 13, 10))
    assert conv.said == []  # not yet half an hour past
    here(conv, at(0, 13, 35))
    assert len(conv.said) == 1 and "since ten" in conv.said[0] and "unch" in conv.said[0]
    here(conv, at(0, 14))
    assert len(conv.said) == 1  # once a meal a day


def test_a_lunch_taken_says_nothing(meals):
    day.today()["rests"] = [[at(0, 12, 0), at(0, 12, 40)]]  # an early lunch: ended within 90 minutes of 13:00
    conv = Conv()
    here(conv, at(0, 13, 35))
    assert conv.said == []


def test_too_late_or_just_arrived_says_nothing(meals):
    conv = Conv()
    here(conv, at(0, 16, 30))  # three and a half hours past: too late to bring it up
    day.today()["active_from"] = at(0, 12, 45)  # here only since a quarter to one: you came from somewhere
    here(conv, at(0, 13, 35))
    assert conv.said == []


def test_the_eye_reminder_is_off_by_default_and_counts_from_the_last_away(meals):
    conv = Conv()
    here(conv, at(0, 9))
    here(conv, at(0, 9) + 3600)
    assert conv.said == []  # eyes_minutes 0 = off
    config.set_value("proactive.eyes_minutes", 20)
    here(conv, at(0, 9) + 3600 + 10 * 60, away=True)  # stepped away: the count starts again
    here(conv, at(0, 9) + 3600 + 25 * 60)
    assert conv.said == []
    here(conv, at(0, 9) + 3600 + 31 * 60)
    assert len(conv.said) == 1 and "twenty seconds" in conv.said[0].lower()


# ---------- part 15: the weekly review ----------

H = 3600


def due(text: str, days: int) -> dict:
    """A dated memory due that many days from now (as study.upcoming gives it)."""
    return {"text": text, "valid_until": at(-days, 12)}


def test_two_weeks_compared():
    this = [{"work": 3 * H, "study": 2 * H}] * 7  # 21 h of work, 14 of study
    last = [{"work": 2 * H, "study": 1 * H}] * 6 + [{}]  # 12 h of study
    line, facts, page = care.review(this, last, 4, [due("DBMS exam", 3)])
    weekday = datetime.fromtimestamp(at(-3, 12)).strftime("%A")
    assert line == (f"This week, sir: 21 hours of work and fourteen of study, eight more of study than last week. "
                    f"Four coding tasks done. Next week: DBMS exam on {weekday}.")
    assert "Last week: twelve hours of work, six hours of study." in facts
    assert "- Work: 21 h (last week 12 h)" in page and "  - DBMS exam on " + weekday in page


def test_a_first_week_and_a_quiet_one():
    line, facts, page = care.review([{"work": 1800, "study": 1 * H}], [{}] * 7, 0, [])
    assert line == "This week, sir: under an hour of work and one hour of study."  # no last week to compare with
    assert "Last week" not in facts and "Nothing due next week" in page
    # your own words already say when: said as they are
    assert care._due_words({"text": "physics lab report on Friday", "valid_until": at(-2, 12)}) == \
        "physics lab report on Friday"


@pytest.fixture
def sunday(monkeypatch):
    """Proactive on; the week's day files, two answered prompts of three, one deadline; no real agents.json."""
    config.set_value("routines.proactive", True)
    day.forget_loaded()
    day.today().update(work=2 * H, study=H)
    monkeypatch.setattr(day, "past", lambda days: ([{"work": 2 * H, "study": H}] * 6 + [{"study": H}] * 7)[:days])
    from jarvis.actions import agent_jobs, study
    monkeypatch.setattr(agent_jobs, "prompts_since", lambda stamp: [{"answer": "done"}, {"answer": "ok"}, {}])
    monkeypatch.setattr(study, "upcoming", lambda days: [due("DBMS exam", 3)])
    return datetime.now().replace(hour=18, minute=5, second=0, microsecond=0)


def on_sunday(moment: datetime) -> float:
    """The same time on the coming (or this) Sunday."""
    return (moment + timedelta(days=(6 - moment.weekday()) % 7)).timestamp()


def test_the_review_is_said_once_on_sunday_evening(sunday):
    conv = Conv()
    asyncio.run(care.review_check(conv, False, on_sunday(sunday) - 6 * 3600))  # Sunday at noon: not yet
    asyncio.run(care.review_check(conv, False, on_sunday(sunday) - 86400))  # Saturday evening: no
    assert conv.said == []
    asyncio.run(care.review_check(conv, False, on_sunday(sunday)))
    asyncio.run(care.review_check(conv, False, on_sunday(sunday) + 600))
    assert len(conv.said) == 1 and conv.said[0].startswith("This week, sir: fourteen hours of work and seven of study.")
    assert "Two coding tasks done." in conv.said[0]
    assert conv.published("answer")[0]["text"].startswith("Your week:")


def test_the_review_is_worded_by_haiku_when_the_brain_is_on(sunday, monkeypatch):
    from jarvis.brain import orchestrator
    config.set_value("brain.enabled", True)
    asked = []

    async def haiku(system, facts):
        asked.append(facts)
        return "A full week, sir: fourteen hours of work, seven of study. Two coding tasks done, DBMS exam ahead."

    monkeypatch.setattr(orchestrator, "ask_once", haiku)
    conv = Conv()
    asyncio.run(care.review_check(conv, False, on_sunday(sunday)))
    assert conv.said == ["A full week, sir: fourteen hours of work, seven of study. Two coding tasks done, DBMS exam "
                         "ahead."]
    assert "Coding tasks done: 2." in asked[0] and "Last week: under an hour of work, seven hours of study." in asked[0]


def test_an_odd_haiku_reply_gives_the_written_line(sunday, monkeypatch):
    from jarvis.brain import orchestrator
    config.set_value("brain.enabled", True)

    async def haiku(system, facts):
        return "- work: 14 h\n- study: 7 h"

    monkeypatch.setattr(orchestrator, "ask_once", haiku)
    conv = Conv()
    asyncio.run(care.review_check(conv, False, on_sunday(sunday)))
    assert conv.said[0].startswith("This week, sir:")


# ---------- part 16: before you leave ----------

@pytest.fixture
def leaving(monkeypatch):
    """Proactive on; Codex working in Jarvis, a reminder at 23:30 today; a gate with part 16's hook."""
    from types import SimpleNamespace

    from jarvis.actions import agents
    from jarvis.actions.gate import Gate
    from jarvis.hands import system, timers
    from jarvis.hands.coding_agents import Agent
    config.set_value("routines.proactive", True)
    state = {"agents": [Agent("", "codex", "working", "/home/me/Documents/Jarvis", pid=7)]}
    monkeypatch.setattr(agents, "live", lambda: list(state["agents"]))
    late = datetime.now().replace(hour=23, minute=30, second=0, microsecond=0).timestamp()
    monkeypatch.setattr(timers, "pending", lambda: [SimpleNamespace(due=late, text="drink water")])
    monkeypatch.setattr(system, "power", lambda op: "Locking." if op == "lock" else f"{op} done")
    care.CARE.update(here=False, noted_at=0.0)
    gate = Gate()
    gate.before_leaving = care.leaving_note
    return gate, state


def submit(gate, kind, args):
    from jarvis.actions.registry import Action
    return asyncio.run(gate.submit(Action(kind, args, "voice")))


def test_the_note_comes_before_the_shutdown_question(leaving):
    gate, _ = leaving
    outcome = submit(gate, "power.action", {"op": "shutdown"})
    assert outcome.status == "asked"
    assert outcome.message == ("Before you go, sir: Codex in Jarvis is still working and a reminder is due at 23:30. "
                               "Shut down the computer?")


def test_at_free_a_shutdown_with_something_on_asks_instead_of_counting_down(leaving):
    gate, _ = leaving
    config.set_value("safety.level", "free")
    counted = []

    async def countdown(words, quiet=False, shown=False):
        counted.append(words)
        return True

    gate.countdown = countdown
    outcome = submit(gate, "power.action", {"op": "shutdown"})
    assert outcome.status == "asked" and counted == []  # you can say no


def test_a_lock_says_the_note_as_it_locks_without_the_reminder(leaving):
    gate, _ = leaving
    outcome = submit(gate, "session.lock", {})
    assert outcome.status == "done"
    assert outcome.message == "Before you go, sir: Codex in Jarvis is still working. Locking."  # reminders still ring


def test_nothing_going_on_or_switched_off_adds_no_words(leaving, monkeypatch):
    from jarvis.hands import timers
    gate, state = leaving
    state["agents"] = []
    monkeypatch.setattr(timers, "pending", lambda: [])
    assert submit(gate, "power.action", {"op": "shutdown"}).message == "Shut down the computer?"
    from jarvis.hands.coding_agents import Agent
    state["agents"] = [Agent("", "claude", "blocked", "/home/me/Documents/Jarvis", pid=8)]
    assert care.leaving_note("session.lock", {}, ["whatsapp.send"]) == (
        "Before you go, sir: Claude Code in Jarvis is waiting for your answer and a WhatsApp message is still "
        "waiting for your yes.")
    state["agents"] *= 2  # two sessions in one folder: one phrase
    assert care.leaving_facts("session.lock", {}, []) == ["two Claude Code sessions in Jarvis are waiting for your "
                                                          "answer"]
    config.set_value("proactive.kinds", ["greeting"])
    assert care.leaving_note("session.lock", {}, []) == ""


def lock_conv():
    from types import SimpleNamespace
    conv = Conv()
    conv.gate = SimpleNamespace(pending={})
    return conv


def test_a_lock_made_by_key_is_noted_at_the_next_look(leaving, monkeypatch):
    from jarvis.hands import hyprland
    monkeypatch.setattr(hyprland, "locked", lambda: True)
    conv = lock_conv()
    check(conv, at(0, 10))  # here
    check(conv, at(0, 10) + 30, away=True)  # locked at the next look
    assert conv.said == ["Before you go, sir: Codex in Jarvis is still working."]
    assert [e["title"] for e in conv.published("nudge_phone")] == ["Jarvis has an alert"]
    check(conv, at(0, 10) + 60, away=True)
    assert len(conv.said) == 1  # once per leaving


def test_a_lock_jarvis_made_or_an_idle_away_says_nothing_at_the_next_look(leaving, monkeypatch):
    from jarvis.hands import hyprland
    gate, _ = leaving
    conv = lock_conv()
    day.mark("review")  # F238: this test runs on the real clock; on a Sunday evening the weekly review would speak
    monkeypatch.setattr(hyprland, "locked", lambda: True)
    check(conv, time.time())
    submit(gate, "session.lock", {})  # Jarvis locked it and said the note then
    check(conv, time.time() + 30, away=True)
    monkeypatch.setattr(hyprland, "locked", lambda: False)  # five still minutes: away, but not locked
    care.CARE["noted_at"] = 0.0
    check(conv, time.time() + 60)
    check(conv, time.time() + 90, away=True)
    assert conv.said == []
