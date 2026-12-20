"""What waits for the owner on WhatsApp is kept true (F381-F383): the round-up and the reply loop drop what has been
answered since, a reply sent any way is never offered again, and a day read again from the start is not news.

Every name here is made up (whatsapp.md §5). No test touches WhatsApp or Claude: a fake link and a fake Haiku.
"""

import asyncio
import json
import time

import pytest

from jarvis.actions import whatsapp as wa_actions
from jarvis.brain import orchestrator
from jarvis.services import delivery, whatsapp, whatsapp_auto, whatsapp_notes, whatsapp_reply, whatsapp_sort
from jarvis.whatsapp import community
from tests.test_whatsapp_flows import message, setup_groups
from tests.test_whatsapp_notes import NotesLink

EVENTS = "𝘌𝘷𝘦𝘯𝘵𝘴 𝘛𝘦𝘢𝘮 • 2026-27"


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    """No loop, no sends, no round-up from another test; no film playing full screen."""
    monkeypatch.setattr(delivery, "_fullscreen_media", lambda: False)
    whatsapp_reply.end()
    wa_actions.SENT.clear()
    whatsapp_auto.HELD.update(groups=[], said_at=0.0)
    setup_groups()
    community.set_limits({"quiet_from": "00:00", "quiet_to": "00:00"})  # never quiet: daytime tests at any hour (F505)
    yield
    whatsapp_reply.end()
    wa_actions.SENT.clear()
    whatsapp_auto.HELD.update(groups=[], said_at=0.0)


def item(n: int, category: str, group_name: str = EVENTS, **more) -> dict:
    """A sorted message as services/whatsapp.py keeps it."""
    return {"category": category, "message_id": f"false_x_{n}", "sender": "Asha", "question": "When is the meeting?",
            "reason": "", "mentions_you": False, "draft": "", "text": "when is the meeting?", "confidence": 0.9,
            **more}


def group(name: str, *items: dict) -> dict:
    """One sorted group as a check keeps it."""
    return {"name": name, "label": "group 1", "new": 1, "items": list(items), "summary": "", "sorted": True,
            "context": []}


class Watcher:
    """The parts of the conversation a check by itself uses, with a WhatsApp link; what it says is written down."""

    def __init__(self, link):
        self.whatsapp, self.turn, self.said = link, None, []

    async def speak(self, text):
        self.said.append(text)

    def begin(self, work, origin="cli", kind="turn"):
        self.turn = asyncio.get_running_loop().create_task(work)

    async def may_speak_unprompted(self):
        return ""  # free to speak


def haiku_answers(monkeypatch, *answers: dict) -> list[str]:
    """Haiku, faked: the given sortings in turn. Returns what it was sent."""
    sent, left = [], list(answers)

    async def haiku(system, text, *_, **__):
        sent.append(text)
        return json.dumps(left.pop(0))

    monkeypatch.setattr(orchestrator, "ask_once", haiku)
    return sent


# ---------- F381: the round-up asks only about what still waits ----------

def test_the_round_up_does_not_ask_about_a_question_answered_since(monkeypatch):
    """F381 (12-11 21:17 -> 21:58): a question kept for the round-up, then answered from the phone (no unread count,
    so no check reads the group): before the round-up the group is read again, and nothing is said."""
    chat = [message(1, "When is the meeting?")]
    link = NotesLink({EVENTS: 1}, {EVENTS: chat})
    sent = haiku_answers(monkeypatch,
                         {"summary": "Asha asks when the meeting is.", "items": [
                             {"id": "m1", "category": "needs_info", "question_for_you": "When is the meeting?"}]},
                         {"summary": "You told Asha: 5 pm.", "settled": ["w1"], "items": []})
    conv = Watcher(link)
    whatsapp_auto.HELD["said_at"] = time.time()  # a round-up was just said: this news waits
    asyncio.run(whatsapp._in_background(conv, whatsapp.check(conv), periodic=True))
    assert conv.said == [] and [i["category"] for g in whatsapp_auto.HELD["groups"] for i in g["items"]] \
        == ["needs_info"]
    chat.append(message(2, "5 pm in the hall", sender="Me", from_me=True))  # typed on the phone
    link.unread = {EVENTS: 0}
    whatsapp_auto.HELD["said_at"] = time.time() - whatsapp_auto.ANNOUNCE_EVERY_S - 1  # the hour has passed
    asyncio.run(whatsapp._in_background(conv, whatsapp.check(conv), periodic=True))
    assert link.asked[-1][0] == "read" and link.asked[-1][1]["after"] == "false_x_1"  # read again from the summary
    assert "[w1] Asha: When is the meeting?" in sent[-1] and "--- nothing new ---" in sent[-1]
    assert "| ME → group | 5 pm in the hall" in sent[-1]
    assert conv.said == [] and whatsapp_auto.HELD["groups"] == []  # settled: nothing to ask


