"""The owner's WhatsApp community: private settings, finding it by name, and the boundary.

    settings = community.load()                          # ~/.jarvis/config/whatsapp.toml + defaults
    community.match_community("𝐂𝐨𝐫𝐞 𝐓𝐞𝐚𝐦 ✨", names)       # exact first, then font/spacing-insensitive
    community.set_community("Core Team")                 # the owner switches community (web UI)
    community.confirm(name, groups)                      # saves it, every group starting in `read`
    community.send_rule(settings, group)                 # "never" | "ask" | "auto"
    community.check_target(settings, group)              # raises Outside for anything not confirmed

Everything personal (the community name, its groups, people) lives only in whatsapp.toml (0600), never
in the repo or the logs (whatsapp.md §5): logs name a group by its number, `label()` ("group 3").
The boundary is checked here by the daemon, and again by the extension (whatsapp.md §4): a group is
inside only if its name is exactly one of the confirmed group names.
"""

import re
import unicodedata

import tomlkit

from jarvis.core import paths

MODES = ("off", "read", "draft", "auto")  # whatsapp.md §8; every new group starts in "read"
# the owner's answers (whatsapp.md §15, D103); each one can be changed in the web UI
DEFAULTS = {
    "community": "",                # the name as the owner typed or picked it ("" = not set up yet)
    "groups": [],                   # [{name, mode, announcements}] confirmed by the owner
    "context_messages": 70,         # unread + earlier messages read per group, at most this many
    "periodic": {"enabled": False, "minutes": 30},  # on request only during the beta
    "limits": {
        "max_chars": 300,           # auto replies: text only, this short
        "max_age_hours": 6,         # only to messages this recent
        "per_check": 3,             # at most this many auto sends per check …
        "per_hour": 10,             # … and per hour
        "quiet_from": "23:00",      # no auto sends (and no periodic checks) between these times
        "quiet_to": "08:00",
        "always_ask_topics": ["money", "marks", "exams", "complaints", "personal matters", "anything urgent"],
        "undo_minutes": 10,         # "undo that" / "delete my last message" works this long after a send (D106)
    },
    "always_ask_people": [],        # senders whose messages always go to the owner (added in the web UI)
    "test_chat": "",                # the owner's own chat for trying sends (usertest only; never a check or a reply)
}
HEADER = """# Jarvis WhatsApp assistant: your private settings (whatsapp.md §5). Never commit this file.
# Edited from the web UI's WhatsApp card; safe to edit by hand while Jarvis is stopped.
"""


class Outside(Exception):
    """A group that isn't one of the confirmed groups of the owner's community: never touched."""


# ---------- the settings file ----------

def settings_file():
    """~/.jarvis/config/whatsapp.toml (JARVIS_HOME moves it)."""
    return paths.folder("config") / "whatsapp.toml"


def load() -> dict:
    """The settings: the file over the defaults. A group with an unknown mode is treated as `read`."""
    settings = {key: (dict(value) if isinstance(value, dict) else value) for key, value in DEFAULTS.items()}
    settings["groups"] = []
    file = settings_file()
    if file.exists():
        saved = tomlkit.parse(file.read_text(encoding="utf-8")).unwrap()
        for key, value in saved.items():
            if key not in DEFAULTS:
                continue
            if isinstance(DEFAULTS[key], dict) and isinstance(value, dict):
                settings[key] = {**DEFAULTS[key], **value}
            else:
                settings[key] = value
    settings["groups"] = [{"name": str(g.get("name", "")), "mode": g.get("mode") if g.get("mode") in MODES else "read",
                           "announcements": bool(g.get("announcements", False))}
                          for g in settings["groups"] if isinstance(g, dict) and g.get("name")]
    return settings


def save(settings: dict) -> None:
    """Write the settings (0600, atomic). Only the keys Jarvis knows are kept."""
    doc = tomlkit.parse(HEADER)
    # TOML order: plain values first, then the tables, then the list of groups ([[groups]]) last
    for name in sorted(DEFAULTS, key=lambda k: (k == "groups", isinstance(DEFAULTS[k], dict))):
        value = settings.get(name, DEFAULTS[name])
        if name == "groups" and value:
            table = tomlkit.aot()
            for group in value:
                table.append(tomlkit.item({"name": group["name"], "mode": group["mode"],
                                           "announcements": bool(group.get("announcements", False))}))
            doc[name] = table
        else:
            doc[name] = value
    paths.write_text_atomic(settings_file(), tomlkit.dumps(doc))


