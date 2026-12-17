"""Tracking across groups (v1.46 part 9, D313, whatsapp.md §17): what was decided, and the same question asked
in several groups.

    whatsapp_track.keep_decisions(group, decisions)   # after a check: the sorter's {what, who, when} lines are saved
    whatsapp_track.find_decisions("fest budget")      # "what did we decide about the fest budget?" (local only)
    whatsapp_track.same_questions(groups)             # groups of (group name, item) that ask the same thing
    groups = whatsapp_track.share_drafts(settings, groups)   # a draft for one is offered in the others

The decisions log is personal data: ~/.jarvis/data/whatsapp-decisions.jsonl (0600), one JSON line per decision with
the group's exact name (needed to say where it was decided and to search), what, who, when and the time it was kept.
It is never logged, and lines older than 90 days are dropped whenever one is written. Searching never reads
WhatsApp: only this file.
Poll results and "who hasn't answered" (part 8, D313) are reads of one confirmed group, never asked:

    text = await whatsapp_track.poll_text(conv, group)         # "Saturday 12, Sunday 5; 8 haven't voted"
    names = await whatsapp_track.unanswered(conv, group)       # members minus voters, or minus those who wrote
    text, failed = await whatsapp_track.poll_op(conv, given, busy)   # Claude's ops poll and unanswered

The member names come from the group's info panel (extension `members`) and go only into the answer for Claude, as
untrusted data; they are never logged and never saved.
A reused draft is offered through the normal reply loop, one draft per group, each group's own mode deciding
(off: nothing, read: nothing offered, draft and auto: a draft). It carries `reused`, so auto mode never sends it.
"""

import difflib
import json
import os
import re
import time

from jarvis.brain import orchestrator
from jarvis.core import log, paths
from jarvis.services import whatsapp_reply, whatsapp_sort
from jarvis.whatsapp import community
from jarvis.whatsapp.channel import Unavailable

logger = log.get("whatsapp")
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
        lines = log_file().read_bytes().decode("utf-8", errors="replace").splitlines()  # bad bytes cost one line
    except OSError:
        return []
    found = []
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("what") and entry.get("group") and _at(entry) is not None:
            found.append(entry)
    return found


def _at(entry: dict) -> float | None:
    """When an entry was kept as a number, or None when the line holds something else (such a line is skipped)."""
    try:
        return float(entry.get("at", 0))
    except (TypeError, ValueError):
        return None


def keep_decisions(group: str, decisions: list[dict]) -> int:
    """Save the decisions the sorter found in one group (a decision already kept for that group is skipped, a
    malformed one too) and drop lines older than KEEP_DAYS. Returns how many were added."""
    now = time.time()
    old = [e for e in _read() if _at(e) >= now - KEEP_DAYS * 86400]  # 90 days, then gone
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
        # written beside the file and renamed over it, so a crash never leaves a half-written log
        temp = file.with_suffix(".tmp")
        temp.write_text(text, encoding="utf-8")
        os.chmod(temp, 0o600)  # the owner's decisions: nobody else reads them
        os.replace(temp, file)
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
        if _at(entry) >= since and all(w in hay for w in wanted):
            found.append(entry)
    return sorted(found, key=lambda e: -_at(e))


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
            # I1: a needs_you item (an always-ask topic) or one from a person with a rule ("ask", "skip") never gets
            # a draft: the owner's rules decided it, and only a needs_info item can be lifted to can_answer below
            if found.get("category") == "needs_you" or community.person_rule(settings, found.get("sender", "")):
                continue
            served.add(name)
            found["draft"], found["reused"] = source[1]["draft"], True
            if source[1]["category"] == "can_answer":  # a ready answer: offered as a draft here too
                found["category"] = "can_answer"
    return groups


def after_check(settings: dict, groups: list[dict], save: bool = True) -> list[dict]:
    """After a check: keep each group's decisions (a dry check keeps nothing) and share the drafts."""
    for group in groups if save else []:
        try:
            keep_decisions(group["name"], group.get("decisions") or [])
        except (OSError, ValueError, TypeError) as error:  # a damaged log never stops a check
            logger.warning("the decisions log could not be kept: %s", type(error).__name__)
    return share_drafts(settings, groups)


# ---------- poll results and who hasn't answered (part 8, D313) ----------

