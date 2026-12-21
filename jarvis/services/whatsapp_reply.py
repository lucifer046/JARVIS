"""Replying in WhatsApp by voice (v1.19 parts 5–6, whatsapp.md §7 step 5 and §8): the reply loop, ready drafts,
and sending in your own words.

    extra = whatsapp_reply.offer(groups)          # after a digest: " Shall we go through them?" (or drafts ready)
    if await whatsapp_reply.handle(conv, text, origin, unsure):   # conversation.respond(), before anything else
        return                                    # the loop took these words

The loop goes through two kinds of items, drafts first:
  draft    a `can_answer` message in a group in `draft` (or `auto`, when a limit stopped the auto send) mode,
           with a reply the sorter wrote from your facts. Offered as "I have 3 replies ready. Send all, one by
           one, or later?" ("send all" = ONE step for all: D103 #6; F445: up to SAID_DRAFTS are said in the offer,
           and at "free" "send all" is one line that "stop" cancels, never a second yes or no, D174)
  needs    a `needs_you` message. When the sorter suggested a reply (D114): "Sir, should I send this reply: '…'?
           Or if you have something to reply, please speak it." (yes sends it; your own words replace it).
           Without a suggestion: "Shall I write a reply? Say yes, tell me what to send, or skip." (F245): a yes
           or "write it" has Jarvis write it from the chat; any other words are the reply
Stages: offer -> (batch, or sending at "free") -> reply -> confirm -> next item. In every stage: "skip" (next
item), "later" / "stop" / "cancel" (ends the loop), "no" (another try); new words while asked replace the reply.
A clear request for Jarvis ("open X group", "close WhatsApp") is not a reply: the loop steps aside, and "reply to
them" resumes it.

Your own words outside the loop ("reply that we start at 5", "send a message to X saying …", "delete the last
message I sent") reach Claude and are handled in services/whatsapp_direct.py; "write it for me" requests and
the tidy-up are in services/whatsapp_compose.py.
Every send is a `whatsapp.send` action through the ONE gate (actions/whatsapp.py), always asked here. Only the
owner drives it: a voice that isn't yours (hands-free "guest") is never taken as a reply. The loop forgets
itself after IDLE_S without an answer; its items are kept STALE_S for "reply to them".
What the owner's answers mean (word lists and patterns) is in services/whatsapp_words.py, imported as `phrases`.
The loop's state and the offer's words (and what follows "send all") are in services/whatsapp_offer.py.
"""

import re
import time

from jarvis.actions import system  # noqa: F401  (registers timer.set: reminders for deadlines, part 7)
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.hands import timers
from jarvis.services import (
    whatsapp_auto,
    whatsapp_compose,
    whatsapp_learn,
    whatsapp_offer,
    whatsapp_sort,
    whatsapp_waiting,
)
from jarvis.services import whatsapp_words as phrases  # what the owner's answers mean
from jarvis.whatsapp import community
from jarvis.whatsapp.community import spoken_name

reply_words = phrases.reply_words  # used by whatsapp_direct as whatsapp_reply.reply_words
SKIP = phrases.SKIP
IDLE_S = 300  # no answer for 5 minutes: the loop ends (the gate's question expires then too)
ASIDE_S = 180  # F22: after the loop stepped aside, a "skip" or "what's next" within 3 minutes still goes to it
# sorted messages as loop items, and the deadlines offered as reminders (whatsapp_sort)
loop_item, reminder_items, REMIND_BEFORE_S = whatsapp_sort.loop_item, whatsapp_sort.reminder_items, \
    whatsapp_sort.REMIND_BEFORE_S
# F2: "that group" = the chat in focus (lives in whatsapp_words: what the owner's words point at)
FOCUS, set_focus, focus_group = phrases.FOCUS, phrases.set_focus, phrases.focus_group
# F269: the offer's own words, as speech hints while it is fresh ("which reply you have ready" was heard "which reply
# to you already", 12-01 17:07). Only Jarvis's words: what the chats say is never kept in "said lately"
TERMS = ("reply", "replies", "ready", "draft", "one by one", "send all", "send it", "send both")
AFTER_FINISH_S = 60
# the loop's state and the helpers the phone's list shares with it live in whatsapp_offer (this file's size limit)
STATE, FINISHED, STALE_S = whatsapp_offer.STATE, whatsapp_offer.FINISHED, whatsapp_offer.STALE_S
end, _first_open, action, withdraw_sends = whatsapp_offer.end, whatsapp_offer.first_open, whatsapp_offer.action, \
    whatsapp_offer.withdraw_sends
