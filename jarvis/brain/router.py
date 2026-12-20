"""Which brain answers, and which are resting after a failure: the ONE failover authority (brain.md §3).

    router.chain(hard=False)   -> ["claude", "groq"]  (the order from brain.providers)
    router.chain(hard=True)    -> ["sonnet", "claude", "groq"]
    router.chain(coding=True)  -> ["coding", "claude", "groq"]  (the coding desk first, D182)
    router.unavailable("groq") -> "Groq is paused (brain.groq)"  ('' = may be tried now)
    router.failed("claude", "limited", "usage limit reached")   # rests for 30 minutes, or until the reset it names
    router.status()            -> one line per brain, for Settings and `ctl brains`

Ported from Kayra's provider_router: the failure KIND decides how long a brain rests (HTTP status
first, a server's Retry-After wins), nothing sleeps or retries in a loop, and a resting brain is
simply skipped. The orchestrator moves to the next brain only before the answer has started
(no text spoken and no tool run yet), so an answer is never spliced and no action runs twice.

v1 answers with Claude only (D181): the local model is no longer a brain, and Groq is built but paused
(brain.groq = false) until the owner turns it on.
"""

import re
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from jarvis.brain.claude import agent as claude_agent
from jarvis.core import config
from jarvis.hands import tools as hand_tools

# how long a brain rests after each kind of failure (seconds)
REST_S = {"limited": 30 * 60,  # Claude plan usage limit (Auren: retry after 30 min); Groq sends Retry-After
          "auth": 60 * 60,  # key refused: until you change the key (changing it clears this)
          "bad": 10 * 60,  # request refused, e.g. model not found or no credit: retrying won't help soon
          "down": 60, "timeout": 60, "server": 60}
NAMES = {"claude": "Claude Haiku", "sonnet": "Claude Sonnet", "coding": "the coding desk", "groq": "Groq"}
SAME_PLAN = ("claude", "sonnet", "coding")  # one Claude plan and one claude command: a limit or a missing CLI is shared

_RESTING: dict[str, tuple[float, str]] = {}  # brain -> (until, why)


def chain(hard: bool = False, coding: bool = False) -> list[str]:
    """The brains to try, in order. A question for Sonnet (D226) tries it first (T3); a coding-agent request the coding
    desk (D182); then the normal chain (so a failure before the answer starts falls back to Jarvis's own Haiku)."""
    order = [p for p in config.get("brain.providers") if p in ("claude", "groq")]  # an old "local" is ignored (D181)
    first = ["sonnet"] if hard else ["coding"] if coding else []
    return (first if "claude" in order else []) + order


def sonnet_on() -> bool:
    """Does Sonnet do the screen agent's second look and research? brain.sonnet = false: Haiku does them (D148)."""
    return bool(config.get("brain.sonnet"))


def questions_sonnet() -> bool:
    """Does Sonnet answer questions (D226)? Its own setting: brain.sonnet doesn't matter for them."""
    return config.get("brain.question_model") == "sonnet"


def unavailable(provider: str) -> str:
    """'' if this brain may be tried now, else why not (said plainly, never guessed)."""
    if not config.get("brain.enabled"):
        return "my brains are switched off (brain.enabled)"
    if provider == "sonnet" and not sonnet_on() and not questions_sonnet():
        return "Sonnet is off (brain.question_model, brain.sonnet): Haiku answers"
    if provider == "groq" and not config.get("brain.groq"):
        return "Groq is paused (brain.groq)"  # D181: Claude only in v1, Groq kept for later
    until, why = _RESTING.get(provider, (0.0, ""))
    if until > time.time():
        return f"{NAMES[provider]} is resting for {_minutes(until - time.time())} after: {why}"
    if provider in SAME_PLAN and claude_agent.CLAUDE == ["claude"] and not hand_tools.have("claude"):
        return "the claude command isn't installed"  # a test's fake CLI counts as present
    if provider == "groq" and not config.secret("GROQ_API_KEY"):
        return "there is no Groq key"
    return ""


