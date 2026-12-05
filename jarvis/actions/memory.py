"""Long-term memory (memory.md, D66, v1.24): what you ask Jarvis to remember, kept in ~/.jarvis/data/memory.db.

    save("my roll number is 21CS042")   -> a `fact`; "I like the male voice" -> `preference`;
                                           "exam on Friday" -> an `event` valid until that Friday
    save("my roll number is 21CS099")   -> REPLACES the old roll number (kept as superseded, never two answers)
    recall("what's my roll number")     -> at most 5 memories that fit (keywords + meaning, recent and used first)
    block("…")                          -> the short "remembered" lines added to a brain turn (~300 tokens max)

Saving happens only when you ask ("remember …"): nothing is picked out of conversations by itself. Expired events
are not recalled but are listed as "past". A close-but-unsure match ("my phone number" vs "my work phone number")
asks "replace … with …?" instead of guessing. Nothing here leaves the computer except the recalled lines of the
current turn. Stored here (not in services/) because the actions, the brain's recall and the web UI all need it.
"""

import contextlib
import json
import re
import sqlite3
import threading
import time
from datetime import date, datetime, timedelta

from jarvis.actions.registry import Spec, register
from jarvis.core import config, embed, paths

RECALL_LIMIT = 5  # memories per brain turn at most (D66)
BLOCK_CHARS = 1200  # ~300 tokens
# similarity thresholds per embedding engine: (same subject = replace, close = ask)
THRESHOLDS = {"minilm": (0.88, 0.75), "ngram": (0.85, 0.60)}
RECALL_MIN = {"minilm": 0.35, "ngram": 0.30}  # below this a memory isn't about the question (unless a keyword hits)
_LOCK = threading.Lock()  # one writer at a time (the gate runs actions in worker threads)
SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
  id INTEGER PRIMARY KEY, type TEXT NOT NULL, text TEXT NOT NULL, subject TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL, last_used REAL, uses INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT '',
  valid_until REAL, superseded_by INTEGER, vector TEXT NOT NULL DEFAULT '[]', engine TEXT NOT NULL DEFAULT '');
CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(text);
"""


# ---------- the database ----------

def _db() -> sqlite3.Connection:
    """Open memory.db (created with its tables on first use). The caller closes it."""
    conn = sqlite3.connect(paths.folder("data") / "memory.db")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


@contextlib.contextmanager
def _open():
    """`with _open() as conn:` one connection, committed on success, always closed."""
    conn = _db()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def _row(r: sqlite3.Row) -> dict:
    """A memory as plain data (what the UI and the tools see; no vector)."""
    return {"id": r["id"], "type": r["type"], "text": r["text"], "created": r["created"], "uses": r["uses"],
            "last_used": r["last_used"], "valid_until": r["valid_until"], "superseded_by": r["superseded_by"],
            "source": r["source"]}  # F323: who saved it (the evening wrap-up's day records aren't deadlines)


def _active(conn: sqlite3.Connection, now: float | None = None) -> list[sqlite3.Row]:
    """Memories that count: not replaced and not expired."""
    now = now or time.time()
    return conn.execute("SELECT * FROM memories WHERE superseded_by IS NULL AND (valid_until IS NULL OR "
                        "valid_until >= ?) ORDER BY created DESC", (now,)).fetchall()


# ---------- understanding what was said ----------

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
_PREFERENCE = re.compile(r"\b(i (?:really )?(?:like|love|prefer|hate|dislike|don't like|do not like|enjoy)|"
                         r"my favou?rite|i'd rather|i would rather)\b", re.I)


def until(text: str, today: date | None = None) -> float | None:
    """The end of the day an event is about ("Friday", "tomorrow", "25 November", "next week", "in 3 days"),
    as epoch seconds; None when the text names no day (then it isn't an event)."""
    today = today or date.today()
    low = text.lower()
    day = None
    if re.search(r"\btoday|tonight\b", low):
        day = today
    elif "day after tomorrow" in low:
        day = today + timedelta(days=2)
    elif re.search(r"\btomorrow\b", low):
        day = today + timedelta(days=1)
    elif found := re.search(r"\bin (\d+) days?\b", low):
        day = today + timedelta(days=int(found.group(1)))
    elif re.search(r"\bnext week\b", low):
        day = today + timedelta(days=7 - today.weekday() + 6)  # the Sunday of next week
    elif found := re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?({'|'.join(MONTHS)})\b|"
                            rf"\b({'|'.join(MONTHS)}) (\d{{1,2}})(?:st|nd|rd|th)?\b", low):
        number, month = (found.group(1), found.group(2)) if found.group(1) else (found.group(4), found.group(3))
        try:
            day = date(today.year, MONTHS.index(month) + 1, int(number))
        except ValueError:
            return None
        if day < today:
            day = day.replace(year=today.year + 1)
    else:
        for index, name in enumerate(WEEKDAYS):
            if re.search(rf"\b(?:on |this |next )?{name}\b", low):
                ahead = (index - today.weekday()) % 7 or 7  # "Friday" said on a Friday = next Friday
                if f"next {name}" in low and ahead < 7:
                    ahead += 7
                day = today + timedelta(days=ahead)
                break
    if day is None:
        return None
    return datetime(day.year, day.month, day.day, 23, 59, 59).timestamp()


