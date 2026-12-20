"""Settings (~/.jarvis/config/config.toml) and API keys.

Read a setting with get("voice.name"). Change one with set_value("voice.name", "F2").
A blank value in the file means "not set", so the default is used (Kayra lesson).
"""

import getpass
import json
import os
import re
import subprocess
import time
from pathlib import Path

import tomlkit

from jarvis.core import paths, platform

# Every setting Jarvis knows, with its default. New steps add their own section here.
# v1.36 (D198): the proactive kinds of part 2 of the proactive Jarvis. Kept only for upgrade() (D325 removed kinds)
V136_KINDS = ["messages", "agents", "jobs", "health", "security", "deadline", "calendar", "sleep", "care", "review",
              "leaving", "routine", "presence"]
DEFAULTS = {
    "assistant": {"name": "Jarvis"},
    # how Jarvis greets you: name (blank = your login name); gender male | female (v1.39: "sir" or "ma'am";
    # blank = not said, and Jarvis keeps saying "sir" as before)
    "user": {"name": "", "gender": ""},
    "safety": {"level": "task"},  # ask | task | free
    # voice: name F1-F5 / M1-M5; speed 0.8-1.4; steps: Supertonic's quality, 2 fast, 4 balanced, 8 best (D227);
    # engine: supertonic (strong CPUs, Hindi) | phonon (weak CPUs, English only) | auto (not decided yet), written by
    # python setup.py after it checks this computer (tts/engine.py, D237)
    "voice": {"enabled": True, "name": "M1", "speed": 1.0, "steps": 8, "engine": "auto"},
    "log": {"level": "info"},  # debug | info | warning | error
    # stt.primary (D146): groq = Groq Whisper's text is used (Hindi/Hinglish), AssemblyAI is the backup; cloud = the
    # old order (a confident AssemblyAI is used at once).
    # D176: no local speech engine any more (stt.engine is gone). keep_open_s: after a turn the cloud session
    # stays open this long for the next one (no 1.2 s connect, no new-session limit; 0 = close at once)
    # second_engine: Groq Whisper also hears every turn (D132; needs GROQ_API_KEY); second_timeout_s: how long a
    # turn waits for it at most when AssemblyAI heard nothing (with AssemblyAI's text: 1.5 s, F85);
    # tail_s: the mic stays open this long after the key comes up (last word not cut);
    # trust_above: AssemblyAI confidence from which a turn acts at once without waiting for Groq
    "stt": {"final_timeout_s": 1.2, "keep_open_s": 30, "second_engine": True,
            "second_timeout_s": 3.0, "tail_s": 0.3, "trust_above": 0.75, "primary": "groq"},
    # ui.port: web UI on http://jarvis.localhost:<port> (a free one if busy; D223: 28653 is registered to no service
    # and below 32768, where Linux starts handing out ports by itself; the window opens in Jarvis's own Chrome,
    # D250, so ui.chrome_profile is gone); ui.reader: which answer reader opens, quickshell (the D229
    # trial: a Quickshell card beside the hover bot) or web (the D214 Chrome window); ui.reader_voice_send: a question
    # spoken into the reader's follow-up box is sent by itself when you stop (D235), instead of waiting for Enter
    "ui": {"port": 28653, "reader": "quickshell", "reader_voice_send": False},
    # companion (v1.18, D102): the desktop character. enabled: show it at all; character jarvis | panda |
    # owl | penguin (D111); bubble: the speech bubble; sleep_animation: breathe while faded/asleep (~6 % CPU);
    # idle_opacity: how faded it gets; fade_after_s / sleep_after_s: quiet seconds before fading / sleeping;
    # voice_follows: picking a character also picks its voice; calm: fewer, slower animations;
    # show_in_shares: screen shares and recordings see the character and bubble (off = a black box there; on by
    # default since F355: a hidden bot showed people on a call a big black dot);
    # size: small | medium | large, how big it is drawn (changes live; replaced the scroll-wheel resize, D167)
    "companion": {"enabled": True, "character": "jarvis", "bubble": True, "sleep_animation": False,
                  "idle_opacity": 0.45, "fade_after_s": 12, "sleep_after_s": 240, "voice_follows": True,
                  "calm": False, "show_in_shares": True, "size": "medium"},
    # brain (v1.12, v1.14). enabled: any model brain at all; model haiku | sonnet; effort low | medium | high;
    # persona jarvis | plain; idle_minutes: the claude processes exit after this long unused (D47);
    # providers: who answers, tried in this order when one fails (claude, groq; D11, D181);
    # question_model haiku | sonnet, question_effort low | medium | high: who answers questions (study, hard, the
    # question on the screen) and how long it thinks (D226); groq_model: the backup brain (D96);
    # sonnet: false = Haiku does Sonnet's other work (the screen agent's second look, research reports; D148);
    # groq: false = Groq is paused, so only Claude answers (owner's choice for v1, 2026-11-26, D181)
    "brain": {"enabled": True, "model": "haiku", "effort": "low", "persona": "jarvis", "idle_minutes": 10,
              "providers": ["claude", "groq"], "question_model": "sonnet", "question_effort": "medium",
              "groq_model": "openai/gpt-oss-120b", "sonnet": True, "groq": False},
    # agents (v1.34, D182): default = the coding agent for new jobs ("" = Omarchy's default, else Claude Code);
    # roots = where your projects are: a spoken project name is matched against the folders directly inside these;
    # home = where a job with no project works ("open Claude Code and check my system's logs", F203)
    "agents": {"default": "claude", "roots": ["~/Documents", "~/Projects"], "home": "~"},
    # handsfree (v1.17): verify_voice = only your enrolled voice may act (python run.py enrol);
    # voice_accept / voice_reject: the speaker-check bands (see audio/voiceprint.py); follow_up_s: seconds
    # Jarvis keeps listening after an answer without the wake word (0 = off)
    "handsfree": {"verify_voice": True, "voice_accept": 0.55, "voice_reject": 0.40, "follow_up_s": 6},
    # privacy.screen_to_cloud: may a picture of your window go to Claude (Sonnet)? ask | always | never
    # privacy.screen_agent (v1.30): the screen agent's pictures: ask = after each start, the first look asks you;
    # allow = never asks (screen_to_cloud "never" still turns the agent off)
    "privacy": {"screen_to_cloud": "ask", "screen_agent": "ask"},
    # browser (v1.20, D16/D18): profile = the Chrome profile used when a request names none (folder or name;
    # "Default" = Personal, the owner's choice); obu_path = the open-browser-use program (setup.py's copy,
    # then PATH); heartbeat_s = how often connected profiles are checked (connect/disconnect is logged)
    "browser": {"profile": "Default", "obu_path": "~/.jarvis/bin/open-browser-use", "heartbeat_s": 20},
    # memory (v1.24, D66): enabled = recalled memories go with each brain turn; recall = how many at most
    "memory": {"enabled": True, "recall": 5},
    # routines (v1.25): briefing_at / wrapup_at = "HH:MM" to say them by themselves (D201, the owner's choice: 09:00
    # and 22:30 by default; briefing_at "first" = at your first time at the PC, wrapup_at "off" = only when asked;
    # a blank value means the default, so those words are how to switch the fixed times off);
    # mail_profiles (v1.41, D273) = the Chrome profiles whose unread Gmail the briefing reads, important mail only
    # (empty = no mail); briefing_calendar = the briefing says today's events from the calendars below;
    # proactive = Jarvis speaks up by itself (v1.35, D183: the kinds below; before, only battery, disk and heat)
    "routines": {"briefing_at": "09:00", "wrapup_at": "22:30", "mail_profiles": [], "briefing_calendar": False,
                 "proactive": False},
    # calendar (v1.41, D273): profiles[n] = the Chrome profile of calendar n+1, whose secret iCal address is the key
    # CALENDAR_ICS (the first) or CALENDAR_ICS_2 … _4 (a profile with no address is read in Chrome by the briefing);
    # lead_minutes = the reminder before an event; at_start = once more when a meeting with a link starts and you
    # aren't in it; muted = event names never reminded about ("stop reminding me about standup"); join_muted = the
    # mic and camera are turned off before Jarvis presses Join
    "calendar": {"profiles": [], "lead_minutes": 10, "at_start": True, "muted": [], "join_muted": True},
    # proactive (D325, v1.47): the mind decides by itself what to say or do (services/mind.py); routines.proactive is
    # its on / off switch. model = the Claude model that thinks it over ("sonnet" or "haiku"); guide = what you want
    # from it, in your own words ("push me on study; Rahul's messages matter"); read_messages = it may read the text
    # of message notifications (sent to Claude, never kept on disk); watch_screen = it may read the text of a terminal
    # or editor that shows an error (OCR of that window only); lock_on_leave = the PC is locked when your phone leaves
    # the home Wi-Fi (D199, D267); max_looks = the most times a day it may think it over (your Claude plan's usage);
    # hold_max_hours = what other parts held at a bad moment is said up to this long afterwards; focus_minutes = a
    # focus session's length when none is said. version: see upgrade()
    "proactive": {"model": "sonnet", "guide": "", "read_messages": True, "watch_screen": False,
                  "lock_on_leave": True, "max_looks": 300, "hold_max_hours": 3, "focus_minutes": 45,
                  "kinds_version": 6},
    # worktime (v1.35, D183): the daily work limit. Work = Chrome windows of these profiles, except the excluded
    # sites (WhatsApp runs in the Work profile but is not work); study_profiles are counted as study, and so is any
    # other window whose title has one of study_words (a lecture on YouTube in Personal, a practice page) or is on one
    # of study_sites (F300; "this is for study" adds the site in front), and so is a video playing
    # behind an "other" window whose title or channel has one (F201: watched together over Meet). The limit
    # starts again at midnight; after it, the reminder repeats every repeat_minutes while work is in front, and at
    # offer_after_minutes past it Jarvis offers to put the work tabs away (0 = never)
    "worktime": {"enabled": False, "limit_minutes": 180, "repeat_minutes": 10, "profiles": ["Work"],
                 "study_profiles": ["Study", "Study 2"], "exclude": ["web.whatsapp.com"], "offer_after_minutes": 30,
                 "study_words": ["lecture", "live session", "tutorial", "course", "lesson", "nptel", "practice",
                                 "PYQ", "question", "quiz", "assignment", "exam"],
                 "study_sites": [],
                 # F301 (D232): a window the rules leave as "other" (any app) is judged study or other by Claude
                 # Haiku from its app name and title, once per title; false = nothing is sent
                 "study_judge": True,
                 # v1.36 (D200): the daily study goal (services/study_push.py reads the pace for the mind):
                 # study_goal_minutes of study by study_by ("HH:MM"; 0 = no goal); when to push is the mind's (D325)
                 "study_goal_minutes": 120, "study_by": "22:00"},
    # notes (v1.26): folder = where your notes are ("" = every .md / .txt / .org file in Documents and ~/Notes)
    "notes": {"folder": "Documents"},
    # phone (v1.26, v1.28 D163): ntfy_server for phone notifications; the topic itself is a key (NTFY_TOPIC), like
    # a password. enabled: phone access at all (off by default; only you switch it, never an action); port: the
    # phone listener's HTTPS port, on the LAN and Tailscale addresses only; file_folders: the home folders a
    # paired phone may browse; quick_buttons: the phone app's one-tap buttons, each one typed words (run as "ask")
    "phone": {"ntfy_server": "https://ntfy.sh", "enabled": False, "port": 8766,
              "file_folders": ["Documents", "Downloads", "Pictures", "Desktop"],
              # D190: no Mute / Unmute / Play / Pause pairs here: the app has one toggle tile for each of the
              # sound, the mic and the music, showing what a tap will do
              "quick_buttons": [{"label": "Volume up", "text": "volume up"},
                                {"label": "Volume down", "text": "volume down"},
                                {"label": "Next song", "text": "next song"},
                                {"label": "What's running", "text": "what's running"},
                                {"label": "Who messaged me", "text": "who messaged me"},
                                {"label": "What's due", "text": "what's due"},
                                {"label": "Lock the PC", "text": "lock the screen"},
                                {"label": "Screenshot", "text": "take a screenshot"},
                                {"label": "Standby", "text": "standby"}]},
    # no_lock (D188): hours = how long No-lock mode stays on before it turns itself off (the PC then locks and
    # sleeps normally again)
    "no_lock": {"hours": 4},
    # study (v1.26 part 4): remind_hour = the hour (0-23) on the day BEFORE a deadline when Jarvis reminds you
    "study": {"remind_hour": 18},
    # study_mode (v1.37, D203; times D212): a session that keeps you on study (actions/study_mode.py). minutes = its
    # length when none is said; a window that isn't study in front for warn_after_minutes gets a first warning, then
    # one every warn_every_minutes; still drifting at close_after_minutes, it is put away (a tab saved and emptied,
    # any other window hidden until the end); break_minutes = "give me a break"; allowed_apps = apps (window class,
    # lowercase) that count as study besides the study profiles, study words and documents
    "study_mode": {"minutes": 120, "warn_after_minutes": 2, "warn_every_minutes": 3, "close_after_minutes": 10,
                   "break_minutes": 10, "allowed_apps": ["obsidian", "anki", "com.github.xournalpp.xournalpp"]},
    # whatsapp (D204): open_at_start = when Jarvis starts (you log in), or "Watch my groups" is switched on, and your
    # WhatsApp assistant is set up and watching (F244: never while "Watch my groups" is off), the WhatsApp app is
    # opened out of sight on the first empty workspace from start_workspace_from (up to 10), so the
    # extension can work without WhatsApp on your main screens. An open WhatsApp window is never moved. Closed later
    # while watching, it is opened the same way again after 5 minutes (F376, D300)
    "whatsapp": {"open_at_start": True, "start_workspace_from": 5, "model": "sonnet"},
    # desktop (P0, D301): which window system backend: auto (Hyprland's signature first, then GNOME, then macOS),
    # hyprland, gnome, macos or none. auto is what everyone has; the others are for tests and a wrong detection
    "desktop": {"backend": "auto"},
    # gesture (v1.27, D153): hand gesture control, OFF unless you say "turn on hand gestures". enabled = start it
    # with Jarvis; camera_index = which camera (0 = the first). Any of Kayra's GESTURE_* settings can be added here
    # in lowercase without the prefix (click_threshold, sensitivity, cursor_max_speed …), and the glide's (D154):
    # motion glide | kayra, pointer_mode absolute | relative, spring_hz, band_px … (docs/subsystems/gesture.md)
    "gesture": {"enabled": False, "camera_index": 0},
    # keyboard shortcuts (D218): Hyprland's way of writing them ("SUPER + SHIFT + R"); "off" = that one off. Changed in
    # the web UI's Settings -> Shortcuts, which checks them (hands/shortcuts.py) and gives them to Hyprland at once.
    # Keep these in step with shortcuts.ACTIONS' defaults
    "keys": {"talk": "SUPER + Z", "stop": "SUPER + A", "yes": "SUPER + Y", "web_ui": "SUPER + SHIFT + J",
             "reader": "SUPER + SHIFT + R"},
    # updates (v1.29, D238): check = look for a new version on GitHub now and then and ask before installing it;
    # branch = the branch an install follows (main). D280: updates come only from published GitHub Releases, never
    # from a push alone. A developer's checkout is never updated
    "updates": {"check": True, "branch": "main"},
}

