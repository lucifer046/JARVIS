"""Scheduled WhatsApp sends (v1.46 part 6, D313): one yes when you schedule, sent at the time, never by surprise.

Every name is made up. The extension is replaced by SendLink; nothing touches WhatsApp or the real ~/.jarvis.
"""

import asyncio
import time

import pytest

from jarvis.actions import registry
from jarvis.actions import whatsapp as wa_actions
from jarvis.actions import whatsapp_later as later
from jarvis.actions.gate import Gate
from jarvis.actions.registry import Action
from jarvis.core import config
from jarvis.services import whatsapp_direct
from jarvis.services import whatsapp_later as later_service
from jarvis.whatsapp import community


class SendLink:
    """The extension: records each send."""

    def __init__(self):
        self.connected, self.asked = True, []

    async def request(self, cmd, args=None, timeout=0, test=False):
        self.asked.append((cmd, dict(args or {})))
        return {"id": f"true_x_{len(self.asked)}", "status": "sent"}


class Conv:
    """What the service needs of the conversation: the gate (no countdown question: it is said)."""

    def __init__(self):
        self.gate, self.said = Gate(), []

        async def countdown(words, quiet=False, shown=False):
            self.said.append("countdown: " + words)
            return True

        self.gate.countdown = countdown

    async def report(self, outcome):
        """How the real conversation speaks a question: recorded here."""
        self.said.append("report: " + outcome.message)


def setup(level="task", modes=None):
    """Confirm a demo community, set the level, and return (conversation, link) ready to send."""
    community.confirm("Demo Council", [{"name": "Events Team"}, {"name": "Tech Wing"},
                                       {"name": "Demo Council", "announcements": True}])
    for name, mode in (modes or {}).items():
        community.set_mode(name, mode)
    config.set_value("safety.level", level)
    link, conv = SendLink(), Conv()
    wa_actions.use(link, asyncio.get_running_loop())
    return conv, link


def test_scheduling_asks_once_with_the_time(monkeypatch):
    from jarvis.brain import orchestrator

    async def haiku(system, text, *_, **__):
        return "We start at 6."

    monkeypatch.setattr(orchestrator, "ask_once", haiku)

    async def go():
        conv, link = setup("task")
        text, failed = await whatsapp_direct.direct(
            conv, {"group": "Events Team", "text": "We start at 6.", "in_minutes": 30}, [], "claude")  # D335: as is
        assert "NOT DONE YET" in text and later.pending() == [] and not link.asked
        question = next(iter(conv.gate.pending.values())).question
        assert "We start at 6." in question and "Events Team" in question and " at " in question
        await conv.gate.answer(None, True, "voice")
        saved = later.pending()
        assert len(saved) == 1 and saved[0]["group"] == "Events Team" and saved[0]["approved_at"]
        assert saved[0]["text"] == "We start at 6." and not link.asked  # saved, not sent
        assert 29 * 60 < saved[0]["due"] - time.time() <= 30 * 60 + 1  # _due rounds to whole seconds

    asyncio.run(go())


def test_due_entry_is_sent_without_a_question():
    async def go():
        for level in ("task", "free"):
            conv, link = setup(level)
            entry = later.add("Events Team", "we start at 6", time.time() - 5)
            said = await due(conv)
            assert [a["group"] for _, a in link.asked] == ["Events Team"] and not conv.gate.pending
            assert not any(s.startswith("countdown") for s in conv.said)
            assert any("Events Team" in s and "we start at 6" in s for s in said)
            assert all(e["id"] != entry["id"] for e in later.pending())

    asyncio.run(go())


async def due(conv):
    """One pass of the due check; returns the lines Jarvis said."""
    said = []

    async def say(text):
        said.append(text)
        return True

    await later_service.due_now(conv, say)
    return said


