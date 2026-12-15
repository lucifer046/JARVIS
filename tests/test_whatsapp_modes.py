"""WhatsApp in your own words and the group modes (v1.19 part 6): "reply that …" through Claude's tool, ready
drafts ("send all, or one by one?"), auto mode's limits and report, and the "stop WhatsApp" kill switch.

Every name here is made up (whatsapp.md §5). No test touches WhatsApp: the extension is FakeLink, and the
loop's conversation is the small Conv from test_whatsapp_reply.
"""

import asyncio
import json
import time

import pytest

from jarvis.actions import whatsapp as wa_actions
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import config
from jarvis.ipc import phone, whatsapp_commands
from jarvis.services import controls, whatsapp, whatsapp_auto, whatsapp_direct, whatsapp_reply, whatsapp_sort
from jarvis.whatsapp import community
from tests.test_whatsapp_reply import EVENTS, polish_with, run

NOW = time.strftime("%H:%M, %d/%m/%Y")  # a message from right now, as WhatsApp writes its time


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    """No loop, no sends, a demo community; never quiet hours (tests may run at night)."""
    whatsapp_reply.end()
    wa_actions.SENT.clear()
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Tech Wing"},
                                       {"name": "Demo Council", "announcements": True}])
    monkeypatch.setattr(community, "in_quiet_hours", lambda settings, hour, minute: False)
    yield
    whatsapp_reply.end()
    wa_actions.SENT.clear()


def sorted_item(n: int, category: str, sender: str, draft: str = "", text: str = "When is the meeting?",
                confidence: float = 0.95, when: str = NOW) -> dict:
    """A sorted message as services/whatsapp.py keeps it after a check."""
    return {"category": category, "message_id": f"false_x_{n}", "sender": sender, "mentions_you": False,
            "question": "When is the meeting?", "draft": draft, "language": "en", "reason": "",
            "confidence": confidence, "time": when, "text": text}


# ---------- in your own words ----------

def test_reply_that_goes_to_the_only_message_of_the_last_check(monkeypatch):
    polish_with(monkeypatch, "No screenshots, please.")
    groups = [{"name": EVENTS, "items": [sorted_item(1, "needs_you", "Asha")]}]

    async def steps(conv, link):
        text, failed = await whatsapp_direct.direct(conv, {"text": "reply that no screenshots"}, groups, "claude")
        assert not failed and text.startswith("NOT DONE YET")  # Claude must ask; it can't answer for you
        assert 'Send "No screenshots, please." to Events Team replying to Asha?' in text
        assert not link.asked
        await conv.answer(True, "voice")
        assert link.asked == [("send", {"group": EVENTS, "text": "No screenshots, please.", "reply_to": "false_x_1"})]

    run(steps)
    assert whatsapp_reply.reply_words("reply that no need of any screenshot") == "no need of any screenshot"
    assert whatsapp_reply.reply_words("send the files tonight") == "send the files tonight"  # that IS the message


def test_send_a_message_to_a_group_by_name_and_reply_to_a_person(monkeypatch):
    polish_with(monkeypatch, "We start at 5.")
    groups = [{"name": EVENTS, "items": [sorted_item(1, "needs_you", "Asha"), sorted_item(2, "fyi", "Ravi")]},
              {"name": "Tech Wing", "items": [sorted_item(3, "needs_you", "Ravi")]}]

    async def steps(conv, link):
        text, _ = await whatsapp_direct.direct(conv, {"group": "events", "text": "send a message saying we start at 5"},
                                              groups, "claude")
        assert '"We start at 5." to Events Team?' in text  # a new message, not a reply
        text, failed = await whatsapp_direct.direct(conv, {"to": "ravi", "text": "ok"}, groups, "claude")
        assert failed and "Which group: Events Team, Tech Wing?" in text  # Ravi wrote in two groups
        text, _ = await whatsapp_direct.direct(conv, {"group": "tech", "to": "ravi", "text": "ok"}, groups, "claude")
        assert "to Tech Wing replying to Ravi" in text
        text, failed = await whatsapp_direct.direct(conv, {"group": "family", "text": "hi"}, groups, "claude")
        assert failed and "None of your chats is called family" in text
        assert not link.asked  # nothing left without a yes

    run(steps)


def test_claudes_tool_sends_only_through_the_gate(monkeypatch):
    polish_with(monkeypatch, "Okay.")
    monkeypatch.setattr(orchestrator, "answering", lambda: "claude")
    whatsapp.LAST.update(groups=[{"name": EVENTS, "items": [sorted_item(1, "needs_you", "Asha")]}])

    async def steps(conv, link):
        conv.whatsapp = link
        text, failed = await whatsapp.tool(conv, {"op": "send", "text": "okay"})
        assert not failed and "NOT DONE YET" in text and len(conv.gate.pending) == 1 and not link.asked

    run(steps)


