"""The owner's WhatsApp community: private settings, finding it by name, and the boundary.

    settings = community.load()                          # ~/.jarvis/config/whatsapp.toml + defaults
    community.match_community("𝐂𝐨𝐫𝐞 𝐓𝐞𝐚𝐦 ✨", names)       # exact first, then font/spacing-insensitive
    community.add_community("Core Team")                 # the owner adds a community (web UI); several are allowed
    community.confirm(name, groups)                      # saves one community's groups, each starting in `read`
    community.add_groups([{"name": "Design Team"}])      # standalone groups, in no community (D312)
    community.send_rule(settings, group)                 # "never" | "ask" | "auto"
    community.check_target(settings, group)              # raises Outside for anything not confirmed
    community.find_groups(settings, "press relations and alumni group")   # picking a group by voice

Everything personal (the community name, its groups, people) lives only in whatsapp.toml (0600), never
in the repo or the logs (whatsapp.md §5): logs name a group by its number, `label()` ("group 3").
The boundary is checked here by the daemon, and again by the extension (whatsapp.md §4): a group is
inside only if its name is exactly one of the confirmed group names.
"""

import difflib
import re
import unicodedata

import tomlkit

from jarvis.core import paths

MODES = ("off", "read", "draft", "auto")  # whatsapp.md §8; every new group starts in "read"
# D314: what the owner can say about one person: always asks me (no draft) | draft is fine, never sent by itself |
# leave out of digests. Listed strictest first: when several names match a sender, the first one here wins.
PEOPLE_RULES = ("ask", "draft", "skip")
# D336: how much Jarvis takes part in a group (the sorter decides within it): quiet = only what is for the owner,
# normal = also what is for the whole group, active = also general chat, like a member. Replaces Join in (D319)
INVOLVEMENT = ("quiet", "normal", "active")
# the owner's answers (whatsapp.md §15, D103); each one can be changed in the web UI
DEFAULTS = {
    "communities": [],              # the names as the owner typed or picked them (D312: several are allowed)
    # [{name, mode, announcements, community, archived}] confirmed by the owner; community "" = a standalone group;
    # archived (D315): the group sits in WhatsApp's Archived folder (found there, kept there; community groups only)
    "groups": [],
    "context_messages": 70,         # unread + earlier messages read per group, at most this many
    "day_start_hour": 6,            # F9 (D125): a check before this hour also reads yesterday's messages
    "summary_hours": 6,             # F385 (D304): saved summaries per group are kept this many hours (D125: 3)
    # "watch my groups": check by itself every `minutes` and reply in auto groups (the owner's switch, D114)
    "periodic": {"enabled": False, "minutes": 5},
    # D131: auto groups are watched as messages arrive; a group is checked once it has been quiet settle_s
    "realtime": {"enabled": True, "settle_s": 20},  # D336: was 60; a reply within about a minute
    "limits": {
        "max_chars": 300,           # auto replies: text only, this short
        "max_age_hours": 6,         # only to messages this recent
        "per_hour": 120,            # auto sends per hour (D330); a sixth of it in any ten minutes (D333)
        "quiet_from": "23:00",      # no auto sends (and no periodic checks) between these times
        "quiet_to": "08:00",
        "always_ask_topics": ["money", "marks", "exams", "complaints", "personal matters", "anything urgent"],
        "undo_minutes": 10,         # "undo that" / "delete my last message" works this long after a send (D106)
    },
    "people": [],                   # D314: [{name, rule}], a rule per person (was always_ask_people)
    "read_media": False,            # D313: voice notes (Groq), pictures, PDFs (Claude) are read; off: none
    "test_chat": "",                # the owner's own chat for trying sends (usertest only; never a check or a reply)
}
HEADER = """# Jarvis WhatsApp assistant: your private settings (whatsapp.md §5). Never commit this file.
# Edited from the web UI's WhatsApp card; safe to edit by hand while Jarvis is stopped.
"""


class Outside(Exception):
    """A group that isn't one of the owner's confirmed groups: never touched."""


# ---------- the settings file ----------

def settings_file():
    """~/.jarvis/config/whatsapp.toml (JARVIS_HOME moves it)."""
    return paths.folder("config") / "whatsapp.toml"


