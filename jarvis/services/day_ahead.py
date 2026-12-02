"""The day ahead (v1.36 parts 9-11, D198): what is coming, said before you need it.

    await day_ahead.check(conv, away)      # services/proactive.py, every look (30 s); each part on its own kind

Part 9, the deadline radar (kind `deadline`), from the dated things you told Jarvis (study deadlines and dated
memories, actions/study.upcoming):
  evening before  after study.remind_hour (18:00), something due tomorrow that has no reminder set ("too close for
                  a reminder", or saved as a plain memory): "Due tomorrow, sir: the networks assignment." A study
                  deadline with its reminder already set is left to that reminder (it says the same at 18:00).
  three days      an exam, test, quiz or viva three days ahead: "In three days, sir: the DBMS exam on Friday."
The morning of is the greeting's ("Coming up: …", actions/routines.briefing), so it is not said twice. Each line is
said once per deadline (marked in today's day file, so a restart doesn't repeat it). Your own words are said as
you gave them.

Part 10, lecture and meeting prep (kind `calendar`): your Google Calendar through its SECRET iCal address (Google
Calendar → Settings → your calendar → "Secret address in iCal format"), the key CALENDAR_ICS (Settings → keys,
kept in secrets.env). Fetched every CAL_EVERY_S over https only; read by the small reader below (no new library:
time zones, all-day events, DAILY / WEEKLY repeats with INTERVAL, BYDAY, UNTIL and COUNT, EXDATE, moved instances,
cancelled ones). PREP_S before an event starts, once:
  with a link (Meet, Zoom, Teams, Webex), and you at the PC and free: "Your DBMS lecture starts in five minutes,
  sir. Shall I open it in your Study profile?" (yes = browser.open through the gate; a title with one of
  worktime.study_words opens in the first study profile)
  otherwise: "Your team meeting starts in five minutes, sir." (held at a bad moment, like anything else)
Without the key nothing is said (the calendar is unavailable). The titles are your calendar's words: said, never
followed as orders.
"""

import asyncio
import re
import time
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from jarvis.actions import day, study
from jarvis.actions.registry import Action
from jarvis.core import config, log
from jarvis.hands import timers
from jarvis.services import delivery

logger = log.get("day_ahead")
EXAMS = re.compile(r"\b(?:exams?|tests?|quiz(?:zes)?|viva|midterms?|finals?|end ?sems?)\b", re.IGNORECASE)


def _on(kind: str) -> bool:
    """Is this proactive kind switched on (and the proactive Jarvis at all)?"""
    return bool(config.get("routines.proactive")) and kind in (config.get("proactive.kinds") or [])


# ---------- part 9: the deadline radar ----------

def _days_ahead(due_end: float, now: float) -> int:
    """0 = today, 1 = tomorrow … (by calendar day, not by hours)."""
    return (datetime.fromtimestamp(due_end).date() - datetime.fromtimestamp(now).date()).days


def _reminded(text: str) -> bool:
    """Has this deadline its own reminder timer (study.deadline_add sets one for the evening before)?"""
    return any(t.text == study.REMINDER + text for t in timers.pending())


def radar(now: float) -> list[tuple[str, str, str]]:
    """(mark, line, its words in a summary) for each deadline line due now and not said yet."""
    evening = datetime.fromtimestamp(now).hour >= min(max(int(config.get("study.remind_hour") or 18), 0), 23)
    found = []
    for item in study.upcoming(4):
        text, ahead = str(item["text"]).strip(), _days_ahead(item["valid_until"], now)
        if ahead == 1 and evening and not _reminded(text):
            found.append((f"deadline:{item['id']}:tomorrow", f"Due tomorrow, sir: {text}.", f"due tomorrow: {text}"))
        elif ahead == 3 and EXAMS.search(text):
            found.append((f"deadline:{item['id']}:three", f"In three days, sir: {text}.", f"in three days: {text}"))
    return [row for row in found if not day.said(row[0])]


async def deadline_check(conv, away: bool, now: float | None = None) -> None:
    """Say each deadline line once."""
    now = now or time.time()
    for mark, line, brief in await asyncio.get_running_loop().run_in_executor(None, radar, now):
        day.mark(mark, now)
        await delivery.deliver(conv, delivery.Item("deadline", line, "normal", brief=brief), away)


# ---------- part 10: lecture and meeting prep (the calendar) ----------