# ---------- drafts ----------

def test_ready_drafts_are_offered_and_sent_all_with_one_question(monkeypatch):
    community.set_mode(EVENTS, "draft")
    groups = [{"name": EVENTS, "items": [sorted_item(1, "can_answer", "Asha", "At 5 pm."),
                                         sorted_item(2, "can_answer", "Ravi", "In the hall.")]},
              {"name": "Tech Wing", "items": [sorted_item(3, "can_answer", "Mia", "Tomorrow."),  # read-only group
                                              sorted_item(4, "needs_you", "Mia")]}]

    async def steps(conv, link):
        assert whatsapp_reply.offer(groups) == \
            ' I have 2 replies ready. For Asha in Events Team, who asked: "When is the meeting?" I\'d say: "At 5 pm."' \
            ' For Ravi in Events Team, who asked: "When is the meeting?" I\'d say: "In the hall."' \
            " And 1 message needs you. Send both, one by one, or later?"
        await whatsapp_reply.handle(conv, "send all", "voice")
        assert conv.said[-1].startswith('Send all 2? to Events Team: "At 5 pm."; to Events Team: "In the hall."?')
        assert len(conv.gate.pending) == 1 and not link.asked  # ONE question for both
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert [a["text"] for _, a in link.asked] == ["At 5 pm.", "In the hall."]
        assert conv.said[-1] == "1 message needs you. Shall we go through them?"
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert conv.said[-1].startswith("Tech Wing, Mia:")

    run(steps)


def free_with_countdown(conv, stop: bool = False) -> list[str]:
    """Safety level "free" with a countdown that writes down what it said (and says "stop" when asked to)."""
    config.set_value("safety.level", "free")
    said = []

    async def countdown(words, quiet=False, shown=False):
        said.append(words)
        return not stop

    conv.gate.countdown = countdown
    return said


def test_at_free_send_all_goes_out_after_one_line_not_a_second_question(monkeypatch):
    """F445 (log 12-15 15:09): the offer said only "1 reply ready"; "send all" was then asked again as "Send all 1?
    … Say yes or no." Now the offer says who asked what and the reply, and at "free" "send all" is said once and
    sent: no second yes or no."""
    community.set_mode(EVENTS, "draft")
    groups = [{"name": EVENTS, "items": [sorted_item(1, "can_answer", "Asha", "Ok, thanks."),
                                         sorted_item(2, "needs_you", "Ravi")]}]

    async def steps(conv, link):
        counted = free_with_countdown(conv)
        offer = whatsapp_reply.offer(groups)
        assert 'For Asha in Events Team, who asked: "When is the meeting?" I\'d say: "Ok, thanks."' in offer
        assert offer.endswith("And 1 message needs you. Send it, or later?")
        await whatsapp_reply.handle(conv, "Send all", "voice")
        assert counted == ["Sending it"] and not conv.gate.pending  # said once; nothing asked
        assert [a["text"] for _, a in link.asked] == ["Ok, thanks."]
        assert conv.said[-1] == "1 message needs you. Shall we go through them?"

    run(steps)


def test_at_free_a_yes_to_a_quoted_draft_sends_it_and_stop_keeps_it(monkeypatch):
    """F445: after "… I'd say: "…" Send it, or later?", a plain yes (or "send it") is the owner's choice; a stop
    during the line sends nothing and offers it again."""
    community.set_mode(EVENTS, "draft")
    groups = [{"name": EVENTS, "items": [sorted_item(1, "can_answer", "Asha", "At 5 pm.")]}]

    async def steps(conv, link):
        counted = free_with_countdown(conv, stop=True)
        whatsapp_reply.offer(groups)
        await whatsapp_reply.handle(conv, "send it", "voice")
        assert counted == ["Sending it"] and not link.asked
        assert conv.said[-1].startswith("Okay, nothing sent. I have 1 reply ready.")
        free_with_countdown(conv)
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert [a["text"] for _, a in link.asked] == ["At 5 pm."] and conv.said[-1] == "Sent 1."

    run(steps)


def test_at_free_many_drafts_are_said_in_the_one_line(monkeypatch):
    """F445: three drafts are too many for the offer, so the one line at "free" says each before they go."""
    community.set_mode(EVENTS, "draft")
    groups = [{"name": EVENTS, "items": [sorted_item(n, "can_answer", "Asha", f"Reply {n}.") for n in (1, 2, 3)]}]

    async def steps(conv, link):
        counted = free_with_countdown(conv)
        assert whatsapp_reply.offer(groups) == " I have 3 replies ready. Send all, one by one, or later?"
        await whatsapp_reply.handle(conv, "send all", "voice")
        assert counted == ['Sending 3 replies: to Events Team: "Reply 1."; to Events Team: "Reply 2."; '
                           'to Events Team: "Reply 3."'] and not conv.gate.pending
        assert len(link.asked) == 3 and conv.said[-1] == "Sent 3."

    run(steps)


