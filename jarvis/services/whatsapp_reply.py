"""Replying in WhatsApp by voice (v1.19 parts 5–6, whatsapp.md §7 step 5 and §8): the reply loop, ready drafts,
and sending in your own words.

    extra = whatsapp_reply.offer(groups)          # after a digest: " Shall we go through them?" (or drafts ready)
    if await whatsapp_reply.handle(conv, text, origin, unsure):   # conversation.respond(), before anything else
        return                                    # the loop took these words

The loop goes through two kinds of items, drafts first:
  draft    a `can_answer` message in a group in `draft` (or `auto`, when a limit stopped the auto send) mode,
           with a reply the sorter wrote from your facts. Offered as "I have 3 replies ready. Send all, one by
           one, or later?" ("send all" = ONE question for all of them: the owner's choice each time, D103 #6)
  needs    a `needs_you` message: "What should I send?", and your next words are the reply
Stages: offer -> (batch) -> reply -> confirm -> next item. In every stage: "skip" (next item), "later" / "stop" /
"cancel" (ends the loop), "no" (another try); new words while asked replace the reply.

Your own words outside the loop ("reply that we start at 5", "send a message to X saying …", "delete the last
message I sent") reach Claude and are handled in services/whatsapp_direct.py; "write it for me" requests and
the tidy-up are in services/whatsapp_compose.py.
Every send is a `whatsapp.send` action through the ONE gate (actions/whatsapp.py), always asked here. Only the
owner drives it: a voice that isn't yours (hands-free "guest") is never taken as a reply. The loop forgets
itself after IDLE_S without an answer; its items are kept STALE_S for "reply to them".
"""

import re
import time

from jarvis.actions import system  # noqa: F401  (registers timer.set: reminders for deadlines, part 7)
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.hands import timers
from jarvis.services import whatsapp_compose, whatsapp_learn
from jarvis.whatsapp import community
from jarvis.whatsapp.community import spoken_name

IDLE_S = 300  # no answer for 5 minutes: the loop ends (the gate's question expires then too)
STALE_S = 1800  # "reply to them" works on the last check's items for 30 minutes
SKIP = {"skip", "skip it", "skip this", "skip this one", "next", "next one", "pass"}
END = {"later", "leave it", "leave it for later", "stop", "cancel", "that's all", "thats all", "enough", "done",
       "leave the rest", "not now"}
SEND_ALL = {"send all", "send them all", "send all of them", "send all replies", "yes send all", "send everything"}
ONE_BY_ONE = {"one by one", "one at a time", "go through them", "one by one please"}
START = re.compile(r"^(let'?s )?(reply to them|go through them|reply to those|answer them|start replying)$")
# "reply that …", "send a message saying …", "tell them …": the words before the reply itself
LEAD = re.compile(r"^(please )?((reply|respond|answer)( back)?( to (him|her|them|it|that))?( with| saying| that)?"
                  r"|(send|write)( a| the)? (message|reply)( saying| that)?|(tell|say to) (him|her|them)( that)?"
                  r"|say( that)?)\s+", re.I)
STATE: dict = {}  # {"stage": offer|batch|reply|confirm|idle, "items", "index", "token", "at", "asked_at", "made",
#   "sent", "skipped"}

# ---------- helpers ----------

FILLER = re.compile(r"^((let'?s|lets|please|okay|ok|just|then|so|no|nah)\s+)+|(\s+(it|please|then|for now))+$")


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


def current() -> dict:
    """The item being answered."""
    return STATE["items"][STATE["index"]]


def loop_item(group: str, item: dict, kind: str, context: list[str] | None = None) -> dict:
    """A sorted message (services/whatsapp.py parse_sorting) as the loop keeps it, with the group's recent
    messages (for a reply Jarvis writes; memory only)."""
    return {"group": group, "kind": kind, "message_id": item["message_id"], "sender": item["sender"],
            "question": item["question"], "reason": item["reason"], "mentions_you": item["mentions_you"],
            "draft": item.get("draft", ""), "text": item.get("text", ""), "context": list(context or [])}


def end() -> None:
    """Forget the loop (stop, panic, a new check)."""
    STATE.clear()


