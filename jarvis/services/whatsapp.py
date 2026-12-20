"""The WhatsApp assistant's flows (v1.19 part 4, whatsapp.md §7): "check my WhatsApp" and "what did I miss in X?".

    text = await whatsapp.check(conv)                       # every confirmed group with new messages
    text = await whatsapp.summary(conv, "creative core")    # one group, matched by its spoken name
    text, failed = await whatsapp.tool(conv, {"op": "check"})   # Claude's `whatsapp` tool

How a check goes:
  1. unread counts for the confirmed groups (the extension; nothing outside the community is reported)
  2. each group with new messages is read: today's messages (from 00:00; before `day_start_hour`, 06:00, also
     yesterday's) and every unread one even if older, up to `context_messages` (70) in total (F9, D125); when the
     group has saved summaries, the messages after the newest one are new, up to 40 before them come along as the
     conversation so far, and the summaries of what is older go along (F10, F385, D304)
  3. Claude Haiku sorts each group in ONE tool-less request (orchestrator.ask_once): a summary, and items
     needs_you / can_answer / fyi / ignore, as JSON, each with a reply written the way the owner types (their
     style card and own messages, D298), in the message's language. Messages go in as <untrusted> data: it can only
     propose, never act (whatsapp.md §9)
  4. a short spoken digest: what needs you first (mentions and replies to you before the rest), what
     Jarvis could answer, how many are updates
After the digest (part 6): replies in `auto` groups go out by themselves within the limits, then Jarvis says
what it sent (services/whatsapp_auto.py, D114); then ready drafts and what needs you are offered, and the reply
loop (services/whatsapp_reply.py) takes it from there. A check nobody asked for (periodic or real-time) says at
once only a message that tags the owner and needs them; the rest waits for one round-up an hour (F254, D210).
Nothing is sent from this file itself. The last check is kept in memory only (`LAST`), never written to disk.
Logs name groups by number, never by name. Reading and sorting one group, and the digest, are in
services/whatsapp_sort.py. What waits for the owner is kept true (F381): each sort is shown it and says what the
new messages settled, and before a round-up the groups with something waiting are read again.

Through Claude's tool a check runs in the BACKGROUND: the tool answers at once and Jarvis says the digest
itself when it's ready (Claude waits at most 60 s for a tool; a check of 7 busy groups took ~100 s). Groups
are read one at a time but sorted in parallel (up to SORTING at once). "Stop" / "cancel" stops a check.
"""

import asyncio
import contextlib
import re
import time

from jarvis.brain import orchestrator
from jarvis.core import log
from jarvis.services import (
    delivery,
    whatsapp_archived,
    whatsapp_auto,
    whatsapp_direct,
    whatsapp_join,
    whatsapp_later,
    whatsapp_learn,
    whatsapp_notes,
    whatsapp_reply,
    whatsapp_sort,
    whatsapp_track,
)
from jarvis.services.whatsapp_notes import nothing_new
from jarvis.services.whatsapp_sort import (  # noqa: F401  (reading, sorting, the digest; reachable as whatsapp.X)
    SPOKEN_ITEMS,
    deadline_of,
    digest,
    facts_file,
    messages_text,
    parse_sorting,
    read_group,
    read_new,
    read_window,
    sentence,
    sort_messages,
    system_prompt,
)
from jarvis.services.whatsapp_window import open_app, reopen_if_closed  # noqa: F401  (main.py uses open_app)
from jarvis.whatsapp import channel, community
from jarvis.whatsapp.channel import Unavailable
from jarvis.whatsapp.community import spoken_name

logger = log.get("whatsapp")
MODEL_BRAINS = ("claude", "sonnet")  # your WhatsApp messages go to Claude only (owner's choice, D103)
LAST: dict = {}  # the latest check (or summary): {"at", "groups": [...]}, for part 5's reply loop
# F447: a group whose read failed, {name: (when, why)}, kept in memory only. A check nobody asked for leaves it out for
# SKIP_AFTER_FAIL_S, so one group that won't open isn't tried again (typed into WhatsApp's search) every minute or two
# F449: a pause ends when the extension connects again (a reload or an update may have fixed what failed)
FAILED: dict[str, tuple[float, str, int]] = {}
SKIP_AFTER_FAIL_S = 15 * 60
RUNNING: dict = {}  # {"task": the background check started by Claude's tool}


