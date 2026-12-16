"""WhatsApp on the phone (v1.46 part 13, D314): the Waiting list (the reply loop's ready drafts), the Later list
(scheduled sends), and sending, skipping and cancelling from the phone through the gate with the fingerprint.

Every name is made up. The extension is a FakeLink; nothing touches WhatsApp or the real ~/.jarvis.
"""

import asyncio

import pytest

from jarvis.actions import whatsapp as wa_actions
from jarvis.actions import whatsapp_later as later
from jarvis.core import config
from jarvis.ipc import phone, whatsapp_commands
from jarvis.services import whatsapp_reply
from jarvis.whatsapp import community
from tests.test_whatsapp_reply import EVENTS, Conv, FakeLink


@pytest.fixture(autouse=True)
def fresh_state():
    """The loop and today's sends are module state: every test starts without them."""
    whatsapp_reply.end()
    wa_actions.SENT.clear()
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Tech Wing"}])
    community.set_mode(EVENTS, "draft")
    community.set_mode("Tech Wing", "draft")
    yield
    whatsapp_reply.end()
    wa_actions.SENT.clear()


def drafted(n: int, group: str, sender: str, question: str, draft: str) -> dict:
    """A group's check result with one ready reply, as the sorting gives it."""
    return {"name": group, "items": [{"category": "can_answer", "message_id": f"false_x_{n}", "sender": sender,
                                      "question": question, "reason": "", "mentions_you": False, "draft": draft}]}


GROUPS = [drafted(1, EVENTS, "Asha", "When do we start?", "At 5."),
          drafted(2, "Tech Wing", "Ravi", "Is the poster done?", "Done by tonight.")]


def run(steps, level="task"):
    """Run an async test body with a FakeLink wired in; returns (conv, link). `steps(conv, link, commands)`."""
    async def go():
        conv, link = Conv(), FakeLink()
        config.set_value("safety.level", level)
        wa_actions.use(link, asyncio.get_running_loop())
        commands = whatsapp_commands.WhatsAppCommands()
        commands.conv = conv
        await steps(conv, link, commands)
        return conv, link
    return asyncio.run(go())


def test_phone_lists_waiting_drafts():
    """The two read commands are open to the phone and change nothing; the three changes are signed only."""
    assert {"whatsapp_waiting", "whatsapp_later"} <= phone.PHONE_OK
    assert {"whatsapp_send_draft", "whatsapp_skip_draft", "whatsapp_cancel_later"} <= phone.SIGNED_OK
    assert not {"whatsapp_send_draft", "whatsapp_skip_draft", "whatsapp_cancel_later"} & phone.PHONE_OK
    soon = later.add("Tech Wing", "We start at 6", 4_000_000_000.0)

    async def steps(conv, link, commands):
        assert await commands.cmd_whatsapp_waiting({}, "remote:abc") == []  # no loop yet
        whatsapp_reply.offer(GROUPS)
        listed = await commands.cmd_whatsapp_waiting({}, "remote:abc")
        assert listed == [{"index": 0, "group": EVENTS, "sender": "Asha", "question": "When do we start?",
                           "reply": "At 5."},
                          {"index": 1, "group": "Tech Wing", "sender": "Ravi", "question": "Is the poster done?",
                           "reply": "Done by tonight."}]
        waiting = await commands.cmd_whatsapp_later({}, "remote:abc")
        assert [(e["id"], e["group"], e["text"], e["state"]) for e in waiting] == \
            [(soon["id"], "Tech Wing", "We start at 6", "pending")]
        assert not link.asked  # reading sends nothing

    run(steps)


