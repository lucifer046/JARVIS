"""The WhatsApp reply loop and sending (v1.19 part 5): the gate's read-back, yes / no / skip / later, what the
owner's words mean (Claude decides, D335), "undo that" within 2 minutes, and what was sent today.

Every name here is made up (whatsapp.md §5). No test touches WhatsApp: the extension is FakeLink, which
records what it was asked and answers like the real one.
"""

import asyncio
import json
import time

import pytest

from jarvis.actions import whatsapp as wa_actions
from jarvis.actions.gate import Gate
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.services import whatsapp, whatsapp_compose, whatsapp_direct, whatsapp_due, whatsapp_reply
from jarvis.whatsapp import community

EVENTS = "𝘌𝘷𝘦𝘯𝘵𝘴 𝘛𝘦𝘢𝘮 • 2026-27"


@pytest.fixture(autouse=True)
def fresh_state():
    """The loop and today's sends are module state: every test starts without them."""
    whatsapp_reply.end()
    wa_actions.SENT.clear()
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Tech Wing"}])
    community.set_limits({"quiet_from": "00:00", "quiet_to": "00:00"})  # never quiet: daytime tests at any hour (F505)
    yield
    whatsapp_reply.end()
    wa_actions.SENT.clear()


class FakeLink:
    """Stands in for the extension's channel: answers send / delete_own like the real one; records requests."""

    def __init__(self, sent_id: str = "true_x_100"):
        self.connected, self.asked, self.sent_id = True, [], sent_id
        self.newest_own = {"found": False}  # what last_own answers: your newest message in the chat

    async def request(self, cmd, args=None, timeout=0, test=False):
        self.asked.append((cmd, dict(args or {})))
        if cmd == "send":
            return {"id": self.sent_id, "status": "sent"}
        if cmd == "last_own":
            return self.newest_own
        if cmd == "delete_own":
            return {"id": args["message"], "deleted": True}
        if cmd == "edit_own":
            return {"id": args["message"], "edited": True, "text": args["new"]}
        raise AssertionError(f"unexpected {cmd}")


class Conv:
    """The parts of the conversation the loop uses: a real gate, and speech written down."""

    def __init__(self):
        self.gate, self.said = Gate(), []

    async def speak(self, text):
        self.said.append(text)

    async def report(self, outcome):
        self.said.append(f"{outcome.message} Say yes or no." if outcome.status == "asked" else outcome.message)

    async def answer(self, yes, origin, token=None):
        """Like conversation.answer(): the gate, the spoken outcome, then the reply loop goes on."""
        asked = self.gate.pending.get(token) if token else self.gate.latest()
        outcomes = await self.gate.answer(token, yes, origin)
        for outcome in outcomes:
            await self.report(outcome)
        if asked:
            await whatsapp_reply.after_answer(self, asked.token, yes, outcomes, origin)
        return outcomes


def needs(n: int, sender: str, question: str, mentions: bool = False) -> dict:
    """A needs-you item as the sorting gives it."""
    return {"category": "needs_you", "message_id": f"false_x_{n}", "sender": sender, "question": question,
            "reason": "", "mentions_you": mentions}


GROUPS = [{"name": EVENTS, "items": [needs(1, "Asha", "Is the venue confirmed?")]},
          {"name": "Tech Wing", "items": [needs(2, "Ravi", "Can you review the poster?", mentions=True),
                                          {"category": "fyi", "message_id": "false_x_3", "sender": "Ravi",
                                           "question": "", "reason": "", "mentions_you": False}]}]


def run(steps):
    """Run an async test body with a FakeLink wired into the WhatsApp actions; returns (conv, link)."""
    async def go():
        conv, link = Conv(), FakeLink()
        wa_actions.use(link, asyncio.get_running_loop())
        await steps(conv, link)
        return conv, link
    return asyncio.run(go())


UNDERSTANDING = "Answer with ONLY one JSON object"  # words only the loop's understanding request (D335) has


def claude_with(monkeypatch, answer="Yes, it's confirmed.", do="send"):
    """Claude, faked (records what each request was given). The loop's understanding step (D335) gets
    {"do": do, "text": answer}; any other request (a reply written from the chat) gets `answer` itself."""
    given = []

    async def claude(system, text, *_, **__):
        given.append(text)
        if UNDERSTANDING in system:
            return json.dumps({"do": do, "text": answer if do == "send" else ""})
        return answer

    monkeypatch.setattr(orchestrator, "ask_once", claude)
    return given