# ---------- the flows ----------

def _ready(conv) -> dict:
    """The settings, once WhatsApp is usable: a community with confirmed groups and the link set up. The
    extension need NOT be connected yet: the channel starts the WhatsApp app itself when a request needs it (F17)."""
    settings = community.load()
    if not [g for g in settings["groups"] if g["mode"] != "off"]:
        raise LookupError("no WhatsApp groups are set up: confirm them in Settings, WhatsApp")
    if conv.whatsapp is None:
        raise Unavailable("WhatsApp isn't set up")
    return settings


async def check(conv, save: bool = True, counts: list[dict] | None = None, held: bool = False) -> str:
    """'Check my WhatsApp': sort every confirmed group with new messages and return the spoken digest.
    save=False (a dry check): no summaries are saved (F10). counts: the unread counts to use instead of scanning
    the whole chat list (a real-time check already knows them, D131). held=True (a check the owner asked for):
    what checks by themselves kept for the hourly round-up is in the digest too (F254)."""
    settings = _ready(conv)
    partial, archived_note = False, ""
    if counts is None:
        found = await conv.whatsapp.request("unread", timeout=150)
        counts, archived_note = await whatsapp_archived.after_scan(conv, settings, found)  # D315: archived groups
        partial = bool(found.get("partial"))
    allowed = {g["name"] for g in settings["groups"] if g["mode"] != "off"}
    fresh = [c for c in counts if c["group"] in allowed and c["unread"] > 0]
    # F485: and those whose newest message was opened on the phone first (no badge, newer than the summaries)
    fresh += [c for c in counts if c["group"] in allowed and not c["unread"]
              and whatsapp_notes.behind(c["group"], str(c.get("time") or ""))]
    if len(fresh) == 1:  # F2: one group with news: "that group" means it now
        whatsapp_reply.set_focus(fresh[0]["group"])
    # F130: WhatsApp on a hidden workspace can't draw more of its chat list, so only the most recent chats were seen
    only_recent = " (WhatsApp is on another workspace, so I only checked your most recent chats.)" if partial else ""
    only_recent += archived_note
    if not fresh:
        # F254: those messages are summarised already, so without this the answer would be "nothing new"
        if held:
            await refresh_held(conv, settings)  # F381: what was answered meanwhile isn't said
        kept = whatsapp_auto.take_held() if held else []
        LAST.update(at=time.time(), groups=kept)
        return (digest(kept) if kept else "Nothing new in your WhatsApp groups.") + only_recent
    # reading goes one group at a time (one WhatsApp page); each group's sorting starts as soon as it is
    # read, while the next one is being read (the first live check took ~100 s one after another)
    sorting, failed, read_any, joining = [], [], False, {}
    try:
        for c in fresh:
            read = await _read_one(conv, settings, c)
            if isinstance(read, str):  # F447: this group couldn't be read; the others still are
                failed.append((c["group"], read))
                continue
            messages, notes = read
            read_any = True
            if nothing_new(messages, notes):
                # F247 (11-30 13:03): read in a hidden window, the chat stays unread, so the same 3 messages came
                # back (never fewer than the unread count) and were said again; nothing after the summary = no news
                logger.info("whatsapp %s: nothing after the last summary", community.label(settings, c["group"]))
                continue
            waiting = open_items(c["group"]) if save else []  # F381: a dry check changes nothing
            # D324 (the owner 12-18: "one AI decides, not code rules"): paused. Join in's own model call and its rules
            # (20-minute window, topic lists, its own limits) ran beside the sorter; the sorter now makes the one
            # decision per group (reply, react, ask the owner or nothing) and joins general chat in a Join in group
            # itself (whatsapp_sort.join_line). Remove later if it stays this way
            # joining[c["group"]] = asyncio.create_task(whatsapp_join.consider(settings, c["group"], messages))
            sorting.append(asyncio.create_task(sort_messages(settings, c["group"], c["unread"], messages, notes,
                                                             save, waiting)))
        groups = list(await asyncio.gather(*sorting))
        # D324: paused with Join in's own call above
        # for group in groups:  # a join-in or heads-up joins the group's sorted items (one at most)
        #     if (task := joining.get(group["name"])) is not None and (found := await task):
        #         add_join_in(settings, group, found, save)
    finally:
        for task in [*sorting, *joining.values()]:  # stopped (or a read failed): nothing goes on in the background
            task.cancel()
    if failed and not read_any:  # F447: nothing could be read at all: the check failed (said, or logged if periodic)
        raise RuntimeError(failed[0][1])
    only_recent += "".join(f" (I couldn't read {spoken_name(name)}: {why}.)" for name, why in failed)
    for group in groups if save else []:
        settle(group)
    if save:  # F451: the written summary of how the owner texts, when new messages of theirs make it due
        _learn_later()
    groups = whatsapp_track.after_check(settings, groups, save)  # part 9: decisions kept, drafts shared
    if held:  # F254: taken only now, so a check that failed leaves the round-up waiting
        await refresh_held(conv, settings, skip={g["name"] for g in groups})
        groups = whatsapp_auto.merge(whatsapp_auto.take_held(), groups)
    LAST.update(at=time.time(), groups=groups)
    if not groups:  # every group with an unread count had been summarised already (F247)
        return "Nothing new in your WhatsApp groups." + only_recent
    return digest(groups) + only_recent


