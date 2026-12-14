"""Suggestions learned from what you do (v1.36 parts 17-19, D198): Jarvis offers, it never does it by itself.
Part 19 (an error on screen) is its own file, services/screen_errors.py; this file's look calls it.

    await suggest.check(conv, seen, away)   # services/proactive.py, every look (30 s), with the window in front
    suggest.answered(token)                 # proactive's bus listener: you said yes to a question
    suggest.habit_key(seen), app_words(key) # what an app is called (D186's habits use them too)

Part 17, morning setup (kind `routine`). The first hour at the PC from 05:00 (begun before 14:00, F439) is your
morning: what came to the front in it (an app, a Chrome profile, WhatsApp) and the coding agents that started, each
with its workspace, in order (only after a fresh start: up all night and still at it at five is not a morning),
is kept in ~/.jarvis/data/mornings.json (keys and workspace numbers only, 21 days). A step on at least
ROUTINE_DAYS of the last 14 mornings (and on half of them) is part of your routine; two or more such steps make a
group. In the first quarter hour of a morning, after the greeting, when you are free and haven't opened them
yourself yet: "Sir, you usually start with Obsidian on workspace 2, your Work profile on workspace 3 and Claude Code
in Jarvis. Shall I set that up?" A yes runs the steps through the gate (each step is an instant command: "go to
workspace 2", "open obsidian"). After the setup ran SCENE_AFTER times: "Shall I save it as your morning scene?"
(scene.save, so "morning mode" does it). Sites other than WhatsApp and plain terminals are not steps (a terminal is
where an agent runs: the agent is the step).

Part 18, repeated commands become one (kind `routine`). From ~/.jarvis/data/turns.jsonl, the last seven days: your
own instant commands (voice, typed, the screens, the phone; not `cli`, which the usertests drive), one action each,
of risk `change` only (never a read, never something that can lose work or reach people, never something about
the moment: typing, clicking, a timer). A run is commands at
most RUN_GAP_S apart; the same 2-5 commands in the same order, with the same arguments (Jarvis's own description of
each action, "set the volume to 30", is what is compared, never your words), on REPEAT_DAYS days or more, is a
repeat. When you are at the PC and free, at most once a day and never the same repeat twice: "You've run these same
three commands each evening this week, sir: set the volume to 30, open WhatsApp and turn Do Not Disturb on. Shall I
save them as one command, "evening mode"?" (scene.save; the name is the part of the day, numbered when it is taken).
The steps saved are the commands as you said them, each checked to still be the same instant command.
"""

import asyncio
import json
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from jarvis.actions import agents, day, registry, routines
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import config, log, paths
from jarvis.hands import desktop
from jarvis.services import care, delivery, history, screen_errors

logger = log.get("suggest")


def _on(kind: str) -> bool:
    """Is this proactive kind switched on (and the proactive Jarvis at all)?"""
    return bool(config.get("routines.proactive")) and kind in (config.get("proactive.kinds") or [])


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
OFFER_WITHIN_S = 15 * 60  # the setup is offered only in the first quarter hour (later you've done it yourself)
KEEP_DAYS, LOOK_DAYS = 21, 14  # mornings kept; mornings learned from
ROUTINE_DAYS, ROUTINE_SHARE = 3, 0.5  # a step on 3+ of the mornings looked at, and on half of them, is routine
MIN_STEPS, MAX_STEPS = 2, 6  # one step is a habit (D186), not a routine; more than six is not a morning
SCENE_AFTER, SCENE_NAME = 3, "morning"  # after three runs, offer to save the setup as the "morning" scene
TERMINALS = {"foot", "alacritty", "ghostty", "kitty", "wezterm", "konsole", "xterm"}  # where agents run: not steps
ASKED_AFTER_RUN_S = 60  # the scene question waits a minute after the setup ran (the windows are still opening)
# F315 (12-02 to 12-04: offered and declined every day): two no's in a row rest the offer for a week
NO_IN_ROW, REST_DAYS = 2, 7
# in memory: the setup question's token (its yes is counted), when the setup last ran, agents seen this morning
# (and on which day), when part 18 last looked through the turns
STATE: dict = {"token": "", "ran_at": 0.0, "agents": set(), "day": "", "repeats_at": 0.0}


def _file():
    """~/.jarvis/data/mornings.json."""
    return paths.folder("data") / "mornings.json"