# the Waiting list (v1.46 part 13, D314): the phone's and the web page's view of the ready drafts
waiting_drafts, send_one, skip_one = whatsapp_waiting.waiting_drafts, whatsapp_waiting.send_one, \
    whatsapp_waiting.skip_one

# ---------- helpers ----------

def current() -> dict:
    """The item being answered."""
    return STATE["items"][STATE["index"]]


def active() -> bool:
    """Is the loop waiting for the owner right now (not ended, not idle too long)? A held offer (F56: made while
    Jarvis couldn't speak, so the owner never heard it) is not waiting: it must not take a "yes" meant elsewhere."""
    if STATE.get("stage") in (None, "idle", "held"):
        return False
    if time.time() - STATE["at"] > IDLE_S:
        STATE["stage"] = "idle"  # its items stay for "reply to them" until they are stale
        return False
    return True


# ---------- starting ----------

def offer(groups: list[dict]) -> str:
    """After a digest: keep the ready drafts (draft and auto groups) and the needs-you items (mentions first),
    and offer them. Returns the sentence to add to the digest ("" when there is nothing to answer)."""
    settings = community.load()
    modes = {g["name"]: g["mode"] for g in settings["groups"]}
    done = whatsapp_auto.answered()  # F382: a message a reply already went to is never offered again
    groups = [{**g, "items": [i for i in g["items"] if i["message_id"] not in done]} for g in groups]
    drafts = [loop_item(g["name"], i, "draft", g.get("context")) for g in groups for i in g["items"]
              if i["category"] == "can_answer" and i.get("draft") and not i.get("sent")
              and modes.get(g["name"]) in ("draft", "auto")]
    # D131: "needs info" (a question Jarvis could answer with one fact it doesn't have) is asked like "needs you"
    needs = [loop_item(g["name"], i, "info" if i["category"] == "needs_info" else "needs", g.get("context"))
             for g in groups for i in g["items"] if i["category"] in ("needs_you", "needs_info")]
    needs.sort(key=lambda item: not item["mentions_you"])
    reminders = reminder_items(groups)
    end()
    if not drafts and not needs and not reminders:
        return ""
    STATE.update(stage="offer", items=drafts + needs + reminders, index=0, token="", at=time.time(), asked_at=0.0,
                 made=time.time(), sent=0, skipped=0, reminded=0, proposal="", asked_text="")
    return " " + whatsapp_offer.offer_text()


def plain_offer() -> str:
    """The offer as it was said, without the chats' words (F269's "said lately" keeps only Jarvis's words)."""
    return whatsapp_offer.offer_text(plain=True) if STATE.get("items") else ""


def waiting() -> str:
    """F266: what the loop holds, for Claude's note about the check ('' when nothing waits; whatsapp_sort)."""
    return whatsapp_sort.loop_waiting(STATE.get("items", [])[STATE.get("index", 0):])


def open_items(group: str) -> list[dict]:
    """F381: what the loop still has to ask about in one group (not yet reached), as the sorter is shown it."""
    if time.time() - STATE.get("made", 0) > STALE_S:
        return []
    return [whatsapp_auto.entry(item) for item in STATE.get("items", [])[_first_open():]
            if item["group"] == group and item["kind"] in ("draft", "needs", "info")]


def settle(group: str, ids: set[str]) -> None:
    """F381: drop the loop's items about messages a later check found answered. The one being asked right now
    stays (the owner is in the middle of it), and so does a "send all" question already put; with nothing left, the
    loop ends."""
    if not STATE.get("items") or STATE.get("stage") == "batch":
        return
    start = _first_open()
    ahead = [i for i in STATE["items"][start:] if not (i["group"] == group and i["message_id"] in ids)]
    STATE["items"] = STATE["items"][:start] + ahead
    if not STATE["items"][STATE["index"]:]:
        end()


