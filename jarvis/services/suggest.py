"""Learned from what you do (v1.36 parts 17-19, D198; D325): your usual morning start and the commands you repeat.
Part 19 (an error on screen) is its own file, services/screen_errors.py; this file's look calls it.

    await suggest.check(conv, seen, away)   # services/proactive.py, every look (30 s), with the window in front
    suggest.mornings_learned(now)           -> your usual morning steps [(key, workspace)] ([] = none yet)
    suggest.steps(group)                    -> (the instant commands that set them up, the steps covered)
    suggest.repeats(command_runs(turns, since))  -> commands you ran together on several days
    suggest.habit_key(seen), app_words(key) # what an app is called (D186's habits use them too)

Since D325 nothing here offers anything: whether to offer your usual start, or to save repeated commands as one
scene, is the mind's choice (services/mind.py), from these facts in its report (services/senses.py).

Part 17, your morning. The first hour at the PC from 05:00 (begun before 14:00, F439) is your morning: what came to
the front in it (an app, a Chrome profile, WhatsApp) and the coding agents that started, each with its workspace,
in order (only after a fresh start: up all night and still at it at five is not a morning), is kept in
~/.jarvis/data/mornings.json (keys and workspace numbers only, 21 days). A step on at least ROUTINE_DAYS of the
last 14 mornings (and on half of them) is part of your routine; two or more such steps make a group. Sites other
than WhatsApp and plain terminals are not steps (a terminal is where an agent runs: the agent is the step).

Part 18, repeated commands. From ~/.jarvis/data/turns.jsonl, the last seven days: your own instant commands
(voice, typed, the screens, the phone; not `cli`, which the usertests drive), one action each, of risk `change`
only (never a read, never something that can lose work or reach people, never something about the moment: typing,
clicking, a timer). A run is commands at most RUN_GAP_S apart; the same 2-5 commands in the same order, with the
same arguments (Jarvis's own description of each action is compared, never your words), on REPEAT_DAYS days or
more, is a repeat.
"""

import asyncio
import json
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from jarvis.actions import agents, day, registry
from jarvis.brain import orchestrator
from jarvis.core import config, log, paths
from jarvis.hands import desktop
from jarvis.services import care, screen_errors

logger = log.get("suggest")


# ---------- what an app is called (D186, moved from proactive.py) ----------

# how Jarvis names an app in a sentence (the totals' short names otherwise, with a capital letter)
APP_WORDS = {"code": "VS Code", "web.whatsapp.com": "WhatsApp", "vlc": "VLC", "claude": "Claude",
             "nautilus": "Files", "obsidian": "Obsidian", "alacritty": "the terminal", "ghostty": "the terminal"}


def habit_key(seen: day.Seen) -> str:
    """What a habit is about: the app in front, or for Chrome its profile ("Chrome:Work"); '' for nothing to learn
    (no window, the screensaver, a Chrome window whose profile isn't known)."""
    if seen.kind == "none" or not seen.app or seen.app in ("screensaver", day.READER):  # F280
        return ""
    if seen.app == "Chrome":
        return f"Chrome:{seen.profile}" if seen.profile else ""
    return seen.app


def app_words(key: str) -> str:
    """'Chrome:Work' -> 'your Work profile', 'web.whatsapp.com' -> 'WhatsApp', 'code' -> 'VS Code',
    'agent:Claude Code in Jarvis' -> 'Claude Code in Jarvis'."""
    if key.startswith("Chrome:"):
        return f"your {key.split(':', 1)[1]} profile"
    if key.startswith("agent:"):
        return key.split(":", 1)[1]
    return APP_WORDS.get(key.lower(), key[:1].upper() + key[1:])


# ---------- part 17: the mornings, kept ----------

MORNING_FROM = 5  # a morning starts at your first look at the PC from 05:00 (the greeting's hour)
MORNING_UNTIL = 14  # F439 (D310): ... and before 14:00; a first look in the evening is not a morning (no setup offer)
MORNING_S = 3600  # ... and what comes to the front in its first hour is kept
KEEP_DAYS, LOOK_DAYS = 21, 14  # mornings kept; mornings learned from
ROUTINE_DAYS, ROUTINE_SHARE = 3, 0.5  # a step on 3+ of the mornings looked at, and on half of them, is routine
MIN_STEPS, MAX_STEPS = 2, 6  # one step is a habit (D186), not a routine; more than six is not a morning
TERMINALS = {"foot", "alacritty", "ghostty", "kitty", "wezterm", "konsole", "xterm"}  # where agents run: not steps
# in memory: the agents seen this morning (and on which day)
STATE: dict = {"agents": set(), "day": ""}


def _file():
    """~/.jarvis/data/mornings.json."""
    return paths.folder("data") / "mornings.json"


def load() -> dict:
    """{"days": {date: {"start": ts, "steps": [[key, workspace], …]}}} (older keys from before D325 are dropped)."""
    try:
        found = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        found = {}
    return {"days": dict(found.get("days") or {})}