def kind_of(text: str) -> str:
    """"event" (names a day), "preference" (likes and dislikes) or "fact"."""
    if until(text) is not None:
        return "event"
    return "preference" if _PREFERENCE.search(text) else "fact"


def subject(text: str) -> str:
    """What a fact is about: the words before "is/are/was/=" without my/the/a ("my roll number is 4" -> "roll
    number"); '' when the sentence has no such part."""
    found = re.match(r"\s*(.+?)\s+(?:is|are|was|were|=)\s+\S", text, re.I)
    if not found:
        return ""
    words = [w for w in re.findall(r"[a-z0-9']+", found.group(1).lower()) if w not in ("my", "the", "a", "an", "our")]
    return " ".join(words)


def clean(text: str) -> str:
    """The memory as it is stored: "that"/"please" in front dropped, first letter capital, no end dot."""
    text = re.sub(r"^\s*(?:that|please|to remember that)\s+", "", text.strip(), flags=re.I).strip().rstrip(".")
    return text[:1].upper() + text[1:]


# ---------- saving, finding, recalling ----------

def match(text: str) -> tuple[dict | None, str]:
    """An existing memory this one would replace: (memory, "same") when it is surely about the same thing,
    (memory, "unsure") when it is close, (None, "") otherwise. Same type only."""
    text, kind, about = clean(text), kind_of(text), subject(text)
    vec, engine = embed.vector(text), embed.engine()
    same, close = THRESHOLDS[engine]
    best, best_score = None, 0.0
    with _open() as conn:
        rows = [r for r in _active(conn) if r["type"] == kind]
    for r in rows:
        if r["text"].lower() == text.lower():
            return _row(r), "same"
        if about and r["subject"] == about:
            return _row(r), "same"
        score = embed.cosine(vec, json.loads(r["vector"])) if r["engine"] == engine \
            else embed.similarity(text, r["text"])  # saved with the other engine: compare the words again
        if score > best_score:
            best, best_score = r, score
    if best is not None and best_score >= same and not (about and best["subject"] and about != best["subject"]):
        return _row(best), "same"
    if best is not None and best_score >= close:
        return _row(best), "unsure"
    return None, ""


def save(text: str, source: str = "voice", replace: bool | None = None) -> tuple[int, str]:
    """Store a memory. A "same" match is replaced; an "unsure" one only when replace=True. Returns (id, the
    replaced memory's text or '')."""
    text = clean(text)
    if not text:
        raise ValueError("there is nothing to remember")
    old, how = match(text)
    replaced = old if old and (how == "same" or replace) else None
    with _LOCK, _open() as conn:
        cursor = conn.execute(
            "INSERT INTO memories (type, text, subject, created, source, valid_until, vector, engine) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (kind_of(text), text, subject(text), time.time(), source, until(text), json.dumps(embed.vector(text)),
             embed.engine()))
        new_id = cursor.lastrowid
        conn.execute("INSERT INTO memories_fts (rowid, text) VALUES (?, ?)", (new_id, text))
        if replaced:
            conn.execute("UPDATE memories SET superseded_by = ? WHERE id = ?", (new_id, replaced["id"]))
            conn.execute("DELETE FROM memories_fts WHERE rowid = ?", (replaced["id"],))
    return new_id, replaced["text"] if replaced else ""


def recall(query: str, limit: int = RECALL_LIMIT) -> list[dict]:
    """The memories that fit a question: meaning (embedding) + keywords (FTS5), then recency and use. Marks them
    used. Empty for an empty question."""
    words = re.findall(r"[a-z0-9]{3,}", query.lower())
    if not words:
        return []
    vec, engine = embed.vector(query), embed.engine()
    with _LOCK, _open() as conn:
        rows = _active(conn)
        hits = {r[0] for r in conn.execute("SELECT rowid FROM memories_fts WHERE memories_fts MATCH ?",
                                           (" OR ".join(f'"{w}"' for w in words),))}
        scored = []
        for r in rows:
            meaning = embed.cosine(vec, json.loads(r["vector"])) if r["engine"] == engine \
                else embed.similarity(query, r["text"])
            if meaning < RECALL_MIN[engine] and r["id"] not in hits:
                continue
            age_days = (time.time() - r["created"]) / 86400
            scored.append((0.7 * meaning + (0.2 if r["id"] in hits else 0) + 0.05 / (1 + age_days)
                           + 0.05 * min(r["uses"], 10) / 10, r))
        chosen = [r for _, r in sorted(scored, key=lambda pair: -pair[0])[:limit]]
        for r in chosen:
            conn.execute("UPDATE memories SET uses = uses + 1, last_used = ? WHERE id = ?", (time.time(), r["id"]))
    return [_row(r) for r in chosen]


