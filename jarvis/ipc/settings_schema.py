"""What each setting is, for a settings screen that draws itself: the phone app's Advanced section (v1.32, D175).

    schema()  -> [{"key": "stt.primary", "section": "stt", "kind": "choice", "choices": ["groq", "cloud"],
                   "help": "…", "protected": False}, …]

One row per setting in config.DEFAULTS, in its order. The kind comes from the default's type unless the table
below says more (a choice list, a range, a help line). A setting only you may change at the PC (policy.protected:
safety.level, phone.*) is marked protected, so the phone shows it read-only. A new setting in config.DEFAULTS gets
a row by itself (kind from its default); tests/test_settings_schema.py checks that every row is valid.
"""

from jarvis.actions import policy
from jarvis.core import config, platform
from jarvis.tts.engine import ENGINES, VOICES

KINDS = ("bool", "int", "float", "choice", "text", "list")

# key -> what the default's type can't say: choices, a range, and a help line (plain words, shown under the control)
ROWS: dict[str, dict] = {
    "assistant.name": {"help": "The assistant's name: what it calls itself and answers to (\"hi Friday\"; Jarvis "
                       "always works too); blank: Jarvis"},
    "user.name": {"help": "How Jarvis greets you (blank: your login name)"},
    "user.gender": {"choices": list(config.GENDERS),
                    "help": "Jarvis calls you sir (male) or ma'am (female); blank: sir"},
    "safety.level": {"choices": ["ask", "task", "free"], "help": "How often Jarvis asks first (Safety section)"},
    "voice.enabled": {"help": "Speak replies out loud (off: text only)"},
    "voice.name": {"choices": VOICES, "help": "F1-F5 female, M1-M5 male"},
    "voice.speed": {"min": 0.8, "max": 1.4, "help": "How fast Jarvis speaks"},
    "voice.steps": {"min": 1, "max": 16, "help": "Voice quality: 2 fast, 4 balanced, 8 best (slower; Supertonic only)"},
    "updates.check": {"help": "Look for a new Jarvis version now and then, and ask before installing it"},
    "updates.branch": {"help": "The branch an install follows (main); updates come only from published releases"},
    "voice.engine": {"choices": ["auto", *ENGINES], "help": "Voice model: chosen by python setup.py for this computer "
                     "(change with python setup.py --voice supertonic|phonon, then restart)"},
    "log.level": {"choices": ["debug", "info", "warning", "error"], "help": "How much goes in jarvis.log"},
    "stt.final_timeout_s": {"min": 0.3, "max": 5, "help": "Seconds to wait for the cloud's final words"},
    "stt.keep_open_s": {"min": 0, "max": 300, "help": "Seconds the cloud session stays open for the next turn"},
    "stt.second_engine": {"help": "Groq Whisper also hears every turn (needs the Groq key)"},
    "stt.second_timeout_s": {"min": 0.5, "max": 10, "help": "Longest wait for Groq when the cloud heard nothing"},
    "stt.tail_s": {"min": 0, "max": 2, "help": "Seconds the mic stays open after the key comes up"},
    "stt.trust_above": {"min": 0, "max": 1, "help": "Cloud confidence from which a turn acts without Groq"},
    "stt.primary": {"choices": ["groq", "cloud"], "help": "Whose words win: Groq (Hindi too) or the cloud"},
    "ui.port": {"min": 1024, "max": 65535, "help": "The web UI's port (takes effect after a restart)"},
    "ui.reader": {"choices": ["quickshell", "web"], "help": "The answer reader: Quickshell card (trial) or web window"},
    "ui.reader_voice_send": {"help": "A question spoken into the reader is sent when you stop (off: Enter sends it)"},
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
    "brain.question_model": {"choices": ["haiku", "sonnet"], "help": "Who answers questions (assignments, quizzes, "
                             "concepts, the question on your screen)"},
    "brain.question_effort": {"choices": ["low", "medium", "high"], "help": "How long it thinks on a question"},
    "brain.groq_model": {"help": "The Groq backup brain's model"},
    "brain.sonnet": {"help": "Sonnet for the screen agent's second look and research reports (off: Haiku)"},
    "brain.groq": {"help": "Groq answers when Claude can't (off in v1: Claude only)"},
    "agents.default": {"choices": ["claude", "codex", "agy", ""], "help": "Coding agent for new jobs (agy = "
                       "Antigravity; blank: Omarchy's default)"},
    "agents.roots": {"help": "Folders holding your projects (a spoken project name is looked for in them)"},
    "agents.home": {"help": "Where a coding job with no project works (blank: your home folder)"},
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
    "routines.briefing_at": {"help": "Morning briefing time, HH:MM, or \"first\" for your first time at the PC"},
    "routines.wrapup_at": {"help": "Evening wrap-up time, HH:MM, or \"off\" for only when you ask"},
    "routines.mail_profiles": {"help": "The briefing reads the important unread Gmail of these Chrome profiles "
                               "(empty: no mail)"},
    "routines.briefing_calendar": {"help": "The briefing says today's events from your calendars"},
    "calendar.profiles": {"help": "The Chrome profile of each calendar, in order (its secret iCal address is set in "
                          "Settings, Day, on the PC)"},
    "calendar.lead_minutes": {"min": 1, "max": 60, "help": "Minutes before an event that Jarvis reminds you"},
    "calendar.at_start": {"help": "Remind once more when a meeting starts, if you haven't joined it"},
    "calendar.muted": {"help": "Events never reminded about (words of their names)"},
    "calendar.join_muted": {"help": "Turn the mic and camera off before joining a meeting"},
    "routines.proactive": {"help": "Jarvis speaks up by itself (the kinds in proactive.kinds)"},
    "proactive.kinds": {"help": "greeting, welcome, break, late, failing, system, habit; v1.36: messages, agents, "
                        "jobs, health, security, deadline, calendar, sleep, care, review, leaving, routine, presence, "
                        "screen, study"},
    "proactive.break_minutes": {"min": 30, "max": 240, "help": "Minutes at the PC before a break is suggested"},
    "proactive.focus_minutes": {"min": 5, "max": 240, "help": "How long \"focus mode\" lasts when you don't say"},
    "proactive.important_people": {"help": "Messages from these people (as their notifications name them) are said "
                                   "at once, even in a call's summary first"},
    "proactive.urgent_words": {"help": "A message with one of these words is said at once, from anyone"},
    "proactive.agent_wait_minutes": {"min": 1, "max": 60, "help": "A coding agent waiting for your answer this long "
                                     "is said (and sent to the phone when you're away)"},
    "proactive.agent_stuck_minutes": {"min": 5, "max": 120, "help": "A coding agent working with nothing new this long "
                                      "is said to look stuck"},
    "proactive.download_mb": {"min": 1, "max": 100000, "help": "A finished download this many megabytes or bigger "
                              "is said"},
    "proactive.sleep_hours": {"min": 3, "max": 12, "help": "The weekly sleep estimate (Monday morning) is said "
                              "only when your nights average under this many hours"},
    "proactive.meal_hours": {"help": "Your lunch and dinner times, HH:MM (empty: learned from when you step away); "
                             "Jarvis mentions a missed meal half an hour after"},
    "proactive.eyes_minutes": {"min": 0, "max": 120, "help": "A 20-second eye break every this many minutes at the PC "
                               "(0 = off)"},
    "proactive.hold_max_hours": {"min": 1, "max": 12, "help": "What was held during a call or while you were away "
                                 "is still said afterwards up to this many hours"},
    "worktime.enabled": {"help": "The daily work limit (work = your Work Chrome profile)"},
    "worktime.limit_minutes": {"min": 15, "max": 960, "help": "Minutes of work a day; starts again at midnight"},
    "worktime.repeat_minutes": {"min": 1, "max": 60, "help": "Minutes between reminders once the time is up"},
    "worktime.profiles": {"help": "Chrome profiles that count as work"},
    "worktime.study_profiles": {"help": "Chrome profiles that count as study"},
    "worktime.study_words": {"help": "Words in a page's title, or a playing video's title or channel, that count "
                                     "it as study (not in Work)"},
    "worktime.study_sites": {"help": "Sites that count as study whatever the page (not in Work); \"this is for "
                                     "study\" adds the site in front"},
    "worktime.study_judge": {"help": "Claude judges any other window's app and title as study or not, once per "
                                     "title (the title is sent to Claude; off = only the rules above)"},
    "worktime.exclude": {"help": "Sites that never count as work (WhatsApp)"},
    "worktime.study_goal_minutes": {"min": 0, "max": 960, "help": "Minutes of study you want each day; Jarvis pushes "
                                    "you when you fall behind (0 = no goal)"},
    "worktime.study_by": {"help": "The time today's study goal should be done by, HH:MM"},
    "worktime.study_push_minutes": {"min": 10, "max": 120, "help": "Minutes between study pushes while you are "
                                    "behind"},
    "worktime.offer_after_minutes": {"min": 0, "max": 240,
                                     "help": "Minutes past the limit when Jarvis offers to put work away (0: never)"},
    "notes.folder": {"help": "Where your notes are (Documents: Documents and ~/Notes, code projects left out)"},
    "study.remind_hour": {"min": 0, "max": 23, "help": "Hour on the day before a deadline for the reminder"},
    "whatsapp.open_at_start": {"help": "Open WhatsApp out of sight when Jarvis starts (on a far, empty workspace), "
                                         "and again if you close it; only while Watch my groups is on"},
    "whatsapp.start_workspace_from": {"min": 2, "max": 10, "help": "The first workspace WhatsApp may open on at "
                                      "start (it takes the first empty one from here)"},
    "study_mode.minutes": {"min": 5, "max": 480, "help": "How long \"study mode\" lasts when you don't say"},
    "study_mode.warn_after_minutes": {"min": 1, "max": 30, "help": "Minutes on something that isn't study before "
                                      "the first warning"},
    "study_mode.warn_every_minutes": {"min": 1, "max": 30, "help": "Minutes between the warnings after that"},
    "study_mode.close_after_minutes": {"min": 5, "max": 60, "help": "Minutes off study before Jarvis puts the "
                                       "distraction away (a tab saved, a window hidden until the end)"},
    "study_mode.break_minutes": {"min": 1, "max": 60, "help": "How long \"give me a break\" lasts in study mode"},
    "study_mode.allowed_apps": {"help": "Apps that count as study in study mode (besides your Study profiles, "
                                "lectures and documents)"},
    "desktop.backend": {"choices": ["auto", "hyprland", "gnome", "macos", "none"],
                        "help": "Which window system Jarvis works with (auto finds it)"},
    "gesture.enabled": {"help": "Hand gestures with the camera"},
    "gesture.camera_index": {"min": 0, "max": 9, "help": "Which camera (0 = the first)"},
    "keys.talk": {"help": "Talk (press again to send)"},
    "keys.stop": {"help": "Stop everything now"},
    "keys.yes": {"help": "Yes to the open question"},
    "keys.web_ui": {"help": "Open the web UI"},
    "keys.reader": {"help": "Open the answer reader (press again to close it)"},
}


# A Mac's own words for the rows whose help names Linux's desktop (v1.45); None leaves the row out there, because a
# Mac has nothing it could change (no workspaces to choose from)
MAC_HELP = {
    "whatsapp.open_at_start": "Open WhatsApp minimised when Jarvis starts, and again if you close it; only while "
                              "Watch my groups is on",
    "whatsapp.start_workspace_from": None,
    "agents.default": "Coding agent for new jobs (agy = Antigravity; blank: Claude Code)",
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
    """Every setting in config.DEFAULTS as a row a screen can draw (see the module docstring), worded for this
    computer: on a Mac, MAC_HELP's words, and its None rows left out."""
    mac = platform.system() == "macos"
    rows = []
    for section, values in config.DEFAULTS.items():
        for name, default in values.items():
            key = f"{section}.{name}"
            row = ROWS.get(key, {})
            help_text = row.get("help", "")
            if mac and key in MAC_HELP:
                if MAC_HELP[key] is None:
                    continue
                help_text = MAC_HELP[key]
            rows.append({"key": key, "section": section, "kind": _kind(default, row), "default": default,
                         "help": help_text, "protected": policy.protected(key),
                         **{k: row[k] for k in ("choices", "min", "max") if k in row}})
    return rows
