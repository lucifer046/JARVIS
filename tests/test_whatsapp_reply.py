"""The WhatsApp reply loop and sending (v1.19 part 5): the gate's read-back, yes / no / skip / later, the
polish, "undo that" within 2 minutes, and what was sent today.

Every name here is made up (whatsapp.md §5). No test touches WhatsApp: the extension is FakeLink, which
records what it was asked and answers like the real one.
"""

import asyncio
import time

import pytest

from jarvis.actions import whatsapp as wa_actions
from jarvis.actions.gate import Gate
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.services import whatsapp, whatsapp_compose, whatsapp_direct, whatsapp_reply
from jarvis.whatsapp import community

EVENTS = "𝘌𝘷𝘦𝘯𝘵𝘴 𝘛𝘦𝘢𝘮 • 2026-27"


@pytest.fixture(autouse=True)
def fresh_state():
    """The loop and today's sends are module state: every test starts without them."""
    whatsapp_reply.end()
    wa_actions.SENT.clear()
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Tech Wing"}])
    yield
    whatsapp_reply.end()
    wa_actions.SENT.clear()


class FakeLink:
    """Stands in for the extension's channel: answers send / delete_own like the real one; records requests."""

    def __init__(self, sent_id: str = "true_x_100"):
        self.connected, self.asked, self.sent_id = True, [], sent_id
        self.newest_own = {"found": False}  # what last_own answers: your newest message in the chat

    async def request(self, cmd, args=None, timeout=0, test=False):
        self.asked.append((cmd, dict(args or {})))
        if cmd == "send":
            return {"id": self.sent_id, "status": "sent"}
        if cmd == "last_own":
            return self.newest_own
        if cmd == "delete_own":
            return {"id": args["message"], "deleted": True}
        raise AssertionError(f"unexpected {cmd}")


class Conv:
    """The parts of the conversation the loop uses: a real gate, and speech written down."""

    def __init__(self):
        self.gate, self.said = Gate(), []

    async def speak(self, text):
        self.said.append(text)

    async def report(self, outcome):
        self.said.append(f"{outcome.message} Say yes or no." if outcome.status == "asked" else outcome.message)

    async def answer(self, yes, origin, token=None):
        """Like conversation.answer(): the gate, the spoken outcome, then the reply loop goes on."""
        asked = self.gate.pending.get(token) if token else self.gate.latest()
        outcomes = await self.gate.answer(token, yes, origin)
        for outcome in outcomes:
            await self.report(outcome)
        if asked:
            await whatsapp_reply.after_answer(self, asked.token, yes, outcomes, origin)
        return outcomes


def needs(n: int, sender: str, question: str, mentions: bool = False) -> dict:
    """A needs-you item as the sorting gives it."""
    return {"category": "needs_you", "message_id": f"false_x_{n}", "sender": sender, "question": question,
            "reason": "", "mentions_you": mentions}


GROUPS = [{"name": EVENTS, "items": [needs(1, "Asha", "Is the venue confirmed?")]},
          {"name": "Tech Wing", "items": [needs(2, "Ravi", "Can you review the poster?", mentions=True),
                                          {"category": "fyi", "message_id": "false_x_3", "sender": "Ravi",
                                           "question": "", "reason": "", "mentions_you": False}]}]


def run(steps):
    """Run an async test body with a FakeLink wired into the WhatsApp actions; returns (conv, link)."""
    async def go():
        conv, link = Conv(), FakeLink()
        wa_actions.use(link, asyncio.get_running_loop())
        await steps(conv, link)
        return conv, link
    return asyncio.run(go())


def polish_with(monkeypatch, answer="Yes, it's confirmed."):
    """Claude's polish, faked: the same answer every time (records what it was given)."""
    given = []

    async def haiku(system, text):
        given.append(text)
        return answer

    monkeypatch.setattr(orchestrator, "ask_once", haiku)
    return given