def test_one_by_one_reads_each_draft_back_and_your_words_replace_it(monkeypatch):
    polish_with(monkeypatch, "At 6 pm.")
    community.set_mode(EVENTS, "draft")
    groups = [{"name": EVENTS, "items": [sorted_item(1, "can_answer", "Asha", "At 5 pm.")]}]

    async def steps(conv, link):
        whatsapp_reply.offer(groups)
        await whatsapp_reply.handle(conv, "one by one", "voice")
        assert conv.said[-1] == 'Send "At 5 pm." to Events Team replying to Asha? Say yes or no.'
        await whatsapp_reply.handle(conv, "make it 6 pm", "voice")
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert link.asked[-1][1]["text"] == "At 6 pm." and conv.said[-1] == "Sent 1."

    run(steps)


# ---------- auto mode ----------

def auto_send(**changes) -> dict:
    """An auto send that meets every limit, with some arguments changed."""
    return {"group": EVENTS, "text": "At 5 pm.", "sender": "Asha", "auto": True, "message_time": NOW,
            "message_text": "When is the meeting?", "confidence": 0.95, **changes}


def test_every_auto_limit_is_checked(monkeypatch):
    assert wa_actions.auto_refusal(auto_send()) == "that group isn't in auto mode"
    community.set_mode(EVENTS, "auto")
    assert wa_actions.auto_refusal(auto_send()) == ""
    old = time.strftime("%H:%M, %d/%m/%Y", time.localtime(time.time() - 7 * 3600))
    refused = {
        "length": auto_send(text="x" * 301),
        "age": auto_send(message_time=old),
        "unreadable time": auto_send(message_time="yesterday"),
        "confidence": auto_send(confidence=0.5),
        "topic": auto_send(message_text="When do the exam marks come?"),
        "link": auto_send(text="See https://example.org"),
        "phone": auto_send(text="Call +91 98765 43210"),
    }
    for why, args in refused.items():
        assert wa_actions.auto_refusal(args), why
    settings = community.load()
    settings["people"] = [{"name": "asha", "rule": "ask"}]
    community.save(settings)
    assert "that person" in wa_actions.auto_refusal(auto_send())
    settings["people"] = []
    community.save(settings)
    wa_actions.SENT.extend({"at": time.time(), "auto": True, "deleted": False} for _ in range(10))
    assert "per hour" in wa_actions.auto_refusal(auto_send())
    wa_actions.SENT.clear()
    monkeypatch.setattr(community, "in_quiet_hours", lambda settings, hour, minute: True)
    assert wa_actions.auto_refusal(auto_send()) == "it's quiet hours"
    community.set_mode("Demo Council", "auto")  # the announcements group: never by itself
    assert wa_actions.auto_refusal(auto_send(group="Demo Council")) == "that group isn't in auto mode"


@pytest.mark.parametrize("asked", ["Tell me which reply you have ready.", "Tell me which reply to you already.",
                                   "What's the reply?", "read me the draft"])
def test_which_reply_is_ready_reads_the_draft_out(asked):
    """F266 (12-01 17:07): after "I have 1 reply ready …", "tell me which reply you have ready" went to Claude, which
    didn't know the draft. Asking which reply means one by one: the draft is read out, then asked."""
    community.set_mode(EVENTS, "draft")
    groups = [{"name": EVENTS, "items": [sorted_item(1, "can_answer", "Asha", "At 5 pm."),
                                         sorted_item(2, "needs_you", "Ravi")]}]

    async def steps(conv, link):
        whatsapp_reply.offer(groups)
        assert await whatsapp_reply.handle(conv, asked, "voice")
        assert conv.said[-2].startswith("2 to go. Events Team, Asha: When is the meeting?")
        assert '"At 5 pm."' in conv.said[-1] and not link.asked  # read out and asked; nothing sent

    run(steps)


def test_claude_is_told_the_ready_drafts_and_the_offer_is_remembered(monkeypatch):
    """F266: Claude's note about the check had only the spoken count ("1 reply ready"), not the draft. F269: the
    offer wasn't in "said lately", so its words were never speech hints."""
    from jarvis.services import delivery
    community.set_mode(EVENTS, "draft")
    groups = [{"name": EVENTS, "items": [sorted_item(1, "can_answer", "Asha", "At 5 pm."),
                                         sorted_item(2, "needs_you", "Ravi")]}]

    async def said(conv, text):
        return True

    async def no_auto(conv, groups, say):
        return None

    monkeypatch.setattr(whatsapp, "say", said)
    monkeypatch.setattr(whatsapp_auto, "run", no_auto)
    asyncio.run(whatsapp._tell(None, "One message needs you.", groups, groups))
    snapshot = orchestrator.snapshot()
    assert 'Ready reply to Events Team, Asha: When is the meeting? -> draft: "At 5 pm."' in snapshot
    assert "Needs the user: Events Team, Ravi: When is the meeting?" in snapshot
    lately = delivery.lately()[-1]
    assert lately["text"] == "WhatsApp: I have 1 reply ready. And 1 message needs you. Send it, or later?"
    assert "ready" in delivery.lately_terms() and "Asha" not in str(lately)  # Jarvis's words only, no chat data
    orchestrator.focus("whatsapp_check", "")


