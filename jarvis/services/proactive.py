"""Jarvis speaking up by itself (v1.35, D183): the day watcher, the work-time limit and the proactive nudges.

    asyncio.create_task(proactive.run(conv))     # main.py, next to the routines loop

Every TICK_S (30 s) the watcher looks at the window in front (actions/day.look), decides whether you are at the PC,
adds the time to today's work / study / other totals and publishes a `day` event (web UI, phone). Then at most one
thing is said, in this order:

  system     a low battery, a full disk, a hot CPU (routines.alerts; each once an hour)
  worklimit  15 minutes before the limit, at the limit, then every worktime.repeat_minutes while work is in front;
             at worktime.offer_after_minutes past it, a yes-or-no offer to put the work tabs away (on its own switch,
             worktime.enabled, and never hushed by "not now": the no-cheat rule)
  greeting   your first time at the PC each day after 05:00: the briefing (only when no briefing time is set)
  welcome    back after 20+ minutes away: what came in meanwhile (after an hour, a plain welcome too)
  failing    the same action failed 3 times in 10 minutes
  break      proactive.break_minutes at the PC without a 5-minute pause
  late       still at the PC after 01:00 (once a night)
  habit      D186: an app you first open in the same hour on most days ("Sir, you usually open WhatsApp around
             this time."), when that hour comes and it isn't open yet today; once a day per app
  study      D200: behind your daily study goal (worktime.study_goal_minutes by worktime.study_by): a push with a
             focus session offered, firmer each time (services/study_push.py)
Study mode (v1.37, D203) is looked at on every look too, apart from the nudges and their gap (you asked for it):
warnings when you drift from study, then the distraction put away (study_push.guard, actions/study_mode.py).

What keeps it pleasant (Kayra's proactive agent, made small): at most one nudge every 15 minutes (the work limit and
the system warnings excepted), each kind its own cooldown, never the same words twice within 6 hours, and "not now"
right after a nudge quiets that kind for the day (three times in a week turns it off: actions/day.py). Every line is
written in Jarvis's voice; only the greeting and the welcome, which carry several facts, are worded by Haiku, and a
reply that is not two short plain sentences is replaced by the written line. D198: everything goes out through the
delivery router (services/delivery.py): said now, or held during a call, a share, a film or while you are away and
said afterwards in one summary; the welcome back says what was held while you were away.

Away = the screen is locked, or nothing changed for 5 minutes (window, title, pointer, no Jarvis turn), unless you
are in a call or the window in front is playing something. There is no idle tool on the PC (no hypridle), so a page
read for 5 minutes without touching the mouse counts as away until something changes.
"""

import asyncio
import contextlib
import random
import re
import time
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime

from jarvis.actions import day, inbox, registry, routines, study, study_mode
from jarvis.actions.registry import Action
from jarvis.core import config, log
from jarvis.hands import hyprland, media
from jarvis.services import care, day_ahead, delivery, presence, study_judge, study_push, suggest, watch_jobs

logger = log.get("proactive")
TICK_S = 30  # one look at the window in front (a Hyprland call; Chrome's tabs only when the window changed)
AWAY_S = 5 * 60  # nothing changed this long = away
WARN_S = 15 * 60  # "fifteen minutes left"
GAP_S = 15 * 60  # at most one nudge this often (the work limit and system warnings excepted)
FRESH_S = 6 * 3600  # the same words are not used again within this long
WELCOME_AFTER_S = 20 * 60  # an away this long gets a welcome back when something came in
WELCOME_PLAIN_S = 60 * 60  # ... and a plain one after this long
FAILS, FAIL_WINDOW_S = 3, 10 * 60  # the same action failing this often this quickly
COOLDOWN_S = {"welcome": 3600, "failing": 3600}
# D198: held at a bad moment, these are about "now" and go stale (left out of the summary afterwards)
KEEP_S = {"failing": 600, "break": 600, "habit": 600, "late": 1800, "welcome": 600}
# D186 habits: an app first in front in the same hour on at least HABIT_MIN of the last HABIT_DAYS days (and on at
# least half of the days it was used at all) is a habit; a few days of the same start are enough to notice it
HABIT_DAYS, HABIT_MIN = 14, 4
GREET_FROM, LATE_HOURS = 5, range(1, 5)  # the greeting from 05:00; "late" between 01:00 and 05:00
ACTIVITY = {"turn", "heard", "partial", "action", "confirm_done"}  # bus events that mean you are using Jarvis

