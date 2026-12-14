"""Routines in the background (v1.25): the briefing and wrap-up at their set times, the announcements of finished
research, and (v1.26) the daily backup of Jarvis's databases (D61). One loop, one check a minute; started by main.py.
The proactive alerts moved to services/proactive.py in v1.35 (D183), with everything else Jarvis says by itself.

Everything said by itself goes through the delivery router (D198, services/delivery.py): said now, or shown and held
during a call, a share or while you are away, and said afterwards in one summary. Nothing here acts on the machine.
"""

import asyncio
import json
import time

from jarvis.actions import diagnose, research, routines
from jarvis.brain import orchestrator
from jarvis.core import config, log, paths
from jarvis.services import delivery

logger = log.get("routines")
TICK_S = 60  # the loop looks once a minute (times are HH:MM)
# F436 (D310): a routine is said at most this long after its time. Later (the PC was off or asleep, or it started with
# a wrong clock and the clock was set right afterwards) it waits for tomorrow: a 09:00 briefing is not said at 21:38
LATE_S = 2 * 3600


def due(setting: str, now: time.struct_time, done: dict) -> bool:
    """Is the routine set to `setting`'s time ("07:30") due now: not done today, and its time passed less than LATE_S
    ago? Marks it done in `done` (the caller saves it) when it is."""
    at = config.clock(setting)  # D201: "first" / "off" (or anything not HH:MM) = no fixed time
    if not at:
        return False
    today = time.strftime("%Y-%m-%d", now)
    if done.get(setting) == today:
        return False
    # judged on every tick by the clock as it is now, so a clock set right after the start is followed (F436)
    hour, minute = (int(part) for part in at.split(":"))
    late_s = (now.tm_hour * 60 + now.tm_min - hour * 60 - minute) * 60
    if not 0 <= late_s <= LATE_S:
        return False
    done[setting] = today
    return True


def _done_file():
    """~/.jarvis/data/routines-done.json: {"routines.briefing_at": "2026-12-14", …}, the day each routine was last
    said (F436: kept on disk, so a restart never says it twice)."""
    return paths.folder("data") / "routines-done.json"


def load_done() -> dict:
    """The days the routines were last said; {} when the file is missing or broken."""
    try:
        found = json.loads(_done_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def save_done(done: dict) -> None:
    """Keep the days the routines were last said."""
    paths.write_text_atomic(_done_file(), json.dumps(done))


def backed_up_today(now: time.struct_time) -> bool:
    """Is there a backup folder for today already (F436: one backup a day, across restarts too)?"""
    return (paths.folder("backups") / time.strftime("%Y-%m-%d", now)).is_dir()


async def announce(conv, text: str, brief: str = "") -> None:
    """Say something unprompted through the delivery router (D198). brief: its words inside a summary, when the
    whole text is too long for one (the briefing)."""
    await delivery.deliver(conv, delivery.Item("routine", text, "normal", brief=brief))


BRIEF = {"routines.briefing_at": "your briefing is ready (say brief me to hear it)",
         "routines.wrapup_at": "your wrap-up is ready (say wrap up my day to hear it)"}  # held: named, not read out


async def run(conv) -> None:
    """The loop: briefing and wrap-up at their times (once a day, and only within LATE_S of their time), the daily
    backup. Cancelled at shutdown."""
    loop = asyncio.get_running_loop()
    # what the actions layer can't import itself: the instant-command check for scenes, the brain for research
    routines.CHECK_STEP = orchestrator.is_instant
    research.ASK = lambda system, text, model: asyncio.run_coroutine_threadsafe(
        orchestrator.ask_once(system, text, model), loop).result(timeout=320)
    # research finishing in its own thread: announce it on the event loop
    research.ON_DONE[:] = [lambda text: loop.call_soon_threadsafe(lambda: asyncio.ensure_future(announce(conv, text)))]
    # F436: the days already said come from disk; a routine missed by more than LATE_S is not said late (a 07:30
    # briefing at 11:00), judged by due() on every tick, never once at the start (the clock may be wrong then)
    done = load_done()
    while True:
        await asyncio.sleep(TICK_S)
        now = time.localtime()
        try:
            for setting, work in (("routines.briefing_at", routines.briefing), ("routines.wrapup_at", routines.wrapup)):
                if due(setting, now, done):
                    save_done(done)  # before it is said: a crash while speaking never says it twice
                    await announce(conv, await loop.run_in_executor(None, work), BRIEF[setting])
            # D61: once a day, from 03:00; today's backup folder says it ran (F436: a restart ran it again)
            if now.tm_hour >= 3 and not backed_up_today(now):
                logger.info("daily backup: %s", await loop.run_in_executor(None, diagnose.backup))
        except Exception as error:  # a routine failing must never stop the loop
            logger.warning("routine failed: %s", error)
