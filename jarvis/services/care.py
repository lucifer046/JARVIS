"""Care and reflection (v1.36 parts 12-16, D198): Jarvis looking after you, not only after the machine.

    await care.check(conv, away)          # services/proactive.py, every look (30 s)
    care.known_cause(message)             # part 12, used by proactive's "failing" kind
    care.sleep_week(files)                -> (5.4, "Saturday")   # part 13, from day files
    care.meal_times(files)                -> [790, 1230]          # part 14: usual meals, minutes after midnight
    care.review(this, last, done, coming) -> (line, facts, page)  # part 15: the week in a few words
    care.leaving_note("power.action", {"op": "shutdown"}, [])     # part 16: "Before you go, sir: …" ('' = nothing)

Part 12, failure with a fix (kind `failing`): a failed action's message matched against KNOWN. The cause is said
instead of "that's failed three times", and a fix that is itself a gate action is offered yes / no.

Part 13, the sleep estimate (kind `sleep`): once a week, on your first morning at the PC from Monday on (after the
greeting): "About five and a half hours a night this week, sir. Your best was Saturday night." Said only when the
average of the last seven nights is under proactive.sleep_hours (7), and only with at least three nights known.
The nights come from the day files (actions/day.active): a pause of REST_S or more that began in the evening or the
night and ended in the morning is a night's sleep (the longest one that day). A day you were up through the small
hours with no such pause is an all-nighter and counts as zero; a day with neither is not known and left out. It is
an estimate from when the PC was used, nothing more.

Part 14, meals and eyes (kind `care`):
  meals  half an hour past your usual lunch or dinner time, when you haven't stepped away for 20 minutes since well
         before it: "It's past one and you haven't stepped away since ten, sir. Lunch?" Once per meal a day. The
         usual times are learned from the day files: on each of the last two weeks' days, the longest pause of 20
         minutes to 2 hours that began 11:00-16:00 (lunch) or 18:00-23:00 (dinner); a meal time needs MEAL_DAYS such
         days, and is their median start. proactive.meal_hours ("13:00", "20:30") replaces what was learned.
  eyes   the 20-20-20 rule, off by default: every proactive.eyes_minutes (0 = off) at the PC without stepping away,
         "Look at something far away for twenty seconds, sir." Stale at once if it can't be said (never in a summary).

Part 15, the weekly review (kind `review`): on Sunday, your first look at the PC from 18:00: "This week, sir: twenty
hours of work and nine of study, two more of study than last week. Four coding tasks done. Next week: DBMS exam on
Wednesday." Worded by Haiku when the brain is on (the written line when it isn't, or the reply is odd); the longer
version goes to the Chat page. The totals are the day files' (the last seven days against the seven before); coding
tasks are the prompts Jarvis sent to coding agents this week that got an answer (agents.json: only what went through
Jarvis); next week is study.upcoming(7), in your own words.

Part 16, before you leave (kind `leaving`): when you ask Jarvis to shut down, restart, sleep or lock, the gate asks
leaving_note() first (gate.before_leaving, set in main.py) and says it before the yes-or-no question ("Before you
go, sir: Codex in Jarvis is still working. Shut down the computer?"); a shutdown that would count down asks instead,
so you can say no; a lock (it runs at once) says it as it locks. What counts: a coding agent working or waiting for
your answer, a screen share still on, a WhatsApp message still waiting for your yes (an open gate question), and,
for shutdown, restart and sleep, reminders still due today (they don't ring while the PC is off). A lock you make
yourself (a key, not Jarvis) is seen by the watcher at its next look and the same note is said, with the phone's
"Jarvis has an alert"; a lock that comes after you left (idle) says nothing.
"""

import asyncio
import random
import re
import time
from datetime import date, datetime, timedelta

from jarvis.actions import agent_jobs, agents, day, share, study
from jarvis.actions.registry import Action
from jarvis.core import config, log
from jarvis.hands import hyprland, timers
from jarvis.services import delivery

logger = log.get("care")


def _on(kind: str) -> bool:
    """Is this proactive kind switched on (and the proactive Jarvis at all)?"""
    return bool(config.get("routines.proactive")) and kind in (config.get("proactive.kinds") or [])


# ---------- part 12: failure with a fix ----------

