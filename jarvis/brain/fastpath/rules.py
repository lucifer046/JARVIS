"""T0 rules: exact sentence patterns for desktop commands -> one typed action (v1.10).

    rules.match("turn the volume up")      -> ("volume.set", {"level": "+10"})
    rules.match("work space five")         -> ("workspace.go", {"number": "5"})
    rules.match("shut down")               -> ("say", {"text": "Do you mean me or the computer? …"})
    rules.match("tell me a joke")          -> None   (not a rule: a smarter brain answers)
    rules.match("close it", last={"app": "Firefox"})  -> ("window.close", {"address": …})  (a follow-up)

Every rule matches a WHOLE request after control.normalise() (lowercase, no punctuation, "hey
jarvis"/"please" dropped), answers in well under a millisecond, and never guesses: an app name
must be an exact app (hands/apps.py) or the rule doesn't match and the request moves on.

Order matters, and the order is the table below:
  0b. screen peek (v1.32, D177): "screenshot of workspace 2", "show me workspace 2" before the switch rules;
  0c. coding agents (agent_rules.py, v1.34): "what are my agents doing", "show me Claude Code" (agent words only);
  1. workspaces FIRST (Kayra bug B2: "work space 5" was read as a Chrome profile / scene name);
  2. power, with the power-target boundary: "shut down" alone is never the computer;
  3. how Jarvis sounds, media, volume, brightness, display, connectivity, timers, questions, the
     screen ("click Send" before plain "click"), keys and mouse;
  3b. the web (web_rules.py, v1.20-v1.23): pages, searches, tabs, results, site skills, recipes, screen share;
  3c. long-term memory (v1.24): "remember …", "forget what I said about …", "what do you remember";
  3d. routines (v1.25): briefing, wrap-up, scenes, deep research; the day (day_rules.py, v1.35): the work limit,
      "how long have I worked today", "not now" after a nudge;
  3e. system services and files (system_rules.py, v1.26): diagnosis, backups, tasks, find / open / organize files;
  4. apps and windows last, because "open X" / "close X" are the widest patterns.

Follow-ups (v1.13, D65): "it" / "that" in a window command means the last thing Jarvis acted on
(`last`, given by the orchestrator for 2 minutes after the action), so "open Spotify … close it"
closes Spotify even if another window has the focus. "this" always means the focused window.
"""

import re
import time
from datetime import datetime, timedelta

from jarvis.brain.fastpath import agent_rules, day_rules, system_rules, web_rules
from jarvis.brain.fastpath.control import normalise
from jarvis.brain.fastpath.control import original as _original
from jarvis.core import config
from jarvis.hands import apps, desktop, keymouse, media, tools

# ---------- numbers and times ----------

_UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
          "sixteen seventeen eighteen nineteen").split()
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
         "ninety": 90}
NUM = r"(\d+|(?:a |one )?hundred|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?: \w+)?|\w+)"


def number(words: str) -> int | None:
    """'5' / 'five' / 'twenty five' / 'a hundred' -> int; None if it isn't a number from 0 to 100."""
    words = words.strip()
    if words.isdigit():
        return int(words)
    if words in ("hundred", "a hundred", "one hundred"):
        return 100
    if words in ("a", "an", "one"):
        return 1
    parts = words.split()
    if len(parts) == 1 and parts[0] in _UNITS:
        return _UNITS.index(parts[0])
    if parts and parts[0] in _TENS and (len(parts) == 1 or parts[1] in _UNITS[1:10]):
        return _TENS[parts[0]] + (_UNITS.index(parts[1]) if len(parts) == 2 else 0)
    return None


_SECONDS = {"second": 1, "seconds": 1, "minute": 60, "minutes": 60, "min": 60, "mins": 60, "hour": 3600,
            "hours": 3600}


def duration(text: str) -> int | None:
    """'10 minutes' / 'an hour' / 'half an hour' / 'one and a half hours' -> seconds; None if not one."""
    if text in ("half an hour", "a half hour"):
        return 1800
    found = re.fullmatch(r"(.+?) (and a half )?(seconds?|minutes?|mins?|hours?)", text)
    count = number(found.group(1)) if found else None
    if count is None:
        return None
    return int((count + (0.5 if found.group(2) else 0)) * _SECONDS[found.group(3)])


