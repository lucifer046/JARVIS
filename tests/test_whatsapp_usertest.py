"""The two daemon commands behind the usertest's --react-test and --poll (v1.46 part 14).

Every name is made up. The extension is a FakeLink; nothing touches WhatsApp or the real ~/.jarvis.
"""

import asyncio
import json
import time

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


def test_the_replay_finds_the_moments_and_what_was_answered():
    """D327: the replay usertest replays each point where others wrote and then you or Jarvis answered (and the
    end, where nobody has yet); your answer's quote names the message it answered, else the last one before it."""
    from usertests import whatsapp_replay

    def line(n, text, sender="Asha", mine=False, quoted="", jarvis=False):
        return {"id": f"false_x_{n}", "from_me": mine, "sender": "Rekha" if mine else sender, "text": text,
                "quoted": quoted, "time": "", "type": "text", "jarvis": jarvis}

    chat = [line(1, "kal meeting?"), line(2, "haan 5 baje", sender="Ravi"), line(3, "ok", mine=True,
            quoted="Asha\nkal meeting?"), line(4, "great"), line(5, "haha", mine=True, jarvis=True), line(6, "lol")]
    found = whatsapp_replay.moments(chat)
    assert [(m["start"], m["end"]) for m in found] == [(0, 2), (3, 4), (5, 6)]
    assert found[0]["answer"]["id"] == "false_x_3" and found[-1]["answer"] is None
    assert whatsapp_replay.answered_id(chat, found[0]) == "false_x_1"  # quoted: the question, not the last line
    assert whatsapp_replay.answered_id(chat, found[1]) == "false_x_4"
    assert whatsapp_replay.short(chat[4]) == "JARVIS: haha" and whatsapp_replay.short(None).startswith("(nobody")
    chat[2]["quoted"] = "Neha\na wish from before the saved messages"  # older than the 50: not scored
    assert whatsapp_replay.answered_id(chat, found[0]) is None
    assert whatsapp_replay.judge({"messages": chat}, found[0], {"items": []})["kind"] == "you, an older message"


def test_a_group_saved_twice_is_replayed_once(monkeypatch, tmp_path):
    """A group saved again (the owner, 12-19, after the first save) is replayed once, from its newest save."""
    from usertests import whatsapp_replay

    monkeypatch.setattr(whatsapp_replay, "folder", lambda: tmp_path)
    for name, at, n in (("a-1", 1.0, 3), ("a-2", 2.0, 5), ("b-1", 1.5, 1)):
        group = "Events Team" if name.startswith("a") else "Tech Wing"
        (tmp_path / f"{name}.json").write_text(json.dumps({"group": group, "saved_at": at, "messages": [{}] * n}))
    kept = whatsapp_replay.cases()
    assert [(c["group"], len(c["messages"])) for c in kept] == [("Tech Wing", 1), ("Events Team", 5)]


def test_a_save_after_a_restart_keeps_jarvis_lines_marked(monkeypatch, tmp_path):
    """12-19: Jarvis restarted (its memory of today's sends empty), and a new save marked none of its replies, so the
    replay counted them as the owner's. A save now keeps the marks an earlier save of the group made."""
    from usertests import whatsapp_replay

    monkeypatch.setattr(whatsapp_replay, "folder", lambda: tmp_path)
    earlier = [{"id": "true_x_1", "from_me": True, "text": "haha sahi h", "jarvis": True}]
    (tmp_path / "abc-1.json").write_text(json.dumps({"group": "Events Team", "saved_at": 1, "messages": earlier}))
    again = [{"id": "true_x_1", "from_me": True, "text": "haha sahi h"}, {"id": "true_x_2", "from_me": True,
                                                                        "text": "mine"}]
    whatsapp_replay.mark(again, set(), "abc")
    assert [m["jarvis"] for m in again] == [True, False]


def test_the_replay_scores_one_run_of_a_moment():
    """D327: each run of a moment is scored on its own (answered your message, asked you, replies, held), so
    several runs can be counted: one run is noisy."""
    from usertests import whatsapp_replay

    def line(n, text, mine=False):
        return {"id": f"false_x_{n}", "from_me": mine, "sender": "Rekha" if mine else "Asha", "text": text,
                "quoted": "", "time": "", "type": "text"}

    case = {"messages": [line(1, "thanks everyone!"), line(2, "welcome", mine=True)]}
    moment = whatsapp_replay.moments(case["messages"])[0]
    reply = {"message_id": "false_x_1", "category": "can_answer", "draft": "welcome 😄", "react": "",
             "sender": "Asha"}
    hit = whatsapp_replay.judge(case, moment, {"items": [reply]})
    miss = whatsapp_replay.judge(case, moment, {"items": []})
    assert (hit["kind"], hit["hit"], hit["did"]) == ("you", True, 'reply to Asha: "welcome 😄"')
    assert (miss["hit"], miss["did"]) == (False, "nothing")
    # the reader's "today" is the moment's own time, not now
    assert time.strftime("%d/%m %H:%M", time.localtime(whatsapp_replay.when({"time": "18:15, 16/11/2026"}))) \
        == "16/11 18:15"
    assert whatsapp_replay.when({"time": "yesterday"}) == 0