# kinds added to a saved proactive.kinds list once, by version: 2 = v1.36's (D198), 3 = the study push (D200);
# 4 adds no kind: it fills FILLED below (D201)
# 5 adds no kind: it moves the old briefing switches to v1.41's profiles (D273, _profiles_from_switches)
# 6 removes the kinds (D325): the mind decides; _mind_from_kinds keeps what the old switches meant
KIND_VERSIONS = {2: V136_KINDS, 3: ["study"], 4: [], 5: [], 6: []}
# D325: the settings the rule-based nudges had, removed from a saved file at version 6
OLD_PROACTIVE = ("kinds", "break_minutes", "important_people", "urgent_words", "agent_wait_minutes",
                 "agent_stuck_minutes", "download_mb", "sleep_hours", "meal_hours", "eyes_minutes")
# D201: settings that used to be blank by default and now have a value; a saved config whose value is still blank
# (never set) gets the default once, at version 4. A value you set is never touched
FILLED = ["agents.default", "browser.obu_path", "routines.briefing_at", "routines.wrapup_at",
          "notes.folder"]  # D325: proactive.meal_hours is gone (the mind learns your meals)


def upgrade() -> list[str]:
    """Once, at start (main.py): a saved file from before is brought up to date, step by step, and kinds_version is
    raised so it never happens again: v2-3 added kinds (D198, D200), v4 filled blank settings (D201), v5 moved the
    briefing switches (D273), v6 (D325) replaced the kinds with the mind's settings (_mind_from_kinds). Returns the
    setting keys added or changed ([] when there was nothing to do)."""
    file = paths.config_file()
    if not file.exists():
        return []
    doc = tomlkit.parse(file.read_text(encoding="utf-8"))
    table = doc.get("proactive")
    newest = max(KIND_VERSIONS)
    if table is None or "kinds" not in table or int(table.get("kinds_version", 1) or 1) >= newest:
        return []
    have = int(table.get("kinds_version", 1) or 1)
    wanted = [kind for version, kinds in sorted(KIND_VERSIONS.items()) if version > have for kind in kinds]
    # the kinds a saved list never had are added first, so _mind_from_kinds reads what they meant (on by default)
    table["kinds"] = [*table["kinds"], *[kind for kind in dict.fromkeys(wanted) if kind not in table["kinds"]]]
    added: list[str] = []
    if have < 4:  # D201: the settings still blank in the saved file get their new default
        for key in FILLED:
            section, name = key.split(".")
            saved = doc.get(section)
            if saved is not None and name in saved and saved[name] in ("", []):
                saved[name] = DEFAULTS[section][name]
                added.append(key)
    if have < 5:
        added += _profiles_from_switches(doc)
    if have < 6:
        added += _mind_from_kinds(table)
        (doc.get("worktime") or {}).pop("study_push_minutes", None)  # D325: when to push is the mind's
    table["kinds_version"] = newest
    paths.write_text_atomic(file, tomlkit.dumps(doc))
    return added