def hold() -> None:
    """F56: the offer was made while Jarvis couldn't speak (a call, standby): keep its items, but don't wait for an
    answer until it has been said (unhold) or the owner asks for it ("send all", "reply to them")."""
    if STATE.get("stage") == "offer":
        STATE["stage"] = "held"


def unhold() -> None:
    """F56: the held offer has now been said: the loop waits for the owner's answer."""
    if STATE.get("stage") == "held":
        STATE.update(stage="offer", at=time.time())


def owns(token: str) -> bool:
    """Is this gate question the reply loop's own read-back (the loop then says what happens next)?"""
    return bool(token) and token == STATE.get("token")


# ---------- the owner's words ----------

async def handle(conv, text: str, origin: str, unsure: bool = False) -> bool:
    """Words while the loop is waiting (or "reply to them"). True when the loop took them."""
    if origin == "guest":  # only the owner's own voice answers in their name
        return False
    said = phrases.words(text)
    if phrases.skip_like(said):
        said = "skip"
    control = orchestrator.decide(text)
    is_control = control.tier == "control"
    if is_control and control.action == "whatsapp_off":  # the kill switch is a control word: let it through
        end()
        return False
    held_words = said in phrases.SEND_ALL or said in phrases.ONE_BY_ONE or phrases.ONE_BY_ONE_ANY.search(said) \
        or phrases.SEND_ALL_ANY.search(said) or phrases.START.match(said) or phrases.WHICH.search(said)
    if STATE.get("stage") == "held" and held_words and time.time() - STATE["made"] < STALE_S:
        # F56 (11-21 10:51): a check held during a call; the owner asks for its replies: say what it found first
        away = whatsapp_auto.away_text()
        if away:
            await conv.speak(away)
        unhold()
    stage = STATE.get("stage") if active() else None
    if stage == "sending":  # F445: new words stopped "send all"'s countdown (a new turn cancels it): they answer the
        stage = STATE["stage"] = "offer"  # offer again
    if stage is None and said in phrases.SKIP and time.time() - FINISHED["at"] < AFTER_FINISH_S \
            and FINISHED["at"] > STATE.get("aside_at", 0):  # (a loop that only stepped aside isn't finished)
        await conv.speak("That was the last one.")  # live 2026-11-17: it was taken as "skip to the next track"
        return True
    if stage is None:
        fresh = STATE.get("items") and time.time() - STATE["made"] < STALE_S and STATE["index"] < len(STATE["items"])
        if fresh and (phrases.START.match(said) or phrases.WHICH.search(said)):  # F266: "which reply is ready?"
            await _next(conv, origin)
            return True
        loop_words = said in phrases.SKIP or phrases.NO_REMINDERS.search(said) or phrases.WHATS_NEXT.search(said) \
            or phrases.YES_REMIND.search(said)
        if not (fresh and loop_words and time.time() - STATE.get("aside_at", 0) < ASIDE_S and STATE.get("was")):
            return False
        stage = STATE["stage"] = STATE["was"]  # F22: the loop had stepped aside; these words are for it
    STATE["at"] = time.time()
    if phrases.NO_REMINDERS.search(said) and stage in ("offer", "remind"):  # F21: drop the reminders, go on
        await _drop_reminders(conv, origin)
        return True
    if stage == "remind" and phrases.YES_REMIND.search(said):
        return await _remind_answer(conv, origin, "yes")
    if stage in ("reply", "confirm", "remind") and phrases.WHATS_NEXT.search(said):
        said = "skip"  # "what's next" while an item is open = go on to the next one
    if stage == "offer":
        return await _offer_answer(conv, said, origin, control.action if is_control else "", text)
    if stage == "batch":
        return await _batch_answer(conv, origin, control.action if is_control else "")
    if said in phrases.SKIP or said in phrases.END or (is_control and control.action in ("cancel", "panic")):
        await _drop_question(conv)
        if said in phrases.SKIP:
            STATE["skipped"] += 1
            STATE["index"] += 1
            await _next(conv, origin)
        else:
            await _finish(conv)
        return True
    if stage in ("reply", "confirm") and phrases.COMMAND.match(said):  # a request for Jarvis: the loop steps aside
        await _drop_question(conv)
        _step_aside()  # "reply to them" picks it up again at the same message
        return False
    if stage == "confirm":
        return await _confirm(conv, text, origin, unsure, control.action if is_control else "")
    if stage == "remind":
        return await _remind_answer(conv, origin, control.action if is_control else "")
    if stage == "remember":
        return await _remember_answer(conv, origin, control.action if is_control else "")
    return await _dictated(conv, text, origin)  # stage "reply": Claude decides what these words mean (D335)


