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
"""

import re
import time

from jarvis.actions import system  # noqa: F401  (registers timer.set: reminders for deadlines, part 7)
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.hands import timers
from jarvis.services import whatsapp_auto, whatsapp_compose, whatsapp_learn, whatsapp_sort
from jarvis.services import whatsapp_words as phrases  # what the owner's answers mean
from jarvis.whatsapp import community
from jarvis.whatsapp.community import spoken_name

reply_words = phrases.reply_words  # used by whatsapp_direct as whatsapp_reply.reply_words
SKIP = phrases.SKIP
IDLE_S = 300  # no answer for 5 minutes: the loop ends (the gate's question expires then too)
STALE_S = 1800  # "reply to them" works on the last check's items for 30 minutes
ASIDE_S = 180  # F22: after the loop stepped aside, a "skip" or "what's next" within 3 minutes still goes to it
# sorted messages as loop items, and the deadlines offered as reminders (whatsapp_sort)
loop_item, reminder_items, REMIND_BEFORE_S = whatsapp_sort.loop_item, whatsapp_sort.reminder_items, \
    whatsapp_sort.REMIND_BEFORE_S
# F2: "that group" = the chat in focus (lives in whatsapp_words: what the owner's words point at)
FOCUS, set_focus, focus_group = phrases.FOCUS, phrases.set_focus, phrases.focus_group
# F269: the offer's own words, as speech hints while it is fresh ("which reply you have ready" was heard "which reply
# to you already", 12-01 17:07). Only Jarvis's words: what the chats say is never kept in "said lately"
TERMS = ("reply", "replies", "ready", "draft", "one by one", "send all", "send it", "send both")
SAID_DRAFTS = 2  # F445: up to this many ready replies are said in the offer (more would be too long to listen to)
FINISHED: dict = {"at": 0.0}  # when the loop last ended: a "skip" just after it isn't "skip this song"
AFTER_FINISH_S = 60
STATE: dict = {}  # {"stage": offer|batch|sending|reply|confirm|idle, "items", "index", "token", "at", "asked_at",
#   "made", "sent", "skipped"}

# ---------- helpers ----------

def current() -> dict:
    """The item being answered."""
    return STATE["items"][STATE["index"]]


def end() -> None:
    """Forget the loop (stop, panic, a new check)."""
    STATE.clear()


def active() -> bool:
    """Is the loop waiting for the owner right now (not ended, not idle too long)? A held offer (F56: made while
    Jarvis couldn't speak, so the owner never heard it) is not waiting: it must not take a "yes" meant elsewhere."""
    if STATE.get("stage") in (None, "idle", "held"):
        return False
    if time.time() - STATE["at"] > IDLE_S:
        STATE["stage"] = "idle"  # its items stay for "reply to them" until they are stale
        return False
    return True


def _left(kind: str) -> int:
    """How many items of this kind are still ahead."""
    return sum(1 for item in STATE["items"][STATE["index"]:] if item["kind"] == kind)


def _plural(count: int, one: str, many: str) -> str:
    """'1 reply' / '3 replies'."""
    return f"{count} {one if count == 1 else many}"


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
    return " " + _offer_text()


def _offer_text(after_batch: bool = False, plain: bool = False) -> str:
    """'I have 1 reply ready. For Asha in Events Team, who asked: "When?" I'd say: "At 5." Send it, or later?',
    'I have 3 replies ready. And 1 message needs you. Send all, one by one, or later?', or '1 deadline I can remind
    you about. Shall we go through them?'. What needs you is repeated only next to drafts or after "send all" (the
    digest said it). plain=True leaves out the chats' words (for "said lately": Jarvis's words only)."""
    drafts, needs, remind = _left("draft"), _left("needs") + _left("info"), _left("remind")
    more = []
    if needs and (drafts or after_batch):
        more.append(f"{_plural(needs, 'message needs', 'messages need')} you.")
    if remind:
        more.append(f"{_plural(remind, 'deadline', 'deadlines')} I can remind you about.")
    if drafts:
        also = "".join(f" And {part}" for part in more)
        ahead = [item for item in STATE["items"][STATE["index"]:] if item["kind"] == "draft"]
        said = "" if plain or not _quoted() else "".join(f" {whatsapp_sort.said_draft(item)}" for item in ahead)
        ask = {1: "Send it, or later?", 2: "Send both, one by one, or later?"}.get(drafts) if _quoted() else None
        return f"I have {_plural(drafts, 'reply', 'replies')} ready.{said}{also} " \
               f"{ask or 'Send all, one by one, or later?'}"
    return " ".join([*more, "Shall we go through them?"])


def _quoted() -> bool:
    """F445: are the drafts few enough to be said in the offer itself (so a "yes" there means send them)?"""
    return 0 < _left("draft") <= SAID_DRAFTS


def plain_offer() -> str:
    """The offer as it was said, without the chats' words (F269's "said lately" keeps only Jarvis's words)."""
    return _offer_text(plain=True) if STATE.get("items") else ""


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


def _first_open() -> int:
    """The first item nobody is being asked about: the current one once the loop has asked it, else the current."""
    return STATE.get("index", 0) + (1 if STATE.get("stage") in ("reply", "confirm") else 0)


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
        return await _offer_answer(conv, said, origin, control.action if is_control else "")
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
    await _dictated(conv, text, origin)  # stage "reply": these words are the reply
    return True


async def _offer_answer(conv, said: str, origin: str, control: str) -> bool:
    """The answer to the offer: send all (drafts), one by one / yes / "which reply?", no / later; anything else
    steps aside."""
    # F55: one by one wins over "all"; F266: "which reply is ready?" is answered by reading it, as one by one
    one_by_one = said in phrases.ONE_BY_ONE or bool(phrases.ONE_BY_ONE_ANY.search(said) or phrases.WHICH.search(said))
    # F445: the drafts were said in the offer ("… Send it, or later?"), so a plain yes or "send it" sends them
    send_said = _quoted() and (control == "yes" or bool(phrases.SEND_IT.match(said))) \
        and not phrases.YES_REMIND.search(said)
    if not one_by_one and (said in phrases.SEND_ALL or phrases.SEND_ALL_ANY.search(said) or send_said) \
            and _left("draft"):
        await _send_all(conv, origin)
    elif one_by_one or control == "yes" or said == "skip" or phrases.WHATS_NEXT.search(said) \
            or phrases.YES_REMIND.search(said):  # F21/F31: "yes tell me the deadline", "what's next"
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
    drafts = [item for item in STATE["items"][STATE["index"]:] if item["kind"] == "draft"]
    actions = [action(item, item["draft"], origin) for item in drafts]
    listed = "; ".join(f"to {spoken_name(item['group'])}: \"{item['draft']}\"" for item in drafts)
    sending = ("Sending it" if len(drafts) == 1 else "Sending both") if _quoted() else \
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
    await _batch_done(conv, any(o.status == "done" for o in outcomes), outcomes)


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
        else:
            await _dictated(conv, text, origin)
        return True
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
    await _dictated(conv, text, origin)  # new words: a corrected reply
    return True


async def after_answer(conv, token: str, yes: bool, outcomes: list, origin: str) -> None:
    """Every yes/no to a question goes through conversation.answer(), by voice or a screen's button; when it
    was the loop's read-back, the loop goes on from here (so a button moves it on too)."""
    if not token or STATE.get("token") != token or STATE.get("stage") not in ("confirm", "batch"):
        return
    STATE.update(token="", answering="", at=time.time())
    done = sum(1 for o in outcomes if o.status == "done")
    if STATE["stage"] == "batch":
        await _batch_done(conv, yes, outcomes)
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


async def _batch_done(conv, yes: bool, outcomes: list) -> None:
    """After "send all" was answered (a yes or no) or counted down at "free": count what went, then offer the rest
    (what needs the owner, the reminders) or finish."""
    STATE["stage"] = "offer"
    if not yes:
        await conv.speak("Okay, nothing sent. " + _offer_text())
        return
    STATE["sent"] += sum(1 for o in outcomes if o.status == "done")
    STATE["index"] += _left("draft")  # the drafts come first in the list
    if STATE["index"] >= len(STATE["items"]):
        await _finish(conv)
    else:
        await conv.speak(_offer_text(after_batch=True))


async def _dictated(conv, text: str, origin: str) -> None:
    """The owner's words for the current item: the reply itself (tidied), or a request to write one ("send
    something funny", "you decide": D108). Then the gate reads it back and asks."""
    item = current()
    language, text = whatsapp_compose.language_asked(text)  # "…, in hindi" / "in English: …" (D298)
    if language and not text.strip() and (STATE.get("proposal") or item.get("draft")):
        # just "in hindi" after a draft was read out: the same reply, in that language
        text = STATE.get("proposal") or item["draft"]
    style = whatsapp_compose.style_asked(text) or ("contextual" if language and not text.strip() else "")
    if not style and item["kind"] == "needs" and not item.get("draft") and phrases.WRITE_IT.match(phrases.words(text)):
        style = "contextual"  # F245: the yes to "Shall I write a reply?"
    if style:
        try:
            written = await whatsapp_compose.compose(item, style, text, item["context"], item["group"], language)
        except LookupError as error:
            STATE["stage"] = "reply"
            await conv.speak(f"{error}. What should I send? Or say skip.")
            return
        STATE["proposal"] = written  # if the owner changes it, the change is learned (part 7)
        await _ask(conv, item, written, origin)
        return
    await _ask(conv, item, await whatsapp_compose.polish(item, reply_words(text), language), origin)


def action(item: dict, text: str, origin: str) -> Action:
    """The send for one item: a quoted reply to its message."""
    return Action("whatsapp.send", {"group": item["group"], "text": text, "reply_to": item["message_id"],
                                    "sender": item["sender"]}, origin)


async def withdraw_sends(conv) -> None:
    """Withdraw every WhatsApp send question still open, before a new one is asked: only ONE at a time, so a
    yes can only ever send what was just read back (two were open at once in the first live try, 2026-11-16,
    and a yes on the screen sent the older one)."""
    for token, pending in list(conv.gate.pending.items()):
        if any(action.kind in ("whatsapp.send", "whatsapp.schedule", "whatsapp.react") for action in pending.actions):
            await conv.gate.answer(token, False, "cli")


async def _ask(conv, item: dict, text: str, origin: str, line: str = "") -> None:
    """Submit the send; the gate reads it back ("Send '…' to …? Say yes or no."), or `line` is said instead
    for the same open question (Jarvis's own suggestion, D114)."""
    await withdraw_sends(conv)
    STATE["asked_text"] = text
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
    if STATE["index"] >= len(STATE["items"]):
        await _finish(conv)
        return
    STATE.update(stage="reply", at=time.time(), proposal="")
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
        parts.append(f"Set {_plural(STATE['reminded'], 'reminder', 'reminders')}.")
    if STATE["skipped"]:
        parts.append(f"Skipped {STATE['skipped']}.")
    if left:
        parts.append(f"{left} left for later.")
    STATE["stage"] = "idle"
    FINISHED["at"] = time.time()
    await conv.speak(" ".join(parts))
