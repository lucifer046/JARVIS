"""Auto mode (v1.19 part 6, whatsapp.md §8, D114): Jarvis answers by itself, within the limits, then says what it sent.

    sent = await whatsapp_auto.run(conv, groups, say)    # after the digest of a check; say(text) speaks a line

Only for groups the owner put in `auto` (never the announcements group), and only `can_answer` replies (the
sorter writes them in the owner's own tone: greetings, thanks, acknowledging, routine okays, banter, simple
answers; never money, promises, decisions or anything sensitive: those are `needs_you`). Each one must pass
EVERY limit (actions/whatsapp.py `auto_refusal`: quiet hours, length, message age, confidence, always-ask topics
and people, links/numbers/emails, sends per hour), at most `per_check` per check. There is no countdown before
a send (the owner's choice, D114: no asking for these); afterwards Jarvis says what went where, and "undo that"
deletes the last one for everyone within the undo time. A reply that may not go out by itself is not lost: it is
offered afterwards as a ready draft, with a question (whatsapp_reply.offer).
At safety level `ask` nothing is sent by itself (every change asks there), so everything becomes a draft.
"""

from jarvis.actions import whatsapp as wa_actions
from jarvis.actions.registry import Action
from jarvis.core import config, log
from jarvis.whatsapp import community

logger = log.get("whatsapp")
SAID_SENDS = 3  # the report after a check quotes at most this many sends; the rest are counted


def auto_args(group: str, item: dict) -> dict:
    """The send for one sorted item, with what the limits look at (the message's time and text, confidence)."""
    return {"group": group, "text": item["draft"], "reply_to": item["message_id"], "sender": item["sender"],
            "auto": True, "message_time": item.get("time", ""), "message_text": item.get("text", ""),
            "confidence": item.get("confidence", 0)}


async def run(conv, groups: list[dict], say) -> int:
    """Send the replies that may go out by themselves, then say once what was sent. Marks each sent item
    ("sent": True) so it isn't offered again. Returns how many were sent."""
    settings = community.load()
    if config.get("safety.level") == "ask" or not any(g["mode"] == "auto" for g in settings["groups"]):
        return 0
    sent: list[str] = []  # "to Asha in Events Team: "At 5 pm."", for the report
    for group in groups:
        for item in group["items"]:
            if item["category"] != "can_answer" or not item.get("draft") or item.get("sent"):
                continue
            if len(sent) >= settings["limits"]["per_check"]:
                break  # the rest are offered as drafts
            args = auto_args(group["name"], item)
            why = wa_actions.auto_refusal(args)
            if why:  # stays a draft; the reason is logged without names or text
                logger.info("whatsapp %s: a reply kept as a draft (%s)", community.label(settings, group["name"]),
                            "not auto mode" if "auto mode" in why else "a limit")
                continue
            # through the gate: risk `change` only while every limit is still met (checked again there)
            outcome = await conv.gate.submit(Action("whatsapp.send", args, "whatsapp"))
            if outcome.status == "asked":  # a limit changed in the meantime: no question here, it stays a draft
                await conv.gate.answer(outcome.token, False, "cli")
                continue
            if outcome.status == "done":
                item["sent"] = True
                sent.append(f"to {item['sender'] or 'someone'} in {community.spoken_name(group['name'])}: "
                            f"\"{item['draft']}\"")
            else:  # not sent (WhatsApp refused, the box was busy …): said plainly
                await say(outcome.message)
    if sent:
        more = len(sent) - SAID_SENDS
        quoted = "; ".join(sent[:SAID_SENDS]) + (f"; and {more} more" if more > 0 else "")
        await say(f"I replied {quoted}. Say undo that to take the last one back.")
    return len(sent)


# ---------- real-time checks of auto groups (D131) ----------

WATCH: dict = {"seen": {}, "since": {}}  # group -> unread count last seen; group -> when that count last changed
AWAY: dict = {"lines": []}  # what a check found while Jarvis couldn't speak (standby, a call): said when it can


def due_groups(fresh: list[dict], settings: dict, now: float) -> dict:
    """{group: unread} of the auto groups whose news has been quiet for settle_s (the owner's "about a minute"), so
    a busy chat is checked once, not per message. `fresh` is the extension's look at the top rows (no scrolling)."""
    auto = {g["name"] for g in settings["groups"] if g["mode"] == "auto"}
    for chat in fresh:
        name, count = chat["group"], int(chat.get("unread") or 0)
        if name in auto and count and WATCH["seen"].get(name) != count:
            WATCH["seen"][name], WATCH["since"][name] = count, now
    settle = float(settings["realtime"].get("settle_s", 60))
    due = {name: WATCH["seen"][name] for name, since in WATCH["since"].items() if now - since >= settle}
    for name in due:  # checked now; the next new message starts the wait again
        WATCH["since"].pop(name, None)
    return due


def keep_for_later(text: str) -> None:
    """A check's words that couldn't be said now: kept (the newest 3) to say when the owner is back."""
    if text.strip():
        AWAY["lines"] = [*AWAY["lines"][-2:], text.strip()]


def away_text() -> str:
    """'While you were away: …' once, then forgotten ('' when there is nothing)."""
    lines, AWAY["lines"] = AWAY["lines"], []
    return ("While you were away, on WhatsApp: " + " ".join(lines)) if lines else ""
