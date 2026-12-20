"""Joining in (D319): Jarvis takes part in a group's live conversation now and then, by the owner's topic rules.

Every name here is made up (whatsapp.md §5). No test touches WhatsApp or Claude: a fake Haiku and made-up messages.
"""

import asyncio
import json
import time
from datetime import datetime, timedelta

import pytest

from jarvis.actions import whatsapp as wa_actions
from jarvis.brain import orchestrator
from jarvis.services import whatsapp, whatsapp_auto, whatsapp_join, whatsapp_learn, whatsapp_sort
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
    wa_actions.SENT.clear()  # D324: the per-group count reads today's sends


def haiku(monkeypatch, answer: dict) -> list[tuple[str, str]]:
    """Haiku, faked: always this answer. Returns what it was sent."""
    sent = []

    async def ask(system, text, *_, **__):
        sent.append((system, text))
        return json.dumps(answer)

    monkeypatch.setattr(orchestrator, "ask_once", ask)
    return sent


def sent_by_itself() -> dict:
    """One reply auto mode sent to Tech Wing just now, as actions/whatsapp.py keeps it in SENT."""
    return {"at": time.time(), "group": GROUP, "text": "ok", "message_id": "false_s_1", "reply_to": "",
            "status": "sent", "deleted": False, "described": "", "auto": True}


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
    whatsapp_join.joined(GROUP)  # F469: counted once it is offered or sent
    assert consider([said(3, "anyone up for chai")]) == {}  # one per group every quarter of an hour


def test_politics_religion_and_money_are_never_joined_but_told(monkeypatch):
    """The owner (12-17): Jarvis stays out of politics, religion, money and anything offensive, and tells the owner
    the conversation is going on, once per topic and group for a while. F474: the model names the topic from the
    whole conversation (plain words called a council poll politics); it is told what is and isn't politics."""
    sent = haiku(monkeypatch, {"topic": "politics", "join": True, "reply": "lol", "confidence": 0.9})
    item = consider([said(1, "did you see what the minister said"), said(2, "election is rigged bro")])
    assert item["category"] == "needs_you" and "politics conversation" in item["question"] and not item["draft"]
    assert consider([said(3, "vote for anyone but them")]) == {}  # told once
    assert "a poll" in sent[0][0] and "NOT politics" in sent[0][0] and "NOT religion" in sent[0][0]
    haiku(monkeypatch, {"topic": "offensive", "join": True, "reply": "lol", "confidence": 0.9})
    assert "offensive conversation" in consider([said(4, "you are such a ...")])["question"]


def test_a_council_poll_and_everyday_hinglish_are_not_politics(monkeypatch):
    """F474 (12-18 20:41): "@all kindly vote for it" under a poll about event plans was told to the owner as "a
    politics conversation", from the words alone. Words no longer make a heads-up ("vote for", "aap" = you,
    "bhagwan" = oh god); only names that are never anything but party politics still keep a join-in out, quietly."""
    sent = haiku(monkeypatch, {"topic": "work_chat", "join": True, "reply": "nice idea", "confidence": 0.8})
    poll = [said(1, "Do you guys have any event or session plan?"), said(2, "@all kindly vote for it")]
    assert consider(poll)["draft"] == "nice idea" and sent  # the model read it, and it is no heads-up
    assert consider([said(3, "aap log kab aa rahe ho, bhagwan")])["draft"] == "nice idea"
    assert consider([said(4, "modi ka speech dekha?")]) == {}  # party politics named: no join, nothing said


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
    assert "Never advice on medicine" in sent[0][0]
    haiku(monkeypatch, {"topic": "exams", "join": True, "reply": "all the best guys, you got this",
                        "confidence": 0.9})
    assert consider([said(2, "exam tomorrow i'm so scared")])["join"] == "exams"


def test_only_a_live_conversation_the_owner_isnt_in(monkeypatch):
    """An old conversation, or one the owner wrote in a few minutes ago, is left alone (no request at all)."""
    sent = haiku(monkeypatch, {"topic": "casual", "join": True, "reply": "nice", "confidence": 0.9})
    assert consider([said(1, "hello", minutes_ago=45)]) == {}
    assert consider([said(1, "hello"), said(2, "hii", minutes_ago=5, mine=True)]) == {}
    assert sent == []