def clock_time(text: str, now: datetime | None = None) -> float | None:
    """'9 pm' / '9 30 pm' / '21 30' / '7' / 'tomorrow at 7 am' -> the next such moment (epoch seconds)."""
    now = now or datetime.now()
    found = re.fullmatch(r"(tomorrow )?(?:at )?(\d{1,2})(?: (\d{2}))?(?: ?(am|pm|a m|p m))?(?: tomorrow)?", text)
    if not found:
        return None
    hour, minute = int(found.group(2)), int(found.group(3) or 0)
    half = (found.group(4) or "").replace(" ", "")
    if hour > 23 or minute > 59 or (half and not 1 <= hour <= 12):
        return None
    if half:
        hour = hour % 12 + (12 if half == "pm" else 0)
    moment = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if "tomorrow" in text:
        return (moment + timedelta(days=1)).timestamp()
    if not half and hour <= 12 and moment <= now:  # "at 7" said at 3 pm means 7 pm, not 7 am tomorrow
        moment += timedelta(hours=12)
    while moment <= now:
        moment += timedelta(days=1)
    return moment.timestamp()


# ---------- the rule table ----------

WORKSPACE = r"(?:work ?space|park space|desktop)"  # "park space" is how STT hears "workspace" (Kayra B2)
THIS = r"(?:this|it|that|this window|that window|the window|current window|the current window)"
VOLUME_STEP = 10


def _ws(number_words: str) -> str | None:
    """A workspace number from words, or None if it isn't 1-10 (the ones Omarchy shows)."""
    value = number(number_words)
    return str(value) if value is not None and 1 <= value <= 10 else None


def _workspace(t: str, last: dict | None):
    """Rule group 1: workspaces (checked before anything else)."""
    if found := re.fullmatch(rf"(?:go to |switch to |open |show )?(?:the )?{WORKSPACE} {NUM}", t):
        return ("workspace.go", {"number": n}) if (n := _ws(found.group(1))) else None
    if found := re.fullmatch(rf"(?:move|send|put) {THIS} to (?:the )?{WORKSPACE} {NUM}", t):
        return ("workspace.move_window", {"number": n, **_target(t, last)}) if (n := _ws(found.group(1))) else None
    if re.fullmatch(rf"(?:go to |switch to |open )?(?:an |the )?(?:empty|new|free) {WORKSPACE}", t):
        return "workspace.go", {"number": "empty"}
    if re.fullmatch(rf"(?:move|send|put) {THIS} to (?:an |the )?(?:empty|new|free) {WORKSPACE}", t):
        return "workspace.move_window", {"number": "empty", **_target(t, last)}
    return None


# ---------- screen peek (v1.32, D177): before the workspace rules ----------

ORDINAL_WS = {"first": "1", "second": "2", "third": "3", "fourth": "4", "fifth": "5", "sixth": "6", "seventh": "7",
              "eighth": "8", "ninth": "9", "tenth": "10"}
# "workspace 2" / "my second workspace" / "desktop two" (group 1 = the number words, group 2 = the ordinal)
_WS_NAME = rf"(?:the |my )?(?:{WORKSPACE} (\w+(?: \w+)?)|({'|'.join(ORDINAL_WS)}) {WORKSPACE})"
_HAPPENING = r"what(?:'s| is) (?:happening|going on)|what am i doing|what(?:'s| is) running"
_PICTURE = r"(?:screen ?shot|picture|photo|snapshot)"
_NOT_APPS = {"the", "this", "that", "my", "current", "active", "focused", "whole", "a"}
# F169 (11-25 17:10): a screenshot asked for inside a longer sentence. "tell me" etc. in it = also describe it.
_ASKS_SHOT = (r"\b(?:send|give|share|show) me (?:a |the |my )?screen ?shot\b"
              r"|\bscreen ?shot of (?:my |the |this )?screen\b")
_TELL = rf"{_HAPPENING}|what(?:'s| is) on\b|\btell me\b|\bdescribe\b|\bexplain\b"
_POLITE = r"(?:(?:can|could|will|would) you (?:please )?|please )?(?:tell me |say )?"  # before a screen question
_OTHER_JOB = r"\b(?:paste|post|email|mail|whatsapp|slack|upload|attach|save|edit|crop|print)\b"  # Claude does these
_WS_IN = rf"{WORKSPACE} (\w+)|({'|'.join(ORDINAL_WS)}) {WORKSPACE}"


def _ws_of(found: re.Match) -> str | None:
    """The workspace number a _WS_NAME match names (1-10), or None."""
    return ORDINAL_WS[found.group(2)] if found.group(2) else _ws(found.group(1))


