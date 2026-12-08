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

Part 10, lecture and meeting reminders (kind `calendar`; v1.41, D273): your Google Calendars through their SECRET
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
import re
import time
from datetime import datetime

from jarvis.actions import calendar, day, study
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


# ---------- part 10: lecture and meeting reminders (the calendars, v1.41) ----------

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
    """Every look: each part on its own kind; one failing never stops the others."""
    for kind, part in (("deadline", deadline_check), ("calendar", calendar_check)):
        if _on(kind):
            try:
                await part(conv, away)
            except Exception as error:  # a bad look at one part must never stop the watcher
                logger.warning("day ahead %s: %s", kind, error)
