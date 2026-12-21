"""Rolling chat summaries (F10, D125, D304, whatsapp.md §18.2): each group keeps the summaries of its last few hours,
so a check sorts only the messages after the newest one, while the sorter still knows what came before.

    notes = whatsapp_notes.load(settings, group)        # oldest first: the last `summary_hours`, at most SUMMARY_MAX
    after = whatsapp_notes.last_id(notes)               # the newest summarised message: new messages come after it
    at = whatsapp_notes.found_by_words(notes, msgs)     # F307: where it is by sender, time and words (-1: not there)
    whatsapp_notes.summarised_at(msgs, notes)  /  nothing_new(msgs, notes)  /  mark_seen(msgs, time)   (read_new)
    text = whatsapp_notes.context(notes, shown)         # the summaries older than the messages read (untrusted)
    still = whatsapp_notes.open_items(notes)            # what in them still needs the owner (F381: asked as [w1] …)
    whatsapp_notes.settle(settings, group, done)        # F381: open items someone has answered (their words)
    whatsapp_notes.add(settings, group, sorted, messages)   # after a check: a new summary; the oldest drops out
    whatsapp_notes.forget(group)  /  forget()           # "refresh that group" / ctl whatsapp_forget (all chats)
    whatsapp_notes.behind(group, list_time)  /  split_after(msgs, newest(group))   # F485: read on the phone
    people_text(settings)  /  apply_person_rules(settings, items)   # D314: the owner's per-person rules (sorter)
    decisions_of(found)                                 # part 9: the sorter's decisions, checked (malformed: none)
    decided(group, items)  /  outcome(id, "replied")  /  why(group, person)   # D336: each message's decision and why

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
from datetime import datetime, timedelta

from jarvis.actions import whatsapp as wa_actions
from jarvis.brain import orchestrator
from jarvis.core import config, log, paths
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
    return "1. What this group is about (earlier summaries):\n" + orchestrator.untrusted("\n".join(lines)) + "\n"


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


# ---------- where the summaries end among the messages read (moved from whatsapp_sort.py: size) ----------

def summarised_at(messages: list[dict], notes: list[dict]) -> int:
    """Where the newest summarised message is among those read: by its id, else by its sender, time and words
    (F307: WhatsApp sometimes changes an id); -1 when it isn't there."""
    wanted = last_id(notes)
    at = max((i for i, m in enumerate(messages) if wanted and str(m.get("id", "")) == wanted), default=-1)
    return at if at >= 0 else found_by_words(notes, messages)


def nothing_new(messages: list[dict], notes: list[dict]) -> bool:
    """F247, F385: with summaries, is every message read one they already cover (or none read)? Then a check has
    no news there, and "what did I miss" answers from the summaries."""
    return bool(notes) and all(m.get("seen") for m in messages)


def mark_seen(messages: list[dict], before: str) -> None:
    """F383 (12-03: the same tag said at once five times; two came right after a day was read again): marks the
    messages older than the newest one the summaries covered ("18:15, 16/11/2026") as seen, so they go to the
    sorter as background. Strictly older only: a message in that same minute may be new, and a new message must
    never be lost. An unreadable time marks nothing."""
    limit = wa_actions.message_age_hours(before) if before else None
    if limit is None:
        return
    for message in messages:
        age = wa_actions.message_age_hours(str(message.get("time") or ""))
        # times are whole minutes and each age is taken at its own moment: half a minute apart = an older minute
        if age is not None and age - limit > 0.5 / 60:
            message["seen"] = True


# ---------- a group read on the phone first (F485) ----------

LOOKED: dict = {}  # group -> the chat list's time already acted on (one read per newer message, never every check)
# F514 (12-20 to 12-21): one group was read at every check and gave no message (an unread mark with nothing to read
# there), and its empty chat was still sorted. A read that finds nothing is kept here with the group's unread count
# and list time; the group is read again only when one of them changes (a new message changes both)
EMPTY: dict = {}  # group -> (unread, list time) of the read that found nothing


def read_nothing(count: dict) -> None:
    """A read of this group found no message: not read again until its unread count or list time changes (F514)."""
    EMPTY[count["group"]] = (count.get("unread"), str(count.get("time") or ""))


def unchanged_empty(count: dict) -> bool:
    """Was this group read with this same unread count and list time, and found empty? (F514)"""
    return EMPTY.get(count["group"]) == (count.get("unread"), str(count.get("time") or ""))
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def newest(group: str) -> dict:
    """The newest saved summary of the group, however old ({} when it was never summarised): load() keeps only the
    last hours; this reads the whole file."""
    try:
        notes = json.loads(_file(group).read_text(encoding="utf-8")) if _file(group).exists() else []
    except (OSError, json.JSONDecodeError):
        return {}
    notes = [n for n in notes if isinstance(n, dict)]
    return notes[-1] if notes else {}


