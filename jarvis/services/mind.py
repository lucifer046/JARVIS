"""The proactive mind (D325, v1.47): Jarvis deciding by itself what to say, offer or do, like the film's JARVIS.

    await mind.look(conv, watch, seen, here, now)   # services/proactive.py, every watcher look (30 s)
    mind.event("came back after 40 min away")       # the watcher's own events (proactive.py)
    mind.heard(name, event)                         # proactive's bus listener: how you reacted to what it said
    await mind.run_tool(conv, name, given)          # ipc cmd_tool: the mind's own tool calls (origin "proactive")
    mind.active()                                   # can it think for you now? (delivery's tick, the fallback)

There are no rules here about what is worth saying (no break after 90 minutes, no "sleep" at 01:00, no CPU limit).
A Claude process of its own (orchestrator.mind, model proactive.model) gets a report of the situation
(services/senses.py) and answers with a decision: words to say, a yes-or-no offer, a page for the Chat page, when to
look again, and its own notes about you. It may look things up and do small undoable things itself with its tools
(through the gate), then say what it did.

When it looks (the only timing in code; cost, not judgment):
  - when something happens: you come back, a call ends, an agent finishes or waits, a download ends, a USB stick,
    an action fails … (events and the sensors' notices: delivery.notice); an urgent one at once, others at most
    once a minute (MIN_GAP_S), batched;
  - a new message brings the next look within SOFT_WAIT_S (a burst of messages is one look); not one from a
    WhatsApp group the WhatsApp assistant watches (it reads and answers those; the report still shows them, F492);
  - otherwise when it asked to look again (next_look_minutes, kept between NEXT_MIN and NEXT_MAX minutes);
  - never more than proactive.max_looks times a day (your Claude plan), and never two at once.

Hard lines (the few rules left, all about safety, not taste):
  - NEVER, even as an offer: typing, clicking, the screen agent, screen sharing, the clipboard, sending, reacting to,
    editing or deleting messages, answering a coding agent's question (NEVER).
  - Without your yes only read, view and change actions (undoable), never a prompt to a coding agent (READ_BACK)
    and never a change in WhatsApp; anything else must be an offer. The gate checks it all again (policy: what could
    lose work always asks when Jarvis had the idea).
  - Reading the screen (a picture or the text of a window) only with proactive.watch_screen on.
  - Its words are said only when the moment allows (delivery.say_now): never in a call or a share, urgent words
    only through focus or a film; an offer is asked only when you are free.
When it can't think (offline, an error: backs off up to 30 minutes; a usage limit: every Claude brain rests until
the reset time the limit names, router.py F491), the urgent notices are said
as they are (the battery about to die, an agent stuck waiting, an unlock attempt), and delivery's tick says what
was held, as before.

Files: ~/.jarvis/data/mind.json (0600): its notes about you, its recent lines with your reactions, today's count of
looks. Nothing of a message's text is kept there.
"""

import asyncio
import contextlib
import json
import re
import time
from datetime import date

from jarvis.actions import day, inbox, policy, registry
from jarvis.brain import orchestrator
from jarvis.core import config, log, paths
from jarvis.services import delivery, senses, whatsapp
from jarvis.whatsapp import community

logger = log.get("mind")
MIN_GAP_S = 60  # two looks are at least this far apart (events in between are batched)
SOFT_WAIT_S = 5 * 60  # a new message brings the next look within this
FIRST_LOOK_S = 90  # the first look after a start (the watcher has learned where you are)
NEXT_MIN, NEXT_MAX = 2, 60  # minutes: the bounds on the mind's own next_look_minutes
BACKOFF_S = (60, 300, 900, 1800)  # after 1, 2, 3, 4+ failed looks in a row
LOOK_TIMEOUT_S = 240  # a look (with its tool calls) that takes longer is given up
LATELY = 8  # its recent lines shown in the report, with your reactions
REACT_S = 120  # what you say or do this soon after its words is taken as your reaction to them
NOTES_CHARS = 3000  # its notes are cut to this
DIRECT = ("read", "view", "change")  # risks it may do without your yes
# never, not even as an offer (typing, clicking, sharing, messages in your name, an agent's question)
NEVER = ("input.", "mouse.", "screen.click", "screen.point", "screen.copy_text", "clipboard.", "share.",
         "browser.click", "browser.type", "browser.key", "whatsapp.send", "whatsapp.schedule", "whatsapp.react",
         "whatsapp.edit", "whatsapp.delete_own", "agent.answer",
         "shell.run")  # D334: the terminal is only for the owner's own requests (run_action could reach it)
