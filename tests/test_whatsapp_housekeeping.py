"""Housekeeping on a WhatsApp chat (v1.46 part 10, D313): mute, pin, archive and mark read through the gate, each with
an undo, the archive rule (a checked group is never archived) and the boundary.

Every name is made up. The extension is replaced by ChatLink; nothing touches WhatsApp or the real ~/.jarvis.
"""

import asyncio

import pytest

from jarvis.actions import registry
from jarvis.actions import whatsapp as wa_actions
from jarvis.actions.registry import Action
from jarvis.core import config
from jarvis.whatsapp import channel, community
from tests.test_whatsapp_reply import EVENTS, Conv, FakeLink


class ChatLink(FakeLink):
    """The extension: answers `chat` like the real one (and records it)."""

    allowed_sent = 0

    async def send_allowed(self):
        """D315: the daemon tells the extension which groups are archived after a flag changes."""
        self.allowed_sent += 1

    async def request(self, cmd, args=None, timeout=0, test=False):
        if cmd == "chat":
            self.asked.append((cmd, dict(args or {})))
            return {"group": args["group"], "do": args["do"], "done": True}
        return await super().request(cmd, args, timeout, test)


@pytest.fixture(autouse=True)
def fresh_state():
    """Demo community with two groups in `read`; the safety level at free (a `change` action runs at once)."""
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Tech Wing"}])
    config.set_value("safety.level", "free")


def go(steps):
    """Run an async test body with a ChatLink wired into the WhatsApp actions."""
    async def body():
        conv, link = Conv(), ChatLink()
        wa_actions.use(link, asyncio.get_running_loop())
        await steps(conv, link)
    return asyncio.run(body())


def test_the_four_specs_are_change_with_an_undo():
    for kind in ("whatsapp.mute", "whatsapp.pin", "whatsapp.archive", "whatsapp.mark_read"):
        spec = registry.get(kind)
        assert spec.risk == "change" and spec.undo is not None, kind


def test_archive_refused_for_a_checked_group_in_no_community_only():
    """D315: a community group is looked for in Archived, so it may be archived in any mode (and the daemon notes it is
    archived, and tells the extension). A group in no community is not looked for there: read, draft or auto it is
    refused with its reason; switched off it is allowed."""
    async def steps(conv, link):
        community.add_groups([{"name": "Study Circle"}])
        for mode in ("read", "draft", "auto"):
            community.set_mode("Study Circle", mode)
            outcome = await conv.gate.submit(Action("whatsapp.archive", {"group": "Study Circle", "on": True}, "voice"))
            assert outcome.status == "failed", outcome
            assert "Switch Study Circle off first: I don't check archived groups outside a community" in outcome.message
        assert not link.asked
        community.set_mode("Study Circle", "off")
        outcome = await conv.gate.submit(Action("whatsapp.archive", {"group": "Study Circle", "on": True}, "voice"))
        assert outcome.status == "done" and link.asked == [("chat", {"group": "Study Circle", "do": "archive"})]
        assert [g["archived"] for g in community.load()["groups"] if g["name"] == "Study Circle"] == [False]
        # a community group, in each mode: archived, remembered as archived, the extension told
        for mode in ("read", "draft", "auto"):
            community.set_mode(EVENTS, mode)
            outcome = await conv.gate.submit(Action("whatsapp.archive", {"group": EVENTS, "on": True}, "voice"))
            assert outcome.status == "done" and link.asked[-1] == ("chat", {"group": EVENTS, "do": "archive"}), outcome
            await asyncio.sleep(0.05)
            assert [g["archived"] for g in community.load()["groups"] if g["name"] == EVENTS] == [True]
            outcome = await conv.gate.submit(Action("whatsapp.archive", {"group": EVENTS, "on": False}, "voice"))
            assert outcome.status == "done" and link.asked[-1][1]["do"] == "unarchive", outcome
            assert [g["archived"] for g in community.load()["groups"] if g["name"] == EVENTS] == [False]
        assert link.allowed_sent >= 3  # the extension is told each time the flag changed

    go(steps)


def test_undo_after_mute_unmutes():
    """"Undo that" after a mute asks the extension to unmute; each of the four undoes its own kind."""
    async def steps(conv, link):
        outcome = await conv.gate.submit(Action("whatsapp.mute", {"group": EVENTS, "on": True, "hours": 8}, "voice"))
        assert outcome.status == "done" and not conv.gate.pending, outcome
        assert link.asked[-1] == ("chat", {"group": EVENTS, "do": "mute", "hours": 8})
        assert await conv.gate.undo()
        assert link.asked[-1] == ("chat", {"group": EVENTS, "do": "unmute"})
        for kind, on, then in (("pin", True, "unpin"), ("mark_read", False, "read")):
            await conv.gate.submit(Action(f"whatsapp.{kind}", {"group": EVENTS, "on": on}, "voice"))
            assert await conv.gate.undo()
            assert link.asked[-1][1]["do"] == then, kind
        community.set_mode(EVENTS, "off")
        await conv.gate.submit(Action("whatsapp.archive", {"group": EVENTS, "on": True}, "voice"))
        assert await conv.gate.undo()
        assert link.asked[-1][1]["do"] == "unarchive"

    go(steps)


