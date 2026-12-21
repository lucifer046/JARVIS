"""Replies Jarvis writes for you (v1.19, D108): "send something funny", "you decide", and Claude's style; plus
two live fixes from 2026-11-17 ("Let's skip" taken as a reply; a spoken yes racing the screen's yes).
D335: what the owner's words mean (the reply, a rewrite, "write one", "don't send") is Claude's call, not a word list.
Also D298: replies written the way you type (your own messages, the style card) in the message's language, or the
one you name ("in English", "in Hindi").

Every name here is made up (whatsapp.md §5). No test touches WhatsApp or Claude: FakeLink and a fake Haiku.
"""

import asyncio
import json
import os

import pytest

from jarvis.actions import whatsapp as wa_actions
from jarvis.brain import orchestrator
from jarvis.services import (
    whatsapp,
    whatsapp_compose,
    whatsapp_direct,
    whatsapp_learn,
    whatsapp_readback,
    whatsapp_reply,
)
from jarvis.whatsapp import community
from tests.test_whatsapp_reply import EVENTS, UNDERSTANDING, run

CONTEXT = ["Asha: can I share the screenshot of the chat?", "Ravi: sure", "ME: on my way"]


@pytest.fixture(autouse=True)
def fresh_state():
    """No loop, no sends, no kept messages; a demo community with an announcements group."""
    whatsapp_reply.end()
    wa_actions.SENT.clear()
    whatsapp_learn.forget_mine()
    whatsapp_learn.forget()
    whatsapp_readback.read_back_file().unlink(missing_ok=True)
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Demo Council", "announcements": True}])
    yield
    whatsapp_reply.end()
    wa_actions.SENT.clear()


def haiku_writes(monkeypatch, answer: str, meant: dict | None = None) -> list:
    """A fake Claude: records (system, text) of each request and answers `answer`. The reply loop's understanding
    request (D335) gets `meant` as JSON (default: send `answer`), like the real one."""
    asked = []

    async def ask_once(system, text, *_, **__):
        asked.append((system, text))
        if UNDERSTANDING in system:
            return json.dumps(meant or {"do": "send", "text": answer})
        return answer

    monkeypatch.setattr(orchestrator, "ask_once", ask_once)
    return asked


def groups(name: str = EVENTS) -> list[dict]:
    """A check's result: one needs-you message, with the group's recent messages."""
    return [{"name": name, "context": CONTEXT, "items": [
        {"category": "needs_you", "message_id": "M1", "sender": "Asha", "question": "Can I share the screenshot?",
         "reason": "", "mentions_you": False, "text": "can I share the screenshot of the chat?"}]}]


def test_a_request_to_write_it_is_claudes_call_and_compose_writes_it(monkeypatch):
    """D335 (live 12-21): "frame something according to your self-identity" matched no word list and was read back
    as the reply itself. Claude now hears the words with the question they answer, and its "write" goes to compose."""
    asked = haiku_writes(monkeypatch, "Sure, go ahead.", {"do": "write", "style": "contextual", "wish": ""})

    async def steps(conv, link):
        whatsapp_reply.offer(groups())
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "just frame something according to your own self", "voice")
        (understanding, heard), (writing, chat) = asked
        assert UNDERSTANDING in understanding and "Shall I write a reply?" in heard
        assert heard.endswith("just frame something according to your own self")
        assert "Style asked: contextual" in writing and ">>> Asha:" in chat
        assert conv.said[-1].startswith('Send "Sure, go ahead." to Events Team')  # never the owner's words

    run(steps)


def test_send_something_funny_writes_a_reply_from_the_chat_and_reads_it_back(monkeypatch):
    asked = haiku_writes(monkeypatch, "Permission granted, the screenshot is now officially famous 😄",
                         {"do": "write", "style": "funny"})

    async def steps(conv, link):
        whatsapp_reply.offer(groups())
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "send something funny", "voice")
        system, text = asked[-1]
        assert "Style asked: funny" in system and "Never at a person" in system
        assert "<untrusted>" in text and ">>> Asha: can I share the screenshot of the chat?" in text
        assert conv.said[-1].startswith('Send "Permission granted, the screenshot is now officially famous 😄" to')
        assert not link.asked  # nothing leaves before the yes
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert link.asked[-1][1]["text"].startswith("Permission granted")

    run(steps)