SCREEN_KINDS = ("screen.read", "screen.describe", "screen.peek", "browser.look", "screenshot.take")
WHATSAPP_READS = ("check", "summary", "sent", "decisions", "poll", "unanswered", "links")  # the whatsapp tool's reads

STATE: dict = {"task": None, "next_at": 0.0, "last_at": 0.0, "events": [], "urgent": False, "fails": 0,
               "resume_at": 0.0, "acted": [], "moment": ""}


# ---------- its file: notes, recent lines, today's looks ----------

def _file():
    """~/.jarvis/data/mind.json."""
    return paths.folder("data") / "mind.json"


def load() -> dict:
    """{"notes": str, "lately": [{at, text, reaction, token}], "looks": {"date", "count"}}; empty when missing."""
    try:
        found = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        found = {}
    found = found if isinstance(found, dict) else {}
    return {"notes": str(found.get("notes") or ""), "lately": list(found.get("lately") or [])[-LATELY:],
            "looks": dict(found.get("looks") or {})}


def _save(saved: dict) -> None:
    """Write mind.json (a full disk never stops Jarvis)."""
    try:
        paths.write_text_atomic(_file(), json.dumps(saved, ensure_ascii=False, indent=1))
    except OSError as error:
        logger.warning("mind.json not saved: %s", error)


def _looks_today(saved: dict) -> int:
    """How many looks were taken today."""
    looks = saved["looks"]
    return int(looks.get("count") or 0) if looks.get("date") == date.today().isoformat() else 0


# ---------- when to look ----------

def event(text: str, urgent: bool = False) -> None:
    """Something happened that the mind should hear about at its next look (a plain line)."""
    STATE["events"] = [*STATE["events"][-19:], text]
    STATE["urgent"] = STATE["urgent"] or urgent


def _switched_on() -> bool:
    """Is the proactive Jarvis on at all (routines.proactive)?"""
    return bool(config.get("routines.proactive"))


def active(now: float | None = None) -> bool:
    """Can the mind think for you now: switched on, the brain able to answer, not backing off, looks left today."""
    now = now or time.time()
    if not _switched_on() or now < STATE["resume_at"]:
        return False
    if _looks_today(load()) >= int(config.get("proactive.max_looks") or 0):
        return False
    return not orchestrator.mind_unavailable()


def _due(now: float) -> bool:
    """Is it time to look: an urgent event, any event after MIN_GAP_S, or the time it chose?"""
    if STATE["task"] is not None and not STATE["task"].done():
        return False  # one look at a time
    if not STATE["next_at"]:
        STATE["next_at"] = now + FIRST_LOOK_S
    watched = _watched_names()  # F515: the WhatsApp settings read once per look, not once per notification
    newest = max((n.get("at", 0) for n in list(inbox.NOTES) if not _watched(n, watched)), default=0)
    if newest > STATE["last_at"]:  # a new message: look within SOFT_WAIT_S (a burst is one look)
        STATE["next_at"] = min(STATE["next_at"], newest + SOFT_WAIT_S)
    if STATE["urgent"]:
        return True
    if now - STATE["last_at"] < MIN_GAP_S:
        return False
    return bool(STATE["events"]) or now >= STATE["next_at"]


