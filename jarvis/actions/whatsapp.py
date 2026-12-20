"""WhatsApp actions (v1.19 part 5, whatsapp.md §9): sending a reply and deleting Jarvis's own last send.

    whatsapp.send        send a text to a confirmed group, as a quoted reply when reply_to is given
    whatsapp.delete_own  "delete for everyone" on Jarvis's last send, only within 2 minutes (D103 §15 #7)
    whatsapp.edit        WhatsApp's own Edit on the owner's last message, within 15 minutes (F141)
    (whatsapp.react, a reaction with an emoji, is in whatsapp_chat.py, v1.46 part 7)

A send may @mention people first (`tags`, F142): the extension picks each one from WhatsApp's own members list.

Importing this module registers them (and whatsapp.schedule, from whatsapp_later.py). All three are `floor`: they
ask at every safety level, so the gate's question IS the read-back ("Send 'Yes, 5 pm works' to Events Team,
replying to Asha?"), and the single-use yes token is bound to that exact text, group and message (safety.md §3).

The one exception (D94, part 6): a send marked `auto` to a group in `auto` mode that passes EVERY limit of
whatsapp.md §8 / §15 (`auto_refusal`) is risk `change`, so the gate runs it without a question (it still
asks at safety level `ask`). The limits are checked when the gate decides AND again just before it runs.
The other (D313): a scheduled send carries a `later_id` and is `change` only when its id, group and words are
exactly what the owner said yes to when they scheduled it (actions/whatsapp_later.py).

The gate runs actions in a worker thread; the WhatsApp channel lives on the daemon's event loop, so each
request is handed to that loop (`use()` is called once by main.py). The boundary is checked by the channel
before anything leaves, and again by the extension.

What was sent today is kept in memory only (`SENT`, whatsapp.md §9): the web UI's "Sent today" list and
"what did you send today?" read it. Nothing is written to disk, and the audit log never holds the text.
"""

import asyncio
import re
import time
from datetime import datetime

from jarvis.actions import whatsapp_chat, whatsapp_later  # noqa: F401  (whatsapp_chat registers whatsapp.react)
from jarvis.actions.registry import Spec, register
from jarvis.core import log, paths
from jarvis.whatsapp import community
from jarvis.whatsapp.channel import Unavailable

logger = log.get("whatsapp")
# "undo that" / "delete my last message" works only this soon after a send: the owner's setting `undo_minutes`
# (default 10, D106; WhatsApp itself allows about 2 days)
SEND_TIMEOUT_S = 60  # open the group, find the message to quote, type, send, wait for the tick
OPEN_ALLOWANCE_S = 35  # extra wait when the channel has to start the WhatsApp app first (F17)
MAX_TEXT = 2000  # a dictated reply may run to a few paragraphs; anything longer is a mistake
# below this, the sorter wasn't sure enough to answer for the owner. D323 (the owner 12-18: "make it slightly less
# safe"): 0.8 held back everyday replies the sorter was fairly sure of
AUTO_CONFIDENCE = 0.7
# F469: a join-in's own bar, used by whatsapp_join too. It was 0.6 there and 0.8 here, so a join-in in between was
# written and then always held back. The model is cautious about light talk (D322), and a join-in's words pass their
# own checks (whatsapp_join.safe_words)
JOIN_CONFIDENCE = 0.6
# F385: no reply by itself in a chat where the owner typed this recently. D324 (the owner 12-18: "soft brakes"): 10
# minutes kept Jarvis out of a chat long after the owner had gone; 5 is enough to see they have stopped
OWNER_HERE_MIN = 5
# D333 (the owner 12-21): the per-group cap (D324, D330: 50 an hour) and the per-check cap are gone. The account is
# kept safe by the hourly limit, a ten-minute share of it (no burst can spend the hour at once) and the typing pace
TEN_MIN_PARTS = 6  # the hourly limit split into six ten-minute parts
_LINK: dict = {}  # {"channel": the extension's Channel, "loop": the daemon's event loop}; set by use()
SENT: list[dict] = []  # [{at, group, text, message_id, reply_to, status, deleted, described, auto}] today's sends,
# newest last. reply_to: the message a reply answered (F382: it is never offered again)
EARLIER: list[dict] = []  # F504: times of sends by themselves before the last restart (data/whatsapp_held.json), so
# the hourly and ten-minute limits still count them: a restart must never open a fresh budget (WhatsApp bans bursts)
TEST: dict = {}  # the last test send to the owner's own test chat {"at", "message_id"} (usertest only, never in SENT)