def active() -> bool:
    """Is the loop waiting for the owner right now (not ended, not idle too long)?"""
    if STATE.get("stage") in (None, "idle"):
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
    drafts = [loop_item(g["name"], i, "draft", g.get("context")) for g in groups for i in g["items"]
              if i["category"] == "can_answer" and i.get("draft") and not i.get("sent")
              and modes.get(g["name"]) in ("draft", "auto")]
    needs = [loop_item(g["name"], i, "needs", g.get("context")) for g in groups for i in g["items"]
             if i["category"] == "needs_you"]
    needs.sort(key=lambda item: not item["mentions_you"])
    reminders = reminder_items(groups)
    end()
    if not drafts and not needs and not reminders:
        return ""
    STATE.update(stage="offer", items=drafts + needs + reminders, index=0, token="", at=time.time(), asked_at=0.0,
                 made=time.time(), sent=0, skipped=0, reminded=0, proposal="", asked_text="")
    return " " + _offer_text()


REMIND_BEFORE_S = 30 * 60  # a reminder comes half an hour before a deadline (or at it, when that is too soon)


def reminder_items(groups: list[dict]) -> list[dict]:
    """Part 7 (D103 #8): the sorter's deadlines as loop items, each offered as a reminder (asked first). One per
    thing and time; none whose reminder time has passed."""
    found, seen = [], set()
    for group in groups:
        for item in group["items"]:
            due = item.get("deadline_due")
            if not due or item["category"] == "ignore" or (item["deadline_what"], due) in seen:
                continue
            seen.add((item["deadline_what"], due))
            remind_at = due - REMIND_BEFORE_S if due - REMIND_BEFORE_S > time.time() + 300 else due
            if remind_at <= time.time() + 60:
                continue
            found.append({**loop_item(group["name"], item, "remind"), "what": item["deadline_what"], "due": due,
                          "remind_at": remind_at})
    return found


def _offer_text(after_batch: bool = False) -> str:
    """'I have 2 replies ready. And 1 message needs you. Send all, one by one, or later?', or
    '1 deadline I can remind you about. Shall we go through them?'. The digest already said what needs you, so
    that is repeated only next to drafts or after "send all"."""
    drafts, needs, remind = _left("draft"), _left("needs"), _left("remind")
    more = []
    if needs and (drafts or after_batch):
        more.append(f"{_plural(needs, 'message needs', 'messages need')} you.")
    if remind:
        more.append(f"{_plural(remind, 'deadline', 'deadlines')} I can remind you about.")
    if drafts:
        also = "".join(f" And {part}" for part in more)
        return f"I have {_plural(drafts, 'reply', 'replies')} ready.{also} Send all, one by one, or later?"
    return " ".join([*more, "Shall we go through them?"])


# ---------- the owner's words ----------

async def handle(conv, text: str, origin: str, unsure: bool = False) -> bool:
    """Words while the loop is waiting (or "reply to them"). True when the loop took them."""
    if origin == "guest":  # only the owner's own voice answers in their name
        return False
    said = words(text)
    control = orchestrator.decide(text)
    is_control = control.tier == "control"
    if is_control and control.action == "whatsapp_off":  # the kill switch is a control word: let it through
        end()
        return False
    stage = STATE.get("stage") if active() else None
    if stage is None:
        fresh = STATE.get("items") and time.time() - STATE["made"] < STALE_S and STATE["index"] < len(STATE["items"])
        if fresh and START.match(said):
            await _next(conv, origin)
            return True
        return False
    STATE["at"] = time.time()
    if stage == "offer":
        return await _offer_answer(conv, said, origin, control.action if is_control else "")
    if stage == "batch":
        return await _batch_answer(conv, origin, control.action if is_control else "")
    if said in SKIP or said in END or (is_control and control.action in ("cancel", "panic")):
        await _drop_question(conv)
        if said in SKIP:
            STATE["skipped"] += 1
            STATE["index"] += 1
            await _next(conv, origin)
        else:
            await _finish(conv)
        return True
    if stage == "confirm":
        return await _confirm(conv, text, origin, unsure, control.action if is_control else "")
    if stage == "remind":
        return await _remind_answer(conv, origin, control.action if is_control else "")
    await _dictated(conv, text, origin)  # stage "reply": these words are the reply
    return True