def test_at_level_ask_a_due_send_still_asks_and_the_question_is_spoken():
    async def go():
        conv, link = setup("ask")
        entry = later.add("Events Team", "we start at 6", time.time() - 5)
        await due(conv)
        assert not link.asked and len(conv.gate.pending) == 1  # the level's own rule
        assert any(s.startswith("report: ") and "we start at 6" in s for s in conv.said)  # spoken
        assert [(e["id"], e["state"]) for e in later.pending()] == [(entry["id"], "asked")]  # not lost
        await due(conv)
        assert len(conv.gate.pending) == 1  # not asked again every tick
        await conv.gate.answer(None, True, "voice")  # a yes sends it and uses the entry up
        assert len(link.asked) == 1 and later.pending() == []

    asyncio.run(go())


def test_a_no_or_an_expired_question_leaves_the_entry_listed_as_missed():
    async def go():
        conv, link = setup("ask")
        entry = later.add("Events Team", "we start at 6", time.time() - 5)
        await due(conv)
        await conv.gate.answer(None, False, "voice")
        conv.gate.answered_at = -1e9  # the short grace after an answer (M7) has passed
        said = await due(conv)
        assert not link.asked and len(said) == 1 and "we start at 6" in said[0]
        assert [(e["id"], e["state"]) for e in later.pending()] == [(entry["id"], "missed")]
        assert await due(conv) == []  # said once
        # expiry: the question simply disappears
        later.cancel("all")
        later.add("Tech Wing", "see you", time.time() - 5)
        await due(conv)
        conv.gate.pending.clear()
        assert len(await due(conv)) == 1 and later.pending()[0]["state"] == "missed"

    asyncio.run(go())


def test_no_scheduled_question_while_another_send_question_is_open():
    async def go():
        conv, link = setup("ask")
        conv.gate.ask([Action("whatsapp.send", {"group": "Tech Wing", "text": "hi"}, "claude")], "Send hi?", "claude")
        later.add("Events Team", "we start at 6", time.time() - 5)
        await due(conv)
        assert len(conv.gate.pending) == 1 and later.pending()[0]["state"] == "pending"  # waits for a later tick
        conv.gate.pending.clear()
        await due(conv)
        assert len(conv.gate.pending) == 1 and later.pending()[0]["state"] == "asked"

    asyncio.run(go())


def test_a_successful_send_with_a_later_id_removes_the_entry():
    async def go():
        conv, link = setup("task")
        entry = later.add("Events Team", "we start at 6", time.time() - 5)  # due (M5: not approved early)
        outcome = await conv.gate.submit(Action("whatsapp.send", {"group": "Events Team", "text": "we start at 6",
                                                                   "later_id": entry["id"]}, "later"))
        assert outcome.status == "done" and later.pending() == []

    asyncio.run(go())


def test_correcting_a_scheduled_draft_withdraws_the_old_schedule_question(monkeypatch):
    from jarvis.brain import orchestrator

    async def haiku(system, text, *_, **__):
        return text

    monkeypatch.setattr(orchestrator, "ask_once", haiku)

    async def go():
        conv, link = setup("task")
        given = {"group": "Events Team", "in_minutes": 30}
        await whatsapp_direct.direct(conv, {**given, "text": "we start at 6"}, [], "claude")
        await whatsapp_direct.direct(conv, {**given, "text": "we start at 7"}, [], "claude")
        assert len(conv.gate.pending) == 1 and "7" in next(iter(conv.gate.pending.values())).question
        await conv.gate.answer(None, True, "voice")
        assert [e["text"] for e in later.pending()] == ["we start at 7"]

    asyncio.run(go())


def test_a_late_scheduled_send_asks_instead():
    """R8: more than LATE_S past its time it is not sent by itself and no question is asked: it is kept as missed,
    said once, and "send it now" is a fresh floor send through the gate."""
    async def go():
        conv, link = setup("task")
        entry = later.add("Events Team", "we start at 6", time.time() - later.LATE_S - 60)
        said = await due(conv)
        assert not link.asked and not conv.gate.pending
        assert len(said) == 1 and "Events Team" in said[0] and "we start at 6" in said[0]
        assert [(e["id"], e["state"]) for e in later.pending()] == [(entry["id"], "missed")]
        assert await due(conv) == []  # said once
        # "send it now": a fresh floor send, so one question at "task"
        text, failed = await later_service.tool(conv, {"op": "later", "do": "send_missed"}, "claude")
        assert "NOT DONE YET" in text and not link.asked
        await conv.gate.answer(None, True, "voice")
        assert [a["text"] for _, a in link.asked] == ["we start at 6"] and later.pending() == []
        # at "free" the same send counts down (no question)
        config.set_value("safety.level", "free")
        later.add("Tech Wing", "see you", time.time() - later.LATE_S - 60)
        await due(conv)
        text, failed = await later_service.tool(conv, {"op": "later", "do": "send_missed"}, "claude")
        assert len(link.asked) == 2 and any(s.startswith("countdown") for s in conv.said)

    asyncio.run(go())