def _mind_from_kinds(table) -> list[str]:
    """D325 (v1.47): the kinds and their numbers go; what they meant is kept. "screen" on = watch_screen, "presence"
    off = no lock when the phone leaves, and the important people become a line of the guide (the mind reads it).
    Returns the keys set."""
    kinds, added = list(table.get("kinds") or []), []
    if "screen" in kinds:
        table["watch_screen"] = True
        added.append("proactive.watch_screen")
    if "presence" not in kinds:
        table["lock_on_leave"] = False
        added.append("proactive.lock_on_leave")
    people = [str(name).strip() for name in table.get("important_people") or [] if str(name).strip()]
    if people and not str(table.get("guide") or "").strip():
        table["guide"] = f"Messages from these people matter to me: {', '.join(people)}."
        added.append("proactive.guide")
    for name in OLD_PROACTIVE:
        table.pop(name, None)
    return added


def _profiles_from_switches(doc) -> list[str]:
    """D273 (v1.41): the briefing's old on/off switches become profiles. "briefing_mail" on = your default browser
    profile's mail; "briefing_calendar" on (it read Calendar in Chrome) = the first calendar in that profile, so the
    briefing keeps saying what it said. The old mail switch is removed. Returns the keys set."""
    routines, added = doc.get("routines"), []
    if routines is None:
        return added
    default = str((doc.get("browser") or {}).get("profile") or DEFAULTS["browser"]["profile"])
    if routines.pop("briefing_mail", False) is True and not routines.get("mail_profiles"):
        routines["mail_profiles"] = [default]
        added.append("routines.mail_profiles")
    if routines.get("briefing_calendar") is True and not (doc.get("calendar") or {}).get("profiles"):
        if "calendar" not in doc:
            doc["calendar"] = tomlkit.table()
        doc["calendar"]["profiles"] = [default]
        added.append("calendar.profiles")
    return added