def _watched_names() -> set[str]:
    """The WhatsApp groups the assistant reads (any mode but off), as a notification shows their names. F515 (12-20
    23:58): the settings file was parsed once per notification kept (about 3 ms each, a hundred notifications by the
    evening), and the event loop stalled 350 ms every 30 s. Empty when the settings can't be read."""
    try:
        groups = community.load()["groups"]
    except (OSError, ValueError, KeyError):
        return set()  # unreadable settings: a message wakes it, as before
    return {_shown(g["name"]) for g in groups if g.get("mode") != "off"}


def _watched(note: dict, watched: set[str]) -> bool:
    """Is this notification from a WhatsApp group the WhatsApp assistant reads (`watched`: _watched_names)? F492
    (12-20): busy groups woke the mind every minute or two, and nearly every look ended "group messages only, nothing
    to say" while it spent the Claude plan the rest of Jarvis needs. A notification shows a group's name cut to 40
    characters, so names are compared that way."""
    return note.get("app") == "WhatsApp" and bool(note.get("who")) and _shown(note["who"]) in watched


def _shown(name: str) -> str:
    """A chat's name as a notification shows it: one space between words, cut to 40 characters, any case."""
    return " ".join(str(name).split())[:40].lower()


async def look(conv, watch, seen, here: bool, now: float) -> None:
    """Every watcher look: gather the notices; when it is time, think it over in the background (never blocking the
    watcher); when the mind can't think, say the urgent notices as they are."""
    for found in delivery.take_notices():
        event(found["text"], found["urgent"])
        if found["urgent"] and not active(now):
            await _fallback(conv, found, here)
    if not _switched_on():
        STATE.update(events=[], urgent=False)
        return
    if not active(now):
        return
    moment = await delivery.why_not(conv, away=not here)
    if STATE["moment"] not in ("", "away") and not moment:  # a call, a share, a film ended: you can be told now
        event(f"the user is no longer busy ({STATE['moment']} ended)")
    STATE["moment"] = moment
    if not _due(now):
        return
    events, STATE["events"], STATE["urgent"] = STATE["events"], [], False
    left = watch.left if (not here or any("came back" in e for e in events)) else ()
    facts = dict(now=now, here=here, seen=seen, away_since=watch.away_since, present_since=watch.present_since,
                 left=left, events=events)
    STATE["last_at"] = now
    STATE["task"] = asyncio.get_running_loop().create_task(_think(conv, facts))


async def _fallback(conv, found: dict, here: bool) -> None:
    """The mind can't think: an urgent notice is said as it is (held at a bad moment, the phone told while away)."""
    await delivery.deliver(conv, delivery.Item(found["kind"], found["text"], "urgent", phone=found["phone"],
                                               terms=found["terms"]), away=not here)


# ---------- one look ----------

async def _think(conv, facts: dict) -> None:
    """Build the report, ask the mind, carry out its decision. A failure backs off and keeps the events."""
    now, saved = facts["now"], load()
    try:
        moment = await delivery.why_not(conv, away=not facts["here"])
        held = list(delivery.STATE["held"])
        lately = _with_reactions(saved["lately"], now)
        look_ = senses.Look(**facts, moment=moment, held=held, questions=conv.gate.questions(), lately=lately,
                            since=float(saved["looks"].get("at") or 0))
        text = await asyncio.get_running_loop().run_in_executor(None, senses.report, look_)
        message = f"<report>\n{text}\n</report>\n\nYour notes about the user:\n{saved['notes'] or '(none yet)'}"
        STATE["acted"] = []
        reply = await asyncio.wait_for(orchestrator.mind(message), LOOK_TIMEOUT_S)
    except Exception as error:  # offline, a usage limit, no CLI, a timeout: back off, keep what happened
        STATE["fails"] += 1
        wait = BACKOFF_S[min(STATE["fails"], len(BACKOFF_S)) - 1]
        STATE["resume_at"] = time.time() + wait
        STATE["events"] = [*facts["events"], *STATE["events"]][-20:]
        logger.warning("mind: look failed (%s); next try in %d s", str(error)[:200], wait)
        return
    STATE["fails"] = 0
    saved["looks"] = {"date": date.today().isoformat(), "count": _looks_today(saved) + 1, "at": now}
    if moment == "":  # seen while it could speak: the held items are its to say (or to leave)
        delivery.STATE["held"] = [item for item in delivery.STATE["held"] if item not in held]
        delivery.save_held()  # F503: the file follows, so a restart doesn't bring them back
    decision = parse(reply)
    logger.info("mind looked (%d today): %s%s", saved["looks"]["count"], decision.get("why") or "no reason given",
                f"; did {', '.join(STATE['acted'])}" if STATE["acted"] else "")
    await _carry_out(conv, decision, saved, moment, facts["here"])
    _save(saved)


