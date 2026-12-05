"""Study mode (v1.37, D203): a timed session that keeps you on study, without taking control away from you.

    studymode.start {minutes?, until?}   from now (study_mode.minutes when neither is said); a focus session too
    studymode.stop {reason?}             ends it; without a reason it first asks why (F303), and a second "stop"
                                         within three minutes ends it anyway: never locked
    studymode.status {}                  "Study mode until 18:00, sir: 1 hour 20 minutes left. Two warnings so far."
    studymode.break {minutes?}           a break (study_mode.break_minutes): nothing is counted until it ends
    studymode.allow / studymode.not_study  "this is for study" / "this isn't study": in actions/study_counts.py
    (registered when this file is imported)
    studymode.allow {}                   "this is for study": the site in front counts as study for good (F300), a
                                         playing lecture's course becomes a study word (F242); any other window
                                         (any app, a YouTube page) by its title for good (F301), and in study
                                         mode the whole app until the session ends
    studymode.not_study {}               "this isn't study": the window in front's title is not study, for good,
                                         whatever the rules or Claude said (F302); never changes Work
    studymode.put_away {label, minutes}  the watcher's step (services/study_push.py): the distraction in front put away
    studymode.reopen {}                  the tabs put away during the last session opened again

The owner's rule (2026-11-29): "it will inform me multiple times, and after informing multiple times, if I'm doing
the same thing for 15-20 minutes, it will close that thing and push me to study … but don't make it too strict that
I can't control it." Made quicker on 2026-11-30 (D212: put away at 10 minutes, the first warning still at 2). So,
while a session runs and you are at the PC:
  - a window that isn't study in front for study_mode.warn_after_minutes (2) -> a first warning; then one every
    study_mode.warn_every_minutes (3), firmer each time, the last one saying when it will be closed (at 2, 5, 8);
  - still drifting at study_mode.close_after_minutes (10) -> it is put away and you are sent back to study.
Drifting is counted without a break while non-study windows are in front, even when you hop from one to another; two
minutes back on study start the count again. A call, Jarvis's own windows and the lock screen never count.

"Put away" never loses anything: a browser tab is saved and emptied (opened again on "reopen my study tabs"); any
other app is moved to a hidden workspace (a terminal or an editor could lose work if closed) and comes back by itself
when the session ends. WhatsApp is warned about but never put away (Jarvis's WhatsApp assistant lives in it).

Study = what the day watcher counts as study (actions/day.py: the study profiles, study words in a title, a lecture
playing), plus a document open in front (a PDF, notes), the apps in study_mode.allowed_apps and whatever you allowed
with "this is for study". The session is kept in ~/.jarvis/data/study_mode.json, so a restart keeps it.
"""

import json
import re
import time
import unicodedata
from datetime import datetime

from jarvis.actions import browser, day, focus, study
from jarvis.actions.registry import Spec, register
from jarvis.browser import obu
from jarvis.core import config, paths
from jarvis.hands import hyprland, media, tools

MAX_MINUTES = 8 * 60  # like focus: a longer session is more likely a misheard number than a plan
RESET_S = 120  # two minutes back on study and the drift count starts again
ASK_WHY_S = 180  # F303: "why?" stands for three minutes; "stop study mode" again within them ends it
JUST_END_S = 5 * 60  # F303: with five minutes or less left, "stop study mode" just ends it
HIDDEN = "special:study"  # the hidden workspace windows are put away on
CHROME_TITLE = re.compile(r" [-–] (?:Google Chrome|Chromium)$")
NEUTRAL_APPS = ("jarvis", "screensaver")  # Jarvis's own windows and the screensaver never count as drifting
# F242: the numbering at the end of a lecture's title ("Week 7", "Lec 3", "Part 2", "#5", "- 12"), cut off so only
# the course is remembered; everything after the number goes too ("Week 7 | IIKT North")
NUMBERING = re.compile(r"(?:\s|^)[-–|:,#(]*\s*(?:week|wk|lecture|lec|lesson|part|pt|episode|ep|session|module|unit|"
                       r"day|class|chapter|ch|l|w)\.?\s*\d+\b.*$|\s*[-–|:#]\s*\d+\b.*$|\s+\d+\s*$", re.I)


# ---------- the session ----------

