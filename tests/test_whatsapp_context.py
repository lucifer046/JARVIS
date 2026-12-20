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

def test_a_reply_is_linked_to_the_line_it_answers_with_its_author():
    """F385 (12-12 00:03): "Waah" answered the owner's own line in a joke thread; the sorter only saw a cut quote.
    D327 (F484): each line says who wrote it, who it is for and the line it answers, with that line's author."""
    messages = [said(1, "Our secretary is now officially Jarvis"),
                said(2, "when did this happen, I didn't even know", from_me=True,
                     quoted="Asha\nOur secretary is now officially Jarvis"),
                said(3, "Waah", sender="Neha", quoted="You\nwhen did this happen, I didn't even know"),
                said(4, "nice one", sender="Ravi", quoted="Mohan\nsomething from last week")]
    text, ids = whatsapp_sort.messages_text(messages, 1)
    lines = text.splitlines()
    assert lines[1].startswith("People (each under the name the lines use): Asha; Neha; Ravi; Mohan; ME = the owner")
    assert '| Asha → group | Our secretary' in lines[2]
    assert '| ME → Asha (answering [m1] Asha: "Our secretary is now officially Jarvis") |' in lines[3]
    assert '| Neha → ME (answering [m2] ME: "when did this happen, I didn\'t even know") | Waah' in lines[4]
    # its line isn't among those read: the author is still named
    assert '| Ravi → Mohan (answering an older message by Mohan: "something from last week") |' in lines[6]
    assert lines.index("--- new ---") == 5 and set(ids) == {"m1", "m2", "m3", "m4"}
    assert ids["m3"]["who"] == "Neha" and ids["m3"]["to"] == "ME"


def test_a_stranger_is_one_person_and_a_reply_to_the_wrong_name_is_held():
    """F484 (12-19): a stranger showed as a number when they wrote and as a name when quoted (WhatsApp's quote has
    their name, then their number, then the words), so the line they answered was never found; and "Karan: mera bhi
    hai sir (replying to Rahul …)" got "all the best rahul". Now the number gets the quote's name, a stranger is one
    person, the name is kept for the next check, and a reply naming someone it doesn't answer is never sent itself."""
    number = "+91 90000 11111"
    messages = [said(1, "kal exam hai mera", sender="Rahul Mehta Web Head 2026"),
                said(2, "All the best kitne baje hai", sender=number, quoted="Rahul Mehta Web Head 2026\n"
                     "kal exam hai mera"),
                said(3, "8:30 se", sender="Rahul Mehta Web Head 2026",
                     quoted=f"Sameer\n{number}\nAll the best kitne baje hai"),
                said(4, "mera bhi hai sir", sender="Karan Shah Design Co-Head 2026-27",
                     quoted="Rahul Mehta Web Head 2026\nkal exam hai mera")]
    text, ids = whatsapp_sort.messages_text(messages, 1)
    assert f"Sameer = {number} (WhatsApp name Sameer, not a contact)" in text
    assert '| Rahul → Sameer (answering [m2] Sameer: "All the best kitne baje hai") | 8:30 se' in text
    assert '| Karan → Rahul (answering [m1] Rahul: "kal exam hai mera") | mera bhi hai sir' in text
    from jarvis.services import whatsapp_transcript
    assert whatsapp_transcript.known_names() == {number: "Sameer"}  # numbers and names only
    again, _ = whatsapp_sort.messages_text(messages[1:2], 1)  # the next check: the number keeps its name
    assert "| Sameer → Rahul (answering an older message by Rahul" in again

    def sort(draft, to="Karan"):
        answer = json.dumps({"summary": "s", "items": [{"id": "m4", "category": "can_answer", "to": to,
                                                        "draft_reply": draft, "importance": "low"}]})
        return whatsapp_sort.parse_sorting(answer, ids)["items"][0]

    assert not sort("all the best karan 👍").get("hold")
    assert sort("all the best rahul")["hold"] == "it names Rahul, but answers Karan"
    assert sort("all the best", to="Rahul")["hold"] == "it is written for Rahul, but answers Karan"
    assert not sort("all the best sabko", to="group").get("hold")


def test_the_brief_is_short_and_says_who_a_message_is_for():
    """F385, F386, D327: a brief, not a rulebook (the old one was about 1,900 words). It says a message to someone
    else is theirs, a reply is for the author of the message it answers, nothing is invented, and only the new lines
    are decided."""
    prompt = whatsapp_sort.system_prompt(community.load())
    assert len(whatsapp_sort.SORT_SYSTEM.split()) < 600
    assert "A message to someone else is theirs" in prompt and "it is for that message's author" in prompt
    assert "never invent a fact" in prompt and 'Decide only about the lines after' in prompt
    assert "Don't say it again" not in prompt and "don't say it again" in prompt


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
    async def haiku(system, text, *_, **__):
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


def test_sonnet_reads_the_group_and_haiku_steps_in(monkeypatch):
    """D327: a group is read by whatsapp.model (Sonnet by default, even with brain.sonnet off: that switch is for the
    screen agent and research); when Sonnet can't answer, Haiku sorts that group, so a check never stops for it."""
    from jarvis.core import config
    asked = []

    async def ask_once(system, text, model="haiku", own=False):
        asked.append((model, own))
        if model == "sonnet" and len(asked) == 2:
            raise orchestrator.BrainError("Sonnet is resting")
        return json.dumps({"summary": "s", "items": []})

    monkeypatch.setattr(orchestrator, "ask_once", ask_once)
    config.set_value("brain.sonnet", False)
    messages = [said(1, "kal?")]
    asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 1, messages, save=False))
    asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 1, messages, save=False))
    assert asked == [("sonnet", True), ("sonnet", True), ("haiku", False)]
    config.set_value("whatsapp.model", "haiku")
    asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 1, messages, save=False))
    assert asked[-1] == ("haiku", False)
    asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 1, messages, save=False, model="sonnet"))
    assert asked[-1] == ("sonnet", True)  # a replay may ask for either


def test_a_replay_reads_a_past_moment_as_now(monkeypatch):
    """12-19: the replay's moments are days old; the brief called today "now" (a "free at 7 today?" read as past) and
    the 48-hour window (F450) dropped every decision before it was scored. A replay passes the moment's time."""
    seen = []

    async def ask_once(system, text, *_, **__):
        seen.append(system)
        return json.dumps({"summary": "s", "items": [{"id": "m1", "category": "needs_info", "importance": "important",
                                                      "question_for_you": "free at 7?"}]})

    monkeypatch.setattr(orchestrator, "ask_once", ask_once)
    old = [said(1, "aaj sab free ho 7 pm? @all", when="14:12, 12/12/2025")]
    moment = time.mktime(time.strptime("14:12, 12/12/2025", "%H:%M, %d/%m/%Y"))
    live = asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 1, old, save=False))
    replay = asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 1, old, save=False, today=moment))
    assert live["items"] == [] and [i["category"] for i in replay["items"]] == ["needs_info"]
    assert "today is Friday 2025-12-12 14:12" in seen[1] and "2025-12-12" not in seen[0]