async def _offer_answer(conv, said: str, origin: str, control: str, text: str = "") -> bool:
    """The answer to the offer: send all (drafts), one by one / yes / "which reply?", no / later; anything else
    steps aside. text: the words as said (F487: a natural go-ahead is understood from them)."""
    # F55: one by one wins over "all"; F266: "which reply is ready?" is answered by reading it, as one by one
    one_by_one = said in phrases.ONE_BY_ONE or bool(phrases.ONE_BY_ONE_ANY.search(said) or phrases.WHICH.search(said)
                                                    or phrases.START.match(said))
    agreed = phrases.agrees(text or said)  # F487: "yeah just go ahead and do reply"
    # F445: the drafts were said in the offer ("… Send it, or later?"), so a plain yes or "send it" sends them
    send_said = whatsapp_offer.quoted() and (control == "yes" or bool(phrases.SEND_IT.match(said)) or agreed) \
        and not phrases.YES_REMIND.search(said)
    if not one_by_one and (said in phrases.SEND_ALL or phrases.SEND_ALL_ANY.search(said) or send_said) \
            and whatsapp_offer.left("draft"):
        await _send_all(conv, origin)
    elif one_by_one or control == "yes" or agreed or said == "skip" or phrases.WHATS_NEXT.search(said) \
            or phrases.YES_REMIND.search(said):  # F21/F31: "yes tell me the deadline", "what's next"; F487: a go-ahead
        # to drafts that weren't said goes through them one by one (each is read before it goes)
        await _next(conv, origin)
    elif said in phrases.END or control in ("no", "cancel"):
        STATE["stage"] = "idle"
        await conv.speak("Okay. Say reply to them when you want to.")
    else:  # something else entirely: the loop steps aside (Claude may still send it with op send)
        _step_aside()
        return False
    return True


def _step_aside() -> None:
    """The words were for Jarvis, not the loop: go idle, but remember where it was, so a "skip" or "what's next"
    soon after still reaches the loop (F22) and "reply to them" resumes it."""
    STATE.update(was=STATE.get("stage"), stage="idle", aside_at=time.time())


async def _drop_reminders(conv, origin: str) -> None:
    """F21: "no, just skip the deadlines": the reminder items ahead are dropped and the loop goes on with the rest
    (the item that still needed the owner was never said in the live try)."""
    ahead = STATE["items"][STATE["index"]:]
    kept = [item for item in ahead if item["kind"] != "remind"]
    STATE["skipped"] += len(ahead) - len(kept)
    STATE["items"] = STATE["items"][:STATE["index"]] + kept
    if not kept:
        STATE["stage"] = "idle"
        FINISHED["at"] = time.time()
        await conv.speak("Okay, no reminders. That's everything.")
        return
    await conv.speak("Okay, no reminders.")
    await _next(conv, origin)