def _file():
    """~/.jarvis/data/study_mode.json: the running (or last) session."""
    return paths.folder("data") / "study_mode.json"


def load() -> dict:
    """The session, or {} when there is none (or the file can't be read)."""
    try:
        return dict(json.loads(_file().read_text()))
    except (OSError, ValueError, TypeError):
        return {}


def save(session: dict) -> None:
    """Write the session (0600, like every Jarvis file)."""
    paths.write_text_atomic(_file(), json.dumps(session))


def active(now: float | None = None) -> bool:
    """Is a study session running now?"""
    session = load()
    return not session.get("ended") and float(session.get("until") or 0) > (now or time.time())


def _minutes(seconds: float) -> int:
    """Whole minutes, at least one."""
    return max(1, round(seconds / 60))


def _clock(at: float) -> str:
    """'16:45'."""
    return datetime.fromtimestamp(at).strftime("%H:%M")


# ---------- what the window in front is ----------

def label(seen: day.Seen) -> str:
    """A short spoken name for the window in front: the site's name for a browser tab ('YouTube'), else the app."""
    title = seen.key[1] if len(seen.key) > 1 else ""
    if seen.app == "Chrome" and title:
        # "Funny cats - YouTube - Google Chrome" -> "YouTube": most sites put their name last
        name = CHROME_TITLE.sub("", title).split(" - ")[-1]
        # F300: without marks that are no letter of their own ("َQuizHub" starts with an Arabic vowel sign)
        name = "".join(c for c in name if unicodedata.category(c) != "Mn")
        return name.strip()[:40] or "Chrome"
    return seen.app or "that window"


def video_title(seen: day.Seen) -> str:
    """The page's own title for a browser tab, without the browser, the site and an unread count:
    "(3) OS Concepts Week 7 - YouTube - Google Chrome" -> "OS Concepts Week 7". "" for anything else."""
    title = seen.key[1] if len(seen.key) > 1 else ""
    if seen.app != "Chrome" or not title:
        return ""
    parts = CHROME_TITLE.sub("", title).split(" - ")
    page = " - ".join(parts[:-1]) if len(parts) > 1 else parts[0]  # most sites put their name last
    return re.sub(r"^\(\d+\)\s*", "", page).strip()


def course_name(title: str) -> str:
    """The course in a lecture's title, without its number: "OS Concepts Week 7" -> "OS Concepts",
    "DBMS - Lecture 12 | IIKT" -> "DBMS". F242: one course name is remembered, so next week's video counts too.
    "" when nothing is left (a title that is only a number)."""
    name = NUMBERING.sub("", title)
    return name.strip(" -–|:,#([").strip()[:40]


def _playing_course(seen: day.Seen) -> str:
    """F242: for a video playing in the browser tab in front, the course to remember as a study word: the course in
    the tab's title, else the video's channel. "" when nothing plays (or it can't be told)."""
    try:
        playing, channel = media.playing_track()
    except (tools.Unavailable, RuntimeError):  # no session bus: can't tell
        return ""
    if not playing:
        return ""
    return course_name(video_title(seen)) or channel.strip()[:40]


def counts_as(seen: day.Seen, session: dict, in_call: bool = False) -> str:
    """'study', 'neutral' (never counted either way) or 'drift' for the window in front during a session."""
    app = seen.app.lower()
    if seen.kind == "none" or in_call or any(name in app for name in NEUTRAL_APPS):
        return "neutral"
    if day.stored(seen) == "you:other":  # F302: you said this isn't study, so not even a PDF or an allowed app
        return "drift"
    title = seen.key[1] if len(seen.key) > 1 else ""
    allowed = {str(a).lower() for a in (config.get("study_mode.allowed_apps") or [])}
    if seen.kind == "study" or app in allowed or label(seen).lower() in set(session.get("allowed") or []):
        return "study"
    if re.search(study.DOCUMENT, title, re.I):  # a PDF or notes open in front: reading is study
        return "study"
    return "drift"