# Jarvis's own lines (persona "jarvis": calm, courteous, a little dry, "sir" now and then)
LINES = {
    "warn": ["Sir, fifteen minutes of work time left today.", "Fifteen minutes left on today's work, sir.",
             "A quarter of an hour of work time left, sir."],
    "limit": ["Sir, your work time is up. Now you have to study.{due}",
              "That's {limit} of work today, sir. Time to study.{due}",
              "Your work time is over for today, sir. Study now, please.{due}"],
    "again": ["Sir, you're still on work. Your time is up: now you have to study.",
              "Still working, sir? Time's up. Study, please.",
              "{over} past your work limit, sir. Time to study.",
              "Sir, it's study time. The council work can wait until tomorrow."],
    "welcome": ["Welcome back, sir.{news}", "Ah, you're back, sir.{news}", "Good to have you back, sir.{news}"],
    "break": ["You've been at the PC for {span} without a break, sir. Please take a short break.",
              "Sir, that's {span} at the PC without a break. Please take five minutes away from the screen."],
    "late": ["It's past {clock} in the morning, sir. You should go to sleep now.",
             "Sir, it's past {clock} in the morning. Please stop here and sleep.",
             "Sir, you're still up, and it's past {clock} in the morning. It's time to sleep."],
    "habit": ["Sir, you usually open {app} around this time, and it isn't open yet.",
              "You usually have {app} open by now, sir. It isn't open yet."],
    "failing": ["Sir, this has failed {n} times: {what}. Please try asking for it in another way.",
                "{what} has failed {n} times in a row, sir. Please try asking for it in another way."],
}



@dataclass
class Watch:
    """What the watcher remembers between looks (in memory; the day's totals are in actions/day.py)."""
    still: tuple = ()  # (window key, pointer) at the last look
    changed_at: float = field(default_factory=time.time)  # the last time anything changed
    activity_at: float = 0.0  # the last Jarvis turn or answer (from the bus)
    away_since: float | None = None  # set while you are away
    present_since: float = field(default_factory=time.time)  # at the PC since (for breaks)
    back: tuple | None = None  # (away began, away lasted) after you came back: a welcome may be due
    last_nudge: float = 0.0
    said_at: dict = field(default_factory=dict)  # kind -> when it was last said
    words_at: dict = field(default_factory=dict)  # a line's template -> when it was last used
    failures: list = field(default_factory=list)  # (when, action kind, its message) of failed actions
    fix: tuple = ()  # D198 part 12: (the Action that fixes a known failure, the question) to offer
    alerts: dict = field(default_factory=dict)  # routines.alerts' own once-an-hour state
    habits: tuple = ((), ())  # D186: ((date, hour), the habit keys for that hour): worked out once an hour
    page: str = ""  # D198: a long list to show on the Chat page with the next nudge (the welcome's held items)
    left: tuple = ()  # D198 part 11: (app, profile, title) of the window in front when you went away
    lecture_in: tuple = ()  # F253: the window (key) a lecture was last seen playing behind


# ---------- the loop ----------