def load() -> dict:
    """The settings: the file over the defaults. A group with an unknown mode is treated as `read`. An old file
    with one `community = "X"` loads as communities ["X"], every group in it (D312)."""
    settings = {key: (dict(value) if isinstance(value, dict) else value) for key, value in DEFAULTS.items()}
    settings["groups"], settings["communities"] = [], []
    old, saved_old = "", []
    file = settings_file()
    if file.exists():
        saved = tomlkit.parse(file.read_text(encoding="utf-8")).unwrap()
        old = str(saved.get("community") or "")  # the single-community form (before D312)
        saved_old = saved.get("always_ask_people") or []  # the list before D314
        for key, value in saved.items():
            if key not in DEFAULTS:
                continue
            if isinstance(DEFAULTS[key], dict) and isinstance(value, dict):
                settings[key] = {**DEFAULTS[key], **value}
                if key == "limits":
                    settings[key].pop("per_check", None)  # D333: no longer a limit (an older file still has it)
            else:
                settings[key] = value
    if old and old not in settings["communities"]:
        settings["communities"] = [old, *settings["communities"]]
    settings["communities"] = [str(c) for c in settings["communities"] if c]
    settings["groups"] = [{"name": str(g.get("name", "")), "mode": g.get("mode") if g.get("mode") in MODES else "read",
                           "announcements": bool(g.get("announcements", False)),
                           "community": str(g.get("community", old)),  # an old group belongs to the old community
                           "archived": bool(g.get("archived", False)),
                           "involve": involvement_of(g)}  # D336 (an old file's Join in: on = active, off = normal)
                          for g in settings["groups"] if isinstance(g, dict) and g.get("name")]
    # D314: the old `always_ask_people = [names]` becomes rule "ask" (and is never written again)
    settings["people"] = _people_of(settings["people"], saved_old if file.exists() else [])
    return settings


def involvement(settings: dict, name: str) -> str:
    """How much Jarvis takes part in this group (D336): quiet, normal or active; quiet for the announcements group
    and for a name that isn't a confirmed group."""
    group = next((g for g in settings["groups"] if g["name"] == name), None)
    return "quiet" if not group or group["announcements"] else group["involve"]


def involvement_of(group: dict) -> str:
    """A saved group's involvement (D336): its own if known, else from the Join in switch it replaces (D319)."""
    found = group.get("involve")
    return found if found in INVOLVEMENT else ("active" if group.get("join") else "normal")


def _people_of(people, old_names) -> list[dict]:
    """The saved `people` as clean [{name, rule}] (a broken entry or an unknown rule is dropped), then the old
    always-ask names that aren't listed yet, as rule "ask"."""
    found: list[dict] = []
    for entry in people if isinstance(people, list) else []:
        name = " ".join(str(entry.get("name", "")).split()) if isinstance(entry, dict) else ""
        if name and entry.get("rule") in PEOPLE_RULES and name.lower() not in (p["name"].lower() for p in found):
            found.append({"name": name, "rule": entry["rule"]})
    for item in old_names if isinstance(old_names, list) else []:
        name = " ".join(str(item).split())
        if name and name.lower() not in (p["name"].lower() for p in found):
            found.append({"name": name, "rule": "ask"})
    return found


def person_rule(settings: dict, sender: str) -> str:
    """The owner's rule for this sender ("ask", "draft" or "skip"), or "" for none. A listed name matches when it is
    contained in the sender, case ignored; with several matches the strictest rule wins."""
    sender = str(sender).lower()
    rules = {p["rule"] for p in settings.get("people", []) if p["name"].strip() and p["name"].lower() in sender}
    return next((rule for rule in PEOPLE_RULES if rule in rules), "")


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
                                           "announcements": bool(group.get("announcements", False)),
                                           "community": group.get("community", ""),
                                           "archived": bool(group.get("archived", False)),
                                           "involve": involvement_of(group)}))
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


def _clean(name: str) -> str:
    """A community name with its spaces tidied. ValueError when it has no letters or digits."""
    name = " ".join(str(name).split())
    if not key(name):
        raise ValueError("type the community's name (letters or numbers)")
    return name


def add_community(name: str) -> dict:
    """The owner typed a community name (web UI). It is added with no groups: nothing in it is inside until its
    groups are listed and confirmed. The same community (same key) typed again changes nothing."""
    name = _clean(name)
    settings = load()
    if not any(key(c) == key(name) for c in settings["communities"]):
        settings["communities"].append(name)
        save(settings)
    return settings


