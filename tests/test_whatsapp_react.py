"""Reactions to a WhatsApp message (v1.46 part 7, D313): whatsapp.react through the gate, by voice and from auto mode.

Every name is made up. The extension is replaced by ReactLink; nothing touches WhatsApp or the real ~/.jarvis.
"""

import asyncio
import json
import logging
import time

import pytest

from jarvis.actions import registry, whatsapp_chat
from jarvis.actions import whatsapp as wa_actions
from jarvis.actions.registry import Action
from jarvis.core import config
from jarvis.services import whatsapp_auto, whatsapp_direct, whatsapp_sort
from jarvis.whatsapp import community
from tests.test_whatsapp_modes import NOW, sorted_item
from tests.test_whatsapp_reply import EVENTS, Conv, FakeLink


class ReactLink(FakeLink):
    """The extension: answers react like the real one (and records it)."""

    async def request(self, cmd, args=None, timeout=0, test=False):
        if cmd == "react":
            self.asked.append((cmd, dict(args or {})))
            return {"id": args["message"], "emoji": args["emoji"], "reacted": not args.get("remove")}
        return await super().request(cmd, args, timeout, test)


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    """Demo community, no sends or reactions yet, never quiet hours."""
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Tech Wing"}])
    wa_actions.SENT.clear()
    whatsapp_chat.REACTED.clear()
    monkeypatch.setattr(community, "in_quiet_hours", lambda settings, hour, minute: False)
    yield
    wa_actions.SENT.clear()
    whatsapp_chat.REACTED.clear()


def react_args(**changes) -> dict:
    """A reaction that meets every auto limit, with some arguments changed."""
    return {"group": EVENTS, "message": "false_x_1", "emoji": "👍", "sender": "Asha", "auto": True,
            "message_time": NOW, "message_text": "The posters are done", "confidence": 0.95, **changes}


def go(steps):
    """Run an async test body with a ReactLink wired into the WhatsApp actions."""
    async def body():
        conv, link = Conv(), ReactLink()
        wa_actions.use(link, asyncio.get_running_loop())
        await steps(conv, link)
    return asyncio.run(body())


def test_the_spec_is_registered_with_an_undo():
    spec = registry.get("whatsapp.react")
    assert spec.risk == "floor" and spec.undo is not None
    assert whatsapp_chat.REACTIONS == ("👍", "❤️", "😂", "🙏")  # F490: the quick picker's only


def test_react_refuses_an_emoji_not_in_the_list():
    """Nothing is asked and nothing reaches the extension for an emoji outside the short list."""
    async def steps(conv, link):
        for emoji in ("🔥", "", "thumbs up"):
            outcome = await conv.gate.submit(Action("whatsapp.react", react_args(emoji=emoji, auto=False), "voice"))
            assert outcome.status == "failed" and "isn't one I react with" in outcome.message, outcome
        assert not link.asked

    go(steps)


def test_react_in_a_read_group_asks_first():
    """Like a send: the group is in `read` (or `draft`), so the gate asks with a read-back; the yes runs it."""
    async def steps(conv, link):
        config.set_value("safety.level", "task")
        community.set_mode(EVENTS, "read")
        outcome = await conv.gate.submit(Action("whatsapp.react", react_args(auto=False), "voice"))
        assert outcome.status == "asked" and not link.asked
        assert "eact with 👍 to Asha's message in Events Team" in outcome.message
        done = await conv.gate.answer(outcome.token, True, "voice")
        assert done[0].status == "done"
        assert link.asked == [("react", {"group": EVENTS, "message": "false_x_1", "emoji": "👍"})]
        assert whatsapp_chat.REACTED[-1]["emoji"] == "👍"

    go(steps)


def test_a_reaction_to_a_switched_off_group_is_refused():
    async def steps(conv, link):
        community.set_mode(EVENTS, "off")
        outcome = await conv.gate.submit(Action("whatsapp.react", react_args(auto=False), "voice"))
        assert outcome.status == "failed" and not link.asked, outcome

    go(steps)