def test_auto_sends_without_asking_says_what_it_sent_and_keeps_the_rest_as_drafts():
    community.set_mode(EVENTS, "auto")
    groups = [{"name": EVENTS, "items": [sorted_item(1, "can_answer", "Asha", "At 5 pm."),
                                         sorted_item(2, "can_answer", "Ravi", "Ask the treasurer.",
                                                     text="Where is the money for the fest?")]}]

    async def steps(conv, link):
        said = []

        async def say(line):
            said.append(line)

        assert await whatsapp_auto.run(conv, groups, say) == 1
        assert said == ['I replied to Asha in Events Team: "At 5 pm.". Say undo that to take the last one back.']
        assert [a["text"] for _, a in link.asked] == ["At 5 pm."] and not conv.gate.pending  # no question
        assert wa_actions.SENT[-1]["auto"]
        # the money one is never sent by itself: it is offered as a draft instead
        assert whatsapp_reply.offer(groups) == \
            ' I have 1 reply ready. For Ravi in Events Team, who asked: "When is the meeting?" I\'d say:' \
            ' "Ask the treasurer." Send it, or later?'
        config.set_value("safety.level", "ask")  # at level "ask" nothing goes out by itself
        groups[0]["items"].append(sorted_item(3, "can_answer", "Mia", "Yes."))
        assert await whatsapp_auto.run(conv, groups, say) == 0

    run(steps)


def test_an_auto_send_whose_limit_breaks_before_it_runs_is_not_sent(monkeypatch):
    community.set_mode(EVENTS, "auto")

    async def steps(conv, link):
        action = Action("whatsapp.send", auto_send(), "whatsapp")
        community.set_mode(EVENTS, "draft")  # e.g. the owner switched it while the countdown ran
        outcome = await conv.gate.submit(action)
        assert outcome.status == "asked" and not link.asked  # no longer `change`: it asks like any send

    run(steps)


# ---------- the kill switch ----------

def test_stop_whatsapp_puts_every_auto_group_back_to_drafts():
    community.set_mode(EVENTS, "auto")
    community.set_mode("Tech Wing", "auto")

    class Bus:
        def publish(self, *args, **kwargs):
            pass

    async def steps(conv, link):
        conv.bus = Bus()
        whatsapp_reply.offer([{"name": EVENTS, "items": [sorted_item(1, "needs_you", "Asha")]}])
        assert not await whatsapp_reply.handle(conv, "stop whatsapp", "voice")  # the loop lets the switch through
        await controls.run(conv, "whatsapp_off", "guest")  # even a voice that isn't yours may stop it
        assert conv.said[-1] == "WhatsApp stopped. 2 auto groups back to drafts."
        assert {g["mode"] for g in community.load()["groups"]} == {"draft", "read"}
        assert not whatsapp_reply.active()

    run(steps)


# ---------- the gaps closed: test chat, paragraphs, time formats, limits, the screen's Yes ----------

def test_the_test_chat_is_reachable_only_by_test_requests():
    from jarvis.whatsapp.channel import Channel

    async def go():
        link = Channel()

        class Writer:  # connected; the "extension" answers nothing (the boundary refuses before that)
            def write(self, data):
                pass

            async def drain(self):
                pass

            def is_closing(self):
                return False

        link.writer = Writer()
        with pytest.raises(community.Outside):  # no test chat set yet
            await link.request("send", {"group": "Me"}, timeout=0.01, test=True)
        settings = community.load()
        settings["test_chat"] = "Me"
        community.save(settings)
        with pytest.raises(community.Outside):  # a normal request can't name it
            await link.request("send", {"group": "Me"}, timeout=0.01)
        with pytest.raises(community.Outside):  # a test request can't name a community group
            await link.request("send", {"group": EVENTS}, timeout=0.01, test=True)
        with pytest.raises(TimeoutError):  # the test chat itself passes the boundary (then waits for an answer)
            await link.request("send", {"group": "Me"}, timeout=0.01, test=True)

    asyncio.run(go())


