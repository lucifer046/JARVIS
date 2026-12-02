"""Replies Jarvis writes for you (v1.19, D108): "send something funny", "you decide", and Claude's style; plus
two live fixes from 2026-11-17 ("Let's skip" taken as a reply; a spoken yes racing the screen's yes).

Every name here is made up (whatsapp.md §5). No test touches WhatsApp or Claude: FakeLink and a fake Haiku.
"""

import asyncio

import pytest

from jarvis.actions import whatsapp as wa_actions
from jarvis.brain import orchestrator
from jarvis.services import whatsapp_compose, whatsapp_direct, whatsapp_reply
from jarvis.whatsapp import community
from tests.test_whatsapp_reply import EVENTS, run

CONTEXT = ["Asha: can I share the screenshot of the chat?", "Ravi: sure", "ME: on my way"]


@pytest.fixture(autouse=True)
def fresh_state():
    """No loop, no sends; a demo community with an announcements group."""
    whatsapp_reply.end()
    wa_actions.SENT.clear()
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Demo Council", "announcements": True}])
    yield
    whatsapp_reply.end()
    wa_actions.SENT.clear()


def haiku_writes(monkeypatch, answer: str) -> list:
    """A fake Claude Haiku: records (system, text) of each request and answers `answer`."""
    asked = []

    async def ask_once(system, text):
        asked.append((system, text))
        return answer

    monkeypatch.setattr(orchestrator, "ask_once", ask_once)
    return asked


def groups(name: str = EVENTS) -> list[dict]:
    """A check's result: one needs-you message, with the group's recent messages."""
    return [{"name": name, "context": CONTEXT, "items": [
        {"category": "needs_you", "message_id": "M1", "sender": "Asha", "question": "Can I share the screenshot?",
         "reason": "", "mentions_you": False, "text": "can I share the screenshot of the chat?"}]}]


def test_only_a_whole_request_asks_jarvis_to_write():
    asks = {"send something according to you": "contextual", "reply something funny": "funny",
            "kuch funny bhejo": "funny", "you decide": "contextual", "make a joke": "funny",
            "something witty please": "funny",
            # live 2026-11-17: these were read back as the reply itself
            "just frame something and send it by yourself": "contextual", "frame a reply": "contextual",
            "write something funny and send it": "funny", "you handle it": "contextual"}
    for said, style in asks.items():
        assert whatsapp_compose.style_asked(said) == style, said
    for reply in ("bring something to eat", "that joke was great", "it's up to you, Ravi",
                  "something went wrong in the hall", "we start at 5", "make it 5 pm"):
        assert whatsapp_compose.style_asked(reply) == "", reply  # these ARE replies: the owner's own words


def test_send_something_funny_writes_a_reply_from_the_chat_and_reads_it_back(monkeypatch):
    asked = haiku_writes(monkeypatch, "Permission granted, the screenshot is now officially famous 😄")

    async def steps(conv, link):
        whatsapp_reply.offer(groups())
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "send something funny", "voice")
        system, text = asked[-1]
        assert "Style asked: funny" in system and "Never at a person" in system
        assert "<untrusted>" in text and ">>> Asha: can I share the screenshot of the chat?" in text
        assert conv.said[-1].startswith('Send "Permission granted, the screenshot is now officially famous 😄" to')
        assert not link.asked  # nothing leaves before the yes
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert link.asked[-1][1]["text"].startswith("Permission granted")

    run(steps)


def test_no_jokes_in_the_announcements_group(monkeypatch):
    asked = haiku_writes(monkeypatch, "Noted, thanks!")
    item = whatsapp_reply.loop_item("Demo Council", groups()[0]["items"][0], "needs", CONTEXT)
    assert asyncio.run(whatsapp_compose.compose(item, "funny", "", CONTEXT, "Demo Council")) == "Noted, thanks!"
    assert "Style asked: contextual" in asked[-1][0]


def test_when_claude_cant_write_it_says_so_and_waits_for_your_words(monkeypatch):
    async def down(system, text):
        raise orchestrator.BrainError("Claude is resting")

    monkeypatch.setattr(orchestrator, "ask_once", down)

    async def steps(conv, link):
        whatsapp_reply.offer(groups())
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "you decide", "voice")
        assert conv.said[-1].startswith("I couldn't write a reply just now") and not conv.gate.pending
        assert whatsapp_reply.STATE["stage"] == "reply"

    run(steps)


def test_claude_can_ask_for_a_written_reply_by_style(monkeypatch):
    haiku_writes(monkeypatch, "Haha, go ahead!")

    async def steps(conv, link):
        text, failed = await whatsapp_direct.direct(conv, {"style": "funny", "to": "asha"}, groups(), "claude")
        assert not failed and 'Send "Haha, go ahead!" to Events Team replying to Asha?' in text

    run(steps)


def test_lets_skip_is_skip_not_a_reply(monkeypatch):
    haiku_writes(monkeypatch, "unused")

    async def steps(conv, link):
        whatsapp_reply.offer(groups())
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "Let's skip", "voice")
        assert conv.said[-1] == "Nothing sent. Skipped 1." and not conv.gate.pending

    run(steps)


def test_a_spoken_yes_while_the_screens_yes_is_sending_is_not_taken_as_words(monkeypatch):
    haiku_writes(monkeypatch, "On my way.")

    async def steps(conv, link):
        whatsapp_reply.offer(groups())
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "on my way", "voice")
        token = whatsapp_reply.STATE["token"]
        whatsapp_reply.answering(token)  # the screen's yes has started (conversation.answer)
        conv.gate.pending.pop(token)  # … and the gate already took the question
        assert await whatsapp_reply.handle(conv, "yes", "voice")
        assert "closed" not in conv.said[-1]  # no "That question has closed": the loop goes on by itself

    run(steps)


def test_a_reply_jarvis_writes_goes_through_the_question_and_adds_no_orders():
    """F267 (12-01 16:05): Claude wrote a WhatsApp reply in its own answer ("Shall I send it, sir?"), so "just go
    ahead" had no question to answer; and the reply added "send it before then", which the owner never said."""
    from jarvis.brain.claude import prompts
    assert "Never write a WhatsApp reply in your own answer" in prompts.system_prompt()
    assert "Never tell people what to do, or by when" in whatsapp_compose.COMPOSE_SYSTEM