def test_a_later_check_settles_what_waits_in_the_round_up_and_the_loop(monkeypatch):
    """F381 (12-11 17:23-18:13, six sorts of one chat in a call): what a later check finds answered leaves the
    round-up and the reply loop; the same message waiting in both is shown to the sorter once."""
    link = NotesLink({EVENTS: 1}, {EVENTS: [message(5, "Hall is booked for 5 pm", sender="Rahul")]})
    sent = haiku_answers(monkeypatch, {"summary": "Rahul booked the hall.", "settled": ["w1", "w7", "x"],
                                       "items": [{"id": "m1", "category": "fyi"}]})
    whatsapp_auto.hold([group(EVENTS, item(1, "needs_you"), item(2, "fyi"))])
    whatsapp_reply.offer([group(EVENTS, item(1, "needs_you")), group("Tech Wing", item(3, "needs_you"))])
    asyncio.run(whatsapp.check(Watcher(link)))
    assert sent[-1].count("When is the meeting?") == 1  # once, though both the round-up and the loop hold it
    assert [i["message_id"] for g in whatsapp_auto.HELD["groups"] for i in g["items"]] == ["false_x_2"]
    assert [(i["group"], i["message_id"]) for i in whatsapp_reply.STATE["items"]] == [("Tech Wing", "false_x_3")]


def test_answered_questions_leave_the_summaries_open_lists(monkeypatch):
    """F381: a summary's open item goes to the sorter as [w1]; once settled it is no longer open (it used to come
    back as "Open: …" on every later check)."""
    settings = community.load()
    whatsapp_notes.add(settings, EVENTS, {"sorted": True, "summary": "Asha asks about the bus.",
                                          "items": [item(1, "needs_you", question="Who books the bus?")]},
                       [message(1, "who books the bus?")])
    sent = haiku_answers(monkeypatch, {"summary": "Rahul books it.", "settled": ["w1"], "items": []})
    notes = whatsapp_notes.load(settings, EVENTS)
    group_ = asyncio.run(whatsapp_sort.sort_messages(settings, EVENTS, 1, [message(2, "I'll book it", "Rahul")],
                                                     notes))
    assert "[w1] someone: Who books the bus?" in sent[-1] and "Open:" not in sent[-1]
    assert [w["what"] for w in group_["settled"]] == ["Who books the bus?"]
    assert whatsapp_notes.open_items(whatsapp_notes.load(settings, EVENTS)) == []


def test_the_reply_loop_keeps_the_item_it_is_asking_about():
    """F381: a check that settles the item the owner is being asked about right now leaves it; the rest go."""
    whatsapp_reply.offer([group(EVENTS, item(1, "needs_you"), item(2, "needs_you"))])
    whatsapp_reply.STATE["stage"] = "reply"  # the first one has been asked
    whatsapp_reply.settle(EVENTS, {"false_x_1", "false_x_2"})
    assert [i["message_id"] for i in whatsapp_reply.STATE["items"]] == ["false_x_1"]
    whatsapp_reply.STATE["stage"] = "offer"  # not asked yet: everything settled goes, and the loop ends
    whatsapp_reply.settle(EVENTS, {"false_x_1"})
    assert whatsapp_reply.STATE == {}


# ---------- F382: a reply sent any way is never offered again ----------

def test_a_message_replied_to_is_not_offered_or_said_again():
    """F382: a reply through Claude or the loop (reply_to in today's sends) clears that message everywhere."""
    wa_actions.SENT.append({"at": time.time(), "group": EVENTS, "text": "At 5.", "message_id": "true_x_9",
                            "reply_to": "false_x_1", "status": "sent", "deleted": False, "auto": False})
    whatsapp_auto.hold([group(EVENTS, item(1, "needs_you"), item(2, "fyi"))])
    assert whatsapp_auto.waiting(EVENTS) == []
    assert [i["message_id"] for g in whatsapp_auto.take_held() for i in g["items"]] == ["false_x_2"]
    assert whatsapp_reply.offer([group(EVENTS, item(1, "needs_you"))]) == ""


