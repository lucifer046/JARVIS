"""Scheduled WhatsApp sends, the part that runs (v1.46 part 6, D313): send at the time, say what went, list, cancel.

    action = whatsapp_later.schedule_action(send_action, due)   # "send this at 9:00": the gate's one yes
    await whatsapp_later.loop(conv)                             # main.py: every 20 s, sends what has come due
    text, failed = await whatsapp_later.tool(conv, given, "claude")   # Claude's op later: list, cancel, send_missed

The one yes is given when the send is scheduled (actions/whatsapp_later.py, whatsapp.schedule). At the time each
saved entry goes to the gate as a `whatsapp.send` carrying its `later_id`; the gate runs it without a question only
while id, group and words still match what was approved and the group is still confirmed and not off. Anything else
asks as a fresh send (the announcements group; at "free" it counts down). Rules for what is due (R6-R8):
  - more than LATE_S past its time (the PC was off): never sent by itself, no question; kept as "missed", said once,
    and the owner may send it now (a fresh floor send) or cancel it;
  - its group is now switched off or no longer confirmed: dropped, and said so;
  - at safety level `ask` the level's own rule still asks at the time.
The origin is "later": not "whatsapp" (auto mode's, which never counts down), so a floor send counts down at "free".
Logs name a group only by its label ("group 3"); the entries stay in ~/.jarvis, never in a log.
"""

import asyncio
import time

from jarvis.actions import whatsapp_later as saved
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import log
from jarvis.services import whatsapp_reply
from jarvis.whatsapp import community
from jarvis.whatsapp.community import spoken_name

logger = log.get("whatsapp")
ANSWER_GRACE_S = 5  # after any answer, wait this long before calling an unanswered question "no yes came"
CHECK_EVERY_S = 20  # a send goes out within 20 s of its time


# ---------- scheduling ----------

def due_of(given: dict) -> float | None:
    """The moment of a send asked for later (Claude's in_minutes or at "HH:MM", the timer tool's own rule: the next
    such time, at most a week ahead), or None when the send is for now. Raises ValueError for a time that can't be."""
    if given.get("in_minutes") is None and not given.get("at"):
        return None
    return float(orchestrator.due_time(given))


def schedule_action(send: Action, due: float) -> Action:
    """The gate's question for a send that waits: what a `whatsapp.send` Action would say, plus when."""
    args = {"group": send.args["group"], "text": send.args["text"], "due": due,
            "reply_to": str(send.args.get("reply_to") or "")}
    return Action("whatsapp.schedule", args, send.origin)


# ---------- the loop ----------

def _send_action(entry: dict, origin: str = "later") -> Action:
    """The send for a saved entry, carrying its id so the gate can tell it is the one that was approved."""
    args = {"group": entry["group"], "text": entry["text"], "later_id": entry["id"]}
    if entry.get("reply_to"):
        args["reply_to"] = entry["reply_to"]
    return Action("whatsapp.send", args, origin)


def _words(entry: dict) -> str:
    """"Hello there" to Events Team at 9:00 today: an entry as it is said aloud."""
    return f"\"{entry['text']}\" to {spoken_name(entry['group'])} at {saved.when_words(entry['due'])}"


def _fit(entry: dict) -> str:
    """"" when the entry's group is still confirmed and not off, else why it can't go (said when it is dropped)."""
    try:
        community.check_target(community.load(), entry["group"])
    except community.Outside as error:
        return str(error)
    return ""