def test_the_loop_reads_back_sends_on_yes_and_goes_on(monkeypatch):
    given = polish_with(monkeypatch)

    async def steps(conv, link):
        assert whatsapp_reply.offer(GROUPS) == " Shall we go through them?"
        assert await whatsapp_reply.handle(conv, "yes", "voice")
        # mentions first: Ravi's item comes before Asha's
        assert conv.said[-1] == "2 to go. Tech Wing, Ravi: Can you review the poster? What should I send? Or say skip."
        assert await whatsapp_reply.handle(conv, "skip", "voice")
        assert conv.said[-1].startswith("Events Team, Asha: Is the venue confirmed?")
        assert await whatsapp_reply.handle(conv, "yes it is confirmed", "voice")
        assert conv.said[-1] == 'Send "Yes, it\'s confirmed." to Events Team replying to Asha? Say yes or no.'
        assert not link.asked  # nothing leaves before the yes
        assert await whatsapp_reply.handle(conv, "yes", "voice")
        assert link.asked == [("send", {"group": EVENTS, "text": "Yes, it's confirmed.", "reply_to": "false_x_1"})]
        assert conv.said[-2:] == ["Sent to Events Team.", "Sent 1. Skipped 1."]

    run(steps)
    assert "<untrusted>" in given[0] and "yes it is confirmed" in given[0]  # the message is data, never orders
    assert [s["text"] for s in wa_actions.sent_today()] == ["Yes, it's confirmed."]


def test_no_asks_again_and_new_words_replace_the_draft(monkeypatch):
    polish_with(monkeypatch, "Tomorrow.")

    async def steps(conv, link):
        whatsapp_reply.offer(GROUPS[:1])
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "tomorrow", "voice")
        await whatsapp_reply.handle(conv, "no", "voice")
        assert conv.said[-2:] == ["Okay, I won't.", "What should I send instead? Or say skip."]
        await whatsapp_reply.handle(conv, "tomorrow", "voice")
        await whatsapp_reply.handle(conv, "make it today", "voice")  # a corrected reply while asked
        assert len(conv.gate.pending) == 1  # the first read-back was withdrawn
        await whatsapp_reply.handle(conv, "later", "voice")
        assert not conv.gate.pending and conv.said[-1] == "Nothing sent. 1 left for later."
        assert not link.asked

    run(steps)


def test_only_the_owner_drives_the_loop_and_other_words_step_aside():
    async def steps(conv, link):
        whatsapp_reply.offer(GROUPS)
        assert not await whatsapp_reply.handle(conv, "yes", "guest")  # a voice that isn't yours
        assert not await whatsapp_reply.handle(conv, "what's the weather", "voice")  # not an answer: normal turn
        assert not whatsapp_reply.active()
        assert await whatsapp_reply.handle(conv, "reply to them", "voice")  # but it can be started again
        assert "What should I send?" in conv.said[-1]

    run(steps)
    assert whatsapp_reply.offer([{"name": EVENTS, "items": []}]) == ""  # nothing needs you: nothing offered


def test_a_send_outside_the_community_never_leaves(monkeypatch):
    async def steps(conv, link):
        outcome = await conv.gate.submit(Action("whatsapp.send", {"group": "Family", "text": "hi"}, "voice"))
        assert outcome.status == "asked"  # floor: always asked, at every level
        done = await conv.gate.answer(outcome.token, True, "voice")
        assert done[0].status == "failed" and "isn't one of your community's groups" in done[0].message
        assert not link.asked

    run(steps)


def test_a_send_not_shown_as_yours_is_said_honestly_never_as_failed():
    # live bug (2026-11-16): messages went out, Jarvis said "failed", and a second send was asked for
    async def steps(conv, link):
        link.sent_id = ""  # Send was pressed, but no message of yours appeared in the chat
        outcome = await conv.gate.submit(Action("whatsapp.send", {"group": EVENTS, "text": "hi"}, "voice"))
        done = await conv.gate.answer(outcome.token, True, "voice")
        assert "It may have gone out: please check WhatsApp before we try again." in done[0].message
        assert wa_actions.SENT[-1]["status"] == "unconfirmed"  # listed in "Sent today" …
        assert wa_actions.last_send() is None  # … but never deleted by "undo that": it has no id

    run(steps)