async def _send_all(conv, origin: str) -> None:
    """All ready drafts as ONE step through the gate's policy (F445: at "free" "send all" was asked again as a yes
    or no). "free": one line (the drafts too, if the offer didn't say them), "stop" cancels; else one question."""
    drafts = whatsapp_offer.ahead("draft")  # not one in flight or already answered from a screen
    actions = [action(item, item["draft"], origin) for item in drafts]
    listed = "; ".join(f"to {spoken_name(item['group'])}: \"{item['draft']}\"" for item in drafts)
    sending = ("Sending it" if len(drafts) == 1 else "Sending both") if whatsapp_offer.quoted() else \
        f"Sending {len(drafts)} replies: {listed}"
    await withdraw_sends(conv)
    STATE.update(stage="sending", token="", asked_at=time.time())  # a countdown may run now (see handle)
    outcomes = await conv.gate.submit_all(actions, f"Send all {len(drafts)}? {listed}?", "WhatsApp: send all drafts",
                                          sending)
    if STATE.get("stage") != "sending":  # the loop was ended meanwhile (Super+A, "stop everything")
        return
    if outcomes and outcomes[0].status == "asked":
        await conv.report(outcomes[0])
        STATE.update(stage="batch", token=outcomes[0].token, asked_at=time.time())
        return
    for outcome in outcomes:  # said as a yes's outcomes are (conversation.answer); none after a "stop"
        await conv.report(outcome)
    await whatsapp_offer.batch_done(conv, _finish, any(o.status == "done" for o in outcomes), outcomes)


async def _batch_answer(conv, origin: str, control: str) -> bool:
    """yes / no go to the gate (after_answer goes on from there); anything else withdraws it and ends the loop."""
    if control in ("yes", "no"):
        await conv.answer(control == "yes", origin, STATE["token"])
        return True
    await _drop_question(conv)
    await _finish(conv)
    return True


def answering(token: str) -> None:
    """conversation.answer() is about to answer this question: if it is the loop's read-back, note it, so a second
    yes arriving while the first is still sending (a button, then the voice: live 2026-11-17) is not taken as
    words for a closed question."""
    if token and token == STATE.get("token"):
        STATE["answering"] = token


async def _confirm(conv, text: str, origin: str, unsure: bool, control: str) -> bool:
    """Words after the read-back: yes / no go to the gate (after_answer goes on from there); anything else is a
    corrected reply."""
    if STATE.get("answering") == STATE["token"] and control in ("yes", "no"):
        return True  # already being answered (a button was quicker): the loop goes on by itself in a moment
    if STATE["token"] not in conv.gate.pending:  # it expired (an answer on a screen goes through after_answer)
        STATE["stage"] = "reply"
        if control in ("yes", "no"):
            await conv.speak("That question has closed. What should I send? Or say skip.")
            return True
        return await _dictated(conv, text, origin)
    if control == "yes" and unsure:
        await conv.speak("Did you say yes? Say it again to send it, or say no.")
        return True
    if control in ("yes", "no"):
        await conv.answer(control == "yes", origin, STATE["token"])
        return True
    raw = " ".join(re.findall(r"[a-z']+", text.lower()))  # phrases.words() drops a leading "no"
    first, _, rest = raw.partition(" ")
    if first in ("no", "nope", "nah") and (rest in phrases.SKIP or rest in phrases.LOCAL_SKIP or rest in phrases.END):
        # live 11-21 11:27: "no, skip" heard as "no escape" became the reply "no escape". A no plus a skip (or a
        # stop) word is never a reply: the read-back is declined and the loop goes on (or ends)
        await _drop_question(conv)
        if rest in phrases.END:
            await _finish(conv)
        else:
            STATE["skipped"] += 1
            STATE["index"] += 1
            await _next(conv, origin)
        return True
    await _drop_question(conv)
    return await _dictated(conv, text, origin)  # new words: a change, a new reply, a "don't send", or another request


async def after_answer(conv, token: str, yes: bool, outcomes: list, origin: str) -> None:
    """Every yes/no to a question goes through conversation.answer(), by voice or a screen's button; when it
    was the loop's read-back, the loop goes on from here (so a button moves it on too)."""
    if not token or STATE.get("token") != token or STATE.get("stage") not in ("confirm", "batch"):
        return
    STATE.update(token="", answering="", at=time.time())
    done = sum(1 for o in outcomes if o.status == "done")
    if STATE["stage"] == "batch":
        await whatsapp_offer.batch_done(conv, _finish, yes, outcomes)
        return
    if yes and done:
        if current()["kind"] == "remind":  # a reminder the gate asked about (safety level "ask")
            STATE["reminded"] += 1
            STATE["index"] += 1
            await _next(conv, origin)
        else:
            await _sent(conv, origin)
        return
    STATE["stage"] = "reply"
    await conv.speak("What should I send instead? Or say skip.")


