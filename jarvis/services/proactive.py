"""The day watcher (v1.35, D183; D325): where you are, how your day is counted, the work limit, and the mind's eyes.

    asyncio.create_task(proactive.run(conv))     # main.py, next to the routines loop

Every TICK_S (30 s) the watcher looks at the window in front (actions/day.look), decides whether you are at the PC,
adds the time to today's work / study / other totals and publishes a `day` event (web UI, phone). Then each part
takes its look: the sensors (watch_jobs, care, suggest, presence, the calendar's reminders, study mode) and, last,
the proactive mind (services/mind.py), which decides by itself what is worth saying or doing (D325). This file
tells the mind what it sees happen: you came back (and where you were), your first time at the PC today, an action
that failed. It decides nothing about what to say.

What stays here is what YOU set, said exactly as you set it (D183's no-cheat rule): the work limit's ladder, 15
minutes before the limit, at the limit, then every worktime.repeat_minutes while work is in front, and at
worktime.offer_after_minutes past it a yes-or-no offer to put the work tabs away. "Not now" never hushes it.
Study mode (v1.37, D203) is looked at on every look too (study_push.guard).

Away = the screen is locked, or nothing changed for 5 minutes (window, title, pointer, no Jarvis turn), unless you
are in a call or the window in front is playing something. There is no idle tool on the PC (no hypridle), so a page
read for 5 minutes without touching the mouse counts as away until something changes.
"""

import asyncio
import contextlib
import random
import re
import time
from dataclasses import dataclass, field, replace
from datetime import datetime

from jarvis.actions import day, registry, study, study_mode
from jarvis.actions.registry import Action
from jarvis.core import config, log
from jarvis.hands import desktop, media
from jarvis.services import care, day_ahead, delivery, mind, presence, study_judge, study_push, suggest, watch_jobs

logger = log.get("proactive")
TICK_S = 30  # one look at the window in front (a Hyprland call; Chrome's tabs only when the window changed)
AWAY_S = 5 * 60  # nothing changed this long = away
WARN_S = 15 * 60  # "fifteen minutes left"
GREET_FROM = 5  # the first look of a day counts from 05:00 (working past midnight is still yesterday)
ACTIVITY = {"turn", "heard", "partial", "action", "confirm_done"}  # bus events that mean you are using Jarvis
FRESH_S = 6 * 3600  # the work limit's same words are not used again within this long

# the work limit's lines (you set the limit; D183's ladder says it exactly, so these stay written)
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
}


@dataclass
class Watch:
    """What the watcher remembers between looks (in memory; the day's totals are in actions/day.py)."""
    still: tuple = ()  # (window key, pointer) at the last look
    changed_at: float = field(default_factory=time.time)  # the last time anything changed
    activity_at: float = 0.0  # the last Jarvis turn or answer (from the bus)
    away_since: float | None = None  # set while you are away
    present_since: float = field(default_factory=time.time)  # at the PC without a 5-minute pause since
    words_at: dict = field(default_factory=dict)  # a work-limit line -> when it was last used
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
    """Jarvis's own events: using Jarvis counts as being here; your words and answers soon after the mind spoke are
    your reaction to it; a failed action is an event for the mind."""
    while True:
        event = await events.get()
        name = event.get("event")
        if name in ACTIVITY and event.get("origin") != "proactive":
            watch.activity_at = time.time()
        if name in ("turn", "action", "confirm_done"):
            mind.heard(name, event)
        if name == "phone_seen":  # D198 part 20: the phone app connected (its home address is kept)
            presence.seen(str(event.get("device") or ""), str(event.get("address") or ""))
        if name == "action" and event.get("status") == "failed" and event.get("origin") != "proactive":
            mind.event(f"an action failed: {_title(str(event.get('kind', '')))}: "
                       f"{str(event.get('message', ''))[:160]}")


def _title(kind: str) -> str:
    """An action kind's title ("Close an app"), or the kind itself."""
    try:
        return registry.get(kind).title
    except KeyError:
        return kind


