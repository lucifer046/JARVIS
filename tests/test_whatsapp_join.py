"""Joining in (D319): Jarvis takes part in a group's live conversation now and then, by the owner's topic rules.

Every name here is made up (whatsapp.md §5). No test touches WhatsApp or Claude: a fake Haiku and made-up messages.
"""

import asyncio
import json
from datetime import datetime, timedelta

import pytest

from jarvis.brain import orchestrator
from jarvis.services import whatsapp, whatsapp_auto, whatsapp_join
from jarvis.whatsapp import community
from tests.test_whatsapp_flows import FakeLink, setup_groups

GROUP = "Tech Wing"


def said(n: int, text: str, minutes_ago: float = 2, sender: str = "Asha", mine: bool = False) -> dict:
    """A made-up message, this many minutes ago."""
    when = (datetime.now() - timedelta(minutes=minutes_ago)).strftime("%H:%M, %d/%m/%Y")
    return {"id": f"false_j_{n}", "from_me": mine, "sender": "Me" if mine else sender, "time": when, "text": text,
            "quoted": "", "type": "text"}


@pytest.fixture(autouse=True)
def join_on():
    """Tech Wing in Auto with Join in on; nothing joined or warned yet."""
    setup_groups()
    community.set_mode(GROUP, "auto")
    community.set_join(GROUP, True)
    whatsapp_join.STATE.update(joined={}, day="", today=0, warned={})
    whatsapp.FAILED.clear()


def haiku(monkeypatch, answer: dict) -> list[tuple[str, str]]:
    """Haiku, faked: always this answer. Returns what it was sent."""
    sent = []

    async def ask(system, text):
        sent.append((system, text))
        return json.dumps(answer)

    monkeypatch.setattr(orchestrator, "ask_once", ask)
    return sent


def consider(messages: list[dict]) -> dict:
    """whatsapp_join.consider for Tech Wing with the saved settings."""
    return asyncio.run(whatsapp_join.consider(community.load(), GROUP, messages))


def test_join_in_needs_auto_and_its_own_switch():
    """D319: only an Auto group (never the announcements group); leaving Auto ends it; off by default."""
    assert community.load()["join_send"] is False  # suggestions first, by default
    community.set_mode(GROUP, "read")
    assert not next(g for g in community.load()["groups"] if g["name"] == GROUP)["join"]
    with pytest.raises(ValueError, match="only in a group set to Auto"):
        community.set_join(GROUP, True)


def test_a_light_live_chat_gets_a_reply_in_the_owners_style(monkeypatch):
    """Casual talk, live, the owner not in it: one short reply, offered as joining the chat; the request is told the
    owner's style and gets the messages as untrusted data."""
    sent = haiku(monkeypatch, {"topic": "banter", "join": True, "message": "m2", "reply": "haha same yaar",
                               "confidence": 0.9})
    item = consider([said(1, "fest was crazy"), said(2, "best night of the year fr")])
    assert item["draft"] == "haha same yaar" and item["join"] == "banter" and item["category"] == "can_answer"
    assert item["message_id"] == "false_j_2" and "<untrusted" in sent[0][1]
    assert consider([said(3, "anyone up for chai")]) == {}  # one per group every few hours


def test_politics_religion_and_money_are_never_joined_but_told(monkeypatch):
    """The owner (12-17): Jarvis stays out of politics, religion, money and anything offensive, and tells the owner
    the conversation is going on, once per topic and group for a while. Plain words are enough: no request made."""
    sent = haiku(monkeypatch, {"topic": "casual", "join": True, "reply": "lol", "confidence": 0.9})
    item = consider([said(1, "did you see what the minister said"), said(2, "election is rigged bro")])
    assert item["category"] == "needs_you" and "politics conversation" in item["question"] and not item["draft"]
    assert sent == [] and consider([said(3, "vote for anyone but them")]) == {}  # told once
    haiku(monkeypatch, {"topic": "offensive", "join": True, "reply": "lol", "confidence": 0.9})
    assert "offensive conversation" in consider([said(4, "you are such a ...")])["question"]