def newest_time(group: str) -> str:
    """When the newest message any saved summary of the group covers was sent ("18:15, 16/11/2026"; "" = never)."""
    return str(newest(group).get("last_time") or "")


def list_time(shown: str, now: datetime) -> tuple[datetime | None, bool]:
    """The chat list's time of a chat's last message ("21:36", "Yesterday", "Thursday", "12/12/2026") as (when, has a
    clock time). (None, False) when it can't be read (another language, or WhatsApp changed it)."""
    shown = shown.strip().lower()
    for form in ("%H:%M", "%I:%M %p", "%I:%M\u202f%p"):
        try:
            clock = datetime.strptime(shown, form)
            return now.replace(hour=clock.hour, minute=clock.minute, second=0, microsecond=0), True
        except ValueError:
            pass
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if shown == "yesterday":
        return day - timedelta(days=1), False
    if shown in WEEKDAYS:  # within the last week (WhatsApp writes a date past that)
        return day - timedelta(days=(now.weekday() - WEEKDAYS.index(shown)) % 7 or 7), False
    for form in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(shown, form), False
        except ValueError:
            pass
    return None, False


def behind(group: str, shown: str, now: datetime | None = None) -> bool:
    """F485 (12-19): a check reads only groups with an unread badge, so messages that came while the PC was off and
    were opened on the phone first were never read (no summary, no reply). Is the chat list's last message newer than
    the newest one the summaries covered? A group never summarised counts only for a message today. Each list time
    counts once (LOOKED): a read that finds nothing new, such as Jarvis's own reply, isn't repeated every check."""
    if not shown or LOOKED.get(group) == shown:
        return False
    now = now or datetime.now()
    when, clock = list_time(shown, now)
    if when is None:
        return False
    try:
        last = datetime.strptime(newest_time(group).replace(" ", ""), "%H:%M,%d/%m/%Y") if newest_time(group) else None
    except ValueError:
        return False
    newer = (when.date() == now.date() and clock) if last is None else \
        (when > last if clock else when.date() > last.date())
    if newer:
        LOOKED[group] = shown
    return newer


def split_after(messages: list[dict], note: dict) -> None:
    """F485: in a group read because the list showed newer messages (no unread badge, no summary of the last hours),
    the messages after the newest summarised one (`note`, from newest()) are new and the rest are background: found
    by its id, else by its time ({} = all are new)."""
    ids = [str(m.get("id", "")) for m in messages]
    at = ids.index(note["last_id"]) if note.get("last_id") in ids else -1
    for index, message in enumerate(messages):
        message["seen"] = index <= at
    if at < 0:
        mark_seen(messages, str(note.get("last_time") or ""))


# ---------- the owner's per-person rules (D314; used by the sorter, here for whatsapp_sort.py's size) ----------

def people_text(settings: dict) -> str:
    """The owner's per-person rules for the sorting instructions (D314): the "ask" names always need the owner, with no
    draft; "draft" names are handled the same but a draft is welcome; "skip" names are only context (items from them
    are dropped after sorting by `apply_person_rules`)."""
    named = {rule: [p["name"] for p in settings["people"] if p["rule"] == rule] for rule in community.PEOPLE_RULES}
    parts = [", ".join(named["ask"]) or "(nobody listed)"]
    if named["draft"]:
        parts.append(f"(same, but a suggested draft is welcome: {', '.join(named['draft'])})")
    if named["skip"]:
        parts.append(f"(never needs {config.user_name()}, only context: {', '.join(named['skip'])})")
    return " ".join(parts)


def apply_person_rules(settings: dict, items: list[dict]) -> list[dict]:
    """The sorted items with the owner's per-person rules applied (D314), whatever the model said: a "skip" person's
    items are dropped (still read for context, never in the digest, never answered), except one that @mentions the
    owner (R11): that stays as needs_you with no draft; an "ask" person's items always need the owner and carry no
    draft."""
    kept = []
    for item in items:
        rule = community.person_rule(settings, item.get("sender", ""))
        if rule == "skip" and not item.get("mentions_you"):
            continue
        if rule in ("ask", "skip"):
            item = {**item, "draft": "", "category": "needs_you" if item["category"] != "ignore" else "ignore"}
        kept.append(item)
    return kept


def decisions_of(found) -> list[dict]:
    """The sorter's decisions [{what, who, when}] (part 9; moved here from whatsapp_sort.py for its size, D326). A
    list with any malformed entry is dropped whole rather than guessed at."""
    if not isinstance(found, list) or not all(isinstance(d, dict) and isinstance(d.get("what"), str)
                                              and d["what"].strip()
                                              and all(isinstance(d.get(k, ""), str) for k in ("who", "when"))
                                              for d in found):
        return []
    return [{"what": d["what"].strip(), "who": d.get("who", ""), "when": d.get("when", "")} for d in found]