def _peek(t: str):
    """Rule group 0b: screen peek. "What's happening on workspace 2" = words only (screen.peek look); "send me a
    screenshot of workspace 2" / "show me workspace 2" = the picture to the phone (send). Checked BEFORE the
    workspace rules, which would read "show workspace 2" as a switch."""
    if found := re.fullmatch(rf"(?:{_HAPPENING}) (?:on|in) {_WS_NAME}", t):
        return ("screen.peek", {"workspace": n}) if (n := _ws_of(found)) else None
    # F345: "can you tell me what's happening on my screen" went to Claude (only the bare question matched)
    if re.fullmatch(rf"{_POLITE}(?:{_HAPPENING}) on (?:my |the |this )?screen(?: right now| now)?", t):
        return "screen.peek", {}
    if found := re.fullmatch(rf"(?:(?:send|give|share) me |take |grab |show me )?(?:a |the )?{_PICTURE} of {_WS_NAME}"
                             rf"|show me {_WS_NAME}", t):
        number = found.group(1) or found.group(2) or found.group(3) or found.group(4)
        n = ORDINAL_WS.get(number) or _ws(number or "")
        return ("screen.peek", {"workspace": n, "send": True}) if n else None
    if found := re.fullmatch(rf"(?:(?:send|give|share) me |take |grab )?(?:a |the )?{_PICTURE} of (?:the |my )?"
                             r"(\w+(?: \w+)?) window", t):
        app = found.group(1)
        return ("screen.peek", {"app": app, "send": True}) if app.split()[0] not in _NOT_APPS else None
    if re.fullmatch(rf"(?:send|give|share) me (?:a |the |my )?(?:{_PICTURE}|screen)(?: of (?:this|my|the) screen)?", t):
        return "screen.peek", {"send": True}
    return _loose_peek(t)


def _loose_peek(t: str):
    """F169: "give me the screenshot of my screen, what's happening there, I want to see" went to Claude, which
    answered in words only. A clear screenshot request anywhere in the sentence sends the picture; "what's
    happening" / "tell me" in it also describes it (tell). Left to Claude when the sentence asks for more."""
    if not re.search(_ASKS_SHOT, t) or re.search(_OTHER_JOB, t):
        return None
    given = {"send": True}
    if found := re.search(_WS_IN, t):
        number = found.group(1) or found.group(2)
        if not (n := ORDINAL_WS.get(number) or _ws(number)):
            return None
        given["workspace"] = n
    if re.search(_TELL, t):
        given["tell"] = True
    return "screen.peek", given


# F115 (11-21 19:06): "reboot my laptop" went to Claude (8.6 s): "my" and "this" count like "the"
COMPUTER = r"(?:the |my |this )?(?:computer|pc|laptop|system|machine)"


def _power(t: str):
    """Rule group 2: power and session, with the power-target boundary (Kayra)."""
    if re.fullmatch(r"(?:shut ?down|turn off|power off|switch off|restart|reboot)(?: now)?", t):
        return "say", {"text": "Do you mean me or the computer? Say: shut down the computer."}
    if re.fullmatch(rf"(?:shut ?down|turn off|power off|switch off) {COMPUTER}", t):
        return "power.action", {"op": "shutdown"}
    if re.fullmatch(rf"(?:restart|reboot) {COMPUTER}", t):
        return "power.action", {"op": "restart"}
    if re.fullmatch(rf"(?:put {COMPUTER} to sleep|suspend(?: {COMPUTER})?|sleep {COMPUTER})", t):
        return "power.action", {"op": "sleep"}
    # D188: No-lock mode: "turn on no lock", "no-lock mode off" (before "lock …", which it would never match anyway)
    if found := re.fullmatch(r"(?:turn |switch )?(on|off) no ?-?lock(?: mode)?|no ?-?lock(?: mode)? (on|off)", t):
        return "session.no_lock", {"on": (found.group(1) or found.group(2)) == "on"}
    if re.fullmatch(rf"lock(?: the screen| my screen| {COMPUTER}| it)?", t):
        return "session.lock", {}
    if found := re.fullmatch(r"(?:switch to |set |use |go to )?(?:the )?(performance|balanced|power saver|battery "
                             r"saver) (?:mode|profile|power profile)", t):
        return "power.profile", {"name": found.group(1)}
    return None


# F134 (11-23 01:57): "close all the apps on all my workspaces and then shut down" went to Claude, which closed one
# workspace at a time (a countdown each) and then counted down again for the shutdown. One instant action instead.
# "close all the apps", "close everything", then up to 8 words that end in "workspace(s)", "open" or "running"
# ("… which are open on my each and every workspace", "… and whatever running on my all the workspaces")
# F457 (a friend's Mac, 12-17): "quit all the apps on my computer" was not a rule (Claude, slower): "quit" and "exit"
# say the same, and the words may end in "computer", "laptop", "mac", "pc" or "system"
# F478: the up-to-8 extra words ("… open on my computer") may not step over a power word: "close all the apps and
# shut down my computer" ends on "computer" too, and was taken as close-all alone, so the PC never shut down
_FILLER = r"(?:(?!shut|turn off|power|switch off|restart|reboot)[\w']+ )"
_EVERY = (r"(?:close|quit|exit) (?:all (?:of )?(?:the |my )?(?:apps|applications|windows|programs|things)|all|"
          r"everything|every (?:app|window|program))"
          rf"(?: {_FILLER}{{0,8}}?(?:workspaces?|open|running|computer|laptop|mac|pc|system|desktop))?")