HEADER = """# Jarvis settings. Edit freely; comments are kept.
# A blank value ("") means "use the default".
"""


def load() -> dict:
    """Defaults merged with whatever the user set in config.toml."""
    merged = {section: dict(values) for section, values in DEFAULTS.items()}
    file = paths.config_file()
    if file.exists():
        for section, values in tomlkit.parse(file.read_text(encoding="utf-8")).unwrap().items():
            if not isinstance(values, dict):
                continue
            for key, value in values.items():
                if value != "":
                    merged.setdefault(section, {})[key] = value
    return merged


def get(key: str):
    """get("voice.name") -> "M1". Raises KeyError for an unknown setting."""
    section, name = _split(key)
    return load()[section][name]


def clock(key: str) -> str:
    """A time setting as "HH:MM", or '' when it isn't a time: D201's words "first" (the briefing at your first time
    at the PC) and "off" (the wrap-up only when asked) mean no fixed time."""
    value = str(get(key) or "").strip()
    return value if re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value) else ""


def _split(key: str) -> tuple[str, str]:
    """'voice.name' -> ('voice', 'name'). Refuses anything that isn't exactly section.name."""
    if not isinstance(key, str) or key.count(".") != 1:
        raise KeyError(f"setting names look like section.name (e.g. voice.name), not {key!r}")
    section, name = key.split(".")
    return section, name