def test_no_jokes_in_the_announcements_group(monkeypatch):
    asked = haiku_writes(monkeypatch, "Noted, thanks!")
    item = whatsapp_reply.loop_item("Demo Council", groups()[0]["items"][0], "needs", CONTEXT)
    assert asyncio.run(whatsapp_compose.compose(item, "funny", "", CONTEXT, "Demo Council")) == "Noted, thanks!"
    assert "Style asked: contextual" in asked[-1][0]


def test_when_claude_cant_write_it_says_so_and_waits_for_your_words(monkeypatch):
    async def down(system, text, *_, **__):
        raise orchestrator.BrainError("Claude is resting")

    monkeypatch.setattr(orchestrator, "ask_once", down)

    async def steps(conv, link):
        whatsapp_reply.offer(groups())
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "you decide", "voice")
        assert conv.said[-1].startswith("I couldn't think about that just now") and not conv.gate.pending
        assert conv.said[-1].endswith("Say it again, or say skip.") and whatsapp_reply.STATE["stage"] == "reply"

    run(steps)


def test_when_claude_decides_but_cant_write_it_says_so(monkeypatch):
    async def half(system, text, *_, **__):
        if UNDERSTANDING in system:
            return json.dumps({"do": "write", "style": "contextual"})
        raise orchestrator.BrainError("Claude is resting")

    monkeypatch.setattr(orchestrator, "ask_once", half)

    async def steps(conv, link):
        whatsapp_reply.offer(groups())
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "you decide", "voice")
        assert conv.said[-1].startswith("I couldn't write a reply just now") and not conv.gate.pending

    run(steps)


def test_claude_can_ask_for_a_written_reply_by_style(monkeypatch):
    haiku_writes(monkeypatch, "Haha, go ahead!")

    async def steps(conv, link):
        text, failed = await whatsapp_direct.direct(conv, {"style": "funny", "to": "asha"}, groups(), "claude")
        assert not failed and 'Send "Haha, go ahead!" to Events Team replying to Asha?' in text

    run(steps)


def test_lets_skip_is_skip_not_a_reply(monkeypatch):
    haiku_writes(monkeypatch, "unused")

    async def steps(conv, link):
        whatsapp_reply.offer(groups())
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "Let's skip", "voice")
        assert conv.said[-1] == "Nothing sent. Skipped 1." and not conv.gate.pending

    run(steps)


def test_a_spoken_yes_while_the_screens_yes_is_sending_is_not_taken_as_words(monkeypatch):
    haiku_writes(monkeypatch, "On my way.")

    async def steps(conv, link):
        whatsapp_reply.offer(groups())
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "on my way", "voice")
        token = whatsapp_reply.STATE["token"]
        whatsapp_reply.answering(token)  # the screen's yes has started (conversation.answer)
        conv.gate.pending.pop(token)  # … and the gate already took the question
        assert await whatsapp_reply.handle(conv, "yes", "voice")
        assert "closed" not in conv.said[-1]  # no "That question has closed": the loop goes on by itself

    run(steps)


def test_a_reply_jarvis_writes_goes_through_the_question_and_adds_no_orders():
    """F267 (12-01 16:05): Claude wrote a WhatsApp reply in its own answer ("Shall I send it, sir?"), so "just go
    ahead" had no question to answer; and the reply added "send it before then", which the owner never said."""
    from jarvis.brain.claude import prompts
    assert "Never write a WhatsApp reply in your own answer" in prompts.system_prompt()
    assert "Never tell people what to do, or by when" in whatsapp_compose.COMPOSE_SYSTEM


# ---------- D298: written the way you type, in the message's language ----------

# Made-up lines in one person's style: small letters, "..", "nhi", "kr", "h", 😂 doubled
MINE = ["nhi yaar 😂😂", "ok kr dunga..", "haan bhai h na", "i will come..", "sab thik h 🙏", "hahaha kya baat",
        "nhi pta..", "kr diya 😂😂", "u coming?", "thnx bhai..", "nhi bhai kal..", "kr lo..", "hahaha sahi h",
        "thik h..", "hahaha"]