async def _dictated(conv, text: str, origin: str) -> bool:
    """The owner's words for the current item (D335): Claude decides what they mean, with the message, the chat and
    what Jarvis proposed in view, and writes the message to send: their reply, their content rewritten properly, one
    written for them, or the proposed one changed. "Don't send that" withdraws it; anything about something else goes
    on to Claude's full turn (False: the loop steps aside). Fixed word lists used to decide this (F520)."""
    item = current()
    proposed = STATE.get("asked_text") or ""
    try:
        meant = await whatsapp_compose.understand(item, reply_words(text), proposed)
        do, written = meant["do"], meant["text"]
        if do == "write":  # a reply from the chat alone: compose() writes it, with its rules for humour (D108)
            written = await whatsapp_compose.compose(item, meant["style"], meant["wish"], item["context"],
                                                     item["group"], meant["language"])
    except LookupError as error:
        STATE["stage"] = "reply"
        await conv.speak(f"{error}. Say it again, or say skip.")
        return True
    if do == "other":  # a request for Jarvis, not an answer to this message
        _step_aside()
        return False
    if do == "skip":
        STATE["skipped"] += 1
        STATE["index"] += 1
        await _next(conv, origin)
    elif do == "end":
        await _finish(conv)
    elif do == "cancel":
        STATE.update(stage="reply", asked_text="")
        await conv.speak("Okay, I won't send that. Tell me what to send, or say skip.")
    else:
        STATE["proposal"] = STATE.get("proposal") or written  # if the owner changes it, the change is learned (part 7)
        await _ask(conv, item, written, origin)
    return True


async def _ask(conv, item: dict, text: str, origin: str, line: str = "") -> None:
    """Submit the send; the gate reads it back ("Send '…' to …? Say yes or no."), or `line` is said instead
    for the same open question (Jarvis's own suggestion, D114)."""
    await withdraw_sends(conv)
    STATE["asked_text"] = text
    whatsapp_offer.read_out(item["group"], text)  # D335: Claude knows what was read out, whoever wrote it
    outcome = await conv.gate.submit(action(item, text, origin))
    if line and outcome.status == "asked":
        await conv.speak(line)
    else:
        await conv.report(outcome)
    if outcome.status == "asked":
        STATE.update(stage="confirm", token=outcome.token, asked_at=time.time())
    elif outcome.status == "done":  # D129: at safety level free the send was said first and went out: go on
        await _sent(conv, origin)
    else:
        STATE["stage"] = "reply"


async def _sent(conv, origin: str) -> None:
    """The current item's reply went out: count it, learn from a changed draft, and go on. D131: after answering a
    "needs info" question, offer to keep the fact, so the next such question is answered by itself."""
    STATE["sent"] += 1
    _learn(current())
    if current()["kind"] == "info" and STATE.get("asked_text"):
        STATE["stage"] = "remember"
        await conv.speak("Shall I remember that for next time? Say yes or no.")
        return
    STATE["index"] += 1
    await _next(conv, origin)


async def _remember_answer(conv, origin: str, control: str) -> bool:
    """D131: yes = add "question: answer" to the facts file (what Jarvis may answer from); anything else goes on."""
    if control == "yes":
        whatsapp_sort.remember_fact(current()["question"] or current()["reason"], STATE["asked_text"])
        await conv.speak("I'll remember that.")
    STATE["index"] += 1
    await _next(conv, origin)
    return True


async def _drop_question(conv) -> None:
    """Withdraw the open read-back quietly (skip, stop, a new reply)."""
    if STATE.get("token") in conv.gate.pending:
        await conv.gate.answer(STATE["token"], False, "cli")
    STATE["token"] = ""