def set_value(key: str, value) -> None:
    """Change one setting in config.toml, keeping the rest of the file and its comments."""
    section, name = _split(key)
    if section not in DEFAULTS or name not in DEFAULTS[section]:
        raise KeyError(f"unknown setting {key!r}")
    file = paths.config_file()
    doc = tomlkit.parse(file.read_text(encoding="utf-8")) if file.exists() else tomlkit.document()
    if section not in doc:
        doc[section] = tomlkit.table()
    doc[section][name] = value
    paths.write_text_atomic(file, tomlkit.dumps(doc))


def write_default_file() -> bool:
    """Create config.toml with every default written out, if it does not exist yet."""
    file = paths.config_file()
    if file.exists():
        return False
    doc = tomlkit.parse(HEADER)
    for section, values in DEFAULTS.items():
        table = tomlkit.table()
        table.update(values)
        doc[section] = table
    paths.write_text_atomic(file, tomlkit.dumps(doc))
    return True


# ---------- the assistant's own name (v1.42, D274) ----------

NAME_DEFAULT = "Jarvis"
NAME_MAX = 24  # letters: long enough for "Optimus Prime", short enough to say
_NAME_CACHE: dict = {"stamp": None, "name": NAME_DEFAULT}
# "Jarvis" as a word in a sentence, never inside a path, a command or a key: "~/.jarvis", "jarvis doctor" (lowercase)
# and JARVIS_HOME are left alone
_JARVIS = re.compile(r"(?<![\w./~-])(Jarvis|JARVIS)(?![\w/]|\.\w)")


