"""WhatsApp actions on a message or a chat that are not a send (v1.46 parts 7 and 10, D313): reacting with an emoji,
and housekeeping on a chat row.

    whatsapp.react   react to one message in a confirmed group with an emoji from a short list (REACTIONS), or, by
                     undo, take that reaction back. `floor` like whatsapp.send (the gate's question is the read-back
                     "React with 👍 to Asha's message in Events Team?"), and `change` (no question) only for a
                     reaction made by auto mode that meets every limit of an auto send except the length of the
                     words (a reaction has none): quiet hours, the group's mode, the message's age, confidence,
                     the owner talking in that chat, the always-ask topics and people, and the per-hour count.

    whatsapp.mute / pin / archive / mark_read   (part 10) `{group, on, hours?}`: mute (8 hours, a week or always), pin,
                     archive or mark read a confirmed group (on=False: unmute, unpin, unarchive, mark unread). `change`
                     for all four: they rearrange only the owner's own list, but the extension opens the group first to
                     check it is a group, which marks its messages read (others can see that), so they follow the
                     safety level like any other `change` action. Each has an undo (the opposite). A community group
                     may be archived in any mode (checks look in Archived for it, D315: it is then noted as archived); a
                     group in no community that is in read, draft or auto mode is not (checks don't look there, so they
                     would stop silently): "Switch Study Circle off first: I don't check archived groups outside a
                     community".
                     The boundary is the confirmed list, any mode (a switched-off group is how one is archived and
                     brought back), checked here and by the channel and the extension.

Importing this module registers the actions (actions/whatsapp.py imports it). It uses whatsapp.py's helpers only at
call time, because that module imports this one. The extension finds the message by its id; the same id a reply
uses (`reply_to`) identifies it here (`message`). What was reacted to today is kept in memory only (`REACTED`).
"""

import asyncio
import time

from jarvis.actions.registry import Spec, register
from jarvis.core import log
from jarvis.whatsapp import community

logger = log.get("whatsapp")
# the only emoji Jarvis reacts with. F490 (12-20): only ones WhatsApp's quick picker shows; ✅ and 🎉 are not in
# it, so every reaction with them failed
REACTIONS = ("👍", "❤️", "😂", "🙏")
# words a person may say for one of them ("react with a thumbs up")
EMOJI_WORDS = {"thumbs up": "👍", "like": "👍", "ok": "👍", "heart": "❤️", "love": "❤️", "laugh": "😂",
               "haha": "😂", "thanks": "🙏", "pray": "🙏", "folded hands": "🙏"}
REACT_TIMEOUT_S = 40  # open the group, find the message, open the picker, choose, wait for the reaction to show
REACTED: list[dict] = []  # [{at, group, message, emoji, auto}] today's reactions, newest last (memory only)


def react_emoji(value) -> str:
    """The emoji of REACTIONS that `value` is (with or without its variation selector), or "" when it is none of
    them. Anything else, whoever wrote it (the sorter's answer, a tool call), is not a reaction."""
    plain = str(value or "").replace("\ufe0f", "").strip()
    return next((emoji for emoji in REACTIONS if plain == emoji.replace("\ufe0f", "")), "")


def emoji_named(spoken) -> str:
    """For a person's words ("react with a thumbs up", "👍"): the emoji of REACTIONS, or "" when it names none."""
    return react_emoji(spoken) or EMOJI_WORDS.get(" ".join(str(spoken or "").lower().split()), "")


def auto_refusal(args: dict) -> str:
    """Why a reaction by auto mode may NOT go out without a question ("" = every limit is met). It is the limits of
    an auto send, with the emoji as the words (so the length rule never refuses). The hourly count is shared with
    auto sends (R15): reactions and sends together never pass `per_hour` an hour."""
    from jarvis.actions import whatsapp as wa_actions  # here, not at the top: that module imports this one

    return wa_actions.auto_refusal({**args, "text": react_emoji(args.get("emoji")) or "?"})


def react_risk(args: dict) -> str:
    """`change` only for an auto reaction that meets every limit (checked again just before it runs); else `floor`."""
    return "change" if args.get("auto") and not auto_refusal(args) else "floor"


def _describe(args: dict) -> str:
    """The read-back: the emoji, whose message, where."""
    whose = f"{args['sender']}'s message" if args.get("sender") else "a message"
    return f"react with {args.get('emoji', '')} to {whose} in {community.spoken_name(str(args.get('group', '')))}"


