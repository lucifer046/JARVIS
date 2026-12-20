"""v1.36 parts 13-16 (D198; D325): the facts the proactive mind uses to look after you, and the note before you
leave. The rests kept in the day files, a night worked out from them, the week's average, the usual meal times, and
"Before you go" (the gate's hook, exact; a lock you made noticed for the mind). When to mention sleep or a meal is
the mind's (tests/test_mind.py). Day files are written to the test's own JARVIS_HOME or given as dicts; nothing is
spoken for real."""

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


def check(conv, now, away=False):
    asyncio.run(care.check(conv, away, now))


# ---------- part 14: meals ----------

def lunches(days: int, hour: int = 13, minute: int = 0, length_min: int = 40) -> list[dict]:
    """Past day files, newest first, each with one break of `length_min` minutes at that time."""
    return [{"rests": [[at(back, hour, minute), at(back, hour, minute) + length_min * 60]]}
            for back in range(1, days + 1)]


def test_the_usual_meal_times_are_learned_from_the_breaks():
    days = lunches(4, 13) + lunches(2, 12, 30) + [{"rests": [[at(1, 20), at(1, 20, 45)]]}] * 6
    assert care.meal_times(days) == [13 * 60, 20 * 60]  # the median lunch; dinner on six days
    assert care.meal_times(lunches(4)) == []  # four days aren't a habit yet
    # a night (2 hours or more) and a too-short pause are not meals
    assert care.meal_times(lunches(7, 13, length_min=150) + lunches(7, 13, length_min=10)) == []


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
    config.set_value("routines.proactive", False)
    assert care.leaving_note("session.lock", {}, []) == ""


def lock_conv():
    from types import SimpleNamespace
    conv = Conv()
    conv.gate = SimpleNamespace(pending={})
    return conv


def test_a_lock_made_by_key_is_noticed_for_the_mind_at_the_next_look(leaving, monkeypatch):
    from jarvis.hands import hyprland
    from jarvis.services import delivery
    monkeypatch.setattr(hyprland, "locked", lambda: True)
    delivery.NOTICES.clear()
    conv = lock_conv()
    check(conv, at(0, 10))  # here
    check(conv, at(0, 10) + 30, away=True)  # locked at the next look
    found = delivery.take_notices()
    assert [(n["text"], n["urgent"], n["phone"]) for n in found] == [
        ("Before you go, sir: Codex in Jarvis is still working.", True, "Jarvis has an alert")]
    check(conv, at(0, 10) + 60, away=True)
    assert delivery.take_notices() == [] and conv.said == []  # once per leaving; nothing said here


def test_a_lock_jarvis_made_or_an_idle_away_says_nothing_at_the_next_look(leaving, monkeypatch):
    from jarvis.hands import hyprland
    gate, _ = leaving
    from jarvis.services import delivery
    conv = lock_conv()
    delivery.NOTICES.clear()
    monkeypatch.setattr(hyprland, "locked", lambda: True)
    check(conv, time.time())
    submit(gate, "session.lock", {})  # Jarvis locked it and said the note then
    check(conv, time.time() + 30, away=True)
    monkeypatch.setattr(hyprland, "locked", lambda: False)  # five still minutes: away, but not locked
    care.CARE["noted_at"] = 0.0
    check(conv, time.time() + 60)
    check(conv, time.time() + 90, away=True)
    assert conv.said == [] and delivery.take_notices() == []