def test_long_replies_keep_their_paragraphs(monkeypatch):
    said = "reply that thanks everyone new paragraph the meeting is at 5 new line in the hall"
    assert whatsapp_reply.reply_words(said) == "thanks everyone\n\nthe meeting is at 5\nin the hall"
    assert wa_actions.tidy("  a   b \n\n\n\n c ") == "a b\n\nc"

    async def steps(conv, link):
        outcome = await conv.gate.submit(Action("whatsapp.send", {"group": EVENTS, "text": "one\n\ntwo"}, "voice"))
        await conv.gate.answer(outcome.token, True, "voice")
        assert link.asked[-1][1]["text"] == "one\n\ntwo"  # the extension types Shift+Enter between lines

    run(steps)


def test_message_times_in_several_formats():
    now = time.localtime()
    assert abs(wa_actions.message_age_hours(time.strftime("%H:%M, %d/%m/%Y", now))) < 0.1
    twelve = time.strftime("%I:%M %p, %d/%m/%Y", now).lower()  # Chrome's narrow space before "pm"
    assert abs(wa_actions.message_age_hours(twelve)) < 0.1
    assert abs(wa_actions.message_age_hours(time.strftime("[%H:%M, %d.%m.%Y]", now))) < 0.1
    assert wa_actions.message_age_hours("yesterday") is None
    assert wa_actions.message_age_hours("10:00, 01/01/2099") is None  # in the future: not trusted


def test_limits_are_checked_before_they_are_saved():
    saved = community.set_limits({"max_chars": 200, "quiet_from": "22:30", "always_ask_topics": ["Budget", "budget"],
                                  "people": [{"name": "Asha", "rule": "skip"}], "context_messages": 80,
                                  "day_start_hour": 4, "summary_hours": 12})
    assert saved["limits"]["max_chars"] == 200 and saved["limits"]["quiet_from"] == "22:30"
    assert saved["limits"]["always_ask_topics"] == ["Budget"] and saved["people"] == [{"name": "Asha", "rule": "skip"}]
    assert community.load()["context_messages"] == 80 and community.load()["day_start_hour"] == 4
    for wrong in ({"max_chars": 5000}, {"per_hour": True}, {"quiet_to": "25:00"}, {"people": "Asha"},
                  {"people": [{"name": "Asha", "rule": "maybe"}]}, {"people": [{"name": "Asha", "rule": "ask"},
                                                                            {"name": "asha", "rule": "skip"}]},
                  {"always_ask_topics": [""]}, {"surprise": 1}, {"day_start_hour": 13}, {"day_start_hour": True},
                  {"summary_hours": 0}, {"summary_hours": 25}):
        with pytest.raises(ValueError):
            community.set_limits(wrong)
    assert community.load()["limits"]["max_chars"] == 200  # nothing changed by a refused edit


def test_a_yes_on_the_screen_moves_the_loop_on(monkeypatch):
    polish_with(monkeypatch, "On my way.")
    groups = [{"name": EVENTS, "items": [sorted_item(1, "needs_you", "Asha"), sorted_item(2, "needs_you", "Ravi")]}]

    async def steps(conv, link):
        whatsapp_reply.offer(groups)
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "on my way", "voice")
        await conv.answer(True, "ui", whatsapp_reply.STATE["token"])  # the web page's Yes button
        assert link.asked[-1][1]["text"] == "On my way."
        assert conv.said[-1].startswith("Events Team, Ravi:")  # the next one, without another word from you

    run(steps)


def test_test_sends_and_deletes_go_only_to_the_test_chat():
    settings = community.load()
    settings["test_chat"] = "Me"
    community.save(settings)

    async def steps(conv, link):
        loop = asyncio.get_running_loop()
        said = await loop.run_in_executor(None, wa_actions.test_send, "hello\nthere")
        assert said == "Sent to your test chat." and link.asked[-1] == ("send", {"group": "Me", "text": "hello\nthere",
                                                                                 "reply_to": ""})
        assert not wa_actions.SENT  # test sends are never in "Sent today" or "undo that"
        assert await loop.run_in_executor(None, wa_actions.test_delete) == "Deleted it for everyone."
        assert link.asked[-1] == ("delete_own", {"group": "Me", "message": "true_x_100", "text": "hello\nthere"})

    run(steps)


# ---------- deleting Jarvis's own message (D106) ----------

def sent_now(group: str, text: str, message_id: str, ago: float = 0) -> None:
    """One of Jarvis's sends, as actions/whatsapp.py records it."""
    wa_actions.SENT.append({"at": time.time() - ago, "group": group, "text": text, "message_id": message_id,
                            "status": "sent", "deleted": False, "described": "", "auto": False})


def test_a_delete_without_a_message_id_finds_jarvis_s_last_send_in_that_group():
    # live bug (2026-11-16): Claude asked for a delete without the id; the yes was refused with a wrong reason
    sent_now(EVENTS, "first", "AAA1")
    sent_now("Tech Wing", "elsewhere", "BBB2")

    async def steps(conv, link):
        outcome = await conv.gate.submit(Action("whatsapp.delete_own", {"group": EVENTS, "text": "first"}, "claude"))
        done = await conv.gate.answer(outcome.token, True, "voice")
        assert done[0].message == "Deleted it for everyone."
        assert link.asked[-1] == ("delete_own", {"group": EVENTS, "message": "AAA1", "text": "first"})  # that group's

    run(steps)