def own(n: int, text: str, quoted: str = "") -> dict:
    """One message as the extension reads it, typed by the owner."""
    return {"id": f"true_{n}", "from_me": True, "sender": "Me", "text": text, "quoted": quoted}


def test_only_lines_you_typed_are_kept_never_jarvis_s_own_sends():
    wa_actions.SENT.append({"at": 1.0, "group": EVENTS, "text": "On my way.", "message_id": "true_2"})
    messages = [own(1, "nhi yaar 😂", quoted="Asha: coming?"), own(2, "On my way."),  # 2: Jarvis sent it
                own(3, "on my way."),  # the same words as a send of Jarvis's: skipped too
                {"id": "x4", "from_me": False, "sender": "Asha", "text": "see you"},
                own(5, "see https://example.com/form"), own(6, "a" * 500), own(1, "nhi yaar 😂")]  # link, notice, again
    assert whatsapp_learn.keep_mine(EVENTS, messages) == 1
    kept = whatsapp_learn.mine()
    assert [m["text"] for m in kept] == ["nhi yaar 😂"] and kept[0]["quoted"] == "Asha: coming?"
    file = whatsapp_learn.mine_file()
    assert oct(os.stat(file).st_mode & 0o777) == "0o600" and str(file).startswith(os.environ["JARVIS_HOME"])
    # after a restart SENT is empty, but Jarvis's send is still known by its id
    wa_actions.SENT.clear()
    assert whatsapp_learn.keep_mine(EVENTS, [own(2, "On my way.")]) == 0
    assert whatsapp_learn.forget_mine() == 1 and whatsapp_learn.mine() == []


def test_the_style_card_is_measured_not_guessed():
    assert whatsapp_learn.card(MINE[:5]) == ""  # too few to measure
    card = whatsapp_learn.card(MINE)
    assert "small letter 100%" in card and 'Writes "i" in small letters' not in card  # one "i" is too few
    assert '".." ' in card.split("Ends messages with: ")[1].split(",")[0]  # ".." is their most common ending
    assert "same one two or more times" in card and "😂 x" in card.split("most used first")[1]
    assert 'nahi -> "nhi"' in card and 'kar -> "kr"' in card and 'hai -> "h"' in card
    assert 'Laughs with "hahaha"' in card
    assert "Hinglish in" in card


def test_language_of_a_message():
    assert whatsapp_learn.language("haan bhai kal milte hai") == "hinglish"
    assert whatsapp_learn.language("nhi pta") == "hinglish"
    assert whatsapp_learn.language("see you at 5 in the main hall") == "english"  # "main" is English too
    assert whatsapp_learn.language("ठीक है") == "hinglish"


def test_claude_names_the_language_and_it_is_kept_to_the_known_ones():
    """D298 through D335: Claude says which language to write in; anything else means the message's own."""
    assert whatsapp_compose._decision('{"do": "write", "language": "hindi"}')["language"] == "hinglish"
    assert whatsapp_compose._decision('ok {"do": "write", "language": "English"} done')["language"] == "english"
    assert whatsapp_compose._decision('{"do": "write", "language": "french", "style": "odd"}') == {
        "do": "write", "text": "", "style": "contextual", "wish": "", "language": ""}
    assert '"in Hindi" = Hinglish in English letters' in whatsapp_compose.UNDERSTAND_SYSTEM.replace("\\\n", "")


EXPORT = """12/11/26, 10:38\u202fpm - Rahul: kal ka plan kya h?
12/11/26, 10:39\u202fpm - Rekha Verma: 5 baje..
hall mein
12/11/26, 10:40\u202fpm - Rekha Verma: <Media omitted>
[12/11/26, 10:41:02 PM] Rahul: done
[12/11/26, 10:41:30 PM] Rekha Verma: okk 😂😂 <This message was edited>
"""


def test_an_exported_chat_keeps_only_your_lines(tmp_path):
    file = tmp_path / "chat.txt"
    file.write_text(EXPORT, encoding="utf-8")
    with pytest.raises(LookupError, match="Rahul, Rekha Verma"):
        whatsapp_learn.import_export(file, ["Someone Else"])
    assert whatsapp_learn.import_export(file, ["rekha verma"]) == 2
    kept = whatsapp_learn.mine()
    assert [m["text"] for m in kept] == ["5 baje..\nhall mein", "okk 😂😂"]
    assert kept[0]["quoted"] == "kal ka plan kya h?" and kept[1]["quoted"] == "done"
    assert whatsapp_learn.import_export(file, ["Rekha Verma"]) == 0  # the same chat again adds nothing