async def _studying(watch: Watch, seen: day.Seen) -> day.Seen:
    """The window in front, with an "other" one counted as study when a lecture goes with it:
    - F201: a lecture plays behind it (watched together, the Meet call in front): its title or channel has a study
      word (day.lecture_playing);
    - F253 (owner, 11-30 16:00): the call a lecture was seen playing behind stays study while you are in it, though
      the lecture is paused, has ended, or a friend shares theirs: the phone's player then says "Stopped" and the
      call ("Meet - Study / Revision") has no study word of its own, so it counted as other. Only during a call
      (another app on the mic), so a paused video behind any other window is not study.
    - F301 (owner, 12-04, "the study count should be done system wide"): any other window still "other" is judged
      by Claude from its app and title (services/study_judge.py), once per title; day.look() then counts it;
    - F300 (owner, 12-04): during study mode, what study mode counts as study (an app you said is for study, a PDF
      or notes in front) is study in the day's time too; it counted as other, so 4 hours of study showed as none.
    Asked only for "other": work stays work (the limit can't be dodged), and nothing plays is the common case."""
    if seen.kind != "other" or not seen.key:
        return seen
    loop = asyncio.get_running_loop()
    if await loop.run_in_executor(None, _study_mode_study, seen):  # reads study mode's small file
        return replace(seen, kind="study")
    if await loop.run_in_executor(None, day.lecture_playing):
        watch.lecture_in = seen.key
        return replace(seen, kind="study")
    if seen.key == watch.lecture_in and await loop.run_in_executor(None, _in_call):
        return replace(seen, kind="study")
    study_judge.start(seen)  # F301: any app, judged by its title in the background; counted from the next look
    return seen


def _study_mode_study(seen: day.Seen) -> bool:
    """Is study mode on and the window in front study by its rules (an allowed app, a document)? F300."""
    return study_mode.active() and study_mode.counts_as(seen, study_mode.load()) == "study"


def _in_call() -> bool:
    """Is another app on the mic (a call)? False when it can't be told (no PipeWire)."""
    try:
        return media.mic_in_use()
    except (OSError, RuntimeError, ValueError):
        return False


async def run(conv) -> None:
    """The watcher: one look every TICK_S until cancelled at shutdown (main.py)."""
    loop = asyncio.get_running_loop()
    watch = Watch()
    events = conv.bus.subscribe()
    listener = loop.create_task(_listen(events, watch))
    try:
        while True:
            await asyncio.sleep(TICK_S)
            try:
                await tick(conv, watch)
            except Exception as error:  # a bad look must never stop the watcher
                logger.warning("proactive: %s", error)
    finally:
        listener.cancel()
        conv.bus.unsubscribe(events)
        with contextlib.suppress(Exception):
            day.save()


async def _listen(events: asyncio.Queue, watch: Watch) -> None:
    """Jarvis's own events: using Jarvis counts as being here, and failed actions are counted (for "failing")."""
    while True:
        event = await events.get()
        name = event.get("event")
        if name in ACTIVITY and event.get("origin") != "proactive":
            watch.activity_at = time.time()
        if name == "confirm_done" and event.get("answer") in ("yes", "no"):  # D198 part 17, F315: the setup's answer
            suggest.answered(str(event.get("token") or ""), event.get("answer") == "yes")
        if name == "phone_seen":  # D198 part 20: the phone app connected (its home address is kept)
            presence.seen(str(event.get("device") or ""), str(event.get("address") or ""))
        if name == "action" and event.get("status") == "failed" and event.get("origin") != "proactive":
            watch.failures = [f for f in watch.failures if time.time() - f[0] < FAIL_WINDOW_S]
            watch.failures.append((time.time(), str(event.get("kind", "")), str(event.get("message", ""))))


