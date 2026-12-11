"""What a WhatsApp reply is based on (F385-F386, D304): the conversation before the new messages, the line a reply
answers and its thread, who a message is for, and no reply by itself while the owner is talking in the chat.

Every name and message here is made up (whatsapp.md §5). No test touches WhatsApp or Claude: a fake link (the
extension's `after` and `context`, as in test_whatsapp_notes.py) and a fake Haiku.
"""

import asyncio
import json
import time

import pytest

from jarvis.actions import whatsapp as wa_actions
from jarvis.brain import orchestrator
from jarvis.services import whatsapp_notes, whatsapp_sort
from jarvis.whatsapp import community
from tests.test_whatsapp_flows import setup_groups
from tests.test_whatsapp_notes import NotesLink

EVENTS = "𝘌𝘷𝘦𝘯𝘵𝘴 𝘛𝘦𝘢𝘮 • 2026-27"


def now(minutes_ago: float = 0) -> str:
    """A WhatsApp time ("18:15, 16/11/2026") some minutes ago."""
    return time.strftime("%H:%M, %d/%m/%Y", time.localtime(time.time() - minutes_ago * 60))


def said(n: int, text: str, sender: str = "Asha", from_me: bool = False, quoted: str = "", when: str = "") -> dict:
    """A made-up message as the extension gives it (quoted: the quote's author on the first line, then its words)."""
    return {"id": f"false_x_{n}", "from_me": from_me, "sender": "Rekha" if from_me else sender,
            "time": when or f"10:{n:02d}, 16/11/2026", "text": text, "quoted": quoted, "type": "text"}


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    """A demo community; no sends remembered from another test; never quiet hours (tests may run at night)."""
    monkeypatch.setattr(community, "in_quiet_hours", lambda settings, hour, minute: False)
    setup_groups()
    wa_actions.SENT.clear()
    yield
    wa_actions.SENT.clear()


# ---------- the conversation and its threads ----------

def test_a_reply_is_linked_to_the_line_it_answers_with_its_thread():
    """F385 (12-12 00:03): "Waah" answered the owner's own line in a joke thread; the sorter only saw a cut quote.
    Now each reply points at its line ([m2]) and the thread it belongs to (m1 > m2 > m3)."""
    messages = [said(1, "Our secretary is now officially Jarvis"),
                said(2, "when did this happen, I didn't even know", from_me=True,
                     quoted="Asha\nOur secretary is now officially Jarvis"),
                said(3, "Waah", sender="Neha", quoted="You\nwhen did this happen, I didn't even know"),
                said(4, "nice one", sender="Ravi", quoted="Mohan\nsomething from last week")]
    text, ids = whatsapp_sort.messages_text(messages, 1)
    lines = text.splitlines()
    assert '(replying to [m1]: "Our secretary is now officially Jarvis")' in lines[2]
    assert '(replying to [m2]: "when did this happen, I didn\'t even know"; thread m1 > m2 > m3)' in lines[3]
    assert '(replying to Mohan: "something from last week")' in lines[5]  # its line isn't among those read
    assert lines.index("--- new ---") == 4 and set(ids) == {"m1", "m2", "m3", "m4"}


def test_the_sorter_is_told_who_a_message_is_for():
    """F385, F386 (12-11 23:54: praise that tagged Neha got the owner's thanks): the rules say a message to someone
    else is theirs, a reaction to the owner's line needs no reply, and a reply adds no fact or story."""
    prompt = whatsapp_sort.system_prompt(community.load())
    assert "replies to someone else's line, is for that person" in prompt
    assert "short reaction to a ME line" in prompt and "already handling that conversation" in prompt
    assert "Never add a reason or a story that isn't in the chat" in prompt
    assert "Read that thread before you sort or answer a message" in prompt


def test_a_check_reads_up_to_40_messages_before_the_new_ones():
    """F385 (D304): the 40 messages up to the summarised one come along as the conversation so far (seen), the
    newer ones are new; what is older stays in the summaries."""
    settings = community.load()
    chat = [said(n, f"msg {n}", when=f"{10 + n // 60}:{n % 60:02d}, 16/11/2026") for n in range(1, 61)]
    whatsapp_notes.add(settings, EVENTS, {"sorted": True, "summary": "the first fifty", "items": []}, chat[:50])

    class Conv:
        whatsapp = NotesLink({EVENTS: 10}, {EVENTS: chat})

    messages, notes = asyncio.run(whatsapp_sort.read_new(Conv(), settings, EVENTS, 10))
    assert len(messages) == 50 and [m["seen"] for m in messages] == [True] * 40 + [False] * 10
    assert messages[0]["text"] == "msg 11" and messages[40]["text"] == "msg 51"
    shown = {m["id"] for m in messages}
    assert "Earlier summaries" not in whatsapp_notes.context(notes, shown)  # its last message is shown
    assert "the first fifty" in whatsapp_notes.context(notes, set())


def test_summaries_are_kept_for_hours_not_three():
    """F385 (D304): D125 kept the last 3 summaries, a quarter of an hour with checks every few minutes."""
    settings = community.load()
    for n in range(1, 8):
        whatsapp_notes.add(settings, EVENTS, {"sorted": True, "summary": f"slice {n}", "items": []}, [said(n, "a")])
    assert len(whatsapp_notes.load(settings, EVENTS)) == 7
    file = whatsapp_notes._file(EVENTS)
    notes = json.loads(file.read_text())
    notes[0]["at"] = time.time() - (settings["summary_hours"] * 3600 + 60)  # just older than the hours kept
    file.write_text(json.dumps(notes))
    assert [n["summary"] for n in whatsapp_notes.load(settings, EVENTS)][0] == "slice 2"


# ---------- no reply by itself while the owner talks ----------

def test_an_auto_reply_waits_while_the_owner_is_in_the_chat():
    """F385 (12-12 00:03: a reply went out two minutes after the owner wrote in that thread)."""
    community.set_mode(EVENTS, "auto")
    args = {"group": EVENTS, "text": "At 5 pm.", "sender": "Asha", "auto": True, "message_time": now(),
            "message_text": "When is the meeting?", "confidence": 0.95}
    assert wa_actions.auto_refusal({**args, "owner_last": now(2)}) == "you're talking in that chat right now"
    assert wa_actions.auto_refusal({**args, "owner_last": now(30)}) == ""  # a while ago: the limits decide
    assert wa_actions.auto_refusal({**args, "owner_last": ""}) == ""


def test_jarvis_own_sends_are_not_the_owner_typing(monkeypatch):
    """F385: only what the owner typed themself counts; a reply Jarvis sent there doesn't hold the next one back."""
    async def haiku(system, text):
        return json.dumps({"summary": "chat", "items": []})

    monkeypatch.setattr(orchestrator, "ask_once", haiku)
    wa_actions.SENT.append({"at": time.time(), "group": EVENTS, "text": "Sure, see you there",
                            "message_id": "false_x_3", "reply_to": "", "status": "sent", "deleted": False,
                            "auto": True})
    messages = [said(1, "who is coming?"), said(2, "me, after class", from_me=True, when=now(25)),
                said(3, "Sure, see you there", from_me=True, when=now(1))]
    group = asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 1, messages, save=False))
    assert group["owner_last"] == now(25)
    group = asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 1, messages[:1], save=False))
    assert group["owner_last"] == ""
