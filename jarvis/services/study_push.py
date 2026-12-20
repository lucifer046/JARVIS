"""Your study goal's pace (v1.36, D200; D325) and study mode's guard (v1.37, D203).

    study_push.pace(studied_s, now)                  -> (expected_s, goal_s, by): where you should be by now
    await study_push.guard(conv, seen, here, now)    # services/proactive.py's tick, every look

Your goal is worktime.study_goal_minutes (120) of study a day, done by worktime.study_by (22:00); 0 = no goal. It is
spread evenly from the later of 09:00 and your first time at the PC today, up to that time: at 15:30 with a goal of
two hours by ten, about an hour should be done. Study is what the day watcher counts (actions/day.py: the study
profiles, study words in a title, a lecture playing). Since D325 the push itself is the mind's: it sees the goal and
the pace in its report (services/senses.py) and decides when and how to push, and whether to offer a focus session.
"No study today" (study.today_off, F321) is in the report too.

Study mode (v1.37, D203) is watched here, on the same 30-second look: a session YOU started, so it keeps its exact
behaviour. While it runs (actions/study_mode.py) a drift away from study is warned about several times, firmer each
time, and put away at study_mode.close_after_minutes; a break's end and the session's end are said. These lines are
urgent (they cut through the focus session study mode starts). The first warning names the video and says how to
correct it ("this is a lecture", F243).
"""

import asyncio
import json
import random
from datetime import datetime

from jarvis.actions import day, study_mode
from jarvis.actions.registry import Action
from jarvis.core import config, log
from jarvis.services import delivery

logger = log.get("study_push")
DAY_FROM = 9  # the goal is spread from 09:00 (or your first time at the PC, if later)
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