def test_an_auto_reaction_follows_every_auto_limit_except_length():
    """`change` (no question) only within the limits of an auto send; length is no limit for one emoji."""
    community.set_mode(EVENTS, "auto")
    assert whatsapp_chat.auto_refusal(react_args()) == ""
    assert whatsapp_chat.react_risk(react_args()) == "change"
    old = time.strftime("%H:%M, %d/%m/%Y", time.localtime(time.time() - 7 * 3600))
    refused = {"age": react_args(message_time=old), "not auto": react_args(group="Tech Wing")}
    for why, args in refused.items():
        assert whatsapp_chat.auto_refusal(args), why
        assert whatsapp_chat.react_risk(args) == "floor", why
    # D324: paused, the sorter decides these (how sure it is, and the always-ask topics)
    assert whatsapp_chat.auto_refusal(react_args(confidence=0.5)) == ""
    assert whatsapp_chat.auto_refusal(react_args(message_text="The exam marks are out")) == ""
    settings = community.load()
    settings["people"] = [{"name": "asha", "rule": "ask"}]
    community.save(settings)
    assert "that person" in whatsapp_chat.auto_refusal(react_args())
    settings["people"] = []
    community.save(settings)
    per_hour = community.load()["limits"]["per_hour"]
    whatsapp_chat.REACTED.extend({"at": time.time(), "auto": True} for _ in range(per_hour))
    assert "per hour" in whatsapp_chat.auto_refusal(react_args())
    # a person asking by voice is never "auto": it always asks
    assert whatsapp_chat.react_risk(react_args(auto=False)) == "floor"


def test_undo_removes_the_reaction():
    """"Undo that" after a reaction asks the extension to take that emoji back."""
    async def steps(conv, link):
        community.set_mode(EVENTS, "auto")
        config.set_value("safety.level", "free")
        outcome = await conv.gate.submit(Action("whatsapp.react", react_args(), "whatsapp"))
        assert outcome.status == "done" and not conv.gate.pending, outcome
        undone = await conv.gate.undo()
        assert undone, "nothing to undo"
        assert link.asked[-1] == ("react", {"group": EVENTS, "message": "false_x_1", "emoji": "👍", "remove": True})
        assert not whatsapp_chat.REACTED

    go(steps)


def test_auto_acknowledgement_goes_out_as_a_reaction():
    """An item the sorter marked with a reaction (a pure thanks) is sent as a reaction, not a text reply, and the
    report says so; an item whose limit is not met stays untouched."""
    community.set_mode(EVENTS, "auto")
    thanks = {**sorted_item(1, "can_answer", "Asha", "Thanks!", text="Thanks, noted"), "react": "👍"}
    old = time.strftime("%H:%M, %d/%m/%Y", time.localtime(time.time() - 7 * 3600))  # past max_age_hours (6)
    late = {**sorted_item(2, "can_answer", "Ravi", "Welcome!", text="Thanks", when=old), "react": "🙏"}
    groups = [{"name": EVENTS, "items": [thanks, late]}]

    async def steps(conv, link):
        said = []

        async def say(line):
            said.append(line)

        assert await whatsapp_auto.run(conv, groups, say) == 1
        assert link.asked == [("react", {"group": EVENTS, "message": "false_x_1", "emoji": "👍"})]
        assert thanks["sent"] and not late.get("sent") and not conv.gate.pending
        assert said == ["I replied with 👍 to Asha in Events Team. Say undo that to take the last one back."], said
        assert not wa_actions.SENT  # a reaction is not a send

    go(steps)


def test_the_sorter_keeps_only_listed_reactions():
    """The sorter's answer is untrusted: an emoji outside the list is dropped (the item stays an ordinary one)."""
    ids = {"m1": {"id": "false_x_1", "sender": "Asha", "text": "thanks"},
           "m2": {"id": "false_x_2", "sender": "Ravi", "text": "ok"}}
    answer = json.dumps({"summary": "s", "items": [
        {"id": "m1", "category": "can_answer", "react": "👍", "draft_reply": "", "confidence": 0.9},
        {"id": "m2", "category": "can_answer", "react": "🔥", "draft_reply": "Noted.", "confidence": 0.9}]})
    items = whatsapp_sort.parse_sorting(answer, ids)["items"]
    assert [i["react"] for i in items] == ["👍", ""]
    assert "react" in whatsapp_sort.SORT_SYSTEM