SHOWN_NAMES = 40  # at most this many silent members are spoken; the rest is a count
READ_ERRORS = (LookupError, Unavailable, RuntimeError, TimeoutError, community.Outside)


def _plain_name(sender: str) -> str:
    """A sender as the member list writes it, folded to words: "Asha Singh (~Asha)" -> "asha singh", "~Mia" -> "mia"."""
    return community.fold(sender.split("(")[0].lstrip("~ "))


def _words(name: str) -> set[str]:
    """The whole words of a plain name ("asha singh" -> {"asha", "singh"}); "natasha" is never the word "asha"."""
    return set(re.findall(r"\w+", _plain_name(name)))


def _matching(names: list[str], who: set[str]) -> tuple[set[str], set[str], int]:
    """Which members a set of senders or voters stands for: (sure, maybe, unmatched). A name is SURE for the one
    member it fits: the same letters and digits, or all its whole words among the member's words ("~Asha" for "Asha
    Singh", never inside "Natasha Rao"). A name that fits two members (two Ravis) makes both of them MAYBE; a name
    that fits nobody (a phone number, a name saved differently) is counted in `unmatched`. The callers never call a
    maybe or an unmatched person silent: a guess about a real person is worse than saying "I can't tell"."""
    sure: set[str] = set()
    maybe: set[str] = set()
    unmatched = 0
    for one in {_plain_name(w): w for w in who if _plain_name(w)}.values():
        words = _words(one)
        exact = [n for n in names if community.key(_plain_name(n)) == community.key(_plain_name(one))]
        loose = [n for n in names if words and (words <= _words(n) or (len(_words(n)) and _words(n) <= words))]
        hit = exact or loose
        if not hit:
            unmatched += 1
        elif len(hit) == 1:
            sure.add(hit[0])
        else:
            maybe.update(hit)
    return sure, maybe, unmatched


def _note(count: int) -> str:
    """"" when every name was placed, else how many were not, in plain words for the answer."""
    return "" if not count else (f"{count} name{'s' if count != 1 else ''} couldn't be matched to a member, so up "
                                 f"to {count} of those counted as silent may have answered")


async def _poll(conv, group: str) -> dict | None:
    """The newest poll of a group as the extension reads it, or None when its messages hold no poll."""
    return (await conv.whatsapp.request("poll", {"group": group}, timeout=90) or {}).get("poll")


async def _members(conv, group: str) -> list[str]:
    """The group's member names (the owner left out) from its info panel; an empty list is an error, not 'nobody'."""
    found = (await conv.whatsapp.request("members", {"group": group}, timeout=90) or {}).get("members") or []
    names = [str(n).strip() for n in found if str(n).strip()]
    if not names:
        raise LookupError("I couldn't read the group's members")
    return names


def _voters(poll: dict, members: list[str]) -> tuple[set[str], int]:
    """(members the poll names as voters, how many voters could not be placed). Unplaced = names that match nobody
    or fit two members, plus votes with no name next to them (an option with more votes than names). When votes were
    cast but no names are shown at all, nobody can say who has not voted: a LookupError, never a count taken for an
    answer."""
    named = {v for o in poll["options"] for v in o.get("voters") or []}
    if not named and any(o.get("votes") != 0 for o in poll["options"]):
        raise LookupError("WhatsApp doesn't show who voted in this poll, so I can't tell who hasn't")
    sure, maybe, unmatched = _matching(members, named)
    hidden = sum(max(0, (o.get("votes") or 0) - len(o.get("voters") or [])) for o in poll["options"])
    return sure | maybe, unmatched + hidden  # a 'maybe' member is left out of the silent ones already


def _no_poll(group: str) -> str:
    """The plain answer when a group's messages hold no poll."""
    return f"I found no poll in {community.spoken_name(group)} among its latest messages."


