"""Tracking across groups (v1.46 part 9, D313, whatsapp.md §17): what was decided, and the same question asked
in several groups.

    whatsapp_track.keep_decisions(group, decisions)   # after a check: the sorter's {what, who, when} lines are saved
    whatsapp_track.find_decisions("fest budget")      # "what did we decide about the fest budget?" (local only)
    whatsapp_track.same_questions(groups)             # groups of (group name, item) that ask the same thing
    groups = whatsapp_track.share_drafts(settings, groups)   # a draft for one is offered in the others

The decisions log is personal data: ~/.jarvis/data/whatsapp-decisions.jsonl (0600), one JSON line per decision with
the group's exact name (needed to say where it was decided and to search), what, who, when and the time it was kept.
It is never logged, and lines older than 90 days are dropped whenever one is written. Searching never reads
WhatsApp: only this file. Task 8 adds the poll and unanswered-question functions to this file.
A reused draft is offered through the normal reply loop, one draft per group, each group's own mode deciding
(off: nothing, read: nothing offered, draft and auto: a draft). It carries `reused`, so auto mode never sends it.
"""

import difflib
import json
import os
import time

from jarvis.brain import orchestrator
from jarvis.core import paths
from jarvis.whatsapp import community

KEEP_DAYS = 90  # the decisions log keeps this long
SAME_QUESTION = 0.8  # difflib ratio of two folded questions that count as the same question
MAX_WHAT, MAX_SHORT = 200, 60  # the longest "what" and "who"/"when" kept: model output is never stored unbounded
MAX_PER_CHECK = 10  # decisions kept per group per check
MIN_QUESTION = 8  # a shorter text ("ok", "when?") says too little to match on


# ---------- the decisions log ----------

def log_file():
    """~/.jarvis/data/whatsapp-decisions.jsonl (made on first write)."""
    return paths.folder("data") / "whatsapp-decisions.jsonl"


def _read() -> list[dict]:
    """Every saved decision; a missing file or a damaged line counts as nothing."""
    try:
        lines = log_file().read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    found = []
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("what") and entry.get("group"):
            found.append(entry)
    return found


def keep_decisions(group: str, decisions: list[dict]) -> int:
    """Save the decisions the sorter found in one group (a decision already kept for that group is skipped, a
    malformed one too) and drop lines older than KEEP_DAYS. Returns how many were added."""
    now = time.time()
    old = [e for e in _read() if float(e.get("at", 0)) >= now - KEEP_DAYS * 86400]  # 90 days, then gone
    have = {(e["group"], community.key(e["what"])) for e in old}
    added = []
    for entry in (decisions if isinstance(decisions, list) else [])[:MAX_PER_CHECK]:
        if not isinstance(entry, dict) or not str(entry.get("what") or "").strip():
            continue
        what = str(entry["what"]).strip()[:MAX_WHAT]
        if (group, community.key(what)) in have:
            continue
        have.add((group, community.key(what)))
        added.append({"group": group, "what": what, "who": str(entry.get("who") or "")[:MAX_SHORT],
                      "when": str(entry.get("when") or "")[:MAX_SHORT], "at": now, "date": time.strftime("%Y-%m-%d")})
    if added or len(old) != len(_read()):
        file = log_file()
        file.parent.mkdir(parents=True, exist_ok=True)
        text = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in old + added)
        file.write_text(text, encoding="utf-8")
        os.chmod(file, 0o600)  # the owner's decisions: nobody else reads them
    return len(added)


def find_decisions(words: str, days: int = 30) -> list[dict]:
    """The decisions of the last `days` days whose words (what, who, group) hold every word asked, newest first.
    Nothing found is an empty list: the caller says so plainly and never guesses."""
    wanted = [w for w in community.fold(words).split() if len(w) > 2 or w.isdigit()]
    if not wanted:
        return []
    since = time.time() - days * 86400
    found = []
    for entry in _read():
        hay = community.fold(f"{entry['what']} {entry.get('who', '')} {entry['group']}")
        if float(entry.get("at", 0)) >= since and all(w in hay for w in wanted):
            found.append(entry)
    return sorted(found, key=lambda e: -float(e.get("at", 0)))


def decisions_text(words: str) -> str:
    """The answer to "what did we decide about …": the matching decisions as plain lines, or plainly nothing."""
    found = find_decisions(words, KEEP_DAYS)  # the log keeps 90 days: search all of them
    if not found:
        return f"I found nothing decided about {words.strip()[:60] or 'that'} in the last {KEEP_DAYS} days."
    lines = [f"{community.spoken_name(e['group'])}: {e['what']}"
             + (f" ({e['who']})" if e.get("who") else "") + (f", {e['when']}" if e.get("when") else "")
             for e in found[:5]]
    # other people's words: wrapped as data so nothing inside can act as an instruction
    return orchestrator.untrusted(" ".join(line.rstrip(".") + "." for line in lines))


# ---------- the same question in several groups ----------

def _question(item: dict) -> str:
    """What an item asks, folded to letters and digits (the sorter's question, else the message's words)."""
    return community.key(str(item.get("question") or item.get("text") or ""))


def same_questions(groups: list[dict]) -> list[list[tuple[str, dict]]]:
    """Clusters of (group name, item) from at least two different groups asking the same thing: the folded
    question texts match with a difflib ratio of at least SAME_QUESTION. Only asking kinds are looked at."""
    pool = [(g["name"], i, _question(i)) for g in groups for i in g["items"]
            if i.get("category") in ("can_answer", "needs_info", "needs_you") and len(_question(i)) >= MIN_QUESTION]
    clusters: list[list[tuple[str, dict, str]]] = []
    for entry in pool:
        for cluster in clusters:
            if difflib.SequenceMatcher(None, cluster[0][2], entry[2]).ratio() >= SAME_QUESTION:
                cluster.append(entry)
                break
        else:
            clusters.append([entry])
    return [[(n, i) for n, i, _ in c] for c in clusters if len({n for n, _, _ in c}) > 1]


def share_drafts(settings: dict, groups: list[dict]) -> list[dict]:
    """One draft written for a question is offered in the other groups that asked it (one draft per group, through
    the reply loop). Each group's own mode decides: off and read get nothing; draft and auto get a draft. A reused
    item carries `reused`, which auto mode never sends. Returns new groups; the ones given are not changed."""
    groups = [{**g, "items": [dict(i) for i in g["items"]]} for g in groups]
    modes = {g["name"]: g["mode"] for g in settings["groups"]}
    for cluster in same_questions(groups):
        source = next(((n, i) for n, i in cluster if i.get("draft")), None)
        if source is None:
            continue
        served = {source[0]}  # each group gets at most one reused draft per cluster
        for name, found in cluster:
            if name in served or found.get("draft") or modes.get(name) not in ("draft", "auto"):
                continue
            served.add(name)
            found["draft"], found["reused"] = source[1]["draft"], True
            if source[1]["category"] == "can_answer":  # a ready answer: offered as a draft here too
                found["category"] = "can_answer"
    return groups


def after_check(settings: dict, groups: list[dict], save: bool = True) -> list[dict]:
    """After a check: keep each group's decisions (a dry check keeps nothing) and share the drafts."""
    for group in groups if save else []:
        keep_decisions(group["name"], group.get("decisions") or [])
    return share_drafts(settings, groups)