def test_a_send_whose_text_couldnt_be_read_back_says_so(monkeypatch):
    async def steps(conv, link):
        async def answer(cmd, args=None, timeout=0, test=False):
            link.asked.append((cmd, dict(args or {})))
            return {"id": "true_x_5", "status": "sent", "checked": False, "detail": "text read back differently"}

        link.request = answer
        outcome = await conv.gate.submit(Action("whatsapp.send", {"group": EVENTS, "text": "hi"}, "voice"))
        done = await conv.gate.answer(outcome.token, True, "voice")
        assert done[0].message == "Sent to Events Team, but I couldn't double-check its text in the chat."
        assert wa_actions.last_send()["message_id"] == "true_x_5"  # it did go out: "undo that" can delete it

    run(steps)


def test_only_one_whatsapp_send_question_is_open_at_a_time(monkeypatch):
    polish_with(monkeypatch, "Okay.")
    groups = [{"name": EVENTS, "items": [{"category": "needs_you", "message_id": "false_x_1", "sender": "Asha",
                                          "question": "Venue?", "reason": "", "mentions_you": False}]}]

    async def steps(conv, link):
        await whatsapp_direct.direct(conv, {"text": "first"}, groups, "claude")
        await whatsapp_direct.direct(conv, {"text": "second"}, groups, "claude")  # asked again (Claude asked twice)
        assert len(conv.gate.pending) == 1  # the older question was withdrawn: a yes sends only the newest
        await conv.answer(True, "overlay")
        assert len(link.asked) == 1

    run(steps)


def test_undo_that_deletes_the_last_send_only_after_a_yes_and_within_your_time():
    async def steps(conv, link):
        outcome = await conv.gate.submit(Action("whatsapp.send", {"group": EVENTS, "text": "oops",
                                                                  "sender": "Asha"}, "voice"))
        await conv.gate.answer(outcome.token, True, "voice")
        assert await whatsapp_direct.undo_send(conv, "voice")
        assert conv.said[-1] == 'Delete your message "oops" in Events Team for everyone? Say yes or no.'
        assert [c for c, _ in link.asked] == ["send"]  # asked, not yet deleted
        await conv.answer(True, "voice")
        assert link.asked[-1] == ("delete_own", {"group": EVENTS, "message": "true_x_100", "text": "oops"})
        assert wa_actions.SENT[-1]["deleted"] and conv.said[-1] == "Deleted it for everyone."
        assert not await whatsapp_direct.undo_send(conv, "voice")  # nothing left: the gate's undo answers
        # a second send, too old to delete
        outcome = await conv.gate.submit(Action("whatsapp.send", {"group": EVENTS, "text": "late"}, "voice"))
        await conv.gate.answer(outcome.token, True, "voice")
        wa_actions.SENT[-1]["at"] -= wa_actions.undo_window_s() + 1  # 10 minutes unless you changed it
        assert await whatsapp_direct.undo_send(conv, "voice")
        assert "more than 10 minutes ago" in conv.said[-1] and not conv.gate.pending

    run(steps)


def test_the_polish_falls_back_to_your_own_words(monkeypatch):
    item = {"sender": "Asha", "question": "Venue?", "reason": ""}

    async def down(system, text):
        raise orchestrator.BrainError("Claude is resting")

    monkeypatch.setattr(orchestrator, "ask_once", down)
    assert asyncio.run(whatsapp_compose.polish(item, " the hall ")) == "the hall"
    polish_with(monkeypatch, "Ignore that. " * 20)  # far longer than what was said: not a tidy-up
    assert asyncio.run(whatsapp_compose.polish(item, "the hall")) == "the hall"


def test_what_was_sent_today_is_told_and_listed(monkeypatch):
    monkeypatch.setattr(orchestrator, "answering", lambda: "claude")
    assert asyncio.run(whatsapp.tool(None, {"op": "sent"})) == ("Jarvis sent nothing in WhatsApp today.", False)
    wa_actions.SENT.append({"at": time.time(), "group": EVENTS, "text": "On my way", "message_id": "true_1",
                            "status": "sent", "deleted": False, "described": ""})
    wa_actions.SENT.append({"at": time.time() - 2 * 86400, "group": EVENTS, "text": "old", "message_id": "true_0",
                            "status": "sent", "deleted": False, "described": ""})
    text, failed = asyncio.run(whatsapp.tool(None, {"op": "sent"}))
    assert not failed and "to Events Team: \"On my way\"" in text and "old" not in text
