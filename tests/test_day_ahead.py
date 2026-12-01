"""v1.36 parts 9-11 (D198): the day ahead. Part 9: the deadline radar (the evening before for deadlines with no
reminder of their own, three days before an exam). The memories are the test's own (a temporary JARVIS_HOME); the
conversation is a fake; nothing is spoken aloud."""

import asyncio
from datetime import datetime

import pytest

from jarvis.actions import day, memory, study
from jarvis.core import config
from jarvis.hands import timers
from jarvis.services import day_ahead
from tests.test_delivery import Conv

REAL_FETCH = day_ahead._fetch  # the real one, before a test replaces it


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


# ---------- part 10: lecture and meeting prep (the calendar) ----------

ICS = """BEGIN:VCALENDAR\r
BEGIN:VEVENT\r
UID:lec1\r
SUMMARY:DBMS lecture\r
DTSTART;TZID=Asia/Kolkata:20261102T100000\r
RRULE:FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20261231T000000Z\r
DESCRIPTION:Join here: https://meet.google.com/abc-defg-hij\\nBring the n\r
 otes.\r
EXDATE;TZID=Asia/Kolkata:20261104T100000\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:lec1\r
RECURRENCE-ID;TZID=Asia/Kolkata:20261109T100000\r
SUMMARY:DBMS lecture (moved)\r
DTSTART;TZID=Asia/Kolkata:20261109T150000\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:m1\r
SUMMARY:Team meeting\r
DTSTART:20261103T043000Z\r
STATUS:CONFIRMED\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:gone\r
SUMMARY:Cancelled thing\r
DTSTART:20261103T050000Z\r
STATUS:CANCELLED\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:holiday\r
SUMMARY:Holiday\r
DTSTART;VALUE=DATE:20261103\r
END:VEVENT\r
END:VCALENDAR\r
"""


def ist(day: int, hour: int, minute: int = 0) -> float:
    from zoneinfo import ZoneInfo
    return datetime(2026, 11, day, hour, minute, tzinfo=ZoneInfo("Asia/Kolkata")).timestamp()


def test_the_calendar_reader_repeats_skips_moves_and_cancels():
    found = day_ahead.occurrences(ICS, ist(2, 0), ist(10, 23))
    assert [(e.title, e.start) for e in found] == [
        ("DBMS lecture", ist(2, 10)), ("Team meeting", ist(3, 10)),  # 04:30 UTC = 10:00 in India
        ("DBMS lecture (moved)", ist(9, 15))]  # Wed 4 skipped (EXDATE); Mon 9 moved to 15:00; no Wed 11 in the window
    assert found[0].link == "https://meet.google.com/abc-defg-hij" and found[1].link == ""


def test_five_minutes_before_a_lecture_its_link_is_offered_in_the_study_profile(monkeypatch):
    from jarvis.actions.gate import Outcome
    config.set_value("routines.proactive", True)
    monkeypatch.setenv("CALENDAR_ICS", "https://calendar.google.com/calendar/ical/x/private-y/basic.ics")
    monkeypatch.setattr(day_ahead, "_fetch", lambda url: ICS)
    config.set_value("worktime.study_words", ["lecture"])
    config.set_value("worktime.study_profiles", ["Study"])

    class Asking(Conv):
        def __init__(self):
            super().__init__()
            self.gate, self.asked, self.reports = self, [], []

        def ask(self, actions, question, origin, reason=""):
            self.asked.append((actions[0].kind, actions[0].args, question))
            return Outcome("asked", question, "tok", actions[0].kind)

        async def report(self, outcome):
            self.reports.append(outcome.message)

    conv = Asking()
    asyncio.run(day_ahead.calendar_check(conv, False, ist(2, 9, 40)))
    assert conv.asked == []  # twenty minutes ahead: not yet
    asyncio.run(day_ahead.calendar_check(conv, False, ist(2, 9, 55)))
    assert conv.asked == [("browser.open", {"url": "https://meet.google.com/abc-defg-hij", "profile": "Study"},
                           "Your DBMS lecture starts in five minutes, sir. Shall I open it in your Study profile?")]
    asyncio.run(day_ahead.calendar_check(conv, False, ist(2, 9, 56)))
    assert len(conv.asked) == 1  # offered once
    asyncio.run(day_ahead.calendar_check(conv, False, ist(3, 9, 55)))  # no link: just said
    assert conv.said == ["Your Team meeting starts in five minutes, sir."]


def test_no_calendar_address_says_nothing_and_fetches_nothing(monkeypatch):
    fetched = []
    monkeypatch.setattr(day_ahead, "_fetch", lambda url: fetched.append(url) or ICS)
    conv = Conv()
    asyncio.run(day_ahead.calendar_check(conv, False, ist(2, 9, 55)))
    assert conv.said == [] and fetched == []
    with pytest.raises(ValueError):
        REAL_FETCH("http://not-https.example/cal.ics")  # never anything but https