def remove_community(name: str) -> dict:
    """Take a community out, and its groups with it: they are outside the boundary at once."""
    settings = load()
    settings["communities"] = [c for c in settings["communities"] if c != name]
    settings["groups"] = [g for g in settings["groups"] if g["community"] != name]
    save(settings)
    return settings


def _refuse_duplicates(settings: dict, names: list[str], owner: str) -> None:
    """The extension finds a chat by its exact name, so a name may be confirmed only once in all (D312):
    ValueError when one of `names` is already confirmed under another community or as a standalone group."""
    for group in settings["groups"]:
        if group["community"] != owner and group["name"] in names:
            where = group["community"] or "your standalone groups"
            raise ValueError(f"{group['name']} is already one of your chats in {where}")


def confirm(name: str, groups: list[dict]) -> dict:
    """Save one community's groups ([{name, announcements}]); the community is added if it is new. A group that
    was already set up keeps its mode; a new one starts in `read`; one that is gone is dropped. Other
    communities' groups and the standalone groups are untouched."""
    name = _clean(name)  # "" would make every group standalone without a community: refused
    settings = load()
    names = [g["name"] for g in groups]
    _refuse_duplicates(settings, names, name)
    before = {g["name"]: g for g in settings["groups"] if g["community"] == name}
    if name not in settings["communities"]:
        settings["communities"].append(name)
    others = [g for g in settings["groups"] if g["community"] != name]
    settings["groups"] = others + [{"name": g["name"], "mode": before.get(g["name"], {}).get("mode", "read"),
                                    "announcements": bool(g.get("announcements", False)), "community": name,
                                    # D315: what the scan the chooser shows saw; a group not known to be in Archived is
                                    # not (a stale flag would make Jarvis archive a group the owner took out)
                                    "archived": bool(g.get("archived", False)),
                                    "involve": involvement_of(before.get(g["name"], {}))}
                                   for g in groups]
    save(settings)
    return settings


def add_groups(groups: list[dict]) -> dict:
    """Add standalone groups (in no community), each starting in `read`. A name already confirmed anywhere is
    refused; one already standalone is kept as it is."""
    settings = load()
    names = [g["name"] for g in groups]
    _refuse_duplicates(settings, names, "")
    have = {g["name"] for g in settings["groups"]}
    for group in groups:
        if group["name"] not in have:
            settings["groups"].append({"name": group["name"], "mode": "read",
                                       "announcements": bool(group.get("announcements", False)), "community": "",
                                       "archived": False, "involve": "normal"})  # never looked for in Archived
    save(settings)
    return settings


def set_archived(places: dict[str, bool]) -> bool:
    """D315: note where confirmed community groups were seen in the last full check ({name: in Archived or not}).
    A group in no community never counts as archived (checks don't look there). Saves only when something changed;
    returns whether it did (the extension is told then)."""
    settings = load()
    changed = False
    for group in settings["groups"]:
        now = bool(places.get(group["name"], group["archived"])) and bool(group["community"])
        if group["name"] in places and now != group["archived"]:
            group["archived"], changed = now, True
    if changed:
        save(settings)
    return changed


def only_community_archived(settings: dict, counts: list[dict]) -> list[dict]:
    """The one Rule-1 filter for unread results (D315): a result marked archived is kept only when its group is a
    confirmed community group that is on; nothing in no community is ever read from Archived, whatever the extension
    said. Used by the channel for every `unread` answer, so every caller gets it."""
    inside = {g["name"] for g in settings["groups"] if g["community"] and g["mode"] != "off"}
    return [c for c in counts if not c.get("archived") or c.get("group") in inside]


def remove_group(name: str) -> dict:
    """Take one confirmed group out of the boundary (its community stays)."""
    settings = load()
    settings["groups"] = [g for g in settings["groups"] if g["name"] != name]
    save(settings)
    return settings


# ---------- the boundary ----------

def find_group(settings: dict, name: str) -> dict:
    """The confirmed group with exactly this name. Raises Outside for anything else (no folding here: a
    look-alike name is a different group)."""
    for group in settings["groups"]:
        if group["name"] == name:
            return group
    raise Outside("that chat isn't one of your chats")


