"""The WhatsApp assistant's flows (v1.19 part 4, whatsapp.md §7): "check my WhatsApp" and "what did I miss in X?".

    text = await whatsapp.check(conv)                       # every confirmed group with new messages
    text = await whatsapp.summary(conv, "creative core")    # one group, matched by its spoken name
    text, failed = await whatsapp.tool(conv, {"op": "check"})   # Claude's `whatsapp` tool

How a check goes:
  1. unread counts for the confirmed groups (the extension; nothing outside the community is reported)
  2. each group with new messages is read: today's messages (from 00:00; before `day_start_hour`, 06:00, also
     yesterday's) and every unread one even if older, up to `context_messages` (70) in total (F9, D125); when the
     group has saved summaries, only the messages after the newest one, and the summaries go along (F10)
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
Logs name groups by number, never by name. Sorting and the digest are in services/whatsapp_sort.py.

Through Claude's tool a check runs in the BACKGROUND: the tool answers at once and Jarvis says the digest
itself when it's ready (Claude waits at most 60 s for a tool; a check of 7 busy groups took ~100 s). Groups
are read one at a time but sorted in parallel (up to SORTING at once). "Stop" / "cancel" stops a check.
"""

import asyncio
import contextlib
import re
import time
from collections import Counter
from datetime import datetime, timedelta

from jarvis.actions import whatsapp as wa_actions
from jarvis.brain import orchestrator
from jarvis.core import log
from jarvis.services import delivery, whatsapp_auto, whatsapp_direct, whatsapp_notes, whatsapp_reply, whatsapp_sort
from jarvis.services.whatsapp_learn import keep_mine  # D298: the owner's own lines teach their style
from jarvis.services.whatsapp_sort import (  # noqa: F401  (sorting and the digest; kept reachable as whatsapp.X)
    SPOKEN_ITEMS,
    deadline_of,
    digest,
    facts_file,
    messages_text,
    parse_sorting,
    sentence,
    system_prompt,
)
from jarvis.services.whatsapp_window import open_app, reopen_if_closed  # noqa: F401  (main.py uses open_app)
from jarvis.whatsapp import channel, community
from jarvis.whatsapp.channel import Unavailable
from jarvis.whatsapp.community import spoken_name

logger = log.get("whatsapp")
MODEL_BRAINS = ("claude", "sonnet")  # your WhatsApp messages go to Claude only (owner's choice, D103)
LAST: dict = {}  # the latest check (or summary): {"at", "groups": [...]}, for part 5's reply loop
RUNNING: dict = {}  # {"task": the background check started by Claude's tool}
REALTIME_EVERY_S = 30  # D131: how often the chat list's top rows are looked at for news in auto groups
SORTING = 3  # sorting requests at once: each is a claude process (~0.2 GB), and your plan's limits count them

# ---------- reading and sorting one group ----------

def read_window(settings: dict, now: datetime | None = None) -> tuple[str, str]:
    """The days a check reads, as ("since", "today") dates "YYYY-MM-DD" (F9, D125): from 00:00 today, or from
    yesterday 00:00 before `day_start_hour`, so a 1 AM check still has the evening's messages for context."""
    now = now or datetime.now()
    since = now.date() - timedelta(days=1 if now.hour < settings["day_start_hour"] else 0)
    return since.isoformat(), now.date().isoformat()


async def read_group(conv, settings: dict, name: str, unread: int, now: datetime | None = None,
                     after: str = "") -> dict:
    """One group's messages: those in the day window plus every unread one (even older), up to context_messages.
    The extension stops scrolling at the first message older than the window (F9: a check read 70 messages of
    old days every time, 15 to 62 s). A chat with nothing today gives only its unread messages (maybe none).
    after: a message id (the newest one a saved summary covers, F10): only the messages after it.
    Returns the extension's answer: {group, messages, after_found}."""
    since, today = read_window(settings, now)
    count = min(100, max(settings["context_messages"], unread))
    wanted = {"group": name, "count": count, "since": since, "today": today, "unread": unread}
    if after:
        wanted["after"] = after
    return await conv.whatsapp.request("read", wanted, timeout=90)