def add_join_in(settings: dict, group: dict, found: dict, save: bool) -> None:
    """Add Join in's item (or heads-up) to a sorted group's items. F470: the sorter now replies to general chat too, so
    a join-in is left out when the sorter already answers the same message, or already replies in that group in this
    check (two replies at once from the owner would read like a bot). F469: a join-in that will be offered (not sent
    by itself) counts towards Join in's limits now; one sent by itself counts when it is sent (whatsapp_auto.run). A
    dry check (save=False) counts nothing."""
    if found.get("join"):
        answered = {i["message_id"] for i in group["items"] if i["category"] == "can_answer"}
        replying = any(i["category"] == "can_answer" and i.get("draft") for i in group["items"])
        if found["message_id"] in answered or (found.get("draft") and replying):
            logger.info("whatsapp %s: join in left to the sorted reply", group["label"])
            return
        if save and not settings.get("join_send"):
            whatsapp_join.joined(group["name"])
    group["items"].append(found)


def _learn_later() -> None:
    """Write the style summary in the background (F451): a few seconds of Haiku must not hold up the digest. One at a
    time; the task is kept so it isn't collected before it ends."""
    if not whatsapp_learn.summary_due() or (LEARNING.get("task") and not LEARNING["task"].done()):
        return
    LEARNING["task"] = asyncio.get_running_loop().create_task(whatsapp_learn.refresh_summary())


LEARNING: dict = {}  # {"task": the style summary being written}