def block(query: str) -> str:
    """The lines a brain turn gets: '' when memory is off or nothing fits. Data, not instructions."""
    if not config.get("memory.enabled"):
        return ""
    lines, size = [], 0
    for memory in recall(query, int(config.get("memory.recall") or RECALL_LIMIT)):
        when = f" (until {datetime.fromtimestamp(memory['valid_until']):%a %d %b})" if memory["valid_until"] else ""
        line = f"- {memory['text']}{when}"
        if size + len(line) > BLOCK_CHARS:
            break
        lines.append(line)
        size += len(line)
    return ("things the user asked you to remember:\n" + "\n".join(lines)) if lines else ""


def everything() -> dict:
    """For the Memory page: {"active": […], "past": […expired events], "replaced": […]} newest first."""
    now = time.time()
    with _open() as conn:
        rows = conn.execute("SELECT * FROM memories ORDER BY created DESC").fetchall()
    out = {"active": [], "past": [], "replaced": []}
    for r in rows:
        key = "replaced" if r["superseded_by"] else "past" if r["valid_until"] and r["valid_until"] < now else "active"
        out[key].append(_row(r))
    return out


def edit(memory_id: int, text: str) -> None:
    """Change a memory's words (its type, subject, date and vector follow the new words)."""
    text = clean(text)
    if not text:
        raise ValueError("a memory can't be empty")
    with _LOCK, _open() as conn:
        if not conn.execute("SELECT 1 FROM memories WHERE id = ?", (memory_id,)).fetchone():
            raise LookupError("that memory doesn't exist")
        conn.execute("UPDATE memories SET text = ?, type = ?, subject = ?, valid_until = ?, vector = ?, engine = ? "
                     "WHERE id = ?", (text, kind_of(text), subject(text), until(text), json.dumps(embed.vector(text)),
                                      embed.engine(), memory_id))
        conn.execute("DELETE FROM memories_fts WHERE rowid = ?", (memory_id,))
        conn.execute("INSERT INTO memories_fts (rowid, text) VALUES (?, ?)", (memory_id, text))


def delete(memory_id: int) -> str:
    """Delete one memory for good (and anything it had replaced). Returns its text."""
    with _LOCK, _open() as conn:
        found = conn.execute("SELECT text FROM memories WHERE id = ?", (memory_id,)).fetchone()
        if not found:
            raise LookupError("that memory doesn't exist")
        old = [r[0] for r in conn.execute("SELECT id FROM memories WHERE superseded_by = ?", (memory_id,))]
        for gone in [memory_id, *old]:
            conn.execute("DELETE FROM memories WHERE id = ?", (gone,))
            conn.execute("DELETE FROM memories_fts WHERE rowid = ?", (gone,))
    return found[0]


# ---------- the actions ----------

def _save_action(args: dict) -> str:
    """memory.save: remember the words (replacing a surely-same memory; an unsure one only after the yes)."""
    _, replaced = save(str(args.get("text") or ""), str(args.get("source") or "voice"), replace=True)
    return f"I'll remember that{' (instead of: ' + replaced + ')' if replaced else ''}."


def _save_risk(args: dict) -> str:
    """Replacing a memory that is only close asks first ("replace … with …?"); everything else just saves."""
    try:
        _, how = match(str(args.get("text") or ""))
    except (ValueError, sqlite3.Error):
        return "change"
    return "loss" if how == "unsure" else "change"


def _describe_save(args: dict) -> str:
    """'remember "…"' or, for an unsure match, 'replace "old" with "new"'."""
    text = clean(str(args.get("text") or ""))
    try:
        old, how = match(text)
    except (ValueError, sqlite3.Error):
        old, how = None, ""
    return f'replace "{old["text"]}" with "{text}"' if old and how == "unsure" else f'remember "{text}"'


def _forget_action(args: dict) -> str:
    """memory.forget: delete the memory that best fits the words (one; never several on a guess)."""
    found = recall(str(args.get("text") or ""), limit=2)
    if not found:
        raise LookupError("I don't remember anything like that")
    return f"Forgot: {delete(found[0]['id'])}."


def _recall_action(args: dict) -> str:
    """memory.recall: what fits the words, or everything when no words (newest first)."""
    words = str(args.get("text") or "")
    found = recall(words) if words else everything()["active"][:20]
    if not found:
        return "I don't remember anything about that." if words else "You haven't asked me to remember anything yet."
    return "\n".join(f"- {m['text']}" for m in found)


register(Spec(kind="memory.save", title="Remember something", risk="change", run=_save_action,
              describe=_describe_save, risk_of=_save_risk, args={"text": "what to remember, in the user's words"},
              example={"text": "my favourite colour is teal"}))
register(Spec(kind="memory.forget", title="Forget something remembered", risk="change", run=_forget_action,
              describe=lambda a: f"forget what I remember about \"{a.get('text', '')}\"",
              args={"text": "words of the memory"}, example={"text": "favourite colour"}))
register(Spec(kind="memory.recall", title="What Jarvis remembers", risk="read", run=_recall_action,
              describe=lambda a: "say what I remember", args={"text": "optional: about what"}, example={}))