def test_jarvis_joins_like_a_member_and_says_why_when_it_doesnt(monkeypatch, caplog):
    """D322 (12-18, "it only talks when I'm tagged"): a reply Jarvis sent shows as the owner's in WhatsApp but never
    keeps it out; it may join again after half an hour (not 3 h); every look that ends without a join says why."""
    import logging

    from jarvis.services import whatsapp_learn

    caplog.set_level(logging.INFO, logger="jarvis")
    haiku(monkeypatch, {"topic": "casual", "join": True, "message": "m2", "reply": "haha same", "confidence": 0.65})
    jarvis_sent = said(1, "sure", minutes_ago=4, mine=True)
    monkeypatch.setattr(whatsapp_learn, "by_jarvis", lambda m: m["id"] == jarvis_sent["id"])
    assert consider([jarvis_sent, said(2, "anyone up for chai?")])["draft"] == "haha same"
    whatsapp_join.joined(GROUP)  # offered (F469: counted then, not when written)
    assert consider([said(3, "lol")]) == {}  # joined a moment ago
    assert "join in not now (joined lately" in caplog.text
    whatsapp_join.STATE["joined"][GROUP] -= 16 * 60  # a quarter of an hour later there is room again (D323)
    assert consider([said(4, "lol")])["draft"] == "haha same"
    assert consider([said(5, "hello", minutes_ago=45)]) == {}
    # a time is a whole minute, so 45 minutes ago reads as 45 or 46
    assert "chat went quiet 45 min ago" in caplog.text or "chat went quiet 46 min ago" in caplog.text
    haiku(monkeypatch, {"topic": "casual", "join": False, "confidence": 0.9})
    whatsapp_join.STATE["joined"].clear()
    assert consider([said(6, "ok bye")]) == {} and "(casual, nothing to add, sure 0.90)" in caplog.text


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


def test_one_decision_per_group_the_sorter_joins_in(monkeypatch):
    """D324 (the owner 12-18: "the AI decides, not code rules"): a check asks the model ONCE per group. Join in's own
    call is paused; the sorter is told to join general chat in a Join in group (and not in one without), and how many
    replies Jarvis already sent there this hour. Its reply to the chat is an ordinary can_answer item."""
    asked = []

    async def ask(system, text, *_, **__):
        asked.append((system, text))
        return json.dumps({"summary": "Plans for the weekend.", "items": [
            {"id": "m1", "category": "can_answer", "draft_reply": "count me in 😄", "confidence": 0.5}]})

    monkeypatch.setattr(orchestrator, "ask_once", ask)
    link = FakeLink({GROUP: 1}, {GROUP: [said(1, "trip this weekend?")]})
    wa_actions.SENT.append(sent_by_itself())

    class Conv:
        whatsapp = link

    asyncio.run(whatsapp.check(Conv()))
    assert len(asked) == 1 and "take part in a WhatsApp group chat" not in asked[0][0]
    assert "also joins the general conversation like any member" in asked[0][0]
    # the owner, 12-18: the model filters, not a list of rules: chat between others is joined by its judgement,
    # with no "one thread at a time" or "stay out of gossip" rule; politics stays a note in the summary
    assert "also in chat between others" in asked[0][0]
    assert "one thread at a time" not in asked[0][0] and "Gossip about a person" not in asked[0][0]
    assert "Party politics, religion arguments or offensive talk: never a reply" in asked[0][0]
    assert "already replied or reacted 1 time(s) in this group" in asked[0][1]
    # D327: the brief names the parts, and only the new lines are decided
    assert "Decide only about the lines after" in asked[0][0]
    sent_at, chat_at = asked[0][1].index("3. Jarvis already"), asked[0][1].index("4. The chat")
    assert sent_at < chat_at < asked[0][1].index("--- new ---") < asked[0][1].index("trip this weekend?")
    items = whatsapp.LAST["groups"][0]["items"]
    assert [i["draft"] for i in items] == ["count me in 😄"] and not items[0].get("join")
    community.set_join(GROUP, False)
    assert "doesn't join chat between others" in whatsapp_sort.system_prompt(community.load(), GROUP)


# ---------- D323 (the owner, 12-18 evening): join the general conversation mostly ----------