async def tick(conv, watch: Watch, now: float | None = None) -> None:
    """One look: count the time, publish today's numbers, then say at most one thing."""
    loop = asyncio.get_running_loop()
    now = now or time.time()
    seen = await _studying(watch, await loop.run_in_executor(None, day.look))  # Hyprland (and Chrome's tabs)
    here = await _present(watch, seen, now)
    if here:
        if watch.away_since is not None:  # just came back
            away_for = now - watch.away_since
            watch.away_since, watch.present_since = None, now
            if away_for >= WELCOME_AFTER_S:
                watch.back = (now - away_for, away_for)
        day.add(seen.kind, TICK_S, seen.app)  # "none" (no window in front) is not counted
        # D186: when each app was first in front today (habit learning). F314: not before MORNING_FROM, so
        # working past midnight never teaches "Claude at midnight" (the morning's first look is kept instead)
        hour = datetime.fromtimestamp(now).hour
        if (key := suggest.habit_key(seen)) and hour >= suggest.MORNING_FROM:
            day.first_seen(key, hour)
    elif watch.away_since is None:
        watch.away_since = max(watch.changed_at, watch.activity_at)  # the away began at the last change
        watch.left = (seen.app, seen.profile, seen.key[1] if seen.key else "")  # part 11: what you were on
    conv.bus.publish("day", **day.status())
    await delivery.messages(conv, away=not here)  # D198 part 3 (before the welcome, which counts what was held)
    await watch_jobs.check(conv, away=not here)  # D198 parts 4-8: agents, jobs, battery, Jarvis's health, security
    await day_ahead.check(conv, away=not here)  # D198 parts 9-11: deadlines, the calendar, where you left off
    await care.check(conv, away=not here, now=now)  # D198 parts 13-16: the rests kept, the week's sleep …
    await suggest.check(conv, seen, away=not here, now=now)  # D198 parts 17-19: your morning setup …
    await presence.check(conv, away=not here, now=now)  # D198 part 20: left with the phone, back home
    await study_push.guard(conv, seen, here, now)  # v1.37 (D203): study mode's warnings and put-aways
    if here:
        await _nudge(conv, watch, seen, now)
    await delivery.tick(conv, away=not here)  # D198: a call, a share or a film just ended -> what was held
    # saved after the nudge: what was said today (the limit, the greeting) must survive a restart
    await loop.run_in_executor(None, day.save)


async def _present(watch: Watch, seen: day.Seen, now: float) -> bool:
    """Are you at the PC? Something changed in the last 5 minutes, or a call, or the front window plays."""
    loop = asyncio.get_running_loop()
    # F198: Omarchy's screensaver (class org.omarchy.screensaver) comes up after you've left: it is away, not a
    # new window you opened. Checked before "changed", so the away begins at your last real change.
    if seen.app == "screensaver":
        return False
    pointer = await loop.run_in_executor(None, hyprland.cursor_pos)
    if (seen.key, pointer) != watch.still:
        watch.still, watch.changed_at = (seen.key, pointer), now
    if await loop.run_in_executor(None, hyprland.locked):
        return False
    if now - max(watch.changed_at, watch.activity_at) < AWAY_S:
        return True
    return await loop.run_in_executor(None, _busy_hands_off, seen)  # only after 5 still minutes (pw-dump, D-Bus)


def _busy_hands_off(seen: day.Seen) -> bool:
    """Still at the PC without touching it: in a call, or watching something in the window in front."""
    try:
        if media.mic_in_use():
            return True
        found = re.match(r"Playing in (.+?):", media.now_playing())
    except Exception:  # no PipeWire or no session bus: can't tell, so not here
        return False
    player = found.group(1).lower() if found else ""
    return bool(player) and (player in seen.app.lower() or seen.app.lower() in player)


# ---------- what to say ----------