_EXCEPT = r"(?: (?:except|but|apart from|other than)(?: for)? (.+?))?"
_THEN = rf"(?: (?:and|then|and then) (shut ?down|turn off|power off|switch off|restart|reboot)(?: {COMPUTER})?)?"


def _close_all(t: str):
    """'close everything (except X) (and shut down / restart)': one windows.close_all, one read-back (F134)."""
    found = re.fullmatch(rf"{_EVERY}{_EXCEPT}{_THEN}", t)
    if not found:
        return None
    keep = [name.strip() for name in re.split(r",| and ", found.group(1) or "") if name.strip()]
    try:  # F452: an exception that names no app, workspace or window: say so now, close nothing
        apps.everything(keep)
    except apps.UnknownKeep as error:
        return "say", {"text": str(error) + "."}
    except (tools.Unavailable, RuntimeError):
        pass  # the action itself says what is missing
    verb = found.group(2) or ""
    then = "restart" if verb in ("restart", "reboot") else "shutdown" if verb else ""
    return "windows.close_all", {"keep": keep, "then": then}


SPEEDS = (0.7, 1.5)  # slowest and fastest speech speed a voice command may set
VOICES = [f"{gender}{n}" for gender in "FM" for n in range(1, 6)]  # same names as tts/engine.py


def _assistant(t: str):
    """Rule group 2b: how Jarvis sounds (saved settings, so they go through the gate and can be undone)."""
    speed = float(config.get("voice.speed"))
    if re.fullmatch(r"(?:speak|talk) (?:a (?:bit|little) )?faster|faster", t):
        return "jarvis.setting", {"key": "voice.speed", "value": round(min(SPEEDS[1], speed + 0.1), 2)}
    if re.fullmatch(r"(?:speak|talk) (?:a (?:bit|little) )?slower|slower|slow down", t):
        return "jarvis.setting", {"key": "voice.speed", "value": round(max(SPEEDS[0], speed - 0.1), 2)}
    if re.fullmatch(r"(?:speak|talk) (?:at )?normal(?:ly| speed)?|normal speed", t):
        return "jarvis.setting", {"key": "voice.speed", "value": 1.0}
    current = str(config.get("voice.name"))
    if found := re.fullmatch(r"(?:use |switch to |change to )?(?:a )?(female|male|woman's|man's) voice", t):
        gender = "F" if found.group(1) in ("female", "woman's") else "M"
        return "jarvis.setting", {"key": "voice.name", "value": gender + current[1:]}  # same number, other gender
    if found := re.fullmatch(rf"(?:use |switch to |change to )?voice ([fm]) ?{NUM}", t):
        name = f"{found.group(1).upper()}{number(found.group(2))}"
        return ("jarvis.setting", {"key": "voice.name", "value": name}) if name in VOICES else None
    return None


MEDIA = {
    "play": ["play", "resume", "play music", "play the music", "resume the music", "resume playback", "unpause"],
    "pause": ["pause", "pause it", "pause music", "pause the music", "pause the video", "stop the music",
              "stop the video", "stop music", "pause playback"],
    "next": ["next", "next song", "next track", "skip", "skip this song", "skip song", "next video"],
    "previous": ["previous", "previous song", "previous track", "last song", "go back a song"],
}
_MEDIA = {phrase: op for op, phrases in MEDIA.items() for phrase in phrases}
# Words that are media commands only while a player is open. F3 (11-17 17:32): "skip" meant the WhatsApp
# message, but became "next track" and failed with "no media player is open". Without a player they fall
# through to the brain, which knows what is going on.
_ONLY_WITH_PLAYER = {"next", "skip"}