async def _one(conv, entry: dict, say) -> None:
    """Handle one entry whose time has come: drop it, keep it as missed, or send it through the gate."""
    settings = community.load()
    where = community.label(settings, entry["group"])
    if time.time() - entry["due"] > saved.LATE_S:  # R8: never sent by itself this late, and no question about it
        saved.mark_missed(entry["id"])
        logger.info("whatsapp %s: a scheduled send was missed (more than %d minutes late)", where, saved.LATE_S // 60)
        await say(f"I didn't send your message {_words(entry)}: it was too late when I could. Say send it now, "
                  "or cancel it.")
        return
    if why := _fit(entry):  # the group was switched off or removed since the yes
        saved.remove(entry["id"])
        logger.info("whatsapp %s: a scheduled send was dropped (%s)", where, why)
        await say(f"I dropped your scheduled message {_words(entry)}: {spoken_name(entry['group'])} is switched off "
                  "or no longer one of your chats.")
        return
    if _question_open(conv):  # only ONE WhatsApp send question at a time: wait for a later tick
        return
    outcome = await conv.gate.submit(_send_action(entry))
    if outcome.status == "done":
        saved.remove(entry["id"])
        line = f"Sent your scheduled message \"{entry['text']}\" to {spoken_name(entry['group'])}."
        await say(line if outcome.message.startswith("Sent to") else f"{outcome.message} It was your scheduled "
                  f"message \"{entry['text']}\".")
    elif outcome.status == "asked":  # the question is spoken; the entry stays until it is answered (see _answered)
        saved.set_state(entry["id"], "asked", token=outcome.token)
        await conv.report(outcome)
    else:  # WhatsApp refused, or "stop" in the countdown: kept, so it can still be sent now or cancelled
        saved.mark_missed(entry["id"], maybe_sent=_maybe_sent(entry["id"]))  # keeps a "may have gone out" note (M3)
        logger.info("whatsapp %s: a scheduled send did not go out", where)
        if _maybe_sent(entry["id"]):
            await say(f"Your scheduled message {_words(entry)} may have gone out: {outcome.message} Check "
                      "WhatsApp before you say send it now, or cancel it.")
            return
        await say(f"Your scheduled message {_words(entry)} didn't go: {outcome.message} Say send it now, or cancel it.")


def _maybe_sent(entry_id: str) -> bool:
    """Was Send possibly pressed for this saved entry (its `maybe_sent` note, set when the send broke midway)?"""
    entry = saved.get(entry_id)
    return bool(entry and entry.get("maybe_sent"))


async def recover(say) -> None:
    """M1: an entry left "sending" by a crash or a restart is turned into a missed one, with the warning that it may
    have gone out; said once. Run first when the loop starts (nothing is sending then)."""
    for entry in saved.pending():
        if entry.get("state") == "sending":
            saved.mark_missed(entry["id"], maybe_sent=True)
            await say(f"I may have sent your scheduled message {_words(entry)} before Jarvis stopped. Check WhatsApp "
                      "before you say send it now, or cancel it.")


async def cancel(conv, which: str) -> int:
    """I2: cancel scheduled sends (an id, next or all) and withdraw the open question of each cancelled entry, so a
    later yes can never send it. Returns how many were cancelled."""
    before = {e["id"]: e for e in saved.pending()}
    count = saved.cancel(which)
    gone = [e for i, e in before.items() if saved.get(i) is None]
    for entry in gone:
        if entry.get("state") == "asked" and entry.get("token") in conv.gate.pending:
            await conv.gate.answer(entry["token"], False, "cli")
    return count


def _question_open(conv) -> bool:
    """Is a WhatsApp send or schedule question open? A new one would be withdrawn by it, or a yes could land on it."""
    return any(a.kind in ("whatsapp.send", "whatsapp.schedule")
               for pending in conv.gate.pending.values() for a in pending.actions)


async def _answered(conv, say) -> None:
    """An entry whose question is no longer open and which still exists was not sent: the owner said no, or it
    expired (a yes removes the entry when it sends). It is kept as missed and said once, so the words aren't lost."""
    if time.monotonic() - getattr(conv.gate, "answered_at", -1e9) < ANSWER_GRACE_S:
        return  # M7: a yes just consumed its token; its send is starting (the entry is "sending" in a moment)
    for entry in saved.pending():
        if entry.get("state") == "asked" and entry.get("token") not in conv.gate.pending:
            saved.mark_missed(entry["id"])
            await say(f"I didn't send your scheduled message {_words(entry)}: no yes came. Say send it now, or "
                      "cancel it.")


async def due_now(conv, say) -> None:
    """One pass: questions that ended, then every waiting entry whose time has come. say(text) speaks a line."""
    await _answered(conv, say)
    for entry in saved.pending():
        if entry.get("state") == "pending" and entry["due"] <= time.time():
            try:
                await _one(conv, entry, say)
            except Exception:  # one bad entry must not stop the others, or the loop
                logger.exception("whatsapp: a scheduled send failed")


async def loop(conv) -> None:
    """Checks every CHECK_EVERY_S seconds for sends that have come due. Runs for the whole life of the daemon."""
    from jarvis.services import whatsapp  # here: that module imports the services this one is a peer of

    async def say(text: str) -> bool:
        """Say a line as a turn of its own."""
        return await whatsapp.say(conv, text)

    try:
        await recover(say)  # M1: before the first tick
    except Exception:
        logger.exception("whatsapp: recovering scheduled sends failed")
    while True:
        await asyncio.sleep(CHECK_EVERY_S)
        try:
            await due_now(conv, say)
        except Exception:  # never stop the daemon's loop
            logger.exception("whatsapp: the scheduled-sends loop failed")


# ---------- Claude's op later ----------

def _listing() -> str:
    """What is scheduled, soonest first: the id (to cancel by), the words, the group, the time, "missed" if so."""
    entries = saved.pending()
    if not entries:
        return "No WhatsApp messages are scheduled."
    def note(e: dict) -> str:
        """What to add after an entry that did not go: it may have gone out, or was only missed."""
        if e.get("state") != "missed":
            return ""
        return " (may have gone out: check WhatsApp)" if e.get("maybe_sent") else " (missed: not sent)"

    return "Scheduled WhatsApp messages: " + "; ".join(f"[{e['id']}] {_words(e)}{note(e)}" for e in entries)


async def tool(conv, given: dict, origin: str) -> tuple[str, bool]:
    """Claude's `whatsapp` op later: do = list (default) | cancel (which: an id, next or all) | send_missed (which:
    an id or empty for the first missed one: a fresh send through the gate, which asks or counts down as always).
    Returns (text for Claude, is_error)."""
    do = str(given.get("do") or "list")
    which = str(given.get("which") or "")
    if do == "list":
        return _listing(), False
    if do == "cancel":
        count = await cancel(conv, which or "next")
        return (f"done: cancelled {count} scheduled message{'s' if count != 1 else ''}." if count
                else "Nothing scheduled matches that."), False
    if do == "send_missed":
        missed = [e for e in saved.pending() if e.get("state") == "missed" and (not which or e["id"] == which)]
        if not missed:
            return "No missed scheduled message to send.", True
        entry = missed[0]
        if why := _fit(entry):
            saved.remove(entry["id"])
            return f"NOT SENT: {why}; the scheduled message was dropped.", True
        await whatsapp_reply.withdraw_sends(conv)  # one WhatsApp question at a time
        outcome = await conv.gate.submit(_send_action(entry, origin))
        if outcome.status == "asked":  # kept until answered: a no leaves it listed as missed again
            saved.set_state(entry["id"], "asked", token=outcome.token)
        return orchestrator.tool_result([outcome])
    return f"unknown do {do!r}: use list, cancel or send_missed", True