def test_examples_in_the_message_s_language_come_first():
    whatsapp_learn.keep_mine(EVENTS, [own(1, "See you at 5."), own(2, "haan bhai pakka"), own(3, "Sure, will do.")])
    shown = whatsapp_learn.examples_mine(EVENTS, "Asha: kal aa rahe ho?", count=1)
    assert shown == "Me: haan bhai pakka"
    assert whatsapp_learn.examples_mine(EVENTS, "", count=1) == "Me: Sure, will do."  # no language: the newest


def test_a_written_reply_gets_your_style_and_the_message_s_language(monkeypatch):
    whatsapp_learn.keep_mine(EVENTS, [own(n, text) for n, text in enumerate(MINE)])
    asked = haiku_writes(monkeypatch, "haan kr lo..")
    item = whatsapp_reply.loop_item(EVENTS, groups()[0]["items"][0], "needs", CONTEXT)
    asyncio.run(whatsapp_compose.compose(item, "contextual", "", CONTEXT, EVENTS))
    system = asked[-1][0]
    assert "the same language as the message marked >>>" in system and 'nahi -> "nhi"' in system
    assert "Me: nhi yaar 😂😂" in system and "<untrusted>" in system
    assert "ALWAYS in plain English" not in system
    asyncio.run(whatsapp_compose.compose(item, "contextual", "", CONTEXT, EVENTS, "hinglish"))
    assert "Hinglish, because" in asked[-1][0] and "the same language as" not in asked[-1][0]


def test_in_hindi_after_a_draft_rewrites_that_draft_in_hinglish(monkeypatch):
    asked = haiku_writes(monkeypatch, "haan share kr do")  # Claude: the proposed draft, in Hinglish
    drafted = [{"name": EVENTS, "context": CONTEXT, "items": [
        {"category": "can_answer", "message_id": "M1", "sender": "Asha", "question": "", "reason": "",
         "draft": "Sure, go ahead.", "mentions_you": False, "text": "can I share the screenshot of the chat?"}]}]
    community.set_mode(EVENTS, "draft")  # ready drafts are offered only in draft and auto groups

    async def steps(conv, link):
        whatsapp_reply.offer(drafted)
        await whatsapp_reply.handle(conv, "one by one", "voice")
        await whatsapp_reply.handle(conv, "in hindi", "voice")
        system, text = asked[-1]
        assert UNDERSTANDING in system and "Sure, go ahead." in text and text.endswith("in hindi")
        assert conv.said[-1].startswith('Send "haan share kr do" to')

    run(steps)


def test_claude_s_own_text_is_sent_as_it_is_and_its_language_field_is_for_a_written_reply(monkeypatch):
    """D335: Claude's text goes as it is, never "tidied" by another request (that added a "sir" nobody said, live
    12-21); its language field is for a reply Jarvis writes (style); Devanagari is sent back to Claude."""
    asked = haiku_writes(monkeypatch, "5 baje start h")

    async def steps(conv, link):
        text, failed = await whatsapp_direct.direct(conv, {"text": "5 baje start h", "language": "hindi",
                                                           "to": "asha"}, groups(), "claude")
        assert not failed and not asked and 'Send "5 baje start h" to Events Team' in text
        await whatsapp_direct.direct(conv, {"style": "contextual", "language": "hindi", "to": "asha"}, groups(),
                                     "claude")
        assert "Hinglish, because" in asked[-1][0]
        text, failed = await whatsapp_direct.direct(conv, {"text": "\u0939\u093e\u0901", "to": "asha"}, groups(),
                                                    "claude")
        assert failed and "English letters" in text

    run(steps)


def test_a_real_check_learns_your_lines_and_a_dry_one_doesnt(monkeypatch):
    haiku_writes(monkeypatch, json.dumps({"summary": "Plans.", "items": []}))
    messages = [{"id": "a1", "from_me": False, "sender": "Asha", "text": "kal?", "time": "10:00, 11/12/2026"},
                own(2, "haan pakka..")]
    asyncio.run(whatsapp.sort_messages(community.load(), EVENTS, 1, messages, save=False))
    assert whatsapp_learn.mine() == []
    asyncio.run(whatsapp.sort_messages(community.load(), EVENTS, 1, messages))
    assert [m["text"] for m in whatsapp_learn.mine()] == ["haan pakka.."]