def test_the_loop_reads_back_sends_on_yes_and_goes_on(monkeypatch):
    given = claude_with(monkeypatch)

    async def steps(conv, link):
        assert whatsapp_reply.offer(GROUPS) == " Shall we go through them?"
        assert await whatsapp_reply.handle(conv, "yes", "voice")
        # mentions first: Ravi's item comes before Asha's
        assert conv.said[-1] == ("2 to go. Tech Wing, Ravi: Can you review the poster? Shall I write a reply? "
                                 "Say yes, tell me what to send, or skip.")
        assert await whatsapp_reply.handle(conv, "skip", "voice")
        assert conv.said[-1].startswith("Events Team, Asha: Is the venue confirmed?")
        assert await whatsapp_reply.handle(conv, "yes it is confirmed", "voice")
        assert conv.said[-1] == 'Send "Yes, it\'s confirmed." to Events Team replying to Asha? Say yes or no.'
        assert not link.asked  # nothing leaves before the yes
        assert await whatsapp_reply.handle(conv, "yes", "voice")
        assert link.asked == [("send", {"group": EVENTS, "text": "Yes, it's confirmed.", "reply_to": "false_x_1"})]
        assert conv.said[-2:] == ["Sent to Events Team.", "Sent 1. Skipped 1."]

    run(steps)
    assert "<untrusted>" in given[0] and "yes it is confirmed" in given[0]  # the message is data, never orders
    assert [s["text"] for s in wa_actions.sent_today()] == ["Yes, it's confirmed."]


def test_a_message_that_needs_you_is_written_on_yes(monkeypatch):
    """F245 (11-30 12:57): "write the PR text for the event" was only reported; now Jarvis offers to write it, and
    a plain yes has it written in context and read back (nothing leaves before the second yes)."""
    given = claude_with(monkeypatch, "Sure, I'll review the poster tonight.")

    async def steps(conv, link):
        whatsapp_reply.offer(GROUPS)
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert conv.said[-1].endswith("Shall I write a reply? Say yes, tell me what to send, or skip.")
        assert await whatsapp_reply.handle(conv, "yes please", "voice")
        assert conv.said[-1] == ('Send "Sure, I\'ll review the poster tonight." to Tech Wing replying to Ravi? '
                                 "Say yes or no.")
        assert not link.asked

    run(steps)
    assert len(given) == 1  # written once, by compose (not the user's "yes" tidied into a reply)


def test_no_asks_again_and_new_words_replace_the_draft(monkeypatch):
    claude_with(monkeypatch, "Tomorrow.")

    async def steps(conv, link):
        whatsapp_reply.offer(GROUPS[:1])
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "tomorrow", "voice")
        await whatsapp_reply.handle(conv, "no", "voice")
        assert conv.said[-2:] == ["Okay, I won't.", "What should I send instead? Or say skip."]
        await whatsapp_reply.handle(conv, "tomorrow", "voice")
        await whatsapp_reply.handle(conv, "make it today", "voice")  # a corrected reply while asked
        assert len(conv.gate.pending) == 1  # the first read-back was withdrawn
        await whatsapp_reply.handle(conv, "later", "voice")
        assert not conv.gate.pending and conv.said[-1] == "Nothing sent. 1 left for later."
        assert not link.asked

    run(steps)


def test_only_the_owner_drives_the_loop_and_other_words_step_aside():
    async def steps(conv, link):
        whatsapp_reply.offer(GROUPS)
        assert not await whatsapp_reply.handle(conv, "yes", "guest")  # a voice that isn't yours
        assert not await whatsapp_reply.handle(conv, "what's the weather", "voice")  # not an answer: normal turn
        assert not whatsapp_reply.active()
        assert await whatsapp_reply.handle(conv, "reply to them", "voice")  # but it can be started again
        assert "Shall I write a reply?" in conv.said[-1]

    run(steps)
    assert whatsapp_reply.offer([{"name": EVENTS, "items": []}]) == ""  # nothing needs you: nothing offered