def test_delete_the_last_message_i_sent_finds_yours_whoever_typed_it(monkeypatch):
    # D107: "delete the last message I sent" = your newest message there, typed by you or sent by Jarvis
    monkeypatch.setattr(orchestrator, "answering", lambda: "claude")

    async def steps(conv, link):
        conv.whatsapp = link
        link.newest_own = {"found": True, "id": "CCC3", "text": "typed on my phone", "time": NOW}
        text, failed = await whatsapp.tool(conv, {"op": "delete", "group": "events team"})
        assert not failed and 'Delete your message "typed on my phone" in Events Team for everyone?' in text
        assert [c for c, _ in link.asked] == ["last_own"]  # only looked: nothing deleted before the yes
        await conv.answer(True, "voice")
        assert link.asked[-1] == ("delete_own", {"group": EVENTS, "message": "CCC3", "text": "typed on my phone"})
        # too old for your delete time (10 minutes)
        old = time.strftime("%H:%M, %d/%m/%Y", time.localtime(time.time() - 3600))
        link.newest_own = {"found": True, "id": "DDD4", "text": "old one", "time": old}
        text, failed = await whatsapp.tool(conv, {"op": "delete", "group": "events"})
        assert failed and "more than 10 minutes old" in text and not conv.gate.pending
        # none of yours there
        link.newest_own = {"found": False}
        text, failed = await whatsapp.tool(conv, {"op": "delete", "group": "tech"})
        assert failed and "can't see a message of yours in Tech Wing" in text

    run(steps)


def test_the_delete_time_is_yours_to_set_and_is_checked_again_after_the_yes():
    sent_now(EVENTS, "old", "AAA1", ago=11 * 60)
    assert "more than 10 minutes ago" in wa_actions.deletable(EVENTS)[1]
    community.set_limits({"undo_minutes": 30})
    assert wa_actions.deletable(EVENTS)[0]["message_id"] == "AAA1"
    with pytest.raises(ValueError):
        community.set_limits({"undo_minutes": 0})

    async def steps(conv, link):
        outcome = await conv.gate.submit(Action("whatsapp.delete_own", {"group": EVENTS, "text": "old"}, "voice"))
        community.set_limits({"undo_minutes": 5})  # shortened while the question was open
        done = await conv.gate.answer(outcome.token, True, "voice")
        assert done[0].status == "failed" and "more than 5 minutes ago" in done[0].message and not link.asked

    run(steps)


def test_whatsapp_actions_are_never_reached_through_run_action_or_find_action():
    from jarvis.brain.claude import tools

    with pytest.raises(ValueError, match="only through the whatsapp tool"):
        tools.to_actions("run_action", {"kind": "whatsapp.send", "args": {"group": EVENTS, "text": "hi"}})
    assert "whatsapp." not in tools.to_actions("find_action", {"query": "whatsapp send delete message"})


# ---------- editing your own message (F141) and tagging people (F142) ----------

def test_edit_the_last_message_changes_it_in_place_after_a_yes(monkeypatch):
    """F141 (11-23 15:51): "Edit the last send message. It's Rahul, not Hush" deleted the message and sent a new
    one. Now op edit reads back old -> new, and on yes WhatsApp's own Edit changes that same message."""
    monkeypatch.setattr(orchestrator, "answering", lambda: "claude")

    async def steps(conv, link):
        conv.whatsapp = link
        link.newest_own = {"found": True, "id": "EEE5", "text": "Hush, make the reel today", "time": NOW}
        text, failed = await whatsapp.tool(conv, {"op": "edit", "group": "events", "old": "hush", "new": "Rahul"})
        assert not failed and ('from "Hush, make the reel today" to "Rahul, make the reel today"' in text), text
        assert [c for c, _ in link.asked] == ["last_own"]  # only looked: nothing changed before the yes
        await conv.answer(True, "voice")
        assert link.asked[-1] == ("edit_own", {"group": EVENTS, "message": "EEE5", "text": "Hush, make the reel today",
                                               "new": "Rahul, make the reel today"})
        assert not any(c in ("delete_own", "send") for c, _ in link.asked)  # never delete + send

    run(steps)