async def read_new(conv, settings: dict, name: str, unread: int) -> tuple[list[dict], list[dict]]:
    """(messages, saved summaries) for one group (F10): the messages after its newest summary. When that message
    can't be found any more (deleted, cleared, or older than the day window) the summaries are dropped and the
    day is read fresh: a rebuild (whatsapp.md §18.2)."""
    notes = whatsapp_notes.load(settings, name)
    await know_owner(conv)
    read = await read_group(conv, settings, name, unread, after=whatsapp_notes.last_id(notes))
    whatsapp_sort.learn_names(read["messages"])  # D131: the name on the owner's own messages
    newer = whatsapp_notes.after_by_words(notes, read["messages"]) if read.get("after_found") is False else None
    if notes and read.get("after_found") is False and newer is None:
        whatsapp_notes.forget(name)
        logger.info("whatsapp %s: summarised message gone; reading the day fresh", community.label(settings, name))
        notes = []
    return (read["messages"] if newer is None else newer), notes  # F307: found again by its words


async def know_owner(conv) -> None:
    """D131: ask the extension once per daemon run for the owner's WhatsApp name (read from the account, never
    typed in). Kept in memory only; a failure just means the names come from the owner's own messages instead."""
    if whatsapp_sort.ME["names"] or time.time() - whatsapp_sort.ME.get("asked_at", 0) < 600:
        return  # known, or asked in the last 10 minutes (WhatsApp may still have been loading then)
    whatsapp_sort.ME["asked_at"] = time.time()
    try:
        found = await conv.whatsapp.request("me", timeout=10)
    except (Unavailable, RuntimeError, TimeoutError, LookupError) as error:
        logger.info("whatsapp: the account name wasn't readable (%s)", type(error).__name__)
        return
    whatsapp_sort.ME["names"].update(str(n).strip() for n in (found or {}).get("names", []) if str(n).strip())


async def sort_messages(settings: dict, name: str, unread: int, messages: list[dict],
                        notes: list[dict] | None = None, save: bool = True) -> dict:
    """Have Haiku sort one group's messages (with its saved summaries as context, F10), then save a new summary
    (save=False: a dry check, which must change nothing).
    Returns {name, label, new, summary, items, sorted}. At most SORTING requests run at once (each is its own
    claude process)."""
    text, ids = messages_text(messages, min(unread, len(messages)))
    text = whatsapp_notes.context(notes or []) + text
    async with _sorting():
        started = time.perf_counter()
        answer = await orchestrator.ask_once(system_prompt(settings, name), text)
    result = parse_sorting(answer, ids)
    # F246 (11-30 13:03): "3 items" said nothing about why no reply went out; the kinds of items say it (counts only)
    kinds = Counter(item["category"] for item in result["items"])
    logger.info("whatsapp %s: %d messages read, %d items (%s), sorted in %.1f s", community.label(settings, name),
                len(messages), len(result["items"]), ", ".join(f"{n} {k}" for k, n in sorted(kinds.items())) or "none",
                time.perf_counter() - started)
    if save:  # F10: the next check starts after these; the owner's own lines teach their style (D298)
        whatsapp_notes.add(settings, name, result, messages)
        keep_mine(name, messages)
    # the last 15 messages as short lines, for a reply Jarvis writes (D108); memory only, never logged or saved
    context = [f"{'ME' if m.get('from_me') else (m.get('sender') or '?')}: {(m.get('text') or '')[:200]}"
               for m in messages[-15:] if m.get("text")]
    return {"name": name, "label": community.label(settings, name), "new": unread, "context": context, **result}


_SEMAPHORE: dict = {}


