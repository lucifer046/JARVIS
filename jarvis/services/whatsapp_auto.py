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

Also here: when a check nobody asked for may speak (F254, D210). A message that tags the owner and only they can
answer is said at once; everything else waits in HELD for one round-up an hour (services/whatsapp.py says it).
What waits there is kept true (F381, F382): a message a reply went to (any way) is never offered again, a later
sort of the group drops older drafts and keeps one item per message, and what the sorter calls settled goes.
"""

import time

from jarvis.actions import whatsapp as wa_actions
from jarvis.actions import whatsapp_chat
from jarvis.actions.registry import Action
from jarvis.core import config, log
from jarvis.whatsapp import community

logger = log.get("whatsapp")
SAID_SENDS = 3  # the report after a check quotes at most this many sends; the rest are counted


def auto_args(group: dict, item: dict) -> dict:
    """The send for one sorted item of a sorted group, with what the limits look at: the message's time and text,
    confidence, and when the owner last typed in that chat (F385)."""
    return {"group": group["name"], "text": item["draft"], "reply_to": item["message_id"], "sender": item["sender"],
            "auto": True, "message_time": item.get("time", ""), "message_text": item.get("text", ""),
            "confidence": item.get("confidence", 0), "owner_last": group.get("owner_last", "")}


def react_args(group: dict, item: dict) -> dict:
    """The reaction for one item the sorter marked `react`: the same facts the limits look at as a send has, with the
    message to react to and the emoji instead of the reply's words."""
    args = {**auto_args(group, item), "message": item["message_id"], "emoji": item["react"]}
    del args["text"], args["reply_to"]  # a reaction has no words and quotes nothing
    return args


async def run(conv, groups: list[dict], say) -> int:
    """Send the replies that may go out by themselves, then say once what was sent. Marks each sent item
    ("sent": True) so it isn't offered again. Returns how many were sent."""
    settings = community.load()
    if config.get("safety.level") == "ask" or not any(g["mode"] == "auto" for g in settings["groups"]):
        return 0
    sent: list[str] = []  # "to Asha in Events Team: "At 5 pm."", for the report
    for group in groups:
        for item in group["items"]:
            if item["category"] != "can_answer" or not (item.get("draft") or item.get("react")) or item.get("sent"):
                continue
            if item.get("reused"):  # a draft written for another group's question is only ever offered (part 9)
                continue
            if item.get("join") and not settings.get("join_send"):  # D319: join-ins are offered first, by default
                continue
            if len(sent) >= settings["limits"]["per_check"]:
                break  # the rest are offered as drafts
            # D313: a pure acknowledgement the sorter marked `react` goes out as a reaction, under the same limits
            # (the draft stays: if the reaction may not go out, the draft is offered as usual)
            reaction = bool(item.get("react"))
            args = react_args(group, item) if reaction else auto_args(group, item)
            why = whatsapp_chat.auto_refusal(args) if reaction else wa_actions.auto_refusal(args)
            if why:  # stays a draft; the limit's own words name no person and quote no text (F261: "a limit"
                # alone hid which one held the 12-01 reply back)
                logger.info("whatsapp %s: a %s kept back (%s)", community.label(settings, group["name"]),
                            "reaction" if reaction else "reply kept as a draft", why)
                continue
            # through the gate: risk `change` only while every limit is still met (checked again there)
            kind = "whatsapp.react" if reaction else "whatsapp.send"
            outcome = await conv.gate.submit(Action(kind, args, "whatsapp"))
            if outcome.status == "asked":  # a limit changed in the meantime: no question here, it stays a draft
                await conv.gate.answer(outcome.token, False, "cli")
                continue
            if outcome.status == "done":
                item["sent"] = True
                where = f"{item['sender'] or 'someone'} in {community.spoken_name(group['name'])}"
                sent.append(f"with {item['react']} to {where}" if reaction else f"to {where}: \"{item['draft']}\"")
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


# ---------- when a check by itself speaks (F254, D210) ----------

ANNOUNCE_EVERY_S = 3600  # the owner (11-30): "in 1 hour, it should announce once"
HELD: dict = {"groups": [], "said_at": 0.0}  # what checks by themselves found since the last round-up, and when
# that was said (memory only). said_at 0: the first news after a start is said at once, then at most hourly


def urgent(item: dict) -> bool:
    """Must the owner hear this now? A message that tags them (or replies to them) that only they can answer:
    a decision (needs_you) or a fact Jarvis doesn't have (needs_info). A tag Jarvis can answer itself can wait."""
    return bool(item.get("mentions_you")) and item["category"] in ("needs_you", "needs_info")


