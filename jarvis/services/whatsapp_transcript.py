"""A WhatsApp group's messages as a transcript for the model that reads them (D327, F484).

    text, ids = messages_text(messages, unread)    # the people, then one line per message, inside <untrusted>
    learn_names(messages)  /  tags_owner(message)  # the owner's WhatsApp names (D131), and whether a message tags them

Every line says who wrote it, who it is for and which message it answers, with that message's author:

    People: Rahul = Rahul Mehta Web Head; Sameer = +91 98xxx (WhatsApp name Sameer, not a contact); …
    [m17] 18:54 | Karan → Rahul (answering [m5] Rahul: "kal exam hai mera") | mera bhi hai sir

F484 (12-19, the owner's chat): the lines used to say only "(replying to [m5]: …)", or put the quoted author's name
right after another sender's words, and one person showed as a number when they wrote and as a name when quoted
(WhatsApp's quote holds a stranger's name on one line and their number on the next, and the number was read as part
of the words). Haiku wished the wrong person, twice. Here the code works out who is who and to whom; the model only
judges. "→" is the quoted person, or the @mentioned people, or "group". Everyone is named once, by a short name that
is theirs alone. A stranger's WhatsApp name, learned from quotes, is kept in ~/.jarvis/data/whatsapp/names.json
(numbers and names only, never words of a message), so they keep their name from one check to the next.
"""

import json
import os
import re

from jarvis.brain import orchestrator
from jarvis.core import paths
from jarvis.services import whatsapp_learn

# D131: the owner's names as WhatsApp shows them, read from the account by the extension ("me") and from the
# headers of the owner's own messages. Memory only: never written to disk or a log (owner's wish).
ME: dict = {"names": set()}
PHONE = re.compile(r"\+?\d[\d \-]{6,}\d")  # a number WhatsApp shows instead of a name (not in your contacts)
QUOTE_WORDS = 160  # how much of a quoted message a line repeats: enough to know which one it is


# ---------- the owner ----------

def learn_names(messages: list[dict]) -> None:
    """D131: the owner's WhatsApp name is the sender shown on their own messages (the header WhatsApp writes)."""
    for message in messages:
        if message.get("from_me") and str(message.get("sender") or "").strip():
            ME["names"].add(str(message["sender"]).strip())


def tags_owner(message: dict) -> bool:
    """Does this message @mention the owner? The extension's exact check, or "@<an owner name>" in the text."""
    if message.get("mentions_me"):
        return True
    body = str(message.get("text") or "").lower()
    return any(f"@{name.lower()}" in body or f"@~{name.lower()}" in body for name in ME["names"])


# ---------- strangers' names (a number in the chat, a name in a quote) ----------

def names_file():
    """~/.jarvis/data/whatsapp/names.json (0600): {number: the WhatsApp name a quote showed for it}."""
    return paths.folder("data") / "whatsapp" / "names.json"


