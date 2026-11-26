"""What each setting is, for a settings screen that draws itself: the phone app's Advanced section (v1.32, D175).

    schema()  -> [{"key": "stt.primary", "section": "stt", "kind": "choice", "choices": ["groq", "cloud"],
                   "help": "…", "protected": False}, …]

One row per setting in config.DEFAULTS, in its order. The kind comes from the default's type unless the table
below says more (a choice list, a range, a help line). A setting only you may change at the PC (policy.protected:
safety.level, phone.*) is marked protected, so the phone shows it read-only. A new setting in config.DEFAULTS gets
a row by itself (kind from its default); tests/test_settings_schema.py checks that every row is valid.
"""

from jarvis.actions import policy
from jarvis.core import config
from jarvis.tts.phonon import VOICES

KINDS = ("bool", "int", "float", "choice", "text", "list")

# key -> what the default's type can't say: choices, a range, and a help line (plain words, shown under the control)
ROWS: dict[str, dict] = {
    "assistant.name": {"help": "What the assistant calls itself"},
    "user.name": {"help": "How Jarvis greets you (blank: your login name)"},
    "safety.level": {"choices": ["ask", "task", "free"], "help": "How often Jarvis asks first (Safety section)"},
    "voice.enabled": {"help": "Speak replies out loud (off: text only)"},
    "voice.name": {"choices": VOICES, "help": "F1-F5 female, M1-M5 male"},
    "voice.speed": {"min": 0.8, "max": 1.25, "help": "How fast Jarvis speaks"},
    "log.level": {"choices": ["debug", "info", "warning", "error"], "help": "How much goes in jarvis.log"},
    "stt.final_timeout_s": {"min": 0.3, "max": 5, "help": "Seconds to wait for the cloud's final words"},
    "stt.keep_open_s": {"min": 0, "max": 300, "help": "Seconds the cloud session stays open for the next turn"},
    "stt.second_engine": {"help": "Groq Whisper also hears every turn (needs the Groq key)"},
    "stt.second_timeout_s": {"min": 0.5, "max": 10, "help": "Longest wait for Groq when the cloud heard nothing"},
    "stt.tail_s": {"min": 0, "max": 2, "help": "Seconds the mic stays open after the key comes up"},
    "stt.trust_above": {"min": 0, "max": 1, "help": "Cloud confidence from which a turn acts without Groq"},
    "stt.primary": {"choices": ["groq", "cloud"], "help": "Whose words win: Groq (Hindi too) or the cloud"},
    "ui.port": {"min": 1024, "max": 65535, "help": "The web UI's port (takes effect after a restart)"},
    "ui.chrome_profile": {"help": "The Chrome profile the 'Open full web UI' button uses"},
    "companion.enabled": {"help": "Show the desktop character"},
    "companion.character": {"choices": ["jarvis", "owl", "panda", "penguin"], "help": "The desktop character"},
    "companion.bubble": {"help": "The character's speech bubble"},
    "companion.sleep_animation": {"help": "Breathe while faded or asleep (about 6 % CPU)"},
    "companion.idle_opacity": {"min": 0.1, "max": 1, "help": "How faded the character gets when quiet"},
    "companion.fade_after_s": {"min": 1, "max": 600, "help": "Quiet seconds before it fades"},
    "companion.sleep_after_s": {"min": 10, "max": 3600, "help": "Quiet seconds before it sleeps"},
    "companion.voice_follows": {"help": "Picking a character also picks its voice"},
    "companion.calm": {"help": "Fewer, slower animations"},
    "companion.show_in_shares": {"help": "Screen shares see the character (off: a black box there)"},
    "companion.size": {"choices": ["small", "medium", "large"], "help": "How big the character is drawn"},
    "brain.enabled": {"help": "Model brains at all (off: instant rules only)"},
    "brain.model": {"choices": ["haiku", "sonnet"], "help": "Claude's model for ordinary requests"},
    "brain.effort": {"choices": ["low", "medium", "high"], "help": "How long Claude thinks"},
    "brain.persona": {"choices": ["jarvis", "plain"], "help": "Manner: Jarvis ('sir') or plain"},
    "brain.idle_minutes": {"min": 1, "max": 240, "help": "Claude stops after this many unused minutes"},
    "brain.providers": {"help": "Who answers, in order, when one fails (claude, groq)"},
    "brain.sonnet_effort": {"choices": ["low", "medium", "high"], "help": "How long Sonnet thinks on hard requests"},
    "brain.groq_model": {"help": "The Groq backup brain's model"},
    "brain.sonnet": {"help": "Sonnet for hard requests (off: Haiku does everything)"},
    "brain.groq": {"help": "Groq answers when Claude can't (off in v1: Claude only)"},
    "agents.default": {"choices": ["", "claude", "codex"], "help": "Coding agent for new jobs (blank: Omarchy's)"},
    "agents.roots": {"help": "Folders holding your projects (a spoken project name is looked for in them)"},
    "handsfree.verify_voice": {"help": "Only your enrolled voice may act hands-free"},
    "handsfree.voice_accept": {"min": 0, "max": 1, "help": "Speaker check: from this score it is you"},
    "handsfree.voice_reject": {"min": 0, "max": 1, "help": "Speaker check: below this score it is not you"},
    "handsfree.follow_up_s": {"min": 0, "max": 30, "help": "Seconds Jarvis keeps listening after an answer"},
    "privacy.screen_to_cloud": {"choices": ["ask", "always", "never"], "help": "Pictures of your screen to Claude"},
    "privacy.screen_agent": {"choices": ["ask", "allow"], "help": "The screen agent's pictures: ask after each start"},
    "browser.profile": {"help": "The Chrome profile used when a request names none"},
    "browser.obu_path": {"help": "The open-browser-use program (blank: found by itself)"},
    "browser.heartbeat_s": {"min": 5, "max": 300, "help": "How often connected profiles are checked"},
    "memory.enabled": {"help": "Remembered facts go with each request to Claude"},
    "memory.recall": {"min": 0, "max": 20, "help": "How many remembered facts at most"},
    "routines.briefing_at": {"help": "Morning briefing time, HH:MM (blank: only when asked)"},
    "routines.wrapup_at": {"help": "Evening wrap-up time, HH:MM (blank: only when asked)"},
    "routines.briefing_mail": {"help": "The briefing reads Gmail's unread count"},
    "routines.briefing_calendar": {"help": "The briefing reads today's Calendar"},
    "routines.proactive": {"help": "Jarvis speaks up by itself (the kinds in proactive.kinds)"},
    "proactive.kinds": {"help": "greeting, welcome, break, late, failing, system, habit"},
    "proactive.break_minutes": {"min": 30, "max": 240, "help": "Minutes at the PC before a break is suggested"},
    "worktime.enabled": {"help": "The daily work limit (work = your Work Chrome profile)"},
    "worktime.limit_minutes": {"min": 15, "max": 960, "help": "Minutes of work a day; starts again at midnight"},
    "worktime.repeat_minutes": {"min": 1, "max": 60, "help": "Minutes between reminders once the time is up"},
    "worktime.profiles": {"help": "Chrome profiles that count as work"},
    "worktime.study_profiles": {"help": "Chrome profiles that count as study"},
    "worktime.study_words": {"help": "Words in a page's title that count it as study (not in Work)"},
    "worktime.exclude": {"help": "Sites that never count as work (WhatsApp)"},
    "worktime.offer_after_minutes": {"min": 0, "max": 240,
                                     "help": "Minutes past the limit when Jarvis offers to put work away (0: never)"},
    "notes.folder": {"help": "Where your notes are (blank: Documents and ~/Notes)"},
    "study.remind_hour": {"min": 0, "max": 23, "help": "Hour on the day before a deadline for the reminder"},
    "gesture.enabled": {"help": "Hand gestures with the camera"},
    "gesture.camera_index": {"min": 0, "max": 9, "help": "Which camera (0 = the first)"},
}


def _kind(default, row: dict) -> str:
    """The control a setting needs: from its choices, else its default's type."""
    if "choices" in row:
        return "choice"
    if isinstance(default, bool):  # before int: True is an int in Python
        return "bool"
    if isinstance(default, int):
        return "int"
    if isinstance(default, float):
        return "float"
    if isinstance(default, list):
        return "list"
    return "text"


def schema() -> list[dict]:
    """Every setting in config.DEFAULTS as a row a screen can draw (see the module docstring)."""
    rows = []
    for section, values in config.DEFAULTS.items():
        for name, default in values.items():
            key = f"{section}.{name}"
            row = ROWS.get(key, {})
            rows.append({"key": key, "section": section, "kind": _kind(default, row), "default": default,
                         "help": row.get("help", ""), "protected": policy.protected(key),
                         **{k: row[k] for k in ("choices", "min", "max") if k in row}})
    return rows
