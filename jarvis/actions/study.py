"""Study tools (v1.26 part 4, owner's choice: a quiz and a deadline tracker).

    study.quiz            {n | path | name | where}   the document's text, so the brain can quiz you on it (the brain
                                                       asks one question at a time and checks each answer); with no
                                                       file named, the PDF or document open in front
    study.deadline_add    {text}     "my DBMS exam is on 3 December": saved as a dated memory (v1.24) and a reminder
                                     set for the day before at study.remind_hour (6 PM unless changed)
    study.deadlines       {days?}    what is due in the next 7 days (or `days`), soonest first
    study.deadline_remove {text}     forgets the deadline and cancels its reminder

Deadlines are memories of type "event" (memory.py understands "Friday", "tomorrow", "3 December", "in 5 days"), so
the morning briefing and "what do you remember" see them too; the reminder is an ordinary timer (hands/timers.py)
that survives a restart. A document's text goes to the brain marked untrusted (it could hold orders).
"""

import re
import time
from datetime import datetime, timedelta
from pathlib import Path

from jarvis.actions import file_edit, files, memory
from jarvis.actions.registry import Spec, register
from jarvis.core import config
from jarvis.hands import hyprland, timers, tools

QUIZ_CHARS = 12000  # characters of a document given for a quiz (about 3,000 tokens: enough for a chapter)
DAYS_AHEAD = 7  # "what's due" looks a week ahead unless told otherwise
DOCUMENT = r"([^/\\|]+?\.(?:pdf|docx|odt|txt|md))\b"  # a document's file name inside a window title
REMINDER = "Tomorrow: "  # how a deadline's reminder starts (also how its timer is found again)


# ---------- quiz ----------

def front_document() -> Path:
    """The document open in front: its file name from the focused window's title (a PDF viewer shows it), found in
    your home folder. LookupError when the window in front shows no document."""
    try:
        window = hyprland.active()
    except (tools.Unavailable, RuntimeError):
        window = None
    found = re.search(DOCUMENT, window.title, re.I) if window else None
    if not found:
        raise LookupError("which document? Open it, or say its name (\"quiz me on my DBMS notes pdf\")")
    return files._target({"name": Path(found.group(1).strip()).stem})


def _quiz(args: dict) -> str:
    """The document's text for the brain to quiz from (the file isn't changed)."""
    picked = {k: args[k] for k in ("n", "path", "name", "where") if args.get(k) not in (None, "")}
    path = files._target(picked) if picked else front_document()
    if not path.is_file():
        raise ValueError(f"{path.name} is a folder, not a document")
    text = re.sub(r"\n{3,}", "\n\n", file_edit.document_text(path)).strip()
    if not text:
        return f"{path.name} has no text I can read (it may be scanned pictures)."
    cut = f"\n[… the first {QUIZ_CHARS} characters of {len(text)}]" if len(text) > QUIZ_CHARS else ""
    return f"Quiz material from {files._show(path)}:\n{text[:QUIZ_CHARS]}{cut}"


# ---------- deadlines ----------

def reminder_time(due_end: float, now: float | None = None) -> float | None:
    """When to remind: the day before the deadline at study.remind_hour; None when that time has already passed.
    due_end is the end of the deadline's day (memory.until gives 23:59:59)."""
    now = now or time.time()
    hour = min(max(int(config.get("study.remind_hour") or 18), 0), 23)
    day_before = datetime.fromtimestamp(due_end).date() - timedelta(days=1)
    at = datetime(day_before.year, day_before.month, day_before.day, hour).timestamp()
    return at if at > now else None


def _when(due_end: float) -> str:
    """'Wednesday 3 December (in 9 days)' / '… (tomorrow)' / '… (today)'."""
    day = datetime.fromtimestamp(due_end).date()
    ahead = (day - datetime.now().date()).days
    soon = {0: "today", 1: "tomorrow"}.get(ahead, f"in {ahead} days")
    return f"{day:%A} {day.day} {day:%B} ({soon})"