def test_an_edit_that_is_too_old_or_names_no_words_in_the_message_does_nothing(monkeypatch):
    """F141: WhatsApp edits only for 15 minutes; words that aren't in the message get a question, not a guess."""
    monkeypatch.setattr(orchestrator, "answering", lambda: "claude")

    async def steps(conv, link):
        conv.whatsapp = link
        old = time.strftime("%H:%M, %d/%m/%Y", time.localtime(time.time() - 20 * 60))
        link.newest_own = {"found": True, "id": "FFF6", "text": "see you at 5", "time": old}
        text, failed = await whatsapp.tool(conv, {"op": "edit", "group": "events", "old": "5", "new": "6"})
        assert failed and "more than 15 minutes old" in text and "Don't delete or resend" in text
        link.newest_own = {"found": True, "id": "GGG7", "text": "see you at 5", "time": NOW}
        text, failed = await whatsapp.tool(conv, {"op": "edit", "group": "events", "old": "Hush", "new": "Rahul"})
        assert failed and "which words to change" in text and not conv.gate.pending

    run(steps)


def test_the_new_words_of_an_edit():
    """F141: old -> new replaces whole words, any capitals, every time; text = the whole new message."""
    assert whatsapp_direct.edited_words("Hush, the reel. Thanks hush!", {"old": "hush", "new": "Rahul"}) \
        == "Rahul, the reel. Thanks Rahul!"
    assert whatsapp_direct.edited_words("Hushed tones", {"old": "hush", "new": "Rahul"}) == ""  # not a whole word
    assert whatsapp_direct.edited_words("anything", {"text": "  the whole  new message "}) == "the whole new message"


def test_tags_are_read_from_the_users_words():
    """F142: "tag Rahul and Riya", "tag everyone": names in order, everyone = WhatsApp's @all, no repeats."""
    assert whatsapp_direct.tag_list("Rahul, @Riya and rahul") == ["Rahul", "Riya"]
    assert whatsapp_direct.tag_list("everyone") == ["all"] and whatsapp_direct.tag_list("") == []


def test_a_tagged_send_reads_back_who_is_tagged_and_asks_the_extension_to_mention_them(monkeypatch):
    """F142: "tag Rahul and say make the reel": the read-back names Rahul, and the extension gets the tags."""
    monkeypatch.setattr(orchestrator, "answering", lambda: "claude")
    polish_with(monkeypatch, "Make the reel today.")

    async def steps(conv, link):
        conv.whatsapp = link
        text, failed = await whatsapp.tool(conv, {"op": "send", "group": "events", "text": "make the reel today",
                                                  "tag": "Rahul"})
        assert not failed and "tagging Rahul" in text, text
        await conv.answer(True, "voice")
        cmd, args = link.asked[-1]
        assert cmd == "send" and args["tags"] == ["Rahul"] and args["text"] == "Make the reel today."

    run(steps)


def test_people_from_the_last_check_help_speech_hear_their_names(monkeypatch):
    """F140 (11-23): "Rahul" was heard as "Hush", then "Rahool". The senders of the last check join the speech
    engine's keyterms after the group names (never phone numbers)."""
    monkeypatch.setitem(whatsapp.LAST, "groups", [{"name": EVENTS, "items": [
        {"sender": "Rahul Kumar"}, {"sender": "+91 98765 43210"}, {"sender": "Rahul Kumar"}, {"sender": "Asha"}]}])
    terms = whatsapp.group_keyterms()
    assert terms[-2:] == ["Rahul Kumar", "Asha"] and not any("98765" in t for t in terms)


def test_an_all_tag_left_as_plain_words_is_said_never_passed_off_as_done():
    """F144 (11-23 17:28): an "@all" that wasn't a real mention was reported as an all-tag. When the extension says
    @all stayed as plain words (the group has no @all for you), the result says so."""
    async def steps(conv, link):
        async def request(cmd, args=None, timeout=0, test=False):
            link.asked.append((cmd, dict(args or {})))
            return {"id": "true_x_200", "status": "sent", "text": "@all join the meet", "plain_tags": ["all"]}
        link.request = request
        outcome = await conv.gate.submit(Action("whatsapp.send", {"group": EVENTS, "text": "join the meet",
                                                                  "tags": ["all"]}, "voice"))
        done = await conv.gate.answer(outcome.token, True, "voice")
        assert "Sent to Events Team." in done[0].message and "went as plain words" in done[0].message
        assert link.asked[-1][1]["tags"] == ["all"]
        assert wa_actions.SENT[-1]["text"] == "@all join the meet"  # as shown: a later delete finds it

    run(steps)


# ---------- v1.46 part 12 (D314): a rule per person ----------

def test_old_always_ask_people_become_ask_rules():
    """An old whatsapp.toml with always_ask_people loads as rule "ask" for each name, and the first save writes
    the new form without the old key."""
    file = community.settings_file()
    file.write_text('always_ask_people = ["Asha", "Rahul"]\n' + file.read_text())  # top-level keys go first
    settings = community.load()
    assert settings["people"] == [{"name": "Asha", "rule": "ask"}, {"name": "Rahul", "rule": "ask"}]
    assert "always_ask_people" not in settings
    community.save(settings)
    text = file.read_text()
    assert "always_ask_people" not in text and "people" in text
    assert community.load()["people"] == settings["people"]  # the new form reads back the same
    assert community.person_rule(settings, "Rahul Kumar") == "ask" and community.person_rule(settings, "Meena") == ""