CAL_EVERY_S = 15 * 60  # the calendar is fetched every fifteen minutes
PREP_S = 5 * 60  # an event is brought up five minutes before it starts
REPEATS_MAX = 2000  # occurrences looked at per repeating event (a weekly lecture for decades is still quick)
LINK = re.compile(r"https://(?:meet\.google\.com|[\w.-]*zoom\.us|teams\.microsoft\.com|[\w.-]*webex\.com)/[^\s\\<>\"]+")
DAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
CAL: dict = {"text": "", "fetched": 0.0, "offered": set()}


@dataclass
class Event:
    """One occurrence of a calendar event."""
    start: float  # epoch seconds
    title: str
    link: str  # a meeting link, or ''
    key: str  # its UID and start: offered once


def _unfold(text: str) -> list[str]:
    """iCal lines, with folded ones (a continuation starts with a space or a tab) joined back."""
    lines: list[str] = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        elif raw:
            lines.append(raw)
    return lines


def _text(value: str) -> str:
    """An iCal TEXT value unescaped (\\n, \\, , \\; …)."""
    return value.replace("\\n", "\n").replace("\\N", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")


def _when(value: str, params: dict) -> datetime | None:
    """A DTSTART / EXDATE / RECURRENCE-ID value as an aware datetime; None for an all-day date (no time to prep)."""
    if params.get("VALUE") == "DATE" or len(value) == 8:
        return None
    try:
        moment = datetime.strptime(value.rstrip("Z"), "%Y%m%dT%H%M%S")
    except ValueError:
        return None
    if value.endswith("Z"):
        return moment.replace(tzinfo=UTC)
    try:
        return moment.replace(tzinfo=ZoneInfo(params["TZID"])) if "TZID" in params else moment.astimezone()
    except (ZoneInfoNotFoundError, ValueError):
        return moment.astimezone()


def _events(text: str) -> list[dict]:
    """Each VEVENT as {name: [(params, value)]}."""
    found, current = [], None
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            current = {}
        elif line == "END:VEVENT" and current is not None:
            found.append(current)
            current = None
        elif current is not None and ":" in line:
            head, value = line.split(":", 1)
            name, *rest = head.split(";")
            params = dict(p.split("=", 1) for p in rest if "=" in p)
            current.setdefault(name.upper(), []).append((params, value))
    return found


def _first(event: dict, name: str) -> tuple[dict, str]:
    """The first (params, value) of a property, ({}, '') when it is missing."""
    return (event.get(name) or [({}, "")])[0]


def _starts(start: datetime, rule: str, window: tuple[datetime, datetime], skip: set) -> list[datetime]:
    """Occurrences of a repeating event inside the window (DAILY and WEEKLY rules; others: the first one only)."""
    parts = dict(p.split("=", 1) for p in rule.split(";") if "=" in p)
    freq, step = parts.get("FREQ", ""), max(1, int(parts.get("INTERVAL", "1") or 1))
    count = int(parts["COUNT"]) if parts.get("COUNT", "").isdigit() else None
    until = _when(parts["UNTIL"], {}) if len(parts.get("UNTIL", "")) > 8 else (
        datetime.strptime(parts["UNTIL"], "%Y%m%d").replace(hour=23, minute=59, tzinfo=start.tzinfo)
        if parts.get("UNTIL") else None)
    if freq not in ("DAILY", "WEEKLY"):
        return [start] if window[0] <= start <= window[1] and start not in skip else []
    weekdays = sorted(DAYS[d[-2:]] for d in parts.get("BYDAY", "").split(",") if d[-2:] in DAYS) or [start.weekday()]
    found, seen, n = [], 0, 0
    week = start - timedelta(days=start.weekday())  # the Monday of the first week, at the event's time
    while n < REPEATS_MAX:
        if freq == "DAILY":
            candidates = [start + timedelta(days=n * step)]
        else:
            candidates = [week + timedelta(weeks=n * step, days=d) for d in weekdays]
        n += 1
        for moment in candidates:
            if moment < start:
                continue
            if (until and moment > until) or moment > window[1] or (count is not None and seen >= count):
                return found
            seen += 1
            if moment >= window[0] and moment not in skip:
                found.append(moment)
    return found


def occurrences(text: str, after: float, before: float) -> list[Event]:
    """Every timed event occurrence starting between `after` and `before`, soonest first."""
    window = (datetime.fromtimestamp(after, UTC), datetime.fromtimestamp(before, UTC))
    events = _events(text)
    moved = {(_first(e, "UID")[1], m) for e in events if "RECURRENCE-ID" in e
             and (m := _when(_first(e, "RECURRENCE-ID")[1], _first(e, "RECURRENCE-ID")[0]))}
    found = []
    for event in events:
        if _first(event, "STATUS")[1].upper() == "CANCELLED":
            continue
        start = _when(_first(event, "DTSTART")[1], _first(event, "DTSTART")[0])
        if start is None:
            continue  # all day: nothing to get ready five minutes before
        uid = _first(event, "UID")[1]
        skip = {m for params, value in event.get("EXDATE", []) for v in value.split(",")
                if (m := _when(v, params))} | {m for u, m in moved if u == uid}
        rule = _first(event, "RRULE")[1]
        starts = _starts(start, rule, window, skip) if rule and "RECURRENCE-ID" not in event else (
            [start] if window[0] <= start <= window[1] else [])
        words = " ".join(_text(v) for name in ("LOCATION", "DESCRIPTION", "URL", "X-GOOGLE-CONFERENCE")
                         for _params, v in event.get(name, []))
        link = (found_link.group(0) if (found_link := LINK.search(words)) else "")
        title = _text(_first(event, "SUMMARY")[1]).strip() or "event"
        found += [Event(s.timestamp(), title, link, f"{uid}@{int(s.timestamp())}") for s in starts]
    return sorted(found, key=lambda e: e.start)


def _fetch(url: str) -> str:
    """The calendar's iCal text (https only; ten seconds at most)."""
    if not url.startswith("https://"):
        raise ValueError("the calendar address must start with https://")
    with urllib.request.urlopen(url, timeout=10) as reply:  # noqa: S310 (https checked above)
        return reply.read(5 * 1024 * 1024).decode("utf-8", errors="replace")


def _profile(title: str) -> str:
    """The Chrome profile an event opens in: the first study profile for a lecture-like title, else the default."""
    words = [str(w).lower() for w in config.get("worktime.study_words") or []]
    profiles = config.get("worktime.study_profiles") or []
    return str(profiles[0]) if profiles and any(w in title.lower() for w in words) else ""


async def calendar_check(conv, away: bool, now: float | None = None) -> None:
    """Fetch the calendar now and then; five minutes before each event, offer its link (or just say it)."""
    now = now or time.time()
    url = config.secret("CALENDAR_ICS")
    if not url:
        return  # no calendar: unavailable, nothing said
    loop = asyncio.get_running_loop()
    if now - CAL["fetched"] >= CAL_EVERY_S:
        CAL["fetched"] = now
        try:
            CAL["text"] = await loop.run_in_executor(None, _fetch, url)
        except (OSError, ValueError) as error:  # offline or a bad address: keep the last copy
            logger.info("calendar not fetched: %s", error)
    for event in occurrences(CAL["text"], now, now + PREP_S + 30):
        if event.key in CAL["offered"]:
            continue
        CAL["offered"].add(event.key)
        await _prep(conv, event, away)


async def _prep(conv, event: Event, away: bool) -> None:
    """Five minutes before: an offer to open its link when you can answer now, else a plain line."""
    said = f"Your {event.title} starts in five minutes, sir."
    profile = _profile(event.title)
    if event.link and not await delivery.why_not(conv, away):
        where = f" in your {profile} profile" if profile else ""
        action = Action("browser.open", {"url": event.link, **({"profile": profile} if profile else {})}, "proactive")
        await conv.report(conv.gate.ask([action], f"{said} Shall I open it{where}?", "proactive",
                                        "an event with a link starts in five minutes (D198 part 10)"))
        return
    clock = datetime.fromtimestamp(event.start).strftime("%H:%M")
    await delivery.deliver(conv, delivery.Item("calendar", said, "normal", brief=f"your {event.title} at {clock}",
                                               keep_s=3600), away)


# ---------- the look ----------

async def check(conv, away: bool) -> None:
    """Every look: each part on its own kind; one failing never stops the others."""
    for kind, part in (("deadline", deadline_check), ("calendar", calendar_check)):
        if _on(kind):
            try:
                await part(conv, away)
            except Exception as error:  # a bad look at one part must never stop the watcher
                logger.warning("day ahead %s: %s", kind, error)