def step(session: dict, seen: day.Seen, kind: str, now: float) -> tuple | None:
    """One look during a session (every 30 s): update the drift count in `session` and say what is due.
    Returns ("warn", how many so far, minutes drifted, minutes left before the close), ("close", label, minutes)
    or None. The caller saves the session."""
    if now < float(session.get("break_until") or 0):
        return None  # on a break: nothing is counted
    drift = session.get("drift") or {}
    if kind == "study" and seen.app != day.READER:  # F280: a put-away goes back to the assignment, not to its answer
        session["study_window"] = seen.key[0] if seen.key else session.get("study_window", "")
    if kind != "drift":
        if drift and kind == "study":
            drift.setdefault("back_at", now)
            if now - drift["back_at"] >= RESET_S:  # back on study long enough: the count starts again
                session["drifted_s"] = float(session.get("drifted_s") or 0) + drift["back_at"] - drift["since"]
                session["drift"] = {}
        return None
    if not drift:
        drift = session["drift"] = {"since": now, "warned": 0}
    drift.pop("back_at", None)  # a short look at study doesn't reset the count
    drift["label"] = label(seen)
    drifted = now - drift["since"]
    after = float(config.get("study_mode.warn_after_minutes") or 2) * 60
    every = float(config.get("study_mode.warn_every_minutes") or 3) * 60
    close = float(config.get("study_mode.close_after_minutes") or 10) * 60
    if drifted >= close:
        return ("close", drift["label"], _minutes(drifted))
    if drifted >= after + drift["warned"] * every:
        drift["warned"] += 1
        session["warnings"] = int(session.get("warnings") or 0) + 1
        return ("warn", drift["warned"], _minutes(drifted), _minutes(close - drifted))
    return None


def put_away_done(session: dict, now: float) -> None:
    """After a put-away: the drift time is counted and the next drift starts from nothing."""
    drift = session.get("drift") or {}
    if drift:
        session["drifted_s"] = float(session.get("drifted_s") or 0) + now - drift["since"]
    session["drift"] = {}


# ---------- start, stop, status ----------

def _end_at(args: dict, now: float) -> float:
    """When a start ends: `until` (in the future, within MAX_MINUTES), else now + `minutes`. ValueError otherwise."""
    if args.get("until"):
        end = focus.end_time(args["until"], now)  # F234: "16:00" from Claude as well as epoch seconds
        if not now < end <= now + MAX_MINUTES * 60:
            raise ValueError("that time is in the past or more than eight hours away")
        return end
    minutes = int(args.get("minutes") or config.get("study_mode.minutes") or 120)
    if not 1 <= minutes <= MAX_MINUTES:
        raise ValueError("a study session is one minute to eight hours")
    return now + minutes * 60


def _start(args: dict) -> str:
    """Start (or move the end of) a study session, with a focus session under it."""
    now = time.time()
    end = _end_at(args, now)
    running = load() if active(now) else {}
    ours = bool(running.get("focus"))
    if not focus.active(now) or focus.until() < end:
        focus.start({"until": end})  # the focus session holds everything but urgent things, banners off
        ours = True
    session = running or {"since": now, "warnings": 0, "drifted_s": 0.0, "drift": {}, "allowed": [], "hidden": [],
                          "tabs": [], "studied_from": float(day.today().get("study") or 0),
                          "date": day.today()["date"]}
    session.update(until=end, ended=False, focus=ours)
    save(session)
    close = int(config.get("study_mode.close_after_minutes") or 10)
    return (f"Study mode until {_clock(end)}, sir. I'll warn you if you drift, and after {close} minutes on "
            "something else I'll put it away.")


def _snapshot(args: dict) -> dict:
    """What undo needs: the session before this start ({} when none ran)."""
    return load() if active() else {}


def _undo(args: dict, before: dict) -> None:
    """Back to the session before (or none)."""
    if before:
        save(before)
    else:
        _stop({})


def bring_back(session: dict) -> int:
    """Every window put away comes back to the workspace it came from. Returns how many came back."""
    back = 0
    for saved in session.get("hidden") or []:
        try:
            window = hyprland.find(saved["address"])
            if window is not None:
                hyprland.move_to_workspace(window, saved.get("workspace") or "1")
                back += 1
        except (tools.Unavailable, RuntimeError):  # Hyprland gone: nothing to bring back
            pass
    session["hidden"] = []
    return back