def _save(record: dict) -> None:
    """Write the mornings, dropping the ones older than KEEP_DAYS."""
    oldest = (date.today() - timedelta(days=KEEP_DAYS)).isoformat()
    record["days"] = {d: v for d, v in record["days"].items() if d >= oldest}
    paths.write_text_atomic(_file(), json.dumps(record, indent=1))


def _step_key(seen: day.Seen) -> str:
    """A morning step from the window in front: an app, a Chrome profile, WhatsApp; '' for a site or a terminal."""
    key = habit_key(seen)
    if not key or key.lower() in TERMINALS:
        return ""
    if "." in key and key != "web.whatsapp.com":
        return ""  # a site in a browser ("youtube.com"): pages are not set up in the morning
    return key


def morning_of(now: float) -> dict | None:
    """This morning's record while its first hour lasts (started at your first look from 05:00 and before 14:00);
    None otherwise."""
    today = date.fromtimestamp(now).isoformat()
    morning = load()["days"].get(today)
    if morning is None:
        fresh = MORNING_FROM <= datetime.fromtimestamp(now).hour < MORNING_UNTIL and _fresh_start()
        return {"start": round(now), "steps": [], "new": True} if fresh else None
    return morning if now - morning["start"] <= MORNING_S else None


def _fresh_start() -> bool:
    """Is today a fresh start: first at the PC from 05:00, or back after a night's rest that ended from 05:00? Up
    all night and still at it at five is not a morning (what is in front then is the night's work, not a routine)."""
    found = day.today()
    since = float(found.get("active_from") or 0)
    if not since or datetime.fromtimestamp(since).hour >= MORNING_FROM:
        return True
    return any(end - start >= care.REST_S and datetime.fromtimestamp(end).hour >= MORNING_FROM
               for start, end in found.get("rests") or [])


def record(now: float, seen: day.Seen, workspace: str, agents_now: list[str]) -> None:
    """Keep what is in front, and agents that started, during this morning's first hour (each step once, in
    order). Agents already running when the morning began (or when Jarvis started) are not steps."""
    today = date.fromtimestamp(now).isoformat()
    saved = load()
    morning = saved["days"].get(today)
    if STATE.get("day") != today:  # the first look this morning (or since a restart): what runs already is not new
        STATE.update(day=today, agents=set(agents_now))
    new_agents = [f"agent:{spoken}" for spoken in agents_now if spoken not in STATE["agents"]]
    STATE["agents"] |= set(agents_now)
    if morning is None:
        morning = saved["days"][today] = {"start": round(now), "steps": []}
    known = {key for key, _ws in morning["steps"]}
    for key in [k for k in (_step_key(seen), *new_agents) if k and k not in known]:
        morning["steps"].append([key, workspace])  # an agent just started is usually the window in front
        known.add(key)
    _save(saved)


# ---------- part 17: the routine, learned ----------

