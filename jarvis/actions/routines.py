"""Routines (localbrain.md §4, D15, v1.25): scenes, the morning briefing, the evening wrap-up and proactive alerts.

    scene.save   {name, steps}   "study": ["do not disturb on", "go to workspace 3", "open obsidian"]: every step must
                                 be an instant command (checked when saved), so a scene runs the same every time
    scene.list / scene.delete    (the scene itself is run by the orchestrator: its steps go through the gate in
                                 order, a step that asks keeps the rest for after the yes)
    routine.briefing {}          the time, today's events and reminders you saved, timers, battery; today's events
                                 from your calendars (routines.briefing_calendar) and the important unread mail
                                 of each profile in routines.mail_profiles (v1.41, D273)
    routine.wrapup   {}          today's numbers, what you asked most, (v1.35) your work and study time and (v1.41)
                                 how tomorrow starts in your calendars; saved
                                 as a memory, so "what did we do yesterday" works without keeping the day's
                                 history in plain text (D66)
    alerts(state)                proactive checks (battery, disk, CPU temperature), each at most once an hour;
                                 the "system" kind of services/proactive.py (v1.35, D183)

Scenes live in ~/.jarvis/data/scenes.json. Nothing here speaks by itself: services/routines.py and
services/proactive.py decide when.
"""

import json
import re
import shutil
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from jarvis.actions import calendar, day, memory  # calendar: v1.41's agenda and mail lines (registers it)
from jarvis.actions.registry import Spec, register
from jarvis.core import config, paths
from jarvis.hands import system, timers

ALERT_EVERY_S = 3600  # the same alert at most once an hour
BATTERY_LOW, DISK_FULL, CPU_HOT = 15, 95, 90  # percent, percent, °C


# ---------- scenes ----------

def _scenes_file():
    """~/.jarvis/data/scenes.json."""
    return paths.folder("data") / "scenes.json"


