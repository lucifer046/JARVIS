"""The day at the PC (v1.35, D183): what counts as work or study, today's totals, the work limit's own actions,
and the kinds of nudge you told Jarvis to stop mentioning.

    seen = day.look()                 -> Seen(kind="work", app="Chrome", profile="Work", key=…)   (every 30 s)
    day.add("work", 30, "Chrome")     # the watcher (services/proactive.py) adds what it saw
    day.status()                      -> {"work_s", "study_s", "limit_s", "on", "reached", "week", …} for the screens
    day.week()                        -> the last 7 days, today last: [{"date", "day": "Mon", "work_s", …}]
    day.loosens("worktime.limit_minutes", 240)   -> True once today's limit is used up (the no-cheat rule)

    day.status {what?, day?}  "Today: 2 hours 10 minutes of work of your 3 hours …"          (read)
                            what=week: each of the last 7 days; day=yesterday / monday: that one day
    worktime.snooze {}      20 more minutes of work today, at most twice a day                (change, undo)
    worktime.today_off {}   no work limit for the rest of today; asks at every level once the limit is used up
    worktime.put_away {}    save the Work profile's tabs and close its windows (WhatsApp stays) (change, undo)
    worktime.reopen {}      open the tabs put away last time again, in the Work profile        (change)
    proactive.quiet {}      "not now" right after a nudge: that kind is quiet for the rest of the day

Work = a Chrome window of a profile in worktime.profiles ("Work"), except sites in worktime.exclude (WhatsApp, which
runs in the Work profile too). Study = a window of a profile in worktime.study_profiles, or any other window (not
Work) whose title has one of worktime.study_words in it ("OS Concepts - Live Session Week 5" in Personal), or a lecture
playing behind a window that would be "other" (F201: a lecture watched together over Meet keeps the call in front;
the playing video's title or channel has a study word, `lecture_playing`). A normal Chrome window does not say its
profile (every one is "google-chrome", and the title has no profile name), so its title is matched with
each connected profile's tabs through Open Browser Use (a few ms; only when the window or its title changed), or
for a profile without the extension (F256), with the tab titles Chrome saves in each profile's session file. A
web-app window says its profile in its class ("chrome-web.whatsapp.com__-Profile_1").

The totals are ~/.jarvis/data/day/YYYY-MM-DD.json (seconds per kind and per app, snoozes, which once-a-day lines
were said, and (D198 parts 13-14) when you were last at the PC and the pauses that ended that day), kept 60 days.
The last 7 of them can be asked for and are on the screens (D205).
A new file starts at midnight, and so does the limit. Nothing about a page is kept, except the Work tabs' titles and
addresses when you put your work away (so they can be opened again).
"""

import json
import re
import threading
import time
from dataclasses import dataclass
from datetime import date, timedelta
from urllib.parse import urlsplit

from jarvis.actions.registry import NO_UNDO, Spec, register
from jarvis.browser import obu, profiles
from jarvis.core import config, log, paths
from jarvis.hands import hyprland, media, tools

logger = log.get("day")
CHROME = ("google-chrome", "google-chrome-stable")  # a normal Chrome window's class, whatever its profile
CHROME_TITLE = " - Google Chrome"  # Chrome ends every window title with this
KINDS = ("work", "study", "other")
SNOOZE_MIN, SNOOZES = 20, 2  # "give me 20 more minutes", at most twice a day
KEEP_DAYS = 60
QUIET_AFTER_S = 120  # "not now" counts for a nudge said in the last two minutes
OFF_AFTER = 3  # three "not now"s for one kind within a week turn that kind off
# the proactive kinds you can switch off (services/proactive.py), with the words Jarvis uses for them
NUDGES = {"greeting": "the morning greeting", "welcome": "welcome backs", "break": "breaks",
          "late": "late nights", "failing": "repeated failures", "system": "battery, disk and heat warnings",
          "habit": "habit reminders", "study": "study pushes"}
