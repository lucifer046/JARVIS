"""The Waiting list: the reply loop's ready drafts, seen from the phone and the web page (v1.46 part 13, D314).

    waiting_drafts()                      # [{index, group, sender, question, reply}] (a read: changes nothing)
    await send_one(conv, 0, "remote:abc", signed=True, group=…, reply=…)   # through the gate like any send
    skip_one(0, group=…, reply=…)         # nothing sent; the spoken loop doesn't offer it again

whatsapp_reply re-exports the three. They work on the loop's own items (whatsapp_offer.STATE), so a draft sent
or skipped here is gone from the spoken loop too, and one sent or skipped by voice is gone from this list.

A draft is named by its place in the list AND its message id, group and reply words, all required: the place alone
could point at another draft after one was sent or skipped by voice, and two drafts in one group may say the same
words, so a changed list is refused ("Open the list again"), never guessed. A draft being sent is marked
(`item["sending"]`) before the first await, so a second tap, click or "send all" cannot send it twice.
The gate decides as for any send; nothing here lowers a risk or changes the safety level. Never logs a draft.
"""

import time

from jarvis.services import whatsapp_offer
from jarvis.services.whatsapp_offer import FINISHED, STATE


def _waiting_items() -> list[dict]:
    """The ready replies the loop has not reached yet, in the order it will offer them ([] when the loop is old).
    The one being asked right now is not in it (the owner is in the middle of it)."""
    if time.time() - STATE.get("made", 0) > whatsapp_offer.STALE_S:
        return []
    return [item for item in STATE.get("items", [])[whatsapp_offer.first_open():]
            if item["kind"] == "draft" and not whatsapp_offer.gone(item)]  # (in flight, or answered another way)


def waiting_drafts() -> list[dict]:
    """What the Waiting list shows: [{index, message_id, group, sender, question, reply}];
    `index` is the place in this list."""
    return [{"index": n, "message_id": item["message_id"], "group": item["group"], "sender": item["sender"],
             "question": item["question"] or item["text"] or item["reason"], "reply": item["draft"]}
            for n, item in enumerate(_waiting_items())]


def _pick(index: int, group: str, reply: str, message_id: str) -> dict:
    """The waiting draft at `index`, only if it is still the one the screen showed: its message id, group and reply
    words must all be given and match to the letter. LookupError says what is wrong, in words for the screen."""
    if STATE.get("stage") in ("batch", "sending"):
        raise LookupError("Jarvis is asking about all the replies at once right now. Answer that first")
    drafts = _waiting_items()
    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(drafts):
        raise LookupError("That reply isn't waiting any more. Open the list again")
    item = drafts[index]
    if not (group and reply and message_id) or (item["group"], item["draft"], item["message_id"]) != \
            (group, reply, message_id):
        raise LookupError("The waiting replies changed, so I did nothing. Open the list again")
    return item


def _drop(item: dict, sent: bool) -> None:
    """Take a draft out of the loop (it went out, or was skipped) so the spoken loop never offers it again; the
    loop ends when nothing is left ahead."""
    items = STATE.get("items", [])
    place = next((n for n, other in enumerate(items) if other is item), None)
    if place is None:  # the loop ended meanwhile (stop, a new check): nothing to take out
        return
    del items[place]
    if place < STATE["index"]:
        STATE["index"] -= 1  # the item being asked keeps its place
    STATE["sent" if sent else "skipped"] += 1
    if STATE["index"] >= len(items):
        whatsapp_offer.end()
        FINISHED["at"] = time.time()


async def send_one(conv, index: int, origin: str, signed: bool = False, group: str = "", reply: str = "",
                   message_id: str = "") -> str:
    """Send the waiting draft at `index` through the gate like any send (same risk, same level; `origin` is the
    phone's "remote:<id>" or "ui"). `signed`: the caller's fingerprint already covered this very send, so the
    gate's question (or the phone's fingerprint stand-in for the countdown at "free") is answered at once with it.
    Returns what to show; the loop moves on only when it went out. Raises LookupError if the draft is not there
    (or is being sent already)."""
    item = _pick(index, group, reply, message_id)
    item["sending"] = True  # before the first await: a second tap or click finds it gone (see _waiting_items)
    try:
        await whatsapp_offer.withdraw_sends(conv)  # only ONE send question at a time
        if STATE.get("stage") == "confirm":  # the spoken read-back was just withdrawn: that item waits for new words
            STATE.update(stage="reply", token="")
        outcome = await conv.gate.submit(whatsapp_offer.action(item, item["draft"], origin), signed=signed)
        if outcome.status == "asked" and signed:
            outcome = (await conv.gate.answer(outcome.token, True, origin, signed=True))[0]
        if outcome.status == "done":
            _drop(item, sent=True)
        return outcome.message
    finally:
        item.pop("sending", None)  # denied, failed, or only asked (a later yes is caught by answered()): try again


def skip_one(index: int, group: str = "", reply: str = "", message_id: str = "") -> str:
    """Skip the waiting draft at `index` (nothing is sent; the spoken loop doesn't offer it again)."""
    _drop(_pick(index, group, reply, message_id), sent=False)
    return "Skipped."