# (words in the failed action's message, what Jarvis says, the fix: an action offered with yes / no, or None)
KNOWN = [
    (re.compile(r"Open Browser Use isn't installed|can't control Chrome", re.IGNORECASE),
     "That keeps failing because Chrome's control extension, Open Browser Use, isn't installed in that profile, "
     "sir. Install it there, or ask me to use another profile.", None),
    (re.compile(r"profile .* isn't connected|extension isn't connected", re.IGNORECASE),
     "That keeps failing because Chrome isn't open in that profile, sir, so its extension can't answer.", None),
    (re.compile(r"WhatsApp isn't open|WhatsApp isn't set up", re.IGNORECASE),
     "That keeps failing because WhatsApp isn't open, sir. Shall I open it?", Action("app.open", {"name": "WhatsApp"},
                                                                                     "proactive")),
    (re.compile(r"no internet|can't be reached|name resolution", re.IGNORECASE),
     "That keeps failing because the internet seems to be down, sir. It isn't the command itself.", None),
    (re.compile(r"usage limit|is resting", re.IGNORECASE),
     "That keeps failing because my brain is resting after its usage limit, sir. The instant commands still work.",
     None),
]


def known_cause(message: str) -> tuple[str, Action | None] | None:
    """(the line, the fix or None) for a failure whose message Jarvis recognises; None for any other."""
    return next(((line, fix) for pattern, line, fix in KNOWN if pattern.search(message)), None)


async def offer_fix(conv, watch, now: float) -> None:
    """Ask, yes or no, whether to run the fix in watch.fix (the gate holds it until you answer); held as a plain
    line when you can't answer now. `watch` is proactive's Watch (its fix, last_nudge and said_at)."""
    fix, question = watch.fix
    watch.fix = ()
    watch.last_nudge = watch.said_at["failing"] = now
    if await delivery.why_not(conv):
        await delivery.deliver(conv, delivery.Item("failing", question.split(" Shall I")[0], "normal", keep_s=600))
        return
    await conv.report(conv.gate.ask([fix], question, "proactive", "an action failed three times (D198 part 12)"))


# ---------- part 13: the sleep estimate ----------

REST_S = 2 * 3600  # a pause this long away from the PC can be a night (day.active keeps shorter ones too)
NIGHT_MAX_S = 16 * 3600  # longer than this the PC was just off (a trip, a weekend away): not a night
NIGHT_FROM, NIGHT_UNTIL = 18, 8  # a night's rest begins between 18:00 and 08:00 ...
WAKE_FROM, WAKE_UNTIL = 3, 16  # ... and ends between 03:00 and 16:00 (an evening out is not a night)
SMALL_HOURS = 5  # at the PC before 05:00 (rests kept from then on) with no night's rest that day = up all night
NIGHTS, NIGHTS_MIN = 7, 3  # the last seven nights; fewer than three known says nothing
SAY_FROM, SAY_UNTIL = 5, 14  # said in the morning only (a week's sleep is a morning thing, not a midnight one)
NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
           "thirteen", "fourteen", "fifteen", "sixteen")
LINES = ["About {hours} a night this week, sir. Your best was {best} night.",
         "You've averaged about {hours} of sleep a night this week, sir. {best} night was the best of it.",
         "Roughly {hours} a night this week, by my count, sir. Your longest was {best} night."]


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


def hours_words(hours: float) -> str:
    """5.4 -> 'five and a half hours'; 6.1 -> 'six hours'; 0.9 -> 'one hour' (to the nearest half hour)."""
    whole, half = divmod(round(hours * 2), 2)
    if not whole:
        return "half an hour" if half else "no sleep"
    return f"{NUMBERS[min(whole, len(NUMBERS) - 1)]}{' and a half' if half else ''} hour" + \
        ("s" if whole > 1 or half else "")


def _said_this_week(today: date) -> bool:
    """Was the sleep line looked at already this week (Monday on)? Today's file, then this week's earlier ones."""
    return bool(day.said("sleep")) or any((found.get("said") or {}).get("sleep") for found in day.past(today.weekday()))


def _greeted(now: float) -> bool:
    """The morning greeting is out of the way: said a minute ago, or not coming at all (a briefing time is set, or
    the greeting is switched off or quieted)."""
    greeting = day.said("greeting")
    if greeting:
        return now - greeting >= 60
    return bool(config.clock("routines.briefing_at")) or not _on("greeting") or day.quiet_today("greeting")