# ---------- picking a group by voice ----------

# words said around a group's name that are never part of telling groups apart ("open the X group")
NAME_FILLER = {"and", "the", "a", "of", "group", "groups", "chat", "whatsapp", "open", "in", "on", "my", "our"}
NEAR_MISS = 0.75  # difflib ratio for a misheard word ("code" ~ "core" = 0.75; "dream" ~ "core" = 0.44)


def name_words(name: str) -> list[str]:
    """The words that tell a group apart: folded (no fancy font), "&" and punctuation as spaces, filler and
    pure numbers (the "2026-27" ending) dropped, a plural "s" taken off ("Relations" -> "relation")."""
    found = []
    for word in re.split(r"[^\w]+|_", fold(name)):
        if not word or word in NAME_FILLER or word.isdigit():
            continue
        found.append(word[:-1] if len(word) > 3 and word.endswith("s") else word)
    return found


def _fits(said: str, words: list[str], near: bool) -> bool:
    """Does one spoken word fit one of a group's words: the same, the start of it ("tech" -> "technical"), or,
    with `near`, a close spelling (a misheard word)."""
    if said in words or (len(said) >= 3 and any(w.startswith(said) for w in words)):
        return True
    return near and any(difflib.SequenceMatcher(None, said, w).ratio() >= NEAR_MISS for w in words)


def _unjoin(said: list[str], words: list[str]) -> list[str]:
    """A spoken word that stands for several of the name's words becomes those words, so it is matched like the name
    is written: two words run together (F111, 11-21 20:33: "teamhead" = "team" + "head"), or initials (F132, 11-23
    01:22: "PR Team" found nothing; "pr" = "public" + "relation"). Initials are 2-4 letters, the first letters of
    that many words in a row, and only for a word that isn't one of the name's own words."""
    out = []
    for word in said:
        pair = next(((a, b) for a, b in zip(words, words[1:], strict=False) if word == a + b), None)
        if pair:
            out += list(pair)
            continue
        run = []
        if 2 <= len(word) <= 4 and word.isalpha() and word not in words:
            run = next((words[i:i + len(word)] for i in range(len(words) - len(word) + 1)
                        if "".join(w[0] for w in words[i:i + len(word)]) == word), [])
        out += run or [word]
    return out


def find_groups(settings: dict, spoken: str, include_off: bool = False) -> list[str]:
    """Confirmed groups (not off, unless include_off) that the spoken words name. Used to pick a group by voice;
    the boundary itself is check_target(). In order, the first that finds anything wins:
      1. exact (same key: font, spacing and punctuation don't matter)
      2. every spoken word is in the name, any order, filler ignored ("press relations and alumni group"
         -> "Press Relations & Alumni Core Team • 2026-27"); or the old way, the key inside the name's key;
         a word run together from two of the name's words counts as both ("teamheads" -> "Team Heads", F111)
      3. the same, but a misheard word may stand for a close one ("alumni code team" -> "… Core Team")
      4. one spoken word fits nothing, but at least two others do, and only ONE group is like that (F1: "all
         personal coordinators" -> "All Zonal Coordinators"; the speech engine swapped a whole word)
    The caller takes exactly one match and asks "which one?" for several: never a guess between two."""
    wanted = key(spoken)
    names = [g["name"] for g in settings["groups"] if include_off or g["mode"] != "off"]
    if not wanted:
        return []
    exact = [n for n in names if key(n) == wanted]
    if exact:
        return exact
    said = name_words(spoken)
    heard = {n: _unjoin(said, name_words(n)) for n in names}  # F111: joined words split the way each name has them
    for near in (False, True):
        found = [n for n in names if (not near and wanted in key(n))
                 or (said and all(_fits(w, name_words(n), near) for w in heard[n]))]
        if found:
            return found
    # 4. one word off: kept to a single group, so two look-alike groups are still asked about, never guessed
    found = [n for n in names if len(heard[n]) >= 3
             and sum(_fits(w, name_words(n), True) for w in heard[n]) == len(heard[n]) - 1]
    return found if len(found) == 1 else []


