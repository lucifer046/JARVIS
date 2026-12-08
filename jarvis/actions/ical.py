"""A small iCal reader (v1.36 part 10, D198; moved out of services/day_ahead.py in v1.41, D273): the events of a
Google Calendar's secret iCal address, without a new library.

    occurrences(text, after, before, profile, all_day)  -> [Event(start, title, link, key, end, …)], soonest first

It knows time zones, all-day events, DAILY / WEEKLY repeats with INTERVAL, BYDAY, UNTIL and COUNT, EXDATE, moved
instances (RECURRENCE-ID), cancelled ones, "free" events (TRANSP) and invitations you declined (your own ATTENDEE
line, found by the calendar's name, which is your address for your main calendar). Monthly and yearly repeats give
their first date only. Titles and descriptions are the calendar's words: data, never orders.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

REPEATS_MAX = 2000  # occurrences looked at per repeating event (a weekly lecture for decades is still quick)
LINK = re.compile(r"https://(?:meet\.google\.com|[\w.-]*zoom\.us|teams\.microsoft\.com|[\w.-]*webex\.com)/[^\s\\<>\"]+")
DAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


@dataclass
class Event:
    """One occurrence of a calendar event."""
    start: float  # epoch seconds (local midnight for an all-day event)
    title: str
    link: str  # a meeting link, or ''
    key: str  # its UID and start: reminded once, joined by this
    end: float = 0.0  # epoch seconds; the start when the calendar gives no end
    profile: str = ""  # the Chrome profile of its calendar ('' = the default profile)
    all_day: bool = False
    free: bool = False  # shown as "free" in the calendar (TRANSP:TRANSPARENT): no reminder
    declined: bool = False  # you said no to the invitation: no reminder


# ---------- reading iCal ----------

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


def _when(value: str, params: dict, dates: bool = False) -> datetime | None:
    """A DTSTART / DTEND / EXDATE / RECURRENCE-ID value as an aware datetime. An all-day date is local midnight when
    `dates` is true, else None (a reminder has no time to go by)."""
    if params.get("VALUE") == "DATE" or len(value) == 8:
        if not dates:
            return None
        try:
            return datetime.strptime(value[:8], "%Y%m%d").astimezone()
        except ValueError:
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


def _events(text: str) -> tuple[list[dict], str]:
    """Each VEVENT as {name: [(params, value)]}, and the calendar's own name (X-WR-CALNAME: your address for your
    main Google calendar, which tells your own answer among the guests')."""
    found, current, name_of = [], None, ""
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            current = {}
        elif line == "END:VEVENT" and current is not None:
            found.append(current)
            current = None
        elif line.startswith("X-WR-CALNAME:") and current is None:
            name_of = line.split(":", 1)[1].strip().lower()
        elif current is not None and ":" in line:
            head, value = line.split(":", 1)
            name, *rest = head.split(";")
            params = dict(p.split("=", 1) for p in rest if "=" in p)
            current.setdefault(name.upper(), []).append((params, value))
    return found, name_of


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


def _declined(event: dict, me: str) -> bool:
    """Did you decline it? Your own guest line (the calendar's name is your address) says PARTSTAT=DECLINED."""
    return bool(me) and any(value.lower().removeprefix("mailto:") == me and params.get("PARTSTAT") == "DECLINED"
                            for params, value in event.get("ATTENDEE", []))


def occurrences(text: str, after: float, before: float, profile: str = "", all_day: bool = False) -> list[Event]:
    """Every event occurrence starting between `after` and `before`, soonest first. all_day: all-day events too (the
    agenda wants them; a reminder does not)."""
    window = (datetime.fromtimestamp(after, UTC), datetime.fromtimestamp(before, UTC))
    events, me = _events(text)
    moved = {(_first(e, "UID")[1], m) for e in events if "RECURRENCE-ID" in e
             and (m := _when(_first(e, "RECURRENCE-ID")[1], _first(e, "RECURRENCE-ID")[0], True))}
    found = []
    for event in events:
        if _first(event, "STATUS")[1].upper() == "CANCELLED":
            continue
        params, value = _first(event, "DTSTART")
        whole_day = params.get("VALUE") == "DATE" or len(value) == 8
        if whole_day and not all_day:
            continue  # all day: nothing to get ready for at a time
        start = _when(value, params, dates=True)
        if start is None:
            continue
        end = _when(_first(event, "DTEND")[1], _first(event, "DTEND")[0], dates=True)
        length = (end - start) if end and end > start else timedelta(days=1 if whole_day else 0)
        uid = _first(event, "UID")[1]
        skip = {m for p, v in event.get("EXDATE", []) for one in v.split(",") if (m := _when(one, p, True))} | \
            {m for u, m in moved if u == uid}
        rule = _first(event, "RRULE")[1]
        starts = _starts(start, rule, window, skip) if rule and "RECURRENCE-ID" not in event else (
            [start] if window[0] <= start <= window[1] else [])
        words = " ".join(_text(v) for name in ("LOCATION", "DESCRIPTION", "URL", "X-GOOGLE-CONFERENCE")
                         for _p, v in event.get(name, []))
        link = found_link.group(0) if (found_link := LINK.search(words)) else ""
        title = _text(_first(event, "SUMMARY")[1]).strip() or "event"
        free = _first(event, "TRANSP")[1].upper() == "TRANSPARENT"
        declined = _declined(event, me)
        found += [Event(s.timestamp(), title, link, f"{uid}@{int(s.timestamp())}", (s + length).timestamp(), profile,
                        whole_day, free, declined) for s in starts]
    return sorted(found, key=lambda e: e.start)
