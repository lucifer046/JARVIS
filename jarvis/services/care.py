"""Care and reflection (v1.36 parts 13-16, D198; D325): the facts the mind uses to look after you, and the note
before you leave.

    care.sleep_week(files)                -> (5.4, "Saturday")   # from day files: average hours a night, best night
    care.meal_times(files)                -> [790, 1230]          # usual meal breaks, minutes after midnight
    care.leaving_note("power.action", {"op": "shutdown"}, [])     # "Before you go, sir: …" ('' = nothing)
    await care.check(conv, away)          # services/proactive.py, every look (30 s)

Since D325 nothing here decides to speak: when to mention sleep, a meal, a break or the week is the mind's choice
(services/mind.py), from these facts in its report (services/senses.py).

The sleep estimate: the nights come from the day files (actions/day.active keeps every pause of AWAY_GAP_S or more
as a rest): a pause of REST_S or more that began in the evening or the night and ended in the morning is a night's
sleep (the longest one that day). A day you were up through the small hours with no such pause is an all-nighter
(zero); a day with neither is not known. At least NIGHTS_MIN known nights of the last seven. It is an estimate from
when the PC was used, nothing more.

Meals: on each of the last two weeks' days, the longest pause of 20 minutes to 2 hours that began 11:00-16:00
(lunch) or 18:00-23:00 (dinner); a usual meal time needs MEAL_DAYS such days, and is their median start.

Before you leave (part 16): when you ask Jarvis to shut down, restart, sleep or lock, the gate asks leaving_note()
first (gate.before_leaving, set in main.py) and says it before the yes-or-no question ("Before you go, sir: Codex in
Jarvis is still working. Shut down the computer?"). It is part of YOUR request, so it stays exact. What counts: a
coding agent working or waiting for your answer, a screen share still on, a WhatsApp message still waiting for your
yes, and, for shutdown, restart and sleep, reminders still due today. A lock you make yourself (a key, not Jarvis)
is seen at the next look and noticed for the mind (urgent, with the phone's "Jarvis has an alert").
"""

import asyncio
import time
from datetime import date, datetime, timedelta

from jarvis.actions import agents, day, share
from jarvis.core import config, log
from jarvis.hands import desktop, timers
from jarvis.services import delivery

logger = log.get("care")


CARE: dict = {"here": False, "noted_at": 0.0}  # at the PC at the last look; when Jarvis last noted a lock itself
NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")


def _count(n: int) -> str:
    """3 -> 'three' (numbers to twelve in words, then digits)."""
    return NUMBERS[n] if 0 <= n < len(NUMBERS) else str(n)


# ---------- part 13: the sleep estimate ----------

REST_S = 2 * 3600  # a pause this long away from the PC can be a night (day.active keeps shorter ones too)
NIGHT_MAX_S = 16 * 3600  # longer than this the PC was just off (a trip, a weekend away): not a night
NIGHT_FROM, NIGHT_UNTIL = 18, 8  # a night's rest begins between 18:00 and 08:00 ...
WAKE_FROM, WAKE_UNTIL = 3, 16  # ... and ends between 03:00 and 16:00 (an evening out is not a night)
SMALL_HOURS = 5  # at the PC before 05:00 (rests kept from then on) with no night's rest that day = up all night
NIGHTS, NIGHTS_MIN = 7, 3  # the last seven nights; fewer than three known is no estimate


def night_of(found: dict) -> float | None:
    """Hours slept in the night that ended on this day file's day; 0 for an all-nighter; None when unknown."""
    nights = []
    for start, end in found.get("rests") or []:
        began, woke = datetime.fromtimestamp(start).hour, datetime.fromtimestamp(end).hour
        evening_or_night = began >= NIGHT_FROM or began < NIGHT_UNTIL
        if REST_S <= end - start <= NIGHT_MAX_S and evening_or_night and WAKE_FROM <= woke < WAKE_UNTIL:
            nights.append((end - start) / 3600)
    if nights:
        return max(nights)
    # at the PC in the small hours (the rests kept from then on) and no rest afterwards that morning: you didn't
    # sleep. A day whose rests were kept only from later on (a day file from before part 13, or Jarvis started in
    # the afternoon) can't tell, and is not a zero
    since = found.get("active_from")
    return 0.0 if since and datetime.fromtimestamp(since).hour < SMALL_HOURS else None