async def _nudge(conv, watch: Watch, seen: day.Seen, now: float) -> None:
    """At most one thing (system warnings aside): the work limit first, then the proactive kinds by priority."""
    loop = asyncio.get_running_loop()
    on, kinds = bool(config.get("routines.proactive")), set(config.get("proactive.kinds") or [])
    if on and "system" in kinds:
        for text in await loop.run_in_executor(None, routines.alerts, watch.alerts):
            # a battery about to run out is urgent (it cuts through a focus session or a film); disk and heat not
            await _say(conv, watch, "system", text, now, "urgent" if text.startswith("Battery") else "normal")
    announced = day.said("limit_at_s")
    if text := await loop.run_in_executor(None, _worklimit, watch, seen, now):
        if day.said("limit_at_s") != announced:  # the limit itself (not a repeat): also under the phone's bell
            conv.bus.publish("worklimit")
        await _say(conv, watch, "worklimit", text, now)
        return
    if _offer_due(seen):
        await _offer(conv, now)
        return
    if not on or now - watch.last_nudge < GAP_S:
        return
    for kind, make in (("greeting", _greeting), ("welcome", _welcome), ("failing", _failing), ("break", _break),
                       ("late", _late), ("habit", _habit)):
        if kind in kinds and not day.quiet_today(kind) and (text := await make(watch, now)):
            await _say(conv, watch, kind, text, now)
            return
        if kind == "failing" and watch.fix:  # part 12: a known failure with a fix: asked, yes or no
            await care.offer_fix(conv, watch, now)
            return
    if "study" in kinds:  # D200: behind on today's study goal -> a push, with a focus session offered
        await study_push.nudge(conv, watch, seen, now)


async def _say(conv, watch: Watch, kind: str, text: str, now: float, urgency: str = "normal") -> None:
    """Say one nudge through the delivery router (held at a bad moment) and remember it for the gap, the
    cooldowns and "not now"."""
    if kind not in ("worklimit", "system"):
        watch.last_nudge = now
    watch.said_at[kind] = now
    day.LAST_SAID.update(kind=kind, at=time.time())
    logger.info("nudge %s: %s", kind, text)
    if watch.page:
        conv.bus.publish("answer", text=watch.page)
        watch.page = ""
    await delivery.deliver(conv, delivery.Item(kind, text, urgency, keep_s=KEEP_S.get(kind, 0)))


def _line(watch: Watch, name: str, now: float, **facts) -> str:
    """One of Jarvis's lines for `name`, not used in the last 6 hours, with the facts filled in."""
    options = LINES[name]
    fresh = [o for o in options if now - watch.words_at.get(o, 0) > FRESH_S] or options
    chosen = random.choice(fresh)
    watch.words_at[chosen] = now
    text = chosen.format(**facts)
    return text[:1].upper() + text[1:]  # "{over} past …" starts with a number word


# ---------- the work limit ----------

def _due() -> str:
    """' Next up: DBMS exam, on Friday.' from the study deadlines, or ''."""
    soon = study.upcoming(7)
    if not soon:
        return ""
    when = datetime.fromtimestamp(soon[0]["valid_until"])
    days = (when.date() - datetime.now().date()).days
    on = {0: "today", 1: "tomorrow"}.get(days, f"on {when:%A}")
    return f" Next up: {soon[0]['text']}, {on}."


def _worklimit(watch: Watch, seen: day.Seen, now: float) -> str | None:
    """The ladder's next line, or None. Once-a-day steps are marked in today's file, so a restart repeats none."""
    found = day.status()
    if not found["on"]:
        return None
    left = found["limit_s"] - found["work_s"]
    if 0 < left <= WARN_S and found["limit_s"] > WARN_S and not day.said("warned"):
        day.mark("warned", now)
        return _line(watch, "warn", now)
    if left > 0:
        return None
    if day.said("limit_at_s") < found["limit_s"]:  # this limit (or the one after a snooze) is not said yet
        day.mark("limit_at_s", found["limit_s"])  # the limit it was said at, in seconds
        day.mark("reminded", now)
        return _line(watch, "limit", now, limit=day.spoken(found["limit_s"]), due=_due())
    repeat = max(1, int(config.get("worktime.repeat_minutes") or 10)) * 60
    if seen.kind == "work" and now - day.said("reminded") >= repeat:  # only while work is in front
        day.mark("reminded", now)
        return _line(watch, "again", now, over=day.spoken(-left))
    return None