def test_a_request_for_jarvis_steps_out_of_the_loop(monkeypatch):
    """Live 2026-11-17: "open press relations group and give me the summary" was read back as a reply."""
    claude_with(monkeypatch)

    async def steps(conv, link):
        whatsapp_reply.offer(GROUPS)
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert not await whatsapp_reply.handle(conv, "Okay, open tech wing group and give me the summary", "voice")
        assert not whatsapp_reply.active()  # stepped aside: the normal turn answers it
        assert await whatsapp_reply.handle(conv, "reply to them", "voice")  # back at the same message
        assert "Ravi: Can you review the poster?" in conv.said[-1]
        await whatsapp_reply.handle(conv, "check it tonight", "voice")  # a reply: no command word after "check"
        assert conv.gate.pending  # read back, asked
        assert not await whatsapp_reply.handle(conv, "close whatsapp right now", "voice")
        assert not conv.gate.pending  # the open read-back was withdrawn
        assert not link.asked  # nothing was sent

    run(steps)


def test_skip_words_skip_and_a_lone_escape_is_a_real_reply(monkeypatch):
    """F22: "The skip." skips. The local engine's mishearings ("Esquipa") went with it (D176), so "Escape"
    alone is a real reply."""
    claude_with(monkeypatch, "Escape")

    async def steps(conv, link):
        whatsapp_reply.offer(GROUPS)
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert await whatsapp_reply.handle(conv, "The skip.", "voice")
        assert conv.said[-1].startswith("Events Team, Asha:")  # skipped to the next one
        assert await whatsapp_reply.handle(conv, "Escape", "voice")  # a real reply
        assert conv.said[-1].startswith('Send "Escape"')

    run(steps)


def test_jarvis_suggests_its_own_reply_for_what_needs_you(monkeypatch):
    """D114: "Sir, should I send this reply: '…'? Or if you have something to reply, please speak it." One yes
    sends the suggestion; the owner's own words replace it."""
    claude_with(monkeypatch, "Can't make it today, sorry!")
    asking = needs(1, "Asha", "Can you come to the 6 pm meet?") | {"draft_reply": ""}
    groups = [{"name": EVENTS, "items": [dict(asking, draft="Sure, see you at 6!"),
                                         dict(needs(2, "Ravi", "Budget okay?"), draft="Looks good to me.")]}]

    async def steps(conv, link):
        whatsapp_reply.offer(groups)
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert conv.said[-1] == ('Sir, should I send this reply: "Sure, see you at 6!"? '
                                 "Or if you have something to reply, please speak it.")
        assert not link.asked  # nothing leaves before the yes
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert link.asked[-1][1]["text"] == "Sure, see you at 6!"
        assert conv.said[-1].startswith('Sir, should I send this reply: "Looks good to me."')
        await whatsapp_reply.handle(conv, "I can't make it today", "voice")  # own words replace the suggestion
        assert conv.said[-1].startswith('Send "Can\'t make it today, sorry!"')

    run(steps)


def test_skip_right_after_the_loop_ended_is_not_skip_this_song(monkeypatch):
    claude_with(monkeypatch)

    async def steps(conv, link):
        whatsapp_reply.offer([GROUPS[0]])
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "skip", "voice")  # the last one: the loop ends
        assert conv.said[-1] == "Nothing sent. Skipped 1."
        assert await whatsapp_reply.handle(conv, "skip", "voice")  # live 2026-11-17: became "next track"
        assert conv.said[-1] == "That was the last one."
        whatsapp_reply.FINISHED["at"] = 0.0
        assert not await whatsapp_reply.handle(conv, "skip", "voice")  # long after: a normal command again

    run(steps)


def test_a_send_outside_the_community_never_leaves(monkeypatch):
    async def steps(conv, link):
        outcome = await conv.gate.submit(Action("whatsapp.send", {"group": "Family", "text": "hi"}, "voice"))
        assert outcome.status == "asked"  # floor: always asked, at every level
        done = await conv.gate.answer(outcome.token, True, "voice")
        assert done[0].status == "failed" and "isn't one of your chats" in done[0].message
        assert not link.asked

    run(steps)


