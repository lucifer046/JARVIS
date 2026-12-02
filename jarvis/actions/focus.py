"""Focus sessions (v1.36 part 2, D198): "focus for 45 minutes", "stop focus", "how long is left on my focus".

    focus.start {minutes?, until?}   from now for `minutes` (proactive.focus_minutes when neither is given), or to
                                     `until` (a clock time: epoch seconds from the rule, or "16:00"); undo = stop
    focus.stop {}                    ends it now
    focus.status {}                  "Focus until 16:45, sir: twenty minutes left." / "You're not in focus mode."

While a session runs, the delivery router (services/delivery.py) holds everything but urgent things, and the
notification banners are silenced (Omarchy's do-not-disturb, as a screen share does). When it ends, by itself or by
"stop focus", Jarvis says so with what was held meanwhile. Do-not-disturb is turned off again only when this
session turned it on (it was already on: it stays on).

The session is kept in ~/.jarvis/data/focus.json, so a restart in the middle keeps it. Ending it is part of the
action you started (it was for 45 minutes), so restoring do-not-disturb at the end needs no new question.
"""

import json
import re
import time
from datetime import datetime, timedelta

from jarvis.actions.registry import Spec, register
from jarvis.core import config, paths
from jarvis.hands import media, tools

MAX_MINUTES = 8 * 60  # a longer "focus" is more likely a misheard number than a plan


# ---------- the session ----------

def _file():
    """~/.jarvis/data/focus.json: {"since", "until", "dnd" (this session turned it on), "ended"}."""
    return paths.folder("data") / "focus.json"


def _load() -> dict:
    """The session, or {} when there is none (or the file can't be read)."""
    try:
        return dict(json.loads(_file().read_text()))
    except (OSError, ValueError, TypeError):
        return {}


def _save(session: dict) -> None:
    """Write the session (private: 0600, like every Jarvis file)."""
    paths.write_text_atomic(_file(), json.dumps(session))


def until() -> float:
    """When the running session ends (0 when none runs)."""
    session = _load()
    return float(session.get("until") or 0) if not session.get("ended") else 0.0


def active(now: float | None = None) -> bool:
    """Is a focus session running now?"""
    return until() > (now or time.time())


def ran_out(now: float | None = None) -> bool:
    """True ONCE when a session ended by itself (its time passed): it is marked ended and do-not-disturb restored.
    The delivery router then says "Focus time's over" with what it held."""
    session = _load()
    if not session or session.get("ended") or float(session.get("until") or 0) > (now or time.time()):
        return False
    _end(session)
    return True


def _end(session: dict) -> None:
    """Mark the session ended and turn do-not-disturb off again if this session turned it on."""
    session["ended"] = True
    _save(session)
    if session.get("dnd"):
        try:
            media.set_dnd(False)
        except (tools.Unavailable, RuntimeError):  # Omarchy's shell not there: the banners were never silenced
            pass


def _clock(at: float) -> str:
    """'16:45'."""
    return datetime.fromtimestamp(at).strftime("%H:%M")


def _left(seconds: float) -> str:
    """'20 minutes', '1 hour 5 minutes'."""
    minutes = max(1, round(seconds / 60))
    hours, minutes = divmod(minutes, 60)
    parts = ([f"{hours} hour{'s' if hours != 1 else ''}"] if hours else []) + \
        ([f"{minutes} minute{'s' if minutes != 1 else ''}"] if minutes else [])
    return " ".join(parts)


# ---------- the actions ----------

def _length(args: dict) -> int:
    """The session's length in minutes: as said, or proactive.focus_minutes."""
    return int(args.get("minutes") or config.get("proactive.focus_minutes") or 45)


