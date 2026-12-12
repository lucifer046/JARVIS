"""Timers and reminders (family F): "timer for 10 minutes", "remind me at 9 pm to call mom".

    timers.start()                      # daemon start: load saved timers, schedule them
    timers.add(time.time() + 600, "")   # a 10-minute timer
    timers.ON_DUE.append(callback)      # the daemon speaks when one is due

A timer and a reminder are the same thing: a time and an optional text. They are saved in
~/.jarvis/data/timers.json, so they survive a restart; one that came due while Jarvis was off
fires as soon as Jarvis is back (and says it is late). When one is due: a desktop notification,
then every ON_DUE callback (the daemon plays a sound and says it).
"""

import datetime
import json
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass

from jarvis.core import config, log, paths, platform
from jarvis.hands import macos_system, tools

logger = log.get("hands")
LATE_S = 60  # due more than a minute ago = it fired while Jarvis was off


@dataclass
class Timer:
    """One timer or reminder."""
    id: str
    due: float  # epoch seconds
    text: str  # what to remind you of ('' for a plain timer)
    late: bool = False  # set when it fires after Jarvis was off at the due time

    def words(self) -> str:
        """What Jarvis says when it is due."""
        what = f"Reminder: {self.text}." if self.text else "Your timer is done."
        return f"{what} Sorry, I was off when it was due." if self.late else what


ON_DUE: list[Callable[[Timer], None]] = []
NOTIFY: dict = {"ok": True}  # did the last desktop notification work? (False: no notification service, F29)
# each timer fires on its own thread: two due together must not both log the same failure (F415)
_NOTIFY_LOCK = threading.Lock()
_TIMERS: dict[str, tuple[Timer, threading.Timer | None]] = {}
_LOCK = threading.Lock()
_STATE = {"running": False}


def _file():
    """Where timers are saved."""
    return paths.folder("data") / "timers.json"


def _save() -> None:
    """Write every pending timer (private file; reminder text is yours)."""
    file = _file()
    file.write_text(json.dumps([asdict(t) for t, _ in _TIMERS.values()], indent=1), encoding="utf-8")
    file.chmod(0o600)


def _schedule(timer: Timer) -> threading.Timer | None:
    """Start the countdown thread for a timer (only while the daemon runs timers)."""
    if not _STATE["running"]:
        return None
    countdown = threading.Timer(max(0.0, timer.due - time.time()), _fire, [timer.id])
    countdown.daemon = True  # never keeps Jarvis from exiting
    countdown.start()
    return countdown


def _fire(timer_id: str) -> None:
    """A timer is due: forget it, notify, then tell the daemon."""
    with _LOCK:
        entry = _TIMERS.pop(timer_id, None)
        _save()
    if entry is None:  # cancelled at the last moment
        return
    timer = entry[0]
    logger.info("timer %s due", timer.id)
    try:
        # v1.42: the title is the assistant's own name; the app name stays Jarvis (the desktop's rules use it)
        if platform.system() == "macos":  # D305: shown by the Jarvis app
            macos_system.notify(config.assistant_name(), timer.words())
        else:
            tools.change(["notify-send", "--app-name=Jarvis", "--urgency=critical", config.assistant_name(),
                          timer.words()])
        NOTIFY["ok"] = True
    except Exception as error:  # the spoken part still happens, and the overlay shows it (F29)
        with _NOTIFY_LOCK:  # F415: read and set together, so only the first of two timers logs it
            first, NOTIFY["ok"] = NOTIFY["ok"], False
        if first:  # F29: logged once while it keeps failing, not at every timer
            logger.warning("timer notification failed (no notification service?): %s", error)
    for callback in ON_DUE:
        callback(timer)


# ---------- daemon start / stop ----------

def start() -> None:
    """Load saved timers and start counting (daemon start). Late ones fire right away."""
    with _LOCK:
        _STATE["running"] = True
        try:
            saved = json.loads(_file().read_text(encoding="utf-8")) if _file().exists() else []
        except ValueError:
            saved = []
        now = time.time()
        for item in saved:
            timer = Timer(**item)
            timer.late = timer.due < now - LATE_S
            _TIMERS[timer.id] = (timer, _schedule(timer))


def stop() -> None:
    """Stop every countdown (daemon shutdown). The timers stay saved for next time."""
    with _LOCK:
        _STATE["running"] = False
        for _timer, countdown in _TIMERS.values():
            if countdown:
                countdown.cancel()
        _TIMERS.clear()


# ---------- what actions use ----------

def add(due: float, text: str = "") -> Timer:
    """Set a timer/reminder for epoch time `due`."""
    timer = Timer(secrets.token_hex(3), float(due), text.strip())
    if tools.DRY_RUN is not None:
        tools.DRY_RUN.append(f"timer at {time.strftime('%H:%M:%S', time.localtime(due))}: {timer.text!r}")
        return timer
    with _LOCK:
        _TIMERS[timer.id] = (timer, _schedule(timer))
        _save()
    return timer


def pending() -> list[Timer]:
    """Timers still to come, soonest first."""
    with _LOCK:
        return sorted((t for t, _ in _TIMERS.values()), key=lambda t: t.due)


def cancel(which: str = "next", due: float | None = None) -> int:
    """Cancel 'next' (soonest), 'last' (newest set), 'all', or the one due at `due`. Returns how many."""
    with _LOCK:
        timers = sorted((t for t, _ in _TIMERS.values()), key=lambda t: t.due)
        if due is not None:
            chosen = [t for t in timers if abs(t.due - due) < 0.5]
        elif which == "all":
            chosen = timers
        elif which == "last":
            chosen = [list(_TIMERS.values())[-1][0]] if _TIMERS else []  # dicts keep the order timers were set
        else:
            chosen = timers[:1]
        if tools.DRY_RUN is not None:
            tools.DRY_RUN.append(f"cancel {len(chosen)} timer(s)")
            return len(chosen)
        for timer in chosen:
            countdown = _TIMERS.pop(timer.id)[1]
            if countdown:
                countdown.cancel()
        _save()
        return len(chosen)


def describe_due(due: float) -> str:
    """'in 10 minutes' / 'at 9:00 PM' / 'at 9:00 PM tomorrow' / 'at 9:00 PM on Friday' / 'at 9:00 PM on 25
    November' — how a due time is said out loud. (It said "tomorrow" for any later day: fixed in v1.19.)"""
    seconds = round(due - time.time())
    if seconds < 3600:
        minutes, rest = divmod(max(0, seconds), 60)
        if minutes == 0:
            return f"in {rest} seconds"
        return f"in {minutes} minute{'s' * (minutes != 1)}" + (f" {rest} seconds" if rest and minutes < 5 else "")
    days = (datetime.date.fromtimestamp(due) - datetime.date.today()).days
    if days <= 0:
        day = ""
    elif days == 1:
        day = " tomorrow"
    elif days < 7:
        day = time.strftime(" on %A", time.localtime(due))
    else:
        day = time.strftime(" on %-d %B", time.localtime(due))
    return f"at {time.strftime('%-I:%M %p', time.localtime(due))}{day}"