def test_housekeeping_outside_the_boundary_is_refused():
    """A chat that is not confirmed never reaches the extension (the gate's check, and the channel's own), and a
    confirmed group that is switched off still counts as inside (that is how it is archived and brought back)."""
    async def steps(conv, link):
        for kind in ("mute", "pin", "archive", "mark_read"):
            outcome = await conv.gate.submit(Action(f"whatsapp.{kind}", {"group": "Family", "on": True}, "voice"))
            assert outcome.status == "failed" and "isn't one of your chats" in outcome.message, (kind, outcome)
        assert not link.asked
        wrong = await conv.gate.submit(Action("whatsapp.mute", {"group": EVENTS, "on": True, "hours": 3}, "voice"))
        assert wrong.status == "failed" and "8 hours, 1 week or always" in wrong.message, wrong
        community.set_mode("Tech Wing", "off")
        outcome = await conv.gate.submit(Action("whatsapp.pin", {"group": "Tech Wing", "on": True}, "voice"))
        assert outcome.status == "done", outcome
        with pytest.raises(community.Outside):
            await channel.Channel().request("chat", {"group": "Family", "do": "pin"})
        with pytest.raises(community.Outside):  # a group name that is only a look-alike
            await channel.Channel().request("chat", {"group": EVENTS + " ", "do": "pin"})

    go(steps)


def test_claudes_op_chat_finds_the_group_and_says_a_refusal():
    """Claude's op chat names a group by words (a switched-off one too), maps `do` to the right action, and the
    archive rule's words come back for Claude to say; an unknown `do` or an unknown group does nothing."""
    from jarvis.services import whatsapp_direct

    async def steps(conv, link):
        community.add_groups([{"name": "Study Circle"}])  # in no community: checks don't look in Archived (D315)
        text, failed = await whatsapp_direct.housekeeping(conv, {"group": "study circle", "do": "archive"}, "claude")
        assert failed and "Switch Study Circle off first" in text, text
        community.set_mode("Study Circle", "off")
        text, failed = await whatsapp_direct.housekeeping(conv, {"group": "study circle", "do": "archive"}, "claude")
        assert not failed and link.asked == [("chat", {"group": "Study Circle", "do": "archive"})], (text, link.asked)
        text, failed = await whatsapp_direct.housekeeping(conv, {"group": "events team", "do": "unmute"}, "claude")
        assert not failed and link.asked[-1][1]["do"] == "unmute", text
        for bad in ({"group": "events team", "do": "delete"}, {"group": "nobody", "do": "pin"}):
            _, failed = await whatsapp_direct.housekeeping(conv, bad, "claude")
            assert failed
        assert len(link.asked) == 2

    go(steps)


def test_undoing_an_unmute_mutes_again_with_a_length():
    """Undo of `on=False` is a mute, and WhatsApp needs a length for it (8 hours): never a request without one."""
    async def steps(conv, link):
        outcome = await conv.gate.submit(Action("whatsapp.mute", {"group": EVENTS, "on": False}, "voice"))
        assert outcome.status == "done", outcome
        assert await conv.gate.undo()
        assert link.asked[-1] == ("chat", {"group": EVENTS, "do": "mute", "hours": 8})

    go(steps)


def test_an_unconfirmed_change_is_said_so():
    """When the extension did it but could not see it on the list, the words say that, never a plain "done"."""
    async def steps(conv, link):
        async def unseen(cmd, args=None, timeout=0, test=False):
            link.asked.append((cmd, dict(args or {})))
            return {"done": True, "confirmed": False}
        link.request = unseen
        outcome = await conv.gate.submit(Action("whatsapp.pin", {"group": EVENTS, "on": True}, "voice"))
        assert outcome.status == "done" and "couldn't confirm it on WhatsApp's list" in outcome.message, outcome

    go(steps)


def test_the_worker_forwards_every_field_the_daemon_allows():
    """The extension's worker rebuilds `allowed` from the daemon's "allow" message: a field it drops (`listed`) is
    refused by the page, so every key the channel sends must be named in worker.js."""
    import json
    from pathlib import Path

    sent = []

    class Writer:
        def write(self, data):
            sent.append(json.loads(data))

        async def drain(self):
            pass

    async def body():
        link = channel.Channel()
        link.writer = Writer()
        Writer.is_closing = lambda self: False
        await link.send_allowed()

    asyncio.run(body())
    worker = (Path(__file__).parent.parent / "extension" / "jarvis-whatsapp" / "worker.js").read_text()
    for key in sent[0]["args"]:
        assert f"message.args.{key}" in worker, f"worker.js drops allowed.{key}"