def clean_name(value) -> str:
    """A name you typed, tidied: letters, digits, spaces, an apostrophe or a hyphen; NAME_MAX at most; '' if none."""
    return " ".join(re.sub(r"[^\w '\-]", " ", str(value or "")).split())[:NAME_MAX].strip()


def assistant_name() -> str:
    """What the assistant is called (assistant.name; "Jarvis" when blank). Read again only when config.toml changes,
    because the speech rules ask for it on every request."""
    file = paths.config_file()
    try:
        stamp = file.stat().st_mtime_ns
    except OSError:
        stamp = 0
    if stamp != _NAME_CACHE["stamp"]:
        _NAME_CACHE.update(stamp=stamp, name=clean_name(get("assistant.name")) or NAME_DEFAULT)
    return _NAME_CACHE["name"]


def named(text: str) -> str:
    """The text with "Jarvis" said as the assistant's own name ("Friday"), keeping capitals ("JARVIS" -> "FRIDAY").
    Jarvis's lines are written with "Jarvis"; this one swap at the speaking and caption layer covers them all."""
    name = assistant_name()
    if name == NAME_DEFAULT or "jarvis" not in text.lower():
        return text
    return _JARVIS.sub(lambda m: name.upper() if m.group(1) == "JARVIS" else name, text)