def _offer_due(seen: day.Seen) -> bool:
    """Past the limit by worktime.offer_after_minutes, work in front, and not offered today."""
    found, after = day.status(), int(config.get("worktime.offer_after_minutes") or 0)
    return (bool(after) and found["reached"] and seen.kind == "work" and not day.said("offered")
            and found["work_s"] - found["limit_s"] >= after * 60)


async def _offer(conv, now: float) -> None:
    """Ask, yes or no, whether to put the work tabs away (the gate holds the action until you answer)."""
    if await delivery.why_not(conv):
        return  # a turn, a call, standby, a share, focus (F255) or a film: offer at the next look instead
    day.mark("offered", now)
    action = Action("worktime.put_away", {}, "proactive")
    outcome = conv.gate.ask([action], "Shall I put your work tabs away for today?", "proactive",
                            "the work limit is used up (D183)")
    await conv.report(outcome)


# ---------- the proactive kinds ----------

async def _greeting(watch: Watch, now: float) -> str | None:
    """The briefing at your first time at the PC each day (only when routines.briefing_at isn't a time: "first")."""
    if config.clock("routines.briefing_at") or datetime.fromtimestamp(now).hour < GREET_FROM \
            or day.said("greeting"):
        return None
    day.mark("greeting", now)
    facts = await asyncio.get_running_loop().run_in_executor(None, routines.briefing)
    status = day.status()
    if status["on"]:
        facts += f" Today's work limit: {day.spoken(status['limit_s'])}."
    return await delivery.polish(facts, facts)


async def _welcome(watch: Watch, now: float) -> str | None:
    """Back after a while: what came in meanwhile, and (D198) everything held for you while you were away."""
    if not watch.back or now - watch.said_at.get("welcome", 0) < COOLDOWN_S["welcome"]:
        return None
    began, lasted = watch.back
    watch.back = None
    if now - (began + lasted) > 10 * 60:  # held back too long (the gap, a call): "welcome back" would sound odd now
        return None
    # part 3: with the `messages` kind on, messages already come in as held items (counted by app in the summary)
    counting = "messages" not in (config.get("proactive.kinds") or [])
    apps = Counter(n.get("app", "") for n in list(inbox.NOTES)
                   if counting and n.get("at", 0) >= began and n.get("app"))
    total = sum(apps.values())
    messages = (f"{total} message{'s' if total != 1 else ''} came in on {' and '.join(sorted(apps))}" if apps else "")
    held = delivery.take(now)
    resume = left_on(watch.left)  # part 11: "You were on the DBMS quiz in your Study profile."
    watch.left = ()
    if held:  # the held summary carries the news; its words are Jarvis's own (no rewording: every item is a fact)
        spoken, full = delivery.summary(held + ([delivery.Item("welcome", messages)] if messages else []),
                                        "While you were away")
        watch.page = full  # more than a summary can name: the whole list goes on the Chat page with it
        return " ".join(p for p in (_line(watch, "welcome", now, news=""), resume, spoken) if p)
    if not apps and lasted < WELCOME_PLAIN_S:
        return f"{_line(watch, 'welcome', now, news='')} {resume}" if resume else None
    news = f" While you were away, {messages}." if messages else ""
    line = _line(watch, "welcome", now, news=news) + (f" {resume}" if resume else "")
    return await delivery.polish(f"The user is back after {day.spoken(lasted)} away.{news}", line) if news else line


async def _failing(watch: Watch, now: float) -> str | None:
    """The same action failed FAILS times within FAIL_WINDOW_S."""
    recent = Counter(kind for at, kind, _ in watch.failures if now - at < FAIL_WINDOW_S and kind)
    for kind, count in recent.most_common(1):
        if count >= FAILS and now - watch.said_at.get(f"failing:{kind}", 0) >= COOLDOWN_S["failing"]:
            watch.said_at[f"failing:{kind}"] = now
            message = next((m for _, k, m in reversed(watch.failures) if k == kind), "")
            watch.failures = [f for f in watch.failures if f[1] != kind]
            try:
                what = registry.get(kind).title
            except KeyError:
                what = kind
            if cause := care.known_cause(message):  # part 12: a cause Jarvis knows, and its fix when there is one
                line, fix = cause
                if fix:
                    watch.fix = (fix, line)
                    return None  # asked as a question by _nudge, not said as a line
                return line
            return _line(watch, "failing", now, n=count, what=what[:1].lower() + what[1:])
    return None