LAST_SAID = {"kind": "", "at": 0.0}  # the newest nudge, set by services/proactive.py (for "not now")
_LOCK = threading.Lock()  # the watcher and the actions (worker threads) both change today's totals
_DAY: dict = {}  # today's totals, loaded on first use
_LOOK: dict = {"key": None, "seen": None}  # the last Chrome window looked up, reused while it doesn't change


# ---------- what is in front ----------

@dataclass(frozen=True)
class Seen:
    """What the window in front counts as."""
    kind: str  # work | study | other | none (no window, or Hyprland can't say)
    app: str = ""  # "Chrome", "Code", "web.whatsapp.com" …
    profile: str = ""  # the Chrome profile's name, "" when it isn't Chrome or can't be told
    key: tuple = ()  # (address, title): a new key = the owner did something


def _site(url: str) -> str:
    """'https://web.whatsapp.com/…' -> 'web.whatsapp.com'."""
    return (urlsplit(str(url)).hostname or "").lower()


def _profile_name(directory: str) -> str:
    """'Profile 1' -> 'Work' (the name you gave it in Chrome); the folder name when it isn't found."""
    found = next((p for p in profiles.every() if p.browser == "chrome" and p.directory.lower() == directory.lower()),
                 None)
    return found.name if found else directory


def chrome_profile(window: hyprland.Window) -> tuple[str, str]:
    """(profile name, site of the tab in front) for a Chrome window; ("", "") when it can't be told."""
    app = window.app.lower()
    if app.startswith("chrome-") and "__-" in app:  # a web app: "chrome-web.whatsapp.com__-Profile_1"
        site, _, directory = window.app[len("chrome-"):].partition("__-")
        return _profile_name(directory.replace("_", " ")), site.lower()
    if app not in CHROME:
        return "", ""
    title = window.title.removesuffix(CHROME_TITLE).strip()
    best = None  # (rank of the tab in its profile's most-recently-used order, profile name, site)
    try:
        rows = obu.connected()
    except obu.Unavailable:
        rows = []  # F256: Chrome's saved sessions may still tell (below)
    for row in rows:
        try:
            tabs = obu.user_tabs(str(row.get("directory", "")))
        except obu.Unavailable:
            continue  # that profile's extension is reconnecting: the others may still tell
        for rank, tab in enumerate(tabs):
            if str(tab.get("title", "")).strip() == title:
                # the same page open in two profiles: the profile that used it most recently is the one in front
                if best is None or rank < best[0]:
                    best = (rank, str(row.get("displayName") or row.get("directory")), _site(tab.get("url", "")))
                break
    if best:
        return best[1], best[2]
    found = profiles.holding(title)  # F256: a profile without the extension (Study): Chrome's saved session
    return (found.name, "") if found else ("", "")


def _named(name: str, setting: str) -> bool:
    """Is this profile name in a list setting (worktime.profiles …)? Case does not matter."""
    return bool(name) and name.lower() in {str(n).lower() for n in config.get(setting) or []}


def _study_title(title: str) -> bool:
    """Has the window's title one of worktime.study_words in it, as a whole word or its plural? ("Live Session" and
    "Lectures" yes; "coursera" no for "course".)"""
    words = [str(w).strip() for w in config.get("worktime.study_words") or [] if str(w).strip()]
    return bool(words) and re.search(r"\b(" + "|".join(map(re.escape, words)) + r")(s|es)?\b", title, re.I) is not None


def kind_of(profile: str, site: str, title: str = "") -> str:
    """work / study / other for a Chrome profile, the site and the window title in front (WhatsApp never counts as
    work). The Work profile is always work: a work page whose title says "course" stays work, so the limit can't be
    dodged by a title."""
    if _named(profile, "worktime.profiles"):
        excluded = any(site == s or site.endswith("." + s) for s in map(str, config.get("worktime.exclude") or []))
        return "other" if excluded else "work"
    # lectures are mostly watched in Personal: the title tells them from the rest of YouTube
    return "study" if _named(profile, "worktime.study_profiles") or _study_title(title) else "other"