def test_everyday_council_chat_is_joined_but_work_decisions_are_not(monkeypatch):
    """D323: "work" was never joined, and in a council's groups nearly everything is work, so Join in stayed silent.
    Everyday council chat is joined now; decisions (money, dates, who does what) stay the owner's; the model decides
    the rest. The prompt says how to join each kind of chat."""
    sent = haiku(monkeypatch, {"topic": "work_chat", "join": True, "reply": "great work team", "confidence": 0.8})
    assert consider([said(1, "poster for the fest is done")])["draft"] == "great work team"
    assert "work_chat" in sent[0][0] and "Never volunteer" in sent[0][0] and "JARVIS" in sent[0][0]
    for topic in ("work_decision", "work"):  # the older single "work" stays out too
        haiku(monkeypatch, {"topic": topic, "join": True, "reply": "ok done", "confidence": 0.9})
        assert consider([said(2, "who books the hall for friday?")]) == {}
    haiku(monkeypatch, {"topic": "other", "join": True, "reply": "sounds good", "confidence": 0.8})
    assert consider([said(3, "new canteen menu is out")])["draft"] == "sounds good"


def test_money_words_alone_no_longer_keep_jarvis_out(monkeypatch):
    """D323, F474: "fees", "fund" and "payment" are everyday council talk; plain words no longer make them a heads-up
    (the model's own "money" topic still does, and is never joined)."""
    haiku(monkeypatch, {"topic": "casual", "join": True, "reply": "finally", "confidence": 0.8})
    assert consider([said(1, "fest fund got approved yay")])["draft"] == "finally"
    haiku(monkeypatch, {"topic": "money", "join": True, "reply": "lol", "confidence": 0.9})
    assert "money conversation" in consider([said(2, "who still owes for the trip")])["question"]


def test_exams_get_warm_motivating_words(monkeypatch):
    """D323: exams and marks: polite, warm, appreciative and motivating; health: caring; never medicine."""
    sent = haiku(monkeypatch, {"topic": "exams", "join": True, "reply": "you've got this, all the best",
                               "confidence": 0.7})
    assert consider([said(1, "exam tomorrow, so nervous")])["join"] == "exams"
    assert "motivating" in sent[0][0] and "get well soon" in sent[0][0]


def test_a_sticker_last_takes_the_time_of_the_message_before_it(monkeypatch):
    """F471: "the newest message's time can't be read" kept Jarvis out of chats ending in a sticker or photo. The
    message before it is older or the same age, so its time is a safe bound for both the look and the reply."""
    haiku(monkeypatch, {"topic": "banter", "join": True, "message": "m2", "emoji": "😂", "confidence": 0.8})
    before = said(1, "that's me in the morning")
    sticker = {"id": "false_j_s", "from_me": False, "sender": "Asha", "time": "", "text": "", "type": "sticker"}
    item = consider([before, sticker])
    assert item["message_id"] == "false_j_s" and item["time"] == before["time"]
    assert consider([{**sticker, "id": "false_j_t"}]) == {}  # nothing with a time at all: no guess


def test_soft_brakes_no_confidence_bar_and_a_cap_per_group(monkeypatch):
    """D324: the confidence bar and the always-ask topic words are paused (the sorter decides); the owner talking
    holds replies back only for OWNER_HERE_MIN (5) minutes; D333: no cap per group (many replies in one group earlier
    this hour hold nothing back), and other groups get theirs. A join-in counts once it is sent (F469)."""
    monkeypatch.setattr(community, "in_quiet_hours", lambda *a: False)
    community.set_limits({"join_send": True, "always_ask_topics": ["exams"]})
    haiku(monkeypatch, {"topic": "casual", "join": True, "message": "m1", "reply": "haha true", "confidence": 0.65})
    item = consider([said(1, "monday again")])
    group = {"name": GROUP, "items": [item], "owner_last": ""}
    unsure = {**item, "join": "", "confidence": 0.1, "draft": "all the best for the exams"}
    assert wa_actions.auto_refusal(whatsapp_auto.auto_args(group, unsure)) == ""
    earlier = {**group, "owner_last": said(9, "", minutes_ago=6)["time"]}  # the owner wrote 6 minutes ago: gone
    assert wa_actions.auto_refusal(whatsapp_auto.auto_args(earlier, item)) == ""

    class Gate:
        async def submit(self, action):
            return type("Outcome", (), {"status": "done", "message": ""})()

    class Conv:
        gate = Gate()

    async def quiet(text):
        return None

    talking = {**group, "owner_last": said(9, "", minutes_ago=1)["time"]}  # the owner is in the chat: held back
    assert asyncio.run(whatsapp_auto.run(Conv(), [talking], quiet)) == 0 and whatsapp_join.STATE["joined"] == {}
    assert asyncio.run(whatsapp_auto.run(Conv(), [group], quiet)) == 1 and GROUP in whatsapp_join.STATE["joined"]
    for _ in range(50):  # the old per-group cap was 50 an hour; these went out earlier in the hour
        wa_actions.SENT.append({**sent_by_itself(), "at": time.time() - 20 * 60})
    assert wa_actions.auto_refusal(whatsapp_auto.auto_args(group, item)) == ""
    other = "𝘌𝘷𝘦𝘯𝘵𝘴 𝘛𝘦𝘢𝘮 • 2026-27"
    community.set_mode(other, "auto")
    assert wa_actions.auto_refusal(whatsapp_auto.auto_args({**group, "name": other}, item)) == ""


