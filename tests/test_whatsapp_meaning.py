"""What the owner's answer to a WhatsApp message means (D335, F520): Claude decides, with the message and what Jarvis
proposed in view, and the message it writes is the one read back, never re-worded by another request. Built from a
live mix-up (12-21): "frame something yourself" was sent as the reply itself, "don't send this" became a message,
a "reframe it" got a "sir" nobody said, and asked about it Claude said it never wrote that.

Every name and message here is made up (whatsapp.md §5). Claude and the extension are fakes (test_whatsapp_reply).
Split from test_whatsapp_reply.py, which is at the size limit.
"""

import asyncio
import json

from jarvis.actions.gate import Outcome
from jarvis.brain import orchestrator
from jarvis.brain.claude import prompts, schemas
from jarvis.services import whatsapp_compose, whatsapp_direct, whatsapp_reply
from tests.test_whatsapp_reply import EVENTS, GROUPS, UNDERSTANDING, claude_with, fresh_state, run  # noqa: F401

REWORDED = "Okay ma'am, you can wait a few days for the planner and add it then, or add only the place names now."


async def asked_about_asha(conv) -> None:
    """The loop on Asha's message (no draft): "Shall I write a reply? Say yes, tell me what to send, or skip."."""
    whatsapp_reply.offer(GROUPS[:1])
    await whatsapp_reply.handle(conv, "yes", "voice")
    assert conv.said[-1].endswith("Shall I write a reply? Say yes, tell me what to send, or skip.")


def test_a_reframe_request_reads_back_claudes_message_written_in_one_step(monkeypatch):
    """The owner's content plus "just reframe it": one request, with the chat and the question in view; its message
    is read back as it is (no second request "tidies" it in the owner's habits)."""
    given = claude_with(monkeypatch, REWORDED)
    said = ("reply that she can wait some days for this planner and and then add it, or if she wants she can add "
            "only the names of places, both of the thing works, just reframe it")

    async def steps(conv, link):
        await asked_about_asha(conv)
        assert await whatsapp_reply.handle(conv, said, "voice")
        assert conv.said[-1] == f'Send "{REWORDED}" to Events Team replying to Asha? Say yes or no.'
        assert not link.asked  # nothing leaves before the yes

    run(steps)
    assert len(given) == 1 and "<untrusted>" in given[0] and "Shall I write a reply?" in given[0]
    assert given[0].endswith(said.removeprefix("reply that "))  # the lead-in is dropped, the rest is Claude's to read


def test_dont_send_this_withdraws_the_message_and_is_never_sent_as_one(monkeypatch):
    """"No, no, no, don't send this." was taken as the next reply and became "Got it, I won't send anything."."""
    async def steps(conv, link):
        await asked_about_asha(conv)
        claude_with(monkeypatch, "It is confirmed.")
        await whatsapp_reply.handle(conv, "it is confirmed", "voice")
        assert len(conv.gate.pending) == 1  # read back, waiting for the yes
        given = claude_with(monkeypatch, do="cancel")
        assert await whatsapp_reply.handle(conv, "Wait, please don't send this one", "voice")
        assert conv.said[-1] == "Okay, I won't send that. Tell me what to send, or say skip."
        assert not conv.gate.pending and not link.asked
        assert "It is confirmed." in given[0]  # Claude saw the message it was asked about
        assert whatsapp_reply.STATE["stage"] == "reply" and not whatsapp_reply.STATE["asked_text"]

    run(steps)


def test_words_about_something_else_go_to_claudes_full_turn(monkeypatch):
    """Not an answer to this message: the loop steps aside (Claude's turn answers it) and a "skip" soon after
    still reaches the loop (F22)."""
    claude_with(monkeypatch, do="other")

    async def steps(conv, link):
        await asked_about_asha(conv)
        assert not await whatsapp_reply.handle(conv, "what did they decide about the venue yesterday", "voice")
        assert not whatsapp_reply.active() and not conv.gate.pending
        assert await whatsapp_reply.handle(conv, "skip", "voice")
        assert conv.said[-1] == "Nothing sent. Skipped 1."

    run(steps)


def test_skip_and_later_are_claudes_call_too(monkeypatch):
    """Words that mean skip or stop, but match no word list, still skip or end."""
    async def steps(conv, link):
        whatsapp_reply.offer(GROUPS)
        await whatsapp_reply.handle(conv, "yes", "voice")
        claude_with(monkeypatch, do="skip")
        await whatsapp_reply.handle(conv, "leave Ravi's poster, next message", "voice")
        assert conv.said[-1].startswith("Events Team, Asha: Is the venue confirmed?")
        claude_with(monkeypatch, do="end")
        await whatsapp_reply.handle(conv, "I'll do the rest myself in the evening", "voice")
        assert conv.said[-1] == "Nothing sent. Skipped 1. 1 left for later."

    run(steps)


def test_claude_always_knows_the_message_read_out(monkeypatch):
    """Asked "why did you write ok sir?", Claude said it never had: the words came from another step, and a stopped
    countdown told it only "Okay, I won't.". Now the snapshot and the tool result both carry the exact text."""
    claude_with(monkeypatch, "It is confirmed.")

    async def steps(conv, link):
        await asked_about_asha(conv)
        await whatsapp_reply.handle(conv, "it is confirmed", "voice")
        snapshot = orchestrator.snapshot()
        assert "The last WhatsApp message Jarvis read out" in snapshot and "It is confirmed." in snapshot

        async def stopped(action):  # the owner said "stop" during the countdown
            return Outcome("failed", "Okay, I won't.", kind=action.kind)

        monkeypatch.setattr(conv.gate, "submit", stopped)
        text, _ = await whatsapp_direct.direct(conv, {"group": "events", "text": "Ok ma'am, both work."}, [],
                                               "claude")
        assert text.startswith("The message read out: <untrusted") and "Ok ma'am, both work." in text
        assert text.endswith("Okay, I won't.")

    run(steps)


def test_a_detail_nobody_said_is_sent_back_to_claude_once(monkeypatch):
    """Kept in code, not only asked: a number nobody said (or Devanagari) is sent back once with what was wrong."""
    answers = [{"do": "send", "text": "We start at 7."}, {"do": "send", "text": "We start at 5."}]
    given = []

    async def claude(system, text, *_, **__):
        given.append(text)
        return json.dumps(answers.pop(0))

    monkeypatch.setattr(orchestrator, "ask_once", claude)
    item = whatsapp_reply.loop_item(EVENTS, GROUPS[0]["items"][0], "needs")
    assert asyncio.run(whatsapp_compose.understand(item, "we start at 5"))["text"] == "We start at 5."
    assert "Wrong: it says 7, which nobody said" in given[1]


def test_the_rules_ask_for_the_finished_message_and_no_title_nobody_said():
    """The prompt and the tool say what Claude writes; the old "their exact words, never write it yourself" is gone
    (it left no way to say "reframe this")."""
    system = prompts.system_prompt(False)
    send = next(t for t in schemas.TOOLS if t["name"] == "whatsapp")["description"]
    assert "never write the message yourself" not in system and "Jarvis sends your text as" in system
    assert "rewrite, reframe, correct" in send and "never sir" in send and "never re-words it" in send
    understanding = whatsapp_compose.UNDERSTAND_SYSTEM
    assert UNDERSTANDING in understanding and '"sir", "ma\'am"' in understanding and "nothing said twice" in \
        understanding
