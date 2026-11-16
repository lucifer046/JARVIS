"""T0 learned fast path (D49): a sentence Claude answered with the same simple action 3 times becomes instant.

    learned.observe("make it a bit louder", "volume.set", {"level": "+10"})  # after each Claude turn
    learned.match("make it a bit louder")   -> ("volume.set", {"level": "+10"})  once learned
    learned.block("make it a bit louder")   # "that was wrong": never learned again (until removed)
    learned.remove("make it a bit louder")  # the Memory page: forget it completely

The table lives in ~/.jarvis/data/learning.db (`fastpath`, data-and-persistence.md §3). Only safe,
context-free actions are learned (safety.md §5): ones that ran without a question, can't touch a
particular window, moment or place on the screen, and come from a sentence without "it/this/that".
A learned entry is still an Action: it passes the safety gate every time it is used.
"""

import contextlib
import json
import re
import sqlite3
import time

from jarvis.actions import registry
from jarvis.brain.fastpath.control import normalise
from jarvis.core import paths

PROMOTE_AT = 3  # the same sentence -> the same action this many times = learned (D49)
# arguments that tie an action to one window, one moment or one place on the screen: never learned
CONTEXT_ARGS = {"address", "title", "due", "x", "y"}
# kinds whose effect depends on where the cursor or focus is, or that carry text Claude wrote
CONTEXT_KINDS = {"screen.click", "mouse.click", "input.type", "clipboard.copy"}
# a sentence that points at something ("close it", "move this") means something different each time
POINTING = re.compile(r"\b(?:it|this|that|these|those|them|here|there)\b")

_CACHE: dict | None = None  # sentence -> (kind, args) of the learned entries, or None if blocked; None = reload


# ---------- the table ----------

def _db() -> sqlite3.Connection:
    """Open learning.db (private file) and make sure the fastpath table exists."""
    file = paths.folder("data") / "learning.db"
    connection = sqlite3.connect(file)
    connection.execute("""CREATE TABLE IF NOT EXISTS fastpath (
        sentence TEXT PRIMARY KEY,  -- normalised request
        kind TEXT NOT NULL, args TEXT NOT NULL,  -- the action, args as JSON
        hits INTEGER NOT NULL DEFAULT 0,  -- times in a row Claude chose exactly this action
        learned INTEGER NOT NULL DEFAULT 0,  -- 1 = answered at T0 now
        blocked INTEGER NOT NULL DEFAULT 0,  -- 1 = you said it was wrong: never learned again
        uses INTEGER NOT NULL DEFAULT 0,  -- times answered from here
        first_at REAL, last_at REAL)""")
    file.chmod(0o600)
    return connection


def _write(sql: str, values: tuple) -> None:
    """Run one change on the table and drop the cached copy."""
    global _CACHE
    with contextlib.closing(_db()) as db, db:
        db.execute(sql, values)
    _CACHE = None


def entries() -> list[dict]:
    """Every row, newest first (for the Memory page)."""
    with contextlib.closing(_db()) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("SELECT * FROM fastpath ORDER BY last_at DESC").fetchall()
    return [{**dict(row), "args": json.loads(row["args"]), "learned": bool(row["learned"]),
             "blocked": bool(row["blocked"]), "needed": PROMOTE_AT} for row in rows]


# ---------- using it ----------

def match(text: str) -> tuple[str, dict] | None:
    """The learned (kind, args) for this request, or None. Reads the table once, then from memory (< 1 ms)."""
    found = _cache().get(normalise(text))
    return (found[0], dict(found[1])) if found else None


def blocked(text: str) -> bool:
    """You said the answer to this sentence was wrong: no shortcut and no local classifier for it (< 1 ms)."""
    sentence = normalise(text)
    return sentence in _cache() and _cache()[sentence] is None


def _cache() -> dict:
    """The learned and blocked sentences, read from the table once and kept until it changes."""
    global _CACHE
    if _CACHE is None:
        _CACHE = {e["sentence"]: None if e["blocked"] else (e["kind"], e["args"])
                  for e in entries() if e["learned"] or e["blocked"]}
    return _CACHE


def learnable(text: str, kind: str, args: dict) -> bool:
    """True if this request + action may be learned (see the module docstring for why each rule exists)."""
    try:
        spec = registry.get(kind)
    except KeyError:
        return False
    risk = spec.risk_of(args) if spec.risk_of else spec.risk
    return (risk in ("read", "change") and kind not in CONTEXT_KINDS and not CONTEXT_ARGS & set(args)
            and bool(normalise(text)) and not POINTING.search(normalise(text)))


def observe(text: str, kind: str, args: dict) -> dict | None:
    """Claude answered `text` with exactly this one action, which ran without a question.

    Counts it; the PROMOTE_AT-th time in a row it becomes learned. A different action for the same
    sentence starts the count again. Returns the row as it is now, or None if it can't be learned.
    """
    sentence = normalise(text)
    if not learnable(text, kind, args):
        return None
    now, packed = time.time(), json.dumps(args, sort_keys=True)
    old = next((e for e in entries() if e["sentence"] == sentence), None)
    if old and old["blocked"]:
        return None
    same = old and old["kind"] == kind and json.dumps(old["args"], sort_keys=True) == packed
    hits = old["hits"] + 1 if same else 1
    _write("INSERT OR REPLACE INTO fastpath (sentence, kind, args, hits, learned, blocked, uses, first_at, last_at) "
           "VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?)",
           (sentence, kind, packed, hits, int(hits >= PROMOTE_AT), old["uses"] if same else 0,
            old["first_at"] if same else now, now))
    return {"sentence": sentence, "kind": kind, "args": args, "hits": hits, "learned": hits >= PROMOTE_AT,
            "needed": PROMOTE_AT}


def used(text: str, worked: bool) -> None:
    """A learned entry was used. If its action failed, it is no longer trusted (back to Claude, count reset)."""
    if worked:
        _write("UPDATE fastpath SET uses = uses + 1, last_at = ? WHERE sentence = ?", (time.time(), normalise(text)))
    else:
        _write("UPDATE fastpath SET learned = 0, hits = 0, last_at = ? WHERE sentence = ?",
               (time.time(), normalise(text)))


def block(text: str) -> bool:
    """You said the answer to this sentence was wrong: stop using it and never learn it again. True if it existed."""
    sentence = normalise(text)
    known = any(e["sentence"] == sentence for e in entries())
    _write("INSERT INTO fastpath (sentence, kind, args, blocked, first_at, last_at) VALUES (?, '', '{}', 1, ?, ?) "
           "ON CONFLICT(sentence) DO UPDATE SET blocked = 1, learned = 0, hits = 0, last_at = excluded.last_at",
           (sentence, time.time(), time.time()))
    return known


def remove(sentence: str) -> None:
    """Forget a row completely (the Memory page's Remove): it can be learned again from scratch."""
    _write("DELETE FROM fastpath WHERE sentence = ?", (normalise(sentence),))