def _sorting() -> asyncio.Semaphore:
    """The limit on sorting requests running at once (one per event loop: tests run several loops)."""
    loop = asyncio.get_running_loop()
    if _SEMAPHORE.get("loop") is not loop:
        _SEMAPHORE.update(loop=loop, semaphore=asyncio.Semaphore(SORTING))
    return _SEMAPHORE["semaphore"]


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
    partial = False
    if counts is None:
        found = await conv.whatsapp.request("unread", timeout=150)
        counts, partial = found["groups"], bool(found.get("partial"))
    allowed = {g["name"] for g in settings["groups"] if g["mode"] != "off"}
    fresh = [c for c in counts if c["group"] in allowed and c["unread"] > 0]
    if len(fresh) == 1:  # F2: one group with news: "that group" means it now
        whatsapp_reply.set_focus(fresh[0]["group"])
    # F130: WhatsApp on a hidden workspace can't draw more of its chat list, so only the most recent chats were seen
    only_recent = " (WhatsApp is on another workspace, so I only checked your most recent chats.)" if partial else ""
    if not fresh:
        # F254: those messages are summarised already, so without this the answer would be "nothing new"
        kept = whatsapp_auto.take_held() if held else []
        LAST.update(at=time.time(), groups=kept)
        return (digest(kept) if kept else "Nothing new in your WhatsApp groups.") + only_recent
    # reading goes one group at a time (one WhatsApp page); each group's sorting starts as soon as it is
    # read, while the next one is being read (the first live check took ~100 s one after another)
    sorting = []
    try:
        for c in fresh:
            messages, notes = await read_new(conv, settings, c["group"], c["unread"])
            if already_summarised(messages, notes):
                # F247 (11-30 13:03): read in a hidden window, the chat stays unread, so the same 3 messages came
                # back (never fewer than the unread count) and were said again; nothing after the summary = no news
                logger.info("whatsapp %s: nothing after the last summary", community.label(settings, c["group"]))
                continue
            sorting.append(asyncio.create_task(sort_messages(settings, c["group"], c["unread"], messages, notes,
                                                             save)))
        groups = list(await asyncio.gather(*sorting))
    finally:
        for task in sorting:  # stopped (or a read failed): no sorting goes on in the background
            task.cancel()
    if held:  # F254: taken only now, so a check that failed leaves the round-up waiting
        groups = whatsapp_auto.merge(whatsapp_auto.take_held(), groups)
    LAST.update(at=time.time(), groups=groups)
    if not groups:  # every group with an unread count had been summarised already (F247)
        return "Nothing new in your WhatsApp groups." + only_recent
    return digest(groups) + only_recent


def already_summarised(messages: list[dict], notes: list[dict]) -> bool:
    """F247: is the newest message read the last one of the group's newest summary (nothing new since)?"""
    return bool(messages and notes) and str(messages[-1].get("id", "")) == whatsapp_notes.last_id(notes)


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
    if not messages and notes:  # F10: nothing after the newest summary: answer from it, nothing to sort
        newest = notes[-1]
        # F21: and what in it still needs you (this answer used to drop the open items, a regression from F10)
        still = " ".join(sentence(o) for o in newest.get("open") or [] if o.strip())
        still = f" Still open: {still}" if still else ""
        return (f"{spoken_name(name)}: nothing new since the {time.strftime('%H:%M', time.localtime(newest['at']))} "
                f"summary. {newest.get('summary', '')}{still}").strip()
    if not messages:  # F9: nothing today and nothing unread: nothing for Claude to sort
        return f"{spoken_name(name)}: nothing new today."
    group = await sort_messages(settings, name, counts.get(name, 0), messages, notes)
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
    open (group=…) | close (the open chat): community groups only (D116).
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
    if op not in ("check", "summary", "refresh", "send", "delete", "edit", "open", "close", "links"):
        return (f"unknown op {op!r}: use check, summary, refresh, sent, stop, send, delete, edit, open, close or "
                "links"), True
    try:
        _ready(conv)  # say at once what is missing, instead of after a wait
    except (LookupError, Unavailable) as error:
        return f"error: {error}", True
    if op == "send":  # the last check's messages tell which message a reply answers
        return await whatsapp_direct.direct(conv, given, LAST.get("groups") or [], orchestrator.answering() or "claude")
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
        logger.info("periodic WhatsApp check: %s", text)  # nobody asked: logged, not said
        return
    await say(conv, text)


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
    if not groups and not whatsapp_auto.roundup_due():
        check_state("")  # nothing new and nothing waiting: a check nobody asked for says nothing
        return
    why = await delivery.why_not(conv)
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
        logger.info("WhatsApp check kept for later (%s)", why)  # the round-up waits until Jarvis may speak
        return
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
        delivery.remember([delivery.Item("whatsapp", f"WhatsApp: {offered}", terms=whatsapp_reply.TERMS)])  # F269
    if text or offered:
        logger.info("digest %s", "said" if said else "interrupted")
        check_state(f"The WhatsApp check finished at {time.strftime('%H:%M')}. Jarvis said"
                    f"{'' if said else ' (cut off before the end; tell the user if they ask)'}: {text} {offered}"
                    f"{whatsapp_reply.waiting()}")  # F266: the drafts themselves, so "which reply?" has an answer


