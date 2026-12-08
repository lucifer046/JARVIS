"""Your Google Calendars (v1.41, D273): several calendars, each tied to a Chrome profile, read through their secret
iCal addresses. Importing registers the actions.

    calendars()                         -> [Calendar(slot=1, profile="Work", url="https://…")]
    events(after, before, fresh=False)  -> [Event] from every calendar with an address, soonest first
    agenda_text("today")                -> "Today: DBMS lecture at 10:00 (Study), Team meeting at 15:00 (Work)."
    pick("dbms lecture", now)           -> the Event "join my DBMS lecture" means (None when nothing fits)
    calendar.agenda {day}               today | tomorrow | next: said from the calendars
    calendar.join   {which | key}       open its meeting link in its calendar's profile, mic and camera off, Join
    calendar.mute   {title, off}        never remind me about this event (off: remind me again)
    calendar.snooze {minutes}           the reminder just said comes back in that many minutes
    got_it()                            "got it" after a reminder: no more reminders for that event

Up to SLOTS calendars. Slot 1's address is the key CALENDAR_ICS (as before v1.41), slot n's is CALENDAR_ICS_n; the
Chrome profile of slot n is calendar.profiles[n-1]. A slot with a profile but no address is read in Chrome by the
briefing (actions/routines.py): some work accounts have the secret address turned off by their company.

The secret address is a live link: each fetch returns the calendar as it is now, so new, moved and cancelled
events show up by themselves. It is fetched every FETCH_EVERY_S, and again when a spoken request needs it and the
copy is older than FRESH_S. Titles and descriptions are the calendar's words: said, never followed as orders.
The reminders themselves are services/day_ahead.py's (kind `calendar`); the iCal reader is actions/ical.py.
"""

import re
import threading
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta

from jarvis.actions import day
from jarvis.actions.ical import Event, occurrences
from jarvis.actions.registry import Spec, register
from jarvis.core import config, log

logger = log.get("calendar")

SLOTS = 4  # calendars at most (one per Chrome profile is the usual case)
FETCH_EVERY_S = 5 * 60  # the calendars are fetched every five minutes
FRESH_S = 60  # a spoken request ("what's next", "join …") fetches again when the copy is older than this
JOIN_EARLY_S = 10 * 60  # more than this before the start, "join" opens the page and waits on it
# words of a join request that name no event ("join my next meeting", "join the class")
FILLER = {"my", "the", "a", "next", "now", "meeting", "meet", "session", "lecture", "class", "call", "event", "today",
          "this", "that", "google"}


@dataclass
class Calendar:
    """One calendar slot: its number, the Chrome profile its events open in, and its secret address ('' = none)."""
    slot: int
    profile: str
    url: str


# ---------- the calendars and their copies ----------

CACHE: dict = {"calendars": [], "listed": 0.0, "texts": {}, "fetched": {}}
_LOCK = threading.Lock()


def secret_name(slot: int) -> str:
    """The key that holds a slot's address: CALENDAR_ICS for the first (as before v1.41), CALENDAR_ICS_n after."""
    return "CALENDAR_ICS" if slot == 1 else f"CALENDAR_ICS_{slot}"


def calendars() -> list[Calendar]:
    """Every slot that has an address or a profile, read from the settings and the keys now."""
    profiles = [str(p or "").strip() for p in config.get("calendar.profiles") or []]
    found = []
    for slot in range(1, SLOTS + 1):
        profile = profiles[slot - 1] if slot <= len(profiles) else ""
        url = str(config.secret(secret_name(slot)) or "").strip()
        if url or profile:
            found.append(Calendar(slot, profile, url))
    return found


def _fetch(url: str) -> str:
    """A calendar's iCal text (https only; ten seconds at most)."""
    if not url.startswith("https://"):
        raise ValueError("the calendar address must start with https://")
    with urllib.request.urlopen(url, timeout=10) as reply:  # noqa: S310 (https checked above)
        return reply.read(5 * 1024 * 1024).decode("utf-8", errors="replace")


def _refresh(now: float, fresh: bool) -> list[Calendar]:
    """The calendars with an address, each fetched again when its copy is old. A failed fetch (offline, a bad
    address) keeps the last copy. The list of calendars is read again at the same pace (the keys need a keyring
    lookup each)."""
    every = FRESH_S if fresh else FETCH_EVERY_S
    if fresh or now - CACHE["listed"] >= every or not CACHE["listed"]:
        CACHE["calendars"], CACHE["listed"] = calendars(), now
    with_address = [c for c in CACHE["calendars"] if c.url]
    for cal in with_address:
        if now - CACHE["fetched"].get(cal.slot, 0.0) < every:
            continue
        CACHE["fetched"][cal.slot] = now
        try:
            text = _fetch(cal.url)
            with _LOCK:
                CACHE["texts"][cal.slot] = text
        except (OSError, ValueError) as error:
            logger.info("calendar %d not fetched: %s", cal.slot, error)
    return with_address