def routine(mornings: list[dict]) -> list[tuple[str, str]]:
    """Your usual morning steps [(key, workspace)], in their usual order; [] with fewer than MIN_STEPS."""
    mornings = [m for m in mornings if m.get("steps")]
    if len(mornings) < ROUTINE_DAYS:
        return []
    days, places, where = Counter(), {}, {}
    for morning in mornings:
        for index, (key, workspace) in enumerate(morning["steps"]):
            days[key] += 1
            places.setdefault(key, []).append(index)
            where.setdefault(key, Counter())[workspace] += 1
    usual = [key for key, n in days.items() if n >= ROUTINE_DAYS and n >= ROUTINE_SHARE * len(mornings)]
    usual.sort(key=lambda k: sorted(places[k])[len(places[k]) // 2])  # by the median place in the morning
    group = [(key, where[key].most_common(1)[0][0]) for key in usual[:MAX_STEPS]]
    return group if len(group) >= MIN_STEPS else []


def _open_words(key: str) -> str:
    """The instant command that opens one step: 'open chrome in Work profile', 'open whatsapp' …"""
    if key.startswith("Chrome:"):
        return f"open chrome in {key.split(':', 1)[1]} profile"
    if key == "web.whatsapp.com":
        return "open whatsapp"
    if key.startswith("agent:"):
        # an agent in your home folder is opened without a project (agent.start's default is home, F203)
        return f"open {key.split(':', 1)[1].lower()}".removesuffix(f" in {Path.home().name.lower()}")
    return f"open {app_words(key).lower()}"


def steps(group: list[tuple[str, str]]) -> tuple[list[str], list[tuple[str, str]]]:
    """(the instant commands that set the group up, the steps they cover). A step whose command Jarvis doesn't know
    (an app that isn't installed) is left out, never guessed."""
    sentences, covered, current = [], [], ""
    for key, workspace in group:
        opening = _open_words(key)
        if orchestrator.step_action(opening) is None:
            continue
        if workspace and workspace != current:
            sentences.append(f"go to workspace {workspace}")
            current = workspace
        sentences.append(opening)
        covered.append((key, workspace))
    return sentences, covered


def mornings_learned(now: float) -> list[tuple[str, str]]:
    """Your usual morning steps from the mornings before today ([] when there aren't enough yet)."""
    today = date.fromtimestamp(now).isoformat()
    past = [m for d, m in sorted(load()["days"].items(), reverse=True) if d != today]
    return routine(past[:LOOK_DAYS])


async def morning_check(conv, seen: day.Seen, away: bool, now: float | None = None) -> None:
    """Keep this morning's steps while its first hour lasts (nothing is read the rest of the day)."""
    now = now or time.time()
    loop = asyncio.get_running_loop()
    if away or await loop.run_in_executor(None, morning_of, now) is None:
        return  # outside the morning's first hour nothing is read (no extra Hyprland or /proc look all day)
    front = await loop.run_in_executor(None, desktop.active) if seen.kind != "none" else None
    live = [a.spoken for a in await loop.run_in_executor(None, agents.live)]
    await loop.run_in_executor(None, record, now, seen, front.workspace if front else "", live)


# ---------- part 18: repeated commands ----------

REPEAT_LOOK_DAYS, REPEAT_DAYS = 7, 3  # the last week; the same commands on three days of it
REPEAT_MIN, REPEAT_MAX = 2, 5  # a repeat is two to five commands
RUN_GAP_S = 10 * 60  # commands this close together belong to one run
OWN_ORIGINS = ("voice", "text", "ui", "overlay", "remote:")  # your own commands (not cli: the usertests use it)
# about the moment, not a setup (typing, clicking, copying, a timer for a time, a snooze): never a repeat's step
MOMENT_KINDS = ("input.", "mouse.", "clipboard.", "screen.", "screenshot.", "timer.", "proactive.", "worktime.")


def command_runs(turns: list[dict], since: float) -> dict[str, list[list[dict]]]:
    """Your runs of instant commands per day since `since`: {date: [[{kind, said, text, at}, …], …]}."""
    runs: dict[str, list[list[dict]]] = {}
    last_at = 0.0
    for turn in turns:
        acts = turn.get("actions") or []
        origin, at = str(turn.get("origin") or ""), float(turn.get("at") or 0)
        if at < since or turn.get("tier") != "rule" or len(acts) != 1 or acts[0].get("status") != "done":
            continue
        if not origin.startswith(OWN_ORIGINS):
            continue
        kind = str(acts[0].get("kind") or "")
        if kind.startswith(MOMENT_KINDS):
            continue
        try:
            spec = registry.get(kind)
        except KeyError:
            continue
        # reads aren't worth a command; loss / floor / always things never run unasked in a scene; a kind whose
        # risk depends on its arguments (power: sleep is loss) is left out, since the turn doesn't keep them
        if spec.risk != "change" or spec.risk_of:
            continue
        step = {"kind": kind, "said": str(acts[0].get("said") or ""), "text": str(turn.get("text") or ""), "at": at}
        day_runs = runs.setdefault(date.fromtimestamp(at).isoformat(), [])
        if day_runs and at - last_at <= RUN_GAP_S:
            day_runs[-1].append(step)
        else:
            day_runs.append([step])
        last_at = at
    return runs


def repeats(runs: dict[str, list[list[dict]]]) -> list[dict]:
    """The same REPEAT_MIN-REPEAT_MAX commands in the same order on REPEAT_DAYS days or more, longest first; each
    {"key": its identity, "steps": the newest run's steps, "days": n, "starts": [when each day's run began]}."""
    found: dict[tuple, dict] = {}
    for day_runs in runs.values():
        seen_today = set()
        for run in day_runs:
            for size in range(REPEAT_MIN, REPEAT_MAX + 1):
                for first in range(len(run) - size + 1):
                    part = run[first:first + size]
                    key = tuple((step["kind"], step["said"]) for step in part)
                    if key in seen_today or len(set(key)) < len(key):
                        continue  # once a day; a command twice in one sequence is a mistake, not a routine
                    seen_today.add(key)
                    entry = found.setdefault(key, {"key": key, "days": 0, "starts": []})
                    entry.update(days=entry["days"] + 1, steps=part)
                    entry["starts"].append(part[0]["at"])
    usual = [entry for entry in found.values() if entry["days"] >= REPEAT_DAYS]
    usual.sort(key=lambda e: (-len(e["key"]), -e["days"]))
    # a shorter repeat inside a longer one is the same habit: only the longest is kept
    kept = []
    for entry in usual:
        inside = any(_contains(longer["key"], entry["key"]) for longer in kept)
        if not inside:
            kept.append(entry)
    return kept


def _contains(longer: tuple, shorter: tuple) -> bool:
    """Is `shorter` a run of steps inside `longer`?"""
    return any(longer[i:i + len(shorter)] == shorter for i in range(len(longer) - len(shorter) + 1))


# ---------- the look ----------

async def check(conv, seen: day.Seen, away: bool, now: float | None = None) -> None:
    """Every look, while the proactive Jarvis is on: keep the morning; look for an error on screen (only with
    proactive.watch_screen). One failing never stops the other."""
    if not config.get("routines.proactive"):
        return
    parts = [morning_check] + ([screen_errors.check] if config.get("proactive.watch_screen") else [])
    for part in parts:
        try:
            await part(conv, seen, away, now)
        except Exception as error:  # a bad look at one part must never stop the watcher
            logger.warning("suggest %s: %s", part.__name__, error)