async def watch(enabled: bool) -> None:
    """The owner flipped "Watch my groups" (D114; F77: it switches the real-time checks too): on = the first check
    starts within the minute; off = a check started by itself stops now (one the owner asked for keeps going), and
    what such a check kept to say later is dropped, so nothing about WhatsApp is said unasked after "off"."""
    PERIODIC["now"] = enabled
    if not enabled and RUNNING.get("periodic"):
        await stop()
    if not enabled:
        whatsapp_auto.AWAY["lines"] = []
        whatsapp_auto.HELD["groups"] = []  # F254: nor the hourly round-up
        if whatsapp_reply.STATE.get("stage") == "held":  # an offer nobody heard: gone with the words it belonged to
            whatsapp_reply.end()

PERIODIC: dict = {"at": 0.0, "now": False}  # when the last periodic check started; "now": the switch was just
# turned on, so the first check starts within the minute instead of waiting a whole interval (memory only)


def periodic_due(conv) -> bool:
    """Is a periodic check due now? Only when switched on, the interval has passed since the last check (any
    kind), it isn't quiet hours, WhatsApp is connected, and Jarvis is free: not in standby, not listening or in a
    turn, no check running and no reply loop waiting for the owner."""
    settings = community.load()
    switch = settings["periodic"]
    if not switch.get("enabled") or not [g for g in settings["groups"] if g["mode"] != "off"]:
        return False
    waited = time.time() - max(PERIODIC["at"], LAST.get("at", 0.0))
    if not PERIODIC["now"] and waited < int(switch.get("minutes", 5)) * 60:
        return False
    now = time.localtime()
    if community.in_quiet_hours(settings, now.tm_hour, now.tm_min):
        return False
    if conv.whatsapp is None or not conv.whatsapp.connected or running() or whatsapp_reply.active():
        return False
    return not (conv.standby or conv.listener.listening or (conv.turn is not None and not conv.turn.done()))


async def dry_check(conv) -> dict:
    """The whole check with NOTHING sent (usertest --dry-check, whatsapp.md §12): read and sort as a real check,
    then report what would happen: the digest, each reply auto mode would send or keep (and why), and what the
    reply loop would offer. Groups are opened in WhatsApp (as by any check), nothing else changes."""
    said = await check(conv, save=False)
    groups = LAST.get("groups") or []
    auto = []
    for group in groups:
        for item in group["items"]:
            if item["category"] == "can_answer" and item.get("draft"):
                why = wa_actions.auto_refusal(whatsapp_auto.auto_args(group["name"], item))
                auto.append({"group": group["label"], "draft": item["draft"], "would_send": not why, "why_not": why})
    offer = whatsapp_reply.offer(groups).strip()
    loop = [{"kind": i["kind"], "group": community.label(community.load(), i["group"]),
             "what": i.get("what") or i["question"] or i["reason"], "draft": i.get("draft", "")}
            for i in whatsapp_reply.STATE.get("items", [])]
    whatsapp_reply.end()  # only a look: no loop is left waiting for an answer
    return {"digest": said, "auto": auto, "offer": offer, "loop": loop}