async def _offer_answer(conv, said: str, origin: str, control: str) -> bool:
    """The answer to the offer: send all (drafts), one by one / yes, no / later; anything else steps aside."""
    if said in SEND_ALL and _left("draft"):
        await _send_all(conv, origin)
    elif said in ONE_BY_ONE or control == "yes":
        await _next(conv, origin)
    elif said in END or control in ("no", "cancel"):
        STATE["stage"] = "idle"
        await conv.speak("Okay. Say reply to them when you want to.")
    else:  # something else entirely: the loop steps aside (Claude may still send it with op send)
        STATE["stage"] = "idle"
        return False
    return True


async def _send_all(conv, origin: str) -> None:
    """All ready drafts under ONE question (the gate's single-use token covers exactly these sends)."""
    drafts = [item for item in STATE["items"][STATE["index"]:] if item["kind"] == "draft"]
    actions = [action(item, item["draft"], origin) for item in drafts]
    listed = "; ".join(f"to {spoken_name(item['group'])}: \"{item['draft']}\"" for item in drafts)
    await withdraw_sends(conv)
    outcome = conv.gate.ask(actions, f"Send all {len(drafts)}? {listed}?", origin, "WhatsApp: send all drafts")
    await conv.report(outcome)
    STATE.update(stage="batch", token=outcome.token, asked_at=time.time())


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
        STATE["stage"] = "offer"
        if not yes:
            await conv.speak("Okay, nothing sent. " + _offer_text())
            return
        STATE["sent"] += done
        STATE["index"] += _left("draft")  # the drafts come first in the list
        if STATE["index"] >= len(STATE["items"]):
            await _finish(conv)
        else:
            await conv.speak(_offer_text(after_batch=True))
        return
    if yes and done:
        if current()["kind"] == "remind":  # a reminder the gate asked about (safety level "ask")
            STATE["reminded"] += 1
        else:
            STATE["sent"] += 1
            _learn(current())
        STATE["index"] += 1
        await _next(conv, origin)
        return
    STATE["stage"] = "reply"
    await conv.speak("What should I send instead? Or say skip.")


async def _dictated(conv, text: str, origin: str) -> None:
    """The owner's words for the current item: the reply itself (tidied), or a request to write one ("send
    something funny", "you decide": D108). Then the gate reads it back and asks."""
    item = current()
    style = whatsapp_compose.style_asked(text)
    if style:
        try:
            written = await whatsapp_compose.compose(item, style, text, item["context"], item["group"])
        except LookupError as error:
            STATE["stage"] = "reply"
            await conv.speak(f"{error}. What should I send? Or say skip.")
            return
        STATE["proposal"] = written  # if the owner changes it, the change is learned (part 7)
        await _ask(conv, item, written, origin)
        return
    await _ask(conv, item, await whatsapp_compose.polish(item, reply_words(text)), origin)


def action(item: dict, text: str, origin: str) -> Action:
    """The send for one item: a quoted reply to its message."""
    return Action("whatsapp.send", {"group": item["group"], "text": text, "reply_to": item["message_id"],
                                    "sender": item["sender"]}, origin)


async def withdraw_sends(conv) -> None:
    """Withdraw every WhatsApp send question still open, before a new one is asked: only ONE at a time, so a
    yes can only ever send what was just read back (two were open at once in the first live try, 2026-11-16,
    and a yes on the screen sent the older one)."""
    for token, pending in list(conv.gate.pending.items()):
        if any(action.kind == "whatsapp.send" for action in pending.actions):
            await conv.gate.answer(token, False, "cli")


async def _ask(conv, item: dict, text: str, origin: str) -> None:
    """Submit the send; the gate reads it back ("Send '…' to …? Say yes or no.")."""
    await withdraw_sends(conv)
    STATE["asked_text"] = text
    outcome = await conv.gate.submit(action(item, text, origin))
    await conv.report(outcome)
    if outcome.status == "asked":
        STATE.update(stage="confirm", token=outcome.token, asked_at=time.time())
    else:
        STATE["stage"] = "reply"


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
    said = f"{first}{spoken_name(item['group'])}, {item['sender'] or 'Someone'}: " \
           f"{item['question'] or item['reason'] or 'a message for you'}"
    if item["kind"] == "draft":
        STATE["proposal"] = item["draft"]  # if the owner changes it, the change is learned (part 7)
        await conv.speak(said)
        await _ask(conv, item, item["draft"], origin)  # "Send '<draft>' …? Say yes or no." (your words replace it)
    else:
        await conv.speak(f"{said} What should I send? Or say skip.")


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
    await conv.speak(" ".join(parts))
