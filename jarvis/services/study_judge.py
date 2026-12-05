"""Study, judged system-wide (F301, D232): a window the rules leave as "other" is judged by Claude from its app and
title.

    study_judge.start(seen)    # the watcher (services/proactive.py), every 30 s: asks in the background when needed

The rules (actions/day_look.py) decide first and cost nothing: the Work profile is always work, a Study profile, a
study word in a title or a study site is study. Only a window they leave as "other", in any app (VLC, a PDF, the
Claude app, a terminal, a ChatGPT chat), is sent to Claude Haiku: its app name, its title and, for a browser tab, the
site; never the screen or the page. The answer ("study" or "other") is kept per app and title
(day.remember), so each title is asked once, and the next look (30 s later) counts it. "This is for study"
overrides a verdict (actions/study_mode.py).

Kept rare on purpose: one question at a time, at most MAX_PER_HOUR, and a failure pauses it (ask_once is the voice
brain's own channel, and a failure there rests that brain). worktime.study_judge = false turns it off: nothing is sent.
"""

import asyncio
import time

from jarvis.actions import day, study_mode
from jarvis.brain import orchestrator
from jarvis.core import config, log

logger = log.get("day")

MAX_PER_HOUR = 60  # a busy hour of new pages; more would be spent on titles that change while you read
PAUSE_AFTER_FAIL_S = 300  # Claude down or out of usage: try again in five minutes, not every 30 s
TIMEOUT_S = 30  # a verdict that slow is not worth waiting for: the title is asked again next time
SYSTEM = (
    "You sort what a student is doing at their computer, from one window's app name and title (and a browser tab's "
    "site). Answer with one word: study or other.\n"
    "study = learning: lectures and course pages, practice or past exam questions, quizzes, assignments, notes, "
    "textbooks, papers and documentation read to learn, a chat with an AI or a forum about a concept or a problem, "
    "coursework code.\n"
    "other = entertainment, videos that are not lessons, social media, shopping, news, messages with friends, "
    "settings, file managers, music, games, and anything you can't tell.\n"
    "Their courses and study words: {words}."
)
_STATE = {"busy": False, "asked": [], "paused_until": 0.0}  # one question at a time; when each was asked; a pause
_TASKS: set = set()  # running questions, kept so they are not collected half-way


def needs(seen: day.Seen, now: float) -> bool:
    """Should this window be judged now? Only an "other" window with a title, never Jarvis's own, never twice."""
    if not config.get("worktime.study_judge") or seen.kind != "other" or len(seen.key) < 2:
        return False
    if any(name in seen.app.lower() for name in study_mode.NEUTRAL_APPS) or not day.judge_key(seen).split("|", 1)[1]:
        return False
    if _STATE["busy"] or now < _STATE["paused_until"]:
        return False
    _STATE["asked"] = [t for t in _STATE["asked"] if now - t < 3600]
    return len(_STATE["asked"]) < MAX_PER_HOUR and not day.judged(seen)


def start(seen: day.Seen, now: float | None = None) -> None:
    """Judge this window in the background when it needs it; the watcher never waits for Claude."""
    now = now or time.time()
    if not needs(seen, now):
        return
    _STATE["busy"] = True
    _STATE["asked"].append(now)
    task = asyncio.get_running_loop().create_task(judge(seen))
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)


async def judge(seen: day.Seen) -> str:
    """Ask Claude whether this window is study and keep the answer. Returns "study", "other" or "" (no answer)."""
    try:
        # 1. the window as Claude sees it: the app, the site of a browser tab, the title
        app, title = day.judge_key(seen).split("|", 1)
        words = ", ".join(str(w) for w in config.get("worktime.study_words") or []) or "none given"
        text = f"App: {app}\n" + (f"Site: {seen.site}\n" if seen.site else "") + f"Title: {title}"
        # 2. one word back; anything else is not trusted (a long answer is not a verdict)
        answer = await asyncio.wait_for(orchestrator.ask_once(SYSTEM.format(words=words), text), TIMEOUT_S)
        word = answer.strip().strip(".").lower()
        if word not in ("study", "other"):
            logger.info("study judge: an odd answer (%d characters), not kept", len(answer))
            return ""
        # 3. kept, so this title is never asked again (the log names the app, never the title)
        await asyncio.get_running_loop().run_in_executor(None, day.remember, seen, word)
        logger.info("study judge: a %s window is %s", app, word)
        return word
    except (orchestrator.BrainError, TimeoutError, OSError) as error:
        _STATE["paused_until"] = time.time() + PAUSE_AFTER_FAIL_S
        logger.info("study judge unavailable for %d minutes (%s)", PAUSE_AFTER_FAIL_S // 60, error)
        return ""
    finally:
        _STATE["busy"] = False
