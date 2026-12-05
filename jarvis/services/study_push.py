"""The study push (v1.36, D200; kind `study`): Jarvis pushes you to study when today's study is behind your goal.

    await study_push.nudge(conv, watch, seen, now)   # services/proactive.py's nudge, after the other kinds
    study_push.pace(studied_s, now)                  -> (expected_s, goal_s, by): where you should be by now

Your goal is worktime.study_goal_minutes (120) of study a day, done by worktime.study_by (22:00); 0 = no goal. It is
spread evenly from the later of 09:00 and your first time at the PC today, up to that time: at 15:30 with a goal of
two hours by ten, about an hour should be done. Study is what the day watcher counts (actions/day.py: the study
profiles, study words in a title, a lecture playing).

When you are at the PC, not studying now (the window in front isn't study), not in a focus session, and BEHIND_S or
more behind that pace, Jarvis pushes, at most every worktime.study_push_minutes (30), firmer each time:
  "Sir, you've studied forty minutes today, and your goal is two hours by ten. Shall I start a focus session?"
A yes starts focus mode (focus.start through the gate: do-not-disturb on, everything else held) for the rest of
the goal, at most proactive.focus_minutes. At the goal's time, once, if it wasn't met: "It's ten, sir. Today's study
came to forty minutes of your two hours." Like the work limit (D183's no-cheat rule), "not now" doesn't hush it for
the day: it only waits for the next push. F321: "no study today" (study.today_off) stops it until midnight, the end
line too. The usual manners hold: one nudge every 15 minutes, held during a call, a share or a film.

Study mode (v1.37, D203) is watched here too, on the same 30-second look:
    await study_push.guard(conv, seen, here, now)    # services/proactive.py's tick, every look
While a session runs (actions/study_mode.py) a drift away from study is warned about several times, firmer each
time, and put away at study_mode.close_after_minutes; a break's end and the session's end are said. These lines are
urgent (they cut through the focus session study mode starts) and keep none of the nudge manners: you asked for them.
The first warning names the video and says how to correct it ("this is a lecture", F243).
"""

import asyncio
import json
import random
import time
from datetime import datetime

from jarvis.actions import day, focus, study_mode
from jarvis.actions.registry import Action
from jarvis.core import config, log
from jarvis.services import care, delivery

logger = log.get("study_push")
DAY_FROM = 9  # the goal is spread from 09:00 (or your first time at the PC, if later)
BEHIND_S = 15 * 60  # a quarter of an hour behind the pace before the first push
FIRM_LEFT_S = 2 * 3600  # with less than two hours to the goal's time, the words are firmer
LINES = {
    "first": ["Sir, you've studied {studied} today, and your goal is {goal} by {by}. Shall I start a focus session?",
              "You've studied {studied} today, sir. You wanted {goal} by {by}. Shall I start a focus session?"],
    "again": ["You're still behind on study, sir: {studied} of {goal}, and it's past {now}. Shall I start a focus "
              "session?",
              "Sir, you have {left} of study left for today. Shall I start a focus session now?"],
    "firm": ["Sir, it's {now} and you've studied {studied} of {goal}. No more putting it off: shall I start a focus "
             "session now?",
             "Time is running short, sir: {left} of study left and {until} until {by}. Shall I start a focus session?"],
    "end": ["It's {by}, sir, the end of your study time. You studied {studied} of your {goal} goal today.",
            "Sir, it's {by}. You studied {studied} today, less than your {goal} goal. Please try again tomorrow."],
}
STATE: dict = {"pushes": 0, "day": ""}  # in memory: pushes today (for firmer words), and which day that is
# study mode's warnings, by how many came before (the third and later say when it will be put away)
WARNINGS = {
    1: ["Sir, that's {app}, not study. Back to it, please.",
        "Sir, you're on {app}, which isn't study. Please go back to study."],
    2: ["Still on {app}, sir: {drifted} minutes now. Back to study, please.",
        "Sir, you've been on {app} for {drifted} minutes. Please go back to study."],
    3: ["Sir, {drifted} minutes on {app}. If you're still on it in {left}, I'll put it away.",
        "Last warning, sir: {drifted} minutes off study. In {left} I'll put {app} away."],
}