async def sleep_check(conv, away: bool, now: float | None = None) -> None:
    """Once a week, in the morning at the PC: the week's sleep, when it is under proactive.sleep_hours."""
    now = now or time.time()
    moment = datetime.fromtimestamp(now)
    if away or not SAY_FROM <= moment.hour < SAY_UNTIL:
        return
    if not _greeted(now) or _said_this_week(moment.date()):
        return
    day.mark("sleep", now)  # looked at this week, said or not: the week is not worked out again
    files = [day.today(), *await asyncio.get_running_loop().run_in_executor(None, day.past, NIGHTS - 1)]
    found = sleep_week(files)
    if found is None or found[0] >= float(config.get("proactive.sleep_hours") or 7):
        return
    hours = hours_words(found[0])
    line = random.choice(LINES).format(hours=hours, best=found[1])
    await delivery.deliver(conv, delivery.Item("sleep", line, "normal", brief=f"about {hours} of sleep a night "
                                               "this week", keep_s=6 * 3600), away)


# ---------- part 14: meals and eyes ----------

AWAY_GAP_S = 15 * 60  # a gap this long between looks at you = about 20 minutes away (the first 5 still minutes count
#                       as here), so day.active keeps it as a rest: a meal, a night, anything in between
MEAL_MAX_S = REST_S  # a pause shorter than a night's: a meal (a night's rest is 2 hours or more)
MEAL_WINDOWS = ((11, 16), (18, 23))  # when a lunch and a dinner begin
MEAL_DAYS, MEAL_LOOK_DAYS = 5, 14  # a usual meal time needs five days of the last fourteen
MEAL_LATE_S = 30 * 60  # said this long past the usual time ...
MEAL_UNTIL_S = 3 * 3600  # ... and not any more after this long (it's too late to remind you)
MEAL_EARLY_S = 90 * 60  # a break that ended this long before the usual time (an early lunch) counts as the meal
EYES_KEEP_S = 60  # the eye reminder held at a bad moment is stale after a minute
MEAL_LINES = ["It's past {now} and you haven't stepped away since {since}, sir. {Meal}?",
              "Sir, you've been at it since {since}, and it's past {now}. {Meal}, perhaps?",
              "It's gone {now}, sir, and no break since {since}. Time for {meal}?"]
EYES_LINES = ["Look at something far away for twenty seconds, sir.",
              "Twenty seconds on something far away, sir. Your eyes will thank you.",
              "Eyes off the screen for twenty seconds, sir. Something distant, please."]
# in memory: the eye reminder counts from eyes_from (the last away, or the last reminder); meals = (its day and
# setting, the usual meal times) so the day files are read once a day
# part 16: here = you were at the PC at the last look; noted_at = the last lock Jarvis itself made (and noted)
CARE: dict = {"eyes_from": 0.0, "meals": (None, []), "here": False, "noted_at": 0.0}


def _minutes(moment: float) -> int:
    """A timestamp as minutes after midnight."""
    found = datetime.fromtimestamp(moment)
    return found.hour * 60 + found.minute


def meal_times(files: list[dict]) -> list[int]:
    """Your usual meal times (minutes after midnight): proactive.meal_hours when set, else learned from these day
    files' rests (the longest pause in each meal window per day; the median start of at least MEAL_DAYS days)."""
    if written := config.get("proactive.meal_hours") or []:
        found = []
        for text in written:
            try:
                clock = datetime.strptime(str(text).strip(), "%H:%M")
            except ValueError:
                continue  # a time that isn't HH:MM is left out
            found.append(clock.hour * 60 + clock.minute)
        return sorted(found)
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


def clock_words(moment: float) -> str:
    """13:10 -> 'one'; 10:40 -> 'half past ten' (to the nearest half hour, on a twelve-hour clock)."""
    found = datetime.fromtimestamp(moment)
    halves = round((found.hour * 60 + found.minute) / 30)
    hour, half = divmod(halves, 2)
    words = NUMBERS[(hour % 12) or 12]
    return f"half past {words}" if half else words


