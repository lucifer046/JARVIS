"""Scheduled WhatsApp sends, the part the safety gate needs (v1.46 part 6, D313): the saved list and its approval.

    whatsapp.schedule   floor: "Send 'we start at 6' to Events Team at 9:00 tomorrow?" The owner's yes to THIS
                        question is the only yes the send gets: its run saves the entry with `approved_at`.
    approved(id, group, text)   used by whatsapp.send's risk (actions/whatsapp.py `_send_risk`): a send that carries
                        a `later_id` is risk `change` only when the id, the group and the text match a saved,
                        still-waiting entry exactly, and the group is still confirmed, not off, not the
                        announcements group (R6: that one is asked about again at its time).

The list is `~/.jarvis/data/whatsapp-later.json`: [{id, group, text, reply_to, due, approved_at, state}], state
"pending" (waiting for its time), "asked" (its question is open), "sending" or "missed" (its time passed by more
than LATE_S, or it did not go: never sent by itself; `maybe_sent` when Send may have been pressed). It holds
the owner's words, so it stays in ~/.jarvis and never in a log. Only the loop that sends at the time is a service
(services/whatsapp_later.py): actions may not import services, so the store lives here, below the gate.
"""

import json
import os
import threading
import time
import uuid
from datetime import datetime

from jarvis.actions.registry import Spec, register
from jarvis.core import log, paths
from jarvis.whatsapp import community

logger = log.get("whatsapp")
EARLY_S = 30  # a scheduled send is approved only within this long before its time (the loop ticks every 20 s)
LATE_S = 1800  # an entry more than 30 minutes past its time (the PC was off or asleep) is not sent by itself
_LOCK = threading.Lock()  # the gate runs actions in a worker thread; the loop runs on the event loop


# ---------- the saved list ----------

def _file():
    """~/.jarvis/data/whatsapp-later.json (JARVIS_HOME moves it)."""
    return paths.folder("data") / "whatsapp-later.json"


def _load() -> list[dict]:
    """Every saved entry, in the order saved ([] when there is no file or it can't be read)."""
    try:
        found = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [e for e in found if isinstance(e, dict) and e.get("id")] if isinstance(found, list) else []


def _save(entries: list[dict]) -> None:
    """Write the list whole, through a temporary file, so a crash never leaves half a file."""
    target = _file()
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temp, target)


def add(group: str, text: str, due: float, reply_to: str = "") -> dict:
    """Save one approved scheduled send; returns the entry {id, group, text, reply_to, due, approved_at, state}."""
    entry = {"id": uuid.uuid4().hex[:6], "group": group, "text": text, "reply_to": reply_to, "due": float(due),
             "approved_at": time.time(), "state": "pending"}
    with _LOCK:
        _save([*_load(), entry])
    return entry


def pending() -> list[dict]:
    """Every saved entry, the soonest first (waiting ones and missed ones; each has its `state`)."""
    return sorted(_load(), key=lambda e: e.get("due", 0))


def get(entry_id: str) -> dict | None:
    """One entry by its id, or None."""
    return next((e for e in _load() if e["id"] == entry_id), None)


def remove(entry_id: str) -> bool:
    """Forget one entry (it was sent, asked about, dropped or cancelled). True if it was there."""
    with _LOCK:
        entries = _load()
        kept = [e for e in entries if e["id"] != entry_id]
        if len(kept) != len(entries):
            _save(kept)
        return len(kept) != len(entries)


def set_state(entry_id: str, state: str, **extra) -> None:
    """Change an entry's state: "pending" (waiting), "asked" (its question is open; `token` says which), "sending"
    (the send is running) or "missed" (kept, never sent by itself)."""
    with _LOCK:
        entries = _load()
        for entry in entries:
            if entry["id"] == entry_id:
                entry.update(extra, state=state)
        _save(entries)


def mark_missed(entry_id: str, maybe_sent: bool = False) -> None:
    """Keep an entry but never send it by itself: its time passed, or its question got no yes. maybe_sent: Send may
    have been pressed (a timeout, or Jarvis stopped mid-send), so it is said and listed with a warning (M1, M3)."""
    set_state(entry_id, "missed", maybe_sent=maybe_sent)