def parse(reply: str) -> dict:
    """The decision at the end of the mind's reply ({} when there is none: then nothing is said or done)."""
    for start in [m.start() for m in re.finditer(r"\{", reply)][::-1][:40]:
        with contextlib.suppress(ValueError):
            found = json.loads(reply[start:].strip().removesuffix("```").strip())
            if isinstance(found, dict) and ("say" in found or "next_look_minutes" in found):
                return found
    logger.info("mind: no decision in its reply (%d characters)", len(reply))
    return {}


async def _carry_out(conv, decision: dict, saved: dict, moment: str, here: bool) -> None:
    """Say, offer, show, note and plan the next look, as the decision says."""
    now = time.time()
    try:
        minutes = float(decision.get("next_look_minutes") or 15)
    except (TypeError, ValueError):
        minutes = 15.0
    STATE["next_at"] = now + min(max(minutes, NEXT_MIN), NEXT_MAX) * 60
    if isinstance(decision.get("notes"), str) and decision["notes"].strip():
        saved["notes"] = decision["notes"].strip()[:NOTES_CHARS]
    words = str(decision.get("say") or "").strip()
    urgent = decision.get("urgent") is True
    if words:
        item = delivery.Item("mind", words, "urgent" if urgent else "normal",
                             phone=delivery.ALERT_TITLE if urgent else "")
        why = await delivery.say_now(conv, item, away=not here)
        day.LAST_SAID.update(kind="mind", at=time.time())  # "not now" right after it is your reaction to it
        _remember(saved, words, "" if not why else f"not said aloud ({why}); only shown")
        if page := str(decision.get("page") or "").strip():
            conv.bus.publish("answer", text=page)
    if isinstance(offer := decision.get("offer"), dict) and offer.get("question"):
        await _offer(conv, offer, saved, moment)


async def _offer(conv, offer: dict, saved: dict, moment: str) -> None:
    """Ask the mind's yes-or-no question; on yes the gate runs its calls. Only when you are free to answer."""
    question = str(offer["question"]).strip()
    if moment:
        _remember(saved, question, f"not asked ({moment})")
        return
    actions = []
    for call in offer.get("calls") or []:
        try:
            found = orchestrator.tool_actions(str(call.get("tool", "")), dict(call.get("input") or {}), "proactive")
        except (ValueError, LookupError, KeyError, TypeError) as error:
            _remember(saved, question, f"not asked: a call could not be made ({error})")
            return
        if isinstance(found, str) or any(_never(a.kind) for a in found):
            _remember(saved, question, "not asked: that can't be done by Jarvis's own idea")
            return
        actions += found
    if not actions:
        _remember(saved, question, "not asked: nothing to do on a yes")
        return
    outcome = conv.gate.ask(actions, question, "proactive", "the mind's offer (D325)")
    day.LAST_SAID.update(kind="mind", at=time.time())
    _remember(saved, question, "", outcome.token)
    await conv.report(outcome)