def test_react_by_voice_finds_the_message_like_a_reply():
    """Claude's op react: who the message is from (and which group) picks the message of the last check; the gate
    reads it back and asks."""
    groups = [{"name": EVENTS, "items": [sorted_item(1, "fyi", "Asha", text="The posters are done")]}]

    async def steps(conv, link):
        config.set_value("safety.level", "task")
        text, failed = await whatsapp_direct.react(conv, {"to": "asha", "emoji": "👍"}, groups, "claude")
        assert not failed and text.startswith("NOT DONE YET") and "eact with 👍 to Asha's message in" in text, text
        assert not link.asked
        await conv.answer(True, "voice")
        assert link.asked[-1] == ("react", {"group": EVENTS, "message": "false_x_1", "emoji": "👍"})
        # a word for an emoji, an emoji not in the list, and no message to react to
        text, failed = await whatsapp_direct.react(conv, {"to": "asha", "emoji": "thumbs up"}, groups, "claude")
        assert not failed and "eact with 👍" in text
        text, failed = await whatsapp_direct.react(conv, {"to": "asha", "emoji": "🔥"}, groups, "claude")
        assert failed and "👍, ❤️" in text
        text, failed = await whatsapp_direct.react(conv, {"group": "events", "emoji": "👍"}, groups, "claude")
        assert failed and "Who wrote the message" in text

    go(steps)


def test_a_shared_hourly_budget_for_sends_and_reactions():
    """R15: auto sends and auto reactions together never pass per_hour an hour, in either direction."""
    community.set_mode(EVENTS, "auto")
    per_hour = community.load()["limits"]["per_hour"]
    wa_actions.SENT.extend({"at": time.time(), "auto": True, "deleted": False} for _ in range(per_hour))
    assert "per hour" in whatsapp_chat.auto_refusal(react_args())
    wa_actions.SENT.clear()
    whatsapp_chat.REACTED.extend({"at": time.time(), "auto": True} for _ in range(per_hour))
    assert "per hour" in wa_actions.auto_refusal({**react_args(), "text": "At 5 pm."})


def test_a_reaction_item_in_a_draft_group_is_offered_as_its_draft_and_not_counted_alone():
    """R16: in a draft group nothing is reacted; the acknowledgement's draft is offered as usual. A reaction with no
    draft is counted in "I can answer N myself" only in an auto group."""
    from jarvis.services import whatsapp_reply
    community.set_mode(EVENTS, "draft")
    with_draft = {**sorted_item(1, "can_answer", "Asha", "Thanks!", text="Thanks, noted"), "react": "👍"}
    only = {**sorted_item(2, "can_answer", "Ravi", text="ok"), "react": "🙏"}

    async def steps(conv, link):
        async def say(line):
            pass

        groups = [{"name": EVENTS, "label": "group 1", "new": 2, "sorted": True, "items": [with_draft, only]}]
        assert await whatsapp_auto.run(conv, groups, say) == 0 and not link.asked
        assert "I can answer 1 myself" in whatsapp_sort.digest(groups)
        assert '"Thanks!"' in whatsapp_reply.offer(groups)
        community.set_mode(EVENTS, "auto")
        assert "I can answer 2 myself" in whatsapp_sort.digest(groups)

    go(steps)


class PickerLink(ReactLink):
    """The extension when WhatsApp's quick picker hasn't the emoji (F480): a reaction fails, a send works."""

    async def request(self, cmd, args=None, timeout=0, test=False):
        if cmd == "react":
            self.asked.append((cmd, dict(args or {})))
            raise RuntimeError("I couldn't find that emoji in WhatsApp's reaction picker")
        return await super().request(cmd, args, timeout, test)


def test_a_failed_reaction_sends_the_written_reply_instead(caplog):
    """F480: the reaction fails in WhatsApp, so the item's written reply goes as a send and the report quotes it;
    an item with a reaction only says the failure; one with nothing to send is logged, not skipped in silence (F481)."""
    community.set_mode(EVENTS, "auto")
    both = {**sorted_item(1, "can_answer", "Asha", "Congrats!", text="We won the quiz"), "react": "❤️"}
    only = {**sorted_item(2, "can_answer", "Ravi", text="haha"), "react": "😂"}
    nothing = sorted_item(3, "can_answer", "Meera", "", text="hello")
    groups = [{"name": EVENTS, "items": [both, only, nothing]}]

    async def body():
        conv, link, said = Conv(), PickerLink(), []
        wa_actions.use(link, asyncio.get_running_loop())

        async def say(line):
            said.append(line)

        assert await whatsapp_auto.run(conv, groups, say) == 1
        assert [cmd for cmd, _ in link.asked] == ["react", "send", "react"], link.asked
        assert both["sent"] and not only.get("sent") and not nothing.get("sent")
        assert "I couldn't find that emoji" in said[0] and len(said) == 2, said
        assert said[-1] == 'I replied to Asha in Events Team: "Congrats!". Say undo that to take the last one back.'

    with caplog.at_level(logging.INFO, logger="jarvis.whatsapp"):
        asyncio.run(body())
    assert "❤️ reaction failed" in caplog.text and "no reply was written" in caplog.text, caplog.text