async def _read_one(conv, settings: dict, count: dict) -> tuple[list[dict], list[dict]] | str:
    """One group's new messages for check(), or why they couldn't be read (F447). A group that won't open (the
    extension refused it, or it timed out) no longer stops the whole check: before, the first group in the list
    failed the same way every minute or two and no other group was ever read. A check nobody asked for leaves out a
    group that failed in the last SKIP_AFTER_FAIL_S; one the owner asked for always tries again. WhatsApp itself
    missing (Unavailable) and Claude failing (BrainError) still end the check, as they would for every group."""
    name = count["group"]
    label = community.label(settings, name)
    failed_at, why, connection = FAILED.get(name, (0.0, "", 0))
    same_link = connection == getattr(conv.whatsapp, "connections", 0)
    if channel.BACKGROUND.get() and same_link and time.time() - failed_at < SKIP_AFTER_FAIL_S:
        logger.info("whatsapp %s: left out of this check (its read failed %d min ago)", label,
                    (time.time() - failed_at) // 60)
        return why
    try:
        read = await read_new(conv, settings, name, count["unread"])
    except orchestrator.BrainError:
        raise  # a BrainError is a RuntimeError too: Claude failing fails every group, not just this one
    except (RuntimeError, TimeoutError) as error:
        why = str(error) or type(error).__name__
        FAILED[name] = (time.time(), why, getattr(conv.whatsapp, "connections", 0))
        # logs name groups by number: the extension's message may hold the group's name
        logger.info("whatsapp %s: not read (%s)", label, why.replace(name, label))
        return why
    FAILED.pop(name, None)
    return read


# ---------- what still waits for the owner (F381) ----------

def open_items(name: str) -> list[dict]:
    """What still waits for the owner in one group, from the round-up and the reply loop, once each (for the sorter,
    which says which the new messages settled)."""
    found: dict = {}
    for entry in whatsapp_auto.waiting(name) + whatsapp_reply.open_items(name):
        found.setdefault(entry["message_id"] or entry["what"], entry)
    return list(found.values())


def settle(group: dict) -> None:
    """What the sorter found settled leaves the round-up and the reply loop (and the summaries: sort_messages)."""
    ids = {w["message_id"] for w in group.get("settled") or [] if w["message_id"]}
    if ids:
        whatsapp_auto.settle(group["name"], ids)
        whatsapp_reply.settle(group["name"], ids)


async def refresh_held(conv, settings: dict, skip: set[str] | None = None) -> None:
    """F381 (12-11 21:58: the round-up asked about a question already answered in that group): before what is held
    is said, each group with something still waiting (not just sorted, `skip`) is read again from its last summary.
    The owner's own replies typed on the phone make no unread count, so no check reads them otherwise. That read is
    only for what is settled: nothing in it is news (the checks already found that). A failed read changes nothing."""
    if getattr(conv, "whatsapp", None) is None:  # WhatsApp isn't set up: nothing can be read
        return
    for name in dict.fromkeys(g["name"] for g in whatsapp_auto.HELD["groups"]):
        waiting = open_items(name)
        if name in (skip or set()) or not waiting:
            continue
        try:
            messages, notes = await read_new(conv, settings, name, 0)
            if not messages or nothing_new(messages, notes):
                continue  # nothing written there since: nothing can have settled it
            for message in messages:
                message["seen"] = True  # "--- nothing new ---": the sorter only says what is settled
            settle(await sort_messages(settings, name, 0, messages, notes, waiting=waiting))
        except (Unavailable, RuntimeError, TimeoutError, LookupError, community.Outside) as error:
            logger.info("whatsapp %s: not read again before the round-up (%s)", community.label(settings, name),
                        type(error).__name__)


async def summary(conv, spoken: str) -> str:
    """'What did I miss in X?': one group's new messages summarised, and what in it needs you."""
    settings = _ready(conv)
    matches = community.find_groups(settings, spoken)
    if not matches:
        return community.not_found(settings, spoken)
    if len(matches) > 1:
        return "Which one: " + ", ".join(spoken_name(n) for n in matches) + "?"
    name = matches[0]
    # F130: only this group's row (it used to scan every chat: 80 s with WhatsApp on a hidden workspace)
    found = await conv.whatsapp.request("unread", {"only": [name]}, timeout=30)
    counts = {c["group"]: c["unread"] for c in found["groups"]}
    whatsapp_reply.set_focus(name)  # F2: "delete my last message there" now means this group
    messages, notes = await read_new(conv, settings, name, counts.get(name, 0))
    if notes and nothing_new(messages, notes):  # F10: nothing after the newest summary: answer from it
        newest = notes[-1]
        # F21: and what in it still needs you (this answer used to drop the open items, a regression from F10)
        still = " ".join(sentence(o) for o in newest.get("open") or [] if o.strip())
        still = f" Still open: {still}" if still else ""
        return (f"{spoken_name(name)}: nothing new since the {time.strftime('%H:%M', time.localtime(newest['at']))} "
                f"summary. {newest.get('summary', '')}{still}").strip()
    if not messages:  # F9: nothing today and nothing unread: nothing for Claude to sort
        return f"{spoken_name(name)}: nothing new today."
    group = await sort_messages(settings, name, counts.get(name, 0), messages, notes, waiting=open_items(name))
    settle(group)
    LAST.update(at=time.time(), groups=[group])
    needs = [i for i in group["items"] if i["category"] == "needs_you"]
    parts = [f"{spoken_name(name)}: {group['summary'] or 'I could not summarise it.'}"]
    if needs:
        parts.append(f"{len(needs)} thing{'s' if len(needs) != 1 else ''} need you: "
                     + " ".join(sentence(i["question"] or i["reason"]) for i in needs[:SPOKEN_ITEMS]))
    return " ".join(parts)


async def tool(conv, given: dict) -> tuple[str, bool]:
    """Claude's `whatsapp` tool: op check | summary (group=…) | sent | send (group, to, text: the user's own
    words; tag: people to @mention, F142; the gate reads it back and asks) | delete (group: Jarvis's own last
    send there, asked first) | edit (group; old -> new, or text: the whole new words; F141, asked first) |
    open (group=…) | close (the open chat): community groups only (D116); later (do: list, cancel, send_missed;
    D313: sends scheduled with op send's in_minutes or at).
    Returns (text for Claude, is_error); check and summary AT ONCE:
    the work runs in the background and Jarvis speaks the result itself when it is ready. (Claude waits at
    most 60 s for a tool, mcp_server.py; the first live check took ~100 s and Claude gave up on it.)
    Your messages go only to Claude (never Groq or the local model)."""
    if orchestrator.answering() not in MODEL_BRAINS:
        return "WhatsApp works only with Claude; tell the user to try again when Claude is available.", True
    op = str(given.get("op") or "check")
    if op == "sent":  # "what did you send today?": the owner's own sends, from memory (nothing is read)
        return whatsapp_direct.sent_today(), False
    if op == "stop":  # F32: "skip the check" in a longer sentence; Claude says only what really happened
        stopped = await stop()
        whatsapp_reply.end()
        return ("done: stopped the WhatsApp check." if stopped else "No WhatsApp check was running."), False
    if op == "decisions":  # part 9: searched in the saved log, never read from WhatsApp again
        return whatsapp_track.decisions_text(str(given.get("words") or given.get("text") or "")), False
    if op == "later":  # D313: what is scheduled, cancel it, or send a missed one now
        return await whatsapp_later.tool(conv, given, orchestrator.answering() or "claude")
    if op not in ("check", "summary", "refresh", "send", "react", "delete", "edit", "open", "close", "links",
                  "poll", "unanswered", "chat"):
        return (f"unknown op {op!r}: use check, summary, refresh, sent, stop, later, decisions, poll, unanswered, "
                "send, react, chat, delete, edit, open, close or links"), True
    try:
        _ready(conv)  # say at once what is missing, instead of after a wait
    except (LookupError, Unavailable) as error:
        return f"error: {error}", True
    if op in ("poll", "unanswered"):  # D313: reads of one group's poll and members, never asked
        return await whatsapp_track.poll_op(conv, given, running())
    if op == "send":  # the last check's messages tell which message a reply answers
        return await whatsapp_direct.direct(conv, given, LAST.get("groups") or [], orchestrator.answering() or "claude")
    if op == "react":  # D313: an emoji on one message, asked first like a send
        return await whatsapp_direct.react(conv, given, LAST.get("groups") or [], orchestrator.answering() or "claude")
    if op == "chat":  # D313: mute, pin, archive or mark read one group's row; the group is opened first (marks it read)
        return await whatsapp_direct.housekeeping(conv, given, orchestrator.answering() or "claude")
    if op == "delete":  # Jarvis's own last send (in that group): the daemon finds it, the gate asks
        return await whatsapp_direct.delete_last(conv, given, orchestrator.answering() or "claude")
    if op == "edit":  # F141: the owner's newest message there, changed in place with WhatsApp's Edit (asked first)
        return await whatsapp_direct.edit_last(conv, given, orchestrator.answering() or "claude")
    if op == "links":  # F112: the links shared in a group today, so Claude can open one with the browser tool
        return await links(conv, str(given.get("group") or ""))
    if op in ("open", "close"):  # D116: navigation inside the community only, through the gate
        return await whatsapp_direct.open_or_close(conv, op, str(given.get("group") or ""),
                                                   orchestrator.answering() or "claude")
    if running():
        return "A WhatsApp check is already running; tell the user its result comes in a moment.", False
    if op == "refresh":  # F10: "refresh that group": its saved summaries go, and the day is read fresh
        matches = community.find_groups(community.load(), str(given.get("group") or "")) if given.get("group") \
            else [g for g in [whatsapp_reply.focus_group()] if g]
        if len(matches) != 1:
            return "NOT DONE: ask the user which group to refresh.", True
        whatsapp_notes.forget(matches[0])
        given = {**given, "group": spoken_name(matches[0])}
    work = summary(conv, str(given.get("group") or "")) if op in ("summary", "refresh") else check(conv, held=True)
    RUNNING["task"] = asyncio.create_task(_in_background(conv, work))
    RUNNING["periodic"] = False
    return ("WhatsApp is being read now; this takes up to a minute and Jarvis says the result by itself. Tell "
            "the user in a few words that you're checking. Say nothing about the messages."), False


LINK = re.compile(r"https?://[^\s<>\"')\]]+")  # an address written in a message's text
LINKS_SHOWN = 10


async def links(conv, spoken: str) -> tuple[str, bool]:
    """F112 (11-21 20:33: "open the Canva link from that group in Chrome" was impossible): the links in one group's
    messages of today, newest first, with who sent them, as untrusted data. Opening one is a separate browser
    action through the gate. The group is the one named, else the chat just used ("that group")."""
    settings = community.load()
    matches = community.find_groups(settings, spoken) if spoken else [g for g in [whatsapp_reply.focus_group()] if g]
    if len(matches) != 1:
        return ("NOT DONE: ask the user which group: " + ", ".join(spoken_name(n) for n in matches) if matches
                else f"NOT DONE: tell the user: {community.not_found(settings, spoken or 'that')}"), True
    if running():
        return "A WhatsApp check is running; tell the user to ask again in a moment.", True
    community.check_target(settings, matches[0])
    read = await read_group(conv, settings, matches[0], unread=0)
    found = []
    for message in reversed(read.get("messages") or []):  # the extension reads oldest first
        who = "you" if message.get("from_me") else (message.get("sender") or "someone")
        for url in dict.fromkeys([*(message.get("links") or []), *LINK.findall(message.get("text") or "")]):
            found.append(f"{who} ({message.get('time') or 'today'}): {url}")
    whatsapp_reply.set_focus(matches[0])
    if not found:
        return f"No links were shared in {spoken_name(matches[0])} today.", False
    return (orchestrator.untrusted("\n".join(found[:LINKS_SHOWN]), "whatsapp") + "\nNewest first. To open one, use "
            "the browser tool, op open, with its url (only when the user asks)."), False


def group_keyterms() -> list[str]:
    """The confirmed groups' names as they are spoken ("All Zonal Coordinators"), for the cloud speech
    engine's keyterms (F1: "regional" was heard as "personal"), then the names of the people who wrote in the last
    check (F140, 11-23: "Rahul" was heard as "Hush", then "Rahool"), at most PEOPLE_TERMS. Empty when nothing is
    set up."""
    settings = community.load()
    groups = [spoken_name(g["name"]) for g in settings["groups"] if g["mode"] != "off"]
    people: list[str] = []
    for group in LAST.get("groups") or []:
        for item in group.get("items") or []:
            # "Rahul Kumar (~Rahul)" or "+91 98…": only plain words count; a phone number is no help to speech
            name = re.sub(r"[^\w\s]", " ", str(item.get("sender") or "")).strip()
            if name and not any(ch.isdigit() for ch in name) and name not in people:
                people.append(" ".join(name.split()))
    return groups + people[:PEOPLE_TERMS]


PEOPLE_TERMS = 30  # the speech engine takes a limited list; group names come first


def running() -> bool:
    """Is a background WhatsApp check running?"""
    task = RUNNING.get("task")
    return task is not None and not task.done()


async def stop() -> bool:
    """Stop a background check ("stop", "cancel", Super+Z's stop). True if one was running."""
    task = RUNNING.get("task")
    if task is None or task.done():
        return False
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    return True


async def _in_background(conv, work, periodic: bool = False) -> None:
    """Run a check or summary, then, once Jarvis has finished the turn in progress (Claude's "I'm checking"
    reply): say the digest, send what auto mode may send, and offer the rest. Failures are said plainly too: a
    check you asked for never just ends. A check nobody asked for (periodic) speaks by _by_itself's rules (F254)
    and only logs a failure."""
    whatsapp_reply.end()  # an older loop must not take the words meant for this check ("stop" during a countdown)
    if periodic:  # F38: a check nobody asked for never opens WhatsApp (this task's context only)
        channel.BACKGROUND.set(True)
    started = time.time()
    check_state(f"A WhatsApp check is running now (started {time.strftime('%H:%M')}); Jarvis says its result.")
    try:
        text = await work
    except orchestrator.BrainError as error:  # first: BrainError is a RuntimeError, caught below otherwise
        text = f"I couldn't sort your WhatsApp messages: {error}."
    except (LookupError, Unavailable, RuntimeError, TimeoutError, community.Outside) as error:
        text = f"I couldn't check WhatsApp: {error}."
    except Exception as error:  # anything else would end the task silently and the user would hear nothing
        logger.exception("WhatsApp check failed")
        text = f"I couldn't check WhatsApp: something went wrong ({type(error).__name__})."
    else:
        if periodic:
            await _by_itself(conv, started)
            return
        groups = LAST.get("groups") or []
        logger.info("check finished (%d groups, %.0f s)", len(groups), time.time() - started)
        await _tell(conv, text, groups, groups)
        return
    check_state("")
    if periodic:
        logger.info("periodic WhatsApp check: %s", _no_names(text))  # nobody asked: logged, not said
        return
    await say(conv, text)


def _no_names(text: str) -> str:
    """The text with every confirmed group's name replaced by its number, for the log (F447: an extension's error
    such as "I couldn't make sure there's only one group named X" put a group's name in the log)."""
    settings = community.load()
    for group in sorted(settings["groups"], key=lambda g: -len(g["name"])):  # longest first: a name inside another
        text = text.replace(group["name"], community.label(settings, group["name"]))
    return text


# ---------- checks by themselves (part 7, D103 #9: the owner's switch, off by default) ----------

async def _by_itself(conv, started: float) -> None:
    """A check nobody asked for has finished (F254, D210; the owner, 11-30: "it announces very frequently", a digest
    every few minutes even when nothing needed them). Auto replies go out now and are said (undo has a time limit);
    a message that tags the owner and only they can answer is said now; the rest waits for the hourly round-up.
    F255: the moment is the delivery router's (focus, study mode, a share, a film count too), and a tag is urgent:
    it cuts through focus and a film, never a call or a share; the round-up waits until the moment is over."""
    groups = LAST.get("groups") or []
    urgent, rest = whatsapp_auto.split_urgent(groups)
    whatsapp_auto.hold(rest)
    if groups and whatsapp_reply.active():
        # F472: checks now run while the owner is being asked about a reply. What may go out by itself goes (its
        # report waits, like in a call); the rest, tags too, waits for the next check after the question, so the
        # question being asked is never replaced and its "yes" never goes to something new
        whatsapp_auto.hold([{**g, "new": 0} for g in urgent])  # its new messages are counted once, in `rest`
        whatsapp_auto.HELD["said_at"] = 0.0  # said by the first check after the question, not an hour later
        whatsapp_auto.save_held()
        await whatsapp_auto.run(conv, groups, _later)
        logger.info("check finished (%d groups, %.0f s): kept, a reply question is waiting", len(groups),
                    time.time() - started)
        return
    if not groups and not whatsapp_auto.roundup_due():
        check_state("")  # nothing new and nothing waiting: a check nobody asked for says nothing
        # F505 (12-21): such checks left no line, so the log couldn't show they ran at all
        logger.info("check finished (0 groups, %.0f s): nothing new", time.time() - started)
        return
    now = time.localtime()  # F505: a check in quiet hours keeps everything for the morning, the urgent too
    why = "quiet hours" if community.in_quiet_hours(community.load(), now.tm_hour, now.tm_min) \
        else await delivery.why_not(conv)
    if why and not (urgent and delivery.may_say(why, "urgent")):  # D131: the tag is said later, the round-up waits
        await whatsapp_auto.run(conv, groups, _later)
        check_state("")
        if urgent:
            text, offered = whatsapp_sort.urgent_text(urgent), whatsapp_reply.offer(urgent)
            whatsapp_auto.keep_for_later(text + " " + offered)
            whatsapp_reply.hold()  # F56: an offer nobody heard must not take the owner's next "yes"
            # F56 (11-21 10:51): Claude was told nothing, so "send all one by one" got "do you mean the screen
            # share?". Now it knows what is held, and that the owner's words for the replies go to the loop
            check_state(f"A WhatsApp check finished at {time.strftime('%H:%M')} while Jarvis couldn't speak "
                        f"({why}); not said yet: {text} {offered.strip()} If the user asks about it, tell them "
                        "this; 'send all', 'one by one' or 'reply to them' starts the replies.")
        if why == "in a call":  # F502: shown quietly now, said right after the call
            whatsapp_auto.kept_in_call(conv, groups)
        logger.info("WhatsApp check kept for later (%s)", why)  # the round-up waits until Jarvis may speak
        return
    if not urgent and whatsapp_auto.roundup_due():  # F381: what was answered meanwhile isn't said
        await refresh_held(conv, community.load(), skip={g["name"] for g in groups})
    told = urgent or (whatsapp_auto.take_roundup() if whatsapp_auto.roundup_due() else [])
    text = whatsapp_sort.urgent_text(told) if urgent else (digest(told) if told else "")
    logger.info("check finished (%d groups, %.0f s): %s", len(groups), time.time() - started,
                "a tag said at once" if urgent else "the hourly round-up" if text else "kept for the round-up")
    check_state("" if text or not whatsapp_auto.HELD["groups"] else
                f"A WhatsApp check by itself at {time.strftime('%H:%M')} found news that waits for the hourly "
                "round-up; if the user asks about WhatsApp, a check (op check) says it.")
    await _tell(conv, f"WhatsApp: {text}" if text else "", groups, told, quiet=bool(why))


async def _tell(conv, text: str, groups: list[dict], offer: list[dict], quiet: bool = False) -> None:
    """Say a check's words (none: say nothing), send what auto mode may send in `groups` (each send is said as it
    goes; quiet=True, a tag said in focus: kept for later instead), then offer the drafts and what needs the owner
    in `offer`, and tell Claude what was said."""
    if text:
        check_state(f"The WhatsApp check finished at {time.strftime('%H:%M')}. Jarvis said: {text}")
    said = await say(conv, text) if text else True
    await whatsapp_auto.run(conv, groups, _later if quiet else lambda line: say(conv, line))
    offered = whatsapp_reply.offer(offer).strip() if offer else ""
    if offered:
        said = await say(conv, offered) and said
        # F269: "said lately" keeps Jarvis's words only, so the drafts the offer quoted (F445) are left out
        delivery.remember([delivery.Item("whatsapp", f"WhatsApp: {whatsapp_reply.plain_offer()}",
                                         terms=whatsapp_reply.TERMS)])
    if text or offered:
        logger.info("digest %s", "said" if said else "interrupted")
        check_state(f"The WhatsApp check finished at {time.strftime('%H:%M')}. Jarvis said"
                    f"{'' if said else ' (cut off before the end; tell the user if they ask)'}: {text} {offered}"
                    f"{whatsapp_reply.waiting()}")  # F266: the drafts themselves, so "which reply?" has an answer


async def watch(enabled: bool) -> None:
    """The owner flipped "Watch my groups" (D114; F77: it switches the real-time checks too): on = the first check
    starts within the minute; off = a check started by itself stops now (one the owner asked for keeps going), and
    what such a check kept to say later is dropped, so nothing about WhatsApp is said unasked after "off"."""
    from jarvis.services import whatsapp_due  # here: that module imports this one

    whatsapp_due.PERIODIC["now"] = enabled
    if not enabled and RUNNING.get("periodic"):
        await stop()
    if not enabled:
        whatsapp_auto.AWAY["lines"] = []
        whatsapp_auto.HELD["groups"] = []  # F254: nor the hourly round-up
        whatsapp_auto.save_held()
        if whatsapp_reply.STATE.get("stage") == "held":  # an offer nobody heard: gone with the words it belonged to
            whatsapp_reply.end()


async def _later(line: str) -> None:
    """An auto send's report while Jarvis can't speak: kept for "while you were away"."""
    whatsapp_auto.keep_for_later(line)


async def say(conv, text: str) -> bool:
    """Say a line as a turn of its own, after the turn in progress (at most ~2 minutes of waiting), and wait
    until it has been said. A barge-in ends the line, not the check. False if it was cut off."""
    for _ in range(240):
        if conv.turn is None or conv.turn.done():
            break
        await asyncio.sleep(0.5)
    conv.begin(conv.speak(text), "whatsapp", "say")
    line = conv.turn
    await asyncio.wait({line})  # never raises: a cancelled line must not cancel the check
    return not line.cancelled()


def check_state(text: str) -> None:
    """F31 (11-20 23:00): Claude said "the summary is still being read" 28 s after the check had finished, because
    it only knew its own tool's "being read now". The check's state (running / finished and what was said) is
    now in Claude's snapshot for 15 minutes. "" forgets it (the check failed or was stopped)."""
    orchestrator.focus("whatsapp_check", orchestrator.untrusted(text, "whatsapp") if text else "", 900)