def sleep_week(files: list[dict]) -> tuple[float, str] | None:
    """(average hours a night, the weekday the best night began) over these day files (each with its "date");
    None with fewer than NIGHTS_MIN known nights."""
    known = [(hours, found["date"]) for found in files if found.get("date") and (hours := night_of(found)) is not None]
    if len(known) < NIGHTS_MIN:
        return None
    began = date.fromisoformat(max(known)[1]) - timedelta(days=1)  # the night that ended on Sunday began on Saturday
    return sum(hours for hours, _ in known) / len(known), began.strftime("%A")


# ---------- part 14: meals ----------

AWAY_GAP_S = 15 * 60  # a gap this long between looks at you = about 20 minutes away (the first 5 still minutes count
#                       as here), so day.active keeps it as a rest: a meal, a night, anything in between
MEAL_MAX_S = REST_S  # a pause shorter than a night's: a meal (a night's rest is 2 hours or more)
MEAL_WINDOWS = ((11, 16), (18, 23))  # when a lunch and a dinner begin
MEAL_DAYS, MEAL_LOOK_DAYS = 5, 14  # a usual meal time needs five days of the last fourteen


def _minutes(moment: float) -> int:
    """A timestamp as minutes after midnight."""
    found = datetime.fromtimestamp(moment)
    return found.hour * 60 + found.minute


