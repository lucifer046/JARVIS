"""v1.36 parts 9-11 (D198): the day ahead. Part 9: the deadline radar (the evening before for deadlines with no
reminder of their own, three days before an exam). The memories are the test's own (a temporary JARVIS_HOME); the
conversation is a fake; nothing is spoken aloud. Part 10, the calendar reminders, is in tests/test_calendar.py
(v1.41)."""

import asyncio
from datetime import datetime

import pytest

from jarvis.actions import day, memory, study
from jarvis.core import config
from jarvis.hands import timers
from jarvis.services import day_ahead
from tests.test_delivery import Conv


@pytest.fixture
def radar():
    """The proactive Jarvis on, a fresh day file; today at 19:00 as "now"."""
    config.set_value("routines.proactive", True)
    day.forget_loaded()
    yield datetime.now().replace(hour=19, minute=0, second=0, microsecond=0).timestamp()
    day.forget_loaded()


def look(conv, now):
    asyncio.run(day_ahead.deadline_check(conv, False, now))


def test_due_tomorrow_without_a_reminder_is_said_the_evening_before_once(radar):
    memory.save("networks assignment due tomorrow")
    conv = Conv()
    look(conv, radar - 3 * 3600)  # 16:00: not evening yet
    assert conv.said == []
    look(conv, radar)
    assert conv.said == ["Due tomorrow, sir: Networks assignment due tomorrow."]
    look(conv, radar + 600)
    assert len(conv.said) == 1


def test_a_study_deadline_with_its_own_reminder_is_left_to_it(radar, monkeypatch):
    memory.save("DBMS project due tomorrow")
    reminder = type("Timer", (), {"text": study.REMINDER + "DBMS project due tomorrow"})()
    monkeypatch.setattr(timers, "pending", lambda: [reminder])
    conv = Conv()
    look(conv, radar)
    assert conv.said == []


def test_an_exam_three_days_ahead_is_said_once_and_other_things_are_not(radar):
    memory.save("DBMS exam in 3 days")
    memory.save("dentist in 3 days")
    conv = Conv()
    look(conv, radar - 8 * 3600)  # any time of day
    assert conv.said == ["In three days, sir: DBMS exam in 3 days."]
    look(conv, radar)
    assert len(conv.said) == 1


def test_the_radar_is_off_with_its_kind(radar):
    config.set_value("proactive.kinds", ["welcome"])
    memory.save("networks quiz in 3 days")
    conv = Conv()
    asyncio.run(day_ahead.check(conv, False))
    assert conv.said == []