def split_urgent(groups: list[dict]) -> tuple[list[dict], list[dict]]:
    """(the groups with only their urgent items, the groups with everything else). A group with only urgent items
    still goes into the second list (with no items), so the round-up counts its new messages."""
    now, later = [], []
    for group in groups:
        hot = [item for item in group["items"] if urgent(item)]
        if hot:
            now.append({**group, "items": hot})
        later.append({**group, "items": [item for item in group["items"] if not urgent(item)]})
    return now, later


def merge(groups: list[dict], more: list[dict]) -> list[dict]:
    """The two lists as one entry per group: new counts added, items one after the other, the newest summary and
    recent messages (for a reply Jarvis writes). `more` is the newer sort: an older item about the same message
    gives way to it, and an older draft not sent is dropped (F382: the chat has moved on; the newer sort writes one
    again if a reply still fits). Neither list is changed."""
    merged = {g["name"]: {**g, "items": list(g["items"])} for g in groups}
    for group in more:
        old = merged.get(group["name"])
        if old is None:
            merged[group["name"]] = {**group, "items": list(group["items"])}
            continue
        newer = {item["message_id"] for item in group["items"] if item["message_id"]}
        kept = [item for item in old["items"] if item["message_id"] not in newer
                and not (item["category"] == "can_answer" and not item.get("sent"))]
        old.update(new=old["new"] + group["new"], items=kept + group["items"],
                   sorted=old["sorted"] and group["sorted"], summary=group.get("summary") or old.get("summary", ""),
                   context=group.get("context") or old.get("context", []))
    return list(merged.values())


def hold(groups: list[dict]) -> None:
    """Keep a check's news (not urgent) for the next round-up."""
    HELD["groups"] = merge(HELD["groups"], groups)


def roundup_due(now: float | None = None) -> bool:
    """Is there news held and has an hour passed since the last round-up (or a check the owner asked for)?"""
    return bool(HELD["groups"]) and (now or time.time()) - HELD["said_at"] >= ANNOUNCE_EVERY_S


def take_held() -> list[dict]:
    """Everything held, forgotten here; the hour starts again, since the owner hears it now. A message a reply went
    to since it was held (F382: through Claude or the reply loop), or one now older than 48 hours (F450), is left
    out."""
    done = answered()
    # F450: an item held past REPLY_WINDOW_HOURS is dropped too: it is never offered or answered any more
    groups = [{**g, "items": [i for i in g["items"] if i["message_id"] not in done and wa_actions.in_reply_window(i)]}
              for g in HELD["groups"]]
    HELD["groups"] = []
    HELD["said_at"] = time.time()
    return groups


# ---------- what still waits for the owner, and what is settled (F381, F382) ----------

ASKS = ("needs_you", "needs_info", "can_answer")  # the kinds of item that ask something of the owner


def answered() -> set[str]:
    """F382: the messages a reply went to today, sent any way (by itself, the reply loop, through Claude)."""
    return {s["reply_to"] for s in wa_actions.SENT if s.get("reply_to") and not s.get("deleted")}


def entry(item: dict) -> dict:
    """An item as the sorter is shown it among the things waiting ({message_id, sender, what}). `what` is written
    as a summary's open item is (whatsapp_notes.add), so the two are known as one thing."""
    return {"message_id": item.get("message_id", ""), "sender": item.get("sender", ""),
            "what": str(item.get("question") or item.get("reason") or item.get("text") or "")[:160]}


def waiting(group: str) -> list[dict]:
    """F381: what is held for the round-up in one group that still asks something of the owner."""
    done = answered()
    return [entry(i) for g in HELD["groups"] if g["name"] == group for i in g["items"]
            if i["category"] in ASKS and not i.get("sent") and i["message_id"] not in done
            and wa_actions.in_reply_window(i)]  # F450


def settle(group: str, ids: set[str]) -> int:
    """F381: take the items about these messages out of what is held for the round-up. Returns how many went."""
    gone = 0
    for held in HELD["groups"]:
        if held["name"] == group:
            kept = [i for i in held["items"] if not (i["message_id"] and i["message_id"] in ids)]
            gone += len(held["items"]) - len(kept)
            held["items"] = kept
    return gone


def take_roundup() -> list[dict]:
    """The held news for the hourly round-up, or [] when it is only chatter (every item `ignore`): then it is
    dropped without a word, since "10 new messages, nothing needs you" every hour is no use."""
    groups = take_held()
    worth = any(item["category"] != "ignore" for g in groups for item in g["items"])
    return groups if worth or any(not g["sorted"] for g in groups) else []