def test_the_strictest_matching_rule_wins():
    settings = {"people": [{"name": "Asha", "rule": "skip"}, {"name": "Asha Rao", "rule": "draft"},
                           {"name": "rao", "rule": "ask"}, {"name": " ", "rule": "ask"}]}
    assert community.person_rule(settings, "asha rao") == "ask"
    assert community.person_rule(settings, "Asha Nair") == "skip"
    assert community.person_rule({"people": [{"name": "Asha Rao", "rule": "draft"}]}, "ASHA RAO") == "draft"


def test_draft_rule_drafts_but_never_auto_sends():
    community.set_mode(EVENTS, "auto")
    assert wa_actions.auto_refusal(auto_send()) == ""
    for rule in ("draft", "ask", "skip"):
        community.set_people([{"name": "Asha", "rule": rule}])
        assert "rule for that person" in wa_actions.auto_refusal(auto_send()), rule
    # the sorter keeps a "draft" person's draft, and drops an "ask" person's
    settings = community.load()
    items = [sorted_item(1, "can_answer", "Asha", draft="At 5 pm.")]
    settings["people"] = [{"name": "Asha", "rule": "draft"}]
    assert whatsapp_sort.apply_person_rules(settings, items)[0]["draft"] == "At 5 pm."
    settings["people"] = [{"name": "Asha", "rule": "ask"}]
    kept = whatsapp_sort.apply_person_rules(settings, items)[0]
    assert kept["draft"] == "" and kept["category"] == "needs_you"  # always needs you, no draft
    assert "Asha" in whatsapp_sort.people_text(settings)


def test_skip_rule_leaves_the_digest(monkeypatch):
    """A skipped person's messages are still read, but their items never reach the digest or the "needs you" list."""
    community.set_people([{"name": "Asha", "rule": "skip"}])

    async def haiku(system, text):
        assert "Asha" in system  # the instructions say who is only context
        return json.dumps({"summary": "chat", "items": [
            {"id": "m1", "category": "needs_you", "question_for_you": "Can you pay?", "confidence": 0.9},
            {"id": "m2", "category": "needs_you", "question_for_you": "Can you come?", "confidence": 0.9}]})

    monkeypatch.setattr(orchestrator, "ask_once", haiku)
    messages = [{"id": "false_x_1", "sender": "Asha", "text": "pay please", "time": NOW},
                {"id": "false_x_2", "sender": "Rahul", "text": "come over", "time": NOW}]
    group = asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 2, messages, save=False))
    assert [i["sender"] for i in group["items"]] == ["Rahul"]
    said = whatsapp_sort.digest([{**group, "new": 2}])
    assert "come" in said and "pay" not in said and "1 needs you" in said


def test_skip_rule_still_shows_a_mention_of_you():
    """R11: a skipped person's message that @mentions the owner is kept as needs_you, with no draft."""
    settings = community.load()
    settings["people"] = [{"name": "Asha", "rule": "skip"}]
    tag = {**sorted_item(1, "can_answer", "Asha", draft="Sure."), "mentions_you": True}
    plain = sorted_item(2, "needs_you", "Asha")
    kept = whatsapp_sort.apply_person_rules(settings, [tag, plain])
    assert [i["message_id"] for i in kept] == ["false_x_1"]
    assert kept[0]["category"] == "needs_you" and kept[0]["draft"] == ""


def test_person_rule_change_needs_fingerprint_from_the_phone():
    """whatsapp_people is owner-only: unsigned from the phone is refused, the command itself refuses a phone origin,
    and a signed one saves the rules."""
    from tests.test_phone_server import auth, pair, run_phone

    assert "whatsapp_people" in phone.SIGNED_OK and "whatsapp_people" not in phone.PHONE_OK
    commands = whatsapp_commands.WhatsAppCommands()
    people = [{"name": "Asha", "rule": "ask"}]
    with pytest.raises(PermissionError):
        asyncio.run(commands.cmd_whatsapp_people({"people": people}, "remote:abc"))
    assert community.load()["people"] == []
    done = asyncio.run(commands.cmd_whatsapp_people({"people": people}, "signed:abc"))
    assert done == {"people": people} and community.load()["people"] == people
    with pytest.raises(ValueError):
        asyncio.run(commands.cmd_whatsapp_people({"people": [{"name": "X", "rule": "never"}]}, "ui"))

    async def handler(args, origin):
        return "ok"

    async def check(client, server, conv):
        token = pair()["token"]
        return (await client.post("/api/whatsapp_people", headers=auth(token), json={"people": []})).status

    assert run_phone(check, {"whatsapp_people": handler}) == 403  # plain phone requests can't change it
