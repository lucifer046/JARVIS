"""Settings (~/.jarvis/config/config.toml) and API keys.

Read a setting with get("voice.name"). Change one with set_value("voice.name", "F2").
A blank value in the file means "not set", so the default is used (Kayra lesson).
"""

import getpass
import os
import subprocess
from pathlib import Path

import tomlkit

from jarvis.core import paths

# Every setting Jarvis knows, with its default. New steps add their own section here.
DEFAULTS = {
    "assistant": {"name": "Jarvis"},
    "user": {"name": ""},  # how Jarvis greets you; blank = your login name
    "safety": {"level": "task"},  # ask | task | free
    # voice (D178, Phonon): name F1-F5 / M1-M5 (tts/phonon.py VOICE_NAMES); speed 0.8-1.25
    "voice": {"enabled": True, "name": "M1", "speed": 1.0},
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
    # ui.port: web UI on http://jarvis.localhost:<port> (a free one if busy); ui.chrome_profile: the Chrome
    # profile the "Open full web UI" button uses (D101)
    "ui": {"port": 8765, "chrome_profile": "Default"},
    # companion (v1.18, D102): the desktop character. enabled: show it at all; character jarvis | panda |
    # owl | penguin (D111); bubble: the speech bubble; sleep_animation: breathe while faded/asleep (~6 % CPU);
    # idle_opacity: how faded it gets; fade_after_s / sleep_after_s: quiet seconds before fading / sleeping;
    # voice_follows: picking a character also picks its voice; calm: fewer, slower animations;
    # show_in_shares: screen shares and recordings see the character and bubble (off = a black box there);
    # size: small | medium | large, how big it is drawn (changes live; replaced the scroll-wheel resize, D167)
    "companion": {"enabled": True, "character": "jarvis", "bubble": True, "sleep_animation": False,
                  "idle_opacity": 0.45, "fade_after_s": 12, "sleep_after_s": 240, "voice_follows": True,
                  "calm": False, "show_in_shares": False, "size": "medium"},
    # brain (v1.12, v1.14). enabled: any model brain at all; model haiku | sonnet; effort low | medium | high;
    # persona jarvis | plain; idle_minutes: the claude processes exit after this long unused (D47);
    # providers: who answers, tried in this order when one fails (claude, groq; D11, D181);
    # sonnet_effort: for hard requests (T3); groq_model: the backup brain (D96);
    # sonnet: false = Sonnet is paused and Haiku does everything (hard requests, the screen agent's second look,
    # research reports; owner's choice 2026-11-21, D148);
    # groq: false = Groq is paused, so only Claude answers (owner's choice for v1, 2026-11-26, D181)
    "brain": {"enabled": True, "model": "haiku", "effort": "low", "persona": "jarvis", "idle_minutes": 10,
              "providers": ["claude", "groq"], "sonnet_effort": "medium",
              "groq_model": "openai/gpt-oss-120b", "sonnet": True, "groq": False},
    # agents (v1.34, D182): default = the coding agent for new jobs ("" = Omarchy's default, else Claude Code);
    # roots = where your projects are: a spoken project name is matched against the folders directly inside these
    "agents": {"default": "", "roots": ["~/Documents", "~/Projects"]},
    # handsfree (v1.17): verify_voice = only your enrolled voice may act (python run.py enrol);
    # voice_accept / voice_reject: the speaker-check bands (see audio/voiceprint.py); follow_up_s: seconds
    # Jarvis keeps listening after an answer without the wake word (0 = off)
    "handsfree": {"verify_voice": True, "voice_accept": 0.55, "voice_reject": 0.40, "follow_up_s": 6},
    # privacy.screen_to_cloud: may a picture of your window go to Claude (Sonnet)? ask | always | never
    # privacy.screen_agent (v1.30): the screen agent's pictures: ask = after each start, the first look asks you;
    # allow = never asks (screen_to_cloud "never" still turns the agent off)
    "privacy": {"screen_to_cloud": "ask", "screen_agent": "ask"},
    # browser (v1.20, D16/D18): profile = the Chrome profile used when a request names none (folder or name;
    # "Default" = Personal, the owner's choice); obu_path = the open-browser-use program (blank: Auren's copy,
    # then PATH); heartbeat_s = how often connected profiles are checked (connect/disconnect is logged)
    "browser": {"profile": "Default", "obu_path": "", "heartbeat_s": 20},
    # memory (v1.24, D66): enabled = recalled memories go with each brain turn; recall = how many at most
    "memory": {"enabled": True, "recall": 5},
    # routines (v1.25): briefing_at / wrapup_at = "HH:MM" to say them by themselves ("" = only when asked);
    # briefing_mail / briefing_calendar = the briefing reads Gmail's unread count / today's Calendar in Chrome;
    # proactive = Jarvis speaks up by itself (v1.35, D183: the kinds below; before, only battery, disk and heat)
    "routines": {"briefing_at": "", "wrapup_at": "", "briefing_mail": False, "briefing_calendar": False,
                 "proactive": False},
    # proactive (v1.35, D183): kinds = what Jarvis may bring up by itself (greeting = the briefing at your first
    # activity of the day, when no briefing time is set; welcome; break; late; failing; system = battery, disk,
    # heat; habit = an app you usually open about now, D186); break_minutes = time at the PC without a 5-minute
    # pause before a break is suggested
    "proactive": {"kinds": ["greeting", "welcome", "break", "late", "failing", "system", "habit"], "break_minutes": 90},
    # worktime (v1.35, D183): the daily work limit. Work = Chrome windows of these profiles, except the excluded
    # sites (WhatsApp runs in the Work profile but is not work); study_profiles are counted as study, and so is any
    # other window whose title has one of study_words (a lecture on YouTube in Personal). The limit
    # starts again at midnight; after it, the reminder repeats every repeat_minutes while work is in front, and at
    # offer_after_minutes past it Jarvis offers to put the work tabs away (0 = never)
    "worktime": {"enabled": False, "limit_minutes": 180, "repeat_minutes": 10, "profiles": ["Work"],
                 "study_profiles": ["Study", "Study 2"], "exclude": ["web.whatsapp.com"], "offer_after_minutes": 30,
                 "study_words": ["lecture", "live session", "tutorial", "course", "lesson", "nptel"]},
    # notes (v1.26): folder = where your notes are ("" = every .md / .txt / .org file in Documents and ~/Notes)
    "notes": {"folder": ""},
    # phone (v1.26, v1.28 D163): ntfy_server for phone notifications; the topic itself is a key (NTFY_TOPIC), like
    # a password. enabled: phone access at all (off by default; only you switch it, never an action); port: the
    # phone listener's HTTPS port, on the LAN and Tailscale addresses only; file_folders: the home folders a
    # paired phone may browse; quick_buttons: the phone app's one-tap buttons, each one typed words (run as "ask")
    "phone": {"ntfy_server": "https://ntfy.sh", "enabled": False, "port": 8766,
              "file_folders": ["Documents", "Downloads", "Pictures", "Desktop"],
              "quick_buttons": [{"label": "Volume up", "text": "volume up"},
                                {"label": "Volume down", "text": "volume down"},
                                {"label": "Mute", "text": "mute"}, {"label": "Unmute", "text": "unmute"},
                                {"label": "Pause", "text": "pause"}, {"label": "Play", "text": "play"},
                                {"label": "Next song", "text": "next song"},
                                {"label": "What's running", "text": "what's running"},
                                {"label": "Who messaged me", "text": "who messaged me"},
                                {"label": "What's due", "text": "what's due"},
                                {"label": "Lock the PC", "text": "lock the screen"},
                                {"label": "Screenshot", "text": "take a screenshot"},
                                {"label": "Standby", "text": "standby"}]},
    # study (v1.26 part 4): remind_hour = the hour (0-23) on the day BEFORE a deadline when Jarvis reminds you
    "study": {"remind_hour": 18},
    # gesture (v1.27, D153): hand gesture control, OFF unless you say "turn on hand gestures". enabled = start it
    # with Jarvis; camera_index = which camera (0 = the first). Any of Kayra's GESTURE_* settings can be added here
    # in lowercase without the prefix (click_threshold, sensitivity, cursor_max_speed …), and the glide's (D154):
    # motion glide | kayra, pointer_mode absolute | relative, spring_hz, band_px … (docs/subsystems/gesture.md)
    "gesture": {"enabled": False, "camera_index": 0},
}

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


def user_name() -> str:
    """Your name for greetings: the setting user.name, else your login name with a capital letter."""
    return str(get("user.name") or getpass.getuser()).strip().capitalize()


def secret(name: str) -> str | None:
    """An API key, looked up in this order: environment, system keyring, secrets.env."""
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


def _from_keyring(name: str) -> str | None:
    """Look the key up in the system keyring (secret-tool). None if missing or no keyring."""
    try:
        result = subprocess.run(
            ["secret-tool", "lookup", "service", "jarvis", "key", name],
            capture_output=True, text=True, timeout=3, check=False,
        )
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