def cancel(which: str) -> int:
    """Cancel by id, "next" (the soonest waiting one) or "all". Returns how many were cancelled."""
    which = str(which or "").strip().lower()
    with _LOCK:
        entries = _load()
        if which == "all":
            doomed = {e["id"] for e in entries}
        elif which == "next":
            ordered = sorted(entries, key=lambda e: (e.get("state") == "missed", e.get("due", 0)))
            doomed = {ordered[0]["id"]} if ordered else set()
        else:
            doomed = {e["id"] for e in entries if e["id"].lower() == which}
        if doomed:
            _save([e for e in entries if e["id"] not in doomed])
        return len(doomed)


# ---------- what the gate checks ----------

def approved(later_id: str, group: str, text: str, reply_to: str | None = None) -> bool:
    """Is this send exactly what the owner said yes to when they scheduled it? The id must be a saved entry still
    waiting for its time; group and text must match it to the letter; the group must still be confirmed and not
    switched off, and must not be the announcements group (asked about again at its time, R6)."""
    entry = get(str(later_id))
    if entry is None or entry.get("state") != "pending" or entry["group"] != group or entry["text"] != text:
        return False
    if reply_to is not None and str(entry.get("reply_to") or "") != str(reply_to):  # M5: the same message answered
        return False
    if entry["due"] > time.time() + EARLY_S:  # M5: not before its time
        return False
    try:
        found = community.check_target(community.load(), group)  # confirmed, not off
    except community.Outside:
        return False
    return not found["announcements"]


# ---------- whatsapp.schedule ----------

def when_words(due: float) -> str:
    """A time as it is read back: "9:00 today", "9:00 tomorrow", or "9:00 on Mon 21 Dec" (24-hour clock)."""
    moment = datetime.fromtimestamp(due)
    days = (moment.date() - datetime.now().date()).days
    clock = f"{moment.hour}:{moment.minute:02d}"
    if days == 0:
        return f"{clock} today"
    if days == 1:
        return f"{clock} tomorrow"
    return f"{clock} on {moment.strftime('%a')} {moment.day} {moment.strftime('%b')}"


def _describe(args: dict) -> str:
    """The read-back: the exact words, where they go, when."""
    group = community.spoken_name(str(args.get("group", "")))
    return f"send \"{args.get('text', '')}\" to {group} at {when_words(float(args.get('due') or 0))}"


def _check(args: dict) -> None:
    """Before the question: the group must be confirmed and not switched off, and the moment must be ahead."""
    community.check_target(community.load(), str(args.get("group", "")))
    if float(args.get("due") or 0) <= time.time():
        raise ValueError("that time has already passed")


def _schedule(args: dict) -> str:
    """After the yes: tidy the words as a send would, check again, and save the entry with its approval."""
    from jarvis.actions import whatsapp as wa_actions  # here, not at the top: that module imports this one

    text = wa_actions.tidy(args.get("text", ""))
    if not text:
        raise ValueError("there's nothing to send")
    if len(text) > wa_actions.MAX_TEXT:
        raise ValueError(f"that's longer than {wa_actions.MAX_TEXT} characters")
    _check(args)
    group, due = str(args["group"]), float(args["due"])
    entry = add(group, text, due, str(args.get("reply_to") or ""))
    logger.info("whatsapp %s: a send scheduled (%s)", community.label(community.load(), group), entry["id"])
    return f"Scheduled for {when_words(due)}."


register(Spec(
    kind="whatsapp.schedule", title="Schedule a WhatsApp message", risk="floor",
    run=_schedule, describe=_describe, check=_check,
    args={"group": "the confirmed group's exact name", "text": "what to send", "due": "when, in epoch seconds",
          "reply_to": "optional: the id of the message answered"},
    example={"group": "Example group", "text": "Hello", "due": 1.0},  # not a confirmed group: refused, nothing saved
))