def in_minutes(count: int) -> str:
    """'1 minute' / '3 minutes' (D212: the last warning's time left can be a single minute when the times change)."""
    return f"{count} minute{'s' if count != 1 else ''}"
BREAK_OVER = "Break's over, sir. Back to study."


def _clock(text: str) -> tuple[int, int] | None:
    """'22:00' -> (22, 0); None when it isn't HH:MM."""
    try:
        moment = datetime.strptime(str(text).strip(), "%H:%M")
    except ValueError:
        return None
    return moment.hour, moment.minute


def pace(studied_s: float, now: float) -> tuple[float, float, float] | None:
    """(the study that should be done by now, the goal, when it should be done) in seconds and epoch seconds;
    None without a goal (0, or a time that isn't HH:MM)."""
    goal_s = float(config.get("worktime.study_goal_minutes") or 0) * 60
    by = _clock(config.get("worktime.study_by") or "")
    if goal_s <= 0 or by is None:
        return None
    moment = datetime.fromtimestamp(now)
    end = moment.replace(hour=by[0], minute=by[1], second=0, microsecond=0).timestamp()
    start = moment.replace(hour=DAY_FROM, minute=0, second=0, microsecond=0).timestamp()
    start = max(start, float(day.today().get("active_from") or 0))  # arrived later: the day starts then
    if end <= start:
        return goal_s, goal_s, end
    share = min(max((now - start) / (end - start), 0.0), 1.0)
    return goal_s * share, goal_s, end


def due(seen: day.Seen, said_at: dict, now: float) -> tuple[str, str] | None:
    """(which line, its words) when a push is due now; None otherwise. `said_at` is the watcher's kind -> when."""
    today = day.today()
    if STATE["day"] != today["date"]:
        STATE.update(day=today["date"], pushes=0)
    if today.get("study_off"):  # F321: "no study today": not even the end-of-day line
        return None
    studied = float(today.get("study") or 0)
    found = pace(studied, now)
    if found is None:
        return None
    expected, goal, end = found
    if studied >= goal:
        return None  # the goal is met: nothing to push
    facts = {"studied": day.spoken(studied), "goal": day.spoken(goal), "by": care.clock_words(end),
             "now": care.clock_words(now), "left": day.spoken(goal - studied), "until": day.spoken(end - now)}
    if now >= end:
        if seen.kind == "study" or day.said("study_end") or now - end > 3 * 3600:
            return None  # still catching up (said when you stop); said once; not hours after the time
        day.mark("study_end", now)
        return "end", random.choice(LINES["end"]).format(**facts)
    if seen.kind == "study" or focus.active() or expected - studied < BEHIND_S:
        return None  # studying now, in focus, or not far enough behind
    every = float(config.get("worktime.study_push_minutes") or 30) * 60
    if now - said_at.get("study", 0) < every:
        return None
    name = "first" if not STATE["pushes"] else "firm" if end - now < FIRM_LEFT_S else "again"
    return name, random.choice(LINES[name]).format(**facts)


async def nudge(conv, watch, seen: day.Seen, now: float) -> bool:
    """One push when one is due: the focus offer (yes / no) when you can answer now, else a held plain line. True
    when something was said or asked. `watch` is proactive's Watch (last_nudge, said_at)."""
    found = due(seen, watch.said_at, now)
    if found is None:
        return False
    name, text = found
    STATE["pushes"] += 1
    watch.last_nudge = watch.said_at["study"] = now
    day.LAST_SAID.update(kind="study", at=time.time())  # "not now" answers this one (and only waits, D200)
    logger.info("study push %s: %s", name, text)
    if name == "end":
        await delivery.deliver(conv, delivery.Item("study", text, "normal", keep_s=3600))
        return True
    if await delivery.why_not(conv):
        await delivery.deliver(conv, delivery.Item("study", text.split(" Shall I")[0].split(" No more")[0],
                                                   "normal", keep_s=900))
        return True
    # focus for the rest of the goal, at least a quarter of an hour, at most a usual focus session
    studied = float(day.today().get("study") or 0)
    minutes = int(min(float(config.get("proactive.focus_minutes") or 45),
                      max(15.0, (pace(studied, now)[1] - studied) / 60)))
    action = Action("focus.start", {"minutes": minutes}, "proactive")
    await conv.report(conv.gate.ask([action], text, "proactive", "study behind the day's goal (D200)"))
    return True