def scenes() -> dict[str, list[str]]:
    """Every scene: name -> its steps (sentences)."""
    try:
        return json.loads(_scenes_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def scene_name(words: str) -> str:
    """'Study Mode!' -> 'study' (a trailing "mode" / "scene" is part of how it's said, not of the name)."""
    name = " ".join(re.findall(r"[a-z0-9]+", words.lower()))
    return re.sub(r"\s+(?:mode|scene|routine)$", "", name).removeprefix("the ").strip()


CHECK_STEP = None  # set by the orchestrator: sentence -> True if it is an instant command (actions can't import brain)


def _save_scene(args: dict) -> str:
    """Save a scene; every step must be an instant command (said back otherwise), at most 10."""
    name = scene_name(str(args.get("name") or ""))
    steps = args.get("steps") or []
    if isinstance(steps, str):
        steps = [s for s in re.split(r",|;| then | and then ", steps)]
    steps = [s.strip() for s in steps if s and s.strip()][:10]
    if not name or not steps:
        raise ValueError("a scene needs a name and at least one step")
    unknown = [s for s in steps if CHECK_STEP and not CHECK_STEP(s)]
    if unknown:
        raise ValueError(f"these steps aren't instant commands I know: {', '.join(unknown)}")
    saved = scenes()
    saved[name] = steps
    paths.write_text_atomic(_scenes_file(), json.dumps(saved, indent=1, ensure_ascii=False))
    return f"Saved the {name} scene: {len(steps)} step{'s' if len(steps) != 1 else ''}."


def _delete_scene(args: dict) -> str:
    """Delete a scene."""
    name, saved = scene_name(str(args.get("name") or "")), scenes()
    if saved.pop(name, None) is None:
        raise LookupError(f"I have no {name} scene")
    paths.write_text_atomic(_scenes_file(), json.dumps(saved, indent=1, ensure_ascii=False))
    return f"Deleted the {name} scene."


def _list_scenes(_args: dict) -> str:
    """'study: do not disturb on, go to workspace 3 …'."""
    saved = scenes()
    if not saved:
        return "No scenes yet. Say: create a scene called study: do not disturb on, go to workspace 3."
    return "\n".join(f"{name}: {', '.join(steps)}" for name, steps in sorted(saved.items()))


# ---------- reading the machine ----------

def battery() -> tuple[int | None, bool]:
    """(battery percent or None without a battery, discharging?) from hands/system.battery()'s sentence."""
    text = system.battery()
    found = re.search(r"(\d+) %", text)
    return (int(found.group(1)) if found else None), "discharging" in text


POWER_SUPPLY = Path("/sys/class/power_supply")  # tests point it at a fake folder


def battery_drain() -> tuple[float, float] | None:
    """(what is left, how fast it goes per hour) in one unit, while the battery is discharging; None on mains, with
    no battery, or when it doesn't say (v1.36 part 6, D198). Laptops report energy (µWh) and power (µW), or charge
    (µAh) and current (µA), as this ASUS does: either pair gives the hours left as left / rate."""
    for bat in sorted(POWER_SUPPLY.glob("BAT*")):
        try:
            if (bat / "status").read_text().strip() != "Discharging":
                return None
            for left, rate in (("energy_now", "power_now"), ("charge_now", "current_now")):
                if (bat / left).exists() and (bat / rate).exists():
                    amount, speed = float((bat / left).read_text()), abs(float((bat / rate).read_text()))
                    return (amount, speed) if speed > 0 else None
        except (OSError, ValueError):
            return None
    return None


def cpu_hot() -> int | None:
    """The CPU temperature in °C, None without a sensor."""
    try:
        found = re.search(r"(\d+) °C", system.cpu_temperature())
    except Exception:  # hands' Unavailable: no sensor on this machine
        return None
    return int(found.group(1)) if found else None


# ---------- the morning briefing ----------

def _events_soon() -> list[str]:
    """Events you asked Jarvis to remember for today and tomorrow."""
    tomorrow_end = (datetime.now() + timedelta(days=1)).replace(hour=23, minute=59, second=59).timestamp()
    rows = memory.everything()["active"]
    return [m["text"] for m in rows if m["valid_until"] and m["valid_until"] <= tomorrow_end]


def briefing() -> str:
    """The briefing text (a few short sentences, for speaking). Browser parts only when switched on."""
    now = datetime.now()
    hour = now.hour
    part = "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"
    name = config.user_name()
    lines = [f"{part}{', ' + name if name else ''}. It's {now:%A %d %B}, {now:%H:%M}."]
    soon = _events_soon()
    if soon:
        lines.append("Coming up: " + "; ".join(soon[:4]) + ".")
    due = [t for t in timers.pending() if t.due - time.time() < 86400]
    if due:
        lines.append(f"{len(due)} timer{'s' if len(due) != 1 else ''} or reminder{'s' if len(due) != 1 else ''} set.")
    level, draining = battery()
    if level is not None and level < 30 and draining:
        lines.append(f"Battery is at {level} percent.")
    if config.get("routines.briefing_calendar"):
        lines += _calendar_lines()
    lines += [_mail_line(profile) for profile in config.get("routines.mail_profiles") or [] if str(profile).strip()]
    return " ".join(line for line in lines if line)


def _calendar_lines() -> list[str]:
    """Today's events from the calendars with an address (one line, clashes included); a calendar with only a
    profile is read from Chrome's Calendar page in that profile (v1.41, D273)."""
    found = []
    try:
        if text := calendar.agenda_text("today"):
            found.append(text)
    except Exception as error:  # offline: the briefing still goes on
        found.append(f"I couldn't read your calendars ({str(error)[:60]}).")
    for cal in calendar.calendars():
        if not cal.url:
            found.append(_chrome_calendar(cal.profile))
    return found


def _chrome_calendar(profile: str) -> str:
    """'Your Work calendar: all day: Reading hour; 10am to 11am: Lab.' from Chrome's Calendar day page in that
    profile, or why not. F437: the events' time and title only, never the page's header or hour grid."""
    from jarvis.actions import browser, web_skills
    from jarvis.browser import skills

    name = calendar.profile_label(profile) or "default"
    try:
        labels, text = web_skills.calendar_day(profile)
        browser._close({})
    except Exception as error:  # the browser may be closed: the briefing still goes on
        return f"I couldn't read your {name} calendar ({str(error)[:60]})."
    return skills.calendar_line(f"Your {name} calendar", labels, text)


def _mail_line(profile: str) -> str:
    """'Work: 2 important mails: …' for one profile's unread Gmail (important mail only), or why not."""
    from jarvis.actions import browser, web_skills
    from jarvis.browser import skills

    name = calendar.profile_label(profile) or profile
    try:
        rows = web_skills.gmail_list(skills.BRIEF_UNREAD, profile)  # F438: not the Promotions and Social tabs
        browser._close({})
    except Exception as error:  # the browser may be closed, or the profile has no Open Browser Use
        return f"I couldn't read the {name} mail ({str(error)[:60]})."
    rules = web_skills.mail_rules()  # "never tell me about …" / "always tell me …" count here too
    return skills.mail_brief(f"{name} mail", rows, never=rules["never"], always=rules["always"])


# ---------- the evening wrap-up ----------

def _today_turns() -> list[dict]:
    """Today's finished turns from ~/.jarvis/data/turns.jsonl (the history file)."""
    midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    file = paths.folder("data") / "turns.jsonl"
    turns = []
    for line in file.read_text(encoding="utf-8").splitlines() if file.exists() else []:
        try:
            turn = json.loads(line)
        except ValueError:
            continue
        if (turn.get("at") or 0) >= midnight and turn.get("text"):
            turns.append(turn)
    return turns


def wrapup() -> str:
    """Today in a few sentences; also kept as a memory of the day (for "what did we do yesterday")."""
    turns = _today_turns()
    if not turns:
        return "Nothing to wrap up: we didn't talk today."
    kinds = Counter(a.get("kind", "").split(".")[0] for t in turns for a in t.get("actions") or []
                    if a.get("status") == "done" and a.get("kind"))
    done = sum(kinds.values())
    top = ", ".join(f"{kind} ({count})" for kind, count in kinds.most_common(3) if kind)
    text = f"Today: {len(turns)} requests, {done} things done" + (f", mostly {top}" if top else "") + "."
    found = day.status()  # v1.35: the time the day watcher counted
    if found["work_s"] >= 60 or found["study_s"] >= 60:
        times = f"{day.spoken(found['work_s'])} of work and {day.spoken(found['study_s'])} of study."
        text += " " + times[:1].upper() + times[1:]
    try:  # v1.41: how tomorrow starts, from your calendars
        if first := calendar.first_tomorrow():
            text += " " + first
    except Exception:  # offline: the wrap-up goes on without it
        pass
    when = datetime.now()
    memory.save(f"On {when:%A %d %B %Y} we did {len(turns)} requests" + (f", mostly {top}" if top else ""),
                source="wrapup")
    return text + " Have a good evening."


# ---------- proactive alerts ----------

def alerts(state: dict, now: float | None = None) -> list[str]:
    """New alerts to say (each kind at most once an hour). `state` remembers when each was last said."""
    now = now or time.time()
    found = []
    level, draining = battery()
    # v1.36 part 6: when the battery says how fast it drains, the watcher says the minutes left instead
    if level is not None and level <= BATTERY_LOW and draining and battery_drain() is None:
        found.append(("battery", f"The battery is at {level} percent, sir. Please plug in the charger."))
    try:
        usage = shutil.disk_usage(str(paths.home()))
        percent = round(usage.used / usage.total * 100)
        if percent >= DISK_FULL:
            found.append(("disk", f"Your disk is {percent} percent full, sir. Please delete some files."))
    except OSError:
        pass
    hot = cpu_hot()
    if hot is not None and hot >= CPU_HOT:
        found.append(("heat", f"The CPU is hot, sir: {hot} degrees. Ask me why the PC is slow to see "
                              "which app is using it."))
    said = []
    for kind, text in found:
        if kind not in state or now - state[kind] >= ALERT_EVERY_S:  # never said yet, or an hour has passed
            state[kind] = now
            said.append(text)
    return said


register(Spec(kind="scene.save", title="Save a scene (a named list of commands)", risk="change", run=_save_scene,
              describe=lambda a: f"save the {scene_name(str(a.get('name', '')))} scene",
              args={"name": "the scene's name", "steps": "instant commands, in order (a list, or comma separated)"},
              example={"name": "test", "steps": ["volume 30"]}))
register(Spec(kind="scene.list", title="List the scenes", risk="read", run=_list_scenes,
              describe=lambda a: "list the scenes", example={}))
register(Spec(kind="scene.delete", title="Delete a scene", risk="change", run=_delete_scene,
              describe=lambda a: f"delete the {scene_name(str(a.get('name', '')))} scene", args={"name": "its name"},
              example={"name": "test"}))
register(Spec(kind="routine.briefing", title="The morning briefing", risk="read", run=lambda a: briefing(),
              describe=lambda a: "give the briefing", example={}))
register(Spec(kind="routine.wrapup", title="The evening wrap-up", risk="read", run=lambda a: wrapup(),
              describe=lambda a: "wrap up the day", example={}))