def user_name() -> str:
    """Your name for greetings: the setting user.name, else your login name with a capital letter."""
    return str(get("user.name") or getpass.getuser()).strip().capitalize()


GENDERS = ("", "male", "female")  # user.gender: blank (not said), male, female (v1.39)
_SIR = re.compile(r"\b(sir|Sir|SIR)\b")


def honorific() -> str:
    """How Jarvis addresses you (v1.39): "ma'am" when user.gender is female, else "sir" (male, or not said)."""
    return "ma'am" if get("user.gender") == "female" else "sir"


def addressed(text: str) -> str:
    """The text as said to you: "sir" as "ma'am" when you are a woman (v1.39), keeping the capital ("Sir" ->
    "Ma'am"), and "Jarvis" as the assistant's own name (v1.42, named()). Jarvis's own lines are written with "sir"
    and "Jarvis"; this one swap at the speaking and caption layer covers them all, so no line has to know your gender
    or the name. Whole words only: "desire" stays as it is."""
    text = named(text)
    if honorific() == "sir" or "sir" not in text.lower():
        return text
    return _SIR.sub(lambda m: {"sir": "ma'am", "Sir": "Ma'am", "SIR": "MA'AM"}[m.group(1)], text)


SECRET_MAX = 2048  # an API key or a calendar's secret address is far shorter: longer is a wrong paste


def set_secret(name: str, value: str) -> None:
    """Save an API key in secrets.env (0600, written atomically); an empty value removes it. The one writer for
    keys: the web UI's Settings and the first-run wizard (v1.29) both use it. The value is never logged.
    F342: a value with a space, line break or other control letter inside is refused (a line break would write a
    second line, another key, into secrets.env), and so is one longer than SECRET_MAX."""
    value = value.strip()
    if len(value) > SECRET_MAX or any(ch.isspace() or not ch.isprintable() for ch in value):
        raise ValueError("that doesn't look like a key: it has spaces or line breaks inside, or is too long")
    file = paths.secrets_file()
    lines = [line for line in (file.read_text().splitlines() if file.exists() else [])
             if not line.strip().startswith(f"{name}=")]
    if value:
        lines.append(f"{name}={value}")
    paths.write_text_atomic(file, "\n".join(lines) + "\n")


