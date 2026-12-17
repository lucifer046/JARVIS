"""WhatsApp in your own words and the group modes (v1.19 part 6): "reply that …" through Claude's tool, ready
drafts ("send all, or one by one?"), auto mode's limits and report, and the "stop WhatsApp" kill switch.

Every name here is made up (whatsapp.md §5). No test touches WhatsApp: the extension is FakeLink, and the
loop's conversation is the small Conv from test_whatsapp_reply.
"""

import asyncio
import time

import pytest

from jarvis.actions import whatsapp as wa_actions
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import config
from jarvis.services import controls, whatsapp, whatsapp_auto, whatsapp_direct, whatsapp_reply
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