def failed(provider: str, kind: str, why: str, retry_after: float | None = None) -> None:
    """A brain failed: rest it for the kind's time (or the server's Retry-After). A usage limit rests until the
    reset time its message names, when it names one."""
    if kind == "limited":
        retry_after = retry_after or reset_in(why)
        # the rest of Jarvis looks for these words to tell a limit from an outage (F491: the new wording lacks them)
        why = why if "usage limit" in why.lower() else f"usage limit: {why}"
    _RESTING[provider] = (time.time() + (retry_after or REST_S.get(kind, 60)), why)
    if provider in SAME_PLAN and kind in ("limited", "down"):  # the same plan and the same command: all of them
        for other in SAME_PLAN:
            _RESTING[other] = _RESTING[provider]


def succeeded(provider: str) -> None:
    """A brain answered: it is no longer resting."""
    _RESTING.pop(provider, None)


def reset() -> None:
    """A brain setting or key changed: give every brain a fresh chance."""
    _RESTING.clear()


def resting_until(provider: str) -> float:
    """When a resting brain may answer again (0.0 when it isn't resting): v1.36 part 7 says a long rest out loud."""
    until, _why = _RESTING.get(provider, (0.0, ""))
    return until if until > time.time() else 0.0


def status() -> list[dict]:
    """Every brain in the chain with its state: {name, label, ok, why}."""
    return [{"name": p, "label": NAMES[p], "ok": not unavailable(p), "why": unavailable(p)}
            for p in dict.fromkeys(chain(hard=True) + chain(coding=True))]


def _minutes(seconds: float) -> str:
    """600 -> '10 minutes', 50 -> 'a minute'."""
    minutes = round(seconds / 60)
    return "a minute" if minutes <= 1 else f"{minutes} minutes"


# F491: "resets 11:30pm (Asia/Kolkata)", "resets 9am", "resets Dec 23, 4am", "resets 23:30"
RESET = re.compile(r"\bresets?\s+(?:(?P<month>[A-Za-z]{3,9})\s+(?P<day>\d{1,2}),?\s+(?:at\s+)?)?"
                   r"(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<half>am|pm)?(?:\s*\((?P<zone>[^)]+)\))?",
                   re.IGNORECASE)
LONGEST_REST_S = 8 * 24 * 3600  # a reset further away than a weekly limit's is read wrongly: the usual rest instead


def reset_in(message: str, now: datetime | None = None) -> float | None:
    """Seconds from now until the reset time a usage-limit message names (plus a minute, so the plan has surely
    reset), or None when it names none that can be read. A time alone is its next coming; the zone in brackets
    counts, else this PC's own."""
    found = RESET.search(message)
    if not found:
        return None
    hour, minute = int(found["hour"]), int(found["minute"] or 0)
    if found["half"]:
        hour = hour % 12 + (12 if found["half"].lower() == "pm" else 0)
    try:
        zone = ZoneInfo(found["zone"].strip()) if found["zone"] else None
    except (ZoneInfoNotFoundError, ValueError):
        zone = None
    if now is None:
        now = datetime.now(zone) if zone else datetime.now().astimezone()
    elif zone:
        now = now.astimezone(zone)  # the reset is read in its own zone
    try:
        when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if found["month"]:
            month = datetime.strptime(found["month"][:3].title(), "%b").month
            when = when.replace(month=month, day=int(found["day"]))
            if when <= now:
                when = when.replace(year=when.year + 1)
        elif when <= now - timedelta(minutes=30):
            when += timedelta(days=1)
        elif when <= now:  # it just passed (a try a minute after the reset, before the plan caught up): not tomorrow
            return None
    except ValueError:  # 25:00, February 30, a word that isn't a month
        return None
    seconds = (when - now).total_seconds() + 60
    return seconds if 0 < seconds <= LONGEST_REST_S else None