def secret(name: str) -> str | None:
    """An API key, looked up in this order: environment, system keyring (the Keychain on a Mac), secrets.env."""
    if os.environ.get(name):
        return os.environ[name]
    value = _from_keyring(name)
    if value:
        return value
    return _read_secrets_file(paths.secrets_file()).get(name)


def secrets_file_is_private() -> bool:
    """True if secrets.env is missing or readable only by you (0600)."""
    file = paths.secrets_file()
    return not file.exists() or (file.stat().st_mode & 0o077) == 0


def _keyring_command(name: str) -> list[str]:
    """The command that prints one key from the system keyring: secret-tool on Linux; on a Mac (P3) the login
    Keychain, where `security add-generic-password -s jarvis -a NAME -w` stores one."""
    if platform.system() == "macos":
        return ["security", "find-generic-password", "-s", "jarvis", "-a", name, "-w"]
    return ["secret-tool", "lookup", "service", "jarvis", "key", name]


def _from_keyring(name: str) -> str | None:
    """Look the key up in the system keyring. None if missing or no keyring."""
    try:
        result = subprocess.run(_keyring_command(name), capture_output=True, text=True, timeout=3, check=False)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() or None


def _read_secrets_file(file: Path) -> dict[str, str]:
    """Read KEY=value lines from secrets.env (comments and blank lines ignored)."""
    values = {}
    if not file.exists():
        return values
    for line in file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


# ---------- key health (F493): did the service last accept or refuse this key? ----------

KEY_REST_S = 1800  # a refused key isn't tried again for 30 minutes (each try costs a failed request on a voice turn)
# name -> {"ok": bool, "reason": str, "at": epoch seconds}, read once per file (tests each have their own
# JARVIS_HOME) and written only when an answer changes
_KEY_HEALTH: dict = {"file": None, "keys": {}}


def _key_health_file() -> Path:
    """~/.jarvis/data/key_health.json: only whether each key worked, never a key."""
    return paths.folder("data") / "key_health.json"


def _keys() -> dict:
    """The remembered answers, read from the file the first time (and again when JARVIS_HOME moved)."""
    file = _key_health_file()
    if _KEY_HEALTH["file"] != file:
        _KEY_HEALTH.update(file=file, keys={})
        try:
            saved = json.loads(file.read_text())
            _KEY_HEALTH["keys"].update({str(k): v for k, v in saved.items() if isinstance(v, dict)})
        except (OSError, ValueError, AttributeError):
            pass
    return _KEY_HEALTH["keys"]


def key_health() -> dict:
    """Every key's last answer from its service: {name: {"ok", "reason", "at"}} (a key never checked is absent)."""
    return dict(_keys())


def _save_keys() -> None:
    """Write the remembered answers (0600, atomic)."""
    paths.write_text_atomic(_key_health_file(), json.dumps(_keys(), indent=2) + "\n")


def _note_key(name: str, ok: bool, reason: str) -> None:
    """Remember a key's answer; the file is written only when the answer changed (not on every voice turn)."""
    before = _keys().get(name) or {}
    if before.get("ok") == ok and before.get("reason") == reason:
        return
    _keys()[name] = {"ok": ok, "reason": reason, "at": time.time()}
    _save_keys()


def key_refused(name: str, reason: str) -> None:
    """The service refused this key (401/403, "invalid API key"): the web UI shows it as not working."""
    _note_key(name, False, reason[:160])


def key_worked(name: str) -> None:
    """The service accepted this key: any "not working" mark goes."""
    _note_key(name, True, "")


def key_forget(name: str) -> None:
    """A new key was saved (or the key removed): the old key's answer no longer says anything."""
    if _keys().pop(name, None) is not None:
        _save_keys()


def key_resting(name: str) -> bool:
    """Was this key refused in the last KEY_REST_S? Then it isn't asked again yet (its next try may find it fixed)."""
    noted = _keys().get(name) or {}
    return noted.get("ok") is False and time.time() - float(noted.get("at") or 0) < KEY_REST_S