def test_a_newer_sort_keeps_one_item_per_message_and_drops_old_drafts():
    """F382 (12-11 15:07 draft sent at 15:59, after the chat had moved on): the newer sort of a group wins."""
    old = [group(EVENTS, item(1, "can_answer", draft="Ok"), item(2, "needs_you"), item(3, "fyi"))]
    newer = [group(EVENTS, item(2, "needs_you", question="Which hall?"), item(4, "fyi"))]
    items = whatsapp_auto.merge(old, newer)[0]["items"]
    assert [(i["message_id"], i["question"]) for i in items] == [
        ("false_x_3", "When is the meeting?"), ("false_x_2", "Which hall?"), ("false_x_4", "When is the meeting?")]


def test_a_made_up_settled_id_is_dropped():
    waiting = [{"message_id": "false_x_1", "sender": "Asha", "what": "When?"}]
    answer = json.dumps({"summary": "", "settled": ["w1", "w1", "w2", "x", "w0"], "items": []})
    assert whatsapp_sort.parse_sorting(answer, {}, waiting)["settled"] == waiting


# ---------- F383: a day read again from the start is not news ----------

def test_a_day_read_again_keeps_what_was_summarised_as_background():
    """F383 (12-03: the same tag said at once five times; two right after "summarised message gone"): messages
    older than the lost summary's newest one go to the sorter before "--- new ---"; one in the same minute stays
    new (a new message is never lost)."""
    settings = community.load()
    whatsapp_notes.add(settings, EVENTS, {"sorted": True, "summary": "old", "items": []},
                       [{**message(2, "edited away"), "id": "false_x_99"}])
    chat = [message(1, "Can you come?"), message(2, "Hello"), message(3, "Anyone?")]

    class Conv:
        whatsapp = NotesLink({EVENTS: 3}, {EVENTS: chat})

    messages, notes = asyncio.run(whatsapp_sort.read_new(Conv(), settings, EVENTS, 3))
    assert len(notes) == 1 and [m["seen"] for m in messages] == [True, False, False]  # D304: the summary stays
    text, _ = whatsapp_sort.messages_text(messages, 3)
    assert text.index("Can you come?") < text.index("--- new ---") < text.index("Hello")
    for m in messages:
        m["seen"] = True
    assert "--- new ---" not in whatsapp_sort.messages_text(messages, 3)[0]
    assert "--- nothing new ---" in whatsapp_sort.messages_text(messages, 3)[0]


def test_messages_older_than_48_hours_get_no_reply_of_any_kind(monkeypatch):
    """F450 (the owner, 12-17): a message older than 48 hours is never answered, drafted, offered or said to need the
    owner, also when a check reads it as unread or the round-up held it that long. It stays in the summary."""
    from datetime import datetime, timedelta

    def at(hours: float) -> str:
        """A WhatsApp time this many hours ago."""
        return (datetime.now() - timedelta(hours=hours)).strftime("%H:%M, %d/%m/%Y")

    old = {**message(1, "can someone send the venue?"), "time": at(60)}
    new = {**message(2, "who brings the banner?"), "time": at(3)}
    haiku_answers(monkeypatch, {"summary": "Venue and banner.", "items": [
        {"id": "m1", "category": "can_answer", "reply": "It's the main hall"},
        {"id": "m2", "category": "needs_you", "question_for_you": "Who brings the banner?"}]})
    sorted_ = asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 2, [old, new], []))
    assert [i["message_id"] for i in sorted_["items"]] == ["false_x_2"]
    assert sorted_["summary"] == "Venue and banner."
    # held for the round-up for more than 48 hours: no longer offered or waiting
    whatsapp_auto.hold([group(EVENTS, item(3, "needs_you", time=at(50)), item(4, "needs_you", time=at(1)))])
    assert [i["message_id"] for i in whatsapp_auto.waiting(EVENTS)] == ["false_x_4"]
    assert [i["message_id"] for i in whatsapp_auto.take_held()[0]["items"]] == ["false_x_4"]