def _media(t: str):
    """Rule group 3a: media, volume, microphone, brightness, night light, do not disturb."""
    if t in _MEDIA:
        if t in _ONLY_WITH_PLAYER and not media.players():  # gdbus missing raises Unavailable: no rule either
            return None
        if "video" in t and _MEDIA[t] in ("pause", "play") and not media.players():
            # live 11-21 11:42: "pause the video" failed "no media player is open" while a YouTube tab played (Chrome
            # didn't show it as a player): the YouTube tab's own player is paused instead
            return "web.youtube", {"op": _MEDIA[t]}
        return "media.control", {"op": _MEDIA[t]}
    if re.fullmatch(r"what(?:'s| is) (?:playing|this song)|what song is (?:this|playing)", t):
        return "media.playing", {}
    if re.fullmatch(r"(?:turn (?:it|the volume|the sound) up|volume up|louder|increase (?:the )?volume)", t):
        return "volume.set", {"level": f"+{VOLUME_STEP}"}
    if re.fullmatch(r"(?:turn (?:it|the volume|the sound) down|volume down|quieter|lower (?:the )?volume|"
                    r"decrease (?:the )?volume)", t):
        return "volume.set", {"level": f"-{VOLUME_STEP}"}
    if (found := re.fullmatch(rf"(?:set |change |turn )?(?:the )?volume (?:to |at )?{NUM}(?: percent| %)?", t)) \
            and (n := number(found.group(1))) is not None and n <= 100:
        return "volume.set", {"level": str(n)}
    if re.fullmatch(r"(?:un)?mute(?: the sound| the volume| sound| audio| the audio| the speakers)?", t):
        return "volume.mute", {"on": not t.startswith("un")}
    if found := re.fullmatch(r"(un)?mute (?:the |my )?(?:mic|microphone)", t):
        return "mic.mute", {"on": not found.group(1)}
    # F219 (11-26 22:47): "turn on my mic" went to Claude; a mic turned on is a mic NOT muted
    if found := re.fullmatch(r"(?:turn|switch) (on|off) (?:the |my )?(?:mic|microphone)|"
                             r"(?:turn|switch) (?:the |my )?(?:mic|microphone) (on|off)", t):
        return "mic.mute", {"on": (found.group(1) or found.group(2)) == "off"}
    if re.fullmatch(r"(?:brightness up|brighter|make (?:it|the screen) brighter|increase (?:the )?brightness|"
                    r"turn (?:the )?brightness up)", t):
        return "brightness.set", {"level": "+10"}
    if re.fullmatch(r"(?:brightness down|dimmer|dim the screen|make (?:it|the screen) (?:dimmer|darker)|"
                    r"decrease (?:the )?brightness|lower (?:the )?brightness|turn (?:the )?brightness down)", t):
        return "brightness.set", {"level": "-10"}
    if (found := re.fullmatch(rf"(?:set |change )?(?:the )?(?:screen )?brightness (?:to )?{NUM}(?: percent| %)?", t)) \
            and (n := number(found.group(1))) is not None and n <= 100:
        return "brightness.set", {"level": str(n)}
    for kind, words in (("nightlight.set", r"(?:the )?night ?light"), ("dnd.set", r"(?:do not disturb|dnd)"),
                        ("wifi", r"(?:the )?(?:wi ?fi|wireless)"), ("bluetooth.set", r"(?:the )?bluetooth")):
        if found := re.fullmatch(rf"(?:turn |switch )?(on|off) {words}|(?:turn |switch )?{words} (on|off)|"
                                 rf"(enable|disable) {words}", t):
            on = (found.group(1) or found.group(2) or found.group(3)) in ("on", "enable")
            if kind == "wifi":
                return ("wifi.on" if on else "wifi.off"), {}
            return kind, {"on": on}
    if re.fullmatch(r"(?:clear|dismiss) (?:all |my |the )?notifications", t):
        return "notifications.clear", {}
    return None


def _timers(t: str, original: str):
    """Rule group 3b: timers and reminders. Reminder text keeps your original capitals."""
    if (found := re.fullmatch(r"(?:set )?(?:a )?timer (?:for )?(.+)", t)) and (s := duration(found.group(1))):
        return "timer.set", {"due": round(time.time() + s), "text": ""}
    if (found := re.fullmatch(r"(.+) timer", t)) and (s := duration(found.group(1))):
        return "timer.set", {"due": round(time.time() + s), "text": ""}
    if found := re.fullmatch(r"(?:remind me|set a reminder) (in|at|tomorrow at) (.+?) to (.+)", t):
        due = _when(found.group(1), found.group(2))
        return ("timer.set", {"due": due, "text": _original(original, found.group(3))}) if due else None
    if found := re.fullmatch(r"(?:remind me|set a reminder) to (.+) (in|at|tomorrow at) (.+)", t):
        due = _when(found.group(2), found.group(3))
        return ("timer.set", {"due": due, "text": _original(original, found.group(1))}) if due else None
    if found := re.fullmatch(r"wake me(?: up)? (at|tomorrow at|in) (.+)", t):
        due = _when(found.group(1), found.group(2))
        return ("timer.set", {"due": due, "text": "Wake up"}) if due else None
    if re.fullmatch(r"(?:what|which|any) (?:timers|reminders)(?: are set| do i have)?|(?:list|show) "
                    r"(?:my |the )?(?:timers|reminders)", t):
        return "timer.list", {}
    if found := re.fullmatch(r"(?:cancel|stop|delete|clear) (?:the |my )?(all |every )?(?:timers?|reminders?)", t):
        return "timer.cancel", {"which": "all" if found.group(1) else "next"}
    return None


