"""v1.41 (D273): several calendars, each tied to a Chrome profile; reminders that say each thing once and stop on
"got it"; joining a meeting in its calendar's profile; the briefing's important mail per profile. The calendars are
the test's own iCal text (no network), the conversation is a fake, the browser is never opened."""

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from jarvis.actions import calendar, day
from jarvis.actions.gate import Outcome
from jarvis.core import config, paths
from jarvis.services import day_ahead
from tests.test_delivery import Conv

REAL_FETCH = calendar._fetch  # the real one, before a test replaces it

STUDY_ICS = """BEGIN:VCALENDAR\r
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

# the work calendar: a meeting at the same time as the lecture, a "free" block, an invitation you declined
WORK_ICS = """BEGIN:VCALENDAR\r
X-WR-CALNAME:rahul@example.com\r
BEGIN:VEVENT\r
UID:w1\r
SUMMARY:Team sync\r
DTSTART;TZID=Asia/Kolkata:20261102T100000\r
DTEND;TZID=Asia/Kolkata:20261102T103000\r
DESCRIPTION:https://meet.google.com/xyz-work-abc\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:w2\r
SUMMARY:Focus block\r
DTSTART;TZID=Asia/Kolkata:20261102T120000\r
TRANSP:TRANSPARENT\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:w3\r
SUMMARY:Vendor call\r
DTSTART;TZID=Asia/Kolkata:20261102T140000\r
ATTENDEE;CN=Rahul;PARTSTAT=DECLINED:mailto:rahul@example.com\r
ATTENDEE;CN=Rekha Verma;PARTSTAT=ACCEPTED:mailto:rekha@example.com\r
END:VEVENT\r
END:VCALENDAR\r
"""
STUDY_URL = "https://calendar.google.com/calendar/ical/study/private-a/basic.ics"
WORK_URL = "https://calendar.google.com/calendar/ical/work/private-b/basic.ics"


def ist(day_: int, hour: int, minute: int = 0) -> float:
    return datetime(2026, 11, day_, hour, minute, tzinfo=ZoneInfo("Asia/Kolkata")).timestamp()


@pytest.fixture(autouse=True)
def fresh_calendar():
    """No copies, reminders or snoozes left over from another test; a fresh day file."""
    calendar.forget()
    calendar.LAST.update(key="", title="", at=0.0, start=0.0)
    calendar.SNOOZED.clear()
    day.forget_loaded()
    yield
    calendar.forget()
    day.forget_loaded()


@pytest.fixture
def two(monkeypatch):
    """Two calendars: Study (slot 1, CALENDAR_ICS) and Work (slot 2); reminders on."""
    config.set_value("routines.proactive", True)
    config.set_value("calendar.profiles", ["Study", "Work"])
    monkeypatch.setenv("CALENDAR_ICS", STUDY_URL)
    monkeypatch.setenv("CALENDAR_ICS_2", WORK_URL)
    fetched = []
    monkeypatch.setattr(calendar, "_fetch", lambda url: fetched.append(url) or {STUDY_URL: STUDY_ICS,
                                                                                 WORK_URL: WORK_ICS}[url])
    return fetched


class Asking(Conv):
    """A conversation whose gate records each question instead of asking it."""

    def __init__(self, why: str = ""):
        super().__init__(why)
        self.gate, self.asked, self.reports = self, [], []

    def ask(self, actions, question, origin, reason=""):
        self.asked.append((actions[0].kind, actions[0].args, question))
        return Outcome("asked", question, "tok", actions[0].kind)

    async def report(self, outcome):
        self.reports.append(outcome.message)


def look(conv, now):
    asyncio.run(day_ahead.calendar_check(conv, False, now))


# ---------- reading ----------

def test_the_reader_repeats_skips_moves_and_cancels():
    found = calendar.occurrences(STUDY_ICS, ist(2, 0), ist(10, 23))
    assert [(e.title, e.start) for e in found] == [
        ("DBMS lecture", ist(2, 10)), ("Team meeting", ist(3, 10)),  # 04:30 UTC = 10:00 in India
        ("DBMS lecture (moved)", ist(9, 15))]  # Wed 4 skipped (EXDATE); Mon 9 moved to 15:00; no Wed 11 in the window
    assert found[0].link == "https://meet.google.com/abc-defg-hij" and found[1].link == ""
    with_days = calendar.occurrences(STUDY_ICS, ist(3, 0), ist(3, 23), all_day=True)
    assert [e.title for e in with_days] == ["Holiday", "Team meeting"] and with_days[0].all_day


def test_two_calendars_are_one_timeline_each_event_with_its_profile(two):
    found = calendar.events(ist(2, 0), ist(2, 23))
    assert [(e.title, e.profile) for e in found] == [("DBMS lecture", "Study"), ("Team sync", "Work"),
                                                     ("Focus block", "Work"), ("Vendor call", "Work")]
    focus, vendor = found[2], found[3]
    assert focus.free and not focus.declined and vendor.declined  # your own guest line said no
    assert found[1].end - found[1].start == 30 * 60


def test_the_agenda_says_the_day_with_profiles_and_clashes_and_skips_declined(two):
    text = calendar.agenda_text("today", ist(2, 8))
    assert text.startswith("Today: DBMS lecture at 10:00 (Study), Team sync at 10:00 (Work), Focus block at 12:00")
    assert "Vendor call" not in text  # declined
    assert "Team sync overlaps DBMS lecture" in text
    assert calendar.agenda_text("next", ist(2, 10, 50)).startswith("Next: Focus block at 12:00")


def test_a_new_event_shows_up_after_the_next_fetch(two, monkeypatch):
    calendar.events(ist(2, 0), ist(2, 23))
    assert len(two) == 2  # each calendar fetched once
    calendar.events(ist(2, 0), ist(2, 23))
    assert len(two) == 2  # within five minutes: the copy is used
    calendar.CACHE["fetched"] = {slot: 0.0 for slot in calendar.CACHE["fetched"]}  # five minutes later
    calendar.events(ist(2, 0), ist(2, 23), fresh=True)
    assert len(two) == 4


# ---------- reminders ----------

def test_ten_minutes_before_a_meeting_it_is_offered_once_in_its_own_profile(two, monkeypatch):
    monkeypatch.setattr(day_ahead, "_in_it", lambda event: False)
    conv = Asking()
    look(conv, ist(2, 9, 40))
    assert conv.asked == []  # twenty minutes ahead: not yet
    look(conv, ist(2, 9, 50))
    assert [(kind, args["key"].split("@")[0], q) for kind, args, q in conv.asked] == [
        ("calendar.join", "lec1",
         "Your DBMS lecture starts in 10 minutes, sir. Shall I join it in your Study profile?"),
        ("calendar.join", "w1", "Your Team sync starts in 10 minutes, sir. Shall I join it in your Work profile?")]
    look(conv, ist(2, 9, 52))
    assert len(conv.asked) == 2  # each said once
    look(conv, ist(2, 11, 55))
    assert len(conv.asked) == 2  # the free block and the declined call are never reminded


def test_got_it_stops_the_reminders_for_that_event_only(two, monkeypatch):
    from jarvis.brain.fastpath import rules

    monkeypatch.setattr(day_ahead, "_in_it", lambda event: False)
    config.set_value("calendar.profiles", ["Study"])  # only the lecture's calendar
    monkeypatch.delenv("CALENDAR_ICS_2")
    conv = Asking()
    look(conv, ist(2, 9, 50))
    assert rules.match("got it") == ("calendar.got_it", {})
    assert day._quiet({}) == "Very well, sir. I won't remind you about DBMS lecture again."  # "not now" does it too
    look(conv, ist(2, 10, 0))  # it starts: no "starting now", you said got it
    assert len(conv.asked) == 1
    assert rules.match("got it") is None  # nothing fresh to answer: it's Claude's again


def test_when_it_starts_and_you_are_not_in_it_once_more_and_never_in_a_call(two, monkeypatch):
    config.set_value("calendar.profiles", ["Study"])
    monkeypatch.delenv("CALENDAR_ICS_2")
    inside = {"in": False}
    monkeypatch.setattr(day_ahead, "_in_it", lambda event: inside["in"])
    conv = Asking()
    look(conv, ist(2, 9, 50))
    look(conv, ist(2, 10, 1))
    assert conv.asked[-1][2] == "Your DBMS lecture is starting now, sir. Shall I join it in your Study profile?"
    look(conv, ist(2, 10, 2))
    assert len(conv.asked) == 2
    # the next lecture: you're already on its page when it starts
    day.forget_loaded()
    look(conv, ist(9, 14, 50))  # the moved one (15:00) has no link of its own: a plain line
    assert conv.said == ["Your DBMS lecture (moved) starts in 10 minutes, sir."]
    inside["in"] = True
    look(conv, ist(9, 15, 1))
    assert len(conv.asked) == 2 and len(conv.said) == 1


def test_remind_me_in_five_minutes_says_it_again_then(two, monkeypatch):
    from jarvis.brain.fastpath import rules

    config.set_value("calendar.profiles", ["Study"])
    monkeypatch.delenv("CALENDAR_ICS_2")
    monkeypatch.setattr(day_ahead, "_in_it", lambda event: False)
    config.set_value("calendar.at_start", False)
    monkeypatch.setattr(calendar.time, "time", lambda: ist(2, 9, 50))  # the clock of the test's calendar, all along
    conv = Asking()
    look(conv, ist(2, 9, 50))
    assert rules.match("remind me in 5 minutes") == ("calendar.snooze", {"minutes": 5})
    assert calendar._snooze({"minutes": 5}) == "I'll remind you about DBMS lecture again in 5 minutes."
    look(conv, ist(2, 9, 53))
    assert len(conv.asked) == 1
    look(conv, ist(2, 9, 55))
    assert conv.asked[-1][2].startswith("Your DBMS lecture starts in 5 minutes, sir.")


def test_stop_reminding_me_about_an_event_mutes_it_and_can_be_undone(two, monkeypatch):
    from jarvis.brain.fastpath import rules

    monkeypatch.setattr(day_ahead, "_in_it", lambda event: False)
    monkeypatch.setattr(calendar.time, "time", lambda: ist(2, 9))  # the morning of the test's calendar
    assert rules.match("stop reminding me about team sync") == ("calendar.mute", {"title": "team sync"})
    assert "No more reminders about team sync" in calendar._mute({"title": "team sync"})
    with pytest.raises(LookupError):
        calendar._mute({"title": "board meeting"})  # not in the calendars: a mishearing is never saved
    conv = Asking()
    look(conv, ist(2, 9, 50))
    assert [args["which"] for _k, args, _q in conv.asked] == ["DBMS lecture"]
    assert calendar._mute({"title": "team sync", "off": True}) == "I'll remind you about team sync again."
    assert config.get("calendar.muted") == []


def test_no_address_says_nothing_and_fetches_nothing(monkeypatch):
    fetched = []
    monkeypatch.setattr(calendar, "_fetch", lambda url: fetched.append(url) or STUDY_ICS)
    conv = Conv()
    look(conv, ist(2, 9, 55))
    assert conv.said == [] and fetched == []
    with pytest.raises(ValueError):
        REAL_FETCH("http://not-https.example/cal.ics")  # never anything but https


# ---------- joining ----------

def test_join_picks_by_words_or_the_one_on_now_and_opens_it_in_its_profile(two, monkeypatch):
    from jarvis.actions import browser, calls

    done = []
    monkeypatch.setattr(browser, "_open", lambda args: done.append(("open", args)) or
                        browser.CURRENT.update(profile="Profile 2", tab=7))
    monkeypatch.setattr(calls, "_shows", lambda profile, tab, op, seconds: "ref")
    monkeypatch.setattr(calls, "_call", lambda args: done.append(("press", args["op"])))
    monkeypatch.setattr(calls, "_join", lambda profile, tab: done.append(("join", tab)) or "You're in the call.")
    monkeypatch.setattr(calendar.time, "time", lambda: ist(2, 9, 58))
    assert calendar.pick("team").title == "Team sync"
    assert calendar.pick("").title == "DBMS lecture"  # on now (or about to start): the first one
    said = calendar._join({"which": "team"})
    assert done == [("open", {"url": "https://meet.google.com/xyz-work-abc", "new_tab": True, "profile": "Work"}),
                    ("press", "mute"), ("press", "camera_off"), ("join", 7)]
    assert said == "You're in the call. (Team sync in your Work profile, mic and camera off)"
    with pytest.raises(LookupError):
        calendar._join({"which": "physics"})


def test_join_well_before_the_start_only_opens_the_page(two, monkeypatch):
    from jarvis.actions import browser

    monkeypatch.setattr(browser, "_open", lambda args: browser.CURRENT.update(profile="Profile 2", tab=7))
    event = calendar.pick("team", now=ist(2, 9, 30))
    said = calendar.join_event(event, now=ist(2, 9, 30))
    assert said == ("Opened Team sync in your Work profile. It starts at 10:00; say \"join the call\" when you're "
                    "ready.")


def test_join_the_meeting_with_no_meeting_page_open_joins_the_calendars_one(monkeypatch):
    from jarvis.actions import calls
    from jarvis.browser import share

    monkeypatch.setattr(share, "call_tabs", lambda: [])
    monkeypatch.setattr(calendar, "pick", lambda words: calendar.Event(0, "DBMS lecture", "https://meet.google.com/a",
                                                                       "k"))
    monkeypatch.setattr(calendar, "join_event", lambda event: f"joined {event.title}")
    assert calls._call({"op": "join"}) == "joined DBMS lecture"


# ---------- the briefing's mail ----------

ROWS = [{"from": "Google Meet", "subject": "Recording of Design Team sync is ready", "unread": True},
        {"from": "Rahul", "subject": "Attendance sheet for today's class", "unread": True},
        {"from": "Meet notes", "subject": "Notes by Gemini: Tech Wing review", "unread": True},
        {"from": "Rekha Verma", "subject": "Lab report due tomorrow", "unread": True},
        {"from": "Rahul", "subject": "Lunch on Friday?", "unread": True}]


def test_the_mail_line_names_important_mail_and_skips_meet_updates():
    from jarvis.browser import skills

    assert skills.mail_brief("Work mail", ROWS) == ("Work mail: 1 important mail: Rekha Verma about Lab report due "
                                                    "tomorrow. 1 other mail.")
    assert skills.mail_brief("Study mail", ROWS[:3]) == "Study mail: no important mail."


def test_the_briefing_reads_each_chosen_profile(monkeypatch):
    from jarvis.actions import browser, routines, web_skills
    from jarvis.browser import skills

    config.set_value("routines.mail_profiles", ["Work", "Study"])
    seen = []
    urls = set()
    monkeypatch.setattr(web_skills, "gmail_list", lambda url, profile: urls.add(url) or seen.append(profile) or
                        (ROWS if profile == "Work" else ROWS[:1]))
    monkeypatch.setattr(browser, "_close", lambda args: "closed")
    text = routines.briefing()
    assert seen == ["Work", "Study"]
    assert urls == {skills.BRIEF_UNREAD} and "-category%3Apromotions" in skills.BRIEF_UNREAD  # F438
    assert "Work mail: 1 important mail: Rekha Verma about Lab report due tomorrow." in text
    assert "Study mail: no important mail." in text


# F437: Calendar's day page as it reads (made-up event): the header, the event's label and the hour grid
DAY_PAGE = ("Monday, December 14, 2026, today, 2 events IST MON 14 1 all day event, Rahul Reading hour | Personal "
            "All day, Reading hour | Personal, Rahul, Accepted, No location, June 10 – December 31, 2026 1 AM 2 AM "
            "3 AM 4 AM 5 AM 6 AM 7 AM 8 AM")
LABEL = "All day, Reading hour | Personal, Rahul, Accepted, No location, June 10 – December 31, 2026"


def test_the_briefing_says_each_event_by_its_time_and_title_never_the_hour_grid(monkeypatch):
    from jarvis.actions import browser, routines, web_skills
    from jarvis.browser import skills

    assert skills.calendar_event(LABEL) == "all day: Reading hour | Personal"
    assert skills.calendar_event("10am to 11am, Lab, Rahul, Accepted, Room 4, December 14, 2026") == \
        "10am to 11am: Lab"
    head = "Your Personal calendar"
    assert skills.calendar_line(head, [LABEL], DAY_PAGE) == "Your Personal calendar: all day: Reading hour | Personal."
    fallback = skills.calendar_line(head, [], DAY_PAGE)  # Calendar changed its page: the text, without the grid
    assert "1 AM" not in fallback and fallback.endswith("2026")
    assert skills.calendar_line(head, [], "Monday, December 14, 2026, today, No events") == \
        "Your Personal calendar: nothing on it today."
    monkeypatch.setattr(web_skills, "calendar_day", lambda profile: ([LABEL, LABEL.replace("Reading", "Gym")], ""))
    monkeypatch.setattr(browser, "_close", lambda args: "closed")
    assert routines._chrome_calendar("Default").endswith(
        "calendar: all day: Reading hour | Personal; all day: Gym hour | Personal.")


# ---------- the old switches ----------

def test_the_old_briefing_switches_become_profiles_once():
    paths.config_file().write_text('[browser]\nprofile = "Default"\n[routines]\nbriefing_mail = true\n'
                                   'briefing_calendar = true\n[proactive]\nkinds = ["greeting"]\nkinds_version = 4\n')
    added = config.upgrade()
    assert "routines.mail_profiles" in added and "calendar.profiles" in added
    assert config.get("routines.mail_profiles") == ["Default"] and config.get("calendar.profiles") == ["Default"]
    assert "briefing_mail" not in paths.config_file().read_text()
    assert config.upgrade() == []  # once