def events(after: float, before: float, fresh: bool = False, all_day: bool = False) -> list[Event]:
    """Every calendar's events starting in the window, soonest first. fresh: a spoken request is waiting, so a copy
    older than FRESH_S is fetched again first. Runs network work: call it off the event loop."""
    found = []
    for cal in _refresh(time.time(), fresh):
        text = CACHE["texts"].get(cal.slot, "")
        found += occurrences(text, after, before, cal.profile, all_day) if text else []
    return sorted(found, key=lambda e: e.start)


def has_addresses() -> bool:
    """Is at least one calendar readable through its secret address? (Without one, the reminders are unavailable.)"""
    if not CACHE["listed"] or time.time() - CACHE["listed"] >= FETCH_EVERY_S:
        CACHE["calendars"], CACHE["listed"] = calendars(), time.time()  # a new slot has no fetch time: read at once
    return any(c.url for c in CACHE["calendars"])


def forget() -> None:
    """Drop the copies (a calendar's address or profile changed): the next look reads everything again."""
    CACHE.update(calendars=[], listed=0.0, texts={}, fetched={})


# ---------- saying the day ----------

def profile_label(profile: str) -> str:
    """How a profile is said: its own name ("Work") for a folder name ("Profile 1"); '' for the default."""
    if not profile:
        return ""
    from jarvis.browser import profiles  # here: only the agenda and the join need it

    found = profiles.find(profile, "chrome")
    return found.name if found else profile


def _clock(moment: float) -> str:
    """10:00 (the 24-hour clock, as the rest of Jarvis says times)."""
    return datetime.fromtimestamp(moment).strftime("%H:%M")


def _said(event: Event, labelled: bool) -> str:
    """'DBMS lecture at 10:00 (Study)'; the profile only when there is more than one calendar."""
    where = profile_label(event.profile) if labelled else ""
    return f"{event.title} {'all day' if event.all_day else 'at ' + _clock(event.start)}" + (f" ({where})" if where
                                                                                          else "")


def clashes(found: list[Event]) -> list[str]:
    """'Team meeting overlaps DBMS lecture' for each pair of timed events that overlap (free ones don't count)."""
    timed = [e for e in found if not e.all_day and not e.free and not e.declined]
    lines = []
    for n, first in enumerate(timed):
        for second in timed[n + 1:]:
            if second.start < max(first.end, first.start + 60) and second.start >= first.start:
                lines.append(f"{second.title} overlaps {first.title}")
    return lines


def _day_window(which: str, now: float) -> tuple[float, float, str]:
    """(from, to, its name) for today (from now on) or tomorrow."""
    midnight = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0)
    if which == "tomorrow":
        start = midnight + timedelta(days=1)
        return start.timestamp(), (start + timedelta(days=1)).timestamp() - 1, "Tomorrow"
    return midnight.timestamp(), (midnight + timedelta(days=1)).timestamp() - 1, "Today"


def agenda_text(which: str = "today", now: float | None = None) -> str:
    """The day's events in one spoken line, with clashes; or the next event. '' when no calendar has an address."""
    now = now or time.time()
    if not has_addresses():
        return ""
    labelled = len([c for c in CACHE["calendars"] if c.url]) > 1
    if which == "next":
        coming = [e for e in events(now, now + 7 * 86400, fresh=True) if e.end > now and not e.declined]
        if not coming:
            return "Nothing on your calendars in the next seven days."
        event = coming[0]
        when = "now" if event.start <= now else _clock(event.start) if event.start - now < 86400 else \
            datetime.fromtimestamp(event.start).strftime("%A at %H:%M")
        return f"Next: {event.title} {'is on ' if when == 'now' else 'at '}{when}" + \
            (f" ({profile_label(event.profile)})" if labelled and event.profile else "") + \
            (", with a meeting link." if event.link else ".")
    start, end, name = _day_window(which, now)
    found = [e for e in events(start, end, fresh=True, all_day=True) if not e.declined]
    if which != "tomorrow":  # today: what is still ahead, and what is on now
        found = [e for e in found if e.all_day or e.end > now or e.start > now]
    if not found:
        return f"{name}: nothing{' more' if which != 'tomorrow' else ''} on your calendars."
    text = f"{name}: " + ", ".join(_said(e, labelled) for e in found) + "."
    if found_clashes := clashes(found):
        text += " Careful: " + "; ".join(found_clashes) + "."
    return text


def first_tomorrow(now: float | None = None) -> str:
    """'Tomorrow starts at 09:00 with DBMS lecture.' for the wrap-up; '' when there is nothing or no calendar."""
    now = now or time.time()
    if not has_addresses():
        return ""
    start, end, _name = _day_window("tomorrow", now)
    timed = [e for e in events(start, end) if not e.declined and not e.free]
    return f"Tomorrow starts at {_clock(timed[0].start)} with {timed[0].title}." if timed else ""