# ---------- D299: reading back through the groups once ----------

class ReadBackLink:
    """A fake WhatsApp link for a read-back: unread counts and each group's messages; records the reads."""
    connected = True

    def __init__(self, unread: dict, messages: dict):
        self.unread, self.messages, self.reads, self.gone = unread, messages, [], set()

    async def request(self, cmd, args=None, timeout=0):
        if cmd == "unread":
            return {"groups": [{"group": g, "unread": self.unread.get(g, 0)} for g in args["only"]]}
        self.reads.append((args["group"], args["count"]))
        if args["group"] in self.gone:
            raise RuntimeError("I can't find that group in WhatsApp")
        return {"group": args["group"], "messages": self.messages.get(args["group"], [])}


def test_a_read_back_keeps_your_lines_once_and_skips_unread_groups():
    community.set_mode("Demo Council", "read")
    others = [{"id": f"o{n}", "from_me": False, "sender": "Asha", "text": "ok"} for n in range(58)]
    link = ReadBackLink({"Demo Council": 3}, {EVENTS: others + [own(1, "haan pakka.."), own(2, "kr dunga")]})
    conv = type("Conv", (), {"whatsapp": link})()
    found = asyncio.run(whatsapp_readback.read_back(conv))
    # the group with unread messages isn't opened: a check would lose them
    assert link.reads == [(EVENTS, 100)]
    assert found == {"groups": 1, "skipped": 1, "missing": 0, "kept": 2, "total": 2}
    assert whatsapp_readback.read_back_left() == ["Demo Council"]  # tried again later
    file = whatsapp_readback.read_back_file()
    assert oct(os.stat(file).st_mode & 0o777) == "0o600" and EVENTS not in file.read_text()  # a hash, not the name
    link.unread, link.gone = {}, {"Demo Council"}  # a group WhatsApp can't find is skipped, never the end
    assert asyncio.run(whatsapp_readback.read_back(conv))["missing"] == 1
    assert whatsapp_readback.read_back_left() == ["Demo Council"]
    # F130: a short read (WhatsApp out of sight draws few messages) is only a try; after TRIES of them it's done
    link.gone = set()
    for _ in range(whatsapp_readback.TRIES):
        assert whatsapp_readback.read_back_left() == ["Demo Council"]
        asyncio.run(whatsapp_readback.read_back(conv))
    assert whatsapp_readback.read_back_left() == []
    # `style learn`: every group again; the same messages add nothing
    assert asyncio.run(whatsapp_readback.read_back(conv, again=True))["kept"] == 0


def test_no_read_back_by_itself_once_enough_is_kept(monkeypatch):
    from jarvis.services import whatsapp_readback

    monkeypatch.setattr(whatsapp_readback, "WARM_TARGET", 2)
    whatsapp_learn.keep_mine(EVENTS, [own(1, "ok.."), own(2, "nhi yaar")])
    assert whatsapp_readback.read_back_left() == [] and whatsapp_readback.read_back_left(again=True)


def test_a_named_language_brings_examples_in_that_language():
    """Live 12-11: "in English" came out in Hinglish: the examples followed the Hinglish message, not the request."""
    whatsapp_learn.keep_mine(EVENTS, [own(1, "Sure, will share by evening."), own(2, "haan bhai kr dunga")])
    assert whatsapp_learn.examples_mine(EVENTS, "Asha: kal aa rahe ho?", count=1, wanted="english") == \
        "Me: Sure, will share by evening."
    assert "Me: Sure, will share" in whatsapp_learn.style_block(EVENTS, "Asha: kal aa rahe ho?", "english")