def meal_due(now: float, times: list[int]) -> tuple[int, str] | None:
    """(the meal time, its line) when one is due now and not said today; None otherwise."""
    today = day.today()
    midnight = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    # you were last back at the PC after a break (or first here today) at `since`
    ends = [end for _start, end in today.get("rests") or []]
    since = max([*ends, today.get("active_from") or 0])
    for minute in times:
        usual = midnight + minute * 60
        if not usual + MEAL_LATE_S <= now < usual + MEAL_UNTIL_S or day.said(f"meal:{minute}"):
            continue
        if not since or since >= usual - MEAL_EARLY_S:
            continue  # a break near the meal time (you ate), or here only since then: nothing to say
        meal = "lunch" if minute < 17 * 60 else "dinner"
        line = random.choice(MEAL_LINES).format(now=NUMBERS[(datetime.fromtimestamp(now).hour % 12) or 12],
                                                since=clock_words(since), meal=meal, Meal=meal.capitalize())
        return minute, line
    return None


async def care_check(conv, away: bool, now: float | None = None) -> None:
    """Meals at their usual time; the eye reminder every proactive.eyes_minutes (when it isn't 0)."""
    now = now or time.time()
    if away or not CARE["eyes_from"]:
        CARE["eyes_from"] = now  # stepping away rests the eyes; the first look starts the count
    if away:
        return
    # the usual times are worked out once a day (or again when you change proactive.meal_hours)
    key = (date.fromtimestamp(now), tuple(config.get("proactive.meal_hours") or []))
    if CARE["meals"][0] != key:
        files = await asyncio.get_running_loop().run_in_executor(None, day.past, MEAL_LOOK_DAYS)
        CARE["meals"] = (key, meal_times(files))
    if found := meal_due(now, CARE["meals"][1]):
        minute, line = found
        day.mark(f"meal:{minute}", now)
        await delivery.deliver(conv, delivery.Item("care", line, "normal", keep_s=1800), away)
    eyes = int(config.get("proactive.eyes_minutes") or 0)
    if eyes > 0 and now - CARE["eyes_from"] >= eyes * 60:
        CARE["eyes_from"] = now
        await delivery.deliver(conv, delivery.Item("care", random.choice(EYES_LINES), "normal",
                                                   keep_s=EYES_KEEP_S), away)


# ---------- part 15: the weekly review ----------

REVIEW_DAY, REVIEW_FROM = 6, 18  # Sunday (Monday = 0), from 18:00
REVIEW_AHEAD = 7  # "next week" = what is due in the next seven days
REVIEW_NAMED = 2  # deadlines named aloud (the Chat page has them all)
DATED = re.compile(r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|"
                   r"dec)[a-z]*\b|\btoday\b|\btomorrow\b", re.IGNORECASE)


def _count(n: int) -> str:
    """3 -> 'three'; 21 -> '21' (words up to sixteen, digits after)."""
    return NUMBERS[n] if 0 <= n < len(NUMBERS) else str(n)


def _hours_of(seconds: float, noun: str = "") -> str:
    """7600 -> 'two hours'; 1200 -> 'under an hour' (whole hours: a week's total doesn't need minutes)."""
    hours = round(seconds / 3600)
    if not hours:
        return f"under an hour{noun}"
    return f"{_count(hours)} hour{'s' if hours != 1 else ''}{noun}"


def _total(files: list[dict], kind: str) -> float:
    """Seconds of work / study in these day files."""
    return sum(float(found.get(kind) or 0) for found in files)


def _due_words(item: dict) -> str:
    """'DBMS exam on Wednesday'; your words as they are when they already say when."""
    text = str(item["text"]).strip()
    return text if DATED.search(text) else f"{text} on {datetime.fromtimestamp(item['valid_until']).strftime('%A')}"