def test_general_gossip_yes_gossip_about_someone_no(monkeypatch):
    """The owner: general gossip makes a group active; gossip about a person never. A reply naming anyone in the
    chat is dropped too, whatever the model called it."""
    haiku(monkeypatch, {"topic": "gossip_person", "join": True, "reply": "omg really", "confidence": 0.9})
    assert consider([said(1, "guess who got caught")]) == {}
    haiku(monkeypatch, {"topic": "gossip_general", "join": True, "reply": "Rahul is like that only",
                        "confidence": 0.9})
    assert consider([said(2, "the canteen gossip today", sender="Rahul")]) == {}
    haiku(monkeypatch, {"topic": "gossip_general", "join": True, "reply": "canteen drama never ends 😂",
                        "confidence": 0.9})
    assert consider([said(3, "the canteen gossip today")])["draft"] == "canteen drama never ends 😂"


def test_exams_and_health_get_only_kind_words_never_medicine(monkeypatch):
    """The owner: on exams, marks, health and arguments Jarvis may add good thoughts; never medical advice."""
    sent = haiku(monkeypatch, {"topic": "health", "join": True, "reply": "take a paracetamol and rest",
                               "confidence": 0.9})
    assert consider([said(1, "fever since morning")]) == {}
    assert "never advice on medicine" in sent[0][0]
    haiku(monkeypatch, {"topic": "exams", "join": True, "reply": "all the best guys, you got this",
                        "confidence": 0.9})
    assert consider([said(2, "exam tomorrow i'm so scared")])["join"] == "exams"


def test_only_a_live_conversation_the_owner_isnt_in(monkeypatch):
    """An old conversation, or one the owner wrote in a few minutes ago, is left alone (no request at all)."""
    sent = haiku(monkeypatch, {"topic": "casual", "join": True, "reply": "nice", "confidence": 0.9})
    assert consider([said(1, "hello", minutes_ago=45)]) == {}
    assert consider([said(1, "hello"), said(2, "hii", minutes_ago=5, mine=True)]) == {}
    assert sent == []


def test_offered_first_and_sent_by_itself_only_when_chosen(monkeypatch):
    """By default a join-in is only offered (never sent by auto mode); with join_send on it goes out like an auto
    reply, within every limit; an emoji offered first is offered as a message."""
    haiku(monkeypatch, {"topic": "banter", "join": True, "message": "m1", "emoji": "😂", "confidence": 0.9})
    item = consider([said(1, "that meme 💀")])
    assert item["draft"] == "😂" and item["react"] == ""

    class Gate:
        submitted = []

        async def submit(self, action):
            self.submitted.append(action.kind)
            return type("Outcome", (), {"status": "done", "message": ""})()

    class Conv:
        gate = Gate()

    async def quiet(text):
        return None

    group = {"name": GROUP, "items": [item], "owner_last": ""}
    monkeypatch.setattr(community, "in_quiet_hours", lambda *a: False)
    assert asyncio.run(whatsapp_auto.run(Conv(), [group], quiet)) == 0 and Gate.submitted == []
    community.set_limits({"join_send": True})
    assert asyncio.run(whatsapp_auto.run(Conv(), [group], quiet)) == 1 and Gate.submitted == ["whatsapp.send"]


def test_a_check_adds_the_join_in_to_the_groups_items(monkeypatch):
    """The check reads the group, sorts it and looks for a join-in at the same time; the join-in is one more item."""
    async def ask(system, text):
        if "take part in a WhatsApp group chat" in system:
            return json.dumps({"topic": "casual", "join": True, "message": "m1", "reply": "sounds fun",
                               "confidence": 0.9})
        return json.dumps({"summary": "Plans for the weekend.", "items": []})

    monkeypatch.setattr(orchestrator, "ask_once", ask)
    link = FakeLink({GROUP: 1}, {GROUP: [said(1, "trip this weekend?")]})

    class Conv:
        whatsapp = link

    asyncio.run(whatsapp.check(Conv()))
    items = whatsapp.LAST["groups"][0]["items"]
    assert [i.get("join") for i in items] == ["casual"] and items[0]["draft"] == "sounds fun"
