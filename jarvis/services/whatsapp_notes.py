"""Rolling chat summaries (F10, D125, D304, whatsapp.md §18.2): each group keeps the summaries of its last few hours,
so a check sorts only the messages after the newest one, while the sorter still knows what came before.

    notes = whatsapp_notes.load(settings, group)        # oldest first: the last `summary_hours`, at most SUMMARY_MAX
    after = whatsapp_notes.last_id(notes)               # the newest summarised message: new messages come after it
    at = whatsapp_notes.found_by_words(notes, msgs)     # F307: where it is by sender, time and words (-1: not there)
    text = whatsapp_notes.context(notes, shown)         # the summaries older than the messages read (untrusted)
    still = whatsapp_notes.open_items(notes)            # what in them still needs the owner (F381: asked as [w1] …)
    whatsapp_notes.settle(settings, group, done)        # F381: open items someone has answered (their words)
    whatsapp_notes.add(settings, group, sorted, messages)   # after a check: a new summary; the oldest drops out
    whatsapp_notes.forget(group)  /  forget()           # "refresh that group" / ctl whatsapp_forget (all chats)

One small JSON file per chat in ~/.jarvis/data/whatsapp-notes/ (0600), named by a hash of the group's key, so
the folder never shows a group's name. Each summary covers only its own slice of messages (never a summary of a
summary). F385 (D304): D125 kept the last 3, which with a check every few minutes was a quarter of an hour, not the
hours meant; now they are kept by age (`summary_hours`, default 6). The last 40 messages go to the sorter word for
word (services/whatsapp_sort.py), so only the summaries of what is older than those go with them.
Summaries come from other people's messages: they go back to Claude inside <untrusted> like the messages
themselves, and a summary alone never causes a send. Logs name groups by number only.
"""

import hashlib
import json
import time

from jarvis.brain import orchestrator
from jarvis.core import log, paths
from jarvis.whatsapp import community

logger = log.get("whatsapp")
SUMMARY_MAX = 40  # a busy chat checked every few minutes: about 6 hours of summaries, a few hundred words each


def folder():
    """~/.jarvis/data/whatsapp-notes/ (made on first write)."""
    return paths.folder("data") / "whatsapp-notes"


def _file(group: str):
    """The notes file of one group: a hash of its key, never its name."""
    return folder() / (hashlib.sha256(community.key(group).encode()).hexdigest()[:16] + ".json")


def load(settings: dict, group: str) -> list[dict]:
    """The group's saved summaries, oldest first: those of the last `summary_hours`, at most SUMMARY_MAX.
    A damaged file counts as no summaries (the next check simply reads the day again)."""
    file = _file(group)
    try:
        notes = json.loads(file.read_text(encoding="utf-8")) if file.exists() else []
    except (OSError, json.JSONDecodeError):
        return []
    return _recent(settings, [n for n in notes if isinstance(n, dict)])


def _recent(settings: dict, notes: list[dict]) -> list[dict]:
    """The notes made in the last `summary_hours`, the newest SUMMARY_MAX of them."""
    oldest = time.time() - float(settings["summary_hours"]) * 3600
    return [n for n in notes if float(n.get("at", 0)) >= oldest][-SUMMARY_MAX:]


def last_id(notes: list[dict]) -> str:
    """The id of the newest message the summaries cover ("" when there are none)."""
    return str(notes[-1].get("last_id", "")) if notes else ""


def words_of(message: dict) -> str:
    """A message known by what it says: sender, time and the start of its text (F307: its id may change)."""
    return f"{message.get('sender', '')}|{message.get('time', '')}|{str(message.get('text', ''))[:80]}"


def found_by_words(notes: list[dict], messages: list[dict]) -> int:
    """F307 (group 11, 12-02 to 12-04: "summarised message gone" nine times, each time with the day re-read): the
    newest summarised message wasn't found by its id, though it was still in the chat. Where it is among
    `messages` by its words (the newest match); -1 when it isn't there."""
    wanted = str(notes[-1].get("last_words", "")) if notes else ""
    if not wanted.split("|", 2)[-1]:  # no words to go by (an older summary, or a message with no text)
        return -1
    at = max((i for i, m in enumerate(messages) if words_of(m) == wanted), default=-1)
    if at >= 0:
        logger.info("whatsapp: a summarised message was found again by its words (its id changed)")
    return at


def context(notes: list[dict], shown: set[str] | None = None) -> str:
    """The summaries as plain lines for the sorting request, inside <untrusted> (other people's words). Their open
    items go separately, numbered, so the sorter can say which are settled (open_items, F381). shown (F385): the
    ids of the messages the sorter gets word for word; a summary whose last message is among them adds nothing."""
    notes = [n for n in notes if str(n.get("last_id", "")) not in (shown or set())]
    if not notes:
        return ""
    lines = [f"[summary {time.strftime('%H:%M', time.localtime(n['at']))}] {n.get('summary', '')}" for n in notes]
    return "Earlier summaries of this group:\n" + orchestrator.untrusted("\n".join(lines)) + "\n"


def open_items(notes: list[dict]) -> list[str]:
    """What the summaries still list as needing the owner, each once, oldest first."""
    return list(dict.fromkeys(what for n in notes for what in n.get("open") or [] if what.strip()))


def settle(settings: dict, group: str, done: set[str]) -> None:
    """F381 (12-11: answered questions came back as "Open" on every later check): take these open items out of
    every saved summary of the group. Written only when something changed."""
    notes = load(settings, group)
    if not done or not any(what in done for n in notes for what in n.get("open") or []):
        return
    for note in notes:
        note["open"] = [what for what in note.get("open") or [] if what not in done]
    paths.write_text_atomic(_file(group), json.dumps(notes, ensure_ascii=False))


def add(settings: dict, group: str, sorted_group: dict, messages: list[dict]) -> None:
    """Save a summary of the new messages just sorted (only when there were any and Claude sorted them), and drop
    those older than `summary_hours` (or beyond SUMMARY_MAX), in the same write. Open items = what still needs the
    owner."""
    if not messages or not sorted_group.get("sorted"):
        return
    notes = load(settings, group)
    note = {"seq": (notes[-1]["seq"] + 1) if notes else 1, "at": time.time(),
            "first_id": str(messages[0].get("id", "")), "last_id": str(messages[-1].get("id", "")),
            "first_time": str(messages[0].get("time", "")), "last_time": str(messages[-1].get("time", "")),
            "last_words": words_of(messages[-1]),
            "summary": str(sorted_group.get("summary") or "")[:600],
            "open": [str(i.get("question") or i.get("reason") or "")[:160] for i in sorted_group.get("items", [])
                     if i.get("category") == "needs_you"][:5]}
    keep = _recent(settings, [*notes, note])
    paths.write_text_atomic(_file(group), json.dumps(keep, ensure_ascii=False))
    logger.info("whatsapp %s: summary %d saved (%d kept)", community.label(settings, group), note["seq"], len(keep))


def forget(group: str = "") -> int:
    """Delete one group's summaries ("refresh that group"), or every chat's ("" = all). Returns files removed."""
    files = [_file(group)] if group else (list(folder().glob("*.json")) if folder().exists() else [])
    removed = 0
    for file in files:
        if file.exists():
            file.unlink()
            removed += 1
    return removed