def _when(word: str, words: str) -> float | None:
    """'in' + '10 minutes' -> now + 600; 'at' + '9 pm' -> the next 9 pm (epoch seconds)."""
    if word == "in":
        seconds = duration(words)
        return round(time.time() + seconds) if seconds else None
    moment = clock_time(("tomorrow at " if word.startswith("tomorrow") else "") + words)
    return round(moment) if moment else None


QUESTIONS = {
    "time": r"what time is it|what(?:'s| is) the time|time|what(?:'s| is) the date|what day is it",
    "battery": r"(?:what(?:'s| is) (?:my |the )?)?battery(?: level| status| percentage)?|how much battery"
               r"(?: is left| do i have| left)?|am i charging|is it charging",
    "cpu_temp": r"(?:what(?:'s| is) (?:the |my )?)?cpu temp(?:erature)?|"
                r"how hot is (?:the |my )?(?:cpu|computer|laptop)",
    "memory": r"(?:how much )?(?:memory|ram)(?: am i using| usage| is used| is free| left)?|what(?:'s| is) my "
              r"(?:memory|ram)(?: usage)?",
    "disk": r"(?:how much )?(?:disk|storage) (?:space|usage)(?: is left| do i have| left)?|how much space "
            r"(?:is left|do i have)|free space|how full is my disk",
    "uptime": r"uptime|how long (?:has the computer|have i) been (?:on|up|running)",
    "ip": r"what(?:'s| is) my (?:ip|ip address|local ip)",
    "cpu": r"cpu (?:usage|load)|how busy is (?:the |my )?cpu",
    "wifi": r"(?:what|which) (?:wi ?fi|network) am i (?:on|connected to)|wi ?fi status",
    "bluetooth": r"bluetooth status|what(?:'s| is) connected (?:to|over|on) bluetooth",
    "power_profile": r"(?:what|which) power (?:profile|mode)(?: am i on| is on| is it)?",
}


def _question(t: str):
    """Rule group 3c: read-only questions about the computer (answered in about a millisecond)."""
    for topic, pattern in QUESTIONS.items():
        if re.fullmatch(pattern, t):
            return "device.info", {"topic": topic}
    if re.fullmatch(r"what(?:'s| is) open|what windows are open|(?:list|show) (?:my |the )?(?:open )?windows", t):
        return "windows.list", {}
    return None


ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "last": -1}
NOT_TARGETS = {"it", "this", "that", "here", "there", "on", "me"}  # Kayra B6: never a thing to click


def _screen(t: str, original: str):
    """Rule group 3e: looking at the screen, reading it, clicking words on it, screenshots."""
    if re.fullmatch(r"what(?:'s| is) on (?:my |the )?screen|what am i looking at|what do you see|"
                    r"describe (?:my |the )?screen|look at (?:my |the )?screen", t):
        return "screen.describe", {}
    if re.fullmatch(r"read (?:this|it|the screen|this window|what's on (?:my |the )?screen)(?: to me| out| aloud)?", t):
        return "screen.read", {}
    if re.fullmatch(r"copy (?:the |all the )?(?:text|everything|words) (?:on|from) (?:the |my |this )?"
                    r"(?:screen|window)|copy the screen text", t):
        return "screen.copy_text", {}
    if found := re.fullmatch(r"(?:take a |grab a )?screen ?shot(?: of)?(?: the| my| this| a| an)?"
                             r"(?: (whole screen|screen|window|region|area|part of the screen))?", t):
        what = {"window": "window", "region": "region", "area": "region", "part of the screen": "region"}
        return "screenshot.take", {"what": what.get(found.group(1) or "", "screen")}
    if found := re.fullmatch(r"(?:(double|right|middle) )?click(?: on)?(?: the)?(?: (first|second|third|fourth|"
                             r"fifth|last))? (.+?)(?: button| link| tab| icon)?", t):
        phrase = found.group(3).strip()
        if phrase in NOT_TARGETS or phrase in ("button", "link") or " and " in f" {phrase} ":
            return None  # F41: "click on the search button and search X" is two steps, not one target
        args = {"text": _original(original, phrase), "ordinal": ORDINALS.get(found.group(2) or "", 0),
                "button": "left" if found.group(1) in (None, "double") else found.group(1),
                "double": found.group(1) == "double", **_bound()}
        return "screen.click", args
    return None