async def _next(conv, origin: str) -> None:
    """Say the next item (a draft is read back at once), or finish when there are none left."""
    items = STATE["items"]  # a draft sent from a screen meanwhile (or being sent) is not offered
    while STATE["index"] < len(items) and items[STATE["index"]]["kind"] == "draft" \
            and whatsapp_offer.gone(items[STATE["index"]]):
        STATE["index"] += 1
    if STATE["index"] >= len(STATE["items"]):
        await _finish(conv)
        return
    STATE.update(stage="reply", at=time.time(), proposal="", asked_text="")  # a new item: nothing proposed yet
    item = current()
    left = len(STATE["items"]) - STATE["index"]
    first = "" if STATE["index"] else f"{left} to go. "
    if item["kind"] == "remind":
        STATE["stage"] = "remind"
        when, remind = timers.describe_due(item["due"]), timers.describe_due(item["remind_at"])
        await conv.speak(f"{first}{spoken_name(item['group'])}, {item['sender'] or 'someone'}: {item['what']}, "
                         f"{when}. Shall I remind you {remind}? Say yes, or skip.")
        return
    if item["kind"] == "info":  # D131: Jarvis lacks one fact: ask the owner, then send their answer
        await conv.speak(f"{first}{spoken_name(item['group'])}, {item['sender'] or 'someone'} asks: "
                         f"{item['question'] or item['reason']} I don't know that. What should I tell them? "
                         "Or say skip.")
        return
    said = f"{first}{spoken_name(item['group'])}, {item['sender'] or 'Someone'}: " \
           f"{item['question'] or item['reason'] or 'a message for you'}"
    if item["kind"] == "draft":
        STATE["proposal"] = item["draft"]  # if the owner changes it, the change is learned (part 7)
        await conv.speak(said)
        await _ask(conv, item, item["draft"], origin)  # "Send '<draft>' …? Say yes or no." (your words replace it)
    elif item.get("draft"):  # needs you, but Jarvis has a suggestion: one yes sends it (D114, owner's words)
        STATE["proposal"] = item["draft"]
        await conv.speak(said)
        await _ask(conv, item, item["draft"], origin, f"Sir, should I send this reply: \"{item['draft']}\"? "
                                                     "Or if you have something to reply, please speak it.")
    else:  # F245 (11-30): a request like "write the PR text" was only reported; Jarvis offers to write it
        await conv.speak(f"{said} Shall I write a reply? Say yes, tell me what to send, or skip.")


async def _remind_answer(conv, origin: str, control: str) -> bool:
    """yes sets the reminder (timer.set through the gate; at safety level "ask" the gate asks once more); no goes
    on; anything else repeats the question."""
    item = current()
    if control == "yes":
        outcome = await conv.gate.submit(Action("timer.set", {"due": item["remind_at"],
                                                              "text": f"WhatsApp: {item['what']}"}, origin))
        await conv.report(outcome)  # "I'll remind you at 4:30 pm: WhatsApp: submit the budget."
        if outcome.status == "asked":
            STATE.update(stage="confirm", token=outcome.token, asked_at=time.time())
            return True
        if outcome.status == "done":
            STATE["reminded"] += 1
        STATE["index"] += 1
        await _next(conv, origin)
    elif control == "no":
        STATE["skipped"] += 1
        STATE["index"] += 1
        await _next(conv, origin)
    else:
        await conv.speak("Say yes to set the reminder, or skip.")
    return True


def _learn(item: dict) -> None:
    """Part 7 (D103 #8): when the owner sent other words than Jarvis proposed (a draft or a written reply), keep
    the pair as an example of their style (whatsapp_learn, on this computer only)."""
    proposed, sent = STATE.get("proposal", ""), STATE.get("asked_text", "")
    if proposed and sent and whatsapp_compose.letters(proposed) != whatsapp_compose.letters(sent):
        whatsapp_learn.record(item["group"], item.get("text") or item["question"] or item["reason"], proposed, sent)


async def _finish(conv) -> None:
    """End the loop and say how it went."""
    left = len(STATE["items"]) - STATE["index"]
    parts = [f"Sent {STATE['sent']}." if STATE["sent"] else "Nothing sent."]
    if STATE.get("reminded"):
        parts.append(f"Set {whatsapp_offer.plural(STATE['reminded'], 'reminder', 'reminders')}.")
    if STATE["skipped"]:
        parts.append(f"Skipped {STATE['skipped']}.")
    if left:
        parts.append(f"{left} left for later.")
    STATE["stage"] = "idle"
    FINISHED["at"] = time.time()
    await conv.speak(" ".join(parts))