def meal_times(files: list[dict]) -> list[int]:
    """Your usual meal times (minutes after midnight), learned from these day files' rests (the longest pause in
    each meal window per day; the median start of at least MEAL_DAYS days)."""
    learned = []
    for first, last in MEAL_WINDOWS:
        starts = []
        for one in files:
            pauses = [(end - start, start) for start, end in one.get("rests") or []
                      if AWAY_GAP_S <= end - start < MEAL_MAX_S and first <= datetime.fromtimestamp(start).hour < last]
            if pauses:
                starts.append(_minutes(max(pauses)[1]))
        if len(starts) >= MEAL_DAYS:
            starts.sort()
            learned.append(starts[len(starts) // 2])
    return learned


# ---------- v1.48 (F511): how long you have really been on ----------

STOP_DAYS, STOP_MIN = 14, 3  # the usual time to stop: from the nights of the last two weeks, three at least


def on_since(today: dict, yesterday: dict, now: float) -> float | None:
    """When you were last back from a real break (a pause of AWAY_GAP_S or more, the day files' rests), across
    midnight: yesterday's rests count too. F511 (12-21 03:30): "at the PC" restarted after every 5 still minutes and
    today's totals at midnight, so five hours on since the evening looked like a few minutes. None when no break is
    known in the two days (then the session began before what the files keep)."""
    ends = [end for start, end in (yesterday.get("rests") or []) + (today.get("rests") or [])
            if end - start >= AWAY_GAP_S and end <= now]
    return float(max(ends)) if ends else None


def usual_stop(files: list[dict]) -> int | None:
    """Your usual time to stop for the night, as minutes after midnight (the median start of the nights in these day
    files: a rest of REST_S or more that began in the evening or the night); None with fewer than STOP_MIN nights."""
    starts = []
    for found in files:
        for start, end in found.get("rests") or []:
            began = datetime.fromtimestamp(start)
            if REST_S <= end - start <= NIGHT_MAX_S and (began.hour >= NIGHT_FROM or began.hour < NIGHT_UNTIL):
                minutes = _minutes(start)
                starts.append(minutes + 24 * 60 if began.hour < NIGHT_UNTIL else minutes)  # 01:30 is after 23:00
    if len(starts) < STOP_MIN:
        return None
    starts.sort()
    return starts[len(starts) // 2] % (24 * 60)


# ---------- part 16: before you leave ----------

POWER_OFF = ("shutdown", "restart", "sleep")  # power.action ops after which reminders can't ring
NOTED_S = 120  # a lock Jarvis made (and noted) this recently is not noted again by the watcher


def _joined(parts: list[str]) -> str:
    """['a', 'b', 'c'] -> 'a, b and c'."""
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def leaving_facts(kind: str, args: dict, waiting: list[str]) -> list[str]:
    """What is still going on as you leave, in a few words each (read only: agents, the share, timers)."""
    facts = []
    # agents counted by (name, what it is doing): two sessions in one folder are one phrase, not the same one twice
    doing = {"working": ("is still working", "are still working"),
             "blocked": ("is waiting for your answer", "are waiting for your answer")}
    seen: dict = {}
    for agent in agents.live():
        if agent.status in doing:
            seen[(agent.spoken, agent.status)] = seen.get((agent.spoken, agent.status), 0) + 1
    for (spoken, status), n in seen.items():
        name, _, where = spoken.partition(" in ")
        many = f"{_count(n)} {name} sessions" + (f" in {where}" if where else "")
        facts.append(f"{spoken} {doing[status][0]}" if n == 1 else f"{many} {doing[status][1]}")
    if share.STATE.get("sharing"):
        facts.append("your screen is still being shared")
    if any(k.startswith("whatsapp.") for k in waiting):
        facts.append("a WhatsApp message is still waiting for your yes")
    if kind == "power.action" and str(args.get("op")) in POWER_OFF:
        midnight = datetime.now().replace(hour=23, minute=59, second=59).timestamp()
        due = [t for t in timers.pending() if t.due <= midnight]
        if len(due) == 1:
            facts.append(f"a reminder is due at {datetime.fromtimestamp(due[0].due).strftime('%H:%M')}")
        elif due:
            facts.append(f"{_count(len(due))} reminders are due later today")
    return facts


def leaving_note(kind: str, args: dict, waiting: list[str]) -> str:
    """The gate's hook (gate.before_leaving): 'Before you go, sir: …' or '' (proactive off, or nothing is on)."""
    if kind == "session.lock":
        CARE["noted_at"] = time.time()  # the watcher will see this lock: it was Jarvis's, already noted
    if not config.get("routines.proactive"):
        return ""
    facts = leaving_facts(kind, args, waiting)
    return f"Before you go, sir: {_joined(facts)}." if facts else ""


async def leaving_check(conv, away: bool, now: float | None = None) -> None:
    """A lock you made yourself: here at the last look, locked now (and Jarvis didn't lock it) -> what is still
    going on is noticed for the mind (urgent: you may still be in the room; the phone gets the alert title)."""
    now = now or time.time()
    was_here, CARE["here"] = CARE["here"], not away
    if not (was_here and away) or now - CARE["noted_at"] < NOTED_S:
        return
    loop = asyncio.get_running_loop()
    if not await loop.run_in_executor(None, desktop.locked):
        return  # away for another reason (five still minutes, the screensaver): not a leaving moment
    waiting = [p.actions[0].kind for p in conv.gate.pending.values() if p.actions]  # the gate's open questions
    facts = await loop.run_in_executor(None, leaving_facts, "session.lock", {}, waiting)
    if facts:
        delivery.notice("leaving", f"Before you go, sir: {_joined(facts)}.", True, delivery.ALERT_TITLE)


# ---------- the look ----------

async def check(conv, away: bool, now: float | None = None) -> None:
    """Every look: keep the rests (when you are here: the sleep and meal facts), then notice a lock you made."""
    now = now or time.time()
    if not away:
        day.active(now, AWAY_GAP_S)  # the sleep and meal facts, whatever the switches say (times only, day file)
    if config.get("routines.proactive"):
        try:
            await leaving_check(conv, away, now)
        except Exception as error:  # a bad look must never stop the watcher
            logger.warning("care leaving: %s", error)
