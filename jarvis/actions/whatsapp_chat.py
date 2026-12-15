"""WhatsApp actions on a message that is not a send (v1.46 part 7, D313): reacting with an emoji.

    whatsapp.react   react to one message in a confirmed group with an emoji from a short list (REACTIONS), or, by
                     undo, take that reaction back. `floor` like whatsapp.send (the gate's question is the read-back
                     "React with 👍 to Asha's message in Events Team?"), and `change` (no question) only for a
                     reaction made by auto mode that meets every limit of an auto send except the length of the
                     words (a reaction has none): quiet hours, the group's mode, the message's age, confidence,
                     the owner talking in that chat, the always-ask topics and people, and the per-hour count.

Importing this module registers the action (actions/whatsapp.py imports it). It uses whatsapp.py's helpers only at
call time, because that module imports this one. The extension finds the message by its id; the same id a reply
uses (`reply_to`) identifies it here (`message`). What was reacted to today is kept in memory only (`REACTED`).
"""

import time

from jarvis.actions.registry import Spec, register
from jarvis.core import log
from jarvis.whatsapp import community

logger = log.get("whatsapp")
REACTIONS = ("👍", "✅", "❤️", "😂", "🙏", "🎉")  # the only emoji Jarvis reacts with
# words a person may say for one of them ("react with a thumbs up")
EMOJI_WORDS = {"thumbs up": "👍", "like": "👍", "ok": "👍", "tick": "✅", "check": "✅", "done": "✅",
               "heart": "❤️", "love": "❤️", "laugh": "😂", "haha": "😂", "thanks": "🙏", "pray": "🙏",
               "folded hands": "🙏", "party": "🎉", "celebrate": "🎉", "congrats": "🎉"}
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
    an auto send, with the emoji as the words (so the length rule never refuses), and its own count per hour."""
    from jarvis.actions import whatsapp as wa_actions  # here, not at the top: that module imports this one

    if why := wa_actions.auto_refusal({**args, "text": react_emoji(args.get("emoji")) or "?"}):
        return why
    per_hour = community.load()["limits"]["per_hour"]
    if sum(1 for r in REACTED if r["auto"] and r["at"] > time.time() - 3600) >= per_hour:
        return f"at most {per_hour} reactions by themselves per hour"
    return ""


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