def lecture_playing() -> bool:
    """Is a lecture playing anywhere, even in a tab behind the window in front? Its title or its channel (a YouTube
    video's artist, "WEB II") has one of worktime.study_words. False when nothing plays or it can't be told."""
    try:
        title, channel = media.playing_track()
    except (tools.Unavailable, RuntimeError):  # no session bus or gdbus
        return False
    return _study_title(title) or _study_title(channel)


def _app_name(window: hyprland.Window, site: str) -> str:
    """A short name for the totals: 'Chrome', 'Code', 'Claude' (com.anthropic.Claude) or a web app's site."""
    if window.app.lower() in CHROME:
        return "Chrome"
    return site or window.app.split(".")[-1]


def look() -> Seen:
    """What the window in front counts as now. A Chrome window is looked up again only when it or its title
    changed, so a quiet afternoon on one page costs one Hyprland call every 30 s."""
    try:
        window = hyprland.active()
    except (tools.Unavailable, RuntimeError):
        return Seen("none")
    if window is None:
        return Seen("none")
    key = (window.address, window.title)
    if _LOOK["key"] == key:
        return _LOOK["seen"]
    profile, site = chrome_profile(window)
    seen = Seen(kind_of(profile, site, window.title), _app_name(window, site), profile, key)
    # an unknown Chrome window (its profile's extension not connected yet) is looked up again next time
    if profile or window.app.lower() not in CHROME:
        _LOOK.update(key=key, seen=seen)
    return seen


# ---------- today's totals ----------

def _file(day: str):
    """~/.jarvis/data/day/YYYY-MM-DD.json."""
    return paths.folder("data") / "day" / f"{day}.json"


def _fresh(day: str) -> dict:
    return {"date": day, "work": 0.0, "study": 0.0, "other": 0.0, "apps": {}, "snoozed": 0, "off": False, "said": {}}


