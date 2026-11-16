"""Auto mode (v1.19 part 6, whatsapp.md §8): Jarvis answers `can_answer` messages by itself, within the limits.

    sent = await whatsapp_auto.run(conv, groups, say)    # after the digest of a check; say(text) speaks a line

Only for groups the owner put in `auto` (never the announcements group), and only for replies the sorter
wrote from the owner's facts. Each one must pass EVERY limit (actions/whatsapp.py `auto_refusal`: quiet hours,
length, message age, confidence, always-ask topics and people, links/numbers/emails, sends per hour), at most
`per_check` per check. Before each send Jarvis says it with a COUNTDOWN_S countdown ("… Say stop to cancel."):
"stop" / "cancel" stops the check and every send still waiting (services/whatsapp.stop). A reply that may not
go out by itself is not lost: it is offered afterwards as a ready draft, with a question (whatsapp_reply.offer).
At safety level `ask` nothing is sent by itself (every change asks there), so everything becomes a draft.
"""

import asyncio

from jarvis.actions import whatsapp as wa_actions
from jarvis.actions.registry import Action
from jarvis.core import config, log
from jarvis.whatsapp import community

logger = log.get("whatsapp")
COUNTDOWN_S = 10  # the owner's time to say "stop" before an auto send (whatsapp.md §8)


def auto_args(group: str, item: dict) -> dict:
    """The send for one sorted item, with what the limits look at (the message's time and text, confidence)."""
    return {"group": group, "text": item["draft"], "reply_to": item["message_id"], "sender": item["sender"],
            "auto": True, "message_time": item.get("time", ""), "message_text": item.get("text", ""),
            "confidence": item.get("confidence", 0)}


async def run(conv, groups: list[dict], say) -> int:
    """Send the replies that may go out by themselves, one by one, each after a spoken countdown. Marks each
    sent item ("sent": True) so it isn't offered again. Returns how many were sent."""
    settings = community.load()
    if config.get("safety.level") == "ask" or not any(g["mode"] == "auto" for g in settings["groups"]):
        return 0
    sent = 0
    for group in groups:
        for item in group["items"]:
            if item["category"] != "can_answer" or not item.get("draft") or item.get("sent"):
                continue
            if sent >= settings["limits"]["per_check"]:
                return sent  # the rest are offered as drafts
            args = auto_args(group["name"], item)
            why = wa_actions.auto_refusal(args)
            if why:  # stays a draft; the reason is logged without names or text
                logger.info("whatsapp %s: a reply kept as a draft (%s)", community.label(settings, group["name"]),
                            "not auto mode" if "auto mode" in why else "a limit")
                continue
            # 1. say it and wait: "stop" cancels this task during the countdown
            await say(f"Sending to {community.spoken_name(group['name'])} in {COUNTDOWN_S} seconds: "
                      f"\"{item['draft']}\". Say stop to cancel.")
            await asyncio.sleep(COUNTDOWN_S)
            # 2. through the gate: risk `change` only while every limit is still met (checked again there)
            outcome = await conv.gate.submit(Action("whatsapp.send", args, "whatsapp"))
            if outcome.status == "asked":  # a limit changed in the meantime: no question here, it stays a draft
                await conv.gate.answer(outcome.token, False, "cli")
                continue
            await say(outcome.message)  # "Sent to Events Team." or why it wasn't
            if outcome.status == "done":
                item["sent"] = True
                sent += 1
    return sent