def summary(session: dict) -> str:
    """The end of a session in one or two sentences: study time out of the session's length, the day's total,
    drifts, what was put away. 'study ... out of 1 hour 9 minutes, 2 hours 49 minutes today by 16:00, ...'."""
    # F232: the session's study alone read like the day's ("40 minutes" while the panel said 3 hours 8), so the
    # line says both. The day's total is stamped with the end time: the line may be held and heard later
    ended_at = min(time.time(), float(session.get("until") or time.time()))
    length = day.spoken(max(0.0, ended_at - float(session.get("since") or ended_at)))
    studied, today = 0.0, ""
    if session.get("date") == day.today()["date"]:
        total = float(day.today().get("study") or 0)
        studied = max(0.0, total - float(session.get("studied_from") or 0))
        today = f", {day.spoken(total)} today by {_clock(ended_at)}"
    words = (f"{day.spoken(studied)} of study" if studied >= 60 else "no study counted") + f" out of {length}" + today
    warnings = int(session.get("warnings") or 0)
    words += f", {warnings} warning{'s' if warnings != 1 else ''}" if warnings else ", not one warning"
    tabs = len(session.get("tabs") or [])
    if tabs:
        words += f". I put away {tabs} tab{'s' if tabs != 1 else ''}: say \"reopen my study tabs\" to get them back"
    return words + "."


def end(session: dict) -> str:
    """Mark the session ended, bring the hidden windows back, end the focus session it started. Returns the
    summary."""
    session["ended"] = True
    put_away_done(session, time.time())  # a drift still running is counted
    bring_back(session)
    save(session)
    if session.get("focus") and focus.active():
        focus.stop({})
    return summary(session)


def ran_out(now: float | None = None) -> str:
    """The summary ONCE when a session ended by itself (its time passed), '' otherwise."""
    session = load()
    if not session or session.get("ended") or float(session.get("until") or 0) > (now or time.time()):
        return ""
    return end(session)


def _stop(args: dict) -> str:
    """End the session, once you have said why. F303 (the owner, 12-04: "it won't ask why you are turning it off …
    it's not that much strict"): "stop study mode" with no reason first asks why and says what is left; your answer
    goes to Claude, which ends it for a real reason and pushes back once on a distraction (services/brain_turn.py).
    Never locked (D203): a second "stop study mode" within ASK_WHY_S ends it, and so does one in the last minutes."""
    session = load()
    if not session or not active():
        return "You're not in study mode, sir."
    now = time.time()
    reason = str(args.get("reason") or "").strip()
    left = float(session["until"]) - now
    if not reason and left > JUST_END_S and not asked_why(now):
        # 1. no reason yet: ask, and remember that it was asked (the next words are the answer)
        session["asked_why"] = now
        save(session)
        return (f"Study mode has {day.spoken(left)} left, sir, until {_clock(session['until'])}. Why do you want to "
                "stop? If it's a meal or a rest, I can give you a break instead.")
    # 2. a reason, asked twice, or nearly over: it ends (the reason is kept in the session file, not said back)
    session["stop_reason"] = reason or ("asked twice" if asked_why(now) else "nearly over")
    session.pop("asked_why", None)
    return "Study mode off, sir: " + end(session)


def asked_why(now: float | None = None) -> bool:
    """Did Jarvis just ask why you want to stop study mode (F303)? Then your next words are the answer."""
    session = load()
    return active(now) and (now or time.time()) - float(session.get("asked_why") or 0) < ASK_WHY_S


def _status(args: dict) -> str:
    """How long is left, and how it has gone."""
    session = load()
    if not active():
        return "You're not in study mode, sir."
    left = float(session["until"]) - time.time()
    warnings = int(session.get("warnings") or 0)
    return (f"Study mode until {_clock(session['until'])}, sir: {day.spoken(left)} left, "
            f"{warnings} warning{'s' if warnings != 1 else ''} so far.")


def _check_start(args: dict) -> None:
    """F190: a time in the past or a length out of range is refused before any question."""
    _end_at(args, time.time())


# ---------- a break ----------

def _break(args: dict) -> str:
    """A break: nothing is counted until it ends (the watcher says when it is over)."""
    session = load()
    if not active():
        return "You're not in study mode, sir. Take all the break you like."
    minutes = int(args.get("minutes") or config.get("study_mode.break_minutes") or 10)
    if not 1 <= minutes <= 60:
        raise ValueError("a break is one minute to an hour")
    session.update(break_until=time.time() + minutes * 60, break_said=False, drift={})
    save(session)
    return f"A {minutes}-minute break, sir. I'll call you back at {_clock(session['break_until'])}."


