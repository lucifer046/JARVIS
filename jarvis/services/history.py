"""Turn history, feedback and heard-text corrections: what was asked, how each turn went, names you corrected.

    summary = history.summarise(record, "done")   # one finished turn -> the Timeline's summary
    history.append_jsonl("turns.jsonl", summary)  # kept in ~/.jarvis/data (private files)
    history.remember_correction("make her", "Rekha", "voice")
    history.search("volume", before=None, limit=50)  # the History page: all saved turns, newest first
    history.today()                                   # the bar panel's numbers for today

Split out of services/conversation.py in v1.11 to keep that file under the size limit. The
conversation still owns the in-memory list (it publishes the events); this file only shapes and
stores the data.
"""

import contextlib
import json
import time

from jarvis.core import paths
from jarvis.stt import repair

HISTORY_SIZE = 200  # turns kept in memory and loaded back at start (the Timeline page)


def summarise(record: dict, status: str) -> dict | None:
    """The marks of a finished turn -> one summary dict, or None if nothing was asked of Jarvis."""
    if record.get("kind") == "say" or "decided" not in record["marks"] and "heard" not in record["marks"]:
        return None  # a plain `say`, or a turn cancelled before it began
    marks = record["marks"]
    summary = {key: record.get(key) for key in ("id", "at", "origin", "kind", "text", "tier", "action", "reply",
                                                "engine", "confidence", "repaired", "tools", "actions",
                                                "speculative")}
    summary["status"] = status
    summary["ms"] = {"heard": marks.get("heard"), "decided": marks.get("decided"),
                     "first_text": marks.get("first_text"), "brain_done": marks.get("brain_done"),
                     "first_words": marks.get("first_words"),
                     "total": round((time.perf_counter() - record["start"]) * 1000, 1),
                     **{k: v for k, v in (record.get("stt") or {}).items() if v is not None}}
    return summary


def remember_correction(heard: str, meant: str, origin: str) -> None:
    """Add the corrected name to vocab.txt and keep the correction in corrections.jsonl.

    In vocab.txt the name becomes a cloud keyterm and a sound-alike repair target; the
    corrections file ranks keyterms (stt/repair.py keyterms(): corrected names are sent first).
    """
    names = repair.vocabulary()
    if meant.lower() not in (n.lower() for n in names):
        repair.save_vocabulary([meant, *names])  # newest first: most likely to matter
    append_jsonl("corrections.jsonl", {"at": round(time.time(), 3), "heard": heard, "meant": meant, "origin": origin})


def now() -> float:
    """The time, rounded like every saved entry."""
    return round(time.time(), 3)


def read_jsonl(name: str) -> list[dict]:
    """Every entry of a file in ~/.jarvis/data, oldest first (a damaged line is skipped)."""
    file = paths.folder("data") / name
    entries = []
    for line in file.read_text(encoding="utf-8").splitlines() if file.exists() else []:
        with contextlib.suppress(json.JSONDecodeError):
            entries.append(json.loads(line))
    return entries


def search(query: str = "", before: str | None = None, limit: int = 50) -> list[dict]:
    """Saved turns whose request or reply contains `query` (any case), newest first.

    before: a turn id; only older turns are returned (the page's "Load more"). Turns you called
    wrong carry wrong=True. Reads the whole file: fine until retention arrives (TODO(v1.26)).
    """
    wrong = {f.get("turn") for f in read_jsonl("feedback.jsonl") if f.get("verdict") == "wrong"}
    words = query.lower().strip()
    found = []
    for turn in reversed(read_jsonl("turns.jsonl")):
        if before and str(turn.get("id", "")) >= before:
            continue
        if words and words not in f"{turn.get('text') or ''} {turn.get('reply') or ''}".lower():
            continue
        found.append({**turn, "wrong": turn.get("id") in wrong})
        if len(found) >= limit:
            break
    return found


def today() -> dict:
    """Today's numbers for the bar panel's Brain page (v1.18): requests, which brain answered them
    (tier: rule, learned, classifier, claude, sonnet, groq, local …), actions run and the median time
    to the first words. Turns where nothing was heard don't count."""
    midnight = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
    turns = [t for t in read_jsonl("turns.jsonl") if (t.get("at") or 0) >= midnight and t.get("text")]
    brains: dict[str, int] = {}
    for turn in turns:
        tier = turn.get("tier") or "other"
        brains[tier] = brains.get(tier, 0) + 1
    actions = sum(1 for t in turns for a in t.get("actions") or [] if a.get("status") == "done")
    firsts = sorted(t["ms"]["first_words"] for t in turns if (t.get("ms") or {}).get("first_words"))
    median = firsts[len(firsts) // 2] if firsts else None
    return {"requests": len(turns), "brains": brains, "actions": actions, "first_words_ms": median}


def corrections(limit: int = 100) -> list[dict]:
    """Your heard-text corrections, newest first (the Memory page)."""
    return list(reversed(read_jsonl("corrections.jsonl")))[:limit]


def append_jsonl(name: str, entry: dict) -> None:
    """Add one JSON line to a private file in ~/.jarvis/data."""
    file = paths.folder("data") / name
    with open(file, "a", encoding="utf-8") as out:
        out.write(json.dumps(entry, default=str) + "\n")
    file.chmod(0o600)


def load_turns() -> list[dict]:
    """The last HISTORY_SIZE turn summaries from turns.jsonl (skipping any damaged line)."""
    return read_jsonl("turns.jsonl")[-HISTORY_SIZE:]