def end_time(until, now: float | None = None) -> float:
    """`until` as epoch seconds: epoch seconds as they are, or a clock time ("16:00", "4 pm", "4:30pm") as its next
    moment. ValueError for anything else.

    F234: the rules send epoch seconds, but Claude sent "16:00" for "till 4 pm" and the start failed.
    """
    try:
        if float(until) > 1e9:  # epoch seconds; a small number such as "16" is an hour, read below
            return float(until)
    except (TypeError, ValueError):
        pass
    found = re.fullmatch(r"(\d{1,2})(?:[:.](\d{2}))?\s*([ap])?\.?\s*m?\.?", str(until).strip().lower())
    if not found:
        raise ValueError(f"I don't know the time {until!r}")
    hour, minute, half = int(found.group(1)), int(found.group(2) or 0), found.group(3)
    if half:
        if not 1 <= hour <= 12:
            raise ValueError(f"I don't know the time {until!r}")
        hour = hour % 12 + (12 if half == "p" else 0)
    if hour > 23 or minute > 59:
        raise ValueError(f"I don't know the time {until!r}")
    current = datetime.fromtimestamp(now or time.time())
    moment = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if moment <= current:  # "16:00" said at 17:00 is tomorrow's (and is then refused as over eight hours away)
        moment += timedelta(days=1)
    return moment.timestamp()


def _end_at(args: dict, now: float) -> float:
    """When a start ends: `until` (in the future, within MAX_MINUTES), else now + `minutes`. ValueError otherwise."""
    if args.get("until"):
        end = end_time(args["until"], now)
        if not now < end <= now + MAX_MINUTES * 60:
            raise ValueError("that time is in the past or more than eight hours away")
        return end
    minutes = _length(args)
    if not 1 <= minutes <= MAX_MINUTES:
        raise ValueError("a focus session is one minute to eight hours")
    return now + minutes * 60


def start(args: dict) -> str:
    """Start (or move the end of) a focus session; silence the banners unless they already are."""
    now = time.time()
    end = _end_at(args, now)
    running = _load() if active(now) else {}
    dnd = bool(running.get("dnd"))
    if not running:
        try:
            dnd = not media.dnd()
            if dnd:
                media.set_dnd(True)
        except (tools.Unavailable, RuntimeError):  # no Omarchy shell: the session still holds what Jarvis says
            dnd = False
    _save({"since": running.get("since", now), "until": end, "dnd": dnd, "ended": False})
    return f"Focus until {_clock(end)}, sir. I'll hold everything but the urgent things."


def _snapshot(args: dict) -> dict:
    """What undo needs: the session before this start ({} when none ran)."""
    return _load() if active() else {}


def _undo(args: dict, before: dict) -> None:
    """Back to the session before (or none)."""
    if before:
        _save(before)
    else:
        stop({})


def stop(args: dict) -> str:
    """End the session now."""
    session = _load()
    if not session or session.get("ended") or not active():
        return "You're not in focus mode, sir."
    _end(session)
    return "Focus off, sir."


def _status(args: dict) -> str:
    """How long is left."""
    end = until()
    if end <= time.time():
        return "You're not in focus mode, sir."
    return f"Focus until {_clock(end)}, sir: {_left(end - time.time())} left."


def _check_start(args: dict) -> None:
    """F190: a time in the past or a duration out of range is refused before any question."""
    _end_at(args, time.time())


register(Spec(kind="focus.start", title="Start a focus session", risk="change", run=start, check=_check_start,
              describe=lambda a: (f"focus until {_clock(end_time(a['until']))}" if a.get("until")
                                  else f"focus for {_length(a)} minutes"),
              snapshot=_snapshot, undo=_undo,
              args={"minutes": "how long (optional)",
                    "until": "or the clock time it ends: epoch seconds or \"16:00\" (optional)"},
              example={"minutes": 9999}))  # refused by the check: the usertest never silences your banners
register(Spec(kind="focus.stop", title="End the focus session", risk="change", run=stop,
              describe=lambda a: "end the focus session", example={}))
register(Spec(kind="focus.status", title="How long the focus session has left", risk="read", run=_status,
              describe=lambda a: "say how long the focus session has left", example={}))