# ---------- putting a distraction away ----------

def _put_away(args: dict) -> str:
    """Put the window in front away and send you back to study. A browser tab is saved and emptied; any other app
    is moved to a hidden workspace (it comes back when the session ends). WhatsApp is never put away."""
    if not active():  # only during a session (the usertest's example stops here and changes nothing)
        raise RuntimeError("you're not in study mode")
    session = load()
    window = hyprland.active()
    if window is None:
        raise RuntimeError("no window is in front")
    name, minutes = str(args.get("label") or window.app), int(args.get("minutes") or 15)
    if "whatsapp" in window.app.lower() or "whatsapp" in window.title.lower():
        raise RuntimeError("WhatsApp is never put away (Jarvis's WhatsApp assistant lives in it)")
    try:
        directory, tab, url = browser.front_tab()
    except LookupError:
        directory = ""
    emptied = False
    if directory and url.startswith(("http://", "https://")):
        try:  # the tab's address is kept first, so nothing is lost
            obu.navigate(directory, tab, "about:blank")
            session.setdefault("tabs", []).append({"directory": directory, "url": url, "title": window.title})
            emptied = True
        except obu.Unavailable:  # the profile's extension isn't reachable: the window is hidden instead
            pass
    if not emptied:
        session.setdefault("hidden", []).append({"address": window.address, "workspace": window.workspace})
        hyprland.move_to_workspace(window, HIDDEN)
    # push back to study: the last study window comes to the front, when it is still open
    if (back := session.get("study_window")) and (found := hyprland.find(back)) is not None:
        hyprland.focus(found)
    put_away_done(session, time.time())
    save(session)
    return f"That's {minutes} minutes on {name}, sir. I've put it away. Back to study, please."


def _reopen(args: dict) -> str:
    """Open the tabs put away during the last session again."""
    session = load()
    saved: dict = {}
    for tab in session.get("tabs") or []:
        saved.setdefault(tab["directory"], []).append(tab)
    opened = day.open_tabs(saved)
    session["tabs"] = []
    save(session)
    return f"Opened {opened} tab{'s' if opened != 1 else ''} again, sir." if opened else "There are no tabs to open."


register(Spec(kind="studymode.start", title="Start study mode", risk="change", run=_start, check=_check_start,
              describe=lambda a: (f"study mode until {_clock(focus.end_time(a['until']))}" if a.get("until")
                                  else f"study mode for {int(a.get('minutes') or config.get('study_mode.minutes'))} "
                                       "minutes"),
              snapshot=_snapshot, undo=_undo,
              args={"minutes": "how long (optional)",
                    "until": "or the clock time it ends: epoch seconds or \"16:00\" (optional)"},
              example={"minutes": 9999}))  # refused by the check: the usertest never starts a session
register(Spec(kind="studymode.stop", title="End study mode", risk="change", run=_stop,
              describe=lambda a: "end study mode" + (f" ({a['reason']})" if a.get("reason") else ""),
              args={"reason": "optional: why the user stops, in their words (without one, it asks why first)"},
              example={}))
register(Spec(kind="studymode.status", title="How study mode is going", risk="read", run=_status,
              describe=lambda a: "say how long study mode has left", example={}))
register(Spec(kind="studymode.break", title="A break from study mode", risk="change", run=_break,
              describe=lambda a: f"a {a.get('minutes') or config.get('study_mode.break_minutes')}-minute study break",
              args={"minutes": "how long (optional)"}, example={"minutes": 999}))
register(Spec(kind="studymode.put_away", title="Put the distraction in front away", risk="change", run=_put_away,
              describe=lambda a: f"put {a.get('label') or 'the window in front'} away and go back to study",
              args={"label": "its spoken name", "minutes": "how long you were on it"},
              example={"label": "YouTube", "minutes": 15}))  # refused outside a session: the usertest changes nothing
register(Spec(kind="studymode.reopen", title="Open the tabs study mode put away", risk="change", run=_reopen,
              describe=lambda a: "open the tabs study mode put away again", example={}))

# "this is for study" and "this isn't study" live in their own file (size limit); importing it here registers them
# wherever study mode is used. At the end on purpose: study_counts uses this file's names, all defined by now.
from jarvis.actions import study_counts  # noqa: E402, F401