# ---------- why Jarvis did what it did (D336) ----------
# Every new message the sorter decided about, with its reason and what happened to it (replied, reacted, held and
# why), for two days: Claude's `op why` answers "why didn't you reply to Asha?" from it, and the day's totals come
# from it. Other people's words: kept on this computer only (0600), told to Claude inside <untrusted>, never logged.

KEEP_DECIDED_S = 2 * 86400
CHOICES = {"can_answer": "reply", "needs_you": "ask you", "needs_info": "ask you", "fyi": "nothing",
           "ignore": "nothing"}
DECIDED: dict = {"items": None}  # loaded once from the file, then kept in memory


def decided_file():
    """~/.jarvis/data/whatsapp/decisions.json (JARVIS_HOME moves it)."""
    return paths.folder("data") / "whatsapp" / "decisions.json"


def _decided() -> list[dict]:
    """The kept decisions (newest last), from the file the first time; older than two days dropped."""
    if DECIDED["items"] is None:
        try:
            DECIDED["items"] = json.loads(decided_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            DECIDED["items"] = []
    DECIDED["items"] = [d for d in DECIDED["items"] if isinstance(d, dict)
                        and time.time() - float(d.get("at") or 0) < KEEP_DECIDED_S]
    return DECIDED["items"]


def _save_decided() -> None:
    """Write the decisions (0600, atomic)."""
    decided_file().parent.mkdir(parents=True, exist_ok=True)
    paths.write_text_atomic(decided_file(), json.dumps(DECIDED["items"] or [], ensure_ascii=False))


def decided(group: str, items: list[dict]) -> None:
    """Keep the sorter's decision about each new message of one group check (a real check only, never a dry one)."""
    known = _decided()
    seen = {d["message_id"] for d in known}
    for item in items:
        if not item.get("message_id") or item["message_id"] in seen:
            continue
        did = "react" if item.get("react") and not item.get("draft") else CHOICES.get(item["category"], "nothing")
        known.append({"at": time.time(), "group": group, "message_id": item["message_id"],
                      "sender": item.get("sender", ""), "text": str(item.get("text") or "")[:200],
                      "decision": did, "reason": str(item.get("reason") or "")[:200], "outcome": ""})
    _save_decided()


def outcome(message_id: str, what: str) -> None:
    """What happened to a decided message: "replied", "reacted" or "held: <why>" (D336)."""
    for entry in _decided():
        if entry["message_id"] == message_id:
            entry["outcome"] = what[:200]
            _save_decided()
            return


def decision_of(message_id: str) -> dict:
    """The kept decision about one message ({} when none): for "the owner answered what Jarvis left" (learning)."""
    return next((d for d in _decided() if d["message_id"] == message_id), {})


def totals(since: float) -> str:
    """Today's numbers in one line: new messages decided, replies, reactions, asked, left, held (and why)."""
    today = [d for d in _decided() if d["at"] >= since]
    if not today:
        return "No WhatsApp messages decided today."
    count = {k: sum(1 for d in today if d["outcome"] == k) for k in ("replied", "reacted")}
    held = [d["outcome"][6:] for d in today if d["outcome"].startswith("held: ")]
    asked = sum(1 for d in today if d["decision"] == "ask you")
    left = sum(1 for d in today if d["decision"] == "nothing")
    line = (f"Today: {len(today)} new messages decided; {count['replied']} replied and {count['reacted']} reacted to "
            f"by itself, {asked} for you, {left} left alone")
    return line + (f", {len(held)} kept as drafts ({'; '.join(sorted(set(held))[:5])})." if held else ".")


def why(group: str = "", person: str = "", limit: int = 12) -> str:
    """D336, Claude's `op why`: the newest decisions (in one group, from one person, or all) with their reasons and
    what happened, then today's totals. The words are other people's: inside <untrusted>."""
    person = person.lower().strip()
    found = [d for d in _decided()
             if (not group or d["group"] == group) and (not person or person in d["sender"].lower())]
    lines = [f"{time.strftime('%H:%M', time.localtime(d['at']))} {community.spoken_name(d['group'])}, "
             f"{d['sender'] or 'someone'}: \"{d['text'][:120]}\" -> {d['decision']}"
             f"{' (' + d['outcome'] + ')' if d['outcome'] else ''}; why: {d['reason'] or 'not given'}"
             for d in found[-limit:]]
    start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    body = orchestrator.untrusted("\n".join(lines), "whatsapp") if lines else "No decision kept about that (2 days)."
    return f"{body}\n{totals(start)}"