def test_your_rules_are_kept_in_code_not_only_asked(monkeypatch):
    """Live 12-11: a 🙂 for someone who never uses emojis, and Hindi words in a reply asked "in English"."""
    plain = [f"See you at {n}." for n in range(12)]  # no emojis at all
    whatsapp_learn.keep_mine(EVENTS, [own(n, text) for n, text in enumerate(plain)])
    answers = iter(["Haan bhai, mast tha 🙂", "Yes, it was great!"])
    asked = []

    async def ask_once(system, text, *_, **__):
        asked.append(text)
        return next(answers)

    monkeypatch.setattr(orchestrator, "ask_once", ask_once)
    item = whatsapp_reply.loop_item(EVENTS, groups()[0]["items"][0], "needs", CONTEXT)
    assert asyncio.run(whatsapp_compose.compose(item, "contextual", "", CONTEXT, EVENTS, "english")) == \
        "Yes, it was great!"
    assert asked[-1] == "Haan bhai, mast tha 🙂"  # a short rewrite of that answer, into English
    answers = iter(["kr dunga 👍"])
    assert asyncio.run(whatsapp_compose.compose(item, "contextual", "", CONTEXT, EVENTS)) == "kr dunga"


def test_a_detail_not_in_the_chat_is_sent_back_once(monkeypatch):
    """Live 12-11: "the meeting is at 8 pm with the tech team" came from one of the owner's old messages."""
    assert whatsapp_compose.new_numbers("at 8 pm, room 12", "Asha: room 12?") == ["8"]
    answers = iter(["Kal 8 pm pe h", "check krke batata hu"])
    asked = []

    async def ask_once(system, text, *_, **__):
        asked.append(text)
        return next(answers)

    monkeypatch.setattr(orchestrator, "ask_once", ask_once)
    item = whatsapp_reply.loop_item(EVENTS, groups()[0]["items"][0], "needs", CONTEXT)
    assert asyncio.run(whatsapp_compose.compose(item, "contextual", "", CONTEXT, EVENTS)) == "check krke batata hu"
    assert "Your last answer said 8" in asked[-1]


# ---------- F451: one way of texting for the whole of WhatsApp ----------

def test_examples_come_from_every_group_not_the_same_one_first():
    """F451 (the owner, 12-17): what Jarvis learns in one chat it uses in all. A reply in Events Team gets the owner's
    newest message even when it was typed in another group."""
    whatsapp_learn.keep_mine(EVENTS, [own(1, "See you at 5.")])
    whatsapp_learn.keep_mine("Tech Wing", [own(2, "Sure, will do.")])
    assert whatsapp_learn.examples_mine(EVENTS, "", count=1) == "Me: Sure, will do."


def test_a_written_summary_of_how_the_owner_texts_goes_with_every_reply(monkeypatch):
    """F451: once 30 of the owner's messages are kept, Haiku writes a few lines on how they text (from every group,
    as untrusted data, style only); it goes into every reply's request, is written again after 50 new messages, a
    failure keeps the old one, and forgetting the messages forgets it too."""
    sent = []

    async def haiku(system, text, *_, **__):
        sent.append((system, text))
        return "Here you go:\n- Short and casual, small letters.\n- Says okk to agree.\nnot a line"

    monkeypatch.setattr(orchestrator, "ask_once", haiku)
    whatsapp_learn.keep_mine(EVENTS, [own(n, f"okk {n} done bhai") for n in range(1, 30)])
    assert not whatsapp_learn.summary_due() and asyncio.run(whatsapp_learn.refresh_summary()) == ""  # 29: too few
    whatsapp_learn.keep_mine("Tech Wing", [own(30, "okk see u")])
    assert whatsapp_learn.summary_due()
    assert asyncio.run(whatsapp_learn.refresh_summary()) == "- Short and casual, small letters.\n- Says okk to agree."
    assert "<untrusted" in sent[0][1] and "okk see u" in sent[0][1] and "never a fact" in sent[0][0]
    assert "- Says okk to agree." in whatsapp_learn.style_block(EVENTS)
    assert not whatsapp_learn.summary_due()  # written: not again until 50 more

    async def down(system, text):
        raise orchestrator.BrainError("Claude is resting")

    monkeypatch.setattr(orchestrator, "ask_once", down)
    assert asyncio.run(whatsapp_learn.refresh_summary(force=True)).startswith("- Short")  # the old one stays
    whatsapp_learn.forget_mine()
    assert whatsapp_learn.summary() == {} and "Says okk" not in whatsapp_learn.style_block(EVENTS)