def review(this: list[dict], last: list[dict], done: int, coming: list[dict]) -> tuple[str, str, str]:
    """(the written line, the facts for Haiku, the Chat page's longer version) for a week of day files against the
    week before, `done` coding tasks answered, and the deadlines `coming`."""
    work, study_s = _total(this, "work"), _total(this, "study")
    known_last = any(found for found in last)  # no day files last week: no comparison
    last_work, last_study = _total(last, "work"), _total(last, "study")
    # "twenty hours of work and nine of study": the second "hours" is left out when it is plural
    line = f"This week, sir: {_hours_of(work, ' of work')} and {_hours_of(study_s).replace(' hours', '')} of study"
    change = round((study_s - last_study) / 3600)
    if known_last and change:
        line += f", {_count(abs(change))} {'more' if change > 0 else 'less'} of study than last week"
    line += "."
    if done:
        line += f" {_count(done).capitalize()} coding task{'s' if done != 1 else ''} done."
    if coming:
        line += " Next week: " + " and ".join(_due_words(item) for item in coming[:REVIEW_NAMED]) + "."
    facts = (f"A weekly review for the user. This week: {_hours_of(work)} of work, {_hours_of(study_s)} of study."
             + (f" Last week: {_hours_of(last_work)} of work, {_hours_of(last_study)} of study." if known_last else "")
             + (f" Coding tasks done: {done}." if done else "")
             + (" Due next week: " + "; ".join(_due_words(item) for item in coming[:REVIEW_NAMED]) + "."
                if coming else ""))
    then = f" (last week {round(last_work / 3600)} h)" if known_last else ""
    page = "\n".join([
        "Your week:",
        f"- Work: {round(work / 3600)} h" + then,
        f"- Study: {round(study_s / 3600)} h" + (f" (last week {round(last_study / 3600)} h)" if known_last else ""),
        f"- Coding tasks done through Jarvis: {done}",
        *(["- Coming up:", *(f"  - {_due_words(item)}" for item in coming)] if coming else ["- Nothing due next week"]),
    ])
    return line, facts, page


async def review_check(conv, away: bool, now: float | None = None) -> None:
    """Sunday evening, once: the week in a few words (the longer version on the Chat page)."""
    now = now or time.time()
    moment = datetime.fromtimestamp(now)
    if away or moment.weekday() != REVIEW_DAY or moment.hour < REVIEW_FROM or day.said("review"):
        return
    day.mark("review", now)
    loop = asyncio.get_running_loop()
    past = await loop.run_in_executor(None, day.past, 13)
    week_start = (moment - timedelta(days=6)).strftime("%Y-%m-%d 00:00")
    sent = await loop.run_in_executor(None, agent_jobs.prompts_since, week_start)
    coming = await loop.run_in_executor(None, study.upcoming, REVIEW_AHEAD)
    line, facts, page = review([day.today(), *past[:6]], past[6:13], sum(1 for p in sent if p.get("answer")), coming)
    conv.bus.publish("answer", text=page)  # the longer version, on the Chat page
    words = await delivery.polish(facts, line)
    await delivery.deliver(conv, delivery.Item("review", words, "normal", brief="your weekly review (on the Chat "
                                               "page)", keep_s=6 * 3600), away)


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
    """The gate's hook (gate.before_leaving): 'Before you go, sir: …' or '' (the kind is off, or nothing is on)."""
    if kind == "session.lock":
        CARE["noted_at"] = time.time()  # the watcher will see this lock: it was Jarvis's, already noted
    if not _on("leaving"):
        return ""
    facts = leaving_facts(kind, args, waiting)
    return f"Before you go, sir: {_joined(facts)}." if facts else ""


async def leaving_check(conv, away: bool, now: float | None = None) -> None:
    """A lock you made yourself: here at the last look, locked now (and Jarvis didn't lock it) -> the note, said
    at once (you may still be in the room) and the phone's alert title."""
    now = now or time.time()
    was_here, CARE["here"] = CARE["here"], not away
    if not (was_here and away) or now - CARE["noted_at"] < NOTED_S:
        return
    loop = asyncio.get_running_loop()
    if not await loop.run_in_executor(None, hyprland.locked):
        return  # away for another reason (five still minutes, the screensaver): not a leaving moment
    waiting = [p.actions[0].kind for p in conv.gate.pending.values() if p.actions]  # the gate's open questions
    facts = await loop.run_in_executor(None, leaving_facts, "session.lock", {}, waiting)
    if facts:
        conv.bus.publish("nudge_phone", title=delivery.ALERT_TITLE)
        await delivery.deliver(conv, delivery.Item("leaving", f"Before you go, sir: {_joined(facts)}.", "urgent",
                                                   keep_s=600))


# ---------- the look ----------

async def check(conv, away: bool, now: float | None = None) -> None:
    """Every look: keep the rests (when you are here), then each part on its own kind; one failing never stops the
    others."""
    now = now or time.time()
    if not away:
        day.active(now, AWAY_GAP_S)  # parts 13-14's data, whatever the switches say (times only, in the day file)
    for kind, part in (("sleep", sleep_check), ("care", care_check), ("review", review_check),
                       ("leaving", leaving_check)):
        if _on(kind):
            try:
                await part(conv, away, now)
            except Exception as error:  # a bad look at one part must never stop the watcher
                logger.warning("care %s: %s", kind, error)