# {P}: the app shortcut key, ctrl here and Cmd on a Mac (P0, D301), filled in when a rule matches, not at import
# (F396: a value fixed at import is the real machine's, whatever the tests or the setting say later)
SHORTCUTS = {"copy": "{P}+c", "copy that": "{P}+c", "copy this": "{P}+c", "paste": "{P}+v",
             "paste it": "{P}+v", "select all": "{P}+a", "new tab": "{P}+t", "close tab": "{P}+w",
             "close this tab": "{P}+w", "close the tab": "{P}+w", "close that tab": "{P}+w",
             "close the current tab": "{P}+w", "close current tab": "{P}+w",  # F14: a tab, never the window
             "reopen tab": "{P}+shift+t", "reopen the tab": "{P}+shift+t",
             "refresh": "f5", "reload": "f5", "refresh the page": "f5", "reload the page": "f5",
             "go back": "alt+Left", "go forward": "alt+Right", "save": "{P}+s", "save it": "{P}+s",
             "find": "{P}+f", "press enter": "enter", "hit enter": "enter"}


def _input(t: str, original: str):
    """Rule group 3d: typing, shortcuts, clicking and scrolling."""
    if t in SHORTCUTS:
        return "input.keys", {"keys": SHORTCUTS[t].format(P=keymouse.primary())}
    if t.startswith("type ") and (text := re.sub(r"^\W*(?:\w+\W+){0,3}?type\s+", "", original, flags=re.I)):
        return "input.type", {"text": text.strip()}
    if found := re.fullmatch(r"(?:press|hit) (.+)", t):
        words = found.group(1).replace("control", "ctrl").split()
        try:  # checked here, so an unknown key isn't a rule at all (the request moves on)
            keymouse.parse_keys("+".join(words))
        except ValueError:
            return None
        return "input.keys", {"keys": "+".join(words)}
    if found := re.fullmatch(r"(left |right |middle |double )?click", t):
        button = (found.group(1) or "left ").strip()
        return "mouse.click", {"button": "left" if button == "double" else button, "double": button == "double"}
    if found := re.fullmatch(r"scroll (up|down)(?: a (?:bit|little))?", t):
        return "mouse.scroll", {"direction": found.group(1), "steps": 3}
    return None


def _bound() -> dict:
    """The focused window's address and title, so the action is bound to it now (target binding)."""
    try:
        window = desktop.active()
    except tools.Unavailable:
        return {}
    return {"address": window.address, "title": window.title[:60]} if window and not window.own else {}


STATE_WORDS = {"maximize": "maximize", "maximise": "maximize", "fullscreen": "fullscreen", "full screen": "fullscreen",
               "float": "float", "pin": "pin", "unpin": "pin", "unfloat": "float", "unmaximize": "maximize"}


def _target(t: str, last: dict | None) -> dict:
    """The window a command means: the last one acted on for "it"/"that" (a follow-up), else the focused one."""
    if last and re.search(r"\b(?:it|that)\b", t):
        if last.get("address"):  # a window Jarvis acted on: only if it is still open
            window = desktop.find(last["address"])
        else:  # an app Jarvis opened or switched to: its newest window
            app = apps.find(last.get("app", ""))
            window = next(iter(apps.windows_of(app)), None) if app else None
        if window:
            return {"address": window.address, "title": window.title[:60]}
    return _bound()


def _memory(t: str, text: str):
    """Rule group 3c, long-term memory (v1.24): "remember (that) …", "forget what I said about …", "what do you
    remember". The words to keep come from the raw text (capitals, numbers like 21CS042)."""
    if re.fullmatch(r"remember (?:that )?(?!this as |that as |these steps as )(.{3,})", t):
        raw = re.sub(r"^\W*(?:hey |ok |okay )?(?:jarvis\W+)?(?:please\s+)?remember\s+(?:that\s+)?", "", text.strip(),
                     flags=re.I)
        return "memory.save", {"text": raw.strip() or t.removeprefix("remember ")}
    if found := re.fullmatch(r"forget (?:what i (?:said|told you) about|about|my) (.+)", t):
        return "memory.forget", {"text": found.group(1)}
    if found := re.fullmatch(r"what do you (?:remember|know) about (.+)", t):
        return "memory.recall", {"text": found.group(1)}
    if re.fullmatch(r"what do you remember|what have i asked you to remember|list (?:my )?memories", t):
        return "memory.recall", {}
    return None