async def periodic_checks(conv) -> None:
    """Runs for the daemon's life: once a minute, open WhatsApp again if it was closed while watching (F376), else
    start a check if one is due: like one Claude starts (digest, auto sends, the offer), silent when nothing is new."""
    while True:
        await asyncio.sleep(60)
        try:
            if said := await reopen_if_closed(conv):
                logger.info("WhatsApp was closed while watching: %s", said)
                PERIODIC["now"] = True  # check as soon as it has connected, not a whole interval later
            elif periodic_due(conv):
                PERIODIC.update(at=time.time(), now=False)
                RUNNING["task"] = asyncio.create_task(_in_background(conv, check(conv), periodic=True))
                RUNNING["periodic"] = True
        except Exception:  # a bad settings file must never stop the daemon's loop
            logger.exception("periodic WhatsApp check didn't start")


async def _later(line: str) -> None:
    """An auto send's report while Jarvis can't speak: kept for "while you were away"."""
    whatsapp_auto.keep_for_later(line)


def realtime_due(conv, settings: dict) -> bool:
    """May a real-time look happen now? "Watch my groups" is on (F77, owner's choice: ONE switch for both kinds of
    checks by themselves) and real-time isn't turned off, an auto group exists, not quiet hours, WhatsApp connected,
    no check running, no reply loop waiting, and Jarvis not listening or in a turn."""
    if not settings["periodic"].get("enabled") or not settings["realtime"].get("enabled") \
            or not any(g["mode"] == "auto" for g in settings["groups"]):
        return False
    now = time.localtime()
    if community.in_quiet_hours(settings, now.tm_hour, now.tm_min):
        return False
    if conv.whatsapp is None or not conv.whatsapp.connected or running() or whatsapp_reply.active():
        return False
    return not (conv.listener.listening or (conv.turn is not None and not conv.turn.done()))


async def realtime_checks(conv) -> None:
    """D131, runs for the daemon's life: every REALTIME_EVERY_S look at the chat list's top rows (no scrolling);
    an auto group with news that has been quiet about a minute is checked like a periodic check (auto replies
    within the limits, what needs the owner offered). What couldn't be said is said once Jarvis may speak."""
    while True:
        await asyncio.sleep(REALTIME_EVERY_S)
        try:
            watching = community.load()["periodic"].get("enabled")  # F77: off = nothing is said unasked
            # F255: kept lines wait out focus, study mode, a share and a film too (the router's moment)
            if watching and whatsapp_auto.AWAY["lines"] and not running() and not await delivery.why_not(conv):
                await say(conv, whatsapp_auto.away_text())
                whatsapp_reply.unhold()  # F56: the held offer has been said now: its answer goes to the loop
            settings = community.load()
            if not realtime_due(conv, settings):
                continue
            fresh = await conv.whatsapp.request("fresh", timeout=10, open_if_needed=False)  # F38: never opens the app
            due = whatsapp_auto.due_groups(fresh.get("groups") or [], settings, time.time())
            if due:
                counts = [{"group": name, "unread": count} for name, count in due.items()]
                RUNNING["task"] = asyncio.create_task(_in_background(conv, check(conv, counts=counts), periodic=True))
                RUNNING["periodic"] = True
        except (Unavailable, RuntimeError, TimeoutError, LookupError) as error:
            logger.info("real-time WhatsApp look skipped (%s)", type(error).__name__)
        except Exception:  # never stop the daemon's loop
            logger.exception("real-time WhatsApp look failed")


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