def test_a_send_not_shown_as_yours_is_said_honestly_never_as_failed():
    # live bug (2026-11-16): messages went out, Jarvis said "failed", and a second send was asked for
    async def steps(conv, link):
        link.sent_id = ""  # Send was pressed, but no message of yours appeared in the chat
        outcome = await conv.gate.submit(Action("whatsapp.send", {"group": EVENTS, "text": "hi"}, "voice"))
        done = await conv.gate.answer(outcome.token, True, "voice")
        assert "It may have gone out: please check WhatsApp before we try again." in done[0].message
        assert wa_actions.SENT[-1]["status"] == "unconfirmed"  # listed in "Sent today" …
        assert wa_actions.last_send() is None  # … but never deleted by "undo that": it has no id

    run(steps)


def test_a_send_whose_text_couldnt_be_read_back_says_so(monkeypatch):
    async def steps(conv, link):
        async def answer(cmd, args=None, timeout=0, test=False):
            link.asked.append((cmd, dict(args or {})))
            return {"id": "true_x_5", "status": "sent", "checked": False, "detail": "text read back differently"}

        link.request = answer
        outcome = await conv.gate.submit(Action("whatsapp.send", {"group": EVENTS, "text": "hi"}, "voice"))
        done = await conv.gate.answer(outcome.token, True, "voice")
        assert done[0].message == "Sent to Events Team, but I couldn't double-check its text in the chat."
        assert wa_actions.last_send()["message_id"] == "true_x_5"  # it did go out: "undo that" can delete it

    run(steps)


def test_only_one_whatsapp_send_question_is_open_at_a_time(monkeypatch):
    claude_with(monkeypatch, "Okay.")
    groups = [{"name": EVENTS, "items": [{"category": "needs_you", "message_id": "false_x_1", "sender": "Asha",
                                          "question": "Venue?", "reason": "", "mentions_you": False}]}]

    async def steps(conv, link):
        await whatsapp_direct.direct(conv, {"text": "first"}, groups, "claude")
        await whatsapp_direct.direct(conv, {"text": "second"}, groups, "claude")  # asked again (Claude asked twice)
        assert len(conv.gate.pending) == 1  # the older question was withdrawn: a yes sends only the newest
        await conv.answer(True, "overlay")
        assert len(link.asked) == 1

    run(steps)


def test_undo_that_deletes_the_last_send_only_after_a_yes_and_within_your_time():
    async def steps(conv, link):
        outcome = await conv.gate.submit(Action("whatsapp.send", {"group": EVENTS, "text": "oops",
                                                                  "sender": "Asha"}, "voice"))
        await conv.gate.answer(outcome.token, True, "voice")
        assert await whatsapp_direct.undo_send(conv, "voice")
        assert conv.said[-1] == 'Delete your message "oops" in Events Team for everyone? Say yes or no.'
        assert [c for c, _ in link.asked] == ["send"]  # asked, not yet deleted
        await conv.answer(True, "voice")
        assert link.asked[-1] == ("delete_own", {"group": EVENTS, "message": "true_x_100", "text": "oops"})
        assert wa_actions.SENT[-1]["deleted"] and conv.said[-1] == "Deleted it for everyone."
        assert not await whatsapp_direct.undo_send(conv, "voice")  # nothing left: the gate's undo answers
        # a second send, too old to delete
        outcome = await conv.gate.submit(Action("whatsapp.send", {"group": EVENTS, "text": "late"}, "voice"))
        await conv.gate.answer(outcome.token, True, "voice")
        wa_actions.SENT[-1]["at"] -= wa_actions.undo_window_s() + 1  # 10 minutes unless you changed it
        assert await whatsapp_direct.undo_send(conv, "voice")
        assert "more than 10 minutes ago" in conv.said[-1] and not conv.gate.pending

    run(steps)