def load() -> dict:
    """{"days": {date: {"start": ts, "steps": [[key, workspace], …]}}, "runs": n, "scene_offered": bool,
    "offered": [part 18's repeats already offered], "noes": no's to the setup in a row, "no_at": the last one}."""
    try:
        found = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        found = {}
    return {"days": dict(found.get("days") or {}), "runs": int(found.get("runs") or 0),
            "scene_offered": bool(found.get("scene_offered")), "offered": list(found.get("offered") or []),
            "noes": int(found.get("noes") or 0), "no_at": float(found.get("no_at") or 0)}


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


def _names(covered: list[tuple[str, str]]) -> str:
    """'Obsidian on workspace 2, your Work profile on workspace 3 and Claude Code in Jarvis'."""
    parts = [app_words(key) + (f" on workspace {ws}" if ws and not key.startswith("agent:") else "")
             for key, ws in covered]
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def answered(token: str, yes: bool = True) -> None:
    """An answer to a question (proactive's bus listener): when it was the morning setup, a yes counts one run and
    a no is counted too (F315: NO_IN_ROW no's in a row rest the offer for REST_DAYS)."""
    if not token or token != STATE["token"]:
        return
    STATE.update(token="", ran_at=time.time() if yes else STATE["ran_at"])
    saved = load()
    if yes:
        saved.update(runs=saved["runs"] + 1, noes=0)
    else:
        saved.update(noes=saved["noes"] + 1, no_at=time.time())
    _save(saved)


def resting(saved: dict, now: float) -> bool:
    """Is the setup offer resting after NO_IN_ROW no's in a row (F315)? After REST_DAYS it is offered again."""
    return saved["noes"] >= NO_IN_ROW and now - saved["no_at"] < REST_DAYS * 86400


async def _offer_setup(conv, now: float, today: dict, group: list) -> None:
    """The setup question: the steps not opened yet this morning, when there are at least MIN_STEPS of them."""
    opened = {key for key, _ws in today["steps"]}
    sentences, covered = steps([(key, ws) for key, ws in group if key not in opened])
    if len(covered) < MIN_STEPS:
        return
    day.mark("morning_setup", now)
    actions = [action for s in sentences if (action := orchestrator.step_action(s, "proactive"))]
    outcome = conv.gate.ask(actions, f"Sir, you usually start with {_names(covered)}. Shall I set that up?",
                            "proactive", "your usual morning (D198 part 17)")
    STATE["token"] = outcome.token
    await conv.report(outcome)


async def _offer_scene(conv, group: list) -> None:
    """After SCENE_AFTER runs, once: save the whole setup as the morning scene (scene.save through the gate)."""
    saved = load()
    saved["scene_offered"] = True
    _save(saved)
    sentences, _covered = steps(group)
    action = Action("scene.save", {"name": SCENE_NAME, "steps": sentences}, "proactive")
    question = (f"Your morning setup has run {care._count(saved['runs'])} times now, sir. Shall I save it as your "
                "morning scene? Then \"morning mode\" sets it all up.")
    await conv.report(conv.gate.ask([action], question, "proactive", "the setup ran three times (D198 part 17)"))


async def routine_check(conv, seen: day.Seen, away: bool, now: float | None = None) -> None:
    """Keep this morning's steps; offer the setup early in the morning, and the scene once it has run enough."""
    now = now or time.time()
    loop = asyncio.get_running_loop()
    if away or await loop.run_in_executor(None, morning_of, now) is None:
        return  # outside the morning's first hour nothing is read (no extra Hyprland or /proc look all day)
    front = await loop.run_in_executor(None, desktop.active) if seen.kind != "none" else None
    live = [a.spoken for a in await loop.run_in_executor(None, agents.live)]
    await loop.run_in_executor(None, record, now, seen, front.workspace if front else "", live)
    saved = load()
    today = saved["days"][date.fromtimestamp(now).isoformat()]
    past = [m for d, m in sorted(saved["days"].items(), reverse=True) if d != date.fromtimestamp(now).isoformat()]
    group = routine(past[:LOOK_DAYS])
    if not group or await delivery.why_not(conv):
        return  # nothing learned, or not a moment you can answer: try again at the next look
    if saved["runs"] >= SCENE_AFTER and not saved["scene_offered"] and now - STATE["ran_at"] >= ASKED_AFTER_RUN_S \
            and SCENE_NAME not in routines.scenes():
        await _offer_scene(conv, group)
    elif not day.said("morning_setup") and now - today["start"] <= OFFER_WITHIN_S and care._greeted(now) \
            and not resting(saved, now) and not conv.gate.pending:  # F315: one question at a time
        await _offer_setup(conv, now, today, group)