def known_names() -> dict:
    """The numbers whose WhatsApp name a quote once showed ({} when none, or the file is unreadable)."""
    try:
        found = json.loads(names_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def remember_names(found: dict) -> None:
    """Keep the new {number: name} pairs (written only when something changed; 0600, like every private file)."""
    known = known_names()
    if all(known.get(number) == name for number, name in found.items()):
        return
    known.update(found)
    file = names_file()
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chmod(file, 0o600)


def parse_quote(quoted: str) -> tuple[str, str, str]:
    """WhatsApp's quote -> (author, number, words). The author is the first line ("You" for the owner); a stranger's
    quote has their number on the second line, before the words (F484: it was read as the start of the words)."""
    lines = str(quoted or "").split("\n")
    author = lines[0].strip()
    if len(lines) > 2 and PHONE.fullmatch(lines[1].strip()):
        return author, lines[1].strip(), " ".join(" ".join(lines[2:]).split())
    return author, "", " ".join(" ".join(lines[1:]).split())


# ---------- the people in the chat ----------

def _first_word(name: str) -> str:
    """'Rahul Mehta Web Head 2026' -> 'Rahul'; '~ Sameer' -> 'Sameer' (the name people call them by)."""
    words = re.findall(r"[^\W\d_]+", name.replace("~", " "))
    return words[0] if words else name.strip()


def people(messages: list[dict], names: dict) -> dict:
    """{sender as WhatsApp shows it: (short name, how the people list describes them)} for everyone who wrote or is
    quoted, the owner apart. A short name is the first word of their name (a stranger's: of their WhatsApp name);
    two people with the same first word get two words, then the whole name, so each short name is one person."""
    full: dict = {}  # sender key -> the name to shorten
    for message in messages:
        sender = str(message.get("sender") or "").strip()
        if sender and not message.get("from_me"):
            full.setdefault(sender, names.get(sender, sender))
        author, number, _ = parse_quote(message.get("quoted") or "")
        if author and author.lower() != "you":
            full.setdefault(number or author, names.get(number, author) if number else author)
    shorts: dict = {}
    for key, name in full.items():
        words = re.findall(r"[^\W\d_]+", name.replace("~", " "))
        candidates = [_first_word(name), " ".join(words[:2]), name] if words else [name]
        shorts[key] = next((c for c in candidates if c and c not in shorts.values()), key)
    roster = {}
    for key, short in shorts.items():
        shown = key
        if PHONE.fullmatch(key):  # a stranger: their number, and the WhatsApp name a quote showed for it
            known = f"WhatsApp name {full[key]}, " if full[key] != key else ""
            shown = f"{key} ({known}not a contact)"
        roster[key] = (short, shown)
    return roster


def people_line(roster: dict) -> str:
    """'People (each under the name the lines use): Rahul = …; ME = …; JARVIS = …' for the top of the transcript."""
    listed = [f"{short} = {shown}" if short != shown else short for short, shown in roster.values()]
    return ("People (each under the name the lines use): " + "; ".join(listed + [
        "ME = the owner", "JARVIS = a reply Jarvis sent for the owner (the group sees it as the owner's)"]))


# ---------- the transcript ----------

def messages_text(messages: list[dict], unread: int) -> tuple[str, dict]:
    """The messages as a transcript inside <untrusted>: the people, then one line per message, the new ones after a
    marker: those not marked seen when read_new split them (F385: the rest is the conversation so far), else the last
    `unread`. Returns (text, {short id: the message, with "who" and "to" added}); short ids (m1, m2 …) are easier
    for the model than WhatsApp's, and who / to let parse_sorting check a reply's names (F484)."""
    names = dict(known_names())
    learned = {number: author for m in messages for author, number, _ in [parse_quote(m.get("quoted") or "")]
               if number and author and author.lower() != "you"}
    if learned:
        remember_names(learned)
        names.update(learned)
    roster = people(messages, names)
    lines, ids = [people_line(roster)], {}
    seen = max([0, *(index + 1 for index, m in enumerate(messages) if m.get("seen"))])
    split = any("seen" in m for m in messages)  # read_new knew which messages a summary covers
    first_new = seen if split else (len(messages) - unread if unread else len(messages))
    for index, message in enumerate(messages):
        if index == first_new:
            lines.append("--- new ---")
        short = f"m{index + 1}"
        who = _speaker(message, roster)
        parent = replied_to(message, list(ids.items()))
        to = _addressed(message, roster, ids.get(parent), parent)
        ids[short] = {**message, "who": who, "to": to, "new": index >= first_new}  # D337: new = to be decided
        body = message.get("text") or f"[{message.get('type', 'other')}]"
        if message.get("media_text"):  # D313: what a voice note, picture or document says (or that it wasn't read)
            said = f"[{message['media_text']}]"
            body = f"{message['text']} {said}" if message.get("text") else said
        tag = " (tags the owner)" if not message.get("from_me") and tags_owner(message) else ""  # D131
        lines.append(f"[{short}] {message.get('time', '')} | {who} → {to}{_answering(message, roster, ids, parent)}"
                     f"{tag} | {body}")
    if messages and seen == len(messages):  # F381: read again only to see what is settled (or all seen, F383)
        lines.append("--- nothing new ---")
    return orchestrator.untrusted("\n".join(lines)), ids  # a fake closing tag in a message is disarmed


def _speaker(message: dict, roster: dict) -> str:
    """ME, JARVIS (F470: a reply Jarvis sent for the owner) or the sender's short name."""
    if message.get("from_me"):
        return whatsapp_learn.speaker(message)
    sender = str(message.get("sender") or "").strip()
    return roster.get(sender, (sender or "?", ""))[0]


def _quoted_person(message: dict, roster: dict, parent_line: dict | None) -> str:
    """The short name of whoever wrote the message this one quotes ('' when it quotes nothing)."""
    author, number, _ = parse_quote(message.get("quoted") or "")
    if not author:
        return ""
    if parent_line is not None:
        return parent_line["who"]  # ME or JARVIS when the quoted line is the owner's, as the line shows it
    if author.lower() == "you":
        return "ME"
    return roster.get(number or author, (author, ""))[0]


def _addressed(message: dict, roster: dict, parent_line: dict | None, parent: str) -> str:
    """Who a message is for: the people it @mentions (ME for the owner), else the person it quotes, else "group"."""
    if not message.get("from_me") and tags_owner(message):
        return "ME"
    mentioned = [str(m).lstrip("@").replace("~", "").strip() for m in message.get("mentions") or []]
    mentioned += [m.strip() for m in re.findall(r"@~?([^\W\d_][^@\n]{1,40}?)(?=\s|$|[,.!?])",
                                                 str(message.get("text") or ""))]
    by_name = {shown.split(" (")[0].lower(): short for short, shown in roster.values()}
    by_name.update({short.lower(): short for short, _ in roster.values()})
    found = []
    for name in mentioned:
        short = by_name.get(name.lower()) or next((s for full, s in by_name.items() if full.startswith(name.lower())),
                                                  "")
        if short and short not in found:
            found.append(short)
    if found:
        return ", ".join(found)
    return _quoted_person(message, roster, parent_line) or "group"


def _answering(message: dict, roster: dict, ids: dict, parent: str) -> str:
    """' (answering [m5] Rahul: "…")', or with no id when that message is older than those read; '' for no quote."""
    author, _, words = parse_quote(message.get("quoted") or "")
    if not author:
        return ""
    who = _quoted_person(message, roster, ids.get(parent))
    where = f"[{parent}] " if parent else "an older message by "
    return f" (answering {where}{who}: \"{words[:QUOTE_WORDS]}\")"


def replied_to(message: dict, earlier: list[tuple[str, dict]]) -> str:
    """F385: the short id of the earlier line this message replies to ('' when that line isn't among those read).
    The quote's author (or a stranger's number, F484) and the start of its words must both match."""
    author, number, words = parse_quote(message.get("quoted") or "")
    start = words[:40]
    if not start:
        return ""
    mine = author.lower() == "you"
    for short, other in reversed(earlier):
        sender = str(other.get("sender") or "").strip()
        same = other.get("from_me") if mine else sender in {author, number} - {""}
        if same and " ".join(str(other.get("text") or "").split()).startswith(start):
            return short
    return ""