def today() -> dict:
    """Today's totals (a new day starts at midnight: the old day was saved by the watcher)."""
    day = date.today().isoformat()
    with _LOCK:
        if _DAY.get("date") != day:
            _DAY.clear()
            _DAY.update(_fresh(day))
            try:  # Jarvis restarted today: carry on from the saved file
                _DAY.update(json.loads(_file(day).read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass
        return _DAY


def forget_loaded() -> None:
    """Read today's file again on next use (tests, and a usertest's throw-away folder)."""
    with _LOCK:
        _DAY.clear()
    _LOOK.update(key=None, seen=None)


def forget_look() -> None:
    """Look up the window in front again next time (F242: a study word was just learned, so its kind may change)."""
    _LOOK.update(key=None, seen=None)


def add(kind: str, seconds: float, app: str = "") -> None:
    """Count `seconds` of `kind` (work / study / other) and of the app."""
    if kind not in KINDS:
        return
    found = today()
    with _LOCK:
        found[kind] = round(found.get(kind, 0) + seconds, 1)
        if app:
            found["apps"][app] = round(found["apps"].get(app, 0) + seconds, 1)


def first_seen(key: str, hour: int) -> None:
    """D186 habit learning: the hour an app (or a Chrome profile, "Chrome:Work") was first in front today."""
    found = today()
    with _LOCK:
        found.setdefault("first", {}).setdefault(key, hour)


def past(days: int) -> list[dict]:
    """The saved day files of each of the last `days` days before today, newest first ({} for a day without a
    file). Small: one file per day."""
    found = []
    for back in range(1, days + 1):
        name = (date.today() - timedelta(days=back)).isoformat()
        try:
            found.append(dict(json.loads(_file(name).read_text(encoding="utf-8"))))
        except (OSError, ValueError):
            found.append({})
    return found


def week() -> list[dict]:
    """The last 7 days, oldest first and today last, for "how much did I study each day this week" and the
    screens' week list: [{"date", "day" ("Mon"), "work_s", "study_s", "other_s"}]; a day without a file is 0."""
    totals = [*reversed(past(6)), today()]
    found = []
    for back, numbers in zip(range(6, -1, -1), totals, strict=True):
        when = date.today() - timedelta(days=back)
        found.append({"date": when.isoformat(), "day": when.strftime("%a"),
                      **{f"{kind}_s": round(float(numbers.get(kind) or 0)) for kind in KINDS}})
    return found


def first_hours(days: int) -> list[dict]:
    """The "first in front" hours of each of the last `days` days before today ({key: hour} per day)."""
    return [dict(found.get("first") or {}) for found in past(days)]


def active(now: float, rest_s: float) -> None:
    """D198 part 13: you are at the PC now. A pause of `rest_s` or more since the last time you were (yesterday's
    last time on the first look of a day, so a night with the PC or Jarvis off counts too) is kept as a rest
    [start, end] in today's file, for the sleep estimate and the meal times (services/care.py). Only times are kept;
    active_from says from when today's rests were kept (an all-nighter can only be told from the small hours on)."""
    found = today()
    last = found.get("last_at") or past(1)[0].get("last_at") or 0
    with _LOCK:
        found.setdefault("active_from", round(now))
        if last and now - last >= rest_s:
            found.setdefault("rests", []).append([round(last), round(now)])
        found["last_at"] = round(now)


def mark(name: str, when: float | None = None) -> None:
    """Remember that a once-a-day line was said today ("greeting", "limit" …), so a restart doesn't repeat it."""
    found = today()
    with _LOCK:
        found["said"][name] = when or time.time()


def said(name: str) -> float:
    """When that once-a-day line was said today (0 = not yet)."""
    return float(today()["said"].get(name) or 0)


def save() -> None:
    """Write today's file and drop the ones older than KEEP_DAYS."""
    found = today()
    with _LOCK:
        text = json.dumps(found, indent=1)
    paths.write_text_atomic(_file(found["date"]), text)
    oldest = (date.today() - timedelta(days=KEEP_DAYS)).isoformat()
    for old in _file(found["date"]).parent.glob("*.json"):
        if old.stem < oldest:
            old.unlink(missing_ok=True)


# ---------- the work limit ----------

def limit_s() -> float:
    """Today's work limit in seconds, with today's snoozes."""
    found = today()
    return (int(config.get("worktime.limit_minutes") or 0) + int(found["snoozed"]) * SNOOZE_MIN) * 60


def status() -> dict:
    """Today's numbers for the screens (the `day` command and event, the phone's status card)."""
    found = today()
    on = bool(config.get("worktime.enabled")) and not found["off"]
    work, limit = float(found["work"]), limit_s()
    return {"date": found["date"], "work_s": round(work), "study_s": round(found["study"]),
            "other_s": round(found["other"]), "limit_s": round(limit), "enabled": bool(config.get("worktime.enabled")),
            "on": on, "reached": on and work >= limit, "snoozes_left": max(0, SNOOZES - int(found["snoozed"])),
            "week": week()}  # six small files read every 30 s: cheap, and the screens always show the week


def used_up() -> bool:
    """Has today's work reached today's limit (whether or not the limit is switched on)?"""
    return float(today()["work"]) >= limit_s() > 0


def loosens(key, value) -> bool:
    """The no-cheat rule (D183): once today's limit is used up, would this setting loosen it? Then a phone needs
    the fingerprint, and a spoken or Claude change asks yes or no at every level."""
    lists = ("worktime.profiles", "worktime.exclude")
    if not used_up() or key not in ("worktime.enabled", "worktime.limit_minutes", *lists):
        return False
    if key == "worktime.enabled":
        return bool(config.get(key)) and not value
    if key in lists:
        # F194: dropping a work profile or excluding one more site shrinks what counts as work, so it loosens too
        def names(v):
            items = v.split(",") if isinstance(v, str) else (v or [])
            return {str(n).strip().lower() for n in items if str(n).strip()}
        now, then = names(config.get(key)), names(value)
        return bool(now - then) if key == "worktime.profiles" else bool(then - now)
    try:
        return int(value) > int(config.get(key) or 0)
    except (TypeError, ValueError):
        return False


def spoken(seconds: float) -> str:
    """3900 -> '1 hour 5 minutes'; 2400 -> '40 minutes'; under a minute -> 'under a minute'."""
    minutes = int(seconds // 60)
    if minutes < 1:
        return "under a minute"
    hours, minutes = divmod(minutes, 60)
    parts = ([f"{hours} hour{'s' if hours != 1 else ''}"] if hours else []) + \
            ([f"{minutes} minute{'s' if minutes != 1 else ''}"] if minutes else [])
    return " ".join(parts)


def _day_name(back: int, when: str) -> str:
    """0 -> 'Today', 1 -> 'Yesterday', else the weekday ('Friday') of the date 'YYYY-MM-DD'."""
    return ("Today", "Yesterday")[back] if back < 2 else date.fromisoformat(when).strftime("%A")


def _week_text(args: dict) -> str:
    """One day of the last 7 (day = 'yesterday' or a weekday) or all of them, newest first, with the week's total."""
    days = list(reversed(week()))  # newest first: today, yesterday, then the weekdays
    named = [_day_name(back, d["date"]) for back, d in enumerate(days)]
    study_only = str(args.get("what", "")) == "study"

    def line(name: str, d: dict) -> str:
        if study_only:
            return f"{name}: {spoken(d['study_s'])} of study"
        if not d["work_s"] and not d["study_s"]:
            return f"{name}: no work or study"
        return f"{name}: {spoken(d['work_s'])} of work and {spoken(d['study_s'])} of study"

    wanted = str(args.get("day", "")).strip().lower()
    if wanted:
        for name, d in zip(named, days, strict=True):  # newest first: "monday" on a Monday is today
            if wanted in (name.lower(), date.fromisoformat(d["date"]).strftime("%A").lower()):
                return line(name, d) + "."
        return f"I only keep a record of the last 7 days to tell you about, and {wanted} isn't one I know."
    work, study = sum(d["work_s"] for d in days), sum(d["study_s"] for d in days)
    total = f"{spoken(study)} of study" if study_only else f"{spoken(work)} of work and {spoken(study)} of study"
    return "The last 7 days: " + "; ".join(line(n, d) for n, d in zip(named, days, strict=True)) + f". In all, {total}."


def _status_text(args: dict) -> str:
    """'Today: 2 hours 10 minutes of work (50 minutes left of your 3 hours) and 40 minutes of study.'
    what=week or a day ('yesterday', 'monday') answers from the last 7 days instead."""
    if str(args.get("what", "")) == "week" or str(args.get("day", "")).strip().lower() not in ("", "today"):
        return _week_text(args)
    found = status()
    if str(args.get("what", "")) == "study":
        return f"You've studied {spoken(found['study_s'])} today."
    work = f"Today: {spoken(found['work_s'])} of work"
    if not found["enabled"]:
        limit = " (the work limit is off)"
    elif not found["on"]:
        limit = " (the work limit is off for today)"
    elif found["reached"]:
        limit = f", past your {spoken(found['limit_s'])}: your work time is up"
    else:
        limit = f" ({spoken(found['limit_s'] - found['work_s'])} left of your {spoken(found['limit_s'])})"
    return f"{work}{limit}, and {spoken(found['study_s'])} of study."


def _snooze(_args: dict) -> str:
    """20 more minutes of work today, at most SNOOZES times."""
    found = today()
    if int(found["snoozed"]) >= SNOOZES:
        return f"No more extensions today: you've had both. Your limit stays at {spoken(limit_s())}."
    with _LOCK:
        found["snoozed"] = int(found["snoozed"]) + 1
    save()
    return f"Twenty more minutes, then. Today's limit is now {spoken(limit_s())}."


def _set_snoozed(count) -> None:
    """Undo of a snooze: put the count back."""
    found = today()
    with _LOCK:
        found["snoozed"] = int(count)
    save()


def _today_off(_args: dict) -> str:
    """No work limit for the rest of today."""
    found = today()
    with _LOCK:
        found["off"] = True
    save()
    return "The work limit is off for the rest of today. It starts again at midnight."


def _set_off(was) -> None:
    """Undo of 'off for today'."""
    found = today()
    with _LOCK:
        found["off"] = bool(was)
    save()


# ---------- putting the work away ----------

def _work_directories(only: str = "") -> list[str]:
    """The Chrome folders of the work profiles ("Profile 1"), or of just the one named `only`."""
    names = [str(n) for n in config.get("worktime.profiles") or []]
    if only:
        names = [n for n in names if n.lower() == only.lower()]
    wanted = {n.lower() for n in names}
    return [p.directory for p in profiles.every() if p.browser == "chrome" and p.name.lower() in wanted]


def _work_windows(only: str = "") -> list[hyprland.Window]:
    """The open windows that count as work (WhatsApp and the other excluded sites never do)."""
    found = []
    for window in hyprland.windows(hidden=True):
        profile, site = chrome_profile(window)
        if kind_of(profile, site) == "work" and (not only or profile.lower() == only.lower()):
            found.append(window)
    return found


def _work_tabs(args: dict) -> dict:
    """Snapshot for put_away: {folder: [{title, url}]} of every work profile (web pages only, no WhatsApp)."""
    saved = {}
    for directory in _work_directories(str(args.get("profile", ""))):
        try:
            tabs = obu.user_tabs(directory)
        except obu.Unavailable:
            continue
        pages = [{"title": str(t.get("title", "")), "url": str(t.get("url", ""))} for t in tabs
                 if str(t.get("url", "")).startswith(("http://", "https://"))
                 and kind_of(_profile_name(directory), _site(t.get("url", ""))) == "work"]
        if pages:
            saved[directory] = pages
    return saved


def _check_put_away(args: dict) -> None:
    """F190: say at once when there is nothing to put away (before any question)."""
    if not _work_windows(str(args.get("profile", ""))):
        raise ValueError("no work windows are open")


def _put_away(args: dict) -> str:
    """Save the work tabs (the snapshot did), keep them in a file for 'reopen my work tabs', close the windows."""
    windows = _work_windows(str(args.get("profile", "")))
    if not windows:
        raise ValueError("no work windows are open")
    saved = _work_tabs(args)
    if saved:
        paths.write_text_atomic(paths.folder("data") / "day" / "work-tabs.json", json.dumps(saved, indent=1))
    for window in windows:  # by address, never by process name (AGENTS.md §5)
        hyprland.close(window)
    count = sum(len(pages) for pages in saved.values())
    return (f"Put away: {len(windows)} work window{'s' if len(windows) != 1 else ''}"
            + (f" with {count} tab{'s' if count != 1 else ''}" if count else "")
            + ". Say \"reopen my work tabs\" to bring them back.")


def open_tabs(saved: dict) -> int:
    """Open saved tabs again, one new window per work profile. Returns how many tabs were opened."""
    opened = 0
    for directory, pages in (saved or {}).items():
        # web addresses only: anything else could be read by Chrome as one of its own flags
        urls = [p["url"] for p in pages if str(p.get("url", "")).startswith(("http://", "https://"))]
        if urls:
            obu.launch(directory, urls=urls)
            opened += len(urls)
    return opened


def _reopen(_args: dict) -> str:
    """Open the tabs put away last time."""
    try:
        saved = json.loads((paths.folder("data") / "day" / "work-tabs.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "I haven't put any work tabs away."
    opened = open_tabs(saved)
    return f"Opened {opened} work tab{'s' if opened != 1 else ''} again." if opened else "There were no tabs to open."


# ---------- "not now" after a nudge ----------

def _quiet_file():
    """~/.jarvis/data/proactive.json: kinds quiet for today, and when each kind was dismissed."""
    return paths.folder("data") / "proactive.json"


def _quiet_state() -> dict:
    try:
        return json.loads(_quiet_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"date": "", "quiet": [], "dismissed": {}}


def quiet_today(kind: str) -> bool:
    """Did you say "not now" to this kind today?"""
    state = _quiet_state()
    return state.get("date") == date.today().isoformat() and kind in state.get("quiet", [])


def _quiet(_args: dict) -> str:
    """Quiet the kind of the nudge just said; the third time in a week, switch that kind off."""
    kind, at = LAST_SAID["kind"], LAST_SAID["at"]
    if not kind or time.time() - at > QUIET_AFTER_S:
        return "There's nothing to quiet right now."
    if kind == "worklimit":  # the no-cheat rule: the limit is snoozed or switched off, never just hushed
        return "The work limit can't be hushed: say \"give me twenty more minutes\", or turn it off for today."
    if kind == "study":  # D200: the study push isn't hushed for the day either; it only waits for the next push
        return "Very well, sir. I'll ask again in a while."
    state, today_ = _quiet_state(), date.today().isoformat()
    if state.get("date") != today_:
        state.update(date=today_, quiet=[])
    state["quiet"] = sorted({*state.get("quiet", []), kind})
    week_ago = time.time() - 7 * 86400
    times = [t for t in state.setdefault("dismissed", {}).get(kind, []) if t > week_ago] + [time.time()]
    state["dismissed"][kind] = times
    paths.write_text_atomic(_quiet_file(), json.dumps(state, indent=1))
    LAST_SAID.update(kind="", at=0.0)
    if len(times) >= OFF_AFTER:
        from jarvis.actions import builtin  # here: builtin imports this file (for the no-cheat rule)

        kinds = [k for k in config.get("proactive.kinds") or [] if k != kind]
        config.set_value("proactive.kinds", kinds)
        for hook in builtin.SETTING_HOOKS:  # the screens show the change at once, like any setting
            hook("proactive.kinds", kinds)
        state["dismissed"][kind] = []
        paths.write_text_atomic(_quiet_file(), json.dumps(state, indent=1))
        return f"I'll stop mentioning {NUDGES.get(kind, kind)}, sir. You can switch them back on in Settings, Day."
    return f"Very well, sir. No more {NUDGES.get(kind, kind)} today."


# ---------- the actions ----------

register(Spec(kind="day.status", title="Work and study time, today or each of the last 7 days", risk="read",
              run=_status_text, describe=lambda a: "say your work and study time",
              args={"what": "optional: work | study | week (each of the last 7 days)",
                    "day": "optional: yesterday or a weekday of the last 7 days (monday …)"}, example={}))
register(Spec(kind="worktime.snooze", title="20 more minutes of work today (twice a day at most)", risk="change",
              run=_snooze, describe=lambda a: "give you twenty more minutes of work today",
              snapshot=lambda a: int(today()["snoozed"]), undo=lambda a, saved: _set_snoozed(saved), example={}))
register(Spec(kind="worktime.today_off", title="No work limit for the rest of today", risk="change",
              run=_today_off, describe=lambda a: "turn the work limit off for the rest of today",
              # the no-cheat rule (D183): once the limit is used up, this asks at every level
              risk_of=lambda a: "always" if used_up() else "change",
              snapshot=lambda a: bool(today()["off"]), undo=lambda a, saved: _set_off(saved), example={}))
register(Spec(kind="worktime.put_away", title="Put the work tabs away (close the Work profile's windows)",
              risk="change", run=_put_away, check=_check_put_away,
              describe=lambda a: "put your work tabs away: save them and close the Work windows",
              snapshot=lambda a: _work_tabs(a) or NO_UNDO, undo=lambda a, saved: open_tabs(saved),
              args={"profile": "optional: one work profile's name (default: every work profile)"},
              example={"profile": "no-such-profile"}))  # names no profile: the example closes nothing
register(Spec(kind="worktime.reopen", title="Open the work tabs put away last time", risk="change", run=_reopen,
              describe=lambda a: "open your work tabs again", example={}))
register(Spec(kind="proactive.quiet", title="Not now: quiet the nudge just said", risk="change", run=_quiet,
              describe=lambda a: "stop that kind of reminder for today", example={}))