def not_found(settings: dict, spoken: str) -> str:
    """What to say when no group fits: "None of your chats is called X. Did you mean A or B?"
    with the two closest names (by how well each spoken word fits), so the owner hears what was understood."""
    said = name_words(spoken)
    scored = []
    for group in settings["groups"]:
        words = name_words(group["name"])
        if group["mode"] == "off" or not said or not words:
            continue
        score = sum(max(difflib.SequenceMatcher(None, w, n).ratio() for n in words) for w in said) / len(said)
        scored.append((score, spoken_name(group["name"])))
    close = [name for score, name in sorted(scored, reverse=True)[:2] if score >= 0.5]
    sentence = f"None of your chats is called {spoken}."
    return sentence + (f" Did you mean {' or '.join(close)}?" if close else "")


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
    group = find_group(settings, name)
    group["mode"] = mode
    save(settings)
    return settings


def set_involvement(name: str, level: str) -> dict:
    """D336: how much Jarvis takes part in one group (the owner only): quiet, normal or active. The announcements
    group is always quiet (nobody chats there). Returns the saved settings."""
    if level not in INVOLVEMENT:
        raise ValueError(f"involvement must be one of {', '.join(INVOLVEMENT)}")
    settings = load()
    group = find_group(settings, name)
    if level != "quiet" and group["announcements"]:
        raise ValueError("The announcements group is always quiet")
    group["involve"] = level
    save(settings)
    return settings


# what the web UI may change, and the allowed range of each number (whatsapp.md §15 #4: each one a setting)
# D330: per_hour up to 200, so the account never sends faster than a busy person would. D333: no per-check limit
LIMIT_RANGES = {"max_chars": (20, 1000), "max_age_hours": (1, 48), "per_hour": (1, 200), "undo_minutes": (1, 60)}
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
        elif name == "people":
            settings[name] = people_list(value)
        elif name == "context_messages":
            if isinstance(value, bool) or not isinstance(value, int) or not 50 <= value <= 100:
                raise ValueError("context_messages must be a number from 50 to 100")
            settings[name] = value
        elif name == "read_media":
            if not isinstance(value, bool):
                raise ValueError(f"{name} must be true or false")
            settings[name] = value
        elif name == "day_start_hour":
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 12:
                raise ValueError("day_start_hour must be a number from 0 to 12")
            settings[name] = value
        elif name == "summary_hours":
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 24:
                raise ValueError("summary_hours must be a number from 1 to 24")
            settings[name] = value
        else:
            raise ValueError(f"unknown limit {name!r}")
    settings["limits"] = limits
    save(settings)
    return settings


def people_list(value) -> list[dict]:
    """Check a list of {name, rule} from the web UI or the phone: a name of 1 to 40 characters, a rule from
    PEOPLE_RULES, no name twice, at most 50. A wrong list raises ValueError and nothing is saved."""
    if not isinstance(value, list) or len(value) > 50:
        raise ValueError("people must be a list of at most 50")
    for entry in value:
        if not isinstance(entry, dict) or entry.get("rule") not in PEOPLE_RULES:
            raise ValueError(f"each person needs a rule: {', '.join(PEOPLE_RULES)}")
    names = _names([entry.get("name", "") for entry in value], "people", 50)
    if len(names) != len(value):
        raise ValueError("a person is listed twice")
    return [{"name": name, "rule": entry["rule"]} for name, entry in zip(names, value, strict=True)]


def set_people(people) -> dict:
    """Replace the per-person rules (the owner only: web UI, or signed on the phone). Returns the saved settings."""
    settings = load()
    settings["people"] = people_list(people)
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


PERIODIC_MINUTES = (5, 15, 30, 60)  # allowed intervals; the Settings switch uses 5 (D114)


def set_periodic(enabled: bool, minutes: int) -> dict:
    """The owner's switch for checks by themselves (web UI's "Watch my groups"): on/off and the interval."""
    if minutes not in PERIODIC_MINUTES:
        raise ValueError(f"minutes must be one of {', '.join(map(str, PERIODIC_MINUTES))}")
    settings = load()
    settings["periodic"] = {"enabled": bool(enabled), "minutes": int(minutes)}
    save(settings)
    return settings


def all_to_draft() -> dict:
    """The kill switch ("stop WhatsApp", whatsapp.md §8): every auto group goes back to draft, and watching
    the groups by itself is switched off (D114)."""
    settings = load()
    settings["periodic"]["enabled"] = False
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
