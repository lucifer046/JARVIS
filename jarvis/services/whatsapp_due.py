"""The WhatsApp checks nobody asked for (v1.19 part 7, D103 #9, D131): when a periodic or real-time check is due,
and the loops that start them. Split out of services/whatsapp.py (v1.46 part 10, R9) because that file was at its
size limit; the behaviour is unchanged.

    whatsapp_due.periodic_due(conv)         is a periodic check due now? (the loop is periodic_checks)
    whatsapp_due.realtime_due(conv, settings)   may a real-time look happen now? (the loop is realtime_checks)
    await whatsapp_due.dry_check(conv)      the whole check with nothing sent (usertest --dry-check)

This module imports services/whatsapp.py (the check itself, `running()`, `say`) and uses it only at call time;
`whatsapp.watch` imports this module inside the function for the same reason. The in-memory state of the loops
(`PERIODIC`, `SKIPPED`) lives here.
"""

import asyncio
import time

from jarvis.actions import whatsapp as wa_actions
from jarvis.core import log
from jarvis.services import delivery, whatsapp, whatsapp_archived, whatsapp_auto, whatsapp_reply
from jarvis.services.whatsapp_window import reopen_if_closed
from jarvis.whatsapp import community
from jarvis.whatsapp.channel import Unavailable

logger = log.get("whatsapp")
REALTIME_EVERY_S = 30  # D131: how often the chat list's top rows are looked at for news in auto groups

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
    waited = time.time() - max(PERIODIC["at"], whatsapp.LAST.get("at", 0.0))
    if not PERIODIC["now"] and waited < int(switch.get("minutes", 5)) * 60:
        return False
    now = time.localtime()
    if community.in_quiet_hours(settings, now.tm_hour, now.tm_min):
        return False
    if conv.whatsapp is None or not conv.whatsapp.connected or whatsapp.running() or whatsapp_reply.active():
        return False
    return not (conv.standby or conv.listener.listening or (conv.turn is not None and not conv.turn.done()))


async def dry_check(conv) -> dict:
    """The whole check with NOTHING sent (usertest --dry-check, whatsapp.md §12): read and sort as a real check,
    then report what would happen: the digest, each reply auto mode would send or keep (and why), and what the
    reply loop would offer. Groups are opened in WhatsApp (as by any check), nothing else changes."""
    said = await whatsapp.check(conv, save=False)
    groups = whatsapp.LAST.get("groups") or []
    auto = []
    for group in groups:
        for item in group["items"]:
            if item["category"] == "can_answer" and item.get("draft"):
                why = wa_actions.auto_refusal(whatsapp_auto.auto_args(group, item))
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
                whatsapp.RUNNING["task"] = asyncio.create_task(
                    whatsapp._in_background(conv, whatsapp.check(conv), periodic=True))
                whatsapp.RUNNING["periodic"] = True
        except Exception:  # a bad settings file must never stop the daemon's loop
            logger.exception("periodic WhatsApp check didn't start")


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
    if conv.whatsapp is None or not conv.whatsapp.connected or whatsapp.running() or whatsapp_reply.active():
        return False
    return not (conv.listener.listening or (conv.turn is not None and not conv.turn.done()))


SKIPPED = {"why": ""}  # F440: the last reason a real-time look was skipped (logged once per reason)


async def realtime_checks(conv) -> None:
    """D131, runs for the daemon's life: every REALTIME_EVERY_S look at the chat list's top rows (no scrolling);
    an auto group with news that has been quiet about a minute is checked like a periodic check (auto replies
    within the limits, what needs the owner offered). What couldn't be said is said once Jarvis may speak."""
    while True:
        await asyncio.sleep(REALTIME_EVERY_S)
        try:
            watching = community.load()["periodic"].get("enabled")  # F77: off = nothing is said unasked
            # F255: kept lines wait out focus, study mode, a share and a film too (the router's moment)
            if watching and whatsapp_auto.AWAY["lines"] and not whatsapp.running() and not await delivery.why_not(conv):
                await whatsapp.say(conv, whatsapp_auto.away_text())
                whatsapp_reply.unhold()  # F56: the held offer has been said now: its answer goes to the loop
            settings = community.load()
            if not realtime_due(conv, settings):
                continue
            fresh = await conv.whatsapp.request("fresh", timeout=10, open_if_needed=False)  # F38: never opens the app
            due = whatsapp_auto.due_groups(fresh.get("groups") or [], settings, time.time())
            # D315: the number on the Archived entry went up (read without opening it), held steady for settle_s, and a
            # confirmed group is archived, not within 5 minutes of the last such check: a normal check, which looks in
            # Archived itself, instead of one for the due groups only
            archived = whatsapp_archived.due(fresh.get("archived_unread"), settings, time.time())
            if due or archived:
                counts = None if archived else [{"group": name, "unread": count} for name, count in due.items()]
                whatsapp.RUNNING["task"] = asyncio.create_task(
                    whatsapp._in_background(conv, whatsapp.check(conv, counts=counts), periodic=True))
                whatsapp.RUNNING["periodic"] = True
        except (Unavailable, RuntimeError, TimeoutError, LookupError) as error:
            # F440: said when the reason changes, not every REALTIME_EVERY_S (315 lines while WhatsApp was closed)
            if SKIPPED["why"] != type(error).__name__:
                SKIPPED["why"] = type(error).__name__
                logger.info("real-time WhatsApp look skipped (%s); said again only when that changes", SKIPPED["why"])
            continue
        except Exception:  # never stop the daemon's loop
            logger.exception("real-time WhatsApp look failed")
            continue
        SKIPPED["why"] = ""  # a look went through: the next skip is said again