async def poll_text(conv, group: str) -> str:
    """The newest poll in a group as one line ("Saturday 12, Sunday 5; 8 haven't voted"), wrapped as data (the
    question and names are other people's words). "haven't voted" is added only when the card names its voters;
    otherwise only the counts WhatsApp shows."""
    poll = await _poll(conv, group)
    if not poll:
        return _no_poll(group)
    counts = ", ".join(f"{o['name']} {o['votes']}" if o.get("votes") is not None else o["name"]
                       for o in poll["options"])
    line = f"{community.spoken_name(group)}: {poll.get('question') or 'a poll'} {counts}"
    if any(o.get("voters") for o in poll["options"]):
        try:
            members = await _members(conv, group)
            placed, unsure = _voters(poll, members)
            silent = len(members) - len(placed)
            line += f"; {silent} {'hasn' if silent == 1 else 'haven'}'t voted"
            line += f" ({_note(unsure)})" if unsure else ""
        except READ_ERRORS:  # the counts above are still true; only the rest is unknown
            line += "; I couldn't read the member list, so I can't say who hasn't voted"
    return orchestrator.untrusted(line + ".", "whatsapp")


async def _silent(conv, group: str, about: str) -> tuple[list[str], int]:
    """(the members who have not answered, how many voters or senders could not be placed). Raises LookupError
    with a plain reason when it can't be told (no poll, voters not shown, no question of the owner's)."""
    poll = await _poll(conv, group) if about != "question" else None
    if about == "poll" and not poll:
        raise LookupError(_no_poll(group))
    if poll:
        members = await _members(conv, group)
        placed, unsure = _voters(poll, members)
        return [m for m in members if m not in placed], unsure
    # the owner's last question: the newest of their own messages that asks something
    settings = community.load()
    messages = (await whatsapp_sort.read_group(conv, settings, group, 0)).get("messages") or []
    asked = [i for i, m in enumerate(messages) if m.get("from_me") and "?" in str(m.get("text") or "")]
    if not asked:
        raise LookupError("I can't see a question of yours in today's messages of that group")
    members = await _members(conv, group)
    sure, maybe, unmatched = _matching(members, {str(m.get("sender") or "") for m in messages[asked[-1] + 1:]
                                                 if not m.get("from_me") and m.get("sender")})
    return [m for m in members if m not in sure | maybe], unmatched


async def unanswered(conv, group: str, about: str = "") -> list[str]:
    """The members who haven't answered, in the member list's order: about "poll" = those the poll's voters leave
    out; about "question" = those who wrote nothing after the owner's last question (a message of theirs, a "?" in
    the owner's own) in today's messages; about "" = the poll when the group has one, else the question. A member
    whom a name might stand for (two Ravis) is never listed as silent; poll_op also says how many names could not
    be placed at all."""
    return (await _silent(conv, group, about))[0]


async def poll_op(conv, given: dict, busy: bool) -> tuple[str, bool]:
    """Claude's op poll (the newest poll's counts) and op unanswered (who hasn't voted or replied; about: poll or
    question, left out = whichever fits): reads, so nothing is asked. `busy`: a WhatsApp check is running and
    owns the page. Returns (text for Claude, is_error). The logs name the group only as "group 3"."""
    settings = community.load()
    spoken = str(given.get("group") or "")
    matches = community.find_groups(settings, spoken) if spoken else [g for g in [whatsapp_reply.focus_group()] if g]
    if len(matches) != 1:
        return ("NOT DONE: ask the user which group: " + ", ".join(community.spoken_name(n) for n in matches)
                if matches else f"NOT DONE: tell the user: {community.not_found(settings, spoken or 'that')}"), True
    if busy:
        return "A WhatsApp check is running; tell the user to ask again in a moment.", True
    group = matches[0]
    whatsapp_reply.set_focus(group)
    try:
        community.check_target(settings, group)
        if given.get("op") == "poll":
            return await poll_text(conv, group), False
        names, unsure = await _silent(conv, group, str(given.get("about") or ""))
    except READ_ERRORS as error:
        logger.info("whatsapp %s: poll read failed (%s)", community.label(settings, group), type(error).__name__)
        return f"error: {error}", True
    caveat = f" Careful: {_note(unsure)}." if unsure else ""
    if not names:
        return f"Nobody I can tell is still silent in {community.spoken_name(group)}.{caveat}", False
    more = f" and {len(names) - SHOWN_NAMES} more" if len(names) > SHOWN_NAMES else ""
    return orchestrator.untrusted(f"{len(names)} haven't answered in {community.spoken_name(group)}: "
                                  + ", ".join(names[:SHOWN_NAMES]) + more + ".", "whatsapp") + caveat, False