def test_a_scheduled_send_to_a_switched_off_group_is_dropped():
    async def go():
        conv, link = setup("task")
        later.add("Events Team", "we start at 6", time.time() - 5)
        community.set_mode("Events Team", "off")
        said = await due(conv)
        assert not link.asked and later.pending() == []
        assert len(said) == 1 and "switched off" in said[0] and "we start at 6" in said[0]

    asyncio.run(go())


def test_cancel_next_and_all():
    async def go():
        setup("task")
        a = later.add("Events Team", "one", time.time() + 600)
        b = later.add("Tech Wing", "two", time.time() + 300)
        c = later.add("Events Team", "three", time.time() + 900)
        assert [e["text"] for e in later.pending()] == ["two", "one", "three"]  # soonest first
        assert later.cancel("next") == 1 and [e["text"] for e in later.pending()] == ["one", "three"]
        assert later.cancel(a["id"]) == 1 and [e["id"] for e in later.pending()] == [c["id"]]
        assert later.cancel("nothing-like-that") == 0
        later.add("Events Team", "four", time.time() + 60)
        assert later.cancel("all") == 2 and later.pending() == []
        assert b["id"]

    asyncio.run(go())


def test_a_later_id_with_changed_text_is_floor_again():
    async def go():
        setup("task")
        risk = registry.get("whatsapp.send").risk_of
        entry = later.add("Events Team", "we start at 6", time.time() - 5)
        same = {"group": "Events Team", "text": "we start at 6", "later_id": entry["id"]}
        assert risk(same) == "change"
        assert risk({**same, "text": "we start at 7"}) == "floor"  # the words changed since the yes
        assert risk({**same, "group": "Tech Wing"}) == "floor"
        assert risk({**same, "later_id": "nope"}) == "floor"
        assert risk({"group": "Events Team", "text": "we start at 6"}) == "floor"  # no later_id: as today
        community.set_mode("Events Team", "off")
        assert risk(same) == "floor"  # switched off since
        community.set_mode("Events Team", "read")
        missed = later.add("Events Team", "old", time.time() - later.LATE_S - 60)
        later.mark_missed(missed["id"])
        assert risk({"group": "Events Team", "text": "old", "later_id": missed["id"]}) == "floor"

    asyncio.run(go())


def test_an_announcements_group_is_not_pre_approved():
    """R6: its scheduled send is a fresh floor send at its time: a question at "task", a countdown at "free"."""
    async def go():
        conv, link = setup("task")
        entry = later.add("Demo Council", "meeting at 6", time.time() - 5)
        risk = registry.get("whatsapp.send").risk_of
        assert risk({"group": "Demo Council", "text": "meeting at 6", "later_id": entry["id"]}) == "floor"
        await due(conv)
        assert not link.asked and len(conv.gate.pending) == 1
        conv, link = setup("free")
        later.add("Demo Council", "meeting at 6", time.time() - 5)
        await due(conv)
        assert len(link.asked) == 1 and any(s.startswith("countdown") for s in conv.said)

    asyncio.run(go())


def test_the_approval_spec_checks_the_group_and_reads_back_the_time():
    async def go():
        setup("task")
        spec = registry.get("whatsapp.schedule")
        assert spec.risk == "floor"
        due_at = time.time() + 3600
        said = spec.describe({"group": "Events Team", "text": "we start at 6", "due": due_at})
        assert 'send "we start at 6" to Events Team at ' in said
        try:
            spec.check({"group": "Hobby Club", "text": "x", "due": due_at})
            raise AssertionError("an unknown group must be refused")
        except community.Outside:
            pass

    asyncio.run(go())