# ---------- study mode (v1.37, D203) ----------

async def guard(conv, seen: day.Seen, here: bool, now: float) -> None:
    """One look at study mode: the end of a session, the end of a break, then a warning or a put-away when due.
    Away from the PC nothing is counted (the drift waits). F319 (12-03: the event loop blocked 50-180 ms every 30 s
    in study mode): the session file's reads and writes (a write waits for the disk) run off the event loop, and
    the file is written only when the look changed something."""
    loop = asyncio.get_running_loop()
    if text := await loop.run_in_executor(None, study_mode.ran_out, now):
        await delivery.deliver(conv, delivery.Item("study_mode", "Study mode's over, sir: " + text, "normal"))
        return
    if not here or not await loop.run_in_executor(None, study_mode.active, now):
        return
    session = await loop.run_in_executor(None, study_mode.load)
    if session.get("break_until") and not session.get("break_said") and now >= float(session["break_until"]):
        session["break_said"] = True
        await loop.run_in_executor(None, study_mode.save, session)
        await delivery.deliver(conv, delivery.Item("study_mode", BREAK_OVER, "urgent", keep_s=600))
        return
    in_call = False
    if seen.kind != "study":  # only asked when it matters: a call (another app on the mic) never counts
        in_call = bool(await _mic_in_use())
    found = await loop.run_in_executor(None, _step, session, seen, in_call, now)
    if found is None:
        return
    if found[0] == "warn":
        _, count, drifted, left = found
        text = random.choice(WARNINGS[min(count, 3)]).format(app=study_mode.label(seen), drifted=drifted,
                                                                 left=in_minutes(left))
        logger.info("study mode warning %d: %s", count, text)  # without the hint: a page's title is not logged
        if count == 1:
            text += _hint(seen)
        await delivery.deliver(conv, delivery.Item("study_mode", text, "urgent", keep_s=120))
        return
    _, name, drifted = found
    if "whatsapp" in seen.app.lower() or "whatsapp" in name.lower():
        study_mode.put_away_done(session, now)  # never put away: one firm line, and the count starts again
        study_mode.save(session)
        await delivery.deliver(conv, delivery.Item(
            "study_mode", f"Sir, {drifted} minutes on WhatsApp. Back to study, please.", "urgent", keep_s=120))
        return
    # through the gate like every change: it runs at "task" and "free", and asks first at "ask"
    outcome = await conv.gate.submit(Action("studymode.put_away", {"label": name, "minutes": drifted}, "proactive"))
    logger.info("study mode put away %s: %s", name, outcome.status)
    if outcome.status != "done":  # failed or asked: the count starts again, so it isn't tried on every look
        session = study_mode.load()
        study_mode.put_away_done(session, now)
        study_mode.save(session)
    await conv.report(outcome)


def _step(session: dict, seen: day.Seen, in_call: bool, now: float) -> tuple | None:
    """One look's counting (study_mode.step), saved only when it changed the session (F319: in a worker thread)."""
    before = json.dumps(session, sort_keys=True)
    found = study_mode.step(session, seen, study_mode.counts_as(seen, session, in_call), now)
    if json.dumps(session, sort_keys=True) != before:
        study_mode.save(session)
    return found


def _hint(seen: day.Seen) -> str:
    """F243 (11-30 01:23): the first warning says how to correct it, naming the video, since a lecture without a
    study word in its title ("OS Concepts Week 7") looks like any other YouTube page."""
    title = study_mode.video_title(seen)[:60]
    if title:
        return f" If {title} is a lecture, say: this is a lecture."
    return " If it's for study, say: this is for study."


async def _mic_in_use() -> bool:
    """Are you in a call (F271: a real one, not the Claude app's dictation or a tab holding the mic)? False when
    it can't be told."""
    try:
        return bool(await asyncio.get_running_loop().run_in_executor(None, delivery.call_with))
    except Exception:  # no PipeWire: can't tell, so not a call
        return False
