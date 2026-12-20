"""What the owner's spoken answers mean to the WhatsApp reply loop (split out of services/whatsapp_reply.py).

    said = words("Let's skip.")          # -> "skip": lowercase, no polite words around it
    skip_like("let me skip")             # -> True (a short answer with "skip" in it)
    reply_words("reply that we start at 5")   # -> "we start at 5"

Exact word lists (SKIP, END, SEND_ALL, ONE_BY_ONE) and patterns found anywhere in a longer answer
(NO_REMINDERS, WHATS_NEXT, YES_REMIND, F21/F31; WHICH, F266), and the chat in focus: what "that group" means (F2).
services/whatsapp_reply.py imports these back, so whatsapp_reply.SKIP, set_focus etc. still work.
"""

import re
import time

from jarvis.brain import orchestrator
from jarvis.whatsapp.community import spoken_name

FOCUS_S = 600  # F2: the chat you worked on is "that group" for 10 minutes
FOCUS: dict = {}  # {"group", "at"}: the chat last read, opened, sent to or deleted in (see set_focus)

SKIP = {"skip", "skip it", "skip this", "skip this one", "next", "next one", "pass"}
# how "skip" was misheard (the old local engine on 11-17; the cloud's "no escape" on 11-21). Now used only after a
# leading "no" ("no escape" = "no, skip"): alone, "escape" can be a real reply (owner's choice)
LOCAL_SKIP = {"escape", "es que", "esquipa", "it's good", "its good", "it's it's", "its its"}
END = {"later", "leave it", "leave it for later", "stop", "cancel", "that's all", "thats all", "enough", "done",
       "leave the rest", "not now"}
SEND_ALL = {"send all", "send them all", "send all of them", "send all replies", "yes send all", "send everything"}
ONE_BY_ONE = {"one by one", "one at a time", "go through them", "one by one please"}
# F55 (11-21 10:51): "send all one by one" matched neither list and went to Claude. Matched anywhere in the answer;
# when both are said, one by one wins (each reply is read back before it goes: the safe reading)
ONE_BY_ONE_ANY = re.compile(r"\b(one by one|one at a time|each one|go through them)\b")
SEND_ALL_ANY = re.compile(r"\b(send (them )?(all|both)|send (all |both )?of them|send everything|all of them)\b")
# F445: after an offer that said the drafts ("… Send it, or later?"): "send it", "yes, send", "go ahead" send them
# (words() has already dropped a trailing "it" or "please" and a leading "okay")
SEND_IT = re.compile(r"^((yes|yeah|yep|sure|haan),? )?(send( that| the reply| the replies| them)?|go ahead)$")
START = re.compile(r"^(let'?s )?(reply to them|go through them|reply to those|answer them|start replying)$")
# F487 (12-19 21:48): "yeah just go ahead and do reply" to "I have 1 reply ready … Send it, or later?" matched none of
# the exact answers and went to Claude, which checked WhatsApp again: the reply was never sent. A short answer with a
# yes or a send word in it, and no word that holds back or asks, agrees (checked on the words as said, before
# words() drops a leading "no")
AGREE = re.compile(r"\b(yes|yeah|yep|yup|sure|ok|okay|haan|han|go ahead|do it|send|bhej\w*|reply|kar do|kardo)\b")
HOLD_BACK = re.compile(r"\b(no|not|don'?t|never|later|wait|skip|stop|cancel|nahi|nhi|mat|which|what|read|tell|show|"
                       r"hear|one by one|each|first|change|edit|instead|(send|reply)( it| that)? to)\b")
# F266 (12-01 17:07): "tell me which reply you have ready" went to Claude, which didn't know the draft. Asking
# which reply, or to hear it, means "one by one": the first draft is read out, then asked
WHICH = re.compile(r"\b(which|what'?s|what (is|are)|read|tell me|let me hear|show me)\b.*\b(repl(y|ies)|drafts?)\b")
# "reply that …", "send a message saying …", "tell them …": the words before the reply itself
LEAD = re.compile(r"^(please )?((reply|respond|answer)( back)?( to (him|her|them|it|that))?( with| saying| that)?"
                  r"|(send|write)( a| the)? (message|reply)( saying| that)?|(tell|say to) (him|her|them)( that)?"
                  r"|say( that)?)\s+", re.I)