# ---------- finding the community by name ----------

# emoji and symbols, variation selectors, zero-width and other invisible characters (whatsapp.md §4 step 2b)
_INVISIBLE = re.compile("[​-‏⁠-⁯︀-️﻿]")


def fold(name: str) -> str:
    """A name with its fancy font, case, emoji and invisible characters taken away: "𝐂𝐨𝐫𝐞 𝐓𝐞𝐚𝐦 ✨" -> "core team"."""
    text = _INVISIBLE.sub("", unicodedata.normalize("NFKC", name)).lower()
    # So = emoji and other symbols; Cf/Cc = format and control characters
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("So", "Sk", "Cf", "Cc"))
    return " ".join(text.split())


def key(name: str) -> str:
    """What two names are compared by when the exact text differs: fold() with only its letters and digits
    kept, so spacing and punctuation styles don't matter ("Council|2026–27" = "Council | 2026-27")."""
    return "".join(ch for ch in fold(name) if ch.isalnum())


def match_community(typed: str, names: list[str]) -> list[str]:
    """The community names that match what the owner typed: an exact match wins; otherwise every name with
    the same key(). The caller needs exactly one, and asks the owner otherwise."""
    exact = [name for name in names if name == typed]
    if exact:
        return exact
    wanted = key(typed)
    return [name for name in names if wanted and key(name) == wanted]


def set_community(name: str) -> dict:
    """The owner typed a community name (web UI). The same community (same key) keeps its groups; another
    one starts with no groups, so nothing is inside until its groups are listed and confirmed."""
    name = " ".join(str(name).split())
    if not key(name):
        raise ValueError("type the community's name (letters or numbers)")
    settings = load()
    if key(settings["community"]) != key(name):
        settings["groups"] = []  # a different community: the old groups are outside now
    settings["community"] = name
    save(settings)
    return settings


def confirm(name: str, groups: list[dict]) -> dict:
    """Save the community the owner confirmed and its groups ([{name, announcements}]). A group that was
    already set up keeps its mode; a new one starts in `read`; one that is gone is dropped."""
    settings = load()
    before = {g["name"]: g["mode"] for g in settings["groups"]} if settings["community"] == name else {}
    settings["community"] = name
    settings["groups"] = [{"name": g["name"], "mode": before.get(g["name"], "read"),
                           "announcements": bool(g.get("announcements", False))} for g in groups]
    save(settings)
    return settings


# ---------- the boundary ----------

def find_group(settings: dict, name: str) -> dict:
    """The confirmed group with exactly this name. Raises Outside for anything else (no folding here: a
    look-alike name is a different group)."""
    for group in settings["groups"]:
        if group["name"] == name:
            return group
    raise Outside("that chat isn't one of your community's groups")


def find_groups(settings: dict, spoken: str) -> list[str]:
    """Confirmed groups (not off) whose name contains the spoken words ("creative core" -> "Creative Core Team •
    2026-27"). An exact match wins. Used to pick a group by voice; the boundary itself is check_target()."""
    wanted = key(spoken)
    names = [g["name"] for g in settings["groups"] if g["mode"] != "off"]
    exact = [n for n in names if key(n) == wanted]
    return exact or [n for n in names if wanted and wanted in key(n)]


def check_test(settings: dict, name: str) -> None:
    """For the usertest's test commands only: the name must be exactly the owner's test chat. Raises Outside."""
    if not settings["test_chat"] or name != settings["test_chat"]:
        raise Outside("that isn't your test chat (set it with usertests/whatsapp.py --test-chat)")


def check_target(settings: dict, name: str) -> dict:
    """Before ANY read or send: the group must be confirmed and not switched off. Returns the group."""
    group = find_group(settings, name)
    if group["mode"] == "off":
        raise Outside(f"{label(settings, name)} is switched off")
    return group


def send_rule(settings: dict, name: str) -> str:
    """May Jarvis send in this group? "never" (off), "ask" (read / draft, and the announcements group in
    every mode: the owner's yes after a read-back) or "auto" (auto mode, within the limits)."""
    group = find_group(settings, name)
    if group["mode"] == "off":
        return "never"
    if group["mode"] == "auto" and not group["announcements"]:
        return "auto"
    return "ask"