async def _break(watch: Watch, now: float) -> str | None:
    """At the PC for proactive.break_minutes without a 5-minute pause."""
    span = now - watch.present_since
    if span < max(30, int(config.get("proactive.break_minutes") or 90)) * 60:
        return None
    watch.present_since = now  # the next one after another full stretch
    return _line(watch, "break", now, span=day.spoken(span))


async def _late(watch: Watch, now: float) -> str | None:
    """Still at the PC after 01:00, once a night."""
    when = datetime.fromtimestamp(now)
    if when.hour not in LATE_HOURS or day.said("late"):
        return None
    day.mark("late", now)
    return _line(watch, "late", now, clock=("one", "two", "three", "four")[when.hour - 1])


# ---------- pick up where you left off (D198 part 11) ----------

# a title from these is private (a chat's name, an email's subject): only the app is said
PRIVATE = re.compile(r"whatsapp|gmail|mail|inbox|telegram|signal|messenger|discord|slack|instagram|teams",
                     re.IGNORECASE)
BROWSER_TAIL = re.compile(r"\s+[-—–]\s+(?:Google Chrome|Chromium|Mozilla Firefox|Brave)$")


def left_on(left: tuple) -> str:
    """'You were on DBMS quiz in your Study profile.' from (app, profile, title), or '' when there is nothing to
    say. A private title (a chat, an email) is never said: only the app ("You were on WhatsApp.")."""
    if not left or not left[0] or left[0] == "screensaver":
        return ""
    app, profile, title = left
    title = BROWSER_TAIL.sub("", str(title or "")).strip()
    if profile and title.endswith(f"| {profile}"):
        title = title[:-len(profile) - 2].strip()  # Chrome adds "| <profile>" to its window titles
    if PRIVATE.search(f"{app} {title}") or not title:
        return f"You were on {suggest.app_words(app)}."
    title = title if len(title) <= 50 else title[:47].rsplit(" ", 1)[0] + "…"
    return f"You were on {title}" + (f" in your {profile} profile." if profile else ".")


# ---------- habits (D186) ----------

def habits(hour: int) -> list[str]:
    """The apps you usually open first in `hour`, from the last HABIT_DAYS days' files. Hours before MORNING_FROM
    (kept before F314) are left out: they are last night's work, not a habit."""
    days = [{k: h for k, h in first.items() if h >= suggest.MORNING_FROM} for first in day.first_hours(HABIT_DAYS)]
    used = Counter(key for first in days for key in first)
    at_hour = Counter(key for first in days for key, h in first.items() if h == hour)
    return sorted(key for key, n in at_hour.items() if n >= HABIT_MIN and n * 2 >= used[key])


async def _habit(watch: Watch, now: float) -> str | None:
    """An app you usually open about now isn't open yet today: say so, once a day per app."""
    when = datetime.fromtimestamp(now)
    if when.hour < suggest.MORNING_FROM:  # F314: at midnight a new day's empty file is not "not open yet"
        return None
    slot = (when.date().isoformat(), when.hour)
    if watch.habits[0] != slot:  # read the day files once an hour, not every 30 s
        watch.habits = (slot, tuple(await asyncio.get_running_loop().run_in_executor(None, habits, when.hour)))
    opened = day.today().get("first") or {}
    for key in watch.habits[1]:
        if key not in opened and not day.said(f"habit:{key}"):
            day.mark(f"habit:{key}", now)
            return _line(watch, "habit", now, app=suggest.app_words(key))
    return None