def test_that_group_means_the_chat_just_read(monkeypatch):
    """F2 (11-17 17:49): "check group X" then "delete my last message there" must go to X with no second name;
    Claude is told the chat in focus; a closed chat is forgotten."""
    from datetime import datetime

    monkeypatch.setattr(orchestrator, "answering", lambda: "claude")
    sent_now = datetime.now().strftime("%H:%M, %d/%m/%Y")

    async def steps(conv, link):
        conv.whatsapp = link
        await whatsapp_direct.open_or_close(conv, "open", "tech wing", "claude")
        assert whatsapp_reply.focus_group() == "Tech Wing"
        assert "WhatsApp chat in focus: Tech Wing" in orchestrator.snapshot()
        link.newest_own = {"found": True, "id": "EEE5", "text": "see you there", "time": sent_now}
        text, failed = await whatsapp.tool(conv, {"op": "delete"})  # no group named
        assert not failed and link.asked[-1] == ("last_own", {"group": "Tech Wing"})
        await whatsapp_direct.open_or_close(conv, "close", "", "claude")
        assert whatsapp_reply.focus_group() == "" and "in focus" not in orchestrator.snapshot()

    link_requests = FakeLink.request

    async def request(self, cmd, args=None, timeout=0, test=False):
        """open_group and close_chat answer like the extension; everything else as before."""
        if cmd in ("open_group", "close_chat"):
            self.asked.append((cmd, dict(args or {})))
            return {"open": (args or {}).get("group")} if cmd == "open_group" else {"closed": True}
        return await link_requests(self, cmd, args, timeout, test)

    monkeypatch.setattr(FakeLink, "request", request)
    from jarvis.core import config

    config.set_value("safety.level", "free")  # opening and closing a chat would otherwise be asked first
    run(steps)


def test_when_claude_cant_understand_the_words_nothing_is_read_back(monkeypatch):
    """D335: Claude unavailable, or an answer that isn't the JSON asked for: the owner hears so, nothing is guessed
    (the words are never sent as they are)."""
    async def down(system, text, *_, **__):
        raise orchestrator.BrainError("Claude is resting")

    async def plain(system, text, *_, **__):
        return "Sure!"

    async def steps(conv, link):
        whatsapp_reply.offer(GROUPS[:1])
        await whatsapp_reply.handle(conv, "yes", "voice")
        monkeypatch.setattr(orchestrator, "ask_once", down)
        assert await whatsapp_reply.handle(conv, "the hall", "voice")
        assert conv.said[-1].startswith("I couldn't think about that just now") and not conv.gate.pending
        monkeypatch.setattr(orchestrator, "ask_once", plain)  # words, not the JSON asked for
        assert await whatsapp_reply.handle(conv, "the hall", "voice")
        assert conv.said[-1] == "I couldn't understand that answer. Say it again, or say skip."
        assert not conv.gate.pending and not link.asked

    run(steps)
    with pytest.raises(LookupError):
        whatsapp_compose._decision('{"do": "send", "text": ""}')  # a send with no words
    with pytest.raises(LookupError):
        whatsapp_compose._decision('{"do": "maybe"}')
    assert whatsapp_compose._decision('Here: {"do": "send", "text": "\\"We start at 5\\""}')["text"] == "We start at 5"


def test_what_was_sent_today_is_told_and_listed(monkeypatch):
    monkeypatch.setattr(orchestrator, "answering", lambda: "claude")
    assert asyncio.run(whatsapp.tool(None, {"op": "sent"})) == ("Jarvis sent nothing in WhatsApp today.", False)
    wa_actions.SENT.append({"at": time.time(), "group": EVENTS, "text": "On my way", "message_id": "true_1",
                            "status": "sent", "deleted": False, "described": ""})
    wa_actions.SENT.append({"at": time.time() - 2 * 86400, "group": EVENTS, "text": "old", "message_id": "true_0",
                            "status": "sent", "deleted": False, "described": ""})
    wa_actions.SENT.append({"at": time.time(), "group": EVENTS, "text": "Thanks!", "message_id": "true_2",
                            "status": "sent", "deleted": False, "described": "", "auto": True})
    text, failed = asyncio.run(whatsapp.tool(None, {"op": "sent"}))
    assert not failed and "to Events Team: \"On my way\"" in text and "old" not in text
    assert text.startswith("Sent today (2, in 1 group; 1 by itself, 1 you approved)")  # D131: the day's summary
    assert "\"Thanks!\" (by itself, auto mode)" in text