async def tick(conv, watch: Watch, now: float | None = None) -> None:
    """One look: count the time, publish today's numbers, then each sensor, the work limit and the mind."""
    loop = asyncio.get_running_loop()
    now = now or time.time()
    seen = await _studying(watch, await loop.run_in_executor(None, day.look))  # Hyprland (and Chrome's tabs)
    here = await _present(watch, seen, now)
    if here:
        if watch.away_since is not None:  # just came back: the mind hears where you were and for how long
            away_for = now - watch.away_since
            watch.away_since, watch.present_since = None, now
            mind.event(f"the user came back after {day.spoken(away_for)} away")
        hour = datetime.fromtimestamp(now).hour
        if hour >= GREET_FROM and not day.said("first_look"):  # the first time at the PC today
            day.mark("first_look", now)
            mind.event("the user's first time at the PC today")
        day.add(seen.kind, TICK_S, seen.app)  # "none" (no window in front) is not counted
        # D186: when each app was first in front today (habit learning). F314: not before MORNING_FROM, so
        # working past midnight never teaches "Claude at midnight" (the morning's first look is kept instead)
        if (key := suggest.habit_key(seen)) and hour >= suggest.MORNING_FROM:
            day.first_seen(key, hour)
    elif watch.away_since is None:
        watch.away_since = max(watch.changed_at, watch.activity_at)  # the away began at the last change
        watch.left = (seen.app, seen.profile, seen.key[1] if seen.key else "")  # part 11: what you were on
    if not here and await loop.run_in_executor(None, _watching, seen):
        day.active(now, care.AWAY_GAP_S)  # F511: a video playing is being there, for the breaks and the session
    conv.bus.publish("day", **day.status())
    # the sensors: each only notices (delivery.notice) or keeps its facts; the mind decides what to say (D325)
    await watch_jobs.check(conv, away=not here)  # agents, downloads, the battery, Jarvis's health, security
    await day_ahead.check(conv, away=not here)  # the calendar's reminders (you set them, v1.41)
    await care.check(conv, away=not here, now=now)  # the pauses and nights kept; a lock you made
    await suggest.check(conv, seen, away=not here, now=now)  # your morning start kept; an error on screen
    await presence.check(conv, away=not here, now=now)  # left with the phone (locked), back home
    await study_push.guard(conv, seen, here, now)  # v1.37 (D203): study mode's warnings and put-aways
    if here:
        await _work_limit(conv, watch, seen, now)
    await mind.look(conv, watch, seen, here, now)  # D325: thinks it over when something happened or it is time
    await delivery.tick(conv, away=not here, mind_on=mind.active(now))  # a focus ended; held items (mind off)
    # saved last: what was said today (the limit's steps, the first look) must survive a restart
    await loop.run_in_executor(None, day.save)


async def _present(watch: Watch, seen: day.Seen, now: float) -> bool:
    """Are you at the PC? Something changed in the last 5 minutes, or a call, or the front window plays."""
    loop = asyncio.get_running_loop()
    # F198: Omarchy's screensaver (class org.omarchy.screensaver) comes up after you've left: it is away, not a
    # new window you opened. Checked before "changed", so the away begins at your last real change.
    if seen.app == "screensaver":
        return False
    pointer = await loop.run_in_executor(None, desktop.cursor_pos)
    if (seen.key, pointer) != watch.still:
        watch.still, watch.changed_at = (seen.key, pointer), now
    if await loop.run_in_executor(None, desktop.locked):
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


VIDEO_PLAYERS = ("vlc", "mpv", "celluloid", "totem", "haruna", "chrome", "chromium", "firefox", "brave")


def _watching(seen: day.Seen) -> bool:
    """F511: a video plays (in a video player or a browser) on an unlocked screen, whichever window is in front: the
    user is watching, not away, for how long they have been on (the "away" of the moment is unchanged)."""
    try:
        if seen.app == "screensaver" or desktop.locked():
            return False
        found = re.match(r"Playing in (.+?):", media.now_playing())
    except Exception:  # no session bus: can't tell, so not watching
        return False
    return bool(found) and any(player in found.group(1).lower() for player in VIDEO_PLAYERS)


# ---------- the work limit you set ----------

async def _work_limit(conv, watch: Watch, seen: day.Seen, now: float) -> None:
    """The work limit you set: the ladder's next line, or the offer to put the work tabs away (worktime.enabled)."""
    loop = asyncio.get_running_loop()
    announced = day.said("limit_at_s")
    if text := await loop.run_in_executor(None, _worklimit, watch, seen, now):
        if day.said("limit_at_s") != announced:  # the limit itself (not a repeat): also under the phone's bell
            conv.bus.publish("worklimit")
        day.LAST_SAID.update(kind="worklimit", at=time.time())  # "not now" after it: the no-cheat answer
        logger.info("work limit: %s", text)
        await delivery.deliver(conv, delivery.Item("worklimit", text, "normal"))
    elif _offer_due(seen):
        await _offer(conv, now)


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