# ---------- part 18: repeated commands become one ----------

REPEAT_LOOK_DAYS, REPEAT_DAYS = 7, 3  # the last week; the same commands on three days of it
REPEAT_MIN, REPEAT_MAX = 2, 5  # a repeat is two to five commands
RUN_GAP_S = 10 * 60  # commands this close together belong to one run
OWN_ORIGINS = ("voice", "text", "ui", "overlay", "remote:")  # your own commands (not cli: the usertests use it)
REPEAT_EVERY_S = 3600  # the turns file is looked through at most once an hour
# about the moment, not a setup (typing, clicking, copying, a timer for a time, a snooze): never a repeat's step
MOMENT_KINDS = ("input.", "mouse.", "clipboard.", "screen.", "screenshot.", "timer.", "proactive.", "worktime.")
PARTS_OF_DAY = ((12, "morning"), (17, "afternoon"), (24, "evening"))  # a run's start hour -> its name


def _part_of_day(moment: float) -> str:
    """'morning' before 12:00, 'afternoon' before 17:00, else 'evening'."""
    hour = datetime.fromtimestamp(moment).hour
    return next(name for until, name in PARTS_OF_DAY if hour < until)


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


def _repeat_id(key: tuple) -> str:
    """A repeat's identity in mornings.json (what was offered): its kinds and descriptions joined."""
    return " | ".join(f"{kind}: {said}" for kind, said in key)


def _scene_for(entry: dict) -> tuple[str, list[str]] | None:
    """(a free scene name from the part of the day, the steps as you said them); None when a step isn't the same
    instant command any more (an app removed, a rule changed)."""
    texts = [step["text"] for step in entry["steps"]]
    for text, step in zip(texts, entry["steps"], strict=True):
        action = orchestrator.step_action(text)
        if action is None or action.kind != step["kind"]:
            return None
    parts = Counter(_part_of_day(at) for at in entry["starts"])
    name, taken, n = parts.most_common(1)[0][0], routines.scenes(), 2
    base = name
    while name in taken:
        name, n = f"{base} {n}", n + 1
    return name, texts


async def repeat_check(conv, seen: day.Seen, away: bool, now: float | None = None) -> None:
    """At most once a day, when you are free: a repeat not offered before becomes one command (a yes saves it)."""
    now = now or time.time()
    if away or day.said("repeats") or now - STATE.get("repeats_at", 0.0) < REPEAT_EVERY_S:
        return
    if now - day.said("morning_setup") < OFFER_WITHIN_S or await delivery.why_not(conv):
        return  # the morning question goes first; and only when you can answer now
    STATE["repeats_at"] = now
    loop = asyncio.get_running_loop()
    turns = await loop.run_in_executor(None, history.read_jsonl, "turns.jsonl")
    offered = set(load().get("offered") or [])
    since = now - REPEAT_LOOK_DAYS * 86400
    for entry in repeats(command_runs(turns, since)):
        if _repeat_id(entry["key"]) in offered or (scene := _scene_for(entry)) is None:
            continue
        name, texts = scene
        saved = load()
        saved["offered"] = sorted({*saved["offered"], _repeat_id(entry["key"])})
        _save(saved)
        day.mark("repeats", now)
        what = care._joined([step["said"] for step in entry["steps"]])
        when = Counter(_part_of_day(at) for at in entry["starts"]).most_common(1)[0][0]
        question = (f"You've run these same {care._count(len(texts))} commands each {when} this week, sir: {what}. "
                    f"Shall I save them as one command, \"{name} mode\"?")
        action = Action("scene.save", {"name": name, "steps": texts}, "proactive")
        await conv.report(conv.gate.ask([action], question, "proactive", "repeated commands (D198 part 18)"))
        return


# ---------- the look ----------

async def check(conv, seen: day.Seen, away: bool, now: float | None = None) -> None:
    """Every look: each part on its own kind; one failing never stops the others."""
    for kind, part in (("routine", routine_check), ("routine", repeat_check), ("screen", screen_errors.check)):
        if _on(kind):
            try:
                await part(conv, seen, away, now)
            except Exception as error:  # a bad look at one part must never stop the watcher
                logger.warning("suggest %s: %s", kind, error)
