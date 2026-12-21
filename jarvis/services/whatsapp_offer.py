"""The reply loop's state and the small helpers around it (moved out of whatsapp_reply.py, which was at the
600-line limit; behaviour unchanged): the offer's words, the send for one item, withdrawing open send questions.

    whatsapp_offer.STATE                      # the loop's one state dict (whatsapp_reply re-exports it)
    whatsapp_offer.offer_text()               # 'I have 3 replies ready. Send all, one by one, or later?'
    await whatsapp_offer.batch_done(conv, finish, yes, outcomes)   # after "send all" was answered

It imports nothing from whatsapp_reply (the reply loop imports it), so the loop's own finish step is passed in.
"""


from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.services import whatsapp_auto, whatsapp_sort
from jarvis.whatsapp.community import spoken_name

STALE_S = 1800  # "reply to them" works on the last check's items for 30 minutes
FINISHED: dict = {"at": 0.0}  # when the loop last ended: a "skip" just after it isn't "skip this song"
SAID_DRAFTS = 2  # F445: up to this many ready replies are said in the offer (more would be too long to listen to)
READ_OUT_S = 900  # Claude remembers the last message read out for 15 minutes ("why did you write …?")
STATE: dict = {}  # {"stage": offer|batch|sending|reply|confirm|idle, "items", "index", "token", "at", "asked_at",
#   "made", "sent", "skipped"}


def end() -> None:
    """Forget the loop (stop, panic, a new check)."""
    STATE.clear()


def first_open() -> int:
    """The first item nobody is being asked about: the current one once the loop has asked it, else the current."""
    return STATE.get("index", 0) + (1 if STATE.get("stage") in ("reply", "confirm") else 0)


def action(item: dict, text: str, origin: str) -> Action:
    """The send for one item: a quoted reply to its message."""
    return Action("whatsapp.send", {"group": item["group"], "text": text, "reply_to": item["message_id"],
                                    "sender": item["sender"]}, origin)


def read_out(group: str, text: str) -> None:
    """Tell Claude the exact message Jarvis just read out for a send, whoever wrote it (D335): asked about it later
    ("why did you type ok sir?"), Claude said it never wrote that, because the words came from another step."""
    orchestrator.focus("whatsapp_read_out", f"The last WhatsApp message Jarvis read out to send, to "
                       f"{spoken_name(group)}: {orchestrator.untrusted(text, 'draft')} (Jarvis wrote this text; "
                       "answer questions about it from here).", READ_OUT_S)


async def withdraw_sends(conv) -> None:
    """Withdraw every WhatsApp send question still open, before a new one is asked: only ONE at a time, so a
    yes can only ever send what was just read back (two were open at once in the first live try, 2026-11-16,
    and a yes on the screen sent the older one)."""
    for token, pending in list(conv.gate.pending.items()):
        if any(act.kind in ("whatsapp.send", "whatsapp.schedule", "whatsapp.react") for act in pending.actions):
            await conv.gate.answer(token, False, "cli")


def gone(item: dict) -> bool:
    """Is this item no longer to be offered or sent: its send is in flight right now (the phone's or the web page's
    Send), or a reply already went to its message (sent from a screen and answered there, F382)?"""
    return bool(item.get("sending")) or item.get("message_id", "") in whatsapp_auto.answered()


def ahead(kind: str) -> list[dict]:
    """The items of this kind still to be offered: ahead of the loop, and not `gone`."""
    return [item for item in STATE["items"][STATE["index"]:] if item["kind"] == kind and not gone(item)]


def left(kind: str) -> int:
    """How many items of this kind are still ahead."""
    return len(ahead(kind))


def plural(count: int, one: str, many: str) -> str:
    """'1 reply' / '3 replies'."""
    return f"{count} {one if count == 1 else many}"


def quoted() -> bool:
    """F445: are the drafts few enough to be said in the offer itself (so a "yes" there means send them)?"""
    return 0 < left("draft") <= SAID_DRAFTS


def offer_text(after_batch: bool = False, plain: bool = False) -> str:
    """'I have 1 reply ready. For Asha in Events Team, who asked: "When?" I'd say: "At 5." Send it, or later?',
    'I have 3 replies ready. And 1 message needs you. Send all, one by one, or later?', or '1 deadline I can remind
    you about. Shall we go through them?'. What needs you is repeated only next to drafts or after "send all" (the
    digest said it). plain=True leaves out the chats' words (for "said lately": Jarvis's words only)."""
    drafts, needs, remind = left("draft"), left("needs") + left("info"), left("remind")
    more = []
    if needs and (drafts or after_batch):
        more.append(f"{plural(needs, 'message needs', 'messages need')} you.")
    if remind:
        more.append(f"{plural(remind, 'deadline', 'deadlines')} I can remind you about.")
    if drafts:
        also = "".join(f" And {part}" for part in more)
        said = "" if plain or not quoted() else "".join(f" {whatsapp_sort.said_draft(item)}" for item in ahead("draft"))
        ask = {1: "Send it, or later?", 2: "Send both, one by one, or later?"}.get(drafts) if quoted() else None
        return f"I have {plural(drafts, 'reply', 'replies')} ready.{said}{also} " \
               f"{ask or 'Send all, one by one, or later?'}"
    return " ".join([*more, "Shall we go through them?"])


async def batch_done(conv, finish, yes: bool, outcomes: list) -> None:
    """After "send all" was answered (a yes or no) or counted down at "free": count what went, then offer the rest
    (what needs the owner, the reminders) or finish (the loop's own `finish(conv)`)."""
    STATE["stage"] = "offer"
    if not yes:
        await conv.speak("Okay, nothing sent. " + offer_text())
        return
    STATE["sent"] += sum(1 for o in outcomes if o.status == "done")
    # the drafts come first in the list (a draft in flight is skipped too: it is being sent)
    STATE["index"] += sum(1 for item in STATE["items"][STATE["index"]:] if item["kind"] == "draft")
    if STATE["index"] >= len(STATE["items"]):
        await finish(conv)
    else:
        await conv.speak(offer_text(after_batch=True))