def _remember(saved: dict, text: str, reaction: str, token: str = "") -> None:
    """Keep one of its lines (and, later, your reaction) for the next reports."""
    saved["lately"] = [*saved["lately"], {"at": time.time(), "text": text, "reaction": reaction, "token": token}]
    saved["lately"] = saved["lately"][-LATELY:]


def _with_reactions(lately: list[dict], now: float) -> list[dict]:
    """Its recent lines as the report shows them: one with no reaction after REACT_S counts as no reaction."""
    return [{**e, "reaction": e.get("reaction") or ("no reaction (ignored, or nothing to answer)"
                                                    if now - float(e.get("at", 0)) > REACT_S else "")}
            for e in lately]


def heard(name: str, found: dict) -> None:
    """proactive's bus listener: your words, a "not now", or the answer to its question, soon after its last line,
    are kept as your reaction to it (the mind reads them in its next report)."""
    saved = load()
    if not saved["lately"]:
        return
    last = saved["lately"][-1]
    if name == "confirm_done" and last.get("token") and found.get("token") == last["token"]:
        last["reaction"] = "the user said yes" if found.get("answer") == "yes" else "the user said no"
    elif time.time() - float(last.get("at", 0)) > REACT_S or last.get("reaction"):
        return
    elif name == "action" and found.get("kind") == "proactive.quiet" and found.get("status") == "done":
        last["reaction"] = "the user said \"not now\" (dismissed)"
    elif name == "turn" and found.get("origin") != "proactive" and found.get("text"):
        last["reaction"] = f"the user then said: \"{str(found['text'])[:100]}\""
    else:
        return
    _save(saved)


# ---------- its own tool calls ----------

def _never(kind: str) -> bool:
    """Is this an action the mind may never make, not even as an offer?"""
    return kind.startswith(NEVER)


def allowed(kind: str, args: dict) -> str:
    """'' when the mind may make this action without asking; else why not (it may offer it instead)."""
    if _never(kind):
        return "Jarvis never does this by its own idea"
    if kind in SCREEN_KINDS and not config.get("proactive.watch_screen"):
        return "reading the screen is off (proactive.watch_screen)"
    spec = registry.get(kind)
    risk = spec.risk_of(args) if spec.risk_of else spec.risk
    if risk not in DIRECT or kind in policy.READ_BACK or (kind.startswith("whatsapp.") and risk != "read"):
        return f"{risk} action: offer it as a yes-or-no question instead"
    return ""


async def run_tool(conv, name: str, given: dict) -> tuple[str, bool]:
    """One tool call from the mind (its MCP server, origin "proactive"): checked against the hard lines, then
    through the gate one action at a time. (text for the mind, is_error)."""
    if name not in orchestrator.MIND_TOOLS:  # its MCP server offers only these; checked again here
        return f"NOT DONE: the {name} tool isn't one of yours.", True
    if name == orchestrator.WHATSAPP:
        if given.get("op") not in WHATSAPP_READS:
            return "NOT DONE: you may only read WhatsApp (check, summary …); sending is the user's.", True
        return await whatsapp.tool(conv, given)
    try:
        found = orchestrator.tool_actions(name, given, "proactive")
    except (ValueError, LookupError, KeyError, TypeError) as error:
        return f"NOT DONE: {error}", True
    if isinstance(found, str):  # find_action: a plain answer
        return found, False
    for action in found:
        try:
            why = allowed(action.kind, action.args)
        except KeyError:
            why = "unknown action"
        if why:
            logger.info("mind: %s not done (%s)", action.kind, why)
            return f"NOT DONE: {action.kind}: {why}.", True
    outcomes = []
    for action in found:
        outcomes.append(await conv.gate.submit(action))
        if outcomes[-1].status == "done" and registry.get(action.kind).risk != "read":
            STATE["acted"].append(action.kind)
    logger.info("mind tool %s -> %s", name, [o.status for o in outcomes])
    return orchestrator.tool_result(outcomes)