def _routines(t: str, text: str):
    """Rule group 3d (v1.25): the briefing, the wrap-up, scenes and deep research."""
    if re.fullmatch(r"good morning|(?:the |my )?morning briefing|brief me|give me (?:the |my )?briefing|"
                    r"what(?:'s| s| is) my day(?: look like)?", t):
        return "routine.briefing", {}
    if re.fullmatch(r"wrap up (?:my |the )?day|(?:the |my )?evening wrap ?up|how was my day|what did we do today", t):
        return "routine.wrapup", {}
    if re.fullmatch(r"what did we do yesterday", t):  # the wrap-up keeps each day as a memory (D66)
        yesterday = datetime.now() - timedelta(days=1)
        return "memory.recall", {"text": f"On {yesterday:%A %d %B %Y} we did"}
    if found := re.fullmatch(r"(?:create|make|save) (?:a |the )?scene (?:called |named )?(.+?) "
                             r"(?:with|that does|to do) (.+)", t):
        raw = re.split(r"\s(?:with|that does|to do)\s", text, maxsplit=1, flags=re.I)
        steps = re.split(r",|;|\s+(?:and then|then|and)\s+", raw[1] if len(raw) > 1 else found.group(2))
        return "scene.save", {"name": found.group(1), "steps": [step.strip(" .") for step in steps if step.strip(" .")]}
    if re.fullmatch(r"(?:list|show) (?:my |the )?scenes|what scenes do i have", t):
        return "scene.list", {}
    if found := re.fullmatch(r"delete (?:the |my )?(.+?) scene|delete (?:the )?scene (.+)", t):
        return "scene.delete", {"name": found.group(1) or found.group(2)}
    if found := re.fullmatch(r"(?:do (?:some |a )?(?:deep )?research on|research|look into) (.{4,}?)"
                             r"(?: in depth| thoroughly)?", t):
        return "research.start", {"question": found.group(1)}
    if re.fullmatch(r"(?:show|list) (?:my |the )?research(?: reports)?|what have you researched", t):
        return "research.list", {}
    return None


# F524 (12-21 18:41): a bare "Close" said on the phone, right after a screenshot was sent to it, went to Claude, which
# chose to close the PC's front window (Claude Desktop); a fingerprint question stopped it. With nothing named there
# is nothing to close: ask, never guess
_BARE_CLOSE = r"(?:close|quit)(?: please| now)?"


def _apps(t: str, last: dict | None):
    """Rule group 4: apps and windows. Names must be exact apps (hands/apps.py), or nothing matches."""
    if re.fullmatch(_BARE_CLOSE, t):
        return "say", {"text": "Close what? Say the app's name, or close this window."}
    if re.fullmatch(rf"close {THIS}", t):
        return ("window.close", bound) if (bound := _target(t, last)) else None
    if re.fullmatch(rf"(?:minimize|minimise|hide)(?: {THIS})?", t):
        return "window.minimize", _target(t, last)
    if found := re.fullmatch(rf"(?:make {THIS} |go )?(maximize|maximise|unmaximize|full ?screen|float|unfloat|pin|"
                             rf"unpin)(?: {THIS})?", t):
        return "window.state", {"op": STATE_WORDS[found.group(1)], **_target(t, last)}
    if found := re.fullmatch(r"(?:open|launch|start|run|bring up|show me) (?:the )?(?:app )?(.+)", t):
        return ("app.open", {"name": app.name}) if (app := apps.find(found.group(1))) else None
    if found := re.fullmatch(r"(?:switch to|go to|focus(?: on)?) (?:the )?(.+)", t):
        app = apps.find(found.group(1))
        if app is None:
            return None
        return ("window.focus" if apps.windows_of(app) else "app.open"), {"name": app.name}
    if found := re.fullmatch(r"(?:close|quit|exit) (?:the )?(?:app )?(.+?)(?: app| windows?)?", t):
        return ("app.close", {"name": app.name}) if (app := apps.find(found.group(1))) else None
    return None


def match(text: str, last: dict | None = None) -> tuple[str, dict] | None:
    """The (action kind, args) for a desktop command, ("say", {"text": …}) for a fixed reply, or None.

    last: the window or app Jarvis acted on most recently ({"address", "title"} or {"app"}), for "it".
    """
    t = normalise(text)
    if not t:
        return None
    try:  # rule order IS the priority (see the module docstring)
        # web rules before the screen ones (F41): "click on the first result" is the page's result, not OCR words
        # F134: "close everything …" first, before _apps would take "close all" as an app named "all"
        return (_close_all(t) or _peek(t) or agent_rules.match(t, text) or _workspace(t, last) or _power(t)
                or _assistant(t) or _media(t)
                or _timers(t, text) or _question(t) or web_rules.match(t, text) or _screen(t, text) or _input(t, text)
                or _memory(t, text) or day_rules.match(t) or _routines(t, text) or system_rules.match(t, text)
                or _apps(t, last))
    except tools.Unavailable:  # e.g. Hyprland not reachable while resolving "this window": not a rule then
        return None