def test_phone_send_draft_goes_through_the_gate():
    """At "task" the gate asks and the signed command's fingerprint is the yes; at "free" the phone's countdown is
    the fingerprint too. Either way it is a normal whatsapp.send, and an unsigned or changed call sends nothing."""
    async def steps(conv, link, commands):
        whatsapp_reply.offer(GROUPS)
        draft = {"index": 1, "group": "Tech Wing", "reply": "Done by tonight."}
        with pytest.raises(PermissionError):  # a plain phone request is never enough
            await commands.cmd_whatsapp_send_draft(draft, "remote:abc")
        with pytest.raises(ValueError, match="changed"):  # the list moved on since the phone fetched it
            await commands.cmd_whatsapp_send_draft({**draft, "reply": "Something else."}, "signed:abc")
        assert not link.asked
        done = await commands.cmd_whatsapp_send_draft(draft, "signed:abc")
        assert done == {"message": "Sent to Tech Wing."}
        assert link.asked == [("send", {"group": "Tech Wing", "text": "Done by tonight.",
                                       "reply_to": "false_x_2"})]
        assert [s["text"] for s in wa_actions.sent_today()] == ["Done by tonight."]
        # the other draft is now first in the list, and the old place 1 is gone
        assert [d["reply"] for d in whatsapp_reply.waiting_drafts()] == ["At 5."]
        with pytest.raises(ValueError, match="isn't waiting"):
            await commands.cmd_whatsapp_send_draft(draft, "signed:abc")

    run(steps, level="task")

    async def free(conv, link, commands):
        whatsapp_reply.offer(GROUPS)
        events = []
        conv.gate.publish = lambda event, **data: events.append((event, data))
        await commands.cmd_whatsapp_send_draft({"index": 0, "group": EVENTS, "reply": "At 5."}, "signed:abc")
        confirm = [data for event, data in events if event == "confirm"]
        assert confirm and confirm[0]["fingerprint"] is True  # the countdown became the fingerprint
        assert link.asked[0][1]["text"] == "At 5."

    run(free, level="free")


def test_phone_cancel_later():
    first = later.add("Tech Wing", "We start at 6", 4_000_000_000.0)
    second = later.add(EVENTS, "See you at 9", 4_000_000_100.0)

    async def steps(conv, link, commands):
        with pytest.raises(PermissionError):
            await commands.cmd_whatsapp_cancel_later({"id": first["id"]}, "remote:abc")
        with pytest.raises(ValueError):  # an id only: never "all" or "next" from a screen
            await commands.cmd_whatsapp_cancel_later({"id": "all"}, "signed:abc")
        assert len(later.pending()) == 2
        assert await commands.cmd_whatsapp_cancel_later({"id": first["id"]}, "signed:abc") == {"message": "Cancelled."}
        assert [e["id"] for e in later.pending()] == [second["id"]]
        with pytest.raises(ValueError):
            await commands.cmd_whatsapp_cancel_later({"id": first["id"]}, "signed:abc")  # already gone

    run(steps)


def test_send_one_moves_the_reply_loop_on():
    """A draft sent (or skipped) from the list is not offered again by the spoken loop, and the loop ends when
    nothing is left."""
    async def steps(conv, link, commands):
        said = whatsapp_reply.offer(GROUPS)
        assert "2 replies" in said
        out = await whatsapp_reply.send_one(conv, 0, "remote:abc", signed=True, group=EVENTS, reply="At 5.")
        assert out == "Sent to Events Team." and whatsapp_reply.STATE["sent"] == 1
        assert "1 reply ready" in whatsapp_reply.plain_offer() and "At 5." not in whatsapp_reply.plain_offer()
        assert await whatsapp_reply.handle(conv, "yes", "voice")  # the spoken yes is for the one left
        assert conv.said[-1] == 'Send all 1? to Tech Wing: "Done by tonight."? Say yes or no.'  # only the one left
        assert [a.args["text"] for p in conv.gate.pending.values() for a in p.actions] == ["Done by tonight."]
        assert [ask[1]["text"] for ask in link.asked] == ["At 5."]

    run(steps)

    async def skipping(conv, link, commands):
        wa_actions.SENT.clear()  # (the first run's send is today's, and its message counts as answered)
        whatsapp_reply.offer(GROUPS[:1])
        assert whatsapp_reply.skip_one(0, EVENTS, "At 5.") == "Skipped."
        assert not whatsapp_reply.STATE and not link.asked  # nothing left: the loop is over, nothing sent

    run(skipping)