def test_cancelling_an_asked_entry_withdraws_its_question_and_a_late_yes_sends_nothing():
    """I2: schedule -> asked -> cancel -> yes: nothing is delivered, and the open question is gone."""
    async def go():
        conv, link = setup("ask")
        entry = later.add("Events Team", "we start at 6", time.time() - 5)
        await due(conv)
        token = next(iter(conv.gate.pending))
        assert later.get(entry["id"])["state"] == "asked"
        assert await later_service.cancel(conv, entry["id"]) == 1
        assert not conv.gate.pending and later.get(entry["id"]) is None
        # the question is gone, but even a yes that still reaches the send (an old token) is refused
        await conv.gate.answer(token, True, "voice")
        late = {"group": "Events Team", "text": "we start at 6", "later_id": entry["id"]}
        with pytest.raises(PermissionError, match="cancelled"):
            wa_actions._send(late)
        assert not link.asked

    asyncio.run(go())


def test_a_send_that_broke_midway_is_kept_with_a_may_have_gone_out_note(monkeypatch):
    """M3: a timeout after Send marks the entry missed with maybe_sent and the listing and the line say so; a refusal
    before Send (not connected) does not."""
    async def go():
        conv, link = setup("task")
        entry = later.add("Events Team", "we start at 6", time.time() - 5)

        def broken(*args, **kwargs):
            raise TimeoutError("no answer")

        monkeypatch.setattr(wa_actions, "deliver", broken)
        said = await due(conv)
        assert later.get(entry["id"])["maybe_sent"] is True and "may have gone out" in said[0]
        assert "may have gone out" in later_service._listing()
        other = later.add("Tech Wing", "see you", time.time() - 5)

        def not_connected(*args, **kwargs):
            raise wa_actions.Unavailable("closed")

        monkeypatch.setattr(wa_actions, "deliver", not_connected)
        await due(conv)
        assert later.get(other["id"])["maybe_sent"] is False

    asyncio.run(go())


def test_an_entry_left_sending_by_a_crash_becomes_missed_with_a_warning():
    """M1: on start a "sending" entry is turned into a missed one that says it may have gone out, said once."""
    async def go():
        conv, _ = setup("task")
        entry = later.add("Events Team", "we start at 6", time.time() - 5)
        later.set_state(entry["id"], "sending")
        said = []

        async def say(text):
            said.append(text)
            return True

        await later_service.recover(say)
        assert later.get(entry["id"])["state"] == "missed" and later.get(entry["id"])["maybe_sent"]
        assert len(said) == 1 and "may have sent" in said[0]
        await later_service.recover(say)
        assert len(said) == 1

    asyncio.run(go())


def test_approval_needs_the_time_and_the_same_message_answered():
    """M5: a send is pre-approved only near its time and for the message it answers."""
    async def go():
        setup("task")
        risk = registry.get("whatsapp.send").risk_of
        early = later.add("Events Team", "we start at 6", time.time() + 3600)
        assert risk({"group": "Events Team", "text": "we start at 6", "later_id": early["id"]}) == "floor"
        answer = later.add("Events Team", "yes 6", time.time() - 5, reply_to="false_a_1")
        base = {"group": "Events Team", "text": "yes 6", "later_id": answer["id"]}
        assert risk({**base, "reply_to": "false_a_1"}) == "change"
        assert risk({**base, "reply_to": "false_b_2"}) == "floor" and risk(base) == "floor"

    asyncio.run(go())


def test_a_yes_just_given_is_not_called_no_yes_came():
    """M7: right after an answer the loop leaves an asked entry alone (its send is starting)."""
    async def go():
        conv, _ = setup("ask")
        entry = later.add("Events Team", "we start at 6", time.time() - 5)
        await due(conv)
        conv.gate.pending.clear()
        conv.gate.answered_at = time.monotonic()
        assert await due(conv) == [] and later.get(entry["id"])["state"] == "asked"

    asyncio.run(go())
