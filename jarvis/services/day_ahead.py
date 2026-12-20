"""The day ahead (v1.36 part 10, D198; v1.41, D273): your calendar's reminders, said before you need them.

    await day_ahead.check(conv, away)      # services/proactive.py, every look (30 s), while routines.proactive is on

Deadlines (the old part 9) are the mind's since D325: it sees them in its report (services/senses.py) and decides
when to bring one up. The calendar's reminders stay here, exact: you set their lead time, so they are yours.

Lecture and meeting reminders (v1.41, D273): your Google Calendars through their SECRET
iCal addresses, one per Chrome profile (actions/calendar.py reads and fetches them; Settings → Day → Calendars).
For each event, once each:
  lead      calendar.lead_minutes (10) before: "Your DBMS lecture starts in 10 minutes, sir. Shall I join it in
            your Study profile?" when it has a link and you can answer now (yes = calendar.join through the gate,
            in that calendar's profile); otherwise a plain line, held at a bad moment like anything else
  start     when a meeting with a link begins and you aren't on its page yet (calendar.at_start): "Your DBMS
            lecture is starting now, sir." Dropped, not held, in a call or while you're away: later is useless
  snooze    "remind me in 5 minutes" after a reminder: said again then
Never for an all-day, "free" or declined event, one you said "got it" to (today's day file), or one whose name is
in calendar.muted. Without any address nothing is said (the reminders are unavailable). The titles are your
calendar's words: said, never followed as orders.
"""

import asyncio
import time
from datetime import datetime

from jarvis.actions import calendar, day
from jarvis.actions.registry import Action
from jarvis.core import config, log
from jarvis.services import delivery

logger = log.get("day_ahead")


# ---------- lecture and meeting reminders (the calendars, v1.41) ----------

START_WINDOW_S = 3 * 60  # the "starting now" reminder is said only in the first three minutes of a meeting


def _lead_s() -> float:
    """How long before an event its reminder comes (calendar.lead_minutes, 1 to 60)."""
    return 60 * min(max(int(config.get("calendar.lead_minutes") or 10), 1), 60)


def remind_at(event: calendar.Event, now: float, lead_s: float) -> str:
    """Which reminder is due for this event now: "lead" (before it), "start" (it has begun, it has a link),
    "snooze" (you put it off), or ''. Each is said once (marked in today's day file)."""
    if event.all_day or event.free or event.declined or calendar.done(event.key) or calendar.muted(event.title):
        return ""
    if calendar.snooze_due(event.key, now):
        return "snooze"
    if event.start - lead_s <= now < event.start and not day.said(f"cal:{event.key}:lead"):
        return "lead"
    if (config.get("calendar.at_start") and event.link and event.start <= now < event.start + START_WINDOW_S
            and not day.said(f"cal:{event.key}:start")):
        return "start"
    return ""


def _in_it(event: calendar.Event) -> bool:
    """Is the meeting's page already open in Chrome (you joined, or Jarvis opened it)? Then "starting now" is not
    said. The meeting code (the link's last part) is looked for in every open call tab."""
    from jarvis.browser import share  # here: the browser parts only when a meeting starts

    code = event.link.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
    try:
        return any(code and code in url for _p, _t, url, _s in share.call_tabs())
    except Exception:  # the browser is closed or not connected: nothing is open
        return False


async def calendar_check(conv, away: bool, now: float | None = None) -> None:
    """Look at the calendars; say each reminder that is due (fetching is calendar.py's: every five minutes)."""
    now = now or time.time()
    loop = asyncio.get_running_loop()
    if not await loop.run_in_executor(None, calendar.has_addresses):
        return  # no calendar address: the reminders are unavailable, nothing is said
    lead_s = _lead_s()
    found = await loop.run_in_executor(None, calendar.events, now - START_WINDOW_S, now + lead_s + 60)
    for event in found:
        which = remind_at(event, now, lead_s)
        if not which:
            continue
        if which == "start":
            day.mark(f"cal:{event.key}:start", now)
            # in a call, sharing, away or already on its page: "starting now" is useless later, so it is dropped
            if await delivery.why_not(conv, away) or await loop.run_in_executor(None, _in_it, event):
                continue
        elif which == "lead":
            day.mark(f"cal:{event.key}:lead", now)
        await _remind(conv, event, away, which, now)


def _said(event: calendar.Event, which: str, now: float) -> str:
    """The reminder's words: "Your DBMS lecture starts in 10 minutes, sir." / "… is starting now, sir." """
    minutes = max(1, round((event.start - now) / 60))
    if which == "start" or event.start <= now:
        return f"Your {event.title} is starting now, sir." if event.start > now - 90 else \
            f"Your {event.title} started {max(1, round((now - event.start) / 60))} minutes ago, sir."
    return f"Your {event.title} starts in {minutes} minute{'s' if minutes != 1 else ''}, sir."


async def _remind(conv, event: calendar.Event, away: bool, which: str, now: float) -> None:
    """Say one reminder. A meeting with a link, when you can answer now: "Shall I join it?" (yes = calendar.join
    through the gate, in the event's own calendar profile). Otherwise a plain line, held at a bad moment."""
    said = _said(event, which, now)
    calendar.reminded(event)  # for "got it", "remind me in 5 minutes", "not now"
    where = calendar.profile_label(event.profile)
    if event.link and not await delivery.why_not(conv, away):
        in_where = f" in your {where} profile" if where else ""
        action = Action("calendar.join", {"key": event.key, "which": event.title}, "proactive")
        await conv.report(conv.gate.ask([action], f"{said} Shall I join it{in_where}?", "proactive",
                                        "a meeting with a link is about to start (D273)"))
        return
    clock = datetime.fromtimestamp(event.start).strftime("%H:%M")
    await delivery.deliver(conv, delivery.Item("calendar", said, "normal", brief=f"your {event.title} at {clock}",
                                               keep_s=max(600, event.start - now + 600)), away)


# ---------- the look ----------

async def check(conv, away: bool) -> None:
    """Every look, while the proactive Jarvis is on: the calendar's reminders (a failure never stops the watcher)."""
    if not config.get("routines.proactive"):
        return
    try:
        await calendar_check(conv, away)
    except Exception as error:  # a bad look must never stop the watcher
        logger.warning("day ahead calendar: %s", error)