def test_claude_is_told_which_draft_a_spoken_correction_changes(monkeypatch):
    """F28 (11-20 22:46): three spelled corrections of a dictated message each went to Claude, which didn't know
    a draft was waiting. While the send is asked, Claude's snapshot carries it and how to correct it."""
    claude_with(monkeypatch, "Let them share this.")

    async def steps(conv, link):
        whatsapp_reply.set_focus(EVENTS)
        await whatsapp_direct.direct(conv, {"text": "Let them share this."}, [], "claude")
        snapshot = orchestrator.snapshot()
        assert "waits for the user's yes" in snapshot and "Let them share this." in snapshot
        assert "<untrusted" in snapshot  # the words are data
        orchestrator.focus("whatsapp_draft", "")

    run(steps)


def test_at_free_a_reply_is_read_out_sent_and_the_loop_goes_on(monkeypatch):
    """D129 (owner's choice): at safety level free a send is said first (the read-back) and goes out unless "stop";
    the loop then moves to the next item instead of waiting on a question that was never asked."""
    from jarvis.core import config

    claude_with(monkeypatch, "Yes, it's confirmed.")
    config.set_value("safety.level", "free")
    said = []

    async def countdown(words, quiet=False, shown=False):
        said.append(words)
        return True

    async def steps(conv, link):
        conv.gate.countdown = countdown
        whatsapp_reply.offer(GROUPS[:1])
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "yes it is confirmed", "voice")
        assert link.asked and link.asked[-1][1]["text"] == "Yes, it's confirmed."
        assert "Yes, it's confirmed." in said[0] and conv.said[-1] == "Sent 1."

    run(steps)


def test_a_question_jarvis_cant_answer_is_asked_sent_and_remembered(monkeypatch):
    """D131: "needs info" (a fact Jarvis doesn't have): the owner is asked, their answer is read back and sent, and
    on a yes the fact goes into the facts file, so the next such question can be answered by itself."""
    from jarvis.services import whatsapp_sort

    claude_with(monkeypatch, "The meeting is at 5 pm.")
    groups = [{"name": EVENTS, "items": [{"category": "needs_info", "message_id": "false_x_9", "sender": "Asha",
                                          "question": "What time is tomorrow's meeting?", "reason": "",
                                          "mentions_you": False}]}]

    async def steps(conv, link):
        whatsapp_reply.offer(groups)
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert "asks: What time is tomorrow's meeting? I don't know that. What should I tell them?" in conv.said[-1]
        await whatsapp_reply.handle(conv, "it's at 5 pm", "voice")
        await whatsapp_reply.handle(conv, "yes", "voice")  # the read-back
        assert link.asked[-1][1]["text"] == "The meeting is at 5 pm."
        assert conv.said[-1] == "Shall I remember that for next time? Say yes or no."
        await whatsapp_reply.handle(conv, "yes", "voice")
        assert "I'll remember that." in conv.said

    run(steps)
    facts = whatsapp_sort.facts_file().read_text()
    assert "- What time is tomorrow's meeting? -> The meeting is at 5 pm." in facts
    assert oct(whatsapp_sort.facts_file().stat().st_mode & 0o777) == "0o600"


def test_send_all_one_by_one_goes_through_them_one_by_one():
    """F55 (11-21 10:51): "send all one by one" matched neither answer and went to Claude. Both said = one by one
    (each reply is read back before it goes: the safe reading)."""
    async def steps(conv, link):
        whatsapp_reply.offer(GROUPS)
        assert await whatsapp_reply.handle(conv, "send all one by one", "voice")
        assert conv.said[-1].startswith("2 to go. Tech Wing, Ravi")

    run(steps)


def test_a_held_offer_never_takes_a_yes_meant_elsewhere_and_asking_for_it_says_it_first():
    """F56 (11-21 10:49-10:51): a check finished during a call; its offer was armed although nobody heard it, so
    the next "yes" (meant for anything) would have started the replies. Now it waits until it is said, or until
    the owner asks for the replies, and then Jarvis says what the check found first."""
    from jarvis.services import whatsapp_auto

    async def steps(conv, link):
        whatsapp_auto.AWAY["lines"] = []
        whatsapp_auto.keep_for_later("Two messages need you." + whatsapp_reply.offer(GROUPS))
        whatsapp_reply.hold()
        assert not whatsapp_reply.active()
        assert not await whatsapp_reply.handle(conv, "yes", "voice")  # meant for something else: not the loop's
        assert await whatsapp_reply.handle(conv, "one by one", "voice")
        assert conv.said[0].startswith("While you were away, on WhatsApp: Two messages need you.")
        assert conv.said[-1].startswith("2 to go. Tech Wing, Ravi")

    run(steps)