def _check(args: dict) -> None:
    """Before the question and again before running: a listed emoji, a message, a confirmed group not switched off."""
    if not react_emoji(args.get("emoji")):
        raise ValueError(f"that emoji isn't one I react with ({', '.join(REACTIONS)})")
    if not args.get("message"):
        raise ValueError("I need the message to react to")
    community.check_target(community.load(), str(args.get("group", "")))


def _react(args: dict) -> str:
    """React to the message (the extension opens the group, finds the message, and checks the reaction shows)."""
    from jarvis.actions import whatsapp as wa_actions

    _check(args)
    if args.get("auto") and (why := auto_refusal(args)):  # checked again just before it runs
        raise PermissionError(f"not reacted by itself: {why}")
    emoji, group = react_emoji(args["emoji"]), str(args["group"])
    reply = wa_actions._ask("react", {"group": group, "message": str(args["message"]), "emoji": emoji},
                            REACT_TIMEOUT_S) or {}
    if reply.get("already"):  # WhatsApp would take it away if it were chosen again, so the extension didn't
        raise ValueError(f"you already reacted with {emoji} there")
    REACTED.append({"at": time.time(), "group": group, "message": str(args["message"]), "emoji": emoji,
                    "auto": bool(args.get("auto"))})
    logger.info("whatsapp %s: reacted to a message", community.label(community.load(), group))
    return f"Reacted with {emoji}."


def _unreact(args: dict, _saved) -> None:
    """Undo: take the reaction back (the extension removes exactly that emoji, and only if it is there)."""
    from jarvis.actions import whatsapp as wa_actions

    emoji, group = react_emoji(args["emoji"]), str(args["group"])
    wa_actions._ask("react", {"group": group, "message": str(args["message"]), "emoji": emoji, "remove": True},
                    REACT_TIMEOUT_S)
    REACTED[:] = [r for r in REACTED if not (r["group"] == group and r["message"] == str(args["message"]))]


register(Spec(
    kind="whatsapp.react", title="React to a WhatsApp message", risk="floor",
    run=_react, describe=_describe, check=_check, risk_of=react_risk,
    snapshot=lambda a: "reacted", undo=_unreact,
    args={"group": "the confirmed group's exact name", "message": "the id of the message (as a reply's reply_to)",
          "emoji": f"one of {' '.join(REACTIONS)}", "sender": "optional: who wrote it (for the question)",
          "auto": "optional: made by auto mode (then message_time, message_text, confidence are checked)"},
    example={"group": "Example group", "message": "true_example", "emoji": "👍"},  # not a confirmed group: refused
))


# ---------- housekeeping: mute, pin, archive, mark read (part 10) ----------

CHAT_TIMEOUT_S = 45  # open the chat, close it, find the row, open its menu, pick, wait for the row to show it
MUTE_HOURS = (8, 168, 0)  # what WhatsApp offers: 8 hours, 1 week, always (0)
# kind -> (what `on` does, what `on=False` does): the extension's `do` words
HOUSEKEEPING = {"mute": ("mute", "unmute"), "pin": ("pin", "unpin"), "archive": ("archive", "unarchive"),
                "mark_read": ("read", "unread")}
DONE_WORDS = {"mute": "muted", "unmute": "unmuted", "pin": "pinned", "unpin": "unpinned", "archive": "archived",
              "unarchive": "unarchived", "read": "marked read", "unread": "marked unread"}


def _do_of(kind: str, args: dict) -> str:
    """The extension's word for this action: `on` (the default) or its opposite."""
    on_word, off_word = HOUSEKEEPING[kind]
    return on_word if args.get("on", True) not in (False, "false", 0) else off_word


def _hours_of(args: dict) -> int:
    """How long a mute lasts: 8 hours unless said; only 8 hours, 1 week (168) or always (0) exist in WhatsApp."""
    hours = args.get("hours")
    hours = 8 if hours is None or hours == "" else hours
    if hours not in MUTE_HOURS:
        raise ValueError("WhatsApp mutes for 8 hours, 1 week or always")
    return int(hours)


def _may_archive(group: str) -> None:
    """Raises unless archiving is safe for the checks (D315): a community group is looked for in Archived, so it may be
    archived in any mode; a group in no community is not, so archiving one that is read, drafted or answered would stop
    its checks without a word: it has to be switched off first."""
    found = community.find_group(community.load(), group)
    if found["community"] or found["mode"] == "off":
        return
    raise ValueError(f"Switch {community.spoken_name(group)} off first: I don't check archived groups outside a "
                     "community")