def use(channel, loop: asyncio.AbstractEventLoop) -> None:
    """Called once by the daemon: the channel and loop the actions send through."""
    _LINK.update(channel=channel, loop=loop)


def _ask(cmd: str, args: dict, timeout: float, test: bool = False):
    """One request to the extension from the gate's worker thread (waits for its answer). test: the owner's
    test chat (the channel then allows exactly that chat and nothing else)."""
    channel = _LINK.get("channel")
    if channel is None:
        raise Unavailable("WhatsApp isn't set up")
    # not connected? the channel opens the WhatsApp app itself (F17) before it gives up
    future = asyncio.run_coroutine_threadsafe(channel.request(cmd, args, timeout=timeout, test=test), _LINK["loop"])
    return future.result(timeout + OPEN_ALLOWANCE_S + 5)


def tidy(text: str) -> str:
    """The text as it will be sent: spacing tidied inside each line, at most one blank line between paragraphs."""
    lines = [" ".join(line.split()) for line in str(text).replace("\r", "").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def deliver(group: str, text: str, reply_to: str = "", test: bool = False, tags: list | None = None) -> dict:
    """Have the extension send it and check its postcondition (D21: only a message shown as yours counts).
    Returns {"id", "status": sent | pending | unconfirmed, "checked", "detail"}. Once Send was pressed the
    extension never answers with an error: "unconfirmed" = it may have gone out (never "failed": that invites a
    second, duplicate send). Used by whatsapp.send and the usertest's test send. tags: people to @mention first
    (F142); "text" in the answer is then the whole message as shown ("@Rahul Kumar make the reel")."""
    request = {"group": group, "text": text, "reply_to": reply_to}
    if tags:
        request["tags"] = list(tags)
    reply = _ask("send", request, SEND_TIMEOUT_S, test) or {}
    message_id = str(reply.get("id", ""))
    status = str(reply.get("status", "sent"))
    if not message_id:
        status = "unconfirmed"  # no message found after Send: it can't count as sent, and may still have gone out
    return {"id": message_id, "status": status, "text": str(reply.get("text") or text),
            "plain_tags": [str(t) for t in reply.get("plain_tags") or []],
            "checked": bool(reply.get("checked", True)), "detail": str(reply.get("detail", "")),
            # D315: an archived group WhatsApp moved out when the message was sent, and the extension couldn't put back
            "archive_note": str(reply.get("rearchive_failed") or ""),
            "archive_unchecked": bool(reply.get("archived_unchecked"))}


def said_after(reply: dict, where: str) -> str:
    """How a send ended, in words: sent, sent without a tick yet, sent but its text unchecked, or maybe sent."""
    moved = f" WhatsApp moved {where} out of Archived and I couldn't put it back." if reply.get("archive_note") else ""
    if reply.get("archive_unchecked"):
        moved += f" I couldn't check whether {where} is still archived."
    return _said_after(reply, where) + moved


def _said_after(reply: dict, where: str) -> str:
    """The send's own sentence (said_after adds what happened to an archived group)."""
    if reply["status"] == "unconfirmed":
        return (f"I pressed Send, but I can't see the message in {where}. It may have gone out: "
                "please check WhatsApp before we try again.")
    if not reply["checked"]:
        return f"Sent to {where}, but I couldn't double-check its text in the chat."
    if reply["status"] != "sent":
        return f"It's in {where}, but WhatsApp hasn't sent it yet (no tick)."
    return f"Sent to {where}."


# ---------- whatsapp.send ----------

def _describe_send(args: dict) -> str:
    """The read-back: the exact text, where it goes and what it answers."""
    to = f" replying to {args['sender']}" if args.get("sender") else ""
    tags = [str(t) for t in args.get("tags") or []]
    tagging = f", tagging {', '.join('everyone' if t.lower() == 'all' else t for t in tags)}" if tags else ""
    return f"send \"{args.get('text', '')}\" to {community.spoken_name(str(args.get('group', '')))}{to}{tagging}"


def _send(args: dict) -> str:
    """Send the text; record it in SENT. Raises when the group isn't inside or WhatsApp didn't send it."""
    # 1. what may be sent (the extension checks again); lines are kept (the extension types Shift+Enter)
    text = tidy(args.get("text", ""))
    if not text:
        raise ValueError("there's nothing to send")
    if len(text) > MAX_TEXT:
        raise ValueError(f"that's longer than {MAX_TEXT} characters")
    group = str(args.get("group", ""))
    settings = community.load()
    if community.send_rule(settings, group) == "never":
        raise community.Outside(f"{community.label(settings, group)} is switched off")
    if args.get("auto") and (why := auto_refusal(args)):  # checked again just before it runs
        raise PermissionError(f"not sent by itself: {why}")
    # 2. send through the extension and check its postcondition
    later_id = str(args.get("later_id") or "")
    if later_id:  # a scheduled send: its loop must not call it missed while it is running
        if whatsapp_later.get(later_id) is None:  # I2: cancelled while its question was open: a late yes sends nothing
            raise PermissionError("that scheduled message was cancelled")
        whatsapp_later.set_state(later_id, "sending")
    try:
        reply = deliver(group, text, str(args.get("reply_to") or ""), tags=_tags(args))
    except Exception as error:
        if later_id:
            # kept, so the words aren't lost: send it now or cancel. M3: a timeout or a broken channel after Send
            # may have gone out, so the entry says so; a refusal before Send (not connected, not allowed) did not
            whatsapp_later.mark_missed(later_id, maybe_sent=not isinstance(error, (Unavailable, community.Outside,
                                                                                    ValueError, PermissionError)))
        raise
    if later_id:  # a scheduled entry is used up exactly when it is sent, whichever path sent it
        whatsapp_later.remove(later_id)
    # "described" is what the gate remembers as the newest change that can't be undone: "undo that" compares it.
    # A send that may have gone out is listed too (as "unconfirmed"), so you can see it in "Sent today".
    # the text as shown (with its @mentions), so a later delete or edit finds the message by its words
    SENT.append({"at": time.time(), "group": group, "text": reply["text"], "message_id": reply["id"],
                 "reply_to": str(args.get("reply_to") or ""), "status": reply["status"], "deleted": False,
                 "described": _describe_send(args), "auto": bool(args.get("auto"))})
    tags = _tags(args)
    tagged = [t for t in tags if t not in reply["plain_tags"]]
    logger.info("whatsapp %s: sent %d characters (%s%s)%s%s", community.label(settings, group), len(text),
                reply["status"], "" if reply["checked"] else ", text unchecked",
                f": {reply['detail']}" if reply["detail"] else "",
                f"; {len(tagged)} mention(s) picked from WhatsApp's list" if tags else "")
    said = said_after(reply, community.spoken_name(group))
    if "all" in reply["plain_tags"]:  # F144: say it, never pass plain words off as a real @all
        said += " This group has no @all for you, so \"@all\" went as plain words (it notifies no one)."
    return said


def _tags(args: dict) -> list[str]:
    """The people to @mention (F142), at most 10, never empty strings; [] for none."""
    return [str(t).strip().lstrip("@") for t in (args.get("tags") or []) if str(t).strip().lstrip("@")][:10]


# ---------- auto mode: the limits (whatsapp.md §8, the owner's answers §15 #4) ----------

_LINK_OR_CONTACT = re.compile(r"https?://|www\.|\S+@\S+\.\w+|\+?\d[\d\s-]{7,}\d")
# WhatsApp's "[18:15, 16/11/2026]": 24 h or 12 h clock; day first, as on this phone's settings. Month first only
# when day first can't be read (a day above 12). Dots and dashes as separators too.
TIME_FORMATS = ("%H:%M, %d/%m/%Y", "%I:%M %p, %d/%m/%Y", "%H:%M, %d.%m.%Y", "%I:%M %p, %d.%m.%Y",
                "%H:%M, %d-%m-%Y", "%H:%M, %Y-%m-%d", "%H:%M, %m/%d/%Y", "%I:%M %p, %m/%d/%Y")


def message_age_hours(when: str) -> float | None:
    """Hours since a message's WhatsApp time ("18:15, 16/11/2026"), or None if it can't be read (never guessed)."""
    # Chrome writes a narrow no-break space before "pm"; WhatsApp may add brackets
    plain = " ".join(when.replace("\u202f", " ").replace("\xa0", " ").strip(" []").split())
    for form in TIME_FORMATS:
        try:
            age = (datetime.now() - datetime.strptime(plain, form)).total_seconds() / 3600
        except ValueError:
            continue
        return age if age > -1 else None  # far in the future: read the wrong way round, so not trusted
    return None


# F450 (the owner, 12-17): a message older than this gets no reply of any kind (no draft, no offer, no automatic
# reply, not even "needs you"): the chat has moved on, and an answer to it would be out of place. It still goes into
# the group's summary. The automatic-reply limit (max_age_hours, at most 48) is stricter still.
REPLY_WINDOW_HOURS = 48


def in_reply_window(item: dict) -> bool:
    """May this sorted item still be answered or offered: is its message at most REPLY_WINDOW_HOURS old? A time that
    can't be read counts as recent here (never dropped by a guess); automatic replies refuse it on their own."""
    age = message_age_hours(str(item.get("time") or ""))
    return age is None or age <= REPLY_WINDOW_HOURS


def topic_words(settings: dict) -> list[str]:
    """One word per always-ask topic to look for: "money", "mark", "exam", "complaint", "personal", "urgent"
    ("anything urgent" -> "urgent"; a plural loses its s, so "marks" also catches "mark")."""
    found = []
    for topic in settings["limits"]["always_ask_topics"]:
        parts = topic.lower().split()
        word = parts[-1] if parts and parts[0] == "anything" else (parts[0] if parts else "")
        found.append(word[:-1] if len(word) > 4 and word.endswith("s") else word)
    return [w for w in found if w]


def auto_done(seconds: float = 3600, group: str = "") -> int:
    """How many replies and reactions went out by themselves in the last `seconds` (R15: one shared budget), in one
    group when `group` is given (only told to the sorter, D324; no longer a limit, D333)."""
    since = time.time() - seconds
    return sum(1 for s in [*SENT, *whatsapp_chat.REACTED, *EARLIER]
               if s.get("auto") and s["at"] > since and (not group or s.get("group") == group))


def ten_minute_limit(per_hour: int) -> int:
    """D333: at most this many sends by themselves in any ten minutes: a sixth of the hourly limit, rounded up (120 an
    hour = 20 in ten minutes), so a burst never spends the whole hour at once (a pattern WhatsApp flags)."""
    return max(1, -(-int(per_hour) // TEN_MIN_PARTS))


def auto_refusal(args: dict) -> str:
    """Why this send may NOT go out without a question ("" = every limit is met). args carry the reply and
    what it answers: group, text, sender, message_time, message_text, confidence, owner_last (when the owner last
    typed in that chat themself), join (a join-in, F469: held to JOIN_CONFIDENCE instead of AUTO_CONFIDENCE)."""
    settings = community.load()
    limits, group = settings["limits"], str(args.get("group", ""))
    text = " ".join(str(args.get("text", "")).split())
    now = time.localtime()
    try:
        if community.send_rule(settings, group) != "auto":  # not auto mode, or the announcements group
            return "that group isn't in auto mode"
    except community.Outside as error:
        return str(error)
    if community.in_quiet_hours(settings, now.tm_hour, now.tm_min):
        return "it's quiet hours"
    if not text or len(text) > limits["max_chars"]:
        return f"replies by themselves are at most {limits['max_chars']} characters"
    age = message_age_hours(str(args.get("message_time", "")))
    if age is None or age > limits["max_age_hours"]:
        return f"only messages from the last {limits['max_age_hours']} hours get replies by themselves"
    # D324 (the owner 12-18: "the AI decides, not code rules"): paused, the sorter's own choice of can_answer is the
    # decision; remove later if it stays this way
    # if float(args.get("confidence") or 0) < (JOIN_CONFIDENCE if args.get("join") else AUTO_CONFIDENCE):
    #     return "I wasn't sure enough about it"
    # F385 (12-12 00:03: a reply went out two minutes after the owner wrote in that joke thread): while the owner is
    # talking in the chat, the conversation is theirs
    talked = message_age_hours(str(args.get("owner_last", ""))) if args.get("owner_last") else None
    if talked is not None and talked * 60 < OWNER_HERE_MIN:
        return "you're talking in that chat right now"
    sender = str(args.get("sender", "")).lower()
    # D314: a rule for this person ("ask", "draft" or "skip") means nothing is sent by itself to them
    if community.person_rule(settings, sender):
        return "you set a rule for that person, so you decide"
    # D324: paused. A plain word in the chat ("exam", "money") held back replies about something else; the sorter is
    # told the always-ask topics and sorts those messages as needs_you itself. Remove later if it stays this way
    # said = f"{args.get('message_text', '')} {text}".lower()
    # if any(word in said for word in topic_words(settings)):
    #     return "it's about a topic you always want to be asked about"
    facts = paths.folder("config") / "whatsapp-facts.md"
    known = facts.read_text(encoding="utf-8") if facts.exists() else ""
    if any(found not in known for found in _LINK_OR_CONTACT.findall(text)):
        return "it has a link, number or email that isn't in your facts"
    # R15: sends and reactions by themselves share ONE hourly budget
    if auto_done() >= limits["per_hour"]:
        return f"at most {limits['per_hour']} replies by themselves per hour"
    if auto_done(600) >= (ten := ten_minute_limit(limits["per_hour"])):  # D333: the hour's ten-minute share
        return f"at most {ten} replies by themselves in ten minutes"
    return ""


def _send_risk(args: dict) -> str:
    """`change` (no question) only for an auto send that meets every limit, or for a scheduled send that is exactly
    what the owner said yes to when they scheduled it: id, group, words, the message answered and the time (D313).
    Anything else always asks."""
    if args.get("later_id"):
        return "change" if whatsapp_later.approved(str(args["later_id"]), str(args.get("group", "")),
                                                   tidy(args.get("text", "")), str(args.get("reply_to") or "")) \
            else "floor"
    return "change" if args.get("auto") and not auto_refusal(args) else "floor"


register(Spec(
    kind="whatsapp.send", title="Send a WhatsApp message", risk="floor",
    run=_send, describe=_describe_send, risk_of=_send_risk,
    args={"group": "the confirmed group's exact name", "text": "what to send",
          "reply_to": "optional: the id of the message answered",
          "sender": "optional: who wrote it (for the question)",
          "tags": "optional: names to @mention first, or \"all\" (F142)",
          "auto": "optional: sent by auto mode (then message_time, message_text, confidence are checked)",
          "later_id": "optional: a scheduled send's id (no question only when it matches what was approved)"},
    example={"group": "Example group", "text": "Hello"},  # not a confirmed group: refused before anything leaves
))


# ---------- whatsapp.delete_own ----------

def undo_window_s() -> float:
    """How long after a send it may still be deleted, in seconds (the owner's setting)."""
    return community.load()["limits"]["undo_minutes"] * 60


def last_send(group: str = "") -> dict | None:
    """The newest send (in this group, if given) that wasn't deleted, or None. One that may not have gone out has
    no id and is never deleted."""
    return next((s for s in reversed(SENT) if not s["deleted"] and s["message_id"]
                 and (not group or s["group"] == group)), None)


def deletable(group: str = "") -> tuple[dict | None, str]:
    """(the send to delete, "") or (None, why not in words): Jarvis's own last send (in that group), within the
    owner's time. Used to ask the question AND again after the yes."""
    sent = last_send(group)
    where = f" in {community.spoken_name(group)}" if group else ""
    if sent is None:
        return None, f"I haven't sent a message{where} today that I could delete"
    minutes = community.load()["limits"]["undo_minutes"]
    if time.time() - sent["at"] > undo_window_s():
        return None, (f"my last message{where} was sent more than {minutes} minute{'s' if minutes != 1 else ''} ago; "
                      "you can delete it in WhatsApp yourself")
    return sent, ""


def _describe_delete(args: dict) -> str:
    """The question: which message, where."""
    group = community.spoken_name(str(args.get("group", "")))
    return f"delete your message \"{args.get('text', '')}\" in {group} for everyone"


def own_message_too_old(when: str) -> str:
    """Why a message of the owner's (by its WhatsApp time) may not be deleted by Jarvis, or "" when it may."""
    minutes = community.load()["limits"]["undo_minutes"]
    age = message_age_hours(when)
    if age is None:
        return "I can't read when that message was sent, so I won't delete it"
    if age * 60 > minutes + 1:  # WhatsApp shows whole minutes: one minute of slack
        return (f"that message is more than {minutes} minute{'s' if minutes != 1 else ''} old; "
                "you can delete it in WhatsApp yourself")
    return ""


def _delete(args: dict) -> str:
    """Delete one of the owner's messages for everyone (checked again after the yes):
    - own=True: the owner's newest message found in the chat (typed by them or sent by Jarvis), by its id, words
      and WhatsApp time (D107: "delete the last message I sent");
    - otherwise Jarvis's own last send (in args' group, if given); with a message id it must be exactly that send
      (the live bug, 2026-11-16: a delete asked without an id was refused with a wrong reason).
    The extension deletes only a message that is yours AND says the words read back."""
    if args.get("own"):
        group, message_id = str(args.get("group", "")), str(args.get("message", ""))
        if why := own_message_too_old(str(args.get("message_time", ""))):
            raise PermissionError(why)
        community.check_target(community.load(), group)  # a confirmed group, not switched off
        _ask("delete_own", {"group": group, "message": message_id, "text": str(args.get("text", ""))}, SEND_TIMEOUT_S)
        for sent in SENT:
            if sent["message_id"] == message_id:
                sent["deleted"] = True
        logger.info("whatsapp %s: deleted your last message", community.label(community.load(), group))
        return "Deleted it for everyone."
    sent, why = deletable(str(args.get("group") or ""))
    if sent is None:
        raise PermissionError(why)
    if args.get("message") and args["message"] != sent["message_id"]:
        raise PermissionError("that isn't the last message I sent there, and I only delete my last one")
    _ask("delete_own", {"group": sent["group"], "message": sent["message_id"], "text": sent["text"]}, SEND_TIMEOUT_S)
    sent["deleted"] = True
    logger.info("whatsapp %s: deleted the last send", community.label(community.load(), sent["group"]))
    return "Deleted it for everyone."


register(Spec(
    kind="whatsapp.delete_own", title="Delete my last WhatsApp message", risk="floor",
    run=_delete, describe=_describe_delete,
    args={"group": "optional: the group it was sent to", "message": "optional: its id (else Jarvis's last send)",
          "text": "its text (for the question; the extension checks it)",
          "own": "optional: true = the owner's newest message found in the chat (then message_time is checked)",
          "message_time": "optional: its WhatsApp time"},
    example={"group": "Example group", "message": "true_example", "text": "Hello"},  # not the last send: refused
))


# ---------- whatsapp.edit (F141) ----------

EDIT_MINUTES = 15  # WhatsApp's own limit: after about 15 minutes it no longer offers Edit


def edit_too_old(when: str) -> str:
    """Why one of the owner's messages (by its WhatsApp time) can't be edited any more, or "" when it can."""
    age = message_age_hours(when)
    if age is None:
        return "I can't read when that message was sent, so I won't edit it"
    if age * 60 > EDIT_MINUTES:
        return (f"that message is more than {EDIT_MINUTES} minutes old, and WhatsApp no longer lets it be edited. "
                "I can delete it for everyone and send the corrected one, if you want")
    return ""


def _describe_edit(args: dict) -> str:
    """The read-back: the old words, the new words, where."""
    group = community.spoken_name(str(args.get("group", "")))
    return f"change your message in {group} from \"{args.get('text', '')}\" to \"{args.get('new', '')}\""


def _edit_to(args: dict, old: str, new: str) -> None:
    """Have the extension change the message's words from `old` to `new`; SENT follows the change."""
    _ask("edit_own", {"group": str(args["group"]), "message": str(args.get("message", "")), "text": old, "new": new},
         SEND_TIMEOUT_S)
    for sent in SENT:
        if sent["message_id"] == args.get("message"):
            sent["text"] = new


def _edit(args: dict) -> str:
    """Edit one of the owner's own messages in place, with WhatsApp's own Edit (checked again after the yes):
    the message must be theirs AND say the words read back; only within WhatsApp's edit time."""
    new = tidy(args.get("new", ""))
    if not new:
        raise ValueError("there's nothing to change it to")
    if len(new) > MAX_TEXT:
        raise ValueError(f"that's longer than {MAX_TEXT} characters")
    if why := edit_too_old(str(args.get("message_time", ""))):
        raise PermissionError(why)
    community.check_target(community.load(), str(args.get("group", "")))  # a confirmed group, not switched off
    _edit_to(args, str(args.get("text", "")), new)
    logger.info("whatsapp %s: edited your last message", community.label(community.load(), str(args["group"])))
    return "Edited it."


register(Spec(
    kind="whatsapp.edit", title="Edit my last WhatsApp message", risk="floor",
    run=_edit, describe=_describe_edit,
    # undo = edit it back to the old words (only while WhatsApp still allows edits)
    snapshot=lambda a: str(a.get("text", "")),
    undo=lambda a, old: _edit_to(a, tidy(a.get("new", "")), old),
    args={"group": "the confirmed group's exact name", "message": "its id", "text": "its words now (checked)",
          "new": "the words it should say", "message_time": "its WhatsApp time (edits only within 15 minutes)"},
    example={"group": "Example group", "message": "true_example", "text": "Hello", "new": "Hi",
             "message_time": ""},  # not a confirmed group and no time: refused before anything leaves
))


# ---------- opening and closing a group (the owner's "open X group", "close this chat", D116) ----------

def _open(args: dict) -> str:
    """Open one community group in WhatsApp (exact confirmed name; the extension checks it again)."""
    group = str(args.get("group", ""))
    community.check_target(community.load(), group)  # a confirmed group, not switched off
    _ask("open_group", {"group": group}, 20)
    return f"Opened {community.spoken_name(group)}."


def _close(args: dict) -> str:
    """Close the chat that is open in WhatsApp; the extension does it only for a community group."""
    reply = _ask("close_chat", {}, 10)
    if not reply.get("closed"):
        return "No chat is open in WhatsApp."
    return f"Closed {community.spoken_name(str(reply.get('group', '')))}."


register(Spec(
    kind="whatsapp.open", title="Open a WhatsApp group", risk="change",
    run=_open, describe=lambda a: f"open {community.spoken_name(str(a.get('group', '')))} in WhatsApp",
    args={"group": "the confirmed group's exact name"},
    example={"group": "Example group"},  # not a confirmed group: refused before anything is opened
))

register(Spec(
    kind="whatsapp.close", title="Close the open WhatsApp chat", risk="change",
    run=_close, describe=lambda a: "close the open WhatsApp chat",
    args={}, example={},
))


# ---------- what was sent today ----------

def sent_today() -> list[dict]:
    """Today's sends, oldest first (older ones are forgotten: chat text isn't kept past the day)."""
    today = time.strftime("%Y-%m-%d")
    SENT[:] = [s for s in SENT if time.strftime("%Y-%m-%d", time.localtime(s["at"])) == today]
    return list(SENT)


# ---------- the owner's test chat (usertest only: never a check, a reply, auto mode or a brain) ----------

def test_send(text: str) -> str:
    """Send a test message to the owner's own test chat (after their yes to the gate's question)."""
    settings = community.load()
    reply = deliver(settings["test_chat"], tidy(text), test=True)
    if reply["id"]:
        TEST.update(at=time.time(), message_id=reply["id"], text=tidy(text))
    logger.info("whatsapp test chat: sent %d characters (%s%s)%s", len(tidy(text)), reply["status"],
                "" if reply["checked"] else ", text unchecked", f": {reply['detail']}" if reply["detail"] else "")
    return said_after(reply, "your test chat")


def test_edit(new: str) -> str:
    """Edit the last test send in place (after the owner's yes), within WhatsApp's 15 minutes (F141)."""
    if not TEST or time.time() - TEST["at"] > EDIT_MINUTES * 60:
        raise TimeoutError(f"no test send in the last {EDIT_MINUTES} minutes")
    _ask("edit_own", {"group": community.load()["test_chat"], "message": TEST["message_id"], "text": TEST["text"],
                      "new": tidy(new)}, SEND_TIMEOUT_S, True)
    TEST["text"] = tidy(new)
    return "Edited it."


def test_delete() -> str:
    """Delete the last test send for everyone (after the owner's yes), within the same 2 minutes as "undo that"."""
    if not TEST or time.time() - TEST["at"] > undo_window_s():
        raise TimeoutError("no test send within your delete time")
    _ask("delete_own", {"group": community.load()["test_chat"], "message": TEST["message_id"], "text": TEST["text"]},
         SEND_TIMEOUT_S, True)
    TEST.clear()
    return "Deleted it for everyone."