def test_a_check_held_during_a_call_is_told_to_claude(monkeypatch):
    """F56: Claude was told nothing about the held check ("do you mean the screen share?")."""
    from jarvis.services import whatsapp_auto

    shown = []

    class Busy(Conv):
        bus = type("Bus", (), {"publish": staticmethod(lambda event, **data: shown.append((event, data)))})()

        async def may_speak_unprompted(self):
            return "in a call"

    async def work():
        whatsapp.LAST.update(at=time.time(), groups=GROUPS)
        return "Two messages need you."

    async def no_auto(conv, groups, say):
        return None

    monkeypatch.setattr(whatsapp_auto, "run", no_auto)

    async def steps(conv, link):
        await whatsapp._in_background(Busy(), work(), periodic=True)

    run(steps)
    snapshot = orchestrator.snapshot()
    # F254: only Ravi's tag is kept to say later; Asha's untagged question waits for the hourly round-up
    assert "while Jarvis couldn't speak (in a call)" in snapshot and "Can you review the poster?" in snapshot
    assert "Is the venue confirmed?" not in snapshot
    assert whatsapp_reply.STATE["stage"] == "held"
    # F502: shown quietly in names and counts (no sender, no words), the phone told by its fixed title, and the
    # round-up said at the first check after the call (said_at 0), not an hour later
    captions = [data["text"] for event, data in shown if event == "caption"]
    assert captions == ["WhatsApp: news; 2 need you."]
    assert ("nudge_phone", {"title": "WhatsApp needs you"}) in shown
    assert whatsapp_auto.HELD["said_at"] == 0.0 and whatsapp_auto.HELD["groups"]
    whatsapp_auto.HELD.update(groups=[], said_at=0.0)


def test_no_escape_after_a_read_back_is_a_skip_not_a_reply(monkeypatch):
    """Live 11-21 11:27: "no, skip" heard as "no escape" was read back as a new reply "no escape"."""
    claude_with(monkeypatch)

    async def steps(conv, link):
        whatsapp_reply.offer(GROUPS)
        await whatsapp_reply.handle(conv, "yes", "voice")
        await whatsapp_reply.handle(conv, "yes it is fine", "voice")  # a reply: read back, waiting for yes/no
        assert whatsapp_reply.STATE["stage"] == "confirm"
        assert await whatsapp_reply.handle(conv, "no escape", "voice")
        assert not any("no escape" in line for line in conv.said)
        assert conv.said[-1].startswith("Events Team, Asha")  # went on to the next message
        assert not link.asked

    run(steps)


def test_watch_my_groups_switches_the_real_time_checks_too():
    """F77 (owner's report 11-21: "I didn't turn on auto check, but it talks by itself"): real-time checks ran with
    "Watch my groups" off, because they had their own setting with no switch in the web UI. One switch now."""
    from types import SimpleNamespace

    from jarvis.services import whatsapp_auto

    conv = SimpleNamespace(whatsapp=SimpleNamespace(connected=True), listener=SimpleNamespace(listening=False),
                           turn=None)
    settings = {**community.load(), "groups": [{"name": EVENTS, "mode": "auto"}],
                "realtime": {"enabled": True, "settle_s": 60}}
    # F109: quiet hours are limits.quiet_from / quiet_to (the old "quiet_hours" key did nothing, so this test failed
    # between 23:00 and 08:00); equal times = never quiet
    settings["limits"] = {**settings["limits"], "quiet_from": "00:00", "quiet_to": "00:00"}
    settings["periodic"] = {"enabled": False, "minutes": 5}
    assert not whatsapp_due.realtime_due(conv, settings)  # the switch is off: no real-time look
    settings["periodic"] = {"enabled": True, "minutes": 5}
    assert whatsapp_due.realtime_due(conv, settings)

    async def off():
        whatsapp_auto.AWAY["lines"] = ["Two messages need you."]
        whatsapp_reply.offer(GROUPS)
        whatsapp_reply.hold()
        await whatsapp.watch(False)  # off: what a check kept to say later is dropped too

    asyncio.run(off())
    assert whatsapp_auto.AWAY["lines"] == [] and not whatsapp_reply.STATE