def set_mode(name: str, mode: str) -> dict:
    """Change one group's mode (the owner only: web UI or a spoken command). Returns the saved settings."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    settings = load()
    find_group(settings, name)["mode"] = mode
    save(settings)
    return settings


# what the web UI may change, and the allowed range of each number (whatsapp.md §15 #4: each one a setting)
LIMIT_RANGES = {"max_chars": (20, 1000), "max_age_hours": (1, 48), "per_check": (1, 10), "per_hour": (1, 50),
                "undo_minutes": (1, 60)}
_CLOCK = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def set_limits(changes: dict) -> dict:
    """Change the owner's limits from the web UI (only the keys given). Every value is checked first; nothing is
    saved if one is wrong (ValueError says which). Returns the saved settings."""
    settings = load()
    limits = dict(settings["limits"])
    for name, value in changes.items():
        if name in LIMIT_RANGES:
            low, high = LIMIT_RANGES[name]
            if isinstance(value, bool) or not isinstance(value, int | float) or not low <= value <= high:
                raise ValueError(f"{name} must be a number from {low} to {high}")
            limits[name] = int(value)
        elif name in ("quiet_from", "quiet_to"):
            if not isinstance(value, str) or not _CLOCK.match(value):
                raise ValueError(f"{name} must be a time like 23:00")
            limits[name] = value
        elif name == "always_ask_topics":
            limits[name] = _names(value, "topics", 20)
        elif name == "always_ask_people":
            settings[name] = _names(value, "people", 50)
        elif name == "context_messages":
            if isinstance(value, bool) or not isinstance(value, int) or not 50 <= value <= 100:
                raise ValueError("context_messages must be a number from 50 to 100")
            settings[name] = value
        else:
            raise ValueError(f"unknown limit {name!r}")
    settings["limits"] = limits
    save(settings)
    return settings


def _names(value, what: str, most: int) -> list[str]:
    """A list of short names (topics, people): trimmed, no empty or repeated ones, at most `most`."""
    if not isinstance(value, list) or len(value) > most:
        raise ValueError(f"{what} must be a list of at most {most}")
    found: list[str] = []
    for item in value:
        name = " ".join(str(item).split())
        if not name or len(name) > 40:
            raise ValueError(f"each of the {what} must be 1 to 40 characters")
        if name.lower() not in (f.lower() for f in found):
            found.append(name)
    return found


PERIODIC_MINUTES = (15, 30, 60)  # the choices in Settings (D103 #9: 30 suggested)


def set_periodic(enabled: bool, minutes: int) -> dict:
    """The owner's switch for checks by themselves (web UI): on/off and every 15, 30 or 60 minutes."""
    if minutes not in PERIODIC_MINUTES:
        raise ValueError(f"minutes must be one of {', '.join(map(str, PERIODIC_MINUTES))}")
    settings = load()
    settings["periodic"] = {"enabled": bool(enabled), "minutes": int(minutes)}
    save(settings)
    return settings


def all_to_draft() -> dict:
    """The kill switch ("stop WhatsApp", whatsapp.md §8): every auto group goes back to draft."""
    settings = load()
    for group in settings["groups"]:
        if group["mode"] == "auto":
            group["mode"] = "draft"
    save(settings)
    return settings


def spoken_name(name: str) -> str:
    """A group's name as Jarvis says it: plain letters (no fancy font), without a " • 2026-27" ending."""
    plain = unicodedata.normalize("NFKC", name)
    plain = re.sub(r"[\s•·|\-–—]*(\d{4}\s*[-–—]\s*\d{2,4})\s*$", "", plain)  # the session year at the end
    return " ".join(plain.split()).strip(" •·|-–—") or plain


def label(settings: dict, name: str) -> str:
    """How logs name a group without its name: "group 3" (its place in the list), or "a chat outside"."""
    for number, group in enumerate(settings["groups"], 1):
        if group["name"] == name:
            return f"group {number}"
    return "a chat outside the community"


def in_quiet_hours(settings: dict, hour: int, minute: int) -> bool:
    """Is this time inside the quiet hours? They may wrap past midnight (23:00-08:00)."""
    def minutes(text: str) -> int:
        """'23:00' -> 1380."""
        h, m = text.split(":")
        return int(h) * 60 + int(m)

    limits = settings["limits"]
    start, end, now = minutes(limits["quiet_from"]), minutes(limits["quiet_to"]), hour * 60 + minute
    return start <= now < end if start <= end else now >= start or now < end