# ---------- reminders: got it, later, never ----------

GOT_IT_AFTER_S = 15 * 60  # "got it" counts for a reminder said up to this long ago (it may come ten minutes early)
LAST: dict = {"key": "", "title": "", "at": 0.0, "start": 0.0}  # the newest reminder (services/day_ahead.py sets it)
SNOOZED: dict[str, float] = {}  # event key -> when its reminder comes back ("remind me in 5 minutes")


def reminded(event: Event) -> None:
    """Remember the reminder just said, for "got it", "remind me in 5 minutes" and "not now". `at` is the clock time
    it was said, since "got it" counts for GOT_IT_AFTER_S after that."""
    LAST.update(key=event.key, title=event.title, at=time.time(), start=event.start)
    day.LAST_SAID.update(kind="calendar", at=time.time())


def recent(now: float | None = None) -> bool:
    """Was a calendar reminder said lately enough for "got it" to mean it?"""
    return bool(LAST["key"]) and (now or time.time()) - LAST["at"] <= GOT_IT_AFTER_S


def done(key: str) -> bool:
    """Did you say "got it" to this event today? (Kept in today's day file, so a restart doesn't remind again.)"""
    return bool(day.said(f"cal:{key}:done"))


def got_it(_args: dict | None = None) -> str:
    """No more reminders for the event just reminded ("got it", "don't remind me again", "not now")."""
    if not recent():
        return "There's no reminder to stop right now."
    day.mark(f"cal:{LAST['key']}:done")
    SNOOZED.pop(LAST["key"], None)
    title = LAST["title"]
    LAST.update(key="", at=0.0)
    return f"Very well, sir. I won't remind you about {title} again."


def _snooze(args: dict) -> str:
    """The reminder just said comes back in `minutes` (5 when not said); at most until the event has started."""
    if not recent():
        raise LookupError("there's no calendar reminder to put off right now")
    minutes = max(1, min(int(args.get("minutes") or 5), 120))
    if LAST["start"] <= time.time():
        raise LookupError(f"{LAST['title']} has already started")
    SNOOZED[LAST["key"]] = min(time.time() + minutes * 60, LAST["start"])  # never after the start: it would be late
    return f"I'll remind you about {LAST['title']} again in {minutes} minute{'s' if minutes != 1 else ''}."


def snooze_due(key: str, now: float) -> bool:
    """Has this event's snooze run out? True once: the snooze is used up by saying it."""
    until = SNOOZED.get(key)
    if until is None or now < until:
        return False
    del SNOOZED[key]
    return True


def muted(title: str) -> bool:
    """Is this event one you asked never to be reminded about? (Every word of a muted name is in the title.)"""
    words = title.lower()
    return any(all(w in words for w in re.findall(r"\w+", str(rule).lower()))
               for rule in config.get("calendar.muted") or [] if str(rule).strip())


def _mute(args: dict) -> str:
    """Never remind me about this event (off=True: remind me again). The name must be in your calendars."""
    title = str(args.get("title") or "").strip().lower()
    if not title:
        raise ValueError("say which event (words of its title)")
    rules = [str(r) for r in config.get("calendar.muted") or []]
    if args.get("off"):
        kept = [r for r in rules if r.lower() != title and not all(w in title for w in re.findall(r"\w+", r.lower()))]
        if kept == rules:
            return f"I wasn't keeping quiet about {title}."
        _save_muted(kept)
        return f"I'll remind you about {title} again."
    now = time.time()
    known = [e.title for e in events(now - 86400, now + 14 * 86400, fresh=True)]
    words = re.findall(r"\w+", title)
    if not any(all(w in t.lower() for w in words) for t in known):
        raise LookupError(f"I don't see {title} in your calendars for the next two weeks")
    if title not in rules:
        _save_muted([*rules, title])
    return f"Very well, sir. No more reminders about {title}. Say \"remind me about {title} again\" to undo it."


def _save_muted(rules: list[str]) -> None:
    """Write calendar.muted and tell the screens, like any setting."""
    from jarvis.actions import builtin  # here: builtin imports day, which imports this file

    config.set_value("calendar.muted", rules)
    for hook in builtin.SETTING_HOOKS:
        hook("calendar.muted", rules)


# ---------- joining ----------

