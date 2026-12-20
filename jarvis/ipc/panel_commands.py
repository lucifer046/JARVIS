"""The bar panel's own commands (D202): what its Today block shows, and saying what was held.

    ctl panel        -> {day, study, focus_until, held, call, next, agents}   (the panel asks every 10 s while open)
    ctl held         say now what Jarvis held for you, and forget it

Mixed into ipc/commands.py's Commands, like WhatsAppCommands and DeviceCommands. Read only, except that `held`
speaks. The agents are names and states only; the next deadline is your own words, cut to 80 characters.
"""

import asyncio
import time

from jarvis.actions import agents, day, focus, study
from jarvis.services import delivery, study_push


def panel_state(now: float | None = None) -> dict:
    """What the bar panel's Today block shows (D202): today's numbers, the study goal's pace (None without a goal),
    the focus session's end (0 = none), how many things are held, the call Jarvis thinks you are in (F502: so you can
    see why it is quiet; None when there is none), the next deadline and the coding agents."""
    now = now or time.time()
    numbers = day.status()
    pace = study_push.pace(float(numbers["study_s"]), now)
    goal = None if pace is None else {
        "goal_s": round(pace[1]), "expected_s": round(pace[0]), "behind_s": max(0, round(pace[0] - numbers["study_s"])),
        "by": time.strftime("%H:%M", time.localtime(pace[2]))}
    due = study.upcoming(7)
    running = [{"label": a.label, "status": a.status, "trust": a.waiting_for == "trust"} for a in agents.live()]
    return {"day": numbers, "study": goal, "focus_until": round(focus.until()) if focus.active(now) else 0,
            "held": len(delivery.STATE["held"]), "agents": running,
            "call": {"with": delivery.CALL["with"], "since": round(delivery.CALL["since"])} if delivery.CALL["with"]
            else None,
            "next": {"text": str(due[0]["text"])[:80], "at": round(due[0]["valid_until"])} if due else None}


class PanelCommands:
    """The bar panel's commands (Commands has `conv`, the conversation)."""

    async def cmd_panel(self, args: dict, origin: str) -> dict:
        """the bar panel's Today block (D202): work and study (with the study goal's pace), focus, what is held,
        the next deadline and the coding agents (names and states only)"""
        return await asyncio.get_running_loop().run_in_executor(None, panel_state)

    async def cmd_held(self, args: dict, origin: str) -> str:
        """say now what Jarvis held for you (during a call, a share or while you were away), and forget it (D202)"""
        held = delivery.take()
        if not held:
            return "Nothing is held."
        words, page = delivery.summary(held, "Held for you")
        if page:
            self.conv.bus.publish("answer", text=page)
        await self.conv.cancel(origin)
        self.conv.begin(self.conv.speak(words), origin, "say")
        return words
