"""Routines in the background (v1.25): the briefing and wrap-up at their set times, the announcements of finished
research, and (v1.26) the daily backup of Jarvis's databases (D61). One loop, one check a minute; started by main.py.
The proactive alerts moved to services/proactive.py in v1.35 (D183), with everything else Jarvis says by itself.

Everything said by itself goes through the delivery router (D198, services/delivery.py): said now, or shown and held
during a call, a share or while you are away, and said afterwards in one summary. Nothing here acts on the machine.
"""

import asyncio
import time

from jarvis.actions import diagnose, research, routines
from jarvis.brain import orchestrator
from jarvis.core import config, log
from jarvis.services import delivery

logger = log.get("routines")
TICK_S = 60  # the loop looks once a minute (times are HH:MM)


def due(setting: str, now: time.struct_time, done: dict) -> bool:
    """Is the routine set to `setting`'s time ("07:30") due now, and not yet done today?"""
    at = config.clock(setting)  # D201: "first" / "off" (or anything not HH:MM) = no fixed time
    if not at:
        return False
    today = time.strftime("%Y-%m-%d", now)
    if done.get(setting) == today or time.strftime("%H:%M", now) < at:
        return False
    done[setting] = today
    return True


async def announce(conv, text: str, brief: str = "") -> None:
    """Say something unprompted through the delivery router (D198). brief: its words inside a summary, when the
    whole text is too long for one (the briefing)."""
    await delivery.deliver(conv, delivery.Item("routine", text, "normal", brief=brief))


BRIEF = {"routines.briefing_at": "your briefing is ready (say brief me to hear it)",
         "routines.wrapup_at": "your wrap-up is ready (say wrap up my day to hear it)"}  # held: named, not read out


async def run(conv) -> None:
    """The loop: briefing and wrap-up at their times (once a day, never again if missed by more than the day).
    Cancelled at shutdown."""
    loop = asyncio.get_running_loop()
    # what the actions layer can't import itself: the instant-command check for scenes, the brain for research
    routines.CHECK_STEP = orchestrator.is_instant
    research.ASK = lambda system, text, model: asyncio.run_coroutine_threadsafe(
        orchestrator.ask_once(system, text, model), loop).result(timeout=320)
    # research finishing in its own thread: announce it on the event loop
    research.ON_DONE[:] = [lambda text: loop.call_soon_threadsafe(lambda: asyncio.ensure_future(announce(conv, text)))]
    # a routine whose time already passed when Jarvis starts is not said late (a 07:30 briefing at 11:00)
    done = {key: time.strftime("%Y-%m-%d") for key in ("routines.briefing_at", "routines.wrapup_at")
            if str(config.get(key) or "") and time.strftime("%H:%M") >= str(config.get(key))}
    while True:
        await asyncio.sleep(TICK_S)
        now = time.localtime()
        try:
            if due("routines.briefing_at", now, done):
                await announce(conv, await loop.run_in_executor(None, routines.briefing),
                               BRIEF["routines.briefing_at"])
            if due("routines.wrapup_at", now, done):
                await announce(conv, await loop.run_in_executor(None, routines.wrapup), BRIEF["routines.wrapup_at"])
            if now.tm_hour >= 3 and done.get("backup") != time.strftime("%Y-%m-%d", now):  # D61: once a day
                done["backup"] = time.strftime("%Y-%m-%d", now)
                logger.info("daily backup: %s", await loop.run_in_executor(None, diagnose.backup))
        except Exception as error:  # a routine failing must never stop the loop
            logger.warning("routine failed: %s", error)
