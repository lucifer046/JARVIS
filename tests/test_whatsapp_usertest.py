"""The two daemon commands behind the usertest's --react-test and --poll (v1.46 part 14).

Every name is made up. The extension is a FakeLink; nothing touches WhatsApp or the real ~/.jarvis.
"""

import asyncio

from jarvis.core import config
from jarvis.ipc import whatsapp_commands
from jarvis.services import whatsapp_track
from jarvis.whatsapp import community
from tests.test_whatsapp_reply import EVENTS, Conv, FakeLink

TEST_CHAT = "Rahul (me)"


class ReactLink(FakeLink):
    """FakeLink that also answers react: records whether each call was for the test chat."""

    async def request(self, cmd, args=None, timeout=0, test=False):
        if cmd == "react":
            self.asked.append((cmd, dict(args or {}), test))
            return {"id": args["message"], "emoji": args["emoji"], "reacted": True}
        return await super().request(cmd, args, timeout, test)


def commands_with(link) -> whatsapp_commands.WhatsAppCommands:
    """The command class with a fake conversation and extension link."""
    commands = whatsapp_commands.WhatsAppCommands()
    commands.conv, commands.whatsapp = Conv(), link
    return commands


def test_react_test_asks_first_then_reacts_and_takes_it_back_in_the_test_chat_only():
    """Nothing is reacted before the yes; then one add and one remove, both on the owner's test chat."""
    community.confirm("Demo Council", [{"name": EVENTS}])
    settings = community.load()
    settings["test_chat"] = TEST_CHAT
    community.save(settings)
    config.set_value("safety.level", "task")

    async def go():
        link = ReactLink()
        link.newest_own = {"found": True, "id": "true_x_7", "text": "hi", "time": "10:00"}
        commands = commands_with(link)
        asked = await commands.cmd_whatsapp_test({"op": "react", "emoji": "👍"}, "cli")
        assert asked["status"] == "asked" and not any(c[0] == "react" for c in link.asked)
        outcomes = await commands.conv.gate.answer(asked["token"], True, "cli")
        return link, outcomes

    link, outcomes = asyncio.run(go())
    reacts = [c for c in link.asked if c[0] == "react"]
    assert [(c[1].get("remove", False), c[2]) for c in reacts] == [(False, True), (True, True)]
    assert all(c[1]["group"] == TEST_CHAT and c[1]["message"] == "true_x_7" for c in reacts)
    assert "took it back" in outcomes[0].message


def test_react_test_refuses_an_emoji_outside_the_short_list():
    """The same list as every reaction: anything else is an error before any question."""
    community.confirm("Demo Council", [{"name": EVENTS}])
    commands = commands_with(ReactLink())
    try:
        asyncio.run(commands.cmd_whatsapp_test({"op": "react", "emoji": "💀"}, "cli"))
    except ValueError:
        return
    raise AssertionError("an emoji outside the list was accepted")


def test_poll_command_reads_and_asks_nothing(monkeypatch):
    """--poll: the counts and the silent members come back from the reading helpers; no gate question."""
    community.confirm("Demo Council", [{"name": EVENTS}])
    seen = []

    async def fake(conv, given, busy):
        seen.append((given["op"], given["group"]))
        return ("Saturday 12, Sunday 5" if given["op"] == "poll" else "3 haven't answered"), False

    monkeypatch.setattr(whatsapp_track, "poll_op", fake)
    commands = commands_with(FakeLink())
    answer = asyncio.run(commands.cmd_whatsapp_poll({"group": EVENTS}, "cli"))
    assert answer == {"poll": "Saturday 12, Sunday 5", "silent": "3 haven't answered"}
    assert seen == [("poll", EVENTS), ("unanswered", EVENTS)] and not commands.conv.gate.pending


def test_the_poll_command_leaves_the_page_to_a_running_check(monkeypatch):
    """M4: while a WhatsApp check owns the page the usertest's poll is told to wait (busy is passed on)."""
    from jarvis.services import whatsapp, whatsapp_track

    seen = []

    async def fake(conv, given, busy):
        seen.append(busy)
        return "busy" if busy else "ok", busy

    monkeypatch.setattr(whatsapp_track, "poll_op", fake)
    monkeypatch.setattr(whatsapp, "running", lambda: True)
    asyncio.run(commands_with(FakeLink()).cmd_whatsapp_poll({"group": EVENTS}, "cli"))
    assert seen == [True, True]


def test_the_send_draft_log_does_not_claim_a_send(monkeypatch, caplog):
    """M6: a waiting reply the gate asked about, denied or failed is not logged as sent."""
    import logging

    from jarvis.services import whatsapp_reply

    async def refused(*args, **kwargs):
        return "Okay, I won't."

    monkeypatch.setattr(whatsapp_reply, "send_one", refused)
    with caplog.at_level(logging.INFO):
        asyncio.run(commands_with(FakeLink()).cmd_whatsapp_send_draft({"index": 0}, "cli"))
    assert "was sent" not in caplog.text and "safety gate" in caplog.text