def _add(args: dict) -> str:
    """Save the deadline as a dated memory and set its reminder."""
    text = memory.clean(str(args.get("text") or ""))
    due_end = memory.until(text)
    if due_end is None:
        raise ValueError("which day is it due? (for example \"on 3 December\" or \"next Friday\")")
    _, replaced = memory.save(text, str(args.get("source") or "voice"))
    instead = f" (instead of: {replaced})" if replaced else ""
    remind = reminder_time(due_end)
    if remind is None:
        return f"Saved: {text}, {_when(due_end)}{instead}. It's too close for a reminder the day before."
    timers.add(remind, REMINDER + text)
    return f"Saved: {text}, {_when(due_end)}{instead}. I'll remind you {timers.describe_due(remind)}."


def upcoming(days: int = DAYS_AHEAD) -> list[dict]:
    """Dated memories due from today to `days` ahead, soonest first. F323: not the evening wrap-up's record of the
    day ("On Saturday 05 December we did 18 requests"): its date made it the HUD's and the panel's next deadline."""
    now = time.time()
    end = now + days * 86400
    rows = memory.everything()["active"]
    return sorted((m for m in rows if m["valid_until"] and now <= m["valid_until"] <= end
                   and m.get("source") != "wrapup"), key=lambda m: m["valid_until"])


def _list(args: dict) -> str:
    """'Coming up: DBMS exam on 3 December, Wednesday 3 December (in 9 days); …'."""
    days = int(args.get("days") or DAYS_AHEAD)
    found = upcoming(days)
    if not found:
        return f"Nothing is due in the next {days} days."
    return "Coming up:\n" + "\n".join(f"- {m['text']}: {_when(m['valid_until'])}" for m in found)


def _remove(args: dict) -> str:
    """Forget the deadline that fits the words (one, never several on a guess) and cancel its reminder."""
    words = str(args.get("text") or "")
    keys = set(re.findall(r"[a-z0-9]{3,}", words.lower()))
    # a dated memory that shares a word with the request: never one that only "means" something close
    found = [m for m in memory.recall(words, limit=3)
             if m["valid_until"] and keys & set(re.findall(r"[a-z0-9]{3,}", m["text"].lower()))]
    if not found:
        raise LookupError("I have no deadline like that")
    text = memory.delete(found[0]["id"])
    cancelled = sum(timers.cancel(due=t.due) for t in timers.pending() if t.text == REMINDER + text)
    return f"Removed the deadline: {text}." + (" Its reminder is cancelled too." if cancelled else "")


# ---------- registration ----------

register(Spec(kind="study.quiz", title="Quiz me on a document (PDF, notes)", risk="read", run=_quiz,
              describe=lambda a: "read the document to quiz you on it",
              args={"n": "number from the last file find", "path": "a file path", "name": "words of the file name",
                    "where": "optional folder"},
              example={"name": "no file has this jarvis usertest name"}))  # stops at "I didn't find a file called"
register(Spec(kind="study.deadline_add", title="Track a deadline (exam, assignment)", risk="change", run=_add,
              describe=lambda a: f"save the deadline \"{a.get('text', '')}\" and remind you the day before",
              args={"text": "the deadline in the user's words, with its day"},
              example={"text": "the jarvis usertest has no day"}))  # stops at "which day is it due?"
register(Spec(kind="study.deadlines", title="What's due (deadlines)", risk="read", run=_list,
              describe=lambda a: "say what is due", args={"days": "optional: how many days ahead (7)"}))
register(Spec(kind="study.deadline_remove", title="Remove a deadline", risk="change", run=_remove,
              describe=lambda a: f"remove the deadline about \"{a.get('text', '')}\"",
              args={"text": "words of the deadline"}, example={"text": "zzzz jarvis usertest"}))