def pick(words: str, now: float | None = None, key: str = "") -> Event | None:
    """The event a join request means: by its key (a reminder's yes), by words of its title, else the one on now or
    the next one with a meeting link. Only events from three hours ago to eighteen hours ahead, not yet over."""
    now = now or time.time()
    found = [e for e in events(now - 3 * 3600, now + 18 * 3600, fresh=True) if e.end >= now or e.start >= now - 600]
    if key:
        return next((e for e in found if e.key == key), None)
    wanted = [w for w in re.findall(r"\w+", (words or "").lower()) if w not in FILLER]
    if wanted:
        found = [e for e in found if all(w in e.title.lower() for w in wanted)]
    found = [e for e in found if e.link and not e.declined]
    on_now = [e for e in found if e.start <= now + 300]  # on now, or about to start
    return (on_now or found or [None])[0]


def join_event(event: Event, now: float | None = None) -> str:
    """Open the event's meeting link in its calendar's profile; on Meet, turn the mic and camera off (when
    calendar.join_muted) and press Join. Well before the start, the page is only opened."""
    from jarvis.actions import browser, calls  # here: calls imports the browser parts, heavy at import time

    now = now or time.time()
    if not event.link:
        raise LookupError(f"your {event.title} has no meeting link in the calendar")
    where = profile_label(event.profile)
    browser._open({"url": event.link, "new_tab": True, **({"profile": event.profile} if event.profile else {})})
    in_where = f" in your {where} profile" if where else ""
    if "meet.google.com" not in event.link:  # Zoom, Teams, Webex: their page hands over to their own app
        return f"Opened the link for {event.title}{in_where}; that meeting joins in its own page or app."
    if event.start - now > JOIN_EARLY_S:
        return (f"Opened {event.title}{in_where}. It starts at {_clock(event.start)}; say \"join the call\" when "
                "you're ready.")
    profile, tab = browser.CURRENT["profile"], browser.CURRENT["tab"]
    if not calls._shows(profile, tab, "join", 15):
        return f"Opened {event.title}{in_where}, but I can't see its Join button yet."
    if config.get("calendar.join_muted"):
        for op in ("mute", "camera_off"):  # before Join, so you never walk in with the mic open
            try:
                calls._call({"op": op})
            except Exception as error:  # a page without the button (a phone-only room): join anyway
                logger.info("join %s: %s", op, error)
    said = calls._join(profile, tab)
    return f"{said} ({event.title}{in_where}" + (", mic and camera off)" if config.get("calendar.join_muted")
                                                 else ")")


def _join(args: dict) -> str:
    """calendar.join: the event by key or words, joined (or why not)."""
    which = str(args.get("which") or "").strip()
    event = pick(which, key=str(args.get("key") or ""))
    if event is None:
        if not has_addresses():
            raise LookupError("no calendar is connected: add its secret iCal address in Settings, Day")
        raise LookupError(f"I don't see {'a ' + which if which else 'a meeting'} with a link on your calendars "
                          "right now")
    return join_event(event)


def _agenda(args: dict) -> str:
    """calendar.agenda: today, tomorrow or the next event; without any address, Chrome's Calendar page is read."""
    which = str(args.get("day") or "today").lower()
    if which not in ("today", "tomorrow", "next"):
        raise ValueError("day must be today, tomorrow or next")
    text = agenda_text(which)
    if text:
        return text
    from jarvis.actions import web_skills  # here: no address, the old way (the page in Chrome)

    # Calendar's own pages: the day view for today, the agenda (the coming events) for tomorrow and next
    return web_skills._page({"site": "calendar", "name": "today" if which == "today" else "agenda"})


register(Spec(kind="calendar.agenda", title="What's on your calendars (today, tomorrow, the next event)",
              risk="read", run=_agenda, describe=lambda a: f"read your calendar for {a.get('day') or 'today'}",
              args={"day": "today | tomorrow | next"}, example={"day": "today"}))
register(Spec(kind="calendar.join", title="Join a calendar meeting (its link, in its calendar's profile)",
              risk="change", run=_join,
              describe=lambda a: f"join {a.get('which') or 'your meeting'} from your calendar",
              args={"which": "optional: words of the event's title (blank: the meeting on now or next)",
                    "key": "optional: the event's key (a reminder's yes)"},
              example={"which": "no-such-meeting-xyz"}))  # names no event: the example joins nothing
register(Spec(kind="calendar.mute", title="Never remind me about a calendar event (or again)", risk="change",
              run=_mute, describe=lambda a: f"{'start' if a.get('off') else 'stop'} reminding you about "
              f"{a.get('title', 'that event')}",
              args={"title": "words of the event's title", "off": "true: remind me about it again"},
              example={"title": "no-such-event-xyz", "off": True}))
register(Spec(kind="calendar.snooze", title="Remind me about that calendar event again in a few minutes",
              risk="change", run=_snooze, describe=lambda a: f"remind you again in {a.get('minutes') or 5} minutes",
              args={"minutes": "how many minutes (default 5)"}, example={"minutes": 5}))
register(Spec(kind="calendar.got_it", title="Got it: no more reminders for the calendar event just said",
              risk="change", run=got_it, describe=lambda a: "stop reminding you about that event", example={}))