def _check_chat(kind: str, args: dict) -> None:
    """Before running (and before any question): a confirmed group (any mode), a valid mute length, and the archive
    rule."""
    community.find_group(community.load(), str(args.get("group", "")))
    word = _do_of(kind, args)
    if word == "mute":
        _hours_of(args)
    if word == "archive":
        _may_archive(str(args["group"]))


def _describe_chat(kind: str, args: dict) -> str:
    """The action in words: "mute Events Team for 8 hours", "unpin Events Team"."""
    word, name = _do_of(kind, args), community.spoken_name(str(args.get("group", "")))
    if word == "mute":
        # never raises here: the check says what is wrong
        hours = args.get("hours") if args.get("hours") not in (None, "") else 8
        return f"mute {name} for {'always' if hours == 0 else '1 week' if hours == 168 else f'{hours} hours'}"
    return {"read": "mark {} as read", "unread": "mark {} as unread"}.get(word, word + " {}").format(name)


def _run_chat(kind: str, args: dict) -> str:
    """Have the extension do it through the chat row's menu (it checks the row shows the change)."""
    from jarvis.actions import whatsapp as wa_actions  # here, not at the top: that module imports this one

    _check_chat(kind, args)
    word, group = _do_of(kind, args), str(args["group"])
    request = {"group": group, "do": word, **({"hours": _hours_of(args)} if word == "mute" else {})}
    reply = wa_actions._ask("chat", request, CHAT_TIMEOUT_S) or {}
    if word in ("archive", "unarchive"):
        _note_archived(group, word == "archive")
    logger.info("whatsapp %s: %s", community.label(community.load(), group), DONE_WORDS[word])
    said = f"{community.spoken_name(group)} {DONE_WORDS[word]}."
    # the row wasn't drawn in WhatsApp's list, so the change could not be seen: said, never a confident "done"
    return said if reply.get("confirmed", True) else said[:-1] + ", but I couldn't confirm it on WhatsApp's list."


def _note_archived(group: str, archived: bool) -> None:
    """D315: remember that this community group is now in Archived (or not), and tell the extension, so a later send
    puts it back there. A group in no community is never remembered as archived."""
    from jarvis.actions import whatsapp as wa_actions

    if not community.set_archived({group: archived}):
        return
    channel, loop = wa_actions._LINK.get("channel"), wa_actions._LINK.get("loop")
    if channel is not None and loop is not None:
        asyncio.run_coroutine_threadsafe(channel.send_allowed(), loop)


def _undo_chat(kind: str, args: dict, _saved) -> None:
    """Undo: the opposite (unmute, unpin, unarchive, mark unread). Archiving again as an undo of an unarchive keeps the
    archive rule: a group that is checked now is not archived."""
    from jarvis.actions import whatsapp as wa_actions

    opposite = {**args, "on": _do_of(kind, args) != HOUSEKEEPING[kind][0]}
    word = _do_of(kind, opposite)
    if word == "archive":
        _may_archive(str(args["group"]))
    request = {"group": str(args["group"]), "do": word}
    if word == "mute":  # undoing an unmute: muted again for the usual 8 hours (the earlier length isn't known)
        request["hours"] = 8
    wa_actions._ask("chat", request, CHAT_TIMEOUT_S)
    if word in ("archive", "unarchive"):
        _note_archived(str(args["group"]), word == "archive")


def _register_chat(kind: str, title: str) -> None:
    """One housekeeping spec: `change`, undone by its opposite."""
    register(Spec(
        kind=f"whatsapp.{kind}", title=title, risk="change",
        run=lambda a: _run_chat(kind, a), describe=lambda a: _describe_chat(kind, a),
        check=lambda a: _check_chat(kind, a), snapshot=lambda a: "done", undo=lambda a, s: _undo_chat(kind, a, s),
        args={"group": "the confirmed group's exact name",
              "on": "false = the opposite (unmute, unpin, unarchive, mark unread); default true",
              **({"hours": "8, 168 (a week) or 0 (always); default 8"} if kind == "mute" else {})},
        example={"group": "Example group", "on": True},  # not a confirmed group: refused
    ))


for _kind, _title in (("mute", "Mute a WhatsApp group"), ("pin", "Pin a WhatsApp group"),
                      ("archive", "Archive a WhatsApp group"), ("mark_read", "Mark a WhatsApp group read")):
    _register_chat(_kind, _title)