# words that are clearly a request for Jarvis, not a reply: a command verb first AND something Jarvis works on
# ("open press relations group and give me the summary", "close whatsapp right now": both were read back as
# replies, live 2026-11-17). "reply that …" / "say …" never match, so any reply can still be said that way.
COMMAND = re.compile(r"^(open|close|read|summari[sz]e|check|go to|switch|show|give me|what did i miss|quit|exit)\b"
                     r".*\b(whatsapp|group|chat|messages?|summary|workspace|window|app|tab)\b")
# F21 / F31 (11-20 20:37, 23:00): longer mixed answers to the offer or a reminder went to Claude, and the item still
# waiting was never said. These are matched anywhere in the answer, not as exact words
NO_REMINDERS = re.compile(r"\b(skip|no|don'?t|without|forget|drop)\b.*\b(deadlines?|reminders?|remind)")
WHATS_NEXT = re.compile(r"\b(what'?s next|what is next|next (one|item|message|thing)|go on|carry on|continue|"
                        r"tell me (the )?(next|rest|deadlines?|items?|them)|go through them)\b")
# F245: after "Shall I write a reply?" for a message that needs you: a plain yes or "write it" means Jarvis writes it
# ("write" alone too: words() drops an "it" at the end)
WRITE_IT = re.compile(r"^((yes|yeah|yep|sure|okay|ok|haan|please)( please)?|(yes |sure |okay |ok )?(please )?(you )?"
                      r"(write|draft|frame)( it| one| that| a reply| something)?( for me)?( please)?)$")
YES_REMIND = re.compile(r"\b(remind me|set (a |the )?reminders?|(yes|yeah|sure|okay|ok)\b.*\b(remind|deadline))")


FILLER = re.compile(r"^((let'?s|lets|please|okay|ok|just|then|so|no|nah)[,.]?\s+)+|(\s+(it|please|then|for now))+$")


def skip_like(said: str) -> bool:
    """Does this mean "skip"? F22 (11-20 20:37): "The skip" was asked about ("Did you say: The skip?").
    A short answer with "skip" in it counts. (The local engine's own mishearings were dropped with it, D176.)"""
    return said in SKIP or (len(said.split()) <= 3 and re.search(r"\bskip", said) is not None)


def agrees(text: str) -> bool:
    """F487: is this a plain go-ahead ("yeah just go ahead and do reply", "haan bhej do")? At most 8 words, a yes or a
    send word, and nothing that holds back, asks which, or wants a change."""
    said = " ".join(text.lower().strip(" .!?,").split())
    return len(said.split()) <= 8 and bool(AGREE.search(said)) and not HOLD_BACK.search(said)


def words(text: str) -> str:
    """What was said, tidied for matching: lowercase, no punctuation at the ends, and a polite "let's", "please",
    "okay" or "just" around it taken off ("Let's skip" was taken as a reply, live 2026-11-17)."""
    said = " ".join(text.lower().strip(" .!?,").split())
    return FILLER.sub("", said).strip() or said


def reply_words(text: str) -> str:
    """The reply itself: "reply that we start at 5" -> "we start at 5". Spoken "new paragraph" and "new line"
    become line breaks (a long reply is sent in paragraphs)."""
    said = LEAD.sub("", text.strip(), count=1).strip() or text.strip()
    said = re.sub(r"[ ,.]*\bnew paragraph\b[ ,.]*", "\n\n", said, flags=re.I)
    return re.sub(r"[ ,.]*\bnew line\b[ ,.]*", "\n", said, flags=re.I).strip()


# ---------- the chat in focus (F2) ----------

def set_focus(group: str) -> None:
    """The owner is working on this chat now (read, opened, sent to, deleted in): "that group", "there" and "reply
    to it" mean it for FOCUS_S, and Claude is told so in its snapshot. F2 (11-17 17:49): deleting the last message
    in a group took 4 turns because the group had to be named again. "" forgets it (the chat was closed)."""
    if not group:
        FOCUS.clear()
        orchestrator.focus("whatsapp", "")
        return
    FOCUS.update(group=group, at=time.time())
    orchestrator.focus("whatsapp", f"WhatsApp chat in focus: {spoken_name(group)} (use it when the user says "
                                   "that group, there or it without a name)", FOCUS_S)


def focus_group() -> str:
    """The chat in focus, or "" when there is none or it ran out."""
    return FOCUS.get("group", "") if time.time() - FOCUS.get("at", 0) < FOCUS_S else ""