def test_a_join_in_gives_way_to_the_sorters_own_reply(monkeypatch):
    """F470: the sorter now answers general chat too; a join-in to the same message, or a second reply in the same
    check, is left out (and not counted). Offered join-ins count when added; a dry check counts nothing."""
    join = {"category": "can_answer", "message_id": "false_j_1", "draft": "lol same", "react": "", "join": "casual"}
    reply = {"category": "can_answer", "message_id": "false_j_2", "draft": "on my way", "react": ""}
    group = {"name": GROUP, "label": "group 1", "items": [reply]}
    whatsapp.add_join_in(community.load(), group, join, True)
    assert group["items"] == [reply] and whatsapp_join.STATE["joined"] == {}
    group["items"] = [{**reply, "draft": "", "react": "😂"}]  # only a reaction from the sorter: the join-in stays
    whatsapp.add_join_in(community.load(), group, join, False)
    assert group["items"][-1] is join and whatsapp_join.STATE["joined"] == {}  # a dry check
    whatsapp.add_join_in(community.load(), {**group, "items": []}, join, True)
    assert GROUP in whatsapp_join.STATE["joined"]


def test_the_sorter_tells_jarvis_lines_apart_answers_tags_it_can_and_laughs_at_jokes(monkeypatch):
    """F470, D323: Jarvis's own sends are shown as JARVIS, not ME (after ME everything was ignored, so one reply made
    Jarvis go quiet). A tag the facts or the chat answer is can_answer (only what needs the owner waits for them),
    general chat and questions to everyone are answered, and a joke gets a 😂 reaction with no words."""
    mine, sent = said(1, "will check", mine=True), said(2, "haha sure", mine=True)
    monkeypatch.setattr(whatsapp_learn, "by_jarvis", lambda m: m["id"] == sent["id"])
    text, _ = whatsapp_sort.messages_text([mine, sent, said(3, "lol")], 1)
    assert "| ME → group | will check" in text and "| JARVIS → group | haha sure" in text
    system = whatsapp_sort.system_prompt(community.load(), GROUP)
    assert "JARVIS is a reply Jarvis sent" in system and "chatter between others needs nothing" in system
    # D327, replayed 12-19 (3 runs a moment): with this line 33% of the owner's answered messages answered, 25%
    # without, and no reply held for a wrong name
    assert "answers a thank-you, a wish (festival, birthday, exam)" in system
    assert "react is one of 👍 ❤️ 😂 🙏" in system
    answer = json.dumps({"summary": "jokes", "items": [{"id": "m1", "category": "can_answer", "react": "😂",
                                                        "draft_reply": "", "confidence": 0.9}]})
    joke = whatsapp_sort.parse_sorting(answer, {"m1": said(1, "me during lectures 😴")})["items"][0]
    assert joke["react"] == "😂" and joke["draft"] == ""


def test_the_brief_asks_for_replies_the_way_the_owner_writes():
    """The owner, 12-18 ("see where a normal person replies") and D327 ("don't go for creating a lot of rules"): the
    brief no longer lists when a person replies (the old F477 list of ok / haha / photos / health); it says to act
    like a sharp assistant who answers what the owner would, the way they would, and the style block shows how."""
    prompt = whatsapp_sort.system_prompt(community.load(), GROUP)
    assert "would answer, the way" in prompt and "Write the way" in prompt
    assert "most replies are a few words" not in prompt  # the rulebook is gone
    assert prompt.index("also joins the general conversation") < prompt.index("importance:")
